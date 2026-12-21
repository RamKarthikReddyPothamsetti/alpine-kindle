#!/usr/bin/env python3
# mkpack.py NAME PROGRAM REST.bit [args...] : runs a clip program (PROGRAM REST.bit bn128.bin FRAMES_DIR args...) and completes the pack:
# out/packs/NAME/{pack.conf, rest.bit, rest.png, frames/NNN.bit, preview.mp4}. The frames folder is emptied of old .bit files first.
import os, subprocess, sys, glob
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import bits
name, prog, rest = sys.argv[1:4]; P = os.path.join(os.path.dirname(HERE), "out", "packs", name); F = os.path.join(P, "frames"); os.makedirs(F, exist_ok=True)
for f in glob.glob(os.path.join(F, "*.bit")): os.remove(f)
subprocess.check_call([os.path.join(HERE, prog), rest, os.path.join(HERE, "bn128.bin"), F] + sys.argv[4:])
fr = sorted(glob.glob(os.path.join(F, "*.bit"))); last = bits.read_bit(fr[-1])
open(os.path.join(P, "rest.bit"), "wb").write(last if rest == "-" else bits.read_bit(rest))
bits.write_png(os.path.join(P, "rest.png"), bits.read_bit(os.path.join(P, "rest.bit")))
open(os.path.join(P, "pack.conf"), "w").write("type=clip\nwidth=1072\nheight=756\nfps=4\nstill=rest.bit\nframes=frames/\n")
p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "monow", "-s", "1072x756", "-r", "4", "-i", "-", "-vf", "tpad=stop_mode=clone:stop_duration=3,format=yuv420p",
    "-r", "12", "-c:v", "libx264", "-crf", "16", "-preset", "fast", "-movflags", "+faststart", os.path.join(P, "preview.mp4")], stdin=subprocess.PIPE)
for f in fr: p.stdin.write(bits.read_bit(f))
p.stdin.close(); assert p.wait() == 0; print(name, len(fr), "frames")
