"""Force feedback from a scale: the model (model/scale_loop.py), the script (firmware/lisp/cable.lisp)
and the relay's packet formats (tools/scale_relay.py).

The script is run in the LispBM interpreter that the VESC firmware carries, with stand-ins for the
motor, and compared step by step with the model.  Those tests are skipped until `make lispbm` has
built the interpreter.  Nothing here needs Bluetooth or hardware."""
import math
import os
import re
import shutil
import struct
import subprocess
import sys
from dataclasses import replace

import pytest

import scale_loop as M

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import scale_calibration as C  # noqa: E402
import scale_relay as R  # noqa: E402

START = "; ---- start"
PRELUDE = """
(def sim-dist 0.0) (def sim-speed 0.0) (def sim-current 0.0) (def sim-fault 0) (def sim-now 1.0)
(def sent 0) (def steps 0)
(defun get-dist () sim-dist)
(defun get-speed () sim-speed)
(defun set-current (i) { (def sim-current i) (def steps (+ steps 1)) })
(defun get-fault () sim-fault)
(defun get-iq () sim-current)
(defun get-vin () 48.5)
(defun get-temp-fet () 31.0)
(defun get-temp-mot () 42.0)
(defun send-data (b) (def sent (+ sent 1)))
(defun event-enable (e) t)
"""
# after the script: the tests' own clock, and helpers that drive it one step at a time
HARNESS = """
(defun now () sim-now)
(defun age (t0) (- sim-now t0))
(defun packet (bytes) {
    (var b (bufcreate (length bytes)))
    (var i 0)
    (loopwhile (< i (length bytes)) { (bufset-u8 b i (ix bytes i)) (setq i (+ i 1)) })
    b
})
(defun step (x v dt) {
    (def sim-dist (- home x))
    (def sim-speed (- 0.0 v))
    (def sim-now (+ sim-now dt))
    (control-step dt)
    (print (list 'row sim-current trim))
})
"""


@pytest.fixture(scope="module")
def script(root):
    return open(os.path.join(root, "firmware", "lisp", "cable.lisp")).read()


@pytest.fixture(scope="module")
def lbm(root, tmp_path_factory):
    """Run a LispBM program made of the stand-ins, the script's definitions and the given lines."""
    repl = os.environ.get("LISPBM_REPL") or os.path.join(root, ".tools", "lispbm", "repl")
    if not os.path.exists(repl):
        pytest.skip("the LispBM interpreter is not built (run: make lispbm)")
    folder = tmp_path_factory.mktemp("lbm")
    count = [0]
    unbuffered = [shutil.which("stdbuf"), "-o0"] if shutil.which("stdbuf") else []

    def run(program: str, timeout: float = 60.0, expect_running: bool = False) -> str:
        count[0] += 1
        path = folder / f"p{count[0]}.lisp"
        path.write_text(program)
        if expect_running and not unbuffered:
            pytest.skip("needs stdbuf, to see what a program that never ends has printed")
        try:
            got = subprocess.run(unbuffered + [repl, "-H", "200000", f"--src={path}", "--terminate"], capture_output=True, text=True, timeout=timeout,
                                 stdin=subprocess.DEVNULL)
            out = got.stdout + got.stderr
        except subprocess.TimeoutExpired as err:
            if not expect_running:
                raise
            out = (err.stdout or b"").decode() + (err.stderr or b"").decode()
        assert "rror" not in out, out[-2000:]
        return out

    return run


def definitions(script: str) -> str:
    """Everything above the start line, with the model's motor: kt and drag-n are the owner's to change."""
    assert script.count(START) == 1
    s = M.Script()
    return script.split(START)[0] + f"\n(def kt {s.kt})\n(def drag-n {s.drag_n})\n"


def numbers(line: str) -> list[float]:
    return [float(v) for v in re.findall(r"-?\d+\.\d+(?:e[-+]?\d+)?(?=f32|f64)|(?<![\w.])-?\d+(?![\w.])", line)]


def rows(out: str, tag: str) -> list[list[float]]:
    return [numbers(line) for line in out.splitlines() if line.startswith(f"({tag} ")]


def lisp_bytes(data: bytes) -> str:
    return "(list " + " ".join(str(b) for b in data) + ")"


def payload(packet: bytes) -> bytes:
    """What the script's event handler is given for a packet from the relay."""
    reader = R.PacketReader()
    (body,) = reader.feed(packet)
    assert body[0] == R.COMM_CUSTOM_APP_DATA
    return body[1:]


# ---------------------------------------------------------------------------------------------
# the script's numbers are the model's
def test_script_settings_match_the_model(script):
    found = {name: float(value) for name, value in re.findall(r"^\(def ([\w-]+) (-?[\d.]+)\)", script, flags=re.M)}
    k, s = M.Trim(), M.Script()
    assert (found["trim-ki"], found["trim-max"], found["trim-gate"], found["trim-f-min"], found["trim-v-max"]) == (k.ki, k.max, k.gate, k.f_min, k.v_max)
    assert (found["scale-timeout"], found["scale-decay"]) == (k.timeout, k.decay)
    assert (found["drum-r"], found["f-max"], found["f-idle"]) == (s.drum_r, s.f_max, s.f_idle)
    assert (found["v-in-max"], found["v-band"], found["v-eps"], found["soft-zone"], found["x-max"]) == (
        s.v_in_max, s.v_band, s.v_eps, s.soft_zone, s.x_max)
    assert 0.2 <= found["kt"] <= 2.5 and 0.0 <= found["drag-n"] <= 60.0                # measured on each machine, so only plausible
    assert found["trim-on"] == 1 and found["armed"] == 0 and found["f-set"] == 0.0     # it starts released, with the scale allowed


# ---------------------------------------------------------------------------------------------
# the correction, one step at a time
def test_correction_moves_towards_the_reading():
    k = M.Trim()
    low = M.trim_step(0.0, 400.0, 380.0, True, 0.0, False, 0.002, k)      # the scale reads 5 % low
    assert low == pytest.approx(k.ki * 0.002 * 0.05) and low > 0
    assert M.trim_step(0.0, 400.0, 420.0, True, 0.0, False, 0.002, k) == pytest.approx(-low)
    # left alone it settles where the reading equals the setting: a motor that gives 90 %
    trim = 0.0
    for _ in range(2000):
        trim = M.trim_step(trim, 400.0, 400.0 * 0.9 * (1 + trim), True, 0.0, False, 0.002, k)
    assert 0.9 * (1 + trim) == pytest.approx(1.0, abs=1e-3)


def test_clamp_never_passes_on_what_is_not_a_number():
    assert M.clamp(float("nan"), 2.0, 7.0) == 2.0
    assert [M.clamp(v, 2.0, 7.0) for v in (-math.inf, 1.0, 2.0, 5.5, 7.0, 9.0, math.inf)] == [2.0, 2.0, 2.0, 5.5, 7.0, 7.0, 7.0]


def test_correction_is_limited():
    k = M.Trim()
    trim = 0.0
    for _ in range(100000):
        trim = M.trim_step(trim, 400.0, 250.0, True, 0.0, False, 0.002, k)    # believable, but far out
    assert trim == pytest.approx(k.max)
    assert M.control_step(k.max, 1112.0, 1.0, 0.0, 0.0, False, 0.002)[0] == pytest.approx(1112.0 * 0.0415 / 0.795)   # and never past f-max


def test_correction_holds_when_it_should_not_move():
    k = M.Trim()
    args = dict(dt=0.002, k=k)
    assert M.trim_step(0.07, 400.0, 380.0, True, k.v_max + 0.01, False, **args) == 0.07        # cord moving fast
    assert M.trim_step(0.07, 400.0, 380.0, True, 0.0, True, **args) == 0.07                    # reel-in limit or end stop
    assert M.trim_step(0.07, k.f_min - 1.0, 20.0, True, 0.0, False, **args) == 0.07            # too little force to trust
    assert M.trim_step(0.07, 400.0, 0.0, True, 0.0, False, **args) == 0.07                     # scale not in the cord
    assert M.trim_step(0.07, 400.0, 400.0 * 2.2, True, 0.0, False, **args) == 0.07             # pounds taken for kilograms
    assert M.trim_step(0.07, 400.0, 380.0, True, 0.0, False, on=False, **args) < 0.07          # switched off: fades


def test_correction_fades_without_readings():
    k = M.Trim()
    trim, t = 0.1, 0.0
    while t < k.decay:
        trim = M.trim_step(trim, 400.0, 0.0, False, 0.0, False, 0.002, k)
        t += 0.002
    assert trim == pytest.approx(0.1 / math.e, rel=0.01)


def test_control_step_without_a_scale_is_the_old_script():
    s = M.Script()
    # out of the soft zone, pulling out slowly: the setting less the drag, as current
    amps, trim, f = M.control_step(0.0, 300.0, 0.5, 0.1, 0.0, False, 0.002)
    assert trim == 0.0 and f == 300.0
    assert amps == pytest.approx((300.0 - s.drag_n) * s.drum_r / s.kt)
    # parked: the idle force
    assert M.control_step(0.0, 300.0, 0.0, 0.0, 0.0, False, 0.002)[2] == s.f_idle
    # half way into the soft zone: half the setting
    assert M.control_step(0.0, 300.0, s.soft_zone / 2, 0.0, 0.0, False, 0.002)[2] == pytest.approx(150.0)
    # reeling in too fast: nothing
    assert M.control_step(0.0, 300.0, 0.5, -(s.v_in_max + s.v_band), 0.0, False, 0.002)[0] == 0.0


# ---------------------------------------------------------------------------------------------
# what it does to a hold
def test_hall_error_is_what_the_readme_says():
    assert M.hall_step() * 1000 == pytest.approx(1.89, abs=0.01)
    factors = [M.hall_factor(i * M.hall_step() / 200, 0.0) for i in range(200)]
    assert min(factors) == pytest.approx(math.cos(math.radians(30)), abs=1e-3) and max(factors) == pytest.approx(1.0, abs=1e-3)
    assert M.hall_factor(0.0003, 0.2) == 1.0                                  # interpolated once the cord moves


def test_scale_makes_the_average_of_a_hold_right():
    lo, hi, worst = M.worst_hold(False)
    assert lo < -0.04 and worst > 0.10                                        # without: several percent, depending on where it lands
    still = replace(M.Plant(), drift=0.0, tremor=0.0)
    lo_still, hi_still, _ = M.worst_hold(False, plant=still)
    assert lo_still < -0.10 and hi_still > 0.02
    for delay in (0.02, 0.05, 0.10, 0.15):
        lo, hi, worst = M.worst_hold(True, delay)
        assert -0.005 < lo and hi < 0.005, delay                              # with: within half a percent, wherever it lands
        assert worst < 0.08, delay                                            # though not from moment to moment


def test_a_still_hand_gets_the_setting_quickly():
    still = replace(M.Plant(), drift=0.0, tremor=0.0)
    for land in (0.0, 0.3, 0.6, 0.9):
        r = M.simulate(land=land, plant=still)
        assert r.settled() is not None and r.settled() < 0.5
        assert r.worst() < 0.002


def test_scale_takes_out_calibration_and_pulley_errors():
    plant = replace(M.Plant(), kt_error=-0.06, drag=22.0, pulley_loss=0.05, drift=0.0, tremor=0.0)
    without = M.simulate(plant=plant, scale=False, land=0.5)
    with_scale = M.simulate(plant=plant, land=0.5)
    assert abs(without.mean()) > 0.01 and abs(with_scale.mean()) < 0.002
    # the scale's own error is all that is left
    off = M.simulate(plant=replace(plant, scale_error=0.02), land=0.5)
    assert off.mean() == pytest.approx(-0.02, abs=0.003)


def test_delay_margins():
    k = M.Trim()
    assert M.phase_margin(0.10, k) > 60 and M.phase_margin(0.15, k) > 45
    assert M.phase_margin(math.pi / (2 * k.ki), k) == pytest.approx(0.0, abs=1e-9)
    # and the simulation agrees: late readings ring, very late ones grow
    still = replace(M.Plant(), drift=0.0, tremor=0.0)
    ok = M.simulate(plant=replace(still, scale_delay=0.15), land=0.25)
    late = M.simulate(plant=replace(still, scale_delay=0.40), land=0.25, hold=20.0)
    assert ok.worst() < 0.01
    swing = [abs(t) for t in late.trim[-2000:]]
    assert max(swing) > 0.1                                                   # hunting, held only by the limits


def test_losing_the_scale_is_gentle():
    still = replace(M.Plant(), drift=0.0, tremor=0.0)
    r = M.simulate(plant=still, land=0.6, stops_at=5.0, hold=10.0)      # lands near the edge of a Hall step
    k = M.Trim()
    i5 = r.t.index(next(t for t in r.t if t >= 5.0))
    assert abs(r.trim[i5]) > 0.05                                             # it was correcting
    assert abs(r.trim[-1]) < 0.2 * abs(r.trim[i5])                            # and has let go by the end
    jumps = [abs(b - a) for a, b in zip(r.handle[i5:], r.handle[i5 + 1:])]
    assert max(jumps) < 0.002 * r.wanted[-1]                                  # without a jolt
    # the last reading arrives 50 ms late and counts for a quarter of a second; after that the
    # correction shrinks by 1/e every `decay` seconds
    at = lambda t0: r.trim[r.t.index(next(t for t in r.t if t >= t0))]        # noqa: E731
    assert at(5.0 + 0.05 + k.timeout - 0.02) == pytest.approx(r.trim[i5], rel=0.02)
    assert at(7.5) / at(5.5) == pytest.approx(math.exp(-2.0 / k.decay), rel=0.01)


def test_report_runs():
    text = M.report()
    assert "| No scale |" in text and "Phase margin" in text


# ---------------------------------------------------------------------------------------------
# the relay's packets
def test_vesc_packet_format():
    assert R.crc16(b"123456789") == 0x31C3                                    # the standard check value of CRC-16/XMODEM
    pkt = R.vesc_packet(b"\x24\x03")
    assert pkt[:2] == b"\x02\x02" and pkt[-1] == 3 and len(pkt) == 2 + 2 + 3
    assert struct.unpack(">H", pkt[-3:-1])[0] == R.crc16(b"\x24\x03")
    assert R.cmd_home() == R.vesc_packet(bytes([36, 3]))
    assert payload(R.cmd_force(196.2)) == b"\x01" + struct.pack(">f", 196.2)
    assert payload(R.cmd_arm(True)) == b"\x02\x01" and payload(R.cmd_arm(False)) == b"\x02\x00"
    assert payload(R.cmd_scale_reading(441.3)) == b"\x04" + struct.pack(">f", 441.3)
    assert payload(R.cmd_soft_zone(0.015)) == b"\x05" + struct.pack(">f", 0.015)
    assert payload(R.cmd_feedback(False)) == b"\x06\x00"
    with pytest.raises(ValueError):
        R.vesc_packet(b"")


def test_packet_reader_survives_noise_and_splits():
    a, b = R.cmd_force(100.0), R.cmd_arm(True)
    stream = b"\x00\x7f" + a + b"\x02\x05\x01" + b            # junk, a packet, a false start, a packet
    reader = R.PacketReader()
    got = []
    for i in range(0, len(stream), 3):                         # as Bluetooth delivers it: in pieces
        got += reader.feed(stream[i:i + 3])
    assert got == [bytes([36]) + payload(a), bytes([36]) + payload(b)]
    bad = bytearray(a)
    bad[4] ^= 0xFF
    assert R.PacketReader().feed(bytes(bad)) == []             # a damaged packet is dropped


def test_scale_notifications():
    one = bytes([1, 8]) + struct.pack("<fI", 45.25, 1_500_000)
    assert R.parse_scale(one) == [(pytest.approx(45.25), pytest.approx(1.5))]
    # hangman always sends a 12-byte value field; only `length` bytes of it count
    assert R.parse_scale(one + b"\x00\x00\x00\x00") == [(pytest.approx(45.25), pytest.approx(1.5))]
    several = bytes([1, 24]) + b"".join(struct.pack("<fI", 10.0 + i, 12500 * i) for i in range(3))
    assert [kg for kg, _ in R.parse_scale(several)] == pytest.approx([10.0, 11.0, 12.0])
    assert R.parse_scale(bytes([0, 4]) + struct.pack("<I", 3700)) == []        # a battery reading, not a weight
    assert R.parse_scale(b"") == [] and R.parse_scale(b"\x01") == []
    assert R.parse_scale(bytes([1, 8]) + struct.pack("<fI", math.nan, 0)) == []     # not a number: dropped here
    assert R.parse_scale(bytes([1, 8]) + struct.pack("<fI", math.inf, 0)) == []
    assert (R.SCALE_START, R.SCALE_STOP) == (b"\x65", b"\x66")


def test_typed_commands():
    assert R.parse_force("20kg") == pytest.approx(20 * 9.80665) and R.parse_force("44 lb") == pytest.approx(44 * 4.4482216)
    assert R.parse_force("196") == 196.0 and R.parse_force("196N") == 196.0
    assert R.command("f 20kg") == ([R.cmd_force(20 * 9.80665)], False)
    assert R.command("arm") == ([R.cmd_arm(True)], False) and R.command("disarm") == ([R.cmd_arm(False)], False)
    assert R.command("zone 15") == ([R.cmd_soft_zone(0.015)], False)
    assert R.command("scale off") == ([R.cmd_feedback(False)], False)
    assert R.command("tare") == ([], True) and R.command("") == ([], False)
    for bad in ("f 300kg", "f -1", "f nan", "f inf", "zone 2", "zone nan", "go", "f"):
        with pytest.raises(ValueError):
            R.command(bad)
    t = R.Throttle(0.02)
    assert [t.ready(x) for x in (0.0, 0.01, 0.021, 0.03, 0.045)] == [True, False, True, False, True]


def test_telemetry_decodes():
    body = struct.pack(">9f", 441.3, 438.0, 0.081, 0.0, 48.5, 31.0, 42.0, 440.9, 0.034)
    tel = R.parse_telemetry(bytes([36]) + body)
    assert tel["f_set"] == pytest.approx(441.3) and tel["trim"] == pytest.approx(0.034) and tel["f_scale"] == pytest.approx(440.9)
    assert R.parse_telemetry(bytes([36]) + body[:28])["t_motor"] == pytest.approx(42.0)    # the script before the scale was added
    assert R.parse_telemetry(bytes([4]) + body) is None and R.parse_telemetry(b"") is None
    line = R.status({"kg": 45.0, "when": 10.0, "count": 1, "telemetry": tel}, 10.1)
    assert "45.00 kg" in line and "+3.4 %" in line


# ---------------------------------------------------------------------------------------------
# the script itself, in the firmware's interpreter
def test_script_loads_and_starts(lbm, script):
    """The whole file, start-up lines included: both loops run and nothing complains."""
    watcher = "(spawn (fn () { (sleep 0.7) (print (list 'ran steps sent armed)) }))\n"
    out = lbm(PRELUDE + watcher + script, timeout=2.5, expect_running=True)
    (ran,) = rows(out, "ran")
    steps, sent, armed = ran
    assert steps > 150 and sent >= 10 and armed == 0           # about 500 and 20 a second


def test_script_obeys_the_relays_packets(lbm, script):
    cmds = [R.cmd_force(196.2), R.cmd_arm(True), R.cmd_scale_reading(441.3), R.cmd_soft_zone(0.015), R.cmd_feedback(False)]
    program = PRELUDE + definitions(script) + HARNESS
    program += "(def sim-dist 0.25)\n"
    for c in cmds + [R.cmd_home()]:
        program += f"(proc-data (packet {lisp_bytes(payload(c))}))\n"
    program += "(print (list 'state f-set armed f-meas soft-zone trim-on home have-meas (age t-meas)))\n"
    # too much force is cut to f-max, the zone to its limits; short or unknown packets change nothing
    program += f"(proc-data (packet {lisp_bytes(payload(R.to_script(bytes([1]) + struct.pack('>f', 5000.0))))}))\n"
    program += f"(proc-data (packet {lisp_bytes(payload(R.to_script(bytes([5]) + struct.pack('>f', 0.0))))}))\n"
    for junk in (b"\x01", b"\x02", b"\x04\x00\x00", b"\x09\x01\x02\x03\x04"):
        program += f"(proc-data (packet {lisp_bytes(junk)}))\n"
    program += "(print (list 'after f-set armed soft-zone trim-on))\n"
    # a number that is not one (infinite, or not a number at all) changes nothing either
    for cmd in (1, 4, 5):
        for bits in (0x7F800000, 0xFF800000, 0x7FC00000, 0x7F7FFFFF):
            program += f"(proc-data (packet {lisp_bytes(bytes([cmd]) + struct.pack('>I', bits))}))\n"
    program += "(print (list 'bad f-set f-meas soft-zone))\n"
    program += "(print (list 'clamped (clamp (bufget-f32 (packet (list 127 192 0 0)) 0) 2.0 7.0) (clamp 1.0 2.0 7.0) (clamp 2.0 2.0 7.0) (clamp 5.5 2.0 7.0) (clamp 7.0 2.0 7.0) (clamp 9.0 2.0 7.0)))\n"
    # and through the event handler, the way the firmware delivers them
    program += "(def h (spawn event-handler))\n"
    program += f"(send h (cons 'event-data-rx (packet {lisp_bytes(payload(R.cmd_force(88.5)))})))\n(sleep 0.2)\n(print (list 'event f-set))\n"
    out = lbm(program)
    (state,), (after,), (event,) = rows(out, "state"), rows(out, "after"), rows(out, "event")
    (bad,), (clamped,) = rows(out, "bad"), rows(out, "clamped")
    assert state == pytest.approx([196.2, 1, 441.3, 0.015, 0, 0.25, 1, 0.0], abs=1e-3)
    assert after == pytest.approx([1112.0, 1, 0.005, 0], abs=1e-4)
    assert bad == pytest.approx([1112.0, 441.3, 0.005], abs=1e-3)
    assert clamped[1:] == pytest.approx([2.0, 2.0, 5.5, 7.0, 7.0])
    assert clamped[0] in (2.0, 7.0)             # not a number: one end or the other, never passed on
    assert event == pytest.approx([88.5])


def test_script_reports_what_the_relay_reads(lbm, script):
    program = PRELUDE + definitions(script) + HARNESS
    program += "(def f-set 441.3) (def trim 0.034) (def sim-dist -0.081) (def sim-current 23.0)\n"
    program += f"(proc-data (packet {lisp_bytes(payload(R.cmd_scale_reading(440.9)))}))\n"
    program += "(telemetry-fill)\n(print (cons 'tel (map (fn (i) (bufget-u8 tx i)) (range 0 52))))\n"
    program += "(def sim-now (+ sim-now 1.0))\n(telemetry-fill)\n(print (list 'stale (bufget-f32 tx 28)))\n"
    out = lbm(program)
    (raw,), (stale,) = rows(out, "tel"), rows(out, "stale")
    tel = R.parse_telemetry(bytes([36]) + bytes(int(v) for v in raw))
    s = M.Script()
    assert tel["f_set"] == pytest.approx(441.3) and tel["cord_out"] == pytest.approx(0.081) and tel["v_in"] == pytest.approx(48.5)
    assert tel["f_est"] == pytest.approx(23.0 * s.kt / s.drum_r, rel=1e-5)
    assert tel["f_scale"] == pytest.approx(440.9) and tel["trim"] == pytest.approx(0.034)
    assert tel["f_motor"] == pytest.approx(23.0 * s.kt / s.drum_r, rel=1e-5) and tel["cal"] == 0.0
    assert tel["kt"] == pytest.approx(s.kt) and tel["drag_n"] == pytest.approx(s.drag_n)
    assert stale == [-1.0]                                    # a reading that is a second old is reported as none


def scenario():
    """A pickup with everything in it: the soft zone, a hold with readings, a fast pull, a pause in
    the readings, an unbelievable reading, the end of the stroke, the reel-in limit."""
    k, s = M.Trim(), replace(M.Script(), x_max=0.1)           # a short stroke, so that the snatch runs past its end
    f_set, dt = 441.3, 0.0021                                 # not a round fraction of the timeout, so that rounding cannot decide a step
    steps = []                                                 # (x, v, reading or None)
    x = 0.0
    for i in range(700):
        if i < 150:
            v = 0.2                                            # out through the soft zone
        elif i < 400:
            v = 0.0005 * math.sin(i / 7.0)                     # held
        elif i < 450:
            v = 0.6                                            # snatched: too fast to correct
        elif i < 600:
            v = 0.0
        elif i < 650:
            v = -2.0                                           # let go: reeled in at the limit
        else:
            v = 0.0
        x += v * dt
        reading = None
        if i % 6 == 0 and not 480 <= i < 640:                  # the scale stops for a while
            reading = 0.93 * f_set * min(1.0, max(x, 0.0) / s.soft_zone) + 3.0 * math.sin(i / 3.0)
            if 300 <= i < 330:
                reading = 2.2 * f_set                          # nonsense for a moment
        steps.append((x, v, reading))
    return f_set, dt, steps, k, s


def test_script_and_model_agree_step_by_step(lbm, script):
    f_set, dt, steps, k, s = scenario()
    program = PRELUDE + definitions(script) + HARNESS
    program += f"(def x-max {s.x_max})\n"
    program += f"(proc-data (packet {lisp_bytes(payload(R.cmd_force(f_set)))}))\n(def home (get-dist))\n"
    for x, v, reading in steps:
        if reading is not None:
            program += f"(proc-data (packet {lisp_bytes(payload(R.cmd_scale_reading(reading)))}))\n"
        program += f"(step {x:.9f} {v:.9f} {dt:.9f})\n"
    got = rows(lbm(program), "row")
    assert len(got) == len(steps)

    f32 = lambda v: struct.unpack(">f", struct.pack(">f", v))[0]   # noqa: E731
    trim, f_meas, t_meas, t = 0.0, 0.0, -1e9, 0.0
    worst = 0.0
    seen_modes = set()
    for (x, v, reading), (amps_l, trim_l) in zip(steps, got):
        if reading is not None:
            f_meas, t_meas = f32(reading), t
        t += dt
        fresh = (t - t_meas) < k.timeout
        before = trim
        amps, trim, f = M.control_step(trim, f32(f_set), x, v, f_meas, fresh, dt, s, k)
        seen_modes.add("moves" if trim != before and fresh else "fades" if trim != before else "holds")
        assert trim_l == pytest.approx(trim, abs=2e-5), (t, x, v)
        assert amps_l == pytest.approx(amps, rel=2e-4, abs=2e-4), (t, x, v)
        worst = max(worst, abs(trim))
    assert seen_modes == {"moves", "fades", "holds"} and worst > 0.03      # the scenario exercised all three
    assert max(x for x, _, _ in steps) > s.x_max                           # and the end of the stroke


def test_script_releases_and_forgets_when_disarmed(lbm, script):
    program = PRELUDE + definitions(script) + HARNESS
    program += "(def trim 0.1) (def armed 0) (def sim-current 5.0)\n"
    # one turn of the loop body, as control-loop runs it
    body = re.search(r"\(defun control-loop \(\)\s*\(loopwhile t \{(.*?)\(sleep 0\.002\)", script, flags=re.S).group(1)
    program += "{" + body + "}\n(print (list 'off sim-current trim armed))\n"
    program += "(def armed 1) (def sim-fault 3) (def trim 0.1)\n{" + body + "}\n(print (list 'fault sim-current trim armed))\n"
    out = lbm(program)
    assert rows(out, "off") == [[0.0, 0.0, 0]]
    assert rows(out, "fault") == [[0.0, 0.0, 0]]               # a fault disarms it, and it stays disarmed


# ---------------------------------------------------------------------------------------------
# the relay's flow, with a pretend Bluetooth (no radio: only that the right bytes go to the right place)
class _Device:
    def __init__(self, name, address, uuids):
        self.name, self.address, self.uuids = name, address, uuids


class _Advert:
    def __init__(self, device):
        self.local_name, self.service_uuids = device.name, device.uuids


class _Client:
    """A pretend scale or controller.  A scale, once started, sends its weight 80 times a second."""

    made = {}

    def __init__(self, device):
        self.device, self.is_connected, self.written, self.callbacks = device, False, [], {}
        self.kg, self.stream = 0.0, None
        _Client.made[device.name] = self

    async def connect(self):
        self.is_connected = True

    async def disconnect(self):
        self.is_connected = False
        if self.stream:
            self.stream.cancel()

    async def start_notify(self, uuid, callback):
        self.callbacks[uuid] = callback

    async def _send_weights(self):
        import asyncio

        while True:
            # hangman's form: one reading, in a value field that is always 12 bytes long
            self.callbacks[R.SCALE_DATA](None, bytearray(bytes([1, 8]) + struct.pack("<fI", self.kg, 0) + bytes(4)))
            await asyncio.sleep(0.0125)

    async def write_gatt_char(self, uuid, data, response=False):
        import asyncio

        assert self.is_connected
        self.written.append((uuid, bytes(data)))
        if uuid == R.SCALE_CONTROL and bytes(data) == R.SCALE_START:
            assert self.stream is None, "hangman refuses to start twice"
            self.stream = asyncio.get_running_loop().create_task(self._send_weights())
        if uuid == R.SCALE_CONTROL and bytes(data) == R.SCALE_STOP and self.stream:
            self.stream.cancel()
            self.stream = None


def _pretend_bleak(monkeypatch, devices):
    import types

    class Scanner:
        @staticmethod
        async def find_device_by_filter(match, timeout=10.0):
            return next((d for d in devices if match(d, _Advert(d))), None)

    fake = types.ModuleType("bleak")
    fake.BleakScanner, fake.BleakClient = Scanner, _Client
    monkeypatch.setitem(sys.modules, "bleak", fake)
    _Client.made = {}


def _args(**kw):
    import argparse

    base = dict(scale=None, vesc=None, scale_only=False, no_scale=False, no_tare=True, rate=50.0)
    base.update(kw)
    return argparse.Namespace(**base)


def test_relay_passes_readings_and_commands(monkeypatch):
    import asyncio

    scale_dev = _Device("Progressor_1234", "11:22", [R.SCALE_SERVICE])
    vesc_dev = _Device("VESC BLE UART", "AA:BB", [R.VESC_SERVICE])
    _pretend_bleak(monkeypatch, [vesc_dev, scale_dev])

    async def typed():
        scale, vesc = _Client.made["Progressor_1234"], _Client.made["VESC BLE UART"]
        for kg in (10.0, 20.0, 45.0):
            scale.kg = kg
            await asyncio.sleep(0.1)
        scale.callbacks[R.SCALE_DATA](None, bytearray(bytes([0, 4]) + struct.pack("<I", 3700)))     # not a weight
        # the controller talks: one telemetry packet, split in two
        tel = R.to_script(struct.pack(">9f", 196.1, 190.0, 0.08, 0.0, 48.0, 30.0, 40.0, 441.3, 0.05))
        vesc.callbacks[R.VESC_TX](None, bytearray(tel[:7]))
        vesc.callbacks[R.VESC_TX](None, bytearray(tel[7:]))
        for line in ("home", "f 20kg", "nonsense", "arm"):
            yield line
            await asyncio.sleep(0.02)
        await asyncio.sleep(0.6)                               # long enough for a status line
        yield "q"

    monkeypatch.setattr(R, "stdin_lines", typed)
    asyncio.run(R.run(_args()))
    scale, vesc = _Client.made["Progressor_1234"], _Client.made["VESC BLE UART"]
    assert [d for u, d in scale.written if u == R.SCALE_CONTROL] == [R.SCALE_START, R.SCALE_STOP]
    sent = [payload(d) for u, d in vesc.written if u == R.VESC_RX]
    readings = [struct.unpack(">f", p[1:])[0] for p in sent if p[0] == 4]
    assert 30 < len(readings) < 70                              # 80 a second arrive for about a second; at most 50 a second are passed on
    kgs = [round(r / R.G0, 3) for r in readings]
    # kilograms became newtons, in order (the pretend scale shows 0 until the first weight is put on)
    assert sorted(set(kgs) - {0.0}) == [10.0, 20.0, 45.0] and kgs == sorted(kgs)
    others = [p for p in sent if p[0] != 4]
    assert others == [b"\x03", b"\x01" + struct.pack(">f", 20 * R.G0), b"\x02\x01", b"\x02\x00"]   # home, force, arm, and the release on q
    assert not scale.is_connected and not vesc.is_connected


def test_relay_zeroes_the_scale_from_its_readings(monkeypatch, capsys):
    """At the start and on "tare": the scale's own zero is taken off, without asking the scale."""
    import asyncio

    _pretend_bleak(monkeypatch, [_Device("Progressor_1", "11:22", [R.SCALE_SERVICE]), _Device("VESC", "AA:BB", [R.VESC_SERVICE])])
    monkeypatch.setattr(R, "ZERO_TIME", 0.2)
    marks = {}

    def sent_so_far():
        return [struct.unpack(">f", payload(d)[1:])[0] / R.G0 for _, d in _Client.made["VESC"].written if payload(d)[0] == 4]

    class Slack(_Client):
        def __init__(self, device):
            super().__init__(device)
            self.kg = 0.37                                      # what the scale shows with nothing on it

    sys.modules["bleak"].BleakClient = Slack

    async def typed():
        scale = _Client.made["Progressor_1"]
        marks["while zeroing"] = len(sent_so_far())             # nothing was passed on during the first zero
        scale.kg = 20.37
        await asyncio.sleep(0.15)
        marks["loaded"] = sent_so_far()[-1]
        scale.kg = 1.37                                         # say a heavier handle now hangs on it
        await asyncio.sleep(0.05)
        yield "tare"
        await asyncio.sleep(0.05)
        scale.kg = 21.37
        await asyncio.sleep(0.15)
        marks["after tare"] = sent_so_far()[-1]
        yield "q"

    monkeypatch.setattr(R, "stdin_lines", typed)
    asyncio.run(R.run(_args(no_tare=False)))
    assert marks["while zeroing"] == 0
    assert marks["loaded"] == pytest.approx(20.0, abs=1e-3) and marks["after tare"] == pytest.approx(20.0, abs=1e-3)
    scale = _Client.made["Progressor_1"]
    assert [d for u, d in scale.written if u == R.SCALE_CONTROL] == [R.SCALE_START, R.SCALE_STOP]     # never its own zeroing command
    out = capsys.readouterr().out
    assert out.count("Zeroing the scale") == 2 and "zero is at +0.37 kg" in out and "zero is at +1.37 kg" in out


def test_relay_leaves_the_force_on_if_it_dies(monkeypatch):
    import asyncio

    _pretend_bleak(monkeypatch, [_Device("Progressor_1", "11:22", [R.SCALE_SERVICE]), _Device("VESC", "AA:BB", [R.VESC_SERVICE])])

    async def typed():
        yield "arm"
        await asyncio.sleep(0.05)
        raise RuntimeError("the radio went away")

    monkeypatch.setattr(R, "stdin_lines", typed)
    with pytest.raises(RuntimeError):
        asyncio.run(R.run(_args()))
    vesc = _Client.made["VESC"]
    commands = [payload(d) for _, d in vesc.written if payload(d)[0] != 4]
    assert commands == [b"\x02\x01"]                                                   # armed, and never told to release


def test_relay_carries_on_without_a_terminal_and_stops_when_a_connection_goes(monkeypatch, capsys):
    import asyncio

    _pretend_bleak(monkeypatch, [_Device("Progressor_1", "11:22", [R.SCALE_SERVICE]), _Device("VESC", "AA:BB", [R.VESC_SERVICE])])

    class Flaky(_Client):
        async def write_gatt_char(self, uuid, data, response=False):
            if self.device.name == "VESC" and len(self.written) >= 12:
                raise ConnectionError("the controller went out of range")
            await super().write_gatt_char(uuid, data, response)

    sys.modules["bleak"].BleakClient = Flaky

    async def typed():
        yield "arm"                                             # and then the terminal closes

    monkeypatch.setattr(R, "stdin_lines", typed)
    with pytest.raises(ConnectionError):
        asyncio.run(R.run(_args()))
    sent = [payload(d) for _, d in _Client.made["VESC"].written]
    assert len(sent) == 12 and sent.count(b"\x02\x01") == 1 and b"\x02\x00" not in sent     # it went on passing readings, and never released
    out = capsys.readouterr().out
    assert "relaying until this program is stopped" in out and "any force is still on" in out
    # from the command line the same ends with a plain message, not a traceback
    monkeypatch.setattr(R, "stdin_lines", typed)
    assert R.main([]) == 1
    assert "ConnectionError: the controller went out of range" in capsys.readouterr().err


def test_relay_without_a_scale_and_without_a_controller(monkeypatch):
    import asyncio

    _pretend_bleak(monkeypatch, [_Device("VESC", "AA:BB", [R.VESC_SERVICE])])

    async def typed():
        for line in ("f 44lb", "tare", "q"):
            yield line
            await asyncio.sleep(0.02)

    monkeypatch.setattr(R, "stdin_lines", typed)
    asyncio.run(R.run(_args(no_scale=True)))
    assert set(_Client.made) == {"VESC"}
    assert [payload(d)[0] for _, d in _Client.made["VESC"].written] == [1, 2]             # the force, then the release
    # with nothing to find it says so and stops
    _pretend_bleak(monkeypatch, [])
    with pytest.raises(SystemExit, match="No scale found"):
        asyncio.run(R.run(_args(scale_only=True)))


# ---------------------------------------------------------------------------------------------
# calibration: the script's part
def test_script_calibration_mode(lbm, script):
    """The plain force while calibrating, and the usual corrections as soon as it ends."""
    s = M.Script()
    fresh = f"(proc-data (packet {lisp_bytes(payload(R.cmd_scale_reading(280.0)))}))\n"

    def send(packet):
        return f"(proc-data (packet {lisp_bytes(payload(packet))}))\n"

    program = PRELUDE + definitions(script) + HARNESS + send(R.cmd_force(300.0)) + send(R.cmd_arm(True))
    program += "(def trim 0.1)\n" + send(R.cmd_calibrating(True))
    states = [(0.5, 0.2), (0.5, -0.2), (0.025, 0.2), (0.5, -1.45), (2.01, 0.2)]     # steady, soft zone, reel-in limit, past the end
    for x, v in states:
        program += fresh + f"(step {x} {v} 0.002)\n"
    program += send(R.cmd_arm(True)) + "(print (list 'ended cal-on armed))\n"
    program += fresh + "(step 0.5 0.2 0.002)\n"                                   # the scale's correction is at work again
    program += send(R.cmd_calibrating(True)) + send(R.cmd_arm(False)) + "(print (list 'ended cal-on armed))\n"
    out = lbm(program)
    got = rows(out, "row")
    for (x, v), (amps, trim) in zip(states, got):
        want, _, _ = M.control_step(0.1, 300.0, x, v, 280.0, True, 0.002, cal=True)
        assert trim == 0.0 and amps == pytest.approx(want, rel=2e-4), (x, v)
    assert got[0][0] == got[1][0] == pytest.approx(300.0 * s.drum_r / s.kt, rel=1e-4)
    want, trim, _ = M.control_step(0.0, 300.0, 0.5, 0.2, 280.0, True, 0.002)
    assert trim > 0 and got[5] == pytest.approx([want, trim], rel=2e-3)
    assert rows(out, "ended") == [[0, 1], [0, 0]]


def test_script_takes_new_constants_only_while_released(lbm, script):
    def send(data):
        return f"(proc-data (packet {lisp_bytes(data)}))\n(print (list 'now kt drag-n))\n"

    program = PRELUDE + definitions(script) + HARNESS
    program += "(def armed 1)\n" + send(payload(R.cmd_constants(0.9, 20.0))) + "(def armed 0)\n" + send(payload(R.cmd_constants(0.71, 18.5)))
    bad = [(0.1, 18.0), (3.0, 18.0), (0.8, -1.0), (0.8, 61.0), (math.nan, 18.0), (0.8, math.nan), (math.inf, 18.0), (0.8, math.inf)]
    for kt, drag in bad:
        program += send(payload(R.cmd_constants(kt, drag)))
    program += send(payload(R.cmd_constants(0.8, 18.0))[:5])                       # cut short
    got = rows(lbm(program), "now")
    s = M.Script()
    assert got[0] == pytest.approx([s.kt, s.drag_n])                               # armed: refused
    assert len(got) == 3 + len(bad)
    for row in got[1:]:
        assert row == pytest.approx([0.71, 18.5])


# ---------------------------------------------------------------------------------------------
# calibration: a pretend machine and hand
class Bench:
    """The model's motor, drag, pulley and scale, and a hand that draws the cord out and lets it in."""

    def __init__(self, plant, seed=1):
        import random

        self.plant, self.s, self.random = plant, M.Script(), random.Random(seed)
        self.t, self.x, self.v, self.late, self.f_set = 0.0, 0.0, 0.0, [], 0.0
        self.cal, self.notes = 1.0, set()                  # and what the guide objected to

    def step(self, target, dt=0.002):
        """Advance to ``t + dt`` with the hand aiming for a speed; returns the motor's force as the script sees it."""
        s, p = self.s, self.plant
        accel = max(-1.0, min(1.0, (target - self.v) / 0.05))
        self.v += accel * dt
        self.x += self.v * dt
        self.t += dt
        amps, _, _ = M.control_step(0.0, self.f_set, self.x, self.v, 0.0, False, dt, s, cal=True)
        true = amps * s.kt * (1 + p.kt_error) / s.drum_r * M.hall_factor(self.x, self.v, s, p)
        way = M.clamp(self.v / s.v_eps, -1.0, 1.0)
        handle = (true + p.drag * way + 20.0 * accel) * (1 + p.pulley_loss * way)          # rotor: 20 kg, not the 17 assumed
        self.late.append((self.t + p.scale_delay, handle + self.random.gauss(0, 0.5)))
        return amps * s.kt / s.drum_r + self.random.gauss(0, 2.0)

    def telemetry(self, f_motor):
        s = self.s
        return {"speed": self.v + self.random.gauss(0, 0.01), "cord_out": self.x, "f_motor": f_motor, "kt": s.kt, "drag_n": s.drag_n, "cal": self.cal}

    def strokes(self, guide, speed=0.28, length=0.6, count=1):
        """Out and back ``count`` times, reporting to the guide 20 times a second."""
        for _ in range(count):
            for way in (1, -1):
                i = 0
                while (self.x < length) if way > 0 else (self.x > 0.002):
                    wobble = 1 + 0.15 * math.sin(3.0 * self.t)
                    f_motor = self.step(way * speed * wobble * (1.0 if way > 0 else min(1.0, 0.1 + self.x / 0.1)))
                    i += 1
                    if i % 25 == 0:
                        ready = [f for at, f in self.late if at <= self.t]
                        self.late = [(at, f) for at, f in self.late if at > self.t]
                        guide.scale(ready[::6])
                        guide.telemetry(self.t, self.telemetry(f_motor))
                        self.notes.add(guide.note)


def calibrate(plant, levels=(5, 10, 20), **kw):
    guide, bench = C.CalibrationGuide([kg * C.G0 for kg in levels]), Bench(plant)
    assert guide.go(0.0) == "zero"
    guide.zeroed()
    for f in guide.levels:
        assert guide.go(bench.x) == "pull" and guide.level == f
        bench.f_set = f
        for _ in range(12):
            if not guide.enough():
                bench.strokes(guide, **kw)
        assert guide.enough(), guide.status()
        assert guide.stage == "pull"                                        # it waits: nothing changes until Enter
    assert guide.go(bench.x) == "finish" and not guide.active
    return guide.result


def test_calibration_finds_the_motor():
    s = M.Script()
    for kt_error, drag in ((0.0, 14.0), (-0.10, 22.0), (0.12, 7.0)):
        for delay in (0.02, 0.15):
            plant = replace(M.Plant(), kt_error=kt_error, drag=drag, pulley_loss=0.0, scale_delay=delay)
            got = calibrate(plant)
            assert got.usable and got.spread < C.SPREAD_WARN, got
            assert got.kt == pytest.approx(s.kt * (1 + kt_error), rel=0.01), (kt_error, delay)
            assert got.drag_n == pytest.approx(drag, abs=1.0), (kt_error, delay)


def test_calibration_with_a_guide_pulley():
    got = calibrate(replace(M.Plant(), kt_error=0.05, drag=14.0, pulley_loss=0.04))
    assert got.kt == pytest.approx(M.Script().kt * 1.05, rel=0.015)
    light, heavy = got.friction[0][1], got.friction[-1][1]
    assert heavy - light == pytest.approx(0.04 * 15 * C.G0, abs=1.5)         # 4 % of the difference between 5 and 20 kg
    assert light < got.drag_n < heavy and "guide pulley" in got.report()


def test_calibration_and_the_correction_in_use_work_together():
    """After calibrating, a hold on Hall sensors is still off; the scale's correction still puts it right."""
    plant = replace(M.Plant(), kt_error=-0.10, drag=22.0, pulley_loss=0.0, drift=0.0, tremor=0.0)
    got = calibrate(plant)
    s = replace(M.Script(), kt=got.kt, drag_n=got.drag_n)
    # simulate() takes the motor's error relative to the script, which is now small
    left = replace(plant, kt_error=M.Script().kt * 0.9 / got.kt - 1)
    before = [abs(M.simulate(land=i / 6, plant=plant, scale=False).mean()) for i in range(6)]
    lo, hi, _ = M.worst_hold(False, plant=left, s=s, places=6)
    assert max(-lo, hi) < max(before) and max(-lo, hi) > 0.08                # the Hall error of a hold stays
    lo, hi, _ = M.worst_hold(True, plant=left, s=s, places=6)
    assert max(-lo, hi) < 0.005


def test_calibration_takes_only_steady_strokes():
    guide, bench = C.CalibrationGuide([100.0, 200.0]), Bench(M.Plant())
    guide.go(0.0)
    guide.zeroed()
    assert guide.go(0.4) == "wait" and guide.stage == "ready" and "all the way in" in guide.prompt()
    assert guide.go(math.nan) == "wait"
    assert guide.go(0.0) == "pull" and "is on" in guide.prompt()
    bench.f_set = 100.0
    bench.strokes(guide, speed=0.06)                                         # on Hall steps: 0.09 and below
    assert guide.collected(1) == (0, 0) and guide.note == "faster"
    bench.strokes(guide, speed=0.8)
    assert guide.collected(1) == (0, 0) and "slower" in bench.notes
    bench.cal = 0.0                                                          # the packet that starts it was lost
    bench.strokes(guide)
    assert guide.collected(1) == (0, 0) and "not calibrating" in guide.note
    bench.cal, bench.f_set = 1.0, 60.0                                       # the motor is held back, by a limit say
    bench.strokes(guide)
    assert guide.collected(1) == (0, 0) and any("not giving this force" in note for note in bench.notes)
    guide.telemetry(bench.t + 0.05, bench.telemetry(100.0))
    assert "no readings" in guide.note
    bench.f_set = 100.0
    bench.strokes(guide)
    assert guide.collected(1)[1] == 1 and not guide.enough()                 # one stroke is not enough
    assert guide.go(0.0) == "pull" and guide.index == 0                      # Enter too early: the same weight again


def test_calibration_refuses_what_cannot_be_right():
    def strokes(c, d):
        def one(f, way):
            return C.Stroke(way, 0.0, t=[0.0, 1.0], speed=[0.2 * way] * 2, motor=[f, f], scale=[c * f + way * d] * 2)
        return [(f, [one(f, 1), one(f, -1)]) for f in (50.0, 200.0)]

    fine = C.fit(strokes(1.1, 12.0), 0.8, 14.0)
    assert fine.kt == pytest.approx(0.88) and fine.drag_n == pytest.approx(12.0) and fine.spread < 1e-9 and fine.usable
    assert "(def kt 0.8800)" in fine.report() and "(def drag-n 12.0)" in fine.report() and "cal keep" in fine.report()
    for c, d in ((2.2, 12.0), (0.45, 12.0), (1.0, -3.0), (1.0, 80.0)):       # pounds for kilograms, no load on it, backwards, stuck
        wrong = C.fit(strokes(c, d), 0.8, 14.0)
        assert not wrong.usable and "cannot be right" in wrong.report() and "(def" not in wrong.report()


def test_calibration_weights():
    assert R.calibration_levels("") == pytest.approx([5 * R.G0, 10 * R.G0, 20 * R.G0])
    assert R.calibration_levels(" 44 lb 10kg") == pytest.approx([10 * R.G0, 44 * R.LBF])
    assert R.calibration_levels("50, 100,200N") == [50.0, 100.0, 200.0]
    for bad in ("10kg", "10kg 12kg", "1kg 20kg", "10kg 200kg", "x", "10stone 20stone", "nan nan", "-5kg 10kg"):
        with pytest.raises(ValueError):
            R.calibration_levels(bad)


def test_relay_calibrates(monkeypatch, capsys):
    """The whole conversation, with the strokes themselves put in directly."""
    import asyncio

    _pretend_bleak(monkeypatch, [_Device("Progressor_1", "11:22", [R.SCALE_SERVICE]), _Device("VESC", "AA:BB", [R.VESC_SERVICE])])
    monkeypatch.setattr(R, "ZERO_TIME", 0.1)
    monkeypatch.setattr(C, "NEEDED", 0.0)
    monkeypatch.setattr(C, "MIN_RUNS", 0)
    guides = []

    class Guide(C.CalibrationGuide):
        def __init__(self, levels):
            super().__init__(levels)
            guides.append(self)
            for f, kept in zip(self.levels, self.strokes):
                for way in (1, -1):
                    kept.append(C.Stroke(way, 0.0, t=[0.0, 1.0], speed=[0.2 * way] * 2, motor=[f, f], scale=[0.9 * f + way * 20.0] * 2))
            self._constants = (0.795, 14.0)

    monkeypatch.setattr(R, "CalibrationGuide", Guide)
    constants = {"kt": 0.795, "drag": 14.0}

    def report(vesc, cord=0.0, floats=13):
        values = (0.0, 0.0, cord, 0.0, 48.0, 30.0, 40.0, 0.0, 0.0, 0.0, constants["kt"], constants["drag"], 0.0)[:floats]
        vesc.callbacks[R.VESC_TX](None, bytearray(R.to_script(struct.pack(f">{floats}f", *values))))

    async def typed():
        vesc = _Client.made["VESC"]
        report(vesc, floats=9)
        yield "cal"                                            # the script on the controller is an old one
        report(vesc)
        yield "cal keep"                                       # nothing to keep yet
        yield "cal"
        yield "f 20kg"                                         # not now
        yield ""                                               # parked and slack: zero
        report(vesc, cord=0.3)
        yield ""                                               # the cord is out: nothing may happen
        report(vesc)
        yield ""                                               # first weight
        yield ""                                               # second
        yield ""                                               # third
        yield ""                                               # finished
        yield "cal keep"                                       # this controller does not answer
        constants.update(kt=0.7155, drag=20.0)
        report(vesc)
        yield "cal keep"
        yield "cal 10kg 20kg"
        yield ""
        yield ""
        yield "stop"
        yield "f 20kg"                                         # and the usual commands work again
        await asyncio.sleep(0.05)
        yield "q"

    monkeypatch.setattr(R, "stdin_lines", typed)
    asyncio.run(R.run(_args()))
    out = capsys.readouterr().out
    sent = [payload(d) for _, d in _Client.made["VESC"].written if payload(d)[0] != 4]
    force = lambda kg: b"\x01" + struct.pack(">f", kg * R.G0)                 # noqa: E731
    off, on, home, cal = b"\x02\x00", b"\x02\x01", b"\x03", b"\x07\x01"
    keep = b"\x08" + struct.pack(">ff", guides[0].result.kt, guides[0].result.drag_n)
    assert sent == [off, home, force(5), on, cal, force(10), on, cal, force(20), on, cal, off, force(0), keep, keep,
                    off, home, force(10), on, cal, off, force(0), force(20), off]
    assert guides[0].result.kt == pytest.approx(0.795 * 0.9) and guides[0].result.drag_n == pytest.approx(20.0)
    for said in ("load the present firmware/lisp/cable.lisp", "no calibration to keep", "press Enter to go on, or type stop", "all the way in first",
                 "(def kt 0.7155)", "did not take them", "In use until", "Calibration stopped"):
        assert said in out, said
