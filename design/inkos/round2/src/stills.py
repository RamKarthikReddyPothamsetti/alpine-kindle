# stills.py OUT.ink SECONDS PICTURE.png ...: drawings one after the other, each with a clean flash, for ../kindle/play.c
import struct, subprocess, sys
out, n, pics = sys.argv[1], int(sys.argv[2]), sys.argv[3:]
b = b'INK1' + struct.pack('<HH', 6, 6 * n * len(pics))
for k, f in enumerate(pics):
    g = subprocess.run(['ffmpeg', '-v', 'error', '-i', f, '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], capture_output=True, check=True).stdout
    assert len(g) == 1072 * 1448, f
    bits = bytes(sum((g[i + j] < 128) << (7 - j) for j in range(8)) for i in range(0, len(g), 8))
    b += struct.pack('<HHHHH', 0xFFFF if k else 1, 0, 0, 1072, 1448) + bits + b'\0\0' * (6 * n - 1)
open(out, 'wb').write(b)
