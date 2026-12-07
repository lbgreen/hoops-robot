#include <EEPROM.h>
#include <Servo.h>
#include <SoftwareSerial.h>

// Hoops robot: the tilt servo exactly as in hoops_bluetooth_angle_180, plus the
// 360-degree shooting servo on D6. The tilt part (pins, pulses, commands,
// replies) is copied unchanged from that test sketch, which stays as it is.
// Hoops 로봇: hoops_bluetooth_angle_180과 똑같은 기울기 서보에 D6의 360도 발사
// 서보를 더했습니다. 기울기 부분(핀, 펄스, 명령, 응답)은 그 시험 스케치에서 그대로
// 복사했으며, 시험 스케치는 그대로 둡니다.

// 180-degree positional servo (MG996R 180) on D9.
// 180도 위치 제어 서보(MG996R 180도형)를 D9에 연결합니다.
// Bluetooth Low Energy: CC2541/ZS-040 UART on D10/D11 at 9600 baud.
// 저전력 블루투스: CC2541/ZS-040 UART를 D10/D11에 9600보드로 연결합니다.
const byte SERVO_PIN = 9;
// Arduino RX <- module TXD.
// Arduino RX는 모듈 TXD에서 신호를 받습니다.
const byte BT_RX_PIN = 10;
// Arduino TX -> 1k/2k voltage divider -> module RXD.
// Arduino TX는 1k/2k 전압 분배기를 거쳐 모듈 RXD에 연결됩니다.
const byte BT_TX_PIN = 11;
// 360-degree continuous-rotation servo that turns the partial pinion.
// 부분 피니언을 돌리는 360도 연속 회전 서보.
const byte SHOOTER_PIN = 6;
// Reported by V; raise it with every change uploaded to the robot.
// V로 보고되며, 로봇에 올리는 변경마다 올리세요.
const byte FIRMWARE_VERSION = 2;

// Pulse width for 0 and 180 degrees. 1000..2000 us is the common spec;
// if A10/A170 do not reach the ends, try 500..2500 after measuring.
// 0도와 180도에 해당하는 펄스 폭. 일반 사양은 1000..2000us입니다.
// A10/A170이 끝까지 안 가면 각도기로 재 보고 500..2500 등으로 바꾸세요.
const int PULSE_0_US = 1000;
const int PULSE_180_US = 2000;
// The 10..170 degree range leaves room before the servo's mechanical stops.
// 10..170도 범위는 서보의 기계적 끝 위치에 여유를 둡니다.
const int MIN_ANGLE = 10;
const int MAX_ANGLE = 170;
const int CENTER_ANGLE = 90;
const int STEP_US = 5;
const unsigned long STEP_INTERVAL_MS = 20;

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

enum ShooterMode : byte {
  SHOOTER_OFF,
  SHOOTER_SHOT,
  SHOOTER_CONTINUOUS,
  SHOOTER_STOPPING
};

Servo angleServo;
Servo shooterServo;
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

ShooterSettings shooter;
ShooterMode shooterMode = SHOOTER_OFF;
unsigned long shooterSince = 0;
unsigned long lastLineMs = 0;

const long PULSE_SPAN_US = PULSE_180_US - PULSE_0_US;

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
  return shooterMode == SHOOTER_SHOT || shooterMode == SHOOTER_CONTINUOUS;
}

void startShooter(ShooterMode mode) {
  shooterServo.writeMicroseconds(shooterPulse());
  if (!shooterServo.attached()) shooterServo.attach(SHOOTER_PIN, 500, 2500);
  shooterMode = mode;
  shooterSince = millis();
}

void stopShooter() {
  if (!shooterRunning()) return;
  shooterServo.writeMicroseconds(SHOOTER_STOP_US);
  shooterMode = SHOOTER_STOPPING;
  shooterSince = millis();
}

void handleShooter(Stream &port, const char *arg, byte length) {
  char sub = length > 0 ? toupper(arg[0]) : 0;

  if (length == 0) {
    if (shooterRunning()) {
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
      default: port.print(F("off")); break;
    }
    port.print(F(" spd="));
    port.print(shooter.speed);
    port.print(F(" ms="));
    port.println(shooter.shotMs);
    return;
  }
  if (length == 1 && sub == 'C') {
    startShooter(SHOOTER_CONTINUOUS);
    port.println(F("OK: continuous"));
    return;
  }
  if (length == 1 && sub == 'X') {
    stopShooter();
    port.println(F("OK: shooter off"));
    return;
  }

  long value = 0;
  if (!parseNumber(arg + 1, length - 1, value)) sub = 0;
  if (sub == 'V' && value >= -100 && value <= 100) {
    shooter.speed = value;
    EEPROM.put(0, shooter);
    if (shooterRunning()) shooterServo.writeMicroseconds(shooterPulse());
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
  port.println(F("ERR: send F, FC, FX, F?, FV-100..100 or FT50..5000"));
}

void updateShooter() {
  unsigned long now = millis();
  switch (shooterMode) {
    case SHOOTER_SHOT:
      if (now - shooterSince >= shooter.shotMs) stopShooter();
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
        shooterServo.detach();
        // detach() can leave the pin high if it lands inside a pulse.
        // 펄스 도중 detach()하면 핀이 HIGH로 남을 수 있습니다.
        digitalWrite(SHOOTER_PIN, LOW);
        shooterMode = SHOOTER_OFF;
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
    targetUs = currentUs;
    if (positioned) targetAngle = pulseToAngle(currentUs);
    stopShooter();
    port.println(F("STOP: position held, shooter off"));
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
    port.println(F("ERR: use A10 through A170"));
    return;
  }
  if (!positioned && angle != CENTER_ANGLE) {
    port.println(F("ERR: center with C or A90 first"));
    return;
  }

  if (!positioned) {
    currentUs = angleToPulse(CENTER_ANGLE);
    angleServo.writeMicroseconds(currentUs);
    angleServo.attach(SERVO_PIN, 500, 2500);
    positioned = true;
  }
  targetAngle = angle;
  targetUs = angleToPulse(angle);
  lastStep = millis();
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
  loadShooter();
  Serial.begin(115200);
  bluetooth.begin(9600);
  Serial.println(F("Hoops robot v2: C first, then A-E or A10..A170; F shot, FC/FX; V status"));
}

void loop() {
  readCommands(bluetooth, btInput);
  readCommands(Serial, usbInput);

  if (positioned && currentUs != targetUs &&
      millis() - lastStep >= STEP_INTERVAL_MS) {
    lastStep = millis();
    if (currentUs < targetUs) {
      currentUs = min(currentUs + STEP_US, targetUs);
    } else {
      currentUs = max(currentUs - STEP_US, targetUs);
    }
    angleServo.writeMicroseconds(currentUs);
  }
  updateShooter();
}
