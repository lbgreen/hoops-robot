"""Tests without hardware: protocol helpers, and both links against simulated devices.

하드웨어 없는 시험: 프로토콜 함수와, 가상 장치에 연결한 두 링크.

Run / 실행:  .venv/bin/python -m unittest -v test_protocol
"""

import importlib.util
import itertools
import os
from pathlib import Path
import queue
import sys
import threading
import time
import unittest

import links
import protocol

HERE = Path(__file__).resolve().parent


def load_ev3_remote():
    spec = importlib.util.spec_from_file_location(
        "ev3_pc_remote", HERE.parent / "ev3_pc_remote" / "ev3_pc_remote.py")
    module = importlib.util.module_from_spec(spec)
    # Leave the ev3_pc_remote folder untouched: no __pycache__ there.
    # ev3_pc_remote 폴더는 그대로 둡니다: __pycache__를 만들지 않습니다.
    previous, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


class Ev3BytesMatchRemote(unittest.TestCase):
    """The window must send exactly what the tested ev3_pc_remote.py sends."""

    @classmethod
    def setUpClass(cls):
        cls.remote = load_ev3_remote()

    def test_constants(self):
        for value in range(-127, 128):
            self.assertEqual(protocol.lc(value), self.remote.lc(value), value)

    def test_motor_ops(self):
        for bit, speed in itertools.product((1, 2, 4, 8), range(-100, 101)):
            self.assertEqual(protocol.motor_ops(bit, speed), self.remote.motor_ops(bit, speed))

    def test_mix(self):
        for keys in itertools.chain.from_iterable(
                itertools.combinations("wasd", n) for n in range(5)):
            self.assertEqual(protocol.mix(set(keys)), self.remote.mix(set(keys)), keys)

    def test_packet(self):
        ops = protocol.motor_ops(1, 40) + protocol.motor_ops(8, 40)
        self.remote._counter = 0
        self.assertEqual(protocol.packet(1, ops), self.remote.packet(ops))


class TiltHelpers(unittest.TestCase):
    def test_status_replies_of_the_test_sketch(self):
        self.assertEqual(protocol.parse_status("Ready: send C or A90 first"),
                         (True, False, None, None))
        self.assertEqual(protocol.parse_status("Target A120, pulse 1610 us"),
                         (True, True, 120, 110))
        self.assertEqual(protocol.parse_status("STAT on=1 pos=+4.5")[0], False)

    def test_target_reply(self):
        self.assertEqual(protocol.parse_target_reply("OK: target A75"), 75)
        self.assertIsNone(protocol.parse_target_reply("ERR: use A10 through A170"))

    def test_range(self):
        self.assertIsNone(protocol.validate_range(60, 170))
        self.assertIsNone(protocol.validate_range(60, 120))
        self.assertIsNotNone(protocol.validate_range(59, 120))    # below the 60 deg floor
        self.assertIsNotNone(protocol.validate_range(10, 170))
        self.assertIsNotNone(protocol.validate_range(100, 160))   # excludes the 90 deg start
        self.assertIsNotNone(protocol.validate_range(90, 90))

    def test_estimate_ramps_at_45_degrees_per_second(self):
        tilt = protocol.TiltEstimate()
        tilt.jump(90, clock=0.0)
        tilt.move(135, clock=0.0)
        self.assertAlmostEqual(tilt.now(0.5), 112.5)
        self.assertEqual(tilt.now(1.0), 135)
        tilt.move(90, clock=0.5)              # reverse halfway
        self.assertAlmostEqual(tilt.now(0.6), 108.0)
        self.assertFalse(tilt.moving(2.0))

    def test_estimate_follows_the_set_speed(self):
        tilt = protocol.TiltEstimate()
        tilt.speed = 180
        tilt.jump(60, clock=0.0)
        tilt.move(150, clock=0.0)
        self.assertAlmostEqual(tilt.now(0.25), 105.0)
        self.assertFalse(tilt.moving(0.5))

    def test_tilt_speed_replies(self):
        self.assertEqual(protocol.parse_tilt_speed("TILT speed=120"), 120)
        self.assertEqual(protocol.parse_tilt_speed("OK: tilt speed 300\r\n"), 300)
        self.assertIsNone(protocol.parse_tilt_speed("ERR: send R? or R10..R600"))
        self.assertIsNone(protocol.validate_tilt_speed(10))
        self.assertIsNone(protocol.validate_tilt_speed(600))
        self.assertIsNotNone(protocol.validate_tilt_speed(9))
        self.assertIsNotNone(protocol.validate_tilt_speed(None))

    def test_hall_replies(self):
        self.assertEqual(protocol.parse_hall_status("HALL on=1 magnet=0"),
                         {"on": True, "magnet": False})
        self.assertIsNone(protocol.parse_hall_status("ERR: send F, FC, FX, F?, FV-100..100 or FT50..5000"))
        self.assertEqual(protocol.parse_hall_done("INFO: hall stop after ms 312"), (True, 312))
        self.assertEqual(protocol.parse_hall_done("INFO: no magnet, stopped after ms 800"),
                         (False, 800))
        self.assertIsNone(protocol.parse_hall_done("INFO: shooter off, no keepalive"))

    def test_angle_shot_replies(self):
        self.assertEqual(protocol.parse_angle_status("ANGLESHOT run=2000 limit=A104 state=idle"),
                         {"run_ms": 2000, "wait_ms": None, "limit": 104, "state": "idle"})
        self.assertEqual(
            protocol.parse_angle_status("ANGLESHOT run=2000 wait=500 limit=A104 state=settle"),
            {"run_ms": 2000, "wait_ms": 500, "limit": 104, "state": "settle"})
        self.assertIsNotNone(protocol.validate_angle_shot(140, 2000, 3001))
        self.assertEqual(protocol.parse_angle_started("OK: angle shot A140, back to A90"),
                         (140, 90))
        self.assertEqual(protocol.parse_angle_done("INFO: angle shot done, tilt A104"), 104)
        self.assertIsNone(protocol.parse_angle_status("ERR: send A-E, A<degrees>, S, ?, F, FC or FX"))
        self.assertIsNone(protocol.validate_angle_shot(140, 2000))
        self.assertIsNotNone(protocol.validate_angle_shot(175, 2000))
        self.assertIsNotNone(protocol.validate_angle_shot(140, 50))

    def test_shooter_replies(self):
        self.assertEqual(protocol.parse_shooter_status("SHOOTER state=cont spd=-50 ms=1200"),
                         {"state": "cont", "speed": -50, "shot_ms": 1200})
        self.assertIsNone(protocol.parse_shooter_status("ERR: send A-E, A<degrees>, S, or ?"))
        self.assertEqual(protocol.parse_shot_reply("OK: shot 600 ms"), 600)
        self.assertIsNone(protocol.parse_shot_reply("ERR: shooter busy"))
        self.assertIsNone(protocol.validate_shooter(-100, 50))
        self.assertIsNotNone(protocol.validate_shooter(101, 600))
        self.assertIsNotNone(protocol.validate_shooter(100, 49))
        self.assertIsNotNone(protocol.validate_shooter(None, 600))

    def test_vitals_reply(self):
        self.assertEqual(protocol.parse_vitals("ROBOT fw=2 dir=-1 vcc=4980 up=12\r\n"),
                         {"fw": 2, "direction": -1, "vcc_mv": 4980, "up_s": 12})
        self.assertIsNone(protocol.parse_vitals("ERR: send A-E, A<degrees>, S, ?, F, FC or FX"))
        self.assertIsNone(protocol.parse_vitals("ROBOT fw=2"))

    def test_keys(self):
        self.assertEqual(protocol.drive_key("W", "W", 0, False), "w")
        self.assertEqual(protocol.drive_key("??", "ㅁ", 0, False), "a")
        self.assertEqual(protocol.drive_key("??", "", 68, True), "d")
        self.assertIsNone(protocol.drive_key("??", "", 68, False))
        self.assertEqual(protocol.speed_key("0"), 100)
        self.assertEqual(protocol.speed_key("4"), 40)
        self.assertIsNone(protocol.speed_key("F1"))


# ---- Simulated devices on a pseudo terminal ----------------------------------------

class FakeTestSketch(threading.Thread):
    """Answers like hoops_bluetooth_angle_180 (replies only, no timing)."""

    def __init__(self, fd):
        super().__init__(daemon=True)
        self.fd = fd
        self.received = []
        self.positioned = False
        self.target = 90

    def reply(self, text):
        os.write(self.fd, (text + "\r\n").encode())

    def run(self):
        time.sleep(0.5)                              # the Uno restarts when the port opens
        self.reply("Hoops 180 angle control: C first, then A-E or A10..A170")
        buffer = b""
        while True:
            try:
                buffer += os.read(self.fd, 64)
            except OSError:
                return
            while b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                self.handle(line.decode().strip())

    def handle(self, line):
        self.received.append(line)
        if line == "?":
            self.reply(f"Target A{self.target}, pulse {1000 + self.target * 1000 // 180} us"
                       if self.positioned else "Ready: send C or A90 first")
        elif line == "S":
            self.reply("STOP: position held")
        elif line == "C" or (line.startswith("A") and line[1:].isdigit()):
            angle = 90 if line == "C" else int(line[1:])
            if not 10 <= angle <= 170:
                self.reply("ERR: use A10 through A170")
            elif not self.positioned and angle != 90:
                self.reply("ERR: center with C or A90 first")
            else:
                self.positioned, self.target = True, angle
                self.reply(f"OK: target A{angle}")
        else:
            self.reply("ERR: send A-E, A<degrees>, S, or ?")


class FakeRobotSketch(FakeTestSketch):
    """Answers like hoops_robot: the test sketch plus the shooter (no timing)."""

    def __init__(self, fd):
        super().__init__(fd)
        self.state, self.speed, self.shot_ms = "off", 100, 600
        self.info_before_next_reply = None
        self.vcc_mv, self.uptime_s = 4980, 12

    def reply(self, text):
        if self.info_before_next_reply:
            super().reply(self.info_before_next_reply)
            self.info_before_next_reply = None
        super().reply(text)

    def handle(self, line):
        upper = line.upper()
        if upper == "V":
            self.received.append(line)
            self.reply(f"ROBOT fw=2 dir=-1 vcc={self.vcc_mv} up={self.uptime_s}")
        elif upper == "K":
            self.received.append(line)
        elif upper.startswith("F"):
            self.received.append(line)
            if upper == "F?":
                self.reply(f"SHOOTER state={self.state} spd={self.speed} ms={self.shot_ms}")
            elif upper == "F":
                self.reply("ERR: shooter busy" if self.state != "off" else f"OK: shot {self.shot_ms} ms")
            elif upper == "FC":
                self.state = "cont"
                self.reply("OK: continuous")
            elif upper == "FX":
                self.state = "off"
                self.reply("OK: shooter off")
            elif upper.startswith("FV"):
                self.speed = int(line[2:])
                self.reply(f"OK: speed {self.speed}")
            elif upper.startswith("FT"):
                self.shot_ms = int(line[2:])
                self.reply(f"OK: shot time {self.shot_ms}")
        elif line == "S":
            self.received.append(line)
            self.state = "off"
            self.reply("STOP: position held, shooter off")
        else:
            super().handle(line)


class FakeEv3(threading.Thread):
    """Reads direct-command packets and confirms each one."""

    def __init__(self, fd):
        super().__init__(daemon=True)
        self.fd = fd
        self.bodies = []

    def read_exact(self, count):
        data = b""
        while len(data) < count:
            data += os.read(self.fd, count - len(data))
        return data

    def run(self):
        while True:
            try:
                length = int.from_bytes(self.read_exact(2), "little")
                body = self.read_exact(length)
            except OSError:
                return
            self.bodies.append(body)
            os.write(self.fd, b"\x03\x00" + body[:2] + b"\x02")


def open_pty():
    master, slave = os.openpty()
    return master, slave, os.ttyname(slave)


def close_pty(master, slave):
    # Slave first: the fake device's read on the master then fails and its thread ends.
    # On macOS, closing the master while a thread still reads it blocks.
    os.close(slave)
    time.sleep(0.2)
    os.close(master)


class EventLog:
    def __init__(self):
        self.events = queue.Queue()
        self.seen = []

    def put(self, event):
        self.events.put(event)

    def wait(self, kind, timeout=6.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                event = self.events.get(timeout=0.1)
            except queue.Empty:
                continue
            self.seen.append(event)
            if event[0] == kind:
                return event
        raise AssertionError(f"no {kind} event; saw {self.seen}")


@unittest.skipUnless(hasattr(os, "openpty"), "needs a pseudo terminal")
class ArduinoLinkOverUsb(unittest.TestCase):
    def test_commands_and_replies(self):
        master, slave, name = open_pty()
        sketch = FakeTestSketch(master)
        sketch.start()
        log = EventLog()
        link = links.ArduinoLink(log.put)
        try:
            link.connect_usb(name)
            self.assertTrue(log.wait("arduino_line")[1].startswith("Hoops"))
            log.wait("arduino_connected")
            for command, expected in (
                    ("?", "Ready: send C or A90 first"),
                    ("A120", "ERR: center with C or A90 first"),
                    ("C", "OK: target A90"),
                    ("A120", "OK: target A120"),
                    ("S", "STOP: position held"),
                    ("?", "Target A120, pulse 1666 us")):
                link.request(command)
                self.assertEqual(log.wait("arduino_reply")[1:], (command, expected))
        finally:
            link.close()
            close_pty(master, slave)


@unittest.skipUnless(hasattr(os, "openpty"), "needs a pseudo terminal")
class ArduinoLinkWithShooter(unittest.TestCase):
    def test_keepalive_and_info_lines(self):
        master, slave, name = open_pty()
        sketch = FakeRobotSketch(master)
        sketch.start()
        log = EventLog()
        link = links.ArduinoLink(log.put)
        try:
            link.connect_usb(name)
            log.wait("arduino_connected")
            link.request("FC")
            self.assertEqual(log.wait("arduino_reply")[2], "OK: continuous")
            link.send("K")                         # no reply expected
            # A report arriving just before a reply must not be taken as the reply.
            sketch.info_before_next_reply = "INFO: shooter off, no keepalive"
            link.request("F?")
            self.assertEqual(log.wait("arduino_line")[1], "INFO: shooter off, no keepalive")
            self.assertEqual(log.wait("arduino_reply")[1:],
                             ("F?", "SHOOTER state=cont spd=100 ms=600"))
            self.assertIn("K", sketch.received)
        finally:
            link.close()
            close_pty(master, slave)


@unittest.skipUnless(hasattr(os, "openpty"), "needs a pseudo terminal")
class Ev3LinkOverSerial(unittest.TestCase):
    def wait_for(self, brick, count):
        deadline = time.monotonic() + 3
        while len(brick.bodies) < count and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertGreaterEqual(len(brick.bodies), count)

    def test_connect_drive_stop(self):
        master, slave, name = open_pty()
        brick = FakeEv3(master)
        brick.start()
        log = EventLog()
        link = links.Ev3Link(log.put)
        try:
            link.connect(name, "A", "D")
            log.wait("ev3_connected")
            self.assertEqual(brick.bodies[0][5:], protocol.beep_ops())
            link.drive(40, 16)
            self.wait_for(brick, 2)
            link.drive(40, 16)                     # unchanged: must not be sent again
            time.sleep(0.3)
            self.assertEqual(len(brick.bodies), 2)
            link.drive(0, 0)                       # keys released
            self.wait_for(brick, 3)
            link.stop()
            self.wait_for(brick, 4)
            time.sleep(0.2)
            ops = [body[5:] for body in brick.bodies]
            stop = protocol.motor_ops(1, 0) + protocol.motor_ops(8, 0)
            self.assertEqual(ops[1], protocol.motor_ops(1, 40) + protocol.motor_ops(8, 16))
            self.assertEqual(ops[2], stop)
            self.assertEqual(ops[3], stop)         # stop is always sent, even if unchanged
            self.assertEqual(len(ops), 4)
        finally:
            link.close()
            close_pty(master, slave)


if __name__ == "__main__":
    unittest.main()
