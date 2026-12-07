"""EV3 연결 진단: 삑 소리 -> 포트 A, B, C, D 모터를 차례로 1초씩 돌림

실행:  py ev3_test.py COM4
"""
import struct
import sys
import time

import serial

PORT = sys.argv[1] if len(sys.argv) > 1 else "COM4"
_counter = 0


def lc(v):
    v = int(v)
    if -32 < v < 32:
        return bytes([v & 0x3F])
    return bytes([0x81, v & 0xFF])


def lc2(v):
    return b"\x82" + struct.pack("<h", v)


def send(ser, ops, name):
    """응답을 받는 직접 명령. EV3가 받았는지 확인."""
    global _counter
    _counter = (_counter + 1) & 0xFFFF
    body = struct.pack("<HB", _counter, 0x00) + b"\x00\x00" + ops
    ser.reset_input_buffer()
    ser.write(struct.pack("<H", len(body)) + body)
    reply = ser.read(5)
    if len(reply) < 5:
        print(f"  [{name}] EV3 응답 없음 -> 명령이 EV3까지 안 가고 있음")
        return False
    if reply[4] == 0x02:
        print(f"  [{name}] EV3가 명령 받음 (정상)")
        return True
    print(f"  [{name}] EV3가 오류 응답: {reply.hex(' ')}")
    return False


def main():
    print(f"{PORT} 여는 중...")
    ser = serial.Serial(PORT, 115200, timeout=3, write_timeout=3)
    print("열림.\n")

    print("1) 삑 소리 테스트 (EV3에서 소리가 나야 함)")
    ok = send(ser, b"\x94" + lc(1) + lc(50) + lc2(1000) + lc2(500), "소리")
    time.sleep(0.8)
    if not ok:
        ser.close()
        print("\n-> 블루투스 통신이 안 됨. EV3 화면 왼쪽 위에 <> 표시가 있는지 확인하세요.")
        return

    print("\n2) 모터 포트 테스트 (각 포트를 30% 속도로 1초씩)")
    for bit, name in ((1, "A"), (2, "B"), (4, "C"), (8, "D")):
        print(f" 포트 {name} 돌리는 중... 어느 바퀴가 움직이는지 보세요")
        send(ser, b"\xA5" + lc(0) + lc(bit) + lc(30) + b"\xA6" + lc(0) + lc(bit), name)
        time.sleep(1.0)
        send(ser, b"\xA3" + lc(0) + lc(bit) + lc(1), name + " 정지")
        time.sleep(0.5)

    ser.close()
    print("\n끝. 어느 포트에서 어느 바퀴가 움직였는지 알려 주세요.")


if __name__ == "__main__":
    main()
