"""Shared helpers for the tests of the shell (apps/tests/*.py, desk/test_v2.py, desk/sim_test.py). Not a suite itself.
Standard library only. Written from the contracts; nothing here comes from the code under test.

Environment (all optional; run_all.sh sets them so that every suite tests one frozen copy of the code):
    CODE_ROOT     the project folder (or a work copy) whose apps/ and desk/ are tested; default: the project of this file
    SIM_DIR       the folder with sim-probe and sim-term; default CODE_ROOT/apps/out
    DESK_SIM      a ready Desk stand-in (desk.c built with -DDESK_SIM); default: each suite builds its own
    ALPINE_WORK   where a suite makes its own work folder; default: the system's temp folder
    SHOT_FINGERS  2 or 3: the build-time constant of desk/SPEC-1A.md section 7; default 2 (changed 20 Dec, 10:10)
Design references are kept in apps/tests/ref/. Their names carry a hash of the query and of the design's files, so a
changed design is drawn again and an old picture is never used for it.
"""
import atexit
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from concurrent.futures import ThreadPoolExecutor

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.environ.get('CODE_ROOT') or os.path.dirname(os.path.dirname(TESTS)))
APPS = os.path.join(ROOT, 'apps')
DESK = os.path.join(ROOT, 'desk')
SIM_DIR = os.path.abspath(os.environ.get('SIM_DIR') or os.path.join(APPS, 'out'))
PROBE = os.path.join(SIM_DIR, 'sim-probe')
TERM = os.path.join(SIM_DIR, 'sim-term')
SHELL_SRC = os.path.join(DESK, 'out')
DESIGN = os.path.join(ROOT, 'design', 'retro')
REF_SH = os.path.join(DESK, 'ref.sh')
REF_DIR = os.path.join(TESTS, 'ref')
SHOT_FINGERS = int(os.environ.get('SHOT_FINGERS') or 2)

W, H, BAR, ROWB = 1072, 1448, 40, 134


# ---- work folders ------------------------------------------------------------------------------------------------

_keep = []


def work_dir(suite):
    """A folder of this process only (two suites, or two runs of one suite, never share a dump). It is removed at the
    end unless keep_work() was called (a failed run keeps it, so that the outputs can be read)."""
    base = os.environ.get('ALPINE_WORK') or None
    if base:
        os.makedirs(base, exist_ok=True)
    d = tempfile.mkdtemp(prefix=f'alpine-{suite}-', dir=base)
    atexit.register(lambda: None if d in _keep else shutil.rmtree(d, ignore_errors=True))
    return d


def keep_work(d):
    if d not in _keep:
        _keep.append(d)


def shell_copy(parent, name, glance=None):
    """A folder with desk/out's pictures and letters (never desk/out's own glance.bit), plus glance (bytes) as
    glance.bit when given."""
    d = os.path.join(parent, name)
    os.makedirs(d, exist_ok=True)
    for n in os.listdir(SHELL_SRC):
        p = os.path.join(SHELL_SRC, n)
        if n != 'glance.bit' and os.path.isfile(p) and n.endswith(('.bit', '.json')):
            shutil.copy(p, d)
    if glance is not None:
        put_file(os.path.join(d, 'glance.bit'), glance)
    return d


def old_pictures():
    """A hint when desk/out was made before the design changed: then every comparison with the design fails."""
    made = os.path.join(SHELL_SRC, 'panel.bit')
    src = os.path.join(DESIGN, 'controls.js')
    if os.path.exists(made) and os.path.getmtime(made) < os.path.getmtime(src):
        print('note: desk/out/panel.bit is older than design/retro/controls.js: the panel comparisons can fail until '
              'desk/build.sh has run', flush=True)


def put_file(path, data):
    """As the Mac replaces a file on the Kindle: a new file, then an atomic rename. None removes it."""
    if data is None:
        if os.path.exists(path):
            os.remove(path)
        return
    tmp = path + '.new'
    with open(tmp, 'wb') as f:
        f.write(data)
    os.replace(tmp, path)


# ---- how to repeat a run -------------------------------------------------------------------------------------------

def repro(prog, args, script, env, cwd):
    """One line that repeats a stand-in run by hand (its dumps go to cwd, the suite's work folder)."""
    keys = ('INK_SHELL_DIR', 'INK_NO_SHELL', 'INK_SHOT_DIR', 'SIM_PTY', 'SIM_TOUCH')
    e = ' '.join(f"{k}='{env[k]}'" for k in keys if k in env)
    lines = "\\n".join(script).replace("'", "'\\''").replace('%', '%%').replace('\x1b', '\\033')
    return f"cd '{cwd}' && printf '{lines}\\n' | {e} '{prog}'{''.join(' ' + a for a in args)}"


# ---- pictures ------------------------------------------------------------------------------------------------------

UNPACK = [bytes((b >> (7 - k)) & 1 for k in range(8)) for b in range(256)]  # MSB first, 1 = black
BW = bytes(1 if v < 128 else 0 for v in range(256))                         # grey -> 1 = black


class Dump:
    """A grey picture: w x h, one byte a dot, 0 black .. 255 white."""
    def __init__(self, w, h, px):
        self.w, self.h, self.px = w, h, px

    def row(self, y):
        return self.px[y * self.w:(y + 1) * self.w]


def load_pgm(path):
    try:
        data = open(path, 'rb').read()
    except (OSError, TypeError):
        return None
    m = re.match(rb'P5\s+(?:#[^\n]*\n\s*)*(\d+)\s+(\d+)\s+(\d+)\s', data)
    if not m:
        return None
    w, h = int(m[1]), int(m[2])
    px = data[m.end():m.end() + w * h]
    return Dump(w, h, px) if len(px) == w * h else None


def load_bits(path_or_bytes):
    """A packed picture (134 bytes a row, 1 = black) as a Dump with the values 0 and 255."""
    data = path_or_bytes if isinstance(path_or_bytes, bytes) else open(path_or_bytes, 'rb').read()
    tab = [bytes(0 if v else 255 for v in UNPACK[b]) for b in range(256)]
    return Dump(W, len(data) // ROWB, b''.join(tab[b] for b in data))


class PngError(Exception):
    pass


def read_png(path):
    """Decodes a PNG with the standard library only: every bit depth up to 16, grey, RGB, palette, with or without
    alpha, not interlaced. Checks the signature, the order of the chunks, every CRC and the length of the data.
    Returns (Dump, (bit depth, colour type)); grey = the picture's level scaled to 0..255 (colours: their mean)."""
    data = open(path, 'rb').read()
    if data[:8] != b'\x89PNG\r\n\x1a\n':
        raise PngError(f'not a PNG: starts with {data[:8]!r}')
    i, chunks = 8, []
    while i < len(data):
        if i + 12 > len(data):
            raise PngError(f'cut off inside a chunk at byte {i} of {len(data)}')
        n, kind = struct.unpack('>I4s', data[i:i + 8])
        body, crc = data[i + 8:i + 8 + n], data[i + 8 + n:i + 12 + n]
        if len(body) != n or len(crc) != 4:
            raise PngError(f'chunk {kind!r} at byte {i} is cut off')
        if struct.unpack('>I', crc)[0] != zlib.crc32(kind + body) & 0xffffffff:
            raise PngError(f'chunk {kind!r} at byte {i}: wrong CRC')
        chunks.append((kind, body))
        i += 12 + n
    if not chunks or chunks[0][0] != b'IHDR' or len(chunks[0][1]) != 13:
        raise PngError('the first chunk is not a 13-byte IHDR')
    if chunks[-1][0] != b'IEND' or [k for k, _ in chunks].count(b'IEND') != 1:
        raise PngError('IEND is not the one last chunk')
    w, h, depth, ctype, comp, filt, lace = struct.unpack('>IIBBBBB', chunks[0][1])
    allowed = {0: (1, 2, 4, 8, 16), 2: (8, 16), 3: (1, 2, 4, 8), 4: (8, 16), 6: (8, 16)}
    if depth not in allowed.get(ctype, ()) or comp or filt or lace:
        raise PngError(f'depth {depth}, colour {ctype}, compression {comp}, filter {filt}, interlace {lace}')
    kinds = [k for k, _ in chunks]
    first, last = kinds.index(b'IDAT') if b'IDAT' in kinds else -1, len(kinds) - 1 - kinds[::-1].index(b'IDAT') \
        if b'IDAT' in kinds else -1
    if first < 0 or any(k != b'IDAT' for k in kinds[first:last + 1]):
        raise PngError('no IDAT, or IDAT chunks that do not follow each other')
    pal = next((b for k, b in chunks if k == b'PLTE'), b'')
    if ctype == 3 and not pal:
        raise PngError('palette picture without PLTE')
    z = zlib.decompressobj()
    try:
        raw = z.decompress(b''.join(b for k, b in chunks if k == b'IDAT'))
    except zlib.error as e:
        raise PngError(f'the data does not unpack: {e}')
    if not z.eof or z.unused_data:
        raise PngError('the compressed data does not end where it should')
    nch = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ctype]
    stride, bpp = (w * nch * depth + 7) // 8, max(1, nch * depth // 8)
    if len(raw) != h * (stride + 1):
        raise PngError(f'{len(raw)} bytes of picture data, {h * (stride + 1)} expected')
    out, prev = bytearray(), bytearray(stride)
    if depth < 8:
        per = 8 // depth
        mask, top = (1 << depth) - 1, (1 << depth) - 1
        split = [bytes((b >> (8 - depth * (k + 1))) & mask for k in range(per)) for b in range(256)]
        scale = bytes(v * 255 // top if v <= top else 0 for v in range(256))
    for y in range(h):
        f, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        if f == 1:
            for x in range(bpp, stride):
                line[x] = (line[x] + line[x - bpp]) & 255
        elif f == 2:
            for x in range(stride):
                line[x] = (line[x] + prev[x]) & 255
        elif f == 3:
            for x in range(stride):
                line[x] = (line[x] + (((line[x - bpp] if x >= bpp else 0) + prev[x]) >> 1)) & 255
        elif f == 4:
            for x in range(stride):
                a, b, c = line[x - bpp] if x >= bpp else 0, prev[x], prev[x - bpp] if x >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        elif f:
            raise PngError(f'row {y}: unknown filter {f}')
        prev = line
        if depth < 8:
            v = b''.join(split[b] for b in line)[:w]
            if ctype == 3:
                row = bytes(sum(pal[3 * i:3 * i + 3]) // 3 for i in v)
            else:
                row = v.translate(scale)
        else:
            step = depth // 8
            vals = line[::step]  # the high byte of 16-bit samples
            if ctype == 3:
                row = bytes(sum(pal[3 * i:3 * i + 3]) // 3 for i in vals)
            elif ctype in (0, 4):
                row = bytes(vals[::nch])
            else:
                row = bytes(sum(vals[i:i + 3]) // 3 for i in range(0, len(vals), nch))
        out += row
    return Dump(w, h, bytes(out)), (depth, ctype)


def pic_diff(a, b, y0=0, y1=H - 1, tol=0, holes=()):
    """'' when rows y0..y1 of two Dumps are equal (each dot within tol), else what differs. holes: rectangles
    (x0, y0, x1, y1) left out."""
    if a is None or b is None:
        return 'a picture is missing'
    if a.w != b.w or a.h <= y1 or b.h <= y1:
        return f'sizes {a.w} x {a.h} and {b.w} x {b.h}'
    n, first, last = 0, None, None
    for y in range(y0, y1 + 1):
        ra, rb = a.row(y), b.row(y)
        if ra == rb:
            continue
        for x in range(a.w):
            if abs(ra[x] - rb[x]) > tol and not any(p <= x <= r and q <= y <= s for p, q, r, s in holes):
                n += 1
                first = first or (x, y, ra[x], rb[x])
                last = (x, y)
    return '' if not n else f'{n} dots differ, first at x={first[0]} y={first[1]} ({first[2]} against {first[3]}), ' \
                            f'last at x={last[0]} y={last[1]}'


# ---- the bar's letters (desk/out/font.json: {code: {adv, bits: [[dx, dy], ...]}}, grid dots, dy from the baseline) ----

_font = {}


def font():
    if not _font:
        _font.update(json.load(open(os.path.join(SHELL_SRC, 'font.json'))))
    return _font


def text_width(s):
    return sum(font()[str(ord(c))]['adv'] for c in s)


def text_dots(s, gx, gy):
    """The grid dots of a text as the design's text() draws it: each letter's dots, then x moves on by its adv."""
    dots, x = set(), gx
    for c in s:
        g = font()[str(ord(c))]
        dots |= {(x + dx, gy + dy) for dx, dy in g['bits']}
        x += g['adv']
    return dots


def with_text(dump, s, gx, gy):
    """A copy of a picture with a black text at grid (gx, gy)."""
    px = bytearray(dump.px)
    for x, y in text_dots(s, gx, gy):
        for yy in (2 * y, 2 * y + 1):
            px[yy * dump.w + 2 * x:yy * dump.w + 2 * x + 2] = b'\0\0'
    return Dump(dump.w, dump.h, bytes(px))


def find_text(dump, s, x0, y0, x1, y1):
    """Grid places (gx, baseline) where the text s stands in black on white inside the px rectangle."""
    dots = text_dots(s, 0, 0)
    lo, hi = min(d[1] for d in dots), max(d[1] for d in dots)
    wide = text_width(s)
    g = [[dump.px[2 * y * dump.w + 2 * x] < 128 for x in range(dump.w // 2)] for y in range(y0 // 2, y1 // 2 + 1)]
    out = []
    for by in range(y0 // 2 - lo, y1 // 2 - hi + 1):
        for bx in range(x0 // 2, x1 // 2 - wide + 1):
            if all(g[by + dy - y0 // 2][bx + dx] for dx, dy in dots):
                n = sum(g[y - y0 // 2][x] for y in range(by + lo, by + hi + 1) for x in range(bx, bx + wide))
                if n == len(dots):
                    out.append((bx, by))
    return out


# ---- design references (desk/ref.sh) ---------------------------------------------------------------------------------

_design = []


def design_hash():
    if not _design:
        h = hashlib.sha1()
        for n in ('index.html', 'kit.js', 'ui.js', 'home.js', 'pages.js', 'controls.js'):
            h.update(open(os.path.join(DESIGN, n), 'rb').read())
        _design.append(h.hexdigest()[:8])
    return _design[0]


def ref_name(query):
    return 'r-%s-%s-%s' % (re.sub(r'[^A-Za-z0-9-]+', '_', query)[:60], hashlib.sha1(query.encode()).hexdigest()[:8],
                           design_hash())


def ref_path(query):
    return os.path.join(REF_DIR, ref_name(query) + '.bit')


def ensure_refs(queries, quiet=False):
    """Draws the references that are missing, six at a time. Returns {query: error} for those that failed."""
    os.makedirs(REF_DIR, exist_ok=True)
    missing = [q for q in dict.fromkeys(queries)
               if not (os.path.exists(ref_path(q)) and os.path.getsize(ref_path(q)) == ROWB * H)]
    if missing and not quiet:
        print(f'drawing {len(missing)} design reference(s) with desk/ref.sh ...', flush=True)
    env = dict(os.environ, REF_DIR=REF_DIR)

    def one(q):
        try:
            p = subprocess.run(['sh', REF_SH, ref_name(q), q], env=env, capture_output=True, text=True, timeout=180)
            return q, None if p.returncode == 0 else (p.stderr or p.stdout).strip()[-300:] or f'exit {p.returncode}'
        except (subprocess.TimeoutExpired, OSError) as e:
            return q, str(e)

    with ThreadPoolExecutor(6) as pool:
        bad = {q: e for q, e in pool.map(one, missing) if e}
    for q, e in bad.items():
        print(f'note: ref.sh failed for {q!r}: {e}', flush=True)
    return bad


_refs = {}


def ref(query):
    """The design reference as a Dump (0 and 255), or None."""
    if query not in _refs:
        p = ref_path(query)
        ok = os.path.exists(p) and os.path.getsize(p) == ROWB * H
        _refs[query] = load_bits(p) if ok else None
    return _refs[query]


def barq(time='3:42 PM', batt=72, chg=0, wifi=1, mac=1, date='Fri 18 Dec', s='news-proto'):
    return f's={s}&bar={date}|{time}|{batt}|{chg}|{wifi}|{mac}'


# ---- desk.c as a Mac program ------------------------------------------------------------------------------------------

def build_desk_sim(out):
    """Builds Desk's stand-in as SPEC-v2 section 7 asks. Returns the compiler's complaint, '' when there is none."""
    c = subprocess.run(['cc', '-DDESK_SIM', '-fsanitize=address,undefined', '-Wall', '-Wextra', '-Werror', '-o', out,
                        os.path.join(DESK, 'desk.c')], capture_output=True, text=True)
    return '' if c.returncode == 0 else (c.stderr or f'exit {c.returncode}')


def desk_sim(workdir):
    """(path of Desk's stand-in, the compiler's complaint). Uses DESK_SIM when it is set."""
    ready = os.environ.get('DESK_SIM')
    if ready:
        return ready, '' if os.path.exists(ready) else f'{ready} does not exist'
    exe = os.path.join(workdir, 'desk-sim')
    return exe, build_desk_sim(exe)


# ---- splitting a suite ---------------------------------------------------------------------------------------------------

TAP_MS = 50  # how long the stand-in's `tap` of Desk stays down


def by_landing(script, ev):
    """Desk's page taps act at their lift (SPEC-1A 7: at most 100 ms after the landing), 50 ms after a `tap` line. ev: [(ms, kind, ...)]
    of one run, kinds screen, start, end and others. Gives an event that came exactly 50 ms after the landing of a `tap` the time of
    that landing, and shifts the end of an app started so (the next screen or end) with it; so the suites can name one time for both. The
    50 ms themselves, and the 100 ms of a longer tap, are tested in test_gestures.py (desk_press)."""
    taps, now = set(), 0
    for l in script.splitlines():
        w = l.split()
        if w[:1] == ['after']:
            now += int(w[1])
        elif w[:1] == ['tap']:
            taps.add(now)
    out, app = [], False
    for e in ev:
        if e[1] in ('screen', 'start', 'end'):
            late = e[0] - TAP_MS in taps
            if late or app:
                e = (e[0] - TAP_MS, *e[1:])
            app = late if e[1] == 'start' else app and e[1] == 'end' and late
        out.append(e)
    return out


def take_part(argv):
    """Removes `--part K/N` from argv. Returns (k, n, rest): run the tests number i with i % n == k - 1."""
    rest, k, n = [], 1, 1
    it = iter(argv)
    for a in it:
        if a == '--part' or a.startswith('--part='):
            v = a[7:] if '=' in a else next(it, '')
            m = re.fullmatch(r'(\d+)/(\d+)', v)
            if not m or not 1 <= int(m[1]) <= int(m[2]):
                sys.exit(f'--part wants K/N, for example 1/3, not {v!r}')
            k, n = int(m[1]), int(m[2])
        else:
            rest.append(a)
    return k, n, rest


if __name__ == '__main__':
    if sys.argv[1:] == ['build-desk']:
        sys.exit('usage: common.py build-desk OUT')
    if len(sys.argv) == 3 and sys.argv[1] == 'build-desk':
        msg = build_desk_sim(sys.argv[2])
        if msg:
            print(msg[-3000:])
        sys.exit(1 if msg else 0)
    print(__doc__)
