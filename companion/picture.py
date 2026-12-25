"""Pictures for the Kindle: a PNG from Chrome becomes 1 bit a dot (1 = black, leftmost dot in the top bit), and PackBits.

Letters get a plain cut (sharp), the places with pictures get Atkinson's dots. There is no numpy, so whole pictures are
treated as one very long number: Python adds, shifts and masks those fast. Measured: 19 ms for a view without pictures."""
import ctypes, hashlib, math, os, re, struct, subprocess, zlib
from operator import sub

CUT = 160            # darker than this becomes black
BLACK = bytes(1 if i < CUT else 0 for i in range(256))
OVER = bytes(range(255, -1, -1))
SHARE = [bytes(int(i * part + half) for i in range(256)) for part, half in ((.299, 0), (.587, .5), (.114, .5))]   # the sum is never over 255
SHARES = b"".join(SHARE)

class _C:
    def __init__(self, lib):
        P, I = ctypes.c_char_p, ctypes.c_int
        lib.unfilter.argtypes, lib.unfilter.restype = [P, ctypes.c_void_p, I, I], I
        lib.greys_png.argtypes, lib.greys_png.restype = [P, ctypes.c_void_p, I, I, I, I, P], I
        lib.grey.argtypes, lib.grey.restype = [P, ctypes.c_void_p, I, I, I, I, P], I
        lib.black_bits.argtypes, lib.black_bits.restype = [P, ctypes.c_void_p, I], I
        lib.atkinson.argtypes, lib.atkinson.restype = [P, ctypes.c_void_p, I, I], I
        lib.changed.argtypes, lib.changed.restype = [P, P, I, I, ctypes.c_void_p], I
        lib.mix.argtypes, lib.mix.restype = [P, P, ctypes.c_void_p, I, I, I, I, ctypes.c_void_p], I
        lib.histogram.argtypes, lib.histogram.restype = [P, I, ctypes.c_void_p], I
        lib.packbits.argtypes, lib.packbits.restype = [P, I, ctypes.c_void_p], I
        lib.ground_new.argtypes, lib.ground_new.restype = [I], ctypes.c_void_p; V = ctypes.c_void_p
        lib.ground_end.argtypes = [V]
        lib.ground_at.argtypes, lib.ground_at.restype = [V, V, I, I, I, I, I, I], I
        self.lib = lib
    def ground(self, grey, w, h, box, dark=None):
        """(the light shade that the film's dark ground got, % of it that was white paper before), or None: it stays as it is. Changes grey (a bytearray). dark: its ground's shade, when that is known."""
        g = self.lib.ground_new(0 if dark is None else dark + 1)
        try: got = self.lib.ground_at(g, ctypes.addressof(self._out(grey)), w, h, *box)
        finally: self.lib.ground_end(g)
        return None if got < 0 else (got % 1000, got // 1000)
    @staticmethod
    def _out(buf): return (ctypes.c_char * len(buf)).from_buffer(buf) if buf else ctypes.c_char_p(b"")
    def unfilter(self, raw, out, rows, n):
        a = self._out(out); return self.lib.unfilter(raw, ctypes.addressof(a) if out else None, rows, n)
    def greys_png(self, raw, out, pw, w, h, bpp):
        a = self._out(out); return self.lib.greys_png(raw, ctypes.addressof(a) if out else None, pw, w, h, bpp, SHARES)
    def grey(self, px, out, pw, w, h, bpp):
        a = self._out(out); return self.lib.grey(px, ctypes.addressof(a) if out else None, pw, w, h, bpp, SHARES)
    def changed(self, old, new, w):
        a = (ctypes.c_int * 4)()
        r = self.lib.changed(old, new, w, len(new), ctypes.addressof(a))
        if r < 0: return False
        return tuple(a) if r else None
    def mix(self, bits, dots, out, w, h, top, places):
        r = (ctypes.c_int * (4 * len(places)))(*(v for p in places for v in p[:4]))
        a = self._out(out)
        return self.lib.mix(bits, dots, ctypes.addressof(a), w, h, top, len(places), ctypes.addressof(r))
    def black_bits(self, grey, out):
        a = self._out(out); return self.lib.black_bits(grey, ctypes.addressof(a) if out else None, len(grey))
    def atkinson(self, band, out, w, h):
        a = self._out(out); return self.lib.atkinson(band, ctypes.addressof(a) if out else None, w, h)
    def histogram(self, data):
        a = (ctypes.c_uint * 256)()
        self.lib.histogram(data, len(data), ctypes.addressof(a))
        return list(a)
    def packbits(self, data, out):
        a = self._out(out); return self.lib.packbits(data, len(data), ctypes.addressof(a) if out else None)

def _load():
    """Compile fast.c once into the cache folder; None when there is no compiler or anything fails."""
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        src = os.path.join(here, "fast.c")
        with open(src, "rb") as f, open(os.path.join(here, "ground.h"), "rb") as g: code = f.read() + g.read()
        folder = os.environ.get("ALPINE_CACHE") or os.environ.get("ALPINE_CACHE_DIR") or os.path.expanduser("~/Library/Caches/alpine")
        os.makedirs(folder, exist_ok=True)
        lib = os.path.join(folder, "fast-%s.so" % hashlib.sha1(code).hexdigest()[:12])
        if not os.path.exists(lib):
            tmp = "%s.%d.tmp" % (lib, os.getpid())
            try:
                subprocess.run(["cc", "-O3", "-shared", "-fPIC", "-Wall", "-o", tmp, src], check=True, timeout=60,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                os.replace(tmp, lib)
            finally:
                if os.path.exists(tmp):
                    try: os.unlink(tmp)
                    except OSError: pass
        return _C(ctypes.CDLL(lib))
    except Exception:
        return None

fast = _load()

# Atkinson's dots make everything under 17 black and everything over 222 white (measured): the greys have to lie between.
DARK, LIGHT, MIDDLE = 17, 222, 0.5
num = int.from_bytes


def pixels(png):
    """(width, height, bytes a dot, all dots). Chrome's fast PNG only uses the filter 'Up' (add the row above); others go to ffmpeg."""
    at, data, view = 8, [], memoryview(png)
    while at < len(png):
        n, kind = struct.unpack(">I4s", png[at:at + 8])
        if kind == b"IHDR": w, h, depth, colour = struct.unpack(">IIBB", png[at + 8:at + 18])
        if kind == b"IDAT": data.append(view[at + 8:at + 8 + n])
        at += 12 + n
    raw, bpp = zlib.decompress(data[0] if len(data) == 1 else b"".join(data)), {2: 3, 6: 4}.get(colour, 0)
    n = w * bpp
    if depth != 8 or not bpp or set(raw[::n + 1]) - {0, 2}:
        out = ffmpeg(["-f", "image2pipe", "-i", "-", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], png)
        return w, h, 3, out
    if fast and n and len(raw) == h * (n + 1):
        out = bytearray(h * n)
        if fast.unfilter(raw, out, h, n) == 0: return w, h, bpp, bytes(out)
    low, high = num(b"\x7f" * n, "big"), num(b"\x80" * n, "big")
    rows, above, above_bytes = [], 0, bytes(n)
    for at in range(0, len(raw), n + 1):
        row = raw[at + 1:at + 1 + n]
        if not raw[at]: above, above_bytes = num(row, "big"), row
        else:
            add = num(row, "big")
            if add: above = ((above & low) + (add & low)) ^ ((above ^ add) & high); above_bytes = above.to_bytes(n, "big")   # byte by byte, without carry
        rows.append(above_bytes)
    return w, h, bpp, b"".join(rows)

def ffmpeg(args, data):
    return subprocess.run(["ffmpeg", "-v", "error", *args], input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True, timeout=8).stdout

def pack(dots):   # one byte a dot (0 or 1) -> one bit a dot
    if not dots: return b""
    if len(dots) % 8: dots = dots + b"\0" * (8 - len(dots) % 8)
    n = num(dots, "big")
    n |= n >> 7; n |= n >> 14; n |= n >> 28
    return n.to_bytes(len(dots), "big")[7::8]


_BITREV = bytes(int(f"{i:08b}"[::-1], 2) for i in range(256))
_TURN_MASKS = {}

def turn(bits, w, h):
    """Turn a packed picture a quarter round (page -> glass): glass x = h - 1 - page y, glass y = page x. Input w x h, output h x w; both multiples of 8."""
    if w <= 0 or h <= 0 or w % 8 or h % 8 or len(bits) != w * h // 8: return b""
    a, b = w // 8, h // 8
    masks = _TURN_MASKS.get(b)
    if masks is None:
        rep = lambda v: int.from_bytes(v.to_bytes(8, "big") * b, "big")
        masks = _TURN_MASKS[b] = (rep(0x00AA00AA00AA00AA), rep(0x0000CCCC0000CCCC), rep(0x00000000F0F0F0F0))
        if len(_TURN_MASKS) > 8: _TURN_MASKS.pop(next(iter(_TURN_MASKS)))
    out = [None] * w
    for cx in range(a):
        x = int.from_bytes(bits[cx::a], "big")   # one column of bytes, all blocks of 8 rows at once
        t = (x ^ (x >> 7)) & masks[0]; x ^= t ^ (t << 7)
        t = (x ^ (x >> 14)) & masks[1]; x ^= t ^ (t << 14)
        t = (x ^ (x >> 28)) & masks[2]; x ^= t ^ (t << 28)
        col = x.to_bytes(h, "big")
        for k in range(8): out[cx * 8 + k] = col[k::8][::-1].translate(_BITREV)
    return b"".join(out)


def tone(sample, dark=DARK, light=LIGHT):
    """The greys of one picture -> greys that come out well as dots: its darkest to its lightest fill the whole range, and its middle
    becomes a middle grey. Both with limits: night stays darker than snow, and flat areas do not turn into noise."""
    counts, n = (fast.histogram(sample) if fast else [sample.count(i) for i in range(256)]), len(sample)
    def share(part, order):
        seen = 0
        for i in order:
            seen += counts[i]
            if seen > n * part: return i
        return order[-1]
    lo, hi = share(.01, range(256)), share(.01, range(255, -1, -1))
    if hi <= lo: return bytes(range(256))   # a flat sample keeps its greys as they are
    low, high = min(lo, 110), max(hi, 120)
    even = [min(1, max(0, (i - low) / (high - low))) for i in range(256)]
    inner = [(even[i], counts[i]) for i in range(256) if .04 < even[i] < .96]   # without black and white areas: a drawing on paper stays as it is
    many, power = sum(c for _, c in inner), 1
    if many > n / 5:
        power = math.log(MIDDLE) / math.log(sum(v * c for v, c in inner) / many)
        power = min(1.5, max(.55, power)) ** min(1, 1.6 * many / n)
    return bytes(round(dark + (light - dark) * v ** power) for v in even)


def sample(grey, w, box):
    x, y, bw, bh = box
    return b"".join(grey[r * w + x:r * w + x + bw:3] for r in range(y, y + bh, max(1, bh // 150)))

def greys(png, w, h):
    if fast:
        try:
            at, data, colour, view = 8, [], None, memoryview(png)
            while at < len(png):
                n, kind = struct.unpack(">I4s", png[at:at + 8])
                if kind == b"IHDR": pw, ph, depth, colour = struct.unpack(">IIBB", png[at + 8:at + 18])
                if kind == b"IDAT": data.append(view[at + 8:at + 8 + n])
                at += 12 + n
            raw = zlib.decompress(data[0] if len(data) == 1 else b"".join(data))
            bpp = {2: 3, 6: 4}.get(colour, 0)
            n = pw * bpp
            if depth == 8 and bpp and n and len(raw) == ph * (n + 1) and not (set(raw[::n + 1]) - {0, 2}):
                if pw < w or ph < h: raise RuntimeError("Chrome's picture is %dx%d, wanted %dx%d" % (pw, ph, w, h))
                out = bytearray(w * h)
                if fast.greys_png(raw, out, pw, w, h, bpp) == 0: return bytes(out)
        except RuntimeError: raise
        except Exception: pass
    pw, ph, bpp, px = pixels(png)
    if pw < w or ph < h: raise RuntimeError("Chrome's picture is %dx%d, wanted %dx%d" % (pw, ph, w, h))
    n = pw * ph
    if fast and len(px) >= n * bpp:
        out = bytearray(w * h)
        if fast.grey(px, out, pw, w, h, bpp) == 0: return bytes(out)
    grey = sum(num(px[i::bpp].translate(SHARE[i]), "big") for i in range(3)).to_bytes(n, "big")
    if pw != w: grey = b"".join(grey[y * pw:y * pw + w] for y in range(h))
    return grey[:w * h]

def even(table, some, ground=None):
    """One and the same shade on a good part of a picture is no photo but a ground: a window of another site, a screenshot, a slide. As dots it would be dirt behind the words,
    so the nearly black ones become black and the nearly white ones white. ground: the picture is turned over (verdict()), and its table with it: then nothing is done here."""
    if ground is not None or not some: return table
    least, dark, light = max(8, len(some) // 10), -1, 256
    for v, n in enumerate(map(some.count, range(256))):
        if n < least: continue
        if v < 72: dark = v
        elif v > 214 and light > 255: light = v
    if dark < 0 and light > 255: return table
    dark, light = dark + 8 if dark >= 0 else -1, light - 8
    return bytes(0 if v <= dark else 255 if v >= light else table[v] for v in range(256))
def to_bits(png, w, h, pictures=(), tones=None, verdicts=None): return to_dots(greys(png, w, h), w, h, pictures, tones, verdicts)

def to_dots(grey, w, h, pictures=(), tones=None, verdicts=None, photos=None):
    """A view as w x h dots. pictures: places (x, y, w, h, and if known: name, share on the screen, can move, never turn, whole width, whole height, a film's moment)
    that get Atkinson's dots. tones: a dict that keeps each picture's tone, so that its brightness does not change while it scrolls into the view.
    verdicts: a dict that keeps which pictures are drawings on a dark ground (shown on white, see verdict()); without it none are.
    photos: a list that gets the places of those that keep their own light on a dark page (night())."""
    if w <= 0 or h <= 0 or len(grey) < w * h: return b""
    if w % 8:
        w8 = (w + 7) // 8 * 8; pad = w8 - w
        rows = [grey[y * w:(y + 1) * w] + b"\0" * pad for y in range(h)]
        out = to_dots(b"".join(rows), w8, h, pictures, tones, verdicts, photos)
        row = w8 // 8; keep = w - (row - 1) * 8; last = (0xFF << (8 - keep)) & 0xFF
        return b"".join(out[y * row:y * row + row - 1] + bytes([out[y * row + row - 1] & last]) for y in range(h))
    if fast and len(grey) == w * h and len(grey) % 8 == 0 and grey:
        bits = bytearray(len(grey) // 8)
        if fast.black_bits(grey, bits) == 0: bits = bytes(bits)
        else: bits = pack(grey.translate(BLACK))
    else: bits = pack(grey.translate(BLACK))
    places = [(max(0, x), max(0, y), min(w, x + a), min(h, y + b), *more) for x, y, a, b, *more in pictures]
    places = [p for p in places if p[0] < p[2] and p[1] < p[3]]
    kind = lambda p: p[7] if len(p) > 7 else 0
    big = [p for p in places if kind(p) not in (SYMBOL, FRAME) and (p[2] - p[0]) * (p[3] - p[1]) > 20000]   # a sign that lies on one of them is a part of it
    places = [p for p in places if kind(p) != SYMBOL or not any(b[0] <= (p[0] + p[2]) / 2 < b[2] and b[1] <= (p[1] + p[3]) / 2 < b[3] for b in big)]
    if not places: return bits
    films = {}
    if fast and any(kind(p) == FILM for p in places):
        grey = bytearray(grey)
        for p in places:
            if kind(p) != FILM: continue
            played = verdicts.get(("film", p[4])) if verdicts else None   # a film looks the same standing as playing: how that was judged counts (live.py), also when a player's buttons lie over it now
            if played is not False: films[p[:4]] = fast.ground(grey, w, h, (p[0], p[1], p[2] - p[0], p[3] - p[1]), played)
    top, end = min(p[1] for p in places), max(p[3] for p in places)
    band = bytearray(grey[top * w:end * w])
    for x0, y0, x1, y1, *more in places:   # the biggest first: a small one that lies on it gets its own tone
        more = tuple(more); when = more[6:7]; name, seen, _, never = (more + (None, 1, 0, 0)[len(more):])[:4]
        some = sample(grey, w, (x0, y0, x1 - x0, y1 - y0))
        film = films.get((x0, y0, x1, y1))
        if film:
            table = paper(*film)
            for at in range((y0 - top) * w, (y1 - top) * w, w): band[at + x0:at + x1] = grey[top * w + at + x0:top * w + at + x1].translate(table)
            continue
        clear = through(grey, w, h, (x0, y0, x1, y1)) if never != FILM else None
        ground = verdict(verdicts, name, some, seen, never, more[4:6], still=True) if verdicts is not None and name and clear is None else None
        if photos is not None and clear is None and ground is None and (never == FILM or photo(verdicts, name, some, seen, never, more[4:6])): photos.append((x0, y0, x1 - x0, y1 - y0))
        known = tones.get(name) if tones is not None and name else None
        if not known or seen > known[0] + .15 or known[2:] != (ground, *when):   # a new verdict gives a new tone, and so does another moment of a film
            turn = turning(ground)
            table = tone(some.translate(turn))
            known = seen, bytes(table[v] for v in turn), ground, *when
            if tones is not None and name:
                if len(tones) > 400: tones.clear()
                tones[name] = known
        table = known[1] if clear is None else follows(known[1], clear)
        if clear is None: table = even(table, some, ground)
        for at in range((y0 - top) * w, (y1 - top) * w, w): band[at + x0:at + x1] = grey[top * w + at + x0:top * w + at + x1].translate(table)
    # ffmpeg's own error diffusion into 1 bit smears each row (ffmpeg 9); its palette filter with black and white does it right.
    row = w // 8
    dots = None
    if fast and w % 8 == 0:
        out = bytearray(row * (end - top))
        if fast.atkinson(bytes(band), out, w, end - top) == 0: dots = bytes(out)
    if dots is None:
        try:
            dots = ffmpeg(["-f", "rawvideo", "-pix_fmt", "gray", "-s", "%dx%d" % (w, end - top), "-i", "-", "-filter_complex",
                           "color=c=white:s=16x16,format=rgb24,drawbox=w=16:h=8:color=black:t=fill[p];[0]format=rgb24[i];[i][p]paletteuse=dither=atkinson",
                           "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "monow", "-"], bytes(band))
        except (OSError, subprocess.SubprocessError): return bits   # no dots, but still a picture
    if not dots: dots = None
    if dots is not None and fast and w % 8 == 0 and len(bits) == row * h and len(dots) >= row * (end - top):
        out = bytearray(len(bits))
        if fast.mix(bits, dots, out, w, h, top, places) == 0: return bytes(out)
    rows = [0] * (end - top)
    for x0, y0, x1, y1, *_ in places:
        strip = ((1 << (x1 - x0)) - 1) << (w - x1)
        for y in range(y0 - top, y1 - top): rows[y] |= strip
    mask, size = num(b"".join(r.to_bytes(row, "big") for r in rows), "big"), row * (end - top)
    plain = num(bits[top * row:end * row], "big")
    mixed = plain ^ ((plain ^ num(dots, "big")) & mask)
    return bits[:top * row] + mixed.to_bytes(size, "big") + bits[end * row:]


# ---- pictures that move (moving.py) ----
# Each place has its own fixed limit (Bayer's 8 x 8), counted from the picture's corner: what stands still in it keeps its dots. 1, 3 .. 127.
BAYER = [[sum((((c ^ r) >> i & 1) * 2 + (r >> i & 1)) << 2 * (2 - i) for i in range(3)) * 2 + 1 for c in range(8)] for r in range(8)]
limits = {}

def ordered(grey, bits, w, at, table):
    """(box, dots) of one picture: its place `at` in whole bytes. Beside the picture the dots stay as they are in bits."""
    x, y, pw, ph = at
    x0 = x // 8 * 8; bw = (x + pw + 7) // 8 * 8 - x0; box = x0, y, bw, ph
    key = (x - x0, pw, bw, ph)
    if key not in limits:   # 128 - limit in each byte: added to a grey of 0..127 it reaches the top bit when the dot is white
        if len(limits) > 20: limits.clear()
        rows = [bytes(128 - BAYER[r][(c + x0 - x) % 8] for c in range(bw)) for r in range(8)]
        strip = (((1 << pw) - 1) << (bw - pw - x + x0)).to_bytes(bw // 8, "big")
        limits[key] = num(b"".join(rows[r % 8] for r in range(ph)), "big"), num(strip * ph, "big")
    add, mask = limits[key]
    n = bw * ph
    inside = num(b"".join(grey[r * w + x0:r * w + x0 + bw] for r in range(y, y + ph)).translate(table), "big")
    white = num(pack((((inside + add) >> 7) & num(b"\1" * n, "big")).to_bytes(n, "big")), "big")
    plain = num(cut_out(bits, w, box), "big")
    return box, (plain ^ ((plain ^ ~white) & mask)).to_bytes(n // 8, "big")

def paste(bits, w, box, dots):
    x, y, bw, bh = box
    out, row, n = bytearray(bits), w // 8, bw // 8
    for r in range(bh): at = (y + r) * row + x // 8; out[at:at + n] = dots[r * n:r * n + n]
    return bytes(out)

def sign(bits, w, h, marks):
    """The play sign: a white disc with a black rim and triangle. marks: [x and y of its middle, half its size, first row, last row]."""
    if not marks: return bits
    out, row = bytearray(bits), w // 8
    def span(a, b): a, b = max(0, a), min(w, b); return ((1 << (b - a)) - 1) << (w - b) if b > a else 0
    for cx, cy, r, top, bottom in marks:
        for y in range(max(0, top, cy - r), min(h, bottom, cy + r)):
            up, line = y - cy + .5, int.from_bytes(out[y * row:y * row + row], "big")
            half = int((r * r - up * up) ** .5); line |= span(cx - half, cx + half)
            inner = (r - 5) ** 2 - up * up
            if inner > 0: half = int(inner ** .5); line &= ~span(cx - half, cx + half)
            side = r * .45 - abs(up)
            if side > 0: left = cx - int(r * .26); line |= span(left, left + int(side * 1.75))
            out[y * row:y * row + row] = line.to_bytes(row, "big")
    return bytes(out)

FRAME, FILM, SYMBOL = 1, 2, 3   # what page.js says of a place: never turned; a film; a small sign of the page itself

def through(grey, w, h, box):
    """The shade that a picture has all along its edge, if the page beside it has the same: one sees the page through it, or it could as well be so. Else None."""
    x0, y0, x1, y1 = box
    if x1 - x0 < 8 or y1 - y0 < 8: return None
    def ring(a, b, c, d):   # its rows and columns, as far as they are on the screen
        a, b, c, d, out = max(0, a), max(0, b), min(w, c), min(h, d), []
        if y0 > 0 or b >= y0: out.append(grey[b * w + a:b * w + c])
        if y1 < h or d <= y1: out.append(grey[(d - 1) * w + a:(d - 1) * w + c])
        if x0 > 0 or a >= x0: out.append(grey[b * w + a:d * w:w][:d - b])
        if x1 < w or c <= x1: out.append(grey[b * w + c - 1:d * w:w][:d - b])
        return bytes(b"".join(out))
    inside, beside = ring(x0 + 1, y0 + 1, x1 - 1, y1 - 1), ring(x0 - 2, y0 - 2, x1 + 2, y1 + 2)
    shade = main_shade(inside)
    return shade if share(inside, shade) > .9 and share(beside, shade) > .7 else None

def follows(table, shade):
    """A picture's greys -> greys, but the page's own ground in it looks as it does beside it: all black or all white."""
    plain = 0 if shade < CUT else 255
    return bytes(plain if abs(v - shade) <= 12 else table[v] for v in range(256))

def paper(ground, white):
    """Greys -> greys of a film whose ground has become light: the same as film.c does."""
    a, b = max(0, ground - 115 - white), ground - 5
    return bytes(round(DARK + (LIGHT - DARK) * min(1, max(0, (v - a) / (b - a))) ** (1.3 - .007 * white)) for v in range(256))

def share(some, shade):   # how much of it has this shade (video and GIF palettes are a little off)
    return sum(some.count(v) for v in range(max(0, shade - 4), min(256, shade + 5))) / len(some)

def main_shade(some): return max(range(256), key=[some.count(v) for v in range(256)].__getitem__)
def blank(some): return share(some, main_shade(some)) > .995

def dark_drawing(some):
    """The shade of the ground, if this is a drawing on one dark shade; else None (a photo, also one with a black surround).
    Measured: photos have .79 and more of what is not ground in soft stretches, drawings .60 and less (a wide button that runs from grey to grey)."""
    ground = main_shade(some)
    if ground > 80 or not .5 <= share(some, ground) <= .995: return None
    soft, _, rest = stretches(some, ground)
    return ground if soft <= .7 * rest else None

def stretches(some, ground):
    """How the greys on the ground lie along the rows: (dots in soft stretches, in flat ones that stand out from the ground, all dots that are not ground).
    A photo changes softly over a long way. A drawing has thin lines and letters, too short to count here, and areas of a flat shade: half of
    such a stretch lies within 7 neighbouring shades (a video's noise is less)."""
    rest, soft, flat = some.translate(bytes(0 if abs(v - ground) <= 12 else max(1, v) for v in range(256))), 0, 0
    for s in map(sorted, re.findall(rb"[^\0]{8,}", rest)):   # 8 dots of a sample are 24 on the screen
        half = len(s) // 2
        if min(map(sub, s[half:], s)) > 6: soft += len(s)
        elif s[half] > ground + 40: flat += len(s)   # nearer to it, it can be the edge of a glow
    return soft, flat, len(rest) - rest.count(0)

def outlined(some, ground): soft, flat, _ = stretches(some, ground); return flat > soft   # a drawing for sure, however little of it is seen

def turning(ground):
    """Greys -> greys of a drawing on this dark ground, turned into one on white (everything on the page's picture turns: white letters over it come out black)."""
    if ground is None: return bytes(range(256))
    return bytes(min(255, (255 - v) * 255 // (251 - ground)) for v in range(256))

class Verdicts(dict):
    """What verdict() has decided, for one page. guess: a dark strip is shown light before more is known (drawings on web pages);
    not on YouTube, where small pictures are mostly photos and would change twice."""
    guess = True

def verdict(memory, name, some, seen=1, never=0, size=(), still=False):
    """The dark ground if this picture is shown as a drawing on white, else None. It is decided once for each picture (memory[name] = (state, ground)),
    the first time any part of it is on the screen, and stays: no change from dark to light and back while he scrolls.
    Not turned: small ones (under 64 dots), what `never` says (frames), photos and film (dark_drawing). A strip of one flat dark shade says nothing:
    it is shown light at once, as "maybe" (a drawing begins that way), until other shades come or 30 % of the picture was seen (90 % while nothing in it is surely drawn: outlined); if that says photo, it changes once."""
    got = memory.get(name)
    if got and got[0] == "light" and still and seen > .5 and share(some, got[1]) < .25 and not blank(some) and dark_drawing(some) is None: memory[name] = "never", None; return None   # it was judged before it had come (faces as negatives, his picture of 21 Dec 2026)
    if got and got[0] not in ("maybe", "plain"): return got[1]
    drawing = dark_drawing(some)
    flat = blank(some) and main_shade(some) <= 80
    unsure = drawing is not None and (seen < .3 and share(some, drawing) < .85 or seen < .9 and not (getattr(memory, "guess", True) and outlined(some, drawing)))   # a strip with a good deal of non-ground looks like a drawing, also on a photo; so do stars and the edge of a glow, for longer
    if not got and (never or any(s < 64 for s in size)): state, ground = "never", None
    elif got and got[0] == "plain":   # a drawing that plays may have begun at a busy moment: it may still turn light, one time
        if drawing is None or unsure: return None
        state, ground = "light", drawing
    elif drawing is not None and not unsure: state, ground = "light", drawing
    elif unsure or flat: state, ground = "maybe", got[1] if got else drawing if unsure else main_shade(some)
    elif got and seen < .3 and main_shade(some) <= 80: state, ground = "maybe", got[1]   # a small piece of something: wait for more
    else: state, ground = "never" if got else "plain", None
    if name not in memory and len(memory) > 400: del memory[next(iter(memory))]
    memory[name] = state, ground
    if state == "maybe" and not getattr(memory, "guess", True): return None
    return ground

def curve(some, ground=None):
    """(greys -> 0..127 for ordered(), the dark ground or None). ground: from verdict(); a drawing on it is turned into one on white."""
    turn = turning(ground)
    table = tone(some.translate(turn), 0, 255)
    return bytes(table[v] >> 1 for v in turn), ground


def changed(old, new, w):
    """The box (x, y, w, h) around all dots that differ, x and w in steps of 8; None when nothing differs."""
    if not isinstance(w, int) or w <= 0 or w % 8 or len(old) != len(new): return None
    row, n = w // 8, len(new)
    if row <= 0 or n % row: return None
    if fast and row and n % row == 0:
        box = fast.changed(old, new, w)
        if box is not False: return box
    diff = (num(old, "big") ^ num(new, "big")).to_bytes(n, "big")
    top = n - len(diff.lstrip(b"\0"))
    if top == n: return None
    top, end = top // row, (len(diff.rstrip(b"\0")) + row - 1) // row
    cols = 0
    for y in range(top, end): cols |= num(diff[y * row:y * row + row], "big")
    cols = cols.to_bytes(row, "big")
    left, right = row - len(cols.lstrip(b"\0")), len(cols.rstrip(b"\0"))
    return left * 8, top, (right - left) * 8, end - top

def photo(verdicts, name, some, seen=1, never=0, size=()):
    """Does this picture keep its own light when the page is dark? Photos do. A drawing on a light ground goes white on black with the page, as one on a dark ground
    becomes black on white on a light page: the same judgement (verdict()), the other way round. So do signs, small pictures, and frames: one is a page in the page, and often
    an empty one that nobody sees lies over all of it (a cookie window that waits)."""
    if never in (SYMBOL, FRAME) or any(s < 64 for s in size): return False
    over = some.translate(OVER)
    return (dark_drawing(over) if verdicts is None or not name else verdict(verdicts, ("light", name), over, seen, 0, size, still=True)) is None

def night(bits, w, h, places):
    """In dark mode the Kindle's display turns the whole page, black for white. The photos are turned beforehand, so there they come out as they are."""
    if not places: return bits
    rows = [0] * h
    for x, y, a, b in places:
        strip = ((1 << a) - 1) << (w - x - a)
        for r in range(y, y + b): rows[r] |= strip   # one that lies on another is not turned twice
    return (num(bits, "big") ^ num(b"".join(r.to_bytes(w // 8, "big") for r in rows), "big")).to_bytes(len(bits), "big")


def cut_out(bits, w, box):
    x, y, bw, bh = box
    if bw == w: return bits[y * w // 8:(y + bh) * w // 8]
    return b"".join(bits[(r * w + x) // 8:(r * w + x + bw) // 8] for r in range(y, y + bh))


RUN = re.compile(rb"(.)\1{2,127}", re.S)

def packbits(data):
    """Apple's PackBits over the whole data: n < 128 = n + 1 bytes follow, n > 128 = the next byte 257 - n times."""
    if fast:
        out = bytearray(len(data) + len(data) // 128 + 4)
        n = fast.packbits(data, out)
        if n >= 0: return bytes(out[:n])
    out, at = [], 0
    def plain(a, b):
        for i in range(a, b, 128): piece = data[i:min(i + 128, b)]; out.append(bytes((len(piece) - 1,)) + piece)
    for m in RUN.finditer(data):
        plain(at, m.start()); at = m.end()
        out.append(bytes((257 - at + m.start(), data[m.start()])))
    plain(at, len(data))
    return b"".join(out)

def unpackbits(data):
    out, at = [], 0
    while at < len(data):
        n = data[at]; at += 1
        if n < 128: out.append(data[at:at + n + 1]); at += n + 1
        elif n > 128: out.append(data[at:at + 1] * (257 - n)); at += 1
    return b"".join(out)


def to_png(bits, w, h):   # for `alpine check`: what the Kindle would show, as a file for the Mac
    row = w // 8
    rows = b"".join(b"\0" + bytes(255 - b for b in bits[y * row:y * row + row]) for y in range(h))   # in a PNG 1 is white
    part = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 1, 0, 0, 0, 0)) + part(b"IDAT", zlib.compress(rows)) + part(b"IEND", b"")
