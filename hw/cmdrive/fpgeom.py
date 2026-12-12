"""Footprint geometry read straight from .kicad_mod files (no KiCad needed).

Used for placement planning and overlap checks: pad rectangles and the body
outline (fab/silk/courtyard drawings) in footprint coordinates (mm, Y down).
"""

import math
import os

from .parts import LIBDIR
from .sexpr import find, findall, loads

_cache = {}


class FP:
    def __init__(self, lib, name):
        self.lib, self.name = lib, name
        path = os.path.join(LIBDIR, lib + ".pretty", name + ".kicad_mod")
        tree = loads(open(path).read())
        self.pads = []      # (number, x, y, w, h, kind, layers, drill)
        for p in findall(tree, "pad"):
            at = find(p, "at")
            x, y = float(at[1]), float(at[2])
            rot = float(at[3]) if len(at) > 3 else 0.0
            size = find(p, "size")
            w, h = float(size[1]), float(size[2])
            if p[3] == "custom":
                xs, ys = [], []
                prim = find(p, "primitives")
                for poly in findall(prim, "gr_poly") if prim else []:
                    for xy in findall(find(poly, "pts"), "xy"):
                        xs.append(float(xy[1]))
                        ys.append(float(xy[2]))
                if xs:
                    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
                    w, h = max(xs) - min(xs), max(ys) - min(ys)
                    if round(rot) % 180 == 90:
                        cx, cy, w, h = -cy, cx, h, w   # primitives rotate with the pad
                    x, y = x + cx, y + cy
            elif round(rot) % 180 == 90:
                w, h = h, w
            drill = find(p, "drill")
            layers = [str(v) for v in find(p, "layers")[1:]]
            self.pads.append((str(p[1]), x, y, w, h, str(p[2]), layers, drill))
        xs, ys = [], []
        for num, x, y, w, h, kind, layers, drill in self.pads:
            xs += [x - w / 2, x + w / 2]
            ys += [y - h / 2, y + h / 2]
        self.pad_box = (min(xs), min(ys), max(xs), max(ys)) if xs else (0, 0, 0, 0)
        for kind in ("fp_line", "fp_rect", "fp_circle", "fp_arc", "fp_poly"):
            for g in findall(tree, kind):
                layer = str(find(g, "layer")[1])
                if layer not in ("F.Fab", "F.SilkS", "F.CrtYd"):
                    continue
                if kind == "fp_circle":
                    c, e = find(g, "center"), find(g, "end")
                    r = math.hypot(float(e[1]) - float(c[1]), float(e[2]) - float(c[2]))
                    xs += [float(c[1]) - r, float(c[1]) + r]
                    ys += [float(c[2]) - r, float(c[2]) + r]
                    continue
                for key in ("start", "end", "mid"):
                    pt = find(g, key)
                    if pt:
                        xs.append(float(pt[1]))
                        ys.append(float(pt[2]))
                pts = find(g, "pts")
                if pts:
                    for xy in findall(pts, "xy"):
                        xs.append(float(xy[1]))
                        ys.append(float(xy[2]))
        self.box = (min(xs), min(ys), max(xs), max(ys)) if xs else (-1, -1, 1, 1)

    def pad(self, number):
        return [p for p in self.pads if p[0] == str(number)]


def footprint(ref):
    """``ref`` is 'lib:name'."""
    if ref not in _cache:
        lib, name = ref.split(":", 1)
        _cache[ref] = FP(lib, name)
    return _cache[ref]


def rotate(x, y, deg):
    """Rotate a footprint-frame point by a KiCad footprint orientation (degrees, CCW on screen, Y down)."""
    a = math.radians(deg)
    return x * math.cos(a) + y * math.sin(a), -x * math.sin(a) + y * math.cos(a)
