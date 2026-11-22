"""Decode a scan into camera-pixel -> projector-pixel maps.

Works on the RAW Bayer mosaic at full resolution, no demosaic: every
comparison is per-pixel (normal vs inverted, phase via atan2), so the
different R/G/B filter gains cancel.

usage: python host/decode.py scans/<dir>
writes <dir>/decoded.npz (px, py, mask) and preview PNGs.
"""
import json
import os
import sys

import numpy as np

from patterns import nbits
from rawio import BLACK


def load(d):
    meta = json.load(open(os.path.join(d, "meta.json")))
    return meta, (lambda name: np.load(os.path.join(d, name + ".npy")).astype(np.float32) - BLACK)


def axis(get, ax, n, period, steps):
    """Gray bits finer than period/2 are NOT used: they blur out first when
    defocused, and phase only needs the coarse code to pick the fringe.
    Bits >= lo give x to within an 8 px (period/2) cell; its centre is
    +/- period/4 from the truth, and the fringe pick tolerates +/- period/2."""
    lo = int(np.log2(period)) - 1
    gray = None
    margin = None
    for b in reversed(range(lo, nbits(n))):
        a, ai = get(f"{ax}_gray{b}"), get(f"{ax}_gray{b}_inv")
        bit = (a > ai).astype(np.int32)
        gray = bit if gray is None else (gray << 1) | bit
        m = np.abs(a - ai)
        margin = m if margin is None else np.minimum(margin, m)
    coarse = gray.copy()  # Gray -> binary
    shift = gray >> 1
    while shift.any():
        coarse ^= shift
        shift >>= 1
    coarse = (coarse << lo) + (1 << lo) / 2   # centre of the cell
    s = c = 0.0
    for k in range(steps):
        I = get(f"{ax}_phase{k}")
        s = s + I * np.sin(2 * np.pi * k / steps)
        c = c + I * np.cos(2 * np.pi * k / steps)
    phi = np.mod(np.arctan2(s, c), 2 * np.pi)  # in [0, 2pi)
    amp = 2 / steps * np.hypot(s, c)
    frac = phi / (2 * np.pi) * period          # projector px within the fringe
    # coarse picks the fringe, phase gives sub-pixel
    fine = frac + period * np.round((coarse - frac) / period)
    return fine, coarse, margin, amp


def decode(d, min_contrast=20.0, max_disagree=None, min_mod=0.15):
    """max_disagree: |phase - coarse cell centre| limit, default 3/8 period
    (the cell centre itself is up to period/4 off). min_mod: fringe
    amplitude / (white-black) - rejects fringes washed out by defocus."""
    meta, get = load(d)
    w, h, P, N = meta["proj_w"], meta["proj_h"], meta["period"], meta["steps"]
    if max_disagree is None:
        max_disagree = 0.375 * P
    white, black = get("white"), get("black")
    lit = (white - black) > min_contrast
    px, cx, mx, ax = axis(get, "x", w, P, N)
    py, cy, my, ay = axis(get, "y", h, P, N)
    span = np.maximum(white - black, 1)
    mask = (lit & (mx > min_contrast / 4) & (my > min_contrast / 4)
            & (ax / span > min_mod) & (ay / span > min_mod)
            & (np.abs(px - cx) < max_disagree) & (np.abs(py - cy) < max_disagree)
            & (px >= 0) & (px < w) & (py >= 0) & (py < h))
    return px, py, mask, dict(lit=lit, ampx=ax, ampy=ay)


def main(d):
    px, py, mask, extra = decode(d)
    np.savez_compressed(os.path.join(d, "decoded.npz"), px=px.astype(np.float32),
                        py=py.astype(np.float32), mask=mask)
    print(f"valid {mask.mean() * 100:.1f}% of pixels ({mask.sum()}) | lit {extra['lit'].mean() * 100:.1f}%")
    try:
        import cv2
        meta, _ = load(d)
        for name, v, n in (("px", px, meta["proj_w"]), ("py", py, meta["proj_h"])):
            img = np.zeros((*v.shape, 3), np.uint8)
            hue = (np.clip(v / n, 0, 1) * 170).astype(np.uint8)
            hsv = np.dstack([hue, np.full_like(hue, 255), mask.astype(np.uint8) * 255])
            img = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
            cv2.imwrite(os.path.join(d, f"{name}.png"), cv2.resize(img, None, fx=0.5, fy=0.5))
    except ImportError:
        pass


if __name__ == "__main__":
    main(sys.argv[1])
