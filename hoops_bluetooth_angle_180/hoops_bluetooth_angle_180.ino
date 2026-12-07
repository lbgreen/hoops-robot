#include <Servo.h>
#include <SoftwareSerial.h>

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

Servo angleServo;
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

void handleCommand(Stream &port, const InputState &input) {
  if (input.invalid || input.length == 0) {
    if (input.invalid) port.println(F("ERR: invalid command"));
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
    // Stop moving; keep the servo holding its position.
    // 움직임을 멈추고 서보가 현재 위치를 유지하게 합니다.
    targetUs = currentUs;
    if (positioned) targetAngle = pulseToAngle(currentUs);
    port.println(F("STOP: position held"));
    return;
  }

  int angle = input.length == 1 ? presetAngle(input.line[0]) : -1;
  if (angle < 0) {
    if (input.length < 2 || (input.line[0] != 'A' && input.line[0] != 'a')) {
      port.println(F("ERR: send A-E, A<degrees>, S, or ?"));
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
  Serial.begin(115200);
  bluetooth.begin(9600);
  Serial.println(F("Hoops 180 angle control: C first, then A-E or A10..A170"));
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
}
