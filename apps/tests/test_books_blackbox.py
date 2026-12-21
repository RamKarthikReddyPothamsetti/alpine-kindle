#!/usr/bin/env python3
"""Independent black-box tests for what is new in Books: text settings, dictionary, highlights and notes.

Written from CONTRACT.md and the comments/code of upstream-new/, without reading apps/ports/books.patch,
apps/books/*.h or apps/tests/test_books_new.py. Runs SIM_DIR/sim-books (apps/build.sh simapp books) with a
pretend renderer of our own (HELPER below) that also answers the words command used by lookup and highlights.

    python3 apps/tests/test_books_blackbox.py             all tests
    python3 apps/tests/test_books_blackbox.py t2 t5       only tests whose name starts with one of these
    python3 apps/tests/test_books_blackbox.py --part 1/3  a part of them

Prints each failed check with the command that repeats the run, then "N checks, M failed".
Exit code: 0 all passed, 1 some failed, 2 the stand-in is missing. Standard library only.
"""
import json
import os
import random
import re
import shutil
import signal
import struct
import subprocess
import zlib
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import common
from common import SIM_DIR, W, H, BAR

APP = os.path.join(SIM_DIR, 'sim-books')
WORK = common.work_dir('books-blackbox')
SHELL = common.shell_copy(WORK, 'shell')
VIEW = H - BAR - 58      # 1350 rows of the page area
BOOK, PDF = '/mnt/us/documents/b.epub', '/mnt/us/documents/b.pdf'
SEED = int(os.environ.get('SEED') or 20261220)
CHECKS, FAILS = 0, []
LOCK = threading.Lock()


def check(name, ok, expected=None, got=None, run=None):
    global CHECKS
    with LOCK:
        CHECKS += 1
        if not ok:
            msg = name if expected is None and got is None else f'{name}: expected {expected}; got {got}'
            FAILS.append(msg)
            print('FAIL ' + msg + (f'\n     repeat: {run.repeat}' if run else ''), flush=True)
    return bool(ok)


# ---- the page renderer ------------------------------------------------------------------------------------------------

HELPER = r'''#!/usr/bin/env python3
import hashlib, json, os, re, sys, time
root = os.environ.get('SIM_ROOT', '')
path_prefixes = ('/mnt/us', '/tmp', '/usr/local/share', '/etc', '/sys', '/proc', '/run')
def map_path(p):
    if root and p.startswith('/') and not p.startswith(root):
        if any(p == x or p.startswith(x + '/') for x in path_prefixes):
            return root.rstrip('/') + p
    return p
cfg = json.load(open(os.path.join(root, 'helper.json')))
log = open(os.path.join(root, 'helper.log'), 'a')
EMS = [20, 24, 27, 30, 34, 38, 44, 52]
def note(s): log.write('%.4f %s\n' % (time.time(), s)); log.flush()
note('start %d' % os.getpid())
def out(*a):
    s = '\t'.join(str(x) for x in a); note('-> ' + s); print(s, flush=True)
bk = None; em = 30; w = 1072; h = 1350; count = 0; css = ''
def em_idx(e):
    return EMS.index(e) if e in EMS else 3
def per_page():
    if not bk or 'tokens' not in bk:
        return 0
    pp = bk.get('per_page')
    if isinstance(pp, dict):
        return int(pp.get(str(em), pp.get('default', 1)))
    return int(pp or 1)
def style_pages():
    if 'tokens' in bk:
        k = max(1, per_page())
        return max(1, (len(bk['tokens']) + k - 1) // k)
    if not bk.get('reflow', 1):
        return max(1, int(bk.get('pages', 1)))
    base = int(bk.get('pages', 40))
    lf = mf = ff = 1.0
    m = re.search(r'line-height:\s*([0-9.]+)', css)
    if m:
        lf = float(m.group(1)) / 1.2
    if '@page' in css:
        if '1.5em 1em' in css: mf = 0.85
        elif '3em 3.5em' in css: mf = 1.22
    if 'font-family: serif' in css: ff = 1.05
    elif '@font-face' in css or 'inkwell-text' in css: ff = 1.08
    return max(1, round(base * (em / 30.0) ** 2 * lf * mf * ff))
def page_words(page):
    if not bk:
        return []
    if 'wordpages' in bk:
        ws = bk['wordpages'].get(str(page), bk['wordpages'].get('*', []))
        return [list(x) for x in ws]
    if 'tokens' in bk:
        k = max(1, per_page())
        toks = bk['tokens'][page * k:(page + 1) * k]
        outw = []
        for i, t in enumerate(toks):
            line = i // 8
            x0 = 40 + (i % 8) * 122
            y0 = 180 + line * 96
            outw.append([line, x0, y0, x0 + 98, y0 + 52, t])
        return outw
    return [[i // 8, 40 + (i % 8) * 122, 180 + (i // 8) * 96, 40 + (i % 8) * 122 + 98, 180 + (i // 8) * 96 + 52, 'w%d_%d' % (page, i)]
            for i in range(16)]
def code_cells(p, e, tag):
    r = bytearray(b'\xff') * w
    bits = format(tag, '02b') + format(em_idx(e), '03b') + format(p, '012b')
    for i, b in enumerate(bits):
        if b == '1':
            x0 = 20 + i * 24
            r[x0:x0 + 24] = bytes(24)
    return r
def render_page(page, scale, dest):
    if not bk:
        return 'err', 'no book'
    n = style_pages()
    if not 0 <= page < n:
        return 'err', 'no such page'
    if bk.get('reflow', 1):
        pw, ph = max(1, round(w * scale)), max(1, round(h * scale))
        img = bytearray(b'\xff') * (pw * ph)
        # grey band: weight gamma darkens it
        for yy in range(20, 140):
            img[yy * pw + 700:yy * pw + 900] = bytes([180]) * 200
        # code cells for page/em/tag
        row = code_cells(page, em, int(bk.get('tag', 0)))
        s = max(1, int(round(scale)))
        for yy in range(0, 24 * s):
            for x in range(min(pw, 500)):
                img[(20 * s + yy) * pw + x] = 0 if row[x] == 0 else 255
        # style hash marker (so font/spacing/margins change the page picture)
        hv = int(hashlib.sha1((css + '|%d' % em).encode()).hexdigest()[:6], 16)
        x0 = 20 + hv % 600
        for yy in range(94, 112):
            img[yy * pw + x0:x0 + 70] = bytes(70)
        # black dot inside each word box? left white for highlight tint
        with open(dest, 'wb') as o:
            o.write(('P5\n%d %d\n255\n' % (pw, ph)).encode() + bytes(img))
        return 'ok', pw, ph
    sw, sh = bk.get('sizes', [[612, 792]])[page % len(bk.get('sizes', [[612, 792]]))]
    pw, ph = round(sw * scale), round(sh * scale)
    img = bytearray(b'\xff') * (pw * ph)
    with open(dest, 'wb') as o:
        o.write(('P5\n%d %d\n255\n' % (pw, ph)).encode() + bytes(img))
    return 'ok', pw, ph
for line in sys.stdin:
    f = line.rstrip('\r\n').split('\t'); count += 1
    note('<- ' + line.rstrip('\r\n'))
    try:
        if f[0] == 'open':
            bk = cfg.get(os.path.basename(f[1]))
            if not bk:
                out('err', 'cannot open'); continue
            w, h, em = int(f[2]), int(f[3]), int(f[4])
            css = ''
            if len(f) > 5 and f[5]:
                try:
                    with open(map_path(f[5]), 'r', errors='replace') as cf:
                        css = cf.read()
                except OSError:
                    css = ''
            note('css ' + json.dumps(css))
            out('ok', style_pages(), bk.get('reflow', 1), bk.get('title', 'Coded'), bk.get('author', 'Me'))
        elif f[0] == 'layout':
            w, h, em = int(f[1]), int(f[2]), int(f[3])
            out('ok', style_pages())
        elif f[0] == 'bounds':
            if not bk or not 0 <= int(f[1]) < style_pages():
                out('err', 'bad page'); continue
            sw, sh = bk.get('sizes', [[612, 792]])[int(f[1]) % len(bk.get('sizes', [[612, 792]]))]
            out('ok', sw, sh)
        elif f[0] == 'render':
            page, scale = int(f[1]), float(f[2])
            r = render_page(page, scale, f[3])
            out(*r)
            if r[0] == 'ok':
                note('rendered %d %d' % (page, em))
        elif f[0] == 'words':
            page = int(f[1])
            ws = page_words(page)
            for line_no, x0, y0, x1, y1, text in ws:
                note('w %d %d %s' % (page, line_no, text))
                out('w', line_no, '%.1f' % x0, '%.1f' % y0, '%.1f' % x1, '%.1f' % y1, text)
            out('ok')
        elif f[0] == 'text':
            out('ok', (bk.get('title', 'Coded') if bk else 'Coded') + ' page ' + str(int(f[1]) + 1))
        elif f[0] == 'outline':
            if bk:
                n = style_pages()
                for k in range(4):
                    out('o', 0, n * k // 4, 'Chapter %d' % (k + 1))
            out('ok')
        else:
            out('err', 'unknown command')
    except Exception as exc:
        out('err', str(exc))
note('end of input')
'''


# ---- runs --------------------------------------------------------------------------------------------------------------

NAMES = {}        # book path -> state file name
NOTES = {}        # book path -> notes file name


class Run:
    """One session of Books. books: file name -> renderer config. state: text of b.epub's state file before.
    files: relative SIM_ROOT path -> text/bytes before start (None removes). prep(run): more setup before start.
    Script lines as in apps/SPEC.md section 9, plus "look NAME" and callables fn(run)."""
    def __init__(self, name, script, books=None, state=None, scroll=None, old=None, exe=APP, env=None, args=(BOOK,), timeout=60,
                 files=None, prep=None, keep=None):
        self.dir = old.dir if old else os.path.join(WORK, name)
        if not old:
            shutil.rmtree(self.dir, ignore_errors=True)
            for d in ('bin', 'tmp', 'etc', 'run', 'proc', 'sys', 'mnt/us/linux/reader', 'mnt/us/documents',
                      'mnt/us/documents/dictionaries', 'mnt/us/fonts', 'usr/share/fonts/inkwell'):
                os.makedirs(os.path.join(self.dir, d), exist_ok=True)
            with open(self.at('bin/mutool'), 'w') as f:
                f.write(HELPER)
            os.chmod(self.at('bin/mutool'), 0o755)
        if books is not None or not old:
            books = books or {'b.epub': {'pages': 40}}
            for b in books:
                open(self.at('mnt/us/documents/' + b), 'w').close()
            self.put('helper.json', json.dumps(books))
        self.put('live.json', None)
        self.put('gate', None)
        self.put('helper.log', None)
        if state:
            for path, text in (state.items() if isinstance(state, dict) else ((BOOK, state),)):
                nm = NAMES.get(path)
                if nm:
                    self.put('mnt/us/linux/reader/' + nm, text)
        if scroll is not None:
            self.put('mnt/us/linux/books.scroll', '' if scroll else None)
        for path, data in (files or {}).items():
            if data is None:
                p = self.at(path)
                if os.path.exists(p):
                    os.chmod(p, 0o755)
                    os.remove(p)
            else:
                p = self.at(path)
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, 'wb') as f:
                    f.write(data if isinstance(data, bytes) else data.encode())
        if prep:
            prep(self)
        self.shots, lines, pipes = {}, [], []
        for s in script:
            if callable(s) or s.startswith('look '):
                p = self.at(f'pipe{len(pipes)}')
                if os.path.exists(p):
                    os.remove(p)
                os.mkfifo(p)
                pipes.append((p, s))
                lines.append('dump ' + p)
            else:
                lines.append(s)
        e = dict(os.environ, INK_SHELL_DIR=SHELL, SIM_ROOT=self.dir, INK_SHOT_DIR=self.at('tmp'), TZ='Asia/Kolkata')
        e.pop('INK_NO_SHELL', None)
        e.setdefault('INK_BAR_STAYS', '1')  # like apps/tests/run_all.sh: these checks use the standing bar's rows
        e.update(env or {})
        self.repeat = common.repro(exe, list(args), lines, e, self.dir).replace(' | ', f" | SIM_ROOT='{self.dir}' ", 1)
        self.time = time.time()
        p = subprocess.Popen([exe, *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=e)
        self.thread = threading.Thread(target=self.serve, args=(pipes,), daemon=True)
        self.thread.start()
        try:
            out, self.err = p.communicate('\n'.join(lines) + '\n', timeout=timeout)
            self.code = p.returncode
        except subprocess.TimeoutExpired:
            p.kill()
            out, self.err = p.communicate()
            self.code = -99
        self.thread.join(timeout=5)
        self.time = time.time() - self.time
        self.out = out.splitlines()
        self.clean = not re.search(r'AddressSanitizer|runtime error|UndefinedBehaviorSanitizer', self.err) and self.code != -99
        ex = [l for l in self.out if l.startswith('exit ')]
        self.exit = int(ex[-1].split()[1]) if ex else None

    def at(self, p):
        return os.path.join(self.dir, p)

    def put(self, p, text):
        common.put_file(self.at(p), None if text is None else (text if isinstance(text, bytes) else text.encode()))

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

    def log(self, words=''):
        try:
            return [l.split(' ', 1)[1] for l in open(self.at('helper.log')).read().splitlines() if words in l]
        except OSError:
            return []

    def css_log(self):
        out = []
        for l in self.log('css '):
            try:
                out.append(json.loads(l[4:]))
            except Exception:
                out.append('')
        return out

    def state_text(self, path=BOOK):
        d = self.at('mnt/us/linux/reader')
        try:
            names = sorted(os.listdir(d))
        except OSError:
            return ''
        for n in names:
            if not n.endswith('.txt'):
                continue
            try:
                t = open(os.path.join(d, n), errors='replace').read()
            except OSError:
                continue
            if f'path {path}\n' in t:
                NAMES.setdefault(path, n)
                NOTES.setdefault(path, n[:-4] + '.notes')
                return t
        return ''

    def state(self, path=BOOK):
        s = {'marks': []}
        for l in self.state_text(path).splitlines():
            k, _, v = l.partition(' ')
            if k == 'mark':
                try: s['marks'].append(int(v))
                except ValueError: pass
            elif k in ('page', 'pages', 'em', 'mode'):
                try: s[k] = int(v)
                except ValueError: pass
            elif k in ('scroll', 'ppos'):
                try: s[k] = float(v)
                except ValueError: pass
        return s

    def note_file(self, path=BOOK):
        self.state_text(path)
        n = NOTES.get(path)
        return self.at('mnt/us/linux/reader/' + n) if n else None

    def note_text(self, path=BOOK):
        p = self.note_file(path)
        try:
            return open(p, 'rb').read().decode('utf-8', errors='replace')
        except (OSError, TypeError):
            return ''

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
    return (f'path {path}\ntitle Coded\npage {page}\npages {pages}\nem {em}\nmode {mode}\nopened 1797500000\n' +
            ''.join(f'mark {m}\n' for m in marks) + (f'scroll {scroll}\n' if scroll is not None else ''))


def learn_names():
    if BOOK in NAMES and PDF in NAMES:
        return
    r = Run('learn-names', ['wait 150'], {'b.epub': {'pages': 40}}, scroll=0)
    r.state_text(BOOK)
    r2 = Run('learn-names-pdf', ['wait 150'], {'b.pdf': {'pages': 12, 'reflow': 0}}, scroll=0, args=(PDF,))
    r2.state_text(PDF)


# ---- reading the screen (for random sessions) -----------------------------------------------------------------------

def decode_page(d):
    """Page and em index encoded in the helper's top cells (app y 20..44)."""
    if not d:
        return None, None
    y = BAR + 32
    row = d.row(y)
    bits = ''
    for i in range(17):
        x = 20 + i * 24 + 12
        bits += '1' if row[x] < 128 else '0'
    try:
        tag = int(bits[0:2], 2)
        em = int(bits[2:5], 2)
        page = int(bits[5:17], 2)
    except ValueError:
        return None, None
    return page, em


def rows(d):
    """Kept small: the decoded page of the picture."""
    return decode_page(d)


# ---- menus -------------------------------------------------------------------------------------------------------------

OPEN_MENU = ['tap 536 100', 'wait 900']
CLOSE_MENU = ['tap 536 700', 'wait 1200']
AA = (898, 114)
FIND = (800, 114)
BACK_BTN = (68, 115)
# Aa screen rows, new order: Font size, Line spacing, Margins, Font, Weight
ROW_Y = [238, 340, 442, 544, 646]
LESS_X, MORE_X = 580, 922
HL_BTN = (667, 346)
SCROLL_BTN = (906, 346)
HOME_FLICK = ['wait 400', 'swipe 500 1435 500 1100 150', 'wait 1000']
PANEL_OPEN = ['wait 400', 'swipe 900 20 900 320 300', 'wait 900']
QUIT = list(HOME_FLICK)  # no bar in an app: leave by the bottom-edge swipe


def open_aa():
    return OPEN_MENU + [f'tap {AA[0]} {AA[1]}', 'wait 1000']


def tap_setting(row, more=True):
    return [f'tap {MORE_X if more else LESS_X} {ROW_Y[row]}', 'wait 500']


def ack_aa_back():
    return [f'tap {BACK_BTN[0]} {BACK_BTN[1]}', 'wait 1500']


# ---- text settings -----------------------------------------------------------------------------------------------------

def t1a_settings_each_changes_page_and_persists():
    """Each text setting in Aa changes the page and is still there after a restart."""
    rows_ = (('Font', 3, 'font-family: serif'), ('Line spacing', 1, 'line-height: 1.2'),
             ('Margins', 2, 'margin: 3em 3.5em'), ('Weight', 4, None), ('Font size', 0, None))

    def one(c):
        name, row, cssneedle = c
        s = ['wait 600', 'look before'] + open_aa() + tap_setting(row) + \
            ack_aa_back() + ['wait 300', 'look after', 'wait 300'] + QUIT
        r = Run('set-' + name.replace(' ', ''), s, {'b.epub': {'pages': 40}})
        q = Run('', ['wait 800', 'look start', 'wait 300'], old=r)
        return c, r, q

    for (name, row, cssneedle), r, q in pmap(one, rows_):
        d0, d1 = r.shots.get('before'), r.shots.get('after')
        diff = common.pic_diff(d0, d1) if d0 and d1 else 'a picture is missing'
        check(f'1 Aa: changing {name} changes the page picture', diff != '', 'a different picture', diff or 'same picture', r)
        if name == 'Weight':
            # the grey band must be darker; sample a pixel in it (real y 40+50, x 780)
            y = BAR + 50
            v0 = d0.row(y)[780] if d0 else None
            v1 = d1.row(y)[780] if d1 else None
            check('1 Aa: Weight Dark makes grey text pixels darker', v0 is not None and v1 is not None and v1 < v0, f'< {v0}', v1, r)
        elif cssneedle:
            css = r.css_log()
            check(f'1 Aa: {name} reaches the renderer as CSS ({cssneedle})', any(cssneedle in c for c in css), cssneedle, css[-2:], r)
        else:
            check('1 Aa: Font size changes the layout at another em', r.state().get('em') == 34 and r.state().get('pages') != 40,
                  'em 34 and another page count', r.state(), r)
        same = d1 is not None and q.shots.get('start') is not None and common.pic_diff(d1, q.shots.get('start')) == ''
        check(f'1 Aa: {name} is still there after a restart', q.clean and same,
              'the same picture as after the change', common.pic_diff(d1, q.shots.get('start')) if d1 and q.shots.get('start') else 'no picture', q)


# ---- dictionaries -------------------------------------------------------------------------------------------------------

KEYS = {}


def discover_keys():
    if KEYS:
        return
    r = Run('keys-book', ['wait 600'] + OPEN_MENU + [f'tap {FIND[0]} {FIND[1]}', 'wait 900', 'keys', 'wait 100'], {'b.epub': {'pages': 40}})
    for l in r.out:
        m = re.match(r'key (\S+) (\d+) (\d+) (\d+) (\d+)$', l)
        if m:
            a, b, c, d = map(int, m.groups()[1:])
            KEYS[m[1]] = ((a + c) // 2, (b + d) // 2)
    KEYS[' '] = KEYS.get('space')
    KEYS['\n'] = KEYS.get('return')


def typ(s, gap=25):
    return [x for c in s for x in (f'tap {KEYS[c][0]} {KEYS[c][1]}', f'wait {gap}')]


def long_def(word, lines=14):
    return '\n'.join(f'{word} meaning line {i}' for i in range(1, lines + 1))


def make_dict(name, entries, dz=False, chunk_len=1024, types='m'):
    """StarDict files (ifo, idx, dict or dict.dz) under mnt/us/documents/dictionaries/NAME/."""
    idx, dat = b'', b''
    for word, text in entries:
        data = (text.encode('utf-8') if isinstance(text, str) else text) + b'\0'
        idx += word.encode('utf-8') + b'\0' + struct.pack('>II', len(dat), len(data))
        dat += data
    ifo = ("StarDict's dict ifo file\nversion=2.4.2\nwordcount=%d\nidxfilesize=%d\nbookname=%s\nsametypesequence=%s\n"
           % (len(entries), len(idx), name, types)).encode()
    base = f'mnt/us/documents/dictionaries/{name}/{name}'
    files = {base + '.ifo': ifo, base + '.idx': idx}
    if not dz:
        files[base + '.dict'] = dat
    else:
        chunks = [dat[i:i + chunk_len] for i in range(0, len(dat), chunk_len)] or [b'']
        packed, sizes = [], []
        for ch in chunks:
            co = zlib.compressobj(6, zlib.DEFLATED, -15)
            p = co.compress(ch) + co.flush(zlib.Z_FULL_FLUSH)
            packed.append(p)
            sizes.append(len(p))
        extra = struct.pack('<HHH', 1, chunk_len, len(chunks)) + b''.join(struct.pack('<H', s) for s in sizes)
        sub = b'RA' + struct.pack('<H', len(extra)) + extra
        header = bytes([0x1f, 0x8b, 8, 4]) + struct.pack('<I', 0) + bytes([0, 3]) + struct.pack('<H', len(sub)) + sub
        files[base + '.dict.dz'] = header + b''.join(packed) + struct.pack('<II', zlib.crc32(dat) & 0xffffffff, len(dat) & 0xffffffff)
    return files


def diff_rect(a, b, x0, y0, x1, y1):
    """Number of dots that differ inside a rectangle of two pictures."""
    if not a or not b:
        return -1
    n = 0
    for y in range(y0, y1):
        ra, rb = a.row(y), b.row(y)
        for x in range(x0, x1):
            if ra[x] != rb[x]:
                n += 1
    return n


def has_card(d):
    """A card is on the screen: a long dark horizontal border across the page area."""
    if not d:
        return False
    for y in range(BAR + 20, H - 70):
        row = d.row(y)
        if row.count(b'\x00') + sum(1 for v in row if v < 80) >= 760:
            return True
    return False


def has_more_button(d, at_top):
    """The card's right-hand button (More or Download): dark outline/text in its rectangle."""
    if not d:
        return False
    yc = 226 if at_top else 921
    n = 0
    for y in range(yc - 48, yc + 48):
        row = d.row(y)
        n += sum(1 for x in range(770, 1030) if row[x] < 100)
    return n > 180


def hold_at(x, y, ms=650, card_at_top=None):
    """Script that holds (x, y) real for ms, lifts, and dumps the card (or page) as 'card'."""
    s = ['wait 600', f'down {x} {y}', f'wait {ms}', 'up', 'wait 700', 'look card', 'wait 200']
    if card_at_top is not None:
        close = (500, 1000) if card_at_top else (500, 300)
        s += [f'tap {close[0]} {close[1]}', 'wait 600', 'look closed', 'wait 150']
    s += QUIT
    return s


def t2a_hold_less_and_more():
    files = make_dict('One', [('hello', long_def('hello'))])
    books = {'b.epub': {'pages': 40, 'wordpages': {'*': [[0, 200, 300, 320, 350, 'hello']]}}}
    base = state_of(5, 40, scroll=0)
    r1 = Run('hold-less', ['wait 600', 'down 260 365', 'wait 400', 'look pre', 'wait 20', 'up', 'wait 700', 'look card', 'wait 150'] + QUIT,
             books, base, 0, files=files)
    check('2 a hold of 0.4 s: no dictionary card', r1.clean and not has_card(r1.shots.get('card')), 'the page, no card',
          (r1.clean, has_card(r1.shots.get('card'))), r1)
    check('2 a hold of 0.4 s: it counts as a tap (page back)', r1.state().get('page') == 4, 4, r1.state(), r1)
    r0 = Run('press', ['wait 600', 'down 260 365', 'wait 220', 'up', 'wait 700', 'look card', 'wait 150'] + QUIT, books, base, 0, files=files)
    check('2 a press of 0.22 s: the words of the page are not asked for (they are from 0.3 s on, so the hold is instant)', not r0.log('<- words'), 'no words command', r0.log('<- words')[:2], r0)
    r2 = Run('hold-more', hold_at(260, 365, 650, card_at_top=False), books, base, 0, files=files)
    d = r2.shots.get('card')
    check('2 a hold of 0.65 s: the dictionary card opens on the word', r2.clean and has_card(d) and has_more_button(d, False),
          'a card with its entry', (has_card(d), has_more_button(d, False)), r2)
    check('2 a hold of 0.65 s: the page does not turn', r2.state().get('page') == 5, 5, r2.state(), r2)
    check('2 a lift beside the card closes it', r2.clean and not has_card(r2.shots.get('closed')), 'the page', has_card(r2.shots.get('closed')), r2)


def t2b_words_at_line_ends_hyphens_quotes_umlauts_edges():
    cases = []

    def add(name, words, entry_word, word, tx, ty, at_top=False):
        cases.append((name, words, entry_word, tx, ty, at_top))

    add('line end', [[0, 900, 300, 1040, 350, 'lantern']], 'lantern', 'lantern', 990, 365)
    add('hyphenated across lines, first half', [[0, 500, 300, 620, 350, 'inter-'], [1, 100, 420, 220, 470, 'national']],
        'international', 'international', 560, 365)
    add('hyphenated across lines, second half', [[0, 500, 300, 620, 350, 'inter-'], [1, 100, 420, 220, 470, 'national']],
        'international', 'international', 160, 485)
    add('unicode hyphen across lines', [[0, 500, 300, 620, 350, 'sec\u2010'], [1, 100, 420, 240, 470, 'tional']],
        'sectional', 'sectional', 560, 365)
    add('soft hyphen across lines', [[0, 500, 300, 620, 350, 'na\u00ad'], [1, 100, 420, 220, 470, 'tional']],
        'national', 'national', 560, 365)
    add('hyphen inside a word', [[0, 200, 300, 420, 350, 'well-known']], 'well-known', 'well-known', 310, 365)
    add('curly double quotes', [[0, 200, 300, 340, 350, '\u201chello\u201d']], 'hello', 'hello', 270, 365)
    add('curly single quotes and comma', [[0, 200, 300, 340, 350, '\u2018world,\u2019']], 'world', 'world', 270, 365)
    add('straight quotes and punctuation', [[0, 200, 300, 360, 350, '"(quoted)!"']], 'quoted', 'quoted', 280, 365)
    add('curly apostrophe inside', [[0, 200, 300, 340, 350, 'o\u2019clock']], "o'clock", "o'clock", 270, 365)
    add('umlaut with comma', [[0, 200, 300, 320, 350, '\u00fcber,']], '\u00fcber', '\u00fcber', 260, 365)
    add('umlaut in curly quotes', [[0, 200, 300, 340, 350, '\u201csch\u00f6n\u201d']], 'sch\u00f6n', 'sch\u00f6n', 270, 365)
    add('left page edge', [[0, 0, 300, 80, 350, 'edgeleft']], 'edgeleft', 'edgeleft', 6, 365)
    add('right page edge', [[0, 992, 300, 1072, 350, 'edgeright']], 'edgeright', 'edgeright', 1064, 365)
    add('top page edge', [[0, 300, 0, 420, 50, 'edgetop']], 'edgetop', 'edgetop', 360, 65)
    add('bottom page edge', [[0, 300, 1300, 420, 1350, 'edgebottom']], 'edgebottom', 'edgebottom', 360, 1365, at_top=True)

    def one(c):
        name, words, entry, tx, ty, at_top = c
        files = make_dict('D', [(entry, long_def(entry))])
        books = {'b.epub': {'pages': 40, 'wordpages': {'*': words}}}
        r = Run('word-' + re.sub(r'\W+', '_', name), hold_at(tx, ty, 650, card_at_top=at_top), books, files=files)
        return c, r

    for (name, words, entry, tx, ty, at_top), r in pmap(one, cases):
        d = r.shots.get('card')
        check(f'2 a word {name}: its entry is found', r.clean and has_card(d) and has_more_button(d, at_top),
              'the entry card', (r.clean, has_card(d), has_more_button(d, at_top), r.note_text()), r)
        check(f'2 a word {name}: the card closes again', not has_card(r.shots.get('closed')), 'the page', has_card(r.shots.get('closed')), r)


def t2c_dictionary_files_and_errors():
    books = {'b.epub': {'pages': 40, 'wordpages': {'*': [[0, 200, 300, 320, 350, 'hello']]}}}
    ok = make_dict('Alpha', [('hello', long_def('hello'))])

    def card_of(name, files, timeout=60):
        r = Run('dict-' + name, hold_at(260, 365, 650, card_at_top=False), books, files=files, timeout=timeout)
        return r, r.shots.get('card')

    # plain .dict
    r, d = card_of('dict', make_dict('Alpha', [('hello', long_def('hello'))]))
    check('2 .dict: the word is found', r.clean and has_card(d) and has_more_button(d, False), 'entry card',
          (has_card(d), has_more_button(d, False)), r)
    d_plain = d
    # .dict.dz
    r, d = card_of('dictdz', make_dict('Alpha', [('hello', long_def('hello'))], dz=True, chunk_len=64), 30)
    check('2 .dict.dz (dictzip): the word is found', r.clean and has_card(d) and has_more_button(d, False), 'entry card',
          (has_card(d), has_more_button(d, False), r.err[-120:]), r)
    check('2 .dict and .dict.dz show the same entry', d_plain and d and common.pic_diff(d_plain, d) == '', 'same picture',
          common.pic_diff(d_plain, d) if d and d_plain else 'no picture', r)
    # broken ifo alone: skipped, card says no dictionaries
    f = make_dict('Broken', [('hello', long_def('hello'))])
    f['mnt/us/documents/dictionaries/Broken/Broken.ifo'] = b'not a stardict ifo\n'
    r, d = card_of('badifo', f)
    check('2 a broken .ifo: the app does not crash, a card still opens', r.clean and has_card(d), 'no crash and card', (r.clean, has_card(d)), r)
    # broken ifo beside a good dictionary: the good one is used
    f.update(make_dict('Good', [('hello', long_def('hello'))]))
    r, d = card_of('badifo-good', f)
    check('2 a broken .ifo beside a good dictionary: the good entry is found', r.clean and has_card(d) and has_more_button(d, False),
          'entry card', (r.clean, has_card(d), has_more_button(d, False)), r)
    # cut idx
    f = make_dict('Cut', [('hello', long_def('hello'))])
    base = 'mnt/us/documents/dictionaries/Cut/Cut'
    f[base + '.idx'] = f[base + '.idx'][:len(f[base + '.idx']) - 4]
    r, d = card_of('cutidx', f)
    check('2 a cut .idx: no crash, the word is not found', r.clean and has_card(d) and not has_more_button(d, False),
          'missing-word card', (r.clean, has_card(d), has_more_button(d, False)), r)
    # cut dict
    f = make_dict('CutD', [('hello', long_def('hello'))])
    base = 'mnt/us/documents/dictionaries/CutD/CutD'
    f[base + '.dict'] = f[base + '.dict'][:10]
    r, d = card_of('cutdict', f)
    check('2 a cut .dict: no crash, the word is not found', r.clean and has_card(d) and not has_more_button(d, False),
          'missing-word card', (r.clean, has_card(d), has_more_button(d, False)), r)
    # empty files
    for what, mut in (('empty ifo', lambda f: f.update({'mnt/us/documents/dictionaries/E/E.ifo': b''})),
                      ('empty idx', lambda f: f.update({'mnt/us/documents/dictionaries/E/E.idx': b''})),
                      ('empty dict', lambda f: f.update({'mnt/us/documents/dictionaries/E/E.dict': b''}))):
        f = make_dict('E', [('hello', long_def('hello'))])
        mut(f)
        r, d = card_of(what.replace(' ', ''), f)
        check(f'2 {what}: no crash, the word is not found', r.clean and has_card(d) and not has_more_button(d, False),
              'missing-word card or no dictionaries', (r.clean, has_card(d), has_more_button(d, False), bool(r.log('<- words'))), r)
    # two dictionaries at once, short entries of one line each; More cycles
    f = make_dict('Alpha', [('hello', 'first dictionary entry')])
    f.update(make_dict('Beta', [('hello', 'second dictionary entry')]))
    s = ['wait 600', 'down 260 365', 'wait 650', 'up', 'wait 700', 'look one', 'tap 898 921', 'wait 600', 'look two', 'wait 100',
         'tap 898 921', 'wait 600', 'look three', 'wait 100'] + QUIT
    r = Run('dict-two', s, books, files=f)
    d1, d2, d3 = (r.shots.get(k) for k in ('one', 'two', 'three'))
    check('2 two dictionaries: the card opens with More for the other dictionary', r.clean and has_card(d1) and has_more_button(d1, False),
          'card with More', (r.clean, has_card(d1), has_more_button(d1, False)), r)
    check('2 two dictionaries: More shows the other one, and More again comes back',
          diff_rect(d1, d2, 60, 780, 1010, 1240) > 0 and diff_rect(d1, d3, 60, 780, 1010, 1240) == 0,
          'first, other, first', (diff_rect(d1, d2, 60, 780, 1010, 1240), diff_rect(d1, d3, 60, 780, 1010, 1240)), r)

    # 100,000 words
    global HUGE
    if 'files' not in globals().get('HUGE', {}):
        entries = [(f'w{i:05d}', 'tiny') for i in range(99999)] + [('zebra', long_def('zebra'))]
        entries.sort(key=lambda e: e[0])
        HUGE = {'files': make_dict('Huge', entries)}
    files = dict(HUGE['files'])
    hbooks = {'b.epub': {'pages': 40, 'wordpages': {'*': [[0, 200, 300, 320, 350, 'zebra']]}}}
    r = Run('dict-huge', hold_at(260, 365, 650, card_at_top=False), hbooks, files=files, timeout=40)
    d = r.shots.get('card')
    check('2 a dictionary of 100,000 words: the last word is found without a crash', r.clean and has_card(d) and has_more_button(d, False),
          'entry card', (r.clean, has_card(d), has_more_button(d, False)), r)


def t2d_magnifier():
    discover_keys()
    files = make_dict('One', [('hello', long_def('hello'))])
    s = ['wait 600'] + OPEN_MENU + [f'tap {FIND[0]} {FIND[1]}', 'wait 900'] + typ('hello') + \
        [f'tap {KEYS["Done"][0]} {KEYS["Done"][1]}', 'wait 900', 'look card', 'wait 150'] + QUIT
    r = Run('magnifier', s, {'b.epub': {'pages': 40}}, files=files)
    d = r.shots.get('card')
    check('2 the magnifier in the menu looks up a typed word', r.clean and has_card(d) and has_more_button(d, False),
          'entry card', (r.clean, has_card(d), has_more_button(d, False)), r)
    s = ['wait 600'] + OPEN_MENU + [f'tap {FIND[0]} {FIND[1]}', 'wait 900'] + typ('zzzz') + \
        [f'tap {KEYS["Done"][0]} {KEYS["Done"][1]}', 'wait 900', 'look card', 'wait 150'] + QUIT
    r = Run('magnifier-miss', s, {'b.epub': {'pages': 40}}, files=files)
    d = r.shots.get('card')
    check('2 the magnifier: a word not in the dictionaries says so without a crash', r.clean and has_card(d) and not has_more_button(d, False),
          'missing-word card', (r.clean, has_card(d), has_more_button(d, False)), r)
    # Look up on a card types another word, starting from this one.
    files = make_dict('One', [('hello', long_def('hello')), ('world', long_def('world'))])
    books = {'b.epub': {'pages': 40, 'wordpages': {'*': [[0, 200, 300, 320, 350, 'hello']]}}}
    s = ['wait 600', 'down 260 365', 'wait 650', 'up', 'wait 700', 'tap 174 921', 'wait 900'] + \
        [f'tap {KEYS["del"][0]} {KEYS["del"][1]}', 'wait 40'] * 5 + typ('world') + \
        [f'tap {KEYS["Done"][0]} {KEYS["Done"][1]}', 'wait 900', 'look card', 'wait 150'] + QUIT
    r = Run('lookup-look-up', s, books, files=files)
    d = r.shots.get('card')
    check('2 Look up on the card asks for a word and looks up the typed one', r.clean and has_card(d) and has_more_button(d, False),
          'entry card', (r.clean, has_card(d), has_more_button(d, False)), r)


# ---- highlights and notes ----------------------------------------------------------------------------------------------

def notes_text(lines, title='Coded', author='Me'):
    out = ['# Inkwell highlights: h, place in the book (0 to 1), time added, text and note, split by tabs',
           f'title {title}', f'author {author}']
    for pos, added, text, note in lines:
        out.append(f'h\t{pos:.9f}\t{added}\t{text}\t{note}')
    return '\n'.join(out) + '\n'


def parse_notes(text):
    out = []
    for l in text.splitlines():
        f = l.split('\t')
        if len(f) >= 4 and f[0] == 'h':
            try:
                out.append({'pos': float(f[1]), 'added': int(float(f[2])), 'text': f[3], 'note': f[4] if len(f) > 4 else ''})
            except ValueError:
                pass
    return out


def word_box(words, i):
    """Centre (real x, real y) of word i in an explicit wordpages list."""
    line, x0, y0, x1, y1, text = words[i]
    return (x0 + x1) // 2, (y0 + y1) // 2 + BAR


def hl_select(a, b, ms=650):
    """Hold at a, drag to b, lift: the passage bar is on the screen."""
    return ['wait 600', f'down {a[0]} {a[1]}', f'wait {ms}', f'move {b[0]} {b[1]}', 'wait 130', 'up', 'wait 650']


def passage_btn(i, at_top=False, top=None):
    x = [179, 417, 655, 893][i]
    if top is None:
        top = 1300 if at_top else 300
    y = top - 16 - 20 - 84 + 42 + BAR
    return f'tap {x} {y}'


GRID_WORDS = [[0, 100, 300, 200, 350, 'alpha'], [0, 240, 300, 360, 350, 'beta'], [0, 380, 300, 500, 350, 'gamma'],
              [0, 520, 300, 660, 350, 'delta'], [1, 100, 420, 200, 470, 'epsilon'], [1, 240, 420, 380, 470, 'zeta'],
              [1, 380, 420, 520, 470, 'eta'], [2, 100, 540, 240, 590, 'theta'], [2, 280, 540, 420, 590, 'iota'],
              [2, 460, 540, 620, 590, 'kappa']]


def shade_at(d, words, i):
    """Grey level inside word i's box (highlighted is 191 on white)."""
    line, x0, y0, x1, y1, text = words[i]
    if not d:
        return None
    return d.row(y0 + 12 + BAR)[x0 + 12]


def t3a_highlight_selections():
    files_seed = {}
    words = GRID_WORDS
    books = {'b.epub': {'pages': 40, 'wordpages': {'0': words, '*': []}}}
    p = [word_box(words, i) for i in range(len(words))]

    def multi():
        s = hl_select(p[0], p[9]) + [passage_btn(0), 'wait 750', 'look hl', 'wait 150'] + QUIT
        return Run('hl-multi', s, books)
    def back():
        s = hl_select(p[9], p[2]) + [passage_btn(0), 'wait 750', 'look hl', 'wait 150'] + QUIT
        return Run('hl-back', s, books)
    def one():
        s = ['wait 600', f'down {p[0][0]} {p[0][1]}', 'wait 650', f'move {p[1][0]} {p[1][1]}', 'wait 130',
             f'move {p[0][0]} {p[0][1]}', 'wait 130', 'up', 'wait 650', passage_btn(0), 'wait 750', 'look hl', 'wait 150'] + QUIT
        return Run('hl-one', s, books)
    def overlap():
        s = hl_select(p[1], p[4]) + [passage_btn(0), 'wait 750'] + hl_select(p[3], p[7]) + [passage_btn(0), 'wait 750', 'look hl', 'wait 150'] + QUIT
        return Run('hl-overlap', s, books)
    r_m, r_b, r_o, r_ov = pmap(lambda f: f(), (multi, back, one, overlap))
    for r, name, first, last in ((r_m, 'over several lines', 0, 9), (r_b, 'backwards', 2, 9), (r_o, 'over one word', 0, 0)):
        notes = parse_notes(r.note_text())
        want = ' '.join(w[5] for w in words[first:last + 1])
        check(f'3 a highlight {name}: saved with its words', r.clean and len(notes) == 1 and notes[0]['text'] == want and notes[0]['note'] == '',
              (1, want), ([n['text'] for n in notes], r.clean), r)
        d = r.shots.get('hl')
        got = [i for i in range(len(words)) if shade_at(d, words, i) == 191]
        check(f'3 a highlight {name}: only those words are shaded', got == list(range(first, last + 1)) and all(shade_at(d, words, i) in (255, None) for i in range(len(words)) if i not in got),
              list(range(first, last + 1)), got, r)
    notes = parse_notes(r_ov.note_text())
    check('3 overlapping highlights: both are kept', r_ov.clean and len(notes) == 2 and notes[0]['text'] == 'beta gamma delta epsilon' and
          notes[1]['text'] == 'delta epsilon zeta eta theta', 'two passages', [n['text'] for n in notes], r_ov)
    d = r_ov.shots.get('hl')
    got = [i for i in range(len(words)) if shade_at(d, words, i) is not None and shade_at(d, words, i) < 230]
    check('3 overlapping highlights: the shaded words cover both (overlap darker)', got == list(range(1, 8)) and
          all(shade_at(d, words, i) == 255 for i in range(len(words)) if i not in got), list(range(1, 8)),
          [(i, shade_at(d, words, i)) for i in range(len(words))], r_ov)
    # At the page's end: the last two words of the last page.
    tail = [[0, 100, 1300, 220, 1350, 'omega'], [0, 260, 1300, 380, 1350, 'final']]
    end_books = {'b.epub': {'pages': 40, 'wordpages': {'39': tail, '*': []}}}
    ep = [word_box(tail, i) for i in range(2)]
    s = hl_select(ep[0], ep[1]) + [passage_btn(0, at_top=True), 'wait 750', 'look hl', 'wait 150'] + QUIT
    r_end = Run('hl-pageend', s, end_books, state_of(39, 40), 0)
    d = r_end.shots.get('hl')
    notes = parse_notes(r_end.note_text())
    check('3 a highlight at the page\'s end: saved with its words and shaded there',
          r_end.clean and len(notes) == 1 and notes[0]['text'] == 'omega final' and notes[0]['pos'] > 0.98 and
          shade_at(d, tail, 0) == 191 and shade_at(d, tail, 1) == 191, 'omega final near 1.0 and shaded',
          (r_end.clean, [n['text'] for n in notes], notes[0]['pos'] if notes else None, shade_at(d, tail, 0), shade_at(d, tail, 1)), r_end)


def t3b_note_with_highlight_and_2000_letters():
    discover_keys()
    words = GRID_WORDS
    books = {'b.epub': {'pages': 40, 'wordpages': {'0': words, '*': []}}}
    p = [word_box(words, i) for i in range(len(words))]
    s = hl_select(p[0], p[3]) + [passage_btn(1), 'wait 900'] + typ('my note') + \
        [f'tap {KEYS["Done"][0]} {KEYS["Done"][1]}', 'wait 900', 'look hl', 'wait 150'] + QUIT
    r = Run('note-text', s, books)
    notes = parse_notes(r.note_text())
    d = r.shots.get('hl')
    check('3 Highlight Note: the note is saved with the passage', r.clean and len(notes) == 1 and notes[0]['text'] == 'alpha beta gamma delta' and
          notes[0]['note'] == 'my note', 'my note', (notes, r.clean), r)
    line, x0, y0, x1, y1, _ = words[3]
    dot = d.row(y0 + 4 + BAR)[x1 + 7] if d else None
    check('3 Highlight Note: a dot is drawn after the highlighted passage', dot is not None and dot < 80, 'black dot', dot, r)
    # 2,000 letters typed into a note, with an older highlight kept.
    old = notes_text([(0.2, 1797588700, 'old passage', 'old note')])
    s = hl_select(p[0], p[1]) + [passage_btn(1), 'wait 900'] + typ('a' * 2000, gap=0) + \
        [f'tap {KEYS["Done"][0]} {KEYS["Done"][1]}', 'wait 1200', 'look hl', 'wait 150'] + QUIT
    r2 = Run('note-2000', s, books, files={'mnt/us/linux/reader/' + NOTES[BOOK]: old}, timeout=60)
    notes = parse_notes(r2.note_text())
    older = [n for n in notes if n['text'] == 'old passage' and n['note'] == 'old note']
    new = [n for n in notes if n['text'] == 'alpha beta']
    ok = r2.clean and len(older) == 1 and len(new) == 1 and 1 <= len(new[0]['note']) <= 2000 and set(new[0]['note']) == {'a'}
    check('3 a note of 2,000 letters: no crash or hang, the note is kept whole or cut safely, the older note stays',
          ok, 'older note and <=2000 a letters', (r2.clean, len(older), [(len(n['note']), set(n['note'])) for n in new], r2.time), r2)
    # A notes file that already holds a 2,000-letter note opens, lists and exports without a crash.
    long_note = {'mnt/us/linux/reader/' + NOTES[BOOK]: notes_text([(0.1, 1797588720, 'long note passage', 'b' * 2000)])}
    s = ['wait 600'] + OPEN_MENU + [f'tap {HL_BTN[0]} {HL_BTN[1]}', 'wait 800', 'look l', 'wait 100',
                                     'tap 400 270', 'wait 2600', 'wait 100'] + QUIT
    r3 = Run('notefile-2000', s, books, files=long_note, timeout=30)
    p = r3.at('mnt/us/documents/Inkwell Clippings.txt')
    exported = open(p, 'rb').read().decode('utf-8', errors='replace') if os.path.exists(p) else ''
    check('3 a notes file with a 2,000-letter note: opens, shows, exports without a crash and keeps the passage',
          r3.clean and r3.shots.get('l') is not None and 'long note passage' in exported,
          'the list and an export with the passage', (r3.clean, 'long note passage' in exported, len(exported)), r3)


def t3c_delete_asks_first():
    words = GRID_WORDS
    books = {'b.epub': {'pages': 40, 'wordpages': {'0': words, '*': []}}}
    p = [word_box(words, i) for i in range(len(words))]
    seed = {'mnt/us/linux/reader/' + NOTES[BOOK]: notes_text([(0.1, 1797588700, 'alpha beta', 'my note')])}
    base = ['wait 600'] + OPEN_MENU + [f'tap {HL_BTN[0]} {HL_BTN[1]}', 'wait 800', 'tap 400 390', 'wait 800', 'look det']
    r1 = Run('del-first', base + ['tap 861 252', 'wait 500', 'look sure', 'wait 100', 'tap 68 115', 'wait 700', 'look after', 'wait 100', 'tap 68 115', 'wait 700'] + QUIT,
             books, files=seed)
    notes = parse_notes(r1.note_text())
    check('3 Delete asks first: one tap leaves the highlight in the file', r1.clean and len(notes) == 1 and notes[0]['text'] == 'alpha beta',
          'still there', notes, r1)
    d, det = r1.shots.get('sure'), r1.shots.get('det')
    check('3 Delete asks first: the button changes to a question', d is not None and det is not None and common.pic_diff(det, d) != '',
          'a different button', common.pic_diff(det, d), r1)
    r2 = Run('del-second', base + ['tap 861 252', 'wait 500', 'tap 861 252', 'wait 800', 'look after', 'wait 100'] + QUIT,
             books, files=seed)
    notes = parse_notes(r2.note_text())
    check('3 Delete asks first: the second tap deletes the highlight', r2.clean and not notes, 'no highlights', notes, r2)


def t3d_list_zero_one_two_hundred_and_export():
    books = {'b.epub': {'pages': 40, 'wordpages': {'*': [[0, 100, 300, 200, 350, 'alpha']]}}}
    note_path = 'mnt/us/linux/reader/' + NOTES[BOOK]
    s0 = ['wait 600'] + OPEN_MENU + [f'tap {HL_BTN[0]} {HL_BTN[1]}', 'wait 800', 'look l', 'wait 100', 'tap 68 115', 'wait 700', 'look back', 'wait 100'] + QUIT
    r0 = Run('list0', s0, books, files={note_path: notes_text([])})
    check('3 the list with 0 highlights: opens, says so, Back returns to reading',
          r0.clean and common.pic_diff(r0.shots.get('l'), r0.shots.get('back')) != '' and not os.path.exists(r0.at('mnt/us/documents/Inkwell Clippings.txt')),
          'an empty list and no export', (r0.clean, common.pic_diff(r0.shots.get('l'), r0.shots.get('back'))), r0)
    seed1 = {note_path: notes_text([(0.5, 1797588700, 'alpha passage', 'one note')])}
    s1 = ['wait 600'] + OPEN_MENU + [f'tap {HL_BTN[0]} {HL_BTN[1]}', 'wait 800', 'look l', 'tap 400 390', 'wait 800', 'look det',
                                     'tap 209 252', 'wait 900', 'look read', 'wait 100'] + QUIT
    r1 = Run('list1', s1, books, files=seed1)
    check('3 the list with 1 highlight: the row opens its screen', r1.clean and common.pic_diff(r1.shots.get('l'), r1.shots.get('det')) != '',
          'a different detail screen', common.pic_diff(r1.shots.get('l'), r1.shots.get('det')), r1)
    check('3 the list with 1 highlight: Go to opens its page', r1.state().get('page') == 20, 20, r1.state(), r1)
    lines = [(i / 200.0 + 0.001, 1797588700, f'passage number {i}', f'note {i}' if i % 3 == 0 else '') for i in range(200)]
    seed200 = {note_path: notes_text(lines)}
    s200 = ['wait 600'] + OPEN_MENU + [f'tap {HL_BTN[0]} {HL_BTN[1]}', 'wait 800', 'look l0', 'wait 100']
    for k in range(1, 31):
        s200 += ['swipe 500 1100 500 350 200', 'wait 400']
        if k in (1, 2, 29, 30):
            s200 += [f'look l{k}', 'wait 100']
    s200 += ['tap 400 1100', 'wait 700', 'look det', 'wait 100'] + QUIT
    r200 = Run('list200', s200, books, files=seed200, timeout=40)
    l0, l1, l29, l30 = (r200.shots.get(k) for k in ('l0', 'l1', 'l29', 'l30'))
    check('3 the list with 200 highlights: opens and scrolls with the finger', r200.clean and common.pic_diff(l0, l1) != '',
          'a scrolled list', common.pic_diff(l0, l1), r200)
    check('3 the list with 200 highlights: the end stops the scroll', l29 is not None and l30 is not None and common.pic_diff(l29, l30) == '',
          'the same last view', common.pic_diff(l29, l30) if l29 and l30 else 'no picture', r200)
    check('3 the list with 200 highlights: a row at the end still opens', common.pic_diff(l30, r200.shots.get('det')) != '',
          'a detail screen', common.pic_diff(l30, r200.shots.get('det')), r200)
    # export twice
    seed_exp = {note_path: notes_text([(0.1, 1797588720, 'alpha beta', 'my note'), (0.5, 1797588720, 'gamma delta', '')])}

    def snap(r):
        p = r.at('mnt/us/documents/Inkwell Clippings.txt')
        r.first_export = open(p, 'rb').read() if os.path.exists(p) else None
    s = ['wait 600'] + OPEN_MENU + [f'tap {HL_BTN[0]} {HL_BTN[1]}', 'wait 800', 'tap 400 270', 'wait 2600', snap,
                                    'tap 400 270', 'wait 2600', 'look l', 'wait 100'] + QUIT
    r = Run('export-twice', s, books, files=seed_exp)
    p = r.at('mnt/us/documents/Inkwell Clippings.txt')
    data = open(p, 'rb').read() if os.path.exists(p) else b''
    text = data.decode('utf-8', errors='replace')
    ok = r.clean and data == getattr(r, 'first_export', None) and text.startswith('\ufeff') and text.count('==========') == 3 and \
        text.count('alpha beta') == 1 and text.count('gamma delta') == 1 and text.count('my note') == 1 and 'Coded (Me)' in text
    check('3 Export twice: each time one clean file, no entry twice', ok, '3 entries, same file twice',
          (r.clean, len(data), text.count('=========='), text.count('alpha beta'), getattr(r, 'first_export', None) == data), r)


def t3e_highlight_after_letter_size():
    tokens = ['word%03d' % i for i in range(400)]
    books = {'b.epub': {'pages': 40, 'tokens': tokens, 'per_page': {'27': 12, '30': 10, '34': 8, 'default': 10}}}
    p5 = [[0, 40, 180, 138, 232, tokens[50]], [0, 162, 180, 260, 232, tokens[51]], [0, 284, 180, 382, 232, tokens[52]],
          [0, 406, 180, 504, 232, tokens[53]]]
    a, b = word_box(p5, 0), word_box(p5, 3)

    def one(button, label, want_page, want_em, k):
        sign_x = MORE_X if label == 'larger' else LESS_X
        s = ['wait 600'] + ['tap 900 700', 'wait 900'] * 5 + hl_select(a, b) + [passage_btn(0, top=180), 'wait 750'] + \
            OPEN_MENU + [f'tap {AA[0]} {AA[1]}', 'wait 900', f'tap {sign_x} {ROW_Y[0]}', 'wait 1200',
                         f'tap {BACK_BTN[0]} {BACK_BTN[1]}', 'wait 1500', 'look after', 'wait 150'] + QUIT
        r = Run('hl-size-' + label, s, books, timeout=40)
        d = r.shots.get('after')
        page, emi = decode_page(d)
        ws = [[0, 40 + (i % 8) * 122, 180 + (i // 8) * 96, 40 + (i % 8) * 122 + 98, 180 + (i // 8) * 96 + 52, '']
              for i in range(8)]
        shaded = [i for i in range(8) if shade_at(d, ws, i) == 191] if d else []
        notes = parse_notes(r.note_text())
        return label, r, (page, emi), shaded, notes, want_page, want_em

    for label, r, pe, shaded, notes, wp, wem in pmap(lambda x: one(*x), ((413, 'larger', 6, 4, 8), (168, 'smaller', 4, 2, 12))):
        check(f'3 highlight after the letter size changed ({label}): the note stays as it was', r.clean and len(notes) == 1 and
              notes[0]['text'] == ' '.join(tokens[50:54]), 'the same passage', notes, r)
        check(f'3 highlight after the letter size changed ({label}): it is found on its new page and shaded',
              pe == (wp, wem) and shaded == [2, 3, 4, 5], (wp, wem, [2, 3, 4, 5]), (pe, shaded), r)


# ---- settings and notes files: broken, half written, too long, read-only ----------------------------------------------

SETTINGS_PATH = 'mnt/us/linux/reader/settings.txt'


def grey_px(d):
    return d.row(BAR + 50)[780] if d else None


def t1b_settings_files_robust():
    books = {'b.epub': {'pages': 40}}
    old_notes = notes_text([(0.1, 1797588700, 'old passage', 'old note')])
    note_path = 'mnt/us/linux/reader/' + NOTES[BOOK]

    def one(c):
        name, data, kind = c
        files = {SETTINGS_PATH: data, note_path: old_notes}
        r = Run('setfile-' + name, ['wait 600', 'look a', 'wait 150'] + OPEN_MENU + [f'tap {AA[0]} {AA[1]}', 'wait 900'] +
                tap_setting(1) + ack_aa_back() + ['look b', 'wait 150'] + QUIT, books, files=files)
        return c, r
    cases = [
        ('broken', b'\x00\xff garbage\nfont Nope\nspacing 99\nmargins -3\nweight 999\nno equals sign\n', 'defaults'),
        ('halfwritten', b'spacing 3\nweight 1\nmargins', 'spacing16_weight1'),
        ('half-no-newline', b'spacing 2', 'spacing14'),
        ('too-long', b'spacing 2\nfont ' + b'A' * 6000 + b'\nmargins 0\n' + b'junk line\n' * 2000, 'spacing14_marginNarrow'),
    ]
    for (name, data, kind), r in pmap(one, cases):
        css = r.css_log()
        d0, d1 = r.shots.get('a'), r.shots.get('b')
        ok = r.clean
        if kind == 'defaults':
            ok = ok and css and css[0] == '' and r.state().get('pages') == 40 and r.state().get('em') == 30 and grey_px(d0) == 180
            check('1 broken settings file: the app starts with defaults and does not lose notes', ok and r.note_text() == old_notes,
                  'default style and the old notes kept', (r.clean, css[:1], r.state(), grey_px(d0), r.note_text() == old_notes), r)
        elif kind == 'spacing16_weight1':
            ok = ok and css and 'line-height: 1.6' in css[0] and grey_px(d0) is not None and grey_px(d0) < 170
            check('1 half written settings file: complete lines apply, the cut line is ignored', ok and r.note_text() == old_notes,
                  'spacing 1.6 and dark weight', (r.clean, css[:1], grey_px(d0), r.note_text() == old_notes), r)
        elif kind == 'spacing14':
            ok = ok and css and 'line-height: 1.4' in css[0]
            check('1 settings file ending without a line end: the last setting applies', ok and r.note_text() == old_notes,
                  'spacing 1.4', (r.clean, css[:1], r.note_text() == old_notes), r)
        elif kind == 'spacing14_marginNarrow':
            ok = ok and css and 'line-height: 1.4' in css[0] and 'margin: 1.5em 1em' in css[0]
            check('1 too long settings file: no crash, the valid settings still apply', ok and r.note_text() == old_notes,
                  'spacing 1.4 and narrow margins', (r.clean, css[:1], r.note_text() == old_notes), r)
        check(f'1 settings file ({name}): the app can still draw and leave', r.clean and d1 is not None and r.exit == 13,
              'clean exit 13', (r.clean, r.exit, r.err[-120:]), r)
    ro_data = b'spacing 2\n'

    def prep_ro(r):
        rs = os.path.join(r.at('mnt/us/linux/reader'))
        r.put(SETTINGS_PATH, ro_data)
        r.put(note_path, old_notes)
        os.chmod(r.at(SETTINGS_PATH), 0o444)
        os.chmod(rs, 0o555)
    try:
        r_ro = Run('setfile-readonly', ['wait 600', 'look a', 'wait 150'] + OPEN_MENU + [f'tap {AA[0]} {AA[1]}', 'wait 900'] +
                   tap_setting(1) + ack_aa_back() + ['look b', 'wait 150'] + QUIT, books, prep=prep_ro)
        ro_saved = open(r_ro.at(SETTINGS_PATH), 'rb').read()
        ro_notes = open(r_ro.at('mnt/us/linux/reader/' + NOTES[BOOK]), 'rb').read()
    finally:
        try:
            os.chmod(os.path.join(WORK, 'setfile-readonly', 'mnt/us/linux/reader'), 0o755)
            os.chmod(os.path.join(WORK, 'setfile-readonly', SETTINGS_PATH), 0o644)
        except OSError:
            pass
    css = r_ro.css_log()
    check('1 read-only settings folder: no crash, the new setting shows now, the old settings file and notes stay byte for byte',
          r_ro.clean and ro_saved == ro_data and ro_notes == old_notes.encode() and css and 'line-height: 1.6' in css[-1],
          'old file kept, spacing 1.6 on screen', (r_ro.clean, ro_saved, ro_notes == old_notes.encode(), css[-2:]), r_ro)


def t1c_notes_files_robust():
    books = {'b.epub': {'pages': 40, 'wordpages': {'0': GRID_WORDS, '*': []}}}
    words = GRID_WORDS
    p0, p1 = word_box(words, 0), word_box(words, 1)
    note_path = 'mnt/us/linux/reader/' + NOTES[BOOK]
    make_new = ['wait 600'] + hl_select(p0, p1) + [passage_btn(0), 'wait 800', 'look hl', 'wait 150'] + QUIT
    old1 = (0.1, 1797588700, 'old passage one', 'old note one')
    old2 = (0.2, 1797588700, 'old passage two', 'old note two')

    def texts(r):
        return parse_notes(r.note_text())

    def has(ns, text, note=''):
        return any(n['text'] == text and n['note'] == note for n in ns)

    def bad():
        data = notes_text([old1, old2]).encode() + b'\x00\xff\xfe garbage\nnot a highlight\nh\tbad\tx\t\nh\t0.3\n\n'
        return Run('notefile-broken', make_new, books, files={note_path: data})
    def half():
        full = notes_text([old1, old2])
        return Run('notefile-half', make_new, books, files={note_path: full[:len(full) - 28]})
    def toolong():
        data = notes_text([old1]) + 'h\t0.5\t1797588700\t' + 'x' * 20000 + '\tgigantic note\n' + \
               f'h\t{old2[0]:.9f}\t{old2[1]}\t{old2[2]}\t{old2[3]}\n'
        return Run('notefile-long', make_new, books, files={note_path: data}, timeout=40)
    r_b, r_h, r_l = pmap(lambda f: f(), (bad, half, toolong))
    ns = texts(r_b)
    check('1 broken notes file: no crash, old highlights load and a new one is saved with them',
          r_b.clean and has(ns, old1[2], old1[3]) and has(ns, old2[2], old2[3]) and has(ns, 'alpha beta'),
          'old one, old two and alpha beta', [(n['text'], n['note']) for n in ns], r_b)
    ns = texts(r_h)
    check('1 half written notes file: no crash, the complete old highlight and the new one are saved',
          r_h.clean and has(ns, old1[2], old1[3]) and has(ns, 'alpha beta'), 'old one and alpha beta',
          [(n['text'], n['note']) for n in ns], r_h)
    ns = texts(r_l)
    check('1 too long notes file: no crash, highlights before and after the huge line stay, and the new one is saved',
          r_l.clean and has(ns, old1[2], old1[3]) and has(ns, old2[2], old2[3]) and has(ns, 'alpha beta'),
          'old one, old two and alpha beta', [(n['text'], n['note'][:20]) for n in ns], r_l)
    # read-only notes folder with a read-only notes file
    seed = notes_text([old1, old2])

    def prep_ro(r):
        rs = os.path.join(r.at('mnt/us/linux/reader'))
        r.put(note_path, seed)
        os.chmod(r.at(note_path), 0o444)
        os.chmod(rs, 0o555)
    try:
        r_ro = Run('notefile-readonly', make_new, books, prep=prep_ro)
        after = open(r_ro.at(note_path), 'rb').read().decode('utf-8', errors='replace')
    finally:
        try:
            os.chmod(os.path.join(WORK, 'notefile-readonly', 'mnt/us/linux/reader'), 0o755)
            os.chmod(os.path.join(WORK, 'notefile-readonly', note_path), 0o644)
        except OSError:
            pass
    check('1 read-only notes folder and file: no crash, the old notes stay byte for byte', r_ro.clean and after == seed,
          'the old notes file whole', (r_ro.clean, after == seed, r_ro.err[-150:]), r_ro)


# ---- power button, Home flick, sheet from the top, screenshot in every new-feature state -----------------------------

def three_finger_shot():
    s = ['slot 0', 'down 300 600', 'wait 30', 'move 300 700', 'wait 400', 'slot 1', 'down 500 600', 'wait 10', 'slot 2', 'down 700 600', 'wait 20']
    for k in range(1, 9):
        for f, x, y in ((0, 300, 700), (1, 500, 600), (2, 700, 600)):
            s += [f'slot {f}', f'move {x} {y + 18 * k}']
        s += ['wait 10']
    s += ['slot 0', 'up', 'slot 1', 'up', 'slot 2', 'up', 'slot 0', 'wait 4000']
    return s


def t4_gestures_in_states():
    words = GRID_WORDS
    books = {'b.epub': {'pages': 40, 'wordpages': {'0': words, '*': []}}}
    note_path = 'mnt/us/linux/reader/' + NOTES[BOOK]
    seed = {note_path: notes_text([(0.1, 1797588700, 'alpha beta', 'my note'), (0.5, 1797588700, 'gamma delta', '')]),
            'mnt/us/documents/dictionaries/D/D.ifo': b"StarDict's dict ifo file\nbookname=D\nsametypesequence=m\n",
            'mnt/us/documents/dictionaries/D/D.idx': b'',
            'mnt/us/documents/dictionaries/D/D.dict': b''}
    # a valid dictionary for the card state
    d = make_dict('D', [('beta', long_def('beta'))])
    seed.update(d)
    p = [word_box(words, i) for i in range(len(words))]
    states = {
        'text settings': ['wait 600'] + open_aa(),
        'dictionary card': ['wait 600', 'down 300 365', 'wait 650', 'up', 'wait 700'],
        'passage bar': ['wait 600'] + hl_select(p[0], p[3]),
        'note typing': ['wait 600'] + hl_select(p[0], p[3]) + [passage_btn(1), 'wait 900'],
        'highlights list': ['wait 600'] + OPEN_MENU + [f'tap {HL_BTN[0]} {HL_BTN[1]}', 'wait 800'],
        'delete question': ['wait 600'] + OPEN_MENU + [f'tap {HL_BTN[0]} {HL_BTN[1]}', 'wait 800', 'tap 400 390', 'wait 800',
                                                        'tap 861 252', 'wait 500'],
    }

    def one(args):
        state, action = args
        base = states[state]
        if action == 'power':
            s = base + ['look before', 'wait 100', 'wake 500', 'power', 'wait 3000', 'look after', 'wait 100'] + QUIT
        elif action == 'home':
            s = base + HOME_FLICK
        elif action == 'sheet':
            s = base + ['look before', 'wait 100'] + PANEL_OPEN + ['look sheet', 'wait 100', 'tap 500 1200', 'wait 900', 'look after', 'wait 100'] + QUIT
        else:
            s = base + ['look before', 'wait 100'] + three_finger_shot() + ['look after', 'wait 100'] + QUIT
        r = Run('st-' + re.sub(r'\W+', '', state) + '-' + action, s, books, files=seed, timeout=40)
        return state, action, r

    jobs = [(st, a) for st in states for a in ('power', 'home', 'sheet', 'screenshot')]
    for state, action, r in pmap(one, jobs):
        name = f'4 {action} in the {state} state'
        if action == 'power':
            ok = r.clean and r.exit == 13 and 'sleep' in r.out and 'wake' in r.out
            same = r.shots.get('before') is not None and r.shots.get('after') is not None and common.pic_diff(r.shots.get('before'), r.shots.get('after')) == ''
            check(name + ': sleeps and wakes on the same screen', ok and same, 'sleep, wake, same picture',
                  (r.clean, r.exit, 'sleep' in r.out, common.pic_diff(r.shots.get('before'), r.shots.get('after')) if r.shots.get('before') and r.shots.get('after') else 'no picture'), r)
        elif action == 'home':
            check(name + ': goes Home with exit 13 and no crash', r.clean and r.exit == 13, 13, (r.clean, r.exit, r.err[-150:]), r)
        elif action == 'sheet':
            before, sheet, after = (r.shots.get(k) for k in ('before', 'sheet', 'after'))
            check(name + ': the sheet opens over the app and closes back to the same screen',
                  r.clean and r.exit == 13 and before and sheet and after and common.pic_diff(before, sheet) != '' and common.pic_diff(before, after) == '',
                  'sheet covers, then the same picture', (r.clean, r.exit, common.pic_diff(before, sheet) if before and sheet else 'no', common.pic_diff(before, after) if before and after else 'no'), r)
        else:
            shots = re.findall(r'^shot (\S+) 1072 1448$', '\n'.join(r.out), re.M)
            good = bool(shots) and all(os.path.exists(p) and os.path.getsize(p) > 5000 and open(p, 'rb').read(8) == b'\x89PNG\r\n\x1a\n' for p in shots)
            check(name + ': a screenshot is written and the app goes on without a crash', r.clean and r.exit == 13 and good,
                  'a PNG file and exit 13', (r.clean, r.exit, shots, r.err[-120:]), r)


# ---- 200 random scripts with a seed ------------------------------------------------------------------------------------

def random_scripts(n=200):
    discover_keys()
    global RAND_DICT
    if 'files' not in globals().get('RAND_DICT', {}):
        entries = []
        for p in range(16):
            for i in range(16):
                w = 'w%d_%d' % (p, i)
                entries.append((w, 'meaning of ' + w))
        RAND_DICT = {'files': make_dict('Rand', entries)}
    scripts = []
    rnd = random.Random(SEED + 4242)
    old = [(0.1, 1750000000, 'old passage one', 'old note one'), (0.5, 1750000000, 'old passage two', 'old note two')]
    for k in range(n):
        pages = rnd.choice((6, 12, 20, 40))
        start = rnd.randrange(pages)
        page = start
        notes = [(t, no) for _, _, t, no in old]
        s = ['wait 600']
        actions = rnd.randint(6, 11)
        for _ in range(actions):
            what = rnd.random()
            if what < .28:  # turn a page by tap or swipe
                if rnd.random() < .5:
                    if rnd.random() < .5:
                        s += ['tap 900 700', 'wait 850']
                        page = min(pages - 1, page + 1)
                    else:
                        s += ['tap 180 700', 'wait 850']
                        page = max(0, page - 1)
                else:
                    if rnd.random() < .5:
                        s += ['swipe 800 700 600 700 200', 'wait 850']
                    else:
                        s += ['swipe 300 700 500 700 200', 'wait 850']
            elif what < .34:  # slider jump
                x = 60 + round(952 * rnd.choice((0, .25, .5, .75, 1)))
                f = (x - 60) / 952.0
                page = int(f * (pages - 1) + 0.5)
                s += OPEN_MENU + [f'tap {x} 222', 'wait 1200'] + CLOSE_MENU
            elif what < .42:  # dictionary hold and close
                i = rnd.randrange(16)
                x = 40 + (i % 8) * 122 + 49
                y = 180 + (i // 8) * 96 + 26 + BAR
                s += [f'down {x} {y}', 'wait 650', 'up', 'wait 600', 'tap 500 300', 'wait 600']
            elif what < .60:  # make a passage and choose what to do
                a, b = rnd.sample(range(16), 2)
                def xy(i):
                    return 40 + (i % 8) * 122 + 49, 180 + (i // 8) * 96 + 26 + BAR
                ax, ay = xy(a)
                bx, by = xy(b)
                s += [f'down {ax} {ay}', 'wait 650', f'move {bx} {by}', 'wait 130', 'up', 'wait 650']
                lo, hi = min(a, b), max(a, b)
                text = ' '.join('w%d_%d' % (page, i) for i in range(lo, hi + 1))
                choice = rnd.random()
                top = 180 + (lo // 8) * 96
                if choice < .4:
                    s += [passage_btn(0, top=top), 'wait 750']
                    notes.append((text, ''))
                elif choice < .7:
                    note = rnd.choice(('good', 'fine', 'note', 'red', 'blue', 'ok'))
                    s += [passage_btn(1, top=top), 'wait 900'] + typ(note, gap=0) + \
                         [f'tap {KEYS["Done"][0]} {KEYS["Done"][1]}', 'wait 900']
                    notes.append((text, note))
                elif choice < .85:
                    s += [passage_btn(2, top=top), 'wait 700', 'tap 500 300', 'wait 600']
                else:
                    s += ['tap 500 500', 'wait 650']
            elif what < .68:  # change Weight in Aa and come back
                s += ['wait 300'] + open_aa() + [f'tap {MORE_X if rnd.random() < .5 else LESS_X} {ROW_Y[4]}', 'wait 500'] + ack_aa_back()
            elif what < .78:  # highlights list: export or scroll, then Back
                s += ['wait 300'] + OPEN_MENU + [f'tap {HL_BTN[0]} {HL_BTN[1]}', 'wait 800']
                if rnd.random() < .5:
                    s += ['tap 400 270', 'wait 2600']
                else:
                    for _ in range(rnd.randint(1, 3)):
                        s += ['swipe 500 1100 500 500 200', 'wait 450']
                s += ['tap 68 115', 'wait 800']
            elif what < .86:  # power button sleep and wake
                s += ['wait 200', 'wake 500', 'power', 'wait 2500']
            elif what < .93:  # sheet from the top
                s += PANEL_OPEN + ['tap 500 1200', 'wait 900']
            else:  # three-finger screenshot
                s += three_finger_shot() + ['wait 300']
        way = rnd.choice(('home swipe', 'home', 'restart'))
        if way == 'home swipe':
            s += QUIT
            code = 13
        elif way == 'home':
            s += HOME_FLICK
            code = 13
        else:
            s += PANEL_OPEN + ['tap 650 430', 'wait 900', 'tap 650 430', 'wait 900']
            code = 11
        scripts.append({'k': k, 'pages': pages, 'start': start, 'page': page, 'notes': notes, 'script': s, 'code': code, 'old': old})
    return scripts


SCRIPTS = None


def run_random_batch(lo, hi):
    global SCRIPTS
    if SCRIPTS is None:
        SCRIPTS = random_scripts(200)
    jobs = SCRIPTS[lo:hi]
    note_path = 'mnt/us/linux/reader/' + NOTES[BOOK]

    def one(job):
        k = job['k']
        books = {'b.epub': {'pages': job['pages']}}
        files = {note_path: notes_text(job['old'])}
        files.update(RAND_DICT['files'])
        r = Run(f'rand{k}', job['script'], books, state_of(job['start'], job['pages']), 0, files=files, timeout=25)
        if not r.clean or r.code == -99 or r.exit != job['code']:
            return job, r, None, f'run: clean {r.clean}, exit {r.exit} (wanted {job["code"]}), code {r.code}, time {r.time:.1f}s'
        q = Run('', ['wait 900', 'look a', 'wait 200'], old=r, timeout=20)
        want_notes = sorted(job['notes'])
        got_notes = sorted((n['text'], n['note']) for n in parse_notes(q.note_text()))
        page_now, em_now = decode_page(q.shots.get('a'))
        st = q.state()
        if not q.clean:
            return job, r, q, f'restart: clean {q.clean}, code {q.code}, time {q.time:.1f}s'
        if page_now != job['page'] or st.get('page') != job['page']:
            return job, r, q, f'restart: screen page {page_now}, saved page {st.get("page")}, expected {job["page"]}'
        if got_notes != want_notes:
            return job, r, q, f'restart: notes {got_notes[:4]}... ({len(got_notes)}) expected {want_notes[:4]}... ({len(want_notes)})'
        if q.note_text() != r.note_text():
            return job, r, q, 'restart changed the notes file'
        return job, r, q, ''

    bad = []
    last = None
    for job, r, q, err in pmap(one, jobs):
        last = r
        if err:
            bad.append((job['k'], err))
            if len(bad) <= 4:
                check(f'6 random script {job["k"]} (seed {SEED + 4242}): no crash or hang, place and notes after a restart', False,
                      'all right', err, r)
    check(f'6 random scripts {lo}..{hi - 1} of 200 with seed {SEED + 4242}: no crash, no hang, reading place and notes right after a restart',
          not bad, f'{len(jobs)} all right', f'{len(bad)} bad, first: {bad[:3]}', last if bad else None)


def t6a_random_50():
    run_random_batch(0, 50)


def t6b_random_50():
    run_random_batch(50, 100)


def t6c_random_50():
    run_random_batch(100, 150)


def t6d_random_50():
    run_random_batch(150, 200)

# ---- random sessions, filled in below ----------------------------------------------------------------------------------

TESTS = [f for n, f in list(globals().items()) if re.match(r't\d', n)]


def main():
    k, n, names = common.take_part(sys.argv[1:])
    if not os.path.exists(APP):
        print(f'{APP} is missing: apps/build.sh simapp books')
        return 2
    learn_names()
    for i, t in enumerate(TESTS):
        if i % n == k - 1 and (not names or any(t.__name__.startswith(w) for w in names)):
            t0 = time.time()
            try:
                t()
            except Exception as e:
                tb = e.__traceback__
                while tb and tb.tb_next:
                    tb = tb.tb_next
                check(f'{t.__name__} ended with {type(e).__name__}: {e} (line {tb.tb_lineno if tb else 0})', False)
            if os.environ.get('TIMES'):
                print(f'  {t.__name__} {time.time() - t0:.1f} s', flush=True)
    if FAILS:
        common.keep_work(WORK)
    print(f'{CHECKS} checks, {len(FAILS)} failed')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
