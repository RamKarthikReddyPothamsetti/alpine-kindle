"""The three parts in C, called from Python. They are built when they are missing or older than their source: any computer with a C compiler will do."""
import ctypes, os, struct, subprocess, tempfile, zlib
here = os.path.dirname(os.path.abspath(__file__))
SOURCES = [os.path.join(here, f) for f in ("dots.c", "rows.c", "colours.c", "dots.h", "noise.h")]


class Letters(ctypes.Structure): _fields_ = [(n, ctypes.c_int) for n in "xywh"] + [(n, ctypes.c_uint8) for n in ("r", "g", "b", "signs")]
class Box(ctypes.Structure): _fields_ = [(n, ctypes.c_int) for n in "xywh"]
class Picture(ctypes.Structure): _fields_ = [(n, ctypes.c_int) for n in ("x", "y", "w", "h", "photo")]


def library():
    to = os.path.join(here, "build", "fast.so")
    if not os.path.exists(to) or os.path.getmtime(to) < max(map(os.path.getmtime, SOURCES)):
        os.makedirs(os.path.dirname(to), exist_ok=True)
        fd, new = tempfile.mkstemp(dir=os.path.dirname(to)); os.close(fd)
        subprocess.run([os.environ.get("CC", "cc"), "-std=gnu11", "-O2", "-shared", "-fPIC", "-o", new] + SOURCES[:3] + ["-lm"], check=True)
        os.replace(new, to)
    return ctypes.CDLL(to)


lib = library()


def colours(png, keep=None):
    """A picture from Chrome to (how many rows, their colours: keep x 3 bytes a row, None: all of it)."""
    at, packed = 8, []
    while at < len(png):
        n, kind = struct.unpack_from(">I4s", png, at); body = png[at + 8:at + 8 + n]; at += 12 + n
        if kind == b"IHDR": w, h, _, sort = struct.unpack_from(">IIBB", body)
        elif kind == b"IDAT": packed.append(body)
    keep = keep or w; out = ctypes.create_string_buffer(keep * h * 3); each = {2: 3, 6: 4}.get(sort, 0); rows = zlib.decompress(b"".join(packed))
    if len(rows) != h * (w * each + 1) or lib.colours_from_png(rows, w, h, each, keep, out): raise ValueError("a picture of %d x %d, of sort %d" % (w, h, sort))
    return h, out.raw


def grey(colours, w, h, at, a, b, turned=False):
    """The piece `at` (x0, y0, x1, y1) of a picture as a x b greys; turned: its top becomes the right edge."""
    out = ctypes.create_string_buffer(a * b); lib.colours_piece(colours, w, h, (ctypes.c_double * 4)(*at), a, b, int(turned), out); return out.raw
def even(colours, w, h, veils):
    """What shines through a ground that is nearly one (a bar over a photo) becomes that ground; what is painted above it stays. Not where it lies over half of the window: that is there to darken the page. veils: as parts.py has them."""
    inside = [((max(0, round(x)), max(0, round(y)), min(w, round(x + a)), min(h, round(y + b))), colour, hides) for x, y, a, b, colour, hides, _ in veils]
    inside = [(at, colour, hides) for at, colour, hides in inside if at[2] > at[0] and at[3] > at[1] and (hides == 1 or (at[2] - at[0]) * (at[3] - at[1]) * 2 < w * h)]
    if all(hides == 1 for _, _, hides in inside): return colours
    out = ctypes.create_string_buffer(colours, len(colours))
    for at, colour, hides in inside: lib.colours_even(colours, w, (ctypes.c_int * 4)(*at), colour and bytes(colour), ctypes.c_double(hides), out)
    return out.raw
def differ(one, other, w, h, cell, but=(0, 0, 0, 0)):
    """The squares of `cell` dots in which two pictures of the same size differ, but not here (x0, y0, x1, y1): a set of (across, down)."""
    n = -(-w // cell); out = ctypes.create_string_buffer(n * -(-h // cell)); lib.colours_differ(one, other, w, h, cell, (ctypes.c_double * 4)(*but), out); return {(i % n, i // n) for i, d in enumerate(out.raw) if d}


def dots(colours, w, h, letters, pictures, boxes, rows, dark=False):
    """w x h x 3 bytes of colour to (one bit a dot, what is a photo, one byte a row: does something lie there that could be ground if the window did not cut it). letters: x, y, w, h, r, g, b, signs; pictures: x, y, w, h, 1 a photo, 0 none, -1 not known; boxes: x, y, w, h of all that paints something; rows: the number of each row, on which its pattern hangs."""
    one, wide, pictures = ctypes.create_string_buffer(w * h), ctypes.create_string_buffer(h), (Picture * len(pictures))(*pictures)
    if lib.dots_make(colours, w, h, (Letters * len(letters))(*letters), len(letters), pictures, len(pictures), (Box * len(boxes))(*boxes), len(boxes), (ctypes.c_int * h)(*rows), int(dark), one, wide): raise MemoryError
    return bits(one, w, h), [p.photo for p in pictures], wide.raw


def bits(one, w, h):
    out = ctypes.create_string_buffer((w + 7) // 8 * h)
    lib.rows_bits(one, w, h, out)
    return out.raw


def pack(data):
    out = ctypes.create_string_buffer(len(data) + len(data) // 128 + 2)
    n = lib.rows_pack(data, len(data), out)
    return out.raw[:n]
