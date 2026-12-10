# Hoops robot: tilt servo and shooting servo
# Hoops 로봇: 기울기 서보와 발사 서보

The tilt part behaves like the [180° test sketch](../hoops_bluetooth_angle_180/README.md): same pins, pulse widths, commands and replies. Since v3 the tilt pulse comes from the Uno's Timer1 hardware instead of the Servo library. Bluetooth traffic used to stretch single pulses, so the tilt servo twitched on each command; with hardware pulses it no longer can. This sketch adds the **360° continuous-rotation servo on D6** that turns the partial pinion. The test sketch stays as it is; upload it again at any time to go back.

기울기 부분은 [180° 시험 스케치](../hoops_bluetooth_angle_180/README.md)와 같이 동작합니다: 핀, 펄스 폭, 명령, 응답이 같습니다. v3부터 기울기 펄스는 Servo 라이브러리 대신 Uno의 Timer1 하드웨어가 만듭니다. 전에는 블루투스 통신이 펄스 하나하나를 늘여 명령마다 기울기 서보가 떨렸지만, 하드웨어 펄스에서는 그럴 수 없습니다. 이 스케치는 부분 피니언을 돌리는 **D6의 360° 연속 회전 서보**를 더합니다. 시험 스케치는 그대로 두며, 언제든 다시 업로드해 되돌릴 수 있습니다.

## Wiring
## 배선

Same as the test sketch, plus:

시험 스케치와 같고, 다음을 추가합니다.

| Connection<br>연결 | Pin or supply<br>핀 또는 전원 |
| --- | --- |
| 360° servo signal (orange/yellow)<br>360° 서보 신호(주황/노랑) | Uno D6 |
| 360° servo power (red)<br>360° 서보 전원(빨강) | The same separate 5–6 V supply as the tilt servo, at least 3 A for both, better 5 A<br>기울기 서보와 같은 별도의 5~6V 전원, 두 서보 합쳐 최소 3A, 가능하면 5A |
| 360° servo ground (brown/black)<br>360° 서보 GND(갈색/검정) | Supply ground **and** Uno GND<br>전원 GND **및** Uno GND |

A 470–1000 µF capacitor across the servo supply, close to the servos, reduces the voltage dips that can restart the Uno.

Hall sensor for the shot (optional, v5):

홀 센서로 발사 정지(선택, v5):

| KY-003 | Uno |
| --- | --- |
| S (signal)<br>S(신호) | D3 (D2 also works after changing `HALL_PIN`)<br>D3(`HALL_PIN`을 바꾸면 D2도 가능) |
| middle (+)<br>가운데(+) | 5V or IOREF (5 V on the Uno R3); the A3144 needs at least 4.5 V<br>5V 또는 IOREF(Uno R3에서 5V); A3144는 최소 4.5V 필요 |
| − | GND |

Mount a magnet on the pinion so that it passes the sensor where the pinion should rest, in the gap without teeth; one magnet per gap. The A3144 reacts to one pole only: if the module's LED stays dark with the magnet in front, turn the magnet over. Keep the gap at about 2–5 mm.

피니언이 톱니 없는 구간에서 멈출 자리에서 센서 앞을 지나가도록 자석을 다세요. 구간마다 자석 하나입니다. A3144는 한 극에만 반응하므로, 자석을 앞에 두어도 모듈 LED가 켜지지 않으면 자석을 뒤집으세요. 간격은 약 2~5mm로 두세요.

서보 가까이에서 서보 전원 양단에 470~1000µF 커패시터를 달면 Uno를 다시 시작하게 만드는 전압 강하가 줄어듭니다.

## Running without USB (standalone)
## USB 없이 실행(단독 동작)

Nothing moves at power-on. Both servo pins stay LOW, with no pulses, until the control window (over USB or BLE) sends `C` or `A90` for the tilt, or `F` or `FC` for the shooter. The status queries the window sends when it connects (`?`, `F?`, `V`) move nothing either.

전원을 켜도 아무것도 움직이지 않습니다. 제어 창이 (USB나 BLE로) 기울기에 `C` 또는 `A90`, 발사에 `F` 또는 `FC`를 보낼 때까지 두 서보 핀은 펄스 없이 LOW로 있습니다. 창이 연결할 때 보내는 상태 질의(`?`, `F?`, `V`)도 아무것도 움직이지 않습니다.

Check this before running on the robot's own power:

로봇 자체 전원으로 돌리기 전에 다음을 확인하세요.

1. **A direct wire from the servo supply ground to Uno GND.** Without it a servo may turn the wrong way or barely react. The fault can vanish as soon as USB is plugged in, because the laptop then joins the grounds.
   **서보 전원 GND에서 Uno GND로 직접 연결한 선.** 없으면 서보가 반대로 돌거나 거의 반응하지 않을 수 있습니다. 노트북이 GND를 이어 주므로 USB를 꽂으면 증상이 사라질 수 있습니다.
2. **Power for the Uno**, one of:
   **Uno 전원**, 다음 중 하나:
   - the same supply as the servos, set to 5.0 V (at most 5.5 V), into the **5V pin**; never 6 V into the 5V pin
     서보와 같은 전원을 5.0V(최대 5.5V)로 맞춰 **5V 핀**에 연결; 5V 핀에 6V는 절대 넣지 마세요
   - 7–12 V into **VIN** or the barrel jack
     7~12V를 **VIN** 또는 DC 잭에 연결
   - a USB power bank in the USB socket
     USB 소켓에 보조 배터리 연결
3. **With a shared supply**, run one wire pair from the supply terminals to the Uno and a separate pair to the servos, and set the current limit to at least 3 A. If the servos' current runs through the Uno's wires, or the limit cuts in, the voltage drops when the shooter starts and the Uno restarts.
   **전원을 함께 쓸 때**는 전원 단자에서 Uno로 한 쌍, 서보로 다른 한 쌍의 선을 따로 연결하고 전류 제한을 최소 3A로 맞추세요. 서보 전류가 Uno 선을 지나가거나 전류 제한이 걸리면 발사 서보가 돌기 시작할 때 전압이 떨어져 Uno가 다시 시작합니다.
4. **If the Uno is fed through the 5V pin and you plug in USB**, unplug the 5V wire first and keep GND connected, so that two 5 V sources do not work against each other.
   **Uno를 5V 핀으로 공급하면서 USB를 꽂을 때**는 두 5V 전원이 서로 부딪히지 않도록 5V 선을 먼저 빼고 GND는 연결해 두세요.
5. Optional: a 10 kΩ resistor from D9 to GND and one from D6 to GND keep the signals low during the moment the Uno starts, while its pins are not yet driven.
   선택: D9-GND, D6-GND에 각각 10kΩ 저항을 달면 Uno가 시작하면서 핀을 아직 구동하지 않는 순간에도 신호가 LOW로 유지됩니다.

Then check with `V`, or **Check power** in the control window: `vcc` should read about 4.8–5.1 V, and `up` (seconds since start) should keep growing. If `up` starts again from a small number, the Uno restarted.

그다음 `V` 또는 제어 창의 **Check power**로 확인하세요. `vcc`는 약 4.8~5.1V여야 하고 `up`(시작 후 초)은 계속 늘어나야 합니다. `up`이 작은 수부터 다시 시작하면 Uno가 재시작한 것입니다.

## Commands
## 명령

The tilt commands of the test sketch work the same (`C`, `B`–`E`, `?`), except that the robot **never goes below 60°**: it accepts `A60`–`A170` and refuses `A` (30°) and anything below `A60` with `ERR: use A60 through A170`. Added:

시험 스케치의 기울기 명령(`C`, `B`~`E`, `?`)은 같게 동작하지만, 로봇은 **60° 아래로 절대 가지 않습니다**: `A60`~`A170`만 받고, `A`(30°)와 `A60` 미만은 `ERR: use A60 through A170`으로 거부합니다. 추가된 명령:

| Input + Enter<br>입력 후 Enter | Action<br>동작 |
| --- | --- |
| `F` | Single shot: turn at the shot speed for the shot time, then stop<br>한 발: 발사 속도로 발사 시간만큼 돌린 뒤 정지 |
| `FC` | Continuous shooting until `FX` or `S`<br>`FX` 또는 `S`까지 연속 발사 |
| `FX` | Stop the shooting servo<br>발사 서보 정지 |
| `FV-100` … `FV100` | Shot speed in %; negative reverses the direction<br>발사 속도(%), 음수는 반대 방향 |
| `FT50` … `FT5000` | Shot time in ms<br>발사 시간(ms) |
| `F?` | Shooter status, speed and shot time<br>발사 상태, 속도, 발사 시간 |
| `FH1` / `FH0` | Hall stop on / off, stored in EEPROM; on by default, `FH0` only as a fallback if the sensor fails. On: a single shot ends when the next magnet reaches the sensor and reports `INFO: hall stop after ms 312`; the shot time `FT` is then only the safety limit (`INFO: no magnet, stopped after ms …`)<br>홀 정지 켜기/끄기, EEPROM에 저장; 기본은 켜짐이며 `FH0`은 센서 고장 시 대비용입니다. 켜면 한 발은 다음 자석이 센서에 오면 끝나고 `INFO: hall stop after ms 312`를 보냅니다. 발사 시간 `FT`는 안전 한도일 뿐입니다(`INFO: no magnet, stopped after ms …`) |
| `P60` … `P170` | Angle shot: the tilt rises to the angle, waits `PW` ms, the shooter runs `PT` ms (magnets ignored), then the tilt returns to where it was, but at most to 104° (below 105° the robot stays under 20 cm), while the shooter turns on to the next magnet. Needs `C` first. Ends with `INFO: angle shot done, tilt A…`; `S` or `FX` abort it and hold the tilt where it is<br>각도 발사: 기울기를 그 각도로 올리고 `PW` ms 기다린 뒤 발사 모터를 `PT` ms(자석 무시) 돌리고, 기울기는 원래 각도(최대 104°, 105° 아래에서 로봇은 20cm 아래)로 돌아가며 발사 모터는 다음 자석까지 돕니다. 먼저 `C`가 필요합니다. 끝나면 `INFO: angle shot done, tilt A…`; `S`나 `FX`는 중단하고 기울기를 그 자리에 유지합니다 |
| `PT100` … `PT10000` | Angle shot run time in ms, stored in EEPROM; default 2000<br>각도 발사 실행 시간(ms), EEPROM에 저장; 기본값 2000 |
| `PW0` … `PW3000` | Wait at the angle before the shooter starts, in ms, stored in EEPROM; default 100<br>발사 모터 시작 전 각도에서 기다리는 시간(ms), EEPROM에 저장; 기본값 100 |
| `P?` | Angle shot settings and state, e.g. `ANGLESHOT run=2000 wait=100 limit=A104 state=idle`<br>각도 발사 설정과 상태. 예: `ANGLESHOT run=2000 wait=100 limit=A104 state=idle` |
| `FH?` | Hall stop setting and whether the sensor sees a magnet now, e.g. `HALL on=1 magnet=0`<br>홀 정지 설정과 지금 센서가 자석을 보는지. 예: `HALL on=1 magnet=0` |
| `S` | Tilt holds its position **and** the shooter stops<br>기울기는 위치를 유지하고 **발사 서보도** 정지 |
| `K` | Keepalive, no reply<br>연결 유지 신호, 응답 없음 |
| `V` | Firmware version, shooter direction, the Uno's supply voltage in mV (about ±10 %) and seconds since start, e.g. `ROBOT fw=7 dir=-1 vcc=4980 up=12`<br>펌웨어 버전, 발사 방향, Uno 전원 전압(mV, 약 ±10%), 시작 후 초. 예: `ROBOT fw=7 dir=-1 vcc=4980 up=12` |
| `R10` … `R600` | Tilt speed in °/s, stored in EEPROM; default 120 (the test sketch moves at 45). The servo cannot go faster than its own top speed (about 300°/s under load)<br>기울기 속도(°/초), EEPROM에 저장; 기본값 120(시험 스케치는 45). 서보 자체 최고 속도(부하 시 약 300°/초)보다 빠를 수는 없습니다 |
| `R?` | Tilt speed, e.g. `TILT speed=120`<br>기울기 속도. 예: `TILT speed=120` |

Speed and shot time are stored in EEPROM and survive a restart. Defaults: 100 % and 600 ms.

속도와 발사 시간은 EEPROM에 저장되어 재시작 후에도 남습니다. 기본값: 100%, 600ms.

**Continuous shooting stops by itself** when no line arrives for 2 s, and the sketch then reports `INFO: shooter off, no keepalive`. The control window sends `K` every 0.5 s while shooting continuously. In a plain terminal, `FC` therefore runs for only 2 s after your last input.

**연속 발사는 2초 동안 아무 줄도 오지 않으면 스스로 멈추며**, 스케치는 `INFO: shooter off, no keepalive`를 보냅니다. 제어 창은 연속 발사 중 0.5초마다 `K`를 보냅니다. 따라서 일반 터미널에서는 `FC`가 마지막 입력 후 2초만 돕니다.

When it stops, the sketch sends the 1500 µs stop pulse for 0.3 s and then switches the signal off. There is no sensor on the pinion: a shot is timed, not measured.

정지할 때 스케치는 1500µs 정지 펄스를 0.3초 보낸 뒤 신호를 끕니다. 피니언에는 센서가 없으므로 한 발은 측정이 아니라 시간으로 정해집니다.

## Calibrating a shot
## 한 발 보정

1. **Unhook the spring** and send `F`. Check the direction. `SHOOTER_DIRECTION` in the sketch is `-1` because the first robot test turned the wrong way with `+1`; if it turns the wrong way after remounting, flip it or use a negative speed (`FV-100`).
   **스프링을 빼고** `F`를 보내세요. 방향을 확인하세요. 로봇에서 첫 시험 때 `+1`로 반대로 돌아서 스케치의 `SHOOTER_DIRECTION`은 `-1`입니다. 다시 장착한 뒤 반대로 돌면 이 값을 바꾸거나 음수 속도(`FV-100`)를 쓰세요.
2. Adjust `FT` until one shot turns the pinion from the end of one toothed section to the end of the next, so it stops in the gap without teeth. With two toothed sections, that is half a turn.
   한 발에 피니언이 한 톱니 구간의 끝에서 다음 구간의 끝까지 돌아 톱니 없는 구간에서 멈추도록 `FT`를 조정하세요. 톱니 구간이 두 개면 반 바퀴입니다.
3. Hook the spring back in and check again: the load slows the servo, so the shot time usually has to grow a little.
   스프링을 다시 걸고 확인하세요. 부하 때문에 서보가 느려지므로 보통 발사 시간을 조금 늘려야 합니다.

The timing drifts over many shots. If the pinion stops inside a toothed section, send a short shot to move it back into the gap. A switch on the pinion would make each shot exact; ask if you want to add one.

여러 발을 쏘면 시간이 조금씩 어긋납니다. 피니언이 톱니 구간 안에서 멈추면 짧게 한 발을 보내 톱니 없는 구간으로 옮기세요. 피니언에 스위치를 달면 매 발이 정확해집니다. 추가하려면 요청하세요.

v3 (Timer1 pulses) was tested on the robot over BLE with the HC-06: the tilt servo no longer twitches on commands or status queries.

v3(Timer1 펄스)는 로봇에서 HC-06으로 BLE 시험을 했습니다: 기울기 서보가 명령이나 상태 질의에서 더 이상 떨리지 않습니다.
