# -*- coding: utf-8 -*-
"""Every dimension of the scanner rig. Nothing is written anywhere else.

Tags:  SPEC     = a requirement we chose
       MEASURED = measured on the real part
       VENDOR   = datasheet / listing
       ASSUMED  = placeholder - MEASURE before printing anything that touches it
       DERIVED  = computed here from the above

Frame: origin = turntable axis on the turntable's TOP surface. Z up.
The arm pivots about a line parallel to Y through the part centre (0, 0, PART_CZ).
Arm angle THETA = head elevation above horizontal, seen from the part centre.
THETA = 0 looks sideways along -X, THETA = 90 looks straight down.
"""
import math

# --- what we scan ---------------------------------------------------------
PART_D = 120.0     # SPEC  envelope diameter (X2 parts, CastMill 80 OD)
PART_H = 80.0      # SPEC  envelope height
PART_CZ = PART_H / 2   # DERIVED  pivot axis height = envelope centre

# --- optics ----------------------------------------------------------------
# Projector = HY300 Ultra (sold as Xorytin, Magcubic, ...). Throw 0.80 D:W,
# smallest image 40" diag (ProjectorCentral, Magcubic HY300 Ultra).
PROJ_RES = (1280, 720)          # VENDOR  native 720p
PROJ_THROW = 0.80               # VENDOR  distance / image width. MEASURE: wide for a projector
PROJ_DMIN = 40 * 25.4 * 16 / math.hypot(16, 9) * PROJ_THROW   # DERIVED ~708 mm, closest bare focus
CLOSEUP_DIOPT = 5.0  # SPEC  Vivitar 52 mm set: +4 and +1 stacked
# close-up lens on the projector lens: focus moves in, field angle kept
WD = 1000.0 / (CLOSEUP_DIOPT + 1000.0 / PROJ_DMIN)   # DERIVED ~156 mm lens -> part centre
FOV_W = WD / PROJ_THROW                               # DERIVED ~195 mm
FOV_H = FOV_W * PROJ_RES[1] / PROJ_RES[0]             # DERIVED ~110 mm
BASELINE = 75.0    # SPEC  camera offset from projector axis, along Y.
                   #       atan(75/156) = 26 deg triangulation angle.

# --- projector: a cylinder that swivels in a U stand on a round base. KEPT IN ITS STAND,
# rolled 90 deg about the optical axis so the base faces -Y (the arm side) and bolts to a side
# plate. Clamp grips base + cylinder -> swivel can't creep. Image is PORTRAIT on the part.
# Listing: 94.8 W x 177 H x 94.8 D with the stand (projector-database).
PROJ_DIA = 90.0    # ASSUMED  cylinder. MEASURE
PROJ_L = 150.0     # ASSUMED  front face to back. MEASURE
PROJ_LENS_DZ = 12.0  # ASSUMED  lens centre off the cylinder axis, toward the top of the
                     #          upright projector (photo). After the roll it points +Y. MEASURE
PROJ_BASE_D = 94.8   # VENDOR   listing width = base disc
PROJ_BASE_H = 25.0   # ASSUMED  base disc thickness. MEASURE
PROJ_AXIS_H = 177.0 - PROJ_L / 2  # ASSUMED  swivel axis above the base bottom: listing height
                                  #          with the cylinder tilted straight up. MEASURE
PROJ_YOKE_W = 20.0   # ASSUMED  yoke arm width along the cylinder. MEASURE
PROJ_MASS = 0.55   # VENDOR   0.88 lb (Amazon) .. 1.2 lb (ProjectorCentral) - took the heavier
PROJ_HALF = max(PROJ_DIA, PROJ_BASE_D) / 2  # DERIVED  optical axis -> lowest point of the stand
IMG_Y = FOV_H      # DERIVED  rolled 90: the short side (110) lies along the baseline
IMG_Z = FOV_W      # DERIVED
CLOSEUP_OD = 56.0  # VENDOR   52 mm filter thread -> ~56 OD ring
CLOSEUP_T = 12.0   # ASSUMED  holder + two-filter stack in front of the face
CLAMP_T = 6.0      # SPEC     side plate the base bolts to
CLAMP_LIP = 6.0    # SPEC     ring wall around the base disc

# --- camera: Luckfox SC3336 3MP Camera (B), Luckfox drawing 24/7/2 ---------
CAM_PCB = (25.0, 24.0, 1.2)   # VENDOR  W x H x T
CAM_HOLES = (21.0, 13.5)      # VENDOR  4 corner holes, centre spacing
CAM_BARREL_D = 14.0           # VENDOR
CAM_STACK_L = 23.95           # VENDOR  lens front -> PCB back
CAM_LENS_DZ = 4.0             # DERIVED from the drawing (scaled): lens axis above PCB centre,
                              #         away from the FPC connector edge. Check on the part.
CAM_HFOV = 84.0               # VENDOR  Luckfox wiki. 3.95 mm, F2.0, focus 10 cm .. inf
LF_BOARD = (50.0, 50.0, 17.0)  # VENDOR 50 x 50 (R2 corners); 17 thickness ASSUMED (RJ45 + headers)
LF_HOLES = 45.1               # VENDOR  4 holes, square, centre spacing
CAM_SETBACK = 5.0             # SPEC  camera lens front sits this far behind the projector face
CAM_MASS = 0.07               # ASSUMED  camera 12 g (VENDOR) + Luckfox + cable

# --- extrusion / hardware ---------------------------------------------------
EXT = 20.0         # VENDOR  2020 V-slot
EXT_KG_M = 0.50    # VENDOR  2020, approx
EXT_I = 6982.0     # VENDOR  2020 bending, mm^4
EXT_J = 1200.0     # ASSUMED 2020 torsion constant, mm^4 (open profile; Bosch/item ~0.12..0.15 cm^4)
ALU_E, ALU_G = 69000.0, 26000.0      # MPa
# ARM = 1/2" EMT, not 2020: closed tube, ~10x the torsion stiffness. The head CG sits ~90 mm
# beside the arm, so gravity TWISTS the arm at THETA=0 and bends it sideways at 90. With 2020
# that roll change was 75..210 um at the part edge - as big as the whole calibration budget.
EMT_OD = 17.93     # VENDOR  1/2" EMT
EMT_WALL = 1.07    # VENDOR
EMT_KG_M = 0.45    # VENDOR  ~0.30 lb/ft
STEEL_E, STEEL_G = 200000.0, 79000.0  # MPa
ARM_POSE_MAX = 20.0  # SPEC  um: head roll change THETA 0->90 from arm compliance, at the part edge
SHAFT_D = 8.0      # VENDOR  8 mm shaft in 608s
B608 = (8.0, 22.0, 7.0)   # VENDOR  608 bore, OD, width
PETG_DENS = 1.27e-6       # VENDOR  kg/mm^3
INFILL = 0.45             # ASSUMED effective solid fraction of a printed part

# --- belts ---------------------------------------------------------------------
GT2_PITCH = 2.0
PLD, GROOVE_R, TIP_R, GROOVE_H = 0.254, 0.555, 0.15, 0.76   # same as wen33013-x-drive
BELT_W = 6.0       # VENDOR  6 mm GT2
PULLEY_W = 8.0     # SPEC    belt land width

# turntable: NEMA17, 20T -> printed 100T rim = 1:5
TT_D = 140.0       # SPEC
TT_T = 6.0         # SPEC
TT_TEETH = 100     # SPEC
TT_MOTOR_TEETH = 20
TT_BELT_TEETH = 150   # SPEC  300 mm closed loop - a stock length. 280 put the
                      #       motor pulley under the plate edge (caught by check 2).
TT_MOTOR_ANGLE = 150.0  # SPEC  deg, where the motor sits around the axis (away from the head)
# Plate rides on 3 skate bearings (608) under its rim -> they set the plane (wobble = part tilt).
# The shaft only CENTRES it: one KFL08 on a printed pedestal, set screw fixes the height.
TT_ROLL_R = 58.0   # SPEC  roller centre radius (plate r 70, rim pulley teeth r <= 32)
TT_ROLL_ANG = (330.0, 90.0, 210.0)  # SPEC  120 apart, symmetric about the motor, >= 28 mm from the belt

# arm: S57B (NEMA23 closed loop), 20T -> printed 100T on the hub = 1:5
ARM_TEETH = 100   # 1:5 - at 1:4 the 0.55 kg projector left 1.8x (FAIL)
ARM_MOTOR_TEETH = 20
ARM_BELT_TEETH = 120  # SPEC  240 mm closed loop
ARM_MOTOR_ANGLE = -60.0  # SPEC  deg from +X in the XZ plane, about the pivot (down-forward)

NEMA17 = (42.3, 40.0)          # VENDOR  square, body length
NEMA23 = (56.4, 101.0)         # VENDOR  square; length = S57B body + driver board, ASSUMED
S57B_TORQUE = 1.0              # ASSUMED  usable N.m, conservative for the S57B

# --- layout ------------------------------------------------------------------
ARM_GAP = 20.0     # SPEC  turntable edge -> inner face of the arm bar
ARM_Y = -(TT_D / 2 + ARM_GAP + EXT / 2)   # DERIVED  arm bar centre plane
HUB_T = 6.0        # SPEC  hub -Y face -> arm tube envelope (sets the arm plane)
HUB_DEPTH = 36.0   # SPEC  hub block depth along +Y. The head CG sits ~80 mm beside the arm:
                   #       0.8 N.m about X bends the hub across its depth. A 6 mm plate gave
                   #       8 mrad at the arm root = 1.7 mm at the part edge (topopt.py --solid-only).
HUB_BELOW = 4.0    # SPEC  hub block below the arm tube envelope (wall under the tube channel)
AXIAL_GAP = 4.0    # SPEC  between rotating and fixed layers along Y.
                   #       Also hub plate <-> arm motor pulley face (was 1 mm, caught by the sweep).
BLOCK_L = 60.0     # SPEC  pivot block length along Y = KFL08 mount face to mount face.
                   #       Was 26 with two printed-in 608s 19 mm apart: bearing play / bore slop
                   #       x 250 mm lever. Now ~56 mm between bearing centres (~3x less rock).
# KFL08 = 2-bolt flange unit, 8 mm self-aligning insert with set screws (Josh has them).
# Simply Bearings table: a 48, e 36, b 27, z 12.5, g 4. Flange flat on the block, boss in a pocket.
KFL_L, KFL_W, KFL_BOLTS = 48.0, 27.0, 36.0   # VENDOR  length, width, bolt centres (M4)
KFL_T, KFL_FT = 12.5, 4.0                    # VENDOR  overall depth, flange thickness
KFL_GAP = 3.0      # SPEC  inner KFL08 flange face <-> hub pulley face (moving vs fixed: >= CLEAR)
# KP08 = pillow block, same insert (Handson datasheet): L 55, J 42 bolts, A 13, H 15 to centre,
# H2 29 overall, M4. Spare - candidate for the turntable shaft.
KP08 = dict(L=55.0, J=42.0, A=13.0, H=15.0, H1=5.0, H2=29.0)   # VENDOR
ARM_DROP = PROJ_HALF + 1.0 + 8.0 + EXT  # DERIVED  arm bar sits this far "below" the optical axis
                                       #          (1 mm air + SADDLE_T floor plate)
SADDLE_T = 8.0     # SPEC
BASE_Z = -70.0     # SPEC  top of the base frame
BASE_RAIL_Y = 60.0  # SPEC  base rails at +/- this
BASE_X = 110.0     # SPEC  base crossbars at +/- this
TOWER_X = -36.0    # SPEC  tower sits behind the pivot so the arm motor fits in front;
                   #       -36 clears the KFL08 flange (x +-24)

# --- printing ---------------------------------------------------------------
PRINT_BED = (245.0, 245.0, 240.0)  # VENDOR  QIDI Q1 Pro build volume
OVERHANG_MAX = 45.0  # SPEC  deg from vertical a down-facing surface may lean, no supports
# printed part -> (rotation axis, deg) that puts it in its print orientation. Everything not
# listed is bought (2020, motors, pulleys on motors) or not ours (projector, camera, envelope).
# deck = 6 mm sheet (ply / acrylic), not printed.
PRINTED = {
    "turntable": ((1, 0, 0), 180),   # plate on the bed, rim on top
    "pedestal": None,                 # KFL08 seat, pocket on top
    "roller_bracket_0": None,         # axle holes are teardrops, roof up
    "roller_bracket_1": None,
    "roller_bracket_2": None,
    "arm_mount": ((1, 0, 0), -90),   # bearing-block face (max Y) on the bed
    "hub": ((1, 0, 0), -90),         # hub plate on the bed, flange + pulley on top
    "clamp": None,                   # floor plate on the bed
    "cam_bracket": None,
    "closeup_ring": ((0, 1, 0), 90),  # flat on a face
}

THETA_MIN = 5.0    # SPEC  lowest arm angle, checked by the sweep
THETA_MAX = 90.0   # SPEC
CLEAR = 3.0        # SPEC  minimum gap anywhere in the sweep


def pitch_d(teeth):
    return GT2_PITCH * teeth / math.pi


def centre_distance(t1, t2, belt_teeth):
    """Exact open-belt centre distance for a closed GT2 loop (bisection)."""
    r1, r2 = pitch_d(t1) / 2, pitch_d(t2) / 2
    L = belt_teeth * GT2_PITCH

    def length(c):
        a = math.asin((r2 - r1) / c)
        return 2 * c * math.cos(a) + math.pi * (r1 + r2) + 2 * a * (r2 - r1)

    lo, hi = abs(r2 - r1) + 1e-6, L
    for _ in range(100):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if length(mid) < L else (lo, mid)
    return (lo + hi) / 2


TT_CD = centre_distance(TT_MOTOR_TEETH, TT_TEETH, TT_BELT_TEETH)      # DERIVED
ARM_CD = centre_distance(ARM_MOTOR_TEETH, ARM_TEETH, ARM_BELT_TEETH)  # DERIVED
