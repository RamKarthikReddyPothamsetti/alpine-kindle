#!/usr/bin/env python3
"""Tests for hiding the top bar in Books, Files and Web (TASK.md sections 1 to 4).

Runs the Mac stand-ins SIM_DIR/sim-books, SIM_DIR/sim-files and SIM_DIR/sim-web:
  - rows 0..39 belong to the page while the bar is hidden, and taps there reach the app;
  - a pull of 24..119 px from the top edge shows the bar for 3 s, then the page comes back
    (A2 when pure black and white, else GC16);
  - 23 px is a tap, 119 px peeks, 120 px opens Glance or the Control Panel;
  - sheets over a hidden bar close back to the hidden page; screenshots save the page;
  - a minute or a battery change draws nothing while hidden;
  - sleep, Home and a fresh start leave no old rows behind.
Standard library only. Run: python3 apps/tests/test_bar_hide.py
"""
import json
import os
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time

import common
from common import W, H, BAR, SIM_DIR

BOOKS = os.path.join(SIM_DIR, 'sim-books')
FILES = os.path.join(SIM_DIR, 'sim-files')
WEB = os.path.join(SIM_DIR, 'sim-web')
WORK = common.work_dir('barhide')
GLANCE = bytes(134 * 400)  # 400 rows, all white
SHELL = common.shell_copy(WORK, 'shell', glance=GLANCE)
CHECKS, FAILS = 0, []
LOCK = threading.Lock()


def check(name, ok, expected=None, got=None):
    global CHECKS
    with LOCK:
        CHECKS += 1
        if not ok:
            msg = name if expected is None and got is None else f'{name}: expected {expected}; got {got}'
            FAILS.append(msg)
            print('FAIL ' + msg, flush=True)
    return bool(ok)


def parse_refresh(line):
    if not line.startswith('refresh '):
        return None
    d = {}
    for t in line.split()[1:]:
        k, v = t.split('=')
        d[k] = v if k == 'wf' else int(v)
    return d


class Result:
    def __init__(self, out, err, code):
        self.out, self.err, self.code = out, err, code
        self.lines = out.splitlines()
        self.refreshes = [d for d in (parse_refresh(l) for l in self.lines) if d]

    def has_refresh(self, **want):
        for r in self.refreshes:
            if all(r.get(k) == v for k, v in want.items()):
                return True
        return False

    def count_refresh(self, **want):
        return sum(1 for r in self.refreshes if all(r.get(k) == v for k, v in want.items()))

    def shot(self):
        s = [l for l in self.lines if l.startswith('shot ')]
        return s[-1] if s else None


def run(prog, script, env, args=(), timeout=40):
    e = dict(os.environ, INK_SHELL_DIR=SHELL, INK_SHOT_DIR=os.path.join(WORK, 'shots'), SIM_SOCK_MS='20', TZ='Asia/Kolkata')
    e.update(env)
    if e.get('SIM_ROOT'):
        e['INK_SHOT_DIR'] = os.path.join(e['SIM_ROOT'], 'tmp', 'shots')
    p = subprocess.run([prog, *args], input='\n'.join(script) + '\n', text=True, capture_output=True, env=e,
                       timeout=timeout)
    bad = any(k in p.stderr for k in ('Sanitizer', 'runtime error', 'AddressSanitizer'))
    check(f'{os.path.basename(prog)}: no sanitizer error', not bad, 'clean stderr', p.stderr[-300:])
    return Result(p.stdout, p.stderr, p.returncode)


def make_root(name):
    root = tempfile.mkdtemp(prefix=name + '-', dir=WORK)
    for rel in ('bin', 'tmp', 'etc', 'run', 'proc', 'sys', 'mnt/us/documents', 'mnt/us/linux', 'mnt/us/notes',
                'mnt/us/sketches', 'root/apps', 'usr/local/bin'):
        os.makedirs(os.path.join(root, rel), exist_ok=True)
    os.symlink(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'sim', 'fake-mutool.py')),
               os.path.join(root, 'bin', 'mutool'))
    return root


def is_bar(d):
    """The shell's hand-drawn top bar: white paper with InkOS and the status, and the wobbling ink line near the bottom
    (rows 35..39; it is not a solid black row any more, and a white page has no such line)."""
    if d is None or d.w != W or d.h != H:
        return False
    if any(v not in (0, 255) for y in range(BAR) for v in d.row(y)):
        return False
    white = sum(1 for y in range(35) for v in d.row(y) if v == 255)
    line = max(sum(1 for v in d.row(y) if v == 0) for y in range(35, BAR))
    return white > 0.7 * W * 35 and line > W // 4


def blank_top(d):
    """No bar in an app: rows 0..39 stay blank white."""
    return d is not None and all(v == 255 for y in range(BAR) for v in d.row(y))


def dump_path(root, name):
    return os.path.join(root, name + '.pgm')


def load(root, name):
    return common.load_pgm(dump_path(root, name))


def dump(root, name):
    return f'dump {dump_path(root, name)}'


def page_bw(d):
    if d is None:
        return False
    return all(v in (0, 255) for y in range(BAR) for v in d.row(y))


# ---- Books ------------------------------------------------------------------------------------------------------------

def books_root(scroll=False):
    root = make_root('books')
    with open(os.path.join(root, 'mnt/us/documents/alice.epub'), 'w') as f:
        f.write(json.dumps({'pages': 12, 'reflow': 1, 'title': 'Alice', 'author': 'L'}) + '\n')
    if scroll:
        open(os.path.join(root, 'mnt/us/linux/books.scroll'), 'w').close()
    return root


def books_env(root):
    return {'SIM_ROOT': root}


def open_books_script(root, prefix=''):
    return ['wait 100', dump(root, 'lib'), 'tap 400 270', 'wait 250', dump(root, 'read')]


def check_page_height(root, tag):
    p = os.path.join(root, 'tmp', 'inkwell-page.pgm')
    d = common.load_pgm(p)
    check(f'{tag}: book laid out for hidden height (page 1390 rows)', d is not None and d.h == H - 58,
          H - 58, None if d is None else d.h)


def test_books_hidden_paged():
    root = books_root()
    script = open_books_script(root) + [
        'tap 500 20', 'wait 120', dump(root, 'menu'),
        'tap 500 500', 'wait 120', dump(root, 'back'),
    ]
    r = run(BOOKS, script, books_env(root))
    check('books paged: list has no bar: rows 0..39 blank', blank_top(load(root, 'lib')))
    check('books paged: rows 0..39 belong to the reading page', not is_bar(load(root, 'read')) and load(root, 'read') is not None)
    check('books paged: reading hides the bar with a full-page refresh',
          r.has_refresh(top=0, bottom=H - 1, wf='GC16', full=1))
    check_page_height(root, 'books paged')
    read, menu, back = load(root, 'read'), load(root, 'menu'), load(root, 'back')
    check('books paged: a tap in rows 0..39 is the app\'s (opens the menu)', menu is not None and
          common.pic_diff(read, menu, 0, H - 1) != '')
    check('books paged: menu lies over the hidden page and does not move it', not is_bar(menu) and
          common.pic_diff(read, menu, 440, H - 1) == '', 'rows below the menu unchanged', common.pic_diff(read, menu, 440, H - 1))
    check('books paged: closing the menu returns to the hidden page', not is_bar(back) and
          common.pic_diff(read, back, 0, H - 1) == '')


def test_books_hidden_scroll():
    root = books_root(scroll=True)
    script = open_books_script(root) + [
        'down 500 0', 'wait 20', 'move 500 30', 'wait 20', 'up', 'wait 100', dump(root, 'peek'),
        'wait 3100', dump(root, 'after'),
    ]
    r = run(BOOKS, script, books_env(root))
    read, peek, after = load(root, 'read'), load(root, 'peek'), load(root, 'after')
    check('books scroll: rows 0..39 belong to the reading page', read is not None and not is_bar(read))
    check_page_height(root, 'books scroll')
    check('books scroll: a short pull shows no bar, the page stays as it was', not is_bar(peek) and
          common.pic_diff(read, peek, 0, H - 1) == '', 'page unchanged, no bar', common.pic_diff(read, peek, 0, H - 1))
    check('books scroll: still the page after 3 s (no peek, no bar)', not is_bar(after) and
          common.pic_diff(read, after, 0, H - 1) == '', 'page unchanged', common.pic_diff(read, after, 0, H - 1))


def test_books_lists_show_bar():
    root = books_root()
    script = open_books_script(root) + [
        'tap 500 20', 'wait 120', dump(root, 'menu'),
        'tap 898 74', 'wait 150', dump(root, 'settings'),  # the Aa button of the hand-drawn menu at the top
        'tap 80 120', 'wait 150', dump(root, 'read2'),
        'tap 500 20', 'wait 120',
        'tap 667 306', 'wait 150', dump(root, 'hl'),  # the Highlights button of that menu
        'tap 80 120', 'wait 150', dump(root, 'read3'),
    ]
    r = run(BOOKS, script, books_env(root))
    read = load(root, 'read')
    check('books: text settings have no bar (rows 0..39 blank)', blank_top(load(root, 'settings')))
    check('books: text settings return to the hidden page without moving it', not is_bar(load(root, 'read2')) and
          common.pic_diff(read, load(root, 'read2'), 0, H - 1) == '')
    check('books: highlights list has no bar (rows 0..39 blank)', blank_top(load(root, 'hl')))
    check('books: highlights list returns to the hidden page without moving it', not is_bar(load(root, 'read3')) and
          common.pic_diff(read, load(root, 'read3'), 0, H - 1) == '')


def test_books_minute_hidden():
    root = books_root()
    script = open_books_script(root) + ['battery 50', 'wait 61000', dump(root, 'after')]
    r = run(BOOKS, script, books_env(root))
    before, after = load(root, 'read'), load(root, 'after')
    check('books hidden: minute and battery change draw nothing', len(r.refreshes) == 5,
          '5 refreshes (bar, list, toast, opening, page)', len(r.refreshes))
    check('books hidden: page unchanged after a minute', common.pic_diff(before, after, 0, H - 1) == '')


def test_books_peek_and_limits():
    root = books_root()
    script = open_books_script(root) + [
        # 24 px: peek, still up at 2.9 s, back after 3.2 s
        'down 500 0', 'wait 20', 'move 500 24', 'wait 20', 'up', 'wait 100', dump(root, 'p24'),
        'wait 2800', dump(root, 'p24_still'), 'wait 300', dump(root, 'p24_after'),
        # 119 px: peek
        'down 500 0', 'wait 20', 'move 500 119', 'wait 20', 'up', 'wait 100', dump(root, 'p119'),
        'wait 3100', dump(root, 'p119_after'),
        # 120 px right: Control Panel
        'down 900 0', 'wait 20', 'move 900 120', 'wait 20', 'up', 'wait 120', dump(root, 'panel'),
        'tap 500 1000', 'wait 120', dump(root, 'panel_closed'),
        # 120 px left: Glance
        'down 300 0', 'wait 20', 'move 300 120', 'wait 20', 'up', 'wait 120', dump(root, 'glance'),
        'tap 500 1000', 'wait 120', dump(root, 'glance_closed'),
        # 23 px: a tap for the app (Books opens the menu at y < 150)
        'down 500 0', 'wait 20', 'move 500 23', 'wait 20', 'up', 'wait 120', dump(root, 'p23'),
        'tap 500 500', 'wait 120', dump(root, 'p23_closed'),
    ]
    r = run(BOOKS, script, books_env(root))
    read = load(root, 'read')
    check('books: a 24 px pull shows no bar and leaves the page as it was', not is_bar(load(root, 'p24')) and
          common.pic_diff(read, load(root, 'p24'), 0, H - 1) == '')
    check('books: still no bar at 2.9 s', common.pic_diff(read, load(root, 'p24_still'), 0, H - 1) == '')
    check('books: no bar after 3.2 s either, page unchanged', not is_bar(load(root, 'p24_after')) and
          common.pic_diff(read, load(root, 'p24_after'), 0, H - 1) == '')
    check('books: a 119 px pull shows no bar', not is_bar(load(root, 'p119')) and
          common.pic_diff(read, load(root, 'p119'), 0, H - 1) == '')
    check('books: ... and still no bar after 3 s', not is_bar(load(root, 'p119_after')))
    check('books: 120 px right opens the Control Panel', r.has_refresh(top=64, bottom=503, wf='A2', wait=1))
    check('books: panel closes back to the hidden page', not is_bar(load(root, 'panel_closed')) and
          common.pic_diff(read, load(root, 'panel_closed'), 0, H - 1) == '')
    check('books: 120 px left opens Glance', r.has_refresh(top=40, bottom=439, wf='A2', wait=1))
    check('books: Glance closes back to the hidden page', not is_bar(load(root, 'glance_closed')) and
          common.pic_diff(read, load(root, 'glance_closed'), 0, H - 1) == '')
    check('books: 23 px pull is the app\'s tap (menu), not a peek', not is_bar(load(root, 'p23')) and
          common.pic_diff(read, load(root, 'p23'), 0, 150) != '')
    check('books: menu from the 23 px tap closes to the hidden page', not is_bar(load(root, 'p23_closed')) and
          common.pic_diff(read, load(root, 'p23_closed'), 0, H - 1) == '')
    check('books: no bar-only refresh comes after the start (no peek, no top bar)',
          r.count_refresh(top=0, bottom=39, wf='A2') == 1 and not r.has_refresh(top=0, bottom=39, wf='GC16'),
          1, r.count_refresh(top=0, bottom=39, wf='A2'))


def test_books_screenshot_sleep_sheet():
    root = books_root()
    shot_script = [
        'slot 0', 'down 300 600', 'wait 20', 'slot 1', 'down 500 620', 'wait 20',
        'slot 0', 'move 300 660', 'wait 10', 'slot 1', 'move 500 680', 'wait 10',
        'slot 0', 'up', 'wait 10', 'slot 1', 'up', 'wait 10', 'slot 0', 'wait 600',
        dump(root, 'after_shot'),
    ]
    script = open_books_script(root) + shot_script + [
        'power', 'wait 100', dump(root, 'wake'),
    ]
    r = run(BOOKS, script, books_env(root))
    read, after, wake = load(root, 'read'), load(root, 'after_shot'), load(root, 'wake')
    s = r.shot()
    check('books hidden: screenshot taken', s is not None and '1072 1448' in s, 'shot PATH 1072 1448', s)
    if s:
        pic, _ = common.read_png(s.split()[1])
        check('books hidden: screenshot holds the page rows 0..39, not the bar', not is_bar(pic) and
              common.pic_diff(pic, read, 0, 39) == '')
    check('books hidden: screenshot leaves the hidden page as it was', not is_bar(after) and
          common.pic_diff(read, after, 0, H - 1) == '')
    check('books hidden: no bar refresh for the screenshot note while hidden',
          r.count_refresh(top=0, bottom=39, wf='A2') == 1, 1, r.count_refresh(top=0, bottom=39, wf='A2'))
    check('books hidden: wake restores the hidden page without bar rows', not is_bar(wake) and
          common.pic_diff(read, wake, 0, H - 1) == '')


def test_books_home_and_fresh():
    root = books_root()
    script = open_books_script(root) + ['swipe 500 1430 500 1280 150', 'wait 100']
    r = run(BOOKS, script, books_env(root))
    check('books hidden: flick up from the bottom goes Home (exit 13)', r.code == 13 and 'exit 13' in r.lines,
          13, r.code)
    r2 = run(BOOKS, ['wait 150', dump(root, 'fresh')], books_env(root))
    check('books: a fresh start after Home has no bar (rows 0..39 blank)', blank_top(load(root, 'fresh')))


# ---- Files ------------------------------------------------------------------------------------------------------------

def bmp(path, w, h, top_rows=()):
    """24-bit BMP, rows top_rows are (r,g,b) or callable y,x; rest white."""
    row_bytes = w * 3
    pad = (-row_bytes) % 4
    rows = []
    for y in range(h):
        if callable(top_rows):
            b = bytearray()
            for x in range(w):
                r, g, bl = top_rows(y, x)
                b += bytes((bl, g, r))
        elif y in top_rows:
            r, g, bl = top_rows[y]
            b = bytes((bl, g, r)) * w
        else:
            b = bytes((255, 255, 255)) * w
        rows.append(bytes(b) + b'\0' * pad)
    px = b''.join(reversed(rows))
    off = 54
    hdr = b'BM' + struct.pack('<IHHI', off + len(px), 0, 0, off)
    hdr += struct.pack('<IiiHHIIiiII', 40, w, h, 1, 24, 0, len(px), 2835, 2835, 0, 0)
    with open(path, 'wb') as f:
        f.write(hdr + px)


def files_root(kind='bw'):
    root = make_root('files')
    p = os.path.join(root, 'mnt/us/documents/pic.bmp')
    if kind == 'grey':
        bmp(p, W, H, {y: (128, 128, 128) for y in range(40)})
    elif kind == 'white':
        bmp(p, 200, 100)
    else:
        bmp(p, W, H, {y: (0, 0, 0) for y in range(40)})
    return root


def files_env(root):
    return {'SIM_ROOT': root}


def open_picture_script(root):
    return ['wait 100', dump(root, 'list'), 'tap 400 250', 'wait 150', dump(root, 'pic')]


def test_files_hidden_picture():
    root = files_root('bw')
    script = open_picture_script(root) + ['tap 500 20', 'wait 150', dump(root, 'back')]
    r = run(FILES, script, files_env(root), args=('/mnt/us/documents',))
    lst, pic, back = load(root, 'list'), load(root, 'pic'), load(root, 'back')
    check('files: folder list has no bar (rows 0..39 blank)', blank_top(lst))
    check('files: picture view hides the bar (rows 0..39 black page)', pic is not None and not is_bar(pic) and
          all(v == 0 for v in pic.row(0)) and all(v == 0 for v in pic.row(39)))
    check('files: picture view refreshes the whole screen', r.has_refresh(top=0, bottom=H - 1, wf='GC16', full=0))
    check('files: a tap in rows 0..39 leaves the picture (belongs to the app), with no bar in the list',
          blank_top(back) and common.pic_diff(back, pic, 0, H - 1) != '')


def test_files_minute_hidden():
    root = files_root('white')
    script = open_picture_script(root) + ['battery 50', 'wait 61000', dump(root, 'after')]
    r = run(FILES, script, files_env(root), args=('/mnt/us/documents',))
    before, after = load(root, 'pic'), load(root, 'after')
    check('files hidden: minute and battery change draw nothing', r.count_refresh(top=0, bottom=39) == 1,
          '1 bar refresh (the one before hiding)', r.count_refresh(top=0, bottom=39))
    check('files hidden: picture unchanged after a minute', common.pic_diff(before, after, 0, H - 1) == '')


def test_files_peek_limits_waveforms():
    # pure black and white top rows: A2 restore
    root = files_root('bw')
    script = open_picture_script(root) + [
        'down 500 0', 'wait 20', 'move 500 24', 'wait 20', 'up', 'wait 100', dump(root, 'p24'),
        'wait 2800', dump(root, 'p24_still'), 'wait 300', dump(root, 'p24_after'),
        'down 500 0', 'wait 20', 'move 500 119', 'wait 20', 'up', 'wait 100', dump(root, 'p119'),
        'wait 3100', dump(root, 'p119_after'),
        'down 900 0', 'wait 20', 'move 900 120', 'wait 20', 'up', 'wait 120', dump(root, 'panel'),
        'tap 500 1000', 'wait 120', dump(root, 'panel_closed'),
        'down 300 0', 'wait 20', 'move 300 120', 'wait 20', 'up', 'wait 120', dump(root, 'glance'),
        'tap 500 1000', 'wait 120', dump(root, 'glance_closed'),
    ]
    r = run(FILES, script, files_env(root), args=('/mnt/us/documents',))
    pic = load(root, 'pic')
    check('files: a 24 px pull over the picture shows no bar and draws nothing', not is_bar(load(root, 'p24')) and
          common.pic_diff(pic, load(root, 'p24'), 0, H - 1) == '')
    check('files: still no bar at 2.9 s', common.pic_diff(pic, load(root, 'p24_still'), 0, H - 1) == '')
    check('files: no bar after 3.2 s, picture unchanged', not is_bar(load(root, 'p24_after')) and
          common.pic_diff(pic, load(root, 'p24_after'), 0, H - 1) == '')
    check('files: a 119 px pull shows no bar and draws nothing', not is_bar(load(root, 'p119')) and
          not is_bar(load(root, 'p119_after')) and common.pic_diff(pic, load(root, 'p119'), 0, H - 1) == '' and
          common.pic_diff(pic, load(root, 'p119_after'), 0, H - 1) == '')
    check('files: 120 px right opens the Control Panel', r.has_refresh(top=64, bottom=503, wf='A2', wait=1))
    check('files: panel closes back to the hidden picture', not is_bar(load(root, 'panel_closed')) and
          common.pic_diff(pic, load(root, 'panel_closed'), 0, H - 1) == '')
    check('files: 120 px left opens Glance', r.has_refresh(top=40, bottom=439, wf='A2', wait=1))
    check('files: Glance closes back to the hidden picture', not is_bar(load(root, 'glance_closed')) and
          common.pic_diff(pic, load(root, 'glance_closed'), 0, H - 1) == '')
    check('files: pure black and white page rows come back with A2',
          r.has_refresh(top=0, bottom=39, wf='A2') and not r.has_refresh(top=0, bottom=39, wf='GC16'))

    # grey top rows: GC16 restore
    root2 = files_root('grey')
    script2 = open_picture_script(root2) + [
        'down 500 0', 'wait 20', 'move 500 30', 'wait 20', 'up', 'wait 100', dump(root2, 'peek'),
        'wait 3100', dump(root2, 'after'),
    ]
    r2 = run(FILES, script2, files_env(root2), args=('/mnt/us/documents',))
    check('files: a short pull on a grey page shows no bar, draws nothing, restores nothing (nothing changed)',
          not is_bar(load(root2, 'peek')) and common.pic_diff(load(root2, 'pic'), load(root2, 'peek'), 0, H - 1) == '' and
          common.pic_diff(load(root2, 'pic'), load(root2, 'after'), 0, H - 1) == '' and
          not r2.has_refresh(top=0, bottom=39, wf='GC16'))


def test_files_23_is_tap():
    root = files_root('bw')
    script = open_picture_script(root) + [
        'down 500 0', 'wait 20', 'move 500 23', 'wait 20', 'up', 'wait 120', dump(root, 'p23'),
    ]
    r = run(FILES, script, files_env(root), args=('/mnt/us/documents',))
    check('files: 23 px pull is the app\'s tap, which leaves the picture for the list with no bar',
          blank_top(load(root, 'p23')) and r.has_refresh(top=0, bottom=39, wf='A2'))


def test_files_screenshot_sleep_sheet():
    root = files_root('bw')
    shot_script = [
        'slot 0', 'down 300 600', 'wait 20', 'slot 1', 'down 500 620', 'wait 20',
        'slot 0', 'move 300 660', 'wait 10', 'slot 1', 'move 500 680', 'wait 10',
        'slot 0', 'up', 'wait 10', 'slot 1', 'up', 'wait 10', 'slot 0', 'wait 600',
        dump(root, 'after_shot'),
    ]
    script = open_picture_script(root) + shot_script + ['power', 'wait 100', dump(root, 'wake')]
    r = run(FILES, script, files_env(root), args=('/mnt/us/documents',))
    pic, after, wake = load(root, 'pic'), load(root, 'after_shot'), load(root, 'wake')
    s = r.shot()
    check('files hidden: screenshot taken', s is not None and '1072 1448' in s, 'shot PATH 1072 1448', s)
    if s:
        shot, _ = common.read_png(s.split()[1])
        check('files hidden: screenshot holds the picture rows 0..39, not the bar', not is_bar(shot) and
              common.pic_diff(shot, pic, 0, 39) == '')
    check('files hidden: screenshot leaves the hidden picture as it was', not is_bar(after) and
          common.pic_diff(pic, after, 0, H - 1) == '')
    check('files hidden: wake restores the hidden picture without bar rows', not is_bar(wake) and
          common.pic_diff(pic, wake, 0, H - 1) == '')


def test_files_home_and_fresh():
    root = files_root('bw')
    script = open_picture_script(root) + ['swipe 500 1430 500 1280 150', 'wait 100']
    r = run(FILES, script, files_env(root), args=('/mnt/us/documents',))
    check('files hidden: flick up from the bottom goes Home (exit 13)', r.code == 13 and 'exit 13' in r.lines,
          13, r.code)
    r2 = run(FILES, ['wait 150', dump(root, 'fresh')], files_env(root), args=('/mnt/us/documents',))
    check('files: a fresh start after Home has no bar (rows 0..39 blank)', blank_top(load(root, 'fresh')))


# ---- Web --------------------------------------------------------------------------------------------------------------

class FakeMac:
    """Accepts connections, answers the hello with ok, sends a frame whose top 40 rows are black, and answers look."""

    def __init__(self):
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(('127.0.0.1', 0))
        self.port = self.sock.getsockname()[1]
        self.sock.listen(5)
        self.sock.settimeout(0.05)
        self.hellos, self.lines = [], []
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._accept, daemon=True)
        self.thread.start()

    def _accept(self):
        while not self.stop.is_set():
            try:
                c, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=self._handle, args=(c,), daemon=True).start()

    def _handle(self, c):
        c.settimeout(0.1)
        buf = b''
        try:
            while b'\n' not in buf:
                d = c.recv(4096)
                if not d:
                    return
                buf += d
            hello, buf = buf.split(b'\n', 1)
            with self.lock:
                self.hellos.append(hello + b'\n')
            c.sendall(b'ok\n')
            vw, vh = 1072, 1384
            top = b'\xff' * (vw // 8 * 40)
            rest = b'\x00' * (vw // 8 * (vh - 40))
            c.sendall(f'frame 1 0 0 {vw} {vh} raw {len(top) + len(rest)}\n'.encode() + top + rest)
            c.sendall(b'state back=0 forward=0 reader=0 canread=0 zoom=2.0 loading=0\n')
            while not self.stop.is_set():
                try:
                    d = c.recv(4096)
                except socket.timeout:
                    continue
                if not d:
                    break
                buf += d
                while b'\n' in buf:
                    line, buf = buf.split(b'\n', 1)
                    with self.lock:
                        self.lines.append(line.decode(errors='replace'))
                    if line == b'look':
                        c.sendall(b'state back=0 forward=0 reader=0 canread=0 zoom=2.0 loading=0\n')
        except OSError:
            pass
        finally:
            try:
                c.close()
            except OSError:
                pass

    def close(self):
        self.stop.set()
        try:
            self.sock.close()
        except OSError:
            pass
        self.thread.join(timeout=1)


def web_root():
    return make_root('web')


def web_env(root, port):
    return {'SIM_ROOT': root, 'INK_WEB_PORT': str(port)}


def online_run(script, root, timeout=40):
    mac = FakeMac()
    try:
        r = run(WEB, script, web_env(root, mac.port), timeout=timeout)
    finally:
        mac.close()
    return r, mac


def open_web_script(root):
    return ['wait 800', dump(root, 'on')]


def test_web_offline_and_hello():
    root = web_root()
    # offline: choose a port where nobody listens
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    r = run(WEB, ['wait 400', dump(root, 'off')], web_env(root, port))
    off = load(root, 'off')
    check('web offline: no bar in the app (rows 0..39 blank)', blank_top(off) and r.has_refresh(top=0, bottom=39, wf='A2'))
    check('web offline: offline page refreshes rows 40..1447', r.has_refresh(top=40, bottom=H - 1, wf='GC16'))

    r2, mac = online_run(open_web_script(root) + ['tap 500 20', 'wait 200', 'keys', 'wait 100'], root)
    on = load(root, 'on')
    check('web: hello says the new height 1384', mac.hellos and mac.hellos[0] == b'alpine 1 web 1072 1384\n',
          b'alpine 1 web 1072 1384\n', mac.hellos)
    check('web: browser view hides the shell bar; its own bar is the top 64 rows and the page starts at row 64',
          on is not None and not is_bar(on) and any(v < 128 for y in range(64) for v in on.row(y)) and
          all(v == 0 for y in range(64, 104) for v in on.row(y)))
    check('web: browser view refreshes the whole screen', r2.has_refresh(top=0, bottom=H - 1, wf='GC16'))
    check('web: a tap in rows 0..39 is the browser bar\'s (Address opens the keys), not the page',
          any(l.startswith('key ') for l in r2.lines) and not any(l.startswith(('page ', 'touch ')) for l in mac.lines),
          'keys on screen, no page or touch line', mac.lines[:8])


def test_web_minute_hidden():
    root = web_root()
    script = open_web_script(root) + ['battery 50', 'wait 61000', dump(root, 'after')]
    r, mac = online_run(script, root)
    before, after = load(root, 'on'), load(root, 'after')
    check('web hidden: minute and battery change draw no bar', r.count_refresh(top=0, bottom=39) == 1,
          '1 bar refresh (the one before hiding)', r.count_refresh(top=0, bottom=39))
    check('web hidden: page unchanged after a minute', common.pic_diff(before, after, 0, H - 1) == '')


def test_web_peek_and_limits():
    root = web_root()
    script = open_web_script(root) + [
        'down 500 0', 'wait 20', 'move 500 24', 'wait 20', 'up', 'wait 100', dump(root, 'p24'),
        'wait 2800', dump(root, 'p24_still'), 'wait 300', dump(root, 'p24_after'),
        'down 500 0', 'wait 20', 'move 500 119', 'wait 20', 'up', 'wait 100', dump(root, 'p119'),
        'wait 3100', dump(root, 'p119_after'),
        'down 900 0', 'wait 20', 'move 900 120', 'wait 20', 'up', 'wait 120', dump(root, 'panel'),
        'tap 500 1000', 'wait 120', dump(root, 'panel_closed'),
        'down 300 0', 'wait 20', 'move 300 120', 'wait 20', 'up', 'wait 120', dump(root, 'glance'),
        'tap 500 1000', 'wait 120', dump(root, 'glance_closed'),
    ]
    r, mac = online_run(script, root)
    on = load(root, 'on')
    check('web: a 24 px pull shows no bar and leaves the page as it was', not is_bar(load(root, 'p24')) and
          common.pic_diff(on, load(root, 'p24'), 0, H - 1) == '')
    check('web: still no bar at 2.9 s', common.pic_diff(on, load(root, 'p24_still'), 0, H - 1) == '')
    check('web: no bar after 3.2 s, page unchanged', not is_bar(load(root, 'p24_after')) and
          common.pic_diff(on, load(root, 'p24_after'), 0, H - 1) == '')
    check('web: a 119 px pull shows no bar', not is_bar(load(root, 'p119')) and not is_bar(load(root, 'p119_after')) and
          common.pic_diff(on, load(root, 'p119'), 0, H - 1) == '' and common.pic_diff(on, load(root, 'p119_after'), 0, H - 1) == '')
    check('web: 120 px right opens the Control Panel', r.has_refresh(top=64, bottom=503, wf='A2', wait=1))
    check('web: panel closes back to the hidden page', not is_bar(load(root, 'panel_closed')) and
          common.pic_diff(on, load(root, 'panel_closed'), 0, H - 1) == '')
    check('web: 120 px left opens Glance', r.has_refresh(top=40, bottom=439, wf='A2', wait=1))
    check('web: Glance closes back to the hidden page', not is_bar(load(root, 'glance_closed')) and
          common.pic_diff(on, load(root, 'glance_closed'), 0, H - 1) == '')
    check('web: no bar-only refresh comes after the start (no peek, no top bar)',
          r.count_refresh(top=0, bottom=39, wf='A2') == 1 and not r.has_refresh(top=0, bottom=39, wf='GC16'),
          1, r.count_refresh(top=0, bottom=39, wf='A2'))


def test_web_23_is_tap():
    root = web_root()
    script = open_web_script(root) + [
        'down 500 0', 'wait 20', 'move 500 23', 'wait 20', 'up', 'wait 200', 'keys', 'wait 100', dump(root, 'p23'),
    ]
    r, mac = online_run(script, root)
    check('web: 23 px pull in the top bar is the app\'s tap (Address opens the keys), not a peek',
          any(l.startswith('key ') for l in r.lines) and not any(l.startswith(('page ', 'touch ')) for l in mac.lines),
          'keys on screen, no page or touch line', mac.lines[:8])
    check('web: 23 px pull draws no shell bar', not is_bar(load(root, 'p23')) and
          r.count_refresh(top=0, bottom=39) == 1)


def test_web_screenshot_sleep_home():
    root = web_root()
    shot_script = [
        'slot 0', 'down 300 600', 'wait 20', 'slot 1', 'down 500 620', 'wait 20',
        'slot 0', 'move 300 660', 'wait 10', 'slot 1', 'move 500 680', 'wait 10',
        'slot 0', 'up', 'wait 10', 'slot 1', 'up', 'wait 10', 'slot 0', 'wait 600',
        dump(root, 'after_shot'),
    ]
    script = open_web_script(root) + shot_script + ['power', 'wait 600', dump(root, 'wake')]
    r, mac = online_run(script, root)
    on, after, wake = load(root, 'on'), load(root, 'after_shot'), load(root, 'wake')
    s = r.shot()
    check('web hidden: screenshot taken', s is not None and '1072 1448' in s, 'shot PATH 1072 1448', s)
    if s:
        shot, _ = common.read_png(s.split()[1])
        check('web hidden: screenshot holds the page rows 0..39, not the bar', not is_bar(shot) and
              common.pic_diff(shot, on, 0, 39) == '')
    check('web hidden: screenshot leaves the hidden page as it was', not is_bar(after) and
          common.pic_diff(on, after, 0, H - 1) == '')
    check('web hidden: wake restores the hidden page without bar rows', not is_bar(wake) and
          r.has_refresh(top=0, bottom=H - 1, wf='GC16', full=1, wait=1))
    # Home from the hidden view exits 13; a fresh start shows the bar
    r2, mac2 = online_run(open_web_script(root) + ['swipe 500 1430 500 1280 150', 'wait 100'], root)
    check('web hidden: flick up from the bottom goes Home (exit 13)', r2.code == 13 and 'exit 13' in r2.lines,
          13, r2.code)
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    r3 = run(WEB, ['wait 400', dump(root, 'fresh')], web_env(root, port))
    check('web: a fresh start after Home has no bar (rows 0..39 blank)', blank_top(load(root, 'fresh')))


def main():
    for p in (BOOKS, FILES, WEB):
        if not os.path.isfile(p):
            print(f'missing {p}: build with apps/build.sh simapp NAME', file=sys.stderr)
            sys.exit(2)
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_') and callable(v)]
    want = sys.argv[1:]
    for t in tests:
        if want and not any(w in t.__name__ for w in want):
            continue
        try:
            t()
        except Exception as ex:
            check(f'{t.__name__}: did not finish', False, 'no exception', repr(ex))
            import traceback
            traceback.print_exc()
    print(f'{CHECKS} checks, {len(FAILS)} failed', flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == '__main__':
    main()
