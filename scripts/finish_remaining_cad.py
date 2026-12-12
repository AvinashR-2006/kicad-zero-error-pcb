"""
Finish any remaining unconnected items on bcbeni_main.kicad_pcb after cad.kicad.route
using an exact 0.10mm octilinear A* pass on F.Cu / B.Cu + plane stitching vias.
"""

import heapq
import math
from collections import defaultdict

from cad import kicad_pcb
from kicode.board_types import Track, Via
from kicode.geometry import Vector2

BOARD = r"c:\Projects\Beni doop with AI\pcb\bcbeni_main.kicad_pcb"
MM = 1_000_000
GRID = 0.10  # mm
W_MM = 0.15
CLR_MM = 0.126
HOLE_CLR_MM = 0.252  # > 0.25mm board constraint
VIA_D_MM = 0.50
VIA_DRILL_MM = 0.30
X_MIN, X_MAX = -54.0, 54.0
Y_MIN, Y_MAX = -34.0, 34.0
NX = int(round((X_MAX - X_MIN) / GRID)) + 1
NY = int(round((Y_MAX - Y_MIN) / GRID)) + 1

DIRS = [
    (1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
    (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142),
]


def to_mm(nm):
    return nm / MM


def from_mm(mm):
    return int(round(mm * MM))


def seg_pt_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    if l2 < 1e-12:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def g2mm(ix, iy):
    return X_MIN + ix * GRID, Y_MIN + iy * GRID


def mm2g(x, y):
    ix = max(0, min(NX - 1, int(round((x - X_MIN) / GRID))))
    iy = max(0, min(NY - 1, int(round((y - Y_MIN) / GRID))))
    return ix, iy


def main():
    drc0 = kicad_pcb.drc(BOARD)
    unconn_lines = [l for l in drc0.human_lines() if "unconnected_items" in l or "hole_clearance" in l]
    print(f"Initial DRC ok={drc0.ok}, target_lines={len(unconn_lines)}")
    if not unconn_lines:
        return

    with kicad_pcb.edit(BOARD) as b:
        f_cu = b.get_layer_by_name("F.Cu")
        b_cu = b.get_layer_by_name("B.Cu")
        in2_cu = b.get_layer_by_name("In2.Cu")
        nets_by_name = {n.name: n for n in b.get_nets()}

        # Remove any tracks/vias near hole_clearance violations from previous pass so they re-route cleanly
        hc_spots = []
        for l in unconn_lines:
            if "hole_clearance" in l and "[" in l:
                try:
                    cstr = l.split(" at (")[1].split(") mm:")[0]
                    hx_c, hy_c = [float(c.strip()) for c in cstr.split(",")]
                    for net_cand in ("/DRVOFF", "/DRV_NFAULT"):
                        if f"[{net_cand}]" in l:
                            hc_spots.append((net_cand, hx_c, hy_c))
                except Exception:
                    pass
        if hc_spots:
            to_del = []
            for t in b.get_tracks():
                tn = t.net.name if t.net else ""
                if tn not in ("/DRVOFF", "/DRV_NFAULT"):
                    continue
                if to_mm(t.width) > 0.155:
                    continue
                mx = (to_mm(t.start.x) + to_mm(t.end.x)) / 2.0
                my = (to_mm(t.start.y) + to_mm(t.end.y)) / 2.0
                if any(tn == hn and math.hypot(mx - hx_c, my - hy_c) < 1.5 for hn, hx_c, hy_c in hc_spots):
                    to_del.append(t)
            for v in b.get_vias():
                vn = v.net.name if v.net else ""
                if vn not in ("/DRVOFF", "/DRV_NFAULT"):
                    continue
                vx, vy = to_mm(v.position.x), to_mm(v.position.y)
                if any(vn == hn and math.hypot(vx - hx_c, vy - hy_c) < 1.5 for hn, hx_c, hy_c in hc_spots):
                    to_del.append(v)
            if to_del:
                b.remove_items(to_del)
                print(f"Removed {len(to_del)} items near hole_clearance spots for clean re-route")

        tracks = list(b.get_tracks())
        vias = list(b.get_vias())
        pads = list(b.get_pads())

        # Collect pad bounding boxes (x, y, hx, hy, net, layers_set)
        pad_info = []
        for p in pads:
            px, py = to_mm(p.position.x), to_mm(p.position.y)
            # Estimate pad half-size conservatively from padstack
            ps = p.padstack
            hx, hy = 0.45, 0.45
            try:
                sz = ps.copper_layers[0].size
                hx, hy = to_mm(sz.x) / 2.0, to_mm(sz.y) / 2.0
            except Exception:
                pass
            layers_set = set(ps.layers)
            nname = p.net.name if p.net else ""
            pad_info.append((px, py, hx, hy, nname, layers_set))

        # Spatial hash (2mm buckets) for O(1) clearance checks
        CELL = 2.0
        pad_grid = defaultdict(list)
        trk_grid = defaultdict(list)
        via_grid = defaultdict(list)

        def reg_pad(p_tuple):
            px, py, hx, hy, pnet, players = p_tuple
            for bx in range(int(math.floor((px - hx - 1.0) / CELL)), int(math.floor((px + hx + 1.0) / CELL)) + 1):
                for by in range(int(math.floor((py - hy - 1.0) / CELL)), int(math.floor((py + hy + 1.0) / CELL)) + 1):
                    pad_grid[(bx, by)].append(p_tuple)

        def reg_trk(t):
            sx, sy, ex, ey = to_mm(t.start.x), to_mm(t.start.y), to_mm(t.end.x), to_mm(t.end.y)
            tw = to_mm(t.width) / 2.0
            tn = t.net.name if t.net else ""
            t_tuple = (sx, sy, ex, ey, tw, t.layer, tn)
            x0, x1 = min(sx, ex) - 1.0, max(sx, ex) + 1.0
            y0, y1 = min(sy, ey) - 1.0, max(sy, ey) + 1.0
            for bx in range(int(math.floor(x0 / CELL)), int(math.floor(x1 / CELL)) + 1):
                for by in range(int(math.floor(y0 / CELL)), int(math.floor(y1 / CELL)) + 1):
                    trk_grid[(bx, by)].append(t_tuple)

        def reg_via(v):
            vx, vy = to_mm(v.position.x), to_mm(v.position.y)
            vr = to_mm(v.diameter) / 2.0
            vn = v.net.name if v.net else ""
            v_tuple = (vx, vy, vr, vn)
            for bx in range(int(math.floor((vx - 1.0) / CELL)), int(math.floor((vx + 1.0) / CELL)) + 1):
                for by in range(int(math.floor((vy - 1.0) / CELL)), int(math.floor((vy + 1.0) / CELL)) + 1):
                    via_grid[(bx, by)].append(v_tuple)

        for pt in pad_info:
            reg_pad(pt)
        for t in tracks:
            reg_trk(t)
        for v in vias:
            reg_via(v)

        def item_clear_track(x, y, r, layer_id, net_name):
            if abs(x) > 53.5 or abs(y) > 33.5:
                return False
            for mh_x in (-51.0, 51.0):
                for mh_y in (-31.0, 31.0):
                    if math.hypot(x - mh_x, y - mh_y) < 3.0:
                        return False
            bkey = (int(math.floor(x / CELL)), int(math.floor(y / CELL)))
            for px, py, hx, hy, pnet, players in pad_grid.get(bkey, ()):
                if pnet == net_name or layer_id not in players:
                    continue
                dx = max(0.0, abs(x - px) - hx)
                dy = max(0.0, abs(y - py) - hy)
                if math.hypot(dx, dy) < (r + CLR_MM):
                    return False
            for sx, sy, ex, ey, tw, tl, tn in trk_grid.get(bkey, ()):
                if tn == net_name or tl != layer_id:
                    continue
                if seg_pt_dist(x, y, sx, sy, ex, ey) < (r + tw + CLR_MM):
                    return False
            for vx, vy, vr, vn in via_grid.get(bkey, ()):
                if vn == net_name:
                    continue
                req_via = max(r + vr + CLR_MM, r + (VIA_DRILL_MM / 2.0) + HOLE_CLR_MM)
                if math.hypot(x - vx, y - vy) < req_via:
                    return False
            return True

        def via_clear(x, y, net_name):
            vr = VIA_D_MM / 2.0
            hr = VIA_DRILL_MM / 2.0
            if not (item_clear_track(x, y, vr, f_cu, net_name) and item_clear_track(x, y, vr, b_cu, net_name)):
                return False
            # Also enforce hole_clearance from this via's drill hole to other-net copper
            bkey = (int(math.floor(x / CELL)), int(math.floor(y / CELL)))
            for px, py, hx, hy, pnet, players in pad_grid.get(bkey, ()):
                if pnet == net_name:
                    continue
                if math.hypot(max(0.0, abs(x - px) - hx), max(0.0, abs(y - py) - hy)) < (hr + HOLE_CLR_MM):
                    return False
            for sx, sy, ex, ey, tw, tl, tn in trk_grid.get(bkey, ()):
                if tn == net_name:
                    continue
                if seg_pt_dist(x, y, sx, sy, ex, ey) < (hr + tw + HOLE_CLR_MM):
                    return False
            return True

        # 1. Fix any /GND or /+3V3 unconnected track/via items by adding a clear stitching via
        for line in unconn_lines:
            for pnet in ("/GND", "/+3V3"):
                if f"[{pnet}]" not in line:
                    continue
                # Extract coordinate "(x, y) mm:"
                try:
                    coord_str = line.split(" at (")[1].split(") mm:")[0]
                    ux, uy = [float(c.strip()) for c in coord_str.split(",")]
                except Exception:
                    continue
                # Find nearest track of pnet within 3mm
                best_t = None
                best_d = 999.0
                for t in tracks:
                    if not t.net or t.net.name != pnet:
                        continue
                    d = seg_pt_dist(ux, uy, to_mm(t.start.x), to_mm(t.start.y), to_mm(t.end.x), to_mm(t.end.y))
                    if d < best_d:
                        best_d = d
                        best_t = t
                if best_t and best_d < 3.0:
                    sx, sy = to_mm(best_t.start.x), to_mm(best_t.start.y)
                    ex, ey = to_mm(best_t.end.x), to_mm(best_t.end.y)
                    placed = False
                    for ax, ay in ((ex, ey), (sx, sy)):
                        if placed:
                            break
                        for rad in (1.2, 1.6, 2.0, 2.5, 3.0, 3.5):
                            if placed:
                                break
                            for ang in range(0, 360, 30):
                                vx = ax + rad * math.cos(math.radians(ang))
                                vy = ay + rad * math.sin(math.radians(ang))
                                if via_clear(vx, vy, pnet) and item_clear_track((ax + vx) / 2, (ay + vy) / 2, 0.08, f_cu, pnet):
                                    new_items = []
                                    if rad > 0.05:
                                        nt = Track()
                                        nt.start = Vector2.from_xy(from_mm(ax), from_mm(ay))
                                        nt.end = Vector2.from_xy(from_mm(vx), from_mm(vy))
                                        nt.width = from_mm(0.16)
                                        nt.layer = f_cu
                                        nt.net = nets_by_name[pnet]
                                        new_items.append(nt)
                                        tracks.append(nt)
                                        reg_trk(nt)
                                    nv = Via()
                                    nv.position = Vector2.from_xy(from_mm(vx), from_mm(vy))
                                    nv.diameter = from_mm(VIA_D_MM)
                                    nv.drill_diameter = from_mm(VIA_DRILL_MM)
                                    nv.net = nets_by_name[pnet]
                                    new_items.append(nv)
                                    vias.append(nv)
                                    reg_via(nv)
                                    b.create_items(new_items)
                                    print(f"Stitched {pnet} via at ({vx:.2f}, {vy:.2f}) from ({ax:.2f}, {ay:.2f})")
                                    placed = True
                                    break

        # 2. Identify remaining signal nets with unconnected items
        target_nets = []
        for line in unconn_lines:
            if "[" in line and "]" in line:
                n = line.split("[")[1].split("]")[0]
                if n not in ("/GND", "/+3V3") and n not in target_nets:
                    target_nets.append(n)
        print("Target signal nets to finish:", target_nets)

        for nname in target_nets:
            net_obj = nets_by_name.get(nname)
            if not net_obj:
                continue

            # Build islands of (pts_on_layer) for this net
            def get_islands():
                nodes = []  # (x, y, layer_id, item_idx)
                adj = defaultdict(set)
                net_tracks = [t for t in tracks if t.net and t.net.name == nname]
                net_vias = [v for v in vias if v.net and v.net.name == nname]
                net_pads = [(px, py, players) for (px, py, hx, hy, pn, players) in pad_info if pn == nname]

                items = []  # ('P', x, y, layers), ('T', sx, sy, ex, ey, layer), ('V', x, y)
                for px, py, players in net_pads:
                    items.append(("P", px, py, players))
                for t in net_tracks:
                    items.append(("T", to_mm(t.start.x), to_mm(t.start.y), to_mm(t.end.x), to_mm(t.end.y), t.layer))
                for v in net_vias:
                    items.append(("V", to_mm(v.position.x), to_mm(v.position.y)))

                parent = list(range(len(items)))
                def find(i):
                    while parent[i] != i:
                        parent[i] = parent[parent[i]]
                        i = parent[i]
                    return i
                def union(i, j):
                    ri, rj = find(i), find(j)
                    if ri != rj:
                        parent[ri] = rj

                def item_pts(it):
                    if it[0] == "P":
                        return [(it[1], it[2], l) for l in (f_cu, b_cu, in2_cu) if l in it[3]]
                    if it[0] == "T":
                        return [(it[1], it[2], it[5]), (it[3], it[4], it[5])]
                    return [(it[1], it[2], f_cu), (it[1], it[2], b_cu), (it[1], it[2], in2_cu)]

                for i in range(len(items)):
                    for j in range(i + 1, len(items)):
                        # Check if they touch
                        it_i, it_j = items[i], items[j]
                        touch = False
                        for x1, y1, l1 in item_pts(it_i):
                            if it_j[0] == "T" and it_j[5] == l1:
                                if seg_pt_dist(x1, y1, it_j[1], it_j[2], it_j[3], it_j[4]) < 0.15:
                                    touch = True
                                    break
                            for x2, y2, l2 in item_pts(it_j):
                                if l1 == l2 and math.hypot(x1 - x2, y1 - y2) < 0.25:
                                    touch = True
                                    break
                            if touch:
                                break
                        if not touch and it_i[0] == "T":
                            for x2, y2, l2 in item_pts(it_j):
                                if it_i[5] == l2 and seg_pt_dist(x2, y2, it_i[1], it_i[2], it_i[3], it_i[4]) < 0.15:
                                    touch = True
                                    break
                        if touch:
                            union(i, j)

                groups = defaultdict(list)
                for i, it in enumerate(items):
                    for pt in item_pts(it):
                        groups[find(i)].append(pt)
                return list(groups.values())

            for _ in range(10):
                islands = get_islands()
                if len(islands) <= 1:
                    print(f"  {nname}: 1 island (fully connected!)")
                    break
                print(f"  {nname}: {len(islands)} islands, routing bridge...")
                # Pick closest pair of points; search from smaller island outward
                src_pts = islands[0]
                dst_pts = [pt for isl in islands[1:] for pt in isl]
                if len(src_pts) > len(dst_pts):
                    src_pts, dst_pts = dst_pts, src_pts
                best_pair = min(
                    ((math.hypot(s[0] - d[0], s[1] - d[1]), s, d) for s in src_pts for d in dst_pts),
                    key=lambda x: x[0],
                )
                _, s_pt, d_pt = best_pair

                # Full-board bounding box so wide detours always succeed
                ix0, iy0 = 0, 0
                ix1, iy1 = NX - 1, NY - 1

                # Precompute blocked cells lazily
                cache = {}
                def is_free(ix, iy, lid):
                    if ix < ix0 or ix > ix1 or iy < iy0 or iy > iy1:
                        return False
                    k = (ix, iy, lid)
                    if k not in cache:
                        gx, gy = g2mm(ix, iy)
                        cache[k] = item_clear_track(gx, gy, W_MM / 2.0, lid, nname)
                    return cache[k]

                vcache = {}
                def is_via_free(ix, iy):
                    k = (ix, iy)
                    if k not in vcache:
                        gx, gy = g2mm(ix, iy)
                        vcache[k] = via_clear(gx, gy, nname)
                    return vcache[k]

                # Seed A* from all points in src_pts that have a clear grid neighbor
                gx_d, gy_d = mm2g(d_pt[0], d_pt[1])
                def run_astar(allow_in2):
                    pq = []
                    g_score = {}
                    parent_map = {}
                    start_anchor = {}
                    valid_layers = (f_cu, b_cu, in2_cu) if allow_in2 else (f_cu, b_cu)

                    for sx, sy, sl in src_pts:
                        if sl not in valid_layers:
                            continue
                        six, siy = mm2g(sx, sy)
                        for ox in range(-2, 3):
                            for oy in range(-2, 3):
                                nx, ny = six + ox, siy + oy
                                if is_free(nx, ny, sl):
                                    st = (nx, ny, sl)
                                    if st not in g_score:
                                        g_score[st] = math.hypot(ox, oy) * GRID
                                        parent_map[st] = None
                                        start_anchor[st] = (sx, sy, sl)
                                        h = 1.8 * math.hypot(nx - gx_d, ny - gy_d) * GRID
                                        heapq.heappush(pq, (g_score[st] + h, st))

                    targets = {}
                    for dx_p, dy_p, dl in dst_pts:
                        if dl not in valid_layers:
                            continue
                        dix, diy = mm2g(dx_p, dy_p)
                        for ox in range(-2, 3):
                            for oy in range(-2, 3):
                                tx, ty = dix + ox, diy + oy
                                if is_free(tx, ty, dl):
                                    targets[(tx, ty, dl)] = (dx_p, dy_p, dl)

                    found_node = None
                    steps = 0
                    while pq and steps < 800_000:
                        steps += 1
                        _, cur = heapq.heappop(pq)
                        if cur in targets:
                            found_node = cur
                            break
                        cx, cy, cl = cur
                        cg = g_score[cur]
                        step_mult = 2.5 if cl == in2_cu else 1.0
                        for dx_i, dy_i, cost_m in DIRS:
                            nx, ny = cx + dx_i, cy + dy_i
                            if not is_free(nx, ny, cl):
                                continue
                            nxt = (nx, ny, cl)
                            ng = cg + cost_m * GRID * step_mult
                            if ng < g_score.get(nxt, 1e9):
                                g_score[nxt] = ng
                                parent_map[nxt] = cur
                                h = 1.8 * math.hypot(nx - gx_d, ny - gy_d) * GRID
                                heapq.heappush(pq, (ng + h, nxt))
                        if is_via_free(cx, cy):
                            for other_l in valid_layers:
                                if other_l == cl:
                                    continue
                                nxt = (cx, cy, other_l)
                                ng = cg + (2.5 if other_l == in2_cu else 1.5)
                                if ng < g_score.get(nxt, 1e9):
                                    g_score[nxt] = ng
                                    parent_map[nxt] = cur
                                    h = 1.8 * math.hypot(cx - gx_d, cy - gy_d) * GRID
                                    heapq.heappush(pq, (ng + h, nxt))
                    return found_node, parent_map, start_anchor, targets, steps

                found, parent_map, start_anchor, targets, steps = run_astar(False)
                if not found:
                    found, parent_map, start_anchor, targets, steps = run_astar(True)

                if not found:
                    print(f"    FAILED A* for {nname} after {steps} steps (src={len(src_pts)}, dst={len(dst_pts)}, targets={len(targets)})")
                    break

                # Reconstruct path
                path = []
                cur = found
                while cur is not None:
                    path.append(cur)
                    cur = parent_map[cur]
                path.reverse()
                s_anc = start_anchor[path[0]]
                d_anc = targets[path[-1]]

                new_items = []
                def add_t(p1, p2, lid):
                    if math.hypot(p1[0] - p2[0], p1[1] - p2[1]) < 0.01:
                        return
                    nt = Track()
                    nt.start = Vector2.from_xy(from_mm(p1[0]), from_mm(p1[1]))
                    nt.end = Vector2.from_xy(from_mm(p2[0]), from_mm(p2[1]))
                    nt.width = from_mm(W_MM)
                    nt.layer = lid
                    nt.net = net_obj
                    new_items.append(nt)
                    tracks.append(nt)
                    reg_trk(nt)

                p_start = g2mm(path[0][0], path[0][1])
                add_t((s_anc[0], s_anc[1]), p_start, s_anc[2])
                for a, b_node in zip(path, path[1:]):
                    pa = g2mm(a[0], a[1])
                    pb = g2mm(b_node[0], b_node[1])
                    if a[2] != b_node[2]:
                        nv = Via()
                        nv.position = Vector2.from_xy(from_mm(pa[0]), from_mm(pa[1]))
                        nv.diameter = from_mm(VIA_D_MM)
                        nv.drill_diameter = from_mm(VIA_DRILL_MM)
                        nv.net = net_obj
                        new_items.append(nv)
                        vias.append(nv)
                        reg_via(nv)
                    else:
                        add_t(pa, pb, a[2])
                p_end = g2mm(path[-1][0], path[-1][1])
                add_t(p_end, (d_anc[0], d_anc[1]), d_anc[2])
                b.create_items(new_items)
                print(f"    Routed {nname} bridge in {steps} steps ({len(new_items)} items)")

        b.refill_zones()

    drc1 = kicad_pcb.drc(BOARD)
    lines1 = [l for l in drc1.human_lines() if l.startswith("error:")]
    print(f"Final DRC ok={drc1.ok}, error_lines={len(lines1)}")
    for l in lines1[:30]:
        print(" ", l)


if __name__ == "__main__":
    main()
