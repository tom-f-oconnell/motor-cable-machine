#!/usr/bin/env python3
"""Sizing model for the motorised cable machine: force, speed, heat, inertia, supply.

Everything here is first-order physics with the motor described by five numbers
(Kv, phase resistance, phase inductance, pole pairs, rotor inertia) plus drag.
The defaults describe the generic 48 V "1000-1500 W" gearless e-bike hub motor
(205 mm stator, 23 pole pairs, about 500 rpm at 48 V); they come from published
measurements of that motor family, not from the user's own unit, so measure
yours (the drive firmware reports R, L and flux linkage) and re-run.

    python3 model/sizing.py              # report for the default motor and several drum sizes
    python3 model/sizing.py --drum 90    # the drum table for one diameter (mm)
"""

import argparse
import math
from dataclasses import dataclass, replace

LBF = 4.4482216          # newtons per pound-force
G0 = 9.80665


@dataclass(frozen=True)
class Motor:
    name: str = "generic 48 V direct-drive hub (9C 2806 class)"
    kv_rpm_per_v: float = 10.4       # no-load wheel rpm per bus volt (listing: 500 rpm at 48 V)
    r_phase: float = 0.0725          # ohm, phase-to-neutral at 25 C (Grin: 0.145 ohm phase-to-phase for 6T)
    l_phase: float = 150e-6          # H (reports range 75-300 uH)
    pole_pairs: int = 23
    j_rotor: float = 0.030           # kg m^2, estimate 0.025-0.04 (shell, magnets, covers)
    drag_static: float = 0.6         # N m, hysteresis drag (Grin 0.54-0.77)
    drag_per_rads: float = 0.015     # N m per rad/s, eddy term for 0.5 mm laminations
    sat_torque: float = 70.0         # N m where torque per amp starts to fall (27-28 mm stator)
    c_copper: float = 240.0          # J/K, windings alone
    c_core: float = 1300.0           # J/K, windings + stator iron
    g_core_shell: float = 1.8        # W/K, stator to shell
    g_shell_air: float = 3.3         # W/K, shell to still air
    t_max: float = 130.0             # C, winding limit used for the estimates

    @property
    def flux(self):
        """Peak phase flux linkage, Wb."""
        return 60.0 / (2 * math.pi * math.sqrt(3) * self.pole_pairs * self.kv_rpm_per_v)

    @property
    def kt(self):
        """N m per amp of q-axis current (peak phase amps), the number FOC drives use."""
        return 1.5 * self.pole_pairs * self.flux

    def r_hot(self, temp_c):
        return self.r_phase * (1 + 0.0039 * (temp_c - 25.0))


@dataclass(frozen=True)
class Drive:
    v_bus: float = 48.0
    i_max: float = 80.0              # A peak phase current the board is designed for
    max_modulation: float = 0.95     # low-side shunt sensing needs some off-time
    rds_on_hot: float = 0.0018       # ohm per FET at ~100 C (1.1 mOhm typ at 25 C)
    shunt: float = 0.001
    csa_gain: float = 10.0
    v_adc: float = 3.3
    adc_bits: int = 12
    f_pwm: float = 20e3
    psu_watts: float = 600.0
    psu_peak_watts: float = 1080.0   # LRS-600N2-48: 200 % for 5 s at 120 VAC (about 180 % at 115 VAC)
    brake_ohms: float = 3.3
    v_brake_on: float = 57.8


@dataclass(frozen=True)
class Drum:
    diameter: float = 0.080          # m, at the bottom of the groove
    cord: float = 0.003              # m: 1/8" 12-strand Dyneema
    cord_break: float = 10200.0      # N, minimum breaking strength (AmSteel-Blue 1/8": 2300 lbf)

    @property
    def r(self):
        """Radius to the cord centre: the lever arm."""
        return self.diameter / 2 + self.cord / 2


def current_for_force(m, d, force_n):
    return force_n * d.r / m.kt


def copper_loss(m, iq, temp_c=25.0):
    return 1.5 * iq * iq * m.r_hot(temp_c)


def base_speed(m, drv, d, iq=0.0, generating=False):
    """Cable speed (m/s) at which the inverter runs out of voltage for a given torque current.

    generating=True is the pull-out stroke (the user drives the motor): the resistive drop then
    helps instead of costing voltage.
    """
    v_max = drv.max_modulation * drv.v_bus / math.sqrt(3)
    ke = m.pole_pairs * m.flux                    # V per rad/s (mechanical), peak phase
    sign = -1.0 if generating else 1.0
    lo, hi = 0.0, 3 * v_max / ke
    for _ in range(60):                           # solve (R i +/- ke w)^2 + (p w L i)^2 = v_max^2
        w = (lo + hi) / 2
        vq = sign * m.r_phase * iq + ke * w
        vd = m.pole_pairs * w * m.l_phase * iq
        if math.hypot(vq, vd) > v_max:
            hi = w
        else:
            lo = w
    return lo * d.r


def reflected_mass(m, d):
    return m.j_rotor / d.r ** 2


def friction_force(m, d, v=0.0):
    return (m.drag_static + m.drag_per_rads * abs(v) / d.r) / d.r


def stall_seconds(m, iq, start_c=30.0):
    """Seconds a stalled motor can hold this current before the stator reaches t_max.

    Two-node model (stator -> shell -> still air), windings and iron taken as one lump.  That is
    optimistic for a hard burst from cold, when the copper runs ahead of the iron:
    copper_only_seconds gives the other bound, and the truth lies between the two.
    """
    t_core, t_shell, t = start_c, start_c, 0.0
    c_shell = 1500.0
    dt = 0.5
    while t < 3600 * 3:
        p = copper_loss(m, iq, t_core)
        q_cs = m.g_core_shell * (t_core - t_shell)
        q_sa = m.g_shell_air * (t_shell - start_c)
        t_core += (p - q_cs) * dt / m.c_core
        t_shell += (q_cs - q_sa) * dt / c_shell
        t += dt
        if t_core >= m.t_max:
            return t
    return float("inf")


def copper_only_seconds(m, iq, start_c=30.0):
    """Adiabatic copper: a lower bound for how long a hard burst may last."""
    p = copper_loss(m, iq, (start_c + m.t_max) / 2)
    return m.c_copper * (m.t_max - start_c) / p if p > 0 else float("inf")


def continuous_current(m, ambient_c=30.0):
    """Phase current the stalled motor can hold indefinitely in still air (stator at t_max)."""
    g = 1.0 / (1.0 / m.g_core_shell + 1.0 / m.g_shell_air)
    return math.sqrt(g * (m.t_max - ambient_c) / (1.5 * m.r_hot(m.t_max)))


HUMAN_PEAK_WATTS = 1000.0      # mechanical power of a strong user in an explosive pull


def worst_regen(m, d, forces_lbf=(25, 50, 75, 100, 150, 200, 250), v_cap=2.5):
    """Largest regenerated power over pulls a person can produce: (watts, lbf, m/s)."""
    best = (0.0, 0, 0.0)
    for lbf in forces_lbf:
        v = min(v_cap, HUMAN_PEAK_WATTS / (lbf * LBF))
        best = max(best, (regen_power(m, d, lbf * LBF, v), lbf, v))
    return best


def regen_power(m, d, force_n, v):
    """Electrical power pushed back to the bus while the user pulls the cable out at v (W, >= 0)."""
    iq = current_for_force(m, d, force_n)
    w = v / d.r
    p_drag = (m.drag_static + m.drag_per_rads * w) * w
    return max(0.0, force_n * v - copper_loss(m, iq, 60.0) - p_drag)


def supply_power(m, d, force_n, v):
    """Power drawn from the supply while the motor winds the cable in at v against force_n (W)."""
    iq = current_for_force(m, d, force_n)
    w = v / d.r
    p_drag = (m.drag_static + m.drag_per_rads * w) * w
    return force_n * v + copper_loss(m, iq, 60.0) + p_drag


def wind_in_speed(m, drv, d, force_n, watts):
    """Fastest the motor can wind the cable in against force_n on a supply of ``watts`` (m/s)."""
    iq = current_for_force(m, d, force_n)
    spare = watts - copper_loss(m, iq, 60.0) - inverter_loss(drv, iq)
    if spare <= 0:
        return 0.0
    lo, hi = 0.0, base_speed(m, drv, d, iq)
    for _ in range(50):
        v = (lo + hi) / 2
        w = v / d.r
        if force_n * v + (m.drag_static + m.drag_per_rads * w) * w > spare:
            hi = v
        else:
            lo = v
    return lo


def inverter_loss(drv, iq_peak):
    """Rough conduction + switching loss of the three half-bridges at a sinusoidal phase current."""
    i_rms = iq_peak / math.sqrt(2)
    cond = 3 * i_rms ** 2 * drv.rds_on_hot
    sw = 3 * 0.5 * drv.v_bus * (2 / math.pi * iq_peak) * 200e-9 * drv.f_pwm
    return cond + sw


def current_lsb(drv):
    return drv.v_adc / (2 ** drv.adc_bits) / (drv.shunt * drv.csa_gain)


def current_range(drv):
    return (drv.v_adc / 2 - 0.25) / (drv.shunt * drv.csa_gain)


def cord_cycles(d, force_n):
    """Bend-over-sheave cycles to failure from Marlow's fit for 12-strand Dyneema (very approximate)."""
    life_factor = (d.cord_break / force_n) * (d.diameter / d.cord)
    return (life_factor / 1.2887) ** (1 / 0.6188)


def report(m=Motor(), drv=Drive(), diameters=(0.070, 0.080, 0.090, 0.100)):
    out = []
    w = out.append
    w("# Sizing report\n")
    w("Motor: %s  " % m.name)
    w("Kv %.1f rpm/V -> flux linkage %.1f mWb, torque constant %.3f N·m/A (peak phase amp)  " % (
        m.kv_rpm_per_v, m.flux * 1e3, m.kt))
    w("R %.0f mΩ/phase, L %.0f µH/phase, %d pole pairs, rotor inertia %.3f kg·m², drag %.1f N·m\n" % (
        m.r_phase * 1e3, m.l_phase * 1e6, m.pole_pairs, m.j_rotor, m.drag_static))
    w("Drive: %.0f V bus, %.0f A peak phase current, supply %.0f W (%.0f W for 5 s)\n" % (
        drv.v_bus, drv.i_max, drv.psu_watts, drv.psu_peak_watts))
    f250 = 250 * LBF
    w("## Drum diameter trade-off (%.0f mm cord)\n" % (Drum().cord * 1e3))
    w("| drum | lever arm | force at %.0f A | current for 250 lbf | copper loss at 250 lbf | 250 lbf hold from cold "
      "| force held indefinitely | no-load speed | speed at 250 lbf (winding in) | apparent mass | drag force |"
      % drv.i_max)
    w("|---|---|---|---|---|---|---|---|---|---|---|")
    for dia in diameters:
        d = Drum(dia)
        iq = current_for_force(m, d, f250)
        w("| %.0f mm | %.1f mm | %.0f lbf | %.0f A | %.0f W | %s to %s | %.0f lbf | %.2f m/s | %.2f m/s "
          "| %.0f kg (%.0f lb) | %.1f lbf |" % (
              dia * 1e3, d.r * 1e3, drv.i_max * m.kt / d.r / LBF, iq, copper_loss(m, iq, 60),
              _dur(copper_only_seconds(m, iq)), _dur(stall_seconds(m, iq)),
              continuous_current(m) * m.kt / d.r / LBF, base_speed(m, drv, d),
              base_speed(m, drv, d, iq), reflected_mass(m, d), reflected_mass(m, d) * 2.2046,
              friction_force(m, d) / LBF))
    w("\nHold times run from the copper heating alone (worst case) to copper and stator iron heating together.")
    d = Drum()
    w("\n## Force table for a %.0f mm drum\n" % (d.diameter * 1e3))
    w("| force | torque | phase current | copper loss (60 °C) | inverter loss | stall hold time | "
      "max pull-out speed | regen at 1 m/s | wind-in speed on %.0f W | wind-in speed on %.0f W (5 s) |" % (
          drv.psu_watts, drv.psu_peak_watts))
    w("|---|---|---|---|---|---|---|---|---|---|")
    for lbf in (10, 25, 50, 100, 150, 200, 250):
        f = lbf * LBF
        iq = current_for_force(m, d, f)
        w("| %d lbf | %.1f N·m | %.1f A | %.0f W | %.1f W | %s | %.2f m/s | %.0f W | %.2f m/s | %.2f m/s |" % (
            lbf, f * d.r, iq, copper_loss(m, iq, 60), inverter_loss(drv, iq), _dur(stall_seconds(m, iq)),
            base_speed(m, drv, d, iq, generating=True), regen_power(m, d, f, 1.0),
            wind_in_speed(m, drv, d, f, drv.psu_watts), wind_in_speed(m, drv, d, f, drv.psu_peak_watts)))
    w("\nPull-out is the stroke where the user does the work (the motor generates); winding in is the "
      "return stroke, where the supply does.")
    w("\n## Electronics\n")
    w("- Current sense: %.0f mA per ADC count, linear to ±%.0f A (1 mΩ shunt, gain %g)  " % (
        current_lsb(drv) * 1e3, current_range(drv), drv.csa_gain))
    w("- That is %.2f lbf of cable force per count on the %.0f mm drum  " % (
        current_lsb(drv) * m.kt / d.r / LBF, d.diameter * 1e3))
    p_regen, lbf_regen, v_regen = worst_regen(m, d)
    w("- Brake resistor %.1f Ω: %.0f W while on (%.1f A).  The most a %.0f W pull returns to the bus is "
      "%.0f W (%d lbf at %.1f m/s)  " % (
          drv.brake_ohms, drv.v_brake_on ** 2 / drv.brake_ohms, drv.v_brake_on / drv.brake_ohms,
          HUMAN_PEAK_WATTS, p_regen, lbf_regen, v_regen))
    w("- Electrical frequency at 2 m/s: %.0f Hz (PWM %.0f kHz)  " % (
        m.pole_pairs * 2.0 / d.r / (2 * math.pi), drv.f_pwm / 1e3))
    w("- Cord life (%.0f mm 12-strand Dyneema, %.1f kN minimum strength, safety factor %.0f at 250 lbf; "
      "drum bends only): about %.0f reps at 250 lbf, %.0f at 125 lbf, %.0f at 60 lbf" % (
          d.cord * 1e3, d.cord_break / 1e3, d.cord_break / f250, cord_cycles(d, f250), cord_cycles(d, 125 * LBF),
          cord_cycles(d, 60 * LBF)))
    return "\n".join(out) + "\n"


def _dur(s):
    if s == float("inf"):
        return "continuous"
    if s >= 120:
        return "%.0f min" % (s / 60)
    return "%.0f s" % s


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--drum", type=float, help="drum diameter in mm (default: a comparison of four)")
    ap.add_argument("--kv", type=float, help="motor Kv in rpm/V")
    ap.add_argument("--r-phase", type=float, help="phase resistance in ohms")
    ap.add_argument("--v-bus", type=float, help="bus voltage")
    a = ap.parse_args()
    motor, drive = Motor(), Drive()
    if a.kv:
        motor = replace(motor, kv_rpm_per_v=a.kv)
    if a.r_phase:
        motor = replace(motor, r_phase=a.r_phase)
    if a.v_bus:
        drive = replace(drive, v_bus=a.v_bus)
    print(report(motor, drive, (a.drum / 1e3,) if a.drum else (0.070, 0.080, 0.090, 0.100)))
