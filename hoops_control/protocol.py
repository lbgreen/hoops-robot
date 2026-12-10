"""Pure helpers for the Hoops control window: no I/O, covered by test_protocol.py.

Hoops 제어 창의 순수 함수 모음: 입출력이 없고 test_protocol.py로 시험합니다.
"""

import re
import struct

# ---- Tilt servo: hoops_bluetooth_angle_180 (unchanged test sketch) ----------
# ---- 기울기 서보: hoops_bluetooth_angle_180 (변경하지 않은 시험 스케치) -----

# The test sketch accepts A10..A170, hoops_robot v3 A60..A170. The window never
# goes below 60 degrees with either sketch.
# 시험 스케치는 A10..A170, hoops_robot v3는 A60..A170을 받습니다. 창은 어느
# 스케치에서도 60도 아래로 보내지 않습니다.
HARD_MIN_ANGLE = 60
HARD_MAX_ANGLE = 170
# The sketch's first move (C) always jumps to 90 degrees at full speed.
# 스케치의 첫 이동(C)은 항상 최고 속도로 90도로 갑니다.
START_ANGLE = 90
PRESET_ANGLES = (60, 90, 120, 150)
# Ramp speed of the test sketch: 5 us every 20 ms with 1000 us = 180 degrees.
# hoops_robot v4 sets its own speed with R<deg/s> (R? reports it).
# 시험 스케치의 이동 속도: 20ms마다 5us, 1000us = 180도.
# hoops_robot v4는 R<deg/s>로 속도를 정합니다(R?로 확인).
TILT_DEG_PER_S = 45.0
MIN_TILT_SPEED = 10
MAX_TILT_SPEED = 600

_STATUS_TARGET = re.compile(r"Target A(\d+), pulse (\d+) us")
_OK_TARGET = re.compile(r"OK: target A(\d+)")
_TILT_SPEED = re.compile(r"(?:TILT speed=|OK: tilt speed )(\d+)")


def pulse_to_angle(us):
    return round((us - 1000) * 180 / 1000)


def parse_status(reply):
    """Parse the sketch's '?' reply.

    Returns (recognised, servo_on, target_angle, current_angle).
    """
    reply = reply.strip()
    if reply.startswith("Ready: send C"):
        return True, False, None, None
    match = _STATUS_TARGET.fullmatch(reply)
    if match:
        return True, True, int(match.group(1)), pulse_to_angle(int(match.group(2)))
    return False, False, None, None


def parse_target_reply(reply):
    """Angle from 'OK: target A120', else None."""
    match = _OK_TARGET.fullmatch(reply.strip())
    return int(match.group(1)) if match else None


def parse_tilt_speed(reply):
    """Speed in deg/s from 'TILT speed=120' or 'OK: tilt speed 120', else None."""
    match = _TILT_SPEED.fullmatch(reply.strip())
    return int(match.group(1)) if match else None


def validate_tilt_speed(speed):
    """Error text for an unusable tilt speed, or None."""
    if speed is None or not MIN_TILT_SPEED <= speed <= MAX_TILT_SPEED:
        return f"Tilt speed must be {MIN_TILT_SPEED} to {MAX_TILT_SPEED} degrees per second."
    return None


def validate_range(low, high):
    """Error text for an unusable tilt range, or None."""
    if not HARD_MIN_ANGLE <= low < high <= HARD_MAX_ANGLE:
        return f"Use {HARD_MIN_ANGLE}-{HARD_MAX_ANGLE} degrees with min below max."
    if not low <= START_ANGLE <= high:
        return f"The range must include {START_ANGLE} degrees: the Arduino sketch always starts there."
    return None


def clamp(angle, low, high):
    return max(low, min(high, int(round(angle))))


def tilt_command(angle):
    return f"A{int(angle)}"


class TiltEstimate:
    """Estimated servo angle while the sketch ramps at `speed` deg/s.

    The UI does not poll the Arduino: every reply sent over SoftwareSerial
    can make the servo twitch, so the position is estimated locally.
    """

    def __init__(self):
        self.start = START_ANGLE
        self.target = START_ANGLE
        self.since = 0.0
        self.speed = TILT_DEG_PER_S

    def now(self, clock):
        distance = self.target - self.start
        moved = (clock - self.since) * self.speed
        if moved >= abs(distance):
            return self.target
        return self.start + moved * (1 if distance > 0 else -1)

    def jump(self, angle, clock):
        self.start = self.target = angle
        self.since = clock

    def move(self, angle, clock):
        self.start = self.now(clock)
        self.target = angle
        self.since = clock

    def moving(self, clock):
        return self.now(clock) != self.target


# ---- Shooting servo: hoops_robot sketch (not in the test sketch) ------------
# ---- 발사 서보: hoops_robot 스케치 (시험 스케치에는 없음) ----------------------

MIN_SHOT_MS = 50
MAX_SHOT_MS = 5000
# After a shot the sketch sends the stop pulse for 0.3 s before switching off.
# 발사 후 스케치는 0.3초 동안 정지 펄스를 보낸 뒤 신호를 끕니다.
SHOT_RELEASE_S = 0.3
# Continuous shooting needs a line at least every 2 s; send one every 0.5 s.
# 연속 발사는 2초마다 한 줄이 필요하므로 0.5초마다 보냅니다.
KEEPALIVE_S = 0.5

_SHOOTER_STATUS = re.compile(r"SHOOTER state=(\w+) spd=(-?\d+) ms=(\d+)")
_HALL_STATUS = re.compile(r"HALL on=([01]) magnet=([01])")
_HALL_DONE = re.compile(r"INFO: (hall stop|no magnet, stopped) after ms (\d+)")
_SHOT_STARTED = re.compile(r"OK: shot (\d+) ms")


def parse_shooter_status(reply):
    """{'state', 'speed', 'shot_ms'} from 'SHOOTER state=off spd=100 ms=600', else None."""
    match = _SHOOTER_STATUS.fullmatch(reply.strip())
    if not match:
        return None
    return {"state": match.group(1), "speed": int(match.group(2)),
            "shot_ms": int(match.group(3))}


def parse_shot_reply(reply):
    """Shot length in ms from 'OK: shot 600 ms', else None."""
    match = _SHOT_STARTED.fullmatch(reply.strip())
    return int(match.group(1)) if match else None


def parse_hall_status(reply):
    """{'on', 'magnet'} from 'HALL on=1 magnet=0' (hoops_robot v5), else None."""
    match = _HALL_STATUS.fullmatch(reply.strip())
    if not match:
        return None
    return {"on": match.group(1) == "1", "magnet": match.group(2) == "1"}


def parse_hall_done(line):
    """(stopped_by_magnet, ms) from the sketch's end-of-shot INFO line, else None."""
    match = _HALL_DONE.fullmatch(line.strip())
    if not match:
        return None
    return match.group(1) == "hall stop", int(match.group(2))


# ---- Angle shot: hoops_robot v6 (P<angle>, PT<ms>, P?) ----------------------
# ---- 각도 발사: hoops_robot v6 ------------------------------------------------

# Below this tilt angle the robot stays under 20 cm; the angle shot returns below it.
# 이 기울기 각도 아래에서 로봇은 20cm 아래에 있으며, 각도 발사는 그 아래로 돌아옵니다.
HEIGHT_LIMIT_ANGLE = 105
MIN_RUN_MS = 100
MAX_RUN_MS = 10000

_ANGLE_STATUS = re.compile(r"ANGLESHOT run=(\d+)(?: wait=(\d+))? limit=A(\d+) state=(\w+)")
MAX_WAIT_MS = 3000
_ANGLE_STARTED = re.compile(r"OK: angle shot A(\d+), back to A(\d+)")
_ANGLE_DONE = re.compile(r"INFO: angle shot done, tilt A(\d+)")


def parse_angle_status(reply):
    """{'run_ms', 'wait_ms', 'limit', 'state'} from
    'ANGLESHOT run=2000 wait=500 limit=A104 state=idle' (v6 has no wait: None)."""
    match = _ANGLE_STATUS.fullmatch(reply.strip())
    if not match:
        return None
    wait = match.group(2)
    return {"run_ms": int(match.group(1)), "wait_ms": int(wait) if wait else None,
            "limit": int(match.group(3)), "state": match.group(4)}


def parse_angle_started(reply):
    """(angle, return_angle) from 'OK: angle shot A140, back to A90', else None."""
    match = _ANGLE_STARTED.fullmatch(reply.strip())
    return (int(match.group(1)), int(match.group(2))) if match else None


def parse_angle_done(line):
    """Return angle from 'INFO: angle shot done, tilt A90', else None."""
    match = _ANGLE_DONE.fullmatch(line.strip())
    return int(match.group(1)) if match else None


def validate_angle_shot(angle, run_ms, wait_ms=0):
    """Error text for an unusable angle shot, or None."""
    if angle is None or not HARD_MIN_ANGLE <= angle <= HARD_MAX_ANGLE:
        return f"The shot angle must be {HARD_MIN_ANGLE} to {HARD_MAX_ANGLE} degrees."
    if run_ms is None or not MIN_RUN_MS <= run_ms <= MAX_RUN_MS:
        return f"The run time must be {MIN_RUN_MS} to {MAX_RUN_MS} ms."
    if wait_ms is None or not 0 <= wait_ms <= MAX_WAIT_MS:
        return f"The wait must be 0 to {MAX_WAIT_MS} ms."
    return None


def validate_shooter(speed, shot_ms):
    """Error text for unusable shooter settings, or None."""
    if speed is None or not -100 <= speed <= 100:
        return "Speed must be -100 to 100 %."
    if shot_ms is None or not MIN_SHOT_MS <= shot_ms <= MAX_SHOT_MS:
        return f"Shot time must be {MIN_SHOT_MS} to {MAX_SHOT_MS} ms."
    return None


# ---- Robot vitals: V command of hoops_robot v2 ------------------------------
# ---- 로봇 상태: hoops_robot v2의 V 명령 --------------------------------------

# Below this the Uno is under-powered: it may restart or send unsteady servo pulses.
# The Uno measures it with its internal reference, accurate to about 10 %.
# 이보다 낮으면 Uno 전원이 부족해 재시작하거나 서보 펄스가 흔들릴 수 있습니다.
# Uno가 내부 기준으로 재며 정확도는 약 10%입니다.
LOW_VCC_MV = 4500

_VITALS = re.compile(r"ROBOT fw=(\d+) dir=(-?\d+) vcc=(\d+) up=(\d+)")


def parse_vitals(reply):
    """{'fw', 'direction', 'vcc_mv', 'up_s'} from 'ROBOT fw=2 dir=-1 vcc=4980 up=12', else None."""
    match = _VITALS.fullmatch(reply.strip())
    if not match:
        return None
    fw, direction, vcc_mv, up_s = (int(group) for group in match.groups())
    return {"fw": fw, "direction": direction, "vcc_mv": vcc_mv, "up_s": up_s}


# ---- EV3 direct commands: same bytes as ev3_pc_remote.py --------------------
# ---- EV3 직접 명령: ev3_pc_remote.py와 같은 바이트 ---------------------------

PORT_BITS = {"A": 1, "B": 2, "C": 4, "D": 8}
# How much the inner wheel slows when turning while driving (0..1).
# 달리면서 돌 때 안쪽 바퀴를 얼마나 늦출지 (0~1).
TURN = 0.6


def lc(value):
    """EV3 bytecode constant (LC0: -31..31, LC1: -127..127)."""
    value = int(value)
    if -32 < value < 32:
        return bytes([value & 0x3F])
    return bytes([0x81, value & 0xFF])


def lc2(value):
    return b"\x82" + struct.pack("<h", value)


def packet(counter, ops):
    """Direct command: [length 2][counter 2][0x00 reply][memory 2][ops]."""
    body = struct.pack("<HB", counter & 0xFFFF, 0x00) + b"\x00\x00" + ops
    return struct.pack("<H", len(body)) + body


def motor_ops(port_bit, speed):
    if speed == 0:
        return b"\xA3" + lc(0) + lc(port_bit) + lc(1)              # OUTPUT_STOP, brake
    return (b"\xA5" + lc(0) + lc(port_bit) + lc(speed)             # OUTPUT_SPEED
            + b"\xA6" + lc(0) + lc(port_bit))                      # OUTPUT_START


def beep_ops(volume=20, frequency=1000, duration_ms=150):
    return b"\x94" + lc(1) + lc(volume) + lc2(frequency) + lc2(duration_ms)


def mix(pressed):
    """W/A/S/D set -> (left, right), each -1.0..1.0; same mixing as ev3_pc_remote.py."""
    throttle = ("w" in pressed) - ("s" in pressed)
    steer = ("d" in pressed) - ("a" in pressed)
    if throttle == 0:
        return float(steer), float(-steer)
    if steer > 0:
        return float(throttle), throttle * (1 - TURN)
    if steer < 0:
        return throttle * (1 - TURN), float(throttle)
    return float(throttle), float(throttle)


def drive_speeds(pressed, max_speed):
    left, right = mix(pressed)
    return round(left * max_speed), round(right * max_speed)


# Keyboard: Latin letters, the Korean 2-set layout, and Windows key codes.
# 키보드: 영문, 한글 2벌식 자판, Windows 키 코드.
DRIVE_KEYS = {
    "w": "w", "a": "a", "s": "s", "d": "d",
    "ㅈ": "w", "ㅁ": "a", "ㄴ": "s", "ㅇ": "d",
}
WINDOWS_DRIVE_KEYCODES = {87: "w", 65: "a", 83: "s", 68: "d"}


def drive_key(keysym, char, keycode, windows):
    key = DRIVE_KEYS.get(keysym.lower()) or DRIVE_KEYS.get(char)
    if key is None and windows:
        key = WINDOWS_DRIVE_KEYCODES.get(keycode)
    return key


def speed_key(keysym):
    """'1'..'9' -> 10..90, '0' -> 100, else None."""
    if len(keysym) == 1 and keysym.isdigit():
        return 100 if keysym == "0" else int(keysym) * 10
    return None
