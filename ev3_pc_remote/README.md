# EV3 PC Bluetooth remote (Windows)
# EV3 PC 블루투스 조종기(Windows)

Drives a LEGO EV3 robot from a Windows PC over classic Bluetooth with W/A/S/D. It sends EV3 direct commands, so the brick runs the stock firmware with no SD card and no program on the brick. Motors use **speed control**, and the top speed is limited with the number keys instead of always running at full speed.

Windows PC에서 기존 블루투스로 LEGO EV3 로봇을 W/A/S/D로 조종합니다. EV3 직접 명령을 보내므로 EV3는 기본 펌웨어 그대로 쓰고, SD카드나 EV3 쪽 프로그램이 필요 없습니다. 모터는 **속도 제어**로 돌고, 항상 최고 속도로 도는 대신 숫자키로 최고 속도를 제한합니다.

## Connect
## 연결

1. On the EV3: Settings → Bluetooth → check **Visibility** and **Bluetooth**, uncheck **iPhone/iPad/iPod**.
   EV3: 설정 → Bluetooth → **Visibility**, **Bluetooth** 체크, **iPhone/iPad/iPod** 체크 해제.
2. On Windows: Settings → Bluetooth & devices → Add device → Bluetooth → EV3. Accept on the brick; the passkey is `1234`.
   Windows: 설정 → Bluetooth 및 장치 → 장치 추가 → Bluetooth → EV3. EV3에서 수락하고 비밀번호는 `1234`.
3. More Bluetooth settings → **COM Ports** tab → use the **Outgoing** port of `EV3 'Serial Port'` (for example `COM4`).
   추가 Bluetooth 설정 → **COM 포트** 탭 → `EV3 'Serial Port'`의 **송신(나가는)** 포트 사용 (예: `COM4`).

## Run
## 실행

```bash
pip install -r requirements.txt
py ev3_test.py COM4
py ev3_pc_remote.py COM4
```

`ev3_test.py` beeps, then runs ports A, B, C, D for one second each to confirm the link and find the motor ports. `ev3_pc_remote.py` defaults to left motor **A** and right motor **D**; pass other ports as `py ev3_pc_remote.py COM4 B C` (left, right).

`ev3_test.py`는 삑 소리를 낸 뒤 포트 A, B, C, D를 1초씩 돌려 연결과 모터 포트를 확인합니다. `ev3_pc_remote.py`는 기본으로 왼쪽 모터 **A**, 오른쪽 모터 **D**를 씁니다. 다른 포트는 `py ev3_pc_remote.py COM4 B C`(왼쪽, 오른쪽)처럼 지정합니다.

| Key<br>키 | Action<br>동작 |
| --- | --- |
| W / S | Forward / back<br>전진 / 후진 |
| A / D | Spin left / right; with W or S, turn while driving<br>제자리 회전, W나 S와 함께 누르면 달리면서 회전 |
| 1–9, 0 | Top speed 10–90 %, 0 = 100 %<br>최고 속도 10~90%, 0은 100% |
| Q | Stop and quit<br>정지 후 종료 |

Keys are read with `GetAsyncKeyState`, so they work regardless of the Korean/English input mode. The start speed (`max_speed`, default 40 %) and turn ratio (`TURN`) are set at the top of `ev3_pc_remote.py`.

키는 `GetAsyncKeyState`로 읽기 때문에 한/영 상태와 상관없이 동작합니다. 시작 속도(`max_speed`, 기본 40%)와 회전 비율(`TURN`)은 `ev3_pc_remote.py` 위쪽에서 바꿉니다.

## Troubleshooting
## 문제 해결

- Text appears but the wheels do not move: the motor ports differ from the defaults. Check with `ev3_test.py`.
  글자는 나오는데 바퀴가 안 움직임: 모터 포트가 기본값과 다름. `ev3_test.py`로 확인.
- `!! 보내기 실패` or no reply: the Bluetooth link is stuck. Close every terminal, restart the EV3, and run `ev3_test.py` again.
  `!! 보내기 실패` 또는 응답 없음: 블루투스 연결이 꼬인 상태. 터미널을 모두 닫고 EV3를 껐다 켠 뒤 `ev3_test.py`부터 다시 실행.
