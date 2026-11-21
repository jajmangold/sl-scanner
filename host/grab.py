"""Grab RAW frames from the Luckfox over SSH and unpack them.
usage: python host/grab.py [exposure_lines] [gain] [count]
"""
import os
import sys

import numpy as np
import paramiko

from rawio import unpack

HOST, USER, PW = "172.32.0.93", "root", os.environ.get("LUCKFOX_PW", "luckfox")
HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    exp, gain, n = (int(a) for a in (sys.argv[1:] + ["680", "128", "1"][len(sys.argv) - 1:])[:3])
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(HOST, username=USER, password=PW, timeout=6, look_for_keys=False, allow_agent=False)
    sftp_free_cat = lambda cmd: c.exec_command(cmd)[1].read()
    script = open(os.path.join(HERE, "..", "board", "grab.sh"), "rb").read()
    stdin, out, err = c.exec_command(f"cat > /tmp/grab.sh && sh /tmp/grab.sh {exp} {gain} {n} /tmp/f")
    stdin.write(script)
    stdin.channel.shutdown_write()
    print(out.read().decode(), err.read().decode(), end="")
    for i in range(n):
        img = unpack(sftp_free_cat(f"cat /tmp/f_{i}.raw"))
        np.save(f"frame_{i}.npy", img)
        print(f"frame_{i}.npy mean {img.mean():.1f} max {img.max()}")
    c.exec_command("rm -f /tmp/f_*.raw")


if __name__ == "__main__":
    main()
