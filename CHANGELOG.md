# CHANGELOG

Newest first. Terse. Tags: [hw] [code] [decision] [fix] [ref] [todo]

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
