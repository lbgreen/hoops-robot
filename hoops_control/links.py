"""Connections to the Arduino (BLE or USB) and the EV3 (Bluetooth serial port).

Each link runs in its own worker thread and reports through emit(event_tuple);
the window handles those events on the Tk thread.

아두이노(BLE 또는 USB)와 EV3(블루투스 시리얼 포트) 연결.
각 연결은 자체 작업 스레드에서 돌고 emit(event_tuple)로 알리며,
창은 그 이벤트를 Tk 스레드에서 처리합니다.
"""

import asyncio
import glob
import queue
import sys
import threading
import time

import serial
from serial.tools import list_ports

import protocol


def serial_ports():
    ports = {port.device for port in list_ports.comports()}
    if sys.platform == "darwin":
        # Bluetooth serial ports (EV3) are not always listed by comports().
        # 블루투스 시리얼 포트(EV3)는 comports()에 항상 나오지는 않습니다.
        ports.update(glob.glob("/dev/cu.*"))
    hidden = ("Bluetooth-Incoming-Port", "debug-console")
    return sorted(p for p in ports if not any(h in p for h in hidden))


class LineSplitter:
    def __init__(self):
        self.buffer = bytearray()

    def feed(self, data):
        lines = []
        for value in data:
            if value in (0, 13):
                continue
            if value == 10:
                text = self.buffer.decode("utf-8", errors="replace").strip()
                self.buffer.clear()
                if text:
                    lines.append(text)
            elif len(self.buffer) < 256:
                self.buffer.append(value)
            else:
                self.buffer.clear()
        return lines


# ---- BLE (CC2541 / ZS-040 or HC-06 BLE, service FFE0, FFE1 + FFE2) ---------------

class _BleRuntime:
    """One asyncio loop in a background thread for all bleak calls."""

    def __init__(self):
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def run(self, coroutine, timeout):
        return asyncio.run_coroutine_threadsafe(coroutine, self.loop).result(timeout)


_ble_runtime = None
_ble_devices = {}


def _runtime():
    global _ble_runtime
    if _ble_runtime is None:
        _ble_runtime = _BleRuntime()
    return _ble_runtime


def scan_ble(seconds=8.0):
    """[(name, address, rssi)], likely Hoops modules first."""
    from bleak import BleakScanner

    async def scan():
        return await BleakScanner.discover(timeout=seconds, return_adv=True)

    found = _runtime().run(scan(), seconds + 15)
    entries = []
    for device, advertisement in found.values():
        name = advertisement.local_name or device.name or "(unnamed)"
        services = " ".join(advertisement.service_uuids).lower()
        likely = "ffe0" in services or any(
            word in name.lower() for word in ("hm", "bt", "ble", "cc2541", "hc-0", "hoops"))
        _ble_devices[device.address] = device
        entries.append((not likely, -advertisement.rssi, name, device.address, advertisement.rssi))
    entries.sort()
    likely = [entry for entry in entries if not entry[0]]
    return [(name, address, rssi) for _, _, name, address, rssi in (likely or entries)]


class BleTransport:
    def __init__(self, address, on_line, on_lost):
        self.on_line = on_line
        self.on_lost = on_lost
        self.splitter = LineSplitter()
        self.closing = False
        self.client = None
        self.uart = None
        _runtime().run(self._connect(_ble_devices.get(address, address)), 40)

    async def _connect(self, device):
        from bleak import BleakClient

        self.client = BleakClient(
            device, timeout=20.0, disconnected_callback=self._disconnected)
        await self.client.connect()
        try:
            characteristics = [
                char for service in self.client.services for char in service.characteristics]

            def find(short_uuid, prop):
                return next((c for c in characteristics
                             if c.uuid.lower().startswith(f"0000{short_uuid}-")
                             and any(prop in p for p in c.properties)), None)

            # CC2541/HM-10: FFE1 does both. HC-06 BLE: notify on FFE1, write on FFE2.
            # CC2541/HM-10은 FFE1 하나로, HC-06 BLE는 FFE1로 받고 FFE2로 보냅니다.
            notify = find("ffe1", "notify")
            self.uart = find("ffe1", "write") or find("ffe2", "write")
            if notify is None or self.uart is None:
                raise ConnectionError("Module has no UART characteristic FFE1/FFE2")
            await self.client.start_notify(notify, self._notify)
        except BaseException:
            self.closing = True
            await self.client.disconnect()
            raise

    def _notify(self, _characteristic, data):
        for line in self.splitter.feed(data):
            self.on_line(line)

    def _disconnected(self, _client):
        if not self.closing:
            self.on_lost("BLE connection lost")

    def write(self, text):
        _runtime().run(
            self.client.write_gatt_char(
                self.uart, text.encode("ascii"), response="write" in self.uart.properties),
            5)

    def close(self):
        self.closing = True
        try:
            _runtime().run(self.client.disconnect(), 5)
        except Exception:
            pass


# ---- USB serial ---------------------------------------------------------------

class SerialTransport:
    def __init__(self, port, on_line, on_lost, baud=115200):
        self.on_line = on_line
        self.on_lost = on_lost
        self.splitter = LineSplitter()
        self.closing = False
        self.serial = serial.Serial(port, baud, timeout=0.1)
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        while not self.closing:
            try:
                data = self.serial.read(256)
            except (serial.SerialException, OSError, TypeError) as exc:
                if not self.closing:
                    self.on_lost(f"USB connection lost: {exc}")
                return
            for line in self.splitter.feed(data):
                self.on_line(line)

    def write(self, text):
        self.serial.write(text.encode("ascii"))
        self.serial.flush()

    def close(self):
        self.closing = True
        try:
            self.serial.close()
        except Exception:
            pass


# ---- Arduino link ---------------------------------------------------------------

class ArduinoLink:
    """One command at a time: send a line, wait for the sketch's one-line reply.

    The Uno's SoftwareSerial cannot receive while it transmits, so commands
    are never overlapped.
    한 번에 명령 하나: Uno의 SoftwareSerial은 송신 중에 수신할 수 없습니다.

    Events: ("arduino_connected", label), ("arduino_disconnected", reason),
    ("arduino_sent", command), ("arduino_reply", command, reply),
    ("arduino_line", line), ("arduino_failed", command, message).
    """

    REPLY_TIMEOUT = 4.0
    USB_BOOT_TIMEOUT = 4.0

    def __init__(self, emit):
        self.emit = emit
        self.jobs = queue.Queue()
        self.lines = queue.Queue()
        self.transport = None
        self.thread = threading.Thread(target=self._work, daemon=True)
        self.thread.start()

    def connect_usb(self, port):
        self.jobs.put(("usb", port))

    def connect_ble(self, address):
        self.jobs.put(("ble", address))

    def request(self, command):
        self.jobs.put(("request", command))

    def send(self, command):
        """Send a line that gets no reply (the K keepalive); not logged."""
        self.jobs.put(("send", command))

    def disconnect(self):
        self.jobs.put(("disconnect", "Disconnected"))

    def close(self, timeout=3.0):
        self.jobs.put(("quit", None))
        self.thread.join(timeout)

    def _on_lost(self, reason):
        self.jobs.put(("disconnect", reason))

    def _work(self):
        while True:
            try:
                kind, argument = self.jobs.get(timeout=0.2)
            except queue.Empty:
                self._drain()
                continue
            if kind == "quit":
                self._close_transport()
                return
            try:
                getattr(self, "_do_" + kind)(argument)
            except Exception as exc:
                self.emit(("arduino_failed", argument if kind == "request" else None,
                           str(exc) or type(exc).__name__))

    def _drain(self):
        while True:
            try:
                self._report(self.lines.get_nowait())
            except queue.Empty:
                return

    def _report(self, line):
        # The start-up line while connected means the Uno restarted on its own,
        # almost always because a servo pulled the supply voltage down.
        # 연결 중 시작 메시지는 Uno가 스스로 다시 시작했다는 뜻이며,
        # 거의 항상 서보가 전원 전압을 떨어뜨렸기 때문입니다.
        if line.startswith("Hoops"):
            self.emit(("arduino_restarted", line))
        else:
            self.emit(("arduino_line", line))

    def _close_transport(self):
        if self.transport is not None:
            self.transport.close()
            self.transport = None

    def _do_usb(self, port):
        self._close_transport()
        self.transport = SerialTransport(port, self.lines.put, self._on_lost)
        # Opening the port resets the Uno; wait for its start-up line.
        # 포트를 열면 Uno가 리셋되므로 시작 메시지를 기다립니다.
        deadline = time.monotonic() + self.USB_BOOT_TIMEOUT
        while time.monotonic() < deadline:
            try:
                line = self.lines.get(timeout=deadline - time.monotonic())
            except queue.Empty:
                break
            self.emit(("arduino_line", line))
            if line.startswith("Hoops"):
                break
        self.emit(("arduino_connected", f"USB {port}"))

    def _do_ble(self, address):
        self._close_transport()
        self.transport = BleTransport(address, self.lines.put, self._on_lost)
        self.emit(("arduino_connected", f"BLE {address}"))

    def _do_disconnect(self, reason):
        if self.transport is not None:
            self._close_transport()
            self.emit(("arduino_disconnected", reason))

    def _do_request(self, command):
        if self.transport is None:
            raise ConnectionError("Arduino is not connected")
        self._drain()
        self.emit(("arduino_sent", command))
        self.transport.write(command + "\n")
        deadline = time.monotonic() + self.REPLY_TIMEOUT
        while True:
            try:
                reply = self.lines.get(timeout=max(0.0, deadline - time.monotonic()))
            except queue.Empty:
                raise TimeoutError("No reply from the Arduino") from None
            # INFO lines are reports the sketch sends on its own, not replies.
            # INFO 줄은 스케치가 스스로 보내는 알림이며 응답이 아닙니다.
            if reply.startswith("Hoops"):
                self._report(reply)
                raise ConnectionResetError("The Arduino restarted before it replied")
            if not reply.startswith("INFO"):
                break
            self._report(reply)
        self.emit(("arduino_reply", command, reply))

    def _do_send(self, command):
        if self.transport is not None:
            self.transport.write(command + "\n")


# ---- EV3 ---------------------------------------------------------------------------

class Ev3Link:
    """EV3 direct commands over the Bluetooth serial port, as in ev3_pc_remote.py.

    Drive requests are coalesced: only the newest wheel speeds are sent.
    주행 요청은 합쳐서 가장 최근 바퀴 속도만 보냅니다.

    Events: ("ev3_connected", port), ("ev3_disconnected", reason), ("ev3_error", message).
    """

    def __init__(self, emit):
        self.emit = emit
        self.jobs = queue.Queue()
        self.serial = None
        self.counter = 0
        self.left = protocol.PORT_BITS["A"]
        self.right = protocol.PORT_BITS["D"]
        self.lock = threading.Lock()
        self.wanted = (0, 0)
        self.drive_queued = False
        self.sent = None
        self.thread = threading.Thread(target=self._work, daemon=True)
        self.thread.start()

    @property
    def connected(self):
        return self.serial is not None

    def connect(self, port, left, right):
        self.jobs.put(("connect", (port, left, right)))

    def disconnect(self):
        self.jobs.put(("disconnect", "Disconnected"))

    def drive(self, left_speed, right_speed):
        with self.lock:
            self.wanted = (left_speed, right_speed)
            if self.drive_queued:
                return
            self.drive_queued = True
        self.jobs.put(("drive", None))

    def stop(self):
        with self.lock:
            self.wanted = (0, 0)
        self.jobs.put(("stop", None))

    def beep(self):
        self.jobs.put(("beep", None))

    def close(self, timeout=3.0):
        self.stop()
        self.jobs.put(("quit", None))
        self.thread.join(timeout)

    def _work(self):
        while True:
            kind, argument = self.jobs.get()
            if kind == "quit":
                self._close("Closed", report=False)
                return
            try:
                getattr(self, "_do_" + kind)(argument)
            except (serial.SerialException, OSError) as exc:
                if self.serial is not None:
                    self._close(f"EV3 connection lost: {exc}")
                else:
                    self.emit(("ev3_error", f"Could not open the port: {exc}"))
            except Exception as exc:
                self.emit(("ev3_error", str(exc) or type(exc).__name__))

    def _close(self, reason, report=True):
        if self.serial is None:
            return
        try:
            self.serial.close()
        except Exception:
            pass
        self.serial = None
        self.sent = None
        if report:
            self.emit(("ev3_disconnected", reason))

    def _send(self, ops):
        """Send and check the EV3 reply; False if the brick did not confirm."""
        self.counter = (self.counter + 1) & 0xFFFF
        self.serial.reset_input_buffer()
        self.serial.write(protocol.packet(self.counter, ops))
        reply = self.serial.read(5)
        if len(reply) < 5:
            self.emit(("ev3_error", "No reply from the EV3"))
            return False
        if reply[4] != 0x02:
            self.emit(("ev3_error", f"EV3 error reply: {reply.hex(' ')}"))
            return False
        return True

    def _do_connect(self, argument):
        port, left, right = argument
        self._close("Reconnecting", report=False)
        self.left = protocol.PORT_BITS[left]
        self.right = protocol.PORT_BITS[right]
        self.serial = serial.Serial(port, 115200, timeout=1, write_timeout=2)
        if not self._send(protocol.beep_ops()):
            self._close("EV3 did not answer", report=False)
            raise ConnectionError(
                f"{port} opened, but the EV3 did not answer. Check pairing and restart the EV3.")
        self.emit(("ev3_connected", port))

    def _do_disconnect(self, reason):
        if self.serial is not None:
            self._do_stop(None)
            self._close(reason)

    def _do_drive(self, _argument):
        with self.lock:
            wanted = self.wanted
            self.drive_queued = False
        if self.serial is None or wanted == self.sent:
            return
        ops = protocol.motor_ops(self.left, wanted[0]) + protocol.motor_ops(self.right, wanted[1])
        self.sent = wanted if self._send(ops) else None

    def _do_stop(self, _argument):
        if self.serial is None:
            return
        ops = protocol.motor_ops(self.left, 0) + protocol.motor_ops(self.right, 0)
        # One retry: a lost stop is the one command that must arrive.
        # 한 번 재시도: 정지 명령은 반드시 도착해야 합니다.
        if self._send(ops) or self._send(ops):
            self.sent = (0, 0)
        else:
            self.sent = None

    def _do_beep(self, _argument):
        if self.serial is not None:
            self._send(protocol.beep_ops(volume=50, duration_ms=300))
