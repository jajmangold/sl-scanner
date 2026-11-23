"""Full-screen pattern window on a chosen monitor (the projector, over HDMI).

Process is made DPI-aware so one image pixel = one projector pixel.
Windows display scaling on the projector output would otherwise resample
every pattern. Projector-side keystone/sharpness must be OFF for the same reason.
"""
import ctypes
import hashlib
import os
import shutil
import subprocess
import tempfile
import time
from ctypes import wintypes

import cv2
import numpy as np

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass


def monitors():
    """[(x, y, w, h, primary)] in physical pixels."""
    out = []
    MONITORINFO_PRIMARY = 1

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

    def cb(h, dc, r, l):
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(mi)
        ctypes.windll.user32.GetMonitorInfoW(h, ctypes.byref(mi))
        rc = mi.rcMonitor
        out.append((rc.left, rc.top, rc.right - rc.left, rc.bottom - rc.top,
                    bool(mi.dwFlags & MONITORINFO_PRIMARY)))
        return 1

    proto = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,
                               ctypes.POINTER(wintypes.RECT), ctypes.c_double)
    ctypes.windll.user32.EnumDisplayMonitors(None, None, proto(cb), 0)
    return out


class Projector:
    NAME = "sl-projector"

    def __init__(self, index):
        mons = monitors()
        self.x, self.y, self.w, self.h, _ = mons[index]
        cv2.namedWindow(self.NAME, cv2.WINDOW_NORMAL)
        cv2.moveWindow(self.NAME, self.x, self.y)
        cv2.setWindowProperty(self.NAME, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
        self.show(np.zeros((self.h, self.w), np.uint8))

    def show(self, img, wait_ms=50):
        """Show an exactly-sized uint8 image. Refuses anything that would be rescaled."""
        if img.shape[:2] != (self.h, self.w):
            raise ValueError(f"pattern {img.shape[:2]} != projector {(self.h, self.w)}")
        cv2.imshow(self.NAME, img)
        cv2.waitKey(wait_ms)  # lets the window actually repaint

    def close(self):
        cv2.destroyWindow(self.NAME)


class AdbProjector:
    """HY300 driven over wifi adb: board/slproj helper draws on its own top layer, 1:1, no compression.

    Patterns are pushed once as raw grey files named by content hash and stay cached on the projector.
    show() returns once the frame is queued to SurfaceFlinger, + wait_ms for scan-out.
    """
    DIR = "/data/local/tmp/slproj"
    HERE = os.path.dirname(os.path.abspath(__file__))
    DEX = os.path.join(HERE, "..", "board", "slproj", "slproj.dex")

    def __init__(self, serial=None):
        self.serial = serial or os.environ.get("SL_PROJECTOR", "192.168.68.85:5555")
        self.adb_exe = os.environ.get("SL_ADB") or shutil.which("adb") or \
            os.path.expanduser(r"~\platform-tools\adb.exe")
        subprocess.run([self.adb_exe, "connect", self.serial], capture_output=True, timeout=10)
        lamp(True, self.serial, self.adb_exe)   # a scan with the lamp left off = 52 black frames
        self.adb("shell", f"mkdir -p {self.DIR}/p")
        self.adb("push", self.DEX, f"{self.DIR}/slproj.dex")
        self.remote = set(self.adb("shell", f"ls {self.DIR}/p").split())
        self.p = subprocess.Popen(
            [self.adb_exe, "-s", self.serial, "shell", "-T",
             f"CLASSPATH={self.DIR}/slproj.dex app_process /system/bin SlProj"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        line = self._read()
        if not line.startswith("ready"):
            raise RuntimeError(f"slproj did not start: {line}")
        self.w, self.h = (int(v) for v in line.split()[1:3])

    def adb(self, *a):
        r = subprocess.run([self.adb_exe, "-s", self.serial, *a], capture_output=True, text=True, timeout=120)
        if r.returncode:
            raise RuntimeError(f"adb {' '.join(a)}: {r.stderr or r.stdout}")
        return r.stdout

    def _read(self):
        line = self.p.stdout.readline()
        if not line:
            raise RuntimeError("slproj exited")
        return line.strip()

    def _cmd(self, c):
        self.p.stdin.write(c + "\n")
        self.p.stdin.flush()
        r = self._read()
        if not r.startswith("ok"):
            raise RuntimeError(f"slproj {c!r}: {r}")

    def _check(self, img):
        if img.dtype != np.uint8 or img.ndim != 2 or img.shape != (self.h, self.w):
            raise ValueError(f"need uint8 grey {(self.h, self.w)}, got {img.dtype} {img.shape}")
        return hashlib.sha1(img.tobytes()).hexdigest()[:20] + ".gray"

    def preload(self, imgs):
        """Push every pattern not already on the projector, in one adb push."""
        todo = {}
        for img in imgs:
            k = self._check(img)
            if k not in self.remote:
                todo[k] = img
        if not todo:
            return
        with tempfile.TemporaryDirectory() as d:
            for k, img in todo.items():
                img.tofile(os.path.join(d, k))
            self.adb("push", d + "/.", f"{self.DIR}/p/")
        self.remote |= set(todo)

    def show(self, img, wait_ms=35):
        k = self._check(img)
        if k not in self.remote:
            self.preload([img])
        self._cmd(f"g {self.DIR}/p/{k}")
        time.sleep(wait_ms / 1000)  # ~2 vsync at 60 Hz: queued -> on the panel

    def lamp(self, on):
        """LED lamp on/off via the kernel backlight. Android + wifi + adb stay up. Reset to on by a reboot."""
        lamp(on, self.serial, self.adb_exe)

    def close(self):
        try:
            self.p.stdin.write("q\n")
            self.p.stdin.flush()
            self.p.wait(timeout=5)
        except Exception:
            self.p.kill()


def lamp(on, serial=None, adb_exe=None):
    """HY300 lamp. bl_power 4 = FB_BLANK_POWERDOWN: camera reads black-frame level under a white pattern.
    Do NOT use KEYCODE_SLEEP/POWER for this - real standby drops wifi and adb can't wake it."""
    serial = serial or os.environ.get("SL_PROJECTOR", "192.168.68.85:5555")
    adb_exe = adb_exe or os.environ.get("SL_ADB") or shutil.which("adb") or \
        os.path.expanduser(r"~\platform-tools\adb.exe")
    subprocess.run([adb_exe, "connect", serial], capture_output=True, timeout=10)
    bl = "/sys/class/backlight/tv"
    cmd = f"echo 0 > {bl}/bl_power; echo 100 > {bl}/brightness" if on else f"echo 4 > {bl}/bl_power"
    r = subprocess.run([adb_exe, "-s", serial, "shell", cmd + f"; cat {bl}/bl_power"],
                       capture_output=True, text=True, timeout=10)
    if r.returncode or r.stdout.strip() != ("0" if on else "4"):
        raise RuntimeError(f"lamp {'on' if on else 'off'} failed: {r.stdout}{r.stderr}")


def open_projector(spec):
    """'adb' / 'adb:<ip:port>' -> AdbProjector, else a Windows monitor index -> Projector."""
    spec = str(spec)
    if spec.startswith("adb"):
        return AdbProjector(spec[4:] or None)
    return Projector(int(spec))


if __name__ == "__main__":
    import sys
    if len(sys.argv) == 3 and sys.argv[1] == "lamp" and sys.argv[2] in ("on", "off"):
        lamp(sys.argv[2] == "on")   # python host/projector.py lamp off|on
        print("lamp", sys.argv[2])
        sys.exit()
    for i, m in enumerate(monitors()):
        print(i, "x=%d y=%d %dx%d" % m[:4], "PRIMARY" if m[4] else "")
