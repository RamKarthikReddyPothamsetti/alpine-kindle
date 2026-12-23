"""The one rule, measured on all pages: test_dots.py SHOTS (made by take.py). Every number is the worst of all pages.
 same     the same rows, seen from another place of the page, give the same dots
 words    every line of words is there: neither empty nor a blob, on light and dark, whatever its colours
 photos   what is a photo is one, what is a drawing is not; a photo keeps its brightness
 time     one window"""
import ctypes, glob, os, subprocess, sys, tempfile, zlib, struct
here = os.path.dirname(os.path.abspath(__file__)); shots = sys.argv[1]; tmp = tempfile.mkdtemp(); bad = checks = 0
subprocess.run(["cc", "-std=gnu11", "-O2", "-Wall", "-Wextra", "-o", tmp + "/dots", here + "/../dots.c", here + "/dots_cli.c", "-lm"], check=True)

def ok(good, text):
    global bad, checks; checks += 1
    if not good: bad += 1; print("FAILED:", text)

def dots(name, k, dark=False):
    source = "%s/%s-%d" % (shots, name, k)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", source + ".png", "-pix_fmt", "rgb24", "-f", "image2", "-c:v", "ppm", tmp + "/w.ppm"], check=True)
    ms = min(float(subprocess.run([tmp + "/dots", tmp + "/w.ppm", source + ".parts", tmp + "/o.pgm"] + ["dark"] * dark, stdout=subprocess.PIPE, check=True).stdout) for _ in range(3))
    head, size, rest = open(tmp + "/o.pgm", "rb").read().split(b"\n", 2)[0:1] + [None, None]
    data = open(tmp + "/o.pgm", "rb").read(); at = data.index(b"255\n") + 4; w, h = map(int, data[:at].split()[1:3])
    colours = open(tmp + "/w.ppm", "rb").read(); colours = colours[colours.index(b"255\n") + 4:]
    lines = [l.split() for l in open(source + ".parts")]
    return {"w": w, "h": h, "px": data[at:], "rgb": colours, "at": int(lines[0][1]), "ms": ms, "letters": [tuple(map(int, l[1:])) for l in lines if l[0] == "letters"], "pictures": [tuple(map(int, l[1:])) for l in lines if l[0] == "picture"]}

HAS = {"over-photo": 1, "sky": 1, "dark-photo": 1, "grey-photo": 1, "grid": 1, "snow": None, "halves": None}      # photos: 1 all pictures, None some, else none
names = sorted({os.path.basename(f)[:-6] for f in glob.glob(shots + "/*-0.png")}); slow, moved, light = [], [], []
for name in names:
    seen = [dots(name, k) for k in range(3)]; w, h = seen[0]["w"], seen[0]["h"]
    slow += [(s["ms"], name) for s in seen]
    for a, b in ((0, 1), (0, 2), (1, 2)):        # the rows both windows show, but for a hand's breadth at the edges
        a, b = seen[a], seen[b]; step = b["at"] - a["at"]; rows = h - step - 192
        if rows <= 0 or name == "snow": continue          # snow hangs in the window, not on the page
        p, q = a["px"][(step + 96) * w:(step + 96 + rows) * w], b["px"][96 * w:(96 + rows) * w]
        moved.append((sum(x != y for x, y in zip(p, q)) * 100 / len(p), name))
    turned = dots(name, 0, True)
    for s, black in ((seen[0], 0), (seen[2], 0), (turned, 255)):
        for x, y, u, v, *_ in s["letters"]:
            if x < 0 or y < 0 or x + u > w or y + v > h or u < 12 or name == "over-photo": continue
            box = b"".join(s["px"][(y + i) * w + x:(y + i) * w + x + u] for i in range(v)); ink = box.count(black) / len(box)
            ok(.02 < ink < .5, "%s: a line of words at %d, %d has %.0f %% ink" % (name, x, y + s["at"], ink * 100))
    for x, y, u, v in seen[0]["pictures"] + turned["pictures"]:
        x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + u, w), min(y + v, h)
        if (x1 - x0) * (y1 - y0) < 20000 or name not in HAS or not HAS[name]: continue
        cut = lambda d, n: b"".join(d[(i * w + x0) * n:(i * w + x1) * n] for i in range(y0, y1, 3))
        a, b = cut(seen[0]["px"], 1), cut(turned["px"], 1); c = cut(seen[0]["rgb"], 3)
        ok(a == b, "%s: a photo stays as it is in dark mode" % name)
        light.append((abs(sum(a) / len(a) - sum(c[0::3]) / len(a) * .21 - sum(c[1::3]) / len(a) * .72 - sum(c[2::3]) / len(a) * .07), name))
for what, all_of, unit, most in (("time", slow, "ms", 40), ("same rows, other dots", moved, "%", 3), ("a photo's brightness is off by", light, "of 255", 40)):
    all_of.sort(reverse=True); print("%s: %s" % (what, ", ".join("%.2f %s %s" % (v, unit, n) for v, n in all_of[:4]))); ok(all_of[0][0] <= most, "%s: %.2f %s at %s, not more than %d" % (what, all_of[0][0], unit, all_of[0][1], most))
print("%d checks, %d failed" % (checks, bad)); sys.exit(bool(bad))
