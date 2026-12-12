# Motor cable machine

A motor-driven cable machine ("digital weight stack"): a direct-drive e-bike hub motor winds a
Dyneema cord on a small drum and holds a programmable force of up to 250 lbf on it. This repository
holds the sizing model, the drive electronics (`cmdrive`, a 48 V / 80 A-peak FOC board that runs the
VESC firmware), firmware glue and mechanical notes.

**Status: designed and checked in software. Nothing here has been built or powered.**
See [What has and has not been verified](#what-has-and-has-not-been-verified) before ordering.

## The design in one table

| Question | Decision | Why |
|---|---|---|
| Motor | 48 V "1000–1500 W" gearless hub motor (about 500 rpm at 48 V, 23 pole pairs), direct drive | About 0.8 N·m per amp and 50–70 N·m peak for roughly $100; nothing else that cheap is as backdrivable |
| Drum | 80 mm groove diameter, bolted to the hub's disc mount or a freewheel-thread adapter | 250 lbf is 46 N·m and 58 A; no-load cable speed 2.1 m/s; the rotor feels like a 17 kg stack |
| Supply | 48 V. Mean Well LRS-600N2-48 to start; RSP-1000-48 if you train near 250 lbf | See [Supply](#supply) |
| Regeneration | Ideal diode at the input and a brake chopper on the board, into a 3.3 Ω 100 W resistor | A mains supply cannot absorb the energy of the pull stroke |
| Control | Field-oriented torque control, VESC firmware on an STM32F405 | Force is set by q-axis current; VESC already has the motor control, tooling and scripting |
| Rotor angle | The motor's Hall sensors to start; an MT6835 or AS5047P on a 1:1 timing belt for smooth slow reps | Halls alone make force ripple below about 0.2 m/s |
| Force readout | From motor current, corrected for drag; optional load cell (24-bit bridge ADC on the board) | Current alone is good to a few percent after one calibration |
| Phone link | ESP32-C3 on the board running stock VESC Express: Bluetooth LE and Wi-Fi | Works with the VESC Tool phone app (custom Qml page) or any BLE client |
| Cord | 1/8" (3 mm) 12-strand Dyneema (AmSteel-Blue), spliced eye, climbing-rated carabiner | 2300 lbf minimum strength (nine times the load); 2 m fits in one layer on a 40 mm wide drum |

`make sizing` prints the numbers behind this table (`model/sizing.py`); every figure follows from
five motor constants at the top of that file. They are published values for this motor family, not
measurements of your motor: VESC Tool's motor detection reports resistance, inductance and flux
linkage, and the model takes them as arguments.

## Supply

Holding 250 lbf at standstill costs about 420 W of copper loss in the motor, so the supply is busy
before anything moves. On the return stroke the supply also has to deliver force × speed.

| Supply | Rating | What it does at 250 lbf | Overload behaviour |
|---|---|---|---|
| Mean Well LRS-600N2-48 (about $65) | 600 W, 200 % for 5 s at up to 35 % duty | holds it; return stroke 0.15 m/s continuously, 0.57 m/s inside the peak rating | latches off above 105 % for more than 5 s: keep the firmware's input current limit at 12 A |
| Mean Well RSP-1000-48 (about $270) | 1000 W, 90–264 VAC | return stroke about 0.5 m/s continuously | constant-current limiting, recovers by itself |

Up to about 150 lbf the 600 W unit is enough at any normal tempo (0.64 m/s return at 150 lbf).
The 1200 W LRS-1200-48 needs 180 VAC or more, so it is only an option on 230 V mains.
The board itself is laid out for 25 A of supply current.

Also needed: a 3.3 Ω, 100 W or larger aluminium-housed resistor on a metal plate (brake resistor), a
normally-closed 70–80 °C thermostat clipped to it (optional, plugs into THERM), an inline fuse
(20 A for the 600 W supply) and a normally-closed emergency-stop switch (plugs into E-STOP).

## The board

100 × 110 mm, four layers, 1 oz copper, parts on the top side only. JLCPCB assembles everything
except three electrolytic capacitors, the wires and an optional pin header.

* Three half-bridges of 100 V TOLL MOSFETs (about 1.1 mΩ), DRV8353S gate driver, 1 mΩ low-side
  shunt in each phase read by the driver's amplifiers: ±140 A range, 81 mA per ADC count.
* Input: ideal diode (LM5050-1 and a seventh FET) that blocks regeneration from reaching the supply
  and survives reversed leads, 58 V TVS, 3 × 470 µF / 100 V.
* Brake chopper that needs no firmware: comparator on the bus voltage, on at 57.8 V, off at
  55.5 V, eighth FET, 17 A into 3.3 Ω. The MCU only watches it.
* Emergency stop in hardware: the loop is in series with the gate driver's enable pin.
* STM32F405RGT6 with the VESC pinout (`firmware/vesc`), USB-C, CAN, SWD.
* ESP32-C3-MINI-1 on the STM32's second UART, with its own USB-C.
* Ports: Hall sensors + motor thermistor, SPI encoder, load cell (NAU7802), I²C, CAN, 12 V fan.
* Rails: 12 V and 5 V bucks (LMR38010, 80 V input), two 3.3 V regulators.

The bridge dissipates about 10 W at 150 lbf and 20 W at 250 lbf (`model/sizing.py`). The bare board
takes that for a set, not continuously: for sustained work above about 150 lbf put a 60–80 mm 12 V
fan over the FETs (FAN connector; set the firmware's AUX output to switch on FET temperature).

| Connector | Pins (pin 1 is marked on the board) |
|---|---|
| VIN+, GND, BRK+, BRK−, A, B, C | solder pads for 10–12 AWG wire; phases are C, B, A from left to right |
| SENSOR (JST PH 6) | GND, HALL1, HALL2, HALL3, motor NTC (10 kΩ, to GND), +5 V |
| ENCODER (JST PH 6) | +3.3 V, GND, CS, SCK, MISO, MOSI |
| LOAD CELL (JST PH 6) | E+, A+, A−, B+, B−, E− |
| CAN (JST PH 4) | +5 V, CANH, CANL, GND (120 Ω termination fitted: R408) |
| I2C (JST PH 4) | +3.3 V, SDA, SCL, GND |
| FAN (JST PH 2) | +12 V, switched ground (firmware: AUX output by FET temperature) |
| E-STOP (JST PH 2) | normally-closed loop; remove the 0 Ω link R314 when you fit a switch |
| THERM (JST PH 2) | normally-closed thermostat on the brake resistor; remove the 0 Ω link R114 |
| SWD (1 × 5, 2.54 mm) | 3V3, DIO, CLK, RST, GND |
| USB MOTOR / USB RADIO | USB-C to the STM32 / to the ESP32-C3. USB does not power the board |

Cost at JLCPCB, checked against their live library by `make check-stock`: parts $37 per assembled
board, 25 "extended" part types at about $3 each per order, plus boards, assembly and shipping:
roughly $115 each for two assembled boards, $70 each for five. For a single prototype that is no
cheaper than a ready-made VESC 75100-class controller ($70–100), which runs the same firmware and
scripts but has no brake chopper, input diode, load-cell input or radio; the board earns its keep
if you want those on one PCB or build more than one.

## Building the files

Linux with `apt`, Python 3 and `gcc`. Nothing is installed system-wide: KiCad 7 is unpacked into
`.tools/`, Python packages into `.venv/`.

```
./setup.sh           # once: about 750 MB of KiCad packages
make sizing          # force / speed / heat tables
make schematic       # hw/out/kicad/*.kicad_sch and hw/out/cmdrive_schematic.pdf
make board           # place, route (several minutes) and run KiCad's design-rule check
make fab             # hw/out/fab: gerbers, BOM and placement file for JLCPCB
make check-stock     # compare the BOM with JLCPCB's stock and prices (needs network)
make test            # the test suite (make test-fast skips the tests that start KiCad)
```

The circuit is code: `hw/cmdrive/circuit.py` is the single source for the schematic, the board's
netlist, the BOM and the pin tables that the tests compare with the firmware header. To change the
design, edit that file (or `placement.py` for positions and copper) and run `make`.

The power stage, the regulators and the capacitors at the MCU and gate driver are placed by hand
(coordinates in `placement.py`); the remaining small parts are placed next to the pin they serve and
everything is routed by a small autorouter written for this board (`hw/cmdrive/router`: a grid maze
router with rip-up). That is not a substitute for a layout engineer: open
`hw/out/kicad/cmdrive.kicad_pcb` in KiCad and look at the result before you order.

## What has and has not been verified

Checked by `make test` and `make board`:

* The circuit model passes its own electrical checks (every pin assigned, capacitor voltage
  ratings with 20 % margin, no single-pin nets), and the wiring that has a polarity is tested
  explicitly (ideal diode, brake chopper, half-bridges, e-stop chain, UART crossover).
* KiCad's netlist of the generated schematic matches the model pin for pin.
* Every pin, ADC channel and scale factor in the VESC hardware files is compared with the netlist.
* Every part number was looked up in JLCPCB's library with stock (`make check-stock`).
* The routed board passes KiCad 7's design-rule check with no errors and no unconnected pads
  (`hw/out/kicad/cmdrive_drc.txt`). The rules are inside JLCPCB's standard four-layer process:
  0.15 mm tracks and routed clearance, 0.10 mm absolute minimum (the USB-C pads), 0.5 / 0.3 mm
  vias, 0.5 mm around the large high-voltage polygons. The router's result is also re-checked for
  connectivity by code that does not share its bookkeeping.
* Placement is tested for the mistakes that are cheap to make and expensive to find: connectors
  facing into the board, vias in pads, capacitors far from the pins they serve, copper under the
  antenna.

Not verified, in order of risk:

1. **Nothing was built.** Layout-dependent behaviour (switching overshoot, current-sense noise,
   buck converter stability, thermal performance) is unknown until a board is on a bench.
2. **The firmware files were never compiled.** `firmware/vesc/hw_cmdrive.[ch]` follow the Stormcore
   100S target of the VESC source tree; build them with `make fw_custom` in a checkout of
   `vedderb/bldc` and expect to fix small things. The LispBM script was written from the
   documentation and never run.
3. **Motor data are family values.** The saturation knee (about 70 N·m), rotor inertia
   (0.03 kg·m²) and thermal constants are estimates; measure your motor.
4. **Footprints come from JLCPCB/EasyEDA's library** (converted, courtyards regenerated). The
   pin-1 orientation of polarised parts in the placement file must be checked in JLCPCB's
   preview before paying; this is normal for any KiCad-to-JLCPCB order.
5. **First programming needs an ST-Link** on the SWD header. The STM32's USB bootloader is
   reachable (bridge BOOT while powering up), but it also listens on pins this board uses, so
   USB flashing may not be reliable.

## Bring-up order

1. Inspect, then power VIN+ from a current-limited bench supply at 20 V / 0.2 A with nothing
   connected. Expect about 12 V, 5 V and 3.3 V on the rails, POWER lit, and under 60 mA.
2. Flash the VESC bootloader and firmware over SWD; flash VESC Express ("Devkit C3" build) to the
   ESP32-C3 over its USB port. Connect VESC Tool over USB, then over Bluetooth.
3. Raise the supply to 48 V. Check the bus voltage reading in VESC Tool. Raise it slowly past 58 V
   with the brake resistor connected: BRAKE lights and the supply current jumps.
4. Connect the motor phases and Hall cable, limit the current to 10 A, run motor detection. Compare
   resistance, inductance and flux linkage with `model/sizing.py` and re-run the model.
5. Clamp the motor, fit the drum and cord, and calibrate force against a luggage scale at three
   forces in both directions. Only then load `firmware/lisp/cable.lisp` at a few newtons.

## Mechanics

* **Drum.** 80 mm at the bottom of a 3.75 mm-pitch helical groove for 3 mm cord, 40 mm wide between
  flanges: three dead wraps plus 2 m of travel in a single layer. It bolts to a six-bolt disc
  pattern (6 × M5 on a 44 mm circle): either the hub's own disc-brake mount or, on the freewheel
  side, a steel threaded disc adapter (1.375" × 24 TPI, about $10). On the thread, wind the cord
  so that its pull tightens the adapter, the way a chain would. Print the drum in PETG or nylon
  with solid walls to prove the geometry; turn it from aluminium to keep. There are only about
  35 mm between the hub and a bicycle dropout, so the frame plate on that side sits 10–15 mm
  further out on the axle.
* **Cord on the drum.** Through a hole in the flange into a pocket, held by a stopper knot or a
  spliced eye on a bolt, and never fewer than three wraps left on the drum (the script's `x-max`).
* **Handle end.** Locked Brummel eye splice with a 22 cm bury round a thimble, a 20 kN-rated
  carabiner or forged swivel, then any standard cable attachment. Gym snap hooks are typically
  rated near 300 kg: enough for the load, but buy hardware with a stamped rating. A rubber stop
  ball above the eye keeps the end out of the guide and gives the firmware a parked position.
* **Guide.** The cord leaves the drum through a swivelling ball-bearing pulley or a polished
  fairlead at least 0.5 m away, so that it lays into the groove without a level-wind.
* **Frame.** Both axle ends in steel plates with 10 mm slots that fit the axle flats (torque arms):
  the axle carries the full 46 N·m reaction. Bolt the frame to the platform you stand on, so the
  pull is closed through your own weight.
* **Encoder, when you add it.** A 60-tooth GT2 pulley printed into the drum flange, a second one
  on a small shaft with a 6 mm diametric magnet in its end, 1:1, sensor board facing the magnet.
  One-to-one keeps the angle absolute; VESC's encoder detection removes the offset.

## Safety

This machine can pull 250 lbf on a cord attached to a person. The hardware has an emergency-stop
loop, a current limit, over-voltage and over-temperature cut-offs, and the firmware drops the force
if the control script stops. Loss of power or any fault *releases* the cord rather than pulling
harder. That is the safer direction, but a load that vanishes mid-lift can still drop you:
start light, keep the stop switch within reach, limit `f-max` to what you are testing, and treat
every first run of new software as if the motor will do the opposite of what you asked.

## Layout of the repository

```
model/sizing.py            force, speed, heat, supply and cord-life model
hw/cmdrive/circuit.py      the circuit (parts, nets, values)
hw/cmdrive/parts.py        part catalogue with JLCPCB numbers
hw/cmdrive/placement.py    positions, copper zones, stitching vias, silkscreen
hw/cmdrive/schematic.py    KiCad schematic writer
hw/cmdrive/board.py        KiCad board builder and design-rule check (runs under KiCad's Python)
hw/cmdrive/router/         autorouter (C core, Python bookkeeping)
hw/cmdrive/fab.py          gerbers, BOM and placement file
hw/cmdrive/jlc.py          stock and price check
hw/lib/                    symbols and footprints (JLCPCB/EasyEDA conversions, a few KiCad stock parts)
hw/out/                    generated: schematic PDF, KiCad project, fabrication files
firmware/vesc/             VESC hardware target for the board
firmware/lisp/cable.lisp   constant-force script (starting point)
tests/                     pytest suite
```

The VESC firmware is GPLv3, and so are the two files in `firmware/vesc` that derive from it.
