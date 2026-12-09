package com.hoops.btcontrol;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothManager;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.text.InputType;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;
import android.widget.AdapterView;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.Toast;

import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * One phone, two Bluetooth Classic links at the same time:
 * - LEGO EV3 (stock firmware, direct commands): W/A/S/D hold buttons with a top-speed limit.
 * - Hoops Arduino through HC-05/HC-06 running hoops_bluetooth_angle.ino: tilt commands.
 *
 * 폰 하나로 일반 블루투스 연결 두 개를 동시에 씁니다.
 * - LEGO EV3(기본 펌웨어, 직접 명령): W/A/S/D 버튼, 최고 속도 제한
 * - HC-05/HC-06을 단 Hoops 아두이노(hoops_bluetooth_angle.ino): 기울기 명령
 */
public class MainActivity extends Activity {

    // ---- Hoops sketch commands (hoops_bluetooth_angle.ino)
    // Same limits and presets as hoops_bluetooth_angle_180 and hoops_robot.
    // hoops_bluetooth_angle_180, hoops_robot과 같은 범위와 프리셋.
    private static final int MIN_ANGLE = 10;
    private static final int MAX_ANGLE = 170;
    private static final int CENTER_ANGLE = 90;
    private static final String[] PRESET_KEYS = {"A", "B", "D", "E"};
    private static final int[] PRESET_ANGLES = {30, 60, 120, 150};

    // ---- Shooter (hoops_robot only). Continuous shooting stops on the Arduino 2 s
    // after the last line, so the app sends K every 0.5 s while it runs.
    // 발사(hoops_robot 전용). 아두이노는 마지막 줄 뒤 2초가 지나면 연속 발사를 멈추므로
    // 연속 발사 중에는 0.5초마다 K를 보냅니다.
    private static final long KEEPALIVE_MS = 500;
    private static final int MIN_SHOT_MS = 50;
    private static final int MAX_SHOT_MS = 5000;

    // ---- EV3 driving
    private static final String[] PORT_NAMES = {"A", "B", "C", "D"};
    private static final float TURN = 0.6f;          // inner wheel slow-down while turning / 달리면서 돌 때 안쪽 바퀴 감속
    private static final long SEND_INTERVAL_MS = 50;

    private static final int TARGET_EV3 = 1;
    private static final int TARGET_HOOPS = 2;
    private static final int REQ_CONNECT = 1;
    private static final int MAX_LOG_LINES = 80;

    private final Handler ui = new Handler(Looper.getMainLooper());
    private BluetoothAdapter adapter;
    private SharedPreferences prefs;
    private SppLink ev3;
    private SppLink hoops;
    private int pendingTarget;

    // EV3 state
    private final Set<Character> held = new HashSet<>();
    private int maxSpeed = 40;
    private int leftPort = 0;   // A
    private int rightPort = 3;  // D
    private boolean reversed = false;
    private int wantLeft, wantRight, sentLeft, sentRight;
    private int ev3Counter;
    private final Runnable sender = new Runnable() {
        @Override
        public void run() {
            pushDrive(false);
            ui.postDelayed(this, SEND_INTERVAL_MS);
        }
    };

    // Hoops state
    private boolean centered = false;
    private int targetAngle = CENTER_ANGLE;
    private final StringBuilder hoopsRx = new StringBuilder();

    // Shooter state
    private static final int SHOOTER_UNKNOWN = 0;
    private static final int SHOOTER_OK = 1;
    private static final int SHOOTER_MISSING = 2;
    private int shooterSupport = SHOOTER_UNKNOWN;
    private boolean continuous = false;
    private final Runnable keepalive = new Runnable() {
        @Override
        public void run() {
            if (!continuous || !hoops.isConnected()) return;
            hoops.write(line("K"));
            ui.postDelayed(this, KEEPALIVE_MS);
        }
    };

    // Views
    private TextView ev3Status, hoopsStatus, speedLabel, driveLabel, angleView, logView;
    private Button ev3ConnectButton, hoopsConnectButton;
    private SeekBar angleSlider;
    private ScrollView logScroll;
    private final List<View> ev3Controls = new ArrayList<>();
    private final List<View> hoopsControls = new ArrayList<>();
    private final List<View> fireControls = new ArrayList<>();
    private final List<View> shooterSettingControls = new ArrayList<>();
    private TextView shooterStatus;
    private CheckBox armedBox;
    private EditText speedInput, shotMsInput;
    private final List<String> logLines = new ArrayList<>();

    // =================================================================== lifecycle

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        setTitle("Hoops · EV3 조종");

        prefs = getSharedPreferences("settings", MODE_PRIVATE);
        maxSpeed = prefs.getInt("maxSpeed", 40);
        leftPort = prefs.getInt("leftPort", 0);
        rightPort = prefs.getInt("rightPort", 3);
        reversed = prefs.getBoolean("reversed", false);

        BluetoothManager manager = (BluetoothManager) getSystemService(Context.BLUETOOTH_SERVICE);
        adapter = manager != null ? manager.getAdapter() : null;

        ev3 = new SppLink(ui, new SppLink.Listener() {
            @Override
            public void onConnected(String name) {
                setStatus(ev3Status, "EV3: " + name + " 연결됨", true);
                ev3ConnectButton.setText("EV3 연결 끊기");
                ev3ConnectButton.setEnabled(true);
                setEnabled(ev3Controls, true);
                sentLeft = sentRight = Integer.MIN_VALUE;   // force the first send
                log("[EV3] 연결됨. '삑'으로 연결을 확인할 수 있습니다.");
            }

            @Override
            public void onFailed(String message) {
                ev3ConnectButton.setEnabled(true);
                setStatus(ev3Status, "EV3: 연결 실패", false);
                log("[EV3] 연결 실패: " + message
                        + "\n  → EV3 블루투스·Visibility 켜기, iPhone/iPad/iPod 끄기, PC 등 다른 연결 끊기");
            }

            @Override
            public void onDisconnected() {
                ev3Ui(false);
                log("[EV3] 연결이 끊겼습니다. 바퀴가 계속 돌면 EV3를 직접 멈추세요.");
            }

            @Override
            public void onData(byte[] data) {
                // Direct commands are sent without reply; nothing to read.
            }
        });

        hoops = new SppLink(ui, new SppLink.Listener() {
            @Override
            public void onConnected(String name) {
                setStatus(hoopsStatus, "Hoops: " + name + " 연결됨", true);
                hoopsConnectButton.setText("Hoops 연결 끊기");
                hoopsConnectButton.setEnabled(true);
                setEnabled(hoopsControls, true);
                // New link: the shooter must be checked and armed again.
                // 새 연결: 발사 기능을 다시 확인하고 Armed도 다시 체크해야 합니다.
                shooterSupport = SHOOTER_UNKNOWN;
                setContinuous(false);
                armedBox.setChecked(false);
                updateShooterUi();
                log("[Hoops] 연결됨. 상태 확인(?, F?)만 보냅니다. 모터는 움직이지 않습니다.");
                hoops.write(line("?"));
                hoops.write(line("F?"));
            }

            @Override
            public void onFailed(String message) {
                hoopsConnectButton.setEnabled(true);
                setStatus(hoopsStatus, "Hoops: 연결 실패", false);
                log("[Hoops] 연결 실패: " + message + "\n  → 모듈 전원, 페어링, 다른 기기 연결 여부 확인");
            }

            @Override
            public void onDisconnected() {
                hoopsUi(false);
                log("[Hoops] 연결이 끊겼습니다. 아두이노는 마지막 목표 위치를 유지합니다.");
            }

            @Override
            public void onData(byte[] data) {
                onHoopsData(new String(data, StandardCharsets.US_ASCII));
            }
        });

        setContentView(buildUi());
        ev3Ui(false);
        hoopsUi(false);
        if (adapter == null) {
            ev3ConnectButton.setEnabled(false);
            hoopsConnectButton.setEnabled(false);
            log("이 폰은 블루투스를 지원하지 않습니다.");
        } else {
            log("EV3와 HC-05/HC-06을 폰 블루투스 설정에서 먼저 페어링하세요. (EV3 1234, HC 1234 또는 0000)");
        }
        ui.post(sender);
    }

    @Override
    protected void onPause() {
        super.onPause();
        // Leaving the screen stops the robot. 화면을 벗어나면 EV3와 연속 발사를 멈춥니다.
        held.clear();
        updateDrive();
        pushDrive(true);
        if (continuous && hoops.isConnected()) hoops.write(line("FX"));
        setContinuous(false);
        if (armedBox != null) armedBox.setChecked(false);
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        ui.removeCallbacks(sender);
        ui.removeCallbacks(keepalive);
        if (ev3.isConnected()) ev3.write(ev3Packet(motorOps(0, 0)));
        ev3.shutdown();
        hoops.shutdown();
    }

    // =================================================================== UI

    private View buildUi() {
        ScrollView root = new ScrollView(this);
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        int pad = dp(12);
        col.setPadding(pad, pad, pad, pad);
        root.addView(col);

        // ---------------- EV3 card
        LinearLayout ev3Card = card();
        ev3Card.addView(text("EV3 주행", 20, true));
        ev3Status = text("EV3: 연결 안 됨", 15, true);
        ev3Card.addView(ev3Status);

        LinearLayout ev3Row = row();
        ev3ConnectButton = button("EV3 연결", "#1971C2", v -> onConnectPressed(TARGET_EV3));
        ev3Row.addView(ev3ConnectButton, weight(2));
        Button beep = button("삑", "#495057", v -> ev3.write(ev3Packet(beepOps())));
        ev3Row.addView(beep, weight(1));
        ev3Controls.add(beep);
        ev3Card.addView(ev3Row);

        driveLabel = text("정지", 16, true);
        driveLabel.setGravity(Gravity.CENTER);
        ev3Card.addView(driveLabel, fullWidth());

        // W/A/S/D pad: hold to move; press two at once to turn while driving.
        // 누르고 있는 동안만 움직임. 두 개를 같이 누르면 달리면서 회전.
        LinearLayout pad3 = new LinearLayout(this);
        pad3.setOrientation(LinearLayout.VERTICAL);
        pad3.setGravity(Gravity.CENTER_HORIZONTAL);
        LinearLayout r1 = row(), r2 = row(), r3 = row();
        r1.setGravity(Gravity.CENTER);
        r2.setGravity(Gravity.CENTER);
        r3.setGravity(Gravity.CENTER);
        r1.addView(blank(), padCell());
        r1.addView(driveKey("▲\nW", 'w'), padCell());
        r1.addView(blank(), padCell());
        r2.addView(driveKey("◀\nA", 'a'), padCell());
        r2.addView(blank(), padCell());
        r2.addView(driveKey("▶\nD", 'd'), padCell());
        r3.addView(blank(), padCell());
        r3.addView(driveKey("▼\nS", 's'), padCell());
        r3.addView(blank(), padCell());
        pad3.addView(r1);
        pad3.addView(r2);
        pad3.addView(r3);
        ev3Card.addView(pad3, fullWidth());

        speedLabel = text("", 16, true);
        ev3Card.addView(speedLabel);
        SeekBar speed = new SeekBar(this);
        speed.setMax(90);                              // 10..100 %
        speed.setProgress(maxSpeed - 10);
        speed.setPadding(dp(16), dp(12), dp(16), dp(12));
        speed.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override
            public void onProgressChanged(SeekBar s, int p, boolean fromUser) {
                maxSpeed = p + 10;
                showSpeed();
                updateDrive();
            }

            @Override
            public void onStartTrackingTouch(SeekBar s) {
            }

            @Override
            public void onStopTrackingTouch(SeekBar s) {
                prefs.edit().putInt("maxSpeed", maxSpeed).apply();
            }
        });
        ev3Card.addView(speed, fullWidth());
        showSpeed();

        LinearLayout portRow = row();
        portRow.setGravity(Gravity.CENTER_VERTICAL);
        portRow.addView(text("왼쪽 모터", 14, false));
        Spinner left = portSpinner(leftPort, p -> {
            leftPort = p;
            prefs.edit().putInt("leftPort", p).apply();
            onPortsChanged();
        });
        portRow.addView(left);
        portRow.addView(text("  오른쪽 모터", 14, false));
        Spinner right = portSpinner(rightPort, p -> {
            rightPort = p;
            prefs.edit().putInt("rightPort", p).apply();
            onPortsChanged();
        });
        portRow.addView(right);
        ev3Card.addView(portRow);

        CheckBox rev = new CheckBox(this);
        rev.setText("앞뒤 반대 (W를 눌렀는데 뒤로 가면 체크)");
        rev.setChecked(reversed);
        rev.setOnCheckedChangeListener((b, checked) -> {
            reversed = checked;
            prefs.edit().putBoolean("reversed", checked).apply();
            updateDrive();
        });
        ev3Card.addView(rev);
        col.addView(ev3Card, fullWidth());

        // ---------------- Hoops card
        LinearLayout hoopsCard = card();
        hoopsCard.addView(text("Hoops 기울기·발사", 20, true));
        hoopsStatus = text("Hoops: 연결 안 됨", 15, true);
        hoopsCard.addView(hoopsStatus);
        hoopsConnectButton = button("Hoops (HC-05/06) 연결", "#1971C2", v -> onConnectPressed(TARGET_HOOPS));
        hoopsCard.addView(hoopsConnectButton, fullWidth());
        hoopsCard.addView(text("HC-05/HC-06 모듈만 연결됩니다. CC2541(BLE) 모듈은 이 앱으로 연결할 수 없습니다.", 13, false));

        hoopsCard.addView(text("처음엔 반드시 가운데(C)부터 누르세요.", 14, false));
        Button center = button("C  가운데 (90°)", "#2F9E44", v -> sendAngle("C", CENTER_ANGLE));
        center.setTextSize(18);
        hoopsCard.addView(center, fullWidth());
        hoopsControls.add(center);

        LinearLayout presets = row();
        for (int i = 0; i < PRESET_KEYS.length; i++) {
            final String key = PRESET_KEYS[i];
            final int angle = PRESET_ANGLES[i];
            Button b = button(key + "\n" + angle + "°", "#5F3DC4", v -> sendAngle(key, angle));
            presets.addView(b, weight(1));
            hoopsControls.add(b);
        }
        hoopsCard.addView(presets);

        angleView = text("목표 각도: " + CENTER_ANGLE + "°", 18, true);
        angleView.setGravity(Gravity.CENTER);
        hoopsCard.addView(angleView, fullWidth());
        angleSlider = new SeekBar(this);
        angleSlider.setMax(MAX_ANGLE - MIN_ANGLE);
        angleSlider.setProgress(CENTER_ANGLE - MIN_ANGLE);
        angleSlider.setPadding(dp(16), dp(12), dp(16), dp(12));
        angleSlider.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override
            public void onProgressChanged(SeekBar s, int p, boolean fromUser) {
                if (fromUser) angleView.setText("목표 각도: " + (MIN_ANGLE + p) + "° (손 떼면 전송)");
            }

            @Override
            public void onStartTrackingTouch(SeekBar s) {
            }

            @Override
            public void onStopTrackingTouch(SeekBar s) {
                int a = MIN_ANGLE + s.getProgress();
                sendAngle("A" + a, a);
            }
        });
        hoopsCard.addView(angleSlider, fullWidth());
        hoopsControls.add(angleSlider);

        LinearLayout steps = row();
        for (final int step : new int[]{-5, -1, 1, 5}) {
            Button b = button((step > 0 ? "+" : "") + step + "°", "#1864AB", v -> {
                int a = Math.max(MIN_ANGLE, Math.min(MAX_ANGLE, targetAngle + step));
                sendAngle("A" + a, a);
            });
            steps.addView(b, weight(1));
            hoopsControls.add(b);
        }
        hoopsCard.addView(steps);

        LinearLayout stopRow = row();
        Button stop = button("S  모두 정지\n(기울기 유지, 발사 멈춤)", "#E03131", v -> {
            setContinuous(false);
            sendHoops("S");
        });
        stopRow.addView(stop, weight(2));
        Button status = button("?  상태", "#495057", v -> {
            sendHoops("?");
            if (shooterSupport == SHOOTER_OK) sendHoops("F?");
        });
        stopRow.addView(status, weight(1));
        hoopsCard.addView(stopRow);
        hoopsControls.add(stop);
        hoopsControls.add(status);

        // ---------------- shooter (hoops_robot)
        hoopsCard.addView(text("발사 (Uno에 hoops_robot 필요)", 17, true));
        shooterStatus = text("", 14, false);
        hoopsCard.addView(shooterStatus);
        armedBox = new CheckBox(this);
        armedBox.setText("Armed (체크해야 발사됨, 연결할 때마다 해제)");
        armedBox.setOnCheckedChangeListener((b, checked) -> {
            if (!checked && continuous) {
                setContinuous(false);
                sendHoops("FX");
            }
            updateShooterUi();
        });
        hoopsCard.addView(armedBox);

        LinearLayout fireRow = row();
        Button shot = button("F\n한 발", "#C2255C", v -> {
            if (armedBox.isChecked()) sendHoops("F");
        });
        Button contStart = button("FC\n연속 시작", "#E8590C", v -> {
            if (!armedBox.isChecked()) return;
            sendHoops("FC");
            setContinuous(true);
        });
        Button contStop = button("FX\n연속 정지", "#495057", v -> {
            setContinuous(false);
            sendHoops("FX");
        });
        fireRow.addView(shot, weight(1));
        fireRow.addView(contStart, weight(1));
        fireRow.addView(contStop, weight(1));
        hoopsCard.addView(fireRow);
        fireControls.add(shot);
        fireControls.add(contStart);
        shooterSettingControls.add(armedBox);
        shooterSettingControls.add(contStop);

        LinearLayout setRow = row();
        setRow.setGravity(Gravity.CENTER_VERTICAL);
        setRow.addView(text("속도", 14, false));
        speedInput = numberInput("100", true);
        setRow.addView(speedInput, weight(1));
        setRow.addView(text("%  시간", 14, false));
        shotMsInput = numberInput("600", false);
        setRow.addView(shotMsInput, weight(1));
        setRow.addView(text("ms", 14, false));
        Button save = button("저장", "#1864AB", v -> saveShooterSettings());
        setRow.addView(save, weight(1));
        hoopsCard.addView(setRow);
        hoopsCard.addView(text("속도 -100~100%(음수는 반대 방향), 한 발 시간 50~5000ms. 아두이노에 저장됩니다. "
                + "연속 발사는 연결이 끊기면 2초 안에 아두이노가 스스로 멈춥니다.", 12, false));
        shooterSettingControls.add(speedInput);
        shooterSettingControls.add(shotMsInput);
        shooterSettingControls.add(save);
        col.addView(hoopsCard, fullWidth());

        // ---------------- log
        col.addView(text("기록", 15, true));
        logView = new TextView(this);
        logView.setTypeface(Typeface.MONOSPACE);
        logView.setTextSize(12);
        logView.setTextColor(Color.parseColor("#212529"));
        logView.setPadding(dp(8), dp(8), dp(8), dp(8));
        logView.setBackground(rounded("#F1F3F5"));
        logScroll = new ScrollView(this);
        logScroll.addView(logView);
        col.addView(logScroll, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(200)));

        Button btSettings = button("폰 블루투스 설정 열기", "#868E96",
                v -> startActivity(new Intent(Settings.ACTION_BLUETOOTH_SETTINGS)));
        col.addView(btSettings, fullWidth());
        return root;
    }

    private void ev3Ui(boolean connected) {
        if (!connected) {
            setStatus(ev3Status, "EV3: 연결 안 됨", false);
            ev3ConnectButton.setText("EV3 연결");
            ev3ConnectButton.setEnabled(adapter != null);
            held.clear();
            updateDrive();
        }
        setEnabled(ev3Controls, connected);
    }

    private void hoopsUi(boolean connected) {
        if (!connected) {
            setStatus(hoopsStatus, "Hoops: 연결 안 됨", false);
            hoopsConnectButton.setText("Hoops (HC-05/06) 연결");
            hoopsConnectButton.setEnabled(adapter != null);
            shooterSupport = SHOOTER_UNKNOWN;
            setContinuous(false);
        }
        setEnabled(hoopsControls, connected);
        updateShooterUi();
    }

    // =================================================================== connecting

    private void onConnectPressed(int target) {
        SppLink link = target == TARGET_EV3 ? ev3 : hoops;
        if (link.isConnected()) {
            if (target == TARGET_EV3) {
                held.clear();
                updateDrive();
                pushDrive(true);
                ev3.close();
                ev3Ui(false);
            } else {
                if (continuous) hoops.write(line("FX"));
                setContinuous(false);
                hoops.close();
                hoopsUi(false);
            }
            log(target == TARGET_EV3 ? "[EV3] 연결 끊음" : "[Hoops] 연결 끊음");
            return;
        }
        if (link.isBusy()) return;
        if (Build.VERSION.SDK_INT >= 31
                && checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) != PackageManager.PERMISSION_GRANTED) {
            pendingTarget = target;
            requestPermissions(new String[]{Manifest.permission.BLUETOOTH_CONNECT}, REQ_CONNECT);
            return;
        }
        if (!adapter.isEnabled()) {
            Toast.makeText(this, "블루투스를 먼저 켜 주세요", Toast.LENGTH_LONG).show();
            startActivity(new Intent(Settings.ACTION_BLUETOOTH_SETTINGS));
            return;
        }
        showDevicePicker(target);
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] results) {
        if (requestCode != REQ_CONNECT) return;
        if (results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED) {
            onConnectPressed(pendingTarget);
        } else {
            Toast.makeText(this, "근처 기기 권한이 있어야 연결할 수 있습니다", Toast.LENGTH_LONG).show();
        }
    }

    @SuppressWarnings("MissingPermission")
    private void showDevicePicker(final int target) {
        Set<BluetoothDevice> bonded;
        try {
            bonded = adapter.getBondedDevices();
        } catch (SecurityException e) {
            log("권한 오류: " + e.getMessage());
            return;
        }
        final String otherAddress = (target == TARGET_EV3 ? hoops : ev3).address();
        final List<BluetoothDevice> devices = new ArrayList<>();
        List<String> labels = new ArrayList<>();
        // Likely matches first: EV3 bricks for EV3, HC-0x modules for Hoops.
        for (int pass = 0; pass < 2; pass++) {
            for (BluetoothDevice d : bonded) {
                if (d.getAddress().equals(otherAddress)) continue;
                String name = d.getName() == null ? "(이름 없음)" : d.getName();
                String upper = name.toUpperCase();
                boolean likely = target == TARGET_EV3
                        ? upper.contains("EV3")
                        : upper.contains("HC-0") || upper.contains("HC0");
                if ((pass == 0) == likely) {
                    devices.add(d);
                    labels.add(name + "\n" + d.getAddress());
                }
            }
        }
        String what = target == TARGET_EV3 ? "EV3" : "HC-05/HC-06";
        if (devices.isEmpty()) {
            new AlertDialog.Builder(this)
                    .setTitle("페어링된 기기가 없습니다")
                    .setMessage("폰 블루투스 설정에서 " + what + "를 먼저 페어링하세요.")
                    .setPositiveButton("블루투스 설정 열기", (d, w) ->
                            startActivity(new Intent(Settings.ACTION_BLUETOOTH_SETTINGS)))
                    .setNegativeButton("닫기", null)
                    .show();
            return;
        }
        new AlertDialog.Builder(this)
                .setTitle(what + " 선택")
                .setItems(labels.toArray(new String[0]), (d, which) -> {
                    if (target == TARGET_EV3) {
                        ev3ConnectButton.setEnabled(false);
                        setStatus(ev3Status, "EV3: 연결 중...", false);
                        ev3.connect(devices.get(which));
                    } else {
                        hoopsConnectButton.setEnabled(false);
                        setStatus(hoopsStatus, "Hoops: 연결 중...", false);
                        hoops.connect(devices.get(which));
                    }
                })
                .setNegativeButton("취소", null)
                .show();
    }

    // =================================================================== EV3 driving

    private View driveKey(String label, final char key) {
        final TextView t = new TextView(this);
        t.setText(label);
        t.setGravity(Gravity.CENTER);
        t.setTextSize(22);
        t.setTypeface(Typeface.DEFAULT_BOLD);
        t.setTextColor(Color.WHITE);
        t.setBackground(rounded("#343A40"));
        t.setOnTouchListener((v, e) -> {
            if (!v.isEnabled()) return false;
            switch (e.getActionMasked()) {
                case MotionEvent.ACTION_DOWN:
                    // Keep the page from scrolling away while a key is held.
                    // 버튼을 누르는 동안 화면이 스크롤되지 않게 합니다.
                    v.getParent().requestDisallowInterceptTouchEvent(true);
                    held.add(key);
                    v.setBackground(rounded("#1971C2"));
                    updateDrive();
                    pushDrive(false);
                    return true;
                case MotionEvent.ACTION_UP:
                case MotionEvent.ACTION_CANCEL:
                    held.remove(key);
                    v.setBackground(rounded("#343A40"));
                    updateDrive();
                    pushDrive(false);
                    return true;
                default:
                    return true;
            }
        });
        ev3Controls.add(t);
        return t;
    }

    /** Same mixing as the PC remote. PC 조종기와 같은 방식으로 좌우 바퀴 속도를 정합니다. */
    private void updateDrive() {
        int t = (held.contains('w') ? 1 : 0) - (held.contains('s') ? 1 : 0);
        int s = (held.contains('d') ? 1 : 0) - (held.contains('a') ? 1 : 0);
        float l, r;
        if (t == 0) {            // spin in place / 제자리 회전
            l = s;
            r = -s;
        } else if (s > 0) {      // driving, turn right / 달리면서 오른쪽
            l = t;
            r = t * (1 - TURN);
        } else if (s < 0) {      // driving, turn left / 달리면서 왼쪽
            l = t * (1 - TURN);
            r = t;
        } else {
            l = t;
            r = t;
        }
        if (reversed) {
            l = -l;
            r = -r;
        }
        wantLeft = Math.round(l * maxSpeed);
        wantRight = Math.round(r * maxSpeed);
        if (driveLabel != null) {
            driveLabel.setText(wantLeft == 0 && wantRight == 0 ? "정지"
                    : "왼쪽 " + wantLeft + "%   오른쪽 " + wantRight + "%");
        }
    }

    /** Sends the wanted wheel speeds if they changed (or always when force is set). */
    private void pushDrive(boolean force) {
        if (ev3 == null || !ev3.isConnected()) return;
        if (!force && wantLeft == sentLeft && wantRight == sentRight) return;
        sentLeft = wantLeft;
        sentRight = wantRight;
        ev3.write(ev3Packet(motorOps(wantLeft, wantRight)));
    }

    private void onPortsChanged() {
        if (leftPort == rightPort) {
            Toast.makeText(this, "왼쪽과 오른쪽 포트가 같습니다", Toast.LENGTH_SHORT).show();
        }
        // Stop every motor port so a previously used port does not keep running.
        // 이전에 쓰던 포트가 계속 돌지 않도록 모든 포트를 멈춥니다.
        if (ev3.isConnected()) ev3.write(ev3Packet(stopAllOps()));
        held.clear();
        updateDrive();
        sentLeft = sentRight = Integer.MIN_VALUE;
    }

    private void showSpeed() {
        speedLabel.setText("최고 속도 " + maxSpeed + "%  (덜 빠르게: 왼쪽으로)");
    }

    // ---- EV3 direct-command bytes (same format as ev3_pc_remote.py)

    private static void lc(ByteArrayOutputStream b, int v) {
        if (v > -32 && v < 32) {
            b.write(v & 0x3F);                 // LC0
        } else {
            b.write(0x81);                     // LC1
            b.write(v & 0xFF);
        }
    }

    private static void lc2(ByteArrayOutputStream b, int v) {
        b.write(0x82);
        b.write(v & 0xFF);
        b.write((v >> 8) & 0xFF);
    }

    private byte[] motorOps(int left, int right) {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        motor(b, 1 << leftPort, left);
        motor(b, 1 << rightPort, right);
        return b.toByteArray();
    }

    private static void motor(ByteArrayOutputStream b, int portBit, int speed) {
        if (speed == 0) {
            b.write(0xA3);                     // OUTPUT_STOP
            lc(b, 0);
            lc(b, portBit);
            lc(b, 1);                          // brake
        } else {
            b.write(0xA5);                     // OUTPUT_SPEED (speed control)
            lc(b, 0);
            lc(b, portBit);
            lc(b, speed);
            b.write(0xA6);                     // OUTPUT_START
            lc(b, 0);
            lc(b, portBit);
        }
    }

    private static byte[] stopAllOps() {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        b.write(0xA3);
        lc(b, 0);
        lc(b, 0x0F);                           // A+B+C+D
        lc(b, 1);
        return b.toByteArray();
    }

    private static byte[] beepOps() {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        b.write(0x94);                         // SOUND
        lc(b, 1);                              // TONE
        lc(b, 50);                             // volume
        lc2(b, 1000);                          // Hz
        lc2(b, 300);                           // ms
        return b.toByteArray();
    }

    /** [length 2][counter 2][0x80 no reply][memory 2][ops] */
    private byte[] ev3Packet(byte[] ops) {
        ev3Counter = (ev3Counter + 1) & 0xFFFF;
        int bodyLen = 5 + ops.length;
        byte[] p = new byte[2 + bodyLen];
        p[0] = (byte) bodyLen;
        p[1] = (byte) (bodyLen >> 8);
        p[2] = (byte) ev3Counter;
        p[3] = (byte) (ev3Counter >> 8);
        p[4] = (byte) 0x80;
        p[5] = 0;
        p[6] = 0;
        System.arraycopy(ops, 0, p, 7, ops.length);
        return p;
    }

    // =================================================================== Hoops

    private void sendAngle(String command, int angle) {
        if (!centered && angle != CENTER_ANGLE) {
            Toast.makeText(this, "먼저 C(가운데)를 누르세요", Toast.LENGTH_SHORT).show();
            angleSlider.setProgress(targetAngle - MIN_ANGLE);
            return;
        }
        showTarget(angle);
        sendHoops(command);
    }

    private void sendHoops(String command) {
        if (!hoops.isConnected()) {
            Toast.makeText(this, "먼저 Hoops에 연결하세요", Toast.LENGTH_SHORT).show();
            return;
        }
        log("[Hoops] → " + command);
        hoops.write(line(command));
    }

    private static byte[] line(String command) {
        return (command + "\n").getBytes(StandardCharsets.US_ASCII);
    }

    private void onHoopsData(String chunk) {
        hoopsRx.append(chunk);
        int nl;
        while ((nl = indexOfNewline(hoopsRx)) >= 0) {
            String l = hoopsRx.substring(0, nl).trim();
            hoopsRx.delete(0, nl + 1);
            if (l.isEmpty()) continue;
            log("[Hoops] ← " + l);
            if (l.startsWith("Ready")) {
                // Also the reply after a Uno restart: the shooter is off then too.
                // Uno가 재시작한 뒤의 응답이기도 합니다. 이때 발사 서보도 꺼져 있습니다.
                centered = false;
                setContinuous(false);
            } else if (l.startsWith("Target A") || l.startsWith("OK: target A")) {
                centered = true;
                int a = parseAngle(l);
                if (a > 0) showTarget(a);
            } else if (l.startsWith("ERR: center")) {
                centered = false;
                Toast.makeText(this, "먼저 C(가운데)를 누르세요", Toast.LENGTH_SHORT).show();
            } else if (l.startsWith("SHOOTER state=")) {
                shooterSupport = SHOOTER_OK;
                int spd = parseField(l, " spd=");
                int ms = parseField(l, " ms=");
                if (spd != Integer.MIN_VALUE) speedInput.setText(String.valueOf(spd));
                if (ms != Integer.MIN_VALUE) shotMsInput.setText(String.valueOf(ms));
                updateShooterUi();
            } else if (l.startsWith("ERR: send A-E") && shooterSupport == SHOOTER_UNKNOWN) {
                // The tilt-only test sketch does not know F?. 기울기 전용 시험 스케치는 F?를 모릅니다.
                shooterSupport = SHOOTER_MISSING;
                setContinuous(false);
                updateShooterUi();
                log("[Hoops] 발사 기능 없음: Uno에 기울기 전용 스케치가 올라가 있습니다. 발사하려면 hoops_robot을 올리세요.");
            } else if (l.startsWith("OK: shooter off") || l.startsWith("INFO: shooter off")
                    || l.startsWith("STOP")) {
                setContinuous(false);
            } else if (l.startsWith("ERR: shooter busy")) {
                Toast.makeText(this, "발사 중입니다. 끝난 뒤 다시 누르세요", Toast.LENGTH_SHORT).show();
            }
        }
        if (hoopsRx.length() > 512) hoopsRx.setLength(0);
    }

    // ---- shooter

    private void setContinuous(boolean on) {
        continuous = on;
        ui.removeCallbacks(keepalive);
        if (on) ui.postDelayed(keepalive, KEEPALIVE_MS);
        updateShooterUi();
    }

    private void updateShooterUi() {
        if (shooterStatus == null) return;
        boolean linked = hoops != null && hoops.isConnected();
        boolean ok = linked && shooterSupport == SHOOTER_OK;
        String text;
        if (!linked) {
            text = "발사: 연결 안 됨";
        } else if (shooterSupport == SHOOTER_UNKNOWN) {
            text = "발사: 확인 중...";
        } else if (shooterSupport == SHOOTER_MISSING) {
            text = "발사: 사용할 수 없음 (Uno에 hoops_robot을 올리세요)";
        } else if (continuous) {
            text = "발사: 연속 발사 중";
        } else {
            text = armedBox.isChecked() ? "발사: Armed, 발사 가능" : "발사: 준비됨 (Armed를 체크하세요)";
        }
        shooterStatus.setText(text);
        shooterStatus.setTextColor(Color.parseColor(continuous ? "#E8590C" : ok ? "#2F9E44" : "#868E96"));
        setEnabled(shooterSettingControls, ok);
        setEnabled(fireControls, ok && armedBox.isChecked());
    }

    private void saveShooterSettings() {
        int speed, ms;
        try {
            speed = Integer.parseInt(speedInput.getText().toString().trim());
            ms = Integer.parseInt(shotMsInput.getText().toString().trim());
        } catch (NumberFormatException e) {
            Toast.makeText(this, "속도와 시간을 숫자로 넣으세요", Toast.LENGTH_SHORT).show();
            return;
        }
        if (speed < -100 || speed > 100 || ms < MIN_SHOT_MS || ms > MAX_SHOT_MS) {
            Toast.makeText(this, "속도는 -100~100, 시간은 50~5000ms", Toast.LENGTH_SHORT).show();
            return;
        }
        sendHoops("FV" + speed);
        sendHoops("FT" + ms);
    }

    /** Integer after key, as in "SHOOTER state=off spd=100 ms=600"; MIN_VALUE if absent. */
    private static int parseField(String l, String key) {
        int i = l.indexOf(key);
        if (i < 0) return Integer.MIN_VALUE;
        i += key.length();
        int j = i;
        if (j < l.length() && l.charAt(j) == '-') j++;
        while (j < l.length() && Character.isDigit(l.charAt(j))) j++;
        try {
            return Integer.parseInt(l.substring(i, j));
        } catch (NumberFormatException e) {
            return Integer.MIN_VALUE;
        }
    }

    private void showTarget(int angle) {
        targetAngle = angle;
        angleView.setText("목표 각도: " + angle + "°");
        angleSlider.setProgress(angle - MIN_ANGLE);
    }

    private static int indexOfNewline(StringBuilder sb) {
        for (int i = 0; i < sb.length(); i++) {
            char c = sb.charAt(i);
            if (c == '\n' || c == '\r') return i;
        }
        return -1;
    }

    private static int parseAngle(String l) {
        int i = l.indexOf('A', l.indexOf("arget") + 1);
        if (i < 0) return -1;
        int v = 0;
        boolean any = false;
        for (int j = i + 1; j < l.length() && Character.isDigit(l.charAt(j)); j++) {
            v = v * 10 + (l.charAt(j) - '0');
            any = true;
        }
        return any ? v : -1;
    }

    // =================================================================== helpers

    private interface IntSink {
        void accept(int value);
    }

    private Spinner portSpinner(int selected, final IntSink onPick) {
        Spinner sp = new Spinner(this);
        ArrayAdapter<String> a = new ArrayAdapter<>(this, android.R.layout.simple_spinner_item, PORT_NAMES);
        a.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        sp.setAdapter(a);
        sp.setSelection(selected, false);
        sp.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            private boolean first = true;

            @Override
            public void onItemSelected(AdapterView<?> parent, View view, int position, long id) {
                if (first) {               // ignore the initial callback
                    first = false;
                    if (position == selected) return;
                }
                onPick.accept(position);
            }

            @Override
            public void onNothingSelected(AdapterView<?> parent) {
            }
        });
        return sp;
    }

    private void setStatus(TextView v, String s, boolean ok) {
        v.setText(s);
        v.setTextColor(Color.parseColor(ok ? "#2F9E44" : "#C92A2A"));
    }

    private static void setEnabled(List<View> views, boolean enabled) {
        for (View v : views) {
            v.setEnabled(enabled);
            v.setAlpha(enabled ? 1f : 0.4f);
        }
    }

    private void log(String s) {
        for (String l : s.split("\n")) logLines.add(l);
        while (logLines.size() > MAX_LOG_LINES) logLines.remove(0);
        StringBuilder sb = new StringBuilder();
        for (String l : logLines) sb.append(l).append('\n');
        logView.setText(sb);
        logScroll.post(() -> logScroll.fullScroll(View.FOCUS_DOWN));
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    private GradientDrawable rounded(String color) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(Color.parseColor(color));
        g.setCornerRadius(dp(8));
        return g;
    }

    private LinearLayout card() {
        LinearLayout c = new LinearLayout(this);
        c.setOrientation(LinearLayout.VERTICAL);
        c.setPadding(dp(12), dp(8), dp(12), dp(12));
        GradientDrawable g = new GradientDrawable();
        g.setColor(Color.WHITE);
        g.setStroke(dp(1), Color.parseColor("#DEE2E6"));
        g.setCornerRadius(dp(10));
        c.setBackground(g);
        return c;
    }

    private EditText numberInput(String value, boolean signed) {
        EditText e = new EditText(this);
        e.setText(value);
        e.setSingleLine(true);
        e.setGravity(Gravity.CENTER);
        e.setInputType(InputType.TYPE_CLASS_NUMBER | (signed ? InputType.TYPE_NUMBER_FLAG_SIGNED : 0));
        return e;
    }

    private TextView text(String s, int sp, boolean bold) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(sp);
        t.setTextColor(Color.parseColor("#212529"));
        if (bold) t.setTypeface(Typeface.DEFAULT_BOLD);
        t.setPadding(dp(2), dp(4), dp(2), dp(4));
        return t;
    }

    private Button button(String label, String color, View.OnClickListener onClick) {
        Button b = new Button(this);
        b.setText(label);
        b.setAllCaps(false);
        b.setTextColor(Color.WHITE);
        b.setTextSize(15);
        b.setBackground(rounded(color));
        b.setMinHeight(dp(48));
        b.setOnClickListener(onClick);
        return b;
    }

    private View blank() {
        return new View(this);
    }

    private LinearLayout.LayoutParams padCell() {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(dp(88), dp(80));
        lp.setMargins(dp(4), dp(4), dp(4), dp(4));
        return lp;
    }

    private LinearLayout row() {
        LinearLayout r = new LinearLayout(this);
        r.setOrientation(LinearLayout.HORIZONTAL);
        return r;
    }

    private LinearLayout.LayoutParams weight(float w) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, w);
        lp.setMargins(dp(4), dp(4), dp(4), dp(4));
        return lp;
    }

    private LinearLayout.LayoutParams fullWidth() {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.setMargins(dp(2), dp(6), dp(2), dp(6));
        return lp;
    }
}
