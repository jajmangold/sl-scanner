"""SC3336 RAW frames from the Luckfox: packed 10-bit Bayer -> numpy."""
import numpy as np

W, H, STRIDE = 2304, 1296, 3072
BLACK = 64  # measured, counts of 1023


def unpack(buf, w=W, h=H, stride=STRIDE):
    """Rockchip CIF packing: 4 px in 5 bytes, LSB-first, rows padded to stride."""
    a = np.frombuffer(buf, np.uint8).reshape(h, stride)[:, : w * 10 // 8]
    a = a.reshape(h, -1, 5).astype(np.uint16)
    p = np.empty((h, w // 4, 4), np.uint16)
    p[..., 0] = a[..., 0] | ((a[..., 1] & 0x03) << 8)
    p[..., 1] = (a[..., 1] >> 2) | ((a[..., 2] & 0x0F) << 6)
    p[..., 2] = (a[..., 2] >> 4) | ((a[..., 3] & 0x3F) << 4)
    p[..., 3] = (a[..., 3] >> 6) | (a[..., 4] << 2)
    return p.reshape(h, w)


def planes(img):
    """Four Bayer planes at half resolution, keyed by (row, col) parity.
    Which one is green depends on the flip settings - check, don't assume."""
    return {(r, c): img[r::2, c::2] for r in (0, 1) for c in (0, 1)}


def linear(img):
    """Black-subtracted float."""
    return np.clip(img.astype(np.float32) - BLACK, 0, None)
