"""The sizing model: internal consistency of the physics, and the claims the design rests on."""
import math

import pytest

import sizing
from sizing import LBF, Drive, Drum, Motor

M, DRV, D = Motor(), Drive(), Drum()
F250 = 250 * LBF


def test_torque_constant_and_back_emf_describe_the_same_machine():
    # mechanical power = electrical power of the three phases: T w = 1.5 e i, so Kt = 1.5 * (volts per rad/s)
    ke = M.pole_pairs * M.flux
    assert M.kt == pytest.approx(1.5 * ke)
    # the back-EMF at the listing's no-load speed is the phase voltage a 48 V inverter can make
    w_noload = M.kv_rpm_per_v * 48.0 * 2 * math.pi / 60
    assert ke * w_noload == pytest.approx(48.0 / math.sqrt(3), rel=1e-6)


def test_no_load_speed_follows_from_kv():
    v = sizing.base_speed(M, DRV, D)
    rpm = v / D.r * 60 / (2 * math.pi)
    assert rpm == pytest.approx(M.kv_rpm_per_v * DRV.v_bus * DRV.max_modulation, rel=1e-3)


def test_force_scales_inversely_with_lever_arm():
    small, large = Drum(0.070), Drum(0.100)
    ratio = sizing.current_for_force(M, large, F250) / sizing.current_for_force(M, small, F250)
    assert ratio == pytest.approx(large.r / small.r)


@pytest.mark.parametrize("mm", [70, 80, 90])
def test_250_lbf_is_inside_the_drive_and_below_saturation(mm):
    d = Drum(mm / 1000)
    iq = sizing.current_for_force(M, d, F250)
    assert iq < DRV.i_max
    assert iq < sizing.current_range(DRV)            # the amplifiers still read it
    assert F250 * d.r < M.sat_torque                 # torque per amp is still linear there


def test_heavy_lifts_are_slow_enough_and_light_ones_fast_enough():
    # near-maximal lifts move below 0.5 m/s; light explosive pulls reach about 2 m/s
    assert sizing.base_speed(M, DRV, D, sizing.current_for_force(M, D, F250)) > 1.0
    assert sizing.base_speed(M, DRV, D, sizing.current_for_force(M, D, 25 * LBF), generating=True) > 2.0


def test_generating_extends_the_speed_range():
    iq = sizing.current_for_force(M, D, 150 * LBF)
    assert sizing.base_speed(M, DRV, D, iq, generating=True) > sizing.base_speed(M, DRV, D, iq)


def test_brake_resistor_absorbs_the_hardest_pull():
    watts, lbf, v = sizing.worst_regen(M, D)
    assert watts < DRV.v_brake_on ** 2 / DRV.brake_ohms
    assert watts > 0.5 * sizing.HUMAN_PEAK_WATTS     # i.e. the resistor is needed, not decoration


def test_energy_balance_between_strokes():
    # what the supply gives winding in, minus what comes back pulling out, is twice the losses
    f, v = 100 * LBF, 0.8
    iq = sizing.current_for_force(M, D, f)
    w = v / D.r
    losses = sizing.copper_loss(M, iq, 60.0) + (M.drag_static + M.drag_per_rads * w) * w
    assert sizing.supply_power(M, D, f, v) - sizing.regen_power(M, D, f, v) == pytest.approx(2 * losses)


def test_supply_limits_the_return_stroke_at_full_force():
    cont = sizing.wind_in_speed(M, DRV, D, F250, DRV.psu_watts)
    peak = sizing.wind_in_speed(M, DRV, D, F250, DRV.psu_peak_watts)
    assert 0 < cont < 0.3 < peak                     # holding 250 lbf fits in 600 W; a brisk return needs the peak rating
    # at half the force the continuous rating is enough for a normal tempo
    assert sizing.wind_in_speed(M, DRV, D, 125 * LBF, DRV.psu_watts) > 0.7


def test_hold_time_bounds_are_ordered_and_continuous_force_is_real():
    iq = sizing.current_for_force(M, D, F250)
    assert sizing.copper_only_seconds(M, iq) < sizing.stall_seconds(M, iq)
    i_cont = sizing.continuous_current(M)
    assert sizing.stall_seconds(M, 0.95 * i_cont) == float("inf")
    assert sizing.stall_seconds(M, 1.3 * i_cont) < float("inf")


def test_force_resolution_is_fine_enough_to_matter():
    lbf_per_count = sizing.current_lsb(DRV) * M.kt / D.r / LBF
    assert lbf_per_count < 0.5


def test_reflected_mass_matches_energy():
    # kinetic energy of the rotor equals that of the apparent mass moving at cable speed
    v = 1.3
    assert 0.5 * M.j_rotor * (v / D.r) ** 2 == pytest.approx(0.5 * sizing.reflected_mass(M, D) * v ** 2)


def test_report_runs_and_names_every_drum():
    text = sizing.report()
    for mm in (70, 80, 90, 100):
        assert "| %d mm |" % mm in text
