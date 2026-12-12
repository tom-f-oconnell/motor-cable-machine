**Bottom line:** your hub motor can do this directly, with no gearbox. With an 80 mm drum, 250 lbf is 46 N·m and 58 A of phase current, and the cable tops out around 2.1 m/s on 48 V. I designed a JLCPCB-buildable drive board for it that passes KiCad's design-rule check with 0 violations, but nothing has been built or powered, and the firmware files have not been compiled.

The Amazon link was readable: a 48 V 1500 W, 500 rpm gearless rear hub, 55 N·m, about $98 plus shipping. All motor numbers below are published values for that motor family, not measurements of your unit.

## Your questions

- **FOC:** yes. Force is set directly by torque current, it is smooth at low speed, and regeneration on the pull stroke is controlled.
- **Speed needed:** near-max lifts move under 0.5 m/s, normal reps 0.5–1 m/s, explosive light pulls reach about 2.2–2.8 m/s. This design gives 2.1 m/s unloaded and 1.6 m/s while delivering 250 lbf, so only the fastest ballistic moves are out of reach.
- **Torque and heat:** 46 N·m is inside the listing's 55 N·m. Holding 250 lbf costs about 420 W in the windings: roughly 1–6 minutes from cold, and about 120 lbf can be held indefinitely.
- **Feel:** the rotor behaves like a 17 kg stack regardless of the setting, and motor drag is about 3 lbf, which the control script compensates.
- **Supply:** 48 V. Buy a Mean Well LRS-600N2-48 (about $65), a 3.3 Ω 100 W aluminium brake resistor, a 20 A fuse and a normally-closed e-stop switch.
  - The 600 W unit covers any normal tempo up to about 150 lbf (0.64 m/s return).
  - At 250 lbf it holds the load but the return stroke is limited to 0.15 m/s continuously, 0.57 m/s in 5-second peaks.
  - It latches off if overloaded for more than 5 s, so the firmware default limits input current to 12 A.
  - For regular near-max training, the RSP-1000-48 (about $270) recovers by itself instead of latching.
- **Encoder:** start on the motor's Hall sensors. They ripple below roughly 0.2 m/s, so later add an MT6835 or AS5047P magnetic encoder on a 1:1 printed GT2 belt off the drum flange. The board has ports for both.
- **Force sensing:** motor current alone should be good to a few percent after one calibration against a scale. The board also carries a 24-bit load-cell input if you want better.
- **Phone:** an ESP32-C3 on the board runs stock VESC Express (Bluetooth and Wi-Fi). The VESC Tool phone app with a custom page, or any BLE client, can set the force.
- **Cord and attachment:**
  - Cord: 1/8" (3 mm) AmSteel-Blue, 2300 lbf minimum strength.
  - Drum: 80 mm, helically grooved, 40 mm wide for 2 m of travel, bolted to the hub's disc mount or a $10 freewheel-thread disc adapter.
  - Handle end: spliced eye on a thimble, then a 20 kN carabiner and any standard attachment.
  - Guide: a swivelling pulley or fairlead about 0.5 m from the drum.
  - Frame: space beside the hub is tight, so the frame plate on the drum side sits 10–15 mm further out than a bike dropout.
- **Small motors and gearboxes:** the commercial units are not geared. Voltra and Speediance describe direct drive, and Podium's patent uses a 7 N·m motor on a 21 mm spool for 150 lb. The small spool is the reduction, and backdrivability matters because you back-drive the motor every rep.
  - A small outrunner with a 7–10:1 belt would work, but it runs hotter, is louder, and its inertia is multiplied by the ratio squared.
  - Your hub motor is the cheap version of the pancake motors those products use, so I'd keep it and did not design a reduction.
  - If about 100 lbf is enough, a hoverboard motor with a ~40 mm spool is the small option.

## What I built

Everything is in `/home/yang/src/motor-cable-machine`; nothing is committed.

- **Board (`cmdrive`):** 100 × 110 mm, 4 layers, VESC-compatible.
  - STM32F405 and DRV8353S gate driver, six 100 V FETs, 1 mΩ shunts with a ±140 A range.
  - Ideal-diode input, so regeneration cannot reach the supply and reversed leads are survivable.
  - A hardware brake chopper (on at 57.8 V), a hardware e-stop loop, CAN, and a 12 V fan output.
- **Outputs:** `hw/out/cmdrive_schematic.pdf`, `hw/out/kicad/cmdrive.kicad_pcb`, JLCPCB gerbers/BOM/placement in `hw/out/fab/`, and pictures in `hw/out/img/`.
- **Firmware:** a VESC hardware target in `firmware/vesc/` and a starter constant-force script in `firmware/lisp/cable.lisp`.
- **Sizing model:** `model/sizing.py`; `README.md` has pinouts, bring-up order and mechanics.

Checks that ran:

- 102 tests pass.
- KiCad reads the generated schematic back to the same netlist.
- KiCad's design-rule check reports 0 violations and 0 unconnected pads.
- Every part was in stock at JLCPCB today.

Cost: parts are $37 per board, with 25 "extended" part types adding about $75 per order. My estimate is roughly $115 each for two assembled boards or $70 each for five. You hand-solder three bulk capacitors and the wires.

## Before you order

- **For one prototype the board is not the cheap path.** A ready-made VESC 75100-class controller ($70–100) runs the same firmware and script. It lacks the brake chopper, input diode, load-cell input and radio, so regeneration needs an external clamp.
- **Two things I tried were blocked by the permission system:**
  - Running the Freerouting autorouter was denied, so I wrote a small router for this board. It routes everything, but have the layout looked over in KiCad.
  - Compiling the VESC firmware with my hardware files was denied. Its pins, ADC channels and scale factors are cross-checked against the netlist by tests, but expect small compile fixes. The command is in the README (`make fw_custom`).
- **The force script was written from documentation and has never run.** First tests should be at a few newtons with the motor clamped.
- **First flashing needs an ST-Link** on the SWD header; USB bootloading may be unreliable on this pinout.
- **Check part rotations in JLCPCB's preview** before paying.
- **Cooling:** above about 150 lbf sustained, put a 12 V fan over the FETs.
- **Safety:** faults release the cord rather than pull harder, but a load that vanishes mid-lift can still drop you.

## What I'd do next

1. Buy the supply, brake resistor and a VESC 75100 clone.
2. Run VESC Tool's motor detection and feed the measured values into `model/sizing.py`.
3. Check whether your hub has the 6-bolt disc mount.
4. Order the board once the mechanics pull.

Sources:
- [Amazon listing](https://www.amazon.com/Rear-Wheel-Motor-Conventional-5-31Inches/dp/B0FF9XWTC8)
- [Voltra I technical specifications](https://www.beyond-power.com/pages/voltra-i-technical-specifications)
- [What is Voltra I](https://help.beyond-power.com/en/articles/14167505-what-is-voltra-i)
- [Speediance FAQ](https://www.speediance.com/pages/faq)
- [Tonal patent US10661112B2](https://patents.google.com/patent/US10661112B2/en)
- [Vitruvian patent US12239875B2](https://patents.google.com/patent/US12239875B2/en)
- [Podium patent US12350542](https://patents.google.com/patent/US12350542)
- [SimpleFOC forum: high-power constant-torque build](https://community.simplefoc.com/t/high-power-constant-torque-system-design/6632)
- [FREDDY hoverboard-motor gym](https://github.com/ihduplooy/Smart_Home_Gym_FREDDY_UI)
- [Joulvo gym](https://github.com/TrentIndeed/joulvo-gym)
- [ODrive forum: supply tripping under regeneration](https://discourse.odriverobotics.com/t/power-supply-in-security-mode-when-forcing-on-the-motor/10229)
- [Grin motor simulator](https://ebikes.ca/webapps/motor_simulator/index.php)
- [Lifting velocity study, PMC6392250](https://pmc.ncbi.nlm.nih.gov/articles/PMC6392250)
- [Lifting velocity study, PMC10675667](https://pmc.ncbi.nlm.nih.gov/articles/PMC10675667/)
- [Mean Well LRS-600N2 spec](https://www.meanwell.com//Upload/PDF/LRS-600N2/LRS-600N2-spec.pdf)
- [Mean Well RSP-1000 spec](https://www.meanwell.com/Upload/PDF/RSP-1000/RSP-1000-SPEC.PDF)
- [LRS-600N2-48 at Bravo Electro](https://bravoelectro.com/lrs-600n2-48.html)
- [RSP-1000-48 at Bravo Electro](https://www.bravoelectro.com/rsp-1000-48.html)
- [LRS-1200-48 at Jameco](https://www.jameco.com/z/LRS-1200-48-MEAN-WELL-Low-Profile-Economical-Enclosed-Switching-Power-Supply-1200W-48V-25A_2794271.html)
- [Samson AmSteel-Blue](https://www.samsonrope.com/amsteel--blue)
- [Samson: winding rope on a winch](https://www.samsonrope.com/resources/arborist/winding-rope-on-a-winch)
- [Samson 12-strand eye splice](https://www.samsonrope.com/docs/default-source/splice-instructions/12strand_c2_eye_splice_web.pdf)
- [Threaded disc-rotor adapter](https://cart.electricscooterparts.com/disc-brake-rotor-adapter-with-1-375-x-24-tpi-wheel-hub-threads-and-44mm-bolt-circle-diameter)
- [VESC firmware](https://github.com/vedderb/bldc)
- [VESC Express](https://github.com/vedderb/vesc_express)
- [TI DRV8353 datasheet](https://www.ti.com/lit/ds/symlink/drv8353.pdf)
- [TI LM5050-1 datasheet](https://www.ti.com/lit/ds/symlink/lm5050-1.pdf)
- [TI LMR38010 datasheet](https://www.ti.com/lit/ds/symlink/lmr38010.pdf)
- [JST PH connector datasheet](https://www.jst-mfg.com/product/pdf/eng/ePH.pdf)
