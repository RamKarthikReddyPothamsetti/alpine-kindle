"""Compare companion/picture.py with the old picture_old.py on made-up pictures, boxes, tones and broken PNGs."""
import os, random, struct, sys, time, zlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import picture, picture_old as old

W, H = 1072, 1344
UP = 2
MASK80 = None

def check(ok, msg):
    if not ok: raise AssertionError(msg)

def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

def encode_png(raw_bytes, w, h, colour=2, filt=UP, split=1):
    bpp = {0: 1, 2: 3, 4: 2, 6: 4}[colour]
    n = w * bpp
    out = bytearray()
    if filt == 0:
        for y in range(h): out += b"\0" + raw_bytes[y * n:(y + 1) * n]
    else:
        hi = int.from_bytes(b"\x80" * n, "big")
        lo = (~hi) & ((1 << (8 * n)) - 1)
        prev = 0
        for y in range(h):
            cur = int.from_bytes(raw_bytes[y * n:(y + 1) * n], "big")
            if y == 0: out += b"\0" + raw_bytes[:n]
            else:
                d0 = (cur | hi) - (prev & lo)
                high = (cur & hi) ^ (prev & hi) ^ hi ^ (d0 & hi)
                out += b"\x02" + (((d0 & lo) | high).to_bytes(n, "big"))
            prev = cur
    comp = zlib.compress(bytes(out), 1)
    idat = [comp[i * len(comp) // split:(i + 1) * len(comp) // split] for i in range(split)] if split > 1 else [comp]
    ihdr = struct.pack(">IIBBBBB", w, h, 8, colour, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + b"".join(chunk(b"IDAT", d) for d in idat) + chunk(b"IEND", b"")

def make_raw(rng, i, w, h, colour):
    bpp = 4 if colour == 6 else 3
    n = w * h * bpp
    kind = i % 12
    if kind == 0:
        return rng.randbytes(n)
    if kind == 1:   # horizontal and vertical gradient
        row = bytearray(w * bpp)
        for x in range(w):
            for c in range(3): row[x * bpp + c] = (x * 255) // max(1, w - 1)
            if bpp == 4: row[x * bpp + 3] = 255
        row = bytes(row)
        return b"".join(bytes((v + y * 3) & 255 for v in row) for y in range(h))
    if kind == 2:   # light page with dark lines
        out = bytearray(bytes([246]) * n)
        for y in range(h):
            if (y % 7) in (2, 3, 4):
                x = rng.randrange(0, max(1, w - 4)); z = min(w, x + rng.randrange(4, max(5, w // 2)))
                for c in range(bpp):
                    for xx in range(x, z): out[(y * w + xx) * bpp + c] = 20
        return bytes(out)
    if kind == 3:   # mostly white
        out = bytearray(bytes([255]) * n)
        x0 = rng.randrange(0, max(1, w - 2)); y0 = rng.randrange(0, max(1, h - 2))
        for y in range(y0, min(h, y0 + max(2, h // 4))):
            for x in range(x0, min(w, x0 + max(2, w // 3))):
                out[(y * w + x) * bpp:(y * w + x) * bpp + 3] = b"\x10\x10\x10"
        return bytes(out)
    if kind == 4:   # mostly black
        out = bytearray(bytes([8]) * n)
        for y in range(h // 3, min(h, h // 3 + max(2, h // 5))):
            for x in range(w // 5, min(w, w // 5 + max(2, w // 2))):
                out[(y * w + x) * bpp:(y * w + x) * bpp + 3] = b"\xdd\xdd\xdd"
        return bytes(out)
    if kind == 5:   # checker
        out = bytearray(n); s = max(2, min(w, h) // 5)
        for y in range(h):
            for x in range(w):
                v = 250 if ((x // s + y // s) & 1) else 10
                out[(y * w + x) * bpp:(y * w + x) * bpp + 3] = bytes((v, v, v))
        return bytes(out)
    if kind == 6:   # stripes
        row = b"".join(bytes((250, 20, 80, 255) if bpp == 4 else (250, 20, 80)) if (x // 3) % 2 else bytes((40, 180, 220, 255) if bpp == 4 else (40, 180, 220)) for x in range(w))
        return row * h
    if kind == 7:   # three brightness patches
        out = bytearray(bytes([235]) * n)
        for j in range(3):
            x0 = (w * (j * 2 + 1)) // 10; y0 = (h * (j + 1)) // 8
            x1 = min(w, x0 + max(2, w // 3)); y1 = min(h, y0 + max(2, h // 3))
            base = 30 + j * 80
            for y in range(y0, y1):
                for x in range(x0, x1):
                    v = (base + (x * 3 + y * 5 + rng.randrange(30))) & 255
                    out[(y * w + x) * bpp:(y * w + x) * bpp + 3] = bytes((v, v, v))
        return bytes(out)
    if kind == 8:   # dark drawing on dark ground
        out = bytearray(bytes([35]) * n)
        for y in range(h):
            for x in range(w):
                if rng.randrange(100) < 12: out[(y * w + x) * bpp:(y * w + x) * bpp + 3] = bytes((200, 190, 170))
        return bytes(out)
    if kind == 9:   # smooth photo-ish noise
        base = rng.randbytes(n)
        return base.translate(bytes((v * 3 + 60) & 255 for v in range(256)))
    if kind == 10:  # narrow vertical bars
        return b"".join(bytes((x * 17 + y * 3) & 255 for x in range(w * bpp)) for y in range(h))
    return bytes([rng.randrange(256)] * n)

def make_case(i, rng):
    sizes = [(8, 1), (8, 7), (16, 3), (24, 9), (32, 17), (48, 12), (64, 40), (80, 33), (96, 64), (120, 45)]
    if i in (0, 137, 299):
        w, h = W, H
    elif i % 41 == 0:
        w, h = rng.choice([(8, 200), (256, 1), (160, 90)])
    else:
        w, h = rng.choice(sizes)
        w = max(8, (w + rng.randrange(0, 5) * 8)); h = max(1, h + rng.randrange(-2, 8))
    colour = 6 if i % 3 == 0 else 2
    raw = make_raw(rng, i, w, h, colour)
    if i % 97 == 0 and w <= 160:   # gray PNG: old goes through ffmpeg
        grey = bytes((raw[j] + raw[j + 1] + raw[j + 2]) // 3 for j in range(0, w * h * 3, 3)) if colour == 2 else b""
        if len(grey) == w * h:
            png = encode_png(grey, w, h, colour=0, filt=0)
            return png, w, h, (), None
    filt = 0 if i % 5 == 0 else UP
    split = 3 if i % 17 == 0 else 1
    png = encode_png(raw, w, h, colour, filt, split)
    # pictures: mostly one to three, sometimes overlapping or clipped
    pictures = []
    if i % 7 != 6 and w >= 8 and h >= 2:
        k = rng.randrange(1, 4)
        for j in range(k):
            x = rng.randrange(-8, w + 4); y = rng.randrange(-3, h + 3)
            bw = rng.randrange(4, max(5, w + 16)); bh = rng.randrange(2, max(3, h // 2 + 6))
            if rng.random() < .45:
                p = (x, y, bw, bh, "p%d" % j, round(rng.choice([0.1, 0.25, 0.3, 0.5, 0.8, 1.0]), 2))
            else:
                p = (x, y, bw, bh)
            pictures.append(p)
        if i % 23 == 0: pictures.append((w, h, 0, 0))   # empty place
    pictures = tuple(pictures)
    tones = None
    if pictures:
        c = rng.random()
        if c < .25: tones = {}
        elif c < .45:
            tones = {}
            for p in pictures:
                if len(p) > 4 and p[5] < .15:
                    tones[p[4]] = (p[5] - .5 if i % 2 else p[5] + .5, bytes(range(256)))
            if i % 31 == 0: tones[("many%d" % i)] = (1, bytes(range(256)))
        if i % 53 == 0 and tones is not None:
            for q in range(405): tones["x%d" % q] = (1.0, bytes([q & 255]) * 256)
    return png, w, h, pictures, tones

def compare_value(label, a, b, fn, args, kwargs=None):
    ea = eb = None
    ra = rb = None
    try: ra = fn(old, *args, **(kwargs or {}))
    except Exception as e: ea = e
    try: rb = fn(picture, *args, **(kwargs or {}))
    except Exception as e: eb = e
    if ea is not None or eb is not None:
        check(ea is not None and eb is not None and type(ea) is type(eb), "%s: exception old=%r new=%r" % (label, ea, eb))
        return None, None
    check(ra == rb, "%s: result differs" % label)
    return ra, rb

def compare_call(label, fn, args_old, args_new):
    ea = eb = None
    try: ra = fn(old, *args_old)
    except Exception as e: ea = e
    try: rb = fn(picture, *args_new)
    except Exception as e: eb = e
    if ea is not None or eb is not None:
        check(ea is not None and eb is not None and type(ea) is type(eb), "%s: exception old=%r new=%r" % (label, ea, eb))
    else:
        check(ra == rb, "%s: result differs" % label)

def pictures_and_tones_suite():
    # small view with all kinds of boxes and every tones case
    W2, H2 = 160, 96
    rng = random.Random(1234)
    grey = bytearray(rng.randbytes(W2 * H2))
    grey = bytes(grey)
    boxes = [
        (),
        ((0, 0, 160, 96),),
        ((0, 0, 160, 96, "a", .3),),
        ((20, 10, 60, 40), (-10, 50, 40, 60), (130, 80, 60, 60)),
        ((10, 10, 80, 60, "a", .3), (40, 30, 80, 50, "b", .5)),
        ((10, 10, 80, 60, "a", .3), (40, 30, 80, 50, "a", .4)),
        ((0, 0, 10, 10), (150, 90, 10, 6), (159, 95, 2, 2)),
        ((-20, -20, 20, 20), (160, 96, 10, 10), (0, 0, -5, 4)),
        ((0, 0, 33, 17, None, .2), (70, 20, 53, 41, "pic", .5), (100, 50, 45, 30)),
    ]
    base_tone = (0.4, bytes(range(256)))
    tone_cases = [None, {}, {"a": (0.2, bytes(range(256)))}, {"a": (0.6, bytes(range(256)))},
                  {"a": (0.3, bytes(reversed(range(256))))}, {"zzz": (0.5, bytes(range(256)))},
                  {"a": (0.3, bytes(range(256))), "many": (1, bytes(7) * 256)}]
    for bi, pics in enumerate(boxes):
        for ti, init in enumerate(tone_cases):
            for use_none in (False, True):
                t_old = None if use_none or init is None else dict(init)
                t_new = None if use_none or init is None else dict(init)
                label = "pictures %d tones %d none %s" % (bi, ti, use_none)
                b_old = old.to_dots(grey, W2, H2, pics, t_old)
                b_new = picture.to_dots(grey, W2, H2, pics, t_new)
                check(b_old == b_new and t_old == t_new, "pictures/tones differs %s" % label)
    # a case with >400 names clears the dict
    t_old = {"old%d" % k: (1, bytes([k & 255]) * 256) for k in range(405)}
    t_new = {"old%d" % k: (1, bytes([k & 255]) * 256) for k in range(405)}
    pics = ((5, 5, 80, 60, "new", .4),)
    check(old.to_dots(grey, W2, H2, pics, t_old) == picture.to_dots(grey, W2, H2, pics, t_new) and t_old == t_new and "new" in t_new, "tones clear")
    # tone / sample directly
    for k in range(30):
        s = bytes(rng.randrange(256) for _ in range(rng.randrange(1, 3000))) if k else b"\x80" * 500
        check(old.sample(grey, W2, (10, 5, 60, 40)) == picture.sample(grey, W2, (10, 5, 60, 40)), "sample")
        check(old.tone(s) == picture.tone(s), "tone %d" % k)
        check(old.tone(s, 5, 250) == picture.tone(s, 5, 250), "tone args %d" % k)

def boxes_and_bytes_suite():
    rng = random.Random(999)
    # cut_out over all boxes on several widths and heights
    for w in (8, 16, 24, 32):
        for h in (1, 3, 5):
            bits = rng.randbytes((w // 8) * h)
            for x in range(0, w, 8):
                for bw in range(8, w - x + 1, 8):
                    for y in range(h):
                        for bh in range(1, h - y + 1):
                            a = old.cut_out(bits, w, (x, y, bw, bh))
                            b = picture.cut_out(bits, w, (x, y, bw, bh))
                            check(a == b, "cut_out %s" % ((w, h, x, y, bw, bh),))
    # changed over all aligned boxes with differences at their extremes
    w, h = 32, 4
    row = w // 8
    for x in range(0, w, 8):
        for bw in range(8, w - x + 1, 8):
            for y in range(h):
                for bh in range(1, h - y + 1):
                    base = rng.randbytes(row * h)
                    bits = bytearray(base)
                    # change bits inside the box at all its edges
                    for yy in {y, y + bh - 1}:
                        bits[yy * row + x // 8] ^= 0x80
                        bits[yy * row + (x + bw) // 8 - 1] ^= 0x01
                    bits = bytes(bits)
                    a = old.changed(base, bits, w); b = picture.changed(base, bits, w)
                    check(a == b == (x, y, bw, bh), "changed box %s old=%r new=%r" % ((x, y, bw, bh), a, b))
    # changed random pairs and every single byte flip
    for w in (16, 32, 64):
        row = w // 8
        for h in (1, 4, 11):
            n = row * h
            for _ in range(40):
                a = rng.randbytes(n); b = bytearray(a)
                for _ in range(rng.randrange(1, 5)): b[rng.randrange(n)] ^= rng.randrange(1, 256)
                b = bytes(b)
                check(old.changed(a, a, w) == picture.changed(a, a, w) is None, "changed none")
                check(old.changed(a, b, w) == picture.changed(a, b, w), "changed random")
            base = rng.randbytes(n)
            for j in range(n):
                b = bytearray(base); b[j] ^= 0x40; b = bytes(b)
                check(old.changed(base, b, w) == picture.changed(base, b, w), "changed flip %d" % j)
    # packbits and unpackbits
    datas = [b"", b"a", b"ab", b"abc", b"aaaa", b"aaa", b"aa", bytes(127), bytes(128), bytes(129), bytes(130), bytes(131), bytes(300),
             b"abc" * 200, b"a" * 128 + b"b" * 3 + b"c" * 129 + b"d" * 2, bytes(range(256)) * 3]
    for j in range(200):
        n = rng.randrange(0, 1500)
        pool = [rng.randrange(256), rng.randrange(256), rng.randrange(256)]
        datas.append(bytes(rng.choice(pool) for _ in range(n)))
    for j, d in enumerate(datas):
        p_old, p_new = old.packbits(d), picture.packbits(d)
        check(p_old == p_new, "packbits %d" % j)
        check(old.unpackbits(p_old) == picture.unpackbits(p_new) == d, "unpackbits %d" % j)
    # pack and to_png
    for w, h in ((8, 1), (16, 3), (32, 5)):
        dots = bytes(rng.randrange(2) for _ in range(w * h))
        check(old.pack(dots) == picture.pack(dots), "pack")
        bits = rng.randbytes(w * h // 8)
        check(old.to_png(bits, w, h) == picture.to_png(bits, w, h), "to_png")

def broken_suite():
    rng = random.Random(77)
    w, h = 32, 8
    raw = make_raw(rng, 2, w, h, 2)
    good = encode_png(raw, w, h, 2, UP, 2)
    variants = [b"", b"\x89", b"\x89PNG\r\n\x1a\n", b"not a png", rng.randbytes(100)]
    variants += [good[:k] for k in range(len(good) + 1)]
    # flip bytes in the IDAT payload and its CRC (never the size in IHDR: that can ask for gigabytes)
    marker = good.find(b"IDAT")
    start = marker + 4
    end = start + struct.unpack(">I", good[marker - 4:marker])[0]
    for k in range(20):
        b = bytearray(good); b[rng.randrange(start, end + 4)] ^= 1 << rng.randrange(8); variants.append(bytes(b))
    for pos in range(start, min(end, start + 16)):
        b = bytearray(good); b[pos] ^= 0x40; variants.append(bytes(b))
    for pos in (0, 3, 7):
        b = bytearray(good); b[pos] ^= 0x40; variants.append(bytes(b))
    # malformed crafted headers
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    for depth, colour, data in [(16, 2, zlib.compress(b"\0" * 10)), (8, 0, zlib.compress(b"\0" * 10)), (8, 3, zlib.compress(b"\0" * 10)),
                                (8, 4, zlib.compress(b"\0" * 10)), (8, 2, b"not zlib"), (8, 2, zlib.compress(b"\0" * 3)),
                                (8, 2, zlib.compress(b"\x03" + b"\0" * (w * 3 + 1) * h))]:
        variants.append(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, depth, colour, 0, 0, 0)) + chunk(b"IDAT", data) + chunk(b"IEND", b""))
    variants.append(good + b"junk")
    variants.append(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", b"") + chunk(b"IEND", b""))
    variants.append(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(b"\0" * 12)) + chunk(b"IEND", b""))
    for j, data in enumerate(variants):
        for fn in ("pixels", "greys", "to_bits"):
            if fn == "pixels":
                compare_value("broken pixels %d" % j, None, None, lambda p, d: p.pixels(d), (data,))
            elif fn == "greys":
                compare_value("broken greys %d" % j, None, None, lambda p, d: p.greys(d, w, h), (data,))
            else:
                compare_value("broken to_bits %d" % j, None, None, lambda p, d: p.to_bits(d, w, h), (data,))
    # a few bigger cuts on a larger PNG
    big = encode_png(make_raw(rng, 0, 64, 32, 6), 64, 32, 6, UP)
    for k in list(range(0, len(big), max(1, len(big) // 60))):
        data = big[:k]
        compare_value("big cut pixels %d" % k, None, None, lambda p, d: p.pixels(d), (data,))
        compare_value("big cut greys %d" % k, None, None, lambda p, d: p.greys(d, 64, 32), (data,))

def run_cases(label, cases, tests_box=False):
    t0 = time.time()
    for i, (png, w, h, pictures, tones) in enumerate(cases):
        # pixels and greys, mostly at full size; every 11th also crops to a smaller view
        po = old.pixels(png); pn = picture.pixels(png)
        check(po == pn, "%s pixels %d" % (label, i))
        go = old.greys(png, w, h); gn = picture.greys(png, w, h)
        check(go == gn, "%s greys %d" % (label, i))
        if i % 11 == 0 and w > 8 and h > 2:
            cw = w - 8; ch = max(1, h - 1)
            if old.greys(png, cw, ch) != picture.greys(png, cw, ch): raise AssertionError("%s crop greys %d" % (label, i))
        to = None if tones is None else dict(tones)
        tn = None if tones is None else dict(tones)
        bo = old.to_dots(go, w, h, pictures, to)
        bn = picture.to_dots(gn, w, h, pictures, tn)
        check(bo == bn, "%s to_dots %d" % (label, i))
        check(to == tn, "%s tones %d" % (label, i))
        # changed/cut_out/packbits on this picture's dots
        if i % 5 == 0 and h >= 2:
            new = bytearray(bo)
            if new: new[rng_for_cases.randrange(len(new))] ^= rng_for_cases.randrange(1, 256)
            new = bytes(new)
            check(old.changed(bo, new, w) == picture.changed(bo, new, w), "%s changed %d" % (label, i))
        if i % 6 == 0:
            box = (0, 0, w, min(h, 8))
            ro = old.cut_out(bo, w, box); rn = picture.cut_out(bn, w, box)
            check(ro == rn, "%s cut_out %d" % (label, i))
            check(old.packbits(ro) == picture.packbits(rn), "%s packbits %d" % (label, i))
    print("%s: %d pictures ok in %.1f s" % (label, len(cases), time.time() - t0), flush=True)

rng_for_cases = random.Random(2026)

def leak_suite():
    rng = random.Random(55)
    W3, H3 = 320, 240
    raw = rng.randbytes(W3 * H3 * 3)
    png = encode_png(raw, W3, H3, 2, UP)
    pics = ((10, 10, 200, 160),)
    for _ in range(30):
        g = picture.greys(png, W3, H3); picture.to_dots(g, W3, H3, pics, {})
    import gc, resource
    gc.collect()
    r0 = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    for _ in range(250):
        g = picture.greys(png, W3, H3)
        b = picture.to_dots(g, W3, H3, pics, {})
        picture.packbits(picture.cut_out(b, W3, (0, 0, 320, 240)))
    gc.collect()
    r1 = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    unit = 1024 * 1024 if sys.platform == "darwin" else 1024
    grow = (r1 - r0) / unit
    print("leak check: max RSS grew %.1f MB" % grow, flush=True)
    check(grow < 64, "possible leak: max RSS grew %.1f MB" % grow)

def main():
    began = time.time()
    rng = random.Random(4242)
    cases = [make_case(i, rng) for i in range(300)]
    print("made %d pictures (%d C)" % (len(cases), 1 if picture.fast else 0), flush=True)
    paths = [("C on", True)] if picture.fast is not None else [("Python", False)]
    if picture.fast is None: print("C part not loaded: comparing Python fallback only", flush=True)
    else: paths.append(("C off", False))
    saved = picture.fast
    for label, use_c in paths:
        picture.fast = saved if use_c else None
        try:
            pictures_and_tones_suite(); print("%s: pictures and tones cases ok" % label, flush=True)
            boxes_and_bytes_suite(); print("%s: box sizes and bytes ok" % label, flush=True)
            broken_suite(); print("%s: broken and cut PNGs ok" % label, flush=True)
            run_cases(label, cases)
        finally:
            picture.fast = saved
    if saved is not None: leak_suite()
    print("test_fast: all ok in %.1f s" % (time.time() - began))

if __name__ == "__main__":
    main()
