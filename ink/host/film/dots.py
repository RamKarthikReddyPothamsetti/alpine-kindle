"""dots.c for Python. It is built once, into the folder of our notes, and again when its source changes."""
import ctypes, hashlib, os, subprocess
from system import STATE, Trouble, tool

AS_FILMED, AUTO = 0, 1
_library = None


def library():
    global _library
    if _library: return _library
    source = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dots.c")
    with open(source, "rb") as f: name = "dots-%s.so" % hashlib.sha256(f.read()).hexdigest()[:12]
    path = os.path.join(STATE, name)
    if not os.path.exists(path):
        os.makedirs(STATE, 0o700, exist_ok=True)
        made = subprocess.run([tool("cc"), "-O3", "-std=c11", "-shared", "-fPIC", "-o", path + ".new", source, "-lm"], stderr=subprocess.PIPE)
        if made.returncode: raise Trouble("The part that draws films could not be built on your computer.")
        os.replace(path + ".new", path)
    l = ctypes.CDLL(path)
    l.dots_new.restype, l.dots_new.argtypes = ctypes.c_void_p, [ctypes.c_int] * 3
    l.dots_free.restype, l.dots_free.argtypes = None, [ctypes.c_void_p]
    l.dots_size.argtypes = [ctypes.c_void_p]
    l.dots_take.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_double, ctypes.c_int]
    l.dots_field.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p]
    _library = l; return l


class Dots:
    def __init__(self, w, h, fields):
        self.l = library(); self.d = self.l.dots_new(w, h, fields)
        if not self.d: raise ValueError((w, h, fields))
        self.size, self.whole = self.l.dots_size(self.d), w * h; self.out = ctypes.create_string_buffer(self.size * 129 // 128 + 8)
    def take(self, grey, ms, way):
        """The next picture, `ms` after the last. True: it is shown black on white though it is white on black."""
        if len(grey) != self.whole: raise ValueError(len(grey))
        return bool(self.l.dots_take(self.d, grey, ms, way))
    def field(self, k): return ctypes.string_at(self.out, self.l.dots_field(self.d, k, self.out))
    def close(self):
        if self.d: self.l.dots_free(self.d); self.d = None
    __del__ = close


def unpack(packed, last):
    """What the Kindle does with it; for the tests."""
    at, i = 0, 0
    while i < len(packed):
        n = packed[i]; i += 1
        if n > 127: at += n - 127; continue
        for b in packed[i:i + n + 1]: last[at] ^= b; at += 1
        i += n + 1
    return at
