# Drum and motor mounts

CAD for the mechanical parts of the cable machine: the cord drum, a cradle that holds the hub motor
by its axle, and two bases for the cradle: a wooden floor, or the upright of a squat rack. The parts
are parametric (build123d, with [cad-build](https://github.com/tom-f-oconnell/cad-build) and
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

## What is checked, and what is not

`make mech` fails if any of these does: the drum, spacers, plate and nut fit on the axle; every part
is one valid solid; the printed parts need no supports and fit the bed; holes are far enough from
edges; nothing overlaps anything else in either assembly, stand-ins for the motor and the hardware
included; the DXF files read back at the right size; and every load in `report.md` is inside its
limit.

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
cablemech/standins.py    simple shapes for the bought parts (motor, adapter, screws, cord, floor, upright)
cablemech/assembly.py    everything in place, on the floor and on a rack
cablemech/verify.py      the checks
cablemech/drawings.py    DXF and SVG outlines of the flat steel parts
cablemech/plates.py      print plates (3MF)
cablemech/pictures.py    the pictures
cablemech/bom.py         screws and steel to buy
cablemech/build.py       the command line: python -m cablemech.build [--set section.key=value] [--no-previews]
docs/                    pictures for this page (copies of out/preview_*.png)
out/                     generated, not in git
```

`make mech` installs the CAD tools into `.venv` the first time (no KiCad needed) and takes about
five minutes, four of them for the pictures (`make mech ARGS=--no-previews` skips them).
`.venv/bin/python -m pytest tests/test_mech.py` runs the tests.
