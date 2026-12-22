"""Pictures of the tests, without any library. pic.py keep A.pgm B.png | same A.pgm B.png (how many dots differ) | beside OUT.png A.pgm ..."""
import struct, sys, zlib
def pgm(n):
    d = open(n, "rb").read(); h = d.split(b"\n", 3); w, r = map(int, h[1].split()); return w, r, h[3]
def png(n, w, h, px): # four greys are enough: 2 bits a dot
    raw = bytearray()
    for y in range(h):
        row = px[y * w:(y + 1) * w] + bytes(-w % 4); raw.append(0); raw += bytes((row[i] >> 6) << 6 | (row[i + 1] >> 6) << 4 | (row[i + 2] >> 6) << 2 | row[i + 3] >> 6 for i in range(0, len(row), 4))
    c = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d)); open(n, "wb").write(b"\x89PNG\r\n\x1a\n" + c(b"IHDR", struct.pack(">IIBBBBB", w, h, 2, 0, 0, 0, 0)) + c(b"IDAT", zlib.compress(bytes(raw), 9)) + c(b"IEND", b""))
def unpng(n): # only those of png()
    d = open(n, "rb").read(); w, h = struct.unpack(">II", d[16:24]); i, z = 8, b""
    while i < len(d):
        l = struct.unpack(">I", d[i:i + 4])[0]; z += d[i + 8:i + 8 + l] if d[i + 4:i + 8] == b"IDAT" else b""; i += l + 12
    raw = zlib.decompress(z); s = (w + 3) // 4 + 1; return w, h, b"".join(bytes(85 * (b >> k & 3) for b in raw[y * s + 1:(y + 1) * s] for k in (6, 4, 2, 0))[:w] for y in range(h))
k, a = sys.argv[1], sys.argv[2:]
if k == "keep": png(a[1], *pgm(a[0]))
if k == "same":
    p, q = pgm(a[0]), unpng(a[1]); print(sum(x != y for x, y in zip(p[2], q[2])) if p[:2] == q[:2] else -1)
if k == "beside":
    ps = [pgm(n) for n in a[1:]]; h, gap = max(p[1] for p in ps), 24; px = b"".join(b"".join((p[2][y * p[0]:(y + 1) * p[0]] or bytes([170]) * p[0]) + bytes([170]) * gap for p in ps) for y in range(h)); png(a[0], sum(p[0] + gap for p in ps), h, px)
