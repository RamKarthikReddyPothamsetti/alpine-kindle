#!/usr/bin/env python3
"""Tests for Settings (apps/SPEC-1B.md sections 0 and 4), written from the contract before the patch was read.

Runs the Mac stand-in SIM_DIR/sim-settings (apps/build.sh simapp settings) with a script on stdin. The three pages
are driven at the places of the hand-drawn design: Settings has Wi-Fi, Battery and This Kindle rows and Restart and
Power off; Battery has its own page; This Kindle has its own page and the stock screen button.

    python3 apps/tests/test_settings.py            all tests
    python3 apps/tests/test_settings.py t2 t4      only the tests whose name starts with one of these words

Prints each failed check with the command that repeats the run, then "N checks, M failed".
Exit code: 0 all passed, 1 some failed, 2 the stand-in is missing. Environment: see common.py. Standard library only.
"""
import os
import random
import re
import shutil
import stat
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import common
from common import SIM_DIR, W, H, BAR

APP = os.path.join(SIM_DIR, 'sim-settings')
WORK = common.work_dir('settings')
SHELL = common.shell_copy(WORK, 'shell')
SEED = int(os.environ.get('SEED') or 20261220)
CHECKS, FAILS = 0, []

# Real-px rectangles (inclusive, like the dark pixels on the page) of the controls.
RESTART_P = (56, 746, 519, 833)
OFF_P = (552, 746, 1015, 833)
STOCK_P = (56, 904, 1015, 991)
WIFI_P = (56, 236, 1015, 385)
BATTERY_P = (56, 386, 1015, 535)
THIS_P = (56, 536, 1015, 685)
WIFI_R = (56, 236, 1016, 386)
THIS_XY = (536, 611)
BACK_XY = (90, 123)
EMPTY_XY = (536, 1200)


def check(name, ok, expected=None, got=None, run=None):
    global CHECKS
    CHECKS += 1
    if not ok:
        msg = name if expected is None and got is None else f'{name}: expected {expected}; got {got}'
        FAILS.append(msg)
        print('FAIL ' + msg + (f'\n     repeat: {run.repeat}' if run else ''), flush=True)
    return bool(ok)


# ---- runs ------------------------------------------------------------------------------------------------------------

CHILD = """#!/bin/sh
echo "start $#" >> "$SIM_ROOT/child.log"
%s
"""


class Run:
    def __init__(self, name, script, child='exit 0'):
        self.dir = os.path.join(WORK, name)
        shutil.rmtree(self.dir, ignore_errors=True)
        for d in ('bin', 'tmp', 'etc', 'run', 'proc', 'sys', 'mnt/us/linux'):
            os.makedirs(os.path.join(self.dir, d))
        if child is not None:
            p = os.path.join(self.dir, 'bin/wifi')
            with open(p, 'w') as f:
                f.write(CHILD % child)
            os.chmod(p, os.stat(p).st_mode | stat.S_IXUSR)
        lines = [f'dump {os.path.join(self.dir, l[5:])}.pgm' if l.startswith('dump ') else l for l in script]
        env = dict(os.environ, INK_SHELL_DIR=SHELL, SIM_ROOT=self.dir)
        env.pop('INK_NO_SHELL', None)
        self.repeat = common.repro(APP, [], lines, env, self.dir).replace(' | ', f" | SIM_ROOT='{self.dir}' ", 1)
        try:
            p = subprocess.run([APP], input='\n'.join(lines) + '\n', capture_output=True, text=True, env=env, timeout=60)
            self.out, self.err, self.code = p.stdout.splitlines(), p.stderr, p.returncode
        except subprocess.TimeoutExpired:
            self.out, self.err, self.code = ['TIMEOUT'], '', -99
        self.clean = not re.search(r'AddressSanitizer|runtime error', self.err)
        ex = [l for l in self.out if l.startswith('exit ')]
        self.exit = int(ex[-1].split()[1]) if ex else None  # None: still running at the end of the script
        log = os.path.join(self.dir, 'child.log')
        self.starts = len(open(log).read().splitlines()) if os.path.exists(log) else 0

    def dump(self, n):
        return common.load_pgm(os.path.join(self.dir, n + '.pgm'))


FREE_HOLES = [(700, 594, 978, 632)]  # the free space of the host disk can move between runs


def page_diff(d):
    """'' when the dump is the Settings page as at the start (the disk's free space may differ)."""
    return common.pic_diff(HOME[0], d, BAR, holes=FREE_HOLES) if d else 'no picture'


def same_page(run, shot):
    """'' when the page is as at the start."""
    return page_diff(run.dump(shot))


def pmap(fn, items):
    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(fn, items))


# ---- what is on the screen --------------------------------------------------------------------------------------------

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


def dark_frac(d, p, pad=14):
    """How much of a button's inside is black: plain is light with dark letters, armed 'Sure?' is black."""
    x0, y0, x1, y1 = p[0] + pad, p[1] + pad, p[2] - pad, p[3] - pad
    dark = total = 0
    for y in range(y0, y1 + 1):
        row = d.px[y * W + x0:y * W + x1 + 1]
        dark += sum(1 for v in row if v < 128)
        total += len(row)
    return dark / max(1, total)


def is_sure(d, p):
    return bool(d) and dark_frac(d, p) > 0.5


def center(p):
    return (p[0] + p[2]) // 2, (p[1] + p[3]) // 2


def tap(p, dx=0, dy=0):
    x, y = center(p)
    return f'tap {x + dx} {y + dy}'


def prefix(n):
    """How to reach the button of the named sheet: the stock button lives on the This Kindle page."""
    return ['tap %d %d' % THIS_XY, 'wait 400'] if n == 'stock' else []


BTN = {}  # name -> inclusive rectangle
HOME = [None]


def discover():
    r = Run('first', ['wait 200', 'dump a', 'wait 100'])
    HOME[0] = r.dump('a')
    ps = {'restart': RESTART_P, 'off': OFF_P, 'stock': STOCK_P, 'wifi': WIFI_P}
    want = {'restart': 11, 'off': 12, 'stock': 10}

    def ask(n):
        p = ps[n]
        if n == 'wifi':
            return Run(f'find-{n}', ['wait 200', tap(p), 'wait 900'], 'exit 0')
        return Run(f'find-{n}', ['wait 200'] + prefix(n) + [tap(p), 'wait 300', 'dump a', 'wait 800', tap(p), 'wait 500'])

    runs = pmap(ask, ps)
    for (n, p), q in zip(ps.items(), runs):
        if n == 'wifi':
            if q.starts == 1:
                BTN[n] = p
            continue
        if q.exit == want[n] and is_sure(q.dump('a'), p):
            BTN[n] = p
            d = q.dump('a')
            # The white label inside the black "Sure?" is there.
            x0, y0, x1, y1 = p[0] + 14, p[1] + 14, p[2] - 14, p[3] - 14
            white = sum(1 for y in range(y0, y1) for x in range(x0, x1) if d.px[y * W + x] > 200)
            check(f'4 "{n}": the filled button carries a white "Sure?"', white > 100, '>100 white dots', white, q)
        else:
            check(f'4 "{n}": its button is there and asks "Sure?" before it leaves with {want[n]}',
                  False, (want[n], True), (q.exit, is_sure(q.dump('a'), p) if q.exit != 10 else None), q)
    check('4 the buttons are Restart, Power off, the stock screen and the Wi-Fi row', set(BTN) == set(ps),
          sorted(ps), sorted(BTN))
    return len(BTN) == 4


# ---- the tests ---------------------------------------------------------------------------------------------------------

def t1_layout():
    d = HOME[0]
    check('4 Settings rows start at app y 196, 346 and 496', (BTN['wifi'][1], BATTERY_P[1], THIS_P[1]) == (236, 386, 536),
          (236, 386, 536), (BTN['wifi'][1], BATTERY_P[1], THIS_P[1]))
    check('4 Restart and Power off start at app y 706', (BTN['restart'][1], BTN['off'][1]) == (746, 746),
          (746, 746), (BTN['restart'][1], BTN['off'][1]))
    check('4 the buttons do not touch each other or the header',
          BTN['restart'][2] + 2 < BTN['off'][0] and BTN['restart'][1] > 150, 'free space', (BTN['restart'], BTN['off']))
    # The hand-drawn rule between the rows: a long dark line near y 386 and 536 real.
    for y0 in (380, 530):
        dark = max(sum(1 for x in range(56, W - 56) if d.px[y * W + x] < 64) for y in range(y0, y0 + 12))
        check(f'4 a line by hand between the rows at real y around {y0 + 6}', dark > 400, '>400 dark dots', dark)
    # Nothing else: below the buttons only squared paper.
    def longest_run(y):
        run = best = 0
        for x in range(W):
            if d.px[y * W + x] < 64:
                run += 1
                best = max(best, run)
            else:
                run = 0
        return best
    tail = max(longest_run(y) for y in range(850, H))
    check('4 the footer line is gone: nothing below the buttons', tail <= 3, '<=3 dark dots in a row', tail)


ASK = {'restart': 11, 'off': 12, 'stock': 10}


def t2_one_tap():
    def one(n):
        script = ['wait 200'] + prefix(n) + [tap(BTN[n]), 'wait 20000']
        if n == 'stock':
            script += ['tap %d %d' % BACK_XY, 'wait 500']
        script += ['dump z']
        return n, Run(f'one-{n}', script)
    for n, r in pmap(one, ASK):
        check(f'4 one tap on {n}: no exit, also not later', r.exit is None and r.clean, 'still running', (r.exit, r.err[-200:]), r)
        check('4 ... and after 20 s the page is as at the start', not same_page(r, 'z'), 'same', same_page(r, 'z'), r)


def t2_double_tap():
    cases = [(n, g) for n in ASK for g in (0, 30, 100, 200, 300)]

    def one(c):
        n, g = c
        return c, Run(f'dbl-{n}-{g}', ['wait 200'] + prefix(n) + [tap(BTN[n]), f'wait {g}', tap(BTN[n]), 'wait 1500', 'dump a', 'wait 6000', 'dump z'])
    for (n, g), r in pmap(one, cases):
        check(f'4 a quick double tap on {n} ({g} ms apart) does not leave', r.exit is None and r.clean, 'still running', r.exit, r)
        if r.exit is None:
            check(f'4 ... and 5 s later nothing is asked any more ({n}, {g} ms)', not is_sure(r.dump('z'), BTN[n]), run=r)

    # Both taps in one read: the panel was busy.
    def read(n):
        x, y = center(BTN[n])
        return n, Run(f'burst-{n}', ['wait 200'] + prefix(n) + [f'down {x} {y}', 'up', f'down {x} {y}', 'up', 'wait 8000'])
    for n, r in pmap(read, ASK):
        check(f'4 two taps on {n} that arrive in one read do not leave', r.exit is None, 'still running', r.exit, r)


def t2_second_tap():
    cases = [(n, g) for n in ASK for g in (1000, 2500, 4600, 5400, 9000)]

    def one(c):
        n, g = c
        return c, Run(f'two-{n}-{g}', ['wait 200'] + prefix(n) + [tap(BTN[n]), f'wait {g}', 'dump a', tap(BTN[n]), 'wait 900', 'dump b'])
    for (n, g), r in pmap(one, cases):
        if g < 5000:
            check(f'4 {n}: "Sure?" still shows {g} ms after the tap', is_sure(r.dump('a'), BTN[n]), run=r)
            check(f'4 {n}: a second tap {g} ms later leaves with {ASK[n]}', r.exit == ASK[n] == r.code, ASK[n], (r.exit, r.code), r)
        else:
            check(f'4 {n}: {g} ms after the tap the button is plain again without a touch', not is_sure(r.dump('a'), BTN[n]), run=r)
            check(f'4 {n}: a tap {g} ms after the first only asks again', r.exit is None, 'still running', r.exit, r)
            check(f'4 {n}: ... and shows "Sure?" again', r.dump('b') and is_sure(r.dump('b'), BTN[n]), run=r)


def t2_label_ends_on_panel():
    """The end of "Sure?" is sent to the screen, not only drawn in memory."""
    r = Run('ends', ['wait 200', tap(BTN['restart']), 'wait 4000', 'battery 71', 'wait 4000', 'dump z'])
    p = BTN['restart']
    ref = [m for m in (re.match(r'refresh top=(\d+) bottom=(\d+) left=(\d+) right=(\d+)', l) for l in r.out) if m]
    last = next((m for m in reversed(ref) if int(m[1]) >= BAR), None)
    check('4 the last refresh of the page covers the button whose "Sure?" ended', last and int(last[1]) <= p[1] + 3 and int(last[2]) >= p[3] - 3
          and int(last[3]) <= p[0] + 3 and int(last[4]) >= p[2] - 3, p, last and last[0], r)
    check('4 no bar refresh while "Sure?" waits (there is no bar in an app)', not any(int(m[1]) == 0 and int(m[2]) == 39 for m in ref[2:]), 'no refresh of rows 0..39', None, r)


def t3_one_question():
    pairs = [('restart', 'off'), ('off', 'restart')]

    def one(c):
        a, b = c
        return c, Run(f'q-{a}-{b}', ['wait 200', tap(BTN[a]), 'wait 1000', tap(BTN[b]), 'wait 1000', 'dump a', tap(BTN[a]), 'wait 1000',
                                     'dump b', 'wait 800', tap(BTN[b]), 'wait 1000', 'dump c'])
    for (a, b), r in pmap(one, pairs):
        check(f'4 {a}, {b}, {a}, {b} in turn: never leaves', r.exit is None, 'still running', r.exit, r)
        for shot, asked in (('a', b), ('b', a), ('c', b)):
            d = r.dump(shot)
            if not d:
                continue
            on = [n for n in ('restart', 'off') if is_sure(d, BTN[n])]
            check(f'4 {a}, {b}, ...: one question at a time, on the newest button (picture {shot})', on == [asked], [asked], on, r)


def t3_old_question():
    """A question that another one replaced has no time left to run: the new one gets its own 5 s."""
    r = Run('own5', ['wait 200', tap(BTN['restart']), 'wait 3000', tap(BTN['off']), 'wait 3500', 'dump a', tap(BTN['off']), 'wait 900'])
    check('4 the second question lasts its own 5 s (3.5 s after its tap, 6.5 s after the first)', r.exit == 12, 12, r.exit, r)


def t4_moved_finger():
    x, y = center(BTN['restart'])
    ox, oy = center(BTN['off'])
    arm = ['wait 200', tap(BTN['restart']), 'wait 1000']
    # Left open by the contract, not tested: a finger that went 24 px away and came back before its lift.
    cases = [
        ('a finger that moved 24 px on the armed button', arm + [f'down {x} {y}', 'wait 50', f'move {x + 24} {y}', 'wait 50', 'up', 'wait 900'], None),
        ('a finger that moved 24 px down on it', arm + [f'down {x} {y - 12}', 'wait 50', f'move {x} {y + 12}', 'wait 50', 'up', 'wait 900'], None),
        ('a finger that moved 24 px, first seen at the lift', arm + [f'down {x} {y}', 'wait 50', f'move {x + 24} {y}', 'up', 'wait 900'], None),
        ('a finger that moved 23 px is a tap', arm + [f'down {x} {y}', 'wait 50', f'move {x + 23} {y}', 'wait 50', 'up', 'wait 900'], 11),
        ('a finger that slid from the armed button to the other', arm + [f'down {x} {y}', 'wait 50', f'move {ox} {oy}', 'wait 50', 'up', 'wait 900'], None),
        ('a finger that slid to the armed button', arm + [f'down {ox} {oy}', 'wait 50', f'move {x} {y}', 'wait 50', 'up', 'wait 900'], None),
        ('a swipe right on the first screen', ['wait 200', 'swipe 300 900 700 900 200', 'wait 900'], None),
        ('a swipe right over the buttons', ['wait 200', f'swipe {x - 100} {y} {x + 200} {y} 200', 'wait 900'], None),
    ]

    def one(i):
        return Run(f'mv{i}', cases[i][1])
    for (name, _, want), r in zip(cases, pmap(one, range(len(cases)))):
        check(f'0/4 {name}: {"leaves with %s" % want if want else "does nothing"}', r.exit == want and r.clean, want, r.exit, r)
    # The first tap too: a moved finger asks nothing, and the pressed look goes.
    r = Run('mv-first', ['wait 200', f'down {x} {y}', 'wait 50', f'move {x + 30} {y}', 'wait 100', 'dump held', 'up', 'wait 900', 'dump z'])
    check('0 a finger that moved 30 px leaves the page as it was', not same_page(r, 'z'), 'same', same_page(r, 'z'), r)


def t5_panel_and_question():
    """A question does not live longer behind the Control Panel."""
    open_, close_ = 'swipe 900 20 900 320 300', 'tap 500 1200'
    r = Run('panel', ['wait 200', tap(BTN['restart']), 'wait 500', open_, 'wait 7000', close_, 'wait 1200', 'dump a', tap(BTN['restart']), 'wait 900'])
    check('4 after 7 s behind the Control Panel the question is gone: a tap asks again', r.exit is None, 'still running', r.exit, r)
    check('4 ... and the page shows no "Sure?" then', r.dump('a') and not is_sure(r.dump('a'), BTN['restart']), run=r)
    r = Run('sleep', ['wait 200', 'wake 120000', tap(BTN['restart']), 'wait 300', open_, 'wait 700', 'tap 414 430', 'wait 3000',
                      'dump a', tap(BTN['restart']), 'wait 900'])
    if 'sleep' in r.out:  # the panel's Sleep button (SPEC-v2 section 4: x 304..523, y 366..495)
        check('4 a question from before a sleep is gone after it', r.exit is None, 'still running', r.exit, r)


def t6_wifi():
    b = BTN['wifi']

    def code(c):
        return Run(f'wifi{c}', ['wait 200', tap(b), 'wait 2000', 'dump a', tap(BTN['restart']), 'wait 1000'], f'exit {c}')
    codes = (0, 1, 2, 9, 10, 11, 12, 13, 14, 127)
    for c, r in zip(codes, pmap(code, codes)):
        check(f'4 Wi-Fi ended with {c}: started once', r.starts == 1, 1, r.starts, r)
        if 10 <= c <= 13:
            check(f'0 a child\'s exit code {c} is handed on', r.exit == c == r.code, c, (r.exit, r.code), r)
            check('0 ... at once, without a tap', sum(l.startswith('touchfile') for l in r.out) <= 2, run=r)
        else:
            check(f'0 exit code {c} of Wi-Fi is not handed on: Settings goes on', r.exit is None, 'still running', r.exit, r)
            check('4 ... and shows its page again', same_page(r, 'a') == '', 'same as Settings', same_page(r, 'a'), r)
            i = [k for k, l in enumerate(r.out) if l.startswith('touchfile')]
            full = [l for l in r.out[i[0]:] if re.match(r'refresh top=(0|40) bottom=1447 left=0 right=1071', l)]
            check('4 ... on the panel too (the Wi-Fi screen has gone)', bool(full), 'a refresh of the whole page', r.out[i[0]:][:4], r)

    def sig(s):
        return Run(f'wifisig{s}', ['wait 200', tap(b), 'wait 2000', tap(BTN['off']), 'wait 1000', 'dump a'], f'kill -{s} $$')
    for s, r in zip((6, 9, 10, 11, 12, 13), pmap(sig, (6, 9, 10, 11, 12, 13))):
        check(f'0 Wi-Fi killed by signal {s} (no exit code): Settings goes on', r.exit is None and r.dump('a') is not None, 'still running', r.exit, r)

    r = Run('nowifi', ['wait 200', tap(b), 'wait 5000', tap(BTN['restart']), 'wait 1000', 'dump a', tap(BTN['restart']), 'wait 900'], None)
    check('4 no Wi-Fi program at all: Settings goes on and works', r.exit == 11 and r.clean, 11, r.exit, r)
    # The finger's place is on disk before Wi-Fi starts (it reads it: the panel sends only what changed).
    r = Run('place', ['wait 200', tap(b, 31, 7), 'wait 1000'], 'cat "$SIM_ROOT/child.log" > /dev/null')
    x, y = center(b)
    check('4 the touch place is written before Wi-Fi starts', f'touchfile {x + 31} {y + 7}' in r.out, f'touchfile {x + 31} {y + 7}', r.out, r)
    # Wi-Fi is no question: one tap starts it, also while another button asks; and that question does not survive it.
    r = Run('wifi-q', ['wait 200', tap(BTN['restart']), 'wait 800', tap(b), 'wait 800', tap(BTN['restart']), 'wait 900'])
    check('4 Wi-Fi starts at the first tap while another button asks', r.starts == 1, 1, r.starts, r)
    check('4 after Wi-Fi an older "Sure?" does not count any more', r.exit is None, 'still running', r.exit, r)
    # A quick double tap starts it once only; a moved finger not at all.
    r = Run('wifi-move', ['wait 200', f'down {x} {y}', 'wait 40', f'move {x + 24} {y}', 'wait 40', 'up', 'wait 900'])
    check('0 a finger that moved 24 px does not start Wi-Fi', r.starts == 0, 0, r.starts, r)


def t7_leaving():
    r = Run('back', ['wait 200', 'tap 68 123', 'wait 900'])
    check('4 Back leaves with 0', r.exit == 0, 0, r.exit, r)
    r = Run('back-armed', ['wait 200', tap(BTN['off']), 'wait 900', 'tap 68 123', 'wait 900'])
    check('4 Back leaves with 0, also while a button asks', r.exit == 0, 0, r.exit, r)
    r = Run('edge', ['wait 200', 'swipe 40 600 340 600 200', 'wait 900'])
    check('4 a swipe right from the left edge on Settings leaves with 0', r.exit == 0, 0, r.exit, r)
    r = Run('top-tap', ['wait 200', tap(BTN['off']), 'wait 900', 'tap 60 20', 'wait 900'])
    check('4 a tap in the top rows is no Go Home (no bar), also while a button asks', r.exit != 13 and r.exit is None, 'still running, not 13', r.exit, r)
    r = Run('power', ['wait 200', tap(BTN['off']), 'wait 900', 'power', 'wait 5000'])
    check('4 the power button never counts as the answer', r.exit not in (10, 11, 12), 'not 10..12', r.exit, r)


def t9_pages():
    """Back from the two pages leads to Settings in all ways; each row opens its page."""
    r = Run('pages', ['wait 200', 'dump s0', f'tap {THIS_XY[0]} {THIS_XY[1]}', 'wait 400', 'dump k',
                      f'tap {BACK_XY[0]} {BACK_XY[1]}', 'wait 400', 'dump s1',
                      f'tap {BATTERY_P[0] + 200} {center(BATTERY_P)[1]}', 'wait 400', 'dump b',
                      f'tap {BACK_XY[0]} {BACK_XY[1]}', 'wait 400', 'dump s2'])
    p0, pk, p1, pb, p2 = [r.dump(n) for n in ('s0', 'k', 's1', 'b', 's2')]
    check('4 This Kindle row opens This Kindle, Back returns to the same Settings page',
          p0 and pk and p1 and common.pic_diff(p0, pk, BAR) and page_diff(p1) == '', page_diff(p1), r)
    check('4 Battery row opens Battery, Back returns to the same Settings page',
          p0 and pb and p2 and common.pic_diff(p0, pb, BAR) and page_diff(p2) == '', page_diff(p2), r)

    r = Run('pages-edge', [f'tap {THIS_XY[0]} {THIS_XY[1]}', 'wait 400', 'swipe 40 600 340 600 200', 'wait 400', 'dump a',
                           f'tap {BATTERY_P[0] + 200} {center(BATTERY_P)[1]}', 'wait 400', 'swipe 10 600 310 600 200', 'wait 400', 'dump b'])
    check('4 edge swipe right on each page is Back to Settings',
          page_diff(r.dump('a')) == '' and page_diff(r.dump('b')) == '', (page_diff(r.dump('a')), page_diff(r.dump('b'))), r)


def t8_random():
    """Long random sessions against a model. Places where the contract is open (a second tap 300 to 900 ms or 4.6 to
    5.4 s after the first, what a tap elsewhere does to a question) are not used."""
    def one(k):
        rnd = random.Random(SEED + k)
        names = ['stock'] if k % 3 == 2 else ['restart', 'off']
        nav = prefix(names[0]) if names == ['stock'] else []
        s, asked, want = ['wait 200'] + nav, None, None
        for _ in range(60):
            n = rnd.choice(names)
            gap = rnd.choice((1000, 1700, 3000, 4500, 5500, 7000))
            s.append(f'wait {gap}')
            if gap > 5000:
                asked = None
            kind = rnd.random()
            x, y = center(BTN[n])
            x += rnd.randint(-120, 120)
            y += rnd.randint(-30, 30)
            if kind < .15:
                s += [f'down {x} {y}', 'wait 30', f'move {x + 40} {y}', 'wait 30', 'up', 'wait 5500']
                asked = None
                continue
            if kind < .25:
                s += [f'tap {EMPTY_XY[0]} {EMPTY_XY[1]}', 'wait 5500']
                asked = None
                continue
            s.append(f'tap {x} {y}')
            if asked == n:
                want = ASK[n]
                break
            asked = n
        return k, want, Run(f'rnd{k}', s + ['wait 300'])
    for k, want, r in pmap(one, range(24)):
        check(f'4 random session {k} (seed {SEED + k}): leaves only when the same button was tapped twice within 5 s', r.exit == want and r.clean,
              want, r.exit, r)



def t10_storage_and_inkwell():
    """This Kindle: storage is one line used / total GB of /mnt/us; Start Inkwell asks and runs /root/desk/inkwell-once."""
    def mk(name, with_script=False, rc=0):
        d = os.path.join(WORK, name)
        shutil.rmtree(d, ignore_errors=True)
        for sub in ('bin', 'tmp', 'etc', 'run', 'proc', 'sys/class/power_supply/max77696-battery',
                    'sys/devices/system/cpu/cpu0/cpufreq', 'mnt/us/linux', 'mnt/us/documents', 'root/desk'):
            os.makedirs(os.path.join(d, sub), exist_ok=True)
        open(os.path.join(d, 'etc/alpine-release'), 'w').write('3.21.0\n')
        open(os.path.join(d, 'sys/class/power_supply/max77696-battery/cycle_count'), 'w').write('42\n')
        open(os.path.join(d, 'sys/class/power_supply/max77696-battery/capacity'), 'w').write('91\n')
        open(os.path.join(d, 'sys/class/power_supply/max77696-battery/status'), 'w').write('Discharging\n')
        if with_script:
            body = '#!/bin/sh\necho "ran $#" >> "$SIM_ROOT/child.log"\nexit %d\n' % rc
            for rel in ('root/desk/inkwell-once', 'bin/inkwell-once'):
                q = os.path.join(d, rel)
                open(q, 'w').write(body)
                os.chmod(q, os.stat(q).st_mode | stat.S_IXUSR)
        return d

    def run(d, script):
        lines = [f'dump {os.path.join(d, l[5:])}.pgm' if l.startswith('dump ') else l for l in script]
        env = dict(os.environ, INK_SHELL_DIR=SHELL, SIM_ROOT=d)
        env.pop('INK_NO_SHELL', None)
        p = subprocess.run([APP], input='\n'.join(lines) + '\n', capture_output=True, text=True, env=env, timeout=60)
        return p.stdout.splitlines(), p.stderr, p.returncode

    def shot(d, n):
        return common.load_pgm(os.path.join(d, n + '.pgm'))

    # Missing script: the second tap shows "Not set up" (a toast in the middle) and runs nothing.
    d = mk('ink-missing')
    base = ['wait 200', 'tap 536 611', 'wait 300', 'dump before', 'tap 536 1060', 'wait 900', 'dump sure',
            'tap 536 1060', 'wait 500', 'dump notice', 'wait 100']
    out, err, code = run(d, base)
    before, sure, notice = (shot(d, x) for x in ('before', 'sure', 'notice'))
    check('10 This Kindle: Start Inkwell is there and asks "Sure?" on the first tap',
          code == 0 and out[-1:] == ['end'] and before and sure and common.pic_diff(before, sure, 1016, 1103) != '',
          'changed Start Inkwell box', None)
    check('10 missing /root/desk/inkwell-once: the second tap shows Not set up and runs nothing',
          before and notice and common.pic_diff(before, notice, 640, 850) != '' and not os.path.exists(os.path.join(d, 'child.log')),
          'a notice in the middle, no child', common.pic_diff(before, notice, 640, 850) if before and notice else None)
    check('10 missing script: the app stays and the sanitizers are clean', not any(x in err for x in ('AddressSanitizer', 'runtime error', 'ERROR:')), 'clean', err[-200:])

    # Present script: the second tap runs it; exit code 0 returns to This Kindle, 11 is handed on.
    d = mk('ink-ok', True, 0)
    out, err, code = run(d, base)
    log = os.path.join(d, 'child.log')
    check('10 present /root/desk/inkwell-once: the second tap runs it once', os.path.exists(log) and open(log).read().splitlines() == ['ran 0'],
          ['ran 0'], open(log).read().splitlines() if os.path.exists(log) else None)
    check('10 script ending 0: Settings stays open', code == 0 and out[-1:] == ['end'], 0, code)
    check('10 script ending 0: the page is back as before', common.pic_diff(shot(d, 'before'), shot(d, 'notice')) == '',
          'same This Kindle page', common.pic_diff(shot(d, 'before'), shot(d, 'notice')) if shot(d, 'notice') else None)

    d = mk('ink-11', True, 11)
    out, err, code = run(d, ['wait 200', 'tap 536 611', 'wait 300', 'tap 536 1060', 'wait 900', 'tap 536 1060', 'wait 500'])
    log = os.path.join(d, 'child.log')
    check('10 script ending 11: Settings hands the exit code on', code == 11 and out[-1:] == ['exit 11'] and os.path.exists(log),
          11, (code, out[-1:]), None)
    d = mk('ink-quick', True, 0)
    out, err, code = run(d, ['wait 200', 'tap 536 611', 'wait 300', 'tap 536 1060', 'wait 100', 'tap 536 1060', 'wait 500', 'wait 100'])
    check('10 Start Inkwell: a quick double tap does not run the script', not os.path.exists(os.path.join(d, 'child.log')) and code == 0,
          'no run', os.path.exists(os.path.join(d, 'child.log')))

    # The storage line: used / total GB of /mnt/us, one line.
    probe = os.path.join(WORK, 'storage-probe.c')
    exe = os.path.join(WORK, 'storage-probe')
    src = r'''
#include <stdio.h>
#include <string.h>
#include <sys/statvfs.h>
#include "fake.h"
#undef statvfs
static const char *asked;
static int mock_statvfs(const char *p, struct statvfs *vs) {
    asked = p;
    memset(vs, 0, sizeof *vs);
    vs->f_bsize = vs->f_frsize = 4096;
    vs->f_blocks = 4ULL * 1024 * 1024 * 1024 / 4096;
    vs->f_bfree = 1ULL * 1024 * 1024 * 1024 / 4096;
    vs->f_bavail = vs->f_bfree;
    return 0;
}
#define statvfs(p, b) mock_statvfs((p), (b))
#pragma push_macro("INK_APP")
#undef INK_APP
#include "ui.h"
#pragma pop_macro("INK_APP")
#define main settings_main_unused
#include "settings.c"
#undef main
#undef statvfs
#include "fake.c"
int main(void) {
    char b[128];
    used_space(b, sizeof b);
    printf("%s|%s\n", b, asked ? asked : "");
    return 0;
}
'''
    open(probe, 'w').write(src)
    bdir = os.path.join(common.APPS, 'build', 'simapp-settings')
    cc = subprocess.run(['cc', '-std=gnu11', '-O1', '-Wno-unused-function',
                         f'-DINK_SIM_FONT_DIR="{common.ROOT}/third_party/inkwell-1.2.0/fonts"',
                         '-I' + os.path.join(common.APPS, 'sim', 'shim'), '-I' + os.path.join(common.APPS, 'sim'),
                         '-I' + common.APPS, '-I' + os.path.join(common.ROOT, 'desk'),
                         '-I' + os.path.join(bdir, 'src', 'ui'), '-I' + os.path.join(bdir, 'third_party', 'stb'),
                         '-o', exe, probe, '-lm'], capture_output=True, text=True)
    if check('10 storage probe compiles', cc.returncode == 0, cc.stderr[-400:]):
        p = subprocess.run([exe], capture_output=True, text=True, timeout=10)
        check('10 This Kindle storage: "used / total GB used" of /mnt/us', p.stdout.strip() == '3.0 / 4.0 GB used|/mnt/us',
              '3.0 / 4.0 GB used|/mnt/us', p.stdout.strip())


TESTS = [t1_layout, t2_one_tap, t2_double_tap, t2_second_tap, t2_label_ends_on_panel, t3_one_question, t3_old_question, t4_moved_finger,
         t5_panel_and_question, t6_wifi, t7_leaving, t8_random, t9_pages, t10_storage_and_inkwell]


def main():
    k, n, names = common.take_part(sys.argv[1:])
    if not os.path.exists(APP):
        print(f'{APP} is missing: apps/build.sh simapp settings')
        return 2
    if discover():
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
