"""The preview pictures: each function draws one file into the output folder.

    from cablemech import pictures
    pictures.draw(p, Path("out"))                              # all of them
    pictures.draw(p, Path("out"), only=["preview_rack.png"])   # one, while working on it
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from build123d import Pos

from . import assembly as A
from . import cradle, render
from . import drum as D
from . import enclosure as E
from . import encoder as N
from . import layout as LY
from .params import Params

INK = (40, 40, 40)


def _sheet(out: Path, file: str, images, labels, columns: int = 2) -> Path:
    return render.save(render.contact_sheet(images, labels, columns), out / file)


def drum(p: Params, out: Path) -> Path:
    d = [render.mesh_of(D.drum(p), render.PALETTE["drum"], 0.04, 0.25)]
    size = (760, 640)
    return _sheet(out, "preview_drum.png", [
        render.render(d, view_dir=(-1.0, -0.6, -0.9), size=size),
        render.render(d, view_dir=(1.0, 0.6, 0.9), size=size),
        render.render(d, view_dir=(0.0, 1.0, 0.0), size=size, clip=((0, 0, 0), (0, -1, 0)), dimensions=True),
        render.render(d, view_dir=(0.0, 0.0, -1.0), up=(0, 1, 0), size=size, dimensions=True),
    ], ["outer end: six counterbores for M5 screws, and the pocket for the cord's eye", "motor end: recess for the adapter",
        "cut through the middle (motor end at the bottom)", "outer end, square on"])


def floor(p: Params, out: Path) -> Path:
    L, k = LY.layout(p), p.cradle
    h = L.axle_height
    fm = render.meshes(A.floor_group(p))
    shot = render.Shot([fm], view_dir=(-1.0, -1.25, -0.6), size=(1500, 1000), top=70, side=330)
    return render.save(shot.draw(fm, "On a wooden floor", "", [
        ("hub motor", (-90, 0, h + 95)),
        ("drum on the freewheel side,\nbolted to a threaded disc adapter", (0, L.y_drum1, h + 30)),
        ("keeper screw", (L.keeper_x, L.y_plate_drum + k.plate_thickness + 4, L.keeper_z)),
        ("side plate: 1/4 x 3 in flat bar,\nslot for the axle flats", (20, L.y_plate_drum + k.plate_thickness, h - 45)),
        ("foot: 2 x 2 x 1/4 in angle,\ntwo M8 bolts to the plate", (-70, L.y_heel_drum + 3, 45)),
        ("four lag screws per foot", (k.base_bolt_x_outer, L.y_base_drum, 12)),
        ("cord leaves along the floor,\ntowards the guide pulley", (180, L.y_cord_last, h - L.pitch_radius)),
        ("the other plate and foot\nare the same parts", (k.foot_length / 2 - 12, L.y_base_other, k.foot_thickness)),
    ]), out / "preview_floor.png")


def floor_views(p: Params, out: Path) -> Path:
    group = A.floor_group(p)
    fm = render.meshes(group)
    size = (900, 720)
    return _sheet(out, "preview_floor_views.png", [
        render.render(fm, view_dir=(-1.0, 0.0, 0.0), size=size, dimensions=True),
        render.render(render.meshes(group, skip=("motor",)), view_dir=(0.0, -1.0, 0.0), size=size),
        render.render(fm, view_dir=(0.6, 1.4, -0.5), size=size),
        render.render(fm, view_dir=(0.0, 0.0, -1.0), up=(1, 0, 0), size=size, dimensions=True),
    ], ["seen from the side the cord leaves on", "drum side, motor hidden: the cord leaves the bottom of the drum", "from behind", "from above"])


def axle(p: Params, out: Path) -> Path:
    """Cut through the axle: what goes on it, in order."""
    L, k = LY.layout(p), p.cradle
    h = L.axle_height
    cut = [q for q in A.floor_group(p) if q.name not in ("floor", "cord_run") and not q.name.startswith("floor_screw")]
    cm = render.meshes(cut, 0.06, 0.3)
    shot = render.Shot([cm], view_dir=(-1.0, 0.0, 0.0), size=(1500, 900), top=70, side=300)
    canvas = Image.new("RGB", shot.size, "white")
    canvas.paste(shot.render(cm, clip=((0, 0, 0), (1, 0, 0))), (0, shot.top))
    marks = [
        ("drum, six M5 screws\ninto the adapter", (0, (L.y_drum0 + L.y_drum1) / 2, h + 44)),
        ("threaded adapter", (0, L.y_seat + 4, h + 25)),
        ("freewheel thread of the motor", (0, L.y_seat + 5, h + 16)),
        (f"{L.spacer_washers} washers as a spacer,\ninside the drum's bore", (0, L.y_lock + L.spacer / 2, h + 11)),
        ("washer and axle nut", (0, L.y_plate_drum + k.plate_thickness + 8, h - 9)),
        ("locknut of the motor", (0, L.y_lock - 4, h - 11.5)),
        ("side plate", (0, L.y_plate_drum + 3, h - 40)),
        ("cord, wound", (0, L.y_cord_mid, h - L.pitch_radius)),
        ("axle with two flats", (0, L.y_end_other + 6, h)),
        ("disc-brake side:\nplate straight on the locknut", (0, L.y_plate_other - 3, h - 30)),
    ]
    ImageDraw.Draw(canvas).text((18, 12), "Cut through the axle, seen from the side the cord leaves on", fill=(20, 20, 20), font=ImageFont.load_default(size=27))
    render.draw_callouts(canvas, [(t, shot.px(pt), INK) for t, pt in marks], top=shot.top)
    return render.save(canvas, out / "preview_axle.png")


def _upright(x: float, y: float, z: float) -> tuple[float, float, float]:
    """A point of the cradle's frame, once the rack group has been stood up."""
    return (-z, y, x)


def rack(p: Params, out: Path) -> Path:
    L, k, r = LY.layout(p), p.cradle, p.rack
    h, t, w = L.axle_height, k.plate_thickness, k.plate_width
    rm = render.meshes(A.upright_pose(A.rack_group(p)))
    x = k.base_bolt_x_outer
    shot = render.Shot([rm], view_dir=(1.0, -1.25, -0.45), size=(1500, 1100), top=70, side=330)
    return render.save(shot.draw(rm, "Clamped to a rack upright", "", [
        ("cord runs up beside the upright", _upright(215, L.y_cord_last, h - L.pitch_radius)),
        ("a rack pin in the next hole\nstops the clamp creeping up", _upright(x + w / 2 + 28, r.offset + r.tube_width / 2, L.z_tube - r.tube_depth / 2)),
        ("printed pad (or inner tube)\nunder each bar", _upright(x + w / 2 + 1.6, r.offset + 25, -4)),
        ("back bar, and two bolts beside the\ntube that pull it towards the rail", _upright(x, L.clamp_y1, L.z_tube - r.tube_depth * 0.6)),
        ("the same feet, bolted to the rails", _upright(-x, L.y_base_drum, k.foot_thickness + 6)),
        ("rail: flat bar across the upright,\nunder both feet", _upright(x + w / 2, L.rail_y0 + 22, -t / 2)),
        ("slots open away from the upright;\na keeper screw closes each", _upright(L.keeper_x, L.y_plate_drum + t + 4, L.keeper_z)),
    ]), out / "preview_rack.png")


def rack_views(p: Params, out: Path) -> Path:
    rm = render.meshes(A.upright_pose(A.rack_group(p)))
    size = (800, 800)
    return _sheet(out, "preview_rack_views.png", [
        render.render(rm, view_dir=(1.2, 1.0, -0.4), size=size),
        render.render(rm, view_dir=(0.0, 1.0, 0.0), size=size),
        render.render(rm, view_dir=(0.0, 0.0, -1.0), up=(-1, 0, 0), size=size, dimensions=True),
    ], ["from the other side", "from the side", "from above"], columns=3)


def steel(p: Params, out: Path) -> Path:
    """The steel parts, each square on with its overall size."""
    plate = [render.mesh_of(cradle.side_plate(p), render.PALETTE["plate"])]
    foot = [render.mesh_of(cradle.foot(p, 1), render.PALETTE["foot"])]
    rail = [render.mesh_of(A.part(p, "rack_rail"), render.PALETTE["plate"])]
    bar = [render.mesh_of(A.part(p, "rack_back_bar"), render.PALETTE["plate"])]
    size = (700, 560)
    return _sheet(out, "preview_steel.png", [
        render.render(plate, view_dir=(0.0, 1.0, 0.0), size=size, dimensions=True),
        render.render(foot, view_dir=(0.45, -0.5, -0.75), size=size, dimensions=True),
        render.render(rail, view_dir=(0.0, 0.0, -1.0), up=(1, 0, 0), size=size, dimensions=True),
        render.render(bar, view_dir=(0.0, 0.0, -1.0), up=(1, 0, 0), size=size, dimensions=True),
    ], ["side_plate (2)", "foot (2)", "rack_rail (2)", "rack_back_bar (2)"])


def jigs(p: Params, out: Path) -> Path:
    jm = render.meshes(A.jig_group(p), 0.05, 0.3)
    return _sheet(out, "preview_jigs.png", [
        render.render(jm, view_dir=(0.7, 1.0, -0.9), size=(1100, 700)),
        render.render(jm, view_dir=(0.0, 0.0, -1.0), up=(0, 1, 0), size=(1100, 700)),
    ], ["each jig lifted off the piece it marks: side plate, foot, back bar (or rail), and the slot gauge", "from above"], columns=1)


# ----------------------------------------------------------------------
# electronics enclosure
ENCLOSURE_VIEW = (0.55, 0.5, -1.0)      # from the front, a little from the left and from above
FACING = {"up": (0, 1, 0)}              # the enclosure's frame has y up


def enclosure(p: Params, out: Path) -> Path:
    """The enclosure with its cover off, clamped to an upright."""
    P, s, c, r = E.plan(p), p.supply, p.controller, p.resistor
    _, _, y0, y1 = E.plate_box(p)
    lo, _ = E.ear_y(p)
    em = render.meshes(A.enclosure_rack_group(p, cover=False))
    shot = render.Shot([em], view_dir=ENCLOSURE_VIEW, size=(1500, 1250), top=70, side=345, **FACING)
    return render.save(shot.draw(em, "Electronics on their plate, cover off", "", [
        ("clamp board in its tray", (P.lane_mid - 10, P.tray_mid, P.board_z + 20)),
        ("joint block: four lever\nconnectors under a cap", (P.lane_mid - 10, P.block_mid, 15)),
        ("controller on a thermal pad,\nunder a bar on two studs", (P.lane_mid - P.stud_dx, P.bar_y, c.height + 5)),
        ("motor leads go down,\npower leads up", (P.lane_mid - 14, P.ctrl_y0 - 8, c.height / 2)),
        ("motor cable, and a thinner\none for the Hall sensors", (P.motor_x, y0 - 25, 6)),
        ("plate: 3/16 in aluminium,\nheat sink and earth", (P.inner_w - 25, y1 - 8, 0)),
        ("brake resistor, with its thermostat\nbelow it on the plate", (P.res_x + 15, P.res_y, r.height)),
        ("mains supply: fan to the front,\nterminals at the bottom", (P.psu_mid + 25, P.psu_y0 + 140, s.height)),
        ("wires run up this channel", ((P.lane_x1 + P.psu_x0) / 2, P.psu_y0 + 70, 12)),
        ("bridge used as the\nclamp's input diode", (P.bridge_x, P.bridge_y, E.BRIDGE[1])),
        ("earth screw", (P.earth_x, P.earth_y, 5)),
        ("mains cord, by way of\nthe emergency stop", (P.mains_x, y0 - 25, 5)),
        ("two bolts beside the upright\nand a back bar, at each end", (P.tube_x + P.clamp_dx, lo, 6)),
    ]), out / "preview_enclosure.png")


def enclosure_cover(p: Params, out: Path) -> Path:
    """Closed, on a rack and on a wall, and the two halves of the cover as they print."""
    e = p.enclosure
    closed = render.meshes(A.enclosure_rack_group(p, wires=False))
    walled = render.meshes(A.enclosure_wall_group(p, wires=False))
    lower, upper = A.part(p, "cover_lower"), A.part(p, "cover_upper")
    gap = lower.bounding_box().size.X + 25.0
    halves = [render.mesh_of(lower, render.PALETTE["print"], 0.1, 0.35), render.mesh_of(Pos(gap, 0, 0) * upper, render.PALETTE["print"], 0.1, 0.35)]
    x0, x1, y0, y1 = E.plate_box(p)
    plate = render.Extent((x0, y0, -e.plate_thickness), (x1, y1, 0.0), axes="xy", label="plate")
    deep = render.Extent((x0, y0, -e.plate_thickness), (x1, y1, e.height + e.front), axes="z", label="plate and cover")
    size = (820, 900)
    return _sheet(out, "preview_enclosure_cover.png", [
        render.render(closed, view_dir=ENCLOSURE_VIEW, size=size, **FACING),
        render.render(closed, view_dir=(0.0, 0.0, -1.0), size=size, dimensions=[plate], **FACING),
        render.render(walled, view_dir=(-1.0, 0.0, -0.001), size=size, dimensions=[deep], **FACING),
        render.render(halves, view_dir=(0.5, 0.8, -1.0), size=size),
    ], ["cover on, clamped to a rack upright", "square on: slots over the controller, the supply and the brake resistor, a grille over the fan",
        "on a wall, from the side: four wood screws through spacers", "the two halves as they print, front down, no support"])


def enclosure_plate(p: Params, out: Path) -> Path:
    """The plate square on, with what each group of holes is for."""
    pl = E.plate(p)
    pm = [render.mesh_of(pl.solid(), render.PALETTE["alu"], 0.05, 0.3)]
    first = {}
    for h in E.holes(p):
        key = h.what.split(",")[0]
        first.setdefault(key, []).append(h)
    text = {
        "cover": "cover", "supply": "supply, from behind", "controller bar": "studs for the\ncontroller's bar", "brake resistor": "brake resistor",
        "thermostat": "thermostat", "bridge": "bridge", "board tray": "board tray", "joint block": "joint block", "cable clamp": "cable clamps",
        "earth": "earth", "rack clamp": "rack clamp", "wall": "wall screws",
    }
    marks = []
    for key, hs in first.items():
        # point at the hole of the group that is furthest from the middle, so the lines stay short
        mid = (pl.x0 + pl.x1) / 2
        h = max(hs, key=lambda q: abs(q.x - mid))
        marks.append((f"{len(hs)} x {h.label}: {text[key]}" if len(hs) > 1 else f"{h.label}: {text[key]}", (h.x, h.y, 0.0)))
    shot = render.Shot([pm], view_dir=(0.0, 0.0, -1.0), size=(1500, 1500), top=70, side=400, **FACING)
    w, d = pl.size
    return render.save(shot.draw(pm, f"The plate: {w:g} x {d:g} mm, {len(pl.holes)} holes", "", marks), out / "preview_enclosure_plate.png")


def machine(p: Params, out: Path) -> Path:
    """Where the enclosure goes: on the upright, above the motor, on the face away from the cord."""
    L, k, r = LY.layout(p), p.cradle, p.rack
    mm = render.meshes(A.machine_group(p), 0.2, 0.45)
    P = E.plan(p)
    _, _, y0, y1 = E.plate_box(p)
    face = k.plate_thickness + r.pad_thickness + r.tube_depth + p.enclosure.plate_thickness
    lift = A.machine_lift(p)

    def at(x, y, z):       # a point of the enclosure's frame, in the picture's
        return (face + z, r.offset - P.tube_x + x, lift + y)

    h = p.enclosure.height + p.enclosure.front
    shot = render.Shot([mm], view_dir=(-0.45, -1.0, -0.3), size=(1500, 1300), top=70, side=345)
    return render.save(shot.draw(mm, "Motor low on an upright, electronics above it", "", [
        ("enclosure on the face of the\nupright away from the cord", at(P.psu_mid, P.inner_l - 60, h)),
        ("fan grille: keep it clear", at(P.fan_x, P.fan_y, h)),
        ("cables enter at the bottom;\nleave them room to curve away", at(P.mains_x, y0 - 40, 5)),
        ("motor and drum", (-L.axle_height, L.y_drum1 + 5, 20)),
        ("back bar of the motor's clamp", (face - 8, r.offset + 30, -k.base_bolt_x_outer)),
        ("the same back bars and bolts\nhold the enclosure", at(P.tube_x - P.clamp_dx, y1 - 15, 4)),
    ]), out / "preview_machine.png")


# ----------------------------------------------------------------------
# encoder drive
def _encoder_parts(p: Params):
    """The cradle on a floor with the encoder drive, without the floor and its screws."""
    return [q for q in A.with_encoder(A.floor_group(p), p) if q.name != "floor" and not q.name.startswith(("floor_screw", "cord_"))]


def encoder(p: Params, out: Path) -> Path:
    """The belt drive from the disc-brake side, with the side plate and foot on that side taken away."""
    from cad_build.geom import box

    L, P, n = LY.layout(p), N.plan(p), p.encoder
    h, zs = L.axle_height, P.z_shaft
    y = lambda u: L.y_disc - u   # noqa: E731
    # only the middle of the motor's side cover, so that the drive fills the picture
    near = box(-98.0, 98.0, y(P.u_board + 30.0), y(-19.0), zs - 48.0, h + 60.0)
    parts = []
    for q in _encoder_parts(p):
        if q.name.startswith("encoder_"):
            parts.append(q)
        elif q.name in ("motor", "axle"):
            parts.append(A.Placed(q.name, q.shape & near, q.color, q.made))
    em = render.meshes(parts, 0.06, 0.25)
    shot = render.Shot([em], view_dir=(-0.8, 1.0, -0.4), size=(1500, 1150), top=70, side=350)
    return render.save(shot.draw(em, "Encoder drive, from the disc-brake side (side plate and foot not shown)", "", [
        (f"large pulley, {n.hub_teeth} teeth, printed:\nsix M5 screws where a brake disc goes", (-P.hub_pitch / 2 * 0.72, y(P.hub_thickness), h + P.hub_pitch / 2 * 0.62)),
        ("the axle does not turn", (0, L.y_end_other + 4, h)),
        (f"belt: 2 mm pitch, 6 mm wide,\n{n.belt_teeth} teeth", (-P.hub_pitch / 4 - 3.5, y(n.flange + n.face / 2), (h + zs) / 2 + 6)),
        (f"small pulley, {n.sensor_teeth} teeth, printed", (-P.small_flange / 2, y(P.small_thickness - 1.0), zs)),
        ("spacer that goes through\nthe side plate", (0, y((P.small_thickness + P.u_plate_out) / 2), zs + 3.5)),
        ("housing with two 625 bearings:\ntwo M6 screws in slots hold it\nto the side plate", (n.screw_dx + 4.0, y(P.u_plate_out + n.base), zs + 9)),
        ("AS5047P board facing a magnet\non the end of the shaft", (6, y(P.u_board + 1.6), zs + 14)),
        ("middle of the motor's side cover", (70, y(-17.5), h + 45)),
    ]), out / "preview_encoder.png")


def encoder_section(p: Params, out: Path) -> Path:
    """Cut through the sensor's shaft: what is on it, in order."""
    from cad_build.geom import box

    L, P, n, k = LY.layout(p), N.plan(p), p.encoder, p.cradle
    zs = P.z_shaft
    y = lambda u: L.y_disc - u   # noqa: E731
    near = box(-60.0, 60.0, y(P.u_board + 12.0), y(-14.0), zs - 34.0, zs + 34.0)
    parts = []
    for q in _encoder_parts(p):
        if q.name in ("side_plate_other", "encoder_belt"):
            parts.append(A.Placed(q.name, q.shape & near, q.color, q.made))
        elif q.name.startswith("encoder_") and q.name != "encoder_hub_pulley" and "hub_screw" not in q.name:
            parts.append(q)
    cm = render.meshes(parts, 0.03, 0.15)
    shot = render.Shot([cm], view_dir=(-1.0, 0.0, 0.0), size=(1500, 1000), top=70, side=330)
    canvas = Image.new("RGB", shot.size, "white")
    canvas.paste(shot.render(cm, clip=((0, 0, 0), (1, 0, 0))), (0, shot.top))
    stack = P.u_bearing_a + N.BEARING[2]
    marks = [
        (f"small pulley, printed:\nthe M5 x {P.shaft_screw:g} screw cuts\nits own thread in it", (0, y(4.0), zs + 5.5)),
        ("belt", (0, y(n.flange + n.face / 2), zs - P.small_outer / 2 - 0.6)),
        ("printed spacer through\nthe 11 mm hole in the side plate", (0, y((P.small_thickness + P.u_plate_out) / 2 + 1.0), zs + 3.1)),
        ("side plate", (0, y(P.u_plate_in + k.plate_thickness / 2), zs + 22)),
        ("two 625 bearings, a printed ring\nand a printed spacer between them", (0, y(stack + n.bearing_gap / 2), zs + 7.2)),
        ("housing, printed: it slides\nup and down to tension the belt", (0, y(P.u_plate_out + 14.0), zs - 11.5)),
        ("head of the screw, and the\nprinted cup that holds the magnet", (0, y(P.u_head + 1.8), zs + 5.3)),
        ("magnet, 6 x 2.5 mm", (0, y(P.u_magnet - 1.2), zs)),
        (f"sensor, {n.air_gap:g} mm from the magnet", (0, y(P.u_board - n.chip_height / 2), zs - 1.5)),
        ("AS5047P adapter board\non four pads", (0, y(P.u_board + 0.8), zs + 9.5)),
    ]
    ImageDraw.Draw(canvas).text((18, 12), "Cut through the sensor's shaft (the motor is to the right)", fill=(20, 20, 20), font=ImageFont.load_default(size=27))
    render.draw_callouts(canvas, [(t, shot.px(pt), INK) for t, pt in marks], top=shot.top)
    return render.save(canvas, out / "preview_encoder_section.png")


PICTURES = {
    "preview_drum.png": drum,
    "preview_floor.png": floor,
    "preview_floor_views.png": floor_views,
    "preview_axle.png": axle,
    "preview_rack.png": rack,
    "preview_rack_views.png": rack_views,
    "preview_steel.png": steel,
    "preview_jigs.png": jigs,
    "preview_enclosure.png": enclosure,
    "preview_enclosure_cover.png": enclosure_cover,
    "preview_enclosure_plate.png": enclosure_plate,
    "preview_machine.png": machine,
    "preview_encoder.png": encoder,
    "preview_encoder_section.png": encoder_section,
}


def draw(p: Params, out: Path, only=None, log=print) -> list[Path]:
    """Draw the pictures named in ``only`` (default: all of them)."""
    made = []
    for file, make in PICTURES.items():
        if only is None or file in only:
            made.append(make(p, out))
            log(f"  {file}")
    return made
