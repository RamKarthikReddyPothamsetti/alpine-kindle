#!/usr/bin/env python3
"""Sends a piece of video to the Lab app as black-and-white pictures, over SSH.

  ./send.py VIDEO START SECONDS [--fps 5] [--host kindle-usb] [--invert] [--check]

Lab must be open on the Kindle with "Mac" tapped. --check converts without sending.
"""
import argparse, subprocess, sys, time

PIC = 1072 // 8 * 1448
a = argparse.ArgumentParser()
a.add_argument("video"); a.add_argument("start"); a.add_argument("seconds", type=float)
a.add_argument("--fps", type=float, default=5); a.add_argument("--host", default="kindle-usb")
a.add_argument("--invert", action="store_true"); a.add_argument("--check", action="store_true")
o = a.parse_args()
white, black = ("0", "255") if o.invert else ("255", "0")
vf = (f"fps={o.fps},scale=1072:1448:force_original_aspect_ratio=increase:flags=area,crop=1072:1448,"
      f"format=gray,lut=y='if(gt(val,110),{white},{black})'")
raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", o.start, "-t", str(o.seconds), "-i", o.video, "-vf", vf,
                      "-f", "rawvideo", "-pix_fmt", "monow", "-"], stdout=subprocess.PIPE, check=True).stdout
pics = [raw[i:i + PIC] for i in range(0, len(raw) - PIC + 1, PIC)]
print(f"{len(pics)} pictures, {len(raw) % PIC} bytes left over")
if o.check or not pics:
    sys.exit(0 if pics else 1)
# The test for a pipe matters: without it, cat would create an ordinary file there.
p = subprocess.Popen(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", o.host,
                      "[ -p /run/lab.pipe ] || { echo 'Lab is not open on the Kindle' >&2; exit 1; }; cat > /run/lab.pipe"],
                     stdin=subprocess.PIPE)
try:
    t = time.time()
    for n, pic in enumerate(pics):
        time.sleep(max(0, t + n / o.fps - time.time()))
        p.stdin.write(b"LAB1" + pic); p.stdin.flush()
    p.stdin.close()
except BrokenPipeError:
    pass
sys.exit(p.wait())
