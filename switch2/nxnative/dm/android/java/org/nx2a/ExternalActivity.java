package org.nx2a;

import android.app.NativeActivity;
import android.app.Dialog;
import android.app.AlertDialog;
import android.content.Context;
import android.os.Bundle;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Bitmap;
import android.graphics.RectF;
import android.view.MotionEvent;
import android.view.KeyEvent;
import android.view.InputDevice;
import android.view.Surface;
import android.view.View;
import android.view.ViewGroup;
import android.media.AudioDeviceInfo;
import android.media.AudioDeviceCallback;
import android.media.AudioManager;
import android.os.Handler;
import android.os.Looper;
import android.widget.ArrayAdapter;
import android.widget.ListView;
import java.util.ArrayList;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Experimental dual-screen wrapper. NativeActivity remains the phone's input owner. */
public class ExternalActivity extends NativeActivity implements ExternalDisplay.Listener {
    static { System.loadLibrary("dmhost"); }
    private static native void externalSurface(Surface surface);
    private static native void externalAudio(int deviceId);
    private static native int externalAudioSelected();
    private static native boolean externalTouch(MotionEvent event);
    private static native boolean externalControllerKey(KeyEvent event);
    private static native boolean externalControllerMotion(MotionEvent event);
    private static native float[] externalLayout(int width, int height);   // front_android.c: the menu button's box, the menu panel's
    private static native int externalMenuState();
    private static native int externalMenuScroll();
    private static native int[] externalMenuPixels(int width, int height, int state);
    private ExternalDisplay external;
    private PhoneView phoneView;
    private Dialog phoneWindow;
    private AlertDialog audioDialog;
    private AlertDialog canvasDialog;
    private final ExecutorService audioExecutor = Executors.newSingleThreadExecutor();

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        // The phone's window hands its touches and a controller's events to the host with AMotionEvent_fromJava, which Android 12 brought: before it the game stays on the
        // phone, and Android mirrors it to the external display
        if (android.os.Build.VERSION.SDK_INT < 31) { android.util.Log.i("nx2a-dual", "external display: mirrored by Android (Android 12 or later for a screen of its own)"); return; }
        phoneView = new PhoneView();
        phoneWindow = new Dialog(this, android.R.style.Theme_Material_NoActionBar_Fullscreen) {
            @Override public boolean dispatchKeyEvent(KeyEvent event) {
                int source = event.getSource();
                if (((source & InputDevice.SOURCE_GAMEPAD) == InputDevice.SOURCE_GAMEPAD || (source & InputDevice.SOURCE_DPAD) == InputDevice.SOURCE_DPAD)
                    && externalControllerKey(event)) return true;
                return super.dispatchKeyEvent(event);
            }
            @Override public boolean dispatchGenericMotionEvent(MotionEvent event) {
                int source = event.getSource();
                if (((source & InputDevice.SOURCE_JOYSTICK) == InputDevice.SOURCE_JOYSTICK || (source & InputDevice.SOURCE_GAMEPAD) == InputDevice.SOURCE_GAMEPAD)
                    && externalControllerMotion(event)) return true;
                return super.dispatchGenericMotionEvent(event);
            }
        };
        phoneWindow.setCancelable(false);
        phoneWindow.setContentView(phoneView);
        external = new ExternalDisplay(this, this);
        external.start();
    }
    @Override protected void onDestroy() {
        if (external != null) external.stop();
        if (phoneWindow != null) phoneWindow.dismiss();
        if (audioDialog != null) audioDialog.dismiss();
        if (canvasDialog != null) canvasDialog.dismiss();
        audioExecutor.shutdown();
        super.onDestroy();
    }
    @Override protected void onPause() {
        releaseTouch();
        super.onPause();
    }
    @Override public void surfaceChanged(Surface surface, int width, int height) {
        externalSurface(surface);
        if (!phoneWindow.isShowing()) phoneWindow.show();
        phoneWindow.getWindow().clearFlags(android.view.WindowManager.LayoutParams.FLAG_DIM_BEHIND);
        phoneWindow.getWindow().setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
        android.util.Log.i("nx2a-dual", "external surface " + width + "x" + height + "; phone window shown");
    }
    @Override public void surfaceLost() {
        releaseTouch();
        if (phoneWindow.isShowing()) phoneWindow.dismiss();
        externalSurface(null);
        audioExecutor.execute(() -> externalAudio(0));
    }

    private void releaseTouch() {
        if (phoneView != null) phoneView.release();
    }

    public void openAudioMenu() { runOnUiThread(this::showAudioMenu); }
    public void openExternalCanvasMenu() { runOnUiThread(this::showExternalCanvasMenu); }
    private void showExternalCanvasMenu() {
        if (canvasDialog != null && canvasDialog.isShowing()) return;
        String[] labels = {"Auto", "720p", "1080p", "1440p", "2160p"};
        String[] values = {"auto", "1280x720", "1920x1080", "2560x1440", "3840x2160"};
        String current = ExternalDisplay.readCanvas(this);
        int selected = 0;
        for (int i = 1; i < values.length; i++) if (values[i].equals(current)) selected = i;
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle("External resolution")
            .setSingleChoiceItems(labels, selected, (d, which) -> {
                if (!ExternalDisplay.writeCanvas(this, values[which])) {
                    android.widget.Toast.makeText(this, "Could not save external canvas size", android.widget.Toast.LENGTH_LONG).show();
                    return;
                }
                if (external != null) external.applyCanvas();
                d.dismiss();
            }).setNegativeButton("Cancel", null).create();
        dialog.setOnDismissListener(d -> { if (canvasDialog == dialog) canvasDialog = null; });
        canvasDialog = dialog;
        dialog.show();
    }
    private void showAudioMenu() {
        AudioManager manager = (AudioManager)getSystemService(Context.AUDIO_SERVICE);
        if (manager == null) return;
        if (audioDialog != null && audioDialog.isShowing()) return;
        ArrayList<String> names = new ArrayList<>(); ArrayList<Integer> ids = new ArrayList<>();
        ArrayAdapter<String> adapter = new ArrayAdapter<>(this, android.R.layout.simple_list_item_single_choice, names);
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle("Audio output")
            .setSingleChoiceItems(adapter, -1, (d, which) -> {
                if (which < 0 || which >= ids.size()) return;
                int id = ids.get(which); d.dismiss(); audioExecutor.execute(() -> externalAudio(id));
            })
            .setNegativeButton("Cancel", null).create();
        Runnable refresh = () -> {
            if (!dialog.isShowing()) return;
            ArrayList<String> updated = new ArrayList<>();
            ids.clear(); updated.add("System default"); ids.add(0);
            for (AudioDeviceInfo device : manager.getDevices(AudioManager.GET_DEVICES_OUTPUTS)) {
                String name = AudioChoices.name(device);
                if (name != null) { updated.add(name); ids.add(device.getId()); }
            }
            adapter.clear(); adapter.addAll(updated);
            ListView list = dialog.getListView(); list.clearChoices();
            int selected = ids.indexOf(externalAudioSelected());
            if (selected >= 0) list.setItemChecked(selected, true);
        };
        AudioDeviceCallback callback = new AudioDeviceCallback() {
            @Override public void onAudioDevicesAdded(AudioDeviceInfo[] devices) { refresh.run(); }
            @Override public void onAudioDevicesRemoved(AudioDeviceInfo[] devices) { refresh.run(); }
        };
        dialog.setOnShowListener(d -> {
            dialog.getWindow().clearFlags(android.view.WindowManager.LayoutParams.FLAG_DIM_BEHIND);
            refresh.run();
            manager.registerAudioDeviceCallback(callback, new Handler(Looper.getMainLooper()));
        });
        dialog.setOnDismissListener(d -> { manager.unregisterAudioDeviceCallback(callback); if (audioDialog == dialog) audioDialog = null; });
        audioDialog = dialog;
        dialog.show();
    }

    /** The phone's window while the game is on the external display: the menu button and the pause menu. A controller plays; every other touch is the game's touch screen. */
    private final class PhoneView extends View {
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG);
        private int drawnState = -2, rasterState = -2, rasterWidth, rasterHeight, rasterScroll;
        private Bitmap menuRaster;
        private final Runnable poll = new Runnable() {   // the closed menu's window stands still: drawn again only when the menu opens or closes
            @Override public void run() { int s = externalMenuState(); if (s >= 0 || s != drawnState) invalidate(); postDelayed(this, s >= 0 ? 33 : 100); }
        };

        PhoneView() { super(ExternalActivity.this); }
        @Override protected void onAttachedToWindow() { super.onAttachedToWindow(); removeCallbacks(poll); post(poll); }
        @Override protected void onDetachedFromWindow() { removeCallbacks(poll); super.onDetachedFromWindow(); }

        @Override protected void onDraw(Canvas canvas) {
            canvas.drawColor(Color.rgb(15,18,22)); drawnState = externalMenuState();
            float[] at = externalLayout(getWidth(), getHeight()); if (at == null || at.length != 8) return;
            if (drawnState >= 0) {
                Bitmap bitmap = menuRaster(drawnState);
                if (bitmap != null) canvas.drawBitmap(bitmap, null, new RectF(at[4], at[5], at[4] + at[6], at[5] + at[7]), paint);
            }
            menuButton(canvas, at[0], at[1], at[2], at[3]);
        }
        private void menuButton(Canvas c, float x, float y, float w, float h) {   // as gfx_vk_present.c ov_menu_icon: a pill with a ring and three bars
            float r = Math.min(w, h), t = Math.max(2, h * .07f), bar = Math.max(2, h * .11f);
            paint.setStyle(Paint.Style.STROKE); paint.setStrokeWidth(t); paint.setColor(Color.argb(150,255,255,255));
            c.drawRoundRect(new RectF(x-w+t/2, y-h+t/2, x+w-t/2, y+h-t/2), r, r, paint);
            paint.setStyle(Paint.Style.FILL); paint.setColor(Color.argb(180,255,255,255));
            for (int k = -1; k <= 1; k++) c.drawRoundRect(new RectF(x-h*.5f, y+k*h*.3f-bar/2, x+h*.5f, y+k*h*.3f+bar/2), bar/2, bar/2, paint);
            paint.setColor(Color.WHITE);
        }
        private Bitmap menuRaster(int state) {
            int W = getWidth(), H = getHeight(), scroll = externalMenuScroll();
            if (menuRaster != null && rasterState == state && rasterScroll == scroll && rasterWidth == W && rasterHeight == H) return menuRaster;
            int[] pixels = externalMenuPixels(W, H, state);
            if (pixels == null || pixels.length < 3 || pixels[0] <= 0 || pixels[1] <= 0 || pixels.length != 2 + pixels[0] * pixels[1]) return null;
            if (menuRaster == null || menuRaster.getWidth() != pixels[0] || menuRaster.getHeight() != pixels[1])
                menuRaster = Bitmap.createBitmap(pixels[0], pixels[1], Bitmap.Config.ARGB_8888);
            menuRaster.setPixels(pixels, 2, pixels[0], 0, 0, pixels[0], pixels[1]);
            rasterState = state; rasterScroll = scroll; rasterWidth = W; rasterHeight = H; return menuRaster;
        }
        @Override public boolean onTouchEvent(MotionEvent event) {
            boolean ok = externalTouch(event); invalidate(); return ok;
        }
        void release() {
            long now=android.os.SystemClock.uptimeMillis(); MotionEvent cancel=MotionEvent.obtain(now,now,MotionEvent.ACTION_CANCEL,0,0,0);
            externalTouch(cancel); cancel.recycle();
        }
    }
}
