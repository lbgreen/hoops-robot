# Verkabelung ohne Widerstände (HC-05/HC-06, App 3.0)

Diese Seite beschreibt, was passiert, wenn man die Widerstände aus der Verkabelung von [hoops_robot](../hoops_robot/README.md) und der [Haupt-README](../README.md) weglässt, und wie der Roboter trotzdem mit der [Android-App](README.md) funktioniert.

Die Verkabelung enthält zwei Arten von Widerständen:

| Widerstand | Ort | Ohne ihn |
| --- | --- | --- |
| Spannungsteiler 1 kΩ / 2 kΩ | Uno D11 → Modul-RXD | Das 5-V-Signal geht direkt in das Modul |
| 10 kΩ ×2 (optional) | D9–GND, D6–GND | Die Servos können beim Einschalten kurz zucken |

## Verkabelung ohne Widerstände

| Verbindung | Pin / Versorgung |
| --- | --- |
| HC-05/06 VCC / GND | Uno 5 V / GND |
| HC TXD | Uno D10 (war schon immer ohne Widerstand) |
| HC RXD | **direkt an Uno D11** |
| Signal Neigungsservo | D9 |
| Signal Schussservo | D6 |
| Servo + / − | Separate 5–6-V-Versorgung, mindestens 3 A für beide Servos |
| GND | Servo-Versorgung GND ↔ Uno GND **mit eigenem Draht verbinden** |

## 1. Ohne Spannungsteiler (D11 direkt an RXD)

- **Funktioniert in den meisten Fällen.** Die HC-Platine verträgt 5 V an VCC, aber der RXD-Pin arbeitet mit 3,3 V. Bei direkter Verbindung liegen dort 5 V an, also mehr als spezifiziert. Viele betreiben das Modul so, und ein sofortiger Ausfall ist selten, aber auf Dauer kann das Modul Schaden nehmen.
- Typische Anzeichen eines beschädigten Moduls: Antworten kommen gelegentlich verstümmelt an, oder die Verbindung steht, aber im Protokoll der App erscheinen keine Antworten.
- Ein **Ersatz-HC-Modul** bereitzuhalten ist sinnvoll.
- Die andere Richtung, HC TXD → D10, hatte nie einen Widerstand: Der Uno liest das 3,3-V-Signal als HIGH, das ist unproblematisch.

## 2. „Kann man RXD nicht einfach weglassen?“ – Mit der aktuellen App nicht

Ohne RXD kommen die Befehle vom Handy zum Uno, aber **die Antworten des Uno erreichen das Handy nicht.** App 3.0 richtet sich nach diesen Antworten:

- Nach **C** bekommt die App kein `OK: target A90`. Alle anderen Winkel bleiben mit „먼저 C를 누르세요“ (zuerst C drücken) gesperrt.
- Beim **Schießen** kommt keine Antwort auf `F?`. Die App zeigt dauerhaft „확인 중...“ (wird geprüft), und die Schussknöpfe bleiben aus.

Ohne Widerstände also **Variante 1 (direkte Verbindung)** verwenden.

## 3. Ohne 10-kΩ-Pulldowns

- In den 1–2 Sekunden, in denen der Uno startet, sind D9 und D6 noch nicht angesteuert. Die Servos können dann **zucken oder kurz drehen.**
- **Wenn der Schussservo (360°) kurz dreht, während die Feder eingehängt ist, ist das gefährlich.** Deshalb die Einschaltreihenfolge einhalten:
  1. **Zuerst den Uno** einschalten, 2–3 Sekunden später die **Servo-Versorgung**.
  2. Beim Ausschalten umgekehrt: zuerst die Servo-Versorgung.
  3. Beim Einschalten die Feder nicht eingehängt lassen.

## Zusätzliche Prüfungen vor dem Wettbewerb

- [ ] D11 direkt an HC RXD: Nach **C** erscheint im Protokoll `OK: target A90` (dann funktioniert RXD)
- [ ] Die App zeigt „발사: 준비됨“ (Schießen: bereit)
- [ ] Einschalten: erst Uno, dann Servos
- [ ] Ersatz-HC-Modul dabei
