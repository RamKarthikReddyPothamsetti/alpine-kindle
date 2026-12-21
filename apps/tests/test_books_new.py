#!/usr/bin/env python3
"""Checks for the three new Books features through the Mac stand-in (apps/out/sim-books):
text settings (Aa), dictionary lookup (hold a word and the magnifier), highlights and notes.
Uses its own page helper (like test_books.py) with words, and StarDict fixtures.

    python3 apps/tests/test_books_new.py
    python3 apps/tests/test_books_new.py t1 t2      only tests whose name starts with a word

Standard library only. Exit code: 0 all passed, 1 some failed, 2 the stand-in is missing.
"""
import ctypes
import glob
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
import zlib
from concurrent.futures import ThreadPoolExecutor

import common
from common import SIM_DIR, W, H, BAR

APP = os.path.join(SIM_DIR, 'sim-books')
WORK = common.work_dir('books-new')
SHELL = common.shell_copy(WORK, 'shell')
BOOK = '/mnt/us/documents/b.epub'
DY = BAR if os.environ.get('INK_BAR_STAYS') not in (None, '', '0') else 0


def shift(line):
    """The scripts are written for a standing bar (app y + 40); move them up when the bar is hidden."""
    if DY == BAR:
        return line
    f = line.split()
    if f and f[0] in ('tap', 'down', 'move') and len(f) >= 3:
        f[2] = str(int(f[2]) - BAR)
    elif f and f[0] == 'swipe' and len(f) >= 5:
        f[2], f[4] = str(int(f[2]) - BAR), str(int(f[4]) - BAR)
    else:
        return line
    return ' '.join(f)
CHECKS, FAILS = 0, []
LOCK = threading.Lock()

HELPER = r'''#!/usr/bin/env python3
import json, os, sys, time
root = os.environ['SIM_ROOT']
cfg = json.load(open(root + '/helper.json'))
log = open(root + '/helper.log', 'a')
def note(s): log.write(s + '\n'); log.flush()
bk, em, w, h = None, 30, 1072, 1350
def pages():
    n = bk.get('pages', 40)
    return max(1, round(n * (em / 30) ** 2)) if bk.get('reflow', 1) else n
for line in sys.stdin:
    f = line.rstrip('\n').split('\t')
    note('<- ' + line.rstrip('\n'))
    try:
        if f[0] == 'open':
            bk = cfg.get(os.path.basename(f[1]))
            w, h, em = map(int, f[2:5])
            if bk:
                print('ok\t%d\t%d\t%s\t%s' % (pages(), bk.get('reflow', 1), bk.get('title', 'Coded'), bk.get('author', 'Auth')), flush=True)
            else:
                print('err\tcannot open', flush=True)
        elif f[0] == 'layout':
            w, h, em = map(int, f[1:4])
            print('ok\t%d' % pages(), flush=True)
        elif f[0] == 'bounds':
            print('ok\t612\t792', flush=True)
        elif f[0] == 'text':
            print('ok\tText of page %s' % f[1], flush=True)
        elif f[0] == 'outline':
            for k in range(4): print('o\t0\t%d\tChapter %d' % (pages() * k // 4, k + 1), flush=True)
            print('ok', flush=True)
        elif f[0] == 'words':
            pg = int(f[1])
            ws = bk.get('words', {})
            ws = ws.get(str(pg), []) if isinstance(ws, dict) else (ws[pg] if pg < len(ws) else [])
            for x0, y0, x1, y1, t, ln in ws:
                print('w\t%d\t%d\t%d\t%d\t%d\t%s' % (ln, x0, y0, x1, y1, t), flush=True)
            print('ok', flush=True)
        elif f[0] == 'render':
            p, s, path = int(f[1]), float(f[2]), f[3]
            pw, ph = int(round(w * s)), int(round(h * s))
            buf = bytearray(b'\xff') * (pw * ph)
            def rect(x0, y0, x1, y1, v):
                x0, y0, x1, y1 = max(0, int(x0 * s)), max(0, int(y0 * s)), min(pw, int(x1 * s)), min(ph, int(y1 * s))
                for yy in range(y0, y1):
                    buf[yy * pw + x0:yy * pw + x1] = bytes([v]) * (x1 - x0)
            rect(50, 80, 200 + 40 * (p % 8), 120, 0)      # page mark (black)
            rect(400, 600, 800, 800, 128)                 # grey block for the Weight test
            with open(path, 'wb') as o:
                o.write(b'P5\n%d %d\n255\n' % (pw, ph) + buf)
            print('ok\t%d\t%d' % (pw, ph), flush=True)
        elif f[0] == 'quit':
            print('ok', flush=True)
            break
        else:
            print('err\tunknown', flush=True)
    except Exception as e:
        print('err\t%s' % e, flush=True)
'''


def check(name, ok, expected=None, got=None, run=None):
    global CHECKS
    with LOCK:
        CHECKS += 1
        if not ok:
            msg = name if expected is None and got is None else f'{name}: expected {expected}; got {got}'
            FAILS.append(msg)
            print('FAIL ' + msg + (f'\n     root: {run.root}' if run else ''), flush=True)
    return bool(ok)


def state_name(doc=BOOK):
    h = 2166136261
    mask = (1 << (ctypes.sizeof(ctypes.c_ulong) * 8)) - 1
    for b in doc.encode():
        h = ((h ^ b) * 16777619) & mask
    return f'{h:08x}'


def state_text(page=0, pages=4, marks=(), em=30, path=BOOK, scroll=None):
    t = f'path {path}\ntitle Coded\npage {page}\npages {pages}\nem {em}\nmode 0\nopened 1797500000\n'
    t += ''.join(f'mark {m}\n' for m in marks)
    if scroll is not None:
        t += f'scroll {scroll}\n'
    return t


def make_dict(root, folder, name, entries, dz=False, chunk_len=16):
    d = os.path.join(root, 'mnt/us', folder)
    os.makedirs(d, exist_ok=True)
    base = os.path.join(d, name)
    entries = sorted(entries)
    idx, data = b'', b''
    for word, defn in entries:
        b = defn.encode()
        idx += word.encode() + b'\0' + struct.pack('>II', len(data), len(b))
        data += b
    open(base + '.idx', 'wb').write(idx)
    if dz:
        chunks = []
        for i in range(0, len(data), chunk_len):
            c = zlib.compressobj(9, zlib.DEFLATED, -15)
            chunks.append(c.compress(data[i:i + chunk_len]) + c.flush(zlib.Z_SYNC_FLUSH))
        extra = struct.pack('<HHH', 1, chunk_len, len(chunks)) + b''.join(struct.pack('<H', len(c)) for c in chunks)
        hdr = b'\x1f\x8b\x08\x04\0\0\0\0\0\xff' + struct.pack('<H', 4 + len(extra)) + b'RA' + struct.pack('<H', len(extra)) + extra
        open(base + '.dict.dz', 'wb').write(hdr + b''.join(chunks) + b'\0' * 8)
    else:
        open(base + '.dict', 'wb').write(data)
    open(base + '.ifo', 'w').write("StarDict's dict ifo file\nversion=2.4.2\nbookname=Test Dict\n"
                                   f"wordcount={len(entries)}\nidxfilesize={len(idx)}\nsametypesequence=m\n")


class Run:
    def __init__(self, name, script, book=None, state=None, scroll=False, settings=None, notes=None,
                 dicts=None, reuse=None, timeout=30):
        self.name = name
        self.root = reuse.root if reuse else os.path.join(WORK, name)
        if not reuse:
            shutil.rmtree(self.root, ignore_errors=True)
            for d in ('bin', 'tmp', 'etc', 'run', 'proc', 'sys', 'mnt/us/linux/reader', 'mnt/us/documents'):
                os.makedirs(os.path.join(self.root, d), exist_ok=True)
            with open(self.at('bin/mutool'), 'w') as f:
                f.write(HELPER)
            os.chmod(self.at('bin/mutool'), 0o755)
            open(self.at('mnt/us/documents/b.epub'), 'w').close()
            self.put('helper.json', json.dumps({'b.epub': book or default_book()}))
            if state is not None:
                self.put('mnt/us/linux/reader/' + state_name() + '.txt', state)
            if notes is not None:
                self.put('mnt/us/linux/reader/' + state_name() + '.notes', notes)
            if settings is not None:
                self.put('mnt/us/linux/reader/settings.txt', settings)
            if scroll:
                self.put('mnt/us/linux/books.scroll', '')
            for d in dicts or ():
                folder, dn, entries = d[:3]
                dz = d[3] if len(d) > 3 else False
                make_dict(self.root, folder, dn, entries, dz)
        self.put('helper.log', '')
        lines = (script if isinstance(script, str) else '\n'.join(script)).replace('{ROOT}', self.root)
        lines = '\n'.join(shift(l) for l in lines.split('\n'))
        e = dict(os.environ, INK_SHELL_DIR=SHELL, SIM_ROOT=self.root, INK_SHOT_DIR=self.at('tmp'), TZ='Asia/Kolkata')
        e.pop('INK_NO_SHELL', None)
        self.repeat = common.repro(APP, [BOOK], lines.splitlines(), e, self.root)
        t0 = time.time()
        try:
            p = subprocess.run([APP, BOOK], input=lines + '\n', text=True, capture_output=True, env=e, timeout=timeout)
            self.out, self.err, self.code = p.stdout, p.stderr, p.returncode
        except subprocess.TimeoutExpired as ex:
            self.out, self.err, self.code = (ex.stdout or ''), (ex.stderr or ''), -99
        self.time = time.time() - t0
        self.clean = self.code != -99 and not re.search(r'AddressSanitizer|runtime error', self.err)

    def at(self, p):
        return os.path.join(self.root, p)

    def put(self, p, text):
        common.put_file(self.at(p), None if text is None else text.encode())

    def read(self, p):
        try:
            return open(self.at(p), errors='replace').read()
        except OSError:
            return ''

    def shot(self, name):
        return common.load_pgm(self.at('tmp/' + name + '.pgm'))

    def log(self, prefix=''):
        return [l for l in self.read('helper.log').splitlines() if prefix in l]

    def state(self):
        return self.read('mnt/us/linux/reader/' + state_name() + '.txt')

    def notes(self):
        return self.read('mnt/us/linux/reader/' + state_name() + '.notes')

    def settings(self):
        return self.read('mnt/us/linux/reader/settings.txt')


def default_book(words=None):
    return {'pages': 4, 'reflow': 1, 'title': 'Coded', 'author': 'Auth',
            'words': {'0': words if words is not None else [[100, 200, 300, 260, 'hello', 0], [100, 400, 300, 460, 'world', 0]]}}


def diff_region(a, b, x0, y0, x1, y1):
    if a is None or b is None:
        return -1
    n = 0
    for y in range(y0, y1):
        ra, rb = a.row(y), b.row(y)
        for x in range(x0, x1):
            if ra[x] != rb[x]:
                n += 1
    return n


def pmap(fn, items):
    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(fn, items))


def tap(x, y):
    return f'tap {x} {y}\nwait 150\n'


KEY = {'h': (638, 1177), 'e': (278, 1081), 'l': (947, 1177), 'o': (896, 1081),
       'n': (734, 1273), 't': (484, 1081), 'Done': (907, 1369)}


def type_text(s):
    return ''.join(tap(*KEY[c]) for c in s) + tap(*KEY['Done'])


OPEN_MENU = ['wait 600', 'tap 536 100', 'wait 900']
CLOSE_MENU = ['tap 536 700', 'wait 1000']
BACK = ['tap 91 123', 'wait 900']


# ---- 1: text settings -----------------------------------------------------------------------------------------------

def t1_text_settings():
    old = state_text(page=1, pages=4, marks=(2,))
    a = Run('f1-old', ['wait 700'], state=old)
    s = a.state()
    check('1 old state file still loads (page and bookmark kept)', a.clean and a.code == 0 and 'page 1\n' in s and 'mark 2\n' in s, (1, [2]), s, a)
    check('1 default style sends the css file to the renderer', any('/tmp/inkwell.css' in l for l in a.log('<- open')) and a.read('tmp/inkwell.css') == '', '', a.log('<- open')[-1:], a)

    script = ['wait 600', 'dump {ROOT}/tmp/before.pgm', 'tap 536 100', 'wait 900', 'tap 857 115', 'wait 800',
              'dump {ROOT}/tmp/text.pgm',
              'tap 966 340', 'wait 300', 'tap 966 442', 'wait 300', 'tap 966 544', 'wait 300', 'tap 966 646', 'wait 300',
              'dump {ROOT}/tmp/changed.pgm', 'tap 91 123', 'wait 1400', 'dump {ROOT}/tmp/after.pgm']
    b = Run('f1-change', script)
    st = b.settings()
    want = 'font Serif\nspacing 1\nmargins 2\nweight 1\n'
    check('1 Aa changes font, spacing, margins and weight and saves them', b.clean and st == want, want, st, b)
    css = b.read('tmp/inkwell.css')
    check('1 the style css carries font, line spacing and margins',
          'font-family: serif' in css and 'line-height: 1.2' in css and 'margin: 3em 3.5em' in css, 'serif / 1.2 / wide', css, b)
    opens = b.log('<- open')
    check('1 a style change reopens the book with the css', len(opens) >= 2 and all('/tmp/inkwell.css' in l for l in opens), '>= 2 opens with css', len(opens), b)
    before, changed, after = b.shot('before'), b.shot('changed'), b.shot('after')
    check('1 the text screen is drawn', diff_region(b.shot('text'), before, 0, BAR, W, H) > 10000, '> 10000 changed dots', diff_region(b.shot('text'), before, 0, BAR, W, H), b)
    # grey block at app y 600..800 -> real y 640..840; Normal 128, Dark gamma 1.4 -> about 97
    v0 = before.row(740)[500] if before else -1
    v1 = after.row(740)[500] if after else -1
    check('1 weight Normal shows grey 128; Dark darkens it to about 97', v0 == 128 and 90 <= v1 <= 105, (128, 90, 105), (v0, v1), b)
    check('1 weight leaves black and white alone', after and after.row(100 + DY)[100] == 0 and after.row(500)[50] == 255,
          (0, 255), (after.row(100 + DY)[100], after.row(500)[50]) if after else None, b)
    check('1 no temporary settings file is left', not glob.glob(b.at('mnt/us/linux/reader/*.tmp')), 'none', glob.glob(b.at('mnt/us/linux/reader/*.tmp')), b)

    c = Run('', ['wait 700', 'dump {ROOT}/tmp/reopen.pgm'], reuse=b)
    check('1 the settings load on the next visit (style reopened, Dark kept)',
          len(c.log('<- open')) >= 1 and 'line-height: 1.2' in c.read('tmp/inkwell.css') and c.shot('reopen') and
          c.shot('reopen').row(740)[500] == v1, v1, (c.shot('reopen').row(740)[500] if c.shot('reopen') else None), c)

    up = 'font Serif\nspacing 1\nmargins 2\nweight 2\nflash 3\n'
    d = Run('f1-upstream', ['wait 700', 'dump {ROOT}/tmp/up.pgm'], settings=up)
    v2 = d.shot('up').row(740)[500] if d.shot('up') else -1
    check('1 a settings file with extra upstream keys loads', d.clean and 'line-height: 1.2' in d.read('tmp/inkwell.css') and v2 < v1,
          f'< {v1}', v2, d)

    # scroll mode: changing a text setting keeps the reading place and scroll mode
    sc = ['wait 700', 'down 500 1300', 'wait 40', 'move 500 700', 'wait 250', 'up', 'wait 1300', 'dump {ROOT}/tmp/sc0.pgm',
          'tap 536 100', 'wait 900', 'tap 857 115', 'wait 800',
          'tap 966 544', 'wait 300', 'tap 966 646', 'wait 300', 'tap 91 123', 'wait 1400', 'dump {ROOT}/tmp/sc.pgm']
    e = Run('f1-scroll', sc, scroll=True)
    st = e.state()
    m = re.search(r'scroll ([0-9.]+)', st)
    check('1 scroll mode: a text setting change keeps scroll on and the place', e.clean and os.path.exists(e.at('mnt/us/linux/books.scroll'))
          and m and abs(float(m.group(1)) - 600 / 840) < 0.03 and 'font Serif' in e.settings(),
          round(600 / 840, 3), (st, e.settings()), e)
    check('1 scroll mode: style change reopened with the css', len(e.log('<- open')) >= 2, '>= 2', len(e.log('<- open')), e)
    v0 = e.shot('sc0').row(140)[500] if e.shot('sc0') else -1
    v1 = e.shot('sc').row(140)[500] if e.shot('sc') else -1
    check('1 scroll mode: Dark darkens the page too', v0 == 128 and 90 <= v1 <= 105, (128, 90, 105), (v0, v1), e)


# ---- 2: dictionary ---------------------------------------------------------------------------------------------------

DICT = [('hello', 'a greeting'), ('world', 'the earth')]


def t2_dictionary():
    def card_diff(r, shot, region):
        d0, d1 = r.shot('before'), r.shot(shot)
        return diff_region(d0, d1, *region) if d0 and d1 else -1

    # a short press is not a hold
    s0 = Run('f2-short', ['wait 600', 'dump {ROOT}/tmp/before.pgm', 'down 200 270', 'wait 300', 'up', 'wait 600', 'dump {ROOT}/tmp/after.pgm'],
             dicts=[('linux/dictionaries', 'd1', DICT)])
    check('2 a short press does not look a word up', s0.clean and s0.log('<- words') == [] and diff_region(s0.shot('before'), s0.shot('after'), 0, BAR, W, H) == 0,
          'no words, same picture', (len(s0.log('<- words')), diff_region(s0.shot('before'), s0.shot('after'), 0, BAR, W, H)), s0)
    # hold 600 ms on a word: a small menu opens beside it; Dictionary opens the card.
    script = ['wait 600', 'dump {ROOT}/tmp/before.pgm', 'down 200 270', 'wait 600', 'up', 'wait 650', 'dump {ROOT}/tmp/menu.pgm',
              'tap 150 162', 'wait 900', 'dump {ROOT}/tmp/card.pgm']
    a = Run('f2-plain', script, dicts=[('linux/dictionaries', 'd1', DICT)])
    # bottom card: app y 719..1326 -> real 759..1366
    d = card_diff(a, 'card', (24, 759, 1064, 1376))
    m = diff_region(a.shot('before'), a.shot('menu'), 0, BAR, W, H)
    check('2 holding a word 500 ms opens the word menu, and Dictionary shows the card',
          a.clean and len(a.log('<- words')) == 1 and m > 2000 and d > 2000, '> 2000 changed dots each', (m, d), a)

    # dictzip dictionary in the upstream folder documents/dictionaries
    longdef = 'a greeting from a dictzip dictionary with several chunks'
    b = Run('f2-dz', script, dicts=[('documents/dictionaries', 'd2', [('hello', longdef)], True, 16)])
    d = card_diff(b, 'card', (24, 759, 1064, 1376))
    check('2 a .dict.dz dictionary (dictzip) is read', b.clean and len(b.log('<- words')) == 1 and d > 2000, '> 2000 changed dots', d, b)

    # the dictionary book in the menu: type hello
    c = Run('f2-find', ['wait 600', 'dump {ROOT}/tmp/before.pgm', 'tap 536 100', 'wait 900', 'tap 800 110', 'wait 800',
                        type_text('hello'), 'wait 900', 'dump {ROOT}/tmp/card.pgm'], dicts=[('linux/dictionaries', 'd1', DICT)])
    d = card_diff(c, 'card', (24, 759, 1064, 1376))
    check('2 the dictionary book in the menu asks for a word and shows the card', c.clean and d > 2000, '> 2000 changed dots', d, c)

    # scroll mode: hold still opens the word menu, and Dictionary shows the card
    e = Run('f2-scroll', script, scroll=True, dicts=[('linux/dictionaries', 'd1', DICT)])
    d = card_diff(e, 'card', (24, 759, 1064, 1376))
    check('2 scroll mode: holding a word and tapping Dictionary shows the dictionary card', e.clean and len(e.log('<- words')) == 1 and d > 2000,
          '> 2000 changed dots', d, e)

    # his thumb trembles by up to 23 px: that is still a hold; GEST_DEAD (24 px, apps/gest.h) is a drag
    def edge(c):
        scroll, moves = c
        s = ['wait 600', 'dump {ROOT}/tmp/before.pgm', 'down 200 270'] + [x for m in moves for x in ('wait 100', 'move %d %d' % m)] + \
            ['wait 600', 'dump {ROOT}/tmp/held.pgm', 'up', 'wait 650', 'dump {ROOT}/tmp/after.pgm']
        r = Run(f'f2-edge-{int(scroll)}-{moves[0][0]}-{moves[0][1]}', s, scroll=scroll)
        return scroll, moves, r, diff_region(r.shot('before'), r.shot('after'), 0, BAR, W, H)
    for scroll, moves, r, d in pmap(edge, [(m, t) for m in (False, True) for t in (((223, 270), (177, 293), (200, 247)), ((224, 270),), ((200, 294),))]):
        name = f'2 {"scroll" if scroll else "page"} mode: a finger that goes {" ".join("%+d,%+d" % (x - 200, y - 270) for x, y in moves)} from its landing '
        if len(moves) > 1:
            check(name + 'still holds the word: the word menu opens', r.clean and d > 2000 and len(r.log('<- words')) == 1, '> 2000 changed dots', (d, r.log('<- words')), r)
        else:  # no word menu: a page stays, the strip goes at most those 24 px (seen in how often the words are asked for)
            check(name + 'is a drag: no word is held', r.clean and r.log('<- words') == [], 'no words asked for', (d, r.log('<- words')), r)


# ---- 3: highlights and notes -----------------------------------------------------------------------------------------

def t3_highlights():
    script = ['wait 600', 'dump {ROOT}/tmp/before.pgm',
              'down 200 270', 'wait 600', 'move 200 470', 'wait 200', 'up', 'wait 800', 'dump {ROOT}/tmp/passage.pgm',
              'tap 179 162', 'wait 800', 'dump {ROOT}/tmp/hl.pgm',
              'down 200 270', 'wait 600', 'move 200 470', 'wait 200', 'up', 'wait 800',
              'tap 179 162', 'wait 800',
              'tap 536 100', 'wait 900', 'tap 667 346', 'wait 800',
              'tap 400 586', 'wait 800', 'dump {ROOT}/tmp/detail.pgm',
              'tap 535 252', 'wait 800',
              type_text('note'), 'wait 900', 'dump {ROOT}/tmp/noted.pgm',
              'tap 91 123', 'wait 900', 'dump {ROOT}/tmp/list.pgm',
              'tap 400 270', 'wait 2800', 'dump {ROOT}/tmp/exported.pgm',
              'tap 400 390', 'wait 800', 'dump {ROOT}/tmp/detail2.pgm']
    a = Run('f3-all', script)
    notes = a.notes()
    lines = [l for l in notes.splitlines() if l.startswith('h\t')]
    check('3 hold and drag to another word, then Highlight, saves the passage', a.clean and len(lines) == 2 and
          lines[0].endswith('\thello world\t'), '2 highlights, first without note', lines[:2], a)
    check('3 a note added in the highlight detail page is saved on that highlight',
          len(lines) == 2 and lines[1].endswith('\thello world\tnote'), 'second note note', lines[1:2], a)
    check('3 the notes file keeps the book title and author', 'title Coded\n' in notes and 'author Auth\n' in notes, 'title/author', notes[:120], a)
    hl = a.shot('hl')
    check('3 a highlight shades its words grey on the page', hl and 150 <= hl.row(260)[150] <= 220 and hl.row(500)[50] == 255,
          'word pixel grey, elsewhere white', (hl.row(260)[150], hl.row(500)[50]) if hl else None, a)
    d = diff_region(a.shot('before'), a.shot('passage'), 0, 100, W, 520)
    check('3 the word menu appeared beside the passage before Highlight was chosen', d > 500, '> 500 changed dots', d, a)
    clip = a.read('mnt/us/documents/Inkwell Clippings.txt')
    check('3 export writes Inkwell Clippings.txt with Highlight and Note entries',
          'Coded (Auth)' in clip and 'Your Highlight on page 1' in clip and 'hello world' in clip and
          'Your Note on page 1' in clip and '\nnote\n' in clip, 'Highlight + Note', clip[:400], a)
    check('3 the Highlights list and detail screens are drawn', a.shot('list') and a.shot('detail2') and
          diff_region(a.shot('list'), a.shot('detail2'), 0, BAR, W, H) > 10000, '> 10000 changed dots',
          diff_region(a.shot('list'), a.shot('detail2'), 0, BAR, W, H), a)

    # next visit: highlights load and paint; Delete opens the remove box, then Remove deletes
    b = Run('f3-del', ['wait 700', 'dump {ROOT}/tmp/reopen.pgm', 'tap 536 100', 'wait 900', 'tap 667 346', 'wait 800',
                       'tap 400 390', 'wait 800', 'dump {ROOT}/tmp/detail.pgm', 'tap 861 252', 'wait 500', 'dump {ROOT}/tmp/sure.pgm',
                       'tap 649 465', 'wait 800', 'dump {ROOT}/tmp/deleted.pgm'], reuse=a)
    check('3 highlights load and paint on the next visit', b.clean and b.shot('reopen') and 120 <= b.shot('reopen').row(260)[150] <= 220,
          'grey at the highlight', (b.shot('reopen').row(260)[150] if b.shot('reopen') else None), b)
    left = [l for l in b.notes().splitlines() if l.startswith('h\t')]
    check('3 Delete opens the remove box beside the button, and Remove deletes the highlight',
          b.clean and b.shot('detail') and b.shot('sure') and diff_region(b.shot('detail'), b.shot('sure'), 0, BAR, W, H) > 500 and
          len(left) == 1 and left[0].endswith('\thello world\tnote'), 1, left, b)

    # scroll mode: switched off with a short message, nothing saved
    c = Run('f3-scroll', ['wait 700', 'dump {ROOT}/tmp/before.pgm', 'down 200 270', 'wait 600', 'move 200 470', 'wait 200', 'up', 'wait 600',
                          'tap 179 162', 'wait 700', 'dump {ROOT}/tmp/msg.pgm'], scroll=True)
    d = diff_region(c.shot('before'), c.shot('msg'), 0, 400, W, 1200)
    check('3 scroll mode: highlights are off with a message and nothing is saved', c.clean and c.notes() == '' and d > 500,
          '> 500 changed dots and no notes file', (d, c.notes()), c)

    # menu Highlights in scroll mode also says it is off
    e = Run('f3-scroll-menu', ['wait 700', 'tap 536 100', 'wait 900', 'dump {ROOT}/tmp/menu.pgm',
                               'tap 667 346', 'wait 600', 'dump {ROOT}/tmp/msg.pgm'], scroll=True)
    d = diff_region(e.shot('menu'), e.shot('msg'), 0, 400, W, 1200)
    check('3 scroll mode: the Highlights button shows the same short message', e.clean and d > 500, '> 500 changed dots', d, e)


TESTS = [f for n, f in sorted(globals().items()) if re.match(r't\d_', n)]


def main():
    if not os.path.exists(APP):
        print(f'{APP} is missing: apps/build.sh simapp books')
        return 2
    names = sys.argv[1:]
    for t in TESTS:
        if not names or any(t.__name__.startswith(w) for w in names):
            t0 = time.time()
            try:
                t()
            except Exception as e:
                check(f'{t.__name__} ended with {type(e).__name__}: {e}', False)
            if os.environ.get('TIMES'):
                print(f'  {t.__name__} {time.time() - t0:.1f} s', flush=True)
    if FAILS:
        common.keep_work(WORK)
    print(f'{CHECKS} checks, {len(FAILS)} failed')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
