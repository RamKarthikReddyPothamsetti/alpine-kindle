#!/usr/bin/env python3
"""The Kindle half of the Mac's mouse and keys in every app (apps/SPEC-mackeys.md sections 3.1, 3.3, 3.4). Tests of the shell (apps/inkshell.h).
Written from the contract. The stand-ins' script has "rk LINE" (the Mac half's line goes into the pipe at that time), "dump" (the frame buffer)
and "dumpd" (what the display was sent). Standard library only.
  python3 apps/tests/test_kmouse.py [--part K/N] [names]       needs SIM_DIR/sim-probe (apps/build.sh sim) and desk/out
"""
import os
import random
import re
import subprocess
import sys

import common
from common import SIM_DIR, W, H, BAR

PROBE = os.path.join(SIM_DIR, 'sim-probe')
TERM = os.path.join(SIM_DIR, 'sim-term')
WORK = common.work_dir('kmouse')
SHELL = common.shell_copy(WORK, 'shell', glance=bytes(134 * 400))
CHECKS, FAILS, RUNS = 0, [], [0]


def check(name, ok, expected=None, got=None):
    global CHECKS
    CHECKS += 1
    if not ok:
        msg = name if expected is None and got is None else f'{name}: expected {expected}; got {got}'
        FAILS.append(msg)
        print('FAIL ' + msg, flush=True)
    return bool(ok)


def run(prog, script, args=(), env=None, pipe=True):
    """One run of a stand-in. Returns the stdout lines. Its own pipe folder, so that runs never share one."""
    RUNS[0] += 1
    d = os.path.join(WORK, f's{RUNS[0]}')
    os.makedirs(d, exist_ok=True)
    e = dict(os.environ, INK_SHELL_DIR=SHELL, INK_SHOT_DIR=os.path.join(d, 'shots'))
    if pipe:
        e['INK_SESSION_DIR'] = os.path.join(d, 'run')
    e.update(env or {})
    p = subprocess.run([prog, *args], input=script.encode(), capture_output=True, cwd=d, env=e, timeout=120)
    err = p.stderr.decode(errors='replace')
    if 'runtime error' in err or 'AddressSanitizer' in err:
        check(f'{os.path.basename(prog)}: no sanitizer error', False, '', err[:600])
    return p.stdout.decode(errors='replace').splitlines(), d, err


def ev(lines, kind):
    return [l for l in lines if l.startswith(kind)]


# ---- step 1: one reader in the shell ---------------------------------------------------------------------------------

def t_esc_is_back():
    lines, _, _ = run(PROBE, 'wait 400\nrk on\nrk k esc -\nwait 300\nrk k esc s\nrk k esc c\nrk t a\nrk k a -\nrk k left -\nrk off\nwait 300\n')
    taps = ev(lines, 'app tap')
    check('Esc is one swipe to the right, no other key is', len(taps) == 1, 1, taps)
    if taps:
        x, y, ux, uy = map(int, taps[0].split()[2:6])
        check('the swipe is wide and level (gest_nav: at least 180 px, twice as wide as high)', ux - x >= 180 and abs(uy - y) * 2 <= ux - x, '', taps[0])
    check('and one finger down before it', len(ev(lines, 'app down')) == 1)


def t_no_pipe_no_change():
    lines, _, _ = run(PROBE, 'wait 400\ntap 300 700\nwait 200\n', pipe=False)
    check('without the pipe nothing changes', ev(lines, 'app tap') == ['app tap 300 660 300 660'], '', ev(lines, 'app tap'))


def t_esc_under_a_sheet():
    # The Control Panel is up (swipe down from the top right): the page under it never reacts, not to Esc either.
    lines, _, _ = run(PROBE, 'wait 400\nswipe 900 20 900 320 300\nwait 600\nrk on\nrk k esc -\nwait 300\n')
    check('Esc under a sheet is dropped', not ev(lines, 'app '), '', ev(lines, 'app '))


def t_garbage_lines():
    lines, _, _ = run(PROBE, 'wait 400\nrk on\nrk zzz\nrk m\nrk m 1\nrk b 7\nrk w x\nrk k nokey -\nrk k esc\nrk k esc -\nwait 300\n')
    check('bad lines are dropped, the good one after them works', len(ev(lines, 'app tap')) == 1, 1, ev(lines, 'app tap'))


# ---- step 2: the pointer ---------------------------------------------------------------------------------------------

def pgm(d, name):
    return common.load_pgm(os.path.join(d, name))


def diff_box(a, b):
    """The box (x0, y0, x1, y1) of the dots where two dumps differ, or None; and whether any differing dot of a is grey."""
    x0 = y0 = 10 ** 9
    x1 = y1 = -1
    grey = False
    for y in range(a.h):
        ra, rb = a.row(y), b.row(y)
        if ra == rb:
            continue
        for x in range(a.w):
            if ra[x] != rb[x]:
                x0, x1, y0, y1 = min(x0, x), max(x1, x), min(y0, y), max(y1, y)
                grey = grey or ra[x] not in (0, 255)
    return (x0, y0, x1, y1, grey) if x1 >= 0 else None


def arrow_at(lines_a, extra='', at=500, args=()):
    """Runs the probe with the mouse lines and without; dumps a.pgm / ad.pgm at the end. Returns (a, ad, b, bd)."""
    base = f'wait 400\n{extra}'
    mouse = lines_a + f'wait {at}\n'
    tail = 'dump a.pgm\ndumpd ad.pgm\n'
    la, da, _ = run(PROBE, base + 'rk on\n' + mouse + tail, args)
    lb, db, _ = run(PROBE, base + f'wait {at}\n' + tail, args)
    return pgm(da, 'a.pgm'), pgm(da, 'ad.pgm'), pgm(db, 'a.pgm'), pgm(db, 'ad.pgm')


def t_arrow_place():
    # 1 point of the Mac = 1.6 px, from the middle of the screen; the box is 24 x 36 around the tip (tip 2 px in), no grey.
    for name, moves, tip in [('100,50', 'rk m 100 50\n', (536 + 160, 724 + 80)),
                             ('five times 1 (1.6 px each, kept as a sum)', 'rk m 1 0\n' * 5, (536 + 8, 724)),
                             ('pieces that add up', 'rk m 3 -2\nrk m -1 1\nrk m 7 7\n', (536 + int(9 * 1.6), 724 + int(6 * 1.6)))]:
        a, ad, b, bd = arrow_at(moves)
        box = diff_box(a, b)
        check(f'arrow {name}: it shows', box is not None)
        if not box:
            continue
        x0, y0, x1, y1, grey = box
        check(f'arrow {name}: black and white only', not grey)
        check(f'arrow {name}: its box is about 24 x 36', 18 <= x1 - x0 + 1 <= 24 and 28 <= y1 - y0 + 1 <= 36, '', (x1 - x0 + 1, y1 - y0 + 1))
        check(f'arrow {name}: the tip is at {tip}', abs(x0 + 2 - tip[0]) <= 2 and abs(y0 + 2 - tip[1]) <= 2, tip, (x0 + 2, y0 + 2))
        check(f'arrow {name}: the display shows it too', diff_box(ad, bd) == box, box, diff_box(ad, bd))
    # kept inside the screen, the top bar included
    a, ad, b, bd = arrow_at('rk m -5000 -5000\n')
    box = diff_box(a, b)
    check('arrow at the top left corner: tip on (0, 0)', box is not None and box[0] == 0 and box[1] == 0, '', box)
    a, ad, b, bd = arrow_at('rk m 5000 5000\n')
    box = diff_box(a, b)
    check('arrow at the bottom right corner: reaches the last dot', box is not None and box[2] == W - 1 and box[3] == H - 1, '', box)
    a, ad, b, bd = arrow_at('rk m 5000 -5000\nrk m -3 4\n')
    box = diff_box(a, b)
    check('arrow at the top right: box stays on the screen, in the bar', box is not None and box[2] <= W - 1 and box[1] <= 8 and box[3] <= 45, '', box)


def t_arrow_life():
    # It comes with the first m, goes 3 s after the last mouse line, at off, and any later line brings it back.
    steps = [('m', 'rk m 10 10\n')]
    script = 'wait 400\nrk on\ndump n0.pgm\nrk m 10 10\nwait 2800\ndump n1.pgm\nwait 400\ndump n2.pgm\nrk m 1 1\nwait 300\ndump n3.pgm\nrk off\nwait 300\ndump n4.pgm\ndumpd n4d.pgm\n'
    _, d, _ = run(PROBE, script)
    _, e, _ = run(PROBE, 'wait 400\nwait 400\nwait 2800\ndump n1.pgm\n')
    ref = pgm(e, 'n1.pgm')
    check('arrow: none before the first m', diff_box(pgm(d, 'n0.pgm'), ref) is None)
    check('arrow: there 2.8 s after the last line', diff_box(pgm(d, 'n1.pgm'), ref) is not None)
    check('arrow: gone after 3 s', diff_box(pgm(d, 'n2.pgm'), ref) is None)
    check('arrow: a new line brings it back', diff_box(pgm(d, 'n3.pgm'), ref) is not None)
    check('arrow: gone at off, on the screen and on the display', diff_box(pgm(d, 'n4.pgm'), ref) is None and diff_box(pgm(d, 'n4d.pgm'), ref) is None)


def t_arrow_rate():
    # A burst of 200 lines in 1 s: at most 15 drawings a second (A2 boxes of the arrow), and the last place is reached.
    burst = ''.join('rk m 3 2\nwait 5\n' for _ in range(200))
    lines, d, _ = run(PROBE, 'wait 400\nrk on\n' + burst + 'wait 500\ndump a.pgm\n')
    a2 = [l for l in ev(lines, 'refresh') if 'wf=A2' in l and 'top=40 ' not in l]
    n = len(a2)
    check('arrow: 1 s of lines make at most 15 drawings (each: the old place and the new, 2 refreshes), not one for each line', 20 <= n <= 33, '20..33', n)
    lines2, d2, _ = run(PROBE, 'wait 400\nrk on\n' + 'rk m 3 2\nwait 5\n' * 200 + 'wait 500\ndump a.pgm\n')
    # the same, and the arrow stands at 200 * 3 * 1.6 = 960 px right of the middle: clamped at the right edge; 640 px down: 1364
    _, dd, _ = run(PROBE, 'wait 400\nwait 1500\ndump a.pgm\n')
    box = diff_box(pgm(d, 'a.pgm'), pgm(dd, 'a.pgm'))
    check('arrow: the burst ends where the sum of the lines says', box is not None and abs(box[1] + 2 - (724 + 640)) <= 2 and box[2] == W - 1, '', box)


def t_no_mouse_no_cost():
    # Without a mouse line: the same refreshes and the same number of waits as without the pipe at all.
    script = 'wait 400\ntap 300 700\nwait 3000\nwait 2500\ntap 400 500\nwait 2500\n'
    la, _, _ = run(PROBE, script, env={'SIM_COUNT': '1'})
    lb, _, _ = run(PROBE, script, env={'SIM_COUNT': '1'}, pipe=False)
    check('no mouse: same refreshes and same number of waits as without the pipe', la == lb, '', [x for x in la if x not in lb][:3])
    check('no mouse: the count is there', any(l.startswith('polls ') for l in la))


def scenario(rng, n_ops, ticker, bar):
    """A random mix. Returns (common, mouse): script lines in order, each with a flag: 0 = both runs, 1 = the run with the mouse only."""
    out = []
    tip = [W // 2, H // 2]
    dumps = 0

    def c(t): out.append((0, t))

    def m(t): out.append((1, t))
    c('wait 400')
    m('rk on')
    for _ in range(n_ops):
        r = rng.random()
        if r < 0.40:
            for _ in range(rng.randint(1, 5)):
                dx, dy = rng.choice([1, 3, 10, 40, 200, -1, -5, -30, -150, -700]), rng.choice([0, 2, 9, 60, -4, -40, 300, -300])
                m(f'rk m {dx} {dy}')
                if rng.random() < 0.3: c(f'wait {rng.choice([5, 20, 70])}')
            c(f'wait {rng.choice([30, 100, 300, 800])}')
        elif r < 0.52:
            x, y = rng.randint(0, W - 1), rng.randint(60, H - 100)
            c(f'tap {x} {y}')
            c(f'wait {rng.choice([100, 400, 1200])}')
        elif r < 0.60:  # a sheet over the arrow, maybe the dark switch, then closed
            c('swipe 900 20 900 320 300'), c('wait 500')
            m(f'rk m {rng.randint(-200, 200)} {rng.randint(-200, 200)}'), c('wait 200')
            if rng.random() < 0.4: c('tap 400 300'), c('wait 1800')
            c('tap 540 80'), c('wait 1200')
        elif r < 0.66 and bar:
            c('tap 20 1420'), c('wait 1200')
        elif r < 0.70:
            m('rk off'), c('wait 300'), m('rk on')
        elif r < 0.73:
            c('power'), c('wait 2500')
        elif r < 0.92:
            dumps += 1
            c(f'dump m{dumps}.pgm'), c(f'dumpd md{dumps}.pgm')
        else:
            c(f'wait {rng.choice([200, 700, 3300])}')
    m('rk off')
    c('wait 4000'), c('dump fin.pgm'), c('dumpd find.pgm')
    return out, dumps


def one_seed(seed, ticker, bar):
    rng = random.Random(seed)
    sc, dumps = scenario(rng, 40, ticker, bar)
    args = (['ticker'] if ticker else []) + (['bar'] if bar else [])
    env = {'INK_BAR_STAYS': '0'} if bar else {}
    sa = '\n'.join(t for _, t in sc) + '\n'
    sb = '\n'.join(t for f, t in sc if not f) + '\n'
    _, da, ea = run(PROBE, sa, args, env)
    _, db, eb = run(PROBE, sb, args, env)
    tag = f'seed {seed}{" ticker" if ticker else ""}{" bar" if bar else ""}'
    fa, fb = pgm(da, 'fin.pgm'), pgm(db, 'fin.pgm')
    check(f'{tag}: ends', fa is not None and fb is not None)
    if fa is None or fb is None:
        return
    check(f'{tag}: the screen ends dot for dot as without the mouse', fa.px == fb.px, None, diff_box(fa, fb))
    check(f'{tag}: the display ends dot for dot as without the mouse', pgm(da, 'find.pgm').px == pgm(db, 'find.pgm').px, None, diff_box(pgm(da, 'find.pgm'), pgm(db, 'find.pgm')))
    for i in range(1, dumps + 1):
        for nm in (f'm{i}.pgm', f'md{i}.pgm'):
            x, y = pgm(da, nm), pgm(db, nm)
            if x is None or y is None:
                check(f'{tag}: {nm} exists', False)
                continue
            box = diff_box(x, y)
            ok = box is None or (box[2] - box[0] < 24 and box[3] - box[1] < 36 and not box[4])
            check(f'{tag}: {nm}: what differs is one black and white arrow box', ok, '', box)


def t_random_mix():
    for seed in (101, 102, 103, 104, 105, 106):
        one_seed(seed, ticker=False, bar=False)


def t_random_ticker():
    for seed in (201, 202, 203, 204):
        one_seed(seed, ticker=True, bar=False)


def t_random_bar():
    for seed in (301, 302, 303, 304):
        one_seed(seed, ticker=seed % 2 == 0, bar=True)


def t_app_draws_under():
    # The app redraws rows 200..239 every second (ticker) and the arrow stands in them: the app's dots are never eaten, the arrow comes back over them.
    script = 'wait 400\nrk on\nrk m 0 -315\n' + ''.join(f'wait 700\ndump u{i}.pgm\ndumpd ud{i}.pgm\n' for i in range(4)) + 'rk off\nwait 500\ndump fin.pgm\ndumpd find.pgm\n'
    base = 'wait 400\n' + ''.join(f'wait 700\ndump u{i}.pgm\ndumpd ud{i}.pgm\n' for i in range(4)) + 'wait 500\ndump fin.pgm\ndumpd find.pgm\n'
    _, da, _ = run(PROBE, script, ['ticker'])
    _, db, _ = run(PROBE, base, ['ticker'])
    for i in range(4):
        for nm in (f'u{i}.pgm', f'ud{i}.pgm'):
            box = diff_box(pgm(da, nm), pgm(db, nm))
            check(f'under the ticker: {nm}: the arrow is there and nothing else differs', box is not None and box[2] - box[0] < 24 and box[3] - box[1] < 36 and not box[4], '', box)
    check('under the ticker: the screen ends as without the mouse', pgm(da, 'fin.pgm').px == pgm(db, 'fin.pgm').px)
    check('under the ticker: the display ends as without the mouse', pgm(da, 'find.pgm').px == pgm(db, 'find.pgm').px)


# ---- step 3: the button as a finger ------------------------------------------------------------------------------------

def go(dx_px, dy_px):
    """The mouse lines (points) that move the arrow by about this many px."""
    return f'rk m {round(dx_px / 1.6)} {round(dy_px / 1.6)}\n'


def t_click():
    # The tip is at (696, 804) real = (696, 764) app px. Down at once, move with the arrow, tap at the lift.
    lines, _, _ = run(PROBE, 'wait 400\nrk on\nrk m 100 50\nwait 200\nrk b 1\nwait 700\nrk m 10 0\nwait 100\nrk m 0 5\nrk b 0\nwait 300\n', ['moves'])
    got = [l for l in lines if l.startswith('app ')]
    check('click: down, moves, tap at the arrow\'s tip', got and got[0] == 'app down 696 764' and got[-1] == 'app tap 696 764 712 772' and any(l.startswith('app move') for l in got), '', got)
    lines, _, _ = run(PROBE, 'wait 400\nrk on\nrk m 100 50\nwait 200\nrk b 1\nrk b 0\nwait 300\n')
    check('a click without moving is a tap on the spot', [l for l in lines if l.startswith('app ')] == ['app down 696 764', 'app tap 696 764 696 764'] or
          [l for l in lines if l.startswith('app ')] == ['app tap 696 764 696 764'], '', [l for l in lines if l.startswith('app ')])


def t_click_in_an_app_that_asks_twice():
    # Video and Web wait in their own poll and then fetch the touch with input_wait(0): the click must still be there (20 Dec 2026: it was lost).
    video = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'out', 'sim-video'))
    to_back = f'rk m {round((68 - 536) / 1.6)} {round((122 - 724) / 1.6)}\n'
    for name, between in (('slow', 'wait 120\n'), ('quick', '')):
        lines, _, _ = run(video, f'wait 700\nrk on\n{to_back}wait 300\nrk b 1\n{between}rk b 0\nwait 6000\n', env={'SIM_PIPE': '1'})
        check(f'a {name} click on Back closes Video (it ends before the script does)', 'end' not in lines, 'no "end"', lines[-2:])


def t_real_finger_wins():
    cancel = 'app tap -1000 -1000 -1000 -1000'
    # the mouse's finger is down, a real one lands: the mouse's is cancelled (not tapped), the real one works, the lines after are dropped
    lines, _, _ = run(PROBE, 'wait 400\nrk on\nrk m 100 50\nwait 200\nrk b 1\nwait 200\ndown 300 600\nwait 100\nrk m 20 20\nrk b 0\nup\nwait 400\n', ['moves'])
    got = [l for l in lines if l.startswith('app ')]
    check('a real finger cancels the mouse\'s finger', got[:2] == ['app down 696 764', cancel] and 'app down 300 560' in got and got[-1] == 'app tap 300 560 300 560', '', got)
    # a real finger is down: the button does nothing
    lines, _, _ = run(PROBE, 'wait 400\nrk on\nrk m 100 50\nwait 200\ndown 300 600\nwait 100\nrk b 1\nrk m 20 20\nrk b 0\nup\nwait 400\n', ['moves'])
    got = [l for l in lines if l.startswith('app ')]
    check('with a real finger down the button does nothing', got == ['app down 300 560', 'app tap 300 560 300 560'], '', got)
    # and the button works again afterwards
    lines, _, _ = run(PROBE, 'wait 400\nrk on\nrk m 100 50\nwait 200\ntap 300 600\nwait 300\nrk b 1\nrk b 0\nwait 300\n')
    got = [l for l in lines if l.startswith('app ')]
    check('after the real finger the button works again', got[-1] == 'app tap 696 764 696 764', '', got)


def t_no_edge_swipes_from_mouse():
    # A real swipe from the top right opens the panel, from the bottom edge goes Home; with the mouse's finger neither does: the app gets a plain drag.
    base = 'wait 400\nrk on\n'
    for name, start, drag in [('the top right', (900, 60), (0, 320)), ('the top left', (300, 60), (0, 320)), ('the bottom edge', (500, 1420), (0, -300))]:
        move = go(start[0] - 536, start[1] - 724)
        script = base + move + 'wait 200\nrk b 1\nwait 50\n' + ''.join(f'rk m {round(drag[0] / 1.6 / 10)} {round(drag[1] / 1.6 / 10)}\nwait 30\n' for _ in range(10)) + 'rk b 0\nwait 3500\ndump x.pgm\n'
        lines, d, _ = run(PROBE, script, ['moves'])
        got = [l for l in lines if l.startswith('app ')]
        check(f'mouse drag from {name}: no Home', not any(l.startswith('exit 13') for l in lines), '', lines[-3:])
        check(f'mouse drag from {name}: the app has the whole drag', got and got[0].startswith('app down') and got[-1].startswith('app tap'), '', got[:2])
        # no sheet: the page has no panel
        x = pgm(d, 'x.pgm')
        _, d2, _ = run(PROBE, 'wait 400\nwait 200\nwait 50\nwait 300\nwait 3500\ndump x.pgm\n', ['moves'])
        ref = pgm(d2, 'x.pgm')
        box = diff_box(x, ref)
        check(f'mouse drag from {name}: no sheet opened (only the app\'s own square differs, the arrow is gone)', box is None or (box[3] - box[1] < 25 and box[2] - box[0] < 25 and not box[4]), '', box)
    # there is no bar in an app: a click in the top rows is no shell button and does not go Home
    lines, _, _ = run(PROBE, base + go(50 - 536, 20 - 724) + 'wait 200\nrk b 1\nwait 100\nrk b 0\nwait 500\n')
    check('a click on the old Alpine place in the top rows is no Go Home (no bar)', not any(l.startswith('exit 13') for l in lines), '', lines[-3:])
    check('... and the app gets no click in the blank top rows', not ev(lines, 'app '), '', ev(lines, 'app '))
    lines, _, _ = run(PROBE, base + go(900 - 536, 20 - 724) + 'wait 200\nrk b 1\nwait 100\nrk b 0\nwait 500\n')
    check('a click in the top rows right part opens no sheet (no bar button there)',
          not any(l.startswith('refresh top=64') or l.startswith('refresh top=40 bottom=439') for l in lines),
          '', lines[-3:])


def t_click_on_sheets():
    # The panel is open: a click on its brightness slider sets the light (the stand-in prints "light N"), another outside it closes it.
    script = 'wait 400\nswipe 900 20 900 320 300\nwait 600\nrk on\n' + go(900 - 536, 150 - 724) + 'wait 200\nrk b 1\nrk b 0\nwait 300\n' + go(0, -100) + 'rk b 1\nrk b 0\nwait 800\nwait 3500\ndump y.pgm\n'
    lines, d, _ = run(PROBE, script)
    check('a click on the open panel\'s slider sets the light', any(l.startswith('light ') for l in lines), '', lines[-6:])
    check('the app saw nothing of it', not ev(lines, 'app '), '', ev(lines, 'app '))
    # the click in the title bar above the window (y < 102) closes it: the page comes back, equal to a run without the panel
    _, d2, _ = run(PROBE, 'wait 400\nwait 600\nwait 200\nwait 300\nwait 100\nwait 800\nwait 3500\ndump y.pgm\n')
    box = diff_box(pgm(d, 'y.pgm'), pgm(d2, 'y.pgm'))
    check('and the click above it closes the panel', box is None or box[3] < 80, '', box)


def t_line_breaks():
    cancel = 'app tap -1000 -1000 -1000 -1000'
    click = 'wait 400\nrk on\nrk m 100 50\nwait 200\nrk b 1\n'
    # no line for 5 s while the button is down: cancelled, the arrow is taken away
    lines, d, _ = run(PROBE, click + 'wait 4800\ndump a.pgm\nwait 400\ndump b.pgm\nrk b 0\nwait 300\n')
    got = ev(lines, 'app ')
    check('5 s without a line: the finger is cancelled, not tapped', got == ['app down 696 764', cancel], '', got)
    _, d0, _ = run(PROBE, 'wait 400\nwait 200\nwait 4800\ndump a.pgm\nwait 400\ndump b.pgm\n')
    check('5 s without a line: the arrow is gone', diff_box(pgm(d, 'b.pgm'), pgm(d0, 'b.pgm')) is None)
    # the sign of life keeps a long press valid
    lines, _, _ = run(PROBE, click + ''.join('wait 2000\nrk .\n' for _ in range(5)) + 'rk b 0\nwait 300\n')
    got = ev(lines, 'app ')
    check('a long press with the sign of life every 2 s stays a press and ends as a tap', got == ['app down 696 764', 'app tap 696 764 696 764'], '', got)
    # the pipe is closed and opened again
    lines, _, _ = run(PROBE, click + 'wait 500\nrkreopen\nwait 300\nrk on\nrk b 0\nwait 300\n')
    got = ev(lines, 'app ')
    check('the pipe opened again: the finger is cancelled', got == ['app down 696 764', cancel], '', got)
    # a new "on" while it is down
    lines, _, _ = run(PROBE, click + 'wait 500\nrk on\nwait 300\nrk b 0\nwait 300\n')
    got = ev(lines, 'app ')
    check('a new "on" while the button is down: cancelled', got == ['app down 696 764', cancel], '', got)
    # off without a b 0
    lines, _, _ = run(PROBE, click + 'wait 500\nrk off\nwait 300\n')
    got = ev(lines, 'app ')
    check('"off" while the button is down: cancelled', got == ['app down 696 764', cancel], '', got)
    # an app that opened after "on" never heard it: the first line of a switched-over Mac counts as "on" (20 Dec 2026: his clicks were lost here)
    lines, _, _ = run(PROBE, 'wait 400\nrk m 100 50\nrk b 1\nrk b 0\nwait 300\n')
    check('a click in an app that never heard "on" is a click', ev(lines, 'app ') in (['app down 696 764', 'app tap 696 764 696 764'], ['app tap 696 764 696 764']), '', ev(lines, 'app '))


# ---- step 4: the wheel -------------------------------------------------------------------------------------------------

def run_term(script, tag):
    """The Terminal stand-in (it is a session app: the folder name is made too long for the socket, so that it ends with the script)."""
    d = os.path.join(WORK, f'term{tag}')
    os.makedirs(d, exist_ok=True)
    folder = os.path.join(d, 'r' * max(1, 110 - len(d)))
    e = dict(os.environ, INK_SHELL_DIR=SHELL, INK_SESSION_DIR=folder, INK_SHOT_DIR=os.path.join(d, 'shots'))
    p = subprocess.run([TERM], input=script.encode(), capture_output=True, cwd=d, env=e, timeout=120)
    return p.stdout.decode(errors='replace').splitlines(), d, p.stderr.decode(errors='replace')


def t_wheel_terminal():
    # The wheel scrolls back as a finger's drag in the text area does: the same pictures, dot for dot. 1 point = 1.6 px, so 200 points = 320 px.
    history = ''.join(f'out line {i} of the history\n' for i in range(60))
    base = 'wait 800\n' + history + 'wait 4000\n'
    st = lambda n: f'wait 4000\ndump {n}.pgm\n'
    wheel = base + 'rk on\nrk w -200\n' + st('a1') + 'rk w -100\nrk w -100\n' + st('a2') + 'rk w 150\n' + st('a3') + 'rk w 1000\n' + st('a4')
    live = 'swipe 500 800 500 200 200\n' * 3  # three drags of 600 px back to the live screen (it stops there)
    down = lambda px: f'swipe 500 200 500 {200 + px} 300\n'
    finger = base + 'rk on\n' + down(320) + st('a1') + live + down(640) + st('a2') + live + down(640) + st('x') + 'swipe 500 700 500 460 300\n' + st('a3') + live + st('a4')
    lw, dw, ew = run_term(wheel, 'wheelw')
    lf, df, ef = run_term(finger, 'wheelf')
    for i in range(1, 5):
        x, y = pgm(dw, f'a{i}.pgm'), pgm(df, f'a{i}.pgm')
        check(f'terminal wheel: picture {i} is the finger\'s, dot for dot', x is not None and y is not None and x.px == y.px, '', x and y and diff_box(x, y))
    x1, x2, x4 = pgm(dw, 'a1.pgm'), pgm(dw, 'a2.pgm'), pgm(dw, 'a4.pgm')
    check('terminal wheel: it moved, and moved on', x1 and x2 and x1.px != x2.px)
    check('terminal wheel: forward to the live screen and no further', x4 and pgm(dw, 'a3.pgm').px != x4.px)
    check('terminal wheel: no sanitizer error', 'runtime error' not in ew and 'AddressSanitizer' not in ew, '', ew[:300])


def t_wheel_shell():
    # 1.6 px a point, the left-over kept; the place is the arrow's, in app px (the bar's 40 rows off); positive = the content moves up.
    lines, _, _ = run(PROBE, 'wait 400\nrk on\nrk w 1\nrk w 1\nrk w 1\nrk w 1\nrk w 1\nrk w -10\nrk m 100 50\nrk w 3\nrk w 0\nwait 300\n', ['wheel'])
    got = ev(lines, 'app wheel')
    # 16 + 6 = 1 px, then 2 px (22 -> 2 left 2), 3 (18 -> 1 left 8): the sum of the first five is 8 px
    px = [int(l.split()[2]) for l in got[:5]]
    check('wheel: five single points add up to 8 px (1.6 each, nothing lost)', sum(px) == 8, 8, px)
    check('wheel: -10 points are -16 px', got[5].split()[2] == '-16', '-16', got[5:6])
    check('wheel: at the middle of the screen before the mouse moved', got[0].split()[3:] == ['536', str(724 - BAR)], '', got[0])
    check('wheel: at the arrow after it moved', got[6].split()[3:] == ['696', str(804 - BAR)] and got[6].split()[2] == '4', '', got[6:7])
    check('wheel: a 0 does nothing', len(got) == 7, 7, len(got))
    lines, _, _ = run(PROBE, 'wait 400\nrk on\nrk w 5\nwait 300\n')
    check('wheel: dropped when the app has no wheel', not ev(lines, 'app '), '', ev(lines, 'app '))
    lines, _, _ = run(PROBE, 'wait 400\nswipe 900 20 900 320 300\nwait 600\nrk on\nrk w 5\nwait 300\n', ['wheel'])
    check('wheel: dropped under a sheet', not ev(lines, 'app '), '', ev(lines, 'app '))


# ---- the list ----------------------------------------------------------------------------------------------------------

TESTS = [t_esc_is_back, t_no_pipe_no_change, t_esc_under_a_sheet, t_garbage_lines, t_arrow_place, t_arrow_life, t_arrow_rate, t_no_mouse_no_cost,
         t_app_draws_under, t_click, t_click_in_an_app_that_asks_twice, t_real_finger_wins, t_no_edge_swipes_from_mouse, t_click_on_sheets, t_line_breaks, t_wheel_terminal, t_wheel_shell, t_random_mix, t_random_ticker, t_random_bar]


def main():
    k, n, rest = common.take_part(sys.argv[1:])
    todo = [t for i, t in enumerate(TESTS) if i % n == k - 1 and (not rest or t.__name__ in rest or t.__name__[2:] in rest)]
    for t in todo:
        t()
    print(f'{CHECKS} checks, {len(FAILS)} failed ({len(todo)} cases)')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
