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
- Miracast receiver ON the projector = com.bozee.usbdisplay ("Screen Cast" tile). Not the Softwinner one.

## PROJECTOR (HY300 Ultra, verified 2026-11-22)
- 192.168.68.85 (MAC 20:90:b0:04:b3:a8). Allwinner H723, 1 GB, Android 14 userdebug, 32-bit userland.
  Old note ".54, no open ports" was WRONG: .54 = c8:2e:18 = an Espressif/ESP32.
- adb over wifi, port 5555, NO auth prompt, shell = ROOT. adb = C:\Users\Josh\platform-tools\adb.exe.
- Setup = `board/hy300-prep.sh` (header says how). Re-run after factory reset / firmware update.
  Does: keystone identity, PQ neutral, never sleep, bloat disabled. Originals in board/hy300-backup-20261122/ (gitignored, has device secrets).
- Keystone: HWC applies `persist.vendor.hwc.keystone.debug` at boot. Must be 0,0,0,0,0,0,0,0 or every pattern is resampled.
- PQ: /data/vendor/tvconfig/pqcontrol_custom_setting.xml, read by tvserver at boot. Shipped in VIVID:
  dci=3 (dynamic contrast, kills phase), tnr=2 (temporal NR, blends frames), sharpness 60. Now mode custom, all off.
- NEVER disable com.jm.jmlauncher: framework starts HOME.JM -> it -> eusfu launcher. Without it: stuck on FallbackHome.
- Bootloader unlocked, SELinux permissive. dm-verity DISABLED, /system RW via overlayfs (writes live in /mnt/scratch).
  Undo everything on /system: `adb enable-verity` + reboot. Boot partitions (slot _a) dumped in backup/partitions.
- Phone-home blocked: hosts (jiumaoos, v8ying) + `board/hy300/scanner.rc` -> scanner-net.sh (iptables REJECT on
  hardcoded IPs) at boot. NOT blocked: remote.usbdisplay.cn = Bozee/Miracast, may licence-check.
- Bloat APKs deleted from /system + uninstalled (fb, shellservice, Update, appstore, clearmemory, ...).
- After factory reset: hy300-prep.sh. After OTA/enable-verity: also disable-verity, remount, push board/hy300/*.
- Wifi adb = anyone on the LAN gets root on it. Known, accepted for the scanner.

## PROJECTOR LINK = ADB (verified 2026-11-22). Miracast/HDMI = fallback only.
- `--monitor adb` (or `adb:<ip:port>`, or env SL_PROJECTOR). No Win+K, no H.264, native 1280x720.
- `board/slproj/SlProj.java` runs on the HY300 via app_process (root, no APK): own SurfaceControl layer,
  layer stack 0, z MAX, software blit 1:1. stdin `g <file>` -> `ok <ms>`. Exits -> launcher back.
- Patterns pushed once as raw grey `<sha1>.gray` to /data/local/tmp/slproj/p, cached across runs.
- Verified: all 52 scan patterns pixel-exact by screencap (incl. phase levels). ~55 ms/frame round trip.
  Luckfox sees 100% of a black->white step with settle 0 + skip 0 (grab startup ~0.4 s covers it). `--settle 0`.
- Build: `sh board/slproj/build.sh` -> slproj.dex (committed, 5 KB). Needs ~/tools: jdk17, build-tools-34 (d8),
  android-34/android.jar. setLayerStack is hidden -> reflection.
- Lamp: `python host/projector.py lamp off|on` (/sys/class/backlight/tv bl_power 4/0). Android + adb stay up.
  AdbProjector turns it ON when opened. Reboot = on. Verified: white pattern reads black-frame level with it off.
  NOT KEYCODE_SLEEP/POWER: real standby drops wifi, only the remote/button wakes it.
- NEVER `stop` / stop surfaceflinger on the HY300: wifi dies with system_server, box reboots.
  fb0 is NOT scanned out (tested: no change live, dark with SF stopped).
- Stock image viewer (softwinner imageParser) also pixel-exact but ~1 s/frame (singleTask, needs am start -S). Rejected.

## LAYOUT
- `board/grab.sh` - runs on Luckfox. Lock exposure, grab N raw frames. Manual use.
- `host/rawio.py` - unpack packed 10-bit, Bayer planes.
- `host/luckfox.py` - SSH client. setup() kills rkipc + locks exp/gain. grab() streams 1 frame.
- `host/projector.py` - full-screen window on monitor N. DPI-aware. Run it to list monitors.
  `AdbProjector` = HY300 over adb. `open_projector("adb"|N)` picks one. scan.py preloads patterns if it can.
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
`python host/scan.py --monitor adb --settle 0` -> `python host/decode.py scans/<dir>`
(HDMI/Miracast fallback: `python host/projector.py` to find N, then `--monitor N`.)
Calib once: `python host/calibrate.py capture --monitor N --square S` -> `... solve scans/calib-<t> --square S`
Then: `python host/triangulate.py scans/<dir> --calib scans/calib-<t>/calib.npz`
