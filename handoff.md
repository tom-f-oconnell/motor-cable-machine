# Handoff: motor cable machine (`cmdrive`)

For an agent picking this project up to change or extend it. Read `README.md` first for what the
design is; `out.md` is the summary that was given to the owner. This note covers what the README
does not: how the generator hangs together, what is fragile, and what is still open.

## State (2026-12-12)

- Designed and checked in software only. No board has been built, no firmware compiled or run.
- `make board` from scratch gives a fully routed board: 0 unrouted connections, KiCad DRC 0
  violations. `make test` passes (102 tests). JLCPCB stock check had 0 problems on this date.
- Nothing is committed. The project is an untracked directory inside the git repo `/home/yang/src`
  (branch `claude_edit`). Commit only if the owner asks.

## Added 2026-12-25

- README section "Building it with a ready-made VESC" (controller, regeneration clamp, wiring,
  settings, operation). Nothing in it has been built.
- `hw/cmdrive/clamp.py`: the input diode and brake chopper as a stand-alone clamp, variants `smd`
  (JLCPCB, cmdrive catalogue parts only) and `tht` (perfboard). `make clamp` writes schematics,
  BOMs and a wiring list to `hw/out/clamp/`. `tests/test_clamp.py` covers it. **The smd variant
  has no board layout**: placement, router and fab code are still cmdrive-only.
- `hw/cmdrive/jlc.py` takes a design name and has a second source (LCSC's product API) for parts
  bought loose. Neither JLCPCB nor LCSC was reachable from the workspace this was written in, so the
  live check has only run against canned replies in the tests.
- Found, not fixed: on cmdrive the LED and BRK_SENSE divider load the comparator output, so the
  real turn-off voltage is about 57 V, not the 55.5 V that `brake_thresholds()` returns. Fixing it
  (LED to BRK_DRV, sense divider too) means re-routing the board.
- `schematic.py` now writes reference and value beside, not over, a pin label that leaves upwards.
  The committed cmdrive schematic was not regenerated.

## How it is built

Everything is generated from Python; do not hand-edit files under `hw/out/`.

| To change | Edit | Then |
|---|---|---|
| Circuit, values, part numbers | `hw/cmdrive/circuit.py`, `hw/cmdrive/parts.py` | `make board fab test` |
| Positions, copper zones, stitching vias, silkscreen | `hw/cmdrive/placement.py` | `make board fab test` |
| Design rules, net classes, DRC severities | `hw/cmdrive/board.py` | `make board` |
| Router behaviour | `hw/cmdrive/router/route.py`, `core.c` | `make board`, `pytest tests/test_router.py` |
| Motor / drum / supply assumptions | `model/sizing.py` | `make sizing`, update README numbers |

Pipeline (`hw/tools/pipeline.sh`): schematic -> KiCad netlist -> placed board + geometry JSON ->
router -> finished board + DRC. It exits non-zero on any unrouted net or DRC error.

Two Python interpreters are involved: the venv (`.venv`, Python 3.13) for everything except
`board.py`, which needs KiCad's `pcbnew` and runs under `/usr/bin/python3` with the paths from
`hw/tools/kienv.sh`. KiCad 7.0.11 is unpacked under `.tools/kicad` by `setup.sh` (no sudo).

## Things that will bite you

- **Routing takes 3–10 minutes** and is sensitive to placement. Run it in the background. To test
  a local placement change quickly, route a subset: `Router(geo).run(only={nets})` (see how
  `tests/test_router.py` builds a router).
- **Automatic references shift.** Parts without an explicit `ref=` are numbered per sheet in
  declaration order, so adding a part renumbers the ones after it. Anything hand-placed in
  `placement.fixed_positions()` must have a stable reference; give it an explicit `ref=` in
  `circuit.py` (as the buck converter parts have) or check the numbers after your edit.
- **Placement order follows declaration order** for parts with a `near=` hint: earlier parts get the
  spots closest to the pin. Around the gate driver (U2) and MCU (U1) the critical parts are
  hand-placed because automatic placement produced unroutable or electrically poor results.
- **Phase A is the right-hand bridge cell** (`PHASE_CELL` in `placement.py`). This is deliberate:
  the gate driver's pins run counter-clockwise, and the other order makes the gate traces cross.
- **The 2-pin and the 4/6-pin JST PH footprints face opposite ways** in the EasyEDA library.
  `tests/test_placement.py::test_edge_connector_opens_outwards` guards this; keep it passing.
- **`board.finish()` must run in a fresh process** after `board.build()`: KiCad caches the project
  settings in memory, and the DRC severities patched into the `.kicad_pro` are otherwise ignored.
- **Library footprints are post-processed** by `hw/tools/build_libs.py fix-easyeda` (courtyards,
  thermal-via numbering, silkscreen trimming). Re-run it after fetching a new part with
  `easyeda2kicad`; it is idempotent.
- **Router clean-up** (`prune_dead_ends`) and the independent connectivity check (`check_result`)
  exist because rip-up leaves spurs and an earlier clean-up version cut live tracks. If you touch
  either, run `tests/test_router.py` and a full `make board`.
- **Do not kill processes with a pattern that appears in your own command line** (`pkill -f`
  killed the calling shell here more than once).

## Environment limits

In this workspace's auto permission mode, running a downloaded Java program (Freerouting) and
running `make` in a downloaded source tree (VESC firmware) were both denied. That is why the
router is home-made and why the firmware is uncompiled. Do not work around this; tell the owner.

## Open work, roughly by value

1. **Compile the firmware.** In a checkout of `vedderb/bldc`:
   `make fw_custom HW_SRC=<repo>/firmware/vesc/hw_cmdrive.c HW_HEADER=<repo>/firmware/vesc/hw_cmdrive.h`.
   Needs the owner's permission here. Expect small fixes. `tests/test_firmware.py` already checks
   every pin, ADC channel and scale factor against the netlist, so keep it in step with any change.
2. **Human layout review** in KiCad of `hw/out/kicad/cmdrive.kicad_pcb`: gate-drive loops, shunt
   Kelvin routing, buck converter loops, anything under the antenna. The router optimises for
   connectivity and clearance only.
3. **Measure the real motor** (VESC Tool detection) and replace the family values at the top of
   `model/sizing.py`; several README numbers follow from them.
4. **LispBM script** (`firmware/lisp/cable.lisp`) is untested and has no load-cell reading, no
   homing, and no supply peak-power management.
5. **Mechanical parts** exist only as prose in the README (drum, frame plates, encoder pulleys).
   No CAD has been made. The hub's disc mount is unconfirmed on the owner's unit.
6. **JLCPCB placement rotations** have not been checked in JLCPCB's preview.
7. Not designed: a phone app page (VESC Tool Qml), a gearbox/belt variant for a smaller motor.

## Adapting to a different motor or force

- Change `Motor`, `Drive`, `Drum` in `model/sizing.py` and re-run `make sizing`. Check phase current
  against the ±140 A sense range and 80 A design current, and holding loss against the supply.
- The board is a generic 48 V three-phase FOC drive; a different motor needs no board change unless
  bus voltage exceeds about 58 V (brake chopper threshold, 58 V TVS, 75 V parts on the bus).
- Changing bus voltage means changing the brake divider constants at the top of `circuit.py`
  (`brake_thresholds()`), the TVS, and the limits in `firmware/vesc/hw_cmdrive.h`; tests tie these
  together.

## Owner preferences seen so far

Cheap over compact, widely available parts, JLCPCB with library parts, a few hand-soldered parts
are fine. Wants to know the applied force. Focus mode is on: only the final message of a turn is
seen, so put everything in it.
