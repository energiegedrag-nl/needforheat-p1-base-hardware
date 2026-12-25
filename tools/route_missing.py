"""Step 2 of the board of v3.1: route what is still open on a partly routed 2-layer board, keeping the rest.

Any Python 3 with numpy: python tools/route_missing.py <geometry.json> <routes.json>
Maze router (Dijkstra/A*) on a 0.1 mm grid. Old tracks of other nets may be crossed at a high cost; those are then
taken up and routed again. The result is only a proposal: KiCad's DRC (tools/pcb_v31_finish.py) decides.
"""
import heapq
import json
import math
import sys

import numpy as np

G, CLR, VIA_R, VIA_D = 0.1, 0.205, 0.3, 0.3
EDGE = 0.6
geo = json.load(open(sys.argv[1]))
X0, Y0 = geo["x0"], geo["y0"]
NX, NY = int(round((geo["x1"] - X0) / G)) + 1, int(round((geo["y1"] - Y0) / G)) + 1
gx, gy = X0 + np.arange(NX) * G, Y0 + np.arange(NY) * G
pads, items = geo["pads"], list(geo["tracks"])
for i, t in enumerate(items):
    t["old"] = True


def window(x1, y1, x2, y2, m):
    i1, i2 = max(0, int((x1 - m - X0) / G)), min(NX, int((x2 + m - X0) / G) + 2)
    j1, j2 = max(0, int((y1 - m - Y0) / G)), min(NY, int((y2 + m - Y0) / G) + 2)
    return i1, max(i1, i2), j1, max(j1, j2)


def seg_dist(px, py, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    l2 = dx * dx + dy * dy
    t = np.clip(((px - a[0]) * dx + (py - a[1]) * dy) / l2, 0, 1) if l2 > 1e-12 else np.zeros_like(px)
    return np.hypot(px - a[0] - t * dx, py - a[1] - t * dy)


def poly_dist(px, py, pts):
    d = np.full(px.shape, 1e9)
    inside = np.zeros(px.shape, bool)
    n = len(pts)
    for k in range(n):
        a, b = pts[k], pts[(k + 1) % n]
        d = np.minimum(d, seg_dist(px, py, a, b))
        if abs(b[1] - a[1]) > 1e-12:
            c = (a[1] > py) != (b[1] > py)
            inside ^= c & (px < (b[0] - a[0]) * (py - a[1]) / (b[1] - a[1]) + a[0])
    return np.where(inside, -d, d)


def field(kind, o, m):
    """(window, distance from the copper) of a pad or a track item."""
    if kind == "pad":
        xs, ys = ([p[0] for p in o["pts"]], [p[1] for p in o["pts"]]) if o["pts"] else ([o["c"][0]], [o["c"][1]])
        w = window(min(xs) - o["hole"], min(ys) - o["hole"], max(xs) + o["hole"], max(ys) + o["hole"], m)
    else:
        a, b = o["a"], o["b"]
        w = window(min(a[0], b[0]) - o["w"] / 2, min(a[1], b[1]) - o["w"] / 2, max(a[0], b[0]) + o["w"] / 2, max(a[1], b[1]) + o["w"] / 2, m)
    px, py = np.meshgrid(gx[w[0]:w[1]], gy[w[2]:w[3]], indexing="ij")
    if kind == "pad":
        d = poly_dist(px, py, o["pts"]) if o["pts"] else np.full(px.shape, 1e9)
        if o["hole"]:
            d = np.minimum(d, np.hypot(px - o["c"][0], py - o["c"][1]) - o["hole"] / 2 - (0.05 if o["npth"] else 0))
    else:
        d = seg_dist(px, py, o["a"], o["b"]) - o["w"] / 2
    return w, d


M = CLR + VIA_R + 0.15
PF = [field("pad", p, M) for p in pads]


def tf(t):
    if "f" not in t:
        t["f"] = field("track", t, M)
    return t["f"]


def layers(o, kind):
    if kind == "pad":
        return [l for l, k in ((0, o["f"]), (1, o["b"])) if k or o["hole"]]
    return [0, 1] if o["via"] else [o["layer"]]


# old tracks that hit a pad of another net go
gone = []
for t in list(items):
    w1, d1 = tf(t)
    for p, (w2, d2) in zip(pads, PF):
        if p["net"] == t["net"] or not set(layers(p, "pad")) & set(layers(t, "t")):
            continue
        i1, i2, j1, j2 = max(w1[0], w2[0]), min(w1[1], w2[1]), max(w1[2], w2[2]), min(w1[3], w2[3])
        if i1 >= i2 or j1 >= j2:
            continue
        s = d1[i1 - w1[0]:i2 - w1[0], j1 - w1[2]:j2 - w1[2]] + d2[i1 - w2[0]:i2 - w2[0], j1 - w2[2]:j2 - w2[2]]
        if s.min() < CLR - 0.02:
            gone.append(t)
            items.remove(t)
            break
print("tracks in the way of pads or with a changed net:", len(gone), sorted({t["net"] for t in gone}))


def touch(net):
    """Connected groups of the pads and tracks of a net."""
    nodes = [("pad", p, f) for p, f in zip(pads, PF) if p["net"] == net] + [("t", t, tf(t)) for t in items if t["net"] == net]
    par = list(range(len(nodes)))

    def find(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i

    for i in range(len(nodes)):
        for j in range(i):
            if find(i) == find(j) or not set(layers(nodes[i][1], nodes[i][0])) & set(layers(nodes[j][1], nodes[j][0])):
                continue
            (w1, d1), (w2, d2) = nodes[i][2], nodes[j][2]
            i1, i2, j1, j2 = max(w1[0], w2[0]), min(w1[1], w2[1]), max(w1[2], w2[2]), min(w1[3], w2[3])
            if i1 >= i2 or j1 >= j2:
                continue
            a = d1[i1 - w1[0]:i2 - w1[0], j1 - w1[2]:j2 - w1[2]]
            b = d2[i1 - w2[0]:i2 - w2[0], j1 - w2[2]:j2 - w2[2]]
            if ((a < -0.02) & (b < -0.02)).any():
                par[find(i)] = find(j)
    g = {}
    for i, n in enumerate(nodes):
        g.setdefault(find(i), []).append(n)
    return list(g.values())


hist = np.zeros((2, NX, NY), np.float32)


def grids(net, w):
    """hard[layer], soft count[layer] for tracks of width w, and the same for vias."""
    hard = np.zeros((2, NX, NY), bool)
    soft = np.zeros((2, NX, NY), np.float32)
    vh = np.zeros((NX, NY), bool)
    vs = np.zeros((NX, NY), np.float32)
    e = int(round((EDGE + w / 2) / G))
    hard[:, :e], hard[:, NX - e:], hard[:, :, :e], hard[:, :, NY - e:] = True, True, True, True
    e = int(round((EDGE + VIA_R) / G))
    vh[:e], vh[NX - e:], vh[:, :e], vh[:, NY - e:] = True, True, True, True
    for p, (W, d) in zip(pads, PF):
        s = np.s_[W[0]:W[1], W[2]:W[3]]
        if p["net"] != net or p["npth"]:
            for l in layers(p, "pad"):
                hard[l][s] |= d < CLR + w / 2
            vh[s] |= d < CLR + VIA_R
        else:
            vh[s] |= d < (0.05 if not p["hole"] else 0.55)  # no via in a pad
    for t in items:
        W, d = tf(t)
        s = np.s_[W[0]:W[1], W[2]:W[3]]
        if t["net"] != net:
            f = 0.5 if t["net"] == "GND" else 1.0
            for l in layers(t, "t"):
                soft[l][s] += f * (d < CLR + w / 2)
            vs[s] += f * (d < CLR + VIA_R)
        elif t["via"]:
            vh[s] |= d < 0.25
    return hard, soft, vh, vs


def route(net, src, dst, w, cross, limit=4e5):
    hard, soft, vh, vs = grids(net, w)
    cost = 1.0 + cross * np.minimum(soft, 3) + hist
    if net == "GND":
        pass
    tgt = np.zeros((2, NX, NY), bool)

    def mark(nodes, out):
        for kind, o, (W, d) in nodes:
            for l in layers(o, kind):
                out[l][W[0]:W[1], W[2]:W[3]] |= d < (-min(0.12, o.get("w", 0.3) / 2 - 0.03))
    mark(dst, tgt)
    start = np.zeros_like(tgt)
    mark(src, start)
    tl, ti, tj = np.nonzero(tgt)
    if not len(ti) or not start.any():
        return None
    bx = (ti.min(), ti.max(), tj.min(), tj.max())
    dist = np.full(tgt.shape, np.inf, np.float32)
    prev = {}
    q = []

    def h(i, j):
        dx = max(bx[0] - i, 0, i - bx[1])
        dy = max(bx[2] - j, 0, j - bx[3])
        return max(dx, dy) + 0.414 * min(dx, dy)
    for l, i, j in zip(*np.nonzero(start)):
        dist[l, i, j] = 0
        heapq.heappush(q, (h(i, j), int(l), int(i), int(j)))
    n = 0
    dirs = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0), (1, 1, 1.42), (1, -1, 1.42), (-1, 1, 1.42), (-1, -1, 1.42)]
    done = np.zeros(tgt.shape, bool)
    while q:
        f, l, i, j = heapq.heappop(q)
        if done[l, i, j]:
            continue
        done[l, i, j] = True
        if tgt[l, i, j]:
            path = [(l, i, j)]
            while path[-1] in prev:
                path.append(prev[path[-1]])
            return straighten(path[::-1], hard, soft), float(dist[l, i, j])
        n += 1
        d0 = dist[l, i, j]
        for di, dj, c in dirs:
            a, b = i + di, j + dj
            if 0 <= a < NX and 0 <= b < NY and not hard[l, a, b] and not done[l, a, b]:
                nd = d0 + c * cost[l, a, b]
                if nd < dist[l, a, b]:
                    dist[l, a, b] = nd
                    prev[(l, a, b)] = (l, i, j)
                    heapq.heappush(q, (nd + h(a, b), l, a, b))
        if not vh[i, j]:
            m = 1 - l
            nd = d0 + 12 + 3 * cross * min(vs[i, j], 3)
            if not hard[m, i, j] and nd < dist[m, i, j]:
                dist[m, i, j] = nd
                prev[(m, i, j)] = (l, i, j)
                heapq.heappush(q, (nd + h(i, j), m, i, j))
    return None


def octi(a, b, diag_first):
    """Cells of a two-leg connection (one 45 degree leg, one straight leg) from a to b on one layer."""
    l, i, j = a
    di, dj = b[1] - i, b[2] - j
    si, sj = int(np.sign(di)), int(np.sign(dj))
    m = min(abs(di), abs(dj))
    straight = [(si if abs(di) > m else 0, sj if abs(dj) > m else 0)] * (max(abs(di), abs(dj)) - m)
    diag = [(si, sj)] * m
    out = [a]
    for u, v in (diag + straight if diag_first else straight + diag):
        i, j = i + u, j + v
        out.append((l, i, j))
    return out


def straighten(path, hard, soft):
    """Replace staircases by two-leg connections that cross nothing the path did not cross already."""
    was = set(path)
    ok = lambda c: not hard[c] and (soft[c] == 0 or c in was)
    out, k = [path[0]], 0
    while k < len(path) - 1:
        if path[k + 1][0] != path[k][0]:
            k += 1
            out.append(path[k])
            continue
        e = k + 1
        while e + 1 < len(path) and path[e + 1][0] == path[k][0]:
            e += 1
        while e > k + 1:
            for df in (True, False):
                c = octi(path[k], path[e], df)
                if len(c) <= e - k + 1 and all(ok(x) for x in c[1:-1]):
                    break
            else:
                e -= max(1, (e - k) // 12)
                continue
            break
        else:
            c = [path[k], path[k + 1]]
            e = k + 1
        out += c[1:]
        k = e
    return out


def add(net, path, w):
    """Turn the grid path into tracks and vias; returns the new items."""
    new = []
    k = 0
    pt = lambda n: [round(float(gx[n[1]]), 4), round(float(gy[n[2]]), 4)]
    while k < len(path) - 1:
        l, i, j = path[k]
        if path[k + 1][0] != l:
            new.append(dict(net=net, via=True, layer=-1, a=pt(path[k]), b=pt(path[k]), w=2 * VIA_R))
            k += 1
            continue
        d = (path[k + 1][1] - i, path[k + 1][2] - j)
        e = k + 1
        while e + 1 < len(path) and path[e + 1][0] == l and (path[e + 1][1] - path[e][1], path[e + 1][2] - path[e][2]) == d:
            e += 1
        new.append(dict(net=net, via=False, layer=l, a=pt(path[k]), b=pt(path[e]), w=w))
        k = e
    return new


def conflicts(new):
    out = []
    for n in new:
        w1, d1 = tf(n)
        for t in items:
            if t["net"] == n["net"] or t in out or not set(layers(t, "t")) & set(layers(n, "t")):
                continue
            w2, d2 = tf(t)
            i1, i2, j1, j2 = max(w1[0], w2[0]), min(w1[1], w2[1]), max(w1[2], w2[2]), min(w1[3], w2[3])
            if i1 >= i2 or j1 >= j2:
                continue
            s = d1[i1 - w1[0]:i2 - w1[0], j1 - w1[2]:j2 - w1[2]] + d2[i1 - w2[0]:i2 - w2[0], j1 - w2[2]:j2 - w2[2]]
            if s.min() < CLR - 0.012:
                out.append(t)
    return out


def gnd_vias():
    """Every new GND pad gets its own via to the pour on the other side."""
    for p, f in zip(pads, PF):
        if p["net"] == "GND" and p["ref"] in geo["new"]:
            hard, soft, vh, vs = grids("GND", 0.3)
            d = np.hypot(gx[:, None] - p["c"][0], gy[None, :] - p["c"][1])
            d = np.where(vh | (vs > 0), 1e9, d)
            for _ in range(400):
                i, j = np.unravel_index(np.argmin(d), d.shape)
                if d[i, j] > 4:
                    print("no room for a GND via at", p["ref"], p["num"])
                    break
                v = dict(net="GND", via=True, layer=-1, a=[round(float(gx[i]), 4), round(float(gy[j]), 4)], w=2 * VIA_R)
                v["b"] = v["a"]
                r = route("GND", [("pad", p, f)], [("t", v, tf(v))], 0.3, 1e6)
                if r and r[1] < 60:
                    items.extend([v] + add("GND", r[0], 0.3))
                    print("GND via for", p["ref"], p["num"])
                    break
                d[max(0, i - 2):i + 3, max(0, j - 2):j + 3] = 1e9


gnd_vias()
order = sorted({p["net"] for p in pads if p["net"] and p["net"] != "GND" and not p["net"].startswith("unconnected")})
queue = [n for n in order if len(touch(n)) > 1]
print("open nets:", queue)
fails, rounds = {}, 0
while queue and rounds < 250:
    rounds += 1
    net = queue.pop(0)
    gr = touch(net)
    if len(gr) < 2:
        continue
    # loose ends without a pad are left out
    for q in [q for q in gr if not any(k == "pad" for k, _, _ in q)]:
        for k, o, _ in q:
            items.remove(o)
        gr.remove(q)
    if len(gr) < 2:
        continue
    gr.sort(key=len)
    best = None
    for w in (0.3, 0.2):
        best = route(net, gr[0], [n for q in gr[1:] for n in q], w, 6 + 2 * fails.get(net, 0) if rounds < 200 else 60)
        if best:
            break
    if not best:
        print("NO PATH", net)
        fails[net] = fails.get(net, 0) + 1
        if fails[net] < 4:
            queue.append(net)
        continue
    new = add(net, best[0], w)
    cf = conflicts(new)
    for t in cf:
        items.remove(t)
        W, d = tf(t)
        for l in layers(t, "t"):
            hist[l][W[0]:W[1], W[2]:W[3]] += 0.6 * (d < CLR + 0.15)
    items.extend(new)
    print(rounds, net, f"cost {best[1]:.0f}", "takes up:", sorted({t["net"] for t in cf}), flush=True)
    for n in [net] + sorted({t["net"] for t in cf}):
        if n not in queue and n != "GND" and len(touch(n)) > 1:
            queue.append(n)
left = [n for n in order if len(touch(n)) > 1]
print("still open:", left)
keep = {t["id"] for t in items if t.get("old")}
json.dump(dict(remove=[t["id"] for t in geo["tracks"] if t["id"] not in keep],
               add=[{k: t[k] for k in ("net", "via", "layer", "a", "b", "w")} for t in items if not t.get("old")],
               open=left), open(sys.argv[2], "w"))
