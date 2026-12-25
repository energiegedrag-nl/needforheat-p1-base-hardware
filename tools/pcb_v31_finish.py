"""Step 3 of the board of v3.1: write the routes into the placed board and fill the ground pours.

KiCad's own Python: "<KiCad>/bin/python.exe" tools/pcb_v31_finish.py <placed board> <routes.json> <out board>
Then: kicad-cli pcb drc --schematic-parity --refill-zones --save-board <out board>
"""
import json
import sys

import pcbnew

b = pcbnew.LoadBoard(sys.argv[1])
r = json.load(open(sys.argv[2]))
V = lambda p: pcbnew.VECTOR2I(pcbnew.FromMM(p[0]), pcbnew.FromMM(p[1]))
rm = set(r["remove"])
old = [t for t in b.GetTracks() if t.m_Uuid.AsString() in rm]
for t in old:
    b.Remove(t)
for a in r["add"]:
    if a["via"]:
        t = pcbnew.PCB_VIA(b)
        t.SetPosition(V(a["a"]))
        t.SetWidth(pcbnew.FromMM(a["w"]))
        t.SetDrill(pcbnew.FromMM(0.3))
    else:
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(V(a["a"]))
        t.SetEnd(V(a["b"]))
        t.SetWidth(pcbnew.FromMM(a["w"]))
        t.SetLayer(pcbnew.F_Cu if a["layer"] == 0 else pcbnew.B_Cu)
    t.SetNet(b.FindNet(a["net"]))
    b.Add(t)
print(len(old), "track items removed,", len(r["add"]), "added; open:", r["open"])
b.BuildConnectivity()
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard(sys.argv[3], b)
