#!/usr/bin/env python3
"""Carry a Bluetooth scale's readings to the motor controller, and set the force from a terminal.

The scale (a Tindeq Progressor, or anything that speaks its protocol, such as the open-source
hangman) hangs between the cord and the handle.  It can only be connected to, and so can the
controller's Bluetooth module, so something has to connect to both.  This program does, from
any computer with Bluetooth: it starts the scale measuring, sends each reading to the script on
the controller (`firmware/lisp/cable.lisp`, packet type 4), and shows what the script reports
back.  The script then corrects the motor's force until the scale reads the setting.

    pip install bleak
    python3 tools/scale_relay.py                    # find both, connect, relay
    python3 tools/scale_relay.py --scale-only       # only show the scale's readings
    python3 tools/scale_relay.py --no-scale         # no scale: only set the force and watch
    python3 tools/scale_relay.py --vesc AA:BB:CC:DD:EE:FF --scale 11:22:33:44:55:66

Commands, typed while it runs (then Enter):

    f 20kg      set the weight (kg, lb, or newtons with no unit)
    arm         apply force            disarm      release
    home        call the present cord position "parked"
    zone 15     travel in mm over which the force fades in from the parked position
    scale on    use the scale          scale off   ignore it
    tare        zero the scale (cord slack for the next second)
    cal         measure the motor's kt and drag-n against the scale, step by step
                (cal 5kg 10kg 20kg chooses the weights)
    q           disarm and quit

STATUS: the packet formats below are tested against the script and against the scale's
published format, and the rest against a pretend scale and controller.  Nothing here has been
run over a radio.

If this program stops for any reason but "q", the force stays on: the script notices within a
quarter of a second that the readings have stopped, lets its correction fade, and carries on with
plain current control.  Nothing here is needed for safety, and nothing here is a stop switch.
"""

from __future__ import annotations

import argparse
import asyncio
import math
import re
import struct
import sys
import threading
import time

from scale_calibration import CalibrationGuide

G0 = 9.80665
LBF = 4.4482216

# ---- the controller: VESC packets over its Bluetooth serial service (Nordic UART)
VESC_SERVICE = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
VESC_RX = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"          # written by us
VESC_TX = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"          # notifies us
COMM_CUSTOM_APP_DATA = 36
TELEMETRY = ("f_set", "f_est", "cord_out", "speed", "v_in", "t_fet", "t_motor", "f_scale", "trim",
             "f_motor", "kt", "drag_n", "cal")

# ---- the scale: Tindeq Progressor service
SCALE_SERVICE = "7e4e1701-1ea6-40c9-9dcc-13d34ffead57"
SCALE_DATA = "7e4e1702-1ea6-40c9-9dcc-13d34ffead57"       # notifies us
SCALE_CONTROL = "7e4e1703-1ea6-40c9-9dcc-13d34ffead57"    # written by us
SCALE_START, SCALE_STOP = b"\x65", b"\x66"
ZERO_TIME = 1.0             # s of readings averaged to zero the scale
RES_WEIGHT = 0x01


# ---------------------------------------------------------------------------------------------
# packet formats (no Bluetooth needed; these are what the tests cover)
def crc16(data: bytes) -> int:
    """The VESC's checksum: CRC-16/XMODEM (polynomial 0x1021, start value 0)."""
    crc = 0
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def vesc_packet(payload: bytes) -> bytes:
    """Wrap a payload the way the VESC's serial protocol wants it."""
    if not 0 < len(payload) <= 255:
        raise ValueError("payload must be 1 to 255 bytes")
    return bytes([2, len(payload)]) + payload + struct.pack(">H", crc16(payload)) + b"\x03"


def to_script(data: bytes) -> bytes:
    """A packet that reaches the script's event-data-rx with ``data``."""
    return vesc_packet(bytes([COMM_CUSTOM_APP_DATA]) + data)


def cmd_force(newtons: float) -> bytes:
    return to_script(b"\x01" + struct.pack(">f", newtons))


def cmd_arm(on: bool) -> bytes:
    return to_script(b"\x02" + (b"\x01" if on else b"\x00"))


def cmd_home() -> bytes:
    return to_script(b"\x03")


def cmd_scale_reading(newtons: float) -> bytes:
    return to_script(b"\x04" + struct.pack(">f", newtons))


def cmd_soft_zone(metres: float) -> bytes:
    return to_script(b"\x05" + struct.pack(">f", metres))


def cmd_feedback(on: bool) -> bytes:
    return to_script(b"\x06" + (b"\x01" if on else b"\x00"))


def cmd_calibrating(on: bool) -> bytes:
    return to_script(b"\x07" + (b"\x01" if on else b"\x00"))


def cmd_constants(kt: float, drag_n: float) -> bytes:
    return to_script(b"\x08" + struct.pack(">ff", kt, drag_n))


class PacketReader:
    """Collects bytes from the controller and yields the payload of each whole, valid packet."""

    def __init__(self):
        self.buffer = bytearray()

    def feed(self, data: bytes) -> list[bytes]:
        self.buffer += data
        out = []
        while True:
            # drop anything before a start byte
            while self.buffer and self.buffer[0] not in (2, 3):
                del self.buffer[0]
            if len(self.buffer) < 2:
                return out
            head = 2 if self.buffer[0] == 2 else 3
            if len(self.buffer) < head:
                return out
            n = self.buffer[1] if head == 2 else (self.buffer[1] << 8) | self.buffer[2]
            if n == 0 or (head == 3 and n < 256):
                del self.buffer[0]
                continue
            if len(self.buffer) < head + n + 3:
                return out
            payload = bytes(self.buffer[head:head + n])
            crc, end = struct.unpack(">HB", self.buffer[head + n:head + n + 3])
            if end == 3 and crc == crc16(payload):
                out.append(payload)
                del self.buffer[:head + n + 3]
            else:
                del self.buffer[0]


def parse_telemetry(payload: bytes):
    """The script's 20 Hz report as a dict, or None if the payload is something else."""
    if not payload or payload[0] != COMM_CUSTOM_APP_DATA:
        return None
    body = payload[1:]
    if len(body) < 28 or len(body) % 4:
        return None
    values = struct.unpack(f">{len(body) // 4}f", body)
    return dict(zip(TELEMETRY, values))


def parse_scale(data: bytes) -> list[tuple[float, float]]:
    """(kilograms, seconds since the scale started measuring) for each reading in a notification.

    A notification is a tag, a length, and that many bytes.  Weight readings (tag 1) are pairs
    of a little-endian float32 in kg and a uint32 in microseconds; a Progressor sends several
    at a time, hangman one.
    """
    if len(data) < 2 or data[0] != RES_WEIGHT:
        return []
    body = data[2:2 + data[1]]
    return [(kg, us / 1e6) for kg, us in struct.iter_unpack("<fI", body[:len(body) - len(body) % 8]) if math.isfinite(kg)]


def parse_force(text: str) -> float:
    """Newtons from '20kg', '44 lb', '196' (newtons) and the like."""
    t = text.strip().lower().replace(" ", "")
    for unit, factor in (("kg", G0), ("lbf", LBF), ("lbs", LBF), ("lb", LBF), ("n", 1.0)):
        if t.endswith(unit):
            return float(t[:-len(unit)]) * factor
    return float(t)


class Throttle:
    """Says yes at most once every ``period`` seconds."""

    def __init__(self, period: float):
        self.period, self.last = period, -1e9

    def ready(self, now: float) -> bool:
        if now - self.last >= self.period:
            self.last = now
            return True
        return False


# ---------------------------------------------------------------------------------------------
# Bluetooth
async def find(service: str, name_part: str, address: str | None, what: str, timeout: float = 15.0):
    from bleak import BleakScanner

    if address:
        return address
    print(f"Looking for the {what} ...", flush=True)

    def match(device, adv):
        uuids = [u.lower() for u in (adv.service_uuids or [])]
        name = (adv.local_name or device.name or "").lower()
        return service in uuids or (name_part and name_part in name)

    device = await BleakScanner.find_device_by_filter(match, timeout=timeout)
    if device is None:
        raise SystemExit(f"No {what} found.  Is it switched on and not connected to a phone?  Its address can be given instead.")
    print(f"  found {device.name or '?'} at {device.address}", flush=True)
    return device


async def stdin_lines():
    """Lines typed at the terminal, until it closes.

    A thread of its own reads them (one that is dropped when the program ends), so that
    stopping the program never waits for Enter.
    """
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()

    def reader():
        try:
            for line in sys.stdin:
                loop.call_soon_threadsafe(queue.put_nowait, line)
            loop.call_soon_threadsafe(queue.put_nowait, None)
        except RuntimeError:                # the program is ending and the loop has gone
            pass

    threading.Thread(target=reader, daemon=True).start()
    while True:
        line = await queue.get()
        if line is None:
            return
        yield line.strip()


async def run(args) -> None:
    from bleak import BleakClient

    state = {"kg": None, "when": 0.0, "count": 0, "telemetry": None, "offset": 0.0, "zeroing": None, "unsent": False}
    reader = PacketReader()
    throttle = Throttle(1.0 / args.rate)
    pending: list[bytes] = []
    scale = vesc = task = typing = None
    asked_to_quit = False
    guide: CalibrationGuide | None = None                    # while calibrating, and afterwards for its result

    def from_vesc(_, data: bytearray):
        for payload in reader.feed(bytes(data)):
            tel = parse_telemetry(payload)
            if tel:
                state["telemetry"] = tel
                if guide is not None:
                    guide.telemetry(time.monotonic(), tel)

    def from_scale(_, data: bytearray):
        readings = parse_scale(bytes(data))
        if not readings:
            return
        if state["zeroing"] is not None:                     # being zeroed: collect, and pass nothing on
            state["zeroing"].extend(kg for kg, _ in readings)
            return
        # Bluetooth delivers readings in bunches.  Only note the newest here; pump() passes on
        # whichever is newest when its turn comes, so that an old one never goes in place of a new one.
        state["kg"], state["when"] = readings[-1][0] - state["offset"], time.monotonic()
        state["count"] += len(readings)
        state["unsent"] = True
        if guide is not None:
            guide.scale([(kg - state["offset"]) * G0 for kg, _ in readings])

    async def zero() -> bool:
        """Zero the scale here, from a second of its readings.

        The scale has a zeroing command of its own, but hangman refuses it while it is measuring,
        and an average taken here works the same on every scale.
        """
        print("Zeroing the scale: leave the cord slack.", flush=True)
        state["zeroing"] = []
        await asyncio.sleep(ZERO_TIME)
        samples, state["zeroing"] = state["zeroing"], None
        if samples:
            state["offset"] = sum(samples) / len(samples)
            print(f"  zero is at {state['offset']:+.2f} kg ({len(samples)} readings)", flush=True)
        else:
            print("  ? the scale sent nothing to zero it with", flush=True)
        return bool(samples)

    async def calibrate(line: str) -> bool:
        """Act on a line that belongs to the calibration.  False if it does not."""
        nonlocal guide
        words = line.lower().split()
        if words[:1] == ["cal"] and words[1:] != ["keep"]:
            if guide is not None and guide.active:
                raise ValueError("already calibrating (stop ends it)")
            if scale is None or vesc is None:
                raise ValueError("calibrating needs both the scale and the controller")
            if "cal" not in (state["telemetry"] or {}):
                raise ValueError("the controller does not report what calibrating needs: load the present firmware/lisp/cable.lisp")
            guide = CalibrationGuide(calibration_levels(line[3:]))
            print(guide.prompt(), flush=True)
            return True
        if words == ["cal", "keep"]:
            if guide is None or guide.result is None or not guide.result.usable:
                raise ValueError("there is no calibration to keep")
            kt, drag = guide.result.kt, guide.result.drag_n
            pending.append(cmd_constants(kt, drag))
            await asyncio.sleep(0.5)                         # time for the script to report them back
            tel = state["telemetry"]
            if abs(tel["kt"] - kt) < 1e-4 and abs(tel["drag_n"] - drag) < 1e-2:
                print("In use until the controller is switched off.  Put the two lines in cable.lisp to keep them for good.", flush=True)
            else:
                print("  ? the controller did not take them: disarm, then type cal keep again", flush=True)
            return True
        if guide is None or not guide.active:
            return False
        if words in ([], ["go"]):
            step = guide.go((state["telemetry"] or {}).get("cord_out", math.nan))
            if step == "zero":
                pending.extend([cmd_arm(False), cmd_home()])
                if await zero():
                    guide.zeroed()
                else:
                    guide.stop()
                    print("Calibration stopped.", flush=True)
                    return True
            elif step == "pull":
                pending.extend([cmd_force(guide.level), cmd_arm(True), cmd_calibrating(True)])
            elif step == "finish":
                pending.extend([cmd_arm(False), cmd_force(0.0)])
            print(guide.prompt(), flush=True)
            return True
        if words in (["stop"], ["disarm"]):
            guide.stop()
            pending.extend([cmd_arm(False), cmd_force(0.0)])
            print("Calibration stopped and the force released.  Nothing was changed; set the weight again before arming.", flush=True)
            return True
        raise ValueError("calibrating: press Enter to go on, or type stop (or q)")

    async def pump():
        shown = 0.0
        while True:
            now = time.monotonic()
            if vesc is not None and state["unsent"] and throttle.ready(now):
                state["unsent"] = False
                pending.append(cmd_scale_reading(state["kg"] * G0))
            while pending:
                await vesc.write_gatt_char(VESC_RX, pending.pop(0), response=False)
            if now - shown >= 0.5:
                shown = now
                print(guide.status() if guide is not None and guide.active else status(state, now, scale is not None), flush=True)
            await asyncio.sleep(0.005)

    async def typed_commands() -> bool:
        """Act on typed lines.  True once "q" is typed, False if the terminal closes first."""
        async for line in stdin_lines():
            if line in ("q", "quit", "exit"):
                return True
            try:
                if await calibrate(line):
                    continue
                packets, wants_zero = command(line)
            except ValueError as err:
                print(f"  ? {err}", flush=True)
                continue
            if wants_zero and scale is not None:
                await zero()
            if vesc is not None:
                pending.extend(packets)
        return False

    try:
        scale_dev = None if args.no_scale else await find(SCALE_SERVICE, "progressor", args.scale, "scale")
        if not args.scale_only:
            vesc = BleakClient(await find(VESC_SERVICE, "vesc", args.vesc, "controller"))
            await vesc.connect()
            await vesc.start_notify(VESC_TX, from_vesc)
        if scale_dev is not None:
            scale = BleakClient(scale_dev)
            await scale.connect()
            await scale.start_notify(SCALE_DATA, from_scale)
            await scale.write_gatt_char(SCALE_CONTROL, SCALE_START, response=True)
            if not args.no_tare:
                await zero()
        print("Running.  Type a command (f 20kg, arm, disarm, home, zone 15, scale on/off, tare, cal, q).", flush=True)
        task = asyncio.create_task(pump())
        typing = asyncio.create_task(typed_commands())
        await asyncio.wait({task, typing}, return_when=asyncio.FIRST_COMPLETED)
        if task.done():
            task.result()                   # pump() ends only by failing (a connection lost): pass that on
        asked_to_quit = typing.result()
        if not asked_to_quit:
            print("No more commands can come (no terminal); relaying until this program is stopped.", flush=True)
            await task
    finally:
        for running in (task, typing):
            if running is not None:
                running.cancel()
        if vesc is not None and vesc.is_connected:
            # only "q" releases the force: if this program dies some other way, somebody may be
            # leaning on the cord, and the script carries on without the scale
            if asked_to_quit:
                await vesc.write_gatt_char(VESC_RX, cmd_arm(False), response=False)
            else:
                print("Stopped without 'q': the controller was not told to release, and any force is still on.", flush=True)
            await vesc.disconnect()
        if scale is not None and scale.is_connected:
            if asked_to_quit:
                await scale.write_gatt_char(SCALE_CONTROL, SCALE_STOP, response=True)
            await scale.disconnect()


def command(line: str) -> tuple[list[bytes], bool]:
    """(packets for the controller, whether to zero the scale) for one typed line."""
    words = line.split()
    if not words:
        return [], False
    verb, rest = words[0].lower(), " ".join(words[1:])
    if verb == "f" and rest:
        newtons = parse_force(rest)
        if not 0.0 <= newtons <= 1112.0:
            raise ValueError("the force must be between 0 and 1112 N (250 lbf)")
        return [cmd_force(newtons)], False
    if verb in ("arm", "disarm"):
        return [cmd_arm(verb == "arm")], False
    if verb == "home":
        return [cmd_home()], False
    if verb == "zone" and rest:
        mm = float(rest)
        if not 5.0 <= mm <= 300.0:
            raise ValueError("the zone must be between 5 and 300 mm")
        return [cmd_soft_zone(mm / 1000.0)], False
    if verb == "scale" and rest in ("on", "off"):
        return [cmd_feedback(rest == "on")], False
    if verb == "tare":
        return [], True
    raise ValueError(f"not a command: {line!r}")


def calibration_levels(text: str) -> list[float]:
    """Newtons, lightest first, from '5kg 10kg 20kg' (that is also the choice if nothing is typed)."""
    # a number, then the unit that follows it with or without a space
    levels = sorted(parse_force(part) for part in re.findall(r"[^\s,a-zA-Z]+\s*[a-zA-Z]*", text or "5kg 10kg 20kg"))
    if not 2 <= len(levels) <= 6 or not all(30.0 <= f <= 1112.0 for f in levels):
        raise ValueError("calibrating takes two to six weights, each between 30 and 1112 N (3.1 and 113 kg), such as: cal 5kg 10kg 20kg")
    if levels[-1] < 1.9 * levels[0]:
        raise ValueError("the heaviest weight must be about twice the lightest or more")
    return levels


def status(state: dict, now: float, with_scale: bool = True) -> str:
    kg = state["kg"]
    age = now - state["when"]
    scale = "scale: no readings" if kg is None or age > 1.0 else f"scale {kg:6.2f} kg ({kg * G0 / LBF:5.1f} lbf)"
    if state.get("zeroing") is not None:
        scale = "scale: zeroing"
    if not with_scale:
        scale = "no scale"
    tel = state["telemetry"]
    if not tel:
        return scale
    trim = tel.get("trim")
    seen = tel.get("f_scale", -1.0)
    using = "" if trim is None else f"  correction {100 * trim:+5.1f} %" + ("" if seen is not None and seen >= 0 else " (script sees no scale)")
    return f"{scale}  | set {tel['f_set'] / G0:5.1f} kg  cord {1000 * tel['cord_out']:5.0f} mm  {tel['speed']:+.2f} m/s{using}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scale", help="Bluetooth address of the scale (default: the first one found)")
    ap.add_argument("--vesc", help="Bluetooth address of the controller (default: the first one found)")
    ap.add_argument("--scale-only", action="store_true", help="do not connect to the controller; just show the scale's readings")
    ap.add_argument("--no-scale", action="store_true", help="do not look for a scale; just set the force and show what the script reports")
    ap.add_argument("--no-tare", action="store_true", help="do not zero the scale at the start")
    ap.add_argument("--rate", type=float, default=50.0, help="readings passed on per second at most (default 50; the script needs more than 4)")
    args = ap.parse_args(argv)
    if not 5.0 <= args.rate <= 200.0:
        ap.error("--rate must be between 5 and 200")
    if args.scale_only and args.no_scale:
        ap.error("--scale-only and --no-scale leave nothing to do")
    try:
        asyncio.run(run(args))
    except KeyboardInterrupt:
        pass
    except Exception as err:                # a Bluetooth error, most likely: say it plainly
        print(f"Stopped: {type(err).__name__}: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
