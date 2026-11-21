#!/bin/sh
# Lock sensor settings and grab RAW frames, bypassing the ISP.
# usage: grab.sh <exposure_lines> <gain(128=1x)> <count> <outprefix>
# Kills rkipc (stock RTSP app owns the camera).
set -e
EXP=${1:-680}; GAIN=${2:-128}; N=${3:-1}; OUT=${4:-/tmp/f}
S=/dev/v4l-subdev2
pidof rkipc >/dev/null 2>&1 && { killall rkipc; sleep 2; killall -9 rkipc 2>/dev/null || true; }
v4l2-ctl -d $S -c horizontal_flip=1 -c vertical_flip=1 -c analogue_gain=$GAIN -c exposure=$EXP
i=0
while [ $i -lt $N ]; do
  v4l2-ctl -d /dev/video0 --set-fmt-video=width=2304,height=1296,pixelformat=BG10 \
    --stream-mmap=6 --stream-skip=4 --stream-count=1 --stream-to=${OUT}_$i.raw >/dev/null 2>&1
  i=$((i+1))
done
v4l2-ctl -d $S -C exposure -C analogue_gain
