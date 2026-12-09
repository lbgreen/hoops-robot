package com.hoops.btcontrol;

import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothSocket;
import android.os.Handler;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.lang.reflect.Method;
import java.util.Arrays;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * One Bluetooth Classic serial (SPP/RFCOMM) connection. Each link has its own I/O thread,
 * so a slow connect or write on one device never blocks the other.
 * 일반 블루투스 시리얼(SPP) 연결 하나. 연결마다 입출력 스레드가 따로 있어 한쪽이 느려도 다른 쪽은 막히지 않습니다.
 *
 * All Listener callbacks run on the UI thread.
 */
final class SppLink {

    interface Listener {
        void onConnected(String name);

        void onFailed(String message);

        void onDisconnected();

        void onData(byte[] data);
    }

    private static final UUID SPP_UUID = UUID.fromString("00001101-0000-1000-8000-00805F9B34FB");

    private final Handler ui;
    private final Listener listener;
    private final ExecutorService io = Executors.newSingleThreadExecutor();

    private volatile BluetoothSocket socket;
    private volatile OutputStream out;
    private volatile String address;
    private boolean connecting;

    SppLink(Handler ui, Listener listener) {
        this.ui = ui;
        this.listener = listener;
    }

    boolean isConnected() {
        return socket != null;
    }

    boolean isBusy() {
        return connecting || socket != null;
    }

    /** Address of the connected device, or null. */
    String address() {
        return socket != null ? address : null;
    }

    @SuppressWarnings("MissingPermission")
    void connect(final BluetoothDevice device) {
        if (isBusy()) return;
        connecting = true;
        final String name = device.getName() == null ? device.getAddress() : device.getName();
        io.execute(() -> {
            BluetoothSocket s = null;
            String error = null;
            try {
                s = device.createRfcommSocketToServiceRecord(SPP_UUID);
                s.connect();
            } catch (Exception first) {
                closeQuietly(s);
                s = null;
                error = String.valueOf(first.getMessage());
                try {
                    // Some HC modules and bricks only answer on RFCOMM channel 1.
                    // 일부 모듈은 RFCOMM 채널 1로만 연결됩니다.
                    Method m = device.getClass().getMethod("createRfcommSocket", int.class);
                    s = (BluetoothSocket) m.invoke(device, 1);
                    s.connect();
                    error = null;
                } catch (Exception second) {
                    closeQuietly(s);
                    s = null;
                }
            }
            if (s == null) {
                final String msg = error;
                ui.post(() -> {
                    connecting = false;
                    listener.onFailed(msg);
                });
                return;
            }
            final BluetoothSocket sock = s;
            final InputStream in;
            final OutputStream o;
            try {
                in = sock.getInputStream();
                o = sock.getOutputStream();
            } catch (IOException e) {
                closeQuietly(sock);
                ui.post(() -> {
                    connecting = false;
                    listener.onFailed(String.valueOf(e.getMessage()));
                });
                return;
            }
            ui.post(() -> {
                connecting = false;
                socket = sock;
                out = o;
                address = device.getAddress();
                startReader(sock, in);
                listener.onConnected(name);
            });
        });
    }

    /** Queues bytes to send. Writes queued before close() are still sent. */
    void write(final byte[] data) {
        final OutputStream o = out;
        if (o == null) return;
        io.execute(() -> {
            try {
                o.write(data);
                o.flush();
            } catch (IOException e) {
                ui.post(this::dropIfCurrent);
            }
        });
    }

    /** Closes after everything already queued has been written. No onDisconnected callback. */
    void close() {
        final BluetoothSocket s = socket;
        socket = null;
        out = null;
        address = null;
        if (s != null) io.execute(() -> closeQuietly(s));
    }

    /** Closes, lets queued writes finish, then stops the I/O thread. */
    void shutdown() {
        close();
        io.shutdown();
    }

    private void startReader(final BluetoothSocket s, final InputStream in) {
        Thread t = new Thread(() -> {
            byte[] buf = new byte[256];
            try {
                int n;
                while ((n = in.read(buf)) >= 0) {
                    final byte[] chunk = Arrays.copyOf(buf, n);
                    ui.post(() -> {
                        if (socket == s) listener.onData(chunk);
                    });
                }
            } catch (IOException ignored) {
                // Socket closed or link lost.
            }
            ui.post(() -> {
                if (socket == s) dropIfCurrent();
            });
        }, "spp-reader");
        t.setDaemon(true);
        t.start();
    }

    private void dropIfCurrent() {
        if (socket == null) return;
        close();
        listener.onDisconnected();
    }

    private static void closeQuietly(BluetoothSocket s) {
        if (s == null) return;
        try {
            s.close();
        } catch (IOException ignored) {
        }
    }
}
