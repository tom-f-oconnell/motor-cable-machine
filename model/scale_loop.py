#!/usr/bin/env python3
"""Force feedback from a scale: the correction the motor script makes, and what it buys.

A scale between the cord and the handle (a Tindeq Progressor, or anything that speaks its
Bluetooth protocol) reads the force the hand really gets.  `firmware/lisp/cable.lisp` uses the
readings to correct the motor's force, slowly and within limits.  This file is the same
arithmetic in Python (`trim_step`, `control_step`; the tests run both and compare), and a small
simulation of a pickup and hold that shows what the correction does about the three things
plain current control gets wrong:

* the Hall sensors: at a standstill the controller knows the rotor's angle to within 30
  electrical degrees, so the force is anywhere from 87 to 100 % of the setting, depending on
  where in a 1.9 mm step of cord the hold happens to be;
* the torque constant and the drag, which are measured once and then drift with temperature;
* friction in the guide pulley, which the motor cannot see at all.

    python3 model/scale_loop.py              # table: how close a hold gets, with and without the scale
    python3 model/scale_loop.py --delay 0.1  # for one delay between the pull and the reading's arrival

None of this has been measured.  The Hall error is the textbook figure, the pulley's loss and the
hand's movement are guesses, and the delays are estimates of Bluetooth's.
"""

import argparse
import math
from dataclasses import dataclass, replace

LBF = 4.4482216
G0 = 9.80665


# ---------------------------------------------------------------------------------------------
# the script's arithmetic
@dataclass(frozen=True)
class Trim:
    """The scale-feedback settings of cable.lisp (trim-ki and so on)."""

    ki: float = 5.0          # 1/s: the correction closes this share of the error each second
    max: float = 0.25        # it never changes the motor's force by more than this share
    gate: float = 0.4        # a reading further than this share from the setting is not believed
    f_min: float = 30.0      # N: below this the scale is ignored
    v_max: float = 0.3       # m/s: above this cord speed the correction is held where it is
    timeout: float = 0.25    # s without a reading before the scale counts as gone
    decay: float = 2.0       # s over which the correction then fades away


@dataclass(frozen=True)
class Script:
    """The other settings of cable.lisp that the control step uses."""

    drum_r: float = 0.0415
    kt: float = 0.795
    f_max: float = 1112.0
    f_idle: float = 20.0
    v_in_max: float = 1.2
    v_band: float = 0.5
    drag_n: float = 14.0
    v_eps: float = 0.03
    soft_zone: float = 0.05
    x_max: float = 2.0


def clamp(x, lo, hi):
    """As in the script: something that is not a number comes out as lo."""
    return (x if x < hi else hi) if x > lo else lo


def trim_step(trim: float, f: float, f_meas: float, fresh: bool, v_out: float, held: bool, dt: float, k: Trim = Trim(), on: bool = True) -> float:
    """One step of the correction: `trim-step` of cable.lisp.

    ``trim`` is a share of the force (0.05 makes the motor pull 5 % harder).  It moves only while
    the scale is sending, the cord is slow, the script is not deliberately giving another force
    (``held``), and the reading is believable.  Without readings it fades away.
    """
    if on and fresh:
        if f >= k.f_min and abs(v_out) < k.v_max and not held and abs(f_meas - f) < k.gate * f:
            return clamp(trim + k.ki * dt * (f - f_meas) / f, -k.max, k.max)
        return trim
    return trim * clamp(1.0 - dt / k.decay, 0.0, 1.0)


def reel_limit(v_out: float, s: Script = Script()) -> float:
    return clamp(1.0 - (-v_out - s.v_in_max) / s.v_band, 0.0, 1.0)


def motor_force(f: float, v_out: float, s: Script = Script()) -> float:
    drag = s.drag_n * clamp(v_out / s.v_eps, -1.0, 1.0)
    return reel_limit(v_out, s) * (f - drag)


def control_step(trim: float, f_set: float, x: float, v_out: float, f_meas: float, fresh: bool, dt: float,
                 s: Script = Script(), k: Trim = Trim(), on: bool = True, cal: bool = False) -> tuple[float, float, float]:
    """`control-step` of cable.lisp: (motor current in A, the new correction, the force wanted at the handle).

    ``cal`` is the script's calibration mode: the plain force, with neither correction.
    """
    fade = clamp(x / s.soft_zone, 0.0, 1.0)
    f = clamp(fade * f_set, s.f_idle, s.f_max)
    trim = 0.0 if cal else trim_step(trim, f, f_meas, fresh, v_out, reel_limit(v_out, s) < 1.0 or x > s.x_max, dt, k, on)
    f_end = clamp(4000.0 * (x - s.x_max), 0.0, s.f_max) if x > s.x_max else 0.0
    pull = reel_limit(v_out, s) * f if cal else motor_force(f * (1.0 + trim), v_out, s)
    fm = clamp(pull + f_end, 0.0, s.f_max)
    return fm * s.drum_r / s.kt, trim, f


def phase_margin(delay: float, k: Trim = Trim()) -> float:
    """Degrees left before the correction would start to hunt, for a given dead time.

    The correction is an integrator of gain ``ki``: it crosses over at ki rad/s with 90 degrees
    in hand, and dead time takes ki x delay radians of that.
    """
    return 90.0 - math.degrees(k.ki * delay)


# ---------------------------------------------------------------------------------------------
# the machine and the hand, for the simulation
@dataclass(frozen=True)
class Plant:
    pole_pairs: int = 23
    interp_speed: float = 0.09       # m/s of cord above which the controller interpolates between Hall edges (500 erpm)
    kt_error: float = 0.0            # the motor's real torque constant, as a share above the script's
    drag: float = 14.0               # N, the motor's real drag
    pulley_loss: float = 0.03        # share of the tension a guide pulley takes, against the movement
    scale_rate: float = 80.0         # readings per second
    scale_delay: float = 0.05        # s from the pull to the reading's arrival at the script
    scale_error: float = 0.0         # the scale's own error, as a share
    drift: float = 0.001             # m: how far the hand wanders during a hold (slowly, either way)
    tremor: float = 0.0001           # m: and how far it shakes (at 9 Hz)


def hall_step(s: Script = Script(), plant: Plant = Plant()) -> float:
    """Metres of cord between two Hall edges."""
    return 2 * math.pi * s.drum_r / (6 * plant.pole_pairs)


def hall_factor(x: float, v: float, s: Script = Script(), plant: Plant = Plant()) -> float:
    """Share of the commanded torque the motor gives with Hall sensors: cos of the angle error.

    Below the interpolation speed the controller takes the middle of the present 60-degree
    step for the rotor's angle; above it, it interpolates and the error is small.
    """
    if abs(v) >= plant.interp_speed:
        return 1.0
    frac = (x / hall_step(s, plant)) % 1.0
    return math.cos(math.radians((frac - 0.5) * 60.0))


@dataclass(frozen=True)
class Run:
    t: list
    x: list
    wanted: list                     # force the script is trying to give at the handle
    handle: list                     # force the hand gets
    trim: list
    hold_from: float                 # s: when the lift ends

    def errors(self, after: float = 1.0) -> list:
        """Force error as a share of the setting, from ``after`` seconds into the hold."""
        return [(h - w) / w for t, h, w in zip(self.t, self.handle, self.wanted) if t >= self.hold_from + after]

    def worst(self, after: float = 1.0) -> float:
        return max(abs(e) for e in self.errors(after))

    def mean(self, after: float = 1.0) -> float:
        e = self.errors(after)
        return sum(e) / len(e)

    def settled(self, band: float = 0.02):
        """Seconds into the hold after which the error stays inside ``band`` (None if it never does)."""
        last = None
        for t, h, w in zip(self.t, self.handle, self.wanted):
            if t >= self.hold_from and abs(h - w) / w > band:
                last = t
        if last is None:
            return 0.0
        return None if last >= self.t[-1] - 0.5 else last - self.hold_from


def simulate(f_set: float = 45 * G0, travel: float = 0.08, lift: float = 1.5, hold: float = 8.0, land: float = 0.0,
             plant: Plant = Plant(), s: Script = Script(), k: Trim = Trim(), scale: bool = True, stops_at=None, dt: float = 0.002) -> Run:
    """A pickup: the hand takes the handle ``travel`` metres out in ``lift`` seconds and holds it.

    The hand decides the position; the forces follow from it.  ``land`` moves the place of the
    hold within a Hall step (0 to 1).  ``stops_at`` is a time after which the scale sends nothing.
    """
    step = hall_step(s, plant)
    travel = travel + land * step
    n = int(round((lift + hold) / dt))
    readings = []                    # (time it arrives, value)
    next_sample, f_meas, t_meas, trim = 0.0, 0.0, -1e9, 0.0
    out = Run([], [], [], [], [], lift)
    x_prev = 0.0
    for i in range(n):
        t = i * dt
        if t < lift:
            x = travel * 0.5 * (1.0 - math.cos(math.pi * t / lift))
        else:
            th = t - lift
            x = travel + plant.drift * math.sin(2 * math.pi * 0.1 * th) + plant.tremor * math.sin(2 * math.pi * 9.0 * th)
        v = (x - x_prev) / dt if i else 0.0
        x_prev = x
        # readings that have arrived by now
        while readings and readings[0][0] <= t:
            _, f_meas = readings.pop(0)
            t_meas = t
        fresh = scale and (t - t_meas) < k.timeout
        amps, trim, wanted = control_step(trim, f_set, x, v, f_meas, fresh, dt, s, k)
        # what the motor really does with that current, and what reaches the hand
        direction = clamp(v / s.v_eps, -1.0, 1.0) if t < lift else 1.0      # a hold keeps the friction of the lift
        tension = amps * s.kt * (1.0 + plant.kt_error) / s.drum_r * hall_factor(x, v, s, plant) + plant.drag * clamp(v / s.v_eps, -1.0, 1.0)
        handle = tension * (1.0 + plant.pulley_loss * direction)
        if scale and t >= next_sample and (stops_at is None or t < stops_at):
            readings.append((t + plant.scale_delay, handle * (1.0 + plant.scale_error)))
            next_sample += 1.0 / plant.scale_rate
        out.t.append(t), out.x.append(x), out.wanted.append(wanted), out.handle.append(handle), out.trim.append(trim)
    return out


def worst_hold(scale: bool, delay: float = 0.05, places: int = 12, **kw) -> tuple[float, float, float]:
    """Over holds that land at different places in a Hall step: (lowest mean, highest mean, worst moment) as shares."""
    plant = replace(kw.pop("plant", Plant()), scale_delay=delay)
    runs = [simulate(land=i / places, plant=plant, scale=scale, **kw) for i in range(places)]
    means = [r.mean() for r in runs]
    return min(means), max(means), max(r.worst() for r in runs)


def report(delays=(0.02, 0.05, 0.10, 0.15), f_set: float = 45 * G0) -> str:
    s, k, plant = Script(), Trim(), Plant()
    lines = [
        "# Force feedback from a scale",
        "",
        f"Pickup of {f_set / G0:.0f} kg ({f_set / LBF:.0f} lbf): {80:.0f} mm out in 1.5 s, then held for 8 s.  The hand wanders "
        f"{plant.drift * 1000:g} mm and shakes {plant.tremor * 1000:g} mm; the guide pulley takes {100 * plant.pulley_loss:g} %.",
        f"One Hall step is {hall_step(s, plant) * 1000:.2f} mm of cord.  Errors are shares of the setting, from one second into the hold,",
        "over holds that land at twelve different places in a Hall step.  Estimates, not measurements.",
        "",
        "| | Average over a hold | Worst moment |",
        "|---|---|---|",
    ]
    still = replace(plant, drift=0.0, tremor=0.0)
    lo, hi, worst = worst_hold(False, f_set=f_set, plant=still)
    lines.append(f"| No scale, the hand quite still | {100 * lo:+.1f} to {100 * hi:+.1f} % | {100 * worst:.1f} % |")
    lo, hi, worst = worst_hold(False, f_set=f_set)
    lines.append(f"| No scale | {100 * lo:+.1f} to {100 * hi:+.1f} % | {100 * worst:.1f} % |")
    for d in delays:
        lo, hi, worst = worst_hold(True, d, f_set=f_set)
        lines.append(f"| Scale, readings {1000 * d:.0f} ms late | {100 * lo:+.1f} to {100 * hi:+.1f} % | {100 * worst:.1f} % |")
    settle = max(simulate(f_set=f_set, land=i / 12, plant=still).settled() for i in range(12))
    lines += [
        "",
        "The average is what the scale buys.  From moment to moment the force still moves by a few percent, because the hand",
        "wanders across Hall steps faster than a correction this slow can follow; an angle sensor on the motor is what removes that.",
        f"With a hand that does not move at all, the force is within 2 % of the setting {settle:.1f} s into the hold.",
        "",
        f"The correction closes most of an error in about {1 / k.ki:.1f} s (trim-ki = {k.ki:g} per second).  It can change the motor's force by",
        f"at most {100 * k.max:g} %, and fades over {k.decay:g} s if the readings stop.",
        "",
        "How late the readings may be before the correction starts to hunt:",
        "",
        "| Delay | Phase margin |",
        "|---|---|",
    ]
    lines += [f"| {1000 * d:.0f} ms | {phase_margin(d, k):.0f} degrees |" for d in (0.02, 0.05, 0.10, 0.15, 0.25)]
    lines += ["", f"45 degrees or more is comfortable.  It reaches zero at {1000 * math.pi / (2 * k.ki):.0f} ms."]
    return "\n".join(lines)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--delay", type=float, action="append", help="seconds between the pull and the reading's arrival (repeatable)")
    ap.add_argument("--kg", type=float, default=45.0, help="the weight set (default 45)")
    args = ap.parse_args()
    print(report(tuple(args.delay) if args.delay else (0.02, 0.05, 0.10, 0.15), args.kg * G0))
