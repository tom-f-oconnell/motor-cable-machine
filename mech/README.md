# Drum, motor mounts and electronics enclosure

CAD for the mechanical parts of the cable machine: the cord drum, a cradle that holds the hub motor
by its axle, two bases for the cradle (a wooden floor, or the upright of a squat rack), and an
[enclosure](#electronics-enclosure) for the controller, the supply, the clamp and the brake
resistor. The parts are parametric (build123d, with
[cad-build](https://github.com/tom-f-oconnell/cad-build) and
[cad-render](https://github.com/tom-f-oconnell/cad-render)): edit `params.toml`, run `make mech`
from the top of the repository, and `mech/out/` gets STEP, STL and DXF files, print plates, pictures
and a report.

![The cradle on a wooden floor](docs/preview_floor.png)

**Status.** Everything here is modelled and checked on the computer only. Nothing has been made, and
the motor's dimensions in `params.toml` come from sellers' listings of similar motors, not from a
motor. Measure yours first (next section). The load figures are hand calculations in
`cablemech/loads.py`.

## Measure your motor first

The drum sits between the motor and the frame plate on the freewheel side, in the space a freewheel
normally takes (32 mm is assumed). Whether 2 m of cord fits depends on that and on how far the axle
sticks out, so these go into `[motor]` in `params.toml` before anything is ordered:

| Measure | Parameter | Assumed | Why it matters |
|---|---|---|---|
| Freewheel side: from the shoulder a freewheel screws up against to the outer face of the locknut | `seat_to_locknut` | 32 | room for the drum inside the frame |
| Axle beyond that locknut face, and beyond the one on the other side | `stickout_drum_side`, `stickout_other_side` | 37.5 each | spacers, plate, washer and nut have to fit on it |
| Across the axle's flats, and its thread | `axle_flats`, `axle_diameter` | 10, M14 | slot width; the flats are not always 10.0 |
| Locknut face to locknut face | `old` | 135 | spacing of the side plates |
| Largest diameter of the shell | `shell_diameter` | 245 | height of the axle above the base |
| Widest thing on the axle outside the freewheel thread | `locknut_diameter` | 26 | it passes through the drum's 32 mm bore |
| Length of the freewheel thread | `thread_length` | 9 | relief in the drum |

Also look at three things the model cannot know:

* **The side cover.** Nothing within 50 mm of the axle may stand more than 1 mm proud of the
  freewheel shoulder (`drum.gap_motor`), or the drum's flange will rub on it.
* **The cable.** If it leaves through the end of the axle on the freewheel side, everything on that
  side has to pass over its plug. The adapter and the drum will. An M14 washer will not pass a large
  plug: saw a slot in each spacer washer, or take the pins out of the plug.
* **The adapter.** Check its thickness (8 assumed) and that it screws onto the motor by hand. The
  listing gives its six holes as "M5x0.6", which is not a standard pitch: expect M5 x 0.8 and try a
  screw before buying longer ones.

Then run `make mech` and read "Does it fit your motor?" at the top of `mech/out/report.md`. With the
assumed motor the stack is: 1 mm gap, 43.4 mm drum, 2.6 mm gap, 6.35 mm plate, 2.5 mm washer, and a
full nut, which ends 0.9 mm short of the axle's end. The same report says how much cord fits other
axles:

| Shoulder to the end of the axle | 55 | 60 | 65 | 70 | 75 |
|---|---|---|---|---|---|
| Longest travel that fits (two dead wraps) | 1.17 m | 1.54 m | 1.90 m | 2.26 m | 2.62 m |

If yours is short, lower `cord.travel` (and the script's `x-max`) until the build passes.

## The drum

![The drum](docs/preview_drum.png)

One part, 100 mm across and 43.4 mm long: an 80 mm barrel with a 3.6 mm-pitch groove for 9.7 turns
of cord (two dead wraps and 2 m), two flanges, and a 32 mm bore that clears the motor's locknut. It
bolts with six M5 x 35 screws to a threaded disc adapter on the motor's freewheel thread. The screw
heads and the cord anchor are sunk into the outer end, which runs 2.6 mm from the frame plate.

![What is on the axle](docs/preview_axle.png)

**Why the freewheel side.** A disc-brake mount is only about 15 mm inside the frame, which leaves
room for under 0.9 m of cord on this axle. The freewheel thread is 32 mm inside. It is also the
side where the cord's pull tightens a right-hand thread, the way a chain tightens a freewheel: the
model places the cord so that it does (it leaves the drum on the side nearest the base).

**Material.** The wraps squeeze the barrel; nothing else loads it much.

| Material | Good for | Notes |
|---|---|---|
| Aluminium 6061-T6, machined | 250 lbf with 5 times in hand | 18 MPa of hoop stress at 250 lbf against 96 MPa fatigue strength. The one to keep |
| Nylon PA12, MJF or SLS | about 160 lbf | 48 MPa tensile strength; a quarter of it allowed, for creep. Tighten its screws to 1.5 N m only |
| PETG, printed solid at home | about 120 lbf, less when warm | For trying the fit and the first low-force tests. It creeps, and softens near 70 °C beside a warm motor. Not PLA |

Steel is not needed. The groove wants a smooth finish, because the cord slides sideways in it.

**Where to have it made.** Upload `out/drum.step` to an online machine shop for a price:
[JLCCNC](https://jlccnc.com/) (JLCPCB's machining service: turning and mill-turning in aluminium),
[Xometry](https://www.xometry.com/capabilities/cnc-turning-service) or
[Protolabs Network](https://www.hubs.com/cnc-machining/) (US), or take the file to a local shop with
a CNC lathe. Ask for
6061-T6, an M6 thread 12 mm deep in the hole in the anchor pocket (the model has only its 5 mm tap
drill), edges broken, and Ra 1.6 in the groove. `report.md` has a paragraph per feature to paste into
the order notes. For the nylon version upload `out/drum.stl` to [JLC3DP](https://jlc3dp.com/) or
another MJF service and tap the M6 thread yourself. No quotes have been taken for either.

The adapter is electricscooterparts.com's
[BRK-146](https://cart.electricscooterparts.com/disc-brake-rotor-adapter-with-1-375-x-24-tpi-wheel-hub-threads-and-44mm-bolt-circle-diameter)
($9.95 on 25 Dec 2026, stock unclear on its page) or any "freewheel thread to 6-bolt 44 mm" disc
adapter; the 8 mm thickness and 57 mm width in `params.toml` are read off that part's drawing.

**Cord.** Splice a small eye in the end, put an M6 x 12 button-head screw through it into the pocket
in the drum's outer end, and lay the cord into the groove from there. The pocket breaks into the
last turn of the groove, so the cord runs straight out of it. With two wraps left on the drum the eye
holds under half the cord force, and the cord is nine times stronger than the full force, so a
locked Brummel with a short tapered bury (about 50 mm) is enough at this end. A long bury would
crowd the first turn against the flange.

## The cradle

![The steel parts](docs/preview_steel.png)

Two side plates and two feet; both plates are the same part, and so are both feet.

* **Side plate:** 1/4" x 3" flat bar, 160 mm long, with a 10.2 mm slot down from the top that fits
  the axle's flats. The slots carry the motor's torque reaction (46 N m at 250 lbf), the way a steel
  dropout does, and the axle nuts clamp the plates to the axle.
* **Foot:** 2" x 2" x 1/4" angle, 250 mm long, bolted to the plate with two M8 (or 5/16") bolts. Its
  flat leg has four holes for the floor or the rack rails.
* **Keeper:** an M6 screw in a tapped hole beside each slot. Its washer stands 0.5 mm from the
  washer under the axle nut, so the axle cannot leave the slot if a nut works loose.

The slots open away from the base. The cord has to leave the drum **along the base**, on the side of
the drum nearest to it, so that neither the cord nor gravity pulls the axle along the slots, on the
floor or on an upright.

It also has to leave in the direction that **tightens the adapter**: seen from the drum's outer end,
pulling the cord must turn the drum clockwise. On the floor that puts the drum on the left of the
motor as you look the way the cord runs off. On a rack with the cord going up, the drum is on the
left as you face the unit; for a cord going down, turn the whole unit over. The pictures show it the
right way round, and the cradle itself is the same from both ends.

### Why not bike parts

Bike parts are used where a bike standard already defines the fit: the threaded disc adapter, the
motor's own axle nuts, and plain M14 washers as the spacer. A bike frame is not. A steel rear
triangle looks like a ready-made cradle, but the drum needs the freewheel-side support 15 mm further
out than a 135 mm dropout, and at 100 mm across it runs into the stays where they meet the dropout.
Spreading and re-aligning a frame is more work than cutting two pieces of flat bar. Bolt-on e-bike
torque arms would add a slot to a plain plate, but the plate still has to be made, and a slot in it
does the same job.

### Bolts, epoxy or welding

Bolts, with epoxy if you like, and no welding. Glue alone in the plate-to-foot joint would see about
1.9 MPa of shear at 250 lbf. Structural epoxy holds about 20 MPa once but only about 3 MPa for a
million pulls, and steel-filled putty epoxy about a third of that; a glued lap also peels if the
plate is knocked sideways. Two M8 bolts carry the load 8 times over in shear and twice over by
friction alone. Epoxy between the faces of the bolted joint is worth adding, because it stops the
joint creeping. If you have a welder, a fillet down both sides of the plate replaces the bolts.

### Making the steel parts by hand

Hacksaw, drill (a drill press helps), files, an M6 tap, and the printed jigs.

![The jigs](docs/preview_jigs.png)

Steel to buy, mild (A36), with the rack clamp included: 1.1 m of 1/4" x 3" flat bar (a 4 ft
length; 0.33 m without the rack clamp) and 0.51 m of 2" x 2" x 1/4" angle (a 2 ft length).

1. Print `out/print/jigs.3mf` (PETG or PLA, 0.2 mm layers, no supports). Each jig is a 5 mm sheet
   with a lip that hooks over one edge of the bar. Its 3.4 mm holes guide a 3 mm (1/8") drill or a
   centre punch: mark through them, take the jig off, then drill to size.
2. **Side plates.** Square one end of the flat bar. Lay `jig_plate` on it with the lip against one
   edge and the two stops against that end. Spot the four holes, scribe the two sides of the slot
   through the window, and scribe the cut-off line along the jig's far end.
3. Drill the slot's end hole 10 mm, the two bolt holes 9 mm (11/32"), and the keeper hole 5 mm; tap
   the keeper hole M6.
4. Saw down both sides of the slot, just inside the lines, into the 10 mm hole. File the sides until
   the long tongue of `gauge_slot` slides the whole way down and the short tongue does not go in.
   The axle itself is the last word: it should drop in without rocking.
5. Saw the plate off at the line, cut off the two top corners, ease the mouth of the slot, and
   deburr. Make the second plate the same way from the same edge of the bar.
6. **Feet.** Saw two 250 mm lengths of angle. Lay `jig_foot` on the outside of one leg with its lip
   over the heel and one end flush with the end of the foot. Spot its two holes and scribe a line
   along its other end; do the same from the other end of the foot. Drill the four holes 11 mm
   (7/16"). The two lines, 86.9 mm from the ends, are where the edges of the side plate go.
7. Stand a foot and a plate on a flat surface, the plate against the outside of the foot's other
   (upright) leg with its edges on the two lines. Clamp, drill through the plate's two holes into
   the leg, and bolt up.
8. Take the joints apart, clean both faces to bare steel, put epoxy between them if you are using
   it, and tighten the M8 bolts to 24 N m. Paint the rest.

`report.md` lists every hole with its distance from an end and an edge, for marking out without the
jigs.

### Or have the plates cut

`out/steel/*.dxf` are the outlines of the side plates, rails and back bars at full size in
millimetres, for a laser or waterjet service. [SendCutSend](https://sendcutsend.com/materials/mild-steel/)
cuts 0.250" A36/A1018 steel from an uploaded DXF and offers tapping; otherwise tap the keeper holes
yourself. A cut slot comes to size, so steps 2 to 5 fall away. The feet stay hand-made from angle.

## Putting it together

1. Screw the adapter onto the motor's freewheel thread by hand, with a little grease on the thread
   so that it will come off again.
2. Put the drum on the adapter, recess over it, and fit the six M5 x 35 screws with thread-locker:
   5 N m in aluminium.
3. Slide the six spacer washers onto the axle, into the drum's bore.
4. Drop the axle into both slots, flats upright. A washer and a nut on each end, 50 N m, then the two
   keeper screws (M6 x 8 with one washer, so that they do not stick out on the inside, where the
   drum runs).
5. Turn the drum by hand: it must run clear of the plate (2.6 mm) and of the motor's cover.

## On a wooden floor

![Views of the floor mount](docs/preview_floor_views.png)

I know of no ready-made bracket that holds a hub motor by its axle at this spacing, so the cradle is
the mount, and the off-the-shelf parts are the lag screws.

* Stand the assembled cradle where it will live and screw each foot down with four 3/8" x 2-1/2" lag
  screws and washers, pilot-drilled, with at least 38 mm (1.5") of thread in solid wood. Into
  plywood thinner than that, bolt right through with large washers underneath.
* At 250 lbf the floor takes 1112 N along the cord's direction, and the screw at the back end of the
  drum-side foot is pulled up with about 590 N. The code value for a 5/16" lag with 1.5" of thread
  in spruce is 1370 N.
* Fix it to the platform you stand on, so the pull is closed through your own weight.
* The guide pulley goes at least 0.6 m away, in line with the middle of the groove (58 mm from the
  middle of the motor, towards the drum) and no higher than where the cord leaves the drum (93 mm
  above the floor), so that the cord pulls the axle down into the slots, not out of them. It turns the cord through up to 90
  degrees and so sees up to 1.4 times the cord force: it needs fixing down as well as the motor
  does. It is not designed here.

## On a squat rack

![The rack clamp](docs/preview_rack.png)

Two rails of the same flat bar lie across the face of the upright under the feet. Behind the upright
each has a back bar, and two M10 (or 3/8") bolts beside the tube pull the pair together. Nothing
goes through the rack's holes, so their size and spacing do not matter. Set `[rack]` in
`params.toml` to your upright: 76.2 x 76.2 for 3" x 3" (the default), 50.8 x 76.2 for 2" x 3",
50.8 x 50.8 for 2" x 2".

1. Rails: cut two 255 mm lengths. Scribe a line across each 120 mm from one end (the end away from
   the drum): that is the middle of the upright. Lay `jig_bar` on with its V mark on the line, spot
   the two clamp-bolt holes (89.2 mm apart for a 3" upright), drill 11 mm.
2. Back bars: two 122 mm lengths; the same jig with its ends flush, the same two holes.
3. Stand the assembled cradle, motor in, on the two rails, the rails under the outer holes of the
   feet (210 mm apart) with their marked ends on the side away from the drum and their lines
   level with the middle of the motor. Mark through the feet, drill 11 mm, and bolt the feet to the
   rails with M10 x 30 bolts.
4. Print `out/print/rack_pads.3mf` (PETG or TPU), or cut four pads from an old inner tube. One goes
   under each rail and each back bar.
5. Hold the unit against the upright, fit the back bars, and tighten the four M10 x 110 bolts
   evenly to 20 N m. Put a rack pin or a bolt through the next hole of the upright beyond the clamp
   on the side the cord pulls towards, as a stop.

The cord runs along the upright, 102 mm in front of its face, to a pulley on the same upright. Mount
that pulley no further from the face than the cord is, so that the cord leans towards the upright
and not away from it. At 250 lbf the clamp has to hold 1112 N along the upright; four bolts at
20 N m grip with about ten times that, before the stop.

![Views of the rack mount](docs/preview_rack_views.png)

## Electronics enclosure

![The electronics on their plate, cover off](docs/preview_enclosure.png)

An aluminium plate, 242 x 430 mm and 3/16" (4.76 mm) thick, with everything bolted to it, under a
printed cover 238 x 370 mm and 49 mm high. It holds the ready-made controller, the mains supply, the
clamp board (the perfboard, or later a circuit board with the same 50 x 70 mm outline), the brake
resistor with its thermostat, the bridge that serves as the clamp's input diode, and the four lever
connectors. The plate is the chassis, the heat sink and the earth. Every cable enters through the
bottom wall.

### Not on the floor

Only the motor, the drum and the guide pulley belong at floor level. The supply does not, and nor
does the brake resistor:

* The LRS-600N2 is a component for building into equipment: a perforated case, a fan that starts
  when it is warm, mains on open screw terminals, and a humidity rating that excludes condensation.
  Mean Well's installation notes ask for its fan and vents to be kept free. Dust, chalk and a
  knocked-over bottle all end up on a floor.
* In a cavity under a platform there is no air to carry away what the supply and the brake
  resistor give off.

So the supply goes in the same box as the rest, and the box hangs upright, cables down, on a rack
upright or on a wall beside the machine, with its lower edge 30 cm or more above the floor. The
motor's cable is then the only wiring at floor level: three phase wires and the Hall cable. If it
does not reach, lengthen the phase wires with 10 AWG and the Hall wires with a ready-made extension
or a screened cable, and keep the run to a couple of metres.

### What is where

From the left as you face it: a lane 80 mm wide with the controller at the bottom (motor leads
down, power leads up), the joint block for the lever connectors above it and the clamp board at the
top; a 14 mm channel for wires; the supply, lying on its base with the fan to the front and the
terminals at the bottom, and above it the brake resistor in a compartment of its own, with slots to
the front and the side. In that position the supply's line, neutral and earth terminals are on the
right and its DC terminals towards the middle, so mains stays in the bottom right corner. The one
exception is the thermostat's pair of wires, which run up the channel in their own sheath.

| | Case | In the box as drawn |
|---|---|---|
| Flipsky 75100 Pro V2.0 | 103 x 58 x 27.7 | fits (the default) |
| Flipsky 75100 with aluminium PCB, V2.0 | 103 x 58 x 24 | fits; the same holes |
| Makerbase MKSESC 75100 V2 | no size published that I could find | measure it: up to 109 x 58 x 33 fits once `[controller]` is set |
| 75200 class (Flipsky 75200 Pro V2.0, Makerbase MKSESC 75200 V2) | 130 x 67.7 x 28 to 39 | needs `[controller]` set, `enclosure.lane = 90` and, for the taller Flipsky, `enclosure.height = 55`; the cover is then 248 mm wide, for a bed of 260 |

None of these controllers has mounting holes, so the controller lies on a thermal pad under an
aluminium bar on two M4 studs. `controller.bar_from_end` (35 mm) says where the bar crosses the
case, measured from the end the power leads leave: put it where the top of yours is flat or
finned, clear of the sockets. I placed it from the seller's photographs.

### The plate

![The plate and what each hole is for](docs/preview_enclosure_plate.png)

36 holes, 24 of them threaded, so this is the one part worth having cut.
`out/aluminium/enclosure_plate.dxf` and `controller_bar.dxf` are the outlines at full size in
millimetres. [SendCutSend](https://sendcutsend.com/materials/6061-aluminum) lists 6061 in 0.187"
and taps aluminium of that thickness; it resizes a hole to suit the tap you pick for it, and the
smallest tap it offers depends on the thickness, so check M3 on its page. Threaded holes are drawn
as their tap drills (2.5 mm for M3, 3.3 for M4, 4.2 for M5) for tapping them yourself. If a
service cannot cut the two 2.5 mm holes, leave them out and drill them.

By hand: a piece of 3/16" 6061 sawn to 242 x 430 mm, and the table of holes in `out/report.md`,
which gives every position from the lower left corner. `enclosure_plate.svg` is the same at full
size if you would sooner glue a paper pattern on, tiled over several sheets. The bar is any offcut:
84 x 20 mm, two 4.5 mm holes 70 mm apart.

Leave the plate bare where parts bolt on: that is where heat and the earth connection pass.

### The cover and the small printed parts

![The cover closed, on a rack and on a wall, and its two halves](docs/preview_enclosure_cover.png)

`out/print/cover_lower.3mf` and `cover_upper.3mf` are the two halves on the bed, front down. They
need no support: the slots in the side walls end in a point, and the openings for the cables are
open towards the plate, so the cover lifts off without disturbing a cable. Each half is
238 x 185 mm, which just fits the 250 x 210 mm bed of `[printer]`; together about 500 g of filament.
`enclosure_parts.3mf` has the board tray, the joint block with its cap, and four wall spacers.

Material: not PLA. PETG at least, and for a box with mains in it a self-extinguishing grade is
worth its price (Prusament PETG V0 is one, sold for electronics housings). The upper half sits
over the brake resistor, where the plate can reach the thermostat's 80 C before it trips, and PETG
softens at about that temperature. ASA, ABS or a polycarbonate blend is better there if your
printer can manage it.

### Fitting the electronics

Hardware is listed in `out/report.md` under "Things to buy for the enclosure". The circuit, the
wire sizes and the order of first power-up are in the [main README](../README.md#wiring).

1. Tap the holes and take the burrs off both faces.
2. **Supply.** Set its input voltage switch first: 115 V in the US. It is on the case, and out
   of reach once the cover is on. Bolt the supply on from behind with four M4 x 8 screws and
   washers. No longer: its base allows 3 mm of screw, and these go 2.4 mm in.
3. **Controller.** Screw the two 45 mm studs in until they are flush with the back of the plate,
   with thread-locker. Thermal pad, controller (power leads up), bar, washers, nyloc nuts. Snug is
   enough: the bar only presses the case onto the pad.
4. **Brake resistor** on thermal compound with four M4 x 8, and the thermostat on compound just
   below it with two M3 x 6. The thermostat has to feel the resistor through the plate, so it sits
   3 mm from the resistor's flange.
5. **Bridge** on compound at the bottom of the channel, one M5 x 16.
6. **Board tray** with two M4 x 6, then the board: it drops in between the four corners, and two
   M3 screws with large washers hold it. The tray's own screws are under the board.
7. **Joint block.** Two connectors with their ports down, two with their ports up, the cap, one
   M4 x 20. The lower pair take the wires that come from below, the upper pair those from above,
   and a short link over the cap joins each lower one to the one above it: left for the bus, right
   for ground.
8. Cable clamps, earth screw.

Wiring, as far as the box shapes it:

* **Mains.** The cord through its clamp. Green to the earth screw with a ring terminal, and a link
  from there to the supply's earth terminal. White to N. Black to the two-way connector, on through
  one core of the two-core flex to the thermostat, back through the other core, to L. The flex
  keeps its sheath all the way up the channel and into the resistor's compartment; use insulated
  right-angle receptacles on the thermostat's tabs.
* **DC.** Supply +V to both AC tabs of the bridge. The bridge's "+" tab up the channel to the lower
  left connector; supply -V up the channel to the lower right one; the controller's red and black
  into the same two. Board VBUS and resistor R+ into the upper left connector, board GND and Q2's
  source wire into the upper right, Q2's drain wire to the resistor's other tag. Silicone-insulated
  wire for the two that go to the resistor.
* **Motor.** Join the phase wires to the controller's leads in the space below it and plug the
  Hall cable into the controller. One clamp takes the motor cable, the other a thinner cable
  (Hall wires if they are separate, or USB).
* The controller's own power button stays inside, switched on. The emergency stop in the mains
  cord is the switch.

Then the lower half of the cover and the upper, four M4 x 55 each. (M4 x 60 also do: they come
5 mm through the plate near its edges, which is clear of the upright on a rack and inside the gap
the spacers leave on a wall.) For the USB socket or the Hall plug only the lower half has to come
off.

### On a rack

![The motor low on an upright and the enclosure above it](docs/preview_machine.png)

The same clamp as the motor's: a back bar behind the upright at each ear of the plate and two M10
bolts beside the tube (two more `rack_back_bar` from another 250 mm of the flat bar, two more pads,
four more M10 x 110, and `jig_bar` marks the holes). The plate goes straight onto the steel, with
no pad under it, because the upright carries heat away; pads go under the back bars only. The
upright ends up behind the controller, and the box hangs off to the right of it as you face the
cover.

* Put it on a face of the upright that the cord does not pass, the one opposite the motor for
  instance, with 150 mm of bare upright between it and the motor's clamp so that the cables can
  curve away.
* Tighten the four bolts evenly to 8 N m and no more. They hold a box of about 4 kg, and the ears
  are aluminium: at 8 N m the bending stress in an ear is about 115 MPa.
* `[rack]` in `params.toml` is shared with the motor's clamp. For a 2" upright the clamp holes move
  closer together and the holes for wall screws move outside them.

### On a wall

Four No. 10 x 2" wood screws through the 5.5 mm holes in the ears and through the printed 12 mm
spacers, into a stud or a solid board: upright, cables down. The spacers let air reach the back
of the plate, which is most of its cooling there. Mounting holes and screws are outside the cover,
so the box goes up and comes down fully assembled.

### Heat

These are hand estimates in `cablemech/enclosure.py` (still air, a bare plate), not measurements,
and the powers are guesses at how the machine is used.

| | On a wall | On a rack |
|---|---|---|
| Heat the plate sheds per kelvin above the room | 0.5 W | 1.2 W |
| Ordinary session: 15 W into the plate on average for 45 min | about 20 K warmer | about 12 K |
| Every set fast and near 250 lbf: 45 W on average | about 60 K: the thermostat trips | about 35 K |

The plate weighs 1.3 kg; one hard set (8 kJ) warms all of it by 7 K. If the thermostat trips, mains
goes off and the cord goes slack, as with the emergency stop: wait, and for that kind of training
put the box on steel or blow a fan at the plate.

Two things to know. Mean Well asks for 10 to 15 cm between the supply and an adjacent source of
heat; here the brake resistor is 26 mm above the supply's end, behind a partition and with its own
slots, on the grounds that it averages a few watts and the supply runs far below its rating most
of the time. And the supply's derating curve is drawn for the supply lying flat, while here its
base is vertical. If either bothers you, `enclosure.thermostat_strip` moves the resistor up, at
the price of a longer plate and cover.

## What is checked, and what is not

`make mech` fails if any of these does: the drum, spacers, plate and nut fit on the axle; every part
is one valid solid; the printed parts need no supports and fit the bed; holes are far enough from
edges; nothing overlaps anything else in any assembly, stand-ins for the motor, the electronics and
the hardware included; the DXF files read back at the right size; and every load in `report.md` is
inside its limit. For the enclosure it also checks that the controller as set fits its bay and the
cover's height, that the screws into the supply go no deeper than its data sheet allows, that the
brake resistor has its 10 mm of air to any plastic, that no screw comes through the plate where it
lies on the upright, that the cables pass between the mounting screws, and that the ordinary
session in the table above stays under 25 K.

Not checked, and yours to judge:

* The motor's real dimensions, its cable exit and its side cover (see the top).
* The axle's steel. The figures assume plain medium-carbon steel (355 MPa yield); the bending
  stress in it comes to about 100 MPa at 250 lbf, with a 17 mm bearing seat assumed.
* The slot edges. With no help from the nuts the axle's flats press on them with about 300 MPa at
  the edge, near what mild steel takes (375 MPa); the nuts at 50 N m carry the torque 2.4 times over
  by friction. Keep them tight, and re-check them after the first sessions.
* The wood under the feet, the rack's paint under the pads, and whether your rack stays put when
  250 lbf pulls on one upright.
* Fatigue of anything. The numbers are static, with allowances.
* The enclosure's bought parts. Their sizes are from data sheets and listings, but where the
  controller's sockets and fins are, the shape of the thermostat's bracket, which holes of a given
  perfboard are plated, and which way the supply's fan blows are not in any of them. Lay the real
  parts on the plate's drawing before you order it.
* The enclosure's temperatures (the table above is arithmetic), and its fitness as a box for mains
  wiring. It keeps fingers and dust off, earths the metal and relieves the cables, but it is
  home-made and has been tested against no standard.

## Files

```
params.toml              the parameters, with comments
cablemech/params.py      their defaults and limits
cablemech/layout.py      every derived dimension: the axle budget, hole positions, the frame of reference
cablemech/loads.py       forces, stresses and margins
cablemech/drum.py        the drum
cablemech/cradle.py      side plate and foot
cablemech/rack.py        rails, back bars and pads of the rack clamp
cablemech/jigs.py        printed marking jigs and the slot gauge
cablemech/enclosure.py   the electronics enclosure: where everything is, plate, cover, tray, joint block, heat estimate
cablemech/electronics.py simple shapes for what goes in it (supply, controller, resistor, board, cables, wires)
cablemech/standins.py    simple shapes for the other bought parts (motor, adapter, screws, cord, floor, upright)
cablemech/assembly.py    everything in place: on the floor, on a rack, the enclosure, and both on one upright
cablemech/verify.py      the checks
cablemech/drawings.py    DXF and SVG outlines of the flat steel and aluminium parts
cablemech/plates.py      print plates (3MF)
cablemech/pictures.py    the pictures
cablemech/bom.py         screws, steel and aluminium to buy
cablemech/build.py       the command line: python -m cablemech.build [--set section.key=value] [--no-previews]
docs/                    pictures for this page (copies of out/preview_*.png)
out/                     generated, not in git
```

`make mech` installs the CAD tools into `.venv` the first time (no KiCad needed) and takes about
six minutes, five of them for the pictures (`make mech ARGS=--no-previews` skips them).
`.venv/bin/python -m pytest tests/test_mech.py tests/test_enclosure.py` runs the tests.
