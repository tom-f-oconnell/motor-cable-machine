"""Cross-checks between the circuit model and what KiCad reads back from the generated files."""

from .netlist import NC
from .sexpr import find, findall, loads


def read_kicad_netlist(path):
    """Parse a KiCad netlist: ({ref: {value, footprint}}, {net name: set((ref, pin))})."""
    tree = loads(open(path).read())
    comps = {}
    for comp in findall(find(tree, "components"), "comp"):
        comps[str(find(comp, "ref")[1])] = {
            "value": str(find(comp, "value")[1]),
            "footprint": str(find(comp, "footprint")[1]) if find(comp, "footprint") else "",
        }
    nets = {}
    for net in findall(find(tree, "nets"), "net"):
        name = str(find(net, "name")[1])
        nets[name] = {(str(find(n, "ref")[1]), str(find(n, "pin")[1])) for n in findall(net, "node")}
    return comps, nets


def compare_netlist(circuit, path):
    """Differences between the model and KiCad's netlist of the generated schematic (empty = identical)."""
    comps, knets = read_kicad_netlist(path)
    diffs = []
    model_parts = dict(circuit.parts)
    for ref in sorted(set(model_parts) - set(comps)):
        diffs.append("missing in schematic: " + ref)
    for ref in sorted(set(comps) - set(model_parts)):
        diffs.append("extra in schematic: " + ref)
    for ref, p in model_parts.items():
        if ref in comps and comps[ref]["footprint"] != p.type.footprint:
            diffs.append("%s footprint %s != %s" % (ref, comps[ref]["footprint"], p.type.footprint))
    mnets = {name: set(pins) for name, pins in circuit.nets().items()}
    # KiCad names unconnected pins "unconnected-(...)"; drop those and any single-pin auto nets
    knets = {n: pins for n, pins in knets.items() if not n.startswith("unconnected-")}
    for name in sorted(set(mnets) - set(knets)):
        diffs.append("net missing in schematic: %s %s" % (name, sorted(mnets[name])[:4]))
    for name in sorted(set(knets) - set(mnets)):
        diffs.append("net only in schematic: %s %s" % (name, sorted(knets[name])[:4]))
    for name in sorted(set(mnets) & set(knets)):
        if mnets[name] != knets[name]:
            diffs.append("net %s differs: model-only %s, schematic-only %s" % (
                name, sorted(mnets[name] - knets[name])[:6], sorted(knets[name] - mnets[name])[:6]))
    # every explicitly unconnected pin must really be alone
    nc_pins = {(p.ref, n) for p in circuit.parts.values() for n, net in p.conn.items() if net == NC}
    for name, pins in knets.items():
        for pin in pins & nc_pins:
            diffs.append("pin %s.%s should be unconnected but is on %s" % (pin[0], pin[1], name))
    return diffs
