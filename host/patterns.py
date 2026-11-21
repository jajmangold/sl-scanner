"""Gray code + phase shift patterns, for both projector axes.

Per axis:
- Gray code at full pixel resolution, each bit shown normal + inverted.
  Bit decision = normal > inverted, so it ignores per-pixel albedo and gain.
- N-step sinusoid. Phase from atan2 ignores per-pixel gain and offset too.
The full-resolution Gray code picks the fringe period; phase gives sub-pixel.
The camera is linear (measured); projector gamma is not - see `lut`.
"""
import math

import numpy as np

PERIOD = 16  # projector px per fringe
STEPS = 4


def nbits(n):
    return max(1, math.ceil(math.log2(n)))


def sequence(w, h, period=PERIOD, steps=STEPS, lut=None):
    """[(name, uint8 image)] for a w x h projector."""
    seq = [("white", np.full((h, w), 255, np.uint8)), ("black", np.zeros((h, w), np.uint8))]
    for axis, n in (("x", w), ("y", h)):
        coord = np.arange(n)
        gray = coord ^ (coord >> 1)
        for b in reversed(range(nbits(n))):
            line = (((gray >> b) & 1) * 255).astype(np.uint8)
            img = np.broadcast_to(line[None, :] if axis == "x" else line[:, None], (h, w))
            seq.append((f"{axis}_gray{b}", np.ascontiguousarray(img)))
            seq.append((f"{axis}_gray{b}_inv", 255 - img))
        for k in range(steps):
            v = 0.5 + 0.5 * np.cos(2 * np.pi * coord / period - 2 * np.pi * k / steps)
            line = np.round(v * 255).astype(np.uint8)
            if lut is not None:
                line = lut[line]
            img = np.broadcast_to(line[None, :] if axis == "x" else line[:, None], (h, w))
            seq.append((f"{axis}_phase{k}", np.ascontiguousarray(img)))
    return seq
