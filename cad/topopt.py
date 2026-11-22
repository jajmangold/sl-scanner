# -*- coding: utf-8 -*-
"""Topology optimisation of the projector clamp. Host Python (numpy/scipy), not FreeCAD.

    python topopt.py [--vf 0.35] [--h 3.0] [--iters 80]

Method: SIMP (p=3), 8-node hex FE on a voxel grid of the clamp, density filter, OC update.
- EXTRUSION constraint: one design variable per vertical (x, y) column of the floor + cradles.
  Material only leaves in full-height columns -> every wall is vertical -> prints with no supports.
- Passive solid columns: side plate, base seat, camera pad, strips over the 2020 arm + cross bar.
- Projector = RIGID body (RBE2) tied to every clamp node it touches. The optimiser decides which
  ribs carry it. Load cases: gravity at THETA=0 (head frame -Z) and THETA=90 (head frame -X).
- Supports: floor underside over the 2020 bars, fixed (bolted).
- Objective: sum of compliances of both cases at a volume fraction of the DESIGN columns.

Writes clamp_topo.json (2-D solid region as nested polygons, mm, head frame) that build.py
extrudes and intersects with the solid clamp. Reports material saved and how far the projector
moves relative to the camera between THETA=0 and 90 (that motion is calibration error).
"""
import argparse
import json
import math
import os
import time

import numpy as np
import scipy.ndimage as ndi
import pyamg
import scipy.sparse as sp
from contourpy import contour_generator

import params as P

HERE = os.path.dirname(os.path.abspath(__file__))
E0 = 2000.0       # MPa  PETG, printed ~solid walls. ASSUMED
NU = 0.35
EMIN = 1e-6 * E0
G = 9.81


# ------------------------------------------------------------------ geometry (head frame)
def geometry():
    g = {}
    cz = P.PART_CZ
    g["cz"] = cz
    g["R"] = P.PROJ_DIA / 2
    g["xc"] = P.WD + P.PROJ_L / 2
    g["axis_y"] = -P.PROJ_LENS_DZ
    g["yb"] = g["axis_y"] - P.PROJ_AXIS_H
    g["rb"] = P.PROJ_BASE_D / 2
    g["rl"] = g["rb"] + P.CLAMP_LIP
    g["ftop"] = cz - P.PROJ_HALF - 1.0
    g["zf0"] = g["ftop"] - P.SADDLE_T
    g["ys0"] = g["yb"] - P.CLAMP_T
    g["x0"], g["x1"] = P.WD + 5, P.WD + P.PROJ_L - 5
    g["y1"] = P.BASELINE + 22
    g["z1"] = cz + g["rb"] + 8
    bl = P.CAM_STACK_L - P.CAM_PCB[2]
    g["bx0"] = P.WD + P.CAM_SETBACK + bl - 2
    return g


def in_teardrop(x, z, cx, cz, d):
    r = d / 2
    dx, dz = x - cx, z - cz
    circ = dx * dx + dz * dz < r * r
    kite = (np.abs(dx) <= dz) & (np.abs(dx) + dz < r * math.sqrt(2))   # centre, 45 deg tangents, apex
    return circ | kite


def voxelise(g, h):
    nx = max(1, round((g["x1"] - g["x0"]) / h))
    ny = max(1, round((g["y1"] - g["ys0"]) / h))
    nz = max(1, round((g["z1"] - g["zf0"]) / h))
    hx, hy, hz = (g["x1"] - g["x0"]) / nx, (g["y1"] - g["ys0"]) / ny, (g["z1"] - g["zf0"]) / nz
    xs = g["x0"] + (np.arange(nx) + 0.5) * hx
    ys = g["ys0"] + (np.arange(ny) + 0.5) * hy
    zs = g["zf0"] + (np.arange(nz) + 0.5) * hz
    X, Y, Z = np.meshgrid(xs, ys, zs, indexing="ij")
    cz, R, xc, ay, yb, rb, rl = g["cz"], g["R"], g["xc"], g["axis_y"], g["yb"], g["rb"], g["rl"]
    ftop = g["ftop"]

    floor = Z < ftop
    side = (np.abs(X - xc) < rb + 8) & (Y < yb) & (Z >= ftop)
    seat = (np.abs(X - xc) < rl) & (Y >= yb) & (Y < yb + P.PROJ_BASE_H - 5) & (Z >= ftop) & (Z < cz + rl)
    seat &= ~in_teardrop(X, Z, xc, cz, P.PROJ_BASE_D + 0.4)
    cyl_r = np.hypot(Y - ay, Z - cz)
    xa, xb = xc - P.PROJ_YOKE_W / 2 - 2, xc + P.PROJ_YOKE_W / 2 + 2
    cradle = (((X < xa) | (X > xb)) & (np.abs(Y - ay) < R + 6) & (Z >= ftop) & (Z < cz - R / 3)
              & (cyl_r > R + 0.2))
    clamp = floor | side | seat | cradle

    proj = ((X > P.WD) & (X < P.WD + P.PROJ_L) & (cyl_r < R + 0.2)) | \
           ((Y >= yb) & (Y < yb + P.PROJ_BASE_H) & (np.hypot(X - xc, Z - cz) < rb + 0.2))
    proj &= ~clamp

    # footprints (cell overlaps the rectangle) of the passive columns
    xe0, ye0 = g["x0"] + np.arange(nx) * hx, g["ys0"] + np.arange(ny) * hy
    XE, YE = np.meshgrid(xe0, ye0, indexing="ij")

    def foot(xa_, xb_, ya_, yb_):
        return (XE < xb_ - 1e-6) & (XE + hx > xa_ + 1e-6) & (YE < yb_ - 1e-6) & (YE + hy > ya_ + 1e-6)

    c, e = xc, P.EXT
    bars = foot(c - e / 2, c + e / 2, P.ARM_Y - e / 2, g["y1"]) | \
        foot(g["x0"], c - e / 2, P.ARM_Y - e / 2, P.ARM_Y + e / 2)
    campad = foot(g["bx0"], g["bx0"] + 18, P.BASELINE - 12, P.BASELINE + 12)
    passive = foot(xc - rb - 8, xc + rb + 8, g["ys0"], yb) | \
        foot(xc - rl, xc + rl, yb, yb + P.PROJ_BASE_H - 5) | campad | bars
    return dict(nx=nx, ny=ny, nz=nz, hx=hx, hy=hy, hz=hz, xs=xs, ys=ys, zs=zs,
                clamp=clamp, proj=proj, passive=passive, bars=bars, campad=campad,
                nfloor=int((zs < ftop).sum()))


# ------------------------------------------------------------------ FE
def hex_k(hx, hy, hz):
    D = E0 / ((1 + NU) * (1 - 2 * NU)) * np.array([
        [1 - NU, NU, NU, 0, 0, 0], [NU, 1 - NU, NU, 0, 0, 0], [NU, NU, 1 - NU, 0, 0, 0],
        [0, 0, 0, (1 - 2 * NU) / 2, 0, 0], [0, 0, 0, 0, (1 - 2 * NU) / 2, 0],
        [0, 0, 0, 0, 0, (1 - 2 * NU) / 2]]) / E0      # unit E
    s = np.array([[-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1],
                  [-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1]], float)
    gp = np.array([-1, 1]) / math.sqrt(3)
    K = np.zeros((24, 24))
    J = np.diag([hx / 2, hy / 2, hz / 2])
    Ji = np.linalg.inv(J)
    for a in gp:
        for b in gp:
            for c in gp:
                dN = np.array([s[:, 0] * (1 + s[:, 1] * b) * (1 + s[:, 2] * c),
                               s[:, 1] * (1 + s[:, 0] * a) * (1 + s[:, 2] * c),
                               s[:, 2] * (1 + s[:, 0] * a) * (1 + s[:, 1] * b)]) / 8
                dX = Ji @ dN
                B = np.zeros((6, 24))
                for n in range(8):
                    B[0, 3 * n] = dX[0, n]
                    B[1, 3 * n + 1] = dX[1, n]
                    B[2, 3 * n + 2] = dX[2, n]
                    B[3, 3 * n], B[3, 3 * n + 1] = dX[1, n], dX[0, n]
                    B[4, 3 * n + 1], B[4, 3 * n + 2] = dX[2, n], dX[1, n]
                    B[5, 3 * n], B[5, 3 * n + 2] = dX[2, n], dX[0, n]
                K += B.T @ D @ B * np.linalg.det(J)
    return K


class Model:
    def __init__(self, g, vx):
        self.g, self.vx = g, vx
        nx, ny, nz = vx["nx"], vx["ny"], vx["nz"]
        hx, hy, hz = vx["hx"], vx["hy"], vx["hz"]
        ei, ej, ek = np.nonzero(vx["clamp"])
        self.ne = len(ei)
        self.eij = (ei, ej, ek)
        off = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0],
                        [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]])
        gid = lambda i, j, k: i + (nx + 1) * (j + (ny + 1) * k)   # noqa: E731
        enodes_g = np.stack([gid(ei + o[0], ej + o[1], ek + o[2]) for o in off], 1)
        used, enodes = np.unique(enodes_g, return_inverse=True)
        enodes = enodes.reshape(-1, 8)
        self.nn = len(used)
        k_ = used // ((nx + 1) * (ny + 1))
        r = used % ((nx + 1) * (ny + 1))
        j_, i_ = r // (nx + 1), r % (nx + 1)
        self.xyz = np.stack([g["x0"] + i_ * hx, g["ys0"] + j_ * hy, g["zf0"] + k_ * hz], 1)
        self.edof = (3 * enodes[:, :, None] + np.arange(3)).reshape(-1, 24)
        self.iK = np.repeat(self.edof, 24, 1).ravel()
        self.jK = np.tile(self.edof, 24).ravel()
        self.k0 = hex_k(hx, hy, hz)

        # contact nodes: shared between a clamp cell and a projector cell
        pi, pj, pk = np.nonzero(vx["proj"])
        pn = np.unique(np.concatenate([gid(pi + o[0], pj + o[1], pk + o[2]) for o in off]))
        contact = np.isin(used, pn)
        # supports: underside nodes inside the bar footprints (node within a passive bar cell)
        bars = vx["bars"]
        sup = np.zeros(self.nn, bool)
        bot = k_ == 0
        for di in (0, 1):
            for dj in (0, 1):
                ii, jj = i_ - di, j_ - dj
                ok = (ii >= 0) & (ii < nx) & (jj >= 0) & (jj < ny)
                sup[bot & ok] |= bars[ii[bot & ok], jj[bot & ok]]
        contact &= ~sup
        self.contact = contact
        # camera load nodes: top of the floor inside the camera pad
        nf = vx["nfloor"]
        cam = np.zeros(self.nn, bool)
        top = k_ == nf
        for di in (0, 1):
            for dj in (0, 1):
                ii, jj = i_ - di, j_ - dj
                ok = (ii >= 0) & (ii < nx) & (jj >= 0) & (jj < ny) & top
                cam[ok] |= vx["campad"][ii[ok], jj[ok]]
        self.cam = np.nonzero(cam)[0]

        # RBE2: reduced dofs = free non-contact node dofs + 6 master dofs
        self.rm = np.array([g["xc"], g["axis_y"], g["cz"]])   # projector centre = master
        free_nodes = np.nonzero(~sup & ~contact)[0]
        nfree = 3 * len(free_nodes)
        rows, cols, vals = [], [], []
        fd = (3 * free_nodes[:, None] + np.arange(3)).ravel()
        rows.append(fd)
        cols.append(np.arange(nfree))
        vals.append(np.ones(nfree))
        cn = np.nonzero(contact)[0]
        d = self.xyz[cn] - self.rm
        m = nfree
        for comp in range(3):                     # translations
            rows.append(3 * cn + comp)
            cols.append(np.full(len(cn), m + comp))
            vals.append(np.ones(len(cn)))
        # u = um + w x d : ux += dz*wy - dy*wz ; uy += -dz*wx + dx*wz ; uz += dy*wx - dx*wy
        for (comp, wcomp, coef) in ((0, 1, d[:, 2]), (0, 2, -d[:, 1]), (1, 0, -d[:, 2]),
                                    (1, 2, d[:, 0]), (2, 0, d[:, 1]), (2, 1, -d[:, 0])):
            rows.append(3 * cn + comp)
            cols.append(np.full(len(cn), m + 3 + wcomp))
            vals.append(coef)
        self.nred = nfree + 6
        self.T = sp.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))),
                               shape=(3 * self.nn, self.nred))
        # loads (reduced): projector weight on the master, camera weight on its pad nodes
        self.F = []
        for gvec in (np.array([0, 0, -1.0]), np.array([-1.0, 0, 0])):   # THETA 0, 90
            f = np.zeros(3 * self.nn)
            fc = P.CAM_MASS * G * gvec / max(1, len(self.cam))
            for comp in range(3):
                f[3 * self.cam + comp] += fc[comp]
            fr = self.T.T @ f
            fr[m:m + 3] += P.PROJ_MASS * G * gvec
            self.F.append(fr)
        self.F = np.stack(self.F, 1)
        self.U0 = None
        # near-nullspace (rigid body modes) for the AMG
        Bn = np.zeros((3 * self.nn, 6))
        dx = self.xyz - self.rm
        for comp in range(3):
            Bn[comp::3, comp] = 1
        Bn[0::3, 4], Bn[0::3, 5] = dx[:, 2], -dx[:, 1]
        Bn[1::3, 3], Bn[1::3, 5] = -dx[:, 2], dx[:, 0]
        Bn[2::3, 3], Bn[2::3, 4] = dx[:, 1], -dx[:, 0]
        self.B = np.zeros((self.nred, 6))
        self.B[:nfree] = Bn[fd]
        self.B[m:m + 6] = np.eye(6)
        print(f"FE: {self.ne} elements, {self.nn} nodes, {self.nred} reduced dofs, "
              f"{contact.sum()} contact, {sup.sum()} support, {len(self.cam)} camera nodes")

    def solve(self, E):
        K = sp.csr_matrix((np.outer(E, self.k0.ravel()).ravel(), (self.iK, self.jK)),
                          shape=(3 * self.nn, 3 * self.nn))
        Kr = (self.T.T @ K @ self.T).tocsc()
        Kr = ((Kr + Kr.T) / 2).tocsr()
        ml = pyamg.smoothed_aggregation_solver(Kr, B=self.B, max_coarse=500)
        M = ml.aspreconditioner(cycle="V")
        U = np.zeros_like(self.F) if self.U0 is None else self.U0.copy()
        for c in range(self.F.shape[1]):
            res = []
            U[:, c] = pyamg.krylov.cg(Kr, self.F[:, c], x0=U[:, c], tol=1e-9, M=M, maxiter=2000,
                                      residuals=res)[0]
            self.its = len(res)
        self.U0 = U
        return U, self.T @ U

    def ce(self, Ufull):
        """per-element u^T k0 u, summed over load cases"""
        out = np.zeros(self.ne)
        for c in range(Ufull.shape[1]):
            ue = Ufull[:, c][self.edof]
            out += np.einsum("ij,jk,ik->i", ue, self.k0, ue)
        return out

    def metrics(self, Ur, Uf):
        """projector rigid motion, camera pad motion, and the camera-relative-to-projector
        motion change between THETA=0 and 90 (what the calibration sees)."""
        m = self.nred - 6
        rel = []
        out = {}
        for c, name in enumerate(("theta0", "theta90")):
            um, w = Ur[m:m + 3, c], Ur[m + 3:m + 6, c]
            cam = Uf.reshape(-1, 3, Uf.shape[1])[self.cam, :, c]
            rc = self.xyz[self.cam].mean(0)
            rig = um + np.cross(w, rc - self.rm)
            r = cam.mean(0) - rig
            rel.append(r)
            out[name] = dict(proj_um=float(np.linalg.norm(um) * 1e3),
                             proj_arcsec=float(np.linalg.norm(w) * 206265),
                             cam_um=float(np.linalg.norm(cam.mean(0)) * 1e3),
                             cam_rel_proj_um=float(np.linalg.norm(r) * 1e3))
        out["cam_rel_change_0_to_90_um"] = float(np.linalg.norm(rel[0] - rel[1]) * 1e3)
        dw = Ur[m + 3:m + 6, 0] - Ur[m + 3:m + 6, 1]
        out["proj_tilt_change_0_to_90_arcsec"] = float(np.linalg.norm(dw) * 206265)
        return out


# ------------------------------------------------------------------ optimise
def optimise(a):
    g = geometry()
    vx = voxelise(g, a.h)
    mdl = Model(g, vx)
    nx, ny = vx["nx"], vx["ny"]
    ei, ej, _ = mdl.eij
    col_of = ei * ny + ej                               # column id per element
    passive_col = vx["passive"].ravel()
    design_cols = np.nonzero(~passive_col & np.bincount(col_of, minlength=nx * ny).astype(bool))[0]
    dindex = -np.ones(nx * ny, int)
    dindex[design_cols] = np.arange(len(design_cols))
    edes = dindex[col_of]                               # design var per element, -1 = passive
    nd = len(design_cols)
    ncell = np.bincount(edes[edes >= 0], minlength=nd).astype(float)   # cells per column

    # 2-D density filter over design columns
    ci, cj = design_cols // ny, design_cols % ny
    rmin = a.rmin / ((vx["hx"] + vx["hy"]) / 2)
    rows, cols, vals = [], [], []
    lut = {(i, j): k for k, (i, j) in enumerate(zip(ci, cj))}
    rr = int(math.ceil(rmin))
    for k, (i, j) in enumerate(zip(ci, cj)):
        for di in range(-rr, rr + 1):
            for dj in range(-rr, rr + 1):
                q = lut.get((i + di, j + dj))
                if q is not None:
                    w = rmin - math.hypot(di, dj)
                    if w > 0:
                        rows.append(k)
                        cols.append(q)
                        vals.append(w)
    H = sp.csr_matrix((vals, (rows, cols)), shape=(nd, nd))
    Hs = np.asarray(H.sum(1)).ravel()

    def densities(xt):
        rho = np.ones(mdl.ne)
        rho[edes >= 0] = xt[edes[edes >= 0]]
        return rho

    # baseline: everything solid
    t0 = time.time()
    Ur, Uf = mdl.solve(np.full(mdl.ne, E0 / E0) * E0)
    c_solid = float((mdl.F * Ur).sum())
    m_solid = mdl.metrics(Ur, Uf)
    print(f"solid: compliance {c_solid:.4g} N.mm  ({time.time() - t0:.1f} s per solve)")

    x = np.full(nd, a.vf)
    vtot = (ncell).sum()
    hist = []
    for it in range(a.iters):
        xt = (H @ x) / Hs
        rho = densities(xt)
        E = EMIN + rho ** 3 * (E0 - EMIN)
        Ur, Uf = mdl.solve(E)
        c = float((mdl.F * Ur).sum())
        dce = -3 * rho ** 2 * (E0 - EMIN) * mdl.ce(Uf)
        dc_col = np.bincount(edes[edes >= 0], weights=dce[edes >= 0], minlength=nd)
        dc = H.T @ (dc_col / Hs)
        dv = H.T @ (ncell / Hs)
        l1, l2, move = 0.0, 1e12, 0.2
        while (l2 - l1) / (l1 + l2 + 1e-30) > 1e-6:
            lm = (l1 + l2) / 2
            xn = np.clip(x * np.sqrt(np.maximum(-dc, 1e-30) / (dv * lm)),
                         np.maximum(0, x - move), np.minimum(1, x + move))
            if ((H @ xn) / Hs * ncell).sum() > a.vf * vtot:
                l1 = lm
            else:
                l2 = lm
        ch = float(np.abs(xn - x).max())
        x = xn
        hist.append(c)
        print(f"  it {it:3d}  c/c_solid {c / c_solid:6.3f}  vol {((H @ x) / Hs * ncell).sum() / vtot:.3f}  change {ch:.3f}")
        if it > 20 and ch < 0.01:
            break

    # threshold, drop islands not tied to a passive column, re-evaluate binary design
    xt = (H @ x) / Hs
    keep = np.zeros(nx * ny, bool)
    keep[passive_col] = True
    keep[design_cols[xt > 0.5]] = True
    keep &= np.bincount(col_of, minlength=nx * ny).astype(bool)
    lab, nlab = ndi.label(keep.reshape(nx, ny))
    good = np.unique(lab[vx["passive"] & (lab > 0)])
    keep2d = np.isin(lab, good)
    xb = keep2d.ravel()[design_cols].astype(float)
    Ur, Uf = mdl.solve(EMIN + densities(xb) * (E0 - EMIN))
    c_bin = float((mdl.F * Ur).sum())
    m_bin = mdl.metrics(Ur, Uf)
    cells_solid = mdl.ne
    cells_bin = int((densities(xb) > 0.5).sum())
    return g, vx, keep2d, dict(
        vf=a.vf, h=a.h, rmin=a.rmin, E_MPa=E0, iters=len(hist),
        clamp_volume_kept=cells_bin / cells_solid,
        design_volume_kept=float((xb * ncell).sum() / vtot),
        compliance_ratio=c_bin / c_solid, solid=m_solid, optimised=m_bin)


def polygons(g, vx, keep2d):
    """Smoothed outline of the kept columns -> closed polygons with nesting depth."""
    nx, ny, hx, hy = vx["nx"], vx["ny"], vx["hx"], vx["hy"]
    f = np.zeros((nx + 2, ny + 2))
    f[1:-1, 1:-1] = keep2d
    f = ndi.gaussian_filter(f, 0.6)
    f[1:-1, 1:-1][vx["passive"]] = 1.0          # passive outlines stay exact-ish
    xs = g["x0"] + (np.arange(-1, nx + 1) + 0.5) * hx
    ys = g["ys0"] + (np.arange(-1, ny + 1) + 0.5) * hy
    lines = contour_generator(xs, ys, f.T).lines(0.5)
    polys = [ln[:-1] if np.allclose(ln[0], ln[-1]) else ln for ln in lines if len(ln) >= 4]

    def inside(pt, poly):
        x, y = pt
        px, py = poly[:, 0], poly[:, 1]
        qx, qy = np.roll(px, -1), np.roll(py, -1)
        c = ((py > y) != (qy > y)) & (x < (qx - px) * (y - py) / (qy - py + 1e-300) + px)
        return bool(c.sum() % 2)

    out = []
    for i, p in enumerate(polys):
        depth = sum(inside(p[0], q) for j, q in enumerate(polys) if j != i)
        out.append(dict(depth=depth, pts=np.round(p, 3).tolist()))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vf", type=float, default=0.35, help="volume fraction kept, of the DESIGN columns")
    ap.add_argument("--h", type=float, default=3.0, help="voxel size, mm")
    ap.add_argument("--rmin", type=float, default=7.0, help="filter radius, mm (~min wall)")
    ap.add_argument("--iters", type=int, default=80)
    ap.add_argument("--out", default=os.path.join(HERE, "clamp_topo.json"))
    a = ap.parse_args()
    g, vx, keep2d, rep = optimise(a)
    rep["polygons"] = polygons(g, vx, keep2d)
    rep["z"] = [g["zf0"], g["z1"]]
    json.dump(rep, open(a.out, "w"), indent=1)
    show = {k: v for k, v in rep.items() if k != "polygons"}
    print(json.dumps(show, indent=1))
    print("wrote", a.out, len(rep["polygons"]), "polygons")


if __name__ == "__main__":
    main()
