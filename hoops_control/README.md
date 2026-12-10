# Hoops control window
# Hoops 제어 창

One window for driving the EV3, setting the tilt servo and firing the shooting servo. It talks to the Arduino over USB or BLE: with [hoops_robot](../hoops_robot/README.md) on the Uno it controls tilt and shooter; with the unchanged [180° test sketch](../hoops_bluetooth_angle_180/README.md) it controls tilt only. The EV3 gets the same direct commands as [ev3_pc_remote](../ev3_pc_remote/README.md).

EV3 주행, 기울기 서보 설정, 발사 서보 발사를 한 창에서 합니다. 아두이노와 USB 또는 BLE로 통신합니다. Uno에 [hoops_robot](../hoops_robot/README.md)이 있으면 기울기와 발사를, 변경하지 않은 [180° 시험 스케치](../hoops_bluetooth_angle_180/README.md)가 있으면 기울기만 제어합니다. EV3에는 [ev3_pc_remote](../ev3_pc_remote/README.md)와 같은 직접 명령을 보냅니다.

## Setup
## 설치

The window needs a Python that includes Tk. On macOS, Homebrew's `python@3.12` with `python-tk@3.12` works; Homebrew's newest `python3` may lack Tk. From this folder:

Tk가 포함된 Python이 필요합니다. macOS에서는 Homebrew의 `python@3.12`와 `python-tk@3.12`가 동작하며, Homebrew의 최신 `python3`에는 Tk가 없을 수 있습니다. 이 폴더에서 실행하세요.

```bash
/opt/homebrew/opt/python@3.12/bin/python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python hoops_control.py
```

On Windows, use `py -3.12 -m venv .venv`, then `.venv\Scripts\python -m pip install -r requirements.txt` and `.venv\Scripts\python hoops_control.py`.

Windows에서는 `py -3.12 -m venv .venv` 후 `.venv\Scripts\python -m pip install -r requirements.txt`, `.venv\Scripts\python hoops_control.py`를 실행하세요.

## Tilt servo
## 기울기 서보

1. Choose **USB** (cable, port such as `/dev/cu.usbmodem…`) or **BLE** (press **Refresh** to scan, then pick the module advertising FFE0). Press **Connect**. The window sends only status queries (`?`, `F?`, `V`), so nothing moves. Over USB the Uno restarts when the port opens.
   With hoops_robot v2 the status line then shows the Uno's supply voltage. **Check power** asks again: the log warns below 4.5 V, and says so if the Uno restarted since the last check, which usually means a supply dip. See [running without USB](../hoops_robot/README.md#running-without-usb-standalone).
   **USB**(케이블, `/dev/cu.usbmodem…` 같은 포트) 또는 **BLE**(**Refresh**로 검색 후 FFE0을 알리는 모듈 선택)를 고르고 **Connect**를 누르세요. 창은 상태 질의(`?`, `F?`, `V`)만 보내므로 아무것도 움직이지 않습니다. USB에서는 포트를 열 때 Uno가 다시 시작됩니다.
   hoops_robot v2에서는 상태 줄에 Uno 전원 전압이 표시됩니다. **Check power**로 다시 물으면 4.5V 미만일 때 로그가 경고하고, 지난 확인 뒤 Uno가 재시작했으면(대개 전압 강하) 그렇게 알려 줍니다. [USB 없이 실행](../hoops_robot/README.md#running-without-usb-standalone)을 보세요.
2. **Start** sends `C`: the servo jumps to 90° at full speed. After that, the slider (sent when you let go), the ±1°/±5° steps, the preset buttons and ↑/↓ move it at the **Tilt speed**: 45°/s with the test sketch; with hoops_robot v4 set it in the window and press **Save to Arduino** (10–600°/s, stored on the Arduino).
   **Start**는 `C`를 보내며 서보가 최고 속도로 90°로 갑니다. 그다음 슬라이더(손을 뗄 때 전송), ±1°/±5° 단계, 미리 설정된 버튼, ↑/↓로 **Tilt speed**의 속도로 움직입니다. 시험 스케치에서는 45°/초이고, hoops_robot v4에서는 창에서 정한 뒤 **Save to Arduino**를 누르세요(10~600°/초, 아두이노에 저장).
3. **Allowed range** limits every angle the window sends. It must lie inside 60–170° and include 90°, because the sketch always starts at 90°. The window never sends less than 60°, and hoops_robot v3 refuses anything below 60° itself. The range is saved on this computer in `hoops_control_settings.json`, not on the Arduino. Commands typed into the **Arduino command** box are not limited.
   **Allowed range**는 창이 보내는 모든 각도를 제한합니다. 스케치가 항상 90°에서 시작하므로 60~170° 안에 있고 90°를 포함해야 합니다. 창은 60° 미만을 보내지 않으며, hoops_robot v3도 60° 미만을 스스로 거부합니다. 범위는 아두이노가 아니라 이 컴퓨터의 `hoops_control_settings.json`에 저장됩니다. **Arduino command** 칸에 직접 입력한 명령은 제한되지 않습니다.
4. **Hold here** sends `S` and then asks the Arduino where the servo stopped.
   **Hold here**는 `S`를 보낸 뒤 서보가 멈춘 위치를 아두이노에 묻습니다.

The window does not poll the Arduino: every SoftwareSerial reply can make the servo twitch. The position shown while moving is estimated from the tilt speed. Angles are servo angles, not the measured launch angle.

창은 아두이노 상태를 주기적으로 묻지 않습니다. SoftwareSerial 응답마다 서보가 떨릴 수 있기 때문입니다. 이동 중 표시되는 위치는 기울기 속도 기준의 추정값입니다. 각도는 측정된 발사 각도가 아니라 서보 각도입니다.

If the log says the Arduino restarted, the Uno lost power for a moment. Check the servo supply and shared ground, then press **Start** again.

로그에 아두이노가 다시 시작되었다고 나오면 Uno 전원이 잠깐 끊긴 것입니다. 서보 전원과 공통 GND를 점검한 뒤 **Start**를 다시 누르세요.

## Shooter
## 발사

Needs [hoops_robot](../hoops_robot/README.md) on the Uno; with the test sketch the panel shows "Not available". **Unhook the spring for the first tests.**

Uno에 [hoops_robot](../hoops_robot/README.md)이 필요합니다. 시험 스케치에서는 패널에 "Not available"이 표시됩니다. **첫 시험에서는 스프링을 빼세요.**

1. Tick **Armed**. Without it, nothing fires; it is cleared on every new connection.
   **Armed**를 체크하세요. 체크하지 않으면 발사되지 않으며, 새로 연결할 때마다 해제됩니다.
2. **Single shot** or **Space** fires once. Holding Space does not fire again; press it again after the shot has ended.
   **Single shot** 또는 **Space**로 한 발을 쏩니다. Space를 누르고 있어도 다시 쏘지 않으며, 발사가 끝난 뒤 다시 누르세요.
3. **Continuous** turns until **Stop continuous**, **Stop shooter**, **STOP ALL**/**Esc**, or until Armed is cleared. If the link drops, the Arduino stops by itself within 2 s.
   **Continuous**는 **Stop continuous**, **Stop shooter**, **STOP ALL**/**Esc** 또는 Armed 해제까지 돕니다. 연결이 끊기면 아두이노가 2초 안에 스스로 멈춥니다.
4. **Hall stop** (hoops_robot v5, sensor on D3): a shot ends at the next magnet or at the time, whichever comes first, so the time becomes the **Safety limit**. The window allows the next shot as soon as the Arduino reports the stop, and warns if no magnet came.
   **Hall stop**(hoops_robot v5, D3의 센서): 한 발은 다음 자석이나 시간 중 먼저 오는 쪽에서 끝나므로 시간은 **Safety limit**(안전 한도)가 됩니다. 아두이노가 정지를 알리면 창은 바로 다음 발사를 허용하고, 자석이 오지 않았으면 경고합니다.
5. **Fire at angle** (hoops_robot v7, needs Start and Armed): the tilt rises to the angle, waits **Wait** ms, the shooter runs **Run** ms, then the tilt returns below 105° while the shooter turns on to the magnet. **Save** stores Run and Wait on the Arduino. Set the allowed range to 60–104° to stay under 20 cm when moving by hand.
   **Fire at angle**(hoops_robot v7, Start와 Armed 필요): 기울기를 그 각도로 올리고 **Wait** ms 기다린 뒤 발사 모터를 **Run** ms 돌리고, 기울기는 105° 아래로 돌아가며 발사 모터는 자석까지 돕니다. **Save**는 Run과 Wait를 아두이노에 저장합니다. 손으로 움직일 때 20cm 아래에 있으려면 허용 범위를 60~104°로 두세요.
6. **Speed** (negative reverses) and **Shot time** are stored on the Arduino with **Save to Arduino**. Calibrate them as described in [hoops_robot](../hoops_robot/README.md#calibrating-a-shot).
   **Speed**(음수는 반대 방향)와 **Shot time**은 **Save to Arduino**로 아두이노에 저장됩니다. [hoops_robot](../hoops_robot/README.md#calibrating-a-shot)의 설명대로 보정하세요.

## EV3
## EV3

Pair the EV3 first (passkey `1234`), as described in [ev3_pc_remote](../ev3_pc_remote/README.md). On Windows, choose the **outgoing** COM port of `EV3 'Serial Port'`. On macOS, choose the `/dev/cu.EV3…` port if macOS created one; the EV3 link has so far only been used on Windows. Motor ports default to **A** (left) and **D** (right). On **Connect**, the EV3 beeps.

먼저 [ev3_pc_remote](../ev3_pc_remote/README.md)의 설명대로 EV3를 페어링하세요(비밀번호 `1234`). Windows에서는 `EV3 'Serial Port'`의 **송신(나가는)** COM 포트를 고르세요. macOS에서는 macOS가 만든 경우 `/dev/cu.EV3…` 포트를 고르세요. EV3 연결은 지금까지 Windows에서만 사용되었습니다. 모터 포트 기본값은 **A**(왼쪽), **D**(오른쪽)입니다. **Connect**를 누르면 EV3가 삑 소리를 냅니다.

| Key<br>키 | Action<br>동작 |
| --- | --- |
| W / S | Forward / back<br>전진 / 후진 |
| A / D | Spin left / right; with W or S, turn while driving<br>제자리 회전, W나 S와 함께 누르면 달리면서 회전 |
| 1–9, 0 | Top speed 10–90 %, 0 = 100 %<br>최고 속도 10~90%, 0은 100% |
| ↑ / ↓ | Tilt ±1°, with Shift ±5°<br>기울기 ±1°, Shift와 함께 ±5° |
| Space | Single shot (when Armed)<br>한 발 발사(Armed일 때) |
| Esc | Stop all<br>모두 정지 |

Keys work in Korean input mode too. If they stop working, click an empty spot in the window; keys typed into a text box do not drive.

한글 입력 상태에서도 키가 동작합니다. 키가 안 먹으면 창의 빈 곳을 클릭하세요. 입력 칸에 친 키로는 주행하지 않습니다.

## Stopping
## 정지

**STOP ALL** or **Esc** brakes both EV3 motors and sends `S`: the tilt servo holds its position and, with hoops_robot, the shooter stops. When the window loses focus, the robot stops driving. If Bluetooth drops while driving, the EV3 keeps its last speed, as with `ev3_pc_remote`: press **STOP ALL** after reconnecting, or switch the EV3 off.

**STOP ALL** 또는 **Esc**는 EV3 두 모터에 브레이크를 걸고 `S`를 보냅니다. 기울기 서보는 위치를 유지하고, hoops_robot이면 발사 서보도 멈춥니다. 창이 포커스를 잃으면 로봇은 주행을 멈춥니다. 주행 중 블루투스가 끊기면 `ev3_pc_remote`와 마찬가지로 EV3는 마지막 속도를 유지합니다. 재연결 후 **STOP ALL**을 누르거나 EV3를 끄세요.

## Tests
## 시험

```bash
.venv/bin/python -m unittest -v test_protocol
```

The tests check that the EV3 bytes match `ev3_pc_remote.py` exactly, and run both links against simulated devices. They do not replace a first test on the robot.

시험은 EV3 바이트가 `ev3_pc_remote.py`와 정확히 같은지 확인하고, 두 연결을 가상 장치에 대해 실행합니다. 로봇에서 하는 첫 시험을 대신하지는 않습니다.
