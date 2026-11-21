"""Synthetic end-to-end check of patterns.py + decode.py, no hardware.

Fake camera sees the projector through a smooth warp, with projector gamma,
Bayer-like per-pixel gain, albedo, black level, ambient light and noise.
Reports decoded-vs-true projector coordinate error.

usage: python host/selftest.py [gamma]
"""
import json
import os
import sys
import tempfile

import numpy as np

from decode import decode
from patterns import PERIOD, STEPS, sequence
from rawio import BLACK

PW, PH = 1280, 720   # fake projector
CW, CH = 640, 400    # fake camera (small to keep it fast)


def main(gamma=2.2):
    rng = np.random.default_rng(1)
    v, u = np.mgrid[0:CH, 0:CW].astype(np.float64)
    # true camera->projector map: scale + perspective-ish bend
    tx = 100 + u * 1.6 + 0.0004 * (u - 320) ** 2 + 8 * np.sin(v / 60)
    ty = 50 + v * 1.5 + 0.0003 * (u - 320) * (v - 200)
    bayer = np.ones((CH, CW))
    bayer[0::2, 0::2], bayer[1::2, 1::2] = 0.45, 0.6   # B, R weaker than G
    albedo = 0.3 + 0.7 * rng.random((CH, CW)) ** 0.3
    xi, yi = np.clip(tx, 0, PW - 1), np.clip(ty, 0, PH - 1)

    d = tempfile.mkdtemp()
    seq = sequence(PW, PH)
    for name, img in seq:
        # bilinear sample of the projector image at the true map
        x0, y0 = np.floor(xi).astype(int), np.floor(yi).astype(int)
        x1, y1 = np.minimum(x0 + 1, PW - 1), np.minimum(y0 + 1, PH - 1)
        fx, fy = xi - x0, yi - y0
        I = img.astype(np.float64)
        s = (I[y0, x0] * (1 - fx) * (1 - fy) + I[y0, x1] * fx * (1 - fy)
             + I[y1, x0] * (1 - fx) * fy + I[y1, x1] * fx * fy)
        light = (s / 255) ** gamma
        raw = BLACK + 40 + 800 * light * albedo * bayer + rng.normal(0, 2, (CH, CW))
        np.save(os.path.join(d, name + ".npy"), np.clip(raw, 0, 1023).astype(np.uint16))
    json.dump(dict(proj_w=PW, proj_h=PH, period=PERIOD, steps=STEPS,
                   names=[n for n, _ in seq]), open(os.path.join(d, "meta.json"), "w"))

    px, py, mask, _ = decode(d)
    ex, ey = (px - tx)[mask], (py - ty)[mask]
    print(f"gamma {gamma}: {len(seq)} patterns, valid {mask.mean() * 100:.1f}%")
    print(f"  x err: mean {ex.mean():+.3f} rms {np.sqrt((ex ** 2).mean()):.3f} max {np.abs(ex).max():.2f} px")
    print(f"  y err: mean {ey.mean():+.3f} rms {np.sqrt((ey ** 2).mean()):.3f} max {np.abs(ey).max():.2f} px")
    return np.sqrt((ex ** 2).mean())


if __name__ == "__main__":
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 2.2)
