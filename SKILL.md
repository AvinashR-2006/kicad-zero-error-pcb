---
name: kicad-zero-error-pcb
description: End-to-end programmatic KiCad 9.0 / cad-CLI schematic and 2-layer or 4-layer PCB design workflow with a mandatory "Grill Me" pre-flight interview, 0 ERC violations, 0 DRC errors, 0 unconnected items, 45-degree octilinear routing, hybrid cad.kicad.route + Weighted A* finishing for dense 0.5mm-pitch QFNs/LQFPs, and full fabrication exports.
---

# KiCad Zero-Error Programmatic PCB Design Workflow

This skill documents a first-pass-reliable, end-to-end methodology and reusable Python scripts to design, place, route, verify, and export production-ready **2-layer** and **dense 4-layer** PCBs (`0.5 mm`-pitch QFNs/LQFPs, `90+` nets) with **0 ERC violations**, **0 DRC errors**, **0 unconnected items**, **0 schematic parity issues**, and **45° octilinear trace routing**.

## Included Reference Scripts

Located in `scripts/`:
- [generate_proper_schematic.py](file:///C:/Users/avina/.agents/skills/kicad-zero-error-pcb/scripts/generate_proper_schematic.py) — Generates a clean, 2.54 mm grid-aligned `.kicad_sch` with embedded `lib_symbols`, `PWR_FLAG`s, `no_connect` markers, and net labels (0 ERC violations).
- [build_clean_pcb.py](file:///C:/Users/avina/.agents/skills/kicad-zero-error-pcb/scripts/build_clean_pcb.py) — Loads the exported netlist, places `.pretty` footprints, creates `Edge.Cuts`, mounting holes, silkscreen, and ground/power zones, and saves `.kicad_pcb`.
- [autoroute_pcb.py](file:///C:/Users/avina/.agents/skills/kicad-zero-error-pcb/scripts/autoroute_pcb.py) — 2-layer 0.20 mm grid A* octilinear (45°) autorouter for simpler boards (`<= 40` nets).
- [route_4layer_cad.py](file:///C:/Users/avina/.agents/skills/kicad-zero-error-pcb/scripts/route_4layer_cad.py) — Staged 4-layer `cad.kicad.route` template (memory-safe batching + ordering + `vias=4` retry pass) for dense boards (`> 40` nets).
- [finish_remaining_cad.py](file:///C:/Users/avina/.agents/skills/kicad-zero-error-pcb/scripts/finish_remaining_cad.py) — Spatial-hashed `0.10 mm` Weighted A* (`1.8×`) finisher with `hole_clearance >= 0.25 mm`, outer `/GND` island stitching, and `In2.Cu` short-escape fallback.

## Toolchain Paths (Windows)

- **KiCad 9.0 Python (`pcbnew`)**: `C:\Program Files\KiCad\9.0\bin\python.exe`
- **KiCad 9.0 CLI**: `C:\Program Files\KiCad\9.0\bin\kicad-cli.exe`
- **Official Symbols**: `C:\Program Files\KiCad\9.0\share\kicad\symbols\`
- **Official Footprints**: `C:\Program Files\KiCad\9.0\share\kicad\footprints\`
- **4-Layer Geometry Router (`cad` CLI)**: `cad server start`, `cad run <script.py>`, `cad kicad_pcb drc`, `cad kicad_pcb export`

---

## Step-by-Step Workflow

### Phase 0: "Grill Me" Pre-Flight Interview (Run First!)
**Do NOT write schematic or PCB code until every item below is locked down.** First check workspace docs (`README.md`, `*.yaml`, `docs/`, firmware headers) for answers already on disk, then ask the user concise, targeted questions (like `/grill-me`) for anything ambiguous or missing:

1. **Mechanical & Enclosure**:
   - Exact board dimensions (`W × H × thickness`), corner chamfers/cutouts, and mounting hole coordinates & drill size (e.g., M2 vs M3).
   - Fixed connector edge assignments (`-X`, `+X`, `-Y`, `+Y`) and height/keepout ceilings (so oversized connectors like ATO fuse holders don't collide).
2. **Layer Count, Stackup & Fab Constraints**:
   - `2-layer` (`<= 40` nets, no 0.5 mm QFN congestion) vs `4-layer` (`F.Cu / In1.Cu GND / In2.Cu Power / B.Cu` — mandatory if `> 40` nets or multiple `0.5 mm`-pitch QFNs/LQFPs).
   - Target fab house rules (default JLCPCB 4-layer safe rules: `0.125 mm` clearance, `0.15 mm` min signal trace, `0.50 mm` via / `0.30 mm` drill, `0.25 mm` hole clearance).
3. **Power Architecture & Current Budgets**:
   - Input voltage range, max peak/continuous current, fuse/TVS protection, bulk capacitance, buck/LDO rails (`+5V`, `+3V3`), and E-Stop / safety hardware interlocks.
4. **Compute, Sensors & Buses**:
   - Exact MCU/driver/sensor part numbers and packages (check if stock KiCad symbols/footprints exist or if custom `.kicad_sym`/`.kicad_mod` must be generated).
   - Shared SPI/I2C/CAN/UART pinout, chip-select assignments, pull-up/termination resistors, and SWD/JTAG debug header.
5. **Routing Output Format**:
   - Confirm whether `cad` CLI (`cad.kicad.route`, saves `.kicad_pcb` in KiCad `10.99` format) + `cad kicad_pcb export` is acceptable for dense 4-layer routing, or if pure KiCad `9.0` file format is strictly required.

### Phase 1: Architecture & Component Selection
1. Define electrical requirements, power rails, interfaces, and mechanical form factor before writing any CAD code.
2. Verify every IC package, pin number, pin function, and footprint name against KiCad 9's official `.kicad_sym` and `.pretty` libraries.
3. Confirm decoupling, pull-up/pull-down, boot/reset, and voltage-divider values (e.g., `100 nF` per VDD pin, `4.7 kΩ` I2C pull-ups, RC delay on `EN`, voltage divider into ADC input).

---

### Phase 2: Programmatic Schematic Generation (`0 ERC`)
Use `generate_proper_schematic.py` as the template:

1. **Embed `lib_symbols` from KiCad 9 libraries (and Custom ICs)**:
   - Parse `.kicad_sym` S-expressions and embed used symbols directly into `(lib_symbols ...)` so the schematic is self-contained.
   - **Important (`extends` resolution)**: Many KiCad 9 symbols (e.g., `STM32G474RETx`, `AMS1117-3.3`, `AP2112K-3.3`) use `(extends "ParentSymbol")`. Resolve/flatten the parent symbol's graphics and pins, **AND** write a local project library (`libs/<Project>.kicad_sym` + `sym-lib-table`) so `kicad-cli` and PCB parity checks resolve every symbol with 0 warnings.
   - **Shared-bus custom IC pins (`tri_state`)**: For custom ICs not in stock KiCad libraries (e.g., `DRV8316C`, `ICM-42688-P`), define SPI `SDO` / `MISO` pins as `tri_state` (not `output`) so sharing a bus with multiple drivers/sensors never triggers `pin_to_pin` Output-to-Output ERC errors.
   - **Custom `.pretty` footprints**: Generate missing IC footprints into `libs/<Project>.pretty/*.kicad_mod` with a `fp-lib-table` and `.kicad_pro` beside the schematic.
2. **2.54 mm (100 mil) Grid Alignment**:
   - Place all symbol origins, wire endpoints, junctions, `no_connect` markers, and net labels on exact `2.54 mm` multiples so KiCad connects every pin cleanly.
3. **Eliminate ERC Warnings/Errors**:
   - Add `power:PWR_FLAG` symbols on every power rail (`GND`, `+5V`, etc.) that lacks a `power_out` pin driving it.
   - Place `(no_connect ...)` markers on every intentionally unused pin.
   - Assign explicit `Reference` (`U1`, `R1`, `C1`, ...) and `Footprint` properties (`Library:FootprintName`) to every symbol.
   - **Keep Schematic & PCB Footprints Synchronized**: If placement reveals an oversized footprint (e.g., an ATO fuse holder vs `Fuse_2010_5025Metric`), update the schematic symbol's `Footprint` property and re-export the netlist before final DRC.
4. **Verify ERC & Export Netlist**:
   ```powershell
   & "C:\Program Files\KiCad\9.0\bin\kicad-cli.exe" sch erc "<project>.kicad_sch" --severity-all -o "erc_report.txt"
   & "C:\Program Files\KiCad\9.0\bin\kicad-cli.exe" sch export netlist "<project>.kicad_sch" -o "<project>.net"
   ```
   Do not proceed to PCB layout until `erc_report.txt` reports **`Found 0 violations`**.

---

### Phase 3: PCB Setup & Component Placement (`build_clean_pcb.py`)
1. **Board Outline, Mounting & Design Rules**:
   - Draw closed `Edge.Cuts` segments (with corner chamfers if desired) and add `MountingHole` footprints at standard stack spacing.
   - **KiCad 9 `BOARD_DESIGN_SETTINGS` API**: Use `settings.m_MinClearance`, `settings.m_TrackMinWidth`, `settings.m_ViasMinSize`, `settings.m_ViasMinDrill` (NOT `SetMinClearance()`), and configure the default netclass via `settings.m_NetSettings.GetDefaultNetclass().SetClearance(...)` (NOT `settings.GetDefaultNetclass()`).
   - Sync `min_via_hole` / `via_diameter` / `via_drill` in `<project>.kicad_pro` with your script's via dimensions (e.g., `0.50 mm` pad / `0.30 mm` drill = `0.10 mm` annular ring, `0.25 mm` hole clearance) to prevent `drill_out_of_range` errors.
2. **Load Footprints & Assign Nets**:
   - Load footprints via `pcbnew.FootprintLoad(lib_path, fp_name)`.
   - **Connector Origin Check**: Multi-row headers (e.g., `PinHeader_2x20_P2.54mm_Vertical`) have their origin at Pin 1, NOT geometric center — offset `y` by half the header span (`-24.13 mm` for 2×20) when centering.
   - Parse `<project>.net` to map `(ref, pin) -> net_name`.
   - Register every net with `pcbnew.NETINFO_ITEM(board, net_name, net_code)` and `board.Add(net_item)` **before** assigning nets to pads, tracks, vias, or zones.
3. **Flipping Bottom-Side Components & `--place-only` Verification**:
   - For components placed on `B.Cu`, call `fp.Flip(fp.GetPosition(), False)`.
   - **Gotcha**: `pad.GetLayer()` on a flipped footprint can still return `F.Cu`; always check `pad.IsOnLayer(pcbnew.F_Cu)` and `pad.IsOnLayer(pcbnew.B_Cu)`.
   - Support a `--place-only` flag to run `kicad-cli pcb drc` on placement first and verify **0 courtyard overlaps** and **0 edge-clearance violations** before spending time routing.
4. **4-Layer Stackup & Pre-Routing Prep (`F.Cu / In1.Cu GND / In2.Cu Power / B.Cu`)**:
   - For dense 4-layer boards (`> 50` nets or `0.5 mm`-pitch QFN/LQFP):
     - Set `zone.SetMinThickness(pcbnew.FromMM(0.09))` and `zone.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)` on internal `In1.Cu`/`In2.Cu` planes so dense via anti-pads never pinch off plane islands.
     - Pre-bridge adjacent same-side, same-net power/phase pins on QFNs (e.g., `25-26`, `29-30`, `33-34` on `DRV8316C`) — **never** bridge across a 90° corner over `<no net>` pins!
     - Pre-place alternating fanout (`even` pins -> `0.50/0.30 mm` via to `B.Cu` at `pad_half + 0.75 mm`; `odd` pins -> `F.Cu` stub to `pad_half + 1.45 mm`, plus 2nd-row vias on critical shared-bus/fault odd pins) using exact rectangular `pad_dist` clearance checks.

---

### Phase 4: Routing Strategy (2-Layer A* vs. 4-Layer `cad.kicad.route` + A* Finisher)
- **For 2-Layer Boards (`<= 40` nets)**: Use `scripts/autoroute_pcb.py` (`0.20 mm` grid, pad-copper/halo separation, octilinear 45° bends, `0.85 mm` via spacing, and `B.Cu` `/GND` island bridging).
- **For Dense 4-Layer Boards (`> 50` nets, `0.5 mm`-pitch QFNs/LQFPs)**:
  1. **Staged `cad.kicad.route` (`cad` CLI)**: Route in memory-safe batches (`<= 600 MB` limit) leaving poured plane nets (`/GND`, `/+3V3`) out of `plan`:
     - Order: `Power` (`VMOT`, `+5V`, `VBAT`, `BUCK_SW`) -> `Motor Phases` -> `Short Local Passives` -> `Local Buses (SPI2)` -> `Point-to-Point Signals` (`DRV*`, `CAN`, `UART`, `SWD`) -> `Multi-Drop Buses` (`SPI3`, `I2C`, `NFAULT`, `DRVOFF` one net at a time with `vias=6..8`).
     - Run 1–2 `0.15 mm` retry rounds on failed nets (`vias=6`, then `vias=4` to unlock the wider `~22 mm` search region).
  2. **Weighted A* Finisher (`0.10 mm` grid, `2 mm` spatial hash)**: Any remaining walled-in or search-limit connections (typically 2–7 items) are finished with `1.8x` weighted octilinear A* enforcing `hole_clearance >= 0.25 mm`, outer `/GND` island via stitching, and short `In2.Cu` escape fallback (`2.5x` cost) followed by `b.refill_zones()`.
  3. **KiCad 9 vs. `cad` File Format Note**: `cad.kicad.route` saves `.kicad_pcb` in KiCad nightly format (`20261031`), so run final DRC and exports via `cad kicad_pcb drc` / `cad kicad_pcb export` (or `cad run kicad-cli ...`).

### First-Pass Rules: What Works vs. What Fails (Zero-Iteration Playbook)
Follow these rules on **Pass 1** to avoid multi-iteration routing loops:

| Decision | What Fails (Causes Extra Iterations) | What Works on Pass 1 |
|---|---|---|
| **Schematic Symbols & Buses** | Copying raw `(extends "...")` symbols without parent pins, or marking shared SPI `MISO`/`SDO` pins as `output`. | Flatten `(extends ...)` parents into `libs/<Project>.kicad_sym` + `sym-lib-table`, and mark shared `SDO`/`MISO` pins as `tri_state`. |
| **Placement & Footprints** | Assuming Pin-1 headers (`PinHeader_2x20`) are centered at `(0,0)`, or routing before checking courtyards / oversized fuses. | Offset multi-row headers by half their span (`y = -24.13 mm`), run `--place-only` + DRC first, and sync any footprint swaps back to `.kicad_sch` + `.net`. |
| **Router Choice (`> 40` nets)** | Using a single-pass custom 2-layer A* on an 80+ net 4-layer board (hits greedy congestion). | Go straight to staged `cad.kicad.route` (leaving `/GND`, `/+3V3` out of `plan`, pre-stitching plane vias first) + `finish_remaining_cad.py`. |
| **0.5 mm QFN/LQFP Fanout** | Putting vias on *every* pin (creates a solid anti-pad wall on `B.Cu` and shreds `In1.Cu`/`In2.Cu`) OR leaving all pins un-fanned-out (neighbor traces wall in odd pins on `F.Cu`). | **Alternating fanout**: `even` pins → `0.50/0.30 mm` via at `pad_half + 0.75 mm`; `odd` pins → `F.Cu` stub to `pad_half + 1.45 mm`, plus 2nd-row vias *only* on shared-bus/fault odd pins (`NFAULT`, `SPI3_MOSI/MISO`, `I2C_SCL`, `ESTOP`). |
| **Clearance & Via Sync** | `0.15 mm` clearance + `0.40 mm` tracks exiting `0.5 mm`-pitch pads, or `0.25 mm` drills when `.kicad_pro` specifies `0.30 mm` min hole. | Set `0.125 mm` clearance, `0.15 mm` min track, `0.50/0.30 mm` via (`0.10 mm` annular ring) in **both** `build_clean_pcb.py` and `.kicad_pro` before routing. |
| **Pad Clearance Math** | Circular pad bounding boxes (`max(sx, sy)/2`) — rejects valid perpendicular escapes on elongated QFN/LQFP pads (`1.55 × 0.30 mm`). | Exact rectangular `pad_dist` (`max(0, |x-px|-hx)`, `max(0, |y-py|-hy)`). |
| **QFN Pad Bridging** | Bridging across a 90° corner (e.g., `37-1` shorts `<no net>` pins `38–40`). | Bridge **only** adjacent same-side, same-net pins (`25-26`, `29-30`, `33-34`). |
| **Internal Plane Fill** | Default `0.25 mm` min-thickness + thermal relief on `In1.Cu`/`In2.Cu` — pinches off vias into islands. | `SetMinThickness(0.09)` + `ZONE_CONNECTION_FULL` on `In1.Cu`/`In2.Cu`. |
| **`cad.kicad.route` Memory & Retries** | Large `vias >= 10` on multi-net batches (exceeds `600 MB` limit), or >2 retry rounds permuting `plan` order. | Cap multi-net batches at `vias=4..6`, route multi-drop buses 1 net at a time (`vias=8`), run 2 `0.15 mm` retries (`vias=6`, then `vias=4`), then hand off immediately to `finish_remaining_cad.py`. |
| **A\* Finisher Performance** | `O(N)` loops over all tracks/pads in Python A* (times out >120s). | Use a `2 mm` spatial hash (`pad_grid`, `trk_grid`, `via_grid`) + `1.8×` Weighted A*. |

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

## Key KiCad 9 & `cad` CLI Pitfalls Solved
1. **Zone without `NETINFO_ITEM`**: A `ZONE` without a registered `NETINFO_ITEM` acts as a rule/keepout area or throws `Invalid net ID`. Always call `board.Add(net_item)` first.
2. **`ZONE_FILLER` hangs**: Caused by any track, via, or zone referencing an unregistered netcode. Verify all `SetNet(net_item)` calls use objects added to `board`.
3. **Flipped footprint pad layers**: `pad.GetLayer()` returns `F.Cu` even after `Flip()`; always use `pad.IsOnLayer(pcbnew.F_Cu)` / `pad.IsOnLayer(pcbnew.B_Cu)`.
4. **90° trace corners**: 4-directional grid routing creates 90° bends that cause signal reflections; use 8-directional octilinear routing with a heavy 90° turn penalty (`bend = 25.0`) vs. 45° (`bend = 1.5`).
5. **Isolated `B.Cu` / internal plane zone islands**: Signal traces on `B.Cu` or dense via anti-pads on `In1.Cu`/`In2.Cu` can slice pours into isolated pockets; set `SetMinThickness(0.09)` + `ZONE_CONNECTION_FULL` on internal planes and stitch any isolated islands outside the cluster.
6. **KiCad 9 `pcbnew` API differences**: `BOARD_DESIGN_SETTINGS` uses `m_MinClearance` and `settings.m_NetSettings.GetDefaultNetclass()` (NOT `SetMinClearance()` or `settings.GetDefaultNetclass()`). `PCB_VIA.GetWidth()` without a layer arg triggers a C++ assert.
7. **`hole_clearance` violations**: KiCad checks drill-hole-edge to other-net copper (`>= 0.25 mm`); enforce `max(r + via_r + clr, r + drill_r + 0.26)` in custom routers.
8. **`cad` CLI / `kicode` API gotchas**:
   - Chain `cad server start; cad run ...` in case the `cad` daemon is idle-stopped.
   - `Routed` has `.failed` and `.human_lines()` (no `.routed`); `CheckResult` has `.ok` and `.human_lines()` (no `.errors`).
   - `cad.kicad_pcb.edit()` uses `kicode.board_types.Track`/`Via` (coordinates in `nm`, `1 mm = 1_000_000 nm`).
   - `cad kicad_pcb snapshot SRC OUT.png` takes a positional `OUT.png` (do NOT pass `-o`).
