package com.port.refreshrate;

import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.PorterDuff;
import android.os.Handler;
import android.os.Looper;
import android.view.Surface;
import android.view.SurfaceControl;
import java.io.FileInputStream;
import java.lang.reflect.Field;
import java.lang.reflect.Method;

/**
 * OnePlus 13 port: developer options "Show refresh rate" with the REAL panel refresh rate.
 *
 * SurfaceFlinger's own overlay shows the display mode (120/90/60) and never the LTPO idle rate;
 * the OnePlus composer can't report the real rate to it. ColorOS's indicator reads the panel TE
 * counter (/sys/kernel/oplus_display/test_te), and so does this.
 *
 * Runs as root from port_ltpo.sh:  CLASSPATH=/system/framework/port_refreshrate.jar
 *     app_process /system/bin com.port.refreshrate.Main
 * It draws into its own top-most SurfaceFlinger layer (like the stock overlay), so it shows over
 * everything (Settings hides app overlays) and needs no app, window or permission.
 *
 * Looks like the stock overlay (AOSP RefreshRateOverlay::SevenSegmentDrawer): 3 right-aligned
 * seven-segment digits, red (60 Hz and below) -> green (120 Hz), 80% alpha, same place and size
 * (measured from the stock overlay at 1080 px width, scaled with the screen).
 */
public final class Main implements Runnable {
    static final String TE = "/sys/kernel/oplus_display/test_te";
    static final int POLL_MS = 200;
    static final float BASE_W = 1080f, LEFT = 31.1f, TOP = 125f, DIGIT_W = 36.62f, DIGIT_H = 62f,
            STRIDE = 45.95f, THICK_V = 9.31f, THICK_H = 10f;
    static final float MIN_FPS = 60f, MAX_FPS = 120f;
    // bit: 0 top, 1 upper-left, 2 upper-right, 3 middle, 4 lower-left, 5 lower-right, 6 bottom
    static final int[] SEG = {0x77, 0x24, 0x5d, 0x6d, 0x2e, 0x6b, 0x7b, 0x25, 0x7f, 0x6f};

    private final Handler mH = new Handler(Looper.getMainLooper());
    private final Paint mPaint = new Paint();
    private SurfaceControl mSc;
    private Surface mSurface;
    private int mShown = -2, mPending = -2, mCount, mShort, mTick;
    private float mScale, mOx, mOy;

    public static void main(String[] args) {
        Looper.prepareMainLooper();
        Main m = new Main();
        m.mH.post(m);
        Looper.loop();
    }

    /** Short side of the logical display (changes with the resolution setting). */
    private static int shortSide() {
        try {
            Class<?> g = Class.forName("android.hardware.display.DisplayManagerGlobal");
            Object inst = g.getMethod("getInstance").invoke(null);
            Object info = g.getMethod("getDisplayInfo", int.class).invoke(inst, 0);
            Class<?> ic = info.getClass();
            int w = ic.getField("logicalWidth").getInt(info), h = ic.getField("logicalHeight").getInt(info);
            return Math.min(w, h);
        } catch (Throwable t) {
            return 1080;
        }
    }

    /** (Re)create the layer for the current resolution. */
    private void setup(int shortSide) throws Exception {
        if (mSc != null) {
            new SurfaceControl.Transaction().remove(mSc).apply();
            mSurface.release();
        }
        float s = shortSide / BASE_W;
        mScale = s;
        int x = (int) Math.floor(LEFT * s), y = (int) Math.floor(TOP * s);
        mOx = LEFT * s - x;
        mOy = TOP * s - y;
        int w = (int) Math.ceil((2 * STRIDE + DIGIT_W) * s + 2), h = (int) Math.ceil(DIGIT_H * s + 2);
        mSc = new SurfaceControl.Builder().setName("PortRefreshRateOverlay")
                .setBufferSize(w, h).setFormat(1 /* RGBA_8888 */).setOpaque(false).build();
        mSurface = new Surface(mSc);
        SurfaceControl.Transaction t = new SurfaceControl.Transaction();
        Method stack = SurfaceControl.Transaction.class.getMethod("setLayerStack", SurfaceControl.class, int.class);
        stack.invoke(t, mSc, 0);                       // primary display
        t.setLayer(mSc, Integer.MAX_VALUE).setPosition(mSc, x, y).setAlpha(mSc, 0.8f)
                .setVisibility(mSc, true).apply();
        mShort = shortSide;
        mShown = -2;   // force a redraw
    }

    private static int readTe() {
        try (FileInputStream f = new FileInputStream(TE)) {
            byte[] b = new byte[16];
            int n = f.read(b);
            return n > 0 ? Integer.parseInt(new String(b, 0, n).trim()) : -1;
        } catch (Exception e) {
            return -1;
        }
    }

    @Override
    public void run() {
        try {
            if (mTick++ % 5 == 0) {            // resolution check once a second
                int ss = shortSide();
                if (ss != mShort) setup(ss);
            }
            int v = readTe();
            if (v != mShown) {
                if (v == mPending) mCount++; else { mPending = v; mCount = 1; }
                // rises show at once; drops need two equal reads so our own redraw can't flicker it
                if (v > mShown || mCount >= 2) {
                    mShown = v;
                    draw(v);
                }
            }
        } catch (Throwable t) {
            t.printStackTrace();
        }
        mH.postDelayed(this, POLL_MS);
    }

    private void draw(int n) {
        Canvas c = mSurface.lockCanvas(null);
        try {
            c.drawColor(0, PorterDuff.Mode.CLEAR);
            if (n < 0) return;
            if (n > 999) n = 999;
            float t = (n - MIN_FPS) / (MAX_FPS - MIN_FPS);
            t = t < 0f ? 0f : (t > 1f ? 1f : t);
            mPaint.setColor(0xFF000000 | (Math.round(255 * (1 - t)) << 16) | (Math.round(255 * t) << 8));
            mPaint.setAntiAlias(true);
            if (n >= 100) digit(c, n / 100, 0);
            if (n >= 10) digit(c, (n / 10) % 10, 1);
            digit(c, n % 10, 2);
        } finally {
            mSurface.unlockCanvasAndPost(c);
        }
    }

    private void digit(Canvas c, int d, int slot) {
        float s = mScale, l = mOx + slot * STRIDE * s, w = DIGIT_W * s, h = DIGIT_H * s;
        float tv = THICK_V * s, th = THICK_H * s, t = mOy, mid = t + h / 2, b = t + h;
        int m = SEG[d];
        Paint p = mPaint;
        if ((m & 1) != 0) c.drawRect(l, t, l + w, t + th, p);
        if ((m & 2) != 0) c.drawRect(l, t, l + tv, mid, p);
        if ((m & 4) != 0) c.drawRect(l + w - tv, t, l + w, mid, p);
        if ((m & 8) != 0) c.drawRect(l, mid - th / 2, l + w, mid + th / 2, p);
        if ((m & 16) != 0) c.drawRect(l, mid, l + tv, b, p);
        if ((m & 32) != 0) c.drawRect(l + w - tv, mid, l + w, b, p);
        if ((m & 64) != 0) c.drawRect(l, b - th, l + w, b, p);
    }
}
