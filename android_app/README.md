# Android app for the Hoops robot and EV3
# Hoops 로봇·EV3 안드로이드 앱

`HoopsControl.apk` 3.0 controls two robots from one Android phone at the same time over Bluetooth Classic:

- **LEGO EV3** (stock firmware, no program on the brick): hold W/A/S/D buttons to drive, with a top-speed slider. Same direct commands as [`ev3_pc_remote`](../ev3_pc_remote/README.md).
- **Hoops**: [hoops_robot](../hoops_robot/README.md) (tilt and shooter) or the [180° test sketch](../hoops_bluetooth_angle_180/README.md) (tilt only), unchanged, through an **HC-05 or HC-06** module.

The app is a phone version of the [Hoops control window](../hoops_control/README.md): same tilt range and presets, same shooter commands. It only connects to **HC-05/HC-06** (Bluetooth Classic); it cannot reach the CC2541/ZS-040 BLE module. Chrome's Web Bluetooth supports BLE only, so these Bluetooth Classic devices need a native app. The app only sends commands; it cannot change the Arduino code. Not yet tested on a phone.

`HoopsControl.apk` 3.0은 안드로이드 폰 하나로 두 로봇을 일반 블루투스로 동시에 조종합니다.

- **LEGO EV3**(기본 펌웨어, EV3 쪽 프로그램 없음): W/A/S/D 버튼을 누르고 있는 동안 주행하며, 최고 속도를 슬라이더로 제한합니다. [`ev3_pc_remote`](../ev3_pc_remote/README.md)와 같은 직접 명령을 씁니다.
- **Hoops**: 수정하지 않은 [hoops_robot](../hoops_robot/README.md)(기울기와 발사) 또는 [180° 시험 스케치](../hoops_bluetooth_angle_180/README.md)(기울기만)를 **HC-05 또는 HC-06** 모듈로 조종합니다.

앱은 [Hoops 제어 창](../hoops_control/README.md)의 폰 버전입니다. 기울기 범위와 프리셋, 발사 명령이 같습니다. **HC-05/HC-06**(일반 블루투스)만 연결되며, CC2541/ZS-040 BLE 모듈에는 연결할 수 없습니다. 크롬의 웹 블루투스는 BLE만 지원하므로 일반 블루투스 기기에는 전용 앱이 필요합니다. 앱은 명령만 보내며 아두이노 코드를 바꿀 수 없습니다. 아직 실제 폰에서 시험하지 않았습니다.

Step-by-step guide for the competition (Korean): [USER_GUIDE_ko.md](USER_GUIDE_ko.md)

대회용 단계별 사용 설명서: [USER_GUIDE_ko.md](USER_GUIDE_ko.md)

## Wiring for Hoops
## Hoops 배선

The HC module takes the place of the CC2541 on the same pins. The sketches need no change: both talk at 9600 baud on D10/D11.

HC 모듈은 같은 핀에서 CC2541 자리에 들어갑니다. 두 스케치 모두 D10/D11에서 9600보드로 통신하므로 스케치는 바꾸지 않습니다.

| HC-05 / HC-06 | Uno |
| --- | --- |
| VCC / GND | 5 V / GND |
| TXD | D10 |
| RXD | D11 through 1 kΩ; also RXD to GND through 2 kΩ<br>D11에서 1kΩ을 거쳐 연결하고 RXD에서 GND로 2kΩ 연결 |

Keep the module on D10/D11. On D0/D1 an HC module can be used to upload sketches wirelessly. Servo power and grounds as in [hoops_robot](../hoops_robot/README.md#running-without-usb-standalone).

모듈은 D10/D11에 연결하세요. D0/D1에 연결하면 HC 모듈로 스케치를 무선 업로드할 수 있게 됩니다. 서보 전원과 GND는 [hoops_robot](../hoops_robot/README.md#running-without-usb-standalone)의 설명대로 연결하세요.

Without the resistors (German): [VERKABELUNG_OHNE_WIDERSTAENDE_de.md](VERKABELUNG_OHNE_WIDERSTAENDE_de.md)

저항 없이 배선할 때(독일어): [VERKABELUNG_OHNE_WIDERSTAENDE_de.md](VERKABELUNG_OHNE_WIDERSTAENDE_de.md)

## Install and pair
## 설치와 페어링

1. **If version 1.0 or 2.0 of the app is on the phone, uninstall it first.** 3.0 is signed with a new key, so it cannot install over them.
   **폰에 이 앱의 1.0이나 2.0이 있으면 먼저 삭제하세요.** 3.0은 새 키로 서명되어 그 위에 설치되지 않습니다.
2. Copy `HoopsControl.apk` to the phone and open it. Allow installing from this source when asked.
   `HoopsControl.apk`를 폰으로 옮겨 열고, 물어보면 이 출처의 설치를 허용합니다.
3. On the EV3: Settings → Bluetooth → check **Visibility** and **Bluetooth**, uncheck **iPhone/iPad/iPod**. Disconnect any PC.
   EV3: 설정 → Bluetooth → **Visibility**, **Bluetooth** 체크, **iPhone/iPad/iPod** 체크 해제. PC 연결은 끊습니다.
4. Pair the EV3 and the HC module in the phone's Bluetooth settings. EV3 passkey `1234` (confirm on the brick); HC PIN `1234` (`0000` on some HC-05).
   폰 블루투스 설정에서 EV3와 HC 모듈을 페어링합니다. EV3는 `1234`(EV3에서 확인), HC는 `1234`(일부 HC-05는 `0000`).
5. In the app, press **EV3 연결** and **Hoops (HC-05/06) 연결** and pick each device. Allow the Nearby devices permission the first time.
   앱에서 **EV3 연결**과 **Hoops (HC-05/06) 연결**을 눌러 각각 고릅니다. 처음 한 번은 근처 기기 권한을 허용합니다.

## EV3 driving
## EV3 주행

| Control<br>화면 | Action<br>동작 |
| --- | --- |
| ▲ W / ▼ S | Forward / back while held<br>누르는 동안 전진 / 후진 |
| ◀ A / ▶ D | Spin left / right; with W or S, turn while driving<br>제자리 회전, W나 S와 같이 누르면 달리면서 회전 |
| 최고 속도 slider | Top speed 10–100 % (default 40 %), speed-controlled<br>최고 속도 10~100%(기본 40%), 속도 제어 |
| 왼쪽 / 오른쪽 모터 | Motor ports, default A (left) and D (right)<br>모터 포트, 기본 왼쪽 A, 오른쪽 D |
| 앞뒤 반대 | Reverse both wheels if W drives backward<br>W를 눌렀는데 뒤로 가면 체크 |
| 삑 | Beep to check the link<br>연결 확인용 소리 |

Releasing the buttons or leaving the app stops the motors. If the Bluetooth link drops while driving, the EV3 keeps its last speed, so stop it by hand.

버튼에서 손을 떼거나 앱 화면을 벗어나면 모터가 멈춥니다. 주행 중 블루투스 연결이 끊기면 EV3는 마지막 속도로 계속 돌므로 손으로 멈추세요.

## Hoops tilt
## Hoops 기울기

On connect the app sends only `?` and `F?`; no motor moves. Press **C 가운데 (90°)** first. Angles are servo angles, not the measured launch angle.

연결되면 `?`와 `F?`만 보내며 모터는 움직이지 않습니다. 먼저 **C 가운데 (90°)**를 누르세요. 각도는 측정된 발사 각도가 아니라 서보 각도입니다.

| Control<br>화면 | Command<br>명령 |
| --- | --- |
| C | `C` (90°) |
| A / B / D / E | 30° / 60° / 120° / 150° |
| Slider, sent on release<br>슬라이더, 손을 떼면 전송 | `A10` – `A170`, 1° steps<br>1° 단위 |
| −5° −1° +1° +5° | `A<degrees>` from the current target<br>현재 목표에서 조금씩 |
| S 모두 정지 | `S`: tilt holds its position; with hoops_robot the shooter stops too<br>기울기는 위치 유지, hoops_robot이면 발사도 멈춤 |
| ? | `?` status (and `F?` with hoops_robot)<br>상태(hoops_robot이면 `F?`도) |

## Shooter
## 발사

Needs [hoops_robot](../hoops_robot/README.md) on the Uno. With the 180° test sketch the app shows that the shooter is not available and keeps its buttons off. **Unhook the spring for the first tests.**

Uno에 [hoops_robot](../hoops_robot/README.md)이 필요합니다. 180° 시험 스케치에서는 발사를 쓸 수 없다고 표시하고 버튼을 꺼 둡니다. **첫 시험에서는 스프링을 빼세요.**

| Control<br>화면 | Command<br>명령 |
| --- | --- |
| Armed | Nothing fires until it is ticked. Cleared on every new connection and when the app leaves the screen.<br>체크해야 발사됩니다. 새로 연결할 때와 앱 화면을 벗어날 때마다 해제됩니다. |
| F 한 발 | `F`: one timed shot<br>시간으로 정한 한 발 |
| FC 연속 시작 | `FC`, then `K` every 0.5 s while it runs<br>`FC` 후 도는 동안 0.5초마다 `K` |
| FX 연속 정지 | `FX` |
| 속도 / 시간 / 저장 | `FV-100`…`FV100` and `FT50`…`FT5000`, stored on the Arduino<br>아두이노에 저장 |

Continuous shooting stops when **FX** or **S** is pressed, when Armed is cleared, when the app leaves the screen, or by the Arduino itself 2 s after the link drops. Calibrate speed and shot time as described in [hoops_robot](../hoops_robot/README.md#calibrating-a-shot).

연속 발사는 **FX**나 **S**를 누를 때, Armed를 해제할 때, 앱 화면을 벗어날 때 멈추고, 연결이 끊기면 아두이노가 2초 안에 스스로 멈춥니다. 속도와 발사 시간은 [hoops_robot](../hoops_robot/README.md#calibrating-a-shot)의 설명대로 보정하세요.

Replies from both devices appear in the log at the bottom. If `Ready: send C or A90 first` appears unasked, the Uno restarted: check the servo supply and shared ground, then press **C** again.

두 기기의 응답은 화면 아래 기록에 표시됩니다. 묻지 않았는데 `Ready: send C or A90 first`가 나오면 Uno가 재시작한 것입니다. 서보 전원과 공통 GND를 점검한 뒤 **C**를 다시 누르세요.

## Build
## 빌드

`build.sh` builds the APK without Gradle using Android build-tools 34, the platform 34 `android.jar`, D8 from `r8.jar` 8.13 or later (D8 8.2 in build-tools 34 fails on this code) and a JDK. It creates a local `debug.keystore` the first time. The key is not in the repository (see `.gitignore`); keep it, because only an APK signed with the same key installs as an update. An APK built with another key needs the old app uninstalled first.

`build.sh`는 Gradle 없이 Android build-tools 34, platform 34의 `android.jar`, `r8.jar` 8.13 이상의 D8(build-tools 34에 든 D8 8.2는 이 코드에서 실패함), JDK로 APK를 만듭니다. 처음 실행하면 로컬 `debug.keystore`를 만듭니다. 이 키는 저장소에 넣지 않으며(`.gitignore` 참고), 같은 키로 서명한 APK만 업데이트로 설치되므로 잘 보관하세요. 다른 키로 빌드한 APK는 기존 앱을 지운 뒤 설치해야 합니다.
