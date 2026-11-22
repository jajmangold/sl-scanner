"""Synthetic end-to-end check of calibrate.py + triangulate.py, no hardware.

Renders a known camera (barrel lens) + projector (off-centre principal point)
looking at a checkerboard in N poses, through the real pattern sequence,
then runs the real solve() and compares to the truth. Last, scans a flat
plane with the solved calibration and checks flatness and distance.

usage: python host/calibtest.py [poses=10]
"""
import json
import os
import sys
import tempfile

import cv2
import numpy as np

import calibrate
from decode import decode
from patterns import PERIOD, STEPS, sequence
from rawio import BLACK
from triangulate import fit_plane, triangulate

CW, CH = 2304, 1296
PW, PH = 1280, 720
COLS, ROWS, SQ = 9, 6, 6.0     # 60 x 42 mm board, inside the ~135 x 75 mm projection

Kc = np.array([[1630.0, 0, 1152], [0, 1630, 648], [0, 0, 1]])
dc = np.array([-0.30, 0.10, 0.0005, -0.0003, -0.015])
Kp = np.array([[1600.0, 0, 640], [0, 1600, 700], [0, 0, 1]])   # throws "up", like a table projector
dp = np.array([0.03, 0.0, 0, 0, 0])
# projector 75 mm to the side; its IMAGE centre (not its optical axis - the
# principal point is off-centre) aimed at the point 155 mm ahead
CP = np.array([75.0, 0.0, 0.0])
a_ = np.linalg.solve(Kp, [PW / 2, PH / 2, 1.0])
a_ /= np.linalg.norm(a_)
b_ = np.array([0, 0, 155.0]) - CP
b_ /= np.linalg.norm(b_)
ax_ = np.cross(a_, b_)
R_pc = cv2.Rodrigues(ax_ / np.linalg.norm(ax_) * np.arccos(a_ @ b_))[0]   # proj->cam
R = R_pc.T
T = -R @ CP


def rays():
    v, u = np.mgrid[0:CH, 0:CW].astype(np.float64)
    pts = np.stack([u.ravel(), v.ravel()], 1).reshape(-1, 1, 2)
    crit = (cv2.TERM_CRITERIA_COUNT | cv2.TERM_CRITERIA_EPS, 50, 1e-12)
    n = cv2.undistortPointsIter(pts, Kc, dc, None, None, crit).reshape(-1, 2)
    return np.hstack([n, np.ones((len(n), 1))])


def rot(rx, ry, rz):
    return cv2.Rodrigues(np.array([rx, ry, rz], float))[0]


def render(d, Rb, tb, checker, rng, seq, D):
    """Plane with board frame (Rb, tb) in camera coords. Writes a scan dir."""
    n = Rb[:, 2]
    s = (n @ tb) / (D @ n)
    X = D * s[:, None]
    b = (X - tb) @ Rb                    # board coords
    if checker:
        i, j = np.floor(b[:, 0] / SQ), np.floor(b[:, 1] / SQ)
        inb = (i >= -1) & (i <= COLS - 1) & (j >= -1) & (j <= ROWS - 1)
        alb = np.where(inb & ((i + j) % 2 == 0), 0.12, 0.85)
    else:
        alb = np.full(len(X), 0.8)
    alb = alb.reshape(CH, CW).astype(np.float32)
    rp = cv2.projectPoints(X, cv2.Rodrigues(R)[0], T, Kp, dp)[0].reshape(CH, CW, 2).astype(np.float32)
    bayer = np.ones((CH, CW), np.float32)
    bayer[0::2, 0::2], bayer[1::2, 1::2] = 0.5, 0.65
    os.makedirs(d, exist_ok=True)
    for name, img in seq:
        light = cv2.remap(img.astype(np.float32) / 255, rp[..., 0], rp[..., 1], cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_CONSTANT, borderValue=0) ** 2.2
        raw = BLACK + (40 + 700 * light) * alb * bayer
        raw = cv2.GaussianBlur(raw, (0, 0), 1.0) + rng.normal(0, 2, (CH, CW))
        np.save(os.path.join(d, name + ".npy"), np.clip(raw, 0, 1023).astype(np.uint16))
    json.dump(dict(proj_w=PW, proj_h=PH, period=PERIOD, steps=STEPS, names=[n for n, _ in seq]),
              open(os.path.join(d, "meta.json"), "w"))
    return X.reshape(CH, CW, 3)


def main(npose=10):
    rng = np.random.default_rng(3)
    D = rays()
    seq = sequence(PW, PH)
    root = tempfile.mkdtemp(prefix="calibtest-")
    ctr = np.array([(COLS - 1) * SQ / 2, (ROWS - 1) * SQ / 2, 0])
    for k in range(npose):
        Rb = rot(*np.radians([rng.uniform(-35, 35), rng.uniform(-35, 35), rng.uniform(-20, 20)]))
        # spread over the whole projected area: the lens model is only good where corners were
        c = np.array([rng.uniform(-35, 35), rng.uniform(-18, 18), rng.uniform(130, 185)])
        render(os.path.join(root, f"pose_{k:02d}"), Rb, c - Rb @ ctr, True, rng, seq, D)
        print(f"rendered pose {k}", flush=True)
    res = calibrate.solve(root, COLS, ROWS, SQ)

    def rel(a, b):
        return np.abs(a - b) / np.abs(b)

    print("--- vs truth ---")
    print(f"camera f err {rel(res['Kc'][0, 0], Kc[0, 0]) * 100:.3f}%  c err "
          f"{np.abs(res['Kc'][:2, 2] - Kc[:2, 2]).round(2)} px  k1 {res['dc'][0]:+.4f} (true {dc[0]})")
    print(f"projector f err {rel(res['Kp'][0, 0], Kp[0, 0]) * 100:.3f}%  c err "
          f"{np.abs(res['Kp'][:2, 2] - Kp[:2, 2]).round(2)} px")
    dR = np.degrees(np.linalg.norm(cv2.Rodrigues(res["R"] @ R.T)[0]))
    print(f"R err {dR:.4f} deg, T err {np.linalg.norm(res['T'] - T):.3f} mm (|T| {np.linalg.norm(T):.2f})")

    # flat plane scan with the solved calibration
    Rb = rot(*np.radians([12, -18, 0]))
    tb = np.array([0, 0, 155.0]) - Rb @ np.array([0, 0, 0])
    pd = os.path.join(root, "plane")
    Xtrue = render(pd, Rb, tb, False, rng, seq, D)
    px, py, mask, _ = decode(pd)
    truth = dict(Kc=Kc, dc=dc, Kp=Kp, dp=dp, R=R, T=T)
    for label, cal in (("true calib  ", truth), ("solved calib", res)):
        X, (v, u), err = triangulate(px, py, mask, cal, step=4)
        _, n, dist = fit_plane(X)
        depth_err = X[:, 2] - Xtrue[v, u, 2]
        print(f"plane, {label}: {len(X)} pts, flatness rms {np.sqrt((dist ** 2).mean()) * 1000:.1f} um, "
              f"depth err mean {depth_err.mean() * 1000:+.1f} rms {np.sqrt((depth_err ** 2).mean()) * 1000:.1f} um, "
              f"normal err {np.degrees(np.arccos(abs(n @ Rb[:, 2]))):.3f} deg")
    print("data in", root)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 10)
