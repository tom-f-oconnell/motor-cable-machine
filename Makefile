# make              build everything: sizing report, schematic, routed board, fabrication files
# make sizing       print the force / speed / heat tables (edit model/sizing.py or pass flags to it)
# make schematic    KiCad schematic + PDF from hw/cmdrive/circuit.py
# make board        place, route (several minutes) and check the PCB
# make fab          gerbers, BOM and placement file for JLCPCB, and pictures of the board
# make check-stock  compare the BOM with JLCPCB's live library (needs network)
# make clamp        regeneration clamp for a ready-made VESC: schematics, BOMs, perfboard wiring list
# make check-stock-clamp   stock and prices for both clamp variants (JLCPCB and LCSC, needs network)
# make mech         drum, motor mounts, electronics enclosure and encoder drive: CAD files, drawings, print plates, pictures, report -> mech/out/
#                   (installs the CAD tools the first time; rebuilds only if mech/ changed)
# make mech ARGS="--set cord.travel=1750 --no-previews"
# make scale-loop   print what force feedback from a scale does to a hold (model/scale_loop.py)
# make lispbm       build the LispBM interpreter the VESC firmware carries, so that the tests can run
#                   firmware/lisp/cable.lisp on this computer (needs gcc, libreadline-dev, libpng-dev, network)
# make test         run the test suite (fast tests only: make test-fast)

SHELL  := /bin/bash
PY     := .venv/bin/python
OUT    := hw/out
KIENV  := source hw/tools/kienv.sh
KPY    = env PYTHONPATH=$$KICAD_PYTHONPATH:hw /usr/bin/python3
PASSES ?= 2

UNITS  ?= 5
ARGS   ?=

.PHONY: all setup sizing schematic board fab check-stock clamp check-stock-clamp mech mech-setup scale-loop lispbm test test-fast clean

# The VESC firmware revision whose LispBM the tests run the script in.
BLDC_REV ?= 87253a999e5a1b48315ca1260bdeacd83d8dc847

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

# The mechanical parts need only Python: no KiCad.  cad_build runs cablemech.build only if the
# contents of these inputs, or ARGS, changed since the last build that succeeded.
mech-setup: .venv/.mech-ready

.venv/.mech-ready: mech/requirements.txt
	test -x $(PY) || python3 -m venv .venv
	$(PY) -m pip install -q --upgrade pip
	$(PY) -m pip install -q -r mech/requirements.txt
	touch $@

mech: .venv/.mech-ready
	@cd mech && ../$(PY) -m cad_build cablemech.build --inputs params.toml requirements.txt cablemech -- $(ARGS)

scale-loop: setup
	$(PY) model/scale_loop.py

lispbm: .tools/lispbm/repl

.tools/lispbm/repl:
	rm -rf .tools/bldc && mkdir -p .tools/bldc .tools/lispbm
	cd .tools/bldc && git init -q && git remote add origin https://github.com/vedderb/bldc.git \
	  && git sparse-checkout set lispBM && git fetch -q --depth 1 --filter=blob:none origin $(BLDC_REV) && git checkout -q FETCH_HEAD
	$(MAKE) -C .tools/bldc/lispBM/lispBM/repl FEATURES=64 >/dev/null 2>&1 \
	  || { echo "building LispBM failed: it needs gcc, libreadline-dev and libpng-dev"; exit 1; }
	cp .tools/bldc/lispBM/lispBM/repl/repl $@

test: setup
	$(PY) -m pytest

test-fast: setup
	$(PY) -m pytest -m "not slow"

clean:
	rm -rf $(OUT)/kicad $(OUT)/fab
