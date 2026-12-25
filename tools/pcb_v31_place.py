"""Step 1 of the board of v3.1: put the parts of the economy mode on the routed v3.0 board (docs/economy-mode.md).

KiCad's own Python: "<KiCad>/bin/python.exe" tools/pcb_v31_place.py <v3.0 board> <out board> <geometry.json>
The rest of the board stays as it was built and tested. Changes: new parts in free space, R6 (not fitted) moves,
new nets, and only those old tracks go that carry a changed net or that are in the way of a new pad.
Step 2 is tools/route_missing.py (routes what is open), step 3 tools/pcb_v31_finish.py.
"""
import json
import os
import re
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_pcb as g  # noqa: E402

src, out, geo = sys.argv[1:4]
MM, mm = pcbnew.FromMM, pcbnew.ToMM
PLACE = {  # CoreInk-relative mm, rotation
    "D8": (11.98, 15.62, 90), "D9": (15.15, 24.52, 0), "R6": (36.3, 21.0, 90), "R38": (26.4, 21.3, 90),
    "D10": (26.1, 29.2, 90), "D11": (27.95, 40.7, 90), "Q12": (28.75, 44.35, 90), "U7": (28.75, 48.95, 90),
    "Q13": (32.25, 49.62, 270), "R40": (32.1, 52.75, 0), "R39": (29.3, 38.12, 0)}

b = pcbnew.LoadBoard(src)
comps, nets = g.netlist()
fps = {f.GetReference(): f for f in b.GetFootprints()}
for ref, c in comps.items():
    if ref not in fps:
        f = g.load_fp(c["fp"])
        f.SetReference(ref)
        f.Reference().SetTextSize(pcbnew.VECTOR2I(MM(0.6), MM(0.6)))
        f.Reference().SetTextThickness(MM(0.1))
        f.Reference().SetVisible(False)
        b.Add(f)
        fps[ref] = f
    f = fps[ref]
    f.SetValue(c["value"])
    v = c["fields"].get("LCSC") or c["props"].get("LCSC")
    if v:
        f.SetField("LCSC", v)
        fld = f.GetField("LCSC")
        fld.SetVisible(False)
        fld.SetLayer(pcbnew.F_Fab)
for ref, (x, y, rot) in PLACE.items():
    fps[ref].SetOrientationDegrees(rot)
    bb = fps[ref].GetCourtyard(pcbnew.F_CrtYd).BBox()
    p0 = fps[ref].GetPosition()
    c = bb.GetCenter()
    fps[ref].SetPosition(pcbnew.VECTOR2I(g.P(x, y).x + p0.x - c.x, g.P(x, y).y + p0.y - c.y))

# nets: pads first; tracks keep their net object
changed = set()
want = {(r, p): n for n, nodes in nets.items() for r, p in nodes}
for n in nets:
    if b.FindNet(n) is None:
        b.Add(pcbnew.NETINFO_ITEM(b, n))
for ref, f in fps.items():
    for pad in f.Pads():
        n = want.get((ref, pad.GetNumber()))
        if n and pad.GetNetname() != n:
            if pad.GetNetname():
                changed.add((ref, pad.GetNumber(), pad.GetNetname(), n))
            pad.SetNet(b.FindNet(n))
print("pads with another net:", sorted(changed))

# overlapping courtyards
boxes = {r: g.rel_box(f) for r, f in fps.items() if f.GetCourtyard(pcbnew.F_CrtYd).OutlineCount()}
for r1 in PLACE:
    for r2, bx in boxes.items():
        if r1 != r2 and g._hit(boxes[r1], bx, -0.02):
            print("courtyards overlap:", r1, r2, [round(v, 2) for v in boxes[r1]], [round(v, 2) for v in bx])

# text; J1's "GND" mark on the component side is where Q12 is now (the socket fits one way only, and it is hidden anyway)
for it in list(fps["J1"].GraphicalItems()):
    if isinstance(it, pcbnew.PCB_TEXT) and it.GetText() == "GND" and it.GetLayer() == pcbnew.F_SilkS:
        it.SetLayer(pcbnew.F_Fab)
for k, v in comps["J1"]["fields"].items():
    if k == "MPN":
        fps["J1"].SetField("MPN", v)
        fps["J1"].GetField("MPN").SetVisible(False)
        fps["J1"].GetField("MPN").SetLayer(pcbnew.F_Fab)
for t in list(b.GetDrawings()):
    if isinstance(t, pcbnew.PCB_TEXT):
        if "v3.0" in t.GetText():
            t.SetText(t.GetText().replace("v3.0", "v3.1"))
b.GetTitleBlock().SetRevision("3.1")


def item(t):
    s, e = t.GetStart(), t.GetEnd()
    via = t.GetClass() == "PCB_VIA"
    return dict(net=t.GetNetname(), via=via, layer=-1 if via else (0 if t.GetLayer() == pcbnew.F_Cu else 1),
                a=[mm(s.x), mm(s.y)], b=[mm(e.x), mm(e.y)], w=mm(t.GetWidth(pcbnew.F_Cu) if via else t.GetWidth()),
                id=t.m_Uuid.AsString())


pads = []
for r, f in fps.items():
    for p in f.Pads():
        poly = pcbnew.SHAPE_POLY_SET()
        p.TransformShapeToPolygon(poly, pcbnew.F_Cu, 0, MM(0.005), pcbnew.ERROR_INSIDE)
        pts = []
        if poly.OutlineCount():
            o = poly.Outline(0)
            pts = [[mm(o.CPoint(i).x), mm(o.CPoint(i).y)] for i in range(o.PointCount())]
        la = p.GetLayerSet()
        dr = p.GetDrillSize()
        pads.append(dict(ref=r, num=p.GetNumber(), net=p.GetNetname(), f=la.Contains(pcbnew.F_Cu), b=la.Contains(pcbnew.B_Cu),
                         pts=pts, c=[mm(p.GetPosition().x), mm(p.GetPosition().y)], hole=mm(max(dr.x, dr.y)),
                         npth=p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH))
json.dump(dict(pads=pads, tracks=[item(t) for t in b.GetTracks()], x0=100 + g.INSET, y0=100 + g.INSET,
               x1=100 + g.W - g.INSET, y1=100 + g.H - g.INSET, new=list(PLACE),
               changed=[list(c) for c in changed]), open(geo, "w"))
pcbnew.SaveBoard(out, b)
print("saved", out)
