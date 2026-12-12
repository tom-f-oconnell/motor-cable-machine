"""The generated board files in hw/out: they must belong to the current circuit model and pass
KiCad's design-rule check.  These tests read the outputs of `make board` and `make fab`; they are
skipped when the outputs are absent."""
import csv
import json
import os
import re

import pytest

from cmdrive.netlist import NC
from cmdrive.sexpr import find, findall, loads

# violation types that would make a board unusable or unmanufacturable
FATAL = ("clearance", "shorting_items", "tracks_crossing", "hole_clearance", "hole_near_hole", "copper_edge_clearance",
         "courtyards_overlap", "solder_mask_bridge", "starved_thermal", "annular_width", "drill_out_of_range",
         "track_width", "via_diameter", "zones_intersect", "invalid_outline", "malformed_courtyard",
         "through_hole_pad_without_hole", "items_not_allowed")


def out(root, *parts):
    path = os.path.join(root, "hw", "out", *parts)
    if not os.path.exists(path):
        pytest.skip("%s has not been generated (make board / make fab)" % os.path.relpath(path, root))
    return path


@pytest.fixture(scope="module")
def drc(root):
    text = open(out(root, "kicad", "cmdrive_drc.txt")).read()
    counts = {}
    for kind in re.findall(r"^\[(\w+)\]", text, flags=re.M):
        counts[kind] = counts.get(kind, 0) + 1
    m = re.search(r"\*\* Found (\d+) unconnected", text)
    counts["unconnected_items"] = int(m.group(1)) if m else counts.get("unconnected_items", 0)
    return counts


@pytest.fixture(scope="module")
def board_pads(root):
    """{ref: {pad number: set(net names)}} read from the finished board file."""
    tree = loads(open(out(root, "kicad", "cmdrive.kicad_pcb")).read())
    pads = {}
    for fp in findall(tree, "footprint"):
        ref = None
        for t in findall(fp, "fp_text"):
            if str(t[1]) == "reference":
                ref = str(t[2])
        entry = pads.setdefault(ref, {})
        for pad in findall(fp, "pad"):
            net = find(pad, "net")
            entry.setdefault(str(pad[1]), set()).add(str(net[2]) if net else None)
    return pads


@pytest.mark.slow
def test_board_has_no_fatal_design_rule_violations(drc):
    bad = {k: v for k, v in drc.items() if k in FATAL and v}
    assert bad == {}


@pytest.mark.slow
def test_every_connection_is_routed(drc, root):
    routes = json.load(open(out(root, "kicad", "cmdrive_routes.json")))
    assert routes["failed"] == []
    assert drc["unconnected_items"] == 0


@pytest.mark.slow
def test_routes_hold_together_by_the_independent_check(root):
    from cmdrive.router import route
    geo = json.load(open(out(root, "kicad", "cmdrive_geometry.json")))
    routes = json.load(open(out(root, "kicad", "cmdrive_routes.json")))
    assert route.check_result(geo, routes) == []


@pytest.mark.slow
def test_board_file_carries_the_netlist_of_the_circuit_model(circuit, board_pads):
    assert set(board_pads) == set(circuit.parts)
    for ref, part in circuit.parts.items():
        for num, net in part.conn.items():
            expect = None if net == NC else net
            assert board_pads[ref].get(num) == {expect}, "%s pad %s" % (ref, num)


@pytest.mark.slow
def test_fabrication_files_cover_every_assembled_part(circuit, root):
    assembled = {p.ref for p in circuit.parts.values() if p.type.jlc in ("basic", "pref", "ext") and not p.dnp}
    with open(out(root, "fab", "cmdrive_cpl.csv"), newline="") as f:
        cpl = {row["Designator"]: row for row in csv.DictReader(f)}
    assert set(cpl) == assembled
    with open(out(root, "fab", "cmdrive_bom.csv"), newline="") as f:
        rows = list(csv.DictReader(f))
    in_bom = {ref for row in rows for ref in row["Designator"].split(",")}
    assert in_bom == assembled
    assert all(re.fullmatch(r"C\d+", row["LCSC Part #"]) for row in rows)
    # one BOM line per part number
    numbers = [row["LCSC Part #"] for row in rows]
    assert len(numbers) == len(set(numbers))
    gerbers = os.listdir(out(root, "fab", "gerbers"))
    for layer in ("F_Cu", "In1_Cu", "In2_Cu", "B_Cu", "F_Mask", "B_Mask", "F_Paste", "F_Silkscreen", "Edge_Cuts"):
        assert any(layer in g for g in gerbers), layer
    assert any(g.endswith(".drl") for g in gerbers)
