"""Build the KiCad board (run with KiCad's Python: see `make board`).

Stage 1 (``build``): footprints placed and netted, power copper zones, silkscreen, outline; writes
the unrouted board, its project file (net classes, rule severities) and a JSON description of all
copper for the router.
Stage 2 (``finish``): adds the routed tracks and the vias, fills the zones, runs KiCad's DRC.
"""

import json
import os
import re
import shutil
import sys

import pcbnew

from . import circuit as circuit_mod
from . import placement as PL
from .netlist import NC
from .parts import LIBDIR

MM = pcbnew.FromMM
LAYERS = {"F.Cu": pcbnew.F_Cu, "In1.Cu": pcbnew.In1_Cu, "In2.Cu": pcbnew.In2_Cu, "B.Cu": pcbnew.B_Cu}

# design rules (mm), all inside JLCPCB's standard 4-layer process (0.09 mm track/space, 0.3 mm drill,
# 0.45 mm via pad)
CLEARANCE = 0.1             # hard minimum (the USB-C footprint has 0.1 mm pad gaps)
ROUTE_CLEARANCE = 0.15      # what the router keeps between tracks and everything else
HV_CLEARANCE = 0.13         # checked minimum around tracks of the 60 V nets: IPC-2221B, coated, up to 100 V
HV_ZONE_CLEARANCE = 0.5     # the large power polygons stay this far from everything else
TRACK = 0.15
VIA_D, VIA_DRILL = 0.5, 0.3
HV_NETS = {"VBUS", "VIN", "VBUS_F", "BRK_SW", "PH_A", "PH_B", "PH_C", "IDGND", "ID_GATE", "ID_VS", "VCP", "CPH",
           "CPL", "BST12", "BST5", "SW12", "SW5", "BRK_DIVM", "GHA", "GHB", "GHC", "GHA_G", "GHB_G",
           "GHC_G"}
# checks that say nothing about this board: its footprints live in project-local libraries that the
# command-line DRC has no library table for
IGNORED_CHECKS = ("lib_footprint_issues", "lib_footprint_mismatch")
# report entries that mean the board must not be ordered (the rest are warnings worth a look)
DRC_ERRORS = ("unconnected_items", "clearance", "shorting_items", "tracks_crossing", "hole_clearance",
              "hole_near_hole", "copper_edge_clearance", "courtyards_overlap", "solder_mask_bridge", "starved_thermal",
              "annular_width", "drill_out_of_range", "track_width", "via_diameter", "zones_intersect",
              "invalid_outline", "malformed_courtyard", "through_hole_pad_without_hole", "items_not_allowed")
FANOUT = ["U1", "U2", "U3", "J20", "J40"]


def vec(x, y):
    return pcbnew.VECTOR2I(MM(x), MM(y))


def new_board():
    board = pcbnew.BOARD()
    board.SetCopperLayerCount(4)
    ds = board.GetDesignSettings()
    ds.SetBoardThickness(MM(1.6))
    ds.m_MinClearance = MM(CLEARANCE)
    ds.m_TrackMinWidth = MM(0.15)
    ds.m_ViasMinSize = MM(0.5)
    ds.m_MinThroughDrill = MM(0.3)
    ds.m_ViasMinAnnularWidth = MM(0.1)
    ds.m_CopperEdgeClearance = MM(0.3)
    ds.m_HoleClearance = MM(0.25)
    ds.m_HoleToHoleMin = MM(0.25)
    nc = ds.m_NetSettings.m_DefaultNetClass
    nc.SetClearance(MM(CLEARANCE))
    nc.SetTrackWidth(MM(TRACK))
    nc.SetViaDiameter(MM(VIA_D))
    nc.SetViaDrill(MM(VIA_DRILL))
    return board


def apply_netclasses(board):
    """High-voltage nets get a wider clearance."""
    ds = board.GetDesignSettings()
    hv = pcbnew.NETCLASS("HV")
    hv.SetClearance(MM(HV_CLEARANCE))
    hv.SetTrackWidth(MM(0.3))
    hv.SetViaDiameter(MM(VIA_D))
    hv.SetViaDrill(MM(VIA_DRILL))
    ds.m_NetSettings.m_NetClasses["HV"] = hv
    for name, ni in board.GetNetsByName().items():
        if str(name) in HV_NETS:
            ni.SetNetClass(hv)


def patch_project(pro_path):
    """KiCad keeps net-class membership and DRC severities in the project file, and offers no Python
    call for either: write them into the JSON it has just saved."""
    with open(pro_path) as f:
        pro = json.load(f)
    pro["meta"]["filename"] = os.path.basename(pro_path)
    ns = pro["net_settings"]
    for cls in ns["classes"]:
        if cls["name"] == "Default":
            cls.update(clearance=CLEARANCE, track_width=TRACK, via_diameter=VIA_D, via_drill=VIA_DRILL)
        elif cls["name"] == "HV":
            cls.update(clearance=HV_CLEARANCE, track_width=0.3, via_diameter=VIA_D, via_drill=VIA_DRILL)
    ns["netclass_patterns"] = [{"netclass": "HV", "pattern": n} for n in sorted(HV_NETS)]
    sev = pro["board"]["design_settings"]["rule_severities"]
    for check in IGNORED_CHECKS:
        sev[check] = "ignore"
    with open(pro_path, "w") as f:
        json.dump(pro, f, indent=2, sort_keys=True)
        f.write("\n")


def add_outline(board):
    w, h, r = PL.BOARD_W, PL.BOARD_H, 2.0

    def seg(x0, y0, x1, y1):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(vec(x0, y0))
        s.SetEnd(vec(x1, y1))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(MM(0.1))
        board.Add(s)

    def arc(cx, cy, sx, sy, ex, ey):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_ARC)
        s.SetCenter(vec(cx, cy))
        s.SetStart(vec(sx, sy))
        s.SetEnd(vec(ex, ey))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(MM(0.1))
        board.Add(s)

    seg(r, 0, w - r, 0)
    seg(w, r, w, h - r)
    seg(w - r, h, r, h)
    seg(0, h - r, 0, r)
    arc(w - r, r, w - r, 0, w, r)
    arc(w - r, h - r, w, h - r, w - r, h)
    arc(r, h - r, r, h, 0, h - r)
    arc(r, r, 0, r, r, 0)


def add_label(board, lab):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(lab["text"])
    t.SetLayer(pcbnew.F_SilkS)
    t.SetTextSize(pcbnew.VECTOR2I(MM(lab["size"]), MM(lab["size"])))
    t.SetTextThickness(MM(max(0.15, 0.15 * lab["size"])))
    t.SetPosition(vec(lab["x"], lab["y"]))
    t.SetTextAngleDegrees(lab["angle"])
    board.Add(t)


def build(outdir):
    c = circuit_mod.build()
    problems = c.check()
    if problems:
        raise SystemExit("circuit check failed:\n  " + "\n  ".join(problems))
    pos = PL.place(c)
    board = new_board()
    add_outline(board)
    nets = {}
    for name in c.nets():
        ni = pcbnew.NETINFO_ITEM(board, name)
        board.Add(ni)
        nets[name] = ni
    apply_netclasses(board)
    for ref, part in c.parts.items():
        lib, name = part.type.footprint.split(":", 1)
        fp = pcbnew.FootprintLoad(os.path.join(LIBDIR, lib + ".pretty"), name)
        if fp is None:
            raise SystemExit("footprint not found: " + part.type.footprint)
        fp.SetReference(ref)
        fp.SetValue(str(part.value))
        x, y, rot = pos[ref]
        fp.SetPosition(vec(x, y))
        fp.SetOrientationDegrees(rot)
        fp.SetFPID(pcbnew.LIB_ID(lib, name))
        # designators go to the fabrication layer: see placement.labels for what is printed instead
        fp.Reference().SetLayer(pcbnew.F_Fab)
        fp.Reference().SetTextSize(pcbnew.VECTOR2I(MM(0.6), MM(0.6)))
        fp.Reference().SetTextThickness(MM(0.1))
        fp.Value().SetLayer(pcbnew.F_Fab)
        fp.Value().SetVisible(False)
        if part.type.jlc in ("none",):
            fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
        elif part.type.jlc == "hand" or part.dnp:
            fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
        for pad in fp.Pads():
            num = pad.GetNumber()
            net = part.conn.get(num)
            if net and net != NC:
                pad.SetNet(nets[net])
            if part.type.key.startswith("WIREPAD"):
                pad.SetZoneConnection(pcbnew.ZONE_CONNECTION_FULL)       # carries the full current
            elif part.type.key == "CBULK":
                # hand-soldered into three planes: fat spokes make that possible with an ordinary iron
                pad.SetZoneConnection(pcbnew.ZONE_CONNECTION_THERMAL)
                pad.SetThermalSpokeWidth(MM(1.0))
                pad.SetThermalGap(MM(0.3))
        board.Add(fp)
    for lab in PL.labels(c, pos):
        add_label(board, lab)
    # zones
    for z in PL.zones():
        for lname in z["layers"]:
            zone = pcbnew.ZONE(board)
            zone.SetLayer(LAYERS[lname])
            zone.SetNet(nets[z["net"]])
            zone.SetZoneName("%s_%s" % (z["name"], lname))
            zone.SetAssignedPriority(z["prio"])
            # power polygons join their pads solidly; the ground fill does too for surface-mount pads
            # (the board is reflowed) but keeps spokes on through-hole pads, which are soldered by hand
            zone.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL if z["prio"] >= 20
                                  else pcbnew.ZONE_CONNECTION_THT_THERMAL)
            zone.SetLocalClearance(MM(HV_ZONE_CLEARANCE if z["net"] in HV_NETS else 0.25))
            zone.SetMinThickness(MM(0.2))
            zone.SetThermalReliefGap(MM(0.25))
            zone.SetThermalReliefSpokeWidth(MM(0.4))
            zone.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS if z["prio"] < 20
                                      else pcbnew.ISLAND_REMOVAL_MODE_NEVER)
            outline = zone.Outline()
            outline.NewOutline()
            for x, y in z["pts"]:
                outline.Append(MM(x), MM(y))
            board.Add(zone)
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, c.name + "_unrouted.kicad_pcb")
    pcbnew.SaveBoard(path, board)
    patch_project(os.path.splitext(path)[0] + ".kicad_pro")
    export_geometry(board, c, os.path.join(outdir, c.name + "_geometry.json"))
    return path


def export_geometry(board, c, path):
    """Everything the router needs to know about existing copper, in millimetres."""
    pads = []
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        for pad in fp.Pads():
            poly = pad.GetEffectivePolygon()
            polys = []
            for i in range(poly.OutlineCount()):
                o = poly.Outline(i)
                polys.append([[pcbnew.ToMM(o.CPoint(j).x), pcbnew.ToMM(o.CPoint(j).y)] for j in range(o.PointCount())])
            attr = pad.GetAttribute()
            layers = [n for n, l in LAYERS.items() if pad.IsOnLayer(l)]
            d = pad.GetDrillSize()
            pos = pad.GetPosition()
            size = pad.GetBoundingBox()
            pads.append({
                "ref": ref, "num": pad.GetNumber(), "net": pad.GetNetname(), "layers": layers, "polys": polys,
                "x": pcbnew.ToMM(pos.x), "y": pcbnew.ToMM(pos.y),
                "w": pcbnew.ToMM(size.GetWidth()), "h": pcbnew.ToMM(size.GetHeight()),
                "drill": [pcbnew.ToMM(d.x), pcbnew.ToMM(d.y)] if d.x > 0 else None,
                "kind": {pcbnew.PAD_ATTRIB_SMD: "smd", pcbnew.PAD_ATTRIB_PTH: "pth",
                         pcbnew.PAD_ATTRIB_NPTH: "npth"}.get(attr, "smd"),
                "rot": pad.GetOrientationDegrees(),
            })
    bodies = []
    for fp in board.GetFootprints():
        part = c.parts[fp.GetReference()]
        if len(part.type.pins) == 2 and all(p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD for p in fp.Pads()):
            b = PL.part_box(part, (pcbnew.ToMM(fp.GetPosition().x), pcbnew.ToMM(fp.GetPosition().y),
                                   fp.GetOrientationDegrees()))
            bodies.append([fp.GetReference()] + [round(v, 3) for v in b])
    data = {
        "board": {"w": PL.BOARD_W, "h": PL.BOARD_H},
        "pads": pads,
        "small_bodies": bodies,
        "zones": [z for z in PL.zones() if z["prio"] >= 20],
        "vias": [{"x": x, "y": y, "net": net, "d": d, "drill": drill} for x, y, net, d, drill in PL.stitching()],
        "hv_nets": sorted(HV_NETS),
        # the router keeps its usual 0.15 mm around the tracks of high-voltage nets as well (more than
        # the checked minimum), and the wider zone clearance around their big polygons
        "rules": {"clearance": ROUTE_CLEARANCE, "hv_clearance": ROUTE_CLEARANCE,
                  "hv_zone_clearance": HV_ZONE_CLEARANCE,
                  "track": TRACK, "via_d": VIA_D, "via_drill": VIA_DRILL},
        "keepouts": [k for k in PL.keepouts() if k[4] == "antenna"],
        "fanout": FANOUT,
        "holes": [[PL.fixed_positions()[h][0], PL.fixed_positions()[h][1], 3.2] for h in ("H1", "H2", "H3", "H4")],
    }
    with open(path, "w") as f:
        json.dump(data, f)


def finish(unrouted, routes_json, out_path):
    """Add routed tracks and vias to the placed board, fill zones, run DRC.  Returns the report path."""
    board = pcbnew.LoadBoard(unrouted)
    apply_netclasses(board)
    data = json.load(open(routes_json))
    nets = {str(k): v for k, v in board.GetNetsByName().items()}
    for t in data["tracks"]:
        tr = pcbnew.PCB_TRACK(board)
        tr.SetStart(vec(t["x0"], t["y0"]))
        tr.SetEnd(vec(t["x1"], t["y1"]))
        tr.SetWidth(MM(t["w"]))
        tr.SetLayer(LAYERS[t["layer"]])
        tr.SetNet(nets[t["net"]])
        board.Add(tr)
    for v in data["vias"]:
        via = pcbnew.PCB_VIA(board)
        via.SetPosition(vec(v["x"], v["y"]))
        via.SetViaType(pcbnew.VIATYPE_THROUGH)
        via.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        via.SetWidth(MM(v["d"]))
        via.SetDrill(MM(v["drill"]))
        via.SetNet(nets[v["net"]])
        board.Add(via)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(out_path, board)
    pro = os.path.splitext(out_path)[0] + ".kicad_pro"
    shutil.copyfile(os.path.splitext(unrouted)[0] + ".kicad_pro", pro)
    patch_project(pro)
    report = os.path.splitext(out_path)[0] + "_drc.txt"
    board.SetFileName(out_path)
    pcbnew.WriteDRCReport(board, report, pcbnew.EDA_UNITS_MILLIMETRES, True)
    return report


def drc_counts(report_path):
    """Violations in a KiCad DRC report by type, plus the number of unconnected items."""
    txt = open(report_path).read()
    counts = {}
    for kind in re.findall(r"^\[(\w+)\]", txt, flags=re.M):
        counts[kind] = counts.get(kind, 0) + 1
    m = re.search(r"\*\* Found (\d+) unconnected", txt)
    counts["unconnected_items"] = int(m.group(1)) if m else counts.get("unconnected_items", 0)
    return counts


if __name__ == "__main__":
    print(build(sys.argv[1] if len(sys.argv) > 1 else "out/kicad"))
