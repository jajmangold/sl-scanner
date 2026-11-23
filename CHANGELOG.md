# CHANGELOG

Newest first. Terse. Tags: [hw] [code] [decision] [fix] [ref] [todo]

## 2026-11-22 (lamp control)
- [hw] KEYCODE_SLEEP = true standby: wifi off, adb gone, needs remote. Unusable as "lamp off".
- [hw] /sys/class/backlight/tv (0..100). brightness 0 or bl_power 4 -> white frame = black-frame level on camera
  (325 -> 103.5). Android stays Awake, adb fine, holds >5 s. Using bl_power 4 (powerdown, not dim).
- [code] projector.py lamp(on) + `python host/projector.py lamp off|on`. AdbProjector forces lamp on at open.

## 2026-11-22 (adb projector link)
- [decision] Projector link = adb + on-device helper, not Miracast. Why: no H.264, native px, no Win+K, faster.
- [hw] fb0 dead end: writes invisible with SF live; stopping SF blanks it, kills wifi, box reboots.
- [hw] Stock imageParser viewer: pixel-exact (245->246 on one phase level) but 1 s/frame. Rejected.
- [code] board/slproj: SlProj.java (app_process, SurfaceControl top layer, stdin protocol) + build.sh (javac+d8).
  Toolchain in ~/tools: Temurin 17.0.21.1, build-tools 34, platform-34-ext7_r03 (sha verified).
- [code] projector.py AdbProjector + open_projector(); scan/calibrate `--monitor adb`; scan preloads patterns.
- [hw] All 52 patterns pixel-exact by screencap. 55 ms/frame. Settle 0 + skip 0 already 100% of a B->W step.
- [hw] First adb scan: 48 s (Miracast 61 s). Valid 44.5%, local resid 0.27 x / 0.20 y px rms
  vs Miracast scan 17.6%, 0.31 / 0.27 (same metric, 9x9). Different scenes + old PQ/keystone -> not adb alone.
- [todo] Calibrate over adb.

## 2026-11-22 (projector cleanup)
- [hw] Projector = 192.168.68.85, HY300 Ultra, H723. adb :5555 open, no auth, root. Old ".54 no ports" = an ESP32.
- [fix] Keystone was NOT identity: vertical 19/11 baked into HWC. Zeroed incl persist.vendor.hwc.keystone.debug.
- [fix] PQ was VIVID: DCI 3, TNR 2, SNR 1, sharpen 60, black-ext. All off, mode custom. TNR likely = the stale frames at settle 0.05.
- [code] board/hy300-prep.sh: re-applies keystone/PQ/no-sleep/debloat. Verified across 3 reboots.
- [decision] Disabled (not uninstalled): eusfu appstore (silent installer), OTA, clearmemory, HTC screensaver,
  Netflix wrapper, Office, JMFactory, define.shellservice, dreams, music. Why: RAM, no surprise updates/kills.
- [fix] Disabling com.jm.jmlauncher stuck boot on FallbackHome (HOME.JM shim). Kept enabled. Needs `pm enable --user 0`.
- [hw] Miracast receiver = com.bozee.usbdisplay (19 min fullscreen in usage stats). Kept.
- [todo] Re-scan over Miracast with new PQ; retry --settle 0.05 (TNR gone). Then calibrate.
- [hw] Already root (adbd uid 0, su, bootloader unlocked/orange, SELinux permissive). Dumped vbmeta*/boot/init_boot/
  vendor_boot/dtbo _a, hashes match device.
- [decision] disable-verity + overlayfs remount, not Magisk. Why: enough for firewall + debloat, no brick risk.
- [code] board/hy300/scanner.rc + scanner-net.sh: iptables REJECT 120.26.86.122, 8.138.18.183, 123.207.77.74 at boot.
  hosts: jiumaoos.com, v8ying.com. Phone-home traced by tcpdump; all from uid 1000 (can't block per-app).
- [decision] remote.usbdisplay.cn (47.99.216.236:8092) left open. Why: it's the Miracast app, may licence-check.
- [hw] Verified after reboot: rules in, deleted apps gone, launcher + Bozee up, keystone 0, PQ neutral, no CN conns.
- [todo] Josh: test Win+K cast. If fine, consider blocking usbdisplay.cn too and re-test.

## 2026-11-22 (turntable)
- [decision] Turntable plate rides on 3 skate bearings (608) under its rim, r 58, at 330/90/210 deg. Why: three
  steel rollers set the plane; a single shaft in printed seats let the part tilt. Angles = 120 apart, symmetric
  about the motor, >= 28 mm from the belt (tangent lines computed).
- [decision] Shaft only CENTRES now: one KFL08 on a printed pedestal (set screw = plate height). Printed 608
  housing gone. Printed: pedestal (pocket on top) + 3 roller brackets (axle holes teardrop, roof up).
- [fix] Cone check: cones minus the plate's exact shadow from the lens / camera (ruled loft, disc -> 4x image).
  Camera cone "hit" roller 0 at 32-42 deg through the plate. Verified: same spot ABOVE the plate still caught.
- [hw] build PASS all checks at 5/45/90. KFL08 count used: 3 (2 pivot + 1 turntable). KP08 spare.

## 2026-11-22 (all conduit)
- [decision] No 2020 left. Base rails + crosses, tower, outrigger, head cross bar -> 1/2" EMT (Josh's call).
- [code] Base: rails along X, crosses stacked ON them (round tubes can't share a level at a corner), deck on the
  crosses. Outrigger at cross level, sits on the -Y rail; tower stands on it, against the arm-mount spacer.
  Joints = printed clamps, NOT modelled yet. Frame bottom -90 -> -106 (stacking).
- [hw] build PASS: 1.20 kg, 2.4x torque, arm roll 3.5 um. Envelope X428 x Y357 x Z452.

## 2026-11-22 (pivot bearings)
- [hw] Josh has KFL08 + KP08 units and skate bearings (608). Dims: KFL08 Simply Bearings table (48x27, bolts 36,
  depth 12.5, flange 4, M4); KP08 Handson datasheet (L55 J42 A13 H15 H2 29, M4).
- [decision] Arm pivot: printed 608 pockets 19 mm apart -> two KFL08 on a 60 mm block (~56 mm between inserts).
  Why: metal seats (no PETG creep under 0.8 N.m), set screws lock the shaft axially (nothing did), ~3x less rock.
- [code] Flanges flat on the block faces, bosses in pockets (bed-side pocket gets a 45 deg cone). Long axis X
  clears the arm motor; TOWER_X -30 -> -36 clears the flange. Spacer between outer flange and tower.
- [hw] build PASS, tightest sweep gap hub <-> kfl08_inner 3.00 mm (KFL_GAP = CLEAR). Envelope Y 354 -> 357.
- [todo] Motor face now 12 mm behind the pulley plane: pulley needs ~20 mm of S57B shaft. MEASURE the shaft.
- [todo] KP08 + skate bearings: turntable (shaft in KP08/KFL08, rim on 3 skate bearings) - not done.

## 2026-11-22 (arm + hub)
- [decision] Arm bar 2020 -> 1/2" EMT. Why: head CG 82 mm beside the arm twists it; open 2020 profile is weak
  in torsion. Roll change THETA 0->90 at the part edge: 2020 163 um (J ASSUMED 1200 mm4) -> EMT 3.6 um. Lighter too.
- [code] build check 7: arm roll change at the part edge <= ARM_POSE_MAX 20 um. build writes hub_loads.json.
- [hw] topopt.py --part hub --solid-only: 6 mm hub plate bent 8.1 mrad at the arm root = 1.7 mm at the part edge.
  THE weak link, not the clamp or the arm.
- [fix] Hub -> 36 mm deep block, EMT slides through a teardrop channel (prints -Y up, no supports).
  98 urad = 21 um at the part edge. +0.14 kg on the pivot, torque unchanged (2.4x).
- [decision] Hub NOT topology-optimised: vf 0.4 removed only 18% (flange + tube walls are passive) and cost 40%
  stiffness (21 -> 32 um). Mass on the pivot buys nothing. --part hub stays for re-runs.
- [code] topopt.py generic: Model(problem), clamp_problem / hub_problem. Clamp solid result reproduced exactly.
- [todo] Hub model fixes the flange rigid. Real chain adds pulley flange, shaft, 608 play + short (19 mm) span.

## 2026-11-22 (topology optimisation)
- [code] cad/topopt.py: SIMP p=3 on 8-node hex voxels (3 mm) of the clamp, pyamg-CG, OC + 7 mm density filter.
  EXTRUSION constraint (1 var per vertical column) -> walls vertical -> support-free. Projector = rigid body (RBE2)
  on every node it touches, optimiser picks the ribs. Gravity at THETA 0 and 90. Bolted over the 2020 bars.
  Passive: side plate, base seat, camera pad, bar strips. -> clamp_topo.json, build.py extrudes + intersects.
- [decision] No ML/transformer topopt. Why: trained on 2-D toy domains, no passive/overhang constraints, fast not better.
- [hw] SOLID clamp deflects <0.5 um under the projector. Camera-vs-projector shift THETA 0->90 = 0.34 um. Clamp
  stiffness is irrelevant to calibration (79 um). Real compliance is elsewhere (2020 arm, 608s, belt) - not modelled.
- [hw] vf 0.25 of design columns -> clamp 52% of its voxel volume, compliance +18%, cam-vs-proj shift 0.41 um.
  Shape: spine on the cross bar, cradle only +-40 mm round the swivel, arm out to the camera pad.
- [hw] build PASS: moving mass 1.23 -> 1.08 kg, torque margin 2.0x -> 2.4x. E=2000 MPa ASSUMED.
- [todo] Loads are gravity only. Bolt torque, handling knocks and unilateral contact (cylinder can lift) not modelled.

## 2026-11-22
- [code] Check 6: every printed part, in its print orientation, has NO down-facing surface past 45 deg
  (bed face excepted) and fits the Q1 Pro bed. build writes cad/stl/*.stl already oriented, mesh closed + manifold.
- [fix] Check 6 caught 3: arm_mount bed-side 608 pocket ceiling (316 mm2) -> 45 deg cone. hub pulley hung off a
  30 mm boss -> 68 mm flange (also keeps the belt on), plate grown to carry it. clamp base ring stuck out
  sideways from the wall -> U block off the floor with a teardrop seat (45 deg flanks).
- [decision] No EMT needed. 2020 already carries every span; all printed parts fit the bed (biggest: clamp 140x217x112).
- [hw] Torque margin now exactly 2.0x (1.23 kg). On an ASSUMED 1.0 N.m S57B. Lighten the clamp before adding mass.
- [decision] Projector stays IN its stand. Why: no disassembly, clamp locks the friction swivel.
- [decision] Stand rolled 90 deg, base faces -Y onto a side plate. Upright = +87 mm tall, hub hit outrigger, 1.8x torque.
- [code] Head: projector = cylinder + yoke + base (1 solid). clamp = floor plate + side plate + base ring + 2 cradles.
- [hw] Cost of the roll: image PORTRAIT, 110 across x 195 tall. Part 120 dia -> outer 5 mm lit only as the turntable turns.
- [fix] Cone check aimed at the part envelope outline (capped by image), not the whole image. Portrait light
  under the turntable top blocks nothing.
- [hw] build PASS: sweep min 4.00 mm, mass 1.20 kg, 2.44 N.m at 6 deg -> 2.1x. Envelope X429 x Y354 x Z436.
- [todo] Measure: base disc dia + thickness, swivel axis height above base bottom, yoke arm width, cylinder dia/length, lens offset.

## 2026-11-21 (real dimensions)
- [ref] Camera: Luckfox drawing "SC3336 3MP Camera (B)" - PCB 25x24x1.2, holes 21 x 13.5, lens d14,
  lens front -> PCB back 23.95, focus 10 cm..inf, 12 g. Lens axis ~4 mm off PCB centre (scaled from drawing).
- [ref] Luckfox Pico Ultra: 50x50, R2 corners, 4 holes on a 45.10 square (Waveshare outline drawing). Height not given.
- [ref] Projector = HY300 Ultra clone: CYLINDER on a U swivel stand, lens off-centre. 94.8x177x94.8 incl stand,
  0.4..0.54 kg, throw 0.80 D:W, smallest image 40" (~0.71 m). Sources disagree - measure.
- [decision] Throw 0.80 is wide: +4 alone -> ~185 mm / 230 mm image. Stack +4 +1 = +5 -> WD 156, FOV 195x110,
  152 um projector px. (Old advice "+4 -> 120 wide" assumed throw ~1.25.) +10 -> ~88 mm / 110 mm for coupons.
- [code] params: WD/FOV now DERIVED from throw + diopters. Projector modelled as cradled cylinder.
- [fix] Heavier projector -> arm torque 1.8x FAIL at 1:4. Hub pulley 80T -> 100T (1:5): 2.3x, all checks PASS.
  Envelope over sweep now X430 x Y354 x Z436.

## 2026-11-21 (calibration)
- [code] calibrate.py (capture/solve), triangulate.py, calibtest.py. scan.py loop -> capture() for reuse.
- [hw] Synthetic, 15 poses: cam f 0.008 %, proj f 0.04 %, proj c 0.2 px, R 0.06 deg, T 0.08 mm.
  Flat plane 79 um rms vs 22 um with the TRUE calib (decode floor). Gap = camera distortion off the board's coverage.
- [fix] Projector tangential dist free -> it absorbed a 68 px principal-point error. Now zero/fixed.
- [fix] One bad pose (board across the light edge, 2.1 px) took the plane from 84 to 354 um. solve() drops outlier poses.
- [todo] Print board, real calibration, then a flat-target check with triangulate --plane.

## 2026-11-21 (later)
- [hw] Projector identifies as HY300 Ultra (Android), wifi 192.168.68.54, no open TCP ports.
- [hw] Macro element focuses at ~50 mm -> ~+20 D. Too strong (FOV ~40, DOF ~mm). [todo] buy 49 mm close-up set, +4 main.
- [decision] Miracast reversed from rejected to usable: first real scan over it decoded cleanly.
- [hw] Ceiling scan, Miracast 1280x720, exp 1600 gain 256, settle 0.3: 52 frames in 61 s, Gray code 0 outliers >2 px,
  local phase residual 0.29 px x / 0.30 px y rms (dim, defocused, 2x gain). Ceiling crease shows as a step.
- [fix] Miracast monitor defaults 800x600; set 1280x720 via ChangeDisplaySettingsEx.
- [fix] decode.py: Gray bits finer than period/2 dropped (blur out first), fringe picked from the 8 px cell centre,
  + fringe-modulation gate. Room scan valid 2.1% -> 17.6% (of 22.6% lit), ceiling 24 -> 32%. Selftest unchanged 0.027 px.
- [ref] Camera lens (Luckfox wiki/Waveshare): 3.95 mm F2.0, HFOV 84 / VFOV 44, distortion <33%. ~1630 px focal at centre.
- [decision] Self-cal from one scan FAILS (room dominated by wall plane -> F ill-posed, focals run to bounds). Need real calibration.

## 2026-11-21
- [decision] Purpose = metrology for the WEN 33013 (X2D) mill: QA coupons + reverse-engineering removed parts. Agent loop edits wen33013.toml compensation only.
- [decision] Scan envelope 120 dia x 80 mm. No Z rail (500 mm 1610 overkill + back-drives). Turntable + arc arm instead.
- [decision] Rejected delta: platform stays level, translation adds little view coverage.
- [decision] Projector = Xorytin mini, native 720p LCD, 0.4 kg. Auto keystone MUST be off. Focus via close-up lens.
- [hw] Close-up: Acouto 0.35x fisheye 49 mm, rear macro element "50 mm" -> likely +12..+20, too strong for 120 FOV. [todo] measure WD + image width with it on the projector.
- [code] cad/: params.py, build.py (5 checks), render.py, gt2.py (copied from wen33013-x-drive).
- [fix] build caught: tower overlapped outrigger; hub plate 1 mm from arm motor pulley face (AXIAL_GAP 3->4); 280 mm TT belt put motor pulley under plate edge (-> 300 mm, gap 10.15).
- [fix] headless-saved Part::Feature opens HIDDEN in the GUI. build.py sets Visibility=True.
- [hw] build PASS: sweep 5..90 deg min gap 4.00 mm; cones clear; head 0.80 kg, 1.42 N.m max at 8 deg -> 0.356 N.m at motor, 2.8x on an ASSUMED 1.0 N.m S57B.
- [hw] envelope over sweep X393 x Y349 x Z400. 94 um projector px on the part at FOV 120.
- [todo] Measure: projector W/H/D + lens offset, WD, FOV_W, camera + Luckfox boards, S57B torque.
- [todo] Not yet modelled: belts, bolt holes, feet, cable path, arm home/hard stops, TT motor mount.

## 2026-11-20 (later)
- [decision] Projector driven by PC over HDMI, Luckfox stays camera. Why: exact pixels, no sync guessing.
- [decision] Rejected: AirPlay/Miracast (no sender on board, video compression, ~1s jitter).
- [decision] Rejected: USB webcam VID 1B3F:1167. Exposure set accepted then IGNORED (DSHOW + MSMF), AWB fixed on, raw only 720p YUYV.
- [decision] ESP32-CAM (OV2640) possible later as 2nd view. 8-bit, wifi slow. Not primary.
- [code] luckfox.py, projector.py, patterns.py, scan.py, decode.py, selftest.py.
- [code] Patterns: white, black, Gray full-res +inverse, 4-step phase period 16. Both axes. 52 frames at 1280x720.
- [code] Decode on raw Bayer mosaic, no demosaic. Inverse compare + atan2 cancel per-pixel filter gain.
- [hw] selftest: rms err 0.018 px (gamma 1.0), 0.027 px (gamma 2.2), max 0.2 px, 97% valid. Gamma LUT not needed yet.
- [hw] projector window pixel-exact: screenshot diff 0 px on 1920x1080 monitor incl 1-px gray0 stripes.
- [hw] grab() streams v4l2-ctl stdout over SSH: 0.82 s/frame steady. ~50 s per 52-pattern scan.
- [hw] Board load avg ~10 is ~10 idle D-state rockit kthreads (vlog, venc, vpss...). CPU ~80% idle. Harmless.
- [todo] First real scan when projector on HDMI. Check projector native res = Windows mode.
- [todo] Calibration: camera + projector intrinsics + stereo extrinsics. Then triangulate.

## 2026-11-20
- [hw] Board up over USB-C: RNDIS + ADB. Board 172.32.0.93, PC set to 172.32.0.100/16 on "Ethernet 2".
- [hw] Default creds root/luckfox still set. Change later.
- [fix] Camera first boot: SC3336 + MIS5001 both "sensor id 000000 ret -5". Cable. Reseated twice -> SC3336 detected (chip id 0xcc41).
- [hw] rkipc streams rtsp://172.32.0.93/live/0, HEVC. First frame after join is grey (no ref frame). Viewing only.
- [hw] RAW capture /dev/video0 BG10 works with rkipc killed. Packed 10-bit, stride 3072.
- [hw] Manual exposure + gain stick. Linear: 200->400->800 lines gave x1.95, x1.98 above black ~64.
- [hw] Repeat frames at fixed settings: mean delta <=0.01, per-pixel diff ~1 count. No hidden AE.
- [hw] RAW rate 25 fps at vblank 336 -> ~24.5 us/line.
- [hw] SSH cat of one 4 MB frame takes seconds. Fine for bring-up, too slow for 30+ patterns. [todo] socket server on board.
- [hw] Board has DPI display only (card0-DPI-1), no HDMI, no CAN, USB-C is peripheral mode.
- [decision] Decode from RAW, never ISP/RTSP. Why: ISP nonlinear, HEVC kills fringes.
- [decision] Repo private for now. MIT later, Josh's call when it goes public.
- [todo] Projector link. Unknown model. Options: DLNA push of PNGs, HDMI from another box. Measure, don't assume.
- [todo] Motion: S57B Z (CAN, needs host) + turntable stepper. Host undecided.
