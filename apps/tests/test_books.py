#!/usr/bin/env python3
"""Tests for Books (apps/SPEC-1B.md sections 0 and 1), written from the contract before the patch was read.

Runs the Mac stand-in SIM_DIR/sim-books (apps/build.sh simapp books) with a page renderer of our own (HELPER below): every row
of a page carries its book, letter size, page and row number in black cells, so each row of the screen says where it comes
from. The renderer can be slow, wait for a sign, give errors or die. The menu's buttons are found on the screen and told
apart by what they do. Inkwell's own Books is built once from the same copy of the code (without ports/books.patch).

    python3 apps/tests/test_books.py               all tests
    python3 apps/tests/test_books.py t2 t5         only the tests whose name starts with one of these words
    python3 apps/tests/test_books.py --part 1/2    a part of them

Prints each failed check with the command that repeats the run, then "N checks, M failed".
Exit code: 0 all passed, 1 some failed, 2 the stand-in is missing. Environment: see common.py. Standard library only.
"""
import json
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import common
from common import SIM_DIR, W, H, BAR

APP = os.path.join(SIM_DIR, 'sim-books')
WORK = common.work_dir('books')
SHELL = common.shell_copy(WORK, 'shell')
VIEW = H - BAR - 58      # rows of the page area: 1350, real rows 40..1389
BOOK, PDF = '/mnt/us/documents/b.epub', '/mnt/us/documents/b.pdf'
SEED = int(os.environ.get('SEED') or 20261220)
CHECKS, FAILS = 0, []
LOCK = threading.Lock()


def check(name, ok, expected=None, got=None, run=None):
    global CHECKS
    with LOCK:  # some tests run their cases side by side
        CHECKS += 1
        if not ok:
            msg = name if expected is None and got is None else f'{name}: expected {expected}; got {got}'
            FAILS.append(msg)
            print('FAIL ' + msg + (f'\n     repeat: {run.repeat}' if run else ''), flush=True)
    return bool(ok)


# ---- the page renderer ------------------------------------------------------------------------------------------------

HELPER = r'''#!/usr/bin/env python3
import json, os, resource, sys, time
root = os.environ['SIM_ROOT']
try: resource.setrlimit(resource.RLIMIT_FSIZE, (resource.RLIM_INFINITY, resource.RLIM_INFINITY))
except Exception: pass
cfg = json.load(open(root + '/helper.json'))
log = open(root + '/helper.log', 'a')
EMS = [20, 24, 27, 30, 34, 38, 44, 52]
def note(s): log.write('%.4f %s\n' % (time.time(), s)); log.flush()
note('start %d' % os.getpid())
def cells(p, y, x0, w):
    """One row: 1, book (2 bits), letter size (3), page (11), row (13), 1; a cell is 24 px wide."""
    r = bytearray(b'\xff') * w
    bits = '1' + format(bk.get('tag', 0), '02b') + format(EMS.index(em) if em in EMS else 7, '03b') + format(p, '011b') + format(y, '013b') + '1'
    for i, b in enumerate(bits):
        if b == '1': r[x0 + i * 24:x0 + i * 24 + 24] = bytes(24)
    return r
def pages():
    n = bk['pages']
    return max(1, round(n * (em / 30) ** 2 * 1350 / h)) if bk.get('reflow', 1) else n
def of(key, p, default):
    v = bk.get(key, default)
    return v[p % len(v)]
def out(*a):
    s = '\t'.join(map(str, a)); note('-> ' + s); print(s, flush=True)
bk, em, w, h, count = None, 30, 1072, 1350, 0
for line in sys.stdin:
    f = line.rstrip('\n').split('\t'); count += 1
    note('<- ' + line.rstrip('\n'))
    key = f[0] + ((':' + f[1]) if f[0] in ('render', 'bounds', 'text') else '')
    gate = root + '/gate'  # while this file is there, the commands named in it are not answered
    t = time.time()
    while time.time() - t < 12:
        try: g = open(gate).read().split()
        except OSError: break
        if not (f[0] in g or key in g): break
        time.sleep(.003)
    try: live = json.load(open(root + '/live.json'))  # can change during a run: die, err, delay
    except Exception: live = {}
    for k in (f[0], key):
        if k in live.get('delay', {}): time.sleep(live['delay'][k])
        if k in live.get('die', []): note('dies'); os._exit(3)
    if live.get('die_after') and count > live['die_after']: note('dies'); os._exit(3)
    if f[0] in live.get('err', []) or key in live.get('err', []): out('err', 'told to'); continue
    if f[0] == 'open':
        bk = cfg.get(os.path.basename(f[1])); w, h, em = map(int, f[2:5])
        if bk: out('ok', pages(), bk.get('reflow', 1), bk.get('title', 'Coded'), '')
        else: out('err', 'cannot open')
    elif f[0] == 'layout': w, h, em = map(int, f[1:4]); out('ok', pages())
    elif f[0] == 'bounds': out('ok', *of('sizes', int(f[1]), [[612, 792]]))
    elif f[0] == 'text': out('ok', 'Text of page %s' % f[1])
    elif f[0] == 'outline':
        for k in range(4): out('o', 0, pages() * k // 4, 'Chapter %d' % (k + 1))
        out('ok')
    elif f[0] == 'render':
        p, s = int(f[1]), float(f[2])
        if not 0 <= p < pages(): out('err', 'no such page'); continue
        if bk.get('reflow', 1):
            pw, ph, c = w, h, min(of('content', p, [1350]), h)
            px = b''.join(bytes(cells(p, y, 80, pw)) for y in range(c)) + b'\xff' * (pw * (ph - c))
        else:
            sw, sh = of('sizes', p, [[612, 792]]); bx0, by0, bx1, by1 = of('boxes', p, [[60, 70, 552, 700]])
            pw, ph = round(sw * s), round(sh * s)
            x0, x1, y0, y1 = round(bx0 * s), round(bx1 * s), round(by0 * s), round(by1 * s)
            if s <= 0.41:
                px = b'\xff' * (pw * y0) + (b'\xff' * x0 + bytes(x1 - x0) + b'\xff' * (pw - x1)) * (y1 - y0) + b'\xff' * (pw * (ph - y1))
            else:
                a = [b'\xff' * (pw * y0)]
                for y in range(y0, y1):  # a bar at the left and the right edge of the printed area, the cells 30 px from the left
                    r = cells(p, y - y0, x0 + 30, pw) if x1 - x0 > 800 else bytearray(b'\xff') * pw
                    r[x0:x0 + 4] = bytes(4); r[x1 - 4:x1] = bytes(4); a.append(bytes(r))
                px = b''.join(a) + b'\xff' * (pw * (ph - y1))
                note('rows %d %d' % (p, y1 - y0))
        if f[3].find('/') < 0: out('err', 'path'); continue
        with open(f[3], 'wb') as o: o.write(b'P5\n%d %d\n255\n' % (pw, ph) + px)
        out('ok', pw, ph)
    else: out('err', 'unknown command')
note('end of input')
'''


# ---- runs ---------------------------------------------------------------------------------------------------------------

def _slow_swipe(line):
    """A drag that ends at rest before the finger lifts: these tests measure the strip's place,
    not the glide (test_books_glide.py tests the glide itself)."""
    f = line.split()
    if len(f) != 6 or f[0] != 'swipe':
        return [line]
    x0, y0, x1, y1, ms = map(int, f[1:])
    return [f'down {x0} {y0}', 'wait 40', f'move {x1} {y1}', 'wait 250', 'up']


NAMES = {}  # the state file's name of a book, learned from a first run


class Run:
    """One session of Books. books: file name -> what the renderer says about it. state: text of b.epub's state file before it.
    Script lines as in apps/SPEC.md section 9, plus "look NAME" (the stand-in stops there until the picture has been read)
    and functions fn(run), called while the stand-in stands still."""
    def __init__(self, name, script, books=None, state=None, scroll=None, old=None, exe=APP, env=None, args=(BOOK,), live=None, timeout=60):
        self.dir = old.dir if old else os.path.join(WORK, name)
        if not old:
            shutil.rmtree(self.dir, ignore_errors=True)
            for d in ('bin', 'tmp', 'etc', 'run', 'proc', 'sys', 'mnt/us/linux/reader', 'mnt/us/documents'):
                os.makedirs(os.path.join(self.dir, d))
            with open(self.at('bin/mutool'), 'w') as f:
                f.write(HELPER)
            os.chmod(self.at('bin/mutool'), 0o755)
        if books is not None or not old:
            books = books or {'b.epub': {'pages': 40}}
            for b in books:
                open(self.at('mnt/us/documents/' + b), 'w').close()
            self.put('helper.json', json.dumps(books))
        self.put('live.json', json.dumps(live) if live else None)
        self.put('gate', None)
        self.put('helper.log', None)
        for path, text in (state or {}).items() if isinstance(state, dict) else ((BOOK, state),) if state else ():
            self.put('mnt/us/linux/reader/' + NAMES[path], text)
        if scroll is not None:
            self.put('mnt/us/linux/books.scroll', '' if scroll else None)
        self.shots, lines, pipes = {}, [], []
        in_scroll = bool(scroll) or (old is not None and old.scroll_on())
        for s in script:
            if callable(s) or s.startswith('look '):
                p = self.at(f'pipe{len(pipes)}')
                if os.path.exists(p):
                    os.remove(p)
                os.mkfifo(p)
                pipes.append((p, s))
                lines.append('dump ' + p)
                continue
            for part in str(s).split('\n'):
                if not part:
                    continue
                if in_scroll and env is None and part.startswith('swipe '):
                    lines.extend(_slow_swipe(part))
                elif in_scroll and env is None and part == 'up':
                    lines.extend(['wait 250', 'up'])  # let the finger rest so old scroll checks do not glide
                else:
                    lines.append(part)
        e = dict(os.environ, INK_SHELL_DIR=SHELL, SIM_ROOT=self.dir, INK_SHOT_DIR=self.at('tmp'), TZ='Asia/Kolkata')
        e.pop('INK_NO_SHELL', None)
        e.update(env or {})
        self.repeat = common.repro(exe, list(args), lines, e, self.dir).replace(' | ', f" | SIM_ROOT='{self.dir}' ", 1)
        self.time = time.time()
        p = subprocess.Popen([exe, *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=e)
        threading.Thread(target=self.serve, args=(pipes,), daemon=True).start()
        try:
            out, self.err = p.communicate('\n'.join(lines) + '\n', timeout=timeout)
            self.code = p.returncode
        except subprocess.TimeoutExpired:
            p.kill()
            out, self.err = p.communicate()
            self.code = -99  # hangs
        self.time = time.time() - self.time
        self.out = out.splitlines()
        self.clean = not re.search(r'AddressSanitizer|runtime error', self.err) and self.code != -99
        ex = [l for l in self.out if l.startswith('exit ')]
        self.exit = int(ex[-1].split()[1]) if ex else None

    def at(self, p):
        return os.path.join(self.dir, p)

    def put(self, p, text):
        common.put_file(self.at(p), None if text is None else text.encode())

    def serve(self, pipes):
        for p, s in pipes:
            with open(p, 'rb') as f:
                head = f.read(16)
                if callable(s):
                    s(self)
                data = head + f.read()
            m = re.match(rb'P5\s+(\d+)\s+(\d+)\s+255\s', data)
            if m and not callable(s):
                self.shots[s[5:]] = common.Dump(W, H, data[m.end():])

    # what the files say
    def log(self, words=''):
        try:
            return [l.split(' ', 1)[1] for l in open(self.at('helper.log')).read().splitlines() if words in l]
        except OSError:
            return []

    def state_text(self, path=BOOK):
        d = self.at('mnt/us/linux/reader')
        for n in sorted(os.listdir(d)):
            t = open(os.path.join(d, n), errors='replace').read()
            if f'path {path}\n' in t:
                NAMES.setdefault(path, n)
                return t
        return ''

    def state(self, path=BOOK):
        s = {'marks': []}
        for l in self.state_text(path).splitlines():
            k, _, v = l.partition(' ')
            if k == 'mark':
                s['marks'].append(int(v))
            elif k in ('page', 'pages', 'em', 'mode'):
                s[k] = int(v)
            elif k == 'scroll':
                s[k] = float(v)
        return s

    def scroll_on(self):
        return os.path.exists(self.at('mnt/us/linux/books.scroll'))

    def rows(self, shot):
        return rows(self.shots.get(shot))

    def refreshes(self):
        out = []
        for l in self.out:
            m = re.match(r'refresh top=(\d+) bottom=(\d+) left=(\d+) right=(\d+) wf=(\w+) full=(\d) wait=(\d)', l)
            if m:
                out.append((int(m[1]), int(m[2]), m[5], int(m[6]), int(m[7])))
        return out


def pmap(fn, items):
    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(fn, items))


def state_of(page, pages, marks=(), em=30, mode=0, scroll=None, path=BOOK):
    return f'path {path}\ntitle Coded\npage {page}\npages {pages}\nem {em}\nmode {mode}\nopened 1797500000\n' + \
        ''.join(f'mark {m}\n' for m in marks) + (f'scroll {scroll}\n' if scroll is not None else '')


# ---- reading the screen ---------------------------------------------------------------------------------------------------

def rows(d):
    """What each of the 1350 rows of the page area shows: (book, letter size index, page, row), 'w' for white, 'g' for a line
    of one grey, '?' for anything else. None without a picture."""
    if not d:
        return None
    out = []
    for y in range(BAR, BAR + VIEW):
        r = d.row(y)
        if r == WHITE:
            out.append('w')
            continue
        x0 = next((x for x in range(W) if r[x] < 128), 0)
        if max(r[x0:x0 + 4]) < 128 and min(r[x0 + 4:x0 + 30]) > 127:  # a PDF's row: its cells start 30 px right of its left edge
            x0 += 30
        b = ''.join('1' if x0 + 24 * i + 12 < W and r[x0 + 24 * i + 12] < 128 else '0' for i in range(31))
        if b[0] == b[30] == '1' and '0' in b and r[x0 - 1] > 127:
            out.append((int(b[1:3], 2), int(b[3:6], 2), int(b[6:17], 2), int(b[17:30], 2)))
        else:
            out.append('g' if len(set(r)) <= 2 and min(r) > 0 else '?')
    for i, x in enumerate(out):
        if isinstance(x, tuple):
            nbr = any(0 <= j < len(out) and isinstance(out[j], tuple) and out[j][:3] == x[:3] and abs(out[j][3] - x[3]) == 1 for j in (i - 1, i + 1))
            if not nbr and i not in (0, len(out) - 1): out[i] = '?'
    return out


WHITE = b'\xff' * W


def short(v):
    """The rows of a view as text: page:first-last, white and others with their count."""
    if v is None:
        return 'no picture'
    out, i = [], 0
    while i < len(v):
        j = i
        if isinstance(v[i], tuple):
            while j + 1 < len(v) and v[j + 1] == v[j][:3] + (v[j][3] + 1,):
                j += 1
            t = v[i]
            out.append(f'{"b%d " % t[0] if t[0] else ""}{"e%d " % t[1] if t[1] != 3 else ""}p{t[2]}:{t[3]}-{v[j][3]}')
        else:
            while j + 1 < len(v) and v[j + 1] == v[i]:
                j += 1
            out.append(f'{v[i]}x{j - i + 1}')
        i = j + 1
    return ' '.join(out[:9]) + (' ...' if len(out) > 9 else '')


def strip(pages, content=(1350,), em=3, tag=0):
    """The whole book as one strip (contract, scroll mode, reflowable): each page down to 40 px below its last printed row."""
    out = []
    for p in range(pages):
        c = min(content[p % len(content)], VIEW)
        out += [(tag, em, p, y) for y in range(c)] + ['w'] * min(40, VIEW - c)
    return out


def owners(pages, content=(1350,)):
    """The page that each row of the strip belongs to."""
    return [p for p in range(pages) for _ in range(min(VIEW, min(content[p % len(content)], VIEW) + 40))]


def fits(strip_, top, view):
    """The view is the strip's piece at top, but pages may be missing ("a page that is not ready yet shows as white")."""
    return view is not None and all(a == b for a, b in zip(view, cut(strip_, top)) if isinstance(a, tuple))


def cut(strip_, top):
    v = strip_[top:top + VIEW]
    return v + ['w'] * (VIEW - len(v))


def where(strip_, view):
    """Place of a view in the strip, None when it is not a piece of it."""
    k = next((i for i, v in enumerate(view or []) if isinstance(v, tuple)), None)
    if k is None:
        return None
    try:
        top = strip_.index(view[k]) - k
    except ValueError:
        return None
    return top if top >= 0 and strip_[top:top + len(view)] == view else None


def first(v):
    """(page, row) of the first coded row and how many rows stand above it."""
    for i, t in enumerate(v or []):
        if isinstance(t, tuple):
            return t[2], t[3], i
    return None


def dark_runs(row, least):
    out, x = [], 0
    while x < len(row):
        if row[x] < 64:
            e = x
            while e < len(row) and row[e] < 64:
                e += 1
            if e - x >= least:
                out.append((x, e - 1))
            x = e
        else:
            x += 1
    return out


def menu(d):
    """First row of the menu's lower part: below the lowest dark line over the whole width. None: no menu."""
    y = next((y for y in range(H - 2, BAR + 160, -1) if max(d.row(y)) < 64), None) if d else None
    return y and y + 1


def pills(d, y0):
    """Rounded buttons below y0: two equal dark lines, 50 to 140 px apart. [(left, top, right, bottom)], real px."""
    edges = []
    for y in range(y0, H):
        for a, b in dark_runs(d.row(y), 60):
            for e in edges:
                if e[1] == y - 1 and abs((e[2] + e[3]) - (a + b)) <= 2:
                    e[1] = y
                    if b - a > e[3] - e[2]:
                        e[2], e[3] = a, b
                    break
            else:
                edges.append([y, y, a, b])
    out = []
    for i, t in enumerate(edges):
        if any(p[1] <= t[0] <= p[3] and p[0] <= t[2] <= p[2] for p in out):
            continue
        for b in edges[i + 1:]:
            h = b[1] - t[0] + 1
            if 50 <= h <= 140 and abs(t[2] - b[2]) <= 3 and abs(t[3] - b[3]) <= 3 and t[3] - t[2] < W - 60:
                out.append((t[2] - h // 2, t[0], t[3] + h // 2, b[1]))
                break
    return sorted(out, key=lambda p: (p[1], p[0]))


def center(p):
    return (p[0] + p[2]) // 2, (p[1] + p[3]) // 2


def tap(p):
    return 'tap %d %d' % center(p)


# ---- the menu's buttons: found on the screen, named by what they do -------------------------------------------------------

BTN = {}
OPEN_MENU = ['tap 536 100', 'wait 900']
CLOSE_MENU = ['tap 536 700', 'wait 1200']
BACK = OPEN_MENU + ['tap 68 123', 'wait 900']
PANEL = ['wait 400', 'swipe 900 20 900 320 300', 'wait 900']
WAYS = {
    'back': (BACK, 0),
    'alpine': (['wait 400', 'swipe 20 700 500 700 200', 'wait 900'], 0),
    'home swipe': (['wait 400', 'swipe 500 1430 500 1100 150', 'wait 900'], 13),
    'restart': (PANEL + ['tap 650 430', 'wait 900', 'tap 650 430', 'wait 900'], 11),
    'power off': (PANEL + ['tap 900 430', 'wait 900', 'tap 900 430', 'wait 900'], 12),
}


def _dy():
    return BAR if os.environ.get('INK_BAR_STAYS') not in (None, '', '0') else 0


def discover():
    """BTN['epub'/'pdf'] = {marks, highlights, scroll}: the buttons' places."""
    def books(kind):
        return {'b.epub': {'pages': 40}} if kind == 'epub' else {'b.pdf': {'pages': 12, 'reflow': 0}}
    dy = _dy()
    for kind, path in (('epub', BOOK), ('pdf', PDF)):
        r = Run('menu-' + kind, ['wait 600'] + OPEN_MENU + ['look m', 'wait 300'], books(kind), args=(path,), scroll=0)
        r.state_text(path)
        m = r.shots.get('m')
        if not check(f'1 {kind}: the menu opens', bool(m and menu(m)), 'the menu', menu(m), r):
            return False
        cand = {'marks': (412, 306 + dy), 'highlights': (667, 306 + dy), 'scroll': (906, 306 + dy)}
        def press_btn(item):
            nm, (x, y) = item
            q = Run(f'press-{kind}-{nm}', ['wait 600'] + OPEN_MENU + [f'tap {x} {y}', 'wait 1500', 'tap 400 270', 'wait 1500',
                    'look m', 'wait 300'], books(kind), {path: state_of(0, 40, (3,), path=path)}, args=(path,), scroll=0)
            return nm, q
        found = {}
        for nm, q in pmap(press_btn, cand.items()):
            if q.scroll_on(): name = 'scroll'
            elif q.state(path)['page'] != 0: name = 'marks'  # the Bookmarks list no longer asks the helper for text: its first row opens the bookmark
            else: name = 'highlights'
            x, y = cand[nm]
            found.setdefault(name, (x - 2, y - 2, x + 2, y + 2))
        want = {'marks', 'highlights', 'scroll'}
        if not check(f'1 {kind}: the menu has Bookmarks, Highlights and the switch "Scroll"', set(found) == want, sorted(want),
                     sorted(found), r):
            return False
        BTN[kind] = found
    return True


def press(name, kind='epub'):
    """Opens the menu, presses a button, closes the menu again (the lists have none)."""
    if name in ('smaller', 'larger'):
        x = 922 if name == 'larger' else 580
        return OPEN_MENU + [f'tap 898 {74 + _dy()}', 'wait 900', f'tap {x} {238}', 'wait 1200', 'tap 68 123', 'wait 1500']
    if name == 'view':
        return OPEN_MENU + [f'tap 898 {74 + _dy()}', 'wait 900', f'tap 930 {238}', 'wait 1200', 'tap 68 123', 'wait 1500']
    if name == 'contents':
        return OPEN_MENU + [f'tap 157 {306 + _dy()}', 'wait 1500']
    return OPEN_MENU + [tap(BTN[kind][name]), 'wait 1500'] + ([] if name in ('marks', 'highlights') else CLOSE_MENU)


def slider(part):
    """Opens the menu and taps the slider at this part (0..1) of its length."""
    return OPEN_MENU + [f'tap {60 + round(952 * part)} {182 + _dy()}', 'wait 1200'] + CLOSE_MENU


# ---- pages, one by one (scroll mode off) -------------------------------------------------------------------------------------

def t1_tap_zones():
    cases = [(320, 700, 9), (0, 700, 9), (322, 700, 'menu'), (1071, 700, 11), (536, 190, 'menu'), (10, 190, 9), (900, 1389, 11), (100, 1389, 9),
             (536, 189, 'menu'), (10, 189, 'menu'), (1060, 41, 'menu'), (536, 100, 'menu')]

    def one(c):
        x, y, _ = c
        return Run(f'zone{x}-{y}', ['wait 600', f'tap {x} {y}', 'wait 1500', 'look a', 'wait 200'], {'b.epub': {'pages': 40}}, state_of(10, 40), 0)
    for (x, y, want), r in zip(cases, pmap(one, cases)):
        d = r.shots.get('a')
        got = 'menu' if menu(d) else (first(rows(d)) or [None])[0]
        check(f'1 tap at real ({x}, {y}) on page 10: {want}', got == want and (want == 'menu' or r.state()['page'] == want), want, (got, r.state()), r)


def t1_swipes():
    """A swipe turns no page (the owner, 20 Dec 2026), only taps do: a finger that moved 24 px or more is none."""
    cases = [  # landing, lift, page after
        (800, 700, 620, 700, 10), (300, 700, 480, 700, 10), (200, 700, 20, 700, 10), (900, 700, 1071, 700, 10), (800, 700, 621, 700, 10),
        (300, 700, 479, 700, 10), (800, 700, 600, 800, 10), (121, 700, 600, 700, 10), (800, 700, 600, 801, 10), (60, 700, 239, 700, 10),
        (800, 700, 100, 1000, 10), (800, 700, 700, 700, 10), (800, 700, 776, 700, 10), (800, 700, 800, 724, 10), (800, 700, 777, 700, 11),
        (100, 700, 123, 700, 9), (800, 700, 800, 300, 10), (800, 700, 800, 1300, 10), (100, 700, 100, 500, 10), (60, 700, 300, 821, 10)]
    todo = [(c, q) for c in cases for q in (False, True)]

    def one(c):
        (x0, y0, x1, y1, _), quick = c
        s = [f'down {x0} {y0}', 'wait 60', f'move {x1} {y1}', 'up'] if quick else [f'swipe {x0} {y0} {x1} {y1} 300']
        return Run(f'sw{x0}-{x1}-{y1}-{int(quick)}', ['wait 600'] + s + ['wait 1500', 'look a', 'wait 200'], {'b.epub': {'pages': 40}}, state_of(10, 40), 0)
    for ((x0, y0, x1, y1, want), quick), r in zip(todo, pmap(one, todo)):
        got = (first(r.rows('a')) or [None])[0]
        check(f'1 from ({x0}, {y0}) to ({x1}, {y1}){", first seen at the lift" if quick else ""} on page 10', got == want and r.state()['page'] == want,
              f'page {want}', (got, r.state()['page']), r)
    for page, s, name in ((0, 'swipe 300 700 600 700 300', 'back on the first page'), (0, 'tap 100 700', 'a tap back on the first page'),
                          (39, 'swipe 800 700 500 700 300', 'on on the last page'), (39, 'tap 900 700', 'a tap on on the last page')):
        r = Run('end-' + name.replace(' ', '-'), ['wait 600', s, 'wait 3000', s, 'wait 3000'], None, state_of(page, 40), 0)
        check(f'1 {name}: stays', r.state()['page'] == page and r.clean, page, r.state(), r)


def t1_edge_back():
    """A swipe to the right from the left edge is Back, in pages and in scroll mode: the place is kept as it was when the finger came down."""
    for scroll in (0, 1):
        tap = Run(f'edge-menu{scroll}', ['wait 900', *OPEN_MENU, 'tap 68 123', 'wait 1500', 'look b'], None, state_of(10, 40), scroll)
        for x in (0, 60, 119):
            r = Run(f'edge-back{scroll}-{x}', ['wait 900', 'look a', f'swipe {x} 700 {x + 400} 730 200', 'wait 1500', 'look b'], None, state_of(10, 40), scroll)
            check(f'1 edge {x}, scroll {scroll}: out of the book as by the Back button', r.rows('a') != r.rows('b') and r.rows('b') == tap.rows('b') and r.clean, 'the same list', None, r)
            check(f'1 edge {x}, scroll {scroll}: the place is kept', r.state() == tap.state(), tap.state(), r.state(), r)


def t1_pdf_columns():
    """The parts of a PDF page in Columns mode turn by taps, and not by swipes."""
    book = {'b.pdf': {'pages': 12, 'reflow': 0}}
    a = Run('cols-tap', ['wait 600', 'look a', 'tap 900 700', 'wait 1500', 'look b', 'tap 900 700', 'wait 1500', 'look c', 'tap 100 700', 'wait 1500', 'look d'],
            book, {PDF: state_of(5, 12, mode=1, path=PDF)}, 0, args=(PDF,))
    b = Run('cols-swipe', ['wait 600', 'look a', 'swipe 900 700 600 700 200', 'wait 1500', 'look b', 'swipe 900 700 600 700 200', 'wait 1500', 'look c',
                           'swipe 300 700 600 700 200', 'wait 1500', 'look d'], book, {PDF: state_of(5, 12, mode=1, path=PDF)}, 0, args=(PDF,))
    parts = [a.rows(k) for k in 'abcd']
    check('1 Columns mode: taps turn the parts', None not in parts and parts[0] != parts[1] != parts[2] and parts[3] == parts[1], 'a, b, c, b', None, a)
    turned = [k for k in 'abcd' if b.rows(k) is None or b.rows(k) != a.rows('a')]
    check('1 Columns mode: swipes turn nothing', not turned, 'four times the first picture', turned, b)


def t1_lists():
    """Bookmarks: swipe right = Back, a moved finger opens nothing; Contents is gone; the library: swipe right does nothing."""
    start = state_of(10, 40, marks=(3, 20, 30))
    row = 'tap 400 %d'
    cases = {
        'marks': [(['swipe 60 700 240 700 200'], 10), (['swipe 300 700 480 700 200'], None), ([row % 270], 3), ([row % 664], 30), (['down 400 270', 'wait 40', 'move 440 270', 'wait 40', 'up'], None),
                  (['swipe 60 600 280 705 200'], 10)]}
    todo = [(k, i) for k in cases for i in range(len(cases[k]))]

    def one(c):
        s, _ = cases[c[0]][c[1]]
        return Run(f'list-{c[0]}{c[1]}', ['wait 600'] + press(c[0]) + s + ['wait 1500', 'look a', 'wait 200'], {'b.epub': {'pages': 40}}, start, 0)
    for (k, i), r in zip(todo, pmap(one, todo)):
        s, want = cases[k][i]
        got = (first(r.rows('a')) or [None])[0]
        check(f'0 {k}: {"; ".join(x for x in s if x[:4] != "wait")} -> {"the list stays" if want is None else "page %d" % want}',
              got == want and r.state()['page'] == (10 if want is None else want), want, (got, r.state()['page']), r)

    # The reading menu has no Contents button: its old place opens no outline or list, and changes neither menu nor page.
    oc = f'tap 157 {306 + _dy()}'
    opened = OPEN_MENU + [oc, 'wait 300']
    gone = [
        ('a left-edge swipe leaves the book (normal end)',
         ['wait 600'] + opened + ['swipe 60 700 240 700 200', 'wait 1200'], 'exit'),
        ('swipe 300 700 480 700 leaves the menu as it was',
         ['wait 600'] + OPEN_MENU + ['look m', oc, 'wait 300', 'swipe 300 700 480 700 200', 'wait 700', 'look a'], 'menu'),
        ('tap 400 664 closes the menu on the same page, not page 20',
         ['wait 600', 'look b'] + opened + ['tap 400 664', 'wait 1200', 'look a'], 'page'),
        ('tap 68 123 leaves the book (normal end)',
         ['wait 600'] + opened + ['tap 68 123', 'wait 1200'], 'exit'),
        ('tap 400 488 closes the menu on the same page',
         ['wait 600', 'look b'] + opened + ['tap 400 488', 'wait 1200', 'look a'], 'page'),
        ('a 24 px sideways drag leaves the menu as it was',
         ['wait 600'] + OPEN_MENU + ['look m', oc, 'wait 300', 'down 400 510', 'wait 40', 'move 424 510', 'wait 40', 'up', 'wait 700', 'look a'], 'menu'),
        ('a 24 px vertical drag leaves the menu as it was',
         ['wait 600'] + OPEN_MENU + ['look m', oc, 'wait 300', 'down 400 500', 'wait 40', 'move 400 524', 'wait 40', 'up', 'wait 700', 'look a'], 'menu'),
        ('swipe 700 700 400 700 leaves the menu as it was',
         ['wait 600'] + OPEN_MENU + ['look m', oc, 'wait 300', 'swipe 700 700 400 700 200', 'wait 700', 'look a'], 'menu'),
        ('swipe 60 600 260 701 leaves the menu as it was',
         ['wait 600'] + OPEN_MENU + ['look m', oc, 'wait 300', 'swipe 60 600 260 701 200', 'wait 700', 'look a'], 'menu'),
    ]

    def one_gone(c):
        label, s, kind = c
        return label, kind, Run('nocontents-' + label[:1] + str(abs(hash(label)) % 1000), s, {'b.epub': {'pages': 40}}, start, 0)
    for label, kind, r in pmap(one_gone, gone):
        ok = r.clean and r.state()['page'] == 10 and r.log('<- outline') == []
        if kind == 'exit':
            ok = ok and r.exit == 0
        elif kind == 'menu':
            ok = ok and r.shots.get('m') is not None and r.shots.get('a') is not None and common.pic_diff(r.shots['m'], r.shots['a']) == ''
        else:
            ok = ok and r.shots.get('b') is not None and r.shots.get('a') is not None and common.pic_diff(r.shots['b'], r.shots['a']) == ''
        check(f'0 contents gone: when its old button is touched, {label}', ok, 'no list, page 10', (r.exit, r.state(), r.log('<- outline')), r)

    books = {'a.epub': {'pages': 40, 'tag': 1}, 'b.epub': {'pages': 40}}
    for s, opens in ((['swipe 300 900 700 900 200'], None), (['swipe 300 270 700 270 200'], None), (['down 400 270', 'wait 40', 'move 400 294', 'wait 40', 'up'], None),
                     (['down 400 270', 'wait 40', 'move 423 270', 'wait 40', 'up'], 1), (['tap 400 488'], 0)):
        r = Run('lib' + re.sub(r'\W', '', s[-1] + s[0]), ['wait 600'] + s + ['wait 1500', 'look a', 'wait 200'], books, scroll=0, args=())
        v = [t for t in r.rows('a') or [] if isinstance(t, tuple) and t[3] > 200]
        check(f'0 library: {"; ".join(x for x in s if x[:4] != "wait")}: {"opens a book" if opens is not None else "nothing opens"}',
              r.exit is None and (v[0][0] if v else None) == opens, opens, (r.exit, v[:1]), r)


def t1_marks_rescaled():
    """When the number of pages changed, the bookmarks move as the page does, with the same clamp."""
    for new in (80, 60, 13, 41):
        marks = (0, 1, 7, 20, 33, 39)
        r = Run(f'marks{new}', ['wait 900'], {'b.epub': {'pages': new}}, state_of(20, 40, marks), 0)
        want = [min(new - 1, int(m / 40 * new + 1e-6)) for m in marks]
        s = r.state()
        check(f'1 40 pages became {new}: the bookmarks move in the same proportion', s['marks'] and len(s['marks']) == len(marks) and
              all(abs(a - b) <= 1 and 0 <= a < new for a, b in zip(s['marks'], want)), want, s['marks'], r)
        check(f'1 40 pages became {new}: a bookmark on the page being read stays on it', s['marks'][3:4] == [s['page']], s['page'], s['marks'], r)
        r = Run('', ['wait 900'], old=r)
        check('1 ... and the next opening changes nothing', r.state()['marks'] == s['marks'] and r.state()['page'] == s['page'], s, r.state(), r)
    r = Run('marks-same', ['wait 900'], None, state_of(20, 40, (0, 7, 39)), 0)
    check('1 the same number of pages: bookmarks as they were', r.state()['marks'] == [0, 7, 39], [0, 7, 39], r.state()['marks'], r)
    r = Run('marks-out', ['wait 900'], {'b.epub': {'pages': 30}}, state_of(39, 40, (39, 45, 400)), 0)
    check('1 bookmarks behind the last page are clamped', len(r.state()['marks']) == 3 and all(0 <= m < 30 for m in r.state()['marks']), '0..29', r.state()['marks'], r)
    r = Run('marks-pdf', ['wait 900'], {'b.pdf': {'pages': 20, 'reflow': 0}}, {PDF: state_of(7, 40, (3, 7, 12), path=PDF)}, 0, args=(PDF,))
    check('1 a PDF whose page count changed: page and bookmarks stay (Inkwell moves the page of reflowable books only)',
          r.state(PDF)['page'] == 7 and r.state(PDF)['marks'] == [3, 7, 12], (7, [3, 7, 12]), r.state(PDF), r)


# ---- scroll mode: the strip and the finger --------------------------------------------------------------------------------------

MIXED = (1350, 900, 1300, 5, 0, 1330, 60, 1349, 700, 1311)


def t2_walk():
    """From the first row to the last in steps, and back: no row twice, none missing, no step of another length."""
    def one(case):
        tag, content, n = case
        all_ = strip(n, content)
        end = max(0, len(all_) - VIEW)
        s, want, top = ['wait 900', 'look a0'], [0], 0
        steps = [-900, -350, -1000, -77, -1100, -24, -1, 0] if tag == 'mixed' else [-1100, -300]
        k = 0
        while top < end:
            d = steps[k % len(steps)] or -640
            if abs(d) < 24:
                d = -25
            top = min(end, top - d)
            s += [f'swipe 500 {1300} 500 {1300 + d} 300', 'wait 1500', f'look a{k + 1}']
            want.append(top)
            k += 1
        for d in (-600, 400, 1000):  # at the end: nothing more, then back by the exact length
            top = max(0, min(end, top - d))
            s += [f'swipe 500 {1300 if d < 0 else 300} 500 {1300 + d if d < 0 else 300 + d} 300', 'wait 1500', f'look a{k + 1}']
            want.append(top)
            k += 1
        r = Run('walk-' + tag.replace(' ', ''), s, {'b.epub': {'pages': n, 'content': content}}, scroll=1)
        bad = [(i, want[i], short(r.rows(f'a{i}'))) for i in range(len(want)) if r.rows(f'a{i}') != cut(all_, want[i])]
        check(f'1 scroll, {tag} pages: every view of a walk to the end and back is the right piece of the strip', not bad and r.clean, 'all right',
              f'{len(bad)} of {len(want)} wrong, first: step {bad[0][0]} at {bad[0][1]}: {bad[0][2]}, expected {short(cut(all_, bad[0][1]))}' if bad else r.err[-300:], r)
        # Nothing to draw any more: the panel must rest (each picture costs power, and shows).
        for spot, go in (('the first page', []), ('the end', ['tap 500 1300', 'wait 900'] * (len(all_) // 1270 + 1)), ('page 3', slider(2 / (n - 1)) if n > 3 else [])):
            r = Run(f'rest-{tag}-{spot}'.replace(' ', ''), ['wait 900'] + go + ['wait 5000', 'tap 500 1395', 'wait 4000'], {'b.epub': {'pages': n, 'content': content}}, scroll=1)
            n2 = sum(l.startswith('refresh top=40') for l in r.out[r.out.index('touchfile 500 1395'):])
            check(f'1 scroll, {tag} pages, at {spot}: no touch, all pages drawn: no picture comes any more', n2 == 0 and r.clean, 'no refresh',
                  f'{n2} refreshes in 4 s, {len(r.log("<- render"))} pages rendered for a book of {n}', r)
    pmap(one, (('mixed', MIXED, 10), ('full', (1350,), 5), ('seven short', (90, 200), 9), ('title', (30, 1350, 40, 12, 25, 33, 8, 50, 61, 5), 20),
                            ('four short', (350, 280, 310, 420), 12), ('one', (500,), 1)))


def t2_finger():
    """While the finger is down the strip is where the finger took it, to the px; also at the lift."""
    all_ = strip(40, MIXED)
    at = 4000  # a place to start from: page 4 of the mixed strip and around
    go = ['wait 900', 'swipe 500 1370 500 70 300', 'wait 1200', 'swipe 500 1370 500 70 300', 'wait 1200', 'swipe 500 1370 500 70 300', 'wait 1200',
          'swipe 500 1300 500 1200 300', 'wait 1200']
    paths = {'up and down': [700, 650, 300, 900, 1200, 705, 100], 'one px': [700, 676, 675, 674, 673], 'down only': [300, 324, 400, 1300],
             'there and back': [700, 900, 700], 'into the bar and the footer': [700, 45, 1440]}
    def one(name):
        ys = paths[name]
        s, want = list(go) + [f'down 500 {ys[0]}', 'wait 50'], []
        for k, y in enumerate(ys[1:]):
            s += [f'move 500 {y}', 'wait 450', f'look m{k}']
            want.append(at + ys[0] - y)
        s += ['up', 'wait 1500', 'look z']
        want.append(want[-1])
        r = Run('finger-' + name.replace(' ', ''), s, {'b.epub': {'pages': 40, 'content': MIXED}}, scroll=1)
        names = [f'm{k}' for k in range(len(ys) - 1)] + ['z']
        bad = [(n, w, where(all_, r.rows(n))) for n, w in zip(names, want) if not fits(all_, w, r.rows(n)) or not any(isinstance(t, tuple) for t in r.rows(n))]
        check(f'1 scroll: the finger at {ys} ({name}): the strip follows 1:1', not bad, 'at ' + str(want), bad[:4], r)
        check(f'1 scroll: ... and stands still after the lift, every page drawn', r.rows('z') == cut(all_, want[-1]), want[-1], short(r.rows('z')), r)
    pmap(one, paths)
    # The last move comes in the same read as the lift, or the whole drag does.
    for name, s, want in (('the last 200 px first seen at the lift', ['down 500 900', 'wait 50', 'move 500 600', 'wait 450', 'move 500 400', 'up'], at + 500),
                          ('all of it first seen at the lift', ['down 500 900', 'wait 50', 'move 500 400', 'up'], at + 500),
                          ('all in one read', ['down 500 900', 'move 500 650', 'move 500 400', 'up'], at + 500),
                          ('23 px: a tap, nothing', ['swipe 100 900 100 877 100'], at), ('24 px up', ['swipe 500 900 500 876 100'], at + 24),
                          ('24 px down', ['swipe 500 900 500 924 100'], at - 24),
                          ('with 250 px to the side', ['swipe 300 1200 550 400 300'], at + 800)):
        r = Run('lift-' + re.sub(r'\W', '', name), go + s + ['wait 1500', 'look z'], {'b.epub': {'pages': 40, 'content': MIXED}}, scroll=1)
        check(f'1 scroll: a drag, {name}', r.rows('z') == cut(all_, want), want, (where(all_, r.rows('z')), short(r.rows('z'))), r)


def t2_tap_zones():
    """Bottom 120 px of the page area: on by the view minus 80 px. App y 150..269: back by as much. The rest: nothing."""
    all_ = strip(40, MIXED)
    step, at = VIEW - 80, 2000
    go = ['wait 900', 'swipe 500 1300 500 300 300', 'wait 1500', 'swipe 500 1300 500 300 300', 'wait 1500']
    cases = [(500, 1270, step), (5, 1389, step), (1070, 1300, step), (500, 1269, 'menu'), (500, 190, -step), (1070, 190, -step), (5, 309, -step), (500, 310, 'menu'), (500, 700, 'menu'),
             (100, 700, 0), (1000, 900, 0), (500, 1390, 0), (500, 1440, 0), (500, 189, 'menu'), (100, 60, 'menu')]

    def one(c):
        return Run(f'tz{c[0]}-{c[1]}', go + [f'tap {c[0]} {c[1]}', 'wait 1500', 'look a', 'wait 200'], {'b.epub': {'pages': 40, 'content': MIXED}}, scroll=1)
    for (x, y, d), r in zip(cases, pmap(one, cases)):
        if d == 'menu':
            check(f'1 scroll: a tap at real ({x}, {y}) opens the menu', menu(r.shots.get('a')), run=r)
        else:
            check(f'1 scroll: a tap at real ({x}, {y}) moves by {d}', r.rows('a') == cut(all_, at + d), at + d, (where(all_, r.rows('a')), short(r.rows('a'))), r)
    # Both ends: by what is left, then nothing; and back again by a full step.
    end = len(strip(6, MIXED)) - VIEW
    s, want, top = ['wait 900'], [], 0
    for k, y in enumerate([250] + [1300] * 7 + [250] * 7):
        top = max(0, min(end, top + (step if y > 700 else -step)))
        s += [f'tap 500 {y}', 'wait 1500', f'look a{k}']
        want.append(top)
    r = Run('tz-ends', s, {'b.epub': {'pages': 6, 'content': MIXED}}, scroll=1)
    all_ = strip(6, MIXED)
    bad = [(k, w, where(all_, r.rows(f'a{k}'))) for k, w in enumerate(want) if r.rows(f'a{k}') != cut(all_, w)]
    check('1 scroll: taps to the end and back to the start', not bad, want, bad, r)


def t2_panel_refreshes():
    """Dragging: A2, one at a time. After the lift: once GC16 without a flash; every 12th settled move with one."""
    s = ['wait 2000', 'tap 500 1395', 'wait 1000']
    for k in range(26):
        s += ['swipe 500 1200 500 1000 250', 'wait 2500']
    r = Run('flash', s, {'b.epub': {'pages': 60}}, scroll=1)
    i = r.out.index('touchfile 500 1395')
    part = [x for x in r.out[i + 1:]]
    moves, cur = [], []
    for l in part:
        if l.startswith('touchfile'):
            moves.append(cur)
            cur = []
        elif l.startswith('refresh') and 'bottom=39 ' not in l:
            m = re.search(r'wf=(\w+) full=(\d) wait=(\d)', l)
            (cur if m[1] == 'A2' or not moves else moves[-1] if 0 else cur).append((m[1], int(m[2]), int(m[3])))
    moves.append(cur)
    # moves[k]: what came between the lifts k-1 and k: the picture that settled k-1, then the dragging of k
    settled = [[x for x in m if x[0] != 'A2'] for m in moves[1:]]
    drags = [[x for x in m if x[0] == 'A2'] for m in moves[:-1]]
    check('1 scroll: while the finger drags: A2, never a flash', all(d and all(x[1] == 0 for x in d) for d in drags), 'A2 full=0', [d for d in drags if not d or any(x[1] for x in d)][:2], r)
    check('1 scroll: ... each one waited for (never queued)', all(x[2] == 1 for d in drags for x in d), 'wait=1', [d for d in drags if any(x[2] == 0 for x in d)][:2], r)
    check('1 scroll: after each lift one picture in GC16', all(len(x) == 1 and x[0][0] == 'GC16' for x in settled), 'one GC16', [(k, x) for k, x in enumerate(settled) if len(x) != 1 or x[0][0] != 'GC16'][:3], r)
    flashes = [k + 1 for k, x in enumerate(settled) if any(y[1] for y in x)]
    check('1 scroll: every 12th settled move with a full flash', flashes == [12, 24], [12, 24], flashes, r)
    # A long fast drag: not more pictures than the panel can show, and the last one is the newest place.
    r = Run('fast', ['wait 2000', 'down 500 1300'] + [x for k in range(1, 201) for x in ('wait 10', f'move 500 {1300 - 5 * k}')] + ['wait 400', 'look a', 'up', 'wait 900'],
            {'b.epub': {'pages': 60}}, scroll=1)
    n = sum(x[2] == 'A2' and x[0] == BAR for x in r.refreshes())
    check('1 scroll: a 2 s drag makes at most 2400 / 200 + 1 pictures', 3 <= n <= 13, '3..13', n, r)
    check('1 scroll: and ends at the newest place', r.rows('a') == cut(strip(5), 1000), 1000, short(r.rows('a')), r)


def footer(d):
    """The middle part of the footer (the page number), below the page area."""
    return tuple(d.row(y)[400:680] for y in range(BAR + VIEW + 4, H)) if d else None


def t2_footer():
    """The page number is that of the page at the view's middle."""
    s = ['wait 900', 'look p0']
    for k in range(1, 10):
        s += ['tap 900 700', 'wait 1200', f'look p{k}']
    ref = Run('foot-ref', s, {'b.epub': {'pages': 40, 'content': MIXED}}, scroll=0)
    refs = {footer(ref.shots[f'p{k}']): k for k in range(10)}
    if not check('1 the footers of ten pages differ (the reference of this test)', len(refs) == 10, 10, len(refs), ref):
        return
    page_of = owners(40, MIXED)
    s, want, top = ['wait 900'], [], 0
    for k, d in enumerate([600, 70, 10, 800, 300, 900, 333, 700, 620, 480, 900, 900, 250]):
        top += d if d >= 24 else 24
        s += [f'swipe 500 1250 500 {1250 - max(24, d)} 300', 'wait 1500', f'look a{k}']
        want.append({page_of[top + VIEW // 2 - 1], page_of[top + VIEW // 2]})
    r = Run('foot', s, {'b.epub': {'pages': 40, 'content': MIXED}}, scroll=1)
    got = [refs.get(footer(r.shots.get(f'a{k}'))) for k in range(len(want))]
    check('1 scroll: the footer names the page at the middle of the view', all(g in w for w, g in zip(want, got)), [min(w) for w in want], got, r)


def walk_pdf(name, book, step=1000, more=()):
    """Scrolls a PDF to its end. Returns (run, assembled rows, the steps that did not fit)."""
    s = ['wait 1200', 'look a0']
    for k in range(1, 26):
        s += [f'swipe 500 1300 500 {1300 - step} 300', 'wait 1500', f'look a{k}']
    r = Run(name, s, {'b.pdf': dict(book, reflow=0)}, scroll=1, args=(PDF,))
    whole, bad, last = list(r.rows('a0') or []), [], 0
    for k in range(1, 26):
        v = r.rows(f'a{k}')
        if v is None:
            bad.append((k, 'no picture'))
            break
        if v == whole[-VIEW:]:
            last = last or k
            break
        if v[:VIEW - step] == whole[-(VIEW - step):]:
            whole += v[VIEW - step:]
        else:  # the last step may be shorter
            d = next((d for d in range(1, step) if v[:VIEW - d] == whole[-(VIEW - d):]), None)
            if d is None or last:
                bad.append((k, short(v)))
                break
            whole += v[VIEW - d:]
            last = k
    return r, whole, bad


def t3_pdf():
    """PDFs: the printed area fills the width, every row of it comes once, a thin grey line stands between two pages."""
    kinds = {
        'letter pages': {'pages': 5},
        'pages of every form': {'pages': 8, 'sizes': [[612, 792], [792, 612], [612, 1500], [595, 842], [1600, 900], [300, 400], [612, 792], [612, 300]],
                                'boxes': [[60, 70, 552, 700], [40, 40, 752, 560], [50, 30, 560, 1460], [0, 0, 595, 842], [100, 50, 1500, 850], [20, 20, 280, 380],
                                          [100, 300, 500, 420], [30, 20, 590, 280]]},
        'slides': {'pages': 14, 'sizes': [[960, 540]], 'boxes': [[30, 20, 930, 520]]},
    }

    def one(k):
        return walk_pdf('pdf-' + k.split()[-1], kinds[k])
    for (kind, book), (r, whole, bad) in zip(kinds.items(), pmap(one, kinds)):
        check(f'1 scroll, PDF, {kind}: every step is the exact length of the drag', not bad and r.clean, 'none wrong', bad or r.err[-300:], r)
        n = {}
        for l in r.log('rows'):
            _, p, c = l.split()
            n[int(p)] = int(c)
        seq, between, cur = [], {}, None
        for t in whole:
            if isinstance(t, tuple):
                seq.append((t[2], t[3]))
                cur = t[2]
            else:
                between.setdefault(cur, []).append(t)
        want = [(p, y) for p in range(book['pages']) for y in range(n.get(p, 0))]
        i = next((i for i, (a, b) in enumerate(zip(seq + [None], want + [None])) if a != b), None)
        check(f'1 scroll, PDF, {kind}: every printed row once, in order', seq == want, f'{len(want)} rows', f'{len(seq)} rows, first wrong at {i}: {seq[i:i + 1]} for {want[i:i + 1]}' if i is not None else '', r)
        lines = [between.get(p, []).count('g') for p in range(book['pages'] - 1)]
        check(f'1 scroll, PDF, {kind}: a thin grey line between two pages', all(1 <= x <= 4 for x in lines), '1 to 4 rows each', lines, r)
        gaps = [len(between.get(p, [])) for p in range(book['pages'] - 1)]
        check(f'1 scroll, PDF, {kind}: not more than 100 white rows between two pages', all(x <= 100 for x in gaps), '<= 100', gaps, r)
        d = r.shots['a0']
        y = next((y for y in range(BAR + 100, BAR + VIEW) if min(d.row(y)) < 64), 0)
        row = d.row(y)
        l, e = next((x for x in range(W) if row[x] < 128), -1), next((x for x in range(W - 1, 0, -1) if row[x] < 128), -1)
        check(f'1 scroll, PDF, {kind}: the printed area fills the width and nothing of it is cut off', 0 <= l <= 40 and W - 41 <= e < W and row[l:l + 4] == bytes(4) and
              row[e - 3:e + 1] == bytes(4), 'the two edge bars, at most 40 px from the edges', (l, e), r)


def t3_pdf_finger():
    book = {'b.pdf': {'pages': 12, 'reflow': 0}}
    s = ['wait 1200', 'swipe 500 1300 500 200 300', 'wait 1500', 'look a', 'down 500 700', 'wait 40', 'move 500 433', 'wait 450', 'look b', 'move 500 1001', 'wait 450', 'look c',
         'up', 'wait 1500', 'look d', 'tap 500 1300', 'wait 1500', 'look e', 'tap 500 250', 'wait 1500', 'look f']
    r = Run('pdf-finger', s, book, scroll=1, args=(PDF,))
    a, b, c, d, e, f = (r.rows(k) or [] for k in 'abcdef')
    check('1 scroll, PDF: 267 px up moves 267 rows', len(a) == VIEW and b[:VIEW - 267] == a[267:], run=r)
    check('1 scroll, PDF: 301 px below the landing moves 301 rows back', len(a) == VIEW and c[301:] == a[:VIEW - 301], run=r)
    check('1 scroll, PDF: the lift changes nothing', c == d and bool(c), run=r)
    check('1 scroll, PDF: a tap at the bottom: on by 1270 rows', len(d) == VIEW and e[:80] == d[1270:], short(d[1270:]), short(e[:80]), r)
    check('1 scroll, PDF: a tap at the top: back by 1270 rows', f == d and bool(d), run=r)


# ---- the reading place --------------------------------------------------------------------------------------------------------

def place(s):
    """The reading place of a state file, in pages: page plus fraction."""
    return s.get('page', -9) + s.get('scroll', 0.0)


def top_of(r, shot, all_):
    return where(all_, r.rows(shot))


GO = ['wait 900', 'swipe 500 1300 500 250 300', 'wait 1200', 'swipe 500 1300 500 487 300', 'wait 1200']  # to 1863 in the strip
AT = 1863


def t4_leave_and_return():
    """Every way out keeps the place; the next visit shows the same rows."""
    all_ = strip(40, MIXED)

    def one(way):
        r = Run('leave-' + way.replace(' ', ''), GO + ['look a'] + WAYS[way][0], {'b.epub': {'pages': 40, 'content': MIXED}}, scroll=1)
        s = r.state()
        q = Run('', ['wait 1500', 'look a', 'wait 200'], old=r)
        return way, r, s, q
    for way, r, s, q in pmap(one, WAYS):
        check(f'1 scroll, leaving by {way}: exit {WAYS[way][1]}', r.exit == WAYS[way][1] and r.clean, WAYS[way][1], (r.exit, r.err[-200:]), r)
        h = 940 if s.get('page') == 1 else 1
        check(f'1 scroll, {way}: the state file holds page 1 and the fraction of it at the view\'s top', s.get('page') == 1 and abs(s.get('scroll', -1) - (AT - 1350) / h) < .002,
              (1, round((AT - 1350) / h, 4)), s, r)
        check(f'1 scroll, {way}: the next visit shows the same rows', q.rows('a') == cut(all_, AT), AT, (top_of(q, 'a', all_), short(q.rows('a'))), q)
    # Pages of every height, and the very end: the same rows again, over many visits.
    def visits(top):
        r = Run(f'visits{top}', ['wait 900'] + [f'swipe 500 1300 500 {1300 - d} 300\nwait 1200' for d in [1000] * (top // 1000) + [top % 1000] if d >= 24] + ['look a0'] + BACK,
                {'b.epub': {'pages': 10, 'content': MIXED}}, scroll=1)
        seen = [top_of(r, 'a0', strip(10, MIXED))]
        for k in range(1, 9):
            r = Run('', ['wait 1200', f'look a{k}'] + BACK, old=r)
            seen.append(top_of(r, f'a{k}', strip(10, MIXED)))
        return top, seen, r
    end = len(strip(10, MIXED)) - VIEW
    for top, seen, r in pmap(visits, (24, 1349, 1350, 2289, 3631, 3640, 3680, 5111, end - 1, end)):
        check(f'1 scroll: nine visits at {top}: no row up or down', seen == [top] * 9, [top] * 9, seen, r)


def t4_saved_at_once():
    """The place is on the disk soon after the finger lifts: an empty battery or a hard restart must not lose it."""
    def die(r):
        r.put('seen-state', r.state_text())
    for mode, go, want in ((1, GO, 1), (0, ['wait 900', 'tap 900 700', 'wait 1200', 'tap 900 700', 'wait 1200'], 2)):
        r = Run(f'disk{mode}', go + ['wait 2000', die, 'wait 100'], {'b.epub': {'pages': 40, 'content': MIXED}}, scroll=mode)
        s = open(r.at('seen-state')).read()
        check(f'1 scroll {"on" if mode else "off"}: two seconds after the move the state file on the disk has the new page', f'\npage {want}\n' in s, f'page {want}', s, r)
    # Written under another name, then renamed: the old file itself is never written into.
    for mode in (0, 1):
        r = Run(f'rename{mode}', ['wait 900'], {'b.epub': {'pages': 40, 'content': MIXED}}, scroll=mode)
        f = r.at('mnt/us/linux/reader/' + NAMES[BOOK])
        old = open(f).read()
        os.link(f, r.at('second-name'))
        r = Run('', (GO if mode else ['wait 900', 'tap 900 700', 'wait 1200']) + BACK, old=r)
        check('0 the state file is replaced by rename, never written in place', open(r.at('second-name')).read() == old and open(f).read() != old, run=r)
        left = [n for n in os.listdir(r.at('mnt/us/linux/reader')) if n != NAMES[BOOK]] + [n for n in os.listdir(r.at('mnt/us/linux')) if n not in ('reader', 'books.scroll')]
        check('0 no temporary file stays', not left, 'none', left, r)


def t4_sleep():
    all_ = strip(40, MIXED)
    book = {'b.epub': {'pages': 40, 'content': MIXED}}
    r = Run('power', GO + ['look a', 'wake 500', 'power', 'wait 4000', 'look b', 'swipe 500 1000 500 900 200', 'wait 1200', 'look c'] + BACK, book, scroll=1)
    check('1 scroll: the power button sleeps and wakes on the same rows', 'sleep' in r.out and r.rows('a') == r.rows('b') == cut(all_, AT), AT, top_of(r, 'b', all_), r)
    check('1 scroll: ... and the finger goes on from there', r.rows('c') == cut(all_, AT + 100), AT + 100, top_of(r, 'c', all_), r)
    for name, nap in (('the power button', ['wake 500', 'power', 'wait 4000']), ('the panel\'s Sleep', ['wake 500'] + PANEL + ['tap 414 430', 'wait 4000']), ('15 minutes', ['wake 500', 'wait 960000'])):
        r = Run('on-' + name.replace(' ', '').replace("'", ''), GO + nap + ['wait 1000'] + ['tap 500 1300', 'wait 2500'] * 4 + ['look a', 'wait 5000', 'look b'] + WAYS['alpine'][0], book, scroll=1)
        check(f'1 scroll: after a sleep ({name}) reading goes on: four screens further every page is drawn', 'sleep' in r.out and r.rows('b') == cut(all_, AT + 4 * 1270), AT + 4 * 1270,
              (top_of(r, 'b', all_), short(r.rows('b'))), r)
    r = Run('idle', GO + ['wake 500', 'wait 960000', 'look b'] + WAYS['alpine'][0], book, scroll=1)
    check('1 scroll: the sleep after 15 minutes, the same rows', 'sleep' in r.out and r.rows('b') == cut(all_, AT), AT, top_of(r, 'b', all_), r)
    for name, nap in (('asked for', [hold('render'), 'swipe 500 1300 500 200 200', 'wait 300', 'wake 500', 'power', 'wait 4000', go_on]), ('on its way while the finger lies down', ['down 500 900', 'wait 20', 'wake 500', 'power', 'wait 4000', 'up'])):
        r = Run('napask' + name[:2], GO + nap + ['wait 3000'] + ['tap 500 1300', 'wait 2500'] * 4 + ['look b'], book, scroll=1)
        check(f'1 scroll: a sleep while a page is {name}: reading goes on after it, every page is drawn', where(all_, r.rows('b')) is not None, 'a piece of the strip', short(r.rows('b')), r)
    # Asleep in the middle of a drag; after the wake the finger lifts somewhere else, or has long gone.
    for name, after in (('lifts far away', ['move 500 300', 'wait 50', 'up']), ('lifts where it was', ['up']), ('lands again far away', ['up', 'wait 50', 'down 500 1300', 'wait 50', 'up'])):
        r = Run('mid-' + name.replace(' ', ''), GO + ['down 500 900', 'wait 50', 'move 500 800', 'wait 400', 'wake 500', 'power', 'wait 4000', 'look b'] + after +
                ['wait 1500', 'look c'] + WAYS['alpine'][0], book, scroll=1)
        tapped = 1270 if 'lands' in name else 0
        check(f'1 scroll: asleep in the middle of a drag, the finger {name} after the wake: the place stays at the last drawn one',
              r.rows('b') in (cut(all_, AT + 100), cut(all_, AT)) and r.rows('c') == cut(all_, (top_of(r, 'b', all_) or 0) + tapped), AT + 100 + tapped,
              (top_of(r, 'b', all_), short(r.rows('c'))), r)
        at = (top_of(r, 'b', all_) or 0) + tapped
        check('1 scroll: ... and that is what is saved', r.exit == 0 and abs(place(r.state()) - at_place(all_, at)) < .002, round(at_place(all_, at), 3), r.state(), r)


def at_place(all_, top):
    """A place in the strip as page plus fraction."""
    if top is None:
        return -9
    k = next((i for i in range(top, -1, -1) if isinstance(all_[i], tuple)), 0)
    p = all_[k][2]
    a = next(i for i, v in enumerate(all_) if isinstance(v, tuple) and v[2] >= p)
    b = next((i for i, v in enumerate(all_) if isinstance(v, tuple) and v[2] > p), len(all_))
    return p + (top - a) / (b - a)


def t4_three_fingers():
    """A screenshot with three fingers in scroll mode: the app's finger ends with a tap at -1000, -1000. The strip must not jump."""
    all_ = strip(40, MIXED)
    s = ['slot 0', 'down 300 600', 'wait 30', 'move 300 700', 'wait 400', 'look a', 'slot 1', 'down 500 600', 'wait 10', 'slot 2', 'down 700 600', 'wait 20']
    for k in range(1, 9):
        for f, x, y in ((0, 300, 700), (1, 500, 600), (2, 700, 600)):
            s += [f'slot {f}', f'move {x} {y + 18 * k}']
        s += ['wait 10']
    s += ['slot 0', 'up', 'slot 1', 'up', 'slot 2', 'up', 'slot 0', 'wait 4000', 'look b']
    for mode in (1, 0):
        book = {'b.epub': {'pages': 40, 'content': MIXED}}
        r = Run(f'three{mode}', (GO if mode else ['wait 900', 'tap 900 700', 'wait 900', 'tap 900 700', 'wait 900', 'look z']) + s + WAYS['alpine'][0], book, scroll=mode)
        if not check('1 three fingers down: a screenshot', any(l.startswith('shot ') for l in r.out), run=r):
            continue
        if mode:
            check('1 scroll: after a screenshot the strip stands where the finger had it, or where it was before', r.rows('b') in (cut(all_, AT - 100), cut(all_, AT)),
                  (AT - 100, AT), (top_of(r, 'b', all_), short(r.rows('b'))), r)
        else:
            check('1 scroll off: a screenshot turns no page and opens no menu', r.rows('b') == r.rows('z'), short(r.rows('z')), short(r.rows('b')), r)


# ---- the switch, the letter size, jumps ------------------------------------------------------------------------------------------

def t5_switch():
    all_ = strip(40, MIXED)
    book = {'b.epub': {'pages': 40, 'content': MIXED}, 'c.epub': {'pages': 40, 'tag': 1}}
    sw = press('scroll')
    r = Run('on', ['wait 900', 'tap 900 700', 'wait 900', 'tap 900 700', 'wait 900', 'look a'] + sw + ['look b'] + sw + ['look c'], book, scroll=0)
    check('1 switching on shows the same page from its top', r.rows('b') == cut(all_, 2290), 2290, (top_of(r, 'b', all_), short(r.rows('b'))), r)
    check('1 switching off again: the same page as before', r.rows('c') == r.rows('a') and not r.scroll_on(), short(r.rows('a')), short(r.rows('c')), r)
    r = Run('off', GO + ['look a'] + sw + ['look b'] + sw + ['look c'] + sw + sw + ['look d'], book, scroll=1)
    check('1 switching off shows the page at the view\'s top', (first(r.rows('b')) or [None])[0] == 1, 1, short(r.rows('b')), r)
    check('1 off and on again without a move: the same place, to the px', r.rows('c') == r.rows('a') == cut(all_, AT), AT, (top_of(r, 'a', all_), top_of(r, 'c', all_)), r)
    check('1 ... twice', r.rows('d') == cut(all_, AT), AT, top_of(r, 'd', all_), r)
    # An old fraction must not stick to another page.
    r = Run('stale', GO + sw + ['tap 900 700', 'wait 900', 'look b'] + sw + ['look c'], book, scroll=1)
    check('1 off, one page on, on again: that page from its top, not from the old fraction', (first(r.rows('b')) or [None])[0] == 2 and r.rows('c') == cut(all_, 2290),
          2290, (top_of(r, 'c', all_), short(r.rows('c'))), r)
    r = Run('stale2', GO + sw + ['tap 900 700', 'wait 900'] + BACK, book, scroll=1)
    r.put('mnt/us/linux/books.scroll', '')
    q = Run('', ['wait 900', 'look a', 'wait 100'], old=r)
    check('1 ... also over a visit', q.rows('a') == cut(all_, 2290), 2290, (top_of(q, 'a', all_), r.state()), q)
    # For all books, also the ones opened later; and it stays.
    r = Run('all', ['wait 900'] + sw + BACK, book, scroll=0)
    check('1 the switch is kept as /mnt/us/linux/books.scroll', r.scroll_on(), run=r)
    q = Run('', ['wait 900', 'swipe 500 1300 500 800 300', 'wait 1200', 'look a'] + sw + BACK, old=r, args=('/mnt/us/documents/c.epub',))
    check('1 ... for every book', q.rows('a') == cut(strip(40, tag=1), 500), 500, short(q.rows('a')), q)
    check('1 switched off: the file is gone', not q.scroll_on(), run=q)
    # A PDF in Columns mode, in the middle of a page.
    r = Run('pdf-cols', ['wait 900', 'tap 900 700', 'wait 900'] + press('scroll', 'pdf') + ['look a'] + press('scroll', 'pdf') + ['look b'],
            {'b.pdf': {'pages': 12, 'reflow': 0, 'sizes': [[612, 1500]], 'boxes': [[60, 70, 552, 1400]]}},
            {PDF: state_of(5, 12, mode=1, path=PDF)}, 0, args=(PDF,))
    s = r.state(PDF)
    check('1 PDF in Columns mode, part 2 of page 5: switching on and off stays on page 5', s.get('page') == 5 and s.get('mode') == 1 and
          any(isinstance(t, tuple) and t[2] == 5 for t in r.rows('a') or []), 5, (s, short(r.rows('a'))), r)


def t5_letter_size():
    """The place in the book (pages read / all pages) stays when the letters grow or shrink."""
    def pages(n, em):
        return max(1, round(n * (em / 30) ** 2))

    def one(c):
        mode, page, frac, presses = c
        n, em = 60, 30
        s = ['wait 900']
        for i, p in enumerate(presses):
            s += press(p) + [f'look a{i}']
        return c, Run(f'em{mode}-{page}-{len(presses)}{presses[0][0]}', s + BACK, {'b.epub': {'pages': 60, 'content': (1350, 1100)}}, state_of(page, n, (page,), em, scroll=frac if mode else None), mode)
    cases = [(1, 30, .5, ['larger']), (1, 30, .5, ['smaller']), (1, 59, 0.0, ['larger']), (1, 0, .9, ['larger', 'larger']), (1, 30, .5, ['larger', 'smaller'] * 4),
             (1, 47, .25, ['larger'] * 4 + ['smaller'] * 7 + ['larger'] * 3), (0, 30, 0, ['larger']), (0, 30, 0, ['smaller', 'larger'] * 4), (0, 59, 0, ['smaller', 'larger'])]
    for (mode, page, frac, presses), r in pmap(one, cases):
        s = r.state()
        ems = [20, 24, 27, 30, 34, 38, 44, 52]
        k = 3
        for p in presses:
            k = max(0, min(7, k + (1 if p == 'larger' else -1)))
        n2 = pages(60, ems[k])
        want, got = (page + frac) / 60 * n2, place(s)
        # Clamped to the end of the book: the last view.
        ok = abs(got - min(want, n2 - 1 + frac)) <= (1.0 if len(presses) == 1 else 1.5)
        check(f'1 scroll {"on" if mode else "off"}, place {page + frac} of 60, {" ".join(presses)}: the same part of the book', s.get('pages') == n2 and s.get('em') == ems[k] and ok,
              f'{want:.2f} of {n2}', s, r)
        v = r.rows(f'a{len(presses) - 1}')
        check('1 ... and the screen shows pages of the new size only', v and all(t[1] == k for t in v if isinstance(t, tuple)) and any(isinstance(t, tuple) for t in v), f'size {k}', short(v), r)


def t5_bookmarks_and_sizes():
    """Bookmarks keep their place in the book when the letters change: after growing and shrinking again, on the old pages or next to them."""
    marks = (10, 25, 50)
    for mode in (0, 1):
        for times in (1, 6):
            s = ['wait 900'] + (press('larger') + press('smaller')) * times
            r = Run(f'markem{mode}-{times}', s + BACK, {'b.epub': {'pages': 60}}, state_of(30, 60, marks), mode)
            got = r.state()['marks']
            check(f'1 scroll {"on" if mode else "off"}: letters larger and smaller {times} times: every bookmark within one page of its place', len(got) == 3 and
                  all(abs(a - b) <= 1 for a, b in zip(sorted(got), marks)), marks, got, r)


def t5_page_count_changed():
    """The state file says another number of pages than the renderer (Inkwell's own Books lays out for a higher screen)."""
    for n_old, n_new, page, frac, mode in ((100, 200, 50, .5, 1), (200, 97, 120, .9, 1), (100, 103, 99, .99, 1), (100, 103, 40, None, 1), (100, 50, 99, None, 0)):
        r = Run(f'cnt{n_old}-{n_new}-{page}-{mode}', ['wait 1200', 'look a'] + WAYS['alpine'][0], {'b.epub': {'pages': n_new}}, state_of(page, n_old, scroll=frac), mode)
        want = (page + (frac or 0)) / n_old * n_new
        got = place(r.state())
        check(f'1 {n_old} pages became {n_new} (scroll {"on" if mode else "off"}): place {page + (frac or 0)} becomes about {want:.1f}', abs(got - want) <= 1.0 or got >= n_new - 1.01 and want > n_new - 2,
              round(want, 2), r.state(), r)
    # Odd lines that another program or a broken card could leave.
    for i, f in enumerate(('1.0', '5', '-0.5', 'nan', 'inf', 'x', '', '0.99999', '1e-9')):
        r = Run(f'odd{i}', ['wait 1200', 'look a', 'swipe 500 900 500 800 200', 'wait 1200'] + WAYS['alpine'][0], None, state_of(10, 40, scroll=f), 1)
        s = r.state()
        check(f'1 a state file with "scroll {f}": opens at page 10 (or at its end)', r.clean and r.exit == 0 and 10 <= place(s) <= 11.2 and first(r.rows('a')) and first(r.rows('a'))[0] in (10, 11),
              'about 10', (s, short(r.rows('a'))), r)


def t5_jumps():
    """The slider, the contents and the bookmarks in scroll mode."""
    all_ = strip(40, MIXED)
    page_top = {}
    for i, p in enumerate(owners(40, MIXED)):
        page_top.setdefault(p, i)
    book = {'b.epub': {'pages': 40, 'content': MIXED}}
    end = len(all_) - VIEW
    for part in (0, .25, .5, .77, 1):
        p = int(part * 39 + .5)
        r = Run(f'slide{part}', GO + slider(part) + ['look a'] + WAYS['alpine'][0], book, scroll=1)
        got = top_of(r, 'a', all_)
        want = min(end, page_top[p])
        check(f'1 scroll: the slider at {part:.0%} shows page {p} from its top (or the last view)', got == want, want, (got, short(r.rows('a'))), r)
        check('1 ... and that place is saved', got is not None and abs(place(r.state()) - at_place(all_, got)) < .002, round(at_place(all_, want), 3), r.state(), r)
    r = Run('contents', GO + press('contents') + ['tap 400 664', 'wait 1500', 'look a'], book, scroll=1)
    check('1 scroll: the old Contents button opens no list and the place stays', top_of(r, 'a', all_) == AT, AT, (top_of(r, 'a', all_), short(r.rows('a'))), r)
    r = Run('contents-back', GO + press('contents') + ['tap 536 700', 'wait 1200', 'look a'], book, scroll=1)
    check('1 scroll: closing the menu after the old Contents button leaves the same rows',
          r.rows('a') == cut(all_, AT), AT, (top_of(r, 'a', all_), short(r.rows('a'))), r)
    r = Run('marks-back', GO + press('marks') + ['tap 68 123', 'wait 1500', 'look a'], book, state_of(0, 40, (20,)), scroll=1)
    check('1 scroll: Back from the bookmarks: the same rows as before', top_of(r, 'a', all_) == AT, AT, (top_of(r, 'a', all_), short(r.rows('a'))), r)
    # A bookmark set in the middle of a page leads back to something that was on the screen then.
    r = Run('mark', GO + ['look a'] + OPEN_MENU + ['tap 987 115', 'wait 900'] + CLOSE_MENU + ['look b'] + slider(1) + press('marks') + ['tap 400 270', 'wait 1500', 'look c'], book, scroll=1)
    seen = {t[2] for t in r.rows('a') or [] if isinstance(t, tuple)}
    check('1 scroll: a bookmark is set on a page on the screen, and setting it moves nothing', len(r.state()['marks']) == 1 and r.state()['marks'][0] in seen and r.rows('a') == r.rows('b'),
          seen, r.state()['marks'], r)
    check('1 scroll: ... and leads back to that page', r.state()['marks'] and top_of(r, 'c', all_) == page_top[r.state()['marks'][0]], run=r)
    r = Run('menu', GO + OPEN_MENU + CLOSE_MENU + ['look a'] + OPEN_MENU + ['swipe 300 1000 500 1000 200', 'wait 900', 'look b'], book, scroll=1)
    check('1 scroll: the menu opens and closes: the same rows', top_of(r, 'a', all_) == AT, AT, top_of(r, 'a', all_), r)


def own_books():
    top = os.path.join(WORK, 'inkwell')
    apps = os.path.join(top, 'apps')
    shutil.copytree(common.APPS, apps, ignore=shutil.ignore_patterns('out', 'build', 'tests', '*.dSYM', 'books.patch'))
    for d in ('desk', 'third_party', 'tools', 'term-small', 'design'):
        os.symlink(os.path.join(common.ROOT, d), os.path.join(top, d))
    p = subprocess.run(['sh', os.path.join(apps, 'build.sh'), 'simapp', 'books'], capture_output=True, text=True)
    exe = os.path.join(apps, 'out/sim-books')
    return exe if p.returncode == 0 and os.path.exists(exe) else None


def t5_inkwells_own_books():
    """State files go to and fro between Inkwell's own Books (a view of 1390 rows, so another number of pages) and ours."""
    exe = own_books()
    if not check('0 Inkwell\'s own Books builds', exe):
        return
    full = {'INK_NO_SHELL': '1'}
    menu_, back = ['tap 536 60', 'wait 900'], ['tap 68 83', 'wait 900']
    n1, n2 = 60, round(60 * 1350 / 1390)
    for mode in (0, 1):
        r = Run(f'own{mode}', ['wait 900'] + ['tap 900 700', 'wait 900'] * 30 + menu_ + ['tap 987 75', 'wait 900'] + back, {'b.epub': {'pages': n1}}, exe=exe, env=full)
        s = r.state()
        if not check('0 Inkwell\'s own Books: page 30 read, one bookmark', s.get('page') == 30 and s['marks'] == [30] and s.get('pages') == n2 and r.exit == 0, (30, n2), s, r):
            return
        q = Run('', ['wait 900', 'look a'] + BACK, old=r, scroll=mode)
        t = q.state()
        check(f'1 a file of Inkwell\'s own Books, scroll {"on" if mode else "off"}: the same part of the book, the bookmark on it', abs(place(t) - 30 / n2 * n1) <= 1 and t['marks'] == [t['page']] and
              t.get('pages') == n1 and t.get('scroll', 0) < .1, f'{30 / n2 * n1:.1f} of {n1}', t, q)
        q = Run('', GO + ['tap 500 1300', 'wait 1200', 'look b'] + BACK if mode else ['wait 900', 'tap 900 700', 'wait 900'] + BACK, old=q)
        t = q.state()
        u = Run('', ['wait 900', 'look a'] + menu_ + back, old=q, exe=exe, env=full)
        v = u.state()
        check(f'1 scroll {"on" if mode else "off"}: our file, read by Inkwell\'s own Books: the same part of the book', abs(v['page'] - t['page'] / n1 * n2) <= 1 and v['pages'] == n2 and v['em'] == 30 and
              len(v['marks']) == 1 and u.clean and u.exit == 0, f"{t['page'] / n1 * n2:.1f} of {n2}", v, u)
        # Inkwell's Books reads on and writes the file without our line: no old fraction may come back.
        u = Run('', ['wait 900', 'tap 900 700', 'wait 900', 'tap 900 700', 'wait 900'] + menu_ + back, old=u, exe=exe, env=full)
        v = u.state()
        q = Run('', ['wait 1200', 'look a', 'wait 200'], old=u, scroll=1)
        f = first(q.rows('a'))
        check('1 after two pages in Inkwell\'s own Books ours opens there', f and abs(f[0] + f[1] / 1350 - v['page'] / n2 * n1) <= 1, round(v['page'] / n2 * n1, 2), (f, q.state()), q)


# ---- a renderer that is slow, late, wrong or dead ------------------------------------------------------------------------------------

def hold(*what):
    return lambda r: r.put('gate', ' '.join(what))


def go_on(r):
    """Lets the answers come, and waits until the renderer has written the ones it owes."""
    r.put('gate', None)
    n, t = -1, time.time()
    while time.time() - t < 3:
        time.sleep(.08)
        m = len(r.log())
        if m == n:
            return
        n = m


def later(ms):
    """Lets the answers come after this real time, while the app goes on."""
    return lambda r: threading.Timer(ms / 1000, r.put, ('gate', None)).start()


def t6_late_page():
    """A page that comes late changes what stands on the screen only where it was white: nothing moves."""
    content = [1350] * 40
    content[9], content[11] = 300, 500  # not as high as a page is thought to be before it has come
    book = {'b.epub': {'pages': 40, 'content': content}}
    all_ = strip(40, content)
    t10 = all_.index((0, 3, 10, 0))
    for name, gate, drag, anchor in (('the page before, a part of it', 'render:9', 400, 'top'), ('the page before, as high as the view', 'render:9', 1000, 'top'),
                                     ('the page after', 'render:11', -900, 'below')):
        s = ['wait 900', 'look a', f'swipe 500 {300 if drag > 0 else 1300} 500 {(300 if drag > 0 else 1300) + drag} 300', 'wait 1500', 'look b', go_on, 'wait 1500', 'look c', 'wait 1500', 'look d']
        r = Run('late-' + re.sub(r'\W', '', name), [hold(gate)] + s + WAYS['alpine'][0], book, state_of(10, 40), 1)
        before, after = r.rows('b') or [], r.rows('d') or []
        rows10 = [(i, t) for i, t in enumerate(before) if isinstance(t, tuple) and t[2] == 10]
        moved = [(i, t, after[i]) for i, t in rows10 if after[i] != t]
        check(f'1 scroll, {name} is late: page 10 stands at the finger\'s place meanwhile', bool(rows10) and rows10[0][0] - rows10[0][1][3] == drag, drag, short(before), r)
        check(f'1 scroll, {name} is late: when it comes, the rows of page 10 stay where they are', rows10 and not moved, 'no row moves', f'{short(before)} -> {short(after)}', r)
        check(f'1 scroll, {name} is late: then everything is drawn', where(all_, after) is not None, 'a piece of the strip', short(after), r)
        check(f'1 scroll, {name} is late: the place is that of the screen', where(all_, after) is not None and abs(place(r.state()) - at_place(all_, where(all_, after))) < .002,
              at_place(all_, where(all_, after)), r.state(), r)
    # It comes while the finger is down.
    s = ['wait 900', 'down 500 300', 'wait 40', 'move 500 700', 'wait 450', 'look b', go_on, 'wait 450', 'look c', 'move 500 750', 'wait 450', 'look d', 'up', 'wait 1500', 'look e']
    r = Run('late-held', [hold('render:9')] + s, book, state_of(10, 40), 1)
    for shot, want in (('b', 400), ('c', 400), ('d', 450), ('e', 450)):
        v = r.rows(shot) or []
        i = next((i for i, t in enumerate(v) if t == (0, 3, 10, 0)), None)
        check(f'1 scroll: the page before comes while the finger is down: page 10 stays under the finger (picture {shot})', i == want, want, (i, short(v)), r)


def t6_old_answer():
    """An answer that belongs to an older question is never shown as the new page, nor taken for another answer."""
    book = {'a.epub': {'pages': 40, 'tag': 1, 'content': (1350, 800)}, 'b.epub': {'pages': 40, 'content': (1350, 1000)}}
    all_ = strip(40, (1350, 1000))

    def clean_view(v, page=None, em=3, tag=0):
        t = [x for x in v or [] if isinstance(x, tuple)]
        return bool(t) and all(x[0] == tag and x[1] == em for x in t) and (page is None or t[0][2] == page)
    far = ['wait 900', hold('render'), 'swipe 500 1300 500 100 300', 'wait 900', 'swipe 500 1300 500 100 300', 'wait 900']  # page 2 or 3 has been asked for
    def one(ms):
        r = Run(f'old-slider{ms}', far + [later(ms)] + slider(.5) + ['look a', 'wait 3000', 'look b'] + WAYS['alpine'][0], book, state_of(1, 40), 1)
        check(f'1 scroll: the slider jumps while an older page is still to come ({ms} ms): the right page', where(all_, r.rows('b')) == all_.index((0, 3, 20, 0)), 'page 20', short(r.rows('b')), r)
        check('1 ... in between white or right, never the old page', all(t[2] in (19, 20, 21) for t in r.rows('a') or [] if isinstance(t, tuple)), 'page 20', short(r.rows('a')), r)
        check('1 ... and the place is saved', r.state()['page'] == 20 and r.exit == 0, 20, r.state(), r)
        r = Run(f'old-size{ms}', far + [later(ms)] + press('larger') + ['look a', 'wait 3000', 'look b'] + WAYS['alpine'][0], book, state_of(1, 40), 1)
        check(f'1 scroll: the letters change while an older page is still to come ({ms} ms): pages of the new size only', clean_view(r.rows('b'), em=4) and
              all(t[1] == 4 for t in r.rows('a') or [] if isinstance(t, tuple)), 'size 4', (short(r.rows('a')), short(r.rows('b'))), r)
        check('1 ... and the number of pages is the new one', r.state()['pages'] == 51 and r.state()['em'] == 34, 51, r.state(), r)
        r = Run(f'old-off{ms}', far + [later(ms)] + press('scroll') + ['tap 900 700', 'wait 2000', 'look b'] + WAYS['alpine'][0], book, state_of(10, 40), 1)
        v = r.rows('b')
        check(f'1 scroll: switched off while an older page is still to come ({ms} ms), one page on: the page of the footer', clean_view(v, r.state()['page']) and r.state()['page'] in (12, 13), r.state()['page'], short(v), r)
        # Back to the library, another book.
        r = Run(f'old-book{ms}', ['wait 900', 'tap 400 270'] + far + [later(ms)] + BACK + ['tap 400 488', 'wait 3000', 'look b', 'swipe 500 1300 500 900 300', 'wait 1500', 'look c'] +
                WAYS['alpine'][0], book, {}, 1, args=())
        v = r.rows('c')
        check(f'1 scroll: another book opened while a page of the first is still to come ({ms} ms): its own pages only', clean_view(r.rows('b'), 0) and v == cut(all_, 400),
              'b.epub at 400', (short(r.rows('b')), short(v)), r)
        s = r.state('/mnt/us/documents/a.epub')
        check('1 ... both books keep their own place and page count', r.state().get('pages') == 40 and r.state()['page'] == 0 and s.get('page', 0) >= 1 and s.get('pages') == 40, 'a: page 1 or more, b: page 0',
              (s, r.state()), r)
        r = Run(f'old-lists{ms}', far + [later(ms)] + press('contents') + ['wait 1500', 'tap 400 664', 'wait 3000', 'look b'], book, state_of(1, 40), 1)
        ctrl = Run(f'old-lists-ctl{ms}', far + [later(ms)] + ['wait 3000', 'look b'], book, state_of(1, 40), 1)
        got, want = where(all_, r.rows('b')), where(all_, ctrl.rows('b'))
        check(f'1 scroll: the old Contents button asks for no chapter while a page is still to come ({ms} ms): the place matches the same run without it',
              r.clean and ctrl.clean and got is not None and got == want and got != all_.index((0, 3, 20, 0)), (want, 'not page 20'),
              (got, short(r.rows('b'))), r)
        r = Run(f'old-marks{ms}', far + [later(ms)] + press('marks') + ['wait 1500', 'look m', 'tap 400 270', 'wait 3000', 'look b'], book, state_of(1, 40, (30,)), 1)
        check(f'1 scroll: the bookmarks while a page is still to come ({ms} ms): page 30', where(all_, r.rows('b')) == all_.index((0, 3, 30, 0)), 'page 30', short(r.rows('b')), r)
    pmap(one, (30, 300, 1500))


def t6_slow():
    """A renderer that needs 0.3 s for each page: the finger is never behind, and in the end all is drawn."""
    all_ = strip(40, MIXED)
    s = ['wait 900'] + ['swipe 500 1300 500 200 200', 'wait 300'] * 6 + ['look a', 'wait 8000', 'look b', 'wait 2000', 'look c']
    r = Run('slow', s + WAYS['alpine'][0], {'b.epub': {'pages': 40, 'content': MIXED}}, scroll=1, live={'delay': {'render': .3}})
    v = r.rows('c')
    check('1 scroll, slow renderer: after six fast drags and a rest every row is there', where(all_, v) is not None and r.clean, 'a piece of the strip', short(v), r)
    check('1 scroll, slow renderer: ... and the rest is a rest (the same picture)', r.rows('b') == v, short(r.rows('b')), short(v), r)
    check('1 scroll, slow renderer: the place is that of the screen', where(all_, v) is not None and abs(place(r.state()) - at_place(all_, where(all_, v))) < .002,
          at_place(all_, where(all_, v)), r.state(), r)
    # The finger leads: during a drag over pages that are not there the known ones follow exactly.
    r = Run('slow-drag', [hold('render:12', 'render:8'), 'wait 900', 'down 500 900', 'wait 50', 'move 500 1300', 'wait 450', 'look a', 'move 500 300', 'wait 450', 'look b', 'up', 'wait 200', go_on, 'wait 900',
                          'look c'], None, state_of(10, 40), 1)
    full = strip(40)
    t = 10 * 1350
    check('1 scroll: pages that are not there do not stop the finger', fits(full, t - 400, r.rows('a')) and fits(full, t + 600, r.rows('b')) and r.rows('c') == cut(full, t + 600), (t - 400, t + 600),
          [short(r.rows(k)) for k in 'abc'], r)


def t6_errors():
    """Pages that cannot be drawn, a renderer that dies: the place stays, the app goes on and can be left."""
    full = strip(40)
    for mode in (1, 0):
        on = ['tap 500 1300', 'wait 1500'] if mode else ['tap 900 700', 'wait 1500']
        name = f'scroll {"on" if mode else "off"}'
        r = Run(f'err{mode}', ['wait 900'] + on * 3 + ['look a', 'wait 20000', 'look b'] + on * 3 + ['look c'] + WAYS['alpine'][0], None, state_of(10, 40), mode, live={'err': ['render:12']})
        f = first(r.rows('c'))
        check(f'1 {name}: page 12 cannot be drawn: the pages behind it can be read', f and f[0] >= 14 and r.clean and r.exit == 0, 'page 14 or more', (f, r.exit, r.err[-200:]), r)
        asked = len(r.log('<- render\t12\t'))
        check(f'1 {name}: ... and it is not asked for again and again', asked <= 12, 'a few times', asked, r)
        for how, live in (('once', {'die': ['render:12']}), ('at every page 12', {'die': ['render:12']}), ('at every command after the opening', {'die_after': 1})):
            once = [lambda q: q.put('live.json', None)] if how == 'once' else []
            s = ['wait 900'] + on * 3 + ['wait 3000', 'look a'] + once + ['wait 20000'] + on + ['wait 3000', 'look b']
            r = Run(f'die{mode}-{how[:7]}'.replace(' ', ''), s + OPEN_MENU + ['look m'] + CLOSE_MENU + WAYS['alpine'][0], None, state_of(10, 40, (3, 30)), mode, live=live, timeout=40)
            st, starts = r.state(), len(r.log('start'))
            check(f'1 {name}: the renderer dies {how}: the app can still be used and left', r.exit == 0 and r.clean and menu(r.shots.get('m')), 'the menu opens, exit 0', (r.exit, r.err[-200:], r.out[-2:]), r)
            check(f'1 {name}: ... the place is kept (near page 10 to 14), the bookmarks too', 10 <= st.get('page', -1) <= 15 and st.get('pages') == 40 and st['marks'] == [3, 30], '10..15 of 40', st, r)
            check(f'1 {name}: ... and the renderer is not started over and over', starts <= 25, 'a few times', starts, r)
            q = Run('', ['wait 1200', 'look a', 'wait 200'], old=r)
            check(f'1 {name}: ... the next visit opens at that place', (first(q.rows('a')) or [None])[0] in (st.get('page'), st.get('page', -9) + 1), st.get('page'), short(q.rows('a')), q)

    # A book that does not open this time (renderer missing, dead at once, or it says no): its place must survive.
    start = state_of(20, 40, (3, 30), scroll=0.25)
    for mode in (0, 1):
        for name, live, gone in (('says no', {'err': ['open']}, False), ('dies at the opening', {'die': ['open']}, False), ('is missing', None, True)):
            for args in ((BOOK,), ()):
                r = Run(f'noopen{mode}-{name.replace(" ", "")}-{len(args)}', [], None, start, mode, live=live, args=args)
                if gone:
                    os.remove(r.at('bin/mutool'))
                r = Run('', ['wait 900', 'tap 400 270', 'wait 6000'] + WAYS['alpine'][0], old=r, live=live, args=args, state=start)
                s = r.state()
                check(f'1 the renderer {name} ({"library" if not args else "one file"}, scroll {"on" if mode else "off"}): the saved place and the bookmarks stay',
                      (s.get('page'), s.get('pages'), s['marks']) == (20, 40, [3, 30]) and r.clean and r.code >= 0, (20, 40, [3, 30]), (s, r.code), r)


def t7_full_disk():
    """The card is full: the old state file stays whole."""
    import resource
    start = state_of(20, 40, (3, 30), scroll=0.25)
    for mode in (0, 1):
        r = Run(f'full{mode}', [], None, start, mode)
        old = signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        try:  # the limit goes to the app through a small shell (no other file of this suite may feel it)
            sh = r.at('limited')
            with open(sh, 'w') as f:
                f.write(f'#!{sys.executable}\nimport os, resource, signal, sys\nsignal.signal(signal.SIGXFSZ, signal.SIG_IGN)\n'
                        f'resource.setrlimit(resource.RLIMIT_FSIZE, (40, resource.RLIM_INFINITY))\nos.execv({APP!r}, [{APP!r}] + sys.argv[1:])\n')
            os.chmod(sh, 0o755)
            r = Run('', ['wait 900', 'swipe 500 1300 500 900 300' if mode else 'tap 900 700', 'wait 1500'] + WAYS['alpine'][0], old=r, exe=sh, state=start)
        finally:
            signal.signal(signal.SIGXFSZ, old)
        text = r.state_text()
        check(f'0 scroll {"on" if mode else "off"}, no room on the card: the old state file is whole', text == start and r.exit == 0, start, (text, r.exit), r)
        left = [n for n in os.listdir(r.at('mnt/us/linux/reader')) if n != NAMES[BOOK]]
        check('0 ... and no half file is left', not left, 'none', left, r)


def session(rnd, n, content, all_, sleeps, calm, top):
    """Random steps. Returns (script lines, [(picture, place in the strip)], place at the end)."""
    end, s, want = max(0, len(all_) - VIEW), ['wait 2500' if calm else 'wait 900'], []
    for i in range(rnd.randint(6, 12)):
        what = rnd.random()
        if what < .6:
            y0, y1 = rnd.randint(195, 1375), rnd.randint(60, 1440)
            if abs(y1 - y0) < 24:
                continue
            s += [f'swipe 500 {y0} 500 {y1} {rnd.randint(60, 900)}', f'wait {1500 if calm else rnd.choice((0, 300, 1500))}']
            top = max(0, min(end, top + y0 - y1))
        elif what < .7:
            y = rnd.choice((1300, 250, 1440))
            s += ['wait 300', f'tap 500 {y}', f'wait {1500 if calm else 300}']
            top = max(0, min(end, top + {1300: 1270, 250: -1270, 1440: 0}[y]))
        elif what < .76:
            if sleeps:
                s += ['wait 900', 'wake 500', 'power', 'wait 4000']
        elif what < .82:
            s += ['wait 900'] + OPEN_MENU + CLOSE_MENU
        elif what < .86:
            s += ['wait 900'] + press('scroll') + press('scroll')
        elif what < .9:
            s += ['wait 900', 'swipe 900 20 900 320 300', 'wait 900', 'tap 500 1200', 'wait 1500']
        else:
            p = rnd.randrange(n)
            s += ['wait 900'] + slider(p / (n - 1)) + ['wait 1500']
            top = min(end, next(i for i, v in enumerate(all_) if isinstance(v, tuple) and v[2] == p))
        if rnd.random() < .5:
            s += ['wait 2500', f'look a{i}']
            want.append((f'a{i}', top))
    return s + ['wait 2500', 'look end'], want + [('end', top)], top


def random_sessions(k, sleeps, calm):
    rnd = random.Random(SEED + k)
    n = rnd.choice((6, 15, 40))
    content = [rnd.choice((1350, 1350, 1349, 1311, 1310, 1200, 900, 640, 400)) for _ in range(n)]
    all_, r, bad = strip(n, content), None, []
    live = {'delay': {'render': rnd.choice((0, 0, .01, .04))}}
    top = 0
    for visit in range(3):
        s, want, top = session(rnd, n, content, all_, sleeps, calm, top)
        way = rnd.choice(list(WAYS))
        r = Run(f'rnd{k}-{int(sleeps)}{int(calm)}', s + WAYS[way][0], {'b.epub': {'pages': n, 'content': content}} if visit == 0 else None, scroll=1 if visit == 0 else None, old=r, live=live)
        if r.exit != WAYS[way][1] or not r.clean:
            bad.append(f'visit {visit}: exit {r.exit} by {way} {r.err[-200:]}')
        wrong = [(shot, t) for shot, t in want if r.rows(shot) != cut(all_, t)]
        if wrong:
            shot, t = wrong[0]
            bad.append(f'visit {visit}, picture {shot}: at {where(all_, r.rows(shot))}, expected {t}: {short(r.rows(shot))}')
            break
        if abs(place(r.state()) - at_place(all_, top)) > .002:
            bad.append(f'visit {visit}: saved {place(r.state())}, expected {at_place(all_, top):.4f}')
            break
    return k, bad, r


def t8_random():
    """Random sessions of three visits against a model of the strip, with a renderer of random speed."""
    for sleeps, calm, name in ((False, True, 'calm, no sleep'), (False, False, 'in a hurry, no sleep'), (True, True, 'calm, with sleeps')):
        for k, bad, r in pmap(lambda k: random_sessions(k, sleeps, calm), range(8)):
            check(f'1 scroll, random sessions {k} ({name}, seed {SEED + k}): always the right rows, the place saved', not bad, 'all right', bad[:2], r)


TESTS = [f for n, f in list(globals().items()) if re.match(r't\d_', n)]


def main():
    k, n, names = common.take_part(sys.argv[1:])
    if not os.path.exists(APP):
        print(f'{APP} is missing: apps/build.sh simapp books')
        return 2
    if discover():
        for i, t in enumerate(TESTS):
            if i % n == k - 1 and (not names or any(t.__name__.startswith(w) for w in names)):
                t0 = time.time()
                try:
                    t()
                except Exception as e:
                    check(f'{t.__name__} ended with {type(e).__name__}: {e} (line {e.__traceback__.tb_next.tb_lineno if e.__traceback__.tb_next else 0})', False)
                if os.environ.get('TIMES'):
                    print(f'  {t.__name__} {time.time() - t0:.1f} s', flush=True)
    if FAILS:
        common.keep_work(WORK)
    print(f'{CHECKS} checks, {len(FAILS)} failed')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
