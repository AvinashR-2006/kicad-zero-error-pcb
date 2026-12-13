"""
Generic staged 4-layer cad.kicad.route driver for any KiCad PCB.

Usage:
    cad server start
    cad run route_4layer_cad.py <path/to/board.kicad_pcb>

Automatically:
  1. Detects poured plane nets from board zones (e.g. /GND, /+3V3) and excludes them.
  2. Classifies remaining nets into Power, High-Current/Motor, Short Local,
     Point-to-Point Signals (chunked <=8 nets), and Multi-Drop Buses (1 net at a time).
  3. Routes in memory-safe batches (<=600 MB) and runs 2x 0.15mm retry rounds
     (vias=6, then vias=4 for wider detour region), then refills zones and runs DRC.
"""

import math
import re
import sys

from cad import kicad_pcb
from cad.kicad import route

POWER_RE = re.compile(r"(VBAT|VMOT|VIN|VBUS|VOUT|VCC|VDD|BUCK|\+\d+V|\+3V3|\+5V)", re.I)
MOTOR_RE = re.compile(r"(^/?M\d+_|MOT|PHASE|OUT[ABC]|_U$|_V$|_W$)", re.I)


def net_span(pads):
    if len(pads) < 2:
        return 0.0
    xs = [p.at[0] for p in pads]
    ys = [p.at[1] for p in pads]
    return math.hypot(max(xs) - min(xs), max(ys) - min(ys))


def classify_nets(board_r):
    poured = {z.net for z in board_r.zones if getattr(z, "net", None)}
    power_small, power_large = [], []
    motor_nets, short_local, p2p_signals, multi_drop = [], [], [], []

    for net in board_r.nets:
        name = net.name
        if not name or name in poured or len(net.pads) < 2:
            continue
        npads = len(net.pads)
        span = net_span(net.pads)

        if POWER_RE.search(name):
            if npads > 8:
                power_large.append(name)
            else:
                power_small.append(name)
        elif MOTOR_RE.search(name) and npads <= 6:
            motor_nets.append(name)
        elif npads <= 3 and span <= 15.0:
            short_local.append(name)
        elif npads <= 3:
            p2p_signals.append((span, name))
        else:
            multi_drop.append((npads, name))

    p2p_signals.sort(key=lambda x: x[0])
    multi_drop.sort(key=lambda x: x[0])

    stages = []
    if power_small:
        stages.append(("Power (point/branch)", power_small, 0.25, 0.125, 6))
    for pnet in power_large:
        stages.append((f"Power trunk {pnet}", [pnet], 0.22, 0.125, 8))
    if motor_nets:
        stages.append(("High-current / Motor phases", motor_nets, 0.22, 0.125, 4))
    if short_local:
        for i in range(0, len(short_local), 25):
            stages.append((f"Short local nets ({i // 25 + 1})", short_local[i : i + 25], 0.15, 0.125, 4))

    sig_names = [n for _, n in p2p_signals]
    for i in range(0, len(sig_names), 8):
        stages.append((f"Signal batch {i // 8 + 1}", sig_names[i : i + 8], 0.16, 0.125, 6))

    for _, bnet in multi_drop:
        stages.append((f"Bus {bnet}", [bnet], 0.16, 0.125, 8))

    return poured, stages


def main():
    if len(sys.argv) < 2:
        print("Usage: cad run route_4layer_cad.py <board.kicad_pcb>")
        sys.exit(2)
    board_path = sys.argv[1]

    board_r = kicad_pcb.read(board_path)
    poured, stages = classify_nets(board_r)
    print(f"Board: {board_path} | Poured planes skipped: {sorted(poured)} | Stages: {len(stages)}", flush=True)

    with kicad_pcb.edit(board_path) as b:
        all_failed_nets = []
        for title, nets, width, clr, vias in stages:
            plan = [{"net": n, "width": width, "clearance": clr, "vias": vias} for n in nets]
            print(f"=== Routing {title} ({len(plan)} nets, w={width}, clr={clr}, vias={vias}) ===", flush=True)
            routed = route(
                b,
                plan,
                layers={"F.Cu": 1.0, "B.Cu": 1.4},
                via_cost=2.0,
            )
            failed = getattr(routed, "failed", [])
            print(f"  {title}: {len(failed)} failed", flush=True)
            for line in routed.human_lines():
                if "NOT" in line or "fail" in line.lower():
                    print("   ", line, flush=True)
                    for n in nets:
                        if f" {n}:" in line and n not in all_failed_nets:
                            all_failed_nets.append(n)

        for rnd, rvias in ((1, 6), (2, 4)):
            if not all_failed_nets:
                break
            next_failed = []
            for n in all_failed_nets:
                print(f"=== Retry R{rnd} {n} (w=0.15, clr=0.125, vias={rvias}) ===", flush=True)
                routed = route(
                    b,
                    [{"net": n, "width": 0.15, "clearance": 0.125, "vias": rvias}],
                    layers={"F.Cu": 1.0, "B.Cu": 1.4},
                    via_cost=2.0,
                )
                for line in routed.human_lines():
                    if "NOT" in line or "fail" in line.lower():
                        print("   ", line, flush=True)
                        if f" {n}:" in line and n not in next_failed:
                            next_failed.append(n)
            all_failed_nets = next_failed

        b.refill_zones()

    drc = kicad_pcb.drc(board_path)
    lines = list(drc.human_lines())
    errs = [l for l in lines if l.startswith("error:")]
    print(f"DRC ok={drc.ok}, error_lines={len(errs)}", flush=True)
    for line in errs[:30]:
        print(" ", line, flush=True)


if __name__ == "__main__":
    main()
