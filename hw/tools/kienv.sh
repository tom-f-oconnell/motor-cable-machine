# Source this to use the project-local KiCad 7 (unpacked by setup.sh into .tools/kicad).
_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export KICAD_ROOT="$_root/.tools/kicad"
export LD_LIBRARY_PATH="$KICAD_ROOT/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export KICAD_CLI="$KICAD_ROOT/usr/bin/kicad-cli"
export KICAD_PYTHONPATH="$KICAD_ROOT/usr/lib/python3/dist-packages"
export KICAD7_SYMBOL_DIR="$KICAD_ROOT/usr/share/kicad/symbols"
export KICAD7_FOOTPRINT_DIR="$KICAD_ROOT/usr/share/kicad/footprints"
