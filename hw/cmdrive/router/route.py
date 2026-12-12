"""Autorouter for the cmdrive board.

A grid maze router (A* in ``core.c``) with the bookkeeping done here:

* copper of every net is drawn into per-layer "owner" maps, grown by the
  clearance plus half a track width, so a cell is usable by a net when it is
  free or owned by that same net;
* nets are routed one at a time, joining their pads / zones into one piece;
  ground pads drop a via to the unbroken ground plane on In1 (or join a
  ground via that is already close by);
* fine-pitch parts first get a short straight escape track on every pin, and
  the corridor ahead of each pin is made expensive for other nets;
* when a connection cannot be made, the search is repeated allowing it to cross
  already-routed tracks at a high price; whatever it crosses is ripped up and
  routed again afterwards.

Input: the geometry JSON written by ``board.build``.  Output: tracks and vias as JSON.
usage: python -m cmdrive.router.route geometry.json routes.json [passes]
"""

import ctypes
import json
import math
import os
import subprocess
import sys
import time
from collections import Counter, deque

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

G = 0.05                                   # grid pitch, mm
LAYERS = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]
ROUTABLE = [0, 2, 3]                       # In1 is the ground plane: vias only
HERE = os.path.dirname(os.path.abspath(__file__))

# track widths by net (mm); everything else uses the default track width
WIDE = {"+3V3": 0.4, "+3V3A": 0.3, "+3V3E": 0.4, "+5V": 0.4, "+12V": 0.4, "VBUS_F": 0.4, "SW12": 0.5, "SW5": 0.5,
        "BRK_DRV": 0.4, "BRK_G": 0.4, "VGLS": 0.2, "VCP": 0.2, "FAN_N": 0.4, "IDGND": 0.3, "LC_EXC": 0.3}
for _x in "ABC":
    for _n in ("GH%s", "GL%s", "GH%s_G", "GL%s_G"):
        WIDE[_n % _x] = 0.2
PLANE_NETS = {"GND"}                       # nets with a full plane: connect by via
VIA_COST = 300                             # in step units (10 = 0.05 mm): a via costs about 1.5 mm of track
MAX_RIPS_PER_NET = 4                       # how often one net may be ripped up for others
# nets routed before all others, while the board is still empty: oscillator, current-sense pairs, the
# gate-drive loops (gate and switch-node return together), switch nodes, USB pairs, regulator pins
FIRST = ["OSC_IN", "OSC_OUT", "SPA", "SNA", "SPB", "SNB", "SPC", "SNC", "PH_A", "PH_B", "PH_C", "GHA_G", "GLA_G",
         "GHB_G", "GLB_G", "GHC_G", "GLC_G", "SW12", "SW5", "BST12", "BST5", "USB1_DP", "USB1_DM", "USB2_DP",
         "USB2_DM", "USB_DP", "USB_DM", "ESP_DP", "ESP_DM", "CPH", "CPL", "VCP", "VGLS", "DVDD", "VCAP1", "VCAP2"]


def load_core():
    lib = os.path.join(HERE, "libroute.so")
    src = os.path.join(HERE, "core.c")
    if not os.path.exists(lib) or os.path.getmtime(lib) < os.path.getmtime(src):
        subprocess.check_call(["gcc", "-O2", "-shared", "-fPIC", "-o", lib, src])
    core = ctypes.CDLL(lib)
    core.route_astar.restype = ctypes.c_int
    return core


def c8(a):
    return a.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8))


def c32(a):
    return a.ctypes.data_as(ctypes.POINTER(ctypes.c_int32))


def cell(v):
    return int(round(v / G))


# ------------------------------------------------------------------ shapes
class Shape:
    """A piece of copper: polygon, round-ended segment, or disc, on a set of layers."""

    __slots__ = ("kind", "pts", "r", "layers", "box")

    def __init__(self, kind, pts, r, layers):
        self.kind, self.pts, self.r, self.layers = kind, pts, r, layers
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        self.box = (min(xs) - r, min(ys) - r, max(xs) + r, max(ys) + r)

    def raster(self, grow, win):
        """Boolean mask over window (x0, y0, x1, y1) in cells: cell centres closer than ``grow`` mm
        to the shape (with grow = 0: the centres the shape covers).  Distances are exact, so two
        shapes whose masks at half the required gap each do not meet really are that far apart."""
        x0, y0, x1, y1 = win
        xs = (np.arange(x0, x1, dtype=np.float64) * G)[None, :]
        ys = (np.arange(y0, y1, dtype=np.float64) * G)[:, None]
        lim = self.r + grow
        if self.kind != "poly":
            d2 = _seg_dist2(xs, ys, self.pts[0], self.pts[-1])
            return d2 <= lim * lim + 1e-9 if grow == 0 else d2 < lim * lim - 1e-9
        pts = self.pts
        if len(pts) == 4 and _is_box(pts):
            bx0, by0 = min(p[0] for p in pts), min(p[1] for p in pts)
            bx1, by1 = max(p[0] for p in pts), max(p[1] for p in pts)
            dx = np.maximum(np.maximum(bx0 - xs, xs - bx1), 0.0)
            dy = np.maximum(np.maximum(by0 - ys, ys - by1), 0.0)
            d2 = dx * dx + dy * dy
            return d2 <= 1e-9 if grow == 0 else d2 < grow * grow - 1e-9
        img = Image.new("L", (x1 - x0, y1 - y0), 0)
        ImageDraw.Draw(img).polygon([(p[0] / G - x0, p[1] / G - y0) for p in pts], fill=1)
        inside = np.asarray(img, dtype=bool)
        if grow == 0:
            return inside
        near = np.zeros(inside.shape, bool)
        g2 = grow * grow - 1e-9
        for i in range(len(pts)):
            a, b = pts[i], pts[(i + 1) % len(pts)]
            # only the cells within reach of this edge
            ex0 = max(x0, int(math.floor((min(a[0], b[0]) - grow) / G)))
            ex1 = min(x1, int(math.ceil((max(a[0], b[0]) + grow) / G)) + 1)
            ey0 = max(y0, int(math.floor((min(a[1], b[1]) - grow) / G)))
            ey1 = min(y1, int(math.ceil((max(a[1], b[1]) + grow) / G)) + 1)
            if ex1 <= ex0 or ey1 <= ey0:
                continue
            sub = _seg_dist2(xs[:, ex0 - x0:ex1 - x0], ys[ey0 - y0:ey1 - y0, :], a, b) < g2
            near[ey0 - y0:ey1 - y0, ex0 - x0:ex1 - x0] |= sub
        return inside | near

    def window(self, grow, W, H):
        b = self.box
        return (max(0, cell(b[0] - grow) - 2), max(0, cell(b[1] - grow) - 2),
                min(W, cell(b[2] + grow) + 3), min(H, cell(b[3] + grow) + 3))


def _seg_dist2(xs, ys, a, b):
    """Squared distance from the points (xs, ys) (broadcastable arrays) to segment a-b."""
    ax, ay = a
    dx, dy = b[0] - ax, b[1] - ay
    l2 = dx * dx + dy * dy
    if l2 == 0:
        return (xs - ax) ** 2 + (ys - ay) ** 2
    t = np.clip(((xs - ax) * dx + (ys - ay) * dy) / l2, 0.0, 1.0)
    return (xs - ax - t * dx) ** 2 + (ys - ay - t * dy) ** 2


def _is_box(pts):
    """True for four points forming an axis-aligned rectangle."""
    xs = sorted({round(p[0], 6) for p in pts})
    ys = sorted({round(p[1], 6) for p in pts})
    return len(xs) == 2 and len(ys) == 2


def poly(pts, layers):
    return Shape("poly", [tuple(p) for p in pts], 0.0, layers)


def seg(x0, y0, x1, y1, width, layer):
    return Shape("seg", [(x0, y0), (x1, y1)], width / 2.0, [layer])


def disc(x, y, r, layers):
    return Shape("disc", [(x, y)], r, layers)


class Item:
    """One shape of a net.  ``route`` is None for pads, zones and escape stubs (never ripped up)."""

    __slots__ = ("shape", "route", "tag", "extra")

    def __init__(self, shape, route=None, tag=None, extra=0.0):
        self.shape, self.route, self.tag, self.extra = shape, route, tag, extra


class Route:
    """One routed connection: the tracks and vias laid by a single search."""

    __slots__ = ("net", "items", "tracks", "vias", "box")

    def __init__(self, net):
        self.net, self.items, self.tracks, self.vias, self.box = net, [], [], [], None


# ------------------------------------------------------------------- router
class Router:
    def __init__(self, geo, log=None):
        self.log = log or (lambda *a: print(*a, flush=True))
        self.geo = geo
        self.rules = geo["rules"]
        self.W = cell(geo["board"]["w"]) + 1
        self.H = cell(geo["board"]["h"]) + 1
        self.cl = self.rules["clearance"]
        self.hvcl = self.rules["hv_clearance"]
        self.tw = self.rules["track"]
        self.via_r = self.rules["via_d"] / 2.0
        self.hv = set(geo["hv_nets"])
        self.netid = {}
        self.items = {}       # net -> [Item]
        self.routes = {}      # id -> Route
        self._next_route = 1
        self.r_lv = self.cl + self.tw / 2.0
        self.r_hv = self.hvcl + self.tw / 2.0
        shape = (4, self.H, self.W)
        # owner maps (net id, 0 free, -1 several nets):
        self.A = np.zeros(shape, np.int16)   # all copper grown by the normal clearance
        self.B = np.zeros(shape, np.int16)   # high-voltage copper grown by the HV clearance
        self.C = np.zeros(shape, np.int16)   # all copper grown by the HV clearance
        self.novia = np.zeros((self.H, self.W), bool)
        self.lane = np.zeros((self.H, self.W), np.int16)   # escape corridors of fine-pitch pins (net id)
        self._uf = {}
        self.fused = {}       # net -> [(Item, Item)] treated as joined (routing gave up on them)
        self.plane_skip = {}  # net -> set(id(Item)) given up on
        self.failed = {}      # net -> [description]
        self.rips = Counter()
        self.requeue = []
        self.stubs = []
        self.core = load_core()
        self._load()
        # frozen copies: what is there before any routing
        self.As, self.Bs, self.Cs, self.novia_s = self.A.copy(), self.B.copy(), self.C.copy(), self.novia.copy()

    # -- map maintenance --------------------------------------------------
    def nid(self, net):
        if net not in self.netid:
            self.netid[net] = len(self.netid) + 1
        return self.netid[net]

    def _merge(self, arr, layer, shape, grow, n):
        win = shape.window(grow, self.W, self.H)
        x0, y0, x1, y1 = win
        if x1 <= x0 or y1 <= y0:
            return
        m = shape.raster(grow, win)
        sub = arr[layer, y0:y1, x0:x1]
        if n < 0:
            sub[m] = -1
            return
        clash = m & (sub != 0) & (sub != n)
        sub[m & (sub == 0)] = n
        sub[clash] = -1

    def stamp(self, shape, net, extra=0.0, maps=None):
        """Record copper of ``net`` (None = belongs to nobody: blocks everyone).

        ``extra`` widens the keep-away distance for this shape (used for the big power polygons).
        """
        a, b, c = maps or (self.A, self.B, self.C)
        n = -1 if net is None else self.nid(net)
        for name in shape.layers:
            layer = LAYERS.index(name)
            self._merge(a, layer, shape, self.r_lv + extra, n)
            self._merge(c, layer, shape, self.r_hv + extra, n)
            if net in self.hv:
                self._merge(b, layer, shape, self.r_hv + extra, n)

    def add_item(self, net, shape, route=None, tag=None, extra=0.0, static_too=False):
        it = Item(shape, route, tag, extra)
        self.items.setdefault(net, []).append(it)
        self.stamp(shape, net, extra)
        if static_too:
            self.stamp(shape, net, extra, (self.As, self.Bs, self.Cs))
        return it

    def _via_novia(self, x, y, arr):
        r = cell(self.via_r + 0.25)
        cx, cy = cell(x), cell(y)
        arr[max(0, cy - r):cy + r + 1, max(0, cx - r):cx + r + 1] = True

    # -- loading ------------------------------------------------------------
    def _load(self):
        geo = self.geo
        W, H = self.W, self.H
        edge = cell(0.45)
        for arr in (self.A, self.C):
            arr[:, :edge, :] = -1
            arr[:, H - edge:, :] = -1
            arr[:, :, :edge] = -1
            arr[:, :, W - edge:] = -1
        for x0, y0, x1, y1, _why in geo.get("keepouts", []):
            self.stamp(poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], LAYERS), None)
        zone_extra = self.rules.get("hv_zone_clearance", self.hvcl) - self.hvcl
        for z in geo["zones"]:
            self.add_item(z["net"], poly(z["pts"], z["layers"]), tag=("zone", z["name"]),
                          extra=zone_extra if z["net"] in self.hv else 0.1)
        for p in geo["pads"]:
            layers = p["layers"]
            if p["kind"] == "npth":
                self.stamp(disc(p["x"], p["y"], max(p["drill"]) / 2.0 + 0.1, LAYERS), None)
                continue
            for pts in p["polys"]:
                if not p["net"]:
                    self.stamp(poly(pts, layers), None)
                else:
                    self.add_item(p["net"], poly(pts, layers), tag=(p["ref"], p["num"]))
            if p["kind"] == "smd" and "F.Cu" in layers and min(p["w"], p["h"]) < 3.0:
                s = poly(p["polys"][0], ["F.Cu"])
                win = s.window(0.15, W, H)
                self.novia[win[1]:win[3], win[0]:win[2]] |= s.raster(0.15, win)
        for ref, x0, y0, x1, y1 in geo.get("small_bodies", []):
            self.novia[max(0, cell(y0)):cell(y1) + 1, max(0, cell(x0)):cell(x1) + 1] = True
        self.pre_vias = list(geo.get("vias", []))
        for v in self.pre_vias:
            self.add_item(v["net"], disc(v["x"], v["y"], v["d"] / 2.0, LAYERS), tag=("via", ""))
            self._via_novia(v["x"], v["y"], self.novia)
        self.pre_tracks = list(geo.get("tracks", []))
        for t in self.pre_tracks:
            self.add_item(t["net"], seg(t["x0"], t["y0"], t["x1"], t["y1"], t["w"], t["layer"]), tag=("track", ""))

    def fanout(self, refs, length=0.7):
        """Short straight escape tracks from the pads of fine-pitch parts, laid before anything else."""
        by_ref = {}
        for p in self.geo["pads"]:
            if p["ref"] in refs and p["net"] and p["kind"] == "smd":
                by_ref.setdefault(p["ref"], []).append(p)
        for ref, pads in by_ref.items():
            cx = sum(p["x"] for p in pads) / len(pads)
            cy = sum(p["y"] for p in pads) / len(pads)
            for p in pads:
                w, h = p["w"], p["h"]
                if max(w, h) > 2.0 or abs(w - h) < 0.05:
                    continue                      # exposed pads, square corner pads
                if w > h:
                    dx, dy = (1 if p["x"] > cx else -1), 0
                    reach = w / 2 + length
                else:
                    dx, dy = 0, (1 if p["y"] > cy else -1)
                    reach = h / 2 + length
                x1, y1 = p["x"] + dx * reach, p["y"] + dy * reach
                net = p["net"]
                win = (max(0, cell(min(p["x"], x1)) - 12), max(0, cell(min(p["y"], y1)) - 12),
                       min(self.W, cell(max(p["x"], x1)) + 13), min(self.H, cell(max(p["y"], y1)) + 13))
                valid, _ = self.valid_maps(net, win, self.tw)
                steps = int(round(reach / G))
                ok = True
                for k in range(int(round((reach - length) / G)) + 1, steps + 1):
                    gx, gy = cell(p["x"]) + dx * k - win[0], cell(p["y"]) + dy * k - win[1]
                    if not valid[0, gy, gx]:
                        ok = False
                        break
                if not ok:
                    continue
                x1, y1 = (cell(p["x"]) + dx * steps) * G, (cell(p["y"]) + dy * steps) * G
                t = {"net": net, "layer": "F.Cu", "x0": p["x"], "y0": p["y"], "x1": x1, "y1": y1, "w": self.tw}
                self.stubs.append(t)
                self.add_item(net, seg(t["x0"], t["y0"], t["x1"], t["y1"], self.tw, "F.Cu"), tag=("stub", ref),
                              static_too=True)
                # the corridor straight ahead of the pin is this net's "lane"
                ex, ey = p["x"] + dx * (reach + 3.0), p["y"] + dy * (reach + 3.0)
                s = seg(x1, y1, ex, ey, 0.3, "F.Cu")
                lw = s.window(0.0, self.W, self.H)
                m = s.raster(0.0, lw)
                sub = self.lane[lw[1]:lw[3], lw[0]:lw[2]]
                nn = self.nid(net)
                clash = m & (sub != 0) & (sub != nn)
                sub[m & (sub == 0)] = nn
                sub[clash] = -1
        self.log("fanout: %d escape stubs" % len(self.stubs))

    # -- connectivity ---------------------------------------------------------
    def components(self, net):
        """Group the net's items into pieces of touching copper.  Returns a list of lists of item indices.

        The union-find is kept between calls; only items added since the last call are compared.
        """
        items = self.items.get(net, [])
        n = len(items)
        parent = self._uf.setdefault(net, [])
        done = len(parent)
        parent.extend(range(done, n))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        for j in range(done, n):
            sj = items[j].shape
            b = sj.box
            lj = set(sj.layers)
            for i in range(j):
                si = items[i].shape
                a = si.box
                if a[0] > b[2] or b[0] > a[2] or a[1] > b[3] or b[1] > a[3] or not (lj & set(si.layers)):
                    continue
                ri, rj = find(i), find(j)
                if ri != rj and self._touch(si, sj):
                    parent[ri] = rj
        if self.fused.get(net):
            index = {id(it): k for k, it in enumerate(items)}
            for a, b in self.fused[net]:
                if id(a) in index and id(b) in index:
                    ri, rj = find(index[id(a)]), find(index[id(b)])
                    if ri != rj:
                        parent[ri] = rj
        groups = {}
        for i in range(n):
            groups.setdefault(find(i), []).append(i)
        return list(groups.values())

    @staticmethod
    def _erode(mask):
        """Shrink a boolean mask by one cell (so "inside" means clearly inside)."""
        img = Image.fromarray(mask.astype(np.uint8) * 255)
        return np.asarray(img.filter(ImageFilter.MinFilter(3))) > 0

    def _touch(self, a, b):
        """True when two shapes overlap by more than a grazing cell on a shared layer."""
        if not set(a.layers) & set(b.layers):
            return False
        x0 = max(cell(max(a.box[0], b.box[0])) - 3, 0)
        y0 = max(cell(max(a.box[1], b.box[1])) - 3, 0)
        x1 = min(cell(min(a.box[2], b.box[2])) + 4, self.W)
        y1 = min(cell(min(a.box[3], b.box[3])) + 4, self.H)
        if x1 <= x0 or y1 <= y0:
            return False
        win = (x0, y0, x1, y1)
        ma, mb = a.raster(0.0, win), b.raster(0.0, win)
        if not (ma & mb).any():
            return False
        return bool((self._erode(ma) & mb).any() or (ma & self._erode(mb)).any())

    # -- routing ----------------------------------------------------------------
    def _ok(self, net, layer, win, static):
        x0, y0, x1, y1 = win
        n = self.nid(net)
        a, b, c = (self.As, self.Bs, self.Cs) if static else (self.A, self.B, self.C)
        if net in self.hv:
            cc = c[layer, y0:y1, x0:x1]
            return (cc == 0) | (cc == n)
        aa = a[layer, y0:y1, x0:x1]
        bb = b[layer, y0:y1, x0:x1]
        return ((aa == 0) | (aa == n)) & ((bb == 0) | (bb == n))

    def valid_maps(self, net, win, width, soft=False):
        """(valid[4,h,w] uint8, viaok[h,w] uint8).

        valid: 1 full-width track, 2 only a default-width track, 4 (soft mode) blocked by routed copper
        that may be ripped up.  viaok: 1 yes, 2 (soft mode) only after a rip-up.
        """
        x0, y0, x1, y1 = win
        out = np.zeros((4, y1 - y0, x1 - x0), np.uint8)
        via_now = ~self.novia[y0:y1, x0:x1]
        via_soft = ~self.novia_s[y0:y1, x0:x1] if soft else None
        k_w = int(math.ceil((width - self.tw) / 2.0 / G - 1e-9))
        k_via = int(math.ceil((self.via_r - self.tw / 2.0) / G))

        def erode(mask, k):
            return np.asarray(Image.fromarray(mask.astype(np.uint8) * 255).filter(ImageFilter.MinFilter(2 * k + 1))) > 0

        for layer in range(4):
            ok = self._ok(net, layer, win, False)
            via_now &= erode(ok, k_via)
            oks = None
            if soft:
                oks = self._ok(net, layer, win, True)
                via_soft &= erode(oks, k_via)
            if layer in ROUTABLE:
                if k_w > 0:
                    out[layer] = np.where(erode(ok, k_w), 1, np.where(ok, 2, 0))
                else:
                    out[layer] = ok
                if soft:
                    out[layer][(out[layer] == 0) & oks] = 4
        viaok = via_now.astype(np.uint8)
        if soft:
            viaok[(viaok == 0) & via_soft] = 2
        return out, viaok

    def mask_of(self, net, idxs, win):
        x0, y0, x1, y1 = win
        m = np.zeros((4, y1 - y0, x1 - x0), bool)
        items = self.items[net]
        for i in idxs:
            s = items[i].shape
            b = s.box
            if b[2] / G < x0 or b[0] / G > x1 or b[3] / G < y0 or b[1] / G > y1:
                continue
            r = s.raster(0.0, win)
            for name in s.layers:
                m[LAYERS.index(name)] |= r
        return m

    def window_for(self, net, idxs, margin):
        items = self.items[net]
        bs = [items[i].shape.box for i in idxs]
        x0 = max(0, cell(min(b[0] for b in bs) - margin))
        y0 = max(0, cell(min(b[1] for b in bs) - margin))
        x1 = min(self.W, cell(max(b[2] for b in bs) + margin) + 1)
        y1 = min(self.H, cell(max(b[3] for b in bs) + margin) + 1)
        return (x0, y0, x1, y1)

    def search(self, net, src_idx, dst_idx, width, margin, plane=False, soft=False):
        """Find a path from the piece ``src_idx`` to any of ``dst_idx`` (or, for plane nets, to a via site).

        Returns (path cells, valid map, window, needs_new_via) or None.
        """
        win = self.window_for(net, list(src_idx) + ([] if plane else list(dst_idx)), margin)
        x0, y0, x1, y1 = win
        w, h = x1 - x0, y1 - y0
        valid, viaok = self.valid_maps(net, win, width, soft)
        # start and end clearly inside the copper, so the drawn track overlaps both ends for certain
        src = self.mask_of(net, src_idx, win)
        dst = self.mask_of(net, dst_idx, win)
        for m in (src, dst):
            m[1] = False
            for layer in ROUTABLE:
                if m[layer].any():
                    e = self._erode(m[layer])
                    if e.any():
                        m[layer] = e
        ys, xs = np.nonzero(dst.any(axis=0))
        if len(xs) == 0 and not plane:
            return None
        bbox = (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())) if len(xs) else (0, 0, 0, 0)
        if not src.any():
            return None
        # crossing in front of another pin of a fine-pitch part is allowed but expensive
        n = self.nid(net)
        lane = self.lane[y0:y1, x0:x1]
        valid[0][((valid[0] == 1) | (valid[0] == 2)) & (lane != 0) & (lane != n)] = 3
        # a track may always start and end inside its own copper
        valid = np.where((valid == 0) & (src | dst), 2, valid).astype(np.uint8)
        valid[1] = 0
        lcost = np.array([10, 1000, 12, 10], np.int32)
        max_out = 60000
        out = np.zeros(3 * max_out, np.int32)
        valid8, via8, src8, dst8 = (np.ascontiguousarray(a, dtype=np.uint8) for a in (valid, viaok, src, dst))
        bb = np.array(bbox, np.int32)
        new_via = ctypes.c_int32(0)
        n = self.core.route_astar(w, h, 4, c8(valid8), c8(via8), c8(src8), c8(dst8), 1 if plane else 0,
                                  c32(lcost), VIA_COST, c32(bb), c32(out), max_out, 30_000_000,
                                  ctypes.byref(new_via))
        if n <= 0:
            return None
        path = out[:3 * n].reshape(n, 3)[::-1]
        return [(int(l), int(y) + y0, int(x) + x0) for l, y, x in path], valid, win, bool(new_via.value)

    def path_shapes(self, path, valid, win, width, end_via):
        """Tracks (as dicts) and via positions for a cell path."""
        x0, y0 = win[0], win[1]

        def wide_ok(c):
            return valid[c[0], c[1] - y0, c[2] - x0] == 1

        tracks, vias = [], []
        i, n = 0, len(path)
        while i < n:
            l = path[i][0]
            j = i
            while j + 1 < n and path[j + 1][0] == l:
                j += 1
            run = path[i:j + 1]
            k = 0
            while k + 1 < len(run):
                step = (run[k + 1][1] - run[k][1], run[k + 1][2] - run[k][2])
                wseg = width if (wide_ok(run[k]) and wide_ok(run[k + 1])) else self.tw
                m = k + 1
                while m + 1 < len(run) and (run[m + 1][1] - run[m][1], run[m + 1][2] - run[m][2]) == step and \
                        (width if wide_ok(run[m + 1]) else self.tw) == wseg:
                    m += 1
                a, b = run[k], run[m]
                tracks.append({"layer": LAYERS[l], "x0": a[2] * G, "y0": a[1] * G, "x1": b[2] * G, "y1": b[1] * G,
                               "w": wseg})
                k = m
            if j + 1 < n:    # layer change: through via
                vias.append((path[j][2] * G, path[j][1] * G))
            i = j + 1
        if end_via:
            vias.append((path[-1][2] * G, path[-1][1] * G))
        return tracks, vias

    def commit(self, net, tracks, vias):
        rid = self._next_route
        self._next_route += 1
        route = Route(net)
        self.routes[rid] = route
        for t in tracks:
            t = dict(t, net=net)
            route.tracks.append(t)
            route.items.append(self.add_item(net, seg(t["x0"], t["y0"], t["x1"], t["y1"], t["w"], t["layer"]), rid))
        for x, y in vias:
            route.vias.append({"net": net, "x": x, "y": y, "d": self.rules["via_d"], "drill": self.rules["via_drill"]})
            route.items.append(self.add_item(net, disc(x, y, self.via_r, LAYERS), rid))
            self._via_novia(x, y, self.novia)
        bs = [it.shape.box for it in route.items]
        route.box = (min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs))
        return rid

    # -- rip-up -------------------------------------------------------------------
    def rip(self, rid):
        """Remove a routed connection and repair the maps around it."""
        route = self.routes.pop(rid)
        net = route.net
        dead = {id(it) for it in route.items}
        self.items[net] = [it for it in self.items[net] if id(it) not in dead]
        self._uf.pop(net, None)
        self.fused.pop(net, None)
        self.plane_skip.pop(net, None)
        self.failed.pop(net, None)
        m = self.r_hv + 0.6
        b = route.box
        x0, y0 = max(0, cell(b[0] - m) - 2), max(0, cell(b[1] - m) - 2)
        x1, y1 = min(self.W, cell(b[2] + m) + 3), min(self.H, cell(b[3] + m) + 3)
        for dyn, stat in ((self.A, self.As), (self.B, self.Bs), (self.C, self.Cs)):
            dyn[:, y0:y1, x0:x1] = stat[:, y0:y1, x0:x1]
        self.novia[y0:y1, x0:x1] = self.novia_s[y0:y1, x0:x1]
        wb = (x0 * G - m, y0 * G - m, x1 * G + m, y1 * G + m)
        for other in self.routes.values():
            ob = other.box
            if ob[0] > wb[2] or wb[0] > ob[2] or ob[1] > wb[3] or wb[1] > ob[3]:
                continue
            for it in other.items:
                self.stamp(it.shape, other.net)
            for v in other.vias:
                self._via_novia(v["x"], v["y"], self.novia)

    def try_rip(self, net, src, dst, width, plane):
        """Find what stands in the way of this connection and rip it up.  True if something was ripped."""
        res = None
        for margin in ((1.5, 4.0) if plane else (3.0, 10.0)):
            res = self.search(net, src, dst, width, margin, plane, soft=True)
            if res is not None:
                break
        if res is None:
            return False
        path, valid, win, new_via = res
        _tracks, vias = self.path_shapes(path, valid, win, width, new_via)
        # The cells the new connection needs free, by exactly the rules the search applies: every cell
        # of the path, and around each via the square that a via site must have clear on all layers.
        k_via = int(math.ceil((self.via_r - self.tw / 2.0) / G))
        pad = k_via + 2
        x0 = max(0, min(c[2] for c in path) - pad)
        y0 = max(0, min(c[1] for c in path) - pad)
        x1 = min(self.W, max(c[2] for c in path) + pad + 1)
        y1 = min(self.H, max(c[1] for c in path) + pad + 1)
        pwin = (x0, y0, x1, y1)
        need = np.zeros((4, y1 - y0, x1 - x0), bool)
        for l, y, x in path:
            need[l, y - y0, x - x0] = True
        for vx, vy in vias:
            cx, cy = cell(vx), cell(vy)
            need[:, max(0, cy - k_via - y0):cy + k_via + 1 - y0, max(0, cx - k_via - x0):cx + k_via + 1 - x0] = True
        reach = max(self.r_lv, self.r_hv)              # how far routed copper keeps other tracks away
        pb = (x0 * G - reach, y0 * G - reach, x1 * G + reach, y1 * G + reach)
        via_gap = self.via_r + 0.25 + G                # the no-via square around an existing via
        hit = []
        for rid, route in self.routes.items():
            if route.net == net:
                continue
            ob = route.box
            if ob[0] > pb[2] or pb[0] > ob[2] or ob[1] > pb[3] or pb[1] > ob[3]:
                continue
            blocked = any(abs(v["x"] - vx) <= via_gap and abs(v["y"] - vy) <= via_gap
                          for v in route.vias for vx, vy in vias)
            if not blocked:
                for it in route.items:
                    s = it.shape
                    if s.box[0] > pb[2] or pb[0] > s.box[2] or s.box[1] > pb[3] or pb[1] > s.box[3]:
                        continue
                    r = s.raster(reach, pwin)
                    if any((r & need[LAYERS.index(name)]).any() for name in s.layers):
                        blocked = True
                        break
            if blocked:
                hit.append(rid)
        if not hit:
            return False
        nets = sorted({self.routes[rid].net for rid in hit})      # sorted: the result must not depend on hash order
        if any(self.rips[k] >= MAX_RIPS_PER_NET for k in nets):
            return False
        for k in nets:
            self.rips[k] += 1
            if k not in self.requeue:
                self.requeue.append(k)
        for rid in hit:
            self.rip(rid)
        return True

    def route_net(self, net):
        """Join all pieces of the net.  Returns True when nothing had to be given up."""
        width = WIDE.get(net, self.tw)
        plane = net in PLANE_NETS
        self.failed.pop(net, None)
        self.fused.pop(net, None)
        self.plane_skip.pop(net, None)
        self._uf.pop(net, None)
        guard = 0
        while True:
            guard += 1
            if guard > 3000:
                raise RuntimeError("routing loop on " + net)
            comps = self.components(net)
            items = self.items[net]
            if plane:
                skip = self.plane_skip.get(net, set())
                on_plane = [c for c in comps if any("In1.Cu" in items[i].shape.layers or id(items[i]) in skip
                                                    for i in c)]
                todo = [c for c in comps if c not in on_plane]
                dst = [i for c in on_plane for i in c]
                margins = (1.5, 4.0, 12.0)
            else:
                todo = comps if len(comps) > 1 else []
                margins = (3.0, 10.0, 30.0)
            if not todo:
                return net not in self.failed
            # smallest piece first: usually a single pad
            todo.sort(key=lambda c: (len(c), sum((items[i].shape.box[2] - items[i].shape.box[0]) for i in c)))
            src = todo[0]
            if not plane:
                dst = [i for c in comps if c is not src for i in c]
            res = None
            for margin in margins:
                res = self.search(net, src, dst, width, margin, plane)
                if res is not None:
                    break
            if res is None:
                if self.try_rip(net, src, dst, width, plane):
                    continue          # the way is clear now: try again
                self.failed.setdefault(net, []).append(self._describe(net, src))
                if plane:
                    self.plane_skip.setdefault(net, set()).update(id(items[i]) for i in src)
                else:
                    self.fused.setdefault(net, []).append((items[src[0]], items[dst[0]]))
                    self._uf.pop(net, None)
                continue
            path, valid, win, new_via = res
            tracks, vias = self.path_shapes(path, valid, win, width, new_via)
            if not tracks and not vias:
                # start and goal coincide: the pieces overlap by a hair; bridge them with a dot of track
                l, y, x = path[0]
                tracks = [{"layer": LAYERS[l], "x0": x * G - G, "y0": y * G, "x1": x * G + G, "y1": y * G,
                           "w": self.tw}]
            self.commit(net, tracks, vias)

    def _describe(self, net, idxs):
        out = []
        for i in idxs:
            it = self.items[net][i]
            if it.tag and it.tag[0] not in ("zone", "stub", "via", "track"):
                out.append("%s.%s" % it.tag)
        return ",".join(out) or "copper"

    def prune_stubs(self):
        """Cut every escape stub back to the last point where a route joins it, and drop the stubs
        that no route uses (either would be dead-end copper)."""
        keep = []
        for t in self.stubs:
            length = math.hypot(t["x1"] - t["x0"], t["y1"] - t["y0"])
            ux, uy = (t["x1"] - t["x0"]) / length, (t["y1"] - t["y0"]) / length
            near = []
            for r in self.routes.values():
                b = r.box
                if r.net == t["net"] and not (b[0] > max(t["x0"], t["x1"]) + 0.3 or min(t["x0"], t["x1"]) - 0.3 > b[2]
                                              or b[1] > max(t["y0"], t["y1"]) + 0.3 or min(t["y0"], t["y1"]) - 0.3 > b[3]):
                    near += [it.shape for it in r.items]
            reach = None
            d = length
            while d > 0.3 and near:                 # walk back from the far end towards the pad
                probe = disc(t["x0"] + ux * d, t["y0"] + uy * d, t["w"] / 2, [t["layer"]])
                if any(self._touch(sh, probe) for sh in near):
                    reach = d
                    break
                d -= G
            if reach is None:
                continue                            # routes, if any, start on the pad itself
            keep.append(dict(t, x1=t["x0"] + ux * reach, y1=t["y0"] + uy * reach))
        self.stubs = keep

    def prune_dead_ends(self, tracks, vias):
        """Remove copper that leads nowhere; returns the cleaned (tracks, vias) (lists of dicts).

        Rip-up leaves such pieces behind: a route that used to end on a track which was later moved.
        Rules, applied until nothing changes:
          * tracks and vias that do not hang together with any pad or zone of their net are dropped;
          * a track that meets fewer than two other pieces of its net connects nothing: dropped;
          * a track with a loose end is cut back to the last place where another piece joins it
            (something may have been connected to its middle since it was laid);
          * a via that meets copper on one layer only is dropped.
        """
        tracks = [dict(t) for t in tracks]
        tshape = [seg(t["x0"], t["y0"], t["x1"], t["y1"], t["w"], t["layer"]) for t in tracks]
        vshape = [disc(v["x"], v["y"], v["d"] / 2.0, LAYERS) for v in vias]
        fixed_vias = {(v["x"], v["y"]) for v in self.pre_vias}        # stitching: placed on purpose
        static = {net: [it.shape for it in items if it.route is None and not (it.tag and it.tag[0] == "stub")]
                  for net, items in self.items.items()}
        t_of, v_of = {}, {}
        for i, t in enumerate(tracks):
            t_of.setdefault(t["net"], []).append(i)
        for j, v in enumerate(vias):
            v_of.setdefault(v["net"], []).append(j)
        t_alive, v_alive = [True] * len(tracks), [True] * len(vias)

        def meet(a, b):
            return not (a.box[0] > b.box[2] or b.box[0] > a.box[2] or a.box[1] > b.box[3] or b.box[1] > a.box[3]) \
                and self._touch(a, b)

        def partners(net, shape, skip_track=None, skip_via=None):
            """Shapes of the net's other copper that meets ``shape``."""
            found = [sh for sh in static.get(net, []) if meet(sh, shape)]
            found += [tshape[i] for i in t_of.get(net, []) if t_alive[i] and i != skip_track and meet(tshape[i], shape)]
            found += [vshape[j] for j in v_of.get(net, []) if v_alive[j] and j != skip_via and meet(vshape[j], shape)]
            return found

        def drop_islands(net):
            """Kill the net's routed copper that is not joined, however indirectly, to a pad or zone."""
            dyn = [("t", i) for i in t_of.get(net, []) if t_alive[i]] + \
                  [("v", j) for j in v_of.get(net, []) if v_alive[j]]

            def shape(k):
                return tshape[k[1]] if k[0] == "t" else vshape[k[1]]

            reached = {k for k in dyn if any(meet(sh, shape(k)) for sh in static.get(net, []))}
            frontier = list(reached)
            while frontier:
                k = frontier.pop()
                for m in dyn:
                    if m not in reached and meet(shape(m), shape(k)):
                        reached.add(m)
                        frontier.append(m)
            killed = False
            for kind, idx in dyn:
                if (kind, idx) not in reached:
                    (t_alive if kind == "t" else v_alive)[idx] = False
                    killed = True
            return killed

        def reach_along(i, others, ax, ay, ux, uy):
            """How far from (ax, ay) along the track's axis the copper of ``others`` overlaps track i."""
            far = None
            me = tshape[i]
            for sh in others:
                x0 = max(cell(max(me.box[0], sh.box[0])) - 2, 0)
                y0 = max(cell(max(me.box[1], sh.box[1])) - 2, 0)
                x1 = min(cell(min(me.box[2], sh.box[2])) + 3, self.W)
                y1 = min(cell(min(me.box[3], sh.box[3])) + 3, self.H)
                if x1 <= x0 or y1 <= y0:
                    continue
                both = me.raster(0.0, (x0, y0, x1, y1)) & sh.raster(0.0, (x0, y0, x1, y1))
                ys, xs = np.nonzero(both)
                if len(xs):
                    along = ((xs + x0) * G - ax) * ux + ((ys + y0) * G - ay) * uy
                    far = float(along.max()) if far is None else max(far, float(along.max()))
            return far

        def tidy_track(i):
            """False if track i has to go; otherwise its loose ends (if any) are cut back."""
            t = tracks[i]
            others = partners(t["net"], tshape[i], skip_track=i)
            if len(others) < 2:
                return False
            for far_end in (1, 0):
                ax, ay = (t["x0"], t["y0"]) if far_end == 1 else (t["x1"], t["y1"])
                bx, by = (t["x1"], t["y1"]) if far_end == 1 else (t["x0"], t["y0"])
                length = math.hypot(bx - ax, by - ay)
                if length < 1e-9 or partners(t["net"], disc(bx, by, t["w"] / 2.0, [t["layer"]]), skip_track=i):
                    continue
                ux, uy = (bx - ax) / length, (by - ay) / length
                reach = reach_along(i, others, ax, ay, ux, uy)
                if reach is None or reach < G / 2:
                    return False
                reach = min(reach, length)
                nx, ny = ax + ux * reach, ay + uy * reach
                if far_end == 1:
                    t["x1"], t["y1"] = nx, ny
                else:
                    t["x0"], t["y0"] = nx, ny
                tshape[i] = seg(t["x0"], t["y0"], t["x1"], t["y1"], t["w"], t["layer"])
            return True

        def via_layers(j):
            net, layers = vias[j]["net"], set()
            for sh in static.get(net, []):
                if meet(sh, vshape[j]):
                    layers |= set(sh.layers)
            for i in t_of.get(net, []):
                if t_alive[i] and meet(tshape[i], vshape[j]):
                    layers.add(tracks[i]["layer"])
            return layers

        nets = [n for n in sorted(set(t_of) | set(v_of)) if n not in PLANE_NETS]
        changed = True
        while changed:
            changed = False
            for net in nets:
                changed |= drop_islands(net)
            for i, t in enumerate(tracks):
                if t_alive[i] and t["net"] not in PLANE_NETS and not tidy_track(i):
                    t_alive[i] = False
                    changed = True
            for j, v in enumerate(vias):
                if v_alive[j] and v["net"] not in PLANE_NETS and (v["x"], v["y"]) not in fixed_vias \
                        and len(via_layers(j)) < 2:
                    v_alive[j] = False
                    changed = True
        return [t for i, t in enumerate(tracks) if t_alive[i]], [v for j, v in enumerate(vias) if v_alive[j]]

    def order(self, priority=()):
        nets = [n for n in self.items if n]

        def span(n):
            bs = [it.shape.box for it in self.items[n]]
            return (max(b[2] for b in bs) - min(b[0] for b in bs)) + (max(b[3] for b in bs) - min(b[1] for b in bs))

        first = [n for n in priority if n in self.items and n not in PLANE_NETS]
        first += [n for n in FIRST if n in self.items and n not in first]
        rest = sorted((n for n in nets if n not in first and n not in PLANE_NETS), key=span)
        return first + [n for n in PLANE_NETS if n in self.items] + rest

    def _drain(self, queue):
        """Route the nets in the queue; nets that get ripped up on the way are put back at its front."""
        while queue:
            net = queue.popleft()
            t = time.time()
            self.requeue = []
            ok = self.route_net(net)
            dt = time.time() - t
            for k in reversed(self.requeue):
                if k in queue:
                    queue.remove(k)
                queue.appendleft(k)
            if dt > 3 or not ok or self.requeue:
                self.log("  %-14s %s  %.1fs%s%s" % (
                    net, "ok" if ok else "FAILED", dt,
                    ("  at " + "; ".join(self.failed.get(net, []))) if not ok else "",
                    ("  ripped: " + " ".join(self.requeue)) if self.requeue else ""))

    def run(self, priority=(), rescues=4, only=None):
        """Route everything (or, for experiments, only the nets in ``only``)."""
        t0 = time.time()
        self.fanout(self.geo.get("fanout", []))
        self._drain(deque(n for n in self.order(priority) if only is None or n in only))
        total_rips = sum(self.rips.values())
        for k in range(rescues):
            if not self.failed:
                break
            # what is left gets another go with a fresh rip-up allowance: it may now displace
            # tracks that had been moved too often to be touched again in the main run
            self.log("rescue %d: %s" % (k + 1, " ".join(self.failed)))
            self.rips.clear()
            self._drain(deque(self.failed))
            total_rips += sum(self.rips.values())
        self.prune_stubs()
        tracks = self.pre_tracks + self.stubs + [t for r in self.routes.values() for t in r.tracks]
        vias = self.pre_vias + [v for r in self.routes.values() for v in r.vias]
        tracks, vias = self.prune_dead_ends(tracks, vias)
        failed = [(net, what) for net, lst in self.failed.items() for what in lst]
        self.log("routed in %.0fs: %d tracks, %d vias, %d rip-ups, %d failures" % (
            time.time() - t0, len(tracks), len(vias), total_rips, len(failed)))
        return {"tracks": tracks, "vias": vias, "failed": failed}


def check_result(geo, result):
    """Independent check of a finished routing: rebuild the copper from the result and list every
    net that is not in one piece ([(net, description)]; empty when all is connected)."""
    r = Router(geo, log=lambda *a: None)
    pre = {(v["x"], v["y"]) for v in r.pre_vias}
    for t in result["tracks"]:
        r.add_item(t["net"], seg(t["x0"], t["y0"], t["x1"], t["y1"], t["w"], t["layer"]), tag=("track", ""))
    for v in result["vias"]:
        if (v["x"], v["y"]) not in pre:
            r.add_item(v["net"], disc(v["x"], v["y"], v["d"] / 2.0, LAYERS), tag=("via", ""))
    problems = []
    for net, items in r.items.items():
        if not net:
            continue
        comps = r.components(net)
        if net in PLANE_NETS:
            # every piece must reach the plane layer (through a via or a through-hole pad)
            for comp in comps:
                if not any("In1.Cu" in items[i].shape.layers for i in comp):
                    problems.append((net, r._describe(net, comp)))
        elif len(comps) > 1:
            comps.sort(key=len)
            for comp in comps[:-1]:
                problems.append((net, r._describe(net, comp)))
    return problems


def route_all(geo, passes=2, log=print):
    """Route, then re-route from scratch with the nets that failed moved to the front."""
    best = None
    priority = []
    for k in range(passes):
        log("pass %d (%d nets promoted)" % (k + 1, len(priority)))
        result = Router(geo).run(priority=priority)
        for net, what in check_result(geo, result):
            if (net, what) not in [tuple(f) for f in result["failed"]]:
                log("  check: %s is not in one piece at %s" % (net, what))
                result["failed"].append((net, what))
        if best is None or len(result["failed"]) < len(best["failed"]):
            best = result
        if not result["failed"]:
            break
        failed = []
        for net, _ in result["failed"]:
            if net not in failed:
                failed.append(net)
        new = [n for n in failed if n not in priority]
        if not new and k > 0:
            break
        priority = new + priority
    return best


if __name__ == "__main__":
    geo = json.load(open(sys.argv[1]))
    result = route_all(geo, passes=int(sys.argv[3]) if len(sys.argv) > 3 else 2)
    with open(sys.argv[2], "w") as f:
        json.dump(result, f)
    for net, what in result["failed"]:
        print("FAILED", net, what)
