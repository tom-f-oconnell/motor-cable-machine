#!/bin/bash
# One-time setup: Python tools into .venv, KiCad 7 into .tools/kicad. Nothing is installed system-wide.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv
fi
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt

if [ ! -x .tools/kicad/usr/bin/kicad-cli ]; then
    if ! command -v apt-get >/dev/null || ! command -v dpkg-deb >/dev/null; then
        echo "No apt-get/dpkg-deb here. Install KiCad 7 or newer yourself and edit hw/tools/kienv.sh" >&2
        echo "so that KICAD_CLI and KICAD_PYTHONPATH point at it." >&2
        exit 1
    fi
    # KiCad and the libraries it needs, straight from the distribution archive, unpacked locally
    mkdir -p .tools/debs .tools/kicad
    (cd .tools/debs && apt-get download $(apt-get install -s --no-install-recommends kicad kicad-symbols \
        kicad-footprints 2>/dev/null | awk '/^Inst/ {print $2}'))
    for f in .tools/debs/*.deb; do dpkg-deb -x "$f" .tools/kicad/; done
fi
source hw/tools/kienv.sh
"$KICAD_CLI" version
gcc -O2 -shared -fPIC -o hw/cmdrive/router/libroute.so hw/cmdrive/router/core.c
echo "setup done"
