"""Write the circuit as a KiCad 7 schematic (root sheet + one sub-sheet per block).

The schematic is generated, not drawn: every pin gets a short wire stub and a
global net label, and parts are packed in rows in the order the circuit code
creates them (so related parts sit together).  It is complete and consistent
with the board — KiCad's own netlist export of these files is compared against
the circuit model in the tests — and it can be opened and rearranged in KiCad.
"""

import datetime
import os
import uuid

from .netlist import NC
from .parts import LIBDIR, symbol_lib
from .sexpr import Q, dumps, find, findall

GRID = 1.27
STUB = 2.54
CHAR_W = 1.15          # mm of label text per character at 1.27 mm size (plus the label box)
NS = uuid.UUID("6f1d3f0a-6c57-4d0e-9a52-5b0a6f3c0c11")


def uid(*parts):
    return str(uuid.uuid5(NS, "/".join(str(p) for p in parts)))


def snap(v):
    return round(round(v / GRID) * GRID, 4)


# --------------------------------------------------------------------- symbols
class Sym:
    """Geometry of one library symbol: per-unit pin positions and bounding boxes (symbol coordinates, Y up)."""

    def __init__(self, lib, name):
        self.lib, self.name = lib, name
        self.node = symbol_lib(lib)[name]
        self.pins = {}     # number -> (x, y, angle, name)
        self.unit_of = {}  # number -> unit
        boxes = {}
        for unit in findall(self.node, "symbol"):
            uno = int(str(unit[1]).rsplit("_", 2)[1])
            xs, ys = boxes.setdefault(uno, ([], []))
            for pin in findall(unit, "pin"):
                at = find(pin, "at")
                x, y, a = float(at[1]), float(at[2]), int(float(at[3])) if len(at) > 3 else 0
                length = float(find(pin, "length")[1])
                num = str(find(pin, "number")[1])
                self.pins[num] = (x, y, a, str(find(pin, "name")[1]))
                self.unit_of[num] = uno
                # inner end of the pin = edge of the body
                dx, dy = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}[a]
                xs += [x, x + dx * length]
                ys += [y, y + dy * length]
            for shape in ("rectangle", "polyline", "circle", "arc"):
                for g in findall(unit, shape):
                    for key in ("start", "end", "center", "mid"):
                        pt = find(g, key)
                        if pt:
                            xs.append(float(pt[1]))
                            ys.append(float(pt[2]))
                    pts = find(g, "pts")
                    if pts:
                        for xy in findall(pts, "xy"):
                            xs.append(float(xy[1]))
                            ys.append(float(xy[2]))
        common = boxes.pop(0, ([], []))
        self.units = sorted(boxes) or [1]
        self.bbox = {}
        for uno in self.units:
            xs = boxes.get(uno, ([], []))[0] + common[0]
            ys = boxes.get(uno, ([], []))[1] + common[1]
            if not xs:
                xs, ys = [-2.54, 2.54], [-2.54, 2.54]
            self.bbox[uno] = (min(xs), min(ys), max(xs), max(ys))
        for num, uno in self.unit_of.items():
            if uno == 0:
                self.unit_of[num] = self.units[0]

    def unit_pins(self, uno):
        return {n: p for n, p in self.pins.items() if self.unit_of[n] == uno}

    def embedded(self):
        """Symbol definition as it must appear in a schematic's lib_symbols section."""
        node = list(self.node)
        node[1] = Q("%s:%s" % (self.lib, self.name))
        return node


_syms = {}


def sym_for(ptype):
    if ptype.symbol not in _syms:
        lib, name = ptype.symbol.split(":", 1)
        _syms[ptype.symbol] = Sym(lib, name)
    return _syms[ptype.symbol]


def xform(angle, x, y):
    """Symbol coordinates (Y up) -> offset on the sheet (Y down) for a symbol rotated by ``angle``."""
    return {0: (x, -y), 90: (-y, -x), 180: (-x, y), 270: (y, x)}[angle]


# pin angle in the library -> direction the wire stub leaves the pin, on the sheet, for rotation 0
_OUT0 = {0: (-1, 0), 180: (1, 0), 90: (0, 1), 270: (0, -1)}


def stub_dir(sym_angle, pin_angle):
    dx, dy = _OUT0[pin_angle]
    # rotate the sheet-space vector counter-clockwise (as seen on screen) by sym_angle
    for _ in range(sym_angle // 90):
        dx, dy = dy, -dx
    return dx, dy


# ---------------------------------------------------------------------- layout
class Cell:
    def __init__(self, part, unit=1):
        self.part = part
        self.unit = unit
        self.sym = sym_for(part.type)
        pins = self.sym.unit_pins(unit)
        self.pins = pins
        self.angle = 0
        if len(self.sym.pins) == 2:
            # two-pin parts: lay them horizontally so both labels read left-to-right
            (x1, y1, _, _), (x2, y2, _, _) = pins.values()
            if abs(y1 - y2) > abs(x1 - x2):
                self.angle = 90
        self.pinpos = {}   # number -> (dx, dy, sx, sy): offset from origin and stub direction
        x0 = y0 = 1e9
        x1 = y1 = -1e9
        bx0, by0, bx1, by1 = self.sym.bbox[unit]
        for cx, cy in ((bx0, by0), (bx0, by1), (bx1, by0), (bx1, by1)):
            dx, dy = xform(self.angle, cx, cy)
            x0, y0, x1, y1 = min(x0, dx), min(y0, dy), max(x1, dx), max(y1, dy)
        self.body = (x0, y0, x1, y1)
        for num, (px, py, pa, _) in pins.items():
            dx, dy = xform(self.angle, px, py)
            sx, sy = stub_dir(self.angle, pa)
            self.pinpos[num] = (dx, dy, sx, sy)
            net = part.conn.get(num, NC)
            reach = 0.0 if net == NC else STUB + 2.0 + CHAR_W * len(net) + 1.5
            ex, ey = dx + sx * reach, dy + sy * reach
            x0, y0, x1, y1 = min(x0, ex, dx), min(y0, ey, dy), max(x1, ex, dx), max(y1, ey, dy)
        text = max(len(part.ref), len(str(part.value))) * CHAR_W
        # a pin that leaves upwards has its label where the reference and value would go:
        # write those to the right of the body's top edge instead
        up = any(sy == -1 and part.conn.get(num, NC) != NC for num, (_, _, _, sy) in self.pinpos.items())
        self.text_x = self.body[2] + 1.5 if up else self.body[0]
        x1 = max(x1, self.text_x + text)
        y0 = min(y0, self.body[1] - 6.0)        # room for reference and value above the body
        self.box = (x0 - 2.0, y0 - 1.5, x1 + 2.0, y1 + 2.5)

    @property
    def w(self):
        return self.box[2] - self.box[0]

    @property
    def h(self):
        return self.box[3] - self.box[1]


PAPER = {"A3": (420.0, 297.0), "A2": (594.0, 420.0), "A1": (841.0, 594.0)}


def pack(cells, paper):
    """Shelf-pack cells in order; returns {ref: (x, y)} origins or None if the sheet is too small."""
    width, height = PAPER[paper]
    left, top, right, bottom = 12.0, 14.0, width - 12.0, height - 30.0
    pos = {}
    x, y, row_h = left, top, 0.0
    for cell in cells:
        if x + cell.w > right and x > left:
            x, y, row_h = left, y + row_h + 2.0, 0.0
        ox, oy = snap(x - cell.box[0] + GRID), snap(y - cell.box[1] + GRID)
        pos[(cell.part.ref, cell.unit)] = (ox, oy)
        x += cell.w + 3.0
        row_h = max(row_h, cell.h)
        if y + row_h > bottom:
            return None
    return pos


# --------------------------------------------------------------------- writing
def _effects(size=1.27, justify=None, hide=False):
    e = ["effects", ["font", ["size", size, size]]]
    if justify:
        e.append(["justify"] + justify)
    if hide:
        e.append("hide")
    return e


def _prop(name, value, x, y, angle=0, hide=False, justify=None):
    return ["property", Q(name), Q(str(value)), ["at", x, y, angle], _effects(hide=hide, justify=justify)]


def sheet_nodes(circuit, sheet_key, root_uuid, sheet_uuid, paper, project):
    parts = [p for p in circuit.parts.values() if p.sheet == sheet_key]
    cells = [Cell(p, u) for p in parts for u in sym_for(p.type).units]
    # big parts first keeps the page tidy; ordering within each class follows the circuit code
    order = sorted(range(len(cells)), key=lambda i: (0 if len(cells[i].sym.pins) > 8 else 1, i))
    cells = [cells[i] for i in order]
    pos = pack(cells, paper)
    if pos is None:
        return None
    nodes = []
    used_syms = {}
    for cell in cells:
        p = cell.part
        ox, oy = pos[(p.ref, cell.unit)]
        sym = cell.sym
        used_syms[p.type.symbol] = sym
        bx0, by0, bx1, by1 = cell.body
        inst = ["symbol", ["lib_id", Q(p.type.symbol)], ["at", ox, oy, cell.angle], ["unit", cell.unit],
                ["in_bom", "yes" if p.type.jlc != "none" else "no"], ["on_board", "yes"],
                ["dnp", "yes" if p.dnp else "no"], ["uuid", Q(uid(circuit.name, "sym", p.ref, cell.unit))],
                # KiCad draws field text in the symbol's frame, so a rotated symbol needs the same angle
                # on its fields for them to read horizontally
                _prop("Reference", p.ref, snap(ox + cell.text_x), snap(oy + by0 - 4.445), cell.angle,
                      justify=["left"]),
                _prop("Value", p.value, snap(ox + cell.text_x), snap(oy + by0 - 2.2225), cell.angle,
                      justify=["left"]),
                _prop("Footprint", p.type.footprint, ox, oy, hide=True),
                _prop("Datasheet", "", ox, oy, hide=True),
                _prop("LCSC", p.type.lcsc or "", ox, oy, hide=True),
                _prop("Description", p.type.desc, ox, oy, hide=True)]
        if p.note:
            inst.append(_prop("Note", p.note, ox, oy, hide=True))
        for num in cell.pins:
            inst.append(["pin", Q(num), ["uuid", Q(uid(circuit.name, "pin", p.ref, num))]])
        inst.append(["instances", ["project", Q(project),
                                   ["path", Q("/%s/%s" % (root_uuid, sheet_uuid)), ["reference", Q(p.ref)],
                                    ["unit", cell.unit]]]])
        nodes.append(inst)
        for num, (dx, dy, sx, sy) in cell.pinpos.items():
            net = p.conn.get(num, NC)
            x, y = round(ox + dx, 4), round(oy + dy, 4)
            if net == NC:
                nodes.append(["no_connect", ["at", x, y], ["uuid", Q(uid(circuit.name, "nc", p.ref, num))]])
                continue
            ex, ey = round(x + sx * STUB, 4), round(y + sy * STUB, 4)
            nodes.append(["wire", ["pts", ["xy", x, y], ["xy", ex, ey]],
                          ["stroke", ["width", 0], ["type", "default"]],
                          ["uuid", Q(uid(circuit.name, "wire", p.ref, num))]])
            angle = {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}[(sx, sy)]
            justify = ["left"] if angle in (0, 90) else ["right"]
            nodes.append(["global_label", Q(net), ["shape", "passive"], ["at", ex, ey, angle],
                          ["fields_autoplaced"], _effects(justify=justify),
                          ["uuid", Q(uid(circuit.name, "lbl", p.ref, num))],
                          ["property", Q("Intersheetrefs"), Q("${INTERSHEET_REFS}"), ["at", ex, ey, 0],
                           _effects(hide=True)]])
        if p.note and cell.unit == sym.units[0]:
            nodes.append(["text", Q(p.note), ["at", snap(ox + bx0), snap(oy + cell.box[3] - 2.0), 0],
                          _effects(size=1.0, justify=["left"]), ["uuid", Q(uid(circuit.name, "note", p.ref))]])
    libsyms = ["lib_symbols"] + [s.embedded() for s in used_syms.values()]
    return libsyms, nodes


def _title_block(title, rev, comment):
    return ["title_block", ["title", Q(title)], ["date", Q(datetime.date.today().isoformat())], ["rev", Q(rev)],
            ["comment", 1, Q(comment)]]


def write(circuit, outdir, rev="A", title=None, source="hw/cmdrive/circuit.py"):
    """Write <name>.kicad_sch plus one file per sheet into ``outdir``; returns the root path."""
    os.makedirs(outdir, exist_ok=True)
    project = circuit.name
    root_uuid = uid(circuit.name, "root")
    root = ["kicad_sch", ["version", 20230121], ["generator", "cmdrive"], ["uuid", Q(root_uuid)], ["paper", Q("A4")],
            _title_block(title or "%s - motor drive for a cable machine" % circuit.name, rev,
                         "Generated from %s - edit that file, not this one" % source),
            ["lib_symbols"]]
    pages = []
    for i, (key, title) in enumerate(circuit.sheets.items()):
        sheet_uuid = uid(circuit.name, "sheet", key)
        for paper in ("A3", "A2", "A1"):
            res = sheet_nodes(circuit, key, root_uuid, sheet_uuid, paper, project)
            if res is not None:
                break
        else:
            raise RuntimeError("sheet %s does not fit on A1" % key)
        libsyms, nodes = res
        sub = ["kicad_sch", ["version", 20230121], ["generator", "cmdrive"],
               ["uuid", Q(uid(circuit.name, "sheetfile", key))], ["paper", Q(paper)],
               _title_block(title, rev, "Sheet '%s' of %s (generated)" % (key, circuit.name)), libsyms] + nodes
        fname = "%s_%s.kicad_sch" % (circuit.name, key)
        with open(os.path.join(outdir, fname), "w") as f:
            f.write(dumps(sub) + "\n")
        x, y = 30.0 + 60.0 * (i % 3), 40.0 + 40.0 * (i // 3)
        root.append(["sheet", ["at", x, y], ["size", 50, 25], ["fields_autoplaced"],
                     ["stroke", ["width", 0.1524], ["type", "solid"]], ["fill", ["color", 0, 0, 0, 0.0]],
                     ["uuid", Q(sheet_uuid)],
                     ["property", Q("Sheetname"), Q(key), ["at", x, y - 0.7, 0], _effects(justify=["left", "bottom"])],
                     ["property", Q("Sheetfile"), Q(fname), ["at", x, y + 25.6, 0],
                      _effects(justify=["left", "top"])],
                     ["instances", ["project", Q(project), ["path", Q("/" + root_uuid), ["page", Q(str(i + 2))]]]]])
        root.append(["text", Q(title), ["at", x + 2, y + 12, 0], _effects(size=1.5, justify=["left"]),
                     ["uuid", Q(uid(circuit.name, "roottext", key))]])
        pages.append((sheet_uuid, i + 2))
    root.append(["sheet_instances", ["path", Q("/"), ["page", Q("1")]]])
    path = os.path.join(outdir, circuit.name + ".kicad_sch")
    with open(path, "w") as f:
        f.write(dumps(root) + "\n")
    write_library_tables(circuit, outdir)
    return path


def write_library_tables(circuit, outdir):
    """Project-local library tables, so that KiCad finds this project's symbols and footprints when
    the generated project is opened (paths relative to the project directory)."""
    rel = os.path.relpath(LIBDIR, outdir).replace(os.sep, "/")
    sym = sorted({p.type.symbol.split(":", 1)[0] for p in circuit.parts.values()})
    fp = sorted({p.type.footprint.split(":", 1)[0] for p in circuit.parts.values()})
    row = '  (lib (name "%s")(type "KiCad")(uri "${KIPRJMOD}/%s/%s")(options "")(descr ""))\n'
    with open(os.path.join(outdir, "sym-lib-table"), "w") as f:
        f.write("(sym_lib_table\n" + "".join(row % (n, rel, n + ".kicad_sym") for n in sym) + ")\n")
    with open(os.path.join(outdir, "fp-lib-table"), "w") as f:
        f.write("(fp_lib_table\n" + "".join(row % (n, rel, n + ".pretty") for n in fp) + ")\n")


if __name__ == "__main__":
    import sys

    from . import circuit as _c

    print(write(_c.build(), sys.argv[1] if len(sys.argv) > 1 else "out/kicad"))
