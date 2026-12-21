#!/usr/bin/env python3
"""Tests for Sketch (apps/SPEC-1B.md sections 0 and 5), written from the contract before the patch was read.

Runs the Mac stand-in SIM_DIR/sim-sketch (apps/build.sh simapp sketch) on canvas files made here, and reads back every file
that it leaves. Inkwell's own Sketch is built once from the same copy of the code (without ports/sketch.patch).

    python3 apps/tests/test_sketch.py              all tests
    python3 apps/tests/test_sketch.py t2 t5        only the tests whose name starts with one of these words

Prints each failed check with the command that repeats the run, then "N checks, M failed".
Exit code: 0 all passed, 1 some failed, 2 the stand-in is missing. Environment: see common.py. Standard library only.
A full disk is played with a limit on the size of a file (RLIMIT_FSIZE): write() fails in the middle, as on a full disk.
"""
import os
import random
import re
import resource
import shutil
import signal
import struct
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

import common
from common import SIM_DIR, W, H, BAR

APP = os.path.join(SIM_DIR, 'sim-sketch')
WORK = common.work_dir('sketch')
SHELL = common.shell_copy(WORK, 'shell')
TOP = BAR + 150          # the canvas starts below the toolbar: app y 150
CH = H - TOP             # our canvas's height: 1258
TODAY = 'canvas-old-20261218.bmp'  # the stand-in's clock: 18 Dec 2026, 3:42 PM
CHECKS, FAILS = 0, []


def check(name, ok, expected=None, got=None, run=None):
    global CHECKS
    CHECKS += 1
    if not ok:
        msg = name if expected is None and got is None else f'{name}: expected {expected}; got {got}'
        FAILS.append(msg)
        print('FAIL ' + msg + (f'\n     repeat: {run.repeat}' if run else ''), flush=True)
    return bool(ok)


# ---- pictures ---------------------------------------------------------------------------------------------------------

def bmp(rows, width=W, palette=None, gap=0, height=None, bits=8, comp=0, used=256):
    """A BMP file of these rows (top to bottom). height: what the header says, when it lies."""
    stride = (width * bits // 8 + 3) & ~3
    pal = b''.join(bytes((v, v, v, 0)) for v in (palette or range(256))) if bits == 8 else b''
    off = 54 + len(pal) + gap
    body = b''.join(r + bytes(stride - len(r)) for r in reversed(rows))
    return struct.pack('<2sIHHI', b'BM', off + len(body), 0, 0, off) + \
        struct.pack('<IiiHHIIiiII', 40, width, len(rows) if height is None else height, 1, bits, comp, len(body), 11811, 11811, used, used) + \
        pal + bytes(gap) + body


def read_bmp(data):
    """Rows of grey, top to bottom, with the palette applied; or a text that says what is wrong."""
    if not data or len(data) < 54 or data[:2] != b'BM':
        return 'not a BMP'
    size, _, _, off = struct.unpack('<IHHI', data[2:14])
    hsize, w, h, planes, bits, comp, isize = struct.unpack('<IiiHHII', data[14:38])
    if (w, planes, bits, comp) != (W, 1, 8, 0) or not 1 <= h <= 8000:
        return f'width {w} height {h} planes {planes} bits {bits} compression {comp}'
    if len(data) != off + W * h or size != len(data):
        return f'{len(data)} bytes, the header says {size}, {off + W * h} needed for {h} rows'
    if isize not in (0, W * h):
        return f'picture size {isize} in the header'
    pal = data[14 + hsize:off]
    if len(pal) < 1024:
        return 'no palette of 256'
    grey = bytes(pal[4 * i] for i in range(256))
    px = data[off:] if grey == bytes(range(256)) else data[off:].translate(grey)
    return [px[(h - 1 - y) * W:(h - y) * W] for y in range(h)]


def noise(h, seed=1):
    """h rows where every row is different and every grey comes up."""
    rnd = random.Random(seed)
    return [rnd.randbytes(W) for _ in range(h)]


WHITE = b'\xff' * W


# ---- runs -------------------------------------------------------------------------------------------------------------

class Run:
    """One session. files: name -> bytes in the sketches folder before it. Lines "look FN": the stand-in stops there (a dump
    into a pipe) until FN(self, picture) has returned."""
    def __init__(self, name, script, files=None, old=None, exe=APP, env=None, limit=None):
        self.dir = old.dir if old else os.path.join(WORK, name)
        if not old:
            shutil.rmtree(self.dir, ignore_errors=True)
            for d in ('bin', 'tmp', 'etc', 'run', 'proc', 'sys', 'mnt/us'):
                os.makedirs(os.path.join(self.dir, d))
        self.folder = os.path.join(self.dir, 'mnt/us/sketches')
        if files is not None:
            os.makedirs(self.folder, exist_ok=True)
        for n, data in (files or {}).items():
            with open(self.path(n), 'wb') as f:
                f.write(data)
        self.shots, lines, pipes = {}, [], []
        for s in script:
            if callable(s) or s.startswith('look '):
                p = os.path.join(self.dir, f'pipe{len(pipes)}')
                if os.path.exists(p):
                    os.remove(p)
                os.mkfifo(p)
                pipes.append((p, s))
                lines.append('dump ' + p)
            else:
                lines.append(s)
        e = dict(os.environ, INK_SHELL_DIR=SHELL, SIM_ROOT=self.dir, INK_SHOT_DIR=os.path.join(self.dir, 'tmp'), TZ='Asia/Kolkata')
        e.pop('INK_NO_SHELL', None)
        e.update(env or {})
        self.repeat = common.repro(exe, [], lines, e, self.dir).replace(' | ', f" | SIM_ROOT='{self.dir}' ", 1) + \
            (f'   (file size limit {limit})' if limit else '')

        def small():
            signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
            resource.setrlimit(resource.RLIMIT_FSIZE, (limit, resource.RLIM_INFINITY))
        p = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=e,
                             preexec_fn=small if limit else None)
        threading.Thread(target=self.serve, args=(pipes,), daemon=True).start()
        try:
            out, self.err = p.communicate('\n'.join(lines) + '\n', timeout=60)
            self.code = p.returncode
        except subprocess.TimeoutExpired:
            p.kill()
            out, self.err = p.communicate()
            self.code = -99
        self.out = out.splitlines()
        self.clean = not re.search(r'AddressSanitizer|runtime error', self.err)
        ex = [l for l in self.out if l.startswith('exit ')]
        self.exit = int(ex[-1].split()[1]) if ex else None

    def serve(self, pipes):
        for p, s in pipes:
            with open(p, 'rb') as f:  # opens when the stand-in is there; it goes on when everything has been read
                head = f.read(16)
                if callable(s):
                    s(self)
                data = head + f.read()
            m = re.match(rb'P5\s+(\d+)\s+(\d+)\s+255\s', data)
            if m and not callable(s):
                self.shots[s[5:]] = common.Dump(W, H, data[m.end():])

    def path(self, n):
        return os.path.join(self.folder, n)

    def files(self):
        return {n: open(self.path(n), 'rb').read() for n in sorted(os.listdir(self.folder)) if os.path.isfile(self.path(n))} \
            if os.path.isdir(self.folder) else {}

    def canvas(self):
        return read_bmp(self.files().get('canvas.bmp'))


def pmap(fn, items):
    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(fn, items))


BACK = ['wait 400', 'tap 68 115', 'wait 900']
PANEL = ['wait 400', 'swipe 900 20 900 320 300', 'wait 900']
WAYS = {  # way out -> (script, exit code)
    'back': (BACK, 0),
    'restart': (PANEL + ['tap 650 430', 'wait 900', 'tap 650 430', 'wait 900'], 11),
    'power off': (PANEL + ['tap 900 430', 'wait 900', 'tap 900 430', 'wait 900'], 12),
}
STROKE = ['wait 300', 'swipe 200 700 800 700 300', 'wait 200']  # real row 700 = canvas row 510, pen of 7 px


def diff_rows(a, b):
    """Rows of two pictures that differ, '' when none; heights count."""
    if isinstance(a, str) or isinstance(b, str):
        return a if isinstance(a, str) else b
    bad = [y for y in range(min(len(a), len(b))) if a[y] != b[y]]
    if bad:
        return f'{len(bad)} rows differ, first {bad[0]}, last {bad[-1]}'
    return '' if len(a) == len(b) else f'{len(a)} rows against {len(b)}'


def kept(old, new):
    """'' when all of old stands at the top of new and the rest of new is white."""
    if isinstance(new, str):
        return new
    if len(new) < len(old):
        return f'{len(new)} rows, {len(old)} needed'
    return diff_rows(old, new[:len(old)]) or ('' if all(r == WHITE for r in new[len(old):]) else 'ink below the old drawing')


def survives(data, run):
    return data in run.files().values()


# ---- the tests ----------------------------------------------------------------------------------------------------------

HEIGHTS = (1, 2, 3, 600, CH - 1, CH, CH + 1, 1298, 2000, 3999, 4000)


def t1_heights():
    """Any height from 1 to 4000: shown from the top, and written back dot for dot."""
    def one(h):
        rows = noise(h, h)
        data = bmp(rows)
        return h, rows, data, Run(f'h{h}', ['wait 300', 'look a'] + BACK, {'canvas.bmp': data})
    for h, rows, data, r in pmap(one, HEIGHTS):
        check(f'5 height {h}: Back leaves with 0, no memory error', r.exit == 0 and r.clean, 0, (r.exit, r.err[-300:]), r)
        d, n = r.shots.get('a'), min(h, CH)
        bad = [y for y in range(CH) if d and d.row(TOP + y) != (rows[y] if y < h else WHITE)]
        check(f'5 height {h}: the top {n} rows are shown, white below', d and not bad, 'none wrong', bad[:3] if d else 'no picture', r)
        check(f'5 height {h}: nothing of the drawing is lost or changed by a visit', not kept(rows, r.canvas()), 'all rows', kept(rows, r.canvas()), r)
        f = r.files()
        if h == CH:
            check('5 our own height: no copy is made', list(f) == ['canvas.bmp'], ['canvas.bmp'], list(f), r)
        else:
            check(f'5 height {h}: copied once to {TODAY}, byte for byte', f.get(TODAY) == data and sorted(f) == sorted([TODAY, 'canvas.bmp']),
                  [TODAY, 'canvas.bmp'], {k: (len(v), v == data) for k, v in f.items()}, r)


def t1_stroke():
    """A stroke changes its own rows only, through every way out."""
    def one(c):
        h, way = c
        rows = noise(h, 7)
        script, code = WAYS[way]
        return c, rows, code, Run(f'st{h}-{way.replace(" ", "")}', STROKE + script, {'canvas.bmp': bmp(rows)})
    for (h, way), rows, code, r in pmap(one, [(h, w) for h in (CH, 1298, 800) for w in WAYS]):
        check(f'5 {h} rows, leaving by {way}: exit {code}', r.exit == code and r.clean, code, (r.exit, r.err[-300:]), r)
        new = r.canvas()
        if not check(f'5 {h} rows, {way}: the canvas is a sound file', not isinstance(new, str), 'a BMP', new if isinstance(new, str) else '', r):
            continue
        y = 700 - TOP
        check(f'5 {h} rows, {way}: the stroke is saved', new[y][240:760].count(0) == 520, 'black dots from x 240 to 759', new[y][240:760].count(0), r)
        near = range(y - 6, y + 7)
        bad = [k for k in range(h) if k not in near and new[k] != rows[k]]
        check(f'5 {h} rows, {way}: every other row is as it was', not bad and len(new) >= h, 'none changed', (len(new), bad[:3], bad[-1:]), r)
        bad = [k for k in near if new[k][:190] != rows[k][:190] or new[k][811:] != rows[k][811:]]
        check(f'5 {h} rows, {way}: the stroke touches nothing beside it', not bad, 'none', bad, r)


def t1_visits():
    """The second and later visits: nothing moves, and the copy stays the first one."""
    rows = noise(1298, 5)
    data = bmp(rows)
    r = Run('visits', STROKE + BACK, {'canvas.bmp': data})
    first = r.canvas()
    for k in range(3):
        r = Run('', ['wait 300'] + BACK, old=r)
    check('5 three more visits change nothing', not diff_rows(first, r.canvas()), 'same', diff_rows(first, r.canvas()), r)
    check('5 ... and the copy is still the old drawing', r.files().get(TODAY) == data, run=r)
    # Another day: the old copy has another date. "Copied once."
    os.rename(r.path(TODAY), r.path('canvas-old-20261130.bmp'))
    r = Run('', STROKE + BACK, old=r)
    check('5 on a later day the canvas is not copied again ("copied once")', TODAY not in r.files(), 'no second copy', list(r.files()), r)
    check('5 ... and the first copy is untouched', r.files().get('canvas-old-20261130.bmp') == data, run=r)
    # The file name of the copy is taken by something else of today.
    other, mine = bmp(noise(900, 8)), bmp(noise(1298, 9))
    r = Run('taken', STROKE + BACK, {'canvas.bmp': mine, TODAY: other})
    check(f'5 a {TODAY} that exists already is not lost', survives(other, r), 'still there', {k: len(v) for k, v in r.files().items()}, r)
    new = r.canvas()
    check('5 ... nor is the canvas: its rows below ours are in canvas.bmp', not isinstance(new, str) and new[CH:] == noise(1298, 9)[CH:], run=r)


def t2_broken():
    """A file that cannot be read in full is still somebody's drawing: its bytes must stay somewhere."""
    rows = noise(1298, 3)
    whole = bmp(rows)
    own = bmp(noise(CH, 4))
    inv = [255 - v for v in range(256)]
    cases = {
        'cut off after 700 of 1298 rows': whole[:1078 + 700 * W],
        'of our height, cut off after 700 rows': own[:1078 + 700 * W],
        'of our height, one byte short': own[:-1],
        'cut off inside the palette': whole[:500],
        'cut off inside the header': whole[:30],
        'that is 1000 px wide': bmp([x[:1000] for x in rows], 1000),
        'that is 1448 px wide': bmp([x + x[:376] for x in rows], 1448),
        'with 24 bits': bmp([bytes(v for v in x for _ in range(3)) for x in rows[:400]], bits=24),
        'with 24 bits and our height': bmp([bytes(v for v in x for _ in range(3)) for x in (rows + rows)[:CH]], bits=24),
        'with rows from top to bottom (height -1298)': bmp(rows, height=-1298),
        'of 4001 rows': bmp(noise(4001, 6)),
        'whose header says 0 rows': bmp(rows, height=0),
        'whose header says 2147483647 rows': bmp(rows, height=2147483647),
        'compressed (RLE8)': bmp(rows, comp=1),
        'with the picture far behind the end of the file': whole[:10] + struct.pack('<I', 0x7fffff00) + whole[14:],
        'that is no picture': b'This is a letter, not a drawing.\n' * 50,
    }

    def one(c):
        return c, Run('broken-' + re.sub(r'\W+', '-', c)[:50], STROKE + ['look a'] + BACK, {'canvas.bmp': cases[c]})
    for c, r in pmap(one, cases):
        check(f'5 a canvas {c}: no crash, Back leaves with 0', r.exit == 0 and r.clean, 0, (r.exit, r.err[-300:]), r)
        check(f'5 a canvas {c}: its bytes are still in the folder after a visit', survives(cases[c], r), 'kept',
              {k: len(v) for k, v in r.files().items()}, r)
        new = r.canvas()
        check(f'5 a canvas {c}: the stroke is saved', not isinstance(new, str) and new[510][240:760].count(0) == 520, 'a canvas with the stroke',
              new if isinstance(new, str) else 'no stroke', r)

    # Sound files that only look different: the colours count, not the numbers.
    for name, data in (('with another palette', bmp(rows, palette=inv)), ('with a longer header', bmp(rows, gap=84)),
                       ('that says 0 colours used (= 256)', bmp(rows, used=0))):
        r = Run('odd-' + name.replace(' ', '-')[:30], ['wait 300'] + BACK, {'canvas.bmp': data})
        want, new = read_bmp(data), r.canvas()
        check(f'5 a canvas {name}: the same greys after a visit, or the old file is kept', not kept(want, new) or survives(data, r), 'kept', kept(want, new), r)

    own_inv = bmp(noise(CH, 4), palette=inv)  # of our height, so no copy is made because of the height
    r = Run('odd-own', ['wait 300'] + BACK, {'canvas.bmp': own_inv})
    check('5 a canvas of our height with another palette: the same greys after a visit, or the old file is kept',
          not kept(read_bmp(own_inv), r.canvas()) or survives(own_inv, r), 'kept', kept(read_bmp(own_inv), r.canvas()), r)
    d = Run('no-read', [lambda q: None], {'canvas.bmp': whole, 'x': b''})  # a first visit would already copy: make the folder anew
    shutil.rmtree(d.folder)
    os.makedirs(d.folder)
    with open(d.path('canvas.bmp'), 'wb') as f:
        f.write(whole)
    os.chmod(d.path('canvas.bmp'), 0)
    r = Run('', STROKE + BACK, old=d)
    for n in os.listdir(r.folder):
        os.chmod(r.path(n), 0o644)
    check('5 a canvas that cannot be opened for reading is not replaced by an empty one', survives(whole, r), 'kept',
          {k: len(v) for k, v in r.files().items()}, r)


def t3_full_disk():
    size = 1078 + W * CH
    cases = [(h, lim, way) for h, sizes in ((CH, (200000, size - 1)), (1298, (200000, 1078 + W * 1298 - 1)), (700, (200000, size - 1)))
             for lim in sizes for way in ('back', 'restart')]

    def one(c):
        h, lim, way = c
        data = bmp(noise(h, 11))
        script, code = WAYS[way]
        return c, data, code, Run(f'full-{h}-{lim}-{way}', STROKE + script, {'canvas.bmp': data}, limit=lim)
    for (h, lim, way), data, code, r in pmap(one, cases):
        tag = f'{h} rows, disk full after {lim} bytes, {way}'
        check(f'5 {tag}: leaves with {code}', r.exit == code and r.clean, code, (r.exit, r.err[-300:]), r)
        f = r.files()
        check(f'5 {tag}: the old canvas.bmp is untouched', f.get('canvas.bmp') == data, f'{len(data)} bytes, unchanged', {k: len(v) for k, v in f.items()}, r)
        extra = {k: len(v) for k, v in f.items() if k != 'canvas.bmp' and v != data}
        check(f'0 {tag}: no half file is left behind', not extra, 'none', extra, r)
        # The disk has room again: the next visit works, the drawing is still whole.
        r = Run('', STROKE + BACK, old=r)
        new = r.canvas()
        rows = noise(h, 11)
        check(f'5 {tag}: with room again nothing is lost', not isinstance(new, str) and new[:504] == rows[:504] and new[518:h] == rows[518:],
              'the old rows', new if isinstance(new, str) else 'changed', r)
        if h != CH:
            check(f'5 {tag}: and the copy is whole', survives(data, r), 'a copy', {k: len(v) for k, v in r.files().items()}, r)

    # The Save button says the truth, and the drawing is still there to be saved later.
    good = Run('save-ok', STROKE + ['tap 920 115', 'wait 300', 'look toast'] + ['wait 2000'] + BACK, {})
    full = Run('save-full', STROKE + ['tap 920 115', 'wait 300', 'look toast', 'wait 2000', 'look after'] + BACK, {}, limit=200000)
    a, b = good.shots.get('toast'), full.shots.get('toast')
    check('5 Save on a full disk shows another message than a good one', a and b and common.pic_diff(a, b, 600, 900) != '', run=full)
    check('0 Save on a full disk leaves no half file', not full.files(), 'none', {k: len(v) for k, v in full.files().items()}, full)

    # The folder cannot be written for a while; then it can.
    data = bmp(noise(1298, 12))
    r = Run('ro', STROKE + ['tap 920 115', 'wait 2000', lambda q: os.chmod(q.folder, 0o555), 'tap 920 115', 'wait 2000',
                            lambda q: os.chmod(q.folder, 0o755), 'swipe 200 900 800 900 300'] + BACK, {'canvas.bmp': data})
    new = r.canvas()
    check('5 a save that failed once does not stop the later one', not isinstance(new, str) and new[710][240:760].count(0) == 520 and
          new[CH:] == noise(1298, 12)[CH:], 'both strokes and the rows below', new if isinstance(new, str) else 'missing', r)


def t4_whole_files():
    """A file is written under another name in the same folder, then renamed: the old one is never opened for writing."""
    def one(way):
        rows = noise(CH, 13)
        data = bmp(rows)
        r = Run(f'link-{way.replace(" ", "")}', [], {'canvas.bmp': data})
        shutil.rmtree(r.folder)
        os.makedirs(r.folder)
        with open(r.path('canvas.bmp'), 'wb') as f:
            f.write(data)
        second = os.path.join(r.dir, 'second-name')
        os.link(r.path('canvas.bmp'), second)  # a second name of the same file sees every write into it
        r = Run('', STROKE + WAYS[way][0], old=r)
        return way, data, open(second, 'rb').read(), r
    for way, data, seen, r in pmap(one, WAYS):
        check(f'0 {way}: canvas.bmp is replaced by rename, never written in place', seen == data and r.files().get('canvas.bmp') != data,
              'the old file unchanged, a new one in its place', (seen == data, r.files().get('canvas.bmp') != data), r)
        check(f'0 {way}: no temporary file stays', list(r.files()) == ['canvas.bmp'], ['canvas.bmp'], list(r.files()), r)


def t5_save_button():
    rows = noise(1298, 21)
    r = Run('save', STROKE + ['look before', 'tap 920 115', 'wait 2500', 'look after'] + BACK, {'canvas.bmp': bmp(rows)})
    dated = [n for n in r.files() if re.fullmatch(r'sketch-\d{8}-\d{6}\.bmp', n)]
    check('5 Save writes one dated copy', len(dated) == 1, 1, list(r.files()), r)
    if dated:
        s = read_bmp(r.files()[dated[0]])
        d = r.shots['before']
        check('5 ... which holds what is on the screen', not isinstance(s, str) and all(s[y] == d.row(TOP + y) for y in range(CH)),
              'the canvas', s if isinstance(s, str) else 'another picture', r)
    check('5 after the message the drawing is back', not common.pic_diff(r.shots['before'], r.shots['after'], BAR), 'same',
          common.pic_diff(r.shots['before'], r.shots['after'], BAR), r)

    # Leaving while the message "Saved ..." is on the screen: the message is no part of the drawing.
    def one(c):
        way, ms = c
        rows2 = noise(CH, 22)
        return c, rows2, Run(f'msg-{way.replace(" ", "")}-{ms}', ['wait 300', 'tap 920 115', f'wait {ms}'] + [l for l in WAYS[way][0] if l != 'wait 400'],
                             {'canvas.bmp': bmp(rows2)})
    for (way, ms), rows2, r in pmap(one, [(w, ms) for w in WAYS for ms in (20, 300, 700)]):
        check(f'5 leaving by {way} {ms} ms after Save: exit {WAYS[way][1]}', r.exit == WAYS[way][1] and r.clean, WAYS[way][1], r.exit, r)
        check(f'5 leaving by {way} {ms} ms after Save: the message is not saved into the drawing', not kept(rows2, r.canvas()), 'the drawing',
              diff_rows(rows2, r.canvas()), r)
    # ... and no stroke that was drawn while it showed is lost.
    r = Run('msg-draw', ['wait 300', 'tap 920 115', 'wait 100', 'swipe 200 1200 800 1200 200', 'wait 3000'] + BACK, {})
    new = r.canvas()
    check('5 a stroke drawn while the message shows is kept', not isinstance(new, str) and new[1200 - TOP][240:760].count(0) == 520, run=r)


def t5_clear():
    rows = noise(1298, 31)
    data = bmp(rows)
    r = Run('clear', ['wait 300', 'tap 720 115', 'wait 1500', 'look a'] + BACK, {'canvas.bmp': data})
    d, new = r.shots.get('a'), r.canvas()
    check('5 Clear empties the canvas on the screen', d and all(d.row(y) == WHITE for y in range(TOP, H)), run=r)
    check('5 Clear of a taller drawing: the rows below the screen are not lost', survives(data, r) or not isinstance(new, str) and new[CH:] == rows[CH:],
          'kept', new if isinstance(new, str) else len(new), r)
    check('5 Clear: the part on the screen is empty in the file', not isinstance(new, str) and all(x == WHITE for x in new[:CH]), run=r)
    # A backup of another, older drawing exists already: this drawing has none yet.
    other = bmp(noise(1298, 32))
    r = Run('clear-2nd', ['wait 300', 'tap 720 115', 'wait 1500'] + BACK, {'canvas.bmp': data, 'canvas-old-20261101.bmp': other})
    kept_rows = [n for n, v in r.files().items() if not isinstance(read_bmp(v), str) and read_bmp(v)[CH:] == rows[CH:]]
    check('5 Clear of a taller drawing while a backup of an older drawing exists: its rows below the screen are not lost', kept_rows, 'in some file', list(r.files()), r)
    r = Run('clear-move', ['wait 300', 'down 720 115', 'wait 60', 'move 720 141', 'wait 60', 'up', 'wait 800'] + BACK, {'canvas.bmp': data})
    check('0 a finger that moved 26 px on Clear clears nothing', not kept(rows, r.canvas()), 'kept', kept(rows, r.canvas()), r)
    r = Run('back-move', ['wait 300', 'down 68 115', 'wait 60', 'move 94 115', 'wait 60', 'up', 'wait 800', 'look a'], {'canvas.bmp': data})
    check('0 a finger that moved 26 px on Back does not leave', r.exit is None, 'still running', r.exit, r)


def t6_sleep():
    rows = noise(1298, 41)
    data = {'canvas.bmp': bmp(rows)}
    r = Run('power', STROKE + ['look a', 'wake 500', 'power', 'wait 4000', 'look b', 'swipe 200 900 800 900 300'] + BACK, data)
    check('5 the power button sleeps', r.out.count('sleep') == 1 and r.out.count('wake') == 1, 'sleep, wake', [l for l in r.out if l in ('sleep', 'wake')], r)
    check('5 after the wake the same drawing is on the screen', r.shots.get('b') and not common.pic_diff(r.shots['a'], r.shots['b'], BAR), 'same',
          common.pic_diff(r.shots.get('a'), r.shots.get('b'), BAR), r)
    new = r.canvas()
    check('5 after the wake drawing goes on, and both strokes are saved', r.exit == 0 and not isinstance(new, str) and
          all(new[y - TOP][240:760].count(0) == 520 for y in (700, 900)) and new[CH:] == rows[CH:], 'two strokes', new if isinstance(new, str) else r.exit, r)
    r = Run('idle', STROKE + ['look a', 'wait 960000', 'look b'] + BACK, data)
    check('5 fifteen minutes without a touch: sleeps, and comes back to the drawing', 'sleep' in r.out and r.shots.get('b') and
          not common.pic_diff(r.shots['a'], r.shots['b'], BAR), 'same', common.pic_diff(r.shots.get('a'), r.shots.get('b'), BAR), r)
    # In the middle of a stroke: what the finger did before is kept, and no line runs to where it goes or lands after the wake.
    for tag, after in (('lifts and lands elsewhere', ['up', 'wait 500', 'down 900 1300', 'wait 50', 'move 950 1300', 'wait 50', 'up']),
                       ('moves on without a lift', ['move 900 1300', 'wait 50', 'up', 'wait 500', 'down 900 1300', 'wait 50', 'move 950 1300', 'wait 50', 'up'])):
        r = Run('mid-' + tag[:5], ['wait 300', 'down 300 400', 'wait 50', 'move 400 400', 'wait 100', 'wake 500', 'power', 'wait 4000', 'look b'] + after + BACK, {})
        new = r.canvas()
        ok = r.exit == 0 and not isinstance(new, str) and new[400 - TOP][310:390].count(0) == 80 and new[1300 - TOP][905:945].count(0) == 40
        ink = [] if isinstance(new, str) else [y for y in range(CH) if min(new[y]) < 255 and not (204 <= y <= 216 or 1104 <= y <= 1116)]
        check(f'5 power in the middle of a stroke, then the finger {tag}: two strokes and no line between them', ok and not ink,
              'two strokes', (r.exit, ok, ink[:3]), r)
    r = Run('sleep-way', STROKE + PANEL + ['tap 414 430', 'wait 4000', 'look b', 'tap 68 115', 'wait 900'], data)
    new = r.canvas()
    check('5 the panel\'s Sleep, then Back: exit 0 and everything saved', 'sleep' in r.out and r.exit == 0 and not isinstance(new, str) and
          new[510][240:760].count(0) == 520 and new[CH:] == rows[CH:], 13, (r.exit, new if isinstance(new, str) else ''), r)
    night = [] if isinstance(new, str) else [y for y in range(CH) if abs(y - 510) > 6 and new[y] != rows[y]]
    check('5 ... and nothing of the sleeping picture is in it', not night, 'none', night[:3], r)


def t7_edges():
    """Strokes may start at the bottom edge, and the sideways swipe belongs to the drawing."""
    rows0 = noise(300, 5)
    r = Run('top-tap', STROKE + ['wait 400', 'tap 60 20', 'wait 900'], {'canvas.bmp': bmp(rows0)})
    check('5 a tap in the top rows is no way out (no bar): the app goes on, not 13', r.exit is None and r.clean and r.exit != 13, 'still running', (r.exit, r.exit == 13), r)
    r = Run('bottom', ['wait 300', 'swipe 500 1447 500 1000 300', 'wait 300'] + BACK, {})
    new = r.canvas()
    check('5 a stroke up from the last row does not leave', r.exit == 0, 0, r.exit, r)
    check('5 ... and is drawn from the last row on', not isinstance(new, str) and all(new[y][500] == 0 for y in range(1000 - TOP, CH)),
          'ink in every row', [y for y in range(1000 - TOP, CH) if isinstance(new, str) or new[y][500]][:3], r)
    r = Run('short', ['wait 300', 'swipe 500 1440 500 1400 200', 'wait 300'] + BACK, {})
    new = r.canvas()
    check('5 a short stroke at the bottom edge is drawn too', not isinstance(new, str) and all(new[y - TOP][500] == 0 for y in range(1402, 1440)), run=r)
    r = Run('dot', ['wait 300', 'tap 500 1444', 'wait 300'] + BACK, {})
    new = r.canvas()
    check('5 a dot at the bottom edge is drawn', not isinstance(new, str) and new[1444 - TOP][500] == 0, run=r)
    for name, s in (('right', 'swipe 100 800 900 800 250'), ('left', 'swipe 900 800 100 800 250')):
        r = Run('sw' + name, ['wait 300', s, 'wait 700', 'look a'] + BACK, {})
        new = r.canvas()
        check(f'0 a swipe {name} on the canvas is a stroke, not Back', r.shots.get('a') and not isinstance(new, str) and new[800 - TOP][150:850].count(0) == 700, run=r)
    r = Run('barswipe', ['wait 300', 'swipe 200 160 900 160 250', 'wait 700', 'look a'], {})
    check('0 a swipe right on the toolbar does not leave', r.exit is None, 'still running', r.exit, r)
    # Down from the canvas's first row and up into the toolbar and the bar: the toolbar is no canvas.
    r = Run('up', ['wait 300', 'look a', 'swipe 500 600 500 10 300', 'wait 900', 'look b'] + BACK, {})
    check('5 a stroke that runs up over the toolbar leaves it as it is', not common.pic_diff(r.shots['a'], r.shots['b'], BAR, TOP - 1), 'same',
          common.pic_diff(r.shots['a'], r.shots['b'], BAR, TOP - 1), r)


def t7_edge_back():
    """Back on Sketch's only screen: a quick right stroke from x < 120 leaves with 0 and draws nothing; other strokes draw."""
    rows = noise(CH, 73)
    for x in (0, 60, 119):
        r = Run(f'edgeback-{x}', ['wait 300', f'swipe {x} 800 {x + 300} 800 200', 'wait 300'], {'canvas.bmp': bmp(rows)})
        new = r.canvas()
        check(f'0 edge swipe from x={x}: Back exits 0', r.exit == 0 and r.clean, 0, (r.exit, r.err[-200:]), r)
        check(f'0 edge swipe from x={x}: nothing is drawn from it', not isinstance(new, str) and not kept(rows, new),
              'the canvas unchanged', new if isinstance(new, str) else kept(rows, new), r)
    r = Run('edgebar', ['wait 300', 'swipe 0 100 300 100 200', 'wait 300'], {'canvas.bmp': bmp(rows)})
    check('0 an edge swipe on the toolbar is Back too', r.exit == 0 and r.clean and not isinstance(r.canvas(), str) and not kept(rows, r.canvas()),
          'exit 0, canvas unchanged', (r.exit, r), r)
    for name, script, where in (
            ('dot', ['tap 60 800'], (800 - TOP, 60)),
            ('short right', ['swipe 60 800 160 800 200'], (800 - TOP, 100)),
            ('vertical', ['swipe 60 500 60 900 300'], (700 - TOP, 60)),
            ('170 px right', ['swipe 0 800 170 800 200'], (800 - TOP, 100)),
            ('right from x=120', ['swipe 120 800 620 800 200'], (800 - TOP, 300))):
        r = Run('edge-draw-' + name.replace(' ', '-'), ['wait 300'] + script + ['wait 700', 'look a'] + BACK, {})
        new = r.canvas()
        ok = r.shots.get('a') and not isinstance(new, str) and new[where[0]][where[1]] == 0 and r.exit == 0
        check(f'0 a stroke from the left edge that is not Back still draws ({name})', ok, 'ink and exit 0', (r.exit, where), r)
    r = Run('edge-slant', ['wait 300', 'swipe 0 800 300 1000 200', 'wait 700', 'look a'] + BACK, {})
    new = r.canvas()
    check('0 a slanting stroke 300 right and 200 down from the edge draws', r.shots.get('a') and not isinstance(new, str) and new[900 - TOP][150] == 0, 'ink', r)


def t7_three_fingers():
    """A screenshot with three fingers: the finger that had begun a stroke is taken away (a tap at -1000, -1000). No line."""
    s = ['wait 300', 'slot 0', 'down 300 600', 'wait 30', 'slot 1', 'down 500 600', 'wait 10', 'slot 2', 'down 700 600', 'wait 20']
    for k in range(1, 9):
        for f, x in ((0, 300), (1, 500), (2, 700)):
            s += [f'slot {f}', f'move {x} {600 + 18 * k}']
        s += ['wait 10']
    s += ['slot 0', 'up', 'slot 1', 'up', 'slot 2', 'up', 'slot 0', 'wait 4000']
    r = Run('shot', s + ['look a'] + BACK, {})
    new = r.canvas()
    check('5 three fingers down: a screenshot is taken', any(l.startswith('shot ') for l in r.out), 'shot ...', r.out[-6:], r)
    if not isinstance(new, str):
        ink = [(y, x) for y in range(CH) for x in (new[y].find(0),) if x >= 0]
        far = [(y, x) for y, x in ink if not (600 - TOP - 8 <= y <= 600 + 144 - TOP + 8 and 290 <= x <= 310)]
        check('5 ... and the drawing has no line to the corner', not far, 'ink only under the first finger', far[:3], r)


def t8_start():
    """atexit is armed after loading: an app that ends before that must not save an empty canvas."""
    data = bmp(noise(1298, 51))
    r = Run('nofont', ['wait 500'], {'canvas.bmp': data}, env={'INK_SIM_FONTS': '/nonexistent'})
    check('5 no fonts: the app ends, canvas.bmp is untouched', r.files().get('canvas.bmp') == data and 'end' not in r.out, 'untouched',
          ({k: len(v) for k, v in r.files().items()}, r.out[-2:]), r)
    r = Run('nofolder', STROKE + BACK)
    new = r.canvas()
    check('5 no sketches folder: it is made, and the drawing is in it', not isinstance(new, str) and new[510][240:760].count(0) == 520, 'a canvas', new if isinstance(new, str) else '', r)


def own_sketch():
    """Inkwell's own Sketch: the same code without our patch, run without the shell (so the whole screen is its)."""
    top = os.path.join(WORK, 'inkwell')
    apps = os.path.join(top, 'apps')
    shutil.copytree(common.APPS, apps, ignore=shutil.ignore_patterns('out', 'build', 'tests', '*.dSYM', 'sketch.patch'))
    for d in ('desk', 'third_party', 'tools', 'term-small', 'design'):
        os.symlink(os.path.join(common.ROOT, d), os.path.join(top, d))
    p = subprocess.run(['sh', os.path.join(apps, 'build.sh'), 'simapp', 'sketch'], capture_output=True, text=True)
    exe = os.path.join(apps, 'out/sim-sketch')
    return exe if p.returncode == 0 and os.path.exists(exe) else None


def t9_inkwell():
    """"The app's data stays where Inkwell keeps it, in formats Inkwell's own app still reads.\""""
    exe = own_sketch()
    if not check('0 Inkwell\'s own Sketch builds', exe):
        return
    leave = ['wait 400', 'tap 68 75', 'wait 900']  # its Back button, without our bar
    for name, files in (('a new drawing', {}), ('an old drawing of 1298 rows', {'canvas.bmp': bmp(noise(1298, 61))})):
        r = Run('ink-' + name.replace(' ', '-'), STROKE + BACK, files)
        ours = r.canvas()
        r = Run('', ['wait 400', 'look a'] + leave, old=r, exe=exe, env={'INK_NO_SHELL': '1'})
        d = r.shots.get('a')
        shown = d and d.row(150 + 510)[240:760].count(0) == 520
        check(f'0 {name}, saved by ours: Inkwell\'s own Sketch shows it', shown, 'the stroke', 'an empty canvas' if d else 'no picture', r)
        after = r.canvas()
        check(f'0 {name}, saved by ours: still in canvas.bmp after a visit to Inkwell\'s own Sketch', not isinstance(after, str) and
              after[510:511] == ours[510:511], 'the stroke', after if isinstance(after, str) else 'gone', r)
    # The other way round.
    r = Run('ink-back', ['wait 300', 'swipe 200 660 800 660 300', 'wait 200'] + leave, {}, exe=exe, env={'INK_NO_SHELL': '1'})
    data = r.files().get('canvas.bmp')
    rows = read_bmp(data)
    r = Run('', ['wait 300'] + BACK, old=r)
    check('5 a drawing of Inkwell\'s own Sketch: ours keeps every row', not isinstance(rows, str) and not kept(rows, r.canvas()), 'all rows',
          rows if isinstance(rows, str) else kept(rows, r.canvas()), r)


def t9_random():
    """Random sessions (strokes of every tool, sleeps, the panel, saves, visits) against a model: rows below the canvas and rows
    no stroke came near never change, and the file holds what the screen showed."""
    def one(k):
        rnd = random.Random(20261220 + k)
        h = rnd.choice((300, CH, 1298, 2600))
        rows = noise(h, 100 + k)
        files, r, touched, shown = {'canvas.bmp': bmp(rows)}, None, set(), None
        bad = []
        for visit in range(3):
            s = ['wait 300']
            for _ in range(rnd.randint(2, 7)):
                what = rnd.random()
                if what < .5:
                    y0, y1 = rnd.randint(TOP, H - 1), rnd.randint(TOP, H - 1)
                    s += [f'swipe {rnd.randint(0, W - 1)} {y0} {rnd.randint(0, W - 1)} {y1} {rnd.randint(40, 400)}', f'wait {rnd.choice((0, 20, 300))}']
                    touched.update(range(min(y0, y1) - TOP - 26, max(y0, y1) - TOP + 27))
                elif what < .7:
                    s += [f'tap {rnd.choice((240, 356, 472, 588))} 115', 'wait 100']
                elif what < .8:
                    s += ['wait 300', 'wake 500', 'power', 'wait 4000']
                elif what < .9:
                    s += ['wait 300', 'tap 920 115', 'wait 2600']
                else:
                    s += ['wait 300', 'swipe 900 20 900 320 300', 'wait 900', 'tap 500 1200', 'wait 1500']
            way = rnd.choice(list(WAYS))
            r = Run(f'rnd{k}', s + ['wait 800', f'look v{visit}'] + WAYS[way][0], files if visit == 0 else None, old=r)
            shown, new = r.shots.get(f'v{visit}'), r.canvas()
            if r.exit != WAYS[way][1] or not r.clean:
                bad.append(f'visit {visit}: exit {r.exit} by {way} {r.err[-200:]}')
            if isinstance(new, str):
                bad.append(f'visit {visit}: {new}')
                break
            if not shown or any(new[y] != shown.row(TOP + y) for y in range(CH)):
                bad.append(f'visit {visit}: the file is not what the screen showed')
            lost = [y for y in range(h) if y not in touched and new[y] != rows[y]]
            if lost:
                bad.append(f'visit {visit}: rows {lost[:3]} changed without a stroke')
            if h > CH and new[CH:h] != rows[CH:h]:
                bad.append(f'visit {visit}: rows below the canvas changed')
        return k, h, bad, r
    for k, h, bad, r in pmap(one, range(14)):
        check(f'5 random sessions {k} ({h} rows)', not bad, 'nothing lost', bad, r)


TESTS = [t1_heights, t1_stroke, t1_visits, t2_broken, t3_full_disk, t4_whole_files, t5_save_button, t5_clear, t6_sleep, t7_edges, t7_edge_back,
         t7_three_fingers, t8_start, t9_inkwell, t9_random]


def main():
    k, n, names = common.take_part(sys.argv[1:])
    if not os.path.exists(APP):
        print(f'{APP} is missing: apps/build.sh simapp sketch')
        return 2
    for i, t in enumerate(TESTS):
        if i % n == k - 1 and (not names or any(t.__name__.startswith(w) for w in names)):
            try:
                t()
            except Exception as e:
                check(f'{t.__name__} ended with {type(e).__name__}: {e}', False)
    if FAILS:
        common.keep_work(WORK)
    print(f'{CHECKS} checks, {len(FAILS)} failed')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
