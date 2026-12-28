# Motor cable machine

A motor-driven cable machine ("digital weight stack"): a direct-drive e-bike hub motor winds a
Dyneema cord on a small drum and holds a programmable force of up to 250 lbf on it. This repository
holds the sizing model, the drive electronics (`cmdrive`, a 48 V / 80 A-peak FOC board that runs the
VESC firmware), firmware glue and mechanical notes.

**Status: designed and checked in software. Nothing here has been built or powered.**
See [What has and has not been verified](#what-has-and-has-not-been-verified) before ordering.

There are two ways to get the drive electronics. For a first machine, buy a ready-made VESC
controller and a regeneration clamp: see
[Building it with a ready-made VESC](#building-it-with-a-ready-made-vesc). The `cmdrive` board
puts the same functions on one PCB and is described after that. Motor, drum, cord, frame, supply
and the force script are the same either way.

## The design in one table

| Question | Decision | Why |
|---|---|---|
| Motor | 48 V "1000–1500 W" gearless hub motor (about 500 rpm at 48 V, 23 pole pairs), direct drive | About 0.8 N·m per amp and 50–70 N·m peak for roughly $100; nothing else that cheap is as backdrivable |
| Drum | 80 mm groove diameter, bolted to a threaded disc adapter on the hub's freewheel thread (CAD in `mech/`) | 250 lbf is 46 N·m and 58 A; no-load cable speed 2.1 m/s; the rotor feels like a 17 kg stack |
| Supply | 48 V. Mean Well LRS-600N2-48 to start; RSP-1000-48 if you train near 250 lbf | See [Supply](#supply) |
| Regeneration | Ideal diode at the input and a brake chopper on the board, into a 3.3 Ω 100 W resistor | A mains supply cannot absorb the energy of the pull stroke |
| Control | Field-oriented torque control, VESC firmware on an STM32F405 | Force is set by q-axis current; VESC already has the motor control, tooling and scripting |
| Rotor angle | The motor's Hall sensors to start; an AS5047P on a toothed belt from the hub for smooth slow reps ([mech/README.md](mech/README.md#encoder-drive-optional)) | Halls alone make force ripple below about 0.2 m/s |
| Force readout | From motor current, corrected for drag; optionally corrected by a Bluetooth scale in the cord ([below](#force-feedback-from-a-scale)) | Current alone is good to a few percent when moving, and up to 13 % low in a hold on Hall sensors |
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

Also needed with the `cmdrive` board (the ready-made route has its own parts list in the next
section): a 3.3 Ω, 100 W or larger aluminium-housed resistor on a metal plate (brake resistor), a
normally-closed 70–80 °C thermostat clipped to it (optional, plugs into THERM), an inline fuse
(20 A for the 600 W supply) and a normally-closed emergency-stop switch (plugs into E-STOP).

## Building it with a ready-made VESC

A "75100-class" VESC controller (75 V, 100 A) runs the same firmware and the same
`firmware/lisp/cable.lisp` as the `cmdrive` board. It lacks one thing this machine needs: somewhere
for the energy of the pull stroke to go. A mains supply cannot absorb it, and VESC firmware has no
brake-resistor output. So the controller needs a regeneration clamp between it and the supply: a
diode that stops current flowing back into the supply, and a resistor that is switched across the
bus when its voltage rises.

**Status: nothing in this section has been built.** Prices and stock were read from the linked
pages on 25 December 2026. The controller's pinouts could not be read (they are pictures on the
seller's page), so check each connector against the label on the unit.

### Parts

| # | Part | What to buy | Price | Notes |
|---|---|---|---|---|
| 1 | Motor | [48 V 1500 W gearless rear hub motor](https://www.amazon.com/Rear-Wheel-Motor-Conventional-5-31Inches/dp/B0FF9XWTC8) | about $98 | Price as of 12 December, not rechecked |
| 2 | Controller | [Flipsky 75100 Pro V2.0, power-button version](https://flipsky.net/collections/v75-series/products/flipsky-75100-pro-v2-0-with-aluminum-pcb-based-on-vesc-for-electric-skateboard-electric-scooter-ebike-speed-controller) | $98 | 14–84 V, firmware 7.00, Bluetooth built in, Hall port, 10 AWG leads, cased with a heat sink |
| 3 | Supply | [Mean Well LRS-600N2-48](https://bravoelectro.com/lrs-600n2-48.html) | $66 | See [Supply](#supply) for when to buy the RSP-1000-48 instead |
| 4 | Regeneration clamp | [ODrive Regen Clamp, screw-terminal version (PWR-CLMP1-ST)](https://shop.odriverobotics.com/products/odrive-regeneration-clamp) | $89 | 12–58 V, ideal diode, 2 Ω 50 W resistor included. **Sold out on 25 December**: see the alternatives below |
| 5 | Emergency stop | [Dayton 32W275 stop station, 1 NC, twist to release](https://www.zoro.com/dayton-push-button-cntrol-station-1nc-stop-22mm-32w275/i/G5209461) | $40 | Contacts 10 A at 600 VAC. Any boxed mushroom switch with a mains-rated normally-closed contact will do, and generic ones cost less |
| 6 | Larger brake resistor (optional) | [ARCOL HS100 2R F, 2 Ω 100 W](https://www.digikey.com/en/products/detail/ohmite/HS100-2R-F/5307096) | $13 | Only if the included resistor runs too hot: see [Brake resistor](#brake-resistor) |
| 7 | Wiring | Mains cord, 12 AWG silicone wire, ring or fork terminals, 5.5 mm bullet connectors or solder splices for the phases, heat-shrink, a 10 kΩ resistor | about $25 | Generic parts, no specific listing checked |
| 8 | Enclosure | A 242 × 430 mm plate of 3/16" aluminium, a printed cover (about 500 g of filament), screws, cable clamps | not priced | Holds items 2 and 3 and the home-built clamp: see [Enclosure, and where it goes](#enclosure-and-where-it-goes). Its hardware list is in `mech/out/report.md` |

Items 2 and 4 are what replace the board: $187. With the motor, supply and stop switch the
electrical parts come to about $415.

Other controllers work the same way. The plain
[Flipsky 75100 with aluminium PCB](https://flipsky.net/collections/v75-series/products/flipsky-75100-with-aluminum-pcb-based-on-vesc-for-electric-skateboard-electric-scooter-ebike-speed-controller)
is $73 but has no Bluetooth, so it needs a USB cable to a computer or a separate Bluetooth module
on its UART port. Makerbase sells the same class as the MKSESC 75100 V2. Whatever you buy, it must
run VESC firmware 6.00 or later (the script language arrived in 6.00).

Alternatives to the ODrive clamp:

| Option | Price | What changes |
|---|---|---|
| [SureStep STP-DRVA-RC-050A](https://www.automationdirect.com/pn/STP-DRVA-RC-050A) regeneration clamp (in stock) | $93 | Same wiring. Its internal 10 Ω resistor takes only about 5 A at 48 V (240 W). Add the external 10 Ω 100 W resistor (STP-DRVA-BR-100, price not checked) on terminals R1 and R2 for about 10 A, and set the regeneration limit to −9 A instead of −20 A. Pulls at 1 m/s above roughly 125 lbf will then feel lighter than set, because the controller reduces force to stay inside that limit |
| [Build the clamp yourself](#building-the-clamp-yourself), on perfboard or as a JLCPCB-assembled board | about $40 with resistor and thermostat | Same wiring apart from the input diode. Clamps at a fixed 58 V instead of 2.5 V above the supply, so two controller settings differ. Not built or tested |
| A 48 V (13-cell) e-bike battery in place of the supply | $150 and up | No clamp and no diode: the battery absorbs the pull stroke. This is how VESC controllers are normally used. You need a charger, a fuse at the battery rated for at least 60 V DC, and a battery whose management board accepts charge current through the discharge leads |

Do not run the controller straight from the supply with no clamp. The first fast pull raises the
bus voltage until the supply's over-voltage protection latches it off.

### Wiring

```
                    emergency stop (NC, in the line conductor)
 mains L ─────────────[ E-STOP ]────────── L ┐
 mains N ─────────────────────────────────── N ├ LRS-600N2-48
 mains earth ──────────────────────────────── ⏚ ┘   (earth the frame too)
                                                 │ V+        │ V−
                                              IN+│           │IN−
                                            ┌────┴───────────┴────┐
                     2 Ω brake resistor ─R+─┤     regen clamp     │
                     on a metal plate   ─R−─┤                     │
                                            └────┬───────────┬────┘
                                             OUT+│           │OUT−
                                              red│           │black
                                            ┌────┴───────────┴────┐
   hub motor phase wires (3 thick) ─────────┤ A B C               │
   hub motor Hall cable (5 thin)   ─────────┤ HALL    VESC 75100  │
   optional stop input             ─────────┤ PPM                 │
                                            └─────────────────────┘
```

1. **Mains side.** Line, neutral and earth go to the supply's screw terminals, with the stop
   switch's normally-closed contact in the line conductor. With the 12 A limit set below, the
   supply stays near its 600 W rating, which is about 6 A from 115 V (estimated at 90 %
   efficiency). The supply's terminals are exposed: fit its terminal cover or box it, and earth
   the metal frame (the [enclosure](#enclosure-and-where-it-goes) does both). The supply has an
   input voltage switch, 115 or 230 V: set it for your mains before the first power-up.
2. **Supply to clamp to controller.** 12 AWG, each run under 0.5 m. Supply V+ and V− to the clamp's
   IN+ and IN−, the clamp's OUT+ and OUT− to the controller's red and black leads. The controller
   must be on the OUT side: the clamp can only protect what is downstream of its diode. Check
   polarity with a meter before the first power-up. No fuse is needed on the output of this
   supply, which limits its own current; with a battery a fuse is required.
3. **Brake resistor** to the clamp's R+ and R−, bolted to the frame or to an aluminium plate.
4. **Phases.** The motor's three thick wires go to the controller's three phase leads in any order.
   Solder bullet connectors or splice them; do not use small lever connectors for 58 A.
5. **Hall cable.** Hub motors usually use red for +5 V, black for ground and yellow, green and blue
   for the three sensors, sometimes with a white wire for speed or temperature. Connect power and
   ground as labelled on the controller's 6-pin HALL port and the three sensors in any order: motor
   detection learns the order. If the motor has no temperature sensor, leave that pin empty. The
   motor's plug will not match the port, so cut it off and splice to the controller's Hall adapter
   lead (use the adapter lead if one is in the box).
6. **Optional second stop.** VESC firmware has a kill-switch input (App Settings > General > Kill
   Switch Mode). For a switch that also trips on a broken wire: a second normally-closed contact
   from the PPM port's signal pin to ground, a 10 kΩ resistor from the signal pin to the port's 5 V
   pin, and mode "PPM High". This releases the motor through firmware while the mains switch
   removes power. It has not been tested.

### Brake resistor

A fast heavy pull returns about 500–700 J to the bus (670 W at 250 lbf and 1 m/s, from `make
sizing`). With 2 Ω the clamp can take 25 A, about 1250 W, so peaks are covered. The average is what
heats the resistor: a rep every three seconds near the maximum is around 200 W for as long as the
set lasts. The included 50 W resistor handles that only if it is bolted to metal. A 300 g
aluminium plate warms about 20–25 °C over a 30 s set at that rate. If it is too hot to touch after a
set, fit the 100 W part. Slow reps return little: below about 0.4 m/s at 250 lbf the motor's own
resistance uses all of it.

The clamp holds the bus within about 2.5 V of the supply voltage, so near 50.5 V with the supply
at 48 V. Leave the supply's trim at 48 V: the clamp's limit is 58 V.

### Enclosure, and where it goes

![The electronics on their plate, cover off](mech/docs/preview_enclosure.png)

Keep the supply, the controller, the clamp and the brake resistor off the floor, also when the
motor is on it or in it. The supply is a fan-cooled component with a perforated case and mains on
open terminals, made to be built into something, and the brake resistor needs air to get rid of
its heat. [mech/README.md](mech/README.md#electronics-enclosure) has a box for all of them: a
242 × 430 mm aluminium plate that everything bolts to, which is also the heat sink and the earth,
under a printed cover in two halves. It hangs upright with the cables entering at the bottom, on a
rack upright (the same back bars and bolts as the motor's clamp) or on a wall beside the machine.
Only the motor's cable goes down to the floor.

It is laid out for the Flipsky 75100 Pro V2.0 or the plain 75100, the LRS-600N2-48, and the
[home-built clamp](#building-the-clamp-yourself): the perfboard in a tray, the bridge and the
brake resistor on the plate, the thermostat beside the resistor, the four lever connectors in a
holder. The ODrive clamp would need its own holes where the tray is; I have not measured one.
`make mech` writes the enclosure's files along with the drum's. Like the rest, it has not been
built.

### First power-up and settings

Use VESC Tool on a computer over USB for setup. Do steps 1–3 before connecting the motor.

1. Power the supply, clamp and controller with no motor. Trim the supply to 48.0 V. VESC Tool should
   show about 48 V input.
2. On the Firmware page, note the hardware name it reports. Only ever load firmware built for that
   name. The unit ships with 7.00, which is recent enough, so there is no need to update.
3. Set these and write them to the controller. The stock defaults are for a battery (100 A in both
   directions, 90 V) and will trip the supply.

   | Setting (Motor Settings > General) | Value | Why |
   |---|---|---|
   | Battery Current Max | 12 A | What the 600 W supply delivers continuously |
   | Battery Current Max Regen | −20 A | What 2 Ω can absorb at 50 V, with margin |
   | Maximum Input Voltage | 56 V | A fault here means the clamp is not working. A fault releases the cord |
   | Battery Voltage Cutoff Start / End | 42 V / 40 V | The wizard otherwise sets these for a battery |
   | Motor Current Max / Max Brake | 15 A / −15 A for first tests, 80 A / −80 A later | 58 A is 250 lbf on the 80 mm drum |
   | Absolute Maximum Current | 150 A | The controller's default |

   Set these again after any "restore defaults" or after running the setup wizard, which
   overwrites the battery limits.
4. Connect the phases and the Hall cable. With the drum free to turn and no cord on it, run the
   "Setup Motors FOC" wizard (large outrunner, direct drive). It should find the Hall sensors and
   report resistance, inductance and flux linkage. Put those into `model/sizing.py` and re-run
   `make sizing`. Then enter the table from step 3 again.
5. In Motor Settings > Additional Info set motor poles to 46, gear ratio to 1 and wheel diameter
   to 83 mm (drum groove diameter plus one cord diameter). The script's position and speed depend on
   these.
6. Set App Settings > General > App to Use to "UART", so that no throttle input can command the
   motor. If Bluetooth stops working after that, put the setting back as shipped.
7. Test the clamp before trusting it. From VESC Tool's bottom toolbar run the bare motor at a duty
   of 0.5, then apply 3 A of brake current. The rotor holds only about 10 J at that speed, so the
   resistor will not warm, but that is enough to push the bus past 56 V if the clamp is not
   working. Pass: the motor stops and the input voltage peaks near 50–51 V. Fail: an over-voltage
   fault, which means the clamp or resistor wiring is wrong.

### Operating it

1. Fit the drum and cord and clamp the frame down. The force is only as right as `kt` and `drag-n`
   at the top of `cable.lisp`, so measure yours. With a Bluetooth scale, load the script first (step
   2) and then follow [Calibrating with the scale](#calibrating-with-the-scale). Without one, set a
   fixed current in VESC Tool, read the force on a luggage scale at three currents while the cord
   moves steadily in each direction, and put your values in before loading the script.
2. Load the script: VESC Dev Tools > Lisp, open `firmware/lisp/cable.lisp`, Upload. It is stored on
   the controller and starts at every power-up, disarmed.
3. There is no phone page yet. Set the force from the Lisp page's command line, over USB or
   Bluetooth, or from a terminal with `python3 tools/scale_relay.py --no-scale` (its commands are
   in the next section). On the Lisp page force is in newtons (1 lbf = 4.45 N):

   ```
   (def home (get-dist))    ; with the handle parked: call this position zero
   (def f-set 44.5)         ; 10 lbf
   (def armed 1)            ; apply force
   (def armed 0)            ; release
   ```

   Any BLE client can do the same with the packet types documented in the script.
4. Start at a few newtons with `f-max` lowered to what you are testing. If the cord pays out when
   it should wind in, tick "Invert Motor Direction" in the motor settings; do not change signs in
   the script.
5. Keep the motor current limit low until the direction, the end stops and the stop switch have
   each been tried. Then raise it in steps.
6. Pressing the stop switch removes mains from the supply. The cord goes slack once the supply's
   output capacitors have drained. By estimate from the supply's hold-up time that is tens of
   milliseconds at high force and up to about half a second at light force; measure it on your
   unit. Twist to release, wait for the controller to boot, and arm again.

The controller's case is its heat sink. At a held force all the current sits in one or two of its
transistors, so the firmware's temperature limit may reduce force during long heavy holds before
the motor itself is warm. Bolt the case to the frame, or add a fan, if that happens.

### Force feedback from a scale

Plain current control gets three things wrong, and a scale in the cord sees all three:

* **The Hall sensors.** In a hold the controller knows the rotor's angle only to the nearest Hall
  edge, so the force is anywhere from 87 to 100 % of the setting, depending on where in a 1.9 mm
  step of cord the hold happens to be. That matters for finger training, where the steps between
  loads are 5 to 10 %.
* **The calibration.** `kt` and `drag-n` are measured once and drift as the motor warms.
* **The guide pulley.** Its friction is between the motor and your hand, and the motor cannot see
  it.

Hang a Tindeq Progressor, or any scale that speaks its Bluetooth protocol (the open-source
[hangman](https://github.com/kesyog/hangman) and Crimpdeq do), between the cord and the handle or
edge block. `cable.lisp` then corrects the motor's force, slowly and within limits, until the
scale reads the setting.

The scale can only be connected to, and so can the controller's Bluetooth, so something has to
connect to both. `tools/scale_relay.py` does that from any computer with Bluetooth, a laptop or a
Raspberry Pi left by the machine:

```
pip install bleak
python3 tools/scale_relay.py --scale-only     # first: does it find the scale and read it?
python3 tools/scale_relay.py                  # then: scale and controller
```

It starts the scale, takes its first second of readings as zero (leave the cord slack), passes
each reading on, and shows a status line. Type commands while it runs:

```
home          call the present cord position "parked"
f 20kg        the weight: kg, lb, or newtons with no unit
zone 15       millimetres of travel over which the force fades in (50 at first)
arm           apply force
disarm        release
scale off     ignore the scale (scale on: use it again)
tare          zero the scale again (cord slack)
cal           measure kt and drag-n against the scale (below)
q             release and quit
```

For pickups from the floor set a short zone, such as `zone 15`: the load then comes on over the
first 15 mm, the way a weight comes off the ground as its sling tightens.

What to expect, from `make scale-loop` (a simulation, not a measurement): a 45 kg pickup held for
eight seconds, the hand wandering by a millimetre, a guide pulley that takes 3 %.

| | Average force over a hold | Worst moment |
|---|---|---|
| No scale, the hand quite still | 10.5 % low to 3.0 % high | 10.5 % |
| No scale | 5.2 % low to 0.8 % high | 10.9 % |
| Scale, readings arriving up to 150 ms late | within 0.3 % | 6 to 7 % |

The average is what the scale buys: load 1 and load 2 are now as far apart as you set them. From
moment to moment the force still moves by a few percent as the hand wanders across Hall steps,
because a correction slow enough to be stable over Bluetooth cannot follow that. An
[angle sensor on the motor](mech/README.md#encoder-drive-optional) is what removes it. The scale's
own calibration error stays, whatever the script does.

How the correction behaves (the numbers are at the top of `cable.lisp`):

* It closes most of an error in 0.2 s, and never changes the motor's force by more than 25 %.
* It ignores a reading more than 40 % from the setting (a scale that is not in the cord, or pounds
  taken for kilograms), and holds still while the cord moves faster than 0.3 m/s.
* If readings stop for a quarter of a second it fades away over two seconds and the script carries
  on as before. The force never goes above `f-max`.
* Readings may arrive up to about 150 ms late. If the "correction" figure in the status line
  swings instead of settling, lower `trim-ki`.

The relay is not a stop switch, and the scale is not a safety device. If the relay dies the force
stays on.

#### Calibrating with the scale

The same relay measures `kt` and `drag-n`, in place of reading a luggage scale by hand. Start it with
the scale in the cord, and type `cal` (or choose the weights: `cal 5kg 15kg 40kg`; the default is 5,
10 and 20 kg). It then leads you through it:

1. Let the cord all the way in and slack, and press Enter. The scale is zeroed.
2. Press Enter to arm the motor at the first weight. Draw the cord out and let it back in, about half
   a metre in two seconds each way, until the status line has counted three seconds of steady
   movement in each direction. It says "faster" or "slower" if a stroke cannot be used.
3. Let the cord in and press Enter for the next weight. The force changes only when you press Enter
   with the cord parked. `stop` releases it at any time.
4. It prints the two lines to put in `cable.lisp`. `cal keep` uses them at once, until the
   controller is switched off.

It compares the motor's measured current with the scale while the cord moves, because above about
0.09 m/s the controller interpolates between Hall edges and the 87 to 100 % error of a hold is
absent. Out and in differ by twice the drag, and that separates `drag-n` from `kt`. While it
measures, the script leaves out its drag correction and the scale's correction.

**Calibrating does not replace the correction in use.** It fixes the constants, not the Hall sensors'
error, which stays in every hold and in very slow movement. So after calibrating, the relay goes on correcting
as before whenever the scale is in the cord; `scale off` shows you what the machine does without it.
If that ripple turns out not to matter to you, take the scale out of the cord and keep the
calibration.

In simulation (`tests/test_scale_loop.py`) it finds `kt` within 1 % and the drag within 1 N on a motor whose
constants were wrong by 10 % and 8 N. It cannot be better than the scale's own calibration.

#### The relay on the machine itself

A VESC Express board on the controller's CAN port could do the relay's job with nothing else
switched on: the development version of its firmware lets a script connect to another Bluetooth
device. That script is not written.

### Building the clamp yourself

`hw/cmdrive/clamp.py` is the cmdrive board's input diode and brake chopper as a circuit of its own, in
two variants. `make clamp` writes both to `hw/out/clamp/`.

| | Perfboard (`regenclamp_tht`) | JLCPCB assembly (`regenclamp_smd`) |
|---|---|---|
| Parts | Through-hole, bought loose | Only parts already in the cmdrive catalogue |
| Input diode | KBPC5010 bridge rectifier bolted to the frame, about 0.9 V and 11 W at 12 A | Ideal diode (LM5050-1 and a FET), under 0.2 W |
| Files | Schematic (KiCad and PDF), parts list, [wiring list](hw/out/clamp/regenclamp_tht_wiring.md) | Schematic (KiCad and PDF), JLCPCB BOM |
| What is missing | Nothing to order but the parts | **A board layout.** It cannot be ordered yet |
| Stock check | `make check-stock-clamp` against LCSC | `make check-stock-clamp` against JLCPCB's library |

**Status: neither has been built.** KiCad reads both schematics back to the same netlist as the
model, and `tests/test_clamp.py` checks polarity, thresholds and the 12 V rail's current budget.
The stock check could not reach JLCPCB or LCSC from where this was written. The perfboard parts
were looked up by hand instead (table below); the JLCPCB variant's parts all passed the cmdrive
stock check on 12 December.

How it works, both variants: a comparator watches the bus through a divider. Above 57.8 V it turns
a FET on, which puts the brake resistor across the bus; below about 55.6 V it turns it off. A 2.5 V shunt
reference sets the threshold and a second one makes the 12 V rail for the comparator and gate
driver from the bus. With no power on the 12 V rail the FET is held off.

#### Perfboard parts

Prices and stock are from LCSC's pages and product API as cached between October and December
2026, so run `make check-stock-clamp` before ordering. LCSC sells some of these in fives. Every
numbered part is a standard type that DigiKey and Mouser also stock under the same part number.

| Ref | Part | LCSC | Qty | Each | Stock seen |
|---|---|---|---|---|---|
| BR1 | KBPC5010 bridge rectifier, 50 A, insulated metal case, 6.3 mm tabs | C2940149 | 1 | $0.62 | 76 |
| Q2 | IRFB4110PBF N-MOSFET, 100 V, TO-220 | C2650 | 1 | $1.01 | 14,435 |
| U3 | TC4420CPA gate driver, DIP-8 | C48733 | 1 | $1.69 | 94 |
| U2 | LM393P dual comparator, DIP-8 | C5209 | 1 | $0.15 | 715 |
| U4, U5 | TL431ACLPR 2.5 V shunt reference, TO-92 | C80098 | 2 | $0.14 | 19,215 |
| D3 | 1.5KE68A TVS diode, axial | C2959735 | 1 | $0.19 | 2,280 |
| D4 | SB5100 Schottky diode, 100 V 5 A, axial | C417544 | 1 | $0.15 | 640 |
| CB1, CB2 | 470 µF 100 V electrolytic, 16 × 31.5 mm | C18164658 | 2 | $0.69 | 1,282 |
| R113 | 3.9 kΩ 2 W resistor | any | 1 | about $0.20 | |
| R101–R115 | ¼ W 1 % resistors: 100 kΩ × 4, 10 kΩ × 5, 4.7 Ω, 9.1 kΩ, 1 MΩ, 6.8 kΩ, 39 kΩ | any kit | 14 | cents | |
| C101–C106 | Ceramic 1 µF, 100 nF × 2, 1 nF × 2 (50 V); electrolytic 10 µF 50 V | any | 6 | cents | |
| D5 | Red 5 mm LED | any | 1 | cents | |
| | Perfboard, 5 × 7 cm, pad per hole: [Adafruit 4786](https://www.adafruit.com/products/4786), pack of 3 | | 1 | $2.95 | Out of stock on 25 December; any generic 5 × 7 cm board will do |
| | Clip-on TO-220 heat sink for Q2 | any | 1 | about $1 | |
| | Brake resistor, 3.3 Ω 100 W: [ARCOL HS100 3R3 J](https://www.digikey.com/en/products/detail/ohmite/HS100-3R3-J/5307116) | | 1 | $12.56 | |
| | Thermostat for the resistor, 80 °C normally closed, 15 A at 125 VAC: [Cantherm CS708025Z](https://www.digikey.com/en/products/detail/cantherm/CS708025Z/2195544) | | 1 | $4.69 | |
| | Lever connectors for the power joints: [WAGO 221-613](https://www.zoro.com/wago-lever-wire-connector-10-awg-max-3-port-transparent-polycarbonate-insulation-600-v-41-a-30-pk-221-613k194-4045/i/G912175121), 41 A | | 4 | about $1.25 | Zoro sells them in a pack of 30 for $26.69 |
| | 6.3 mm insulated quick-connect terminals, 12 AWG wire | any | | about $5 | |

That is about $7 of numbered parts from LCSC (buying the fives), about $40 with everything in the
table, before shipping. Bought assembled, the ODrive clamp is $89 with its resistor.

#### Building it on perfboard

1. Work from the [wiring list](hw/out/clamp/regenclamp_tht_wiring.md): one line per net, every
   pin on a line joined together. The schematic PDF shows the same thing with a label on every pin.
2. Keep the heavy current off the perfboard's pads. The path that carries 17 A is: resistor R−,
   a 14 AWG wire soldered to Q2's drain leg, Q2's source leg, a 14 AWG wire to the ground joint.
   D4 goes straight from the drain leg to the bus wire. Everything else on the board carries
   milliamps.
3. The bridge rectifier is not on the board. Bolt it to the frame or to the enclosure's plate (its
   case is insulated). Supply positive goes to one AC tab with a short jumper to the other, the
   "+" tab is the bus, the "−" tab stays empty.
4. Join with lever connectors, two linked by a short wire for each joint: the bus (bridge "+",
   controller red, resistor R+, board VBUS) and ground (supply negative, controller black, Q2's
   source wire, board GND).
5. CB1 and CB2 go across the board's VBUS and GND wires, D3 beside them with its band to VBUS.
6. Look up the pin order of Q2, U4 and U5 in the data sheet of the part you bought. For the usual
   parts: TO-220 with the label facing you and legs down is gate, drain, source; a TL431 in TO-92
   with the flat face toward you and legs down is reference, anode, cathode. Makers number these
   pins differently, which is why the wiring list names them by function.
7. R104, R105 and R106 set the threshold. Use 1 % parts and measure them if you can.
8. Clip the thermostat's wires into the mains line conductor in series with the emergency stop,
   and bolt the thermostat to the same metal as the brake resistor, right beside it, with thermal
   compound (the enclosure's plate has two holes for it 3 mm from the resistor). If the FET ever
   fails shorted, the resistor sits across the supply at 700 W, which is about 115 % of the supply's
   rating: the supply should then shut down by itself within seconds, and the thermostat removes
   mains if it does not. Fit it with the JLCPCB variant too: that board's own thermostat input
   cannot help with a shorted FET.

Checks before the controller is connected, with the brake resistor disconnected and the supply at
48 V: the 12 V rail reads 11.5–12.8 V; U4's cathode reads 2.5 V; U2 pin 3 reads about 2.05 V
(the bus divided by 23); the LED is off. Bridge R105 with a wire for a moment: the LED lights. That
is the chopper switching, at half the real threshold. Remove the wire, connect the resistor, and
check that it stays cold.

#### What changes in the setup above

| | ODrive clamp | This clamp |
|---|---|---|
| Bus voltage while braking | about 50.5 V | 55.6–57.8 V |
| Maximum Input Voltage (step 3) | 56 V | 61 V |
| Battery Current Max Regen (step 3) | −20 A | −15 A (3.3 Ω carries 17 A at 56 V) |
| Clamp test (step 7) | peaks near 50–51 V | peaks near 58 V; a fault at 61 V means it is not working |
| Supply trim | 48 V | 48 V, and never above 52 V: the chopper must stay off at the supply's own voltage |
| Bus voltage at rest | 48 V | about 47 V on perfboard (bridge drop), 48 V with the ideal diode |

### What the board adds

Force, speed and control quality are the same: both run the same firmware on the same motor, and
the ready-made controller has more current and voltage headroom. The board's advantages are
integration and a few hardware-level details:

| | Ready-made VESC and clamp | `cmdrive` board |
|---|---|---|
| Regeneration | External clamp box and resistor | Diode and brake chopper on the board, thresholds fixed in hardware, the processor can see when the chopper is on, thermostat input for the resistor |
| Emergency stop | Mains switch (the supply takes an estimated 0.02–0.5 s to drain), plus an optional firmware kill input | Loop in series with the gate driver's enable: stops at once, with the processor still powered and reporting |
| Safe defaults | Typed into VESC Tool; a reset restores battery-sized limits | Compiled into the firmware (12 A supply limit, −17 A regeneration, 61 V fault) |
| Current measurement | About 0.25 A per ADC count if the unit matches the firmware's `75_100_V2` hardware file: about 1 lbf per count | 0.081 A per count: 0.35 lbf per count. Matters only for light loads |
| Load cell | A Bluetooth scale in the cord ([Force feedback from a scale](#force-feedback-from-a-scale)); or an I²C bridge ADC breakout (NAU7802) on the COMM port | The same, and the chip is on the board |
| Rotor angle | Hall sensors, or an SPI encoder in place of them on the same port (on a Flipsky, probably after taking three filter capacitors off) | Hall and SPI encoder ports side by side |
| Radio | Bluetooth (on the Pro V2.0) | ESP32-C3 running VESC Express: Bluetooth and Wi-Fi |
| Fan | None | 12 V output switched on transistor temperature |

In neither case does the script read a wired load cell yet. None of the board's additions is needed to
prove the machine. Build with the ready-made controller first, measure the motor, and order the
board only if you want the hardware stop, the single-PCB packaging, or more than one machine.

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
cheaper than a ready-made controller plus a regeneration clamp (about $190, see
[above](#building-it-with-a-ready-made-vesc)), and those are tested hardware.
[What the board adds](#what-the-board-adds) lists what you get for building it.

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
make clamp           # regeneration clamp for a ready-made VESC: schematics, BOMs, wiring list
make check-stock-clamp   # stock and prices for both clamp variants (UNITS=5 by default)
make mech            # drum, motor mounts, electronics enclosure and encoder drive into mech/out/ (needs only Python: installs its CAD tools into .venv)
make scale-loop      # what force feedback from a scale does to a hold (a simulation)
make lispbm          # once: build the LispBM interpreter the VESC firmware carries, so the tests can run cable.lisp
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
* `make mech` checks the drum and the mounts: the drum, spacers, plate and nut fit on the axle as
  it is described in `mech/params.toml`; no two parts overlap, on the floor or on a rack; the
  printed parts need no supports; the DXF outlines read back at the right size; and each load in
  `mech/out/report.md` is inside its limit by hand calculation. For the enclosure it checks that
  the controller, the supply, the board and the brake resistor fit under the cover with the
  clearances they need, that the screws into the supply stay within the 3 mm its data sheet
  allows, and that nothing in it overlaps anything else. For the encoder drive it checks that the
  tooth numbers divide, that the pulleys fit between the hub and the side plate, and that the
  magnet is the right distance from the sensor.
* After `make lispbm`, the tests run `firmware/lisp/cable.lisp` in the LispBM interpreter that the
  VESC firmware carries, on a PC, with stand-ins for the motor: the whole file starts and
  both of its loops run; it obeys every packet `tools/scale_relay.py` can send and reports what the
  relay expects; in calibration mode it gives the plain force; and through a pickup with a scale it gives the same current as
  `model/scale_loop.py`, step by step.

Not verified, in order of risk:

1. **Nothing was built.** Layout-dependent behaviour (switching overshoot, current-sense noise,
   buck converter stability, thermal performance) is unknown until a board is on a bench.
2. **The firmware files were never compiled.** `firmware/vesc/hw_cmdrive.[ch]` follow the Stormcore
   100S target of the VESC source tree; build them with `make fw_custom` in a checkout of
   `vedderb/bldc` and expect to fix small things. The LispBM script has run only in an interpreter
   on a PC, never on a controller: the calls that reach the motor (`set-current`, `get-dist`,
   `get-speed`) were stand-ins there.
3. **Motor data are family values.** The saturation knee (about 70 N·m), rotor inertia
   (0.03 kg·m²) and thermal constants are estimates; measure your motor.
4. **Footprints come from JLCPCB/EasyEDA's library** (converted, courtyards regenerated). The
   pin-1 orientation of polarised parts in the placement file must be checked in JLCPCB's
   preview before paying; this is normal for any KiCad-to-JLCPCB order.
5. **The brake chopper on cmdrive turns off nearer 57 V than the 55.5 V stated above.** Its LED
   and the MCU's sense divider hang on the comparator output, which `brake_thresholds()` does not
   model; by hand calculation the hysteresis is about 1 V, not 2.3 V. The chopper still works but
   switches more often. The stand-alone clamp (`hw/cmdrive/clamp.py`) puts the LED on the gate
   driver's output instead; cmdrive has not been changed.
6. **First programming needs an ST-Link** on the SWD header. The STM32's USB bootloader is
   reachable (bridge BOOT while powering up), but it also listens on pins this board uses, so
   USB flashing may not be reliable.
7. **The mechanical parts are CAD only.** The motor's dimensions behind them are typical values
   from sellers' listings, and how much cord the drum can hold depends on one of them (how far the
   axle sticks out). The load figures are hand formulas with no test behind them.
   [mech/README.md](mech/README.md) lists what to measure and what remains to judge.
8. **The scale feedback has never met a scale.** The script's arithmetic and the packet formats
   are tested, and `tools/scale_relay.py` has run against a pretend scale and controller in the
   tests, never over a radio. The table of what a hold gains is a simulation in which the hand's
   movement, the pulley's friction and Bluetooth's delay are guesses. The calibration has likewise
   only measured a simulated motor.
9. **The encoder drive is CAD only**, its error figures are arithmetic from the sensor's data
   sheet, and a ready-made Flipsky probably needs three capacitors taken off before it will read
   the sensor ([mech/README.md](mech/README.md#encoder-drive-optional)).
10. **The enclosure is CAD only too.** The sizes of the supply, the brake resistor and the
   controller's case are from data sheets and listings; where the controller's sockets are, and
   how warm the plate gets, are estimates. It is a home-made box for mains wiring, tested against
   no standard.

## Bring-up order (cmdrive board)

For a ready-made controller use [First power-up and settings](#first-power-up-and-settings) instead.

1. Inspect, then power VIN+ from a current-limited bench supply at 20 V / 0.2 A with nothing
   connected. Expect about 12 V, 5 V and 3.3 V on the rails, POWER lit, and under 60 mA.
2. Flash the VESC bootloader and firmware over SWD; flash VESC Express ("Devkit C3" build) to the
   ESP32-C3 over its USB port. Connect VESC Tool over USB, then over Bluetooth.
3. Raise the supply to 48 V. Check the bus voltage reading in VESC Tool. Raise it slowly past 58 V
   with the brake resistor connected: BRAKE lights and the supply current jumps.
4. Connect the motor phases and Hall cable, limit the current to 10 A, run motor detection. Compare
   resistance, inductance and flux linkage with `model/sizing.py` and re-run the model.
5. Clamp the motor, fit the drum and cord, load `firmware/lisp/cable.lisp`, and try it at a few newtons.
   Then [calibrate with a Bluetooth scale](#calibrating-with-the-scale), or by hand against a luggage
   scale at three forces in both directions.

## Mechanics

`mech/` holds CAD for the drum, the motor cradle, its two bases (a wooden floor and a squat-rack
upright), printed jigs for making the steel parts by hand, an
[enclosure for the electronics](#enclosure-and-where-it-goes), an optional
[belt drive for an angle sensor](mech/README.md#encoder-drive-optional), and a load check. `make mech` writes
STEP, STL and DXF files, pictures and a report to `mech/out/`; [mech/README.md](mech/README.md) has
the materials, where to have parts made, and the making and mounting steps. None of it has been
built, and the motor's dimensions in `mech/params.toml` are from listings of similar motors: measure
yours before ordering anything.

![The motor cradle on a wooden floor](mech/docs/preview_floor.png)

* **Drum.** 80 mm at the bottom of a 3.6 mm-pitch helical groove for 3 mm cord, 38 mm wide between
  flanges and 43.4 mm long: two dead wraps plus 2 m of travel in a single layer. Six M5 screws hold
  it on a steel threaded disc adapter (1.375" × 24 TPI to a 44 mm bolt circle, about $10) on the
  motor's freewheel thread, where the cord's pull tightens the adapter the way a chain would (seen
  from the drum's outer end, the pull must turn the drum clockwise). The
  hub's own disc mount is not used: it is only about 15 mm inside the frame, room for under 0.9 m of
  cord. Turn the drum from 6061 aluminium to keep (18 MPa of hoop stress at 250 lbf). A solid PETG
  print proves the geometry and is good to about 120 lbf, MJF nylon to about 160 lbf.
* **Room on the axle.** There are only about 32 mm between the freewheel shoulder and the locknut,
  so the frame plate on that side sits 15 mm further out, on six M14 washers inside the drum's bore.
  With the assumed axle (37.5 mm beyond the locknut) 2 m of cord just fits; `mech/out/report.md` has
  the table for other axles.
* **Cord on the drum.** A spliced eye under an M6 button-head screw in a pocket in the drum's outer
  end, which opens into the last turn of the groove. Never fewer than two wraps left on the drum
  (the script's `x-max`): the eye then holds under half the cord force.
* **Handle end.** Locked Brummel eye splice with a 22 cm bury round a thimble, a 20 kN-rated
  carabiner or forged swivel, then any standard cable attachment. Gym snap hooks are typically
  rated near 300 kg: enough for the load, but buy hardware with a stamped rating. A rubber stop
  ball above the eye keeps the end out of the guide and gives the firmware a parked position.
* **Guide.** The cord leaves the drum through a swivelling ball-bearing pulley or a polished
  fairlead at least 0.6 m away and in line with the middle of the groove, so that it lays into the
  groove without a level-wind (1.7 degrees either side at 0.6 m).
* **Frame.** Two identical side plates of 1/4" × 3" flat bar with 10.2 mm slots that fit the axle
  flats (torque arms): the axle carries the full 46 N·m reaction. Each plate is bolted to a foot of
  2" angle, and an M6 keeper screw beside each slot stops the axle leaving it if a nut works loose.
  The feet are screwed to a wooden floor (the platform you stand on, so the pull is closed through
  your own weight) or bolted to two rails that clamp round a rack upright without using its holes.
  The cord must leave the drum along the base, on the side of the drum nearest to it.
* **Electronics.** In their own box on an aluminium plate, upright on a rack upright or a wall,
  not on the floor: see [Enclosure, and where it goes](#enclosure-and-where-it-goes).
* **Encoder, if you add one.** The axle is fixed, so the sensor cannot sit on it. A printed
  115-tooth pulley goes on the hub's disc-brake mount, which the drum leaves free, and a belt
  turns a 20-tooth pulley on a short shaft through the side plate, with a magnet on its end in
  front of an AS5047P board. The sensor turns 5.75 times per turn of the motor, so its error
  counts 4 times instead of 23, and 4 is the encoder ratio the controller is given. It makes slow
  movement smooth; it does not make the force exact.
  [mech/README.md](mech/README.md#encoder-drive-optional) has the parts, the three extra holes and
  the controller's settings.

## Safety

This machine can pull 250 lbf on a cord attached to a person. The hardware has an emergency stop
(a loop on the board, or a mains switch with a ready-made controller), a current limit,
over-voltage and over-temperature cut-offs, and the firmware drops the force
if the control script stops. Loss of power or any fault *releases* the cord rather than pulling
harder. That is the safer direction, but a load that vanishes mid-lift can still drop you:
start light, keep the stop switch within reach, limit `f-max` to what you are testing, and treat
every first run of new software as if the motor will do the opposite of what you asked.

## Layout of the repository

```
model/sizing.py            force, speed, heat, supply and cord-life model
model/scale_loop.py        force feedback from a scale: the script's arithmetic in Python, and a simulated hold
hw/cmdrive/circuit.py      the circuit (parts, nets, values)
hw/cmdrive/parts.py        part catalogue with JLCPCB numbers
hw/cmdrive/placement.py    positions, copper zones, stitching vias, silkscreen
hw/cmdrive/schematic.py    KiCad schematic writer
hw/cmdrive/board.py        KiCad board builder and design-rule check (runs under KiCad's Python)
hw/cmdrive/router/         autorouter (C core, Python bookkeeping)
hw/cmdrive/fab.py          gerbers, BOM and placement file
hw/cmdrive/jlc.py          stock and price check (JLCPCB for assembled parts, LCSC for loose ones)
hw/cmdrive/clamp.py        stand-alone regeneration clamp for a ready-made VESC, two variants
hw/out/clamp/              generated: clamp schematics, BOMs, perfboard wiring list
hw/lib/                    symbols and footprints (JLCPCB/EasyEDA conversions, a few KiCad stock parts)
hw/out/                    generated: schematic PDF, KiCad project, fabrication files
firmware/vesc/             VESC hardware target for the board
firmware/lisp/cable.lisp   constant-force script, with force feedback from a scale (starting point)
tools/scale_calibration.py works out kt and drag-n from the scale (the relay's "cal" command)
tools/scale_relay.py       carries a Bluetooth scale's readings to the controller; sets the force from a terminal
mech/cablemech/            drum, motor cradle, floor and rack mounts, jigs, load check, electronics enclosure, encoder drive (build123d)
mech/params.toml           their dimensions: the motor's go here once measured
mech/docs/                 pictures of them
tests/                     pytest suite
```

The VESC firmware is GPLv3, and so are the two files in `firmware/vesc` that derive from it.
