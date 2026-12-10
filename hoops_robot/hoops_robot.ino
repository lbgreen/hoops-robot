#include <EEPROM.h>
#include <SoftwareSerial.h>

// Hoops robot: the tilt servo as in hoops_bluetooth_angle_180, plus the
// 360-degree shooting servo on D6. Pins, pulse widths, commands and replies of the
// tilt part are the same as in that test sketch, which stays as it is. Since v3 the
// tilt pulse comes from Timer1 hardware instead of the Servo library, so serial
// traffic can no longer stretch it (that made the tilt servo twitch on each command).
// Hoops 로봇: hoops_bluetooth_angle_180과 같은 기울기 서보에 D6의 360도 발사 서보를
// 더했습니다. 기울기 부분의 핀, 펄스 폭, 명령, 응답은 시험 스케치와 같으며 시험
// 스케치는 그대로 둡니다. v3부터 기울기 펄스는 Servo 라이브러리 대신 Timer1 하드웨어가
// 만들므로 시리얼 통신이 펄스를 늘이지 못합니다(명령마다 서보가 떨리던 원인).

// 180-degree positional servo (MG996R 180) on D9.
// 180도 위치 제어 서보(MG996R 180도형)를 D9에 연결합니다.
// Bluetooth Low Energy: CC2541/ZS-040 UART on D10/D11 at 9600 baud.
// 저전력 블루투스: CC2541/ZS-040 UART를 D10/D11에 9600보드로 연결합니다.
// Must stay D9: the tilt pulse is Timer1 output OC1A.
// D9 고정: 기울기 펄스는 Timer1 출력 OC1A입니다.
const byte SERVO_PIN = 9;
// Arduino RX <- module TXD.
// Arduino RX는 모듈 TXD에서 신호를 받습니다.
const byte BT_RX_PIN = 10;
// Arduino TX -> 1k/2k voltage divider -> module RXD.
// Arduino TX는 1k/2k 전압 분배기를 거쳐 모듈 RXD에 연결됩니다.
const byte BT_TX_PIN = 11;
// 360-degree continuous-rotation servo that turns the partial pinion.
// 부분 피니언을 돌리는 360도 연속 회전 서보.
// Must stay D6: the Timer1 interrupts switch PORTD bit 6.
// D6 고정: Timer1 인터럽트가 PORTD 비트 6을 바꿉니다.
const byte SHOOTER_PIN = 6;
// KY-003 hall sensor (A3144) on D3 = INT1: LOW while a magnet is in front of it.
// D2 (INT0) works the same; other pins have no interrupt left (SoftwareSerial).
// The magnet marks the pinion's resting place in the gap without teeth.
// D3(INT1)의 KY-003 홀 센서(A3144): 자석이 앞에 있으면 LOW입니다.
// D2(INT0)도 똑같이 되며, 다른 핀에는 남은 인터럽트가 없습니다(SoftwareSerial).
// 자석은 톱니 없는 구간에서 피니언이 멈출 자리를 표시합니다.
const byte HALL_PIN = 3;
// Reported by V; raise it with every change uploaded to the robot.
// V로 보고되며, 로봇에 올리는 변경마다 올리세요.
const byte FIRMWARE_VERSION = 7;

// Pulse width for 0 and 180 degrees. 1000..2000 us is the common spec;
// if A10/A170 do not reach the ends, try 500..2500 after measuring.
// 0도와 180도에 해당하는 펄스 폭. 일반 사양은 1000..2000us입니다.
// A10/A170이 끝까지 안 가면 각도기로 재 보고 500..2500 등으로 바꾸세요.
const int PULSE_0_US = 1000;
const int PULSE_180_US = 2000;
// Never below 60 degrees on the robot (the test sketch allows 10); 170 leaves
// room before the servo's mechanical stop. Preset A (30) is therefore refused.
// 로봇에서는 60도 아래로 절대 가지 않습니다(시험 스케치는 10도). 170도는 서보의
// 기계적 끝 위치에 여유를 둡니다. 그래서 프리셋 A(30도)는 거부됩니다.
const int MIN_ANGLE = 60;
const int MAX_ANGLE = 170;
const int CENTER_ANGLE = 90;
// The tilt ramps toward its target once per servo period. Speed in degrees per
// second, set with R<deg/s> and kept in EEPROM. Default 120 so that up, shot and
// down fit into 3 s; the test sketch moves at 45 (5 us every 20 ms). Above what the servo can do (about 300 deg/s under load)
// the servo simply moves at its own top speed.
// 기울기는 서보 주기마다 목표 쪽으로 이동합니다. 속도는 초당 도이며 R<deg/s>로
// 정하고 EEPROM에 저장됩니다. 기본값 120은 올리기, 발사, 내리기가 3초 안에 들어가도록
// 정했습니다. 시험 스케치는 45(20ms마다 5us)로 움직입니다. 서보가
// 낼 수 있는 속도(부하 시 약 300도/초)보다 크면 서보는 자기 최고 속도로 움직입니다.
const unsigned long STEP_INTERVAL_MS = 20;
const int MIN_TILT_SPEED = 10;
const int MAX_TILT_SPEED = 600;
const int DEFAULT_TILT_SPEED = 120;
const int TILT_EEPROM_ADDRESS = 8;
const uint16_t TILT_MAGIC = 0x5452;
struct TiltSettings {
  uint16_t magic;
  uint16_t speed;
};

// Shooting servo: speed -100..100 % means STOP_US -/+ 500 us; negative reverses.
// 발사 서보: 속도 -100..100%는 STOP_US -/+500us이며, 음수는 반대 방향입니다.
const int SHOOTER_STOP_US = 1500;
const int SHOOTER_SPAN_US = 500;
// Which way a positive speed turns: -1 since the first test on the robot, where +1
// turned the pinion the wrong way. Flip it if the servo is mounted the other way.
// 양수 속도의 회전 방향: 로봇에서 첫 시험 때 +1이 피니언을 반대로 돌려 -1로 했습니다.
// 서보를 반대로 장착하면 바꾸세요.
const int SHOOTER_DIRECTION = -1;
const int MIN_SHOT_MS = 50;
const int MAX_SHOT_MS = 5000;
// Continuous shooting stops when no line (for example K) arrives for this long.
// 이 시간 동안 아무 줄(예: K)도 오지 않으면 연속 발사를 멈춥니다.
const unsigned long KEEPALIVE_TIMEOUT_MS = 2000;
// On stop, send the stop pulse briefly, then switch the signal off.
// 정지할 때 정지 펄스를 잠깐 보낸 뒤 신호를 끕니다.
const unsigned long RELEASE_AFTER_MS = 300;

// Shot speed and duration survive a restart.
// 발사 속도와 시간은 재시작 후에도 남습니다.
const uint16_t SHOOTER_MAGIC = 0x5332;
struct ShooterSettings {
  uint16_t magic;
  int8_t speed;
  uint16_t shotMs;
};
const ShooterSettings DEFAULT_SHOOTER = {SHOOTER_MAGIC, 100, 600};

// Hall stop (FH1): a single shot ends when the next magnet reaches the sensor;
// the shot time (FT) is then only the safety limit, whichever comes first. On by
// default; FH0 times the shot as before, as a fallback if the sensor fails. The
// setting survives a restart.
// 홀 정지(FH1): 한 발은 다음 자석이 센서에 오면 끝나고, 발사 시간(FT)은 안전
// 한도이며, 먼저 오는 쪽에서 멈춥니다. 기본은 켜짐이며, 센서가 고장 나면 FH0으로
// 전처럼 시간으로 쏩니다. 재시작 후에도 남습니다.
const int HALL_EEPROM_ADDRESS = 12;
const uint16_t HALL_MAGIC = 0x484C;
struct HallSettings {
  uint16_t magic;
  byte on;
};
// The sensor must see no magnet this long before a magnet can end the shot, so
// the magnet the pinion starts on does not stop it at once.
// 센서가 이 시간 동안 자석을 보지 않아야 자석이 발사를 끝낼 수 있습니다. 그래서
// 피니언이 처음 서 있던 자석에서 바로 멈추지 않습니다.
const unsigned long HALL_ARM_MS = 30;

// Angle shot (P<angle>): raise the tilt to the angle, wait (PW) until the servo has
// really got there and settled, run the shooter for the run time (PT, magnets
// ignored), then lower the tilt and let the shooter turn on to
// the next magnet. The tilt returns to where it was, but always below
// HEIGHT_LIMIT_ANGLE, under which the robot stays below 20 cm.
// 각도 발사(P<angle>): 기울기를 그 각도로 올리고, 서보가 실제로 도착해 멈출 때까지
// 기다린 뒤(PW), 발사 모터를 실행 시간(PT, 자석 무시)만큼 돌리고, 기울기를 내리면서 발사 모터는 다음 자석까지 계속 돕니다.
// 기울기는 원래 각도로 돌아가지만 항상 HEIGHT_LIMIT_ANGLE 아래입니다. 그 아래에서
// 로봇은 20cm 아래에 있습니다.
const int HEIGHT_LIMIT_ANGLE = 105;
const int ANGLE_SHOT_EEPROM_ADDRESS = 16;
const uint16_t ANGLE_SHOT_MAGIC = 0x4153;
const unsigned int MIN_RUN_MS = 100;
const unsigned int MAX_RUN_MS = 10000;
struct AngleShotSettings {
  uint16_t magic;
  uint16_t runMs;
};
// The pulse reaches the angle before the servo does; this wait lets the servo
// catch up and the launcher stop swinging before the shooter starts.
// 펄스가 서보보다 먼저 각도에 도달합니다. 이 대기 시간 동안 서보가 따라오고
// 발사대 흔들림이 멈춘 뒤 발사 모터가 시작합니다.
const int ANGLE_WAIT_EEPROM_ADDRESS = 20;
const uint16_t ANGLE_WAIT_MAGIC = 0x5057;
const unsigned int MAX_WAIT_MS = 3000;
struct AngleWaitSettings {
  uint16_t magic;
  uint16_t waitMs;
};

enum SequencePhase : byte {
  SEQ_IDLE,
  SEQ_RAISE,
  SEQ_SETTLE,
  SEQ_SPIN,
  SEQ_RETURN
};

enum ShooterMode : byte {
  SHOOTER_OFF,
  SHOOTER_SHOT,
  SHOOTER_CONTINUOUS,
  SHOOTER_SEQUENCE,
  SHOOTER_STOPPING
};

SoftwareSerial bluetooth(BT_RX_PIN, BT_TX_PIN);

struct InputState {
  char line[8] = {};
  byte length = 0;
  bool invalid = false;
};

InputState usbInput;
InputState btInput;
bool positioned = false;
int currentUs = 1500;
int targetUs = 1500;
int targetAngle = CENTER_ANGLE;
unsigned long lastStep = 0;
TiltSettings tilt = {TILT_MAGIC, DEFAULT_TILT_SPEED};
// Ramp in thousandths of a microsecond, so every speed is exact on average.
// 1/1000us 단위로 이동량을 계산해 모든 속도가 평균적으로 정확합니다.
long stepMilliUs = 0;
long stepRemainder = 0;

ShooterSettings shooter;
ShooterMode shooterMode = SHOOTER_OFF;
unsigned long shooterSince = 0;
unsigned long lastLineMs = 0;

HallSettings hall = {HALL_MAGIC, 1};
volatile bool hallArmed = false;
volatile bool hallHit = false;
unsigned long hallClearSince = 0;

AngleShotSettings angleShot = {ANGLE_SHOT_MAGIC, 2000};
AngleWaitSettings angleWait = {ANGLE_WAIT_MAGIC, 100};
SequencePhase seqPhase = SEQ_IDLE;
int seqAngle = CENTER_ANGLE;
int seqReturnAngle = CENTER_ANGLE;
unsigned long seqSince = 0;

const long PULSE_SPAN_US = PULSE_180_US - PULSE_0_US;

// ---- Servo signals from Timer1 / Timer1로 만드는 서보 신호 ---------------------
// Fast PWM mode 14, prescaler 8: 0.5 us per tick, 20 ms period.
// Tilt (D9 = OC1A): the hardware switches the pin, no interrupt involved, so
// SoftwareSerial, which blocks interrupts for about 1 ms per byte, cannot disturb it.
// Shooter (D6): set high at the period start and low at OCR1B by two short
// interrupts; serial traffic can still stretch these pulses a little, which only
// changes the speed of the continuous-rotation servo for a moment.
// D10 (OC1B) stays a plain input for the Bluetooth module.
// 고속 PWM 모드 14, 분주비 8: 틱당 0.5us, 주기 20ms.
// 기울기(D9 = OC1A): 하드웨어가 핀을 직접 바꾸고 인터럽트가 없으므로, 바이트마다 약
// 1ms 동안 인터럽트를 막는 SoftwareSerial이 펄스를 흔들 수 없습니다.
// 발사(D6): 주기 시작에 HIGH, OCR1B에서 LOW로 짧은 인터럽트 두 개가 바꿉니다. 시리얼
// 통신이 이 펄스를 조금 늘일 수 있지만, 연속 회전 서보의 속도가 잠깐 바뀔 뿐입니다.
// D10(OC1B)은 블루투스 모듈용 일반 입력으로 남습니다.
const unsigned int SERVO_PERIOD_TICKS = 40000;
const int SERVO_MIN_US = 500;
const int SERVO_MAX_US = 2500;
volatile bool shooterPulsing = false;

void setupServoTimer() {
  TCCR1A = _BV(WGM11);
  TCCR1B = _BV(WGM13) | _BV(WGM12) | _BV(CS11);
  ICR1 = SERVO_PERIOD_TICKS - 1;
  OCR1A = 1500 * 2;
  OCR1B = 1500 * 2;
  TIFR1 = _BV(TOV1) | _BV(OCF1B);
  TIMSK1 = _BV(TOIE1) | _BV(OCIE1B);
}

ISR(TIMER1_OVF_vect) {
  if (shooterPulsing) PORTD |= _BV(PORTD6);
}

ISR(TIMER1_COMPB_vect) {
  PORTD &= ~_BV(PORTD6);
}

unsigned int usToTicks(int us) {
  return constrain(us, SERVO_MIN_US, SERVO_MAX_US) * 2;
}

void tiltWrite(int us) {
  OCR1A = usToTicks(us);
}

// The first pulse starts with the next period, with the width already set.
// 첫 펄스는 다음 주기부터, 이미 정한 폭으로 나갑니다.
void tiltAttach() {
  TCCR1A |= _BV(COM1A1);
}

void shooterWrite(int us) {
  unsigned int ticks = usToTicks(us);
  noInterrupts();
  OCR1B = ticks;
  interrupts();
}

int angleToPulse(int angle) {
  return PULSE_0_US + (long(angle) * PULSE_SPAN_US + 90L) / 180L;
}

int pulseToAngle(int us) {
  return (long(us - PULSE_0_US) * 180L + PULSE_SPAN_US / 2) / PULSE_SPAN_US;
}

int presetAngle(char command) {
  switch (command) {
    case 'A': case 'a': return 30;
    case 'B': case 'b': return 60;
    case 'C': case 'c': return 90;
    case 'D': case 'd': return 120;
    case 'E': case 'e': return 150;
    default: return -1;
  }
}

// ---- Tilt speed / 기울기 속도 ----------------------------------------------------

void setTiltSpeed(int speed) {
  tilt.speed = speed;
  stepMilliUs = long(speed) * PULSE_SPAN_US * STEP_INTERVAL_MS / 180L;
}

void loadTilt() {
  TiltSettings stored;
  EEPROM.get(TILT_EEPROM_ADDRESS, stored);
  bool valid = stored.magic == TILT_MAGIC &&
               stored.speed >= MIN_TILT_SPEED && stored.speed <= MAX_TILT_SPEED;
  setTiltSpeed(valid ? stored.speed : DEFAULT_TILT_SPEED);
}

bool parseNumber(const char *text, byte length, long &value);

// R? reports the speed, R<deg/s> sets and saves it (takes effect at once).
// R?는 속도를 알려 주고, R<deg/s>는 속도를 정해 저장합니다(바로 적용).
void handleTiltSpeed(Stream &port, const char *arg, byte length) {
  if (length == 1 && arg[0] == '?') {
    port.print(F("TILT speed="));
    port.println(tilt.speed);
    return;
  }
  long value = 0;
  if (!parseNumber(arg, length, value) || value < MIN_TILT_SPEED || value > MAX_TILT_SPEED) {
    port.println(F("ERR: send R? or R10..R600"));
    return;
  }
  setTiltSpeed(value);
  EEPROM.put(TILT_EEPROM_ADDRESS, tilt);
  port.print(F("OK: tilt speed "));
  port.println(value);
}

// ---- Shooting servo / 발사 서보 ------------------------------------------------

void loadShooter() {
  EEPROM.get(0, shooter);
  if (shooter.magic != SHOOTER_MAGIC || shooter.speed < -100 || shooter.speed > 100 ||
      shooter.shotMs < MIN_SHOT_MS || shooter.shotMs > MAX_SHOT_MS) {
    shooter = DEFAULT_SHOOTER;
  }
}

// Optional sign and up to 5 digits; false for anything else.
// 부호(선택)와 숫자 최대 5자리; 그 밖에는 false.
bool parseNumber(const char *text, byte length, long &value) {
  byte i = 0;
  bool negative = false;
  if (length > 0 && (text[0] == '-' || text[0] == '+')) {
    negative = text[0] == '-';
    i = 1;
  }
  if (i >= length || length - i > 5) return false;
  value = 0;
  for (; i < length; ++i) {
    if (text[i] < '0' || text[i] > '9') return false;
    value = value * 10 + (text[i] - '0');
  }
  if (negative) value = -value;
  return true;
}

int shooterPulse() {
  return SHOOTER_STOP_US + SHOOTER_DIRECTION * (long(shooter.speed) * SHOOTER_SPAN_US) / 100;
}

bool shooterRunning() {
  return shooterMode == SHOOTER_SHOT || shooterMode == SHOOTER_CONTINUOUS ||
         shooterMode == SHOOTER_SEQUENCE;
}

// ---- Tilt target / 기울기 목표 ---------------------------------------------------

void setTiltTarget(int angle) {
  targetAngle = angle;
  targetUs = angleToPulse(angle);
  lastStep = millis();
  stepRemainder = 0;
}

void holdTilt() {
  targetUs = currentUs;
  if (positioned) targetAngle = pulseToAngle(currentUs);
}

bool sequenceRunning() {
  return seqPhase != SEQ_IDLE;
}

// ---- Hall sensor / 홀 센서 ------------------------------------------------------

// The interrupt stops the servo itself, so a busy loop (for example while a reply
// is being sent) cannot make the pinion overshoot.
// 인터럽트가 서보를 직접 멈추므로, 루프가 바쁠 때(예: 응답 전송 중)에도 피니언이
// 지나치지 않습니다.
void hallInterrupt() {
  if (hallArmed) {
    OCR1B = SHOOTER_STOP_US * 2;
    hallArmed = false;
    hallHit = true;
  }
}

bool magnetSeen() {
  return digitalRead(HALL_PIN) == LOW;
}

void loadHall() {
  HallSettings stored;
  EEPROM.get(HALL_EEPROM_ADDRESS, stored);
  if (stored.magic == HALL_MAGIC && stored.on <= 1) hall = stored;
}

void reportBoth(const __FlashStringHelper *text, unsigned long value) {
  Serial.print(text);
  Serial.println(value);
  bluetooth.print(text);
  bluetooth.println(value);
}

void startShooter(ShooterMode mode) {
  hallArmed = false;
  hallHit = false;
  hallClearSince = millis();
  shooterWrite(shooterPulse());
  shooterPulsing = true;
  shooterMode = mode;
  shooterSince = millis();
}

void stopShooter() {
  hallArmed = false;
  if (!shooterRunning()) return;
  shooterWrite(SHOOTER_STOP_US);
  shooterMode = SHOOTER_STOPPING;
  shooterSince = millis();
}

void handleShooter(Stream &port, const char *arg, byte length) {
  char sub = length > 0 ? toupper(arg[0]) : 0;

  if (length == 0) {
    if (shooterRunning() || sequenceRunning()) {
      port.println(F("ERR: shooter busy"));
      return;
    }
    startShooter(SHOOTER_SHOT);
    port.print(F("OK: shot "));
    port.print(shooter.shotMs);
    port.println(F(" ms"));
    return;
  }
  if (length == 1 && sub == '?') {
    port.print(F("SHOOTER state="));
    switch (shooterMode) {
      case SHOOTER_SHOT: port.print(F("shot")); break;
      case SHOOTER_CONTINUOUS: port.print(F("cont")); break;
      case SHOOTER_SEQUENCE: port.print(F("angle")); break;
      default: port.print(F("off")); break;
    }
    port.print(F(" spd="));
    port.print(shooter.speed);
    port.print(F(" ms="));
    port.println(shooter.shotMs);
    return;
  }
  if (length == 1 && sub == 'C') {
    if (sequenceRunning()) {
      port.println(F("ERR: shooter busy"));
      return;
    }
    startShooter(SHOOTER_CONTINUOUS);
    port.println(F("OK: continuous"));
    return;
  }
  if (length == 1 && sub == 'X') {
    stopShooter();
    if (sequenceRunning()) {
      // An aborted angle shot holds the tilt where it is.
      // 중단된 각도 발사는 기울기를 현재 위치에 유지합니다.
      seqPhase = SEQ_IDLE;
      holdTilt();
    }
    port.println(F("OK: shooter off"));
    return;
  }

  if (length == 2 && sub == 'H' && arg[1] == '?') {
    port.print(F("HALL on="));
    port.print(hall.on);
    port.print(F(" magnet="));
    port.println(magnetSeen() ? 1 : 0);
    return;
  }

  long value = 0;
  if (!parseNumber(arg + 1, length - 1, value)) sub = 0;
  if (sub == 'H' && (value == 0 || value == 1)) {
    hall.on = value;
    EEPROM.put(HALL_EEPROM_ADDRESS, hall);
    port.println(value ? F("OK: hall stop on") : F("OK: hall stop off"));
    return;
  }
  if (sub == 'V' && value >= -100 && value <= 100) {
    shooter.speed = value;
    EEPROM.put(0, shooter);
    if (shooterRunning()) shooterWrite(shooterPulse());
    port.print(F("OK: speed "));
    port.println(value);
    return;
  }
  if (sub == 'T' && value >= MIN_SHOT_MS && value <= MAX_SHOT_MS) {
    shooter.shotMs = value;
    EEPROM.put(0, shooter);
    port.print(F("OK: shot time "));
    port.println(value);
    return;
  }
  port.println(F("ERR: send F, FC, FX, F?, FH0, FH1, FH?, FV-100..100 or FT50..5000"));
}

void updateShooter() {
  unsigned long now = millis();
  switch (shooterMode) {
    case SHOOTER_SHOT:
      if (hallHit) {
        stopShooter();
        reportBoth(F("INFO: hall stop after ms "), now - shooterSince);
      } else if (now - shooterSince >= shooter.shotMs) {
        stopShooter();
        if (hall.on) reportBoth(F("INFO: no magnet, stopped after ms "), shooter.shotMs);
      } else if (hall.on && !hallArmed) {
        if (magnetSeen()) {
          hallClearSince = now;
        } else if (now - hallClearSince >= HALL_ARM_MS) {
          hallArmed = true;
          // A magnet arriving just before arming gave its edge too early.
          // 무장 직전에 온 자석은 신호 변화를 너무 일찍 냈습니다.
          if (magnetSeen()) hallInterrupt();
        }
      }
      break;
    case SHOOTER_SEQUENCE:
      if (hallHit) {
        stopShooter();
        reportBoth(F("INFO: hall stop after ms "), now - shooterSince);
      } else if (seqPhase == SEQ_RETURN && now - shooterSince >= shooter.shotMs) {
        stopShooter();
        reportBoth(F("INFO: no magnet, stopped after ms "), shooter.shotMs);
      }
      break;
    case SHOOTER_CONTINUOUS:
      if (now - lastLineMs >= KEEPALIVE_TIMEOUT_MS) {
        stopShooter();
        Serial.println(F("INFO: shooter off, no keepalive"));
        bluetooth.println(F("INFO: shooter off, no keepalive"));
      }
      break;
    case SHOOTER_STOPPING:
      if (now - shooterSince >= RELEASE_AFTER_MS) {
        // No new pulses; a pulse already running still ends at OCR1B.
        // 새 펄스는 없으며, 이미 나가는 펄스는 OCR1B에서 끝납니다.
        shooterPulsing = false;
        shooterMode = SHOOTER_OFF;
      }
      break;
    default:
      break;
  }
}

// ---- Angle shot / 각도 발사 -----------------------------------------------------

void loadAngleShot() {
  AngleShotSettings stored;
  EEPROM.get(ANGLE_SHOT_EEPROM_ADDRESS, stored);
  if (stored.magic == ANGLE_SHOT_MAGIC && stored.runMs >= MIN_RUN_MS &&
      stored.runMs <= MAX_RUN_MS) {
    angleShot = stored;
  }
  AngleWaitSettings wait;
  EEPROM.get(ANGLE_WAIT_EEPROM_ADDRESS, wait);
  if (wait.magic == ANGLE_WAIT_MAGIC && wait.waitMs <= MAX_WAIT_MS) angleWait = wait;
}

void handleAngleShot(Stream &port, const char *arg, byte length) {
  char sub = length > 0 ? toupper(arg[0]) : 0;
  if (length == 1 && sub == '?') {
    port.print(F("ANGLESHOT run="));
    port.print(angleShot.runMs);
    port.print(F(" wait="));
    port.print(angleWait.waitMs);
    port.print(F(" limit=A"));
    port.print(HEIGHT_LIMIT_ANGLE - 1);
    port.print(F(" state="));
    switch (seqPhase) {
      case SEQ_RAISE: port.println(F("raise")); break;
      case SEQ_SETTLE: port.println(F("settle")); break;
      case SEQ_SPIN: port.println(F("spin")); break;
      case SEQ_RETURN: port.println(F("return")); break;
      default: port.println(F("idle")); break;
    }
    return;
  }
  long value = 0;
  if (sub == 'W') {
    if (parseNumber(arg + 1, length - 1, value) && value >= 0 && value <= MAX_WAIT_MS) {
      angleWait.waitMs = value;
      EEPROM.put(ANGLE_WAIT_EEPROM_ADDRESS, angleWait);
      port.print(F("OK: angle shot wait "));
      port.println(value);
    } else {
      port.println(F("ERR: send PW0..PW3000"));
    }
    return;
  }
  if (sub == 'T') {
    if (parseNumber(arg + 1, length - 1, value) && value >= MIN_RUN_MS && value <= MAX_RUN_MS) {
      angleShot.runMs = value;
      EEPROM.put(ANGLE_SHOT_EEPROM_ADDRESS, angleShot);
      port.print(F("OK: angle shot run "));
      port.println(value);
    } else {
      port.println(F("ERR: send PT100..PT10000"));
    }
    return;
  }
  if (length == 0 || arg[0] < '0' || arg[0] > '9' || !parseNumber(arg, length, value) ||
      value < MIN_ANGLE || value > MAX_ANGLE) {
    port.println(F("ERR: send P60..P170, PT<ms>, PW<ms> or P?"));
    return;
  }
  if (!positioned) {
    port.println(F("ERR: center with C or A90 first"));
    return;
  }
  if (shooterRunning() || sequenceRunning()) {
    port.println(F("ERR: shooter busy"));
    return;
  }
  seqAngle = value;
  seqReturnAngle = min(targetAngle, HEIGHT_LIMIT_ANGLE - 1);
  setTiltTarget(seqAngle);
  seqPhase = SEQ_RAISE;
  port.print(F("OK: angle shot A"));
  port.print(seqAngle);
  port.print(F(", back to A"));
  port.println(seqReturnAngle);
}

void updateSequence() {
  unsigned long now = millis();
  switch (seqPhase) {
    case SEQ_RAISE:
      if (currentUs == targetUs) {
        seqSince = now;
        seqPhase = SEQ_SETTLE;
      }
      break;
    case SEQ_SETTLE:
      // The shooter starts only after the wait at the angle.
      // 발사 모터는 각도에서 기다린 뒤에야 시작합니다.
      if (now - seqSince >= angleWait.waitMs) {
        startShooter(SHOOTER_SEQUENCE);
        seqSince = now;
        seqPhase = SEQ_SPIN;
      }
      break;
    case SEQ_SPIN:
      if (now - seqSince >= angleShot.runMs) {
        setTiltTarget(seqReturnAngle);
        seqPhase = SEQ_RETURN;
        if (hall.on) {
          // From now on the next magnet stops the shooter; one already in
          // front of the sensor stops it at once.
          // 이제부터 다음 자석이 발사 모터를 멈춥니다. 이미 센서 앞에 있으면 바로 멈춥니다.
          shooterSince = now;
          hallArmed = true;
          if (magnetSeen()) hallInterrupt();
        } else {
          stopShooter();
        }
      }
      break;
    case SEQ_RETURN:
      if (!shooterRunning() && currentUs == targetUs) {
        seqPhase = SEQ_IDLE;
        reportBoth(F("INFO: angle shot done, tilt A"), seqReturnAngle);
      }
      break;
    default:
      break;
  }
}

// ---- Diagnostics / 진단 --------------------------------------------------------

// The Uno's own supply voltage in mV, from its internal 1.1 V reference.
// No wiring needed; accurate to about 10 %.
// 내부 1.1V 기준으로 잰 Uno 자체 전원 전압(mV). 배선이 필요 없고 정확도는 약 10%.
long readVccMillivolts() {
  ADMUX = _BV(REFS0) | _BV(MUX3) | _BV(MUX2) | _BV(MUX1);
  delay(2);
  ADCSRA |= _BV(ADSC);
  while (bit_is_set(ADCSRA, ADSC)) {}
  unsigned int result = ADCL;
  result |= ADCH << 8;
  return result ? 1125300L / result : 0;
}

void printVitals(Stream &port) {
  port.print(F("ROBOT fw="));
  port.print(FIRMWARE_VERSION);
  port.print(F(" dir="));
  port.print(SHOOTER_DIRECTION);
  port.print(F(" vcc="));
  port.print(readVccMillivolts());
  port.print(F(" up="));
  port.println(millis() / 1000);
}

// ---- Commands / 명령 -----------------------------------------------------------

void handleCommand(Stream &port, const InputState &input) {
  if (input.invalid || input.length == 0) {
    if (input.invalid) port.println(F("ERR: invalid command"));
    return;
  }

  // Shooter commands and the keepalive; the rest is the test sketch unchanged.
  // 발사 명령과 연결 유지 신호; 나머지는 시험 스케치와 같습니다.
  if (input.line[0] == 'F' || input.line[0] == 'f') {
    handleShooter(port, input.line + 1, input.length - 1);
    return;
  }
  if (input.length == 1 && (input.line[0] == 'K' || input.line[0] == 'k')) {
    return;
  }
  if (input.length == 1 && (input.line[0] == 'V' || input.line[0] == 'v')) {
    printVitals(port);
    return;
  }
  if (input.length > 1 && (input.line[0] == 'R' || input.line[0] == 'r')) {
    handleTiltSpeed(port, input.line + 1, input.length - 1);
    return;
  }
  if (input.line[0] == 'P' || input.line[0] == 'p') {
    handleAngleShot(port, input.line + 1, input.length - 1);
    return;
  }

  if (input.length == 1 && input.line[0] == '?') {
    if (!positioned) {
      port.println(F("Ready: send C or A90 first"));
    } else {
      port.print(F("Target A"));
      port.print(targetAngle);
      port.print(F(", pulse "));
      port.print(currentUs);
      port.println(F(" us"));
    }
    return;
  }

  if (input.length == 1 && (input.line[0] == 's' || input.line[0] == 'S')) {
    // Stop everything: tilt holds its position, shooter stops.
    // 모두 정지: 기울기는 현재 위치를 유지하고 발사 모터는 멈춥니다.
    holdTilt();
    stopShooter();
    seqPhase = SEQ_IDLE;
    port.println(F("STOP: position held, shooter off"));
    return;
  }

  // The angle shot moves the tilt itself; S or FX stops it first.
  // 각도 발사가 기울기를 직접 움직이므로, 먼저 S나 FX로 멈추세요.
  if (sequenceRunning()) {
    port.println(F("ERR: angle shot running, send S to stop it"));
    return;
  }

  int angle = input.length == 1 ? presetAngle(input.line[0]) : -1;
  if (angle < 0) {
    if (input.length < 2 || (input.line[0] != 'A' && input.line[0] != 'a')) {
      port.println(F("ERR: send A-E, A<degrees>, S, ?, F, FC or FX"));
      return;
    }
    angle = 0;
    for (byte i = 1; i < input.length; ++i) {
      char c = input.line[i];
      if (c < '0' || c > '9') {
        port.println(F("ERR: expected degrees"));
        return;
      }
      angle = angle * 10 + (c - '0');
    }
  }

  if (angle < MIN_ANGLE || angle > MAX_ANGLE) {
    port.println(F("ERR: use A60 through A170"));
    return;
  }
  if (!positioned && angle != CENTER_ANGLE) {
    port.println(F("ERR: center with C or A90 first"));
    return;
  }

  if (!positioned) {
    currentUs = angleToPulse(CENTER_ANGLE);
    tiltWrite(currentUs);
    tiltAttach();
    positioned = true;
  }
  setTiltTarget(angle);
  port.print(F("OK: target A"));
  port.println(angle);
}

void readCommands(Stream &port, InputState &input) {
  while (port.available()) {
    char c = port.read();
    if (c == '\n' || c == '\r') {
      lastLineMs = millis();
      handleCommand(port, input);
      input = InputState{};
    } else if (input.length < sizeof(input.line) - 1 && !input.invalid) {
      input.line[input.length++] = c;
    } else {
      input.invalid = true;
    }
  }
}

void setup() {
  digitalWrite(SERVO_PIN, LOW);
  // No servo signal before the first A90/C command.
  // 첫 A90/C 명령 전에는 서보 신호를 출력하지 않습니다.
  pinMode(SERVO_PIN, OUTPUT);
  // The shooting servo stays off until F or FC.
  // 발사 서보는 F 또는 FC 전까지 꺼져 있습니다.
  digitalWrite(SHOOTER_PIN, LOW);
  pinMode(SHOOTER_PIN, OUTPUT);
  setupServoTimer();
  loadShooter();
  loadTilt();
  loadHall();
  loadAngleShot();
  pinMode(HALL_PIN, INPUT_PULLUP);
  attachInterrupt(digitalPinToInterrupt(HALL_PIN), hallInterrupt, FALLING);
  Serial.begin(115200);
  bluetooth.begin(9600);
  Serial.println(F("Hoops robot v7: C first, then B-E or A60..A170; R speed; F shot, FC/FX, FH hall; P angle shot; V status"));
  // Also over Bluetooth: if the module stayed connected through a supply dip,
  // the control window sees that the Uno restarted and the tilt servo went limp.
  // 블루투스로도 보냅니다: 전압 강하 중에도 모듈 연결이 유지되면, 제어 창이 Uno가
  // 다시 시작해 기울기 서보에 힘이 빠졌다는 것을 알 수 있습니다.
  bluetooth.println(F("Hoops robot v7 restarted"));
}

void loop() {
  readCommands(bluetooth, btInput);
  readCommands(Serial, usbInput);

  if (positioned && currentUs != targetUs &&
      millis() - lastStep >= STEP_INTERVAL_MS) {
    lastStep = millis();
    long budget = stepMilliUs + stepRemainder;
    int step = budget / 1000;
    stepRemainder = budget % 1000;
    if (currentUs < targetUs) {
      currentUs = min(currentUs + step, targetUs);
    } else {
      currentUs = max(currentUs - step, targetUs);
    }
    tiltWrite(currentUs);
  }
  updateSequence();
  updateShooter();
}
