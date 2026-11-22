# AGENTS.md

CAVEMAN MODE. Short lines. No essays. No fluff.

## WHAT
Structured-light 3D scanner. Luckfox Pico Ultra (RV1106) + SC3336 camera.
Projector shows patterns. Camera grabs RAW. PC (or board) decodes.
Later: Z axis (500mm rail, 1610 screw, S57B FOC) + turntable.

## RULES
1. Read `CHANGELOG.md` FIRST. Every session. No exceptions.
2. Write `CHANGELOG.md` LAST. Every change. Every decision. No exceptions.
3. One line per note. Terse. Facts only.
4. Log DECISIONS too, not just code. Say WHY in <=10 words.
5. No new files unless needed. Keep repo tight.
6. No guessing. Test on real hardware. Report what you actually ran.
7. Never scan from the RTSP stream. HEVC wrecks fringes. RAW only.
8. Never trust ISP output for decoding. AE/AWB/gamma/sharpen = nonlinear.
9. Unsure? Ask. Do not invent hardware facts.
10. No AI attribution in commits, PRs, comments. Author = Josh.

## BOARD
- Login: `root@172.32.0.93` over USB RNDIS. PC side static 172.32.0.100/16.
- Stock Buildroot, kernel 5.10.160. ~150 MB free RAM. 1x Cortex-A7.
- `rkipc` = stock RTSP app. Owns the camera. Kill it before RAW capture.
  `RkLunch-stop.sh` did NOT stop it. `killall rkipc` did.
- No HDMI. Display out is DPI (RGB panel) only. No CAN controller.

## CAMERA (verified 2026-11-20)
| Thing | Value |
|---|---|
| Sensor | SC3336, i2c-4 @0x30, `/dev/v4l-subdev2` |
| RAW node | `/dev/video0` (stream_cif_mipi_id0), bypasses ISP |
| Format | BG10 2304x1296, packed 4px/5B, stride 3072 |
| Black level | ~64 counts (of 1023) |
| Linearity | 2x exposure -> 1.95x, 1.98x signal (black-subtracted) |
| Repeatability | frame mean delta 0.00-0.01 at fixed settings |
| Rate | 25 fps RAW, VTS 1632 -> 1 line ~24.5 us |
| Exposure | `exposure` in lines, max = VTS-8. Raise `vertical_blanking` for longer |
| Gain | `analogue_gain`, 128 = 1x |
| Flips | `horizontal_flip`/`vertical_flip`. Change Bayer phase. SET THEM, don't assume |

DLP projector: exposure = whole multiple of its frame period or you get bands.
60 Hz -> 680 lines = 16.7 ms.

## ARCHITECTURE
PC drives projector over HDMI (2nd monitor, full-screen window).
PC asks Luckfox for a RAW frame per pattern over SSH. PC decodes.
Why: HDMI = exact pixels + PC knows what is shown. No slideshow, no sync guessing.
Miracast WORKS too (verified 2026-11-21, projector = HY300 Ultra Android, Win+K, Extend):
- Comes up 800x600. Force 1280x720 with win32api.ChangeDisplaySettingsEx on the
  "Miracast display port driver" device. Mode list: 640x480..1280x720.
- `--settle 0.3`. 0.05 s showed stale frames at 720p.
- No open ports on the projector (no adb). Miracast is the only network path.

## LAYOUT
- `board/grab.sh` - runs on Luckfox. Lock exposure, grab N raw frames. Manual use.
- `host/rawio.py` - unpack packed 10-bit, Bayer planes.
- `host/luckfox.py` - SSH client. setup() kills rkipc + locks exp/gain. grab() streams 1 frame.
- `host/projector.py` - full-screen window on monitor N. DPI-aware. Run it to list monitors.
- `host/patterns.py` - Gray code (normal+inverse) + N-step phase, both axes.
- `host/scan.py` - project + grab every pattern -> scans/<time>/*.npy + meta.json.
- `host/decode.py` - scan dir -> camera px -> projector px maps (decoded.npz).
- `host/selftest.py` - synthetic end-to-end decode check. No hardware.
- `host/calibrate.py` - checkerboard calib. `capture` (interactive, 1 full scan per pose) / `solve`.
  Corners from the white frame, projector corners by local homography on decoded maps (Moreno-Taubin).
  Drops outlier poses (> 3x median). Projector: no tangential, no k3.
- `host/calibtest.py` - synthetic calib check: barrel camera + off-centre projector. ~3 GB temp, 5 min.
- `host/triangulate.py` - decoded scan + calib.npz -> cloud.ply, mm, camera frame. `--plane` = flatness.
- `host/grab.py` - quick one-off grab.

## CALIBRATION RULES
- Board: 9x6 INNER corners, flat (glued to glass/MDF), matte. Measure the square with calipers.
- Board must sit fully inside the projected light. A light edge across it ruins that pose.
- ~15 poses. Tilt +-35 deg, vary distance over the depth of field, and push it into ALL corners
  of the projected area - lens model is only good where corners were (synthetic: 79 um flat vs 22 um floor).
- Auto keystone OFF. Re-calibrate after touching focus, zoom, the close-up lens or either mount.

## CAD (cad/)
- `params.py` = every dimension, tagged SPEC/MEASURED/VENDOR/ASSUMED/DERIVED. Only place a number lives.
- `freecadcmd build.py` -> checks -> `scanner.FCStd` + `report.txt`. Refuses to save on any FAIL.
  Options by env only: `SL_THETA` (arm angle drawn), `SL_OUT`. freecadcmd takes no args. stdout is swallowed - read report.txt.
- Checks: 1 solid per part | no overlap in fixed or head set | arm sweep THETA_MIN..MAX keeps CLEAR |
  projector + camera cones (to the part envelope) unblocked at every angle | arm motor torque >= 2x |
  printed parts support-free (<=45 deg) + fit the bed | arm roll change 0->90 at the part edge <= 20 um. PASS -> `stl/*.stl` in print orientation.
- Printed part list + print orientation = `PRINTED` in params.py. New printed part -> add it there.
- `python topopt.py --part clamp|hub [--vf 0.25] [--solid-only]` (host, numpy/scipy/pyamg/contourpy) -> `<part>_topo.json`.
  build.py applies it if present (`SL_TOPO=0` = solid). Hub needs `hub_loads.json` from a build first.
  Clamp topo is committed. Hub stays solid (topo cost 40% stiffness for 18% material). Re-run after ANY param change.
- `python render.py <port> files...` = host-side, renders through a FreeCAD GUI. Never push it into FreeCAD.
- Layout: turntable (NEMA17, 1:5 GT2) + arm pivoting about a Y line through the part centre
  (S57B, 1:5 GT2). Head = projector IN its stand, rolled 90 (base -> side plate, -Y), clamp grips base + cylinder;
  camera on a bracket off the clamp floor. ALL structure = 1/2" EMT (no 2020): arm through a 36 mm hub block,
  head cross tube, base rails + crosses (stacked), tower + outrigger. Arm pivot on 2x KFL08, 56 mm apart.
  Turntable rides on 3 skate bearings under its rim; KFL08 on a pedestal only centres the shaft. Image is portrait (110 across). No Z rail.
- Before printing ANYTHING: measure every ASSUMED in params.py. WD + FOV_W set the whole head.

## RUN
`python host/projector.py` (find N) -> `python host/scan.py --monitor N` -> `python host/decode.py scans/<dir>`
Calib once: `python host/calibrate.py capture --monitor N --square S` -> `... solve scans/calib-<t> --square S`
Then: `python host/triangulate.py scans/<dir> --calib scans/calib-<t>/calib.npz`
