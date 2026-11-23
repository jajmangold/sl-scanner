// Pattern display for the HY300. Runs as root via app_process, no APK:
//   CLASSPATH=/data/local/tmp/slproj/slproj.dex app_process /system/bin SlProj
// Own SurfaceControl layer on layer stack 0, above everything, 1:1, no filtering.
// stdin, one command per line:
//   g <path>   show a raw 8-bit grey file, W*H bytes (cached in RAM after first load)
//   h / v      hide / show the layer (h = launcher visible again)
//   q          quit
// stdout: "ready W H", then one "ok <ms>" or "err <msg>" per command. Ack = buffer queued to SurfaceFlinger.
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.PixelFormat;
import android.view.Surface;
import android.view.SurfaceControl;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.InputStreamReader;
import java.lang.reflect.Method;
import java.util.HashMap;

public class SlProj {
    static final int W = 1280, H = 720;

    public static void main(String[] args) throws Exception {
        SurfaceControl sc = new SurfaceControl.Builder()
                .setName("slproj").setBufferSize(W, H)
                .setFormat(PixelFormat.RGBA_8888).setOpaque(true).build();
        SurfaceControl.Transaction t = new SurfaceControl.Transaction();
        // Hidden in the SDK, present in the framework: put the layer on the built-in display.
        Method stack = SurfaceControl.Transaction.class.getMethod("setLayerStack", SurfaceControl.class, int.class);
        stack.invoke(t, sc, 0);
        t.setLayer(sc, Integer.MAX_VALUE).setPosition(sc, 0, 0).setVisibility(sc, false).apply();

        Surface surf = new Surface(sc);
        Bitmap bm = Bitmap.createBitmap(W, H, Bitmap.Config.ARGB_8888);
        int[] px = new int[W * H];
        HashMap<String, byte[]> cache = new HashMap<>();
        boolean shown = false;

        System.out.println("ready " + W + " " + H);
        System.out.flush();
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in));
        String line;
        while ((line = in.readLine()) != null) {
            line = line.trim();
            if (line.isEmpty()) continue;
            long t0 = System.nanoTime();
            try {
                char c = line.charAt(0);
                if (c == 'q') break;
                if (c == 'h' || c == 'v') {
                    shown = c == 'v';
                    new SurfaceControl.Transaction().setVisibility(sc, shown).apply();
                } else if (c == 'g') {
                    String path = line.substring(2).trim();
                    byte[] g = cache.get(path);
                    if (g == null) {
                        g = readAll(new File(path));
                        if (g.length != W * H) throw new Exception("size " + g.length + " != " + (W * H));
                        cache.put(path, g);
                    }
                    for (int i = 0; i < px.length; i++) {
                        int v = g[i] & 0xff;
                        px[i] = 0xff000000 | (v << 16) | (v << 8) | v;
                    }
                    bm.setPixels(px, 0, W, 0, 0, W, H);
                    Canvas cv = surf.lockCanvas(null);   // software canvas: identity blit, no filtering
                    cv.drawBitmap(bm, 0, 0, null);
                    surf.unlockCanvasAndPost(cv);
                    if (!shown) {
                        new SurfaceControl.Transaction().setVisibility(sc, true).apply();
                        shown = true;
                    }
                } else {
                    throw new Exception("unknown command");
                }
                System.out.println("ok " + (System.nanoTime() - t0) / 1000000);
            } catch (Throwable e) {
                System.out.println("err " + e);
            }
            System.out.flush();
        }
        new SurfaceControl.Transaction().setVisibility(sc, false).apply();
        new SurfaceControl.Transaction().reparent(sc, null).apply();
        sc.release();
        surf.release();
    }

    static byte[] readAll(File f) throws Exception {
        byte[] b = new byte[(int) f.length()];
        try (FileInputStream s = new FileInputStream(f)) {
            int o = 0;
            while (o < b.length) {
                int n = s.read(b, o, b.length - o);
                if (n < 0) throw new Exception("short read");
                o += n;
            }
        }
        return b;
    }
}
