#!/usr/bin/env python3
"""Tests for desk/SPEC-1A.md sections 2 to 5 and 7 to 9: bar taps, the Home swipe, Go Home, screenshots, the hooks for
apps and what a sleep clears, in the apps (sim-probe, sim-term: names t2 .. t9) and in Desk (names desk_...). Written
from the contracts only. Section 6 (Glance) is in test_glance.py for the apps and in desk_glance here for Desk.

    python3 apps/tests/test_gestures.py              all tests
    python3 apps/tests/test_gestures.py t3 desk_     only the tests whose name starts with one of these words
    python3 apps/tests/test_gestures.py --part 1/2   every second test, for running the parts side by side

Prints for each failed check its name (the number is the section of SPEC-1A.md), what was expected, what came and how to
repeat the run, notes for what was seen but is not settled by the contract, then "N checks, M failed".
Exit code: 0 all passed, 1 some failed, 2 something is missing. Standard library only; the screenshots are decoded by
common.read_png. Screenshots: a swipe of 60 px with two fingers (SPEC-1A 7 as changed on 20 Dec 2026, 10:10 and later: the user
swipes with three, the panel reports two).

Script words: apps/SPEC.md section 9 and SPEC-1A section 10 (apps); the header comment of desk/sim.h (Desk). In the apps'
scripts `wait` moves a clock that the app's own waiting does not delay, so the waits of a script add up to exact times.
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys

import common
from common import BAR, H, PROBE, SHOT_FINGERS, TERM, W, barq, pic_diff

WORK = common.work_dir('gestures')
RUN_TIMEOUT = 120
SHOTS = 0  # counts the screenshot folders

# ---- checks ----------------------------------------------------------------------------------------------------------

CHECKS = 0
FAILS = []
NOTES = []
LAST = ''


def check(name, ok, expected=None, got=None):
    global CHECKS
    CHECKS += 1
    if not ok:
        msg = f'{name}: expected {expected}; got {got}'
        FAILS.append(msg)
        print('FAIL ' + msg[:1800] + f'\n     repeat: {LAST}', flush=True)
    return bool(ok)


def note(msg):
    NOTES.append(msg)
    print('NOTE ' + msg, flush=True)


def eq(name, got, expected):
    return check(name, got == expected, expected, got)


def same(name, a, b, y0=0, y1=H - 1, tol=0, holes=()):
    """Two pictures, rows y0..y1. b is the expected one."""
    d = pic_diff(a, b, y0, y1, tol, holes)
    return check(name, not d, f'rows {y0}..{y1} equal', d)


# ---- the apps' stand-ins -----------------------------------------------------------------------------------------------

def rows(top, bottom, wf, full, wait):
    return f'refresh top={top} bottom={bottom} left=0 right={W - 1} wf={wf} full={full} wait={wait}'


NAMES = {
    rows(0, H - 1, 'GC16', 1, 1): 'FLASH',            # Clean Screen, the two flashes of a sleep
    rows(64, 503, 'A2', 0, 1): 'PANEL',               # the Control Panel opens
    rows(64, 503, 'GC16', 1, 0): 'CLOSE',             # it closes, the app has not refreshed meanwhile
    rows(BAR, H - 1, 'GC16', 1, 0): 'PAGE',           # the probe's first picture; a close after an app refresh
    rows(366, 495, 'A2', 0, 1): 'BUTTONS',
    rows(250, 363, 'A2', 0, 1): 'SWITCH',
    rows(102, 247, 'A2', 0, 1): 'SLIDER',
    rows(240, 279, 'A2', 0, 0): 'T',                  # the probe's ticker
    rows(0, BAR - 1, 'A2', 0, 0): 'BAR', rows(0, BAR - 1, 'A2', 0, 1): 'BAR',
}
GN = 300
NAMES[rows(BAR, BAR + GN - 1, 'A2', 0, 1)] = 'GLANCE'
NAMES[rows(BAR, BAR + GN - 1, 'GC16', 1, 0)] = 'GCLOSE'


def make_picture(n, name):
    out = b''
    for r in range(n):
        row = b''.join(hashlib.sha256(f'{name}/{r}/{k}'.encode()).digest() for k in range(5))
        out += row[:common.ROWB]
    return out


PIC = make_picture(GN, 'gestures')
SD = 60  # SHOT_DOWN, px


class Run:
    def __init__(self, tag, lines, err, code, dumps, shots):
        self.tag, self.lines, self.err, self.code, self._d, self.shots = tag, lines, err, code, dumps, shots

    def app(self):
        return [l for l in self.lines if l.startswith('app ')]

    def exits(self):
        return [l for l in self.lines if l.startswith('exit')]

    def starting(self, w):
        return [l for l in self.lines if l.startswith(w)]

    def shot_lines(self):
        return [l for l in self.lines if l.startswith('shot')]

    def toks(self, *also, start=True):
        """The run in short words, in order: the refreshes as NAMES has them, `app ...` without "app ", exits, SHOT, NOSHOT,
        sleep and wake, and lines starting with a word of `also`. Tap squares of the probe are left out. start=False
        leaves out the two refreshes of the start."""
        out = []
        for l in self.lines:
            if l.startswith('refresh '):
                if l in NAMES:
                    out.append(NAMES[l])
                elif not re.search(r'wf=A2 full=0 wait=0$', l) or 'left=0 right=1071' in l:
                    out.append(l)
            elif l.startswith('app '):
                out.append(l[4:])
            elif l.startswith('shot '):
                out.append('NOSHOT' if l == 'shot failed' else 'SHOT')
            elif l.startswith('exit') or l in ('sleep', 'wake') or l.startswith(tuple(also) or ('\0',)):
                out.append(l)
        return out if start or out[:2] != ['BAR', 'PAGE'] else out[2:]

    def dump(self, name):
        return common.load_pgm(self._d.get(name))

    def files(self):
        return sorted(os.listdir(self.shots)) if os.path.isdir(self.shots) else []


_shells = {}


def shell_dir(glance):
    key = None if glance is None else hashlib.sha1(glance).hexdigest()[:8]
    if key not in _shells:
        d = common.shell_copy(WORK, f'shell-{key}', glance)
        shutil.copy(os.path.join(common.SHELL_SRC, 'house.bin'), d)
        _shells[key] = d
    return _shells[key]


def run(tag, script, args=(), glance=None, env=None, prog=None, shots=None, ends=True):
    """Runs a stand-in. shots: the screenshot folder, default a new name that does not exist yet. ends: the app is still
    there at the end of the script (else it must have printed an exit line)."""
    global LAST, SHOTS
    prog = prog or PROBE
    SHOTS += 1
    tag = f'{re.sub(r"[^A-Za-z0-9_-]", "_", tag)}-{SHOTS}'
    shots = shots or os.path.join(WORK, 'shots-' + tag)
    dumps, lines = {}, []
    for l in script:
        if l.startswith('dump '):
            dumps[l[5:]] = os.path.join(WORK, f'{tag}-{l[5:]}.pgm')
            l = f'dump {tag}-{l[5:]}.pgm'
        lines.append(l)
    e = {k: v for k, v in os.environ.items() if not k.startswith(('INK_', 'SIM_TOUCH', 'SIM_PTY'))}
    e.update(INK_SHELL_DIR=shell_dir(glance), INK_SHOT_DIR=shots)
    e.update(env or {})
    LAST = common.repro(prog, args, lines, e, WORK)
    try:
        p = subprocess.run([prog, *args], input='\n'.join(lines) + '\n', env=e, cwd=WORK, capture_output=True, text=True,
                           errors='replace', timeout=RUN_TIMEOUT)
        out, err, code = p.stdout, p.stderr, p.returncode
    except subprocess.TimeoutExpired as x:
        out, err, code = (x.stdout or b'').decode(errors='replace'), 'TIMEOUT', None
    with open(os.path.join(WORK, f'{tag}.out'), 'w') as f:
        f.write(out + '\n---- stderr ----\n' + err)
    r = Run(tag, out.splitlines(), err, code, dumps, shots)
    bad = [l for l in err.splitlines() if 'Sanitizer' in l or 'runtime error' in l or l == 'TIMEOUT']
    if bad:
        check(f'10 {tag}: no sanitizer report, no hang', False, 'none', bad[:3])
    if ends is True:
        eq(f'10 {tag}: the app is still there at the end of the script', (r.lines[-1:], r.exits(), code), (['end'], [], 0))
    return r


def known(word):
    """Does the probe know this script line? (what the contract of the script language does not promise)"""
    e = dict(os.environ, INK_SHELL_DIR=shell_dir(None))
    p = subprocess.run([PROBE], input=f'{word}\nwait 100\n', env=e, cwd=WORK, capture_output=True, text=True)
    return p.returncode == 0 and 'cannot read' not in p.stderr


def F(x, y, *moves, step=50, up=True):
    """One finger: lands at (x, y), then one read for each place, then lifts in a read of its own."""
    out = [f'down {x} {y}', f'wait {step}']
    for m in moves:
        out += ['move %d %d' % m, f'wait {step}']
    return out + (['up'] if up else [])


def tap(x, y, hold=60):
    return [f'down {x} {y}', f'wait {hold}', 'up']


PANEL_OPEN = F(800, 0, (800, 100)) + ['wait 400']
GLANCE_OPEN = F(300, 0, (300, 100)) + ['wait 400']
CLOSE_TAP = tap(500, 1000) + ['wait 600']
LATER = ['wait 600'] + tap(500, 700) + ['wait 300']          # a later tap must still reach the app
LATER_APP = ['app down 500 660', 'app tap 500 660 500 660']
LATER_SQUARE = (490, 690, 509, 709)


def app_lines(x, y, *moves, up):
    """`app` lines (app places) for a finger of the app: landing, moves, lift at `up`."""
    f = lambda p: f'{p[0]} {max(p[1] - BAR, 0)}'
    return [f'app down {f((x, y))}'] + [f'app move {f(m)}' for m in moves] + [f'app tap {f((x, y))} {f(up)}']


def goes_home(name, r, at):
    """5: the finger's place is written, then exit 13, and nothing after it."""
    i = next((k for k, l in enumerate(r.lines) if l.startswith('exit')), None)
    got = r.lines[max(i - 1, 0):] if i is not None else r.lines[-3:]
    got = [l for l in got if l != 'end']
    return eq(name, got, ['touchfile %d %d' % at, 'exit 13'])


# ==== 2: who gets a landing =============================================================================================

def t2_sheet_first():
    """An open sheet gets every landing; a landing that closes it, also in the bar, does only that."""
    for sheet, opening, closing, g in (('panel', 'PANEL', 'CLOSE', None), ('Glance', 'GLANCE', 'GCLOSE', PIC)):
        op = PANEL_OPEN if sheet == 'panel' else GLANCE_OPEN
        n = f'2.1 {sheet} open:'
        r = run(f't2-{sheet}-alpine', op + tap(100, 20) + LATER, glance=g)
        eq(f'{n} a tap on Alpine closes it and does not go Home', r.toks(start=False),
           [opening, closing] + [l[4:] for l in LATER_APP])
        r = run(f't2-{sheet}-swipe', op + F(500, 1400, (500, 1300), (500, 1200)) + LATER, glance=g)
        eq(f'{n} a swipe up from the bottom closes it and does not go Home', r.toks(start=False),
           [opening, closing] + [l[4:] for l in LATER_APP])
        # The closing landing is never the first tap of a double tap. The tap after it can be one.
        r = run(f't2-{sheet}-double', op + tap(500, 20) + ['wait 100'] + tap(500, 20) + ['wait 900'] + LATER, glance=g)
        eq(f'{n} a closing tap on the bar and a second one 100 ms later: no Clean Screen', r.toks(start=False),
           [opening, closing] + [l[4:] for l in LATER_APP])
        r = run(f't2-{sheet}-double3', op + tap(500, 20) + ['wait 100'] + tap(500, 20) + ['wait 100'] + tap(500, 20) +
                ['wait 900'], glance=g)
        eq(f'{n} the two taps after the closing one are no pair: no Clean Screen', r.toks(start=False),
           [opening, closing])


# ==== 3: no bar in apps ================================================================================================

def t3_top_band():
    """In an app there is no bar: rows 0..39 are blank and nothing there is a button of the shell. A tap or a short pull
    does not go Home and does not clean; the top band still opens Glance (left) or the Control Panel (right) at 100 px."""
    for g, pic in (('no glance.bit', None), ('a usable glance.bit', PIC)):
        for name, x, y in (('the InkOS place', 60, 20), ('corner 0,0', 0, 0), ('x 159, y 39', 159, 39),
                           ('x 160', 160, 20), ('x 400', 400, 20), ('x 714', 714, 20), ('split x 715', 715, 20),
                           ('x 1071', 1071, 20), ('y 39 left', 100, 39), ('y 39 right', 900, 39)):
            r = run('t3-top', tap(x, y) + ['wait 50'], glance=pic, ends=False)
            eq(f'3 {g}: a tap at {name} is no shell button: no Go Home, no Clean Screen, no bar refresh, the app gets nothing',
               (r.toks(start=False), r.app(), r.exits()), ([], [], []))
        for name, gesture in (('23 px right', F(100, 20, (123, 20))), ('23 px left', F(100, 20, (77, 20))),
                              ('23 px down', F(100, 10, (100, 33))), ('23 px up', F(100, 30, (100, 7))),
                              ('23 px seen only at the lift', ['down 100 20', 'wait 50', 'move 123 20', 'up']),
                              ('landing and lift in one read', ['down 100 20', 'up']),
                              ('held for 3 s', tap(100, 20, 3000))):
            r = run('t3-top-drag', gesture + ['wait 50'], glance=pic)
            eq(f'3 {g}, {name}: no bar action and the app gets nothing', (r.toks(start=False), r.app()), ([], []))
        r = run('t3-top-blank', ['wait 100', 'down 80 20', 'wait 60', 'up', 'wait 100', 'dump d'], glance=pic)
        no_bar(f'3 {g}: rows 0..39 stay blank: there is no bar', r.dump('d'))
        for name, gesture in (('24 px at left', F(300, 20, (300, 44))), ('99 px at left', F(300, 20, (300, 119))),
                              ('99 px at right', F(900, 20, (900, 119))), ('24 px at right', F(900, 20, (900, 44)))):
            r = run('t3-short', gesture + ['wait 120', 'dump d'], glance=pic)
            eq(f'3 {g}, {name}: no sheet and no bar', (r.toks(start=False), r.app()), ([], []))
            no_bar(f'3 {g}, {name}: rows 0..39 stay blank', r.dump('d'))
        if pic:
            r = run('t3-left100', F(300, 20, (300, 120)) + ['wait 120'] + CLOSE_TAP + LATER, glance=pic)
            eq('3 a 100 px pull on the left opens Glance and never goes Home', r.toks(start=False),
               ['GLANCE', 'GCLOSE'] + [l[4:] for l in LATER_APP])
        else:
            r = run('t3-left100', F(300, 20, (300, 120)) + ['wait 120', 'dump d'], glance=pic)
            eq('3 no glance.bit: a 100 px pull on the left is swallowed, one `glance: no picture` line',
               (r.toks(start=False), r.app(), r.err.count('glance: no picture')), ([], [], 1))
            no_bar('3 no glance.bit: still no bar', r.dump('d'))
        r = run('t3-right100', F(900, 20, (900, 120)) + ['wait 400'] + CLOSE_TAP + LATER, glance=pic)
        eq(f'3 {g}: a 100 px pull on the right opens the Control Panel and never goes Home', r.toks(start=False),
           ['PANEL', 'CLOSE'] + [l[4:] for l in LATER_APP])
    r = run('t3-glance-return', F(100, 20, (100, 120), (100, 20)) + ['wait 400'], glance=PIC)
    eq('3 a pull of 100 px on the left that comes back before it lifts still opened Glance', r.toks(start=False), ['GLANCE'])


def t3_double_gone():
    """Taps in the top rows never clean: there is no bar and no double tap. Any number, gap or drift: no flash, no exit,
    nothing for the app. The Control Panel's Clean screen button is the way to clean."""
    def two(x1, y1, x2, y2, gap=200, h1=60, h2=60):
        return tap(x1, y1, h1) + [f'wait {gap}'] + tap(x2, y2, h2)

    def ok(r):
        return (r.toks(start=False), r.app(), r.exits()) == ([], [], [])

    for g, pic in (('no glance.bit', None), ('a usable glance.bit', PIC)):
        for x in (160, 400, 714, 715, 1071):
            r = run('t3-double', two(x, 20, x, 20) + ['wait 50'], glance=pic)
            check(f'3 {g}: two taps at x {x} do not clean or go Home', ok(r), 'nothing', (r.toks(start=False), r.app(), r.exits()))
    for name, gesture in (
            ('one tap', tap(500, 20)),
            ('400 ms apart', two(500, 20, 500, 20, 400)),
            ('401 ms apart', two(500, 20, 500, 20, 401)),
            ('both taps in one read', ['down 500 20', 'up', 'down 500 20', 'up']),
            ('first held 2 s', two(500, 20, 500, 20, 390, 2000)),
            ('second held 2 s', two(500, 20, 500, 20, 390, 60, 2000)),
            ('48 px to the right', two(500, 20, 548, 20)),
            ('48 px to the left', two(500, 20, 452, 20)),
            ('y 0 and y 39', two(500, 0, 500, 39)),
            ('over the split', two(700, 20, 740, 20)),
            ('landings 48 px apart, lifts 68', F(500, 20, (480, 20)) + ['wait 200'] + tap(548, 20)),
            ('each finger moves 23 px', F(500, 20, (523, 20)) + ['wait 200'] + F(500, 20, (477, 20))),
            ('three taps', (tap(500, 20) + ['wait 200']) * 3),
            ('four taps', (tap(500, 20) + ['wait 200']) * 4),
            ('five taps', (tap(500, 20) + ['wait 200']) * 5),
            ('a tap, 401 ms, then two close together', tap(500, 20) + ['wait 401'] + two(500, 20, 500, 20, 100)),
            ('x 170 then x 150', two(170, 20, 150, 20))):
        r = run('t3-double', gesture + ['wait 50'])
        check(f'3 {name}: no Clean Screen, no Go Home, the app gets nothing', ok(r), 'nothing',
              (r.toks(start=False), r.app(), r.exits()))
    # An app tap between two top-row taps is the app's (and is not barred by anything).
    r = run('t3-between-app', tap(500, 20) + ['wait 50'] + tap(500, 700, 40) + ['wait 50'] + tap(500, 20) + ['wait 50'])
    eq('3 a tap in the app between two top-row taps still reaches the app', r.app(), app_lines(500, 700, up=(500, 700)))
    eq('3 ... and neither top-row tap cleaned or went Home', (r.exits(), r.toks(start=False)),
       ([], [l[4:] for l in app_lines(500, 700, up=(500, 700))]))
    # Cleaning still exists: the Control Panel's Clean screen button (grid x 60..279 -> px 120..559, rows 366..495).
    r = run('t3-clean-panel', PANEL_OPEN + tap(150, 430) + ['wait 300'])
    eq("3 the Control Panel's Clean screen: one full flash (GC16, full, waited) with the panel still open",
       r.toks(start=False), ['PANEL', 'FLASH'])


# ==== 4: the Home swipe ==================================================================================================

X0, Y0 = 500, 1400


def at(dx, up):
    """A place by its distance from the landing (500, 1400): dx to the right, up upwards."""
    return (X0 + dx, Y0 - up)


def t4_commits():
    cases = [  # (name, places, where the finger is when it goes Home)
        ('120 px straight up', [at(0, 120)], at(0, 120)),
        ('in steps of 40 px', [at(0, 40), at(0, 80), at(0, 120)], at(0, 120)),
        ('120 up, 60 right', [at(60, 120)], at(60, 120)), ('120 up, 60 left', [at(-60, 120)], at(-60, 120)),
        ('122 up, 61 right', [at(61, 122)], at(61, 122)),
        ('100 up and 50 right, then straight on', [at(50, 100), at(0, 120)], at(0, 120)),
        ('119 up, back to 10 px below the landing, then 120 up', [at(0, 119), at(0, -10), at(0, 120)], at(0, 120)),
        ('23 px aside first', [at(23, 0), at(0, 120)], at(0, 120)),
        ('1000 px in one move', [at(0, 1000)], at(0, 1000)),
        ('120 up, then the finger would go on to the side', [at(0, 120), at(400, 120)], at(0, 120)),
    ]
    for name, places, where in cases:
        r = run('t4-commit', F(X0, Y0, *places) + ['wait 50'], args=['moves'], ends=False)
        goes_home(f'4/5 {name}: Go Home', r, where)
        eq(f'4 {name}: the app gets nothing', r.toks(start=False), ['exit 13'])
    for name, x, y, moves in (('from y 1380', 500, 1380, (500, 1260)), ('from y 1447', 500, 1447, (500, 1327)),
                              ('from x 0', 0, 1400, (0, 1280)), ('from x 1071', 1071, 1400, (1071, 1280))):
        goes_home(f'4 {name}: Go Home', run('t4-edge', F(x, y, moves) + ['wait 50'], ends=False), moves)
    r = run('t4-atlift', [f'down {X0} {Y0}', 'wait 50', 'move %d %d' % at(0, 120), 'up', 'wait 50'], ends=False)
    goes_home('4 120 px first seen at the lift: Go Home', r, at(0, 120))
    r = run('t4-oneread', [f'down {X0} {Y0}', 'move %d %d' % at(0, 300), 'up', 'wait 50'], ends=False)
    goes_home('4 the whole swipe in one read: Go Home', r, at(0, 300))
    r = run('t4-swipe', ['swipe 500 1440 500 900 200', 'wait 50'], ends=False)
    eq('4 a quick swipe of 540 px in 200 ms: Go Home', r.exits(), ['exit 13'])
    r = run('t4-down', F(X0, Y0, at(0, 130), up=False) + ['wait 3000'], args=['ticker'], ends=False)
    eq('4 Go Home comes while the finger is still down', r.toks(start=False), ['exit 13'])


def t4_not():
    """Every end of a held finger that is not Go Home, with `moves`, from both sides of each limit."""
    L = (X0, Y0)
    swallowed = [
        ('119 up', [at(0, 119)]), ('119 up, 59 right', [at(59, 119)]), ('24 up', [at(0, 24)]),
        ('24 up, 12 right', [at(12, 24)]), ('60 up and back to the landing', [at(0, 60), L]),
        ('24 up and back to the landing', [at(0, 24), L]),
        ('60 up, then 23 px below the landing', [at(0, 60), at(0, -23)]),
        ('100 up, then 10 up and 5 right', [at(0, 100), at(5, 10)]),
    ]
    for name, places in swallowed:
        r = run('t4-short', F(*L, *places) + LATER, args=['moves'])
        eq(f'4 {name}, then the lift: too short, swallowed', r.toks(start=False), [l[4:] for l in LATER_APP])
    taps = [
        ('a tap', []), ('23 up', [at(0, 23)]), ('23 down', [at(0, -23)]), ('23 right', [at(23, 0)]),
        ('23 left', [at(-23, 0)]), ('23 up and 23 right', [at(23, 23)]), ('23 right and back', [at(23, 0), L]),
    ]
    for name, places in taps:
        r = run('t4-tap', F(*L, *places) + LATER, args=['moves'])
        eq(f'4 {name}, then the lift: a tap after all (down and tap, no move)', r.app(),
           app_lines(*L, up=(places or [L])[-1]) + LATER_APP)
    app = [
        ('24 right', [at(24, 0)]), ('24 left', [at(-24, 0)]), ('24 down', [at(0, -24)]), ('40 down', [at(0, -40)]),
        ('24 up, 13 right', [at(13, 24)]), ('120 up, 61 right', [at(61, 120)]), ('119 up, 60 right', [at(60, 119)]),
        ('24 right, then 200 up: the finger stays the app\'s', [at(24, 0), at(0, 200)]),
        ('24 down, then 200 up', [at(0, -24), at(0, 200)]),
    ]
    for name, places in app:
        r = run('t4-app', F(*L, *places) + LATER, args=['moves'])
        eq(f'4 {name}: given up, the finger is the app\'s (down at the landing, moves, tap)', r.app(),
           app_lines(*L, *places, up=places[-1]) + LATER_APP)
    r = run('t4-app-late', F(*L, at(0, 60), at(40, 0)) + LATER, args=['moves'])
    eq('4 60 up, then 40 right of the landing: given up there (the first move the app sees is the newest place)', r.app(),
       app_lines(*L, at(40, 0), up=at(40, 0)) + LATER_APP)
    r = run('t4-nomoves', F(*L, at(30, 0), at(60, 0)) + LATER)
    eq('4 given up in an app that does not ask for moves: down and tap only', r.app(),
       app_lines(*L, up=at(60, 0)) + LATER_APP)
    r = run('t4-newest', [f'down {X0} {Y0}', 'wait 50', 'move %d %d' % at(0, 150), 'move %d %d' % at(0, 10), 'wait 50', 'up']
            + LATER, args=['moves'], ends=None)
    check('4 150 up and back to 10 up in one read: Go Home or swallowed (the contract does not say if "newest place" is the '
          'newest of a read or every report in turn), never a tap', (r.exits(), r.app()) in ((['exit 13'], []), ([], LATER_APP)),
          'exit 13, or only the later tap', (r.exits(), r.app()))
    note(f'4: 150 px up and back in one read: {"Go Home" if r.exits() else "swallowed"}')
    r = run('t4-giveup-at-lift', [f'down {X0} {Y0}', 'wait 50', 'move %d %d' % at(30, 0), 'up'] + LATER, args=['moves'])
    full, nomove = app_lines(*L, at(30, 0), up=at(30, 0)), app_lines(*L, up=at(30, 0))
    got = r.app()[:len(r.app()) - 2]
    check('4 30 px right first seen at the lift: no Go Home; the app\'s finger or swallowed (not settled)',
          got in (full, nomove, []) and r.app()[-2:] == LATER_APP, f'{full}, {nomove} or nothing', r.app())
    note(f'4: a place 30 px to the side that is first seen at the lift gives {got or "nothing (swallowed)"}')


def t4_when():
    """Held back until it is settled: the ticker (T, once a second) shows when the app hears of the finger."""
    d, t = 'down 500 1360', 'tap 500 1360 500 1360'
    r = run('t4-held', tap(500, 1400, 1500) + ['wait 100'], args=['ticker'])
    eq('4 y 1400 held 1.5 s: down and tap come together at the lift', r.toks(start=False), ['T', d, t])
    r = run('t4-1380', tap(500, 1380, 1500) + ['wait 100'], args=['ticker'])
    eq('2.3 y 1380 is in the zone: held', r.toks(start=False), ['T', 'down 500 1340', 'tap 500 1340 500 1340'])
    r = run('t4-1379', tap(500, 1379, 1500) + ['wait 100'], args=['ticker'])
    eq('2.3 y 1379 is not: the app gets the landing at once', r.toks(start=False),
       ['down 500 1339', 'T', 'tap 500 1339 500 1339'])
    r = run('t4-1379-up', F(500, 1379, (500, 1200), (500, 1000)) + LATER, args=['moves'])
    eq('2.3 a swipe up from y 1379 is the app\'s', r.app(), app_lines(500, 1379, (500, 1200), (500, 1000), up=(500, 1000)) + LATER_APP)
    r = run('t4-giveup-time', ['down 500 1400', 'wait 1500', 'move 524 1400', 'wait 1500', 'up', 'wait 100'],
            args=['moves', 'ticker'])
    eq('4 given up at the move, not at the lift', r.toks(start=False),
       ['T', d, 'move 524 1360', 'T', 'tap 500 1360 524 1360'])


# ==== 5: Go Home ==========================================================================================================

ATEXIT_C = r"""
#include <stdlib.h>
#include <unistd.h>
static void bye(void) { (void)!write(2, "ATEXIT RAN\n", 11); }
__attribute__((constructor)) static void in(void) { atexit(bye); }
"""


def t5_exit():
    """exit(), never _exit(): a small library put into the process registers an atexit handler that writes a line."""
    src, lib = os.path.join(WORK, 'atexit.c'), os.path.join(WORK, 'atexit.dylib')
    open(src, 'w').write(ATEXIT_C)
    c = subprocess.run(['cc', '-dynamiclib', '-o', lib, src], capture_output=True, text=True)
    env = {'DYLD_INSERT_LIBRARIES': lib}
    r = run('t5-control', ['wait 100'], env=env) if c.returncode == 0 else None
    if r is None or 'ATEXIT RAN' not in r.err:
        note(f'5: the atexit check does not work on this Mac ({c.stderr[-200:] or "library not loaded"}): not tested')
        return
    arm = PANEL_OPEN + tap(650, 430) + ['wait 600'] + tap(650, 430)
    off = PANEL_OPEN + tap(900, 430) + ['wait 600'] + tap(900, 430)
    for prog, pn in ((PROBE, 'probe'), (TERM, 'Terminal')):
        for name, g, code in (('Restart', arm, 11), ('Power off', off, 12)):
            r = run('t5-atexit', ['wait 500'] + g + ['wait 50'], env=env, prog=prog, ends=False)
            eq(f'5 {pn}, {name}: ends with {code} and the atexit handlers run (SPEC.md 3.1: for 11 and 12)',
               (r.exits(), r.err.count('ATEXIT RAN')), ([f'exit {code}'], 1))
    r = run('t5-atexit-top', ['wait 500'] + tap(100, 20) + ['wait 50'], env=env, ends=False)
    eq('5 probe, a tap in the top rows (no bar): the app goes on to its normal end',
       (r.exits(), r.err.count('ATEXIT RAN')), ([], 1))
    r = run('t5-atexit', F(500, 1400, (500, 1250)) + ['wait 50'], env=env, ends=False)
    eq('5 probe, the Home swipe: ends with 13 and the atexit handlers run', (r.exits(), r.err.count('ATEXIT RAN')),
       (['exit 13'], 1))


# ==== 7: screenshots =======================================================================================================

NAME_RE = re.compile(r'^(\d{4}-\d\d-\d\d)_(\d\d)(\d\d)(\d\d)(?:_(\d+))?\.png$')
SAVED, FAILED = 'Screenshot saved', 'Screenshot failed'


def _ink(dump, x0, x1, y0=0, y1=33):
    return dump is not None and any(dump.row(y)[x] < 128 for y in range(y0, y1 + 1) for x in range(x0, x1 + 1))

def bar_plain_ok(dump, home=False):
    """SPEC-house 7: InkOS left, time middle (left out on Home), icons right; no date, percentage or note."""
    if dump is None: return False
    ok = _ink(dump, 0, 170) and _ink(dump, 850, 1071) and not _ink(dump, 170, 450)
    return ok and (not _ink(dump, 300, 772) if home else _ink(dump, 300, 772))

def has_note(name, dump, query, text=SAVED):
    """The note is drawn in the bar beside the word on the left (the gap x 170..450, rows 0..33); the rest of the bar stays."""
    ok = _ink(dump, 170, 450) and _ink(dump, 0, 170) and _ink(dump, 850, 1071)
    return check(name, ok, f'"{text}" in the bar beside InkOS', 'no note ink in the bar gap' if dump else 'no dump')

def plain_bar(name, dump, query):
    home = 's=home' in query
    return check(name, bar_plain_ok(dump, home), 'plain bar: InkOS left, time middle' + (' (none on Home)' if home else '') + ', icons right, gap clear',
                 'bar layout wrong' if dump else 'no dump')

def no_bar(name, dump):
    """In an app the top bar is gone: rows 0..39 stay blank (no InkOS, time, icons or note)."""
    ok = dump is not None and all(v == 255 for y in range(BAR) for v in dump.row(y))
    return check(name, ok, 'rows 0..39 blank: no bar', 'bar ink in rows 0..39' if dump else 'no dump')

def one_shot(name, r, day='2026-12-18', hhmm=('1542',), n=1, suffix=None):
    """The output line, the folder and the file of one screenshot (the newest of n). Returns the decoded picture."""
    lines = r.shot_lines()
    m = re.fullmatch(r'shot (.+) (\d+) (\d+)', lines[-1]) if lines else None
    if not check(f'7 {name}: {n} line(s) `shot PATH {W} {H}`', len(lines) == n and m and (m[2], m[3]) == (str(W), str(H)),
                 f'{n} x shot {r.shots}/... {W} {H}', lines):
        return None
    f = os.path.basename(m[1])
    nm = NAME_RE.match(f)
    check(f'7 {name}: the file is <folder>/YYYY-MM-DD_HHMMSS.png in IST', nm is not None and nm[1] == day and
          nm[2] + nm[3] in hhmm and os.path.dirname(os.path.abspath(os.path.join(WORK, m[1]))) == os.path.abspath(r.shots),
          f'{r.shots}/{day}_{"/".join(hhmm)}SS.png', m[1])
    if suffix is not None:
        eq(f'7 {name}: the name ends with {suffix or "no number"}', nm and (nm[5] or ''), suffix)
    files = r.files()
    check(f'7 {name}: the folder holds {n} file(s) and nothing else (no temp file, no hidden file)',
          len(files) == n and f in files, f'{n}, with {f}', files)
    try:
        pic, kind = common.read_png(os.path.join(r.shots, f))
    except (common.PngError, OSError) as e:
        check(f'7 {name}: the file is a whole PNG', False, 'a PNG', f'{type(e).__name__}: {e}')
        return None
    eq(f'7 {name}: the PNG is {W} x {H}, grey', (pic.w, pic.h, kind[1] in (0, 3)), (W, H, True))
    return pic


SHOT_AT = (800, 300)


def t7_button():
    r = run('t7-button', PANEL_OPEN + ['down %d %d' % SHOT_AT, 'wait 500', 'up', 'wait 1400', 'dump n', 'wait 900', 'dump z']
            + LATER)
    pic = one_shot('button', r)
    eq('7 button, in this order: picture, closing refresh, no bar or note, (the finger lifts,) a later app tap',
       r.toks('touchfile 800 300', start=False),
       ['PANEL', 'SHOT', 'CLOSE', 'touchfile 800 300'] + [l[4:] for l in LATER_APP])
    z = r.dump('z')
    same('7 button: the picture = the page, without the panel and without a bar', pic, z)
    same('7 button: 1.9 s after the landing the page is back, unchanged', r.dump('n'), z, BAR)
    no_bar('7 button: 1.9 s after the landing there is still no bar or note', r.dump('n'))
    no_bar('7 button: 2.8 s after the landing no bar or note', z)


def t7_button_place():
    """y 250..363 and x >= 536; the panel stays open for every other place."""
    for x, y in ((536, 250), (1071, 250), (536, 363), (1071, 363), (800, 306)):
        r = run('t7-cell', PANEL_OPEN + tap(x, y) + ['wait 400'])
        eq(f'7 a landing at ({x}, {y}) takes a screenshot and closes the panel', r.toks(start=False)[:3], ['PANEL', 'SHOT', 'CLOSE'])
    for x, y, t in ((535, 300, ['SWITCH']), (800, 249, []), (800, 364, []), (200, 247, ['SLIDER'])):
        r = run('t7-cell-not', PANEL_OPEN + tap(x, y) + ['wait 400'])
        eq(f'7 a landing at ({x}, {y}) does not', r.toks(start=False), ['PANEL'] + t)
    r = run('t7-look', PANEL_OPEN + ['dump p'])
    d = r.dump('p')
    if d:
        n = sum(1 for y in range(264, 351) for x in range(548, 1044) if d.row(y)[x] < 128)
        check('7 the Screenshot cell x >= 536, y 250..363 is drawn with ink', n > 200, '> 200 black dots', n)


def t7_button_armed():
    r = run('t7-armed', PANEL_OPEN + tap(650, 430) + ['wait 600'] + tap(*SHOT_AT) + ['wait 900', 'dump p'] + tap(*SHOT_AT) +
            ['wait 400'])
    eq('7 with "Sure?" armed the landing on Screenshot only disarms; the next one takes the picture', r.toks(start=False),
       ['PANEL', 'BUTTONS', 'BUTTONS', 'SHOT', 'CLOSE'])


def t7_newest_page():
    """The app goes on drawing under the panel (ticker): the picture shows the newest state, not the one at the opening."""
    r = run('t7-newest', ['wait 1500'] + PANEL_OPEN + ['wait 1700', 'down %d %d' % SHOT_AT, 'wait 50', 'dump now', 'wait 20',
                          'up', 'wait 100'], args=['ticker'])
    t = r.toks(start=False)
    eq('7 a tick before the panel, none on the screen while it is open; picture, then the whole page (the app had asked)',
       t[:4], ['T', 'PANEL', 'SHOT', 'PAGE'])
    pic = one_shot('ticker under the panel', r)
    same('7 the picture shows the page as it is after the closing', pic, r.dump('now'), BAR)
    if pic:
        no_bar('7 ... and no bar or note in the picture', pic)


def t7_names():
    """An existing name is never written over: _2, _3, ... The folder is made if it is missing."""
    r0 = run('t7-names-first', PANEL_OPEN + tap(*SHOT_AT) + ['wait 400'])
    pic0 = one_shot('folder missing before', r0, suffix='')
    if not r0.files():
        return
    sec = [f'2026-12-18_1542{s:02d}' for s in range(60)]
    for tag, names, suffix in (('_2', [s + '.png' for s in sec], '2'),
                               ('_3', [s + e for s in sec for e in ('.png', '_2.png')], '3'),
                               ('a gap', [s + e for s in sec for e in ('.png', '_3.png')], '2')):
        d = os.path.join(WORK, f'shots-taken{suffix}{len(names)}')
        os.makedirs(d)
        for n in names:
            open(os.path.join(d, n), 'w').write('old')
        r = run('t7-names', PANEL_OPEN + tap(*SHOT_AT) + ['wait 400'], shots=d)
        new = sorted(set(r.files()) - set(names))
        check(f'7 the names of this minute are taken ({tag}): the new file ends with _{suffix}', len(new) == 1 and
              new[0].endswith(f'_{suffix}.png') and NAME_RE.match(new[0]), f'2026-12-18_1542SS_{suffix}.png', new)
        eq(f'7 ... the old files are untouched ({tag})', sum(open(os.path.join(d, n), 'rb').read() == b'old' for n in names),
           len(names))
        if len(new) == 1:
            try:
                same(f'7 ... and the new file is the picture ({tag})', common.read_png(os.path.join(d, new[0]))[0], pic0)
            except common.PngError as e:
                check(f'7 ... the new file is a whole PNG ({tag})', False, 'a PNG', e)
    r = run('t7-names-minute', ['wait 61000'] + PANEL_OPEN + tap(*SHOT_AT) + ['wait 400'])
    one_shot('a minute later', r, hhmm=('1543',))


def t7_failed():
    """No picture can be written: `shot failed`, the panel closes, no bar note in an app, nothing left behind, the app goes on."""
    ro = os.path.join(WORK, 'shots-readonly')
    os.makedirs(ro)
    os.chmod(ro, 0o555)
    blocked = os.path.join(WORK, 'a-file')
    open(blocked, 'w').write('x')
    for what, d in (('a folder that cannot be written', ro), ('a folder that cannot be made', os.path.join(blocked, 'shots'))):
        r = run('t7-failed', PANEL_OPEN + tap(*SHOT_AT) + ['wait 1500', 'dump n', 'wait 1300', 'dump z'] + LATER, shots=d)
        eq(f'7 {what}: `shot failed`, the panel closes, no bar or note, the app goes on', r.toks(start=False),
           ['PANEL', 'NOSHOT', 'CLOSE'] + [l[4:] for l in LATER_APP])
        no_bar(f'7 {what}: no bar or note for the failure', r.dump('n'))
        no_bar(f'7 {what}: and no bar afterwards', r.dump('z'))
        eq(f'7 {what}: no file is left', r.files(), [])
    os.chmod(ro, 0o755)


def fingers(places, *moves, step=40, up=True, first_alone=()):
    """Several fingers: they land one after the other 20 ms apart, each in its own slot; each entry of moves is a list of
    places, one per finger (None: it stays), sent in one read; then they lift one after the other. first_alone: lines
    between the first landing and the second."""
    out = []
    for i, (x, y) in enumerate(places):
        out += [f'slot {i}', f'down {x} {y}', 'wait 20'] + (list(first_alone) if i == 0 else [])
    for m in moves:
        for i, p in enumerate(m):
            if p:
                out += [f'slot {i}', 'move %d %d' % p]
        out.append(f'wait {step}')
    return out + (lift(len(places)) if up else ['slot 0'])


def lift(n):
    out = []
    for i in range(n):
        out += [f'slot {i}', 'up', 'wait 10']
    return out + ['slot 0']


PL = [(300, 600), (500, 620), (700, 610)][:SHOT_FINGERS]
CANCEL = 'app tap -1000 -1000 -1000 -1000'


def down(*by, places=PL):
    return [(x, y + d) for (x, y), d in zip(places, by * len(places) if len(by) == 1 else by)]


def calm(toks, *moves):
    """Two fingers reach one read in two reports, so the app may still see the first one's move before the second's report sets
    both out: each place of moves may come once and is left out here."""
    toks = list(toks)
    for x, y in moves:
        if f'move {x} {y - BAR}' in toks:
            toks.remove(f'move {x} {y - BAR}')
    return toks


# The user's three-finger swipes, recorded on the Kindle, whose panel reports two touches. Each touch: slot, ms and place of its
# landing, ms and place of its lift.
HIS = {
    'A': [(0, 0, (845, 284), 159, (845, 378)), (1, 68, (361, 573), 341, (854, 1062))],
    'B': [(0, 0, (264, 725), 205, (264, 1155)), (1, 45, (564, 597), 228, (564, 1004)), (0, 228, (845, 1098), 250, (845, 1098))],
    'C': [(0, 0, (295, 450), 228, (295, 1020)), (1, 45, (570, 351), 228, (570, 796))],
}


def his(which, landing_first):
    """[(ms, slot, word, place)], a report every 10 ms. At the same ms a lift comes before a landing, or after it."""
    out = []
    for s, t0, a, t1, b in HIS[which]:
        out.append((t0, 1, s, 'down', a))
        if a != b:
            out += [(q, 0, s, 'move', tuple(u + (v - u) * (q - t0) // (t1 - t0) for u, v in zip(a, b))) for q in [*range(t0 + 10, t1, 10), t1]]
        out.append((t1, 2 if landing_first else 0, s, 'up', None))
    return [(q, s, w, p) for q, _, s, w, p in sorted(out, key=lambda e: e[:2])]


HIS_RUNS = [('A', False), ('B', False), ('B', True), ('C', False)]


def t7_his_swipes():
    """One picture each, and no app finger gets through (two fingers are decided at once, in an app and in the Terminal)."""
    for which, first in HIS_RUNS:
        g, now = [], 0
        for q, s, w, p in his(which, first):
            g += [f'wait {q - now}'] * (q > now) + [f'slot {s}', w + (' %d %d' % p if p else '')]
            now = q
        g += ['slot 0', 'wait 900']
        name = f'his swipe {which}' + (', the third touch lands before the second lifts' if first else '')
        r = run('t7-his', g + LATER)
        eq(f'7 {name}: one picture; the app sees neither finger, only a later normal tap', (len(r.shot_lines()), r.app()),
           (1, LATER_APP))
        for hidden in (False, True):
            r = run('t7-his-term', ['wait 1000'] + (tap(900, 95) + ['wait 800']) * hidden + ['keys'] + g + ['keys', 'wait 100'], prog=TERM, env={'SIM_PTY': '1'})
            eq(f'7 Terminal, keys {"hidden" if hidden else "open"}, {name}: one picture, nothing typed, the keys stay',
               (len(r.shot_lines()), r.starting('pty'), keys_shown(r)), (1, [], [not hidden] * 2))


def t7_three():
    r = run('t7-three', ['dump a'] + fingers(PL, down(50), down(SD)) + ['wait 1750', 'dump n', 'wait 700', 'dump z'] + LATER,
            args=['moves'])
    eq(f'7 {SHOT_FINGERS} fingers {SD} px down: the app sees neither, then the picture, no bar or note; a later tap is normal',
       r.toks(start=False), ['SHOT'] + [l[4:] for l in LATER_APP])
    pic = one_shot('the swipe', r)
    same('7 the picture = the screen before the fingers (the app never saw them)', pic, r.dump('a'))
    same('7 ... = the screen after the picture is due', pic, r.dump('z'))
    no_bar('7 2.1 s after the fingers got there there is still no bar or note', r.dump('n'))
    no_bar('7 2.8 s after it no bar or note', r.dump('z'))


def t7_three_limits():
    n = SHOT_FINGERS
    first = PL[0]
    later = [l[4:] for l in LATER_APP]
    for i in range(n):
        by = [SD] * n
        by[i] = SD - 1
        r = run('t7-99', fingers(PL, down(50), down(*by)) + LATER, args=['moves'])
        eq(f'7 finger {i + 1} only {SD - 1} px down: no screenshot; the app sees neither finger', r.toks(start=False), later)
    two = PL[:n - 1]
    r = run('t7-fewer', fingers(two, down(150, places=two)) + LATER)
    eq(f'7 only {n - 1} finger(s) 150 px down: no screenshot; it is an ordinary single finger', r.toks(start=False),
       [l[4:] for l in app_lines(*first, up=(first[0], first[1] + 150)) + LATER_APP])
    r = run('t7-up', fingers(PL, down(-150)) + LATER)
    eq('7 150 px up together: Send to Mac; the app without its own way gets a screenshot sent, the app sees neither',
       r.toks(start=False), ['SHOT'] + later)
    # Not down at the same time: the last finger lifted before the others got there.
    g = fingers(PL, up=False) + [f'slot {n - 1}', 'up', 'wait 20']
    for i in range(n - 1):
        g += [f'slot {i}', f'move {PL[i][0]} {PL[i][1] + 150}']
    g += ['wait 600'] + lift(n - 1)
    r = run('t7-notsame', g + LATER)
    eq('7 one finger lifted before the others got there: no screenshot', r.shot_lines(), [])
    r = run('t7-aside', fingers(PL, [(x + 150, y + 100) for x, y in PL]) + ['wait 500'])
    eq('7 only the way down counts: 100 px down and 150 aside is a screenshot', len(r.shot_lines()), 1)
    r = run('t7-wipe', fingers(PL, [(x + 200, y + 100) for x, y in PL]) + ['wait 500'])
    eq('7 twice as far aside as down is no screenshot: it clears the screen (his, 21 Dec 2026)', (len(r.shot_lines()), 'clear the screen' in r.err), (0, True))
    r = run('t7-order', fingers(PL, [down(100)[0]] + [None] * (n - 1), [None] + down(SD)[1:]) + ['wait 500'], args=['moves'])
    eq('7 the fingers get there one after the other: one screenshot; the app sees neither', r.toks(start=False), ['SHOT'])


def t7_set_out():
    """Two fingers freeze the app's finger at once: the app never sees a start of their stroke, however little each moves."""
    x, y = PL[0]
    for what, steps in (('the second one rests', [(40, None), (200, None)]),
                        ('the second one 23 px down', [(40, 23), (200, None)]),
                        ('the second one 300 px down, the first 23', [(10, 300), (23, None)]),
                        ('the second one sets out later', [(24, None), (60, None), (None, 24), (90, None), (70, None)])):
        g = fingers(PL, *[[None if d is None else (px, py + d) for d, (px, py) in zip(q, PL)] for q in steps])
        r = run('t7-setout', g + LATER, args=['moves'])
        eq(f'7 two fingers, {what}: the app sees neither finger, only its later tap', r.toks(start=False),
           [l[4:] for l in LATER_APP])
    # Two fingers that rest and lift without moving: nothing for the app and no picture.
    r = run('t7-rest', fingers(PL, down(0)) + LATER)
    eq('7 two fingers down and up without moving: no screenshot, the app sees neither', (r.shot_lines(), r.toks(start=False)),
       ([], [l[4:] for l in LATER_APP]))


def t7_send():
    """Two fingers up together = Send to Mac (EV_SEND). An app that takes it sends nothing else; one that declines, or has
    no way of its own, gets a screenshot sent; the app sees neither finger."""
    up = fingers(PL, down(-110)) + ['wait 700']
    r = run('t7-send-default', up + LATER)
    eq('7 two fingers up, no handler: the app has no way of its own, so a screenshot is sent and the app sees neither finger',
       r.toks(start=False), ['SHOT'] + [l[4:] for l in LATER_APP])
    r = run('t7-send-events', up + LATER, args=['events'])
    eq('7 two fingers up, handler declines EV_SEND: it hears `send`, and a screenshot is sent',
       r.toks(start=False), ['send', 'SHOT'] + [l[4:] for l in LATER_APP])
    r = run('t7-send-handle', up + LATER, args=['handle'])
    eq('7 two fingers up, handler takes EV_SEND: it hears `send` once and no screenshot is taken',
       (r.toks(start=False), r.shot_lines()), (['send'] + [l[4:] for l in LATER_APP], []))


def term_key_centers():
    """The centers of the Terminal's letter keys, from its own `keys` lines (any key height)."""
    r = run('t7-keys-layout', ['wait 1000', 'keys', 'wait 100'], prog=TERM, ends=False)
    out = {}
    for l in r.lines:
        p = l.split()
        if len(p) == 6 and p[0] == 'key':
            x0, y0, x1, y1 = map(int, p[2:])
            out[p[1]] = ((x0 + x1) // 2, (y0 + y1) // 2)
    return out


def t7_keyboard_fingers():
    """On the keyboard (a finger landing at or below ink_kb_top) every finger reaches the app at once at its own place,
    with no wait and no holding back (SPEC-shell2 6, SPEC-keys 6): a landing ends the previous key at its own place and
    starts its own key, so overlapping thumbs type in landing order, and no key waits for a lift."""
    K = term_key_centers()
    (ax, ay), (dx, dy), (gx, gy) = K['a'], K['d'], K['g']
    # Both thumbs land; the second lifts first. Trading key a then d, in landing order.
    keys = ['wait 1000', 'slot 0', f'down {ax} {ay}', 'wait 20', 'slot 1', f'down {dx} {dy}', 'wait 80',
            'slot 1', 'up', 'wait 20', 'slot 0', 'up', 'wait 300']
    r = run('t7-kb-fingers', keys, prog=TERM, env={'SIM_PTY': '1'})
    eq('7 keyboard: overlapping a and d, d lifts first: both reach the app in landing order; a then d are typed',
       r.starting('pty'), ['pty 61', 'pty 64'])
    # At the second landing the first key has already reached the app: the keys print of the marker line (at y) comes after it.
    keys = ['wait 1000', 'slot 0', f'down {ax} {ay}', 'wait 20', 'slot 1', f'down {dx} {dy}', 'wait 100',
            'keys', 'wait 100', 'slot 1', 'up', 'wait 20', 'slot 0', 'up', 'wait 300']
    r = run('t7-kb-nohold', keys, prog=TERM, env={'SIM_PTY': '1'})
    mark = max((i for i, l in enumerate(r.lines) if l == 'keys end'), default=-1)
    first = min((i for i, l in enumerate(r.lines) if l == 'pty 61'), default=-1)
    check('7 keyboard: the first key types at the second landing, not held back to a lift', mark >= 0 and 0 <= first < mark,
          f'pty 61 before line {mark} (the later keys)', (first, mark, r.lines[-8:]))
    # Three overlapping thumbs: each landing counts (SPEC-keys 6: repeat in landing order).
    keys = ['wait 1000', 'slot 0', f'down {ax} {ay}', 'wait 20', 'slot 1', f'down {dx} {dy}', 'wait 20',
            'slot 2', f'down {gx} {gy}', 'wait 80', 'slot 1', 'up', 'wait 20', 'slot 0', 'up', 'wait 20',
            'slot 2', 'up', 'wait 300']
    r = run('t7-kb-fingers3', keys, prog=TERM, env={'SIM_PTY': '1'})
    eq('7 keyboard: three overlapping thumbs, the middle lifts first: each landing counts, a then d then g typed',
       r.starting('pty'), ['pty 61', 'pty 64', 'pty 67'])


def t7_three_after():
    """Nothing more from these fingers until all have lifted."""
    later = [l[4:] for l in LATER_APP]
    r = run('t7-after', fingers(PL, down(100), down(300), down(0), down(400)) + ['wait 900'] + LATER, args=['moves'])
    eq('7 the fingers go on moving after the screenshot: one picture, nothing for the app until a later tap',
       r.toks(start=False), ['SHOT'] + later)
    g = fingers(PL, down(100)) + ['wait 1500']
    r = run('t7-twice', g + g)
    names = r.files()
    eq('7 the same again after all have lifted: a second picture, another name', (len(r.shot_lines()), len(names)), (2, 2))


def t7_three_wait():
    """The picture comes SHOT_WAIT (300 ms) after the fingers got there, or before the next landing if that comes first."""
    g = fingers(PL, down(100), step=0, up=False)
    r = run('t7-wait299', g + ['wait 299'])
    eq('7 299 ms after the fingers got there: no picture yet', r.shot_lines(), [])
    r = run('t7-wait320', g + ['wait 320'])
    eq('7 320 ms after: the picture is there', len(r.shot_lines()), 1)
    r = run('t7-lift-early', fingers(PL, down(100), step=20) + ['wait 400'])
    eq('7 the fingers lift 20 ms after they got there: the picture is still taken', len(r.shot_lines()), 1)
    r = run('t7-next', ['dump a'] + fingers(PL, down(100), step=20) + ['wait 130'] + tap(500, 700, 30) + ['wait 20'])
    eq('7 a landing 180 ms after: the picture is taken before the app hears of it',
       r.toks(start=False), ['SHOT', 'down 500 660', 'tap 500 660 500 660'])
    pic = one_shot('taken early', r)
    same('7 ... and it shows the page without what that tap drew', pic, r.dump('a'))
    r = run('t7-next-late', fingers(PL, down(100), step=20) + ['wait 400'] + tap(500, 700, 30) + ['wait 20'])
    eq('7 a landing after the 300 ms: one picture only', len(r.shot_lines()), 1)
    r = run('t7-next-top', fingers(PL, down(100), step=20) + ['wait 130'] + tap(100, 20, 30) + ['wait 20'], ends=False)
    eq('7 a tap in the top rows 180 ms after: the picture is taken, and the top tap is no button of the shell',
       r.toks(start=False), ['SHOT'])


def t7_held_dropped():
    """A finger in the top band or the Home zone is dropped as soon as a second finger lands; the app sees neither."""
    for what, land, steps, glance in (
            ('in the Glance zone, pulls 150 px', (300, 60), [(50, 0), (150, 0)], PIC),
            ('in the panel zone, pulls 150 px, the second goes 23 px down', (900, 60), [(50, 23), (150, 23)], None),
            ('in the top rows, only lifts', (100, 20), [], None),
            ('in the Home zone, goes 150 px up', (300, 1400), [(-60, 0), (-150, 0)], None),
            ('in the Home zone, only lifts', (300, 1400), [], None),
            ('below the top rows, only lifts', (900, 60), [], None),
            ('in the panel zone; both go 24 px down, then the first 150', (900, 60), [(24, 24), (150, 24)], None),
            ('in the Glance zone; both go 24 px down, then the first 150', (300, 60), [(24, 24), (150, 24)], PIC)):
        places = [land, (500, 600)]
        g = fingers(places, *[[(px, py + d) for d, (px, py) in zip(q, places)] for q in steps], up=False)
        r = run('t7-held', g + ['slot 0', 'up', 'wait 300', 'slot 1', 'up', 'wait 10', 'slot 0', 'wait 300'], glance=glance, args=['moves'], ends=None)
        eq(f'7 two fingers, the first {what}: held finger dropped, no sheet, nothing for the app', r.toks(start=False), [])
    for what, places in (('Glance zone', [(200, 40), (400, 60)]), ('panel zone', [(800, 60), (980, 40)]), ('both zones', [(600, 60), (850, 70)])):
        r = run('t7-held-shot', fingers(places, *[down(d, places=places) for d in range(15, 121, 15)], step=10) + ['wait 900'] + LATER, glance=PIC)
        eq(f'7 two fingers swipe down from the top band ({what}): a screenshot, no sheet, nothing for the app',
           r.toks(start=False), ['SHOT'] + [l[4:] for l in LATER_APP])
    for what, places, by, exp in (('from the Home zone up: Send to Mac, screenshot sent, no Go Home', [(300, 1400), (480, 1410)], range(-20, -201, -20), (False, 1)),
                                  ('from y 1390 down to the edge, 48 px: nothing', [(300, 1390), (480, 1395)], range(12, 49, 12), (False, 0)),
                                  ('from y 1380 down to the edge, 65 px: a screenshot', [(300, 1380), (480, 1382)], range(13, 66, 13), (False, 1))):
        r = run('t7-bottom', fingers(places, *[down(d, places=places) for d in by], step=20) + ['wait 900'] + LATER, ends=None)
        eq(f'7 two fingers swipe {what}', (bool(r.exits()), len(r.shot_lines()), r.app()[-2:] == LATER_APP), (*exp, True))


def t7_three_sheet():
    """Not while a sheet is open."""
    places = [(300, 260), (500, 300), (200, 290)][:SHOT_FINGERS]
    r = run('t7-sheet', PANEL_OPEN + fingers(places, down(120, places=places)) + ['wait 900'])
    eq('7 the panel open: three fingers 120 px down: no screenshot', r.shot_lines(), [])
    eq('7 ... the app gets nothing', r.app(), [])


def t7_term():
    """In the Terminal: the first finger rests on a key."""
    k = (329, 1224)                              # the key d
    places = [k, (500, 600), (700, 620)][:SHOT_FINGERS]
    g = ['wait 1000', 'out some text', 'wait 1000', 'dump a'] + fingers(places, down(110, places=places)) + ['wait 2900', 'dump z']
    r = run('t7-term', g, prog=TERM, env={'SIM_PTY': '1'})
    eq('7 Terminal: the key under the first finger types nothing', r.starting('pty'), [])
    same('7 Terminal: its pressed look is gone afterwards', r.dump('z'), r.dump('a'), BAR)
    pic = one_shot('Terminal', r)
    same('7 Terminal: the picture = the screen (grey levels cut to 16)', pic, r.dump('a'), tol=16)


def t7_term_keys():
    """Fingers off the keyboard follow the two-finger rule: the app sees neither, the keys stay as they are; on the
    keyboard every finger reaches the app at once (t7_keyboard_fingers)."""
    for hidden in (False, True):
        pre, y, s = (tap(900, 95) + ['wait 800'], 1290, 'hidden') if hidden else ([], 400, 'open')
        places = [(x, y + 5 * i) for i, x in enumerate((300, 500, 700)[:SHOT_FINGERS])]
        for by, shot in ((110, True), (0, False)):
            r = run('t7-term-keys', ['wait 1000'] + pre + ['keys'] + fingers(places, down(by, places=places)) + ['wait 900', 'keys', 'wait 100'],
                    prog=TERM, env={'SIM_PTY': '1'})
            want = [not hidden, not hidden]
            eq(f'7 Terminal, keys {s}, {SHOT_FINGERS} fingers at y {y} {by} px down: ' +
               ('a screenshot, the keys stay as they are' if shot else 'no screenshot, the app sees neither finger, the keys stay'),
               (len(r.shot_lines()), keys_shown(r), r.starting('pty')), (int(shot), want, []))


def t7_closing_finger():
    """A finger that closed a sheet does not count towards the three, however far it goes."""
    for sheet, op, g, land in (('the panel, landing below it', PANEL_OPEN, None, (300, 600)),
                               ('the panel, landing in the bar', PANEL_OPEN, None, (500, 20)),
                               ('Glance, landing on it', GLANCE_OPEN, PIC, (300, 200)),
                               ('Glance, landing below it', GLANCE_OPEN, PIC, (300, 600))):
        for n in (SHOT_FINGERS - 1, SHOT_FINGERS):
            places = [land] + [(400 + 150 * i, 640 + 10 * i) for i in range(n)]
            for how, by in (('all of them', [110] * (n + 1)), ('only the others', [0] + [110] * n)):
                r = run('t7-closing', op + fingers(places, down(50, places=places), down(*by, places=places)) + ['wait 900'] + LATER, glance=g)
                shot = n == SHOT_FINGERS
                eq(f'7/2.1 a finger closes {sheet}, stays down, and {n} more land; {how} go 110 px down: {"a" if shot else "no"} screenshot',
                   len(r.shot_lines()), int(shot))
                eq('7/2.1 ... and a tap after all have lifted reaches the app', r.app()[-2:], LATER_APP)


SHOT_C = r"""
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/resource.h>
#include "shot.h"
/* argv: RAW PITCH W H PATH LIMIT: RAW holds PITCH * H bytes; LIMIT > 0: no file may grow over LIMIT bytes (a full disk) */
int main(int argc, char **argv) {
    if (argc != 7) return 9;
    int pitch = atoi(argv[2]), w = atoi(argv[3]), h = atoi(argv[4]);
    size_t n = (size_t)(pitch * (h - 1) + w); /* exactly what may be read: one byte more is an address error */
    uint8_t *d = malloc(n);
    FILE *f = fopen(argv[1], "rb");
    if (!d || !f || fread(d, 1, n, f) != n) return 9;
    fclose(f);
    if (atoi(argv[6]) > 0) {
        signal(SIGXFSZ, SIG_IGN);
        struct rlimit l = {(rlim_t)atoi(argv[6]), RLIM_INFINITY};
        if (setrlimit(RLIMIT_FSIZE, &l)) return 9;
    }
    const char *path = argv[5];
    int r = shot_png((const uint8_t *)d, pitch, w, h, path);
    free(d);
    printf("%d\n", r);
    return 0;
}
"""


def t7_shot_h():
    """desk/shot.h alone, with the signature of section 7: every size, pitch and grey, and a write that fails."""
    import random
    src, exe = os.path.join(WORK, 'shot-test.c'), os.path.join(WORK, 'shot-test')
    open(src, 'w').write(SHOT_C)
    c = subprocess.run(['cc', '-std=gnu11', '-g', '-fsanitize=address,undefined', '-Wall', '-Wextra', '-I', common.DESK, '-o',
                        exe, src], capture_output=True, text=True)
    if not check('7 shot.h: a program that only includes it and calls shot_png compiles without warnings', c.returncode == 0 and
                 not c.stderr.strip(), 'no message', c.stderr[-800:]):
        return
    rnd = random.Random(20261220)
    d = os.path.join(WORK, 'shot-h')
    os.makedirs(d)

    def call(name, raw, pitch, w, h, path, limit=0):
        global LAST
        rawf = os.path.join(d, name + '.raw')
        open(rawf, 'wb').write(raw)
        LAST = f"'{exe}' '{rawf}' {pitch} {w} {h} '{path}' {limit}"
        p = subprocess.run([exe, rawf, str(pitch), str(w), str(h), path, str(limit)], capture_output=True, text=True)
        check(f'7 shot.h, {name}: no sanitizer report', p.returncode == 0 and not p.stderr, 'none', (p.returncode, p.stderr[-500:]))
        return p.stdout.strip()

    ramp = bytes((x * 255 // (W - 1)) for x in range(W))
    for name, pitch, w, h, raw in (
            ('1 x 1', 1, 1, 1, b'\x80'), ('7 x 3, pitch 9', 9, 7, 3, rnd.randbytes(27)), ('8 x 1', 8, 8, 1, rnd.randbytes(8)),
            ('every grey', 256, 256, 2, bytes(range(256)) * 2),
            ('whole screen, noise, pitch 1088', 1088, W, H, rnd.randbytes(1088 * H)),
            ('whole screen, smooth', W, W, H, ramp * H), ('whole screen, white', W, W, H, b'\xff' * (W * H)),
            ('whole screen, black and white noise', W, W, H, bytes(v & 1 and 255 for v in rnd.randbytes(W * H)))):
        path = os.path.join(d, re.sub(r'\W+', '-', name) + '.png')
        eq(f'7 shot.h, {name}: returns 0', call(re.sub(r'\W+', '-', name), raw, pitch, w, h, path), '0')
        try:
            pic, _ = common.read_png(path)
        except (common.PngError, OSError) as e:
            check(f'7 shot.h, {name}: a whole PNG', False, 'a PNG', f'{type(e).__name__}: {e}')
            continue
        want = common.Dump(w, h, b''.join(raw[y * pitch:y * pitch + w] for y in range(h)))
        eq(f'7 shot.h, {name}: {w} x {h}', (pic.w, pic.h), (w, h))
        same(f'7 shot.h, {name}: the dots (grey may be cut to 16 levels)', pic, want, 0, h - 1, tol=16)
        if set(raw) <= {0, 255}:
            same(f'7 shot.h, {name}: black stays black and white stays white', pic, want, 0, h - 1)
    small = b'\x55' * 64
    before = sorted(os.listdir(d))
    eq('7 shot.h, a folder that does not exist: -1', call('nofolder', small, 8, 8, 8, os.path.join(d, 'none', 'x.png')), '-1')
    noise = rnd.randbytes(W * H)
    for limit in (1, 100, 5000, 60000):
        path = os.path.join(d, f'full{limit}.png')
        eq(f'7 shot.h, the disk is full after {limit} bytes: -1', call(f'full{limit}', noise, W, W, H, path, limit), '-1')
    left = [f for f in os.listdir(d) if f not in before and not f.endswith('.raw')]
    eq('7 shot.h: a failed picture leaves no file behind', left, [])


# ==== 8: the hooks ===========================================================================================================

def t8_hooks():
    """The Home swipe switched off (`homeswipe 0`: a drawing app), and the keys open (`kb 1`: only a flick, see t4_keys_open)."""
    up = F(500, 1400, (500, 1200))
    plain = app_lines(500, 1400, (500, 1200), up=(500, 1200))
    off = 'homeswipe 0'
    for pre in ([off], [off, 'kb 1'], ['kb 1', off]):
        s = ', '.join(pre)
        for y in (1380, 1400, 1440):
            r = run('t8-off', pre + ['wait 100'] + F(500, y, (500, y - 200)) + LATER, args=['moves'])
            eq(f'8 `{s}`: a swipe up from y {y} is the app\'s', r.app(), app_lines(500, y, (500, y - 200), up=(500, y - 200)) + LATER_APP)
        r = run('t8-off-time', pre + ['wait 100'] + tap(500, 1400, 1500) + ['wait 50'], args=['ticker'])
        eq(f'8 `{s}`: a landing there is not held back', r.toks(start=False), ['down 500 1360', 'T', 'tap 500 1360 500 1360'])
        x, y = 500, 1410
        strokes = [(x + 10 * i, y - 25 * i) for i in range(1, 9)]
        r = run('t8-off-draw', pre + ['wait 100'] + F(x, y, *strokes, step=10) + LATER, args=['moves'])
        eq(f'8 `{s}`: a quick stroke up from the bottom: the app gets every place', r.app(), app_lines(x, y, *strokes, up=strokes[-1]) + LATER_APP)
    for word, off, on in (('kb', 1, 0), ('homeswipe', 0, 1)):
        r = run('t8-on', [f'{word} {off}', 'wait 100', f'{word} {on}', 'wait 100'] + up + ['wait 50'], ends=False)
        goes_home(f'8 `{word} {off}`, then `{word} {on}`: Go Home works again', r, (500, 1200))
        r = run('t8-default', [f'{word} {on}', 'wait 100'] + up + ['wait 50'], ends=False)
        goes_home(f'8 `{word} {on}` is the start value', r, (500, 1200))
        r = run('t8-toprows', [f'{word} {off}', 'wait 100'] + tap(100, 20) + ['wait 50'], ends=False)
        eq(f'8 `{word} {off}`: a tap in the top rows is still no button of the shell (no Go Home, nothing for the app)',
           (r.exits(), r.app(), r.toks(start=False)), ([], [], []))
        r = run('t8-top', [f'{word} {off}', 'wait 100'] + PANEL_OPEN + CLOSE_TAP + tap(500, 20) + ['wait 100'] + tap(500, 20) +
                ['wait 900'])
        eq(f'8 `{word} {off}`: the panel still opens and closes; top taps never clean', r.toks(start=False), ['PANEL', 'CLOSE'])
    r = run('t8-both', ['kb 1', 'homeswipe 0', 'wait 50', 'kb 0', 'wait 50'] + up + LATER, args=['moves'])
    eq('8 the two do not undo each other: `homeswipe 0` stays after `kb 1`, `kb 0`', r.app(), plain + LATER_APP)


# ==== 4, "Keys open": a flick from the lower space bar ====================================================================

KB = ['kb 1', 'wait 100']


def ups(x, y, *places, at=None):
    """A finger that lands at (x, y); places: (ms after the landing, px up, px aside), one read each; at: ms of the lift, else 50 ms
    after the last place. A place at the lift's own time is first seen at the lift."""
    g, now = [f'down {x} {y}'], 0
    for ms, up, dx in places:
        g += [f'wait {ms - now}'] * (ms > now) + [f'move {x + dx} {y - up}']
        now = ms
    at = now + 50 if at is None else at
    return g + [f'wait {at - now}'] * (at > now) + ['up']


def t4_keys_open():
    """kb 1: what the app gets of a finger from the bottom (with `moves`), from both sides of each limit."""
    X = 500
    P = lambda y, up, dx=0: (X + dx, y - up)

    def home(name, y, *places, at=None):
        last = next((q for q in places if q[1] >= 120 and q[1] >= 2 * abs(q[2])), places[-1])
        r = run('t4k-home', KB + ups(X, y, *places, at=at) + ['wait 300'], args=['moves'], ends=False)
        goes_home(f'4 keys open, {name}: Go Home', r, P(y, last[1], last[2]))
        eq(f'4 keys open, {name}: the app gets nothing', r.app(), [])

    def app(name, y, seen, *places, at=None, also=()):
        """The app's finger: down at the landing, a move for each place of `seen`, the tap."""
        last = places[-1]
        r = run('t4k-app', KB + ups(X, y, *places, at=at) + LATER, args=['moves'])
        one = lambda q: app_lines(X, y, *[P(y, *s) for s in q], up=P(y, last[1], last[2])) + LATER_APP
        want = [one(seen)] + [one(q) for q in also]
        check(f'4 keys open, {name}: the app\'s finger', r.app() in want, ' or '.join(map(str, want)), r.app())

    # The landing.
    app('landing 1349, 130 px up after 100 ms', 1349, [(130,)], (100, 130, 0))
    home('landing 1350, 130 px up after 100 ms', 1350, (100, 130, 0))
    home('landing 1417, 130 px up after 100 ms', 1417, (100, 130, 0))
    home('landing 1418, 130 px up after 100 ms', 1418, (100, 130, 0))
    app('landing 1350, 130 px up after 400 ms', 1350, [(130,)], (400, 130, 0))
    app('landing 1417, 130 px up after 400 ms', 1417, [(130,)], (400, 130, 0))
    home('landing 1418, 130 px up after 400 ms (no time limit there)', 1418, (400, 130, 0))
    home('landing 1447, 130 px up after 3 s', 1447, (1000, 60, 0), (3000, 130, 0))
    app('landing 1417, 80 px up in 100 ms, then the lift: not swallowed', 1417, [(80,)], (100, 80, 0))
    r = run('t4k-short', KB + ups(X, 1418, (100, 80, 0)) + LATER, args=['moves'])
    eq('4 keys open, landing 1418, 80 px up in 100 ms, then the lift: swallowed, as without keys', r.app(), LATER_APP)
    # The way and the time.
    app('119 px up after 100 ms', 1400, [(119,)], (100, 119, 0))
    home('120 px up after 100 ms', 1400, (100, 120, 0))
    home('120 px up after 249 ms', 1400, (249, 120, 0))
    home('120 px up after 250 ms', 1400, (250, 120, 0))
    app('120 px up after 251 ms', 1400, [(120,)], (251, 120, 0))
    home('100 px up after 200 ms, 120 after 250', 1400, (200, 100, 0), (250, 120, 0))
    app('100 px up after 200 ms, 120 after 251: it gets only the newest place', 1400, [(120,)], (200, 100, 0), (251, 120, 0))
    app('5 px after 251 ms: given up there; 200 px up after 280 ms are its own', 1400, [(5,), (200,)], (251, 5, 0), (280, 200, 0))
    home('3 px at 100 ms, 119 at 240, 121 at 250', 1400, (100, 3, 0), (240, 119, 0), (250, 121, 0))
    # The slant.
    for up, dx in ((120, 60), (120, -60), (122, 61), (300, 150)):
        home(f'{up} up and {dx:+d} aside', 1400, (100, up, dx))
    for up, dx in ((120, 61), (120, -61), (300, 151), (24, 13), (0, 24), (-24, 0), (0, -24)):
        app(f'{up} up and {dx:+d} aside', 1400, [(up, dx)], (100, up, dx))
    app('24 px aside after 40 ms, then 200 px up after 100 ms', 1400, [(0, 24), (200, 24)], (40, 0, 24), (100, 200, 24))
    app('24 px down after 40 ms, then 200 px up after 100 ms', 1400, [(-24,), (200,)], (40, -24, 0), (100, 200, 0))
    # First seen at the lift.
    home('120 px first seen at the lift after 100 ms', 1400, (100, 120, 0), at=100)
    home('120 px first seen at the lift after 250 ms', 1400, (250, 120, 0), at=250)
    app('120 px first seen at the lift after 251 ms', 1400, [(120,)], (251, 120, 0), at=251, also=[[]])
    app('80 px first seen at the lift after 100 ms: with its move', 1400, [(80,)], (100, 80, 0), at=100)
    # Taps: no move, or after 250 ms the moves of a normal finger.
    app('a tap', 1400, [], (60, 0, 0))
    app('23 px up and aside within 250 ms, then the lift: a tap', 1400, [], (100, 23, 23), (200, 23, -23))
    app('23 px up first seen at the lift: a tap', 1400, [], (100, 23, 0), at=100, also=[[(23,)]])
    # Held back, or not: the ticker (T, once a second) shows when the app hears of the finger.
    for y, held in ((1349, False), (1350, True), (1417, True), (1418, True)):
        d, t = f'down 500 {y - BAR}', f'tap 500 {y - BAR} 500 {y - BAR}'
        r = run('t4k-held', KB + tap(500, y, 1500) + ['wait 100'], args=['ticker'])
        eq(f'4 keys open, landing {y}, still for 1.5 s: {"held back, down and tap at the lift" if held else "the app has it at once"}',
           r.toks(start=False), ['T', d, t] if held else [d, 'T', t])
    r = run('t4k-late', KB + ['down 500 1400', 'wait 1500', 'move 500 1399', 'wait 1500', 'up', 'wait 100'], args=['moves', 'ticker'])
    eq('4 keys open, the first report after 1.5 s: the finger is the app\'s from there on', r.toks(start=False),
       ['T', 'down 500 1360', 'move 500 1359', 'T', 'tap 500 1360 500 1359'])
    r = run('t4k-sleep', ['wake 5000'] + KB + ['down 500 1400', 'wait 50', 'power', 'wait 8000', 'move 500 1250', 'wait 50', 'up'] + LATER, args=['moves'])
    eq('4/9 keys open, a finger held back at y 1400 is gone after a sleep', r.app(), ['app power'] + LATER_APP)
    # A sheet comes first.
    r = run('t4k-sheet', KB + PANEL_OPEN + ups(X, 1400, (100, 200, 0)) + LATER, args=['moves'])
    eq('2.1 keys open, the panel open: a flick from the space bar only closes it', r.toks(start=False), ['PANEL', 'CLOSE'] + [l[4:] for l in LATER_APP])
    # Without the keys nothing has changed.
    r = run('t4k-none', ups(X, 1379, (100, 200, 0)) + LATER, args=['moves'])
    eq('4 no keys, landing 1379, 200 px up after 100 ms: the app\'s', r.app(), app_lines(X, 1379, (X, 1179), up=(X, 1179)) + LATER_APP)
    goes_home('4 no keys, landing 1380, 120 px up after 2 s: Go Home', run('t4k-none2', ups(X, 1380, (1000, 60, 0), (2000, 120, 0)) + ['wait 300'], ends=False),
              (X, 1260))


def t4_keys_open_fingers():
    """kb 1: two thumbs on the keys (SPEC-keys 6, SPEC-shell2 6): the second landing ends the first with EV_TAP at its
    landing and place, then starts the new finger as usual; the old slot is ignored until its lift."""
    for y in (1349, 1400, 1430):
        for what, order, by in (('the first lifts first', (0, 1), 0), ('the second lifts first', (1, 0), 0), ('both roll 17 px down', (0, 1), 17)):
            places = [(500, y), (300, 1200)]
            g = fingers(places, down(by, places=places), up=False) + [q for i in order for q in (f'slot {i}', 'up', 'wait 60')] + ['slot 0']
            want = app_lines(500, y, up=(500, y)) + app_lines(300, 1200, up=(300, 1200 + by))
            eq(f'4/7 keys open, two thumbs, the first at y {y}, {what}', run('t4k-thumbs', KB + g + LATER).app(), want + LATER_APP)
    g = fingers([(500, 1400), (300, 600)], [(500, 1330), None], [(500, 1270), None], step=50)
    r = run('t4k-flick2', KB + g + ['wait 300'], ends=False)
    eq('4/7 keys open, a second finger rests, the first flicks up from y 1400: two fingers, no Go Home, the app sees neither',
       (r.exits(), r.app(), r.toks(start=False)), ([], [], []))


def keys_shown(r):
    """Terminal: are keys on the screen, at each `keys` line of the script?"""
    out, n = [], 0
    for l in r.lines:
        if l.startswith('key '):
            n += 1
        elif l == 'keys end':
            out, n = out + [n > 0], 0
    return out


def t8_terminal():
    """The Terminal tells the shell whether its keys are on the screen, at its start too, whatever opens or closes them: its
    button, or a tap in the text and one at the bottom (SPEC-keys 2)."""
    up, btn = F(500, 1400, (500, 1340), (500, 1260), step=150), tap(900, 95) + ['wait 800']  # 140 px, at 300 ms: no flick
    close, low = tap(500, 400) + ['wait 800'], tap(500, 1300) + ['wait 800']
    r = run('t8-term-start', ['wait 1000'] + up + ['wait 300'], prog=TERM)
    eq('8 Terminal at its start (keys on the screen): no Home swipe from the space bar in 300 ms', r.exits(), [])
    for tag, how, g, shown in (
            ('hidden', 'after "Hide keys"', btn, False), ('tapped', 'its keys closed by a tap in the text', close, False),
            ('shown', 'keys closed and opened by the button', btn * 2, True),
            ('shown-tap', 'keys closed and opened by taps', close + low, True),
            ('shown-btn', 'keys closed by a tap, opened by the button', close + btn, True),
            ('shown-zone', 'keys opened by a tap in the Home zone (y 1400)', btn + tap(500, 1400) + ['wait 800'], True),
            ('closed-again', 'keys closed, opened and closed by taps', close + low + close, False),
            ('missed', 'keys hidden, then a tap in the text, which opens nothing', btn + close, False)):
        r = run('t8-term-' + tag, ['wait 1000'] + g + ['keys'] + up + ['wait 300'], prog=TERM, ends=True if shown else None)
        eq(f'8 (setup) Terminal, {how}: are its keys on the screen?', keys_shown(r), [shown])
        if shown:
            eq(f'8 Terminal, {how}: no Home swipe from the space bar in 300 ms', r.exits(), [])
        else:
            goes_home(f'8 Terminal, {how}: the Home swipe works, also in 300 ms', r, (500, 1260))
    r = run('t8-term-top', ['wait 1000'] + tap(100, 20) + ['wait 50'], prog=TERM, ends=False)
    eq('3 Terminal with its keys on the screen: a tap in the top rows does not go Home (no bar)',
       (r.exits(), r.app(), r.toks(start=False)), ([], [], []))


def t2_terminal_sheet():
    """Fingers that are not the Terminal's never open or close its keys: the tap that closes a sheet, bar taps, held fingers."""
    hide = tap(900, 95) + ['wait 800']
    for hidden in (False, True):
        pre, y, s = (hide, 1200, 'hidden') if hidden else ([], 600, 'open')
        for what, g in (('the panel closed by a tap', PANEL_OPEN + tap(500, y)), ('Glance closed by a tap', GLANCE_OPEN + tap(500, y)),
                        ('two taps on the bar (Clean Screen)', tap(500, 20) + ['wait 100'] + tap(500, 20)),
                        ('a pull from the top that opens nothing', F(900, 60, (900, 130)))):
            r = run('t2-term-sheet', ['wait 1000'] + pre + ['keys'] + g + ['wait 800', 'keys', 'wait 100'], prog=TERM, glance=PIC,
                    env={'SIM_PTY': '1'})
            eq(f'2 Terminal, keys {s}, {what} at y {y}: the keys stay, nothing is typed' if 'closed' in what else
               f'2 Terminal, keys {s}, {what}: the keys stay, nothing is typed', (keys_shown(r), r.starting('pty')),
               ([not hidden] * 2, []))


def t8_no_shell():
    """Without the shell nothing of this exists and the hooks do nothing."""
    env = {'INK_NO_SHELL': '1'}
    f = lambda x, y, *m: [f'app down {x} {y}'] + [f'app move {a} {b}' for a, b in m] + \
                         ['app tap %d %d %d %d' % ((x, y) + (m[-1] if m else (x, y)))]
    r = run('t8-noshell', ['kb 0', 'homeswipe 1', 'wait 50'] + tap(100, 20) + ['wait 100'] + tap(500, 20) + ['wait 100'] +
            tap(500, 20) + ['wait 100'] + F(500, 1400, (500, 1200)) + ['wait 300'], env=env, args=['moves'])
    eq('8 INK_NO_SHELL: bar taps and a swipe up from the bottom are the app\'s (whole screen, no offset)', r.app(),
       f(100, 20) + f(500, 20) * 2 + f(500, 1400, (500, 1200)))
    r = run('t8-noshell3', fingers(PL, down(120)) + ['wait 900'], env=env)
    eq('8 INK_NO_SHELL: three fingers take no screenshot', (r.shot_lines(), r.files()), ([], []))


# ==== 9: after a sleep =======================================================================================================

WAKE = ['power', 'wait 8000']


def t9_sleep():
    z = ['wake 5000']
    r = run('t9-held-home', z + ['down 500 1400', 'wait 50'] + WAKE + ['move 500 1200', 'wait 50', 'up'] + LATER, args=['moves'])
    eq('9 a finger held in the Home zone is gone after a sleep: no Go Home, nothing for the app', r.app(), ['app power'] + LATER_APP)
    r = run('t9-held-alpine', z + ['down 100 20', 'wait 50'] + WAKE + ['up'] + LATER)
    eq('9 a finger held in the top rows: its lift after the sleep does nothing', r.app(), ['app power'] + LATER_APP)
    r = run('t9-sure', z + PANEL_OPEN + tap(650, 430) + ['wait 600'] + WAKE + PANEL_OPEN + tap(650, 430) + ['wait 600'])
    eq('9 an armed "Sure?" is gone: after the wake the first tap on Restart arms again', r.toks(start=False),
       ['PANEL', 'BUTTONS', 'power', 'FLASH', 'sleep', 'wake', 'FLASH', 'PANEL', 'BUTTONS'])
    r = run('t9-pending', z + fingers(PL, down(100), step=20) + ['wait 50'] + WAKE)
    eq('9 a pending screenshot is dropped by a sleep', (r.shot_lines(), r.files()), ([], []))
    r = run('t9-note', z + PANEL_OPEN + tap(*SHOT_AT) + ['wait 600', 'dump n'] + ['wait 100'] + WAKE + ['dump z'])
    t = r.toks(start=False)
    eq('9 no bar or note in an app, also not after a sleep: only the quiet wake flash', t[t.index('wake'):] if 'wake' in t else t,
       ['wake', 'FLASH'])
    no_bar('9 (setup) no bar or note before the sleep', r.dump('n'))
    no_bar('9 no bar or note after the wake', r.dump('z'))
    # The records of which fingers are down: the lifts of these fingers are never reported.
    r = run('t9-records', z + fingers(PL, down(100), up=False) + ['wait 600'] + WAKE + ['slot 0'] + tap(500, 700) + ['wait 600'])
    eq('9 fingers of a screenshot whose lifts got lost in the sleep do not block the next tap', r.app()[-2:], LATER_APP)
    two = PL[:SHOT_FINGERS - 1]
    if two:
        n = len(two)
        r = run('t9-count', z + fingers(two, up=False) + WAKE + [f'slot {n}'] + tap(500, 700) + ['slot 0', 'wait 600'])
        got = r.app()
        check('9 fingers that were down before a sleep are not counted after it: a new finger is a normal tap',
              got[-2:] == LATER_APP, LATER_APP, got)
        r = run('t9-count-top', z + fingers(two, up=False) + WAKE + [f'slot {n}'] + tap(100, 20) + ['wait 50'], ends=False)
        eq('9 ... and a tap in the top rows is no button of the shell (no Go Home)', (r.exits(), r.app()), ([], ['app power']))


def t9_lost():
    """The kernel reports lost records (SYN_DROPPED): the lost lifts must not block the touch."""
    if not known('lost'):
        note('9: the probe\'s script language has no line for lost records (SYN_DROPPED): tested in Desk only (desk_lost)')
        return
    r = run('t9-lost', fingers(PL, down(100), up=False) + ['wait 600', 'lost', 'wait 200', 'slot 0'] + tap(500, 700) + ['wait 600'])
    eq('9 the lifts of a screenshot\'s fingers are lost: the next tap reaches the app', r.app()[-2:], LATER_APP)


# ==== Desk ====================================================================================================================

DESK_EXE = None
DESK_CODES = {}
A = 'home'
WEB, AI, BOOKS, ROOM_NOTES, TERMINAL, FILES, SETTINGS, MORE = ((268, 700), (900, 700), (216, 925), (536, 925), (856, 925), (296, 1175), (776, 1175), (886, 1374))
FREE = [(200, 260), (320, 280), (440, 270)]                    # px: sky and clock, no room and no bar
APP_PATHS = ['/root/apps/' + n for n in ('web', 'ai', 'books', 'notes', 'term', 'files', 'settings', 'more')]
START = {'web': 'start /root/apps/web', 'ai': 'start /root/apps/ai', 'books': 'start /root/apps/books', 'notes': 'start /root/apps/notes',
         'term': 'start /root/apps/term', 'files': 'start /root/apps/files', 'settings': 'start /root/apps/settings', 'more': 'start /root/apps/more'}


class DeskRun:
    """A run of Desk on the Mac. events: (ms since Desk's start, script line). Every program the house may start is
    installed. The power button ends the run 4 s after the last event and after the longest sleep asked for."""
    def __init__(self, events, clock='15:42', glance=None, shots=None):
        global LAST, SHOTS
        SHOTS += 1
        self.dir = os.path.join(WORK, f'desk-{SHOTS}')
        os.makedirs(self.dir)
        self.shots = shots or os.path.join(self.dir, 'shots')
        events = list(events)
        # Start every session after Coming Home has settled (11 s), so the tests see the page at rest; report times as if
        # the session began at once. A tail lets the note and its 2 s timer finish.
        offset = self.offset = 11000 if any(t > 0 for t, _ in events) else 0
        lines, now = ["installed " + p for p in APP_PATHS] + [f'clock {clock}'], 0
        for t, l in sorted([e for e in events if e[0] == 0], key=lambda e: e[0]):
            lines.append(l)
        if offset:
            lines.append(f'after {offset}')
            now = offset
        for t, l in sorted([(t + offset, l) for t, l in events if t > 0], key=lambda e: e[0]):
            if t > now:
                lines.append(f'after {t - now}')
                now = t
            lines.append(l)
        lines.append('after 6000')
        path = os.path.join(self.dir, 'script.txt')
        open(path, 'w').write('\n'.join(lines) + '\n')
        env = {k: v for k, v in os.environ.items() if not k.startswith(('INK_', 'DESK_SIM_'))}
        env.update(DESK_SIM_SCRIPT=path, DESK_SIM_DUMP=self.dir, INK_SHOT_DIR=self.shots)
        LAST = f"DESK_SIM_SCRIPT='{path}' DESK_SIM_DUMP='{self.dir}' INK_SHOT_DIR='{self.shots}' '{DESK_EXE}' " \
               f"'{shell_dir(glance)}'   script: {'; '.join(lines)}"
        try:
            p = subprocess.run([DESK_EXE, shell_dir(glance)], env=env, capture_output=True, text=True, errors='replace',
                               timeout=RUN_TIMEOUT)
            self.code, self.out, self.err = p.returncode, p.stdout, p.stderr
        except subprocess.TimeoutExpired:
            self.code, self.out, self.err = None, '', 'TIMEOUT'
        open(os.path.join(self.dir, 'out.txt'), 'w').write(self.out + '\n---- stderr ----\n' + self.err)
        DESK_CODES.setdefault(self.code, []).append(LAST)
        if 'Sanitizer' in self.err or 'runtime error' in self.err or self.code is None:
            check('10 Desk: no sanitizer report, no hang', False, 'none', self.err[-600:])
        self.ev = []  # (ms, short word, dump number)
        for l in self.out.splitlines():
            m = re.match(r'\[ *(-?\d+)\] (.*?)(?: dump=(\d+))?$', l)
            if not m:
                continue
            t, b, d = int(m[1]), m[2].strip(), m[3]
            if t >= self.offset: t -= self.offset
            s = re.match(r'screen (\S+) full=(\d) picture=(.*)$', b)
            p = re.match(r'part (\S+) rows=(\d+)-(\d+) what=(\S+)$', b)
            if s:
                self.ev.append((t, ('flash ' if (s[1], s[2]) == ('GC16', '1') else '' if (s[1], s[2]) == ('A2', '0') else
                                    f'{s[1]}/{s[2]} ') + s[3], d))
            elif p:
                self.ev.append((t, f'{p[4]}{"" if p[1] == "A2" else "/" + p[1]}' + ('' if p[4] != 'glance' else f' {p[2]}-{p[3]}'), d))
                if p[4] == 'bar' and (p[2], p[3]) != ('0', '39'):
                    check('7/v2 3 Desk: a bar refresh is rows 0-39', False, '0-39', b)
            elif b.startswith('shot '):
                self.ev.append((t, 'NOSHOT' if b == 'shot failed' else 'SHOT', None))
                self.shot_line = b
            elif b in ('sleep', 'wake') or b.startswith('start '):
                self.ev.append((t, b, None))

    def words(self, t0=1):
        return [w for t, w, _ in self.ev if t >= t0]

    def altered(self, t0=1):
        """Lines other than bar refreshes and the pieces' own steps."""
        return [w for w in self.words(t0) if w != 'bar']

    def pics(self, t0=1):
        """Screen pictures only (not part refreshes): 'home', 'flash home', ..."""
        return [w for w in self.words(t0) if w in (A, 'asleep', 'flash ' + A, 'flash asleep')]

    def timed(self, t0=1):
        return [(t, w) for t, w, _ in self.ev if t >= t0]

    def dump(self, word, n=-1):
        """The screen after the n-th refresh called word."""
        d = [x for _, w, x in self.ev if w == word and x]
        p = os.path.join(self.dir, d[n] + '.bit') if d and -len(d) <= n < len(d) else None
        return common.load_bits(p) if p and os.path.exists(p) else None

    def files(self):
        return sorted(os.listdir(self.shots)) if os.path.isdir(self.shots) else []

    def shot_lines(self):
        return [re.sub(r'^\[ *-?\d+\] ', '', l) for l in self.out.splitlines() if re.match(r'\[ *-?\d+\] shot ', l)]


def dtap(t, x, y, hold=50, n=0):
    return [(t, f'down {n} {x} {y}'), (t + hold, f'up {n}')]


def ddrag(t, x, y, *moves, step=50, n=0, up=True):
    out = [(t, f'down {n} {x} {y}')]
    for m in moves:
        t += step
        out.append((t, f'move {n} {m[0]} {m[1]}'))
    return out + ([(t + step, f'up {n}')] if up else [])


def dthree(t, places, by, at_ms=200, up_ms=250):
    """All fingers land 20 ms apart, are `by` px lower at t + at_ms (one number or one a finger) and lift at t + up_ms."""
    by = [by] * len(places) if isinstance(by, int) else by
    out = []
    for i, ((x, y), d) in enumerate(zip(places, by)):
        out += [(t + 20 * i, f'down {i} {x} {y}'), (t + at_ms, f'move {i} {x} {y + d}')]
        out += [(t + up_ms + 10 * i, f'up {i}')] if up_ms else []
    return out


DPANEL = lambda t: ddrag(t, 800, 0, (800, 100))      # opens at t + 50
DGLANCE = lambda t: ddrag(t, 300, 0, (300, 100))


def near(t, want, tol=5):
    return abs(t - want) <= tol


def desk_alpine():
    r = DeskRun([(0, 'app 0 20')] + dtap(1000, 100, 20) + dtap(3000, *AI))
    check('5 Desk, Home: a tap on InkOS does nothing and the next room tap works',
          [x for x in r.timed() if x[0] < 3000] == [] and any(w == START['ai'] and near(t, 3050) for t, w in r.timed()) and r.code == 0,
          f'nothing before 3000, AI at 3050, exit 0', r.timed())


def desk_double():
    two = lambda t, x1, x2, gap: dtap(t, x1, 20) + dtap(t + 50 + gap, x2, 20)
    for what, g, n in (('400 ms apart', two(3000, 500, 500, 400), 1), ('401 ms apart', two(3000, 500, 500, 401), 0),
                       ('48 px apart', two(3000, 500, 548, 100), 1), ('49 px apart', two(3000, 500, 549, 100), 0),
                       ('three taps', two(3000, 500, 500, 100) + dtap(3300, 500, 20), 1),
                       ('a tap on a free place between', dtap(3000, 500, 20) + dtap(3100, *FREE[0]) + dtap(3200, 500, 20), 0)):
        r = DeskRun(g)
        eq(f'3 Desk, Home, double tap, {what}: {n} Clean Screen', r.pics(), ['flash ' + A] * n)
    r = DeskRun(two(3000, 500, 500, 100))
    eq('3 Desk, Home: Clean Screen at the second lift', r.timed(), [(3200, 'flash ' + A)])
    def close_change(t):
        return DPANEL(t) + dtap(t + 600, 500, 1000)
    ev, t = [], 1000
    for i in range(4):
        ev += close_change(t); t += 1500
    ev += two(7000, 500, 500, 100)
    t = 8500
    for i in range(12):
        ev += close_change(t); t += 1500
    r = DeskRun(ev)
    pics = r.pics()
    exp = [A] * 4 + ['flash ' + A] + [A] * 11 + ['flash ' + A]
    eq('3 Desk: Clean Screen restarts the count of fast changes: four changes, Clean Screen, then the 12th change flashes',
       pics, exp)


def desk_home_swipe():
    r = DeskRun([(0, 'app 0 2000')] + ddrag(3000, 300, 1400, (300, 1340), (300, 1280), (300, 1200), step=300))
    eq('4 Desk, Home: there is no Home zone on Home: a swipe up from the bottom changes nothing', r.words(), [])
    r = DeskRun([(0, 'app 0 2000')] + ddrag(1000, 886, 1400, (886, 1300), (886, 1200), step=400))
    starts = [(t, w) for t, w in r.timed() if w.startswith('start')]
    check('4 Desk, Home: no Home zone: a landing on the More sign is a page tap, 100 ms after it',
          len(starts) == 1 and starts[0][1] == START['more'] and near(starts[0][0], 1100), 'start More at 1100', r.timed())


def desk_app_ends():
    for code, ms in ((13, 2000), (13, 20)):
        r = DeskRun([(0, f'app {code} {ms}'), (0, 'app 0 50'), (1000, 'tap 134 350')] + dtap(6000, *AI))
        w = r.timed()
        check(f'5 Desk: an app ends with 13 after {ms} ms: Home with a flash, as after any app, and Desk goes on',
              len(w) >= 3 and w[0] == (1050, START['web']) and w[1] == (1050 + ms, 'flash ' + A) and w[2] == (6050, START['ai']) and r.code == 0,
              f"(1050, {START['web']}), ({1050 + ms}, 'flash {A}'), (6050, {START['ai']}), exit 0", (w, r.code))


def desk_glance():
    open_ = f'glance {BAR}-{BAR + GN - 1}'
    r = DeskRun(DGLANCE(3000) + dtap(5000, 500, 1000), glance=PIC)
    w = [x for x in r.timed() if x[0] >= 2000]
    eq('v3 3 Desk, Home: a pull of 100 px from the left opens Glance, a landing closes it (Home again)', w,
       [(3050, open_), (5000, A)])
    d = r.dump(open_)
    eq('v3 2 Desk, Home: the sheet shows the file\'s rows', d is not None and
       d.px[BAR * W:(BAR + GN) * W] == common.load_bits(PIC).px, True)
    same('v3 2 Desk, Home: nothing else changes (bar)', d, r.dump('flash ' + A), 0, BAR - 1)
    same('v3 2 Desk, Home: nothing else changes (below)', d, r.dump('flash ' + A), BAR + GN)
    for what, g, word in (('99 px', ddrag(3000, 300, 0, (300, 99)), None), ('x 714', ddrag(3000, 714, 0, (714, 100)), open_),
                          ('x 715', ddrag(3000, 715, 0, (715, 100)), 'panel'),
                          ('from y 119', ddrag(3000, 300, 119, (300, 219)), open_),
                          ('from y 120', ddrag(3000, 300, 120, (300, 300)), None)):
        r = DeskRun(g, glance=PIC)
        eq(f'v3 1 Desk: {what}: {word or "nothing opens"}', r.words(), [word] if word else [])
    r = DeskRun(DGLANCE(3000))
    eq('v3 1 Desk without glance.bit: nothing opens', r.words(), [])
    n = (r.out + r.err).count('glance: no picture')
    eq('6 Desk without glance.bit: `glance: no picture` once for a pull of 100 px', n, 1)
    r = DeskRun(ddrag(3000, 300, 0, (300, 99)) + dtap(5000, 300, 20))
    eq('6 Desk without glance.bit: nothing is logged for 99 px and for a tap', (r.out + r.err).count('glance: no picture'), 0)
    r = DeskRun(DGLANCE(3000) + dtap(5000, 100, 20) + dtap(6000, 500, 20) + dtap(6150, 500, 20), glance=PIC)
    eq('2.1 Desk, Glance open over Home: a tap on InkOS only closes it; two bar taps after it are a pair', r.words(),
       [open_, A, 'flash ' + A])
    # The page is up at 5213, landings count again from 5413 (GUARD_MS): 5430 is 380 ms after the closing tap's lift.
    r = DeskRun(DGLANCE(3000) + dtap(5000, 500, 20) + dtap(5430, 545, 20), glance=PIC)
    eq('2.1 Desk, Glance open over Home: the closing tap on the bar is never the first tap of a double tap', r.words(),
       [open_, A])
    r = DeskRun(DGLANCE(3000) + ddrag(5000, 500, 1400, (500, 1200)), glance=PIC)
    eq('2.1 Desk, Glance open over Home: a swipe up from the bottom only closes it', r.words(), [open_, A])
    r = DeskRun(DPANEL(3000) + dtap(5000, 100, 20) + dtap(5150, 100, 1000), glance=PIC)
    eq('2.1 Desk, panel open over Home: a tap on InkOS only closes it', r.words(), ['panel', A])


def shot_of(name, r, n=1, **kw):
    return one_shot('Desk, ' + name, r, n=n, **kw)


def desk_shot_button():
    r = DeskRun(DPANEL(3000) + [(5000, 'down 0 800 300'), (5500, 'up 0')])
    w = r.timed(4000)
    words = [x for _, x in w]
    eq('7 Desk, the Screenshot button: picture, the page again, note, bar without the note', words, ['SHOT', A, 'bar', 'bar'])
    if words[:4] == ['SHOT', A, 'bar', 'bar']:
        check('7 Desk: it acts at the landing', near(w[0][0], 5000, 20), 'at 5000', w[0])
        check('7 Desk: the note stays for 2000 ms', 1990 <= w[3][0] - w[2][0] <= 2300, '2000 ms between the two bar refreshes',
              w[3][0] - w[2][0])
    pic = shot_of('button', r)
    same('7 Desk: the picture = Home and the bar, no panel', pic, r.dump(A))
    has_note('7 Desk: the note in the bar', r.dump('bar', 0), barq(s='home'))
    same('7 Desk: the note changes nothing below the bar', r.dump('bar', 0), r.dump(A), BAR)
    same('7 Desk: afterwards the bar is as before', r.dump('bar', 1), r.dump(A))
    r = DeskRun(DPANEL(1000) + dtap(2500, 800, 300), clock='09:05')
    shot_of('five past nine', r, hhmm=('0905',))
    r = DeskRun(DPANEL(1000) + dtap(2500, 650, 430) + dtap(4000, 800, 300) + dtap(5500, 800, 300))
    eq('7 Desk: with "Sure?" armed the landing on Screenshot only disarms; the next one takes the picture', r.words(),
       ['panel', 'buttons', 'buttons', 'SHOT', A, 'bar', 'bar'])
    for x, y, shot in ((536, 250, True), (1071, 363, True), (535, 300, False), (800, 249, False), (800, 364, False)):
        r = DeskRun(DPANEL(1000) + dtap(2500, x, y))
        eq(f'7 Desk: a landing at ({x}, {y}): {"a" if shot else "no"} screenshot', 'SHOT' in r.words(), shot)
    blocked = os.path.join(WORK, 'desk-a-file')
    open(blocked, 'w').write('x')
    r = DeskRun(DPANEL(1000) + dtap(2500, 800, 300), shots=os.path.join(blocked, 'shots'))
    eq('7 Desk, a folder that cannot be made: `shot failed`, the page, the note and the plain bar', r.words(),
       ['panel', 'NOSHOT', A, 'bar', 'bar'])
    has_note('7 Desk: the note says that it failed', r.dump('bar', 0), barq(s='home'), FAILED)


def desk_shot_note_ends():
    r = DeskRun([(0, 'wake 5000')] + dthree(1000, FREE[:SHOT_FINGERS], 100) + DPANEL(1800) + dtap(2300, 400, 430))
    w = r.words()
    eq('9 Desk: a sleep from the panel while the note shows: after the wake no note and no refresh for it',
       w[w.index('wake'):] if 'wake' in w else w, ['wake', 'flash ' + A])
    plain_bar('9 Desk: the bar after the wake is plain', r.dump('flash ' + A), barq(s='home'))


def desk_three():
    pl = FREE[:SHOT_FINGERS]
    n = len(pl)
    for page, pre in ((A, []),):
        r = DeskRun(pre + dthree(3000, pl, SD))
        w = r.timed(2000)
        words = [x for _, x in w]
        eq(f'7 Desk, {page}: {n} fingers {SD} px down: picture, note, plain bar', words, ['SHOT', 'bar', 'bar'])
        if words[:1] == ['SHOT']:
            check(f'7 Desk, {page}: the picture comes 300 ms after the fingers got there (at 3200)', 3500 <= w[0][0] <= 3530,
                  '3500', w[0][0])
        same(f'7 Desk, {page}: the picture = the screen', shot_of(f'{n} fingers on {page}', r),
             r.dump('flash ' + A))
    for i in range(n):
        by = [SD] * n
        by[i] = SD - 1
        eq(f'7 Desk: finger {i + 1} only {SD - 1} px down: no screenshot', DeskRun(dthree(1000, pl, by)).words(), [])
    eq(f'7 Desk: {n - 1} fingers: no screenshot', DeskRun(dthree(1000, pl[:-1], 200)).words(), [])
    r = DeskRun([(0, 'app 0 5')] + dthree(3000, pl, 100, up_ms=230) + dtap(3400, *AI))
    eq('7 Desk: a tap on AI 200 ms after the fingers got there: the picture first, then AI',
       [w for w in r.words() if w != 'bar'][:2], ['SHOT', START['ai']])
    same('7 Desk: ... and the picture shows Home', shot_of('before the next landing', r), r.dump('flash ' + A, 0))
    r = DeskRun(DPANEL(1000) + dthree(2500, [(300, 260), (500, 300), (200, 290)][:n], 120))
    eq('7 Desk: the panel open: no screenshot', 'SHOT' in r.words(), False)
    # A finger that closed a sheet does not count. The others land after the page's GUARD_MS.
    for sheet, op, land in (('the panel', DPANEL, (500, 1000)), ('Glance', DGLANCE, (500, 1000)), ('Glance, landing on it', DGLANCE, (300, 200))):
        for m in (n - 1, n):
            places = (pl + [(560, 285)])[:m]
            ev = [(3000, 'down 0 %d %d' % land)]
            for i, (x, y) in enumerate(places):
                ev += [(4000 + 20 * i, f'down {i + 1} {x} {y}'), (4200, f'move {i + 1} {x} {y + 110}'), (4300 + 10 * i, f'up {i + 1}')]
            r = DeskRun(op(1000) + ev + [(4200, 'move 0 %d %d' % (land[0], land[1] + 110)), (4400, 'up 0')], glance=PIC)
            eq(f'7/2.1 Desk: a finger closes {sheet}, stays down, and {m} more land; all go 110 px down: {"a" if m == n else "no"} screenshot',
               [w for w in r.words()[1:] if w != 'bar'], [A] + ['SHOT'] * (m == n))
    r = DeskRun([(0, 'wake 10000')] + DPANEL(1000) + dtap(2500, 400, 430) + dthree(6000, pl, 100))
    eq('7 Desk asleep: no screenshot', ('sleep' in r.words(), 'SHOT' in r.words()), (True, False))


def desk_every_page():
    """Two-finger swipes on Home: over its rooms and the date, from the top band and the bottom zone, and the user's own."""
    pl = FREE[:SHOT_FINGERS]
    pages = [(A, [])]
    for page, pre in pages:
        for places, by, exp in (([(797, 400), (300, 589)], 110, 1), ([(164, 1320), (400, 1325)], 110, 1), ([(250, 1100), (700, 1080)], 110, 1),
                                ([(300, 60), (500, 40)], 130, 1), ([(800, 60), (980, 40)], 130, 1), ([(300, 1395), (480, 1390)], 48, 0)):
            for gap in (20, 75):
                r = DeskRun(pre + dswipe(3000, places, by, gap), glance=PIC)
                eq(f'7 Desk, {page}: two fingers land {gap} ms apart at {places} and swipe {by} px down: {"a picture" if exp else "nothing"}, no other page, no sheet',
                   r.words(2000), ['SHOT', 'bar', 'bar'] * exp)
        eq(f'7 Desk, {page}: two fingers swipe 200 px up from the bottom zone: Send to Mac, a screenshot and note, no app starts',
           DeskRun(pre + dswipe(3000, [(300, 1400), (480, 1410)], -200)).words(2000), ['SHOT', 'bar', 'bar'])
        for which, first in HIS_RUNS:
            ev, ids = [], {}
            for ms, slot, w, p in his(which, first):  # Desk's script names fingers, not slots
                if w == 'down':
                    ids[slot] = max(ids.values(), default=-1) + 1
                ev.append((3000 + ms, f'{w} {ids[slot]}' + (' %d %d' % p if p else '')))
            eq(f'7 Desk, {page}: his swipe {which}{", the third touch lands before the second lifts" if first else ""}: one picture, no other page',
               DeskRun(pre + ev).words(2000), ['SHOT', 'bar', 'bar'])
    for other in (0, 23, 24):  # a second finger on the glass drops the held one at once, however little it moves
        o = [(3020, 'down 1 %d %d' % pl[0]), (3150, f'move 1 {pl[0][0]} {pl[0][1] + other}'), (3900, 'up 1')]
        g = [(3000, 'down 0 300 20'), (3170, 'move 0 300 50'), (3400, 'move 0 300 300'), (3600, 'up 0')]
        eq(f'7 Desk: a finger in the Glance zone goes 30, then 280 px down, another one lands and moves {other} px: dropped, no Glance',
           DeskRun(g + o, glance=PIC).words(), [])


def dswipe(t, places, total, gap=20, ms=200):
    """The fingers land gap ms apart and go total px down (negative: up) side by side, a report every 10 ms."""
    out = [(t + gap * i, f'down {i} {x} {y}') for i, (x, y) in enumerate(places)]
    t += gap * (len(places) - 1)
    out += [(t + k, f'move {i} {x} {y + total * k // ms}') for k in range(10, ms + 1, 10) for i, (x, y) in enumerate(places)]
    return out + [(t + ms + 10 + 10 * i, f'up {i}') for i in range(len(places))]


def desk_press():
    """SPEC-1A 7: a press with several fingers does nothing in Desk. A page tap acts 100 ms after its landing, or at its lift."""
    def open_at(ev):
        return [(t, w) for t, w in DeskRun(ev).timed(2500) if w != 'bar' and w not in (A, 'flash ' + A)]
    two = lambda p, q, gap, h1=300, h2=300: dtap(3000, *p, h1) + dtap(3000 + gap, *q, h2, n=1)
    for hold, at in ((20, 20), (99, 99), (400, 100)):
        got = open_at(dtap(3000, *AI, hold))
        check(f'7 Desk: a tap on AI that lasts {hold} ms opens it {at} ms after the landing', len(got) == 1 and got[0][1] == START['ai'] and
              0 <= got[0][0] - 3000 - at <= 3, (3000 + at, START['ai']), got)
    # The user's three-finger presses, as the panel reported them.
    for p, q, gap in (((797, 589), (297, 799), 20), ((474, 302), (624, 300), 20), ((474, 302), (624, 300), 75), ((691, 579), (182, 523), 75)):
        for h in (110, 400):
            eq(f'7 Desk, Home: his press at {p} and {gap} ms later at {q}, {h} ms long: nothing opens', open_at(two(p, q, gap, h, h)), [])
    eq('7 Desk, Home: three fingers 40 ms apart, over three rooms: nothing opens', open_at(two(AI, WEB, 40) + dtap(3080, *ROOM_NOTES, 300, n=2)), [])
    free = FREE[0]
    eq('7 Desk: AI, a second finger on a free place 100 ms later: nothing', open_at(two(AI, free, 100)), [])
    eq('7 Desk: a free place, a second finger on AI 100 ms later: nothing', open_at(two(free, AI, 100)), [])
    eq('7 Desk: a free place, a second finger on AI 101 ms later: AI at its lift', open_at(two(free, AI, 101)), [(3401, START['ai'])])
    eq('7 Desk: AI, a second finger 101 ms later: AI', [w for _, w in open_at(two(AI, free, 101))], [START['ai']])
    eq('7 Desk: a free place for 50 ms, AI 80 ms after that landing: the first had lifted, so AI', [w for _, w in open_at(two(free, AI, 80, 50))], [START['ai']])
    for hold in (50, 400):
        eq(f'7 Desk: a thumb rests on the edge for 1 s, then a tap of {hold} ms on AI: at its lift',
           open_at([(3000, 'down 9 3 900'), (6000, 'up 9')] + dtap(4000, *AI, hold)), [(4000 + hold, START['ai'])])
    eq('7 Desk: after a press with two fingers the next tap counts', open_at(two(AI, WEB, 40) + dtap(4000, *ROOM_NOTES)), [(4050, START['notes'])])


def desk_lost():
    """Lost lifts (the kernel's SYN_DROPPED, or a sleep) never block the touch."""
    pl = FREE[:SHOT_FINGERS]
    r = DeskRun([(0, 'app 0 20')] + dthree(1000, pl, 100, up_ms=None) + [(1600, 'lost')] + dtap(5000, *AI) + dtap(7000, 100, 20))
    w = r.words()
    check("9 Desk: the lifts of a screenshot's fingers are lost: a room tap still works",
          w[:3] == ['SHOT', 'bar', 'bar'] and any(x == START['ai'] and near(t, 5050) for t, x in r.timed()) and r.code == 0, (w, r.code))
    r = DeskRun([(0, 'app 0 20')] + dthree(1000, pl[:-1], 0, up_ms=None) + [(1600, 'lost')] + dtap(3000, *AI) + dthree(5000, pl, 100))
    w = r.words()
    ok = any(x == START['ai'] for x in w) and 'SHOT' in w and w.index(START['ai']) < w.index('SHOT')
    check('9 Desk: lost lifts of two fingers do not count for the three-finger rule: a tap works, then a screenshot', ok, 'AI start before SHOT', w)
    r = DeskRun([(0, 'app 0 20'), (3000, 'down 0 100 20'), (3100, 'lost'), (3200, 'up 0')] + dtap(5000, *AI))
    check('9 Desk: a finger held on InkOS whose lift is lost does not block the next tap (AI opens)',
          any(w == START['ai'] and near(t, 5050) for t, w in r.timed()) and not [x for x in r.timed() if x[0] < 5000], r.timed())


def desk_never_13():
    """The last test: over all runs of Desk above."""
    global LAST
    LAST = (DESK_CODES.get(13) or [''])[0]
    eq('5 Desk itself never ends with code 13 (all runs of this suite)', len(DESK_CODES.get(13, [])), 0)
    LAST = next((v[0] for k, v in DESK_CODES.items() if k != 0), '')
    eq('5 Desk: every run of this suite ended with code 0', {k: len(v) for k, v in DESK_CODES.items() if k != 0}, {})


TESTS = [t2_sheet_first, t2_terminal_sheet, t3_top_band, t3_double_gone, t4_commits,
         t4_not, t4_when, t5_exit, t7_button, t7_button_place, t7_button_armed, t7_newest_page, t7_names, t7_failed, t7_three,
         t7_his_swipes, t7_three_limits, t7_set_out, t7_send, t7_keyboard_fingers, t7_three_after, t7_three_wait, t7_held_dropped, t7_three_sheet, t7_closing_finger, t7_term, t7_term_keys, t7_shot_h, t8_hooks, t8_terminal, t4_keys_open, t4_keys_open_fingers,
         t8_no_shell, t9_sleep, t9_lost, desk_alpine, desk_double, desk_home_swipe, desk_app_ends, desk_glance,
         desk_shot_button, desk_shot_note_ends, desk_three, desk_every_page, desk_press, desk_lost]
def main():
    global DESK_EXE
    part, parts, want = common.take_part(sys.argv[1:])
    missing = [p for p in (PROBE, TERM) if not os.path.exists(p)]
    if missing:
        print('missing (build them with apps/build.sh sim): ' + ', '.join(missing))
        return 2
    tests = [t for t in TESTS if not want or any(t.__name__.startswith(w) for w in want)]
    tests = [t for i, t in enumerate(tests) if i % parts == part - 1]
    if any(t.__name__.startswith('desk_') for t in tests):
        DESK_EXE, err = common.desk_sim(WORK)
        if not check('Desk\'s stand-in builds (cc -DDESK_SIM, sanitizers, -Wall -Wextra -Werror)', not err, 'no message', err[-1500:]):
            tests = [t for t in tests if not t.__name__.startswith('desk_')]
        else:
            tests.append(desk_never_13)
    for t in tests:
        try:
            t()
        except Exception as e:  # a crash in one test is a failed check, not the end of the run
            check(f'{t.__name__}: runs without an exception', False, 'no exception', f'{type(e).__name__}: {e}')
    if FAILS:
        common.keep_work(WORK)
        print(f'outputs and dumps kept in {WORK}')
    print(f'{CHECKS} checks, {len(FAILS)} failed')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
