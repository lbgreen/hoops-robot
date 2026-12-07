# Hoops: Set a 180° servo angle over BLE
# Hoops: BLE로 180° 서보 각도 설정

Same commands and wiring as the [270° angle sketch](../hoops_bluetooth_angle/README.md), recalibrated for a **180° positional servo**. The 270° sketch maps 0–270° to 500–2500 µs; on a 180° servo that reads 1000–2000 µs as 0–180°, its commands move about 1.33× too far and `A`/`E` drive the servo into its end stops.

[270° 각도 제어 스케치](../hoops_bluetooth_angle/README.md)와 명령·배선은 같고, **180° 위치 제어 서보** 기준으로 다시 맞춘 버전입니다. 270° 스케치는 0~270°를 500~2500µs로 보내므로, 1000~2000µs를 0~180°로 받는 180° 서보에서는 명령보다 약 1.33배 더 움직이고 `A`/`E`에서 서보가 끝 위치에 부딪힙니다.

| Input + Enter<br>입력 후 Enter | Action<br>동작 |
| --- | --- |
| `C` | Center at 90°; required as the first movement command<br>90°로 중앙 정렬하며 첫 이동 명령으로 필요 |
| `A` / `B` / `D` / `E` | 30° / 60° / 120° / 150° |
| `A10` through `A170` | Custom angle<br>임의 각도 |
| `S` | Stop movement and hold the current position<br>움직임을 멈추고 현재 위치 유지 |
| `?` | Show the target angle and current pulse width<br>목표 각도와 현재 펄스 폭 표시 |

`PULSE_0_US` and `PULSE_180_US` default to 1000 and 2000 µs, the common spec. Check with the servo detached: from `C`, `A30` should move about 60° and stop. If it moves too little, measure and try 500 and 2500. If the servo buzzes at an end, send `C` and narrow `MIN_ANGLE`/`MAX_ANGLE`. Not yet tested on hardware.

`PULSE_0_US`와 `PULSE_180_US`의 기본값은 일반 사양인 1000, 2000µs입니다. 서보를 기구에서 분리하고 확인하세요. `C`에서 `A30`을 보내면 약 60° 움직이고 멈춰야 합니다. 덜 움직이면 각도를 재 보고 500, 2500으로 바꿔 보세요. 끝에서 지잉 소리가 나면 `C`를 보내고 `MIN_ANGLE`/`MAX_ANGLE`을 좁히세요. 아직 실제 하드웨어에서 시험하지 않았습니다.
