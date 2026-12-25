"""people.py MAIA.pb.gz OUT: makes the file people.c reads out of a net of Maia (lc0's format): the layers the choice of a move needs, as plain numbers, each normalisation already
multiplied in (as lc0 does it: src/neural/network_legacy.cc). Only the standard library."""
import array, gzip, math, struct, sys
def varint(b, i):
    v = s = 0
    while True:
        c = b[i]; i += 1; v |= (c & 127) << s; s += 7
        if c < 128: return v, i
def fields(b):
    i, out = 0, {}
    while i < len(b):
        k, i = varint(b, i); t = k & 7
        if t == 0: v, i = varint(b, i)
        elif t == 1: v = b[i:i + 8]; i += 8
        elif t == 5: v = b[i:i + 4]; i += 4
        elif t == 2: n, i = varint(b, i); v = b[i:i + n]; i += n
        else: raise SystemExit('not a net')
        out.setdefault(k >> 3, []).append(v)
    return out
def numbers(b):
    f = fields(b); low, high = (struct.unpack('<f', f[k][0])[0] for k in (1, 2)); u = array.array('H', f[3][0]); return [low + v * (high - low) / 65535 for v in u]
def conv(b):
    f = fields(b); w = numbers(f[1][0])
    if 3 not in f: return w + numbers(f[2][0])
    mean, var = numbers(f[3][0]), numbers(f[4][0]); n = len(mean); bias = numbers(f[2][0]) if 2 in f else [0] * n; gamma = numbers(f[5][0]) if 5 in f else [1] * n; beta = numbers(f[6][0]) if 6 in f else [0] * n
    g = [gamma[o] / math.sqrt(var[o] + 1e-5) for o in range(n)]; each = len(w) // n
    return [w[o * each + i] * g[o] for o in range(n) for i in range(each)] + [beta[o] - g[o] * (mean[o] - bias[o]) for o in range(n)]
net = fields(fields(gzip.open(sys.argv[1]).read())[10][0])
out = conv(net[1][0])
for b in net[2]:
    f = fields(b); se = fields(f[3][0]); out += conv(f[1][0]) + conv(f[2][0]) + [v for k in (1, 2, 3, 4) for v in numbers(se[k][0])]
out += conv(net[11][0]) + conv(net[3][0])
open(sys.argv[2], 'wb').write(b'INKMAIA1' + bytes(8) + array.array('f', out).tobytes()); print(len(out), 'numbers')
