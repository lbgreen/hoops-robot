#!/usr/bin/env python3
"""Hoops control window: EV3 driving, tilt servo and shooting servo in one place.

Talks to the Arduino over USB or BLE: with hoops_robot it controls tilt and
shooter, with the unchanged hoops_bluetooth_angle_180 test sketch tilt only.
The EV3 gets the same direct commands as ev3_pc_remote.py.

Hoops 제어 창: EV3 주행, 기울기 서보, 발사 서보를 한 창에서 조종합니다.
아두이노와 USB 또는 BLE로 통신하며, hoops_robot이면 기울기와 발사를, 변경하지
않은 hoops_bluetooth_angle_180 시험 스케치이면 기울기만 제어합니다.
EV3에는 ev3_pc_remote.py와 같은 직접 명령을 보냅니다.
"""

import json
from pathlib import Path
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

import links
import protocol

SETTINGS_PATH = Path(__file__).with_name("hoops_control_settings.json")
DEFAULT_SETTINGS = {
    "arduino_via": "USB",
    "arduino_usb_port": "",
    "arduino_ble_address": "",
    "tilt_min": protocol.HARD_MIN_ANGLE,
    "tilt_max": protocol.HARD_MAX_ANGLE,
    "ev3_port": "",
    "ev3_left": "A",
    "ev3_right": "D",
    "ev3_speed": 40,
}
TYPING_WIDGETS = {"Entry", "TEntry", "Spinbox", "TSpinbox", "TCombobox", "Text"}
WINDOWS = sys.platform.startswith("win")
# Key auto-repeat sends release/press pairs; wait this long before treating a release as real.
# 키 자동 반복은 뗌/누름 쌍을 보내므로, 이 시간만큼 기다린 뒤 진짜 뗌으로 봅니다.
KEY_RELEASE_DELAY_MS = 60
# The sketch keeps at most 7 characters per command line.
# 스케치는 명령 한 줄에 최대 7글자를 받습니다.
MAX_COMMAND_LENGTH = 7
MAX_LOG_LINES = 500
KEEPALIVE_MS = int(protocol.KEEPALIVE_S * 1000)


def load_settings():
    settings = dict(DEFAULT_SETTINGS)
    try:
        stored = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        if isinstance(stored, dict):
            settings.update({k: v for k, v in stored.items() if k in DEFAULT_SETTINGS})
    except (OSError, ValueError):
        pass
    try:
        bad_range = protocol.validate_range(int(settings["tilt_min"]), int(settings["tilt_max"]))
    except (TypeError, ValueError):
        bad_range = True
    if bad_range:
        settings["tilt_min"] = DEFAULT_SETTINGS["tilt_min"]
        settings["tilt_max"] = DEFAULT_SETTINGS["tilt_max"]
    if settings["ev3_left"] not in protocol.PORT_BITS:
        settings["ev3_left"] = "A"
    if settings["ev3_right"] not in protocol.PORT_BITS:
        settings["ev3_right"] = "D"
    try:
        settings["ev3_speed"] = protocol.clamp(int(settings["ev3_speed"]) // 10 * 10, 10, 100)
    except (TypeError, ValueError):
        settings["ev3_speed"] = DEFAULT_SETTINGS["ev3_speed"]
    return settings


def set_enabled(widget, enabled):
    widget.state(["!disabled"] if enabled else ["disabled"])


class HoopsControl:
    def __init__(self):
        self.settings = load_settings()
        self.events = queue.Queue()
        self.arduino = links.ArduinoLink(self.events.put)
        self.ev3 = links.Ev3Link(self.events.put)

        # Arduino / tilt state.
        self.arduino_label = None        # "USB /dev/..." while connected
        self.arduino_connecting = False
        self.sketch_ok = False           # '?' answered like hoops_bluetooth_angle_180
        self.tilt_on = False             # the sketch has received C
        self.tilt = protocol.TiltEstimate()
        self.tilt_goal = protocol.START_ANGLE
        self.tilt_inflight = None        # tilt command waiting for its reply
        self.tilt_next = None            # newest tilt command asked for meanwhile
        self.tilt_speed_ok = False       # 'R?' answered (hoops_robot v4)
        self.tilt_low = int(self.settings["tilt_min"])
        self.tilt_high = int(self.settings["tilt_max"])
        self.dragging = False
        self.ble_entries = []
        self.ble_scanning = False

        # Shooter state (hoops_robot only).
        self.shooter_checked = False     # 'F?' has been answered
        self.shooter_ok = False          # ... with a SHOOTER status line
        self.hall_ok = False             # 'FH?' answered (hoops_robot v5)
        self.angle_ok = False            # 'P?' answered (hoops_robot v6)
        self.angle_running = False       # an angle shot is under way on the Arduino
        self.angle_wait_ok = False       # the sketch has the wait before shooting (v7)
        self.shot_pending = False        # F sent, reply not yet in
        self.shot_until = 0.0            # monotonic time when the shot has stopped
        self.continuous = False
        self.keepalive_job = None
        self.space_job = None
        self.space_held = False
        self.restart_note = False        # the Uno restarted on its own since Start
        # Power check (hoops_robot v2 'V'). boot_clock survives reconnects so that a
        # restart while the window was away over BLE still shows.
        # 전원 확인(hoops_robot v2 'V'). boot_clock은 재연결 후에도 남아 BLE로 떨어져
        # 있는 동안의 재시작도 보입니다.
        self.vcc_mv = None
        self.boot_clock = None           # monotonic time the Uno last booted

        # EV3 / drive state.
        self.ev3_state = "off"           # off, connecting, on
        self.pressed = set()
        self.release_jobs = {}
        self.key_by_code = {}
        self.speeds = (0, 0)

        self.root = tk.Tk()
        self._build()
        self._bind_keys()
        self.refresh_ports()
        self.refresh_arduino_choices(scan=False)
        self._update_drive()
        self._update_controls()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.after(50, self._pump)
        self.root.after(300, self.root.focus_force)

    # ---- Layout ------------------------------------------------------------------

    def _build(self):
        root = self.root
        root.title("Hoops control")
        root.minsize(960, 700)
        style = ttk.Style(root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("Title.TLabel", font=("Helvetica", 18, "bold"))
        style.configure("Big.TLabel", font=("Helvetica", 15, "bold"))
        style.configure("Hint.TLabel", foreground="#555555")
        style.configure("Stop.TButton", font=("Helvetica", 14, "bold"), padding=(18, 10),
                        foreground="white", background="#c62828")
        style.map("Stop.TButton", background=[("active", "#b71c1c"), ("pressed", "#8e0000")])
        style.configure("Key.TLabel", font=("Helvetica", 14, "bold"), anchor="center",
                        relief="ridge", padding=(10, 6), background="#eeeeee")
        style.configure("KeyOn.TLabel", font=("Helvetica", 14, "bold"), anchor="center",
                        relief="sunken", padding=(10, 6), background="#2e7d32", foreground="white")

        top = ttk.Frame(root, padding=(12, 10, 12, 0))
        top.grid(row=0, column=0, columnspan=2, sticky="ew")
        ttk.Label(top, text="Hoops control", style="Title.TLabel").pack(side="left")
        ttk.Button(top, text="STOP ALL  (Esc)", style="Stop.TButton", takefocus=False,
                   command=self.stop_all).pack(side="right")

        tilt = ttk.LabelFrame(root, text=" Tilt servo · Arduino D9 ", padding=10)
        tilt.grid(row=1, column=0, sticky="nsew", padx=(12, 6), pady=(10, 6))
        shooter = ttk.LabelFrame(root, text=" Shooter · Arduino D6 ", padding=10)
        shooter.grid(row=2, column=0, sticky="nsew", padx=(12, 6), pady=(0, 12))
        drive = ttk.LabelFrame(root, text=" Drive · EV3 ", padding=10)
        drive.grid(row=1, column=1, sticky="nsew", padx=(6, 12), pady=(10, 6))
        log = ttk.LabelFrame(root, text=" Log ", padding=6)
        log.grid(row=2, column=1, sticky="nsew", padx=(6, 12), pady=(0, 12))
        root.columnconfigure(0, weight=1, uniform="half")
        root.columnconfigure(1, weight=1, uniform="half")
        root.rowconfigure(2, weight=1)

        self._build_tilt(tilt)
        self._build_shooter(shooter)
        self._build_drive(drive)
        self._build_log(log)

    def _build_tilt(self, frame):
        frame.columnconfigure(1, weight=1)

        connect = ttk.Frame(frame)
        connect.grid(row=0, column=0, columnspan=3, sticky="ew")
        connect.columnconfigure(3, weight=1)
        self.via_var = tk.StringVar(value=self.settings["arduino_via"])
        for column, via in enumerate(("USB", "BLE")):
            ttk.Radiobutton(connect, text=via, value=via, variable=self.via_var, takefocus=False,
                            command=self._via_changed).grid(row=0, column=column, padx=(0, 6))
        self.arduino_combo = ttk.Combobox(connect, width=30)
        self.arduino_combo.grid(row=0, column=3, sticky="ew", padx=4)
        self.arduino_combo.bind("<<ComboboxSelected>>", lambda _e: self.root.focus_set())
        self.arduino_refresh = ttk.Button(connect, text="Refresh", takefocus=False,
                                          command=self.refresh_arduino_choices)
        self.arduino_refresh.grid(row=0, column=4, padx=2)
        self.arduino_button = ttk.Button(connect, text="Connect", takefocus=False,
                                         command=self.toggle_arduino)
        self.arduino_button.grid(row=0, column=5, padx=(2, 0))
        self.arduino_status = ttk.Label(frame, text="Not connected", style="Hint.TLabel")
        self.arduino_status.grid(row=1, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.power_button = ttk.Button(frame, text="Check power", takefocus=False,
                                       command=self.check_power)
        self.power_button.grid(row=1, column=2, sticky="e", pady=(4, 0))

        ttk.Separator(frame).grid(row=2, column=0, columnspan=3, sticky="ew", pady=10)

        self.tilt_status = ttk.Label(frame, text="", style="Big.TLabel")
        self.tilt_status.grid(row=3, column=0, columnspan=3, sticky="w")

        buttons = ttk.Frame(frame)
        buttons.grid(row=4, column=0, columnspan=3, sticky="w", pady=(8, 4))
        self.start_button = ttk.Button(buttons, text="Start (jumps to 90°)", takefocus=False,
                                       command=self.tilt_start)
        self.start_button.pack(side="left")
        self.hold_button = ttk.Button(buttons, text="Hold here", takefocus=False,
                                      command=self.tilt_hold)
        self.hold_button.pack(side="left", padx=6)

        ttk.Label(frame, text="Goal").grid(row=5, column=0, sticky="w", pady=6)
        self.scale_var = tk.DoubleVar(value=self.tilt_goal)
        self.scale = ttk.Scale(frame, from_=self.tilt_low, to=self.tilt_high, takefocus=False,
                               variable=self.scale_var, command=self._scale_moved)
        self.scale.grid(row=5, column=1, sticky="ew", padx=6)
        self.scale.bind("<ButtonPress-1>", self._scale_pressed)
        self.scale.bind("<ButtonRelease-1>", self._scale_released)
        self.scale_label = ttk.Label(frame, text="", width=5)
        self.scale_label.grid(row=5, column=2, sticky="e")

        jog = ttk.Frame(frame)
        jog.grid(row=6, column=0, columnspan=3, sticky="w", pady=2)
        ttk.Label(jog, text="Step").pack(side="left", padx=(0, 6))
        self.jog_buttons = []
        for delta in (-5, -1, 1, 5):
            button = ttk.Button(jog, text=f"{delta:+d}°", width=5, takefocus=False,
                                command=lambda d=delta: self.tilt_jog(d))
            button.pack(side="left", padx=2)
            self.jog_buttons.append(button)

        presets = ttk.Frame(frame)
        presets.grid(row=7, column=0, columnspan=3, sticky="w", pady=2)
        ttk.Label(presets, text="Go to").pack(side="left", padx=(0, 6))
        self.preset_buttons = {}
        for angle in protocol.PRESET_ANGLES:
            button = ttk.Button(presets, text=f"{angle}°", width=5, takefocus=False,
                                command=lambda a=angle: self.tilt_go(a))
            button.pack(side="left", padx=2)
            self.preset_buttons[angle] = button

        ttk.Separator(frame).grid(row=8, column=0, columnspan=3, sticky="ew", pady=10)

        limits = ttk.Frame(frame)
        limits.grid(row=9, column=0, columnspan=3, sticky="w")
        ttk.Label(limits, text="Allowed range").pack(side="left")
        self.min_var = tk.StringVar(value=str(self.tilt_low))
        self.max_var = tk.StringVar(value=str(self.tilt_high))
        ttk.Spinbox(limits, from_=protocol.HARD_MIN_ANGLE, to=protocol.HARD_MAX_ANGLE, width=5,
                    textvariable=self.min_var).pack(side="left", padx=(8, 2))
        ttk.Label(limits, text="to").pack(side="left")
        ttk.Spinbox(limits, from_=protocol.HARD_MIN_ANGLE, to=protocol.HARD_MAX_ANGLE, width=5,
                    textvariable=self.max_var).pack(side="left", padx=2)
        ttk.Label(limits, text="°").pack(side="left")
        ttk.Button(limits, text="Apply", takefocus=False, command=self.apply_range).pack(
            side="left", padx=8)
        ttk.Label(frame, style="Hint.TLabel", wraplength=400, justify="left",
                  text=f"Inside {protocol.HARD_MIN_ANGLE}–{protocol.HARD_MAX_ANGLE}° and including "
                       "90°. Angles are servo angles, not the measured launch angle.").grid(
            row=10, column=0, columnspan=3, sticky="w", pady=(4, 0))

        speed = ttk.Frame(frame)
        speed.grid(row=11, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Label(speed, text="Tilt speed").pack(side="left")
        self.tilt_speed_var = tk.StringVar(value=str(int(protocol.TILT_DEG_PER_S)))
        ttk.Spinbox(speed, from_=protocol.MIN_TILT_SPEED, to=protocol.MAX_TILT_SPEED,
                    increment=15, width=5, textvariable=self.tilt_speed_var).pack(
            side="left", padx=(8, 2))
        ttk.Label(speed, text="°/s").pack(side="left")
        self.tilt_speed_save = ttk.Button(speed, text="Save to Arduino", takefocus=False,
                                          command=self.save_tilt_speed)
        self.tilt_speed_save.pack(side="left", padx=8)

    def _build_shooter(self, frame):
        frame.columnconfigure(0, weight=1)
        self.shooter_status = ttk.Label(frame, text="", style="Big.TLabel")
        self.shooter_status.grid(row=0, column=0, sticky="w")

        buttons = ttk.Frame(frame)
        buttons.grid(row=1, column=0, sticky="w", pady=(8, 4))
        self.armed_var = tk.BooleanVar(value=False)
        self.armed_check = ttk.Checkbutton(buttons, text="Armed", variable=self.armed_var,
                                           takefocus=False, command=self._armed_changed)
        self.armed_check.pack(side="left", padx=(0, 10))
        self.shot_button = ttk.Button(buttons, text="Single shot (Space)", takefocus=False,
                                      command=self.shoot_once)
        self.shot_button.pack(side="left")
        self.continuous_button = ttk.Button(buttons, text="Continuous", width=15,
                                            takefocus=False, command=self.toggle_continuous)
        self.continuous_button.pack(side="left", padx=6)
        self.shooter_stop_button = ttk.Button(buttons, text="Stop shooter", takefocus=False,
                                              command=self.shooter_stop)
        self.shooter_stop_button.pack(side="left")

        settings = ttk.Frame(frame)
        settings.grid(row=2, column=0, sticky="w", pady=4)
        self.shot_speed_var = tk.StringVar(value="100")
        self.shot_ms_var = tk.StringVar(value="600")
        ttk.Label(settings, text="Speed").pack(side="left")
        ttk.Spinbox(settings, from_=-100, to=100, increment=10, width=5,
                    textvariable=self.shot_speed_var).pack(side="left", padx=(6, 2))
        ttk.Label(settings, text="%").pack(side="left", padx=(0, 12))
        self.hall_var = tk.BooleanVar(value=False)
        self.hall_check = ttk.Checkbutton(settings, text="Hall stop", variable=self.hall_var,
                                          takefocus=False, command=self._hall_changed)
        self.hall_check.pack(side="left", padx=(0, 12))
        self.shot_ms_label = ttk.Label(settings, text="Shot time")
        self.shot_ms_label.pack(side="left")
        ttk.Spinbox(settings, from_=protocol.MIN_SHOT_MS, to=protocol.MAX_SHOT_MS, increment=50,
                    width=6, textvariable=self.shot_ms_var).pack(side="left", padx=(6, 2))
        ttk.Label(settings, text="ms").pack(side="left", padx=(0, 12))
        self.shooter_save = ttk.Button(settings, text="Save to Arduino", takefocus=False,
                                       command=self.save_shooter)
        self.shooter_save.pack(side="left")

        angle = ttk.Frame(frame)
        angle.grid(row=3, column=0, sticky="w", pady=4)
        ttk.Label(angle, text="Angle shot").pack(side="left")
        self.angle_var = tk.StringVar(value="140")
        ttk.Spinbox(angle, from_=protocol.HARD_MIN_ANGLE, to=protocol.HARD_MAX_ANGLE, width=5,
                    textvariable=self.angle_var).pack(side="left", padx=(6, 2))
        ttk.Label(angle, text="°").pack(side="left", padx=(0, 6))
        self.angle_button = ttk.Button(angle, text="Fire at angle", takefocus=False,
                                       command=self.fire_angle)
        self.angle_button.pack(side="left", padx=(0, 12))
        ttk.Label(angle, text="Run").pack(side="left")
        self.run_ms_var = tk.StringVar(value="2000")
        ttk.Spinbox(angle, from_=protocol.MIN_RUN_MS, to=protocol.MAX_RUN_MS, increment=100,
                    width=6, textvariable=self.run_ms_var).pack(side="left", padx=(6, 2))
        ttk.Label(angle, text="ms").pack(side="left", padx=(0, 6))
        ttk.Label(angle, text="Wait").pack(side="left")
        self.wait_ms_var = tk.StringVar(value="100")
        ttk.Spinbox(angle, from_=0, to=protocol.MAX_WAIT_MS, increment=100,
                    width=5, textvariable=self.wait_ms_var).pack(side="left", padx=(6, 2))
        ttk.Label(angle, text="ms").pack(side="left", padx=(0, 6))
        self.angle_save = ttk.Button(angle, text="Save", takefocus=False,
                                     command=self.save_angle_run)
        self.angle_save.pack(side="left")

        ttk.Label(frame, style="Hint.TLabel", wraplength=420, justify="left", text=(
            "Unhook the spring for the first tests. With Hall stop a shot ends at the next "
            "magnet and the time is only a safety limit; without it the time sets the shot. "
            "Angle shot: the tilt rises to the angle and waits Wait ms to settle, the "
            "shooter runs for Run ms, then the "
            f"tilt returns below {protocol.HEIGHT_LIMIT_ANGLE}° while the shooter turns on to "
            "the magnet. Hold here, Stop shooter or Esc stop it. Continuous stops by itself "
            "2 s after the link is lost.")).grid(row=4, column=0, sticky="w", pady=(4, 0))

    def _build_drive(self, frame):
        frame.columnconfigure(1, weight=1)

        connect = ttk.Frame(frame)
        connect.grid(row=0, column=0, columnspan=2, sticky="ew")
        connect.columnconfigure(1, weight=1)
        ttk.Label(connect, text="Port").grid(row=0, column=0, padx=(0, 6))
        self.ev3_combo = ttk.Combobox(connect, width=26)
        self.ev3_combo.grid(row=0, column=1, sticky="ew", padx=4)
        self.ev3_combo.bind("<<ComboboxSelected>>", lambda _e: self.root.focus_set())
        ttk.Button(connect, text="Refresh", takefocus=False, command=self.refresh_ports).grid(
            row=0, column=2, padx=2)
        self.ev3_button = ttk.Button(connect, text="Connect", takefocus=False,
                                     command=self.toggle_ev3)
        self.ev3_button.grid(row=0, column=3, padx=(2, 0))

        motors = ttk.Frame(frame)
        motors.grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self.left_var = tk.StringVar(value=self.settings["ev3_left"])
        self.right_var = tk.StringVar(value=self.settings["ev3_right"])
        for label, variable in (("Left motor", self.left_var), ("Right motor", self.right_var)):
            ttk.Label(motors, text=label).pack(side="left", padx=(0, 4))
            combo = ttk.Combobox(motors, values=list(protocol.PORT_BITS), width=3,
                                 state="readonly", textvariable=variable)
            combo.pack(side="left", padx=(0, 14))
            combo.bind("<<ComboboxSelected>>", lambda _e: self.root.focus_set())
        self.ev3_status = ttk.Label(frame, text="Not connected", style="Hint.TLabel")
        self.ev3_status.grid(row=2, column=0, columnspan=2, sticky="w", pady=(4, 0))

        ttk.Separator(frame).grid(row=3, column=0, columnspan=2, sticky="ew", pady=10)

        ttk.Label(frame, text="Top speed").grid(row=4, column=0, sticky="w")
        self.speed_var = tk.DoubleVar(value=self.settings["ev3_speed"])
        ttk.Scale(frame, from_=10, to=100, variable=self.speed_var, takefocus=False,
                  command=self._speed_moved).grid(row=4, column=1, sticky="ew", padx=6)
        self.speed_label = ttk.Label(frame, text="", width=6)
        self.speed_label.grid(row=4, column=2, sticky="e")

        pad = ttk.Frame(frame)
        pad.grid(row=5, column=0, columnspan=3, pady=12)
        self.key_labels = {}
        for key, row, column in (("w", 0, 1), ("a", 1, 0), ("s", 1, 1), ("d", 1, 2)):
            label = ttk.Label(pad, text=key.upper(), style="Key.TLabel", width=3)
            label.grid(row=row, column=column, padx=3, pady=3)
            self.key_labels[key] = label

        self.wheels_label = ttk.Label(frame, text="", style="Big.TLabel")
        self.wheels_label.grid(row=6, column=0, columnspan=3)

        self.beep_button = ttk.Button(frame, text="Beep (link test)", takefocus=False,
                                      command=self.ev3.beep)
        self.beep_button.grid(row=7, column=0, columnspan=3, pady=(10, 0))

        ttk.Label(frame, style="Hint.TLabel", justify="left", text=(
            "W / S  forward / back     A / D  turn\n"
            "1–9, 0  top speed 10–100 %\n"
            "↑ / ↓  tilt ±1°  (Shift: ±5°)\n"
            "Space  single shot (when armed)     Esc  stop all\n"
            "Click an empty spot in the window if keys stop working.")).grid(
            row=8, column=0, columnspan=3, sticky="w", pady=(12, 0))
        self._speed_moved()

    def _build_log(self, frame):
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        self.log_text = tk.Text(frame, height=7, width=40, state="disabled", wrap="word",
                                font=("Menlo" if sys.platform == "darwin" else "Consolas", 11))
        self.log_text.grid(row=0, column=0, columnspan=3, sticky="nsew")
        scrollbar = ttk.Scrollbar(frame, command=self.log_text.yview)
        scrollbar.grid(row=0, column=3, sticky="ns")
        self.log_text.configure(yscrollcommand=scrollbar.set)
        ttk.Label(frame, text="Arduino command").grid(row=1, column=0, sticky="e", pady=(6, 0))
        self.command_var = tk.StringVar()
        entry = ttk.Entry(frame, textvariable=self.command_var, width=12)
        entry.grid(row=1, column=1, sticky="w", padx=6, pady=(6, 0))
        entry.bind("<Return>", lambda _e: self.send_raw())
        ttk.Button(frame, text="Send", takefocus=False, command=self.send_raw).grid(
            row=1, column=2, sticky="w", pady=(6, 0))

    # ---- Keyboard ------------------------------------------------------------------

    def _bind_keys(self):
        self.root.bind_all("<KeyPress>", self._key_down, add="+")
        self.root.bind_all("<KeyRelease>", self._key_up, add="+")
        self.root.bind_all("<Button-1>", self._clicked, add="+")
        self.root.bind("<FocusOut>", lambda _e: self.root.after(150, self._check_focus))

    def _typing(self, event):
        try:
            return event.widget.winfo_class() in TYPING_WIDGETS
        except Exception:
            return True

    def _clicked(self, event):
        if not self._typing(event):
            self.root.focus_set()

    def _check_focus(self):
        try:
            focused = self.root.focus_get() is not None
        except (KeyError, tk.TclError):
            focused = True
        if not focused and self.pressed:
            # The window lost focus: key releases would go elsewhere, so stop driving.
            # 창이 포커스를 잃으면 키 뗌이 다른 곳으로 가므로 주행을 멈춥니다.
            self._release_all()

    def _key_down(self, event):
        if event.keysym == "Escape":
            self.stop_all()
            return "break"
        if self._typing(event):
            return None
        key = protocol.drive_key(event.keysym, event.char, event.keycode, WINDOWS)
        if key:
            self.key_by_code[event.keycode] = key
            job = self.release_jobs.pop(key, None)
            if job:
                self.root.after_cancel(job)
            if key not in self.pressed:
                self.pressed.add(key)
                self._update_drive()
            return "break"
        speed = protocol.speed_key(event.keysym)
        if speed:
            self.speed_var.set(speed)
            self._speed_moved()
            return "break"
        if event.keysym in ("Up", "Down"):
            step = 5 if event.state & 0x1 else 1
            self.tilt_jog(step if event.keysym == "Up" else -step)
            return "break"
        if event.keysym == "space":
            # One shot per press: auto-repeat while held must not fire again.
            # 누를 때마다 한 발: 누르고 있는 동안의 자동 반복으로 다시 쏘지 않습니다.
            if self.space_job:
                self.root.after_cancel(self.space_job)
                self.space_job = None
            if not self.space_held:
                self.space_held = True
                self.shoot_once()
            return "break"
        return None

    def _key_up(self, event):
        if event.keysym == "space" and self.space_held:
            if self.space_job:
                self.root.after_cancel(self.space_job)
            self.space_job = self.root.after(KEY_RELEASE_DELAY_MS, self._space_released)
            return
        key = (protocol.drive_key(event.keysym, event.char, event.keycode, WINDOWS)
               or self.key_by_code.get(event.keycode))
        if key and key in self.pressed:
            job = self.release_jobs.pop(key, None)
            if job:
                self.root.after_cancel(job)
            self.release_jobs[key] = self.root.after(KEY_RELEASE_DELAY_MS, self._release, key)

    def _release(self, key):
        self.release_jobs.pop(key, None)
        self.pressed.discard(key)
        self._update_drive()

    def _space_released(self):
        self.space_job = None
        self.space_held = False

    def _release_all(self):
        for job in self.release_jobs.values():
            self.root.after_cancel(job)
        self.release_jobs.clear()
        self.pressed.clear()
        self._update_drive()

    # ---- Drive -----------------------------------------------------------------------

    def _speed_value(self):
        return protocol.clamp(round(self.speed_var.get() / 10) * 10, 10, 100)

    def _speed_moved(self, *_args):
        speed = self._speed_value()
        self.speed_label.configure(text=f"{speed} %")
        if speed != self.settings["ev3_speed"]:
            self.settings["ev3_speed"] = speed
            self._update_drive()

    def _update_drive(self):
        for key, label in self.key_labels.items():
            label.configure(style="KeyOn.TLabel" if key in self.pressed else "Key.TLabel")
        speeds = protocol.drive_speeds(self.pressed, self._speed_value())
        if speeds != self.speeds:
            self.speeds = speeds
            if self.ev3_state == "on":
                self.ev3.drive(*speeds)
        self.wheels_label.configure(text=f"Left {speeds[0]:+4d} %     Right {speeds[1]:+4d} %")

    def toggle_ev3(self):
        if self.ev3_state != "off":
            self.ev3.disconnect()
            return
        port = self.ev3_combo.get().strip()
        left, right = self.left_var.get(), self.right_var.get()
        if not port:
            messagebox.showinfo("EV3", "Pair the EV3 first, then choose its serial port.")
            return
        if left == right:
            messagebox.showerror("EV3", "Left and right motor must use different ports.")
            return
        self.settings.update(ev3_port=port, ev3_left=left, ev3_right=right)
        self.ev3_state = "connecting"
        self._log(f"EV3: opening {port} (Bluetooth can take 10 s) …")
        self.ev3.connect(port, left, right)
        self._update_controls()

    # ---- Arduino connection ------------------------------------------------------------

    def _via_changed(self):
        self.settings["arduino_via"] = self.via_var.get()
        self.arduino_combo.set("")
        self.refresh_arduino_choices(scan=False)

    def refresh_ports(self):
        ports = links.serial_ports()
        usb = sorted(ports, key=lambda p: (not any(k in p for k in ("usbmodem", "usbserial", "COM")), p))
        ev3 = sorted(ports, key=lambda p: ("EV3" not in p.upper(), p))
        self.usb_ports = usb
        self.ev3_combo["values"] = ev3
        if not self.ev3_combo.get():
            saved = self.settings["ev3_port"]
            guess = next((p for p in ev3 if "EV3" in p.upper()), "")
            self.ev3_combo.set(saved or guess)
        if self.via_var.get() == "USB":
            self.arduino_combo["values"] = usb
            if not self.arduino_combo.get():
                saved = self.settings["arduino_usb_port"]
                guess = next((p for p in usb if "usbmodem" in p or "usbserial" in p), "")
                self.arduino_combo.set(saved if saved in usb else guess)

    def refresh_arduino_choices(self, scan=True):
        if self.via_var.get() == "USB":
            self.refresh_ports()
            return
        self.arduino_combo["values"] = [self._ble_text(e) for e in self.ble_entries]
        if not self.arduino_combo.get() and self.settings["arduino_ble_address"]:
            self.arduino_combo.set(self.settings["arduino_ble_address"])
        if scan and not self.ble_scanning:
            self.ble_scanning = True
            self._log("BLE: scanning for 8 s …")
            self._update_controls()

            def work():
                try:
                    self.events.put(("ble_scan", links.scan_ble(), None))
                except Exception as exc:
                    self.events.put(("ble_scan", [], str(exc) or type(exc).__name__))

            threading.Thread(target=work, daemon=True).start()

    @staticmethod
    def _ble_text(entry):
        name, address, rssi = entry
        return f"{name} · {address} · {rssi} dBm"

    def toggle_arduino(self):
        if self.arduino_label or self.arduino_connecting:
            self.arduino.disconnect()
            return
        text = self.arduino_combo.get().strip()
        if not text:
            messagebox.showinfo("Arduino", "Choose a USB port or scan for the BLE module first.")
            return
        self.arduino_connecting = True
        if self.via_var.get() == "USB":
            self.settings["arduino_usb_port"] = text
            self._log(f"Arduino: opening {text} (the Uno restarts) …")
            self.arduino.connect_usb(text)
        else:
            index = self.arduino_combo.current()
            address = self.ble_entries[index][1] if index >= 0 else text
            self.settings["arduino_ble_address"] = address
            self._log(f"Arduino: connecting to BLE {address} …")
            self.arduino.connect_ble(address)
        self._update_controls()

    def check_power(self):
        if self.arduino_label:
            self.arduino.request("V")

    def send_raw(self):
        command = self.command_var.get().strip()
        if not command:
            return
        if not command.isascii() or len(command) > MAX_COMMAND_LENGTH:
            self._log(f"! The sketch takes ASCII commands up to {MAX_COMMAND_LENGTH} characters.")
            return
        if not self.arduino_label:
            self._log("! Connect the Arduino first.")
            return
        self.command_var.set("")
        self.arduino.request(command)

    # ---- Tilt --------------------------------------------------------------------------

    def _tilt_allowed(self, need_on=True):
        if not self.arduino_label:
            self._log("! Connect the Arduino first.")
            return False
        if not self.sketch_ok:
            self._log("! The Arduino did not answer like hoops_bluetooth_angle_180.")
            return False
        if need_on and not self.tilt_on:
            self._log("! Press Start first: the sketch begins at 90°.")
            return False
        return True

    def _tilt_send(self, command):
        if self.tilt_inflight:
            self.tilt_next = command
            return
        self.tilt_inflight = command
        self.arduino.request(command)

    def _tilt_done(self):
        self.tilt_inflight = None
        if self.tilt_next:
            command, self.tilt_next = self.tilt_next, None
            self._tilt_send(command)

    def tilt_start(self):
        if self._tilt_allowed(need_on=False):
            self.tilt_goal = protocol.START_ANGLE
            self._tilt_send("C")

    def tilt_hold(self):
        if self._tilt_allowed(need_on=False):
            self.tilt_next = None
            self.arduino.request("S")

    def tilt_go(self, angle):
        if not self._tilt_allowed():
            return
        if self.angle_running:
            self._log("! The angle shot moves the tilt: wait for it, or press Hold here.")
            return
        angle = protocol.clamp(angle, self.tilt_low, self.tilt_high)
        self.tilt_goal = angle
        self._tilt_send(protocol.tilt_command(angle))
        self._update_controls()

    def tilt_jog(self, delta):
        if self.tilt_on:
            self.tilt_go(self.tilt_goal + delta)
        else:
            self._tilt_allowed()

    def save_tilt_speed(self):
        try:
            speed = int(self.tilt_speed_var.get())
        except ValueError:
            speed = None
        error = protocol.validate_tilt_speed(speed)
        if error:
            messagebox.showerror("Tilt speed", error)
        elif not self.arduino_label:
            self._log("! Connect the Arduino first.")
        elif not self.tilt_speed_ok:
            self._log("! The tilt speed needs hoops_robot v4 on the Uno.")
        else:
            self.arduino.request(f"R{speed}")
        self.root.focus_set()

    def _scale_moved(self, *_args):
        self.scale_label.configure(text=f"{round(self.scale_var.get())}°")

    def _scale_pressed(self, _event):
        self.dragging = True

    def _scale_released(self, _event):
        self.dragging = False
        if self.scale.instate(["!disabled"]):
            self.tilt_go(round(self.scale_var.get()))

    def apply_range(self):
        try:
            low, high = int(self.min_var.get()), int(self.max_var.get())
        except ValueError:
            low = high = -1
        error = protocol.validate_range(low, high)
        if error:
            messagebox.showerror("Tilt range", error)
            self.min_var.set(str(self.tilt_low))
            self.max_var.set(str(self.tilt_high))
            return
        self.tilt_low, self.tilt_high = low, high
        self.settings.update(tilt_min=low, tilt_max=high)
        self._save_settings()
        self.scale.configure(from_=low, to=high)
        self._log(f"Tilt range set to {low}–{high}°.")
        if self.tilt_on and not low <= self.tilt_goal <= high:
            self._log("Goal was outside the new range: moving to the nearest limit.")
            self.tilt_go(self.tilt_goal)
        self._update_controls()
        self.root.focus_set()

    # ---- Shooter -----------------------------------------------------------------------

    def _shooter_allowed(self, need_armed=True):
        if not self.arduino_label:
            self._log("! Connect the Arduino first.")
            return False
        if not self.shooter_ok:
            self._log("! The shooter needs the hoops_robot sketch on the Uno.")
            return False
        if need_armed and not self.armed_var.get():
            self._log("! Tick Armed first.")
            return False
        return True

    def _shooter_busy(self):
        return (self.continuous or self.shot_pending or self.angle_running
                or time.monotonic() < self.shot_until)

    def shoot_once(self):
        if not self._shooter_allowed():
            return
        if self._shooter_busy():
            self._log("! The shooter is still running.")
            return
        self.shot_pending = True
        self.arduino.request("F")
        self._update_controls()

    def toggle_continuous(self):
        if self.continuous:
            self.shooter_stop()
        elif self._shooter_allowed():
            self.arduino.request("FC")

    def shooter_stop(self):
        self._end_continuous()
        if self.arduino_label and self.shooter_ok:
            self.arduino.request("FX")

    def _armed_changed(self):
        if not self.armed_var.get() and self._shooter_busy():
            self.shooter_stop()
        self._update_controls()

    def save_shooter(self):
        try:
            speed, shot_ms = int(self.shot_speed_var.get()), int(self.shot_ms_var.get())
        except ValueError:
            speed = shot_ms = None
        error = protocol.validate_shooter(speed, shot_ms)
        if error:
            messagebox.showerror("Shooter", error)
        elif self._shooter_allowed(need_armed=False):
            self.arduino.request(f"FV{speed}")
            self.arduino.request(f"FT{shot_ms}")
            self.arduino.request("F?")
        self.root.focus_set()

    def fire_angle(self):
        try:
            angle, run_ms = int(self.angle_var.get()), int(self.run_ms_var.get())
        except ValueError:
            angle = run_ms = None
        error = protocol.validate_angle_shot(angle, run_ms)
        if error:
            messagebox.showerror("Angle shot", error)
        elif not self._shooter_allowed():
            pass
        elif not self.angle_ok:
            self._log("! The angle shot needs hoops_robot v6 on the Uno.")
        elif not self.tilt_on:
            self._log("! Press Start first: the sketch begins at 90°.")
        elif self._shooter_busy():
            self._log("! The shooter is still running.")
        else:
            self.tilt_next = None
            self.arduino.request(f"P{angle}")
        self.root.focus_set()

    def save_angle_run(self):
        try:
            run_ms, wait_ms = int(self.run_ms_var.get()), int(self.wait_ms_var.get())
        except ValueError:
            run_ms = wait_ms = None
        error = protocol.validate_angle_shot(protocol.START_ANGLE, run_ms, wait_ms)
        if error:
            messagebox.showerror("Angle shot", error)
        elif self._shooter_allowed(need_armed=False) and self.angle_ok:
            self.arduino.request(f"PT{run_ms}")
            if self.angle_wait_ok:
                self.arduino.request(f"PW{wait_ms}")
            else:
                self._log("! The wait before shooting needs hoops_robot v7 on the Uno.")
            self.arduino.request("P?")
        self.root.focus_set()

    def _on_angle_reply(self, command, reply, clock):
        if command == "P?":
            status = protocol.parse_angle_status(reply)
            self.angle_ok = status is not None
            if status is not None:
                self.run_ms_var.set(str(status["run_ms"]))
                self.angle_wait_ok = status["wait_ms"] is not None
                if self.angle_wait_ok:
                    self.wait_ms_var.set(str(status["wait_ms"]))
            return
        if command.startswith("PT"):
            return
        started = protocol.parse_angle_started(reply)
        if started is not None:
            angle, back = started
            self.angle_running = True
            self.tilt.move(angle, clock)
            self.tilt_goal = angle
            self._log(f"Angle shot: up to {angle}°, shooting, then back to {back}°.")

    def _angle_finished(self):
        self.angle_running = False
        self.shot_until = 0.0
        # Learn where the Arduino left the tilt.
        # 아두이노가 기울기를 어디에 두었는지 묻습니다.
        self.arduino.request("?")

    def _hall_changed(self):
        wanted = self.hall_var.get()
        self.hall_var.set(not wanted)          # shown once the Arduino confirms
        if self._shooter_allowed(need_armed=False) and self.hall_ok:
            self.arduino.request("FH1" if wanted else "FH0")
        self.root.focus_set()

    def _show_hall(self, on):
        self.hall_var.set(on)
        self.shot_ms_label.configure(text="Safety limit" if on else "Shot time")

    def _start_continuous(self):
        self.continuous = True
        if self.keepalive_job is None:
            self.keepalive_job = self.root.after(KEEPALIVE_MS, self._keepalive)

    def _end_continuous(self):
        # Stop the keepalive at once: even if FX or S is lost, the sketch stops within 2 s.
        # 연결 유지 신호를 바로 멈춥니다: FX나 S가 사라져도 스케치는 2초 안에 멈춥니다.
        self.continuous = False
        if self.keepalive_job is not None:
            self.root.after_cancel(self.keepalive_job)
            self.keepalive_job = None

    def _keepalive(self):
        self.keepalive_job = None
        if self.continuous and self.arduino_label:
            self.arduino.send("K")
            self.keepalive_job = self.root.after(KEEPALIVE_MS, self._keepalive)

    def _on_shooter_reply(self, command, reply, clock):
        if command == "F?":
            self.shooter_checked = True
            status = protocol.parse_shooter_status(reply)
            if status is None:
                if self.shooter_ok or not reply.startswith("ERR"):
                    self._log("! Unexpected shooter reply.")
                else:
                    self._log("Shooter not available: the Uno runs the tilt-only test sketch.")
                self.shooter_ok = False
                return
            if not self.shooter_ok:
                self._log("Shooter ready (hoops_robot).")
            self.shooter_ok = True
            self.shot_speed_var.set(str(status["speed"]))
            self.shot_ms_var.set(str(status["shot_ms"]))
        elif command == "F":
            self.shot_pending = False
            shot_ms = protocol.parse_shot_reply(reply)
            if shot_ms is not None:
                self.shot_until = clock + shot_ms / 1000 + protocol.SHOT_RELEASE_S
        elif command == "FH?":
            status = protocol.parse_hall_status(reply)
            self.hall_ok = status is not None
            if status is not None:
                self._show_hall(status["on"])
                self._log("Hall stop " + ("on: a shot ends at the next magnet." if status["on"]
                                          else "off: shots are timed."))
        elif command in ("FH1", "FH0") and reply.startswith("OK: hall stop"):
            self._show_hall(command == "FH1")
        elif command == "FC" and reply.startswith("OK: continuous"):
            self._start_continuous()
        elif command == "FX" and reply.startswith("OK") and self.angle_running:
            self._end_continuous()
            self._angle_finished()
        elif command == "FX" and reply.startswith("OK"):
            self._end_continuous()
            self.shot_until = 0.0

    # ---- Stop ------------------------------------------------------------------------

    def stop_all(self):
        self._release_all()
        self._end_continuous()
        self.shot_until = 0.0
        if self.ev3_state == "on":
            self.ev3.stop()
        if self.arduino_label and self.sketch_ok:
            # S also stops the shooter in hoops_robot.
            # hoops_robot에서는 S가 발사 모터도 멈춥니다.
            self.tilt_next = None
            self.arduino.request("S")
        self._log("STOP ALL")

    # ---- Events from the links -----------------------------------------------------------

    def _pump(self):
        try:
            while True:
                self._handle(self.events.get_nowait())
        except queue.Empty:
            pass
        self._show_tilt()
        self._show_shooter()
        self.root.after(50, self._pump)

    def _handle(self, event):
        kind = event[0]
        if kind == "arduino_connected":
            self.arduino_connecting = False
            self.arduino_label = event[1]
            self._reset_arduino_state()
            self._save_settings()
            self._log(f"Arduino connected ({event[1]}). Asking for status …")
            if event[1].startswith("USB"):
                # Opening the USB port restarts the Uno on purpose.
                # USB 포트를 열면 Uno가 의도적으로 재시작합니다.
                self.boot_clock = None
            self.arduino.request("?")
            self.arduino.request("F?")
            self.arduino.request("FH?")
            self.arduino.request("P?")
            self.arduino.request("R?")
            self.arduino.request("V")
        elif kind == "arduino_disconnected":
            self.arduino_connecting = False
            self.arduino_label = None
            self._reset_arduino_state()
            self._log(f"Arduino: {event[1]}")
        elif kind == "arduino_sent":
            self._log(f"→ {event[1]}")
        elif kind == "arduino_restarted":
            self._log(f"← {event[1]}")
            if self.arduino_label:
                self._arduino_restarted()
        elif kind == "arduino_line":
            self._log(f"← {event[1]}")
            if protocol.parse_angle_done(event[1]) is not None:
                self._angle_finished()
            done = protocol.parse_hall_done(event[1])
            if done is not None:
                # The shot has ended; the sketch takes the next F at once.
                # 발사가 끝났으며, 스케치는 다음 F를 바로 받습니다.
                self.shot_until = 0.0
                if not done[0]:
                    self._log("! No magnet reached the hall sensor: check its gap and the "
                              "magnet's pole, or raise the safety limit.")
            if event[1].startswith("INFO: shooter off"):
                self._end_continuous()
                self._log("! Continuous shooting stopped: the Arduino missed the keepalive.")
        elif kind == "arduino_reply":
            self._on_reply(event[1], event[2])
        elif kind == "arduino_failed":
            command, message = event[1], event[2]
            if command is None:
                self.arduino_connecting = False
                self._log(f"! Arduino: {message}")
                if "busy" in message.lower():
                    self._log("! The port is in use: close the Serial Monitor or other terminals first.")
            else:
                self._log(f"! {command}: {message}")
                if command == self.tilt_inflight:
                    self._tilt_done()
                if command.upper() == "F":
                    self.shot_pending = False
                elif command.upper() == "F?":
                    self.shooter_checked = True
        elif kind == "ble_scan":
            entries, error = event[1], event[2]
            self.ble_scanning = False
            self.ble_entries = entries
            if error:
                self._log(f"! BLE scan: {error}")
            else:
                self._log(f"BLE: {len(entries)} device(s) found.")
            if self.via_var.get() == "BLE":
                self.arduino_combo["values"] = [self._ble_text(e) for e in entries]
                if entries:
                    self.arduino_combo.current(0)
        elif kind == "ev3_connected":
            self.ev3_state = "on"
            self._save_settings()
            self._log(f"EV3 connected on {event[1]} (it beeped).")
            self.speeds = None
            self._update_drive()
        elif kind == "ev3_disconnected":
            self.ev3_state = "off"
            self._log(f"EV3: {event[1]}")
        elif kind == "ev3_error":
            if self.ev3_state == "connecting":
                self.ev3_state = "off"
            self._log(f"! EV3: {event[1]}")
        self._update_controls()

    def _arduino_restarted(self):
        self.tilt_on = False
        self.tilt_inflight = self.tilt_next = None
        self.shot_pending = False
        self.shot_until = 0.0
        self.angle_running = False
        self._end_continuous()
        self.restart_note = True
        self._log("! The Arduino restarted by itself, almost always because the supply "
                  "voltage dropped when a servo started. Check the supply current limit. "
                  "The tilt servo is now off: press Start (jumps to 90°).")

    def _reset_arduino_state(self):
        self.restart_note = False
        self.sketch_ok = self.tilt_on = False
        self.tilt_inflight = self.tilt_next = None
        self.shooter_checked = self.shooter_ok = False
        self.hall_ok = False
        self.angle_ok = self.angle_running = self.angle_wait_ok = False
        self._show_hall(False)
        self.tilt_speed_ok = False
        self.tilt.speed = protocol.TILT_DEG_PER_S
        self.shot_pending = False
        self.shot_until = 0.0
        self._end_continuous()
        self.armed_var.set(False)
        self.vcc_mv = None

    def _on_vitals(self, reply, clock):
        vitals = protocol.parse_vitals(reply)
        if vitals is None:
            self.vcc_mv = None
            if self.shooter_ok:
                self._log("! This hoops_robot is older than v2 and cannot report its power: "
                          "upload hoops_robot again.")
            return
        volts = vitals["vcc_mv"] / 1000
        self._log(f"Arduino: hoops_robot fw {vitals['fw']} · {volts:.2f} V · "
                  f"running {vitals['up_s']} s")
        self.vcc_mv = vitals["vcc_mv"]
        if vitals["vcc_mv"] < protocol.LOW_VCC_MV:
            self._log(f"! The Arduino gets only {volts:.2f} V, it needs about 5 V. Feed 5.0 V "
                      "into the 5V pin, or 7-12 V into VIN or the barrel jack.")
        boot = clock - vitals["up_s"]
        # Uptime counts whole seconds, so allow a little slack.
        # 가동 시간은 초 단위이므로 약간 여유를 둡니다.
        restarted = self.boot_clock is not None and boot > self.boot_clock + 3
        self.boot_clock = boot
        if restarted:
            if self.tilt_on or self.continuous or self._shooter_busy():
                self._arduino_restarted()
            else:
                self._log("! The Arduino restarted since the last check, almost always because "
                          "its supply voltage dropped. Check the power wiring and current limit.")

    def _on_reply(self, command, reply):
        self._log(f"← {reply}")
        clock = time.monotonic()
        if command.upper() == "V":
            self._on_vitals(reply, clock)
        elif command.upper().startswith("F"):
            self._on_shooter_reply(command.upper(), reply, clock)
        elif command.upper().startswith("R"):
            self._on_tilt_speed_reply(reply, clock)
        elif command.upper().startswith("P"):
            self._on_angle_reply(command.upper(), reply, clock)
        elif command == "?":
            known, on, target, current = protocol.parse_status(reply)
            self.sketch_ok = known
            if not known:
                self._log("! Unexpected reply. Upload hoops_bluetooth_angle_180 to the Uno.")
            else:
                self.tilt_on = on
                if on:
                    self.tilt.jump(current, clock)
                    self.tilt.move(target, clock)
                    self.tilt_goal = target
                    if not self.tilt_low <= target <= self.tilt_high:
                        self._log("Servo is outside the allowed range; use Go to or the slider.")
        else:
            angle = protocol.parse_target_reply(reply)
            if angle is not None:
                if self.tilt_on:
                    self.tilt.move(angle, clock)
                else:
                    self.tilt.jump(angle, clock)
                    self.tilt_on = True
                    self.restart_note = False
                if self.tilt_next is None:
                    self.tilt_goal = angle
            elif reply.startswith("STOP"):
                self._end_continuous()
                self.shot_until = 0.0
                self.angle_running = False
                self.arduino.request("?")
            elif reply.startswith("ERR") and "first" in reply and self.tilt_on:
                # The Uno restarted (for example a power dip) and needs C again.
                # Uno가 다시 시작되어(예: 전압 강하) C가 다시 필요합니다.
                self._arduino_restarted()
        if command == self.tilt_inflight:
            self._tilt_done()

    def _on_tilt_speed_reply(self, reply, clock):
        speed = protocol.parse_tilt_speed(reply)
        if speed is None:
            if not self.tilt_speed_ok and reply.startswith("ERR"):
                self._log(f"Tilt speed fixed at {protocol.TILT_DEG_PER_S:.0f}°/s: "
                          "upload hoops_robot v4 to change it.")
            return
        # Keep the estimate continuous when the speed changes during a move.
        # 이동 중 속도가 바뀌어도 추정 위치가 끊기지 않게 합니다.
        self.tilt.move(self.tilt.target, clock)
        self.tilt.speed = speed
        self.tilt_speed_ok = True
        self.tilt_speed_var.set(str(speed))
        self._log(f"Tilt speed {speed}°/s.")

    # ---- Display ----------------------------------------------------------------------

    def _show_tilt(self):
        if not self.arduino_label:
            text = "Arduino not connected"
        elif not self.sketch_ok:
            text = "Waiting for the sketch …"
        elif not self.tilt_on and self.restart_note:
            text = "Arduino restarted · press Start (jumps to 90°)"
        elif not self.tilt_on:
            text = "Servo off · Start jumps to 90° at full speed"
        else:
            clock = time.monotonic()
            if self.angle_running:
                text = "Angle shot running …"
            elif self.tilt.moving(clock):
                text = f"Moving to {self.tilt.target}° · now ≈ {self.tilt.now(clock):.0f}°"
            else:
                text = f"Holding {self.tilt.target}°"
        self.tilt_status.configure(text=text)
        if not self.dragging and round(self.scale_var.get()) != self.tilt_goal:
            self.scale_var.set(protocol.clamp(self.tilt_goal, self.tilt_low, self.tilt_high))
            self._scale_moved()

    def _show_shooter(self):
        busy = self._shooter_busy()
        if not self.arduino_label:
            text = "Arduino not connected"
        elif not self.shooter_checked:
            text = "Checking …"
        elif not self.shooter_ok:
            text = "Not available · upload hoops_robot"
        elif self.continuous:
            text = "Continuous shooting"
        elif busy:
            text = "Shooting …"
        elif self.armed_var.get():
            text = "Armed · ready"
        else:
            text = "Safe · tick Armed to shoot"
        if self.shooter_status.cget("text") != text:
            self.shooter_status.configure(text=text)
            self._update_shooter_buttons()

    def _update_shooter_buttons(self):
        ready = self.arduino_label is not None and self.shooter_ok
        armed = self.armed_var.get()
        busy = self._shooter_busy()
        set_enabled(self.armed_check, ready)
        set_enabled(self.shot_button, ready and armed and not busy)
        set_enabled(self.continuous_button, ready and (self.continuous or (armed and not busy)))
        self.continuous_button.configure(
            text="Stop continuous" if self.continuous else "Continuous")
        set_enabled(self.shooter_stop_button, ready)
        set_enabled(self.shooter_save, ready and not busy)
        set_enabled(self.hall_check, ready and self.hall_ok and not busy)
        set_enabled(self.angle_button, ready and armed and self.angle_ok and self.tilt_on
                    and not busy)
        set_enabled(self.angle_save, ready and self.angle_ok and not busy)

    def _update_controls(self):
        self._update_shooter_buttons()
        connected = self.arduino_label is not None
        if self.arduino_connecting:
            self.arduino_status.configure(text="Connecting …")
            self.arduino_button.configure(text="Cancel")
        elif connected:
            power = "" if self.vcc_mv is None else f" · {self.vcc_mv / 1000:.2f} V"
            self.arduino_status.configure(text=f"Connected · {self.arduino_label}{power}")
            self.arduino_button.configure(text="Disconnect")
        else:
            self.arduino_status.configure(text="Not connected")
            self.arduino_button.configure(text="Connect")
        set_enabled(self.arduino_refresh, not self.ble_scanning)
        set_enabled(self.power_button, connected)
        set_enabled(self.tilt_speed_save, connected and self.tilt_speed_ok)

        ready = connected and self.sketch_ok
        set_enabled(self.start_button, ready)
        set_enabled(self.hold_button, ready and self.tilt_on)
        set_enabled(self.scale, ready and self.tilt_on)
        for button in self.jog_buttons:
            set_enabled(button, ready and self.tilt_on)
        for angle, button in self.preset_buttons.items():
            set_enabled(button, ready and self.tilt_on and self.tilt_low <= angle <= self.tilt_high)

        status = {"off": "Not connected", "connecting": "Connecting …",
                  "on": f"Connected · {self.settings['ev3_port']}"}[self.ev3_state]
        self.ev3_status.configure(text=status)
        self.ev3_button.configure(text={"off": "Connect", "connecting": "Cancel",
                                        "on": "Disconnect"}[self.ev3_state])
        set_enabled(self.beep_button, self.ev3_state == "on")

    def _log(self, message):
        stamp = time.strftime("%H:%M:%S")
        self.log_text.configure(state="normal")
        self.log_text.insert("end", f"{stamp}  {message}\n")
        lines = int(self.log_text.index("end-1c").split(".")[0])
        if lines > MAX_LOG_LINES:
            self.log_text.delete("1.0", f"{lines - MAX_LOG_LINES}.0")
        self.log_text.configure(state="disabled")
        self.log_text.see("end")

    # ---- Lifecycle ---------------------------------------------------------------------

    def _save_settings(self):
        try:
            SETTINGS_PATH.write_text(json.dumps(self.settings, indent=2), encoding="utf-8")
        except OSError as exc:
            self._log(f"! Could not save settings: {exc}")

    def close(self):
        self._release_all()
        self._end_continuous()
        if self.arduino_label and self.shooter_ok:
            self.arduino.request("FX")
        self._save_settings()
        self.ev3.close()
        self.arduino.close()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    HoopsControl().run()
