# make              build everything: sizing report, schematic, routed board, fabrication files
# make sizing       print the force / speed / heat tables (edit model/sizing.py or pass flags to it)
# make schematic    KiCad schematic + PDF from hw/cmdrive/circuit.py
# make board        place, route (several minutes) and check the PCB
# make fab          gerbers, BOM and placement file for JLCPCB, and pictures of the board
# make check-stock  compare the BOM with JLCPCB's live library (needs network)
# make clamp        regeneration clamp for a ready-made VESC: schematics, BOMs, perfboard wiring list
# make check-stock-clamp   stock and prices for both clamp variants (JLCPCB and LCSC, needs network)
# make test         run the test suite (fast tests only: make test-fast)

SHELL  := /bin/bash
PY     := .venv/bin/python
OUT    := hw/out
KIENV  := source hw/tools/kienv.sh
KPY    = env PYTHONPATH=$$KICAD_PYTHONPATH:hw /usr/bin/python3
PASSES ?= 2

UNITS  ?= 5

.PHONY: all setup sizing schematic board fab check-stock clamp check-stock-clamp test test-fast clean

all: sizing schematic board fab

setup: .venv/.ready

.venv/.ready: requirements.txt setup.sh
	./setup.sh
	touch $@

sizing: setup
	$(PY) model/sizing.py > $(OUT)/sizing.md
	@cat $(OUT)/sizing.md

schematic: setup
	$(KIENV) && cd hw && ../$(PY) -m cmdrive.schematic out/kicad \
	  && $$KICAD_CLI sch export netlist --output out/kicad/cmdrive.net out/kicad/cmdrive.kicad_sch \
	  && $$KICAD_CLI sch export pdf --output out/cmdrive_schematic.pdf out/kicad/cmdrive.kicad_sch

board: setup
	cd hw && PASSES=$(PASSES) tools/pipeline.sh

fab: setup
	$(KIENV) && cd hw && ../$(PY) -m cmdrive.fab out/kicad/cmdrive.kicad_pcb out/fab \
	  && ../$(PY) tools/render.py out/kicad/cmdrive.kicad_pcb out/img

check-stock: setup
	cd hw && ../$(PY) -m cmdrive.jlc 5

clamp: setup
	$(KIENV) && cd hw && ../$(PY) -m cmdrive.clamp out/clamp \
	  && for v in smd tht; do \
	       $$KICAD_CLI sch export pdf --output out/clamp/regenclamp_$${v}_schematic.pdf \
	         out/clamp/kicad/regenclamp_$$v.kicad_sch >/dev/null || exit 1; done

check-stock-clamp: setup
	cd hw && ../$(PY) -m cmdrive.jlc $(UNITS) clamp-smd; ../$(PY) -m cmdrive.jlc $(UNITS) clamp-tht

test: setup
	$(PY) -m pytest

test-fast: setup
	$(PY) -m pytest -m "not slow"

clean:
	rm -rf $(OUT)/kicad $(OUT)/fab
