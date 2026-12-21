#!/usr/bin/env python3
"""Plays the opening animation four ways on the Kindle. Lab must be open. --check only prepares.
1 as it is, 2 full flash when the window appears, 3 every picture drives all pixels, 4 white wipe before the window."""
import os, shlex, subprocess, sys, zlib
here = os.path.dirname(os.path.abspath(__file__))
raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "1.3", "-t", "1.4", "-i", here + "/../design/lock-preview.mp4", "-vf",
                      "fps=5,format=gray,lut=y='if(gt(val,110),255,0)'", "-f", "rawvideo", "-pix_fmt", "monow", "-"], stdout=subprocess.PIPE, check=True).stdout
code = open(here + "/bleed_kindle.py").read(); compile(code, "bleed_kindle.py", "exec")
packed = zlib.compress(raw, 6)
print(len(raw) / (134 * 1448), "pictures,", len(packed) // 1024, "KB")
if "--check" in sys.argv:
    open(sys.argv[sys.argv.index("--check") + 1], "wb").write(raw); sys.exit()
host = sys.argv[1] if len(sys.argv) > 1 else "kindle-usb"
sys.exit(subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", host, "python3 -c " + shlex.quote(code)], input=packed).returncode)
