"""Shared paths and fixtures.  hw/ holds the board generator package, model/ the sizing model,
mech/ the drum and motor mounts."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "hw"))
sys.path.insert(0, os.path.join(ROOT, "model"))
sys.path.insert(0, os.path.join(ROOT, "mech"))


@pytest.fixture(scope="session")
def root():
    return ROOT


@pytest.fixture(scope="session")
def circuit():
    from cmdrive import circuit as circuit_mod
    return circuit_mod.build()


@pytest.fixture(scope="session")
def placed(circuit):
    from cmdrive import placement
    return placement.place(circuit)


@pytest.fixture(scope="session")
def kicad_env(root):
    """Environment for running the project-local KiCad (skips the test if it is not installed)."""
    cli = os.path.join(root, ".tools", "kicad", "usr", "bin", "kicad-cli")
    if not os.path.exists(cli):
        pytest.skip("KiCad is not installed under .tools/ (run ./setup.sh)")
    kroot = os.path.join(root, ".tools", "kicad")
    env = dict(os.environ)
    env["LD_LIBRARY_PATH"] = os.pathsep.join(
        [os.path.join(kroot, "usr", "lib", "x86_64-linux-gnu"), os.path.join(kroot, "usr", "lib"),
         env.get("LD_LIBRARY_PATH", "")])
    env["KICAD_CLI"] = cli
    env["KICAD_PYTHONPATH"] = os.path.join(kroot, "usr", "lib", "python3", "dist-packages")
    return env
