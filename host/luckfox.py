"""Luckfox camera client: lock sensor settings, grab RAW frames over SSH.

Each grab streams one frame straight out of v4l2-ctl on stdout - no temp file.
Measured 2026-11-20: ~0.37 s capture (skip 4) + ~0.5 s transfer at 7.8 MB/s.
"""
import os

import paramiko

from rawio import H, STRIDE, W, unpack

FRAME_BYTES = STRIDE * H
SUBDEV = "/dev/v4l-subdev2"
FMT = f"--set-fmt-video=width={W},height={H},pixelformat=BG10"


class Luckfox:
    def __init__(self, host="172.32.0.93", user="root", pw=None):
        self.c = paramiko.SSHClient()
        self.c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        self.c.connect(host, username=user, password=pw or os.environ.get("LUCKFOX_PW", "luckfox"),
                       timeout=6, look_for_keys=False, allow_agent=False)

    def run(self, cmd):
        _, o, e = self.c.exec_command(cmd)
        out, err = o.read(), e.read()
        if o.channel.recv_exit_status() != 0:
            raise RuntimeError(f"{cmd!r} failed: {err.decode(errors='replace')}")
        return out

    def setup(self, exposure=680, gain=128):
        """Free the camera from rkipc and lock exposure/gain/flips. Returns readback."""
        self.run("pidof rkipc >/dev/null && { killall rkipc; sleep 2; killall -9 rkipc 2>/dev/null; }; true")
        self.run(f"v4l2-ctl -d {SUBDEV} -c horizontal_flip=1 -c vertical_flip=1 "
                 f"-c analogue_gain={gain} -c exposure={exposure}")
        return self.run(f"v4l2-ctl -d {SUBDEV} -C exposure -C analogue_gain").decode().strip()

    def grab(self, skip=4):
        """One RAW frame, captured after `skip` frames so a new pattern has settled."""
        buf = self.run(f"v4l2-ctl -d /dev/video0 {FMT} --stream-mmap=6 "
                       f"--stream-skip={skip} --stream-count=1 --stream-to=-")
        if len(buf) != FRAME_BYTES:
            raise RuntimeError(f"short frame: {len(buf)} of {FRAME_BYTES} bytes")
        return unpack(buf)
