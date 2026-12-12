"""The generated KiCad schematic must say what the circuit model says: KiCad's own netlist of the
generated files is compared pin by pin with the model."""
import os
import subprocess

import pytest

from cmdrive import schematic, verify


@pytest.mark.slow
def test_kicad_reads_back_the_same_netlist(circuit, kicad_env, tmp_path):
    out = str(tmp_path)
    schematic.write(circuit, out)
    root_sheet = os.path.join(out, circuit.name + ".kicad_sch")
    assert os.path.exists(root_sheet)
    net = os.path.join(out, "netlist.net")
    subprocess.run([kicad_env["KICAD_CLI"], "sch", "export", "netlist", "--output", net, root_sheet],
                   env=kicad_env, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    assert verify.compare_netlist(circuit, net) == []


def test_one_sheet_file_per_block(circuit, tmp_path):
    out = str(tmp_path)
    schematic.write(circuit, out)
    names = sorted(os.listdir(out))
    for key in circuit.sheets:
        assert "%s_%s.kicad_sch" % (circuit.name, key) in names
    # every part is drawn (parts with several symbol units appear once per unit)
    text = "".join(open(os.path.join(out, n)).read() for n in names)
    for ref in circuit.parts:
        assert text.count('(property "Reference" "%s"' % ref) >= 1, ref
