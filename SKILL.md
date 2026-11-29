---
name: kicad-zero-error-pcb
description: End-to-end programmatic KiCad 9.0 schematic and 2-layer PCB design workflow with 0 ERC violations, 0 DRC errors, 0 unconnected items, 45-degree octilinear A* autorouting, and full fabrication exports. Includes reusable Python reference scripts from the ESP32 + MPU-6050 flight controller build.
---

# KiCad 9.0 Zero-Error Programmatic PCB Design Workflow

This skill documents the exact end-to-end methodology and reusable Python scripts used to design, route, verify, and export a production-ready 2-layer PCB in **KiCad 9.0** with **0 ERC violations**, **0 DRC errors**, **0 unconnected items**, **0 schematic parity issues**, and **45° octilinear trace routing** (no 90° corners).

## Included Reference Scripts

Located in `scripts/`:
- [generate_proper_schematic.py](file:///C:/Users/avina/.agents/skills/kicad-zero-error-pcb/scripts/generate_proper_schematic.py) — Generates a clean, 2.54 mm grid-aligned `.kicad_sch` with embedded `lib_symbols`, `PWR_FLAG`s, `no_connect` markers, and net labels (0 ERC violations).
- [build_clean_pcb.py](file:///C:/Users/avina/.agents/skills/kicad-zero-error-pcb/scripts/build_clean_pcb.py) — Loads the exported netlist, places official KiCad 9 `.pretty` footprints, creates the board outline (`Edge.Cuts`), M2 mounting holes, silkscreen, and `B.Cu` `/GND` zone, invokes the autorouter, fills zones, and saves `.kicad_pcb`.
- [autoroute_pcb.py](file:///C:/Users/avina/.agents/skills/kicad-zero-error-pcb/scripts/autoroute_pcb.py) — 2-layer 0.20 mm grid A* octilinear (45°) autorouter with pad-copper/halo separation, QFN fanout stubs, via clearance enforcement, and multi-island `/GND` bridging.

## Toolchain Paths (Windows KiCad 9.0)

- **KiCad Python (`pcbnew`)**: `C:\Program Files\KiCad\9.0\bin\python.exe`
- **KiCad CLI**: `C:\Program Files\KiCad\9.0\bin\kicad-cli.exe`
- **Official Symbols**: `C:\Program Files\KiCad\9.0\share\kicad\symbols\`
- **Official Footprints**: `C:\Program Files\KiCad\9.0\share\kicad\footprints\`

---

## Step-by-Step Workflow

### Phase 1: Architecture & Component Selection
1. Define electrical requirements, power rails, interfaces, and mechanical form factor before writing any CAD code.
2. Verify every IC package, pin number, pin function, and footprint name against KiCad 9's official `.kicad_sym` and `.pretty` libraries.
3. Confirm decoupling, pull-up/pull-down, boot/reset, and voltage-divider values (e.g., `100 nF` per VDD pin, `4.7 kΩ` I2C pull-ups, RC delay on `EN`, voltage divider into ADC input).

---

### Phase 2: Programmatic Schematic Generation (`0 ERC`)
Use `generate_proper_schematic.py` as the template:

1. **Embed `lib_symbols` from KiCad 9 libraries**:
   - Parse `.kicad_sym` S-expressions and embed used symbols directly into `(lib_symbols ...)` so the schematic is self-contained.
   - **Important**: If a symbol uses `(extends "ParentSymbol")` (for example, `AP2204K-1.5` or `AP2112K-3.3` extending a base regulator), flatten/resolve the parent symbol's graphics and pins into the embedded copy.
2. **2.54 mm (100 mil) Grid Alignment**:
   - Place all symbol origins, wire endpoints, junctions, `no_connect` markers, and net labels on exact `2.54 mm` multiples so KiCad connects every pin cleanly.
3. **Eliminate ERC Warnings/Errors**:
   - Add `power:PWR_FLAG` symbols on every power rail (`GND`, `+5V`, etc.) that lacks a `power_out` pin driving it.
   - Place `(no_connect ...)` markers on every intentionally unused pin.
   - Assign explicit `Reference` (`U1`, `R1`, `C1`, ...) and `Footprint` properties (`Library:FootprintName`) to every symbol.
4. **Verify ERC & Export Netlist**:
   ```powershell
   & "C:\Program Files\KiCad\9.0\bin\kicad-cli.exe" sch erc "<project>.kicad_sch" --severity-all -o "erc_report.txt"
   & "C:\Program Files\KiCad\9.0\bin\kicad-cli.exe" sch export netlist "<project>.kicad_sch" -o "<project>.net"
   ```
   Do not proceed to PCB layout until `erc_report.txt` reports **`Found 0 violations`**.

---

### Phase 3: PCB Setup & Component Placement (`build_clean_pcb.py`)
1. **Board Outline & Mounting**:
   - Draw closed `Edge.Cuts` segments (with corner chamfers if desired) and add `MountingHole` footprints at standard stack spacing (e.g., 25.5 × 25.5 mm M2).
2. **Load Footprints & Assign Nets**:
   - Load footprints via `pcbnew.FootprintLoad(lib_path, fp_name)`.
   - Parse `<project>.net` to map `(ref, pin) -> net_name`.
   - Register every net with `pcbnew.NETINFO_ITEM(board, net_name, net_code)` and `board.Add(net_item)` **before** assigning nets to pads, tracks, vias, or zones.
3. **Flipping Bottom-Side Components**:
   - For components placed on `B.Cu` (e.g., `U2` QFN-24), call `fp.Flip(fp.GetPosition(), False)`.
   - **Gotcha**: `pad.GetLayer()` on a flipped footprint can still return `F.Cu`; always check `pad.IsOnLayer(pcbnew.F_Cu)` and `pad.IsOnLayer(pcbnew.B_Cu)`.
4. **Keepout & Courtyard Overrides**:
   - Keep RF antenna keepouts clear, and remove any oversized/conflicting keepout zones or courtyards on local footprint copies when tighter placement is required (note: this produces benign `[lib_footprint_mismatch]` warnings in DRC, with 0 errors).

---

### Phase 4: 2-Layer 45° Octilinear Autorouting (`autoroute_pcb.py`)
The router in `scripts/autoroute_pcb.py` uses a `0.20 mm` 2-layer grid (`F.Cu` = layer 0, `B.Cu` = layer 1):

1. **Pad Copper vs. Clearance Halo Separation**:
   - Store actual pad copper as positive `net_code` (`> 0`) and the clearance halo around pads as `(-2 - net_code)`.
   - `is_free(li, gx, gy, target_nc)` allows stepping into `0` (empty), `target_nc` (same-net pad), or `(-2 - target_nc)` (same-net halo), while blocking other nets' copper and halos.
2. **45° Octilinear Routing (No 90° Corners)**:
   - Use 8 directions: 4 orthogonal (`step = 1.0`) + 4 diagonal (`step = 1.414`) with octile heuristic.
   - Require both corner-adjacent cells to be free before taking a diagonal step so traces never clip pad corners.
   - Penalize 45° turns lightly (`bend = 1.5`) and penalize 90°+ turns heavily (`bend = 25.0`) so traces naturally chamfer into clean 45° bends, preventing high-speed signal reflections.
3. **Fine-Pitch QFN Fanout**:
   - Pre-generate short orthogonal fanout stubs from `0.5 mm`-pitch QFN pads (`U2`) out to `0.20 mm`-grid-aligned escape points before running A*.
4. **Via Clearance & Tracking**:
   - Enforce `0.85 mm` minimum via-to-via spacing (`placed_vias`) and `0.60 mm` (`3` grid cells) clear radius on both `F.Cu` and `B.Cu` before allowing a layer transition.
   - Always append every placed via to `placed_vias` and mark its halo in `obs` (including vias added during `/GND` bridging) to prevent co-located or hole-to-hole violations.
5. **Ground Plane & Island Bridging**:
   - Add a full-board `B.Cu` `/GND` `ZONE` (`ISLAND_REMOVAL_MODE` default, thermal relief).
   - Route `/GND` vias for `F.Cu`-only `/GND` pads, then bridge any isolated `B.Cu` `/GND` copper islands (e.g., PTH headers boxed in by signal traces or QFN stubs) so `Zone [/GND] on B.Cu` has **0 unconnected items**.
   - **Critical KiCad 9 Fix**: Save the board to disk, reload with `pcbnew.LoadBoard()`, and run `pcbnew.ZONE_FILLER(board2).Fill(board2.Zones())` before saving the final `.kicad_pcb`. (`ZONE_FILLER` will hang if any track/via/zone has an unregistered netcode.)

---

### Phase 5: DRC Verification & Manufacturing Exports
1. **Run Full DRC + Schematic Parity Check**:
   ```powershell
   & "C:\Program Files\KiCad\9.0\bin\kicad-cli.exe" pcb drc "<project>.kicad_pcb" --schematic-parity --severity-all -o "drc_report.txt"
   ```
   Confirm **0 errors**, **0 unconnected items**, **0 footprint errors**, and **0 schematic parity issues**.
2. **Export Fabrication Deliverables**:
   ```powershell
   & "C:\Program Files\KiCad\9.0\bin\kicad-cli.exe" pcb export gerbers "<project>.kicad_pcb" -o "fabrication/gerbers/"
   & "C:\Program Files\KiCad\9.0\bin\kicad-cli.exe" pcb export drill "<project>.kicad_pcb" -o "fabrication/gerbers/" --generate-map --map-format pdf
   & "C:\Program Files\KiCad\9.0\bin\kicad-cli.exe" pcb export pos "<project>.kicad_pcb" -o "fabrication/cpl.csv" --format csv --units mm --side both --smd-only
   & "C:\Program Files\KiCad\9.0\bin\kicad-cli.exe" sch export bom "<project>.kicad_sch" -o "fabrication/bom.csv"
   & "C:\Program Files\KiCad\9.0\bin\kicad-cli.exe" sch export pdf "<project>.kicad_sch" -o "fabrication/schematic.pdf"
   & "C:\Program Files\KiCad\9.0\bin\kicad-cli.exe" pcb export step "<project>.kicad_pcb" -o "fabrication/board_3D.step" --subst-models
   & "C:\Program Files\KiCad\9.0\bin\kicad-cli.exe" pcb render "<project>.kicad_pcb" -o "fabrication/render_top.png" --side top --width 1600 --height 1200 --quality high
   & "C:\Program Files\KiCad\9.0\bin\kicad-cli.exe" pcb render "<project>.kicad_pcb" -o "fabrication/render_bottom.png" --side bottom --width 1600 --height 1200 --quality high
   ```

---

## Key KiCad 9 Pitfalls Solved
1. **Zone without `NETINFO_ITEM`**: A `ZONE` without a registered `NETINFO_ITEM` acts as a rule/keepout area or throws `Invalid net ID`. Always call `board.Add(net_item)` first.
2. **`ZONE_FILLER` hangs**: Caused by any track, via, or zone referencing an unregistered netcode. Verify all `SetNet(net_item)` calls use objects added to `board`.
3. **Flipped footprint pad layers**: `pad.GetLayer()` returns `F.Cu` even after `Flip()`; always use `pad.IsOnLayer(pcbnew.F_Cu)` / `pad.IsOnLayer(pcbnew.B_Cu)`.
4. **90° trace corners**: 4-directional grid routing creates 90° bends that cause signal reflections; use 8-directional octilinear routing with a heavy 90° turn penalty (`bend = 25.0`) vs. 45° (`bend = 1.5`).
5. **Isolated `B.Cu` zone islands**: Signal traces on `B.Cu` can slice the ground pour into pockets around PTH headers (`J1`, `J2`); pre-route critical `/GND` bridges or run an explicit island-bridging pass after signal routing.
