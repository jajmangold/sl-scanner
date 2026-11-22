"""Decoded scan + calibration -> point cloud in mm (camera frame).

usage: python host/triangulate.py scans/<dir> --calib scans/calib-<stamp>/calib.npz
         [--step 2] [--max-err 1.0] [--plane]
writes <dir>/cloud.ply. --plane fits a plane and prints flatness (for checking
a calibration on a flat target).
"""
import argparse
import os

import cv2
import numpy as np


def load_calib(path):
    z = np.load(path)
    return {k: z[k] for k in z.files}


def triangulate(px, py, mask, cal, step=1, max_err=1.0):
    """Returns X (N,3) mm in the camera frame, (v,u) camera pixel indices, reproj err."""
    m = np.zeros_like(mask)
    m[::step, ::step] = mask[::step, ::step]
    v, u = np.nonzero(m)
    cam = np.stack([u, v], 1).astype(np.float64).reshape(-1, 1, 2)
    prj = np.stack([px[v, u], py[v, u]], 1).astype(np.float64).reshape(-1, 1, 2)
    crit = (cv2.TERM_CRITERIA_COUNT | cv2.TERM_CRITERIA_EPS, 40, 1e-10)
    nc = cv2.undistortPointsIter(cam, cal["Kc"], cal["dc"], None, None, crit).reshape(-1, 2)
    npj = cv2.undistortPointsIter(prj, cal["Kp"], cal["dp"], None, None, crit).reshape(-1, 2)
    P1 = np.hstack([np.eye(3), np.zeros((3, 1))])
    P2 = np.hstack([cal["R"], cal["T"].reshape(3, 1)])
    Xh = cv2.triangulatePoints(P1, P2, nc.T, npj.T)
    X = (Xh[:3] / Xh[3]).T
    # reprojection error, projector side (camera side is ~0 by construction for DLT here)
    rv, _ = cv2.Rodrigues(cal["R"])
    rp, _ = cv2.projectPoints(X, rv, cal["T"], cal["Kp"], cal["dp"])
    rc, _ = cv2.projectPoints(X, np.zeros(3), np.zeros(3), cal["Kc"], cal["dc"])
    err = np.maximum(np.linalg.norm(rp.reshape(-1, 2) - prj.reshape(-1, 2), axis=1),
                     np.linalg.norm(rc.reshape(-1, 2) - cam.reshape(-1, 2), axis=1))
    keep = (X[:, 2] > 0) & (err < max_err)
    return X[keep], (v[keep], u[keep]), err[keep]


def fit_plane(X):
    c = X.mean(0)
    n = np.linalg.svd(X - c, full_matrices=False)[2][2]
    return c, n, (X - c) @ n


def write_ply(path, X, col=None):
    with open(path, "w") as f:
        f.write(f"ply\nformat ascii 1.0\nelement vertex {len(X)}\n"
                "property float x\nproperty float y\nproperty float z\n")
        if col is not None:
            f.write("property uchar red\nproperty uchar green\nproperty uchar blue\n")
        f.write("end_header\n")
        if col is None:
            np.savetxt(f, X, fmt="%.4f")
        else:
            np.savetxt(f, np.hstack([X, col]), fmt="%.4f %.4f %.4f %d %d %d")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--calib", required=True)
    ap.add_argument("--step", type=int, default=2)
    ap.add_argument("--max-err", type=float, default=1.0, help="px, reprojection")
    ap.add_argument("--plane", action="store_true")
    a = ap.parse_args()
    z = np.load(os.path.join(a.dir, "decoded.npz"))
    cal = load_calib(a.calib)
    X, (v, u), err = triangulate(z["px"], z["py"], z["mask"], cal, a.step, a.max_err)
    print(f"{len(X)} points, reproj median {np.median(err):.3f} px, "
          f"z {np.percentile(X[:, 2], 1):.1f}..{np.percentile(X[:, 2], 99):.1f} mm")
    col = None
    wp = os.path.join(a.dir, "white.npy")
    if os.path.exists(wp):
        from calibrate import gray8
        g = gray8(np.load(wp))[v, u]
        col = np.stack([g, g, g], 1)
    write_ply(os.path.join(a.dir, "cloud.ply"), X, col)
    if a.plane:
        _, n, d = fit_plane(X)
        print(f"plane fit: rms {np.sqrt((d ** 2).mean()) * 1000:.1f} um, "
              f"p1..p99 {np.percentile(d, 1) * 1000:.0f}..{np.percentile(d, 99) * 1000:.0f} um")
    print("wrote", os.path.join(a.dir, "cloud.ply"))


if __name__ == "__main__":
    main()
