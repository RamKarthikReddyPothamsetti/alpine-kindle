"""Slides made by chance through dots.c: grounds of any shade, writing of any shade on them, panels, photographs, dark and light, anywhere. Nothing here is a case that dots.c knows.
chance.py [HOW MANY] [FIRST NUMBER] [show FOLDER], or number=N for one. Each slide has a number and comes out the same again. Ends with "N checks, M failed"."""
import math, os, random, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); os.environ.setdefault("FILM_STATE", tempfile.gettempdir() + "/ink-film-state"); sys.path.insert(0, os.path.dirname(HERE))
from dots import AUTO, Dots, unpack
W, H = 640, 352; checks = failed = 0; worst = {}; grounds = []


def check(what, number, good, value):
    global checks, failed
    checks += 1; failed += not good; worst[what] = min(worst.get(what, (9e9, 0)), (value, number))
    if not good: print("FAILED: slide %d: %s (%.2f)" % (number, what, value))


def slide(r):
    """The slide as bytes, and what lies where: (kind, box, shade of the ground, function)."""
    def ground(): return r.choice((r.randint(0, 60), r.randint(0, 255), r.randint(200, 255)))
    def ink(g): return r.choice([v for v in (r.randint(0, 255) for _ in range(60)) if abs(v - g) >= 90] or [255 if g < 128 else 0])
    size = r.choice((2, 3, 4)); line = r.randint(9, 13) * size; g = ground(); page = ("ground", (0, 0, W, H), g, ink(g)); parts = [page]; slope = r.choice((0, 0, 0, r.uniform(-.04, .04)))
    for _ in range(r.randint(0, 3)):                                                                                     # panels and photographs, not over each other
        for _ in range(30):
            w, h = r.randint(150, 330), r.randint(110, 250); x, y = r.randint(0, W - w), r.randint(0, H - h)
            if all(x > b[2] + 12 or x + w < b[0] - 12 or y > b[3] + 12 or y + h < b[1] - 12 for _, b, *_ in parts[1:]): break
        else: continue
        if r.random() < .5: s = ground(); parts.append(("ground", (x, y, x + w, y + h), s if abs(s - g) > 30 else (s + 128) % 256, None)); parts[-1] = parts[-1][:3] + (ink(parts[-1][2]),)
        else:
            a, b, c, m, d = r.uniform(20, 60), r.uniform(20, 60), r.uniform(5, 9), r.randint(70, 180), r.randint(35, 70)
            parts.append(("filmed", (x, y, x + w, y + h), m, lambda i, j, a=a, b=b, c=c, m=m, d=d: m + d * math.sin(i / a) * math.cos(j / b) + d / 3 * math.sin(i / c + j / 9)))
    seed = r.randint(1, 10 ** 6); out = bytearray(W * H)
    for y in range(H):
        for x in range(W):
            kind, b, s, v = next(p for p in reversed(parts) if p[1][0] <= x < p[1][2] and p[1][1] <= y < p[1][3]); i, j = x - b[0], y - b[1]
            if kind == "filmed": t = v(i, j)
            else:
                k = (i - 14) // size; row = (j - 14) // line; up = (j - 14) % line // size; word = (k // 6 * 31 + row * 17 + seed) % 7
                drawn = i >= 14 and j >= 14 and x < b[2] - 14 and y < b[3] - 14 and up < 7 and k % 6 < 5 and word and (k * 7 + up * 13 + k // 6 * 5 + row + seed) % 5 < 3 and row < (b[3] - b[1]) // line * 3 // 4
                t = v if drawn else s + (slope * (x + y) if b == page[1] else 0)
            out[y * W + x] = max(0, min(255, int(t)))
    return bytes(out), parts


def main():
    a = [x for x in sys.argv[1:] if x.isdigit()]; many, first = int(a[0]) if a else 40, int(a[1]) if len(a) > 1 else 1
    if sys.argv[-1].startswith("number="): many, first = 1, int(sys.argv[-1][7:])
    folder = sys.argv[-1] if "show" in sys.argv else None
    for number in range(first, first + many):
        r = random.Random(number); p, parts = slide(r); d = Dots(W, H, 1); last = bytearray(W * H // 8)
        for _ in range(5): d.take(p, 62.5, AUTO); unpack(d.field(0), last)
        white = lambda x, y: not last[(y * W + x) >> 3] >> (7 - x % 8) & 1
        if folder: open("%s/%03d.pgm" % (folder, number), "wb").write(b"P5\n%d %d\n255\n" % (2 * W + 8, H) + b"".join(p[y * W:y * W + W] + bytes([128] * 8) + bytes(255 * white(x, y) for x in range(W)) for y in range(H)))
        for k, (kind, b, s, v) in enumerate(parts):
            inside = [(x, y) for y in range(b[1] + 10, b[3] - 10, 2) for x in range(b[0] + 10, b[2] - 10, 2) if k or not any(q[0] - 10 <= x < q[2] + 10 and q[1] - 10 <= y < q[3] + 10 for _, q, *_ in parts[1:])]
            if kind == "ground":
                near = lambda x, y: abs(p[y * W + x] - v) < abs(p[y * W + x] - s)
                paper = [white(x, y) for x, y in inside if not near(x, y)]; writing = [not white(x, y) for x, y in inside if near(x, y)]
                if len(paper) < 200 or len(writing) < 60: continue
                a, b = sum(paper) / len(paper), sum(writing) / len(writing); grounds.append((a >= .97 and b >= .6, number)); clear = a + b - 1                # 1: all white and all dark; -1: the other way round
                check("the writing is to be read", number, abs(clear) >= .57, abs(clear)); check("the ground is all of a piece", number, a >= .97 or a <= .05, max(a, 1 - a))
            else:
                A = []; B = []
                for y in range(b[1] + 8, b[3] - 24, 16):
                    for x in range(b[0] + 8, b[2] - 24, 16): A.append(sum(white(x + i, y + j) for i in range(16) for j in range(16))); B.append(sum(p[(y + j) * W + x + i] for i in range(16) for j in range(16)))
                m, n = sum(A) / len(A), sum(B) / len(B); c = sum((x - m) * (y - n) for x, y in zip(A, B)) / (math.sqrt(sum((x - m) ** 2 for x in A) * sum((y - n) ** 2 for y in B)) or 1)
                check("a photograph is as it was filmed", number, c > .8, c)
        d.close()
    dark = [n for ok, n in grounds if not ok]; check("of the grounds are white with dark writing", 0, len(dark) <= .03 * len(grounds), 1 - len(dark) / max(1, len(grounds)))
    if dark: print("  as filmed: slides", *dark)
    for w, (v, n) in worst.items(): print("  %-36s at worst %.2f (slide %d)" % (w, v, n))
    print("%d checks, %d failed" % (checks, failed)); return failed > 0


sys.exit(main())
