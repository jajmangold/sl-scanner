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
WD = 150.0         # ASSUMED  projector front face -> part centre. Set by the
                   #          close-up lens: measure lens-to-sharp-image distance.
FOV_W = 120.0      # ASSUMED  projected image width at WD. Measure with a ruler.
PROJ_RES = (1280, 720)          # VENDOR  native 720p (listing)
FOV_H = FOV_W * PROJ_RES[1] / PROJ_RES[0]   # DERIVED
BASELINE = 75.0    # SPEC  camera offset from projector axis, along Y.
                   #       atan(75/150) = 26.6 deg triangulation angle.

# --- projector (Xorytin mini, 0.88 lb) ------------------------------------
PROJ_W = 90.0      # ASSUMED  across Y
PROJ_H = 100.0     # ASSUMED  "up" in the head frame
PROJ_D = 120.0     # ASSUMED  along the view axis, lens face to back
PROJ_LENS_DZ = 0.0  # ASSUMED  lens centre above body centre
PROJ_MASS = 0.40   # VENDOR   0.88 lb
CLOSEUP_OD = 52.0  # VENDOR   49 mm filter thread -> ~52 OD ring
CLOSEUP_T = 10.0   # ASSUMED  holder + lens stack in front of the face

# --- camera (SC3336 module + Luckfox Pico Ultra) --------------------------
CAM_PCB = (38.0, 38.0, 1.6)   # ASSUMED  sensor board W x H x T
CAM_BARREL_D = 14.0           # ASSUMED  M12 lens barrel
CAM_BARREL_L = 18.0           # ASSUMED
LF_BOARD = (50.0, 40.0, 10.0)  # ASSUMED  Luckfox W x H x thickness incl. parts
CAM_SETBACK = 5.0             # SPEC  camera lens front sits this far behind the projector face
CAM_MASS = 0.06               # ASSUMED  camera + Luckfox + cable

# --- extrusion / hardware ---------------------------------------------------
EXT = 20.0         # VENDOR  2020 V-slot
EXT_KG_M = 0.50    # VENDOR  2020, approx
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

# arm: S57B (NEMA23 closed loop), 20T -> printed 80T on the hub = 1:4
ARM_TEETH = 80
ARM_MOTOR_TEETH = 20
ARM_BELT_TEETH = 120  # SPEC  240 mm closed loop
ARM_MOTOR_ANGLE = -60.0  # SPEC  deg from +X in the XZ plane, about the pivot (down-forward)

NEMA17 = (42.3, 40.0)          # VENDOR  square, body length
NEMA23 = (56.4, 101.0)         # VENDOR  square; length = S57B body + driver board, ASSUMED
S57B_TORQUE = 1.0              # ASSUMED  usable N.m, conservative for the S57B

# --- layout ------------------------------------------------------------------
ARM_GAP = 20.0     # SPEC  turntable edge -> inner face of the arm bar
ARM_Y = -(TT_D / 2 + ARM_GAP + EXT / 2)   # DERIVED  arm bar centre plane
HUB_T = 6.0        # SPEC  hub plate thickness
AXIAL_GAP = 4.0    # SPEC  between rotating and fixed layers along Y.
                   #       Also hub plate <-> arm motor pulley face (was 1 mm, caught by the sweep).
BLOCK_L = 26.0     # SPEC  bearing block length along Y (two 608s + 12 mm between)
ARM_DROP = PROJ_H / 2 + 8.0 + EXT  # DERIVED  arm bar sits this far "below" the optical axis
SADDLE_T = 8.0     # SPEC
BASE_Z = -70.0     # SPEC  top of the base frame
BASE_RAIL_Y = 60.0  # SPEC  base rails at +/- this
BASE_X = 110.0     # SPEC  base crossbars at +/- this
TOWER_X = -30.0    # SPEC  tower sits behind the pivot so the arm motor fits in front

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
