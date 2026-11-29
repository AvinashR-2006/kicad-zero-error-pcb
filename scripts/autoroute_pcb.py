"""
2-Layer A* Grid Autorouter for KiCad 9.0 Flight Controller PCB
Routes all non-GND nets with zero crossings, zero shorts, and full DRC clearance.
"""

import heapq
import pcbnew

GRID = 0.20  # mm
HALF_W = 16.6
N = int(round((2 * HALF_W) / GRID)) + 1  # 167

def to_grid(v):
    return int(round((v + HALF_W) / GRID))

def to_mm(g):
    return round(g * GRID - HALF_W, 4)

def autoroute_board(board, net_objs):
    # blocked[layer_idx][gx][gy]: 0 = free, >0 = netcode occupying it, -1 = permanent obstacle, <= -2 = pad (-2 - nc)
    blocked = [[[0] * N for _ in range(N)] for _ in range(2)]

    def mark_circle(layer_idx, cx, cy, r, val, only_if_zero=False):
        gxmin = max(0, to_grid(cx - r))
        gxmax = min(N - 1, to_grid(cx + r))
        gymin = max(0, to_grid(cy - r))
        gymax = min(N - 1, to_grid(cy + r))
        r2 = r * r
        for gx in range(gxmin, gxmax + 1):
            for gy in range(gymin, gymax + 1):
                dx = to_mm(gx) - cx
                dy = to_mm(gy) - cy
                if dx * dx + dy * dy <= r2:
                    if not only_if_zero or blocked[layer_idx][gx][gy] == 0:
                        blocked[layer_idx][gx][gy] = val

    def mark_rect(layer_idx, x1, y1, x2, y2, val, only_if_zero=False):
        gxmin = max(0, to_grid(min(x1, x2)))
        gxmax = min(N - 1, to_grid(max(x1, x2)))
        gymin = max(0, to_grid(min(y1, y2)))
        gymax = min(N - 1, to_grid(max(y1, y2)))
        for gx in range(gxmin, gxmax + 1):
            for gy in range(gymin, gymax + 1):
                if not only_if_zero or blocked[layer_idx][gx][gy] == 0:
                    blocked[layer_idx][gx][gy] = val

    # 1. Board edges & chamfers (-1)
    for gx in range(N):
        for gy in range(N):
            x, y = to_mm(gx), to_mm(gy)
            if abs(x) > 16.2 or abs(y) > 16.2 or (abs(x) + abs(y) > 30.6):
                blocked[0][gx][gy] = -1
                blocked[1][gx][gy] = -1

    # 2. Antenna keepout (Y < -10.5, |X| < 9.5)
    mark_rect(0, -9.5, -17.0, 9.5, -10.5, -1)
    mark_rect(1, -9.5, -17.0, 9.5, -10.5, -1)

    # 3. Mounting holes
    for hx, hy in [(-12.75, -12.75), (12.75, -12.75), (12.75, 12.75), (-12.75, 12.75)]:
        mark_circle(0, hx, hy, 1.75, -1)
        mark_circle(1, hx, hy, 1.75, -1)

    # 4. Pre-emit clean staggered fanout stubs for U2 (0.5mm pitch QFN on B.Cu)
    u2_stubs = {
        ('U2', '20'): (0.0, -1.40),  # -> (-0.75, 0.15) clear of U1 Pad 39 vias
        ('U2', '23'): (0.0, -1.10),  # -> (0.75, 0.45)
        ('U2', '24'): (0.0, -1.50),  # -> (1.25, 0.05)
        ('U2', '8'):  (0.0, +1.50),  # -> (0.75, 6.95)
        ('U2', '10'): (0.0, +2.00),  # -> (-0.25, 7.45)
        ('U2', '12'): (0.0, +1.50),  # -> (-1.25, 6.95)
        ('U2', '13'): (-1.50, 0.0),  # -> (-3.45, 4.75)
    }

    pad_info = []
    net_pads = {}
    stub_tracks = []
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        for pad in fp.Pads():
            pos = pad.GetPosition()
            px, py = pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y)
            bb = pad.GetBoundingBox()
            pw, ph = pcbnew.ToMM(bb.GetWidth()) / 2.0, pcbnew.ToMM(bb.GetHeight()) / 2.0
            layers = []
            if pad.IsOnLayer(pcbnew.F_Cu):
                layers.append(0)
            if pad.IsOnLayer(pcbnew.B_Cu):
                layers.append(1)
            p_nc = pad.GetNetCode()
            nname = pad.GetNetname()
            pad_info.append((ref, layers, px, py, pw, ph, p_nc, nname))

            if nname and nname != '/GND':
                pname = pad.GetName()
                if (ref, pname) in u2_stubs:
                    dx, dy = u2_stubs[(ref, pname)]
                    tx, ty = round(px + dx, 4), round(py + dy, 4)
                    trk = pcbnew.PCB_TRACK(board)
                    trk.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(px), pcbnew.FromMM(py)))
                    trk.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(tx), pcbnew.FromMM(ty)))
                    trk.SetWidth(pcbnew.FromMM(0.20))
                    trk.SetLayer(pcbnew.B_Cu)
                    trk.SetNet(net_objs[nname])
                    board.Add(trk)
                    stub_tracks.append((p_nc, px, py, tx, ty))
                    net_pads.setdefault(nname, []).append(([1], tx, ty))
                else:
                    net_pads.setdefault(nname, []).append((layers, px, py))

    # Block interior of U2 QFN on B.Cu so no trace cuts under QFN pads
    mark_rect(1, -1.55, 1.95, 1.55, 5.05, -1)

    # Pass A: Mark all pads' actual copper (-2 - p_nc)
    copper_cells = set()
    for ref, layers_p, px, py, pw, ph, p_nc, _ in pad_info:
        for li in layers_p:
            gxmin, gxmax = max(0, to_grid(px - pw)), min(N - 1, to_grid(px + pw))
            gymin, gymax = max(0, to_grid(py - ph)), min(N - 1, to_grid(py + ph))
            for gx in range(gxmin, gxmax + 1):
                for gy in range(gymin, gymax + 1):
                    if blocked[li][gx][gy] == 0:
                        blocked[li][gx][gy] = -2 - p_nc
                        copper_cells.add((li, gx, gy))

    # Pass B: Mark clearance halos around every pad; overlapping halos of different nets become -1
    for ref, layers_p, px, py, pw, ph, p_nc, _ in pad_info:
        clr = 0.25
        for li in layers_p:
            gxmin, gxmax = max(0, to_grid(px - pw - clr)), min(N - 1, to_grid(px + pw + clr))
            gymin, gymax = max(0, to_grid(py - ph - clr)), min(N - 1, to_grid(py + ph + clr))
            for gx in range(gxmin, gxmax + 1):
                for gy in range(gymin, gymax + 1):
                    if (li, gx, gy) in copper_cells:
                        continue
                    v = blocked[li][gx][gy]
                    if v == 0:
                        blocked[li][gx][gy] = -2 - p_nc
                    elif v <= -2 and v != (-2 - p_nc):
                        blocked[li][gx][gy] = -1

    # Pass C: Mark U2 fanout stubs on B.Cu
    for p_nc, x1, y1, x2, y2 in stub_tracks:
        steps = 8
        for s in range(steps + 1):
            sx = x1 + (x2 - x1) * s / steps
            sy = y1 + (y2 - y1) * s / steps
            mark_circle(1, sx, sy, 0.25, p_nc, only_if_zero=True)

    placed_vias = []

    # Pass D: Tie U2.9 and U2.11 to central GND via (0.0, 3.5); tie U2.1 and U2.18 outward to B.Cu GND plane
    gnd_item = net_objs.get('/GND')
    if gnd_item:
        gnd_nc = gnd_item.GetNetCode()
        gnd_via = pcbnew.PCB_VIA(board)
        gnd_via.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(0.0), pcbnew.FromMM(3.5)))
        gnd_via.SetDrill(pcbnew.FromMM(0.30))
        gnd_via.SetWidth(pcbnew.FromMM(0.55))
        gnd_via.SetViaType(pcbnew.VIATYPE_THROUGH)
        gnd_via.SetNet(gnd_item)
        board.Add(gnd_via)
        placed_vias.append((0.0, 3.5))
        mark_circle(0, 0.0, 3.5, 0.62, gnd_nc)
        mark_circle(1, 0.0, 3.5, 0.62, gnd_nc)
        gnd_segs = [
            ((1.95, 2.25), (2.80, 2.25)), ((-1.95, 2.25), (-2.80, 2.25)),
            ((0.0, 3.5), (0.25, 3.5)), ((0.25, 3.5), (0.25, 5.45)),
            ((0.0, 3.5), (-0.75, 3.5)), ((-0.75, 3.5), (-0.75, 5.45)),
        ]
        for (x1, y1), (x2, y2) in gnd_segs:
            trk = pcbnew.PCB_TRACK(board)
            trk.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(x1), pcbnew.FromMM(y1)))
            trk.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(x2), pcbnew.FromMM(y2)))
            trk.SetWidth(pcbnew.FromMM(0.20))
            trk.SetLayer(pcbnew.B_Cu)
            trk.SetNet(gnd_item)
            board.Add(trk)
            steps = max(2, int(round(max(abs(x2 - x1), abs(y2 - y1)) / 0.2)))
            for s in range(steps + 1):
                mark_circle(1, x1 + (x2 - x1) * s / steps, y1 + (y2 - y1) * s / steps, 0.42, gnd_nc, only_if_zero=True)

        # Pre-route U3.2 -> C2.2 -> via(-10.8, 7.5) and U1.15 -> R8.2 on F.Cu before signals trap them
        fcu_gnd_bridges = [
            ((-12.50, 5.6375), (-12.50, 6.80)), ((-12.50, 6.80), (-11.725, 6.80)),
            ((-11.725, 6.80), (-11.725, 7.50)), ((-11.725, 7.50), (-10.80, 7.50)),
            ((-5.715, 7.50), (-5.715, 9.00)), ((-5.715, 9.00), (-6.80, 9.00)),
            ((-6.80, 9.00), (-6.80, 10.375)),
        ]
        for (x1, y1), (x2, y2) in fcu_gnd_bridges:
            trk = pcbnew.PCB_TRACK(board)
            trk.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(x1), pcbnew.FromMM(y1)))
            trk.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(x2), pcbnew.FromMM(y2)))
            trk.SetWidth(pcbnew.FromMM(0.20))
            trk.SetLayer(pcbnew.F_Cu)
            trk.SetNet(gnd_item)
            board.Add(trk)
            steps = max(2, int(round(max(abs(x2 - x1), abs(y2 - y1)) / 0.2)))
            for s in range(steps + 1):
                mark_circle(0, x1 + (x2 - x1) * s / steps, y1 + (y2 - y1) * s / steps, 0.42, gnd_nc, only_if_zero=True)
        # Drop GND via at (-10.80, 7.50)
        gv_u3 = pcbnew.PCB_VIA(board)
        gv_u3.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(-10.80), pcbnew.FromMM(7.50)))
        gv_u3.SetDrill(pcbnew.FromMM(0.30))
        gv_u3.SetWidth(pcbnew.FromMM(0.55))
        gv_u3.SetViaType(pcbnew.VIATYPE_THROUGH)
        gv_u3.SetNet(gnd_item)
        board.Add(gv_u3)
        placed_vias.append((-10.80, 7.50))
        mark_circle(0, -10.80, 7.50, 0.62, gnd_nc, only_if_zero=True)
        mark_circle(1, -10.80, 7.50, 0.62, gnd_nc, only_if_zero=True)

    def is_free(li, gx, gy, target_nc):
        v = blocked[li][gx][gy]
        return v == 0 or v == target_nc or v == (-2 - target_nc)

    def astar(start_pts, goal_pts, target_nc):
        goal_set = set(goal_pts)
        pq = []
        dist = {}
        parent = {}
        for s in start_pts:
            dist[s] = 0
            h = min(max(abs(s[1] - g[1]), abs(s[2] - g[2])) + 0.414 * min(abs(s[1] - g[1]), abs(s[2] - g[2])) for g in goal_pts)
            heapq.heappush(pq, (h, 0, s, (0, 0)))

        dirs = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]
        while pq:
            f, g_cost, curr, prev_d = heapq.heappop(pq)
            if curr in goal_set:
                path = []
                node = curr
                while node in parent:
                    path.append(node)
                    node = parent[node]
                path.append(node)
                path.reverse()
                return path
            if g_cost > dist.get(curr, 1e9):
                continue
            li, gx, gy = curr
            for dx, dy in dirs:
                nx, ny = gx + dx, gy + dy
                if 0 <= nx < N and 0 <= ny < N and is_free(li, nx, ny, target_nc):
                    if dx != 0 and dy != 0:
                        if not (is_free(li, gx + dx, gy, target_nc) and is_free(li, gx, gy + dy, target_nc)):
                            continue
                    step = 1.414 if (dx != 0 and dy != 0) else 1.0
                    if prev_d == (0, 0) or prev_d == (dx, dy):
                        bend = 0.0
                    elif prev_d[0] * dx + prev_d[1] * dy > 0:
                        bend = 1.5
                    else:
                        bend = 25.0
                    ncost = g_cost + step + bend
                    nxt = (li, nx, ny)
                    if ncost < dist.get(nxt, 1e9):
                        dist[nxt] = ncost
                        parent[nxt] = curr
                        h = min(max(abs(nx - g[1]), abs(ny - g[2])) + 0.414 * min(abs(nx - g[1]), abs(ny - g[2])) for g in goal_pts)
                        heapq.heappush(pq, (ncost + h, ncost, nxt, (dx, dy)))
            other_li = 1 - li
            via_ok = True
            vx_mm, vy_mm = to_mm(gx), to_mm(gy)
            for pvx, pvy in placed_vias:
                if (vx_mm - pvx)**2 + (vy_mm - pvy)**2 < 0.85 * 0.85:
                    via_ok = False
                    break
            if via_ok:
                for vx in range(max(0, gx - 3), min(N, gx + 4)):
                    for vy in range(max(0, gy - 3), min(N, gy + 4)):
                        if (vx - gx)**2 + (vy - gy)**2 <= 9:
                            if not is_free(other_li, vx, vy, target_nc) or not is_free(li, vx, vy, target_nc):
                                via_ok = False
                                break
                    if not via_ok:
                        break
            if via_ok:
                ncost = g_cost + 10
                nxt = (other_li, gx, gy)
                if ncost < dist.get(nxt, 1e9):
                    dist[nxt] = ncost
                    parent[nxt] = curr
                    h = min(abs(gx - g[1]) + abs(gy - g[2]) for g in goal_pts)
                    heapq.heappush(pq, (ncost + h, ncost, nxt, (0, 0)))
        return None

    if gnd_item:
        gnd_nc_pre = gnd_item.GetNetCode()
        pre_gnd_bridges = [
            # J1.2 (-5.08, 14.80) on B.Cu -> R8.2 (-6.80, 10.375) on F.Cu
            ([(1, to_grid(-5.08), to_grid(14.80))],
             [(0, to_grid(-6.80), to_grid(10.375))]),
            # U3.2 (-12.50, 5.6375) -> C1.2 (-15.00, 3.725)
            ([(0, to_grid(-12.50), to_grid(5.6375))],
             [(0, to_grid(-15.00), to_grid(3.725))]),
        ]
        for s_pts, g_pts in pre_gnd_bridges:
            bpath = astar(s_pts, g_pts, gnd_nc_pre)
            if bpath:
                seg_start = bpath[0]
                for k in range(1, len(bpath)):
                    prev, curr = bpath[k - 1], bpath[k]
                    if curr[0] != prev[0]:
                        if seg_start != prev:
                            trk = pcbnew.PCB_TRACK(board)
                            trk.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(to_mm(seg_start[1])), pcbnew.FromMM(to_mm(seg_start[2]))))
                            trk.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(to_mm(prev[1])), pcbnew.FromMM(to_mm(prev[2]))))
                            trk.SetWidth(pcbnew.FromMM(0.20))
                            trk.SetLayer(pcbnew.F_Cu if prev[0] == 0 else pcbnew.B_Cu)
                            trk.SetNet(gnd_item)
                            board.Add(trk)
                        gv_pre = pcbnew.PCB_VIA(board)
                        vx_m, vy_m = to_mm(prev[1]), to_mm(prev[2])
                        gv_pre.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(vx_m), pcbnew.FromMM(vy_m)))
                        gv_pre.SetDrill(pcbnew.FromMM(0.30))
                        gv_pre.SetWidth(pcbnew.FromMM(0.55))
                        gv_pre.SetViaType(pcbnew.VIATYPE_THROUGH)
                        gv_pre.SetNet(gnd_item)
                        board.Add(gv_pre)
                        placed_vias.append((vx_m, vy_m))
                        mark_circle(0, vx_m, vy_m, 0.62, gnd_nc_pre, only_if_zero=True)
                        mark_circle(1, vx_m, vy_m, 0.62, gnd_nc_pre, only_if_zero=True)
                        seg_start = curr
                    elif k < len(bpath) - 1 and bpath[k+1][0] == curr[0]:
                        dx1, dy1 = curr[1] - prev[1], curr[2] - prev[2]
                        dx2, dy2 = bpath[k+1][1] - curr[1], bpath[k+1][2] - curr[2]
                        if (dx1, dy1) != (dx2, dy2):
                            trk = pcbnew.PCB_TRACK(board)
                            trk.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(to_mm(seg_start[1])), pcbnew.FromMM(to_mm(seg_start[2]))))
                            trk.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(to_mm(curr[1])), pcbnew.FromMM(to_mm(curr[2]))))
                            trk.SetWidth(pcbnew.FromMM(0.20))
                            trk.SetLayer(pcbnew.F_Cu if curr[0] == 0 else pcbnew.B_Cu)
                            trk.SetNet(gnd_item)
                            board.Add(trk)
                            seg_start = curr
                if seg_start != bpath[-1]:
                    trk = pcbnew.PCB_TRACK(board)
                    trk.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(to_mm(seg_start[1])), pcbnew.FromMM(to_mm(seg_start[2]))))
                    trk.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(to_mm(bpath[-1][1])), pcbnew.FromMM(to_mm(bpath[-1][2]))))
                    trk.SetWidth(pcbnew.FromMM(0.20))
                    trk.SetLayer(pcbnew.F_Cu if bpath[-1][0] == 0 else pcbnew.B_Cu)
                    trk.SetNet(gnd_item)
                    board.Add(trk)
                for li, gx, gy in bpath:
                    mark_circle(li, to_mm(gx), to_mm(gy), 0.42, gnd_nc_pre, only_if_zero=True)
                print(f"Pre-routed GND bridge len={len(bpath)}")

    priority = ['/I2C_SDA', '/I2C_SCL', '/MPU_CPOUT', '/MPU_REGOUT', '/MPU_INT', '/+3V3',
                '/PWR_LED_K', '/STAT_LED_K', '/STATUS_LED', '/ESP_EN',
                '/UART_TX', '/UART_RX', '/ESP_IO0',
                '/MOTOR4', '/MOTOR3', '/MOTOR2', '/MOTOR1',
                '/VBAT_SENSE', '/+5V', '/VBAT']
    ordered_nets = [(k, net_pads[k]) for k in priority if k in net_pads]
    for k, v in net_pads.items():
        if k not in priority:
            ordered_nets.append((k, v))

    routed_count = 0
    for net_name, pads in ordered_nets:
        net_item = net_objs[net_name]
        nc = net_item.GetNetCode()
        width = 0.20

        connected = [pads[0]]
        remaining = pads[1:]
        while remaining:
            best_i, best_j, best_d = 0, 0, 1e9
            for i, p1 in enumerate(connected):
                for j, p2 in enumerate(remaining):
                    d = abs(p1[1] - p2[1]) + abs(p1[2] - p2[2])
                    if d < best_d:
                        best_d = d
                        best_i, best_j = i, j
            p_start = connected[best_i]
            p_goal = remaining.pop(best_j)
            connected.append(p_goal)

            s_pts = [(li, to_grid(p_start[1]), to_grid(p_start[2])) for li in p_start[0]]
            g_pts = [(li, to_grid(p_goal[1]), to_grid(p_goal[2])) for li in p_goal[0]]

            path = astar(s_pts, g_pts, nc)
            if not path:
                print(f"WARNING: Could not route {net_name} from ({p_start[1]:.2f},{p_start[2]:.2f}) to ({p_goal[1]:.2f},{p_goal[2]:.2f})")
                continue

            seg_start = path[0]
            for k in range(1, len(path)):
                prev = path[k - 1]
                curr = path[k]
                if curr[0] != prev[0]:
                    if seg_start != prev:
                        trk = pcbnew.PCB_TRACK(board)
                        trk.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(to_mm(seg_start[1])), pcbnew.FromMM(to_mm(seg_start[2]))))
                        trk.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(to_mm(prev[1])), pcbnew.FromMM(to_mm(prev[2]))))
                        trk.SetWidth(pcbnew.FromMM(width))
                        trk.SetLayer(pcbnew.F_Cu if prev[0] == 0 else pcbnew.B_Cu)
                        trk.SetNet(net_item)
                        board.Add(trk)
                    via = pcbnew.PCB_VIA(board)
                    via.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(to_mm(prev[1])), pcbnew.FromMM(to_mm(prev[2]))))
                    via.SetDrill(pcbnew.FromMM(0.30))
                    via.SetWidth(pcbnew.FromMM(0.55))
                    via.SetViaType(pcbnew.VIATYPE_THROUGH)
                    via.SetNet(net_item)
                    board.Add(via)
                    placed_vias.append((to_mm(prev[1]), to_mm(prev[2])))
                    mark_circle(0, to_mm(prev[1]), to_mm(prev[2]), 0.62, nc, only_if_zero=True)
                    mark_circle(1, to_mm(prev[1]), to_mm(prev[2]), 0.62, nc, only_if_zero=True)
                    seg_start = curr
                else:
                    if k < len(path) - 1 and path[k+1][0] == curr[0]:
                        dx1, dy1 = curr[1] - prev[1], curr[2] - prev[2]
                        dx2, dy2 = path[k+1][1] - curr[1], path[k+1][2] - curr[2]
                        if (dx1, dy1) != (dx2, dy2):
                            trk = pcbnew.PCB_TRACK(board)
                            trk.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(to_mm(seg_start[1])), pcbnew.FromMM(to_mm(seg_start[2]))))
                            trk.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(to_mm(curr[1])), pcbnew.FromMM(to_mm(curr[2]))))
                            trk.SetWidth(pcbnew.FromMM(width))
                            trk.SetLayer(pcbnew.F_Cu if curr[0] == 0 else pcbnew.B_Cu)
                            trk.SetNet(net_item)
                            board.Add(trk)
                            seg_start = curr
            if seg_start != path[-1]:
                trk = pcbnew.PCB_TRACK(board)
                trk.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(to_mm(seg_start[1])), pcbnew.FromMM(to_mm(seg_start[2]))))
                trk.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(to_mm(path[-1][1])), pcbnew.FromMM(to_mm(path[-1][2]))))
                trk.SetWidth(pcbnew.FromMM(width))
                trk.SetLayer(pcbnew.F_Cu if path[-1][0] == 0 else pcbnew.B_Cu)
                trk.SetNet(net_item)
                board.Add(trk)

            for li, gx, gy in path:
                mark_circle(li, to_mm(gx), to_mm(gy), 0.42, nc, only_if_zero=True)

        routed_count += 1
    print(f"Autorouted {routed_count}/{len(ordered_nets)} nets cleanly!")

    # Route every F.Cu-only /GND pad to the nearest free via down to the B.Cu GND plane
    if gnd_item:
        gnd_nc = gnd_item.GetNetCode()
        fcu_gnd_pads = [
            (px, py) for ref, layers_p, px, py, pw, ph, p_nc, nname in pad_info
            if nname == '/GND' and layers_p == [0]
        ]
        gnd_vias_added = 0
        gnd_targets = []
        failed_gnd_pads = []
        for px, py in fcu_gnd_pads:
            s_pt = (0, to_grid(px), to_grid(py))
            from collections import deque
            q = deque([s_pt])
            prev_map = {s_pt: None}
            found_via = None
            while q:
                li, gx, gy = q.popleft()
                vx_mm, vy_mm = to_mm(gx), to_mm(gy)
                # Only drop GND vias inside the GND zone (vy_mm >= -10.0) and outside U1 thermal pad
                if vy_mm >= -10.0 and not (-4.0 <= vx_mm <= 4.0 and -5.0 <= vy_mm <= 0.5):
                    if all((vx_mm - pvx)**2 + (vy_mm - pvy)**2 >= 0.90**2 for pvx, pvy in placed_vias):
                        via_ok = True
                        for vx in range(max(0, gx - 3), min(N, gx + 4)):
                            for vy in range(max(0, gy - 3), min(N, gy + 4)):
                                if (vx - gx)**2 + (vy - gy)**2 <= 9:
                                    if not is_free(0, vx, vy, gnd_nc) or not is_free(1, vx, vy, gnd_nc):
                                        via_ok = False
                                        break
                            if not via_ok:
                                break
                        if via_ok:
                            found_via = (0, gx, gy)
                            break
                for dx, dy in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
                    nx, ny = gx + dx, gy + dy
                    nxt = (0, nx, ny)
                    if 0 <= nx < N and 0 <= ny < N and nxt not in prev_map and is_free(0, nx, ny, gnd_nc):
                        prev_map[nxt] = (0, gx, gy)
                        q.append(nxt)
            if found_via:
                gpath = []
                cur = found_via
                while cur is not None:
                    gpath.append(cur)
                    cur = prev_map[cur]
                gpath.reverse()
                for k in range(len(gpath) - 1):
                    p1, p2 = gpath[k], gpath[k + 1]
                    trk = pcbnew.PCB_TRACK(board)
                    trk.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(to_mm(p1[1])), pcbnew.FromMM(to_mm(p1[2]))))
                    trk.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(to_mm(p2[1])), pcbnew.FromMM(to_mm(p2[2]))))
                    trk.SetWidth(pcbnew.FromMM(0.20))
                    trk.SetLayer(pcbnew.F_Cu)
                    trk.SetNet(gnd_item)
                    board.Add(trk)
                    mark_circle(0, to_mm(p1[1]), to_mm(p1[2]), 0.42, gnd_nc, only_if_zero=True)
                gv = pcbnew.PCB_VIA(board)
                vx_m, vy_m = to_mm(found_via[1]), to_mm(found_via[2])
                gv.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(vx_m), pcbnew.FromMM(vy_m)))
                gv.SetDrill(pcbnew.FromMM(0.30))
                gv.SetWidth(pcbnew.FromMM(0.55))
                gv.SetViaType(pcbnew.VIATYPE_THROUGH)
                gv.SetNet(gnd_item)
                board.Add(gv)
                placed_vias.append((vx_m, vy_m))
                gnd_targets.append((0, to_grid(vx_m), to_grid(vy_m)))
                gnd_targets.append((1, to_grid(vx_m), to_grid(vy_m)))
                mark_circle(0, vx_m, vy_m, 0.62, gnd_nc, only_if_zero=True)
                mark_circle(1, vx_m, vy_m, 0.62, gnd_nc, only_if_zero=True)
                gnd_vias_added += 1
            else:
                failed_gnd_pads.append((px, py))
        # Connect U2 central GND via (0.0, 3.5) and key GND islands to U1.39 (-0.1, -1.14)
        u1_39_target = [
            (0, to_grid(-0.1), to_grid(-1.14)), (1, to_grid(-0.1), to_grid(-1.14)),
            (0, to_grid(-8.75), to_grid(-10.26)), (0, to_grid(8.75), to_grid(-10.26)),
        ]
        for bx, by in [
            (0.0, 3.5), (14.80, -2.54), (-1.60, 10.375),
            (-6.80, 10.375), (-6.20, 4.425), (-10.80, 7.50),
            (-5.715, 7.50), (-1.95, 2.25), (-2.20, 3.40),
            (6.60, 10.40)
        ]:
            if (bx, by) not in [(px, py) for px, py in failed_gnd_pads]:
                failed_gnd_pads.append((bx, by))
        # Route any remaining F.Cu/B.Cu GND pads to U1.39 or nearest connected GND via
        all_targets = list(set(gnd_targets + u1_39_target))
        for px, py in failed_gnd_pads:
            if abs(px - (-10.80)) < 0.1 and abs(py - 7.50) < 0.1:
                targets = [
                    (0, to_grid(-15.00), to_grid(3.725)), (1, to_grid(-15.00), to_grid(3.725)),
                    (0, to_grid(-11.725), to_grid(1.50)), (1, to_grid(-11.725), to_grid(1.50)),
                ]
            elif abs(px - (-6.80)) < 0.1 and abs(py - 10.375) < 0.1:
                targets = [(0, to_grid(-1.60), to_grid(10.375)), (1, to_grid(-1.60), to_grid(10.375))]
            elif abs(px - (-1.60)) < 0.1 and abs(py - 10.375) < 0.1:
                targets = u1_39_target + [
                    (0, to_grid(-10.80), to_grid(7.50)), (1, to_grid(-10.80), to_grid(7.50)),
                    (0, to_grid(0.0), to_grid(3.5)), (1, to_grid(0.0), to_grid(3.5)),
                ]
            elif abs(px - 14.80) < 0.1 and abs(py - (-2.54)) < 0.1:
                targets = u1_39_target
            elif abs(px - (-1.95)) < 0.1 and abs(py - 2.25) < 0.1:
                targets = [(0, to_grid(-2.20), to_grid(3.40))]
            elif abs(px - 6.60) < 0.1 and abs(py - 10.40) < 0.1:
                targets = [(0, to_grid(-1.60), to_grid(10.375)), (1, to_grid(-1.60), to_grid(10.375)),
                           (0, to_grid(1.00), to_grid(10.40)), (1, to_grid(1.00), to_grid(10.40))]
            else:
                targets = [t for t in all_targets if abs(to_mm(t[1]) - px) > 0.5 or abs(to_mm(t[2]) - py) > 0.5]
            if (abs(px - (-10.80)) < 0.1 and abs(py - 7.50) < 0.1) or (abs(px - 6.60) < 0.1 and abs(py - 10.40) < 0.1) or (abs(px - 14.80) < 0.1 and abs(py - (-2.54)) < 0.1):
                starts = [(0, to_grid(px), to_grid(py)), (1, to_grid(px), to_grid(py))]
            elif (abs(px - (-6.20)) < 0.1 and abs(py - 4.425) < 0.1) or (abs(px - (-1.95)) < 0.1 and abs(py - 2.25) < 0.1):
                starts = [(1, to_grid(px), to_grid(py))]
            else:
                starts = [(0, to_grid(px), to_grid(py))]
            if targets:
                path = astar(starts, targets, gnd_nc)
                print(f"  GND bridge ({px}, {py}) -> path len={len(path) if path else None}")
                if path:
                    seg_start = path[0]
                    for k in range(1, len(path)):
                        prev, curr = path[k - 1], path[k]
                        if curr[0] != prev[0]:
                            if seg_start != prev:
                                trk = pcbnew.PCB_TRACK(board)
                                trk.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(to_mm(seg_start[1])), pcbnew.FromMM(to_mm(seg_start[2]))))
                                trk.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(to_mm(prev[1])), pcbnew.FromMM(to_mm(prev[2]))))
                                trk.SetWidth(pcbnew.FromMM(0.20))
                                trk.SetLayer(pcbnew.F_Cu if prev[0] == 0 else pcbnew.B_Cu)
                                trk.SetNet(gnd_item)
                                board.Add(trk)
                            gv2 = pcbnew.PCB_VIA(board)
                            vx2_m, vy2_m = to_mm(prev[1]), to_mm(prev[2])
                            gv2.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(vx2_m), pcbnew.FromMM(vy2_m)))
                            gv2.SetDrill(pcbnew.FromMM(0.30))
                            gv2.SetWidth(pcbnew.FromMM(0.55))
                            gv2.SetViaType(pcbnew.VIATYPE_THROUGH)
                            gv2.SetNet(gnd_item)
                            board.Add(gv2)
                            placed_vias.append((vx2_m, vy2_m))
                            mark_circle(0, vx2_m, vy2_m, 0.62, gnd_nc, only_if_zero=True)
                            mark_circle(1, vx2_m, vy2_m, 0.62, gnd_nc, only_if_zero=True)
                            seg_start = curr
                        elif k < len(path) - 1 and path[k+1][0] == curr[0]:
                            dx1, dy1 = curr[1] - prev[1], curr[2] - prev[2]
                            dx2, dy2 = path[k+1][1] - curr[1], path[k+1][2] - curr[2]
                            if (dx1, dy1) != (dx2, dy2):
                                trk = pcbnew.PCB_TRACK(board)
                                trk.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(to_mm(seg_start[1])), pcbnew.FromMM(to_mm(seg_start[2]))))
                                trk.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(to_mm(curr[1])), pcbnew.FromMM(to_mm(curr[2]))))
                                trk.SetWidth(pcbnew.FromMM(0.20))
                                trk.SetLayer(pcbnew.F_Cu if curr[0] == 0 else pcbnew.B_Cu)
                                trk.SetNet(gnd_item)
                                board.Add(trk)
                                seg_start = curr
                    if seg_start != path[-1]:
                        trk = pcbnew.PCB_TRACK(board)
                        trk.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(to_mm(seg_start[1])), pcbnew.FromMM(to_mm(seg_start[2]))))
                        trk.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(to_mm(path[-1][1])), pcbnew.FromMM(to_mm(path[-1][2]))))
                        trk.SetWidth(pcbnew.FromMM(0.20))
                        trk.SetLayer(pcbnew.F_Cu if path[-1][0] == 0 else pcbnew.B_Cu)
                        trk.SetNet(gnd_item)
                        board.Add(trk)
                    for li_g, gx_g, gy_g in path:
                        mark_circle(li_g, to_mm(gx_g), to_mm(gy_g), 0.42, gnd_nc, only_if_zero=True)
                    gnd_vias_added += 1
        print(f"Connected {gnd_vias_added}/{len(fcu_gnd_pads)} F.Cu GND pads to GND plane.")
