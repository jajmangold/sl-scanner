# CHANGELOG

Newest first. Terse. Tags: [hw] [code] [decision] [fix] [ref] [todo]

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
