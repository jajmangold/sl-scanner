"""Run one structured-light capture: project each pattern, grab a RAW frame.

usage: python host/scan.py --monitor N|adb [--exposure 680] [--gain 128] [--out scans]
       python host/projector.py   # list monitors to find N
"""
import argparse
import json
import os
import time

import numpy as np

from luckfox import Luckfox
from patterns import PERIOD, STEPS, sequence
from projector import open_projector


def capture(proj, cam, d, settle=0.15, meta=None, log=print):
    """Project the full sequence, save <d>/<name>.npy + meta.json. Returns d."""
    os.makedirs(d, exist_ok=True)
    seq = sequence(proj.w, proj.h)
    if hasattr(proj, "preload"):
        proj.preload([img for _, img in seq])
    json.dump(dict(proj_w=proj.w, proj_h=proj.h, period=PERIOD, steps=STEPS,
                   names=[n for n, _ in seq], **(meta or {})),
              open(os.path.join(d, "meta.json"), "w"), indent=1)
    for i, (name, img) in enumerate(seq):
        proj.show(img)
        time.sleep(settle)
        frame = cam.grab()
        np.save(os.path.join(d, name + ".npy"), frame)
        if log:
            sat = (frame >= 1020).mean() * 100
            log(f"{i + 1:3d}/{len(seq)} {name:14s} mean {frame.mean():6.1f} sat {sat:4.1f}%")
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--monitor", required=True, help="Windows monitor index, or adb[:ip:port] for the HY300")
    ap.add_argument("--exposure", type=int, default=680, help="lines, ~24.5 us each; 680 = 1/60 s")
    ap.add_argument("--gain", type=int, default=128, help="128 = 1x")
    ap.add_argument("--settle", type=float, default=0.15, help="s after show, before grab. Miracast: 0.3, adb: 0.05")
    ap.add_argument("--out", default="scans")
    a = ap.parse_args()

    proj = open_projector(a.monitor)
    cam = Luckfox()
    print("camera:", cam.setup(a.exposure, a.gain).replace("\n", ", "))
    d = os.path.join(a.out, time.strftime("%Y%m%d-%H%M%S"))
    t0 = time.time()
    try:
        capture(proj, cam, d, a.settle, dict(exposure=a.exposure, gain=a.gain))
    finally:
        proj.close()
    print(f"done in {time.time() - t0:.0f} s -> {d}")


if __name__ == "__main__":
    main()
