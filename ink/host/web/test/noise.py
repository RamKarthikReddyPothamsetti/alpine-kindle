"""Makes noise.h: a square of 64 x 64 thresholds without lumps or gaps at any brightness (blue noise, by the void and cluster method of Ulichney, 1993). It repeats without a seam."""
import math, random
N, R = 64, random.Random(1); S = 1.5
near = [(dx, dy, math.exp(-(dx * dx + dy * dy) / (2 * S * S))) for dy in range(-7, 8) for dx in range(-7, 8)]
def add(e, i, sign):
    x, y = i % N, i // N
    for dx, dy, v in near: e[(y + dy) % N * N + (x + dx) % N] += sign * v
on = set(R.sample(range(N * N), N * N // 10)); e = [0.0] * (N * N)
for i in on: add(e, i, 1)
while True:                                             # even it out: the thickest place gives one to the emptiest
    a = max(on, key=lambda i: e[i]); on.remove(a); add(e, a, -1)
    b = min((i for i in range(N * N) if i not in on), key=lambda i: e[i]); on.add(b); add(e, b, 1)
    if a == b: break
rank, start, f = [0] * (N * N), set(on), list(e)
for k in range(len(on) - 1, -1, -1): a = max(on, key=lambda i: e[i]); on.remove(a); add(e, a, -1); rank[a] = k
on, e = start, f
for k in range(len(on), N * N): b = min((i for i in range(N * N) if i not in on), key=lambda i: e[i]); on.add(b); add(e, b, 1); rank[b] = k
v = [r * 255 // (N * N) for r in rank]
print("/* Made by test/noise.py: thresholds 0 to 254 without lumps or gaps (blue noise). */\nstatic const unsigned char NOISE[64][64] = {\n" + ",\n".join("{" + ",".join(map(str, v[y * N:(y + 1) * N])) + "}" for y in range(N)) + "};")
