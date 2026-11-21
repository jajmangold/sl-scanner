"""Full-screen pattern window on a chosen monitor (the projector, over HDMI).

Process is made DPI-aware so one image pixel = one projector pixel.
Windows display scaling on the projector output would otherwise resample
every pattern. Projector-side keystone/sharpness must be OFF for the same reason.
"""
import ctypes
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


if __name__ == "__main__":
    for i, m in enumerate(monitors()):
        print(i, "x=%d y=%d %dx%d" % m[:4], "PRIMARY" if m[4] else "")
