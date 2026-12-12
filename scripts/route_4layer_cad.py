"""
Route bcbeni_main.kicad_pcb using cad.kicad.route (KiCad's native geometry-aware router)
with In1.Cu (/GND) and In2.Cu (/+3V3) planes and net-class widths.
"""

from cad import kicad_pcb
from cad.kicad import route

BOARD = r"c:\Projects\Beni doop with AI\pcb\bcbeni_main.kicad_pcb"

SHORT_NETS = [
    "/OSC_IN", "/OSC_OUT", "/NRST", "/BOOT0", "/BUCK_BOOT", "/BUCK_FB",
    "/CANH", "/CANL", "/LED_A", "/LED_STATUS",
    "/CPH_1", "/CPL_1", "/DVDD_1", "/AVDD_1", "/VCP_1",
    "/CPH_2", "/CPL_2", "/DVDD_2", "/AVDD_2", "/VCP_2",
    "/CPH_3", "/CPL_3", "/DVDD_3", "/AVDD_3", "/VCP_3",
    "/CPH_4", "/CPL_4", "/DVDD_4", "/AVDD_4", "/VCP_4",
]

SIGNAL_NETS = [
    "/SPI2_MOSI", "/SPI2_SCK", "/SPI2_MISO", "/CS_IMU", "/IMU_INT1",
    "/INHC_1", "/INHC_2", "/INHC_3", "/INHC_4",
    "/CS_ENC4", "/CS_ENC1", "/CS_ENC2", "/CS_ENC3",
    "/CAN_RX", "/CAN_TX", "/PI_UART_TX", "/PI_UART_RX",
    "/CS_DRV1", "/CS_DRV3", "/CS_DRV4", "/CS_DRV2",
    "/ESTOP_SENSE", "/HEAD_SERVO_PWM", "/SWCLK", "/SWDIO",
    "/INHA_1", "/INHB_1", "/INHA_2", "/INHB_2",
    "/INHA_3", "/INHB_3", "/INHA_4", "/INHB_4",
    "/VBAT_SENSE",
]

BUS_NETS = [
    "/SPI3_MOSI", "/SPI3_MISO", "/SPI3_SCK",
    "/DRV_NFAULT", "/DRVOFF", "/I2C_SCL", "/I2C_SDA",
]

MOTOR_NETS = [
    "/M1_A", "/M1_B", "/M1_C",
    "/M2_A", "/M2_B", "/M2_C",
    "/M3_A", "/M3_B", "/M3_C",
    "/M4_A", "/M4_B", "/M4_C",
]

POWER_NETS = [
    "/BUCK_SW", "/VBAT", "/+5V", "/VMOT",
]


def main():
    with kicad_pcb.edit(BOARD) as b:
        stages = [
            ("Power BUCK_SW+VBAT++5V", POWER_NETS[:3], 0.25, 0.125, 6),
            ("Power VMOT", POWER_NETS[3:], 0.22, 0.125, 8),
            ("Motor phase nets", MOTOR_NETS, 0.22, 0.125, 4),
            ("Short local nets", SHORT_NETS, 0.15, 0.125, 4),
            ("SPI2 IMU local", ["/SPI2_MOSI", "/SPI2_MISO", "/SPI2_SCK", "/CS_IMU", "/IMU_INT1"], 0.16, 0.125, 4),
            ("Encoder CS nets", ["/CS_ENC4", "/CS_ENC2", "/CS_ENC1", "/CS_ENC3"], 0.16, 0.125, 6),
            ("Signal DRV3+DRV4", [
                "/CS_DRV4", "/CS_DRV3", "/INHA_3", "/INHB_3", "/INHC_3",
                "/INHA_4", "/INHB_4", "/INHC_4",
            ], 0.16, 0.125, 6),
            ("Signal DRV1+DRV2", [
                "/CS_DRV1", "/INHA_1", "/INHB_1", "/INHC_1",
                "/CS_DRV2", "/INHA_2", "/INHB_2", "/INHC_2",
            ], 0.16, 0.125, 6),
            ("Signal CAN+PI+SWDIO+MISC", [
                "/CAN_RX", "/CAN_TX", "/PI_UART_TX", "/PI_UART_RX",
                "/HEAD_SERVO_PWM", "/SWDIO", "/VBAT_SENSE",
            ], 0.16, 0.125, 6),
            ("SWCLK + ESTOP_SENSE", ["/SWCLK", "/ESTOP_SENSE"], 0.16, 0.125, 6),
            ("SPI3 SCK", ["/SPI3_SCK"], 0.16, 0.125, 8),
            ("SPI3 MISO", ["/SPI3_MISO"], 0.16, 0.125, 8),
            ("SPI3 MOSI", ["/SPI3_MOSI"], 0.16, 0.125, 8),
            ("I2C SDA", ["/I2C_SDA"], 0.16, 0.125, 6),
            ("I2C SCL", ["/I2C_SCL"], 0.16, 0.125, 6),
            ("DRV_NFAULT", ["/DRV_NFAULT"], 0.16, 0.125, 8),
            ("DRVOFF", ["/DRVOFF"], 0.16, 0.125, 8),
        ]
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

    drc = kicad_pcb.drc(BOARD)
    lines = list(drc.human_lines())
    print(f"DRC ok={drc.ok}, summary_lines={len(lines)}", flush=True)
    for line in lines[:40]:
        print(" ", line, flush=True)


if __name__ == "__main__":
    main()
