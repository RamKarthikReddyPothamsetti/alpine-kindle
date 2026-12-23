"""The two parts in C, called from Python. They are built when they are missing or older than their source: any computer with a C compiler will do."""
import ctypes, os, subprocess, tempfile
here = os.path.dirname(os.path.abspath(__file__))
SOURCES = [os.path.join(here, f) for f in ("dots.c", "rows.c", "dots.h", "noise.h")]


class Letters(ctypes.Structure): _fields_ = [(n, ctypes.c_int) for n in "xywh"] + [(n, ctypes.c_uint8) for n in ("r", "g", "b", "signs")]
class Picture(ctypes.Structure): _fields_ = [(n, ctypes.c_int) for n in "xywh"]


def library():
    to = os.path.join(here, "build", "fast.so")
    if not os.path.exists(to) or os.path.getmtime(to) < max(map(os.path.getmtime, SOURCES)):
        os.makedirs(os.path.dirname(to), exist_ok=True)
        fd, new = tempfile.mkstemp(dir=os.path.dirname(to)); os.close(fd)
        subprocess.run([os.environ.get("CC", "cc"), "-std=gnu11", "-O2", "-shared", "-fPIC", "-o", new] + SOURCES[:2] + ["-lm"], check=True)
        os.replace(new, to)
    return ctypes.CDLL(to)


lib = library()


def dots(colours, w, h, letters, pictures, row, dark=False):
    """w x h x 3 bytes of colour to one bit a dot. letters: x, y, w, h, r, g, b, signs; pictures: x, y, w, h; row: the page's row at the top."""
    one = ctypes.create_string_buffer(w * h)
    if lib.dots_make(colours, w, h, (Letters * len(letters))(*letters), len(letters), (Picture * len(pictures))(*pictures), len(pictures), row, int(dark), one): raise MemoryError
    return bits(one, w, h)


def bits(one, w, h):
    out = ctypes.create_string_buffer((w + 7) // 8 * h)
    lib.rows_bits(one, w, h, out)
    return out.raw


def pack(data):
    out = ctypes.create_string_buffer(len(data) + len(data) // 128 + 2)
    n = lib.rows_pack(data, len(data), out)
    return out.raw[:n]
