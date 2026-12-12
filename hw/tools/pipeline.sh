#!/bin/bash
# Build everything: schematic, placed board, routes, finished board with DRC.  Run from anywhere.
# Exits non-zero if a connection could not be routed or KiCad's design-rule check reports an error.
set -e
cd "$(dirname "$0")/.."
source tools/kienv.sh
OUT=out/kicad
VENV=../.venv/bin/python
KPY="env PYTHONPATH=$KICAD_PYTHONPATH:. /usr/bin/python3"
$VENV -m cmdrive.schematic $OUT >/dev/null
$KICAD_CLI sch export netlist --output $OUT/cmdrive.net $OUT/cmdrive.kicad_sch >/dev/null 2>&1
$KPY -m cmdrive.board $OUT
$VENV -u -m cmdrive.router.route $OUT/cmdrive_geometry.json $OUT/cmdrive_routes.json ${PASSES:-2}
$KPY -c "
import json, sys
from cmdrive import board
report = board.finish('$OUT/cmdrive_unrouted.kicad_pcb', '$OUT/cmdrive_routes.json', '$OUT/cmdrive.kicad_pcb')
counts = board.drc_counts(report)
failed = json.load(open('$OUT/cmdrive_routes.json'))['failed']
errors = {k: v for k, v in counts.items() if k in board.DRC_ERRORS and v}
print(report)
print('unrouted connections: %d   DRC errors: %s   all DRC items: %s' % (len(failed), errors or 'none', counts))
sys.exit(1 if failed or errors else 0)"
