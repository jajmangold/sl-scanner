# -*- coding: utf-8 -*-
"""Topology optimisation of printed parts: the projector CLAMP and the arm HUB.
Host Python (numpy/scipy/pyamg/contourpy), not FreeCAD.

    python topopt.py --part clamp [--vf 0.25]     (~20 min)
    python topopt.py --part hub   [--vf 0.25]     (needs hub_loads.json from build.py)
    python topopt.py --part hub --solid-only      (just the solid part's stiffness)

Hub: same method, columns along Y (it prints plate-down). Fixed at the flange, rigid tie to
the tube channel, loads = mass + CG of everything it carries, THETA 0/45/90.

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


def node_touch(M):
    """cell mask (nx,ny,nz) -> node mask (nx+1,ny+1,nz+1): node is a corner of a True cell"""
    nx, ny, nz = M.shape
    out = np.zeros((nx + 1, ny + 1, nz + 1), bool)
    for a in (0, 1):
        for b in (0, 1):
            for c in (0, 1):
                out[a:a + nx, b:b + ny, c:c + nz] |= M
    return out


class Model:
    """Hex-voxel FE with one RBE2 rigid body (6 master dofs) tied to `tie` nodes.
    pb: origin, h, n, solid, tie(model), sup(model), master, loads(model) -> reduced F columns."""

    def __init__(self, pb):
        (x0, y0, z0), (hx, hy, hz), (nx, ny, nz) = pb["origin"], pb["h"], pb["n"]
        ei, ej, ek = np.nonzero(pb["solid"])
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
        self.ijk = (i_, j_, k_)
        self.xyz = np.stack([x0 + i_ * hx, y0 + j_ * hy, z0 + k_ * hz], 1)
        self.edof = (3 * enodes[:, :, None] + np.arange(3)).reshape(-1, 24)
        self.iK = np.repeat(self.edof, 24, 1).ravel()
        self.jK = np.tile(self.edof, 24).ravel()
        self.k0 = hex_k(hx, hy, hz)

        sup = pb["sup"](self)
        tie = pb["tie"](self) & ~sup
        self.rm = np.asarray(pb["master"], float)
        free_nodes = np.nonzero(~sup & ~tie)[0]
        nfree = 3 * len(free_nodes)
        rows, cols, vals = [], [], []
        fd = (3 * free_nodes[:, None] + np.arange(3)).ravel()
        rows.append(fd)
        cols.append(np.arange(nfree))
        vals.append(np.ones(nfree))
        cn = np.nonzero(tie)[0]
        d = self.xyz[cn] - self.rm
        m = self.m = nfree
        for comp in range(3):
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
        self.F = np.stack(pb["loads"](self), 1)
        self.U0 = None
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
              f"{tie.sum()} tied, {sup.sum()} supported")

    def node_mask(self, M):
        i_, j_, k_ = self.ijk
        return node_touch(M)[i_, j_, k_]

    def reduced(self, f_nodal=None, F=(0, 0, 0), M=(0, 0, 0)):
        fr = np.zeros(self.nred) if f_nodal is None else self.T.T @ f_nodal
        fr[self.m:self.m + 3] += F
        fr[self.m + 3:self.m + 6] += M
        return fr

    def solve(self, E):
        K = sp.csr_matrix((np.outer(E, self.k0.ravel()).ravel(), (self.iK, self.jK)),
                          shape=(3 * self.nn, 3 * self.nn))
        Kr = (self.T.T @ K @ self.T).tocsc()
        Kr = ((Kr + Kr.T) / 2).tocsr()
        ml = pyamg.smoothed_aggregation_solver(Kr, B=self.B, max_coarse=500)
        Mp = ml.aspreconditioner(cycle="V")
        U = np.zeros_like(self.F) if self.U0 is None else self.U0.copy()
        for c in range(self.F.shape[1]):
            U[:, c] = pyamg.krylov.cg(Kr, self.F[:, c], x0=U[:, c], tol=1e-9, M=Mp, maxiter=2000)[0]
        self.U0 = U
        return U, self.T @ U

    def ce(self, Ufull):
        """per-element u^T k0 u, summed over load cases"""
        out = np.zeros(self.ne)
        for c in range(Ufull.shape[1]):
            ue = Ufull[:, c][self.edof]
            out += np.einsum("ij,jk,ik->i", ue, self.k0, ue)
        return out

    def master_motion(self, Ur, c):
        return Ur[self.m:self.m + 3, c], Ur[self.m + 3:self.m + 6, c]


# ------------------------------------------------------------------ problems
def gvec(theta):
    """gravity direction in the head frame at arm angle THETA"""
    t = math.radians(theta)
    return np.array([-math.sin(t), 0.0, -math.cos(t)])


def clamp_problem(h):
    g = geometry()
    vx = voxelise(g, h)
    nx, ny, nz = vx["nx"], vx["ny"], vx["nz"]
    bars3 = np.zeros((nx, ny, nz), bool)
    bars3[:, :, 0] = vx["bars"]
    nf = vx["nfloor"]
    pad3 = np.zeros((nx, ny, nz), bool)
    pad3[:, :, nf - 1] = vx["campad"]

    def sup(mdl):
        return mdl.node_mask(bars3) & (mdl.ijk[2] == 0)

    def tie(mdl):
        return mdl.node_mask(vx["proj"])

    def loads(mdl):
        cam = np.nonzero(mdl.node_mask(pad3) & (mdl.ijk[2] == nf))[0]
        mdl.cam = cam
        out = []
        for th in (0, 90):
            f = np.zeros(3 * mdl.nn)
            fc = P.CAM_MASS * G * gvec(th) / max(1, len(cam))
            for comp in range(3):
                f[3 * cam + comp] += fc[comp]
            out.append(mdl.reduced(f, F=P.PROJ_MASS * G * gvec(th)))
        return out

    def metrics(mdl, Ur, Uf):
        """projector rigid motion, camera pad motion, camera-relative-to-projector change 0->90"""
        rel, out = [], {}
        for c, name in enumerate(("theta0", "theta90")):
            um, w = mdl.master_motion(Ur, c)
            cam = Uf.reshape(-1, 3, Uf.shape[1])[mdl.cam, :, c]
            rc = mdl.xyz[mdl.cam].mean(0)
            r = cam.mean(0) - (um + np.cross(w, rc - mdl.rm))
            rel.append(r)
            out[name] = dict(proj_um=float(np.linalg.norm(um) * 1e3),
                             proj_arcsec=float(np.linalg.norm(w) * 206265),
                             cam_um=float(np.linalg.norm(cam.mean(0)) * 1e3),
                             cam_rel_proj_um=float(np.linalg.norm(r) * 1e3))
        out["cam_rel_change_0_to_90_um"] = float(np.linalg.norm(rel[0] - rel[1]) * 1e3)
        dw = mdl.master_motion(Ur, 0)[1] - mdl.master_motion(Ur, 1)[1]
        out["proj_tilt_change_0_to_90_arcsec"] = float(np.linalg.norm(dw) * 206265)
        return out

    return dict(origin=(g["x0"], g["ys0"], g["zf0"]), h=(vx["hx"], vx["hy"], vx["hz"]),
                n=(nx, ny, nz), solid=vx["clamp"], sup=sup, tie=tie, loads=loads, metrics=metrics,
                master=(g["xc"], g["axis_y"], g["cz"]), col_axis=2, passive2d=vx["passive"],
                extrude=[g["zf0"], g["z1"]], out="clamp_topo.json")


def hub_problem(h):
    """Hub plate (XZ, HUB_T along Y), printed plate-down -> columns along Y.
    Hub = block HUB_DEPTH deep with the arm tube in a channel through it.
    Fixed: flange footprint on the -Y face (flange + pulley + shaft + belt are stiff).
    Rigid tie: the channel wall (EMT is steel); everything else on the arm hangs off it.
    Loads from hub_loads.json (build.py writes it): mass + CG of every moving part but the hub."""
    L = json.load(open(os.path.join(HERE, "hub_loads.json")))
    e, cz = P.EXT, P.PART_CZ
    fl = P.pitch_d(P.ARM_TEETH) + 4
    bar_z0 = cz - P.ARM_DROP
    y_hub0 = P.ARM_Y - e / 2 - P.HUB_T
    to = P.EMT_OD / 2
    ty, tz = P.ARM_Y - e / 2 + to + 0.05, bar_z0 + e - to - 0.05      # arm tube axis
    rc = (P.EMT_OD + 0.3) / 2
    x0, x1, z0, z1 = -40.0, fl / 2 + 2, bar_z0 - P.HUB_BELOW, cz + fl / 2 + 2
    nx, ny, nz = round((x1 - x0) / h), round(P.HUB_DEPTH / h), round((z1 - z0) / h)
    hx, hy, hz = (x1 - x0) / nx, P.HUB_DEPTH / ny, (z1 - z0) / nz
    xe, ze = x0 + np.arange(nx) * hx, z0 + np.arange(nz) * hz
    XE, ZE = np.meshgrid(xe, ze, indexing="ij")
    qx = np.clip(0, XE, XE + hx)              # nearest point of each cell to the shaft axis
    qz = np.clip(cz, ZE, ZE + hz)
    flange = np.hypot(qx, qz - cz) < fl / 2 + 0.5
    band = (ZE < tz + rc + 5) & (ZE + hz > tz - rc - 5)      # tube clamp walls stay
    passive = flange | band
    yc = y_hub0 + (np.arange(ny) + 0.5) * hy
    zc = z0 + (np.arange(nz) + 0.5) * hz
    _, YC, ZC = np.meshgrid(np.zeros(nx), yc, zc, indexing="ij")
    dy, dz = YC - ty, ZC - tz
    chan = (np.hypot(dy, dz) < rc) | ((-dy >= np.abs(dz)) & (-dy + np.abs(dz) < rc * math.sqrt(2)))
    solid = ~chan
    master = (float((x0 + x1) / 2), ty, tz)

    def sup(mdl):
        x, z = mdl.xyz[:, 0], mdl.xyz[:, 2]
        return (mdl.ijk[1] == 0) & (np.hypot(x, z - cz) <= fl / 2)

    def tie(mdl):
        return mdl.node_mask(chan)

    thetas = (0, 45, 90)

    def loads(mdl):
        com = np.array(L["com"])
        out = []
        for th in thetas:
            F = L["mass_kg"] * G * gvec(th)
            out.append(mdl.reduced(F=F, M=np.cross(com - mdl.rm, F)))
        return out

    def metrics(mdl, Ur, Uf):
        out = {}
        for c, th in enumerate(thetas):
            um, w = mdl.master_motion(Ur, c)
            out[f"theta{th}"] = dict(arm_root_um=float(np.linalg.norm(um) * 1e3),
                                     arm_root_urad=float(np.linalg.norm(w) * 1e6))
        dw = mdl.master_motion(Ur, 0)[1] - mdl.master_motion(Ur, 2)[1]
        out["arm_root_rot_change_0_to_90_urad"] = float(np.linalg.norm(dw) * 1e6)
        out["at_part_edge_um"] = float(np.linalg.norm(dw) * (P.WD + P.PART_D / 2) * 1e3)
        return out

    y_pul0 = y_hub0 - P.AXIAL_GAP - P.PULLEY_W
    return dict(origin=(x0, y_hub0, z0), h=(hx, hy, hz), n=(nx, ny, nz), solid=solid, sup=sup,
                tie=tie, loads=loads, metrics=metrics, master=master, col_axis=1,
                passive2d=passive, extrude=[y_pul0, y_hub0 + P.HUB_DEPTH], out="hub_topo.json")


# ------------------------------------------------------------------ optimise
def optimise(pb, a):
    mdl = Model(pb)
    ax = pb["col_axis"]
    n = pb["n"]
    pl = [d for d in range(3) if d != ax]               # the two in-plane axes
    na, nb = n[pl[0]], n[pl[1]]
    e3 = mdl.eij
    col_of = e3[pl[0]] * nb + e3[pl[1]]
    has = np.bincount(col_of, minlength=na * nb).astype(bool)
    passive_col = pb["passive2d"].ravel()
    design_cols = np.nonzero(~passive_col & has)[0]
    dindex = -np.ones(na * nb, int)
    dindex[design_cols] = np.arange(len(design_cols))
    edes = dindex[col_of]
    nd = len(design_cols)
    ncell = np.bincount(edes[edes >= 0], minlength=nd).astype(float)

    ci, cj = design_cols // nb, design_cols % nb
    ha, hb = pb["h"][pl[0]], pb["h"][pl[1]]
    rows, cols, vals = [], [], []
    lut = {(i, j): k for k, (i, j) in enumerate(zip(ci, cj))}
    ra, rb_ = int(math.ceil(a.rmin / ha)), int(math.ceil(a.rmin / hb))
    for k, (i, j) in enumerate(zip(ci, cj)):
        for di in range(-ra, ra + 1):
            for dj in range(-rb_, rb_ + 1):
                q = lut.get((i + di, j + dj))
                if q is not None:
                    w = a.rmin - math.hypot(di * ha, dj * hb)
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

    t0 = time.time()
    Ur, Uf = mdl.solve(np.full(mdl.ne, E0))
    c_solid = float((mdl.F * Ur).sum())
    m_solid = pb["metrics"](mdl, Ur, Uf)
    print(f"solid: compliance {c_solid:.4g} N.mm  ({time.time() - t0:.1f} s per solve)")
    print(json.dumps(m_solid))

    x = np.full(nd, a.vf)
    vtot = ncell.sum()
    it = 0
    for it in range(a.iters):
        xt = (H @ x) / Hs
        rho = densities(xt)
        Ur, Uf = mdl.solve(EMIN + rho ** 3 * (E0 - EMIN))
        c = float((mdl.F * Ur).sum())
        dce = -3 * rho ** 2 * (E0 - EMIN) * mdl.ce(Uf)
        dc = H.T @ (np.bincount(edes[edes >= 0], weights=dce[edes >= 0], minlength=nd) / Hs)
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
        print(f"  it {it:3d}  c/c_solid {c / c_solid:6.3f}  change {ch:.3f}")
        if it > 20 and ch < 0.01:
            break

    # threshold, drop islands not tied to a passive column, re-evaluate the binary design
    xt = (H @ x) / Hs
    keep = np.zeros(na * nb, bool)
    keep[passive_col] = True
    keep[design_cols[xt > 0.5]] = True
    keep &= has
    lab, _ = ndi.label(keep.reshape(na, nb))
    good = np.unique(lab[pb["passive2d"] & (lab > 0)])
    keep2d = np.isin(lab, good)
    xb = keep2d.ravel()[design_cols].astype(float)
    Ur, Uf = mdl.solve(EMIN + densities(xb) * (E0 - EMIN))
    c_bin = float((mdl.F * Ur).sum())
    return keep2d, dict(
        vf=a.vf, h=a.h, rmin=a.rmin, E_MPa=E0, iters=it + 1,
        part_volume_kept=float((densities(xb) > 0.5).sum() / mdl.ne),
        design_volume_kept=float((xb * ncell).sum() / vtot),
        compliance_ratio=c_bin / c_solid, solid=m_solid, optimised=pb["metrics"](mdl, Ur, Uf))


def polygons(pb, keep2d):
    """Smoothed outline of the kept columns in the plane normal to the column axis, as closed
    polygons with nesting depth (even = solid outline, odd = hole)."""
    ax = pb["col_axis"]
    pl = [d for d in range(3) if d != ax]
    na, nb = keep2d.shape
    ha, hb = pb["h"][pl[0]], pb["h"][pl[1]]
    oa, ob = pb["origin"][pl[0]], pb["origin"][pl[1]]
    f = np.zeros((na + 2, nb + 2))
    f[1:-1, 1:-1] = keep2d
    f = ndi.gaussian_filter(f, 0.6)
    f[1:-1, 1:-1][pb["passive2d"]] = 1.0
    xs = oa + (np.arange(-1, na + 1) + 0.5) * ha
    ys = ob + (np.arange(-1, nb + 1) + 0.5) * hb
    lines = contour_generator(xs, ys, f.T).lines(0.5)
    polys = [ln[:-1] if np.allclose(ln[0], ln[-1]) else ln for ln in lines if len(ln) >= 4]

    def inside(pt, poly):
        x, y = pt
        px, py = poly[:, 0], poly[:, 1]
        qx, qy = np.roll(px, -1), np.roll(py, -1)
        c = ((py > y) != (qy > y)) & (x < (qx - px) * (y - py) / (qy - py + 1e-300) + px)
        return bool(c.sum() % 2)

    return [dict(depth=sum(inside(p[0], q) for j, q in enumerate(polys) if j != i),
                 pts=np.round(p, 3).tolist()) for i, p in enumerate(polys)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", choices=("clamp", "hub"), default="clamp")
    ap.add_argument("--vf", type=float, default=0.25, help="volume fraction kept, of the DESIGN columns")
    ap.add_argument("--h", type=float, default=None, help="voxel size, mm (clamp 3, hub 2)")
    ap.add_argument("--rmin", type=float, default=7.0, help="filter radius, mm (~min wall)")
    ap.add_argument("--iters", type=int, default=60)
    ap.add_argument("--solid-only", action="store_true", help="just report the solid part")
    a = ap.parse_args()
    a.h = a.h or {"clamp": 3.0, "hub": 2.0}[a.part]
    pb = (clamp_problem if a.part == "clamp" else hub_problem)(a.h)
    if a.solid_only:
        mdl = Model(pb)
        Ur, Uf = mdl.solve(np.full(mdl.ne, E0))
        print("compliance", float((mdl.F * Ur).sum()))
        print(json.dumps(pb["metrics"](mdl, Ur, Uf), indent=1))
        return
    keep2d, rep = optimise(pb, a)
    rep["part"] = a.part
    rep["axis"] = "xyz"[pb["col_axis"]]
    rep["extrude"] = pb["extrude"]
    rep["polygons"] = polygons(pb, keep2d)
    out = os.path.join(HERE, pb["out"])
    json.dump(rep, open(out, "w"), indent=1)
    print(json.dumps({k: v for k, v in rep.items() if k != "polygons"}, indent=1))
    print("wrote", out, len(rep["polygons"]), "polygons")


if __name__ == "__main__":
    main()
