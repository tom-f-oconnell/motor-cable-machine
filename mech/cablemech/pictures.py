"""The preview pictures: each function draws one file into the output folder.

    from cablemech import pictures
    pictures.draw(p, Path("out"))                              # all of them
    pictures.draw(p, Path("out"), only=["preview_rack.png"])   # one, while working on it
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import assembly as A
from . import cradle, render
from . import drum as D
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


PICTURES = {
    "preview_drum.png": drum,
    "preview_floor.png": floor,
    "preview_floor_views.png": floor_views,
    "preview_axle.png": axle,
    "preview_rack.png": rack,
    "preview_rack_views.png": rack_views,
    "preview_steel.png": steel,
    "preview_jigs.png": jigs,
}


def draw(p: Params, out: Path, only=None, log=print) -> list[Path]:
    """Draw the pictures named in ``only`` (default: all of them)."""
    made = []
    for file, make in PICTURES.items():
        if only is None or file in only:
            made.append(make(p, out))
            log(f"  {file}")
    return made
