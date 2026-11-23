"""Camera + projector calibration with a printed checkerboard.

Method (Moreno & Taubin 2012): per board pose, run a full scan. Board corners
are found in the camera's white frame. Each corner gets a projector position
from a local homography fitted to the decoded camera->projector map around
it (robust to the black squares decoding badly). The projector is then
calibrated like a camera, and stereoCalibrate links the two.

Board: flat, rigid (glue the print to glass/acrylic/MDF), matte. cols x rows
= INNER corners; use an odd x even count (9x6) so orientation is unique.
Measure --square with calipers on the print, printers scale.

  capture: python host/calibrate.py capture --monitor 3 --square 20 [--settle 0.3]
           ~10 poses: tilt the board +-30 deg in different directions, fill
           the projector area, keep it in focus. Enter = scan, q = finish.
  solve:   python host/calibrate.py solve scans/calib-<stamp> --square 20
           writes calib.npz + calib.json + report.txt in that dir.

Projector auto keystone MUST be off (or at least not change between poses
and scans) - it re-warps the image and breaks the model.
"""
import argparse
import glob
import json
import os
import sys
import time

import cv2
import numpy as np

from decode import decode
from rawio import BLACK

PROJ_FLAGS = cv2.CALIB_FIX_K3 | cv2.CALIB_ZERO_TANGENT_DIST   # projector lenses: no decentring
CAM_FLAGS = 0   # k1 k2 p1 p2 k3: the 3.95 mm lens has up to 33 % barrel


def gray8(raw):
    """RAW Bayer frame -> normalised 8-bit gray for corner finding."""
    f = np.clip(raw.astype(np.float32) - BLACK, 0, None)
    f = f / max(np.percentile(f, 99.5), 1)
    rgb = cv2.cvtColor((np.clip(f, 0, 1) * 65535).astype(np.uint16), cv2.COLOR_BayerBG2BGR)
    g = cv2.cvtColor(rgb, cv2.COLOR_BGR2GRAY).astype(np.float32) / 65535
    return (np.sqrt(g) * 255).astype(np.uint8)   # lift the shadows a bit


def find_corners(img8, cols, rows):
    flags = cv2.CALIB_CB_NORMALIZE_IMAGE | cv2.CALIB_CB_EXHAUSTIVE | cv2.CALIB_CB_ACCURACY
    ok, c = cv2.findChessboardCornersSB(img8, (cols, rows), flags)
    return c.reshape(-1, 2).astype(np.float64) if ok else None


def board_points(cols, rows, square):
    g = np.mgrid[0:cols, 0:rows].T.reshape(-1, 2) * square
    return np.hstack([g, np.zeros((len(g), 1))]).astype(np.float64)


def projector_corners(corners, px, py, mask, half=None, min_pts=60):
    """Projector px of each camera corner via a local homography.
    Returns (N,2) array and (N,) ok flags."""
    if half is None:   # ~0.4 square, from the corner spacing
        sp = np.median(np.linalg.norm(np.diff(corners, axis=0), axis=1))
        half = int(max(8, 0.4 * sp))
    H, W = mask.shape
    out = np.zeros_like(corners)
    ok = np.zeros(len(corners), bool)
    for i, (u, v) in enumerate(corners):
        u0, u1 = int(max(0, u - half)), int(min(W, u + half + 1))
        v0, v1 = int(max(0, v - half)), int(min(H, v + half + 1))
        m = mask[v0:v1, u0:u1]
        if m.sum() < min_pts:
            continue
        vv, uu = np.nonzero(m)
        src = np.stack([uu + u0, vv + v0], 1).astype(np.float64)
        dst = np.stack([px[v0:v1, u0:u1][m], py[v0:v1, u0:u1][m]], 1).astype(np.float64)
        Hm, inl = cv2.findHomography(src - (u, v), dst, cv2.RANSAC, 1.0)
        if Hm is None or inl.sum() < min_pts:
            continue
        inl = inl.ravel().astype(bool)
        Hm, _ = cv2.findHomography(src[inl] - (u, v), dst[inl], 0)   # LS refit on inliers
        q = Hm @ np.array([0.0, 0.0, 1.0])
        out[i] = q[:2] / q[2]
        ok[i] = True
    return out, ok


def pose_dirs(d):
    return sorted(p for p in glob.glob(os.path.join(d, "pose_*")) if os.path.isdir(p))


def analyse_pose(p, cols, rows):
    """Corners in camera + projector for one pose dir. Decodes if needed."""
    raw = np.load(os.path.join(p, "white.npy"))
    cam_c = find_corners(gray8(raw), cols, rows)
    if cam_c is None:
        return None
    dec = os.path.join(p, "decoded.npz")
    if not os.path.exists(dec):
        px, py, mask, _ = decode(p)
        np.savez_compressed(dec, px=px.astype(np.float32), py=py.astype(np.float32), mask=mask)
    z = np.load(dec)
    prj_c, ok = projector_corners(cam_c, z["px"], z["py"], z["mask"])
    return cam_c, prj_c, ok, raw.shape[::-1]


def _solve_views(vs, cam_size, proj_size):
    obj = [v[0] for v in vs]
    ic = [v[1] for v in vs]
    ip = [v[2] for v in vs]
    rms_c, Kc, dc, _, _ = cv2.calibrateCamera(obj, ic, cam_size, None, None, flags=CAM_FLAGS)
    # projector: init intrinsics from homographies; principal point is usually far off-centre
    rms_p, Kp, dp, _, _ = cv2.calibrateCamera(obj, ip, proj_size, None, None, flags=PROJ_FLAGS)
    crit = (cv2.TERM_CRITERIA_COUNT | cv2.TERM_CRITERIA_EPS, 200, 1e-10)
    rms_s0, Kc, dc, Kp, dp, R, T, _, _ = cv2.stereoCalibrate(
        obj, ic, ip, Kc, dc, Kp, dp, cam_size, flags=cv2.CALIB_FIX_INTRINSIC, criteria=crit)
    rms_s, Kc, dc, Kp, dp, R, T, _, _, _, _, pve = cv2.stereoCalibrateExtended(
        obj, ic, ip, Kc, dc, Kp, dp, cam_size, R, T,
        flags=cv2.CALIB_USE_INTRINSIC_GUESS | cv2.CALIB_FIX_K3 | cv2.CALIB_FIX_TANGENT_DIST,
        criteria=crit)   # FIX_TANGENT keeps the camera's own p1 p2 and the projector's zeros
    return rms_c, rms_p, rms_s0, rms_s, Kc, dc, Kp, dp, R, T, np.asarray(pve).reshape(len(vs), 2)


def solve(d, cols, rows, square, min_corners=None, log=print):
    meta = json.load(open(os.path.join(pose_dirs(d)[0], "meta.json")))
    proj_size = (meta["proj_w"], meta["proj_h"])
    min_corners = min_corners or max(8, cols * rows // 3)
    obj_all = board_points(cols, rows, square)
    views = {}   # name -> (obj, cam corners, projector corners), corners mapped in both
    cam_size = None
    for p in pose_dirs(d):
        r = analyse_pose(p, cols, rows)
        name = os.path.basename(p)
        if r is None:
            log(f"{name}: board NOT found - skipped")
            continue
        cam_c, prj_c, ok, cam_size = r
        log(f"{name}: {len(cam_c)} corners, {ok.sum()} mapped to projector")
        if ok.sum() >= min_corners:
            views[name] = tuple(a.astype(np.float32) for a in (obj_all[ok], cam_c[ok], prj_c[ok]))
        else:
            log(f"  too few in projector light (< {min_corners}) - skipped")

    # solve, then drop the worst pose while it is an outlier (one bad pose - a
    # board straddling the light edge, a misdetection - skews everything)
    dropped = []
    while True:
        names = sorted(views)
        if len(names) < 3:
            raise SystemExit(f"only {len(names)} usable poses, need >= 3 (aim for 10)")
        out = _solve_views([views[n] for n in names], cam_size, proj_size)
        pve = out[-1].max(axis=1)
        worst = int(np.argmax(pve))
        lim = max(3 * np.median(pve), 0.3)
        if pve[worst] <= lim or len(names) <= 4:
            break
        log(f"dropping {names[worst]}: {pve[worst]:.3f} px > {lim:.3f}")
        dropped.append(names[worst])
        del views[names[worst]]
    rms_c, rms_p, rms_s0, rms_s, Kc, dc, Kp, dp, R, T, pve = out
    res = dict(Kc=Kc, dc=dc.ravel(), Kp=Kp, dp=dp.ravel(), R=R, T=T.ravel(),
               cam_size=np.array(cam_size), proj_size=np.array(proj_size),
               rms_cam=rms_c, rms_proj=rms_p, rms_stereo_fixed=rms_s0, rms_stereo=rms_s,
               square=square, board=np.array([cols, rows]))
    np.savez(os.path.join(d, "calib.npz"), **res)
    json.dump({k: (v.tolist() if isinstance(v, np.ndarray) else v) for k, v in res.items()},
              open(os.path.join(d, "calib.json"), "w"), indent=1)

    base = float(np.linalg.norm(T))
    ang = float(np.degrees(np.arccos(np.clip((np.trace(R) - 1) / 2, -1, 1))))
    lines = [
        f"poses used {len(names)}, dropped as outliers: {', '.join(dropped) or 'none'}",
        f"rms px: camera {rms_c:.3f} | projector {rms_p:.3f} | stereo fixed {rms_s0:.3f} -> refined {rms_s:.3f}",
        f"camera  f {Kc[0, 0]:.1f} {Kc[1, 1]:.1f}  c {Kc[0, 2]:.1f} {Kc[1, 2]:.1f}  dist {np.round(dc.ravel(), 4).tolist()}",
        f"projector f {Kp[0, 0]:.1f} {Kp[1, 1]:.1f}  c {Kp[0, 2]:.1f} {Kp[1, 2]:.1f}  dist {np.round(dp.ravel(), 4).tolist()}",
        f"baseline {base:.2f} mm, rotation {ang:.2f} deg, T {np.round(T.ravel(), 2).tolist()}",
        "per-view rms (cam, proj):",
    ] + [f"  {n}: {e[0]:.3f} {e[1]:.3f}" + ("   <-- check this pose" if max(e) > 3 * rms_s else "")
         for n, e in zip(names, pve)]
    open(os.path.join(d, "report.txt"), "w").write("\n".join(lines) + "\n")
    for ln in lines:
        log(ln)
    return res


def capture_loop(a):
    from luckfox import Luckfox
    from projector import open_projector
    from scan import capture

    d = a.out or os.path.join("scans", "calib-" + time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(d, exist_ok=True)
    proj = open_projector(a.monitor)
    cam = Luckfox()
    print("camera:", cam.setup(a.exposure, a.gain).replace("\n", ", "))
    i = len(pose_dirs(d))
    try:
        while True:
            proj.show(np.full((proj.h, proj.w), 255, np.uint8))
            s = input(f"pose {i}: place the board, Enter = scan, q = finish > ").strip().lower()
            if s == "q":
                break
            p = os.path.join(d, f"pose_{i:02d}")
            capture(proj, cam, p, a.settle, dict(exposure=a.exposure, gain=a.gain), log=None)
            r = analyse_pose(p, a.cols, a.rows)
            if r is None:
                print("  board NOT found in the white frame - try again (pose kept, solve skips it)")
            else:
                print(f"  {len(r[0])} corners, {r[2].sum()} in projector light")
            i += 1
    finally:
        proj.close()
    print(f"{i} poses in {d}\nnext: python host/calibrate.py solve {d} --square {a.square}")


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    for name in ("capture", "solve"):
        s = sp.add_parser(name)
        s.add_argument("--cols", type=int, default=9, help="inner corners")
        s.add_argument("--rows", type=int, default=6)
        s.add_argument("--square", type=float, required=True, help="mm, measured on the print")
        if name == "capture":
            s.add_argument("--monitor", required=True, help="Windows monitor index, or adb[:ip:port]")
            s.add_argument("--exposure", type=int, default=1600)
            s.add_argument("--gain", type=int, default=256)
            s.add_argument("--settle", type=float, default=0.3)
            s.add_argument("--out")
        else:
            s.add_argument("dir")
    a = ap.parse_args()
    if a.cmd == "capture":
        capture_loop(a)
    else:
        solve(a.dir, a.cols, a.rows, a.square)


if __name__ == "__main__":
    sys.exit(main())
