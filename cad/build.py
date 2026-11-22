# -*- coding: utf-8 -*-
"""Scanner rig: turntable + arc arm. Builds, CHECKS, then saves.

    freecadcmd build.py                 (arm drawn at 45 deg)
    set SL_THETA=10 && freecadcmd build.py

freecadcmd takes no arguments of its own - options come from the environment.
Refuses to save if any check fails. Writes report.txt next to this file.

Checks
  1. every part is ONE valid closed solid
  2. no unintended overlap inside the fixed set or inside the moving head
  3. arm sweep THETA_MIN..THETA_MAX: every moving part keeps CLEAR from every fixed part
  4. nothing blocks the projector light cone or the camera view cone, at any angle
  5. gravity torque on the arm motor, with margin
  7. arm stiffness: head roll change between THETA 0 and 90 at the part edge
  6. every printed part prints with NO supports (no down-facing surface past OVERHANG_MAX
     except the bed face) and fits the bed
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import FreeCAD as App  # noqa: E402
import Part  # noqa: E402
from FreeCAD import Vector as V  # noqa: E402

import MeshPart  # noqa: E402

import gt2  # noqa: E402
import params as P  # noqa: E402

PIVOT = V(0, 0, P.PART_CZ)
YAX = V(0, 1, 0)


# ---------------------------------------------------------------- primitives
def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def cyl(d, p0, axis, length):
    return Part.makeCylinder(d / 2, length, p0, axis)


def ring(od, idia, p0, axis, length):
    return cyl(od, p0, axis, length).cut(cyl(idia, p0, axis, length))


def pulley(teeth, width, bore):
    """GT2 pulley, axis +Z, from z=0 to z=width, centred on the origin."""
    wire, pd, ro = gt2.tooth_profile_wire(teeth, P.GT2_PITCH, P.PLD,
                                          P.GROOVE_R, P.TIP_R, P.GROOVE_H)
    s = Part.Face(wire).extrude(V(0, 0, width))
    return s.cut(cyl(bore, V(0, 0, -1), V(0, 0, 1), width + 2))


def z_to_y(s):
    """Rotate a +Z-axis part so its axis is +Y (about the origin)."""
    s = s.copy()
    s.rotate(V(0, 0, 0), V(1, 0, 0), -90)
    return s


def moved(s, v):
    s = s.copy()
    s.translate(v)
    return s


def teardrop_y(d, cx, cz, y0, length):
    """Hole along +Y, printed with Z up: circle + 45 deg roof, so its top needs no support."""
    r = d / 2
    k = r * math.sqrt(0.5)
    kite = Part.Face(Part.makePolygon([V(cx + k, y0, cz + k), V(cx, y0, cz + r * math.sqrt(2)),
                                       V(cx - k, y0, cz + k), V(cx, y0, cz), V(cx + k, y0, cz + k)]))
    return cyl(d, V(cx, y0, cz), YAX, length).fuse(kite.extrude(V(0, length, 0))).removeSplitter()


def teardrop_xz(d, cy, cz, x0, length):
    """Hole along +X for a part printed Z up: circle + 45 deg roof pointing +Z."""
    r = d / 2
    k = r * math.sqrt(0.5)
    kite = Part.Face(Part.makePolygon([V(x0, cy + k, cz + k), V(x0, cy, cz + r * math.sqrt(2)),
                                       V(x0, cy - k, cz + k), V(x0, cy, cz), V(x0, cy + k, cz + k)]))
    return cyl(d, V(x0, cy, cz), V(1, 0, 0), length).fuse(kite.extrude(V(length, 0, 0))).removeSplitter()


def teardrop_x(d, cy, cz, x0, length):
    """Hole along +X for a part printed with -Y up: circle + 45 deg roof pointing -Y."""
    r = d / 2
    k = r * math.sqrt(0.5)
    kite = Part.Face(Part.makePolygon([V(x0, cy - k, cz + k), V(x0, cy - r * math.sqrt(2), cz),
                                       V(x0, cy - k, cz - k), V(x0, cy, cz), V(x0, cy - k, cz + k)]))
    return cyl(d, V(x0, cy, cz), V(1, 0, 0), length).fuse(kite.extrude(V(length, 0, 0))).removeSplitter()


def pyramid(apex, corners):
    faces = [Part.Face(Part.makePolygon([apex, corners[i], corners[(i + 1) % 4], apex]))
             for i in range(4)]
    faces.append(Part.Face(Part.makePolygon(corners + [corners[0]])))
    return Part.Solid(Part.Shell(faces))


# ------------------------------------------------------------- the fixed set
def fixed_parts():
    f = {}
    e = P.EXT
    bz1 = P.BASE_Z                         # deck underside
    ry = P.BASE_RAIL_Y
    # base = 1/2" EMT. Rails along X, crosses along Y stacked ON the rails (tubes can't share a
    # level at a corner), deck on the crosses. Joints = printed clamps (not modelled).
    r, gp = P.EMT_OD / 2, 0.05
    zc2 = P.BASE_Z - r - gp               # cross tubes (+ outrigger), top = deck underside
    zr = zc2 - P.EMT_OD - gp              # rails under them
    for s in (-1, 1):
        f[f"base_rail_{'pn'[s > 0]}"] = cyl(P.EMT_OD, V(-P.BASE_X - r, s * ry, zr), V(1, 0, 0),
                                            2 * (P.BASE_X + r))
        f[f"base_cross_{'pn'[s > 0]}"] = cyl(P.EMT_OD, V(s * P.BASE_X, -ry - e / 2, zc2), YAX,
                                             2 * ry + e)
    f["deck"] = box(-P.BASE_X - r, P.BASE_X + r, -ry - e / 2, ry + e / 2, bz1, bz1 + 6)

    # turntable: plate + printed 100T rim + boss, spinning on two 608s in a housing
    rim_z0 = -P.TT_T - P.PULLEY_W - 1
    tt = cyl(P.TT_D, V(0, 0, -P.TT_T), V(0, 0, 1), P.TT_T)
    tt = tt.fuse(moved(pulley(P.TT_TEETH, P.PULLEY_W + 1, P.SHAFT_D), V(0, 0, rim_z0)))
    f["turntable"] = tt.removeSplitter()
    hz0 = bz1 + 6                                   # deck top
    # centre: KFL08 flat on a printed pedestal, boss sunk in a pocket on top
    kt = rim_z0 - 2                                 # KFL08 flange top
    ped_top = kt - P.KFL_FT
    ped = box(-P.KFL_L / 2 - 2, P.KFL_L / 2 + 2, -P.KFL_W / 2 - 2, P.KFL_W / 2 + 2, hz0, ped_top)
    rp, dp = (P.KFL_W + 0.4) / 2, P.KFL_T - P.KFL_FT + 0.2
    ped = ped.cut(cyl(2 * rp, V(0, 0, ped_top - dp), V(0, 0, 1), dp + 1))
    f["pedestal"] = ped.cut(cyl(P.SHAFT_D + 1, V(0, 0, hz0 - 1), V(0, 0, 1), ped_top - hz0 + 2))
    kfl = box(-P.KFL_L / 2, P.KFL_L / 2, -P.KFL_W / 2, P.KFL_W / 2, ped_top, kt)
    kfl = kfl.fuse(cyl(P.KFL_W, V(0, 0, ped_top + 0.01), V(0, 0, -1), P.KFL_T - P.KFL_FT))
    f["kfl08_tt"] = kfl.removeSplitter().cut(cyl(P.SHAFT_D, V(0, 0, hz0), V(0, 0, 1), 60))
    # rim: 3 skate bearings, axles radial, top of each 0.05 under the plate
    bo, bw = P.B608[1], P.B608[2]
    zax = -P.TT_T - 0.05 - bo / 2
    R = P.TT_ROLL_R
    for k, ang in enumerate(P.TT_ROLL_ANG):
        roller = cyl(bo, V(R - bw / 2, 0, zax), V(1, 0, 0), bw).cut(
            cyl(P.B608[0], V(R - bw, 0, zax), V(1, 0, 0), 2 * bw))
        c0, c1 = R - bw / 2 - 1 - 5, R + bw / 2 + 1 + 5      # cheeks 5 thick, 1 mm washer gap
        br = box(c0, c1, -12, 12, hz0, hz0 + 5)
        for a0, a1 in ((c0, c0 + 5), (c1 - 5, c1)):
            br = br.fuse(box(a0, a1, -10, 10, hz0 + 4.99, zax + 7))
        br = br.removeSplitter().cut(teardrop_xz(P.B608[0] + 0.2, 0, zax, c0 - 1, c1 - c0 + 2))
        for nm, sh in ((f"roller_bracket_{k}", br), (f"skate_608_{k}", roller)):
            sh = sh.copy()
            sh.rotate(V(0, 0, 0), V(0, 0, 1), ang)
            f[nm] = sh

    a = math.radians(P.TT_MOTOR_ANGLE)
    mx, my = P.TT_CD * math.cos(a), P.TT_CD * math.sin(a)
    sq, ln = P.NEMA17
    face_z = rim_z0 - 2
    f["tt_motor"] = box(mx - sq / 2, mx + sq / 2, my - sq / 2, my + sq / 2, face_z - ln, face_z)
    f["tt_motor_pulley"] = moved(pulley(P.TT_MOTOR_TEETH, P.PULLEY_W, 5.0), V(mx, my, rim_z0))

    # pivot side, outboard of the arm plane along -Y:
    #   arm tube | hub | hub pulley | gap | KFL08 | block + motor plate | KFL08 | tower
    # Both KFL08 flanges lie flat on the block faces, bosses sunk in pockets; long axis along X
    # (keeps them above the arm motor and clear of the tower).
    y_hub0 = P.ARM_Y - e / 2 - P.HUB_T
    y_pul0 = y_hub0 - P.AXIAL_GAP - P.PULLEY_W
    y_blk1 = y_pul0 - P.KFL_GAP - P.KFL_FT
    y_blk0 = y_blk1 - P.BLOCK_L
    y_tw1 = y_blk0 - P.KFL_FT
    cz = P.PART_CZ
    tx0 = P.TOWER_X - e / 2
    # tower = vertical EMT against the spacer, standing ON the outrigger (EMT at cross level,
    # running out to sit on the -Y base rail)
    ytc = y_tw1 - r - gp
    f["outrigger"] = cyl(P.EMT_OD, V(P.TOWER_X, ytc - r, zc2), YAX, (-ry + r) - (ytc - r))
    f["tower"] = cyl(P.EMT_OD, V(P.TOWER_X, ytc, zc2 + r + gp), V(0, 0, 1), cz + 18 - (zc2 + r + gp))

    am = math.radians(P.ARM_MOTOR_ANGLE)
    ax_, az_ = P.ARM_CD * math.cos(am), cz + P.ARM_CD * math.sin(am)
    sq23, ln23 = P.NEMA23
    plate_y0 = y_blk1 - 5
    block = box(tx0, P.KFL_L / 2 + 2, y_blk0, y_blk1, cz - 18, cz + 18)
    # the outer KFL08 flange overhangs the block's -Y face toward the tower: a spacer the
    # tower bolts through, same footprint as the tower
    spacer = box(tx0, P.TOWER_X + e / 2, y_tw1, y_blk0 + 0.01, cz - 18, cz + 18)
    mplate = box(ax_ - sq23 / 2, ax_ + sq23 / 2, plate_y0, y_blk1, az_ - sq23 / 2, az_ + sq23 / 2)
    web = box(0, ax_, plate_y0, y_blk1, az_, cz)          # ties the motor plate to the block
    mount = block.fuse([spacer, mplate, web]).removeSplitter()
    rp = (P.KFL_W + 0.4) / 2
    dp = P.KFL_T - P.KFL_FT + 0.2
    mount = mount.cut(cyl(2 * rp, V(0, y_blk1 + 1, cz), V(0, -1, 0), dp + 1))
    # that pocket opens on the bed face: a 45 deg cone for its ceiling, not a flat step
    r2 = (P.SHAFT_D + 1) / 2
    mount = mount.cut(Part.makeCone(rp, r2, rp - r2, V(0, y_blk1 - dp, cz), V(0, -1, 0)))
    mount = mount.cut(cyl(2 * rp, V(0, y_blk0 - 1, cz), V(0, 1, 0), dp + 1))
    mount = mount.cut(cyl(P.SHAFT_D + 1, V(0, y_blk0 - 1, cz), V(0, 1, 0), P.BLOCK_L + 2))
    mount = mount.cut(cyl(38.2, V(ax_, y_blk1 + 1, az_), V(0, -1, 0), 7))   # NEMA23 pilot
    f["arm_mount"] = mount
    for name, yf, sgn in (("kfl08_inner", y_blk1, 1), ("kfl08_outer", y_blk0, -1)):
        fl_ = box(-P.KFL_L / 2, P.KFL_L / 2, min(yf, yf + sgn * P.KFL_FT), max(yf, yf + sgn * P.KFL_FT),
                  cz - P.KFL_W / 2, cz + P.KFL_W / 2)
        boss = cyl(P.KFL_W, V(0, yf + sgn * 0.01, cz), V(0, -sgn, 0), P.KFL_T - P.KFL_FT)
        f[name] = fl_.fuse(boss).removeSplitter().cut(cyl(P.SHAFT_D, V(0, yf - 30, cz), YAX, 60))
    f["arm_motor"] = box(ax_ - sq23 / 2, ax_ + sq23 / 2, plate_y0 - ln23, plate_y0,
                         az_ - sq23 / 2, az_ + sq23 / 2)
    f["arm_motor_pulley"] = moved(z_to_y(pulley(P.ARM_MOTOR_TEETH, P.PULLEY_W, 6.35)),
                                  V(ax_, y_pul0, az_))
    f["part_envelope"] = cyl(P.PART_D, V(0, 0, 0), V(0, 0, 1), P.PART_H)
    return f, dict(y_hub0=y_hub0, y_pul0=y_pul0, motor=(ax_, az_))


# ------------------------------------------------- the moving head, THETA = 0
def moving_parts(lay):
    """Built looking along -X (THETA = 0). pose() swings them about the pivot."""
    m = {}
    e, cz = P.EXT, P.PART_CZ
    c = P.WD + P.PROJ_L / 2                      # crossbar under the projector's middle
    bar_z0 = cz - P.ARM_DROP
    # EMT arm in the old 2020 envelope: touching (0.05 gap) the hub plate face and the clamp floor
    to = P.EMT_OD / 2
    m["arm_tube"] = cyl(P.EMT_OD, V(-40, P.ARM_Y - e / 2 + to + 0.05, bar_z0 + e - to - 0.05),
                        V(1, 0, 0), c - e / 2 + 40)
    m["cross_tube"] = cyl(P.EMT_OD, V(c, P.ARM_Y - e / 2, bar_z0 + e - P.EMT_OD / 2 - 0.05), YAX,
                          P.BASELINE + 25 - (P.ARM_Y - e / 2))

    y_hub0, y_pul0 = lay["y_hub0"], lay["y_pul0"]
    # hub = BLOCK, HUB_DEPTH deep along +Y, with the arm tube in a channel through it.
    # Printed with its +Y face on the bed: block | flange (fills the axial gap, wider than the
    # pulley, keeps the belt on) | pulley. Channel has a 45 deg roof (print up = -Y).
    fl = P.pitch_d(P.ARM_TEETH) + 4
    ty, tz = P.ARM_Y - e / 2 + to + 0.05, bar_z0 + e - to - 0.05
    hx1 = fl / 2 + 2
    hub = box(-40, hx1, y_hub0, y_hub0 + P.HUB_DEPTH, bar_z0 - P.HUB_BELOW, cz + fl / 2 + 2)
    hub = hub.fuse(cyl(fl, V(0, y_hub0 - P.AXIAL_GAP - 0.01, cz), YAX, P.AXIAL_GAP + 0.02))
    hub = hub.fuse(moved(z_to_y(pulley(P.ARM_TEETH, P.PULLEY_W, P.SHAFT_D)), V(0, y_pul0, cz)))
    hub = hub.removeSplitter().cut(teardrop_x(P.EMT_OD + 0.3, ty, tz, -41, hx1 + 42))
    hub = hub.cut(cyl(P.SHAFT_D, V(0, y_pul0 - 1, cz), YAX, P.HUB_DEPTH + P.AXIAL_GAP + P.PULLEY_W + 2))
    m["hub"] = topo(hub.removeSplitter(), "hub_topo.json")

    # projector IN ITS STAND, rolled 90 deg: base disc faces -Y, yoke arms above/below the
    # cylinder, swivel axis along Z through the cylinder's mid-length. Lens on the optical axis.
    R = P.PROJ_DIA / 2
    xc = P.WD + P.PROJ_L / 2                      # swivel axis / base centre along X
    axis_y = -P.PROJ_LENS_DZ                      # cylinder axis (lens is off it, toward +Y)
    yb = axis_y - P.PROJ_AXIS_H                   # base outer face
    yt = yb + P.PROJ_BASE_H                       # base inner face
    rb = P.PROJ_BASE_D / 2
    body = cyl(P.PROJ_DIA, V(P.WD, axis_y, cz), V(1, 0, 0), P.PROJ_L)
    body = body.fuse(cyl(P.PROJ_BASE_D, V(xc, yb, cz), YAX, P.PROJ_BASE_H))
    for sz in (-1, 1):                            # yoke arms: base -> swivel, sunk 0.5 into the body
        z0, z1 = sorted((cz + sz * (R - 0.5), cz + sz * rb))
        body = body.fuse(box(xc - P.PROJ_YOKE_W / 2, xc + P.PROJ_YOKE_W / 2, yt - 0.01, axis_y, z0, z1))
    m["projector"] = body.removeSplitter()

    # clamp = floor plate on the cross bar + side plate with a ring round the base
    #         + two cradles under the cylinder, either side of the lower yoke arm
    ftop = cz - P.PROJ_HALF - 1.0                 # floor plate top
    pz0 = ftop
    ys0 = yb - P.CLAMP_T
    clamp = box(P.WD + 5, P.WD + P.PROJ_L - 5, ys0, P.BASELINE + 22, ftop - P.SADDLE_T, ftop)
    clamp = clamp.fuse(box(xc - rb - 8, xc + rb + 8, ys0, yb, ftop - 0.01, cz + rb + 8))
    # base seat: a block off the floor with a teardrop cut for the base disc. Prints with no
    # supports; the roof breaks out of the top, so it is a U with 45 deg flanks.
    rl = rb + P.CLAMP_LIP
    seat = box(xc - rl, xc + rl, yb - 0.01, yb + P.PROJ_BASE_H - 5, ftop - 0.01, cz + rl)
    clamp = clamp.fuse(seat.cut(teardrop_y(P.PROJ_BASE_D + 0.4, xc, cz, yb - 1, P.PROJ_BASE_H)))
    for x0, x1 in ((P.WD + 5, xc - P.PROJ_YOKE_W / 2 - 2), (xc + P.PROJ_YOKE_W / 2 + 2, P.WD + P.PROJ_L - 5)):
        clamp = clamp.fuse(box(x0, x1, axis_y - R - 6, axis_y + R + 6, ftop - 0.01, cz - R / 3))
    clamp = clamp.cut(cyl(P.PROJ_DIA + 0.4, V(P.WD - 1, axis_y, cz), V(1, 0, 0), P.PROJ_L + 2))
    m["clamp"] = topo(clamp.removeSplitter(), "clamp_topo.json")
    lens = V(P.WD, 0, cz)
    m["closeup_ring"] = ring(P.CLOSEUP_OD, P.CLOSEUP_OD - 8, V(P.WD - P.CLOSEUP_T, 0, lens.z),
                             V(1, 0, 0), P.CLOSEUP_T)

    # camera: built looking along -X with its lens front at the origin, then
    # placed and yawed so its axis passes through the part centre
    pw, ph, pt = P.CAM_PCB
    bl = P.CAM_STACK_L - pt
    lw, lh, lt = P.LF_BOARD
    dz = P.CAM_LENS_DZ                    # boards sit below the lens axis
    cam = cyl(P.CAM_BARREL_D, V(0, 0, 0), V(1, 0, 0), bl)
    cam = cam.fuse(box(bl, bl + pt, -pw / 2, pw / 2, -ph / 2 - dz, ph / 2 - dz))
    cam = cam.fuse(box(bl + pt + 2, bl + pt + 2 + lt, -lw / 2, lw / 2, -lh / 2 - dz, lh / 2 - dz))
    cam = cam.fuse(box(bl + pt, bl + pt + 2, -5, 5, -5 - dz, 5 - dz))   # stand-off between boards
    cam_pos = V(P.WD + P.CAM_SETBACK, P.BASELINE, cz)
    yaw = math.degrees(math.atan2(P.BASELINE, P.WD + P.CAM_SETBACK))
    cam = moved(cam.removeSplitter(), cam_pos)
    cam.rotate(cam_pos, V(0, 0, 1), yaw)
    m["camera"] = cam
    bx0 = cam_pos.x + bl - 2
    # bracket from the clamp floor plate up to just under the lower of the two boards
    top = cz - dz - max(ph, lh) / 2 - 2
    m["cam_bracket"] = box(bx0, bx0 + 18, P.BASELINE - 12, P.BASELINE + 12, pz0, top)

    return m, dict(lens=lens, cam=cam_pos, yaw=yaw)


def cones(opt, theta):
    """Light + view cones at THETA, aimed at what MATTERS: the part envelope's outline seen
    from the head (capped by the projected image), not the whole image. The rest of a
    portrait image lands on the turntable or below it, which blocks nothing."""
    t = math.radians(theta)
    hy = min(P.IMG_Y, P.PART_D) / 2
    hz = min(P.IMG_Z / 2, P.PART_H / 2 * math.cos(t) + P.PART_D / 2 * math.sin(t))
    cz = P.PART_CZ
    tgt = [V(0, sy * hy, cz + sz * hz) for sy, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    out = {}
    for name, apex in (("projector_cone", opt["lens"]), ("camera_cone", opt["cam"])):
        cone = pose(pyramid(apex, tgt), theta)
        pa = pose(Part.Vertex(apex), theta).Point
        out[name] = cone.cut(plate_shadow(pa))
    return out


def plate_shadow(apex):
    """Exact shadow of the turntable plate's underside disc seen from `apex` (above it):
    a ruled solid from the disc to its 4x homothetic image. Nothing in there can be seen
    or lit - the plate is in the way."""
    c = V(0, 0, -P.TT_T)
    far = apex + (c - apex) * 4
    c1 = Part.Wire(Part.makeCircle(P.TT_D / 2, c, V(0, 0, 1)))
    c2 = Part.Wire(Part.makeCircle(4 * P.TT_D / 2, far, V(0, 0, 1)))
    return Part.makeLoft([c1, c2], True, True)


def topo(shape, fname):
    """Apply a topopt.py result if cad/<fname> exists (SL_TOPO=0 disables): its 2-D outline,
    extruded along the part's PRINT axis (walls stay vertical in print -> still support-free),
    intersected with the solid part."""
    import json
    path = os.path.join(HERE, fname)
    if os.environ.get("SL_TOPO", "1") == "0" or not os.path.exists(path):
        return shape
    t = json.load(open(path))
    ax = t.get("axis", "z")
    a0, a1 = t.get("extrude", t.get("z"))
    a0, a1 = a0 - 1, a1 + 1

    def pt(u, v, w):              # (in-plane u, v, along-axis w) -> head frame
        return {"z": V(u, v, w), "y": V(u, w, v)}[ax]
    step = {"z": V(0, 0, a1 - a0), "y": V(0, a1 - a0, 0)}[ax]
    region = None
    for d in sorted({p["depth"] for p in t["polygons"]}):
        prisms = []
        for p in t["polygons"]:
            if p["depth"] != d:
                continue
            pts = [pt(u, v, a0) for u, v in p["pts"]]
            prisms.append(Part.Face(Part.makePolygon(pts + [pts[0]])).extrude(step))
        layer = prisms[0].fuse(prisms[1:]) if len(prisms) > 1 else prisms[0]
        if d % 2 == 0:
            region = layer if region is None else region.fuse(layer)
        else:
            region = region.cut(layer)
    return shape.common(region).removeSplitter()


def pose(s, theta):
    s = s.copy()
    s.rotate(PIVOT, YAX, -theta)
    return s


# ------------------------------------------------------------------- checks
def bbox_gap(a, b):
    A, B = a.BoundBox, b.BoundBox
    dx = max(A.XMin - B.XMax, B.XMin - A.XMax, 0)
    dy = max(A.YMin - B.YMax, B.YMin - A.YMax, 0)
    dz = max(A.ZMin - B.ZMax, B.ZMin - A.ZMax, 0)
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def overlap(a, b):
    if bbox_gap(a, b) > 0:
        return 0.0
    return a.common(b).Volume


def main():
    out = []
    say = lambda s="": (out.append(s), print(s))   # noqa: E731
    fails = []

    fixed, lay = fixed_parts()
    moving, opt = moving_parts(lay)
    say(f"belt CDs: turntable {P.TT_CD:.2f} mm (1:{P.TT_TEETH // P.TT_MOTOR_TEETH}), "
        f"arm {P.ARM_CD:.2f} mm (1:{P.ARM_TEETH // P.ARM_MOTOR_TEETH})")

    # 1 -- solids
    for name, s in list(fixed.items()) + list(moving.items()):
        ok = s.isValid() and len(s.Solids) == 1 and s.Volume > 0
        if not ok:
            fails.append(f"{name}: valid={s.isValid()} solids={len(s.Solids)}")
    say(f"[1] solids: {len(fixed) + len(moving)} parts, "
        f"{'OK' if not fails else 'FAIL ' + '; '.join(fails)}")

    # 2 -- static overlaps inside each rigid set (touching faces are fine)
    allowed = set()
    for label, group in (("fixed", fixed), ("moving", moving)):
        names = list(group)
        bad = []
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                a, b = names[i], names[j]
                if (a, b) in allowed or (b, a) in allowed:
                    continue
                v = overlap(group[a], group[b])
                if v > 1e-3:
                    bad.append(f"{a}x{b}={v:.0f}mm3")
        fails += [f"{label} overlap {x}" for x in bad]
        say(f"[2] {label} set, no overlaps: {'OK' if not bad else 'FAIL ' + ', '.join(bad)}")
    g = fixed["turntable"].distToShape(fixed["tt_motor_pulley"])[0]
    say(f"    turntable <-> its motor pulley: {g:.2f} mm")
    if g < P.CLEAR:
        fails.append(f"turntable <-> tt_motor_pulley {g:.2f} mm")

    # 3, 4 -- sweep
    step = 2.5
    thetas = [P.THETA_MIN + k * step for k in range(int((P.THETA_MAX - P.THETA_MIN) / step) + 1)]
    lit_ok = {"part_envelope", "turntable"}        # the cones are SUPPOSED to land there
    worst = {}
    blocked = []
    for th in thetas:
        mv = {k: pose(s, th) for k, s in moving.items()}
        lt = cones(opt, th)
        for mn, ms in mv.items():
            for fn, fs in fixed.items():
                if bbox_gap(ms, fs) > P.CLEAR:
                    continue
                d = ms.distToShape(fs)[0]
                key = (mn, fn)
                if key not in worst or d < worst[key][0]:
                    worst[key] = (d, th)
        for ln, ls in lt.items():
            for fn, fs in list(fixed.items()):
                if fn in lit_ok:
                    continue
                v = overlap(ls, fs)
                if v > 1e-3:
                    blocked.append(f"{ln} hits {fn} at {th:g} deg ({v:.0f} mm3)")
            for mn, ms in mv.items():
                own = {"projector_cone": ("projector", "closeup_ring"), "camera_cone": ("camera",)}[ln]
                if mn in own:
                    continue
                v = overlap(ls, ms)
                if v > 1e-3:
                    blocked.append(f"{ln} hits {mn} at {th:g} deg ({v:.0f} mm3)")
    tight = sorted((d, th, mn, fn) for (mn, fn), (d, th) in worst.items())
    clash = [t for t in tight if t[0] < P.CLEAR]
    say(f"[3] sweep {P.THETA_MIN:g}..{P.THETA_MAX:g} deg every {step:g}: "
        f"{'OK' if not clash else 'FAIL'}  (min gap must be >= {P.CLEAR:g} mm)")
    for d, th, mn, fn in tight[:6]:
        say(f"    {mn:13s} <-> {fn:16s} {d:7.2f} mm at {th:g} deg")
    fails += [f"sweep {mn}<->{fn} {d:.2f}mm at {th:g}" for d, th, mn, fn in clash]
    blocked = sorted(set(blocked))
    say(f"[4] light + view cones clear at every angle: {'OK' if not blocked else 'FAIL'}")
    for b in blocked[:8]:
        say("    " + b)
    fails += blocked

    # 5 -- torque about the pivot
    def mass(name, s):
        if name == "projector":
            return P.PROJ_MASS
        if name == "camera":
            return P.CAM_MASS
        if name == "arm_tube":
            return s.BoundBox.XLength / 1000 * P.EMT_KG_M
        if name == "cross_tube":
            return s.BoundBox.YLength / 1000 * P.EMT_KG_M
        return s.Volume * P.PETG_DENS * P.INFILL
    masses = {k: mass(k, s) for k, s in moving.items()}
    tot = sum(masses.values())
    tmax, tth = 0.0, 0
    for th in range(0, 91):
        t = sum(masses[k] * 9.81 * pose(s, th).Solids[0].CenterOfMass.x / 1000
                for k, s in moving.items())
        if abs(t) > abs(tmax):
            tmax, tth = t, th
    ratio = P.ARM_TEETH / P.ARM_MOTOR_TEETH
    need = abs(tmax) / ratio
    margin = P.S57B_TORQUE / need
    say(f"[5] moving mass {tot:.2f} kg; max gravity torque {abs(tmax):.2f} N.m at {tth} deg; "
        f"motor sees {need:.3f} N.m through 1:{ratio:g} -> {margin:.1f}x margin "
        f"{'OK' if margin >= 2 else 'FAIL (<2x)'}")
    if margin < 2:
        fails.append("torque margin < 2x")

    # loads the hub carries (everything moving except the hub), for topopt.py --part hub
    import json
    rest = {k: v for k, v in masses.items() if k != "hub"}
    mr = sum(rest.values())
    com = [sum(rest[k] * getattr(moving[k].Solids[0].CenterOfMass, a) for k in rest) / mr for a in "xyz"]
    json.dump({"mass_kg": mr, "com": com}, open(os.path.join(HERE, "hub_loads.json"), "w"), indent=1)

    # 7 -- arm stiffness: head roll change THETA 0 -> 90. The head's CG is beside the arm (Y), so
    # gravity twists the arm at 0 and bends it sideways at 90; same world-X moment, different
    # stiffness. Free length = hub plate edge -> clamp floor.
    head = {k: v for k, v in masses.items() if k not in ("hub", "arm_tube")}
    mh = sum(head.values())
    cgy = sum(head[k] * moving[k].Solids[0].CenterOfMass.y for k in head) / mh
    ty = moving["arm_tube"].BoundBox.Center.y
    Tq = mh * 9.81 * abs(cgy - ty)
    Lf = (P.WD + 5) - moving["hub"].BoundBox.XMax
    ro = P.EMT_OD / 2
    Jt = math.pi / 2 * (ro ** 4 - (ro - P.EMT_WALL) ** 4)
    def roll(GJ, EI):
        return abs(Tq * Lf / GJ - Tq * Lf / EI)
    r_emt = roll(P.STEEL_G * Jt, P.STEEL_E * Jt / 2)
    r_ext = roll(P.ALU_G * P.EXT_J, P.ALU_E * P.EXT_I)
    edge = P.PART_D / 2
    ok7 = r_emt * edge * 1e3 <= P.ARM_POSE_MAX
    say(f"[7] arm roll change 0->90 deg: {r_emt * 1e3:.3f} mrad = {r_emt * edge * 1e3:.1f} um at the part edge "
        f"(max {P.ARM_POSE_MAX:g}) {'OK' if ok7 else 'FAIL'}   [2020 would be {r_ext * edge * 1e3:.0f} um]")
    say(f"    head {mh:.2f} kg, CG {abs(cgy - ty):.0f} mm beside the arm -> {Tq / 1000:.2f} N.m, free length {Lf:.0f} mm")
    if not ok7:
        fails.append("arm roll change")

    # 6 -- printable without supports, in the PRINT orientation
    lim = -math.cos(math.radians(P.OVERHANG_MAX)) - 0.01
    allparts = dict(fixed, **moving)
    bad6 = []
    for name, rot in P.PRINTED.items():
        s = allparts[name].copy()
        if rot:
            s.rotate(V(0, 0, 0), V(*rot[0]), rot[1])
        msh = MeshPart.meshFromShape(Shape=s, LinearDeflection=0.05, AngularDeflection=0.2)
        z0 = s.BoundBox.ZMin
        area, worst_z = 0.0, None
        for f in msh.Facets:
            if f.Normal.z < lim:
                zc = sum(p[2] for p in f.Points) / 3
                if zc > z0 + 0.05:
                    area += f.Area
                    worst_z = zc if worst_z is None else min(worst_z, zc)
        bb = s.BoundBox
        dims = sorted((bb.XLength, bb.YLength))
        fits = dims[1] <= max(P.PRINT_BED[:2]) and dims[0] <= min(P.PRINT_BED[:2]) and bb.ZLength <= P.PRINT_BED[2]
        ok = area < 1.0 and fits
        say(f"    {name:13s} {bb.XLength:4.0f} x {bb.YLength:4.0f} x {bb.ZLength:4.0f}  "
            f"overhang {area:7.1f} mm2" + (f" (lowest {worst_z - z0:.1f} above bed)" if area >= 1.0 else "")
            + ("" if fits else "  DOES NOT FIT BED") + ("" if ok else "  FAIL"))
        if not ok:
            bad6.append(name)
    say(f"[6] printable without supports: {'OK' if not bad6 else 'FAIL ' + ', '.join(bad6)}")
    fails += [f"needs supports / too big: {n}" for n in bad6]

    # report-only numbers
    tri = 2 * math.degrees(math.atan2(P.BASELINE / 2, P.WD))
    say(f"    camera yaw {opt['yaw']:.1f} deg, triangulation angle at the part {math.degrees(math.atan2(P.BASELINE, P.WD + P.CAM_SETBACK)):.1f} deg")
    say(f"    projector px on the part: {P.FOV_W / P.PROJ_RES[0] * 1000:.0f} um; image "
        f"{P.IMG_Y:.0f} across (Y) x {P.IMG_Z:.0f} tall, part {P.PART_D:g} dia"
        + ("" if P.IMG_Y >= P.PART_D else " -> rim lit only as the turntable turns it through"))
    env = None
    for th in (P.THETA_MIN, 45, P.THETA_MAX):
        for s in list(moving.values()):
            bb = pose(s, th).BoundBox
            env = bb if env is None else env.united(bb)
    for s in fixed.values():
        env = env.united(s.BoundBox)
    say(f"    overall envelope over the sweep: X {env.XLength:.0f} x Y {env.YLength:.0f} x "
        f"Z {env.ZLength:.0f} mm (Z from {env.ZMin:.0f})")
    del tri

    theta = float(os.environ.get("SL_THETA", "45"))
    say(f"RESULT: {'PASS' if not fails else 'FAIL - not saved'}  (drawn at THETA={theta:g})")
    open(os.path.join(HERE, "report.txt"), "w").write("\n".join(out) + "\n")
    if fails:
        sys.exit(1)

    # STLs of the printed parts, already in print orientation, bed at z=0
    sdir = os.path.join(HERE, "stl")
    os.makedirs(sdir, exist_ok=True)
    for old in os.listdir(sdir):            # no stale STLs of parts that are gone
        if old.endswith(".stl") and old[:-4] not in P.PRINTED:
            os.remove(os.path.join(sdir, old))
    allparts = dict(fixed, **moving)
    for name, rot in P.PRINTED.items():
        s = allparts[name].copy()
        if rot:
            s.rotate(V(0, 0, 0), V(*rot[0]), rot[1])
        bb = s.BoundBox
        s.translate(V(-bb.Center.x, -bb.Center.y, -bb.ZMin))
        msh = MeshPart.meshFromShape(Shape=s, LinearDeflection=0.02, AngularDeflection=0.1)
        if not msh.isSolid() or msh.hasNonManifolds():
            sys.exit(f"STL {name}: mesh not closed/manifold")
        msh.write(os.path.join(sdir, name + ".stl"))
    print("STLs ->", sdir)

    doc = App.newDocument("Scanner")
    head = {k: pose(s, theta) for k, s in moving.items()}
    for gname, group in (("Fixed", fixed), ("Head", head), ("Light", cones(opt, theta))):
        grp = doc.addObject("App::DocumentObjectGroup", gname)
        for k, s in group.items():
            o = doc.addObject("Part::Feature", k)
            o.Shape = s
            o.Visibility = True   # headless-created objects otherwise open hidden in the GUI
            grp.addObject(o)
    doc.recompute()
    path = os.path.join(HERE, os.environ.get("SL_OUT", "scanner.FCStd"))
    doc.saveAs(path)
    print("saved", path)


main()
