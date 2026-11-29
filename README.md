# kicad-zero-error-pcb

An agent skill and reusable Python toolkit for designing, routing, verifying, and exporting **zero-error 2-layer PCBs in KiCad 9.0** — achieving **0 ERC violations**, **0 DRC errors**, **0 unconnected items**, **0 schematic parity issues**, and **45° octilinear trace routing** (no 90° corners).

Built and validated on an **ESP32-WROOM-32E + MPU-6050** brushless drone flight controller (`34 mm × 34 mm`).

## Repository Structure

```text
kicad-zero-error-pcb/
├── SKILL.md                              # Full end-to-end KiCad 9.0 workflow & gotchas
├── README.md
└── scripts/
    ├── generate_proper_schematic.py      # 2.54 mm grid-aligned schematic generator (0 ERC)
    ├── build_clean_pcb.py                # Netlist loader, footprint placer, zone & DRC setup
    └── autoroute_pcb.py                  # 2-layer 0.20 mm 45° octilinear A* autorouter
```

## Key Capabilities

- **Programmatic Schematic Generation (`0 ERC`)**: Embeds KiCad 9 `.kicad_sym` definitions (with `extends` flattening), aligns pins/wires/labels to a `2.54 mm` grid, and places `PWR_FLAG` and `no_connect` markers automatically.
- **Clean PCB Setup**: Loads official KiCad 9 `.pretty` footprints from netlists, handles bottom-side (`B.Cu`) flipped components, mounting holes, board chamfers, and silkscreen labels.
- **45° Octilinear 2-Layer A* Autorouter**:
  - `0.20 mm` grid with separated pad-copper and clearance-halo tracking
  - 8-directional routing that heavily penalizes 90° turns in favor of clean 45° chamfers (reducing high-speed signal reflections)
  - Fine-pitch QFN (`0.5 mm`) orthogonal fanout stubs
  - Strict via-to-via and via-to-pad clearance enforcement
  - Automated `B.Cu` `/GND` plane zone filling and isolated `/GND` island bridging
- **Manufacturing Exports**: Ready for `kicad-cli` Gerber, Excellon drill + drill map PDF, BOM, SMD CPL/Pick-and-Place, 3D STEP, and high-resolution top/bottom renders.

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
