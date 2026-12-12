"""The autorouter on small hand-made boards where the right answer is known."""
import math

import pytest

from cmdrive.router import route

RULES = {"clearance": 0.15, "hv_clearance": 0.2, "hv_zone_clearance": 0.5, "track": 0.15, "via_d": 0.6,
         "via_drill": 0.3}
ALL = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]


def rect(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def pad(ref, net, x, y, w=0.6, h=0.6, layers=("F.Cu",), kind="smd"):
    return {"ref": ref, "num": "1", "net": net, "layers": list(layers),
            "polys": [rect(x - w / 2, y - h / 2, x + w / 2, y + h / 2)], "x": x, "y": y, "w": w, "h": h,
            "drill": None, "kind": kind, "rot": 0}


def wall(ref, x0, y0, x1, y1, layers=ALL):
    """Copper of another net on the given layers."""
    return {"ref": ref, "num": "1", "net": "WALL", "layers": list(layers), "polys": [rect(x0, y0, x1, y1)],
            "x": (x0 + x1) / 2, "y": (y0 + y1) / 2, "w": x1 - x0, "h": y1 - y0, "drill": None, "kind": "pth",
            "rot": 0}


def board(pads, w=20.0, h=12.0, zones=(), hv=()):
    return {"board": {"w": w, "h": h}, "pads": pads, "zones": list(zones), "hv_nets": list(hv), "rules": RULES,
            "small_bodies": [], "keepouts": [], "fanout": [], "vias": []}


def seg_rect_distance(t, box):
    """Smallest distance from a track's centre line to a rectangle (sampled finely)."""
    x0, y0, x1, y1 = box
    n = max(2, int(math.hypot(t["x1"] - t["x0"], t["y1"] - t["y0"]) / 0.01))
    best = 1e9
    for i in range(n + 1):
        px = t["x0"] + (t["x1"] - t["x0"]) * i / n
        py = t["y0"] + (t["y1"] - t["y0"]) * i / n
        dx = max(x0 - px, 0, px - x1)
        dy = max(y0 - py, 0, py - y1)
        best = min(best, math.hypot(dx, dy))
    return best


def test_straight_connection_stays_on_one_layer():
    geo = board([pad("P1", "A", 4, 6), pad("P2", "A", 16, 6)])
    res = route.Router(geo, log=lambda *a: None).run()
    assert res["failed"] == [] and res["vias"] == []
    length = sum(math.hypot(t["x1"] - t["x0"], t["y1"] - t["y0"]) for t in res["tracks"])
    assert 11.0 < length < 12.5
    assert {t["layer"] for t in res["tracks"]} == {"F.Cu"}


def test_route_goes_around_copper_of_another_net_with_clearance():
    barrier = (9.0, 3.0, 11.0, 12.0)                     # reaches the bottom edge: the only way is over the top
    geo = board([pad("P1", "A", 4, 8), pad("P2", "A", 16, 8), wall("W1", *barrier)])
    res = route.Router(geo, log=lambda *a: None).run()
    assert res["failed"] == []
    assert res["vias"] == []                             # the barrier is on every layer: no shortcut underneath
    for t in res["tracks"]:
        gap = seg_rect_distance(t, barrier) - t["w"] / 2
        assert gap >= RULES["clearance"] - 1e-6, gap      # exact: the router measures real distances
        assert min(t["y0"], t["y1"]) > 0.3               # and it stays on the board


def test_a_wall_on_the_top_layer_only_is_passed_underneath():
    geo = board([pad("P1", "A", 4, 6), pad("P2", "A", 16, 6), wall("W1", 9.0, 0.0, 11.0, 12.0, layers=["F.Cu"])])
    res = route.Router(geo, log=lambda *a: None).run()
    assert res["failed"] == []
    assert len(res["vias"]) == 2
    assert {t["layer"] for t in res["tracks"]} >= {"F.Cu"} and len({t["layer"] for t in res["tracks"]}) == 2


def test_ground_pads_drop_to_the_plane():
    geo = board([pad("P1", "GND", 5, 6), pad("P2", "GND", 15, 6)])
    res = route.Router(geo, log=lambda *a: None).run()
    assert res["failed"] == []
    assert len(res["vias"]) == 2                         # one each: no track between them is needed
    assert all(v["net"] == "GND" for v in res["vias"])
    assert sum(math.hypot(t["x1"] - t["x0"], t["y1"] - t["y0"]) for t in res["tracks"]) < 3.0


def test_high_voltage_nets_keep_their_wider_clearance():
    barrier = (9.0, 3.0, 11.0, 12.0)
    geo = board([pad("P1", "HV", 4, 8), pad("P2", "HV", 16, 8), wall("W1", *barrier)], hv=["HV"])
    res = route.Router(geo, log=lambda *a: None).run()
    assert res["failed"] == []
    for t in res["tracks"]:
        assert seg_rect_distance(t, barrier) - t["w"] / 2 >= RULES["hv_clearance"] - 1e-6


def test_an_enclosed_pad_is_reported_not_dropped():
    # a pad boxed in on every layer cannot be reached
    walls = [wall("W1", 13, 3, 19, 4), wall("W2", 13, 8, 19, 9), wall("W3", 13, 3, 14, 9), wall("W4", 18, 3, 19, 9)]
    geo = board([pad("P1", "A", 4, 6), pad("P2", "A", 16, 6)] + walls)
    res = route.Router(geo, log=lambda *a: None).run()
    assert [net for net, _ in res["failed"]] == ["A"]


def test_rip_up_makes_room_in_a_corridor():
    # A 0.9 mm gap in a wall, open on the top layer only, takes two tracks if they hug its sides.
    # Net A is routed first and runs straight down the middle, which leaves no room for net B.
    gap = (5.55, 6.45)
    walls = [dict(wall("W1", 9.0, 0.0, 11.0, gap[0]), net="WALL1"), dict(wall("W2", 9.0, gap[1], 11.0, 12.0), net="WALL2"),
             dict(wall("W3", 9.0, gap[0], 11.0, gap[1], layers=["In1.Cu", "In2.Cu", "B.Cu"]), net="WALL3")]
    pads = [pad("P1", "A", 4, 6.0, w=0.2, h=0.2), pad("P2", "A", 16, 6.0, w=0.2, h=0.2),
            pad("P3", "B", 4, 9.0), pad("P4", "B", 16, 9.0)]
    router = route.Router(board(pads + walls), log=lambda *a: None)
    res = router.run(priority=["A"])
    assert res["failed"] == []
    assert sum(router.rips.values()) >= 1
    # both nets pass through the gap on the top layer, a clearance apart, and clear of the walls
    through = {}
    for t in res["tracks"]:
        if min(t["x0"], t["x1"]) <= 10.0 <= max(t["x0"], t["x1"]):
            assert t["layer"] == "F.Cu"
            through.setdefault(t["net"], []).append((t["y0"] + t["y1"]) / 2)
    assert set(through) == {"A", "B"}
    ya, yb = through["A"][0], through["B"][0]
    assert abs(ya - yb) >= RULES["track"] + RULES["clearance"] - 1e-6
    for y in (ya, yb):
        assert gap[0] + RULES["clearance"] + RULES["track"] / 2 - 1e-6 <= y <= gap[1] - RULES["clearance"] - RULES["track"] / 2 + 1e-6


def test_unused_escape_stubs_are_removed():
    geo = board([pad("U9", "A", 4, 6, w=0.3, h=1.2), pad("P2", "A", 16, 6)])
    geo["pads"][0]["num"] = "1"
    geo["pads"].append(dict(pad("U9", "B", 4.5, 6, w=0.3, h=1.2), num="2"))      # a pin nothing connects to
    geo["fanout"] = ["U9"]
    router = route.Router(geo, log=lambda *a: None)
    res = router.run()
    assert [n for n, _ in res["failed"]] == []
    nets_with_copper = {t["net"] for t in res["tracks"]}
    assert "B" not in nets_with_copper                   # its stub led nowhere


def test_dead_end_cleanup_keeps_a_track_that_something_joins_in_the_middle():
    geo = board([pad("P1", "A", 4, 6), pad("P2", "A", 16, 6)])
    router = route.Router(geo, log=lambda *a: None)
    t = lambda x0, y0, x1, y1: {"net": "A", "layer": "F.Cu", "x0": x0, "y0": y0, "x1": x1, "y1": y1, "w": 0.15}
    tracks = [
        t(4.0, 6.0, 10.0, 6.0),      # from pad 1 ... to a loose end at x = 10
        t(8.0, 6.0, 8.0, 9.0),       # joins the first track in its middle
        t(8.0, 9.0, 16.0, 9.0),
        t(16.0, 9.0, 16.0, 6.0),     # ... and reaches pad 2
        t(12.0, 3.0, 14.0, 3.0),     # touches nothing at all
    ]
    vias = [{"net": "A", "x": 13.0, "y": 3.0, "d": 0.5, "drill": 0.3},      # sits on the orphan track only
            {"net": "A", "x": 18.0, "y": 2.0, "d": 0.5, "drill": 0.3}]      # touches nothing
    kept, kept_vias = router.prune_dead_ends(tracks, vias)
    assert len(kept) == 4 and kept_vias == []
    first = kept[0]
    assert (first["x0"], first["y0"]) == (4.0, 6.0)
    assert 8.0 <= first["x1"] <= 8.15 and first["y1"] == 6.0        # cut back to the junction, not removed


def test_independent_check_agrees_with_the_router_and_catches_a_cut():
    geo = board([pad("P1", "A", 4, 6), pad("P2", "A", 16, 6), pad("P3", "GND", 10, 3), pad("P4", "GND", 10, 9)])
    res = route.Router(geo, log=lambda *a: None).run()
    assert res["failed"] == [] and route.check_result(geo, res) == []
    # take away one piece of the A connection, and the via of one ground pad
    cut = dict(res, tracks=[t for t in res["tracks"] if t["net"] != "A"][:] +
               [t for t in res["tracks"] if t["net"] == "A"][1:])
    assert [net for net, _ in route.check_result(geo, cut)] == ["A"]
    gnd_vias = [v for v in res["vias"] if v["net"] == "GND"]
    cut = dict(res, vias=[v for v in res["vias"] if v is not gnd_vias[0]])
    assert [net for net, _ in route.check_result(geo, cut)] == ["GND"]
