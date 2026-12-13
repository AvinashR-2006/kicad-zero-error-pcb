# kicad-zero-error-pcb

An agent skill and reusable Python toolkit for designing, routing, verifying, and exporting **zero-error 2-layer and dense 4-layer PCBs in KiCad 9.0 / `cad` CLI** — achieving **0 ERC violations**, **0 DRC errors**, **0 unconnected items**, **0 schematic parity issues**, and **45° octilinear trace routing** (no 90° corners).

Validated on both:
- **2-Layer (`<= 40` nets)**: ESP32-WROOM-32E + MPU-6050 flight controller (`34 mm × 34 mm`).
- **Dense 4-Layer (`89` nets, `0.5 mm`-pitch QFNs/LQFPs)**: STM32G474 + 4× DRV8316C + ICM-42688-P + TPS54540 + CAN-FD robot controller (`110 mm × 70 mm`).

## Repository Structure

```text
kicad-zero-error-pcb/
├── SKILL.md                              # Full workflow, Phase 0 "Grill Me", & KiCad 9/10 gotchas
├── README.md
└── scripts/
    ├── generate_proper_schematic.py      # 2.54 mm grid-aligned schematic generator (0 ERC)
    ├── build_clean_pcb.py                # Netlist loader, footprint placer, zone & DRC setup
    ├── autoroute_pcb.py                  # 2-layer 0.20 mm 45° octilinear A* autorouter
    ├── route_4layer_cad.py               # Generic 4-layer staged cad.kicad.route driver
    └── finish_remaining_cad.py           # Generic 0.10 mm Weighted A* (1.8x) + plane stitcher
```

## Key Capabilities

- **Phase 0 "Grill Me" Pre-Flight Interview**: Forces the AI agent to lock down dimensions, mounting holes, connector edges, layer count, fab rules, current budgets, and custom IC packages *before* writing code.
- **Programmatic Schematic Generation (`0 ERC`)**: Embeds KiCad 9 `.kicad_sym` definitions (flattening `(extends ...)` parents), aligns pins/wires/labels to `2.54 mm`, marks shared SPI `MISO`/`SDO` pins as `tri_state`, and places `PWR_FLAG` + `no_connect` markers automatically.
- **Clean PCB Setup & `--place-only`**: Loads official/custom `.pretty` footprints from netlists, handles `B.Cu` flipped components, mounting holes, chamfers, and runs `--place-only` DRC to verify 0 courtyard/edge overlaps before routing.
- **Hybrid 4-Layer Routing (`route_4layer_cad.py` + `finish_remaining_cad.py`)**:
  - `route_4layer_cad.py` takes **any** `.kicad_pcb`, auto-detects poured planes from zones, and classifies nets into Power, High-Current/Motor, Short Local, Point-to-Point Signals, and Multi-Drop Buses in memory-safe batches (`<= 600 MB`) with 2 `0.15 mm` retry rounds.
  - `finish_remaining_cad.py` bridges any remaining disconnected islands using a `2 mm` spatial-hashed `0.10 mm` Weighted A* (`1.8×`), enforcing `hole_clearance >= 0.25 mm`, outer plane-island stitching, and `In2.Cu` short-escape fallback.
- **Manufacturing Exports**: Gerber, Excellon drill + drill map PDF, BOM, SMD CPL/Pick-and-Place, 3D STEP, schematic PDF, and high-resolution top/bottom renders.

## How an AI Agent Should Adapt This Skill to Any PCB

When using this skill for a **new** PCB design, the AI should adapt only the board-specific parts and reuse the routing/finishing pipeline verbatim:

1. **Run Phase 0 ("Grill Me") First**: Read any existing project specs (`*.yaml`, `docs/`, firmware pinouts) and ask the user for any missing mechanical, power, connector-edge, or fab constraints.
2. **Adapt Schematic & Libraries (`generate_proper_schematic.py`)**:
   - Replace the symbol list, net labels, and wiring with your circuit's components.
   - Flatten any `(extends ...)` symbols into `libs/<Project>.kicad_sym` + `sym-lib-table`, and generate custom `.kicad_sym` / `.kicad_mod` files for ICs missing from stock KiCad 9 libraries (setting shared SPI `SDO`/`MISO` pins to `tri_state`).
   - Run `kicad-cli sch erc --severity-all` until `0 violations`, then export `<project>.net`.
3. **Adapt Placement & Pre-Routing (`build_clean_pcb.py`)**:
   - Update `Edge.Cuts`, mounting holes, and `place_fp(...)` coordinates (remembering Pin-1 origin offsets for multi-row headers).
   - Sync `0.125 mm` clearance and `0.50/0.30 mm` vias in both `build_clean_pcb.py` and `.kicad_pro`.
   - For 4-layer `0.5 mm`-pitch QFNs/LQFPs: add `SetMinThickness(0.09)` + `ZONE_CONNECTION_FULL` on internal planes, same-side-only pad bridging, and alternating `even`-via / `odd`-stub fanout (with 2nd-row vias on key shared-bus/fault odd pins).
   - Run with `--place-only` and verify `0` courtyard/edge DRC errors before routing.
4. **Route with Zero Board-Specific Edits**:
   - **2-layer (`<= 40` nets)**: Run `autoroute_pcb.py`.
   - **4-layer (`> 40` nets)**: Pass your `.kicad_pcb` directly to the generic scripts:
     ```powershell
     cad server start
     cad run scripts/route_4layer_cad.py "<path/to/board.kicad_pcb>"
     cad run scripts/finish_remaining_cad.py "<path/to/board.kicad_pcb>"
     cad kicad_pcb drc "<path/to/board.kicad_pcb>"
     ```
5. **Export Manufacturing Files**: Run `cad kicad_pcb export` (`gerbers`, `drill`, `pos`, `bom`, `step`) + `kicad-cli sch export pdf` + `cad run kicad-cli pcb render`.

## Quick Start

### Use as an Agent Skill
Clone into your local skills directory:

```bash
git clone https://github.com/AvinashR-2006/kicad-zero-error-pcb.git ~/.agents/skills/kicad-zero-error-pcb
```

### Run Standalone (Windows KiCad 9.0)
1. Generate schematic, check ERC, and export netlist:
   ```powershell
   python scripts/generate_proper_schematic.py
   & "C:\Program Files\KiCad\9.0\bin\kicad-cli.exe" sch erc "<project>.kicad_sch" --severity-all -o erc_report.txt
   & "C:\Program Files\KiCad\9.0\bin\kicad-cli.exe" sch export netlist "<project>.kicad_sch" -o "<project>.net"
   ```
2. Build, autoroute, fill zones, and verify DRC:
   ```powershell
   & "C:\Program Files\KiCad\9.0\bin\python.exe" -u scripts/build_clean_pcb.py
   & "C:\Program Files\KiCad\9.0\bin\kicad-cli.exe" pcb drc "<project>.kicad_pcb" --schematic-parity --severity-all -o drc_report.txt
   ```

See [SKILL.md](SKILL.md) for the complete step-by-step workflow and KiCad 9.0 Python API notes.
