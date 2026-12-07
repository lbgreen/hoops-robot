"""EV3 PC 블루투스 조종 (Windows 전용, EV3 기본 펌웨어 그대로)

설치:  pip install pyserial
실행:  py ev3_pc_remote.py COM4          (모터: 왼쪽 A, 오른쪽 D)
       py ev3_pc_remote.py COM4 B C      (모터 포트가 다르면 왼쪽, 오른쪽 순서로)
조작:  W/S 전진·후진, A/D 회전, 1~9 최고 속도 10%~90%, 0 = 100%, Q 종료
       (한/영 상태와 상관없이 동작)
"""
import ctypes
import struct
import sys
import time

import serial

# ---- 설정 ---------------------------------------------------------------
PORT = "COM4"
LEFT, RIGHT = "A", "D"   # 모터가 꽂힌 포트 (좌우가 반대면 "D", "A"로)
max_speed = 40           # 처음 최고 속도 (%). 속도 제어라 부하가 걸려도 이 속도를 유지하려 함
TURN = 0.6               # 달리면서 돌 때 안쪽 바퀴를 얼마나 늦출지 (0~1)
# -------------------------------------------------------------------------

PORT_BITS = {"A": 1, "B": 2, "C": 4, "D": 8}
VK = {"w": 0x57, "a": 0x41, "s": 0x53, "d": 0x44, "q": 0x51}
DIGITS = {str(i): 0x30 + i for i in range(10)}

ser = None
_counter = 0
_last = None


def key_down(vk):
    """Windows에 키가 지금 눌려 있는지 직접 물어봄 (한/영 상관없음)."""
    return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)


def lc(v):
    """EV3 바이트코드 상수 인코딩 (LC0: -31~31, LC1: -127~127)."""
    v = int(v)
    if -32 < v < 32:
        return bytes([v & 0x3F])
    return bytes([0x81, v & 0xFF])


def packet(ops):
    """직접 명령 패킷: [길이 2][번호 2][0x00 응답 받음][메모리 2][명령들]."""
    global _counter
    _counter = (_counter + 1) & 0xFFFF
    body = struct.pack("<HB", _counter, 0x00) + b"\x00\x00" + ops
    return struct.pack("<H", len(body)) + body


def send(ops):
    """명령을 보내고 EV3 응답 확인. 문제 있을 때만 표시."""
    ser.reset_input_buffer()
    try:
        ser.write(packet(ops))
    except serial.SerialTimeoutException:
        print("    !! 보내기 실패: 블루투스 연결이 끊긴 상태 (EV3 껐다 켜고 다시 실행)")
        return
    reply = ser.read(5)
    if len(reply) < 5:
        print("    !! EV3 응답 없음 (명령이 EV3까지 안 감)")
    elif reply[4] != 0x02:
        print(f"    !! EV3 오류 응답: {reply.hex(' ')}")


def motor_ops(port, speed):
    if speed == 0:
        return b"\xA3" + lc(0) + lc(port) + lc(1)                 # OUTPUT_STOP (브레이크)
    return (b"\xA5" + lc(0) + lc(port) + lc(speed)                # OUTPUT_SPEED (속도 제어)
            + b"\xA6" + lc(0) + lc(port))                         # OUTPUT_START


def drive(l, r, left_bit, right_bit):
    """l, r: -1.0 ~ 1.0. 바뀌었을 때만 전송."""
    global _last
    sl, sr = round(l * max_speed), round(r * max_speed)
    if (sl, sr) == _last:
        return
    _last = (sl, sr)
    print(f"  왼쪽 {sl:>4}%   오른쪽 {sr:>4}%")
    send(motor_ops(left_bit, sl) + motor_ops(right_bit, sr))


def mix(pressed):
    t = ("w" in pressed) - ("s" in pressed)
    s = ("d" in pressed) - ("a" in pressed)
    if t == 0:                       # 제자리 회전
        return s, -s
    if s > 0:                        # 달리면서 오른쪽
        return t, t * (1 - TURN)
    if s < 0:                        # 달리면서 왼쪽
        return t * (1 - TURN), t
    return t, t


def flush_console_input():
    """누른 키가 cmd 창에 쌓였다가 종료 후 튀어나오지 않게 비움."""
    try:
        import msvcrt
        while msvcrt.kbhit():
            msvcrt.getwch()
    except ImportError:
        pass


def main():
    global ser, max_speed, _last
    args = sys.argv[1:]
    port = args[0] if args else PORT
    left_name = args[1].upper() if len(args) > 1 else LEFT
    right_name = args[2].upper() if len(args) > 2 else RIGHT
    left_bit, right_bit = PORT_BITS[left_name], PORT_BITS[right_name]

    print(f"{port} 여는 중... (10초 넘게 멈춰 있으면 EV3 블루투스 연결 문제)")
    ser = serial.Serial(port, 115200, timeout=1, write_timeout=2)
    print(f"{port} 연결됨. 왼쪽 모터 {left_name}, 오른쪽 모터 {right_name}")
    print(f"W/A/S/D 조종, 1~9·0 최고 속도, Q 종료. 현재 최고 속도 {max_speed}%")
    print("키를 누르면 아래에 왼쪽/오른쪽 속도가 표시됩니다.\n")

    prev_digits = set()
    try:
        while not key_down(VK["q"]):
            now_digits = {c for c, vk in DIGITS.items() if key_down(vk)}
            for c in now_digits - prev_digits:
                max_speed = 100 if c == "0" else int(c) * 10
                _last = None
                print(f"최고 속도 {max_speed}%")
            prev_digits = now_digits

            pressed = {c for c in "wasd" if key_down(VK[c])}
            drive(*mix(pressed), left_bit, right_bit)
            flush_console_input()
            time.sleep(0.02)
    finally:
        _last = None
        drive(0, 0, left_bit, right_bit)
        ser.close()
        flush_console_input()
        print("종료")


if __name__ == "__main__":
    main()
