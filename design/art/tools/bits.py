# 1-bit picture helpers, standard library only. A .bit file is 134 bytes a row, 1 = black, most significant bit = left dot.
import struct, zlib
W, H, RB = 1072, 756, 134
INV = bytes(255 - i for i in range(256))

def read_bit(path, h=H, rb=RB):
    b = open(path, "rb").read()
    if len(b) != rb * h: raise ValueError(f"{path}: {len(b)} bytes, expected {rb * h}")
    return b

def read_pbm(path):
    b = open(path, "rb").read(); p = b.split(None, 3)
    if p[0] != b"P4": raise ValueError(path)
    w, h = int(p[1]), int(p[2]); n = (w + 7) // 8 * h
    return b[-n:], w, h

def write_png(path, bits, w=W, h=H):
    rb = (w + 7) // 8; b = bits.translate(INV)
    raw = b"".join(b"\0" + b[y * rb:(y + 1) * rb] for y in range(h))
    c = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + c(b"IHDR", struct.pack(">IIBBBBB", w, h, 1, 0, 0, 0, 0)) + c(b"IDAT", zlib.compress(raw, 9)) + c(b"IEND", b""))

def read_png1(path):
    """Reads a 1-bit grey PNG (any row filter). Returns bits with 1 = black, w, h; raises if it is not 1-bit grey."""
    b = open(path, "rb").read(); p = 8; d = b""; w = h = 0
    while p < len(b):
        n, t = struct.unpack(">I4s", b[p:p + 8]); body = b[p + 8:p + 8 + n]; p += 12 + n
        if t == b"IHDR":
            w, h, bd, ct, _, _, il = struct.unpack(">IIBBBBB", body)
            if (bd, ct, il) != (1, 0, 0): raise ValueError(f"{path}: not a 1-bit grey PNG (depth {bd}, type {ct})")
        elif t == b"IDAT": d += body
    raw = zlib.decompress(d); rb = (w + 7) // 8; prev = bytes(rb); out = []
    for y in range(h):
        f = raw[y * (rb + 1)]; r = bytearray(raw[y * (rb + 1) + 1:(y + 1) * (rb + 1)])
        for i in range(rb):
            a = r[i - 1] if i else 0; u = prev[i]; c0 = prev[i - 1] if i else 0
            if f == 1: r[i] = (r[i] + a) & 255
            elif f == 2: r[i] = (r[i] + u) & 255
            elif f == 3: r[i] = (r[i] + (a + u) // 2) & 255
            elif f == 4:
                q = a + u - c0; pa, pb, pc = abs(q - a), abs(q - u), abs(q - c0)
                r[i] = (r[i] + (a if pa <= pb and pa <= pc else u if pb <= pc else c0)) & 255
            elif f: raise ValueError("filter")
        prev = bytes(r); out.append(prev)
    return b"".join(out).translate(INV), w, h
