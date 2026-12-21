#!/usr/bin/env python3
"""Shows a grey picture (P5 PGM, 1072 x 1448) on the Kindle's whole screen, with one clean flash: tools/picture.py FILE.pgm
It lies over whatever is open, until something is touched or drawn there. Nothing is saved on the Kindle."""
import re, shlex, subprocess, sys, zlib
KINDLE = r'''
import fcntl, mmap, os, struct, sys, zlib
W, H, S = 1072, 1448, 1088
raw = zlib.decompress(sys.stdin.buffer.read())
fd = os.open("/dev/fb0", os.O_RDWR); fb = mmap.mmap(fd, S * H)
for y in range(H): fb[y * S:y * S + W] = raw[y * W:(y + 1) * W]
fcntl.ioctl(fd, 0x4048462E, struct.pack("<4I5IiI7I", 0, 0, W, H, 2, 1, 92001, 1, 2, 0x1000, 0, *[0] * 7))   # GC16, whole screen, the display's own temperature
fcntl.ioctl(fd, 0xC008462F, struct.pack("<2I", 92001, 0))
print("shown,", "every dot as sent" if all(fb[y * S:y * S + W] == raw[y * W:(y + 1) * W] for y in range(H)) else "but the screen memory differs")
'''
data = open(sys.argv[1], "rb").read(); m = re.match(rb"P5\s+(\d+)\s+(\d+)\s+(\d+)\s", data)
if not m or [int(n) for n in m.groups()] != [1072, 1448, 255]: sys.exit("not a grey picture of 1072 x 1448")
sys.exit(subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "kindle-usb", "python3 -c " + shlex.quote(KINDLE)], input=zlib.compress(data[m.end():])).returncode)
