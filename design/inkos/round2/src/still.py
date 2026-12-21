# still.py PICTURE.png OUT.ink SECONDS: one drawing as a clip that stands still, for kindle/play.c
import struct, subprocess, sys
g = subprocess.run(['ffmpeg', '-v', 'error', '-i', sys.argv[1], '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], capture_output=True, check=True).stdout
assert len(g) == 1072 * 1448
bits = bytearray(134 * 1448)
for i, v in enumerate(g):
    if v < 128: bits[i >> 3] |= 128 >> (i & 7)
n = 6 * int(sys.argv[3])
open(sys.argv[2], 'wb').write(b'INK1' + struct.pack('<HH', 6, n) + struct.pack('<HHHHH', 1, 0, 0, 1072, 1448) + bits + b'\0\0' * (n - 1))
