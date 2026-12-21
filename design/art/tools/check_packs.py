#!/usr/bin/env python3
# check_packs.py : checks every still in out/full and every clip in out/packs. Standard library only. Ends with one line, OK or FAIL.
# Stills: 1072 x 756, 1-bit black and white, the .bit (134 bytes a row, 1 = black, most significant bit left) equals the .png.
# Clips: pack.conf, 24 to 32 frames of the right size, last frame = rest.bit = rest.png, and per frame the share of changed dots and the box
# that holds them, with x edges widened to multiples of 32 as the screen wants them.
import os, sys, glob
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import bits
OUT = os.path.join(os.path.dirname(HERE), "out"); W, H, RB = bits.W, bits.H, bits.RB; bad = []
def fail(m): bad.append(m); print("  FAIL:", m)

def pair(png, bit):
    n = os.path.basename(png)
    try: p, w, h = bits.read_png1(png)          # raises unless the file is 1-bit grey, so it can only hold black and white
    except ValueError as e: return fail(str(e))
    if (w, h) != (W, H): return fail(f"{n}: {w} x {h}")
    try: b = bits.read_bit(bit)
    except (ValueError, OSError) as e: return fail(str(e))
    if b != p: return fail(f"{n}: .bit and .png differ")
    return b

pngs = sorted(glob.glob(os.path.join(OUT, "full", "*.png"))); allbits = glob.glob(os.path.join(OUT, "full", "*.bit"))
print(f"Stills ({len(pngs)})"); stills = {}
if len(allbits) != len(pngs): fail("out/full: not one .bit per .png")
for p in pngs:
    b = pair(p, p[:-4] + ".bit")
    if b: stills[b] = os.path.basename(p)[:-4]; print(f"  {os.path.basename(p)[:-4]:20s} 1072 x 756  1-bit  .bit = .png  black {100 * int.from_bytes(b).bit_count() / (W * H):4.1f} %")
if not 8 <= len(pngs) <= 10: fail(f"{len(pngs)} stills, expected 8 to 10")

packs = sorted(d for d in glob.glob(os.path.join(OUT, "packs", "*")) if os.path.isdir(d)); grown = original = 0
for d in packs:
    n = os.path.basename(d); conf = dict(l.strip().split("=", 1) for l in open(os.path.join(d, "pack.conf")) if "=" in l)
    if {k: conf.get(k) for k in ("type", "width", "height", "fps", "still", "frames")} != dict(type="clip", width="1072", height="756", fps="4", still="rest.bit", frames="frames/"): fail(f"{n}: pack.conf {conf}")
    fr = sorted(glob.glob(os.path.join(d, "frames", "*"))); names = [os.path.basename(f) for f in fr]
    if names != [f"{i:03d}.bit" for i in range(len(fr))]: fail(f"{n}: frame names")
    if not 24 <= len(fr) <= 32: fail(f"{n}: {len(fr)} frames")
    rest = pair(os.path.join(d, "rest.png"), os.path.join(d, "rest.bit")); F = []
    for f in fr:
        try: F.append(bits.read_bit(f))
        except ValueError as e: fail(str(e))
    if not F or F[-1] != rest: fail(f"{n}: the last frame is not the still")
    src = stills.get(rest); grown += bool(src); original += not src; tot = 0; top = 0; flips = []; ux = [W, 0, H, 0]
    print(f"Clip {n}: {len(F)} frames, {len(F) / 4:g} s, still = {src or 'its own scene'}, last frame = still: {F[-1] == rest}")
    for k in range(1, len(F)):
        x = int.from_bytes(F[k]) ^ int.from_bytes(F[k - 1]); c = x.bit_count(); share = 100 * c / (W * H); tot += c; top = max(top, share)
        if not c: print(f"  {k:03d}   0.00 %"); continue
        raw = x.to_bytes(RB * H); rows = [raw[y * RB:(y + 1) * RB] for y in range(H)]; ys = [y for y in range(H) if any(rows[y])]; acc = 0
        for y in ys: acc |= int.from_bytes(rows[y])
        x1 = RB * 8 - 1 - (acc & -acc).bit_length() + 1; x0 = RB * 8 - acc.bit_length(); a0, a1 = x0 // 32 * 32, min(W, (x1 // 32 + 1) * 32)
        ux = [min(ux[0], a0), max(ux[1], a1), min(ux[2], ys[0]), max(ux[3], ys[-1] + 1)]
        print(f"  {k:03d}  {share:5.2f} %  box x {a0}..{a1}  y {ys[0]}..{ys[-1] + 1}  ({100 * (a1 - a0) * (ys[-1] + 1 - ys[0]) / (W * H):.0f} % of the slot)")
    print(f"  most {top:.2f} % in one frame, mean {100 * tot / (W * H) / (len(F) - 1):.2f} %, all changes inside x {ux[0]}..{ux[1]} y {ux[2]}..{ux[3]}")
    if top > 15: fail(f"{n}: {top:.1f} % of the dots change in one frame")
    if not os.path.exists(os.path.join(d, "preview.mp4")): fail(f"{n}: no preview.mp4")
if len(packs) != 4: fail(f"{len(packs)} clips, expected 4")
if grown < 2 or original < 1: fail("need two clips that end on a still of out/full and one original scene")
print(f"{'FAIL' if bad else 'OK'}: {len(pngs)} stills, {len(packs)} clips, {len(bad)} problems"); sys.exit(bool(bad))
