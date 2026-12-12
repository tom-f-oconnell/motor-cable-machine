"""Circuit-as-code: parts, pins, nets, and the checks that stand in for ERC.

Only the standard library is used so that the same model can be imported by
the schematic writer (any Python) and by the board builder (KiCad's Python).
"""

import re
from collections import OrderedDict, defaultdict

NC = "<NC>"  # explicit "not connected"


class PartType:
    """One orderable thing (or one PCB-only feature such as a wire pad)."""

    def __init__(self, key, desc, symbol, footprint, pins, lcsc=None, mpn="", jlc="ext",
                 value=None, prefix="U", vmax=None, extra=None):
        self.key = key
        self.desc = desc
        self.symbol = symbol          # "lib:name" in a .kicad_sym library
        self.footprint = footprint    # "lib:name" in a .pretty library
        self.pins = OrderedDict(pins)  # pin number (str) -> pin name
        self.lcsc = lcsc              # JLCPCB / LCSC part number, None if not a bought part
        self.mpn = mpn
        self.jlc = jlc                # basic | pref | ext | hand (you solder it) | none (no part)
        self.value = value
        self.prefix = prefix
        self.vmax = vmax              # voltage rating for capacitors, volts
        self.extra = extra or {}

    def numbers_for(self, name):
        """Pin numbers addressed by ``name`` (a number, a full name, or a name token)."""
        name = str(name)
        if name in self.pins:
            return [name]
        hits = [n for n, nm in self.pins.items() if nm == name]
        if hits:
            return hits
        hits = [n for n, nm in self.pins.items() if name in _tokens(nm)]
        return hits


def _tokens(pin_name):
    return [t for t in re.split(r"[\s\-()/,]+", pin_name) if t]


class Part:
    def __init__(self, ref, ptype, sheet, value=None, dnp=False, note="", vacross=None, near=None):
        self.ref = ref
        self.near = near            # layout hint: "REF" or "REF.PIN" this part should sit next to
        self.vacross = vacross      # stated worst-case volts across a 2-pin part (overrides the net ranges)
        self.type = ptype
        self.sheet = sheet
        self.value = value if value is not None else (ptype.value or ptype.mpn or ptype.key)
        self.dnp = dnp
        self.note = note
        self.conn = OrderedDict()   # pin number -> net name or NC

    def __repr__(self):
        return "<%s %s>" % (self.ref, self.type.key)


class Circuit:
    def __init__(self, name):
        self.name = name
        self.parts = OrderedDict()
        self.net_volts = {}        # net -> (vmin, vmax) worst-case volts to GND
        self.single_ok = set()     # nets allowed to have one pin
        self._counters = defaultdict(int)
        self.sheets = OrderedDict()

    # -- construction -----------------------------------------------------
    def sheet(self, key, title):
        self.sheets[key] = title
        return key

    def volts(self, vmin, vmax, *nets):
        for n in nets:
            self.net_volts[n] = (vmin, vmax)

    def add(self, ptype, sheet, ref=None, value=None, dnp=False, note="", vacross=None, near=None, **pins):
        if ref is None:
            # automatic references are numbered per sheet: R101.. on the first sheet, R201.. on the second
            base = 100 * (list(self.sheets).index(sheet) + 1)
            self._counters[(ptype.prefix, sheet)] += 1
            ref = "%s%d" % (ptype.prefix, base + self._counters[(ptype.prefix, sheet)])
        if ref in self.parts:
            raise ValueError("duplicate reference " + ref)
        if sheet not in self.sheets:
            raise ValueError("unknown sheet " + sheet)
        p = Part(ref, ptype, sheet, value, dnp, note, vacross, near)
        self.parts[ref] = p
        self.connect(ref, **pins)
        return p

    def connect(self, ref, _pins=None, **pins):
        p = self.parts[ref]
        allpins = dict(_pins or {})
        allpins.update(pins)
        for name, net in allpins.items():
            name = name[1:] if name.startswith("_") and name[1:].isdigit() else name
            nums = p.type.numbers_for(name)
            if not nums:
                raise KeyError("%s (%s) has no pin %r; pins: %s" % (
                    ref, p.type.key, name, ", ".join("%s:%s" % kv for kv in p.type.pins.items())))
            for n in nums:
                if n in p.conn and p.conn[n] != net:
                    raise ValueError("%s pin %s already on %s, cannot also be %s" % (ref, n, p.conn[n], net))
                p.conn[n] = net

    # -- views ------------------------------------------------------------
    def nets(self):
        out = OrderedDict()
        for p in self.parts.values():
            for num, net in p.conn.items():
                if net != NC:
                    out.setdefault(net, []).append((p.ref, num))
        return out

    def net_of(self, ref, pin):
        p = self.parts[ref]
        nums = p.type.numbers_for(pin)
        nets = {p.conn.get(n) for n in nums}
        if len(nets) != 1:
            raise ValueError("%s.%s is on %s" % (ref, pin, nets))
        return nets.pop()

    # -- checks -----------------------------------------------------------
    def check(self):
        """Return a list of problems (empty when the netlist is self-consistent)."""
        problems = []
        for p in self.parts.values():
            for num, name in p.type.pins.items():
                if num not in p.conn:
                    problems.append("%s (%s): pin %s '%s' is unassigned" % (p.ref, p.type.key, num, name))
        nets = self.nets()
        for net, pins in nets.items():
            if len(pins) < 2 and net not in self.single_ok:
                problems.append("net %s has a single pin: %s.%s" % (net, pins[0][0], pins[0][1]))
            if net not in self.net_volts:
                problems.append("net %s has no declared voltage range" % net)
        for net in self.single_ok:
            if net not in nets:
                problems.append("single_ok net %s does not exist" % net)
        # capacitor voltage ratings: worst-case difference across the part, 20 % margin
        for p in self.parts.values():
            if p.type.vmax is None:
                continue
            ns = [n for n in p.conn.values() if n != NC]
            if len(ns) != 2 or any(n not in self.net_volts for n in ns):
                continue
            (a0, a1), (b0, b1) = self.net_volts[ns[0]], self.net_volts[ns[1]]
            worst = max(abs(a1 - b0), abs(b1 - a0)) if p.vacross is None else p.vacross
            if worst > 0.8 * p.type.vmax:
                problems.append("%s %s rated %g V sees up to %g V between %s and %s" % (
                    p.ref, p.value, p.type.vmax, worst, ns[0], ns[1]))
        return problems

    def bom(self):
        """Fitted, bought parts grouped by type: {PartType: [refs]}."""
        groups = OrderedDict()
        for p in self.parts.values():
            if p.dnp or p.type.jlc == "none":
                continue
            groups.setdefault(p.type, []).append(p.ref)
        return groups
