"""Work out the motor's torque constant and drag from a scale in the cord.

`tools/scale_relay.py` uses this for its "cal" command.  The motor pulls with a fixed current
while the cord is drawn out and let back in at a steady, moderate speed.  On the way out the
hand feels the motor's force plus its drag, on the way in the force less the drag:

    scale = c x (force the script believes the motor gives) + drag x (+1 out, -1 in)

Fitted over a few weights, c corrects `kt` and the drag is `drag-n`.

Why moving and not holding still: in a hold on Hall sensors the motor gives anywhere from 87 to
100 % of its torque, by where in a 1.9 mm step of cord it happens to stand.  Above about 0.09 m/s
the controller interpolates between Hall edges and that error is gone, so only readings taken
faster than that are used.  The calibration therefore says nothing about holds: that is what the
scale's correction in real time (cable.lisp) and the encoder drive are for.

Nothing here has been run on hardware.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field

G0 = 9.80665

V_MIN, V_MAX = 0.12, 0.45   # m/s of cord.  The controller interpolates above 0.09 (500 erpm, its default)
SETTLE = 0.25               # s left out at the start of each stroke; the scale's readings may be 0.15 s late
MIN_RUN = 0.5               # s: a shorter stretch of steady movement is not used
NEEDED = 3.0                # s of steady movement in each direction, at each weight
MIN_RUNS = 2                # and at least this many strokes, so that they can be compared
F_TOLERANCE = 0.25          # the motor's force may be this far from the weight set (it is measured, not assumed)
GAP = 0.3                   # s without a report ends a stroke
PARKED = 0.01               # m of cord out that still counts as parked
APPARENT_MASS = 17.0        # kg: rotor inertia (0.03 kg m2, an estimate) seen at the cord; matters little
SPREAD_WARN = 0.05          # strokes further apart than this, as a share of the weight, are worth a warning


@dataclass
class Stroke:
    """One stretch of steady movement in one direction."""

    direction: int                       # +1 the cord comes out, -1 it goes in
    began: float
    t: list = field(default_factory=list)
    speed: list = field(default_factory=list)
    motor: list = field(default_factory=list)
    scale: list = field(default_factory=list)

    @property
    def seconds(self) -> float:
        return self.t[-1] - self.t[0] if len(self.t) > 1 else 0.0

    @property
    def good(self) -> bool:
        return self.seconds >= MIN_RUN

    def motor_mean(self) -> float:
        return sum(self.motor) / len(self.motor)

    def scale_mean(self) -> float:
        """The scale's mean, less what it took to speed the rotor up over the stroke."""
        accel = (self.speed[-1] - self.speed[0]) / self.seconds
        return sum(self.scale) / len(self.scale) - APPARENT_MASS * accel


@dataclass(frozen=True)
class Result:
    kt: float
    drag_n: float
    kt_before: float
    drag_before: float
    friction: tuple                      # (weight in N, half the difference between out and in, in N) for each weight
    spread: float                        # how far the worst stroke is from the others at its weight, as a share of the weight

    @property
    def usable(self) -> bool:
        """Inside what a motor of this kind can be, and what cable.lisp accepts."""
        return 0.5 < self.kt / self.kt_before < 2.0 and 0.2 <= self.kt <= 2.5 and 0.0 <= self.drag_n <= 60.0

    def report(self) -> str:
        lines = [f"kt     {self.kt:.4f} N m/A  (was {self.kt_before:.4f}, {100 * (self.kt / self.kt_before - 1):+.1f} %)",
                 f"drag-n {self.drag_n:.1f} N  (was {self.drag_before:.1f})",
                 "Drag at each weight: " + ", ".join(f"{d:.1f} N at {f / G0:.1f} kg" for f, d in self.friction),
                 f"The strokes agree with this to within {100 * self.spread:.1f} % of the weight."]
        light, heavy = self.friction[0], self.friction[-1]
        if heavy[1] - light[1] > max(3.0, 0.02 * heavy[0]):
            lines.append("The drag grows with the weight, as a guide pulley's friction does; drag-n is the middle of it, so it is\n"
                         "best to calibrate near the weights you train with.  The scale's correction in use covers the rest.")
        if self.spread > SPREAD_WARN:
            lines.append("That is a wide spread.  Calibrate again with steadier strokes before keeping it.")
        if self.usable:
            lines.append("Put these two lines in firmware/lisp/cable.lisp, in place of the ones there:\n"
                         f"    (def kt {self.kt:.4f})\n    (def drag-n {self.drag_n:.1f})\n"
                         "Type cal keep to use them now, until the controller is switched off.")
        else:
            lines.append("These cannot be right, so they are not offered for use.  Check that the scale was in the cord and\n"
                         "zeroed, that drum-r is your drum's radius, and that current is what holds the load.")
        return "\n".join(lines)


def fit(levels: list[tuple[float, list[Stroke]]], kt: float, drag_n: float) -> Result:
    """Least squares of scale = c x motor + d x direction over every good stroke, weighted by its length."""
    points = [(f, s.motor_mean(), s.direction, s.scale_mean(), s.seconds) for f, strokes in levels for s in strokes if s.good]
    pp = sum(w * p * p for _, p, _, _, w in points)
    pd = sum(w * p * d for _, p, d, _, w in points)
    dd = sum(w for *_, w in points)
    pf = sum(w * p * y for _, p, _, y, w in points)
    df = sum(w * d * y for _, _, d, y, w in points)
    det = pp * dd - pd * pd
    if det <= 0.0:
        raise ValueError("not enough strokes to calibrate from")
    c, drag = (pf * dd - df * pd) / det, (pp * df - pd * pf) / det

    def friction(f0: float) -> float:
        out, back = ([(y - c * p, w) for f, p, d, y, w in points if f == f0 and d == way] for way in (1, -1))
        return (sum(e * w for e, w in out) / sum(w for _, w in out) - sum(e * w for e, w in back) / sum(w for _, w in back)) / 2

    at = {f: friction(f) for f, _ in levels}
    # measured against the drag at its own weight: a drag that grows with the weight is not unsteadiness
    return Result(kt=kt * c, drag_n=drag, kt_before=kt, drag_before=drag_n, friction=tuple(at.items()),
                  spread=max(abs(y - c * p - at[f] * d) / f for f, p, d, y, _ in points))


class CalibrationGuide:
    """Leads through a calibration: what to do next, what has been collected, and the result.

    It sends nothing itself.  Every change of force waits for the person to press Enter with the
    cord parked, where the script fades the force in; nothing is raised or dropped in mid-stroke.
    """

    def __init__(self, levels: list[float]):
        self.levels = list(levels)       # N, lightest first
        self.index = 0
        self.stage = "park"              # park, ready, pull, done or stopped
        self.strokes: list[list[Stroke]] = [[] for _ in levels]
        self.result: Result | None = None
        self.note = ""                   # why nothing is being collected at the moment
        self.blocked = False             # Enter was pressed with the cord still out
        self._stroke: Stroke | None = None
        self._speeds: deque = deque(maxlen=3)
        self._readings: list[float] = []
        self._last = -math.inf
        self._constants: tuple[float, float] | None = None

    @property
    def active(self) -> bool:
        return self.stage in ("park", "ready", "pull")

    @property
    def level(self) -> float:
        return self.levels[self.index]

    # ---- what the person does
    def go(self, cord_out: float) -> str:
        """Enter was pressed.  Says what the relay has to do: "zero", "pull", "finish" or "wait" (nothing)."""
        if self.stage == "park":
            return "zero"
        self.blocked = not cord_out < PARKED         # also when it is not a number
        if self.blocked:
            return "wait"
        if self.stage == "pull" and self.enough():
            if self.index + 1 == len(self.levels):
                self.result = fit(list(zip(self.levels, self.strokes)), *self._constants)
                self.stage = "done"
                return "finish"
            self.index += 1
        self.stage = "pull"
        self._drop()
        return "pull"

    def zeroed(self) -> None:
        self.stage = "ready"

    def stop(self) -> None:
        self.stage = "stopped"

    # ---- what the scale and the controller report
    def scale(self, newtons: list[float]) -> None:
        self._readings.extend(newtons)

    def telemetry(self, t: float, tel: dict) -> None:
        readings, self._readings = self._readings, []
        if self.stage != "pull" or self.enough():
            return
        if t - self._last > GAP:
            self._drop()
        self._last = t
        self._speeds.append(tel["speed"])
        v = sum(self._speeds) / len(self._speeds)
        self.note = self._objection(v, tel, readings)
        if self.note:
            self._stroke = None
            return
        direction = 1 if v > 0 else -1
        if self._stroke is None or self._stroke.direction != direction:
            self._stroke = Stroke(direction, t)
            self.strokes[self.index].append(self._stroke)
        if t - self._stroke.began < SETTLE:
            return
        self._constants = (tel["kt"], tel["drag_n"])
        s = self._stroke
        s.t.append(t), s.speed.append(v), s.motor.append(tel["f_motor"]), s.scale.append(sum(readings) / len(readings))

    def _drop(self) -> None:
        self._stroke = None
        self._speeds.clear()

    def _objection(self, v: float, tel: dict, readings: list[float]) -> str:
        if not all(math.isfinite(tel[name]) for name in ("speed", "f_motor", "kt", "drag_n")):
            return "the controller's report makes no sense"
        if tel["cal"] != 1.0:
            return "the controller is not calibrating: let the cord in and press Enter again"
        if not readings:
            return "no readings from the scale"
        if abs(v) < V_MIN:
            return "faster"
        if abs(v) > V_MAX:
            return "slower"
        if abs(tel["f_motor"] - self.level) > F_TOLERANCE * self.level:
            return "the motor is not giving this force here (near the parked end, or limited, or a fault)"
        return ""

    # ---- what to show
    def collected(self, direction: int) -> tuple[float, int]:
        """(seconds, strokes) collected at the present weight in one direction."""
        good = [s for s in self.strokes[self.index] if s.direction == direction and s.good]
        return sum(s.seconds for s in good), len(good)

    def enough(self) -> bool:
        return all(seconds >= NEEDED and n >= MIN_RUNS for seconds, n in (self.collected(1), self.collected(-1)))

    def prompt(self) -> str:
        weight = f"{self.level / G0:.1f} kg"
        if self.blocked:
            return "  ? let the cord all the way in first, then press Enter"
        if self.stage == "park":
            weights = ", ".join(f"{f / G0:.1f}" for f in self.levels)
            return (f"Calibrating with {weights} kg.  The scale goes between the cord and the handle.\n"
                    "Now let the cord all the way in and leave it slack.  Enter releases the force, calls this position\n"
                    "parked and zeroes the scale.  (stop ends the calibration at any time and releases the force.)")
        if self.stage == "ready":
            return f"Next: {weight}.  Take the handle, leave the cord parked, and press Enter to arm the motor."
        if self.stage == "pull":
            return (f"{weight} is on.  Draw the cord out and let it back in, steadily, about half a metre in two seconds each way,\n"
                    "until both counts are full.")
        if self.stage == "done":
            return "Released.  Set the weight again before arming.\n" + self.result.report()
        return "Calibration stopped."

    def status(self) -> str:
        if self.stage == "park":
            return "calibrating: cord in and slack, then Enter"
        if self.stage == "ready":
            return f"calibrating: Enter arms the motor at {self.level / G0:.1f} kg"
        counts = "  ".join(f"{name} {min(self.collected(way)[0], NEEDED):.1f} of {NEEDED:g} s" for name, way in (("out", 1), ("in", -1)))
        if self.enough():
            after = "finish" if self.index + 1 == len(self.levels) else f"go on to {self.levels[self.index + 1] / G0:.1f} kg"
            return f"calibrating {self.level / G0:.1f} kg: done.  Let the cord all the way in, then Enter to {after}"
        return f"calibrating {self.level / G0:.1f} kg: {counts}  {self.note}"
