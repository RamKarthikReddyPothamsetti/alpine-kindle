#!/usr/bin/env python3
"""Tests for Books with the top bar hidden while reading, written from the contract in TASK.md only.

Runs the Mac stand-in SIM_DIR/sim-books (apps/build.sh simapp books) with test_books.py's coded page renderer (and adds
the words command for highlights and notes). A white glance.bit is put in the shell copy so Glance opens.
Do not set INK_BAR_STAYS.

    python3 apps/tests/test_books_bar.py               all checks
    python3 apps/tests/test_books_bar.py t2 t4         only the tests whose name starts with one of these words
    python3 apps/tests/test_books_bar.py --part 1/2    a part of them

Prints each failed check with the command that repeats the run, then "N checks, M failed".
Exit code: 0 all passed, 1 some failed, 2 the stand-in is missing. Environment: see common.py. Standard library only.
"""
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
from common import W, H, BAR, SIM_DIR
import test_books as tb

APP = tb.APP
WORK = common.work_dir('booksbar')
tb.WORK = WORK
GLANCE = bytes(134 * 400)  # white Glance sheet, as other tests hand the shell
SHELL = common.shell_copy(WORK, 'shell', glance=GLANCE)
tb.SHELL = SHELL
PAGE_H = H - 58            # rows 0..1389 above the 58-row footer
VIEW = PAGE_H
BOOK, PDF = tb.BOOK, tb.PDF
CHECKS, FAILS = 0, []
LOCK = threading.Lock()
WHITE = b'\xff' * W
STATE = [10, 39]           # a stable place: page 10 of 39 (renderer gives 39 pages for 40 at height 1390)

# words on page 0 of the highlight/note book: (line, x0, y0, x1, y1, text), written from the test's words command
WORDS = [[0, 100, 300, 200, 350, 'alpha'], [0, 240, 300, 360, 350, 'beta'], [0, 380, 300, 500, 350, 'gamma'],
         [0, 520, 300, 660, 350, 'delta'], [1, 100, 420, 200, 470, 'epsilon'], [1, 240, 420, 380, 470, 'zeta'],
         [1, 380, 420, 520, 470, 'eta'], [2, 100, 540, 240, 590, 'theta'], [2, 280, 540, 420, 590, 'iota'],
         [2, 460, 540, 620, 590, 'kappa']]
BOOKS_WORDS = {'b.epub': {'pages': 40, 'wordpages': {'0': WORDS, '*': []}}}
HKEYS = {}


def check(name, ok, expected=None, got=None, run=None):
    global CHECKS
    with LOCK:
        CHECKS += 1
        if not ok:
            msg = name if expected is None and got is None else f'{name}: expected {expected}; got {got}'
            FAILS.append(msg)
            print('FAIL ' + msg + (f'\n     repeat: {run.repeat}' if run else ''), flush=True)
    return bool(ok)


# ---- the renderer also answers `words` and draws a plain white page for the highlight/note books -------------------------

WORDS_BRANCH = """    elif f[0] == 'words':
        page = int(f[1])
        wm = bk.get('wordpages', {}) if bk else {}
        for ln, x0, y0, x1, y1, tx in wm.get(str(page), wm.get('*', [])):
            note('w %d %d %s' % (page, ln, tx))
            out('w', ln, '%.1f' % x0, '%.1f' % y0, '%.1f' % x1, '%.1f' % y1, tx)
        out('ok')
"""
tb.HELPER = tb.HELPER.replace("    elif f[0] == 'text':", WORDS_BRANCH + "    elif f[0] == 'text':")
tb.HELPER = tb.HELPER.replace(
    "        if bk.get('reflow', 1):\n"
    "            pw, ph, c = w, h, min(of('content', p, [1350]), h)\n"
    "            px = b''.join(bytes(cells(p, y, 80, pw)) for y in range(c)) + b'\\xff' * (pw * (ph - c))",
    "        if 'wordpages' in bk:\n"
    "            pw, ph = w, h\n"
    "            px = b'\\xff' * (pw * ph)\n"
    "        elif bk.get('reflow', 1):\n"
    "            pw, ph, c = w, h, min(of('content', p, [1350]), h)\n"
    "            px = b''.join(bytes(cells(p, y, 80, pw)) for y in range(c)) + b'\\xff' * (pw * (ph - c))")


def pmap(fn, items):
    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(fn, items))


def base_run(name, script, books=None, state=None, scroll=None, old=None, args=(BOOK,), live=None, timeout=60):
    if books is None and old is None:
        books = {'b.epub': {'pages': 40}}
    return tb.Run(name, script, books, state, scroll, old=old, args=args, live=live, timeout=timeout)


# ---- reading the screen -------------------------------------------------------------------------------------------------

def is_bar(d):
    """The bar's top rows: a wavy hand-drawn dark line across the width near row 36, and mostly white rows above it."""
    if d is None or d.w != W or d.h != H:
        return False
    line = any(sum(1 for v in d.row(y) if v < 128) > 0.75 * W for y in range(30, 40))
    white = sum(1 for y in range(30) for v in d.row(y) if v == 255)
    return line and white > 0.7 * W * 30


def blank_top(d):
    """No bar in an app: rows 0..39 of an inset page stay blank white."""
    return d is not None and all(v == 255 for y in range(BAR) for v in d.row(y))


def page_rows(d):
    """Decode rows 0..1389 of the page area like test_books.rows, for a reflowable book."""
    if not d:
        return None
    out = []
    for y in range(PAGE_H):
        r = d.row(y)
        if r == WHITE:
            out.append('w')
            continue
        x0 = next((x for x in range(W) if r[x] < 128), 0)
        b = ''.join('1' if x0 + 24 * i + 12 < W and r[x0 + 24 * i + 12] < 128 else '0' for i in range(31))
        if b[0] == b[30] == '1' and '0' in b and r[x0 - 1] > 127:
            out.append((int(b[1:3], 2), int(b[3:6], 2), int(b[6:17], 2), int(b[17:30], 2)))
        else:
            out.append('g' if len(set(r)) <= 2 and min(r) > 0 else '?')
    return out


def first(v):
    return next((t for t in v if isinstance(t, tuple)), None) if v else None


def open_h(r):
    logs = r.log('<- open')
    try:
        return int(logs[0].split('\t')[3])
    except (IndexError, ValueError):
        return None


def has_refresh(r, top, bottom, wf, wait):
    return any(x[0] == top and x[1] == bottom and x[2] == wf and x[4] == wait for x in r.refreshes())


def pull(x, delta, y0=0):
    return [f'down {x} {y0}', 'wait 20', f'move {x} {y0 + delta}', 'wait 20', 'up']


def word_box(w):
    return (w[1] + w[3]) // 2, (w[2] + w[4]) // 2


def hl_select(a, b, ms=650):
    return ['wait 600', f'down {a[0]} {a[1]}', f'wait {ms}', f'move {b[0]} {b[1]}', 'wait 130', 'up', 'wait 650']


def shade(d, w):
    return d.row(w[2] + 12)[w[1] + 12] if d else None


def dot(d, w):
    return d.row(w[2] + 4)[w[3] + 7] if d else None


def read_notes(r):
    p = r.at('mnt/us/linux/reader/' + tb.NAMES[BOOK][:-4] + '.notes')
    try:
        text = open(p, errors='replace').read()
    except OSError:
        return []
    out = []
    for l in text.splitlines():
        f = l.split('\t')
        if len(f) >= 4 and f[0] == 'h':
            try:
                out.append({'pos': float(f[1]), 'added': int(float(f[2])), 'text': f[3], 'note': f[4] if len(f) > 4 else ''})
            except ValueError:
                pass
    return out


def typ(s, gap=25):
    return [x for c in s for x in (f'tap {HKEYS[c][0]} {HKEYS[c][1]}', f'wait {gap}')]


def learn_keys():
    if HKEYS:
        return
    p = [word_box(w) for w in WORDS]
    r = base_run('keys-learn', ['wait 600'] + hl_select(p[0], p[3]) + ['tap 246 222', 'wait 900',
                               'tap 536 100', 'wait 900', 'tap 667 306', 'wait 900', 'tap 400 370', 'wait 900',
                               'tap 535 212', 'wait 900', 'keys', 'wait 100'],
                 BOOKS_WORDS, tb.state_of(0, 39), 0)
    keys = {}
    for l in r.out:
        m = re.match(r'key (\S+) (\d+) (\d+) (\d+) (\d+)$', l)
        if m:
            a, b, c, d = map(int, m.groups()[1:])
            keys[m[1]] = ((a + c) // 2, (b + d) // 2)
    keys[' '] = keys.get('space')
    HKEYS.update(keys)


def hl_button(a, b):
    """Centre of the Highlight button of the word menu for the selection from word a to word b."""
    return { (0, 3): (246, 222), (0, 1): (159, 222), (2, 3): (385, 222) }[(a, b)]


def add_note(row, text):
    """From the reading page: open the Highlights list, row (0 or 1), Add note, type, Done and Back to the page."""
    return ['tap 536 100', 'wait 900', 'tap 667 306', 'wait 900', f'tap 400 {370 + 176 * row}', 'wait 900',
            'tap 535 212', 'wait 900'] + typ(text) + [f"tap {HKEYS['Done'][0]} {HKEYS['Done'][1]}", 'wait 900',
                                                     'tap 91 83', 'wait 900', 'tap 91 83', 'wait 900']


def shot_script(wait=4000):
    s = ['slot 0', 'down 300 600', 'wait 30', 'slot 1', 'down 500 600', 'wait 20']
    for k in range(1, 5):
        s += ['slot 0', f'move 300 {600 + 20 * k}', 'wait 10', 'slot 1', f'move 500 {600 + 20 * k}', 'wait 10']
    return s + ['slot 0', 'up', 'wait 10', 'slot 1', 'up', 'wait 10', 'slot 0', f'wait {wait}']


# ---- t1: hidden reading page, page count and place, lists and settings -----------------------------------------------------

def t1_reading_hidden():
    """The reading page gets all 1448 rows (page 0..1389 plus footer), paged and scroll, no bar; page count/place at that height."""
    def paged():
        return base_run('lay-paged', ['wait 800', 'look a', 'wait 100'], {'b.epub': {'pages': 40}}, tb.state_of(10, 40), 0)

    def known():
        return base_run('lay-known', ['wait 800', 'look a', 'wait 100'], {'b.epub': {'pages': 40}}, tb.state_of(20, 60), 0)

    def scroll():
        return base_run('lay-scroll', ['wait 800', 'look a', 'wait 100'], {'b.epub': {'pages': 40}},
                        tb.state_of(10, 40, scroll=0.5), 1)

    r, rk, rs = (q() for q in (paged, known, scroll))
    v, vk, vs = (page_rows(x.shots.get('a')) for x in (r, rk, rs))
    check('hidden paged page: laid out for the full 1448-row screen (page area 1390), 40 pages become 39 and page 10 becomes 9, row 0 at row 0, no bar',
          open_h(r) == PAGE_H and v and v[0] == (0, 3, 9, 0) and not is_bar(r.shots.get('a')) and r.state().get('pages') == 39 and
          r.state().get('page') == 9, (PAGE_H, 39, 9, (0, 3, 9, 0)), (open_h(r), r.state(), v[:1] if v else None), r)
    check('known book at hidden height (state 20 of 60): count 39 pages and the place is page 13, drawn at row 0',
          rk.state().get('pages') == 39 and rk.state().get('page') == 13 and vk and vk[0] == (0, 3, 13, 0) and not is_bar(rk.shots.get('a')),
          (39, 13, (0, 3, 13, 0)), (rk.state(), vk[:1] if vk else None), rk)
    ok_s = open_h(rs) == PAGE_H and rs.state().get('pages') == 39 and abs(rs.state().get('scroll', -1) - 0.2375) < .002 and \
        vs and vs[0] == (0, 3, 10, 330) and not is_bar(rs.shots.get('a'))
    check('hidden scroll page: same full-screen height 1390; place 10.5 of 40 becomes page 10 + 0.2375 (row 330), no bar',
          ok_s, f'h {PAGE_H}, page 10, scroll 0.2375, row (0,3,10,330)', (open_h(rs), rs.state(), vs[:1] if vs else None), rs)


def t1_list_height_and_hiding():
    """A list has no bar and uses the full 1448-row screen; opening the book from it lays the page for 1448 (1390 rows)."""
    r = base_run('lib-open', ['wait 700', 'look lib', 'tap 400 270', 'wait 800', 'look read', 'wait 100'], {'b.epub': {'pages': 40}},
                 None, 0, args=())
    lib, read = r.shots.get('lib'), r.shots.get('read')
    below = bool(lib) and any(any(v < 128 for v in lib.row(y)) for y in range(BAR, H))
    bottom = bool(lib) and any(any(v < 128 for v in lib.row(y)) for y in range(H - 40, H))
    check('library list uses the full 1448-row screen with no bar; opening the book lays the page 1390 rows (39 pages)',
          not is_bar(lib) and below and bottom and not is_bar(read) and open_h(r) == PAGE_H and r.state().get('pages') == 39 and r.state().get('page') == 0 and
          page_rows(read) and page_rows(read)[0] == (0, 3, 0, 0),
          (True, True, PAGE_H, 39, (0, 3, 0, 0)), (is_bar(lib), below, bottom, is_bar(read), open_h(r), r.state()), r)
    check('library list: rows 0..39 are blank', blank_top(lib), run=r)


def t1_lists_and_settings():
    """Bookmarks and Highlights lists and text settings have no bar; Back returns to the same page; Contents is gone."""
    b = tb.BTN['epub']
    c = lambda p: ((p[0] + p[2]) // 2, (p[1] + p[3]) // 2)
    menus = {'bookmarks': [f'tap {c(b["marks"])[0]} {c(b["marks"])[1]}'],
             'highlights': ['tap 667 306'], 'settings': ['tap 898 74']}

    def one(name):
        s = ['wait 800', 'look before', 'tap 500 20', 'wait 700'] + menus[name] + ['wait 900', 'look open', 'tap 68 115', 'wait 700', 'look back', 'wait 100']
        st = tb.state_of(10, 39, marks=(3, 7)) if name == 'bookmarks' else tb.state_of(10, 39)
        return name, base_run('scr-' + name, s, {'b.epub': {'pages': 40}}, st, 0)

    for name, r in pmap(one, list(menus)):
        before, opened, back = (r.shots.get(k) for k in ('before', 'open', 'back'))
        check(f'{name}: no bar is shown; Back returns to the same page unchanged',
              not is_bar(opened) and not is_bar(back) and before and back and common.pic_diff(before, back) == '' and r.clean,
              'no bar, then the same page', (is_bar(opened), is_bar(back), common.pic_diff(before, back) if before and back else None), r)
        check(f'{name}: rows 0..39 are blank', blank_top(opened), run=r)
    r = base_run('scr-contents-gone', ['wait 800', 'look before', 'tap 500 20', 'wait 700', 'look menu', 'tap 157 306', 'wait 700',
                                       'look after', 'wait 100'], {'b.epub': {'pages': 40}}, tb.state_of(10, 39), 0)
    before, menu, after = (r.shots.get(k) for k in ('before', 'menu', 'after'))
    check('contents: there is no Contents button; its old place leaves the menu as it was and opens no list',
          r.clean and before and menu and after and not is_bar(menu) and not is_bar(after) and
          common.pic_diff(menu, after) == '' and common.pic_diff(before, menu) != '', 'menu unchanged, no bar',
          (common.pic_diff(before, menu), common.pic_diff(menu, after), is_bar(after)), r)


# ---- t1: tap zones ---------------------------------------------------------------------------------------------------------

def t1_tap_zones():
    """Top/bottom taps in hidden pages belong to the page as before, paged and scroll."""
    def paged_top():
        return base_run('tz-p-top', ['wait 700', 'tap 500 20', 'wait 1200', 'look a', 'wait 100'], {'b.epub': {'pages': 40}}, tb.state_of(10, 39), 0)

    def paged_bottom(x, y):
        return base_run(f'tz-p-{x}-{y}', ['wait 700', f'tap {x} {y}', 'wait 1200', 'look a', 'wait 100'],
                        {'b.epub': {'pages': 40}}, tb.state_of(10, 39), 0)

    def scroll_case(tag, x, y):
        return base_run('tz-s-' + tag, ['wait 700', f'tap {x} {y}', 'wait 1200', 'look a', 'wait 100'],
                        {'b.epub': {'pages': 40}}, tb.state_of(10, 39, scroll=0.0), 1)

    rt = paged_top()
    check('paged top rows hidden: a tap at (500, 20) belongs to the page and opens the menu, place unchanged',
          tb.menu(rt.shots.get('a')) and rt.state().get('page') == 10 and rt.clean, 'menu, page 10', (tb.menu(rt.shots.get('a')), rt.state()), rt)

    bot = [(x, y) for x in (900, 100) for y in (1300, 1389)]
    results = pmap(lambda c: paged_bottom(*c), bot)
    ok_b = True
    detail = []
    for (x, y), r in zip(bot, results):
        want = 11 if x > W // 2 else 9
        v = page_rows(r.shots.get('a'))
        good = r.state().get('page') == want and v and v[0] == (0, 3, want, 0) and not is_bar(r.shots.get('a')) and r.clean
        ok_b = ok_b and good
        if not good:
            detail.append((x, y, r.state(), v[:1] if v else None))
    check('paged bottom rows (y 1300 and 1389, left/right): taps turn the page as before', ok_b, 'page 11 on the right, 9 on the left', detail, results[0])

    sc = {tag: scroll_case(tag, x, y) for tag, x, y in
          (('top', 500, 20), ('bottom-near', 500, 1270), ('bottom-edge', 500, 1389), ('back', 500, 190), ('middle', 500, 700))}
    check('scroll top rows hidden: a tap at (500, 20) belongs to the page and opens the menu, place unchanged',
          tb.menu(sc['top'].shots.get('a')) and sc['top'].state().get('page') == 10 and sc['top'].state().get('scroll') == 0.0,
          'menu, same place', (tb.menu(sc['top'].shots.get('a')), sc['top'].state()), sc['top'])

    def frow(r):
        return first(page_rows(r.shots.get('a')))
    check('scroll last 120 px of the page: taps at y 1270 and 1389 go on by the view less 80 rows (1310)',
          frow(sc['bottom-near']) == (0, 3, 10, 1310) and frow(sc['bottom-edge']) == (0, 3, 10, 1310), (0, 3, 10, 1310),
          (frow(sc['bottom-near']), frow(sc['bottom-edge'])), sc['bottom-edge'])
    check('scroll tap in rows 150..269 (y 190): goes back by the view less 80 rows (to page 9 row 80)',
          frow(sc['back']) == (0, 3, 9, 80), (0, 3, 9, 80), frow(sc['back']), sc['back'])
    check('scroll tap in the middle (500, 700): opens the menu, moves nothing',
          tb.menu(sc['middle'].shots.get('a')) and sc['middle'].state().get('page') == 10 and sc['middle'].state().get('scroll') == 0.0,
          'menu, page 10, scroll 0', (tb.menu(sc['middle'].shots.get('a')), sc['middle'].state()), sc['middle'])


# ---- t2: the short pull (peek) and its limits, the long pull, bar taps ----------------------------------------------------

def t2_peek_limits():
    """23 px is a tap, 24 px peeks, 119 px peeks then returns, 120 px opens Glance left or the Control Panel right."""
    def case(name, script):
        return name, base_run('pk-' + name, script, {'b.epub': {'pages': 40}}, tb.state_of(10, 39), 0)

    def mk(name):
        common_head = ['wait 800', 'look before']
        if name == '23':
            return common_head + pull(300, 23) + ['wait 120', 'look a', 'wait 100']
        if name == '24':
            return common_head + pull(300, 24) + ['wait 120', 'look a', 'wait 100']
        if name == '119':
            return common_head + pull(900, 119) + ['wait 120', 'look a', 'wait 3300', 'look b', 'wait 100']
        if name == 'start10':
            return common_head + pull(500, 70, y0=10) + ['wait 120', 'look a', 'wait 100']
        return common_head + pull(300 if name == 'glance' else 900, 120) + ['wait 150', 'look a', 'wait 100']

    names = ['23', '24', '119', 'start10', 'glance', 'panel']
    results = dict(pmap(lambda n: case(n, mk(n)), names))
    r23 = results['23']
    check('23 px pull from the top edge: below 24, not a peek; it is the app\'s tap (opens the menu), no bar',
          not is_bar(r23.shots.get('a')) and tb.menu(r23.shots.get('a')) and r23.clean, 'menu, no bar',
          (is_bar(r23.shots.get('a')), tb.menu(r23.shots.get('a'))), r23)
    r24 = results['24']
    check('24 px pull from the top edge (left two thirds): no bar appears and the page stays as before',
          not is_bar(r24.shots.get('a')) and common.pic_diff(r24.shots.get('before'), r24.shots.get('a')) == '' and r24.clean,
          'no bar, same page', (is_bar(r24.shots.get('a')), common.pic_diff(r24.shots.get('before'), r24.shots.get('a'))), r24)
    r119 = results['119']
    check('119 px pull from the top edge (right third): no bar appears, then or after 3 s',
          not is_bar(r119.shots.get('a')) and not is_bar(r119.shots.get('b')) and
          common.pic_diff(r119.shots.get('before'), r119.shots.get('a')) == '' and common.pic_diff(r119.shots.get('before'), r119.shots.get('b')) == '',
          'no bar, same page', (is_bar(r119.shots.get('a')), is_bar(r119.shots.get('b'))), r119)
    rst = results['start10']
    check('short pull starting on row 10 and ending 70 px lower (in the first rows): no bar appears and nothing changes',
          not is_bar(rst.shots.get('a')) and common.pic_diff(rst.shots.get('before'), rst.shots.get('a')) == '', 'no bar, same page',
          (is_bar(rst.shots.get('a')), common.pic_diff(rst.shots.get('before'), rst.shots.get('a'))), rst)
    rg, rp = results['glance'], results['panel']
    check('120 px pull in the left two thirds (x 300): opens Glance as before, not the bar',
          has_refresh(rg, 40, 439, 'A2', 1) and not is_bar(rg.shots.get('a')), 'Glance refresh rows 40..439', rg.refreshes(), rg)
    check('120 px pull in the right third (x 900): opens the Control Panel as before, not the bar',
          has_refresh(rp, 64, 503, 'A2', 1) and not is_bar(rp.shots.get('a')), 'panel refresh rows 64..503', rp.refreshes(), rp)


def t2_peek_and_return():
    """A short pull no longer shows a bar: the page stays exactly as it was."""
    s = ['wait 800', 'look before'] + pull(300, 60) + ['wait 100', 'look peek', 'wait 2800', 'look still', 'wait 300', 'look after', 'wait 100']
    r = base_run('peek-time', s, {'b.epub': {'pages': 40}}, tb.state_of(10, 39), 0)
    b, p, st, a = (r.shots.get(k) for k in ('before', 'peek', 'still', 'after'))
    check('short pull (60 px): no bar is shown and the whole page is unchanged',
          not is_bar(p) and common.pic_diff(b, p) == '', 'no bar, same page',
          (is_bar(p), common.pic_diff(b, p)), r)
    check('at 2.94 s there is still no bar and no change', not is_bar(st) and common.pic_diff(b, st) == '', 'same page', is_bar(st), r)
    check('by 3.24 s no bar row is left, the whole page is as before, place unchanged',
          not is_bar(a) and common.pic_diff(b, a) == '' and r.state().get('page') == 10 and r.state().get('pages') == 39, 'the same page',
          (is_bar(a), common.pic_diff(b, a), r.state()), r)


def t2_bar_taps():
    """There is no bar: a tap at the top of the page belongs to the reading page and opens its menu."""
    r = base_run('bar-left', ['wait 800', 'look before'] + pull(300, 60) + ['wait 100', 'tap 60 20', 'wait 200', 'look after', 'wait 100'],
                 {'b.epub': {'pages': 40}}, tb.state_of(10, 39), 0)
    a = r.shots.get('after')
    check('a tap at the top left after a short pull is the page\'s own: it opens the menu and does not leave (no Home exit)',
          r.exit is None and r.clean and a is not None and not is_bar(a) and tb.menu(a) and r.state().get('page') == 10,
          'menu, no bar, no exit', (r.exit, is_bar(a), tb.menu(a)), r)
    s = ['wait 800', 'look before'] + pull(300, 60) + ['wait 100', 'tap 500 20', 'wait 150', 'look during', 'wait 3200', 'look after',
                                                       'tap 500 1200', 'wait 700', 'look closed', 'wait 100']
    q = base_run('bar-mid', s, {'b.epub': {'pages': 40}}, tb.state_of(10, 39), 0)
    d, b, a, c = (q.shots.get(k) for k in ('during', 'before', 'after', 'closed'))
    check('a tap in the top middle opens the page menu (nothing swallows it); it stays until tapped away, then the page is unchanged',
          q.clean and d is not None and a is not None and c is not None and not is_bar(d) and not is_bar(a) and tb.menu(d) and tb.menu(a) and
          not tb.menu(c) and common.pic_diff(b, c) == '' and q.state().get('page') == 10,
          'menu stays, then the same page', (is_bar(d), tb.menu(d), is_bar(a), tb.menu(a), tb.menu(c), common.pic_diff(b, c)), q)


# ---- t3: long pull (2/3 split, closes), Home flick, sleep and wake while hidden --------------------------------------------

def t3_sheets_home_sleep():
    """Glance/Control Panel split and close back to the hidden page; the bottom flick goes Home; sleep and wake keep the page."""
    def sheet(x, tag):
        s = ['wait 800', 'look before'] + pull(x, 120) + ['wait 150', 'look open', 'wait 200', 'tap 500 1000', 'wait 600', 'look closed', 'wait 100']
        return base_run('sh-' + tag, s, {'b.epub': {'pages': 40}}, tb.state_of(10, 39), 0)

    rg = sheet(300, 'glance')
    rp = sheet(900, 'panel')
    gl, pl = rg.shots.get('closed'), rp.shots.get('closed')
    check('Glance (long pull left) closes back to the identical hidden page, no bar, place unchanged',
          has_refresh(rg, 40, 439, 'A2', 1) and not is_bar(gl) and gl and common.pic_diff(rg.shots.get('before'), gl) == '' and rg.state().get('page') == 10 and rg.clean,
          'same page', (common.pic_diff(rg.shots.get('before'), gl) if gl else None, rg.state()), rg)
    check('Control Panel (long pull right) closes back to the identical hidden page, no bar, place unchanged',
          has_refresh(rp, 64, 503, 'A2', 1) and not is_bar(pl) and pl and common.pic_diff(rp.shots.get('before'), pl) == '' and rp.state().get('page') == 10 and rp.clean,
          'same page', (common.pic_diff(rp.shots.get('before'), pl) if pl else None, rp.state()), rp)
    r714 = sheet(714, 'x714')
    r715 = sheet(715, 'x715')
    # sheet() closes both; its open refresh is already in r.refreshes()
    check('the long pull split is the left two thirds (x 714 opens Glance) and right third (x 715 opens the Control Panel)',
          has_refresh(r714, 40, 439, 'A2', 1) and has_refresh(r715, 64, 503, 'A2', 1), 'Glance at 714, panel at 715',
          (r714.refreshes()[-2:], r715.refreshes()[-2:]), r714)
    # Home flick from the bottom edge, paged and scroll.
    h1 = base_run('home-p', ['wait 800', 'tap 900 700', 'wait 1200', 'swipe 500 1430 500 1280 150', 'wait 100'],
                  {'b.epub': {'pages': 40}}, tb.state_of(10, 39), 0)
    h2 = base_run('home-s', ['wait 800', 'swipe 500 1200 500 600 300', 'wait 1000', 'swipe 500 1430 500 1280 150', 'wait 100'],
                  {'b.epub': {'pages': 40}}, tb.state_of(10, 39), 1)
    check('flick up from the bottom edge still goes Home (exit 13), paged and scroll',
          h1.exit == 13 and h2.exit == 13 and h1.clean and h2.clean, 13, (h1.exit, h2.exit), h1)
    # Sleep and wake while hidden.
    s1 = base_run('sleep-p', ['wait 800', 'look before', 'wake 500', 'power', 'wait 4000', 'look after', 'wait 100'],
                  {'b.epub': {'pages': 40}}, tb.state_of(10, 39), 0)
    s2 = base_run('sleep-s', ['wait 800', 'look before', 'wake 500', 'power', 'wait 4000', 'look after', 'wait 100'],
                  {'b.epub': {'pages': 40}}, tb.state_of(10, 39), 1)
    ok_p = 'sleep' in s1.out and 'wake' in s1.out and common.pic_diff(s1.shots.get('before'), s1.shots.get('after')) == '' and \
        not is_bar(s1.shots.get('after')) and s1.state().get('page') == 10 and s1.clean
    ok_s = 'sleep' in s2.out and 'wake' in s2.out and common.pic_diff(s2.shots.get('before'), s2.shots.get('after')) == '' and \
        not is_bar(s2.shots.get('after')) and s2.state().get('page') == 10 and s2.clean
    check('sleep and wake while hidden (paged and scroll): the same page rows, no bar left, place unchanged',
          ok_p and ok_s, 'same page, no bar, place kept',
          (ok_p, ok_s, s1.state(), s2.state()), s1)


# ---- t4: notes and highlights made before and after the bar came and went ------------------------------------------------

def t4_marks_notes_events():
    """A highlight and a note created before peek, sheet, sleep/wake and screenshot stay on the same words and lines."""
    p = [word_box(w) for w in WORDS]
    events = {'peek': pull(300, 60) + ['wait 3400'],
              'panel': ['down 900 0', 'wait 20', 'move 900 120', 'wait 20', 'up', 'wait 200', 'tap 500 1000', 'wait 600'],
              'sleep': ['wake 500', 'power', 'wait 4000'],
              'screenshot': shot_script(4000)}

    def one(name):
        tap = hl_button(0, 3)
        s = ['wait 600'] + hl_select(p[0], p[3]) + [f'tap {tap[0]} {tap[1]}', 'wait 900'] + add_note(0, 'event') + \
            ['look before'] + events[name] + ['look after', 'wait 200']
        return name, base_run('ev-' + name, s, BOOKS_WORDS, tb.state_of(0, 39, marks=(1, 5)), 0)

    for name, r in pmap(one, list(events)):
        notes = read_notes(r)
        before, after = r.shots.get('before'), r.shots.get('after')
        shades = [shade(after, w) for w in WORDS]
        d = dot(after, WORDS[3])
        shot_ok = True
        if name == 'screenshot':
            m = next((re.match(r'^shot (\S+) 1072 1448$', l) for l in r.out if l.startswith('shot ')), None)
            shot_ok = bool(m)
            if shot_ok:
                try:
                    pic, _ = common.read_png(m[1])
                    shot_ok = not is_bar(pic) and common.pic_diff(pic, before, 0, BAR - 1) == ''
                except Exception:
                    shot_ok = False
        ok = r.clean and len(notes) == 1 and notes[0]['text'] == 'alpha beta gamma delta' and notes[0]['note'] == 'event' and \
            before and after and common.pic_diff(before, after) == '' and not is_bar(after) and shades == [191] * 4 + [255] * 6 and \
            d is not None and d < 80 and r.state().get('marks') == [1, 5] and r.state().get('page') == 0 and shot_ok
        check(f'after {name}: the page, place, bookmark marks, note and its highlighted lines stand as before; no bar row left' +
              ('; the screenshot holds the page rows' if name == 'screenshot' else ''), ok, 'same picture, same words, no bar',
              (r.clean, len(notes), common.pic_diff(before, after) if before and after else None, shades, d, r.state(), shot_ok), r)


def t4_highlight_before_after_peek():
    """A highlight made before the peek, and another made after it, are both on the same words."""
    p = [word_box(w) for w in WORDS]
    a1, a2 = hl_button(0, 1), hl_button(2, 3)
    s = ['wait 600'] + hl_select(p[0], p[1]) + [f'tap {a1[0]} {a1[1]}', 'wait 750', 'look before'] + pull(300, 60) + \
        ['wait 3400', 'look after'] + hl_select(p[2], p[3]) + [f'tap {a2[0]} {a2[1]}', 'wait 750', 'look after2', 'wait 200']
    r = base_run('hl-peek', s, BOOKS_WORDS, tb.state_of(0, 39, marks=(2,)), 0)
    before, after, after2 = (r.shots.get(k) for k in ('before', 'after', 'after2'))
    n_after = read_notes(r)
    # after the peek but before the second highlight: read after2 has both; check first run notes by rerunning split? inspect state
    # The first highlight is shown in 'before' and 'after'; 'after2' adds the second on gamma/delta.
    ok1 = before and after and common.pic_diff(before, after) == '' and not is_bar(after) and \
        [shade(after, w) for w in WORDS] == [191, 191] + [255] * 8 and r.state().get('marks') == [2]
    check('a highlight made on alpha beta before the peek stays on those words, same page, no bar left',
          ok1, 'alpha beta shaded, same page', ([shade(after, w) for w in WORDS] if after else None, r.state()), r)
    ok2 = len(n_after) == 2 and [n['text'] for n in n_after] == ['alpha beta', 'gamma delta'] and all(n['note'] == '' for n in n_after) and \
        n_after[0]['pos'] < n_after[1]['pos'] and after2 and [shade(after2, w) for w in WORDS] == [191] * 4 + [255] * 6 and not is_bar(after2)
    check('a highlight made after the peek on gamma delta is saved on those words and both highlights stand on their lines',
          ok2, ['alpha beta', 'gamma delta'], ([(n['text'], n['note']) for n in n_after], [shade(after2, w) for w in WORDS] if after2 else None), r)


def t4_note_before_after_panel():
    """A note made before the Control Panel, and another after it, are still on the same words."""
    p = [word_box(w) for w in WORDS]
    panel = ['down 900 0', 'wait 20', 'move 900 120', 'wait 20', 'up', 'wait 200', 'tap 500 1000', 'wait 600']
    a1, a2 = hl_button(0, 1), hl_button(2, 3)
    s = ['wait 600'] + hl_select(p[0], p[1]) + [f'tap {a1[0]} {a1[1]}', 'wait 900'] + add_note(0, 'first') + \
        ['look before'] + panel + ['look after'] + hl_select(p[2], p[3]) + [f'tap {a2[0]} {a2[1]}', 'wait 900'] + \
        add_note(1, 'second') + ['look after2', 'wait 200']
    r = base_run('note-panel', s, BOOKS_WORDS, tb.state_of(0, 39, marks=(4,)), 0)
    before, after, after2 = (r.shots.get(k) for k in ('before', 'after', 'after2'))
    notes = read_notes(r)
    ok1 = before and after and common.pic_diff(before, after) == '' and not is_bar(after) and \
        [shade(after, w) for w in WORDS] == [191, 191] + [255] * 8 and dot(after, WORDS[1]) is not None and dot(after, WORDS[1]) < 80 and \
        r.state().get('marks') == [4]
    check('a note made on alpha beta before the Control Panel came and went stays on those words, dot and shading at the same lines, no bar left',
          ok1, 'alpha beta shaded with dot, same page', ([shade(after, w) for w in WORDS] if after else None, dot(after, WORDS[1]) if after else None, r.state()), r)
    db, dd = dot(after2, WORDS[1]), dot(after2, WORDS[3])
    ok2 = len(notes) == 2 and [(n['text'], n['note']) for n in notes] == [('alpha beta', 'first'), ('gamma delta', 'second')] and \
        after2 and [shade(after2, w) for w in WORDS] == [191] * 4 + [255] * 6 and db is not None and db < 80 and dd is not None and dd < 80 and \
        not is_bar(after2)
    check('a second note made after the Control Panel on gamma delta is saved on those words and both notes stand on their lines',
          ok2, [('alpha beta', 'first'), ('gamma delta', 'second')],
          ([(n['text'], n['note']) for n in notes], [shade(after2, w) for w in WORDS] if after2 else None), r)


# ---- t5: leaving a book and coming back -----------------------------------------------------------------------------------

def t5_leave_and_return():
    """Leaving the book by Back or Home and coming back shows the same place, paged and scroll."""
    r1 = base_run('leave-back', ['wait 800', 'tap 900 700', 'wait 1200', 'tap 900 700', 'wait 1200', 'look a', 'tap 500 20', 'wait 700',
                                 'tap 68 123', 'wait 900', 'wait 100'], {'b.epub': {'pages': 40}}, tb.state_of(10, 39), 0)
    q1 = base_run('reopen-back', ['wait 800', 'look a', 'wait 100'], old=r1, scroll=None)
    ok1 = r1.exit == 0 and r1.clean and r1.state().get('page') == 12 and q1.state().get('page') == 12 and \
        page_rows(q1.shots.get('a')) == page_rows(r1.shots.get('a')) and not is_bar(q1.shots.get('a'))
    check('leave a book by Back after two page turns, come back: page 12 and the same rows', ok1, (0, 12, 'same rows'),
          (r1.exit, r1.state().get('page'), q1.state().get('page')), q1)

    r2 = base_run('leave-home', ['wait 800', 'tap 900 700', 'wait 1200', 'look a', 'swipe 500 1430 500 1280 150', 'wait 100'],
                  {'b.epub': {'pages': 40}}, tb.state_of(10, 39), 0)
    q2 = base_run('reopen-home', ['wait 800', 'look a', 'wait 100'], old=r2, scroll=None)
    ok2 = r2.exit == 13 and r2.clean and r2.state().get('page') == 11 and q2.state().get('page') == 11 and \
        page_rows(q2.shots.get('a')) == page_rows(r2.shots.get('a')) and not is_bar(q2.shots.get('a'))
    check('leave a book by the bottom flick (Home) after one page turn, come back: page 11 and the same rows', ok2, (13, 11, 'same rows'),
          (r2.exit, r2.state().get('page'), q2.state().get('page')), q2)

    r3 = base_run('leave-scroll', ['wait 800', 'look a', 'swipe 500 1200 500 600 300', 'wait 1200', 'look b', 'tap 500 20', 'wait 700',
                                   'tap 68 123', 'wait 900', 'wait 100'], {'b.epub': {'pages': 40}}, tb.state_of(10, 39), 1)
    q3 = base_run('reopen-scroll', ['wait 800', 'look a', 'wait 100'], old=r3, scroll=None)
    ok3 = r3.exit == 0 and r3.clean and page_rows(r3.shots.get('b')) != page_rows(r3.shots.get('a')) and \
        page_rows(q3.shots.get('a')) == page_rows(r3.shots.get('b')) and q3.state().get('page') == r3.state().get('page') and \
        q3.state().get('scroll') == r3.state().get('scroll') and not is_bar(q3.shots.get('a'))
    check('leave a book by Back in scroll mode and come back: the same rows and the same place', ok3, 'same scroll rows',
          (r3.exit, r3.state(), q3.state()), q3)


# ---- t6: a minute passing while hidden ------------------------------------------------------------------------------------

def t6_minute_hidden():
    """A minute passing (with a battery change) while hidden draws nothing in rows 0..39 of the page."""
    r = base_run('minute', ['wait 800', 'look before', 'battery 50', 'wait 61000', 'look after', 'wait 100'],
                 {'b.epub': {'pages': 40}}, tb.state_of(10, 39), 0)
    refs = r.refreshes()
    full = [x for x in refs if x[0] == 0 and x[1] == H - 1 and x[3] == 1]
    after_page = refs[refs.index(full[0]) + 1:] if full else refs
    check('a minute hidden (and a battery change): nothing is drawn after the page, in rows 0..39 or elsewhere',
          len(refs) == 2 and len(full) == 1 and not after_page, '2 refreshes only (bar, page), none after',
          (len(refs), [x[:4] for x in after_page]), r)
    check('the hidden page after a minute is the same page, same words rows 0..39, place unchanged',
          common.pic_diff(r.shots.get('before'), r.shots.get('after')) == '' and not is_bar(r.shots.get('after')) and
          r.state().get('page') == 10 and r.state().get('pages') == 39 and r.clean, 'same page', (r.state(), is_bar(r.shots.get('after'))), r)


TESTS = [f for n, f in list(globals().items()) if re.match(r't\d_', n)]


def main():
    k, n, names = common.take_part(sys.argv[1:])
    if not os.path.exists(APP):
        print(f'{APP} is missing: apps/build.sh simapp books')
        return 2
    if not tb.discover():
        print('menu discovery failed')
        return 2
    learn_keys()
    for i, t in enumerate(TESTS):
        if i % n == k - 1 and (not names or any(t.__name__.startswith(w) for w in names)):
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
