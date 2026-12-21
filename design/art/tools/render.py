#!/usr/bin/env python3
# Crop, tone and dither the source pictures into Home's picture slot, 1072 x 756 (real rows 40..795).
# usage: python3 -I render.py try NAME [method ...]   -> work/try/NAME-<method>-{a,b}.png  (a = 2x2 dots, b = 1x1)
#        python3 -I render.py final NAME NN           -> out/full/NN-NAME.png and .bit, with the method and dot size chosen in cands.py
#        python3 -I render.py gray NAME               -> only the cropped grey pictures work/NAME-{1072,536}.gray
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import bits
ART = os.path.dirname(HERE)
SRC, WORK, FULL = os.path.join(ART, "src"), os.path.join(ART, "work"), os.path.join(ART, "out", "full")
W, H = 1072, 756
DITH, BN = os.path.join(HERE, "dith"), os.path.join(HERE, "bn128.bin")

# name: source, crop centre x, centre y (fractions), crop width (fraction of the width after `pre`), extra ffmpeg filter before the crop,
#       clean: polygons in slot dots painted paper white before the tone step (labels, neighbours' fragments, stains),
#       gain: (x0, x1, g) multiplies by a ramp from 1 at x0 to g at x1 (evens out a darkened paper edge),
#       tone: dith.c flags for both sizes, ta / tb: extra flags for 2x2 / 1x1, pick: (method, dot size) used by `final`
C = {}
def cand(name, src, cx, cy, cw, pre="", tone="", ta="", tb="", pick=("atk", 1), clean=(), gain=()):
    C[name] = dict(clean=clean, gain=gain, src=src, cx=cx, cy=cy, cw=cw, pre=pre, tone=tone, ta=ta, tb=tb, pick=pick)

def ff(*a): subprocess.check_call(["ffmpeg", "-v", "error", "-y", *a])

def probe(path):
    o = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries",
                                 "stream=width,height", "-of", "csv=p=0", path]).decode().strip()
    return [int(v) for v in o.split(",")[:2]]

def prep(name, scale):
    c = C[name]; src = os.path.join(SRC, c["src"])
    if c["pre"]:  # `pre` may change the size, so it runs first, into its own file, and the crop is measured on that file
        p = os.path.join(WORK, f"pre-{name}.png"); key = p + ".key"; k = c["src"] + "|" + c["pre"]
        if not os.path.exists(p) or not os.path.exists(key) or open(key).read() != k:
            ff("-i", src, "-vf", c["pre"], "-frames:v", "1", p); open(key, "w").write(k)
        src = p
    sw, sh = probe(src); cw = c["cw"] * sw; ch = cw * H / W
    if ch > sh: ch = sh; cw = ch * W / H
    x = min(max(c["cx"] * sw - cw / 2, 0), sw - cw); y = min(max(c["cy"] * sh - ch / 2, 0), sh - ch)
    w, h = W // scale, H // scale; out = os.path.join(WORK, f"{name}-{w}.gray")
    ff("-i", src, "-vf", f"crop={int(cw)}:{int(ch)}:{int(x)}:{int(y)}:exact=1,scale={w}:{h}:flags=lanczos,format=gray", "-f", "rawvideo", "-pix_fmt", "gray", out)
    if c["clean"] or c["gain"]:
        b = bytearray(open(out, "rb").read())
        for x0, x1, g in c["gain"]:
            for x in range(w):
                t = (x * scale - x0) / (x1 - x0)
                if t > 0:
                    k = 1 + (g - 1) * min(t, 1); b[x::w] = b[x::w].translate(bytes(min(255, round(v * k)) for v in range(256)))
        for poly in c["clean"]:
            P = [(x / scale, y / scale) for x, y in poly]
            for yy in range(max(0, int(min(q[1] for q in P))), min(h, int(max(q[1] for q in P)) + 1)):
                X = sorted(a[0] + (yy + .5 - a[1]) * (e[0] - a[0]) / (e[1] - a[1]) for a, e in zip(P, P[1:] + P[:1]) if (a[1] <= yy + .5) != (e[1] <= yy + .5))
                for l, r in zip(X[::2], X[1::2]):
                    l, r = max(0, round(l)), min(w, round(r))
                    if r > l: b[yy * w + l:yy * w + r] = b"\xff" * (r - l)
        open(out, "wb").write(b)
    return out, w, h

def dither(g, method, tone, up, stem, keep_bit=False):
    gray, w, h = g; pbm = stem + ".pbm"
    subprocess.check_call([DITH, gray, str(w), str(h), pbm, "-m", method, "-up", str(up), "-bn", BN] + tone.split(), stderr=subprocess.DEVNULL)
    b, pw, ph = bits.read_pbm(pbm); os.remove(pbm); assert (pw, ph) == (W, H)
    bits.write_png(stem + ".png", b)
    if keep_bit: open(stem + ".bit", "wb").write(b)

if __name__ == "__main__":
    exec(open(os.path.join(HERE, "cands.py")).read())
    cmd, name = sys.argv[1], sys.argv[2]; c = C[name]
    if cmd == "gray": prep(name, 1); prep(name, 2)
    elif cmd == "try":
        d = os.path.join(WORK, "try"); os.makedirs(d, exist_ok=True); ga, gb = prep(name, 2), prep(name, 1)
        for m in sys.argv[3:] or ["atk", "fs", "blue", "bayer"]:
            dither(ga, m, c["tone"] + " " + c["ta"], 2, os.path.join(d, f"{name}-{m}-a")); dither(gb, m, c["tone"] + " " + c["tb"], 1, os.path.join(d, f"{name}-{m}-b"))
    elif cmd == "final":
        m, up = c["pick"]; os.makedirs(FULL, exist_ok=True)
        dither(prep(name, up), m, c["tone"] + " " + c["ta" if up == 2 else "tb"], up, os.path.join(FULL, f"{sys.argv[3]}-{name}"), True)
