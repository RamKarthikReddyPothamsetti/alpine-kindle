#!/usr/bin/env python3
"""Tests for apps/SPEC-keys.md (the space bar as a 2D trackpad, opening and closing the keys by a tap, the drag size,
holding delete), for the Home flick over the open keys (the last part of desk/SPEC-1A.md section 4) and for what
apps/SPEC-space.md still says, in our Terminal copy. Written from the contracts only.

They run the Mac stand-in sim-term (built by `apps/build.sh sim`) with a script on stdin and SIM_PTY=1, and check the
`pty HEX` lines (one per write to the shell), the `key ...` lines of the `keys` script line, the refresh lines and the
screen dumps. The shell's files are a copy made for this run, without glance.bit. Dumps and outputs go to a temporary
folder of this run, which is kept when a check fails.

    python3 apps/tests/test_space.py              all tests
    python3 apps/tests/test_space.py t1c k2       only the tests whose name starts with one of these words
    python3 apps/tests/test_space.py --part 1/2   every second test, for running the parts side by side
    KEY_H=88 SIM_DIR=DIR python3 apps/tests/test_space.py    a stand-in in DIR that was built with KEY_H=88

Prints for each failed check its name, what was expected, what came and the command that repeats the run, notes for what
could not be tested, then "N checks, M failed".
Exit code: 0 all passed, 1 some failed, 2 the stand-in is missing or does not support `keys` yet.
Check names start with the rule they test: 1a .. 1i, 2, 3 of SPEC-space.md, K1 .. K4 of SPEC-keys.md (which replaces
1b, 1c and 1e), K5 is section 5 there, 4H the part "Keys open" of SPEC-1A.md section 4. Standard library only.

Words used below: R, L, U, D = the bytes of one cursor-right, -left, -up, -down key (taken from the keyboard's own arrow
keys). A write is one `pty` line. "One read" = script lines with no `wait` between them (apps/SPEC.md section 9).
"""
import os
import random
import re
import subprocess
import sys

import common
from common import TERM

WORK = common.work_dir('space')
SHELL_DIR = None  # main(): this run's own copy of desk/out, without glance.bit

W, H, BAR = 1072, 1448, 40
RUN_TIMEOUT = 300  # s of real time per stand-in run
X_STEP, Y_STEP = 24, 36  # SPEC-keys
SEED = 20261220          # of the random finger paths
DEAD, HOME_UP = 24, 120  # SPEC-1A 1
ZONE = (1350, 1417)      # SPEC-1A 4, "Keys open": landings held back for a flick
FLICK_MS = 250           # ... whose 120 px must come within this time
HIDE_BTN = (900, 95)     # the Terminal's "Hide keys" button, real px (checked below: the keys go away)
KEY_H = int(os.environ.get('KEY_H') or 72)  # the key height the stand-in was built with

# ---- checks ----------------------------------------------------------------------------------------------------

CHECKS = 0
FAILS = []
NOTES = []
LAST = ''  # the command that repeats the newest stand-in run
ENV = {}   # its environment


def check(name, ok, expected=None, got=None):
    global CHECKS
    CHECKS += 1
    if not ok:
        msg = name if expected is None and got is None else f'{name}: expected {expected}; got {got}'
        FAILS.append(msg)
        print('FAIL ' + msg + (f'\n     repeat: {LAST}' if LAST else ''), flush=True)
    return bool(ok)


def note(msg):
    NOTES.append(msg)
    print('NOTE ' + msg, flush=True)


# ---- stand-in runs ---------------------------------------------------------------------------------------------

PTY_RE = re.compile(r'^pty ((?:[0-9a-f]{2})+)$')


class Run:
    def __init__(self, tag, lines, err, code, dumps):
        self.tag, self.lines, self.err, self.code, self._dumps = tag, lines, err, code, dumps
        self._loaded = {}

    def pty(self):
        return [l[4:] for l in self.lines if l.startswith('pty ')]

    def segments(self):
        """pty writes split at every `keys end` line: segment 0 is before the first `keys` block."""
        segs = [[]]
        for l in self.lines:
            if l == 'keys end':
                segs.append([])
            elif l.startswith('pty '):
                segs[-1].append(l[4:])
        return segs

    def after_first_keys(self):
        s = self.segments()
        return [w for seg in s[1:] for w in seg]

    def key_blocks(self):
        blocks, cur = [], None
        for l in self.lines:
            if l == 'keys end':
                blocks.append(cur or [])
                cur = None
            elif l.startswith('key '):
                p = l.split()
                if cur is None:
                    cur = []
                try:
                    cur.append(Key(' '.join(p[1:-4]), *map(int, p[-4:])))
                except (ValueError, TypeError):
                    cur.append(Key(l, -1, -1, -1, -1))
        return blocks

    def refreshes_after_first_keys(self):
        out, seen = [], False
        for l in self.lines:
            if l == 'keys end':
                seen = True
            elif seen and l.startswith('refresh '):
                out.append(l)
        return out

    def dump(self, name):
        if name not in self._loaded:
            path = self._dumps.get(name)
            d = common.load_pgm(path)
            if d is not None and (d.w, d.h) != (W, H):
                d = None
            self._loaded[name] = d
        return self._loaded[name]


def run(tag, script, pty=True, env=None, strict=True):
    """Runs sim-term. script: list of lines; `dump NAME` lines get a file in WORK. strict=False: the
    end of the run (end line, exit code) is not checked, for scripts that go beyond what SPEC.md section 9 defines;
    None: not even noted, for scripts that make the Terminal leave."""
    global LAST, ENV
    tag = 'sp-' + re.sub(r'[^A-Za-z0-9_-]', '_', tag)
    dumps, lines = {}, []
    for line in script:
        p = line.split()
        if p and p[0] == 'dump':
            fname = f'{tag}-{p[1]}.pgm'
            path = os.path.join(WORK, fname)
            dumps[p[1]] = path
            line = f'dump {fname}'
        lines.append(line)
    e = {k: v for k, v in os.environ.items() if k not in ('INK_NO_SHELL', 'INK_SHELL_DIR', 'SIM_TOUCH', 'SIM_PTY')}
    e['INK_SHELL_DIR'] = SHELL_DIR
    e['INK_SHOT_DIR'] = os.path.join(WORK, 'shots')
    if pty:
        e['SIM_PTY'] = '1'
    e.update(env or {})
    LAST, ENV = common.repro(TERM, (), lines, e, WORK), e
    try:
        p = subprocess.run([TERM], input='\n'.join(lines) + '\n', env=e, cwd=WORK, capture_output=True,
                           text=True, errors='replace', timeout=RUN_TIMEOUT)
        out, err, code = p.stdout, p.stderr, p.returncode
    except subprocess.TimeoutExpired as x:
        out = x.stdout.decode(errors='replace') if isinstance(x.stdout, bytes) else (x.stdout or '')
        err, code = 'TIMEOUT', None
        check(f'{tag}: the stand-in ends', False, f'end within {RUN_TIMEOUT} s', 'still running (killed)')
    with open(os.path.join(WORK, f'{tag}.out'), 'w') as f:  # kept for reading after a failure
        f.write(out + '\n---- stderr ----\n' + err)
    r = Run(tag, out.splitlines(), err, code, dumps)
    if strict:
        std_end(r)
    elif strict is not None and (r.code != 0 or not r.lines or r.lines[-1] != 'end'):
        note(f'{tag}: the stand-in did not end normally on this script (exit {r.code}); see work/{tag}.out')
    return r


def std_end(r):
    bad = [l for l in r.err.splitlines() if 'Sanitizer' in l or 'runtime error' in l]
    check(f'SPEC 10 {r.tag}: no sanitizer report on stderr', not bad, 'none', bad[:2])
    last = r.lines[-1] if r.lines else None
    check(f'SPEC 9 {r.tag}: last output line is "end"', last == 'end', 'end', last)
    check(f'SPEC 9 {r.tag}: exit code 0', r.code == 0, 0, r.code)
    badfmt = [l for l in r.lines if l.startswith('pty') and not PTY_RE.match(l)]
    check(f'3 {r.tag}: every pty line is "pty HEX" (lowercase hex pairs, no spaces)', not badfmt, 'none bad',
          badfmt[:3])


# ---- keys -------------------------------------------------------------------------------------------------------

class Key:
    def __init__(self, name, left, top, right, bottom):
        self.name, self.l, self.t, self.r, self.b = name, left, top, right, bottom

    @property
    def cx(self):
        return (self.l + self.r) // 2

    @property
    def cy(self):
        return (self.t + self.b) // 2

    def __repr__(self):
        return f'{self.name}({self.l},{self.t},{self.r},{self.b})'


def find(keys, pred):
    return [k for k in keys if pred(k)]


def space_of(keys):
    s = find(keys, lambda k: k.name == 'space')
    return s[0] if len(s) == 1 else None


LAYER_RE = re.compile(r'123')
ARROWS = {'R': {'right', '→'}, 'L': {'left', '←'}, 'U': {'up', '↑'}, 'D': {'down', '↓'}}


def arrow(keys, d):
    k = find(keys, lambda k: k.name.lower() in ARROWS[d])
    return k[0] if k else None


# ---- the contract as a model -------------------------------------------------------------------------------------

KEY = {'R': '1b5b43', 'L': '1b5b44', 'U': '1b5b41', 'D': '1b5b42'}   # ESC [ C/D/A/B; discover() checks them
APPKEY = {'R': '1b4f43', 'L': '1b4f44', 'U': '1b4f41', 'D': '1b4f42'}  # ESC O C/D/A/B, application mode


def slide(ax, ay, x, y):
    """SPEC-keys 1, one read: returns (n, horizontal, new ax, new ay), n signed and not cut to 64."""
    dx, dy = x - ax, y - ay
    trunc = lambda a, b: abs(a) // b * (1 if a >= 0 else -1)
    if abs(dx) >= X_STEP and abs(dx) * Y_STEP >= abs(dy) * X_STEP:  # nx >= ny as exact fractions
        n = trunc(dx, X_STEP)
        return n, True, ax + X_STEP * n, y
    if abs(dy) >= Y_STEP:
        n = trunc(dy, Y_STEP)
        return n, False, x, ay + Y_STEP * n
    return 0, False, ax, ay


def slides(landing, reads, at_lift):
    """The writes of a finger that the Terminal sees from its landing on: reads = the newest place of each read while it is
    down, at_lift = a place first seen in the read that holds the lift."""
    ax, ay = landing
    out, started = [], False
    for x, y in reads:
        n, hor, ax, ay = slide(ax, ay, x, y)
        if n:
            started = True
            out.append(('R' if n > 0 else 'L') if hor else ('D' if n > 0 else 'U'))
            out[-1] += str(min(abs(n), 64))
    if at_lift is not None and slide(ax, ay, *at_lift)[0]:
        started = True  # starts the slide for this purpose, sends no key
    return out if started else out + ['SPACE']


HOME = ['HOME']


def settle(landing, p, ms):
    """SPEC-1A 4, "Keys open", a finger held back, newest place p, ms after its landing: 'home', 'app' or None (still held)."""
    up, dx = landing[1] - p[1], abs(p[0] - landing[0])
    flicking = up > 0 and up >= 2 * dx
    if up >= HOME_UP and flicking and ms <= FLICK_MS:
        return 'home'
    return 'app' if ms > FLICK_MS or (max(abs(up), dx) >= DEAD and not flicking) else None


def model(landing, reads, at_lift=None, step=50):
    """What one finger on the space bar may give, as a list of accepted results. A read comes every `step` ms, the lift
    `step` ms after the last one. A result is a list of words: 'R3' = one write of three cursor-right keys, 'SPACE'; HOME =
    it was a flick: Go Home, nothing written."""
    if not ZONE[0] <= landing[1] <= ZONE[1]:
        return [slides(landing, reads, at_lift)]
    for i, p in enumerate(reads):
        s = settle(landing, p, step * (i + 1))
        if s == 'home':
            return [HOME]
        if s == 'app':  # from here on the Terminal has the finger: its landing, this newest place, then the others
            return [slides(landing, reads[i:], at_lift)]
    last = at_lift or (reads[-1] if reads else landing)
    s = settle(landing, last, step * (len(reads) + 1)) if at_lift else None
    if s == 'home':
        return [HOME]
    # Not settled before the lift: down, move with the newest place, tap; that move counts as seen before the lift.
    out = [slides(landing, [last], None)]
    if s == 'app':  # settled by a place first seen at the lift: SPEC-1A does not say if its move counts as seen before the lift
        out.append(slides(landing, [], last))
    return out


def words(writes, key=None):
    """`pty` writes as the words of model(); a write that is nothing of that kind stays as its hex."""
    out = []
    for w in writes:
        word = 'SPACE' if w == '20' else None
        for d, k in (key or KEY).items():
            if word is None and w == k * (len(w) // len(k)):
                word = f'{d}{len(w) // len(k)}'
        out.append(word or w)
    return out


def show(writes):
    return '[' + ', '.join(w if len(w) <= 40 else w[:40] + '...' for w in writes) + ']'


def has_cursor(writes):
    return any(k in w for w in writes for k in (*KEY.values(), *APPKEY.values()))


# ---- discovery --------------------------------------------------------------------------------------------------

LAY = {}  # 'A': letters layer keys, 'B': ?123 layer keys, 'layer_key': Key, 'echo': bool


def discover():
    """Returns False when the stand-in does not answer `keys` (not ready)."""
    r = run('discover', ['wait 1000', 'keys', 'wait 300'])
    if 'keys end' not in r.lines:
        return False
    blocks = r.key_blocks()
    A = blocks[0] if blocks else []
    LAY['A'] = A
    names = [k.name for k in A]
    print(f'keys on the first screen: {" ".join(names)}', flush=True)
    sp = space_of(A)
    check('3 `keys` lists exactly one key named "space" on the letters layer', sp is not None, 'one space',
          [k for k in A if k.name == 'space'] or names)
    bad = [k for k in A if not (0 <= k.l < k.r <= W - 1 and BAR <= k.t < k.b <= H - 1)]
    check('3 every key box is on the screen, below the bar, LEFT < RIGHT and TOP < BOTTOM', not bad, 'none bad', bad)
    check('3 without a touch the Terminal writes nothing to the shell after the keys block',
          r.after_first_keys() == [], [], r.after_first_keys())
    if sp is None:
        return True

    lk = find(A, lambda k: LAYER_RE.search(k.name) is not None)
    LAY['layer_key'] = lk[0] if lk else None

    # The ?123 layer.
    LAY['B'] = []
    if LAY['layer_key']:
        k = LAY['layer_key']
        r = run('discover-123', ['wait 1000', f'tap {k.cx} {k.cy}', 'wait 500', 'keys', 'wait 300'])
        bl = r.key_blocks()
        LAY['B'] = bl[0] if bl else []
        print(f'keys after tapping {k.name}: {" ".join(x.name for x in LAY["B"])}', flush=True)
    else:
        note('1h: no key with "123" in its name on the first screen: the ?123 layer is not tested')

    # The keyboard's own arrow keys send the bytes the slide must send, in both cursor modes (SPEC-keys 1).
    for mode, table, pre in (('normal', KEY, []), ('application', APPKEY, ['out \x1b[?1h', 'wait 300'])):
        got = {}
        for d in 'RLUD':
            k = arrow(A, d)
            if k:
                r = run(f'arrow-{mode}-{d}', ['wait 1000'] + pre + ['keys', 'wait 300', f'tap {k.cx} {k.cy}', 'wait 300'])
                got[d] = ''.join(r.after_first_keys())
        check(f'K1 the arrow keys send the bytes of {mode} mode, one write each', got == table, table, got)

    # Does the scripted shell echo? (decides whether the refresh lists of 1g can be compared)
    letters = find(A, lambda k: len(k.name) == 1 and k.name.isalpha())
    LAY['echo'] = None
    if letters:
        top = min(k.t for k in A)
        k = letters[0]
        r = run('discover-echo', ['wait 1000', 'keys', 'wait 300', 'dump e0', f'tap {k.cx} {k.cy}', 'wait 500',
                                  'dump e1'])
        a, b = r.dump('e0'), r.dump('e1')
        if a and b:
            LAY['echo'] = any(a.row(y) != b.row(y) for y in range(BAR, top))
    return True


# ---- a scenario: Terminal started, `keys` printed as a marker, then the gesture --------------------------------

def scen(tag, gesture, layer='A', strict=True):
    pre = []
    if layer == 'B':
        k = LAY['layer_key']
        pre = [f'tap {k.cx} {k.cy}', 'wait 500']
    return run(tag, ['wait 1000'] + pre + ['keys', 'wait 300'] + gesture + ['wait 500'], strict=strict)


def expect(name, r, exp, key=None):
    """exp: words as model() gives them."""
    got = words(r.after_first_keys(), key)
    return check(name, got == exp, show(exp), show(got))


def path(tag, name, offsets, exp=None, at_lift=None, layer='A', start=None, step=50):
    """One finger on the space bar: lands on its first rows, above the landings that are held back for a Home flick (or at
    start), then one read every step ms for each (dx, dy) of offsets (counted from the landing), then the lift, in one read
    with the place at_lift when given. Checks the writes against exp (words), or against the model; with both, also the model
    against exp."""
    x, y = start or top_of(space_of(LAY[layer]))
    g = [f'down {x} {y}', f'wait {step}']
    for dx, dy in offsets:
        g += [f'move {x + dx} {y + dy}', f'wait {step}']
    if at_lift:
        g.append(f'move {x + at_lift[0]} {y + at_lift[1]}')
    m = model((x, y), [(x + a, y + b) for a, b in offsets], (x + at_lift[0], y + at_lift[1]) if at_lift else None, step)
    if exp is not None and exp not in m:
        check(f'(self-check of this test\'s model) {name}', False, show(exp), m)
    if HOME in m:
        return goes_home(name, scen(tag, g + ['up'], layer, strict=None))
    got = words(scen(tag, g + ['up'], layer).after_first_keys())
    return check(name, got in m, ' or '.join(show(q) for q in m), show(got))


def goes_home(name, r):
    """A flick: exit 13, and nothing written to the shell."""
    got = (r.code, r.lines[-1:], r.after_first_keys())
    return check(name, got == (13, ['exit 13'], []), "Go Home: exit 13, nothing sent", got)


def top_of(k):
    """A landing on the key k above the zone that is held back with the keys open: SPEC-keys 1 alone decides there."""
    assert k.t + 2 < ZONE[0]
    return k.cx, k.t + 2


def sp():
    return space_of(LAY['A'])


def chain(tag, cases, layer='A'):
    """Independent gestures in one process, 900 ms apart: cases = (name, gesture, accepted lists of writes). One that goes wrong is
    run again alone, for a short way to repeat it; when it passes alone, the failure in the chain counts."""
    k = LAY['layer_key']
    script = ['wait 1000'] + ([f'tap {k.cx} {k.cy}', 'wait 500'] if layer == 'B' else [])
    r = run(tag, script + [q for _, g, _ in cases for q in ['keys', 'wait 300'] + g + ['wait 900']] + ['keys', 'wait 50'], strict=None)
    segs, where, whole = r.segments()[1:], LAST, len(r.segments()) == len(cases) + 2
    for i, (name, g, ok) in enumerate(cases):
        got = segs[i] if i < len(segs) else ['missing']
        if not whole or got not in ok:
            got = scen(tag + '-alone', g + ['wait 900'], layer).after_first_keys()
            if got in ok and whole:
                globals()['LAST'] = where
                got, name = segs[i], name + ' (after others in the same run; alone it passes)'
        check(name, got in ok, ' or '.join(map(str, ok)), got)
    check(f'{tag}: all gestures ran in one process, which ended normally', whole and (r.code, r.lines[-1:]) == (0, ['end']), len(cases) + 2,
          (len(r.segments()), r.code, r.lines[-1:], r.err[-300:]))


# ==== 1a: a plain tap types one space ===============================================================================

def t1a_tap():
    s = sp()
    r = scen('1a-tap', [f'tap {s.cx} {s.cy}'])
    expect('1a/3 tap on the middle of the space bar: exactly one write "pty 20"', r, ['SPACE'])
    r = scen('1a-hold', [f'down {s.cx} {s.cy}', 'wait 300', 'keys', 'wait 300', 'up'])
    seg = r.segments()
    check('1a held 600 ms without moving: nothing while down (before the keys marker)', seg[1:2] == [[]], show([]),
          show(seg[1]) if len(seg) > 1 else 'no marker')
    check('1a ... one space at the lift', seg[2:] == [['20']], show(['20']), [show(x) for x in seg[2:]])
    for tag, x, y in (('left', s.l + 2, s.cy), ('right', s.r - 2, s.cy), ('top', s.cx, s.t + 2),
                      ('bottom', s.cx, s.b - 2)):
        r = scen(f'1a-edge-{tag}', [f'tap {x} {y}'])
        expect(f'1a tap 2 px inside the space bar\'s {tag} edge ({x},{y}): one space', r, ['SPACE'])


def t1a_under():
    path('1a-r23', '1a/K1 23 px right: a space', [(23, 0)], ['SPACE'])
    path('1a-l23', '1a/K1 23 px left: a space', [(-23, 0)], ['SPACE'])
    path('1a-u35', '1a/K1 35 px up: a space', [(0, -35)], ['SPACE'])
    path('1a-d35', '1a/K1 35 px down: a space', [(0, 35)], ['SPACE'])
    path('1a-diag', '1a/K1 23 px right and 35 px down at once: a space', [(23, 35)], ['SPACE'])
    path('1a-r23-l23', '1a/K1 +23 then -23 (46 px apart, each under 24 from the landing): a space', [(23, 0), (-23, 0)],
         ['SPACE'])
    path('1a-round', '1a/K1 all around the landing inside the limits: a space',
         [(23, 35), (23, -35), (-23, -35), (-23, 35), (0, 0)], ['SPACE'])
    path('1a-steps', '1a/K1 small moves up to 23 px: a space', [(d, 0) for d in (5, 10, 15, 20, 23, 12, 0)], ['SPACE'])


# ==== K1: the trackpad (SPEC-keys 1) ==================================================================================

def k1_start():
    """Both sides of the two step sizes; the key goes out while the finger is down, nothing at the lift."""
    x, y = top_of(sp())
    for tag, dx, dy, d in (('r24', 24, 0, 'R'), ('l24', -24, 0, 'L'), ('u36', 0, -36, 'U'), ('d36', 0, 36, 'D')):
        r = scen('K1-' + tag, [f'down {x} {y}', 'wait 50', f'move {x + dx} {y + dy}', 'wait 300', 'keys', 'wait 300', 'up'])
        seg = r.segments()
        got = words(seg[1]) if len(seg) > 1 else ['no marker']
        check(f'K1/1b {dx:+d},{dy:+d}: one {d} key before the lift', got == [d + '1'], show([d + '1']), show(got))
        check(f'K1/1f {dx:+d},{dy:+d}: nothing at the lift, no space', seg[2:] == [[]], show([]), [show(q) for q in seg[2:]])
    path('K1-23-24', 'K1 +23 then +24 (two reads): R at 24 only', [(23, 0), (24, 0)], ['R1'])
    path('K1-35-36', 'K1 35 then 36 px down (two reads): D at 36 only', [(0, 35), (0, 36)], ['D1'])
    path('K1-24-47-48', 'K1 +24, +47, +48: R, nothing, R', [(24, 0), (47, 0), (48, 0)], ['R1', 'R1'])
    path('K1-36-71-72', 'K1 36, 71, 72 px up: U, nothing, U', [(0, -36), (0, -71), (0, -72)], ['U1', 'U1'])


def k1_counts():
    for dx, exp in ((47, 'R1'), (48, 'R2'), (71, 'R2'), (72, 'R3'), (-47, 'L1'), (-48, 'L2'), (-72, 'L3')):
        path(f'K1-n{dx}', f'K1/1d {dx:+d} px in one move: one write {exp}', [(dx, 0)], [exp])
    for dy, exp in ((-71, 'U1'), (-72, 'U2'), (-107, 'U2'), (-108, 'U3'), (-1080, 'U30')):
        path(f'K1-v{dy}', f'K1/1d {dy:+d} px in y in one move: one write {exp}', [(0, dy)], [exp])


def k1_direction():
    """The stronger direction wins, counted in steps: nx = |dx| / 24 against ny = |dy| / 36, a tie goes sideways."""
    for dx, dy, exp in ((24, 36, 'R1'), (24, 37, 'D1'), (25, 37, 'R1'), (23, 36, 'D1'), (24, 35, 'R1'),
                        (-24, -36, 'L1'), (-24, -37, 'U1'), (24, -37, 'U1'), (-24, 37, 'D1'),
                        (47, -70, 'R1'), (47, -71, 'U1'), (48, -72, 'R2'), (48, -73, 'U2'), (49, -73, 'R2'),
                        (72, -107, 'R3'), (72, -108, 'R3'), (72, -109, 'U3'), (100, -150, 'R4'), (100, -151, 'U4'),
                        (23, -600, 'U16'), (-400, -599, 'L16'), (-400, -601, 'U16')):
        path(f'K1-dir{dx}_{dy}', f'K1 {dx:+d},{dy:+d} in one move: {exp}', [(dx, dy)], [exp])


def k1_drift():
    """A step forgets the drift of the other direction; the rest in the step's own direction is kept."""
    path('K1-drift-y', 'K1 a step sideways at y -20, then y -55 (35 more): no line key', [(24, -20), (24, -55)], ['R1'])
    path('K1-drift-y2', 'K1 a step sideways at y -20, then y -56 (36 more): U', [(24, -20), (24, -56)], ['R1', 'U1'])
    path('K1-drift-x', 'K1 a line up at x +20, then x +43 (23 more): no character key', [(20, -36), (43, -36)], ['U1'])
    path('K1-drift-x2', 'K1 a line up at x +20, then x +44 (24 more): R', [(20, -36), (44, -36)], ['U1', 'R1'])
    path('K1-slant', 'K1 a slanted hand: 12 reads of +24,-15 each give R and never a line key',
         [(24 * k, -15 * k) for k in range(1, 13)], ['R1'] * 12)
    path('K1-slant-v', 'K1 12 reads of +10,-36 each give U and never a character key',
         [(10 * k, -36 * k) for k in range(1, 13)], ['U1'] * 12)
    path('K1-rest', 'K1 +30, then +47: the rest of 6 px is kept but 23 are not enough', [(30, 0), (47, 0)], ['R1'])
    path('K1-rest2', 'K1 +30, then +48: the rest counts (6 + 18 px): R', [(30, 0), (48, 0)], ['R1', 'R1'])


def k1_back():
    """Going back needs a full step."""
    path('K1-back1', 'K1 +24, then +23 and +1: nothing more', [(24, 0), (23, 0), (1, 0)], ['R1'])
    path('K1-back0', 'K1 +24, then 0: L', [(24, 0), (0, 0)], ['R1', 'L1'])
    path('K1-backv1', 'K1 36 px up, then back to 1 px up: nothing more', [(0, -36), (0, -1)], ['U1'])
    path('K1-backv0', 'K1 36 px up, then back to the landing: D', [(0, -36), (0, 0)], ['U1', 'D1'])
    path('K1-trunc', 'K1 +24, -1, -23, -24, -47, -48, +1, 0 (one read each)',
         [(d, 0) for d in (24, -1, -23, -24, -47, -48, 1, 0)], ['R1', 'L1', 'L1', 'L1', 'R2'])
    path('K1-3-m2', 'K1 +72, then -48 in one move: R3, L5', [(72, 0), (-48, 0)], ['R3', 'L5'])
    path('K1-3-m47', 'K1 +72, then -47: R3, L4', [(72, 0), (-47, 0)], ['R3', 'L4'])
    path('K1-m2-3', 'K1 -48, +72, 0: L2, R5, L3', [(-48, 0), (72, 0), (0, 0)], ['L2', 'R5', 'L3'])
    x, y = top_of(sp())
    r = scen('1b-return', [f'down {x} {y}', 'wait 50', f'move {x + 30} {y}', 'wait 50', f'move {x} {y}', 'wait 300',
                           'keys', 'wait 300', 'up'])
    seg = r.segments()
    got = words(seg[1]) if len(seg) > 1 else ['no marker']
    check('1b slide to +30 and back to the landing place: R then L while down', got == ['R1', 'L1'], show(['R1', 'L1']),
          show(got))
    check('1b ... and no space at the lift, though it ends at its landing place', seg[2:] == [[]], show([]),
          [show(q) for q in seg[2:]])


def k1_lift():
    """A place first seen at the lift starts the slide (no space) but sends no key."""
    for at, exp in (((24, 0), []), ((23, 0), ['SPACE']), ((-24, 0), []), ((0, -36), []), ((0, -35), ['SPACE']),
                    ((23, 35), ['SPACE']), ((300, -400), [])):
        path(f'K1-lift{at[0]}_{at[1]}', f'K1 {at[0]:+d},{at[1]:+d} first seen at the lift: {show(exp)}', [], exp, at)
    path('K1-lift-after', 'K1 after a step, +96 first seen at the lift: R only', [(24, 0)], ['R1'], (96, 0))
    x, y = top_of(sp())
    r = scen('K1-onelift', [f'down {x} {y}', f'move {x + 48} {y}', 'up'])
    expect('K1 landing, +48 and lift in one read: no space, no key', r, [])
    r = scen('K1-onelift23', [f'down {x} {y}', f'move {x + 23} {y}', 'up'])
    expect('K1 landing, +23 and lift in one read: a space', r, ['SPACE'])
    r = scen('K1-out-in-lift', [f'down {x} {y}', 'wait 50', f'move {x + 100} {y}', f'move {x + 5} {y}', 'up'])
    expect('K1 +100, +5 and the lift in one read: the newest place counts: a space', r, ['SPACE'])


def k1_application_mode():
    """In application cursor mode the slide sends ESC O, as the arrow keys do."""
    x, y = top_of(sp())
    r = run('K1-app', ['wait 1000', 'out \x1b[?1h', 'wait 300', 'keys', 'wait 300', f'down {x} {y}', 'wait 50',
                       f'move {x + 48} {y}', 'wait 50', f'move {x + 24} {y}', 'wait 50', f'move {x + 24} {y - 72}',
                       'wait 50', f'move {x + 24} {y - 36}', 'wait 50', 'up', 'wait 300'])
    expect('K1 application mode: +48, +24, 72 up, 36 up give ESC O C twice, D, A twice, B', r, ['R2', 'L1', 'U2', 'D1'],
           APPKEY)
    r = run('K1-app-off', ['wait 1000', 'out \x1b[?1h', 'wait 300', 'out \x1b[?1l', 'wait 300', 'keys', 'wait 300',
                           f'down {x} {y}', 'wait 50', f'move {x + 24} {y}', 'wait 50', 'up', 'wait 300'])
    expect('K1 back in normal mode: ESC [ C', r, ['R1'])


def random_path(rnd, k):
    """(landing, [reads: each a list of places], ms between reads) on the space bar k. The places lean on the edges of the
    rule: the steps' limits from the present anchor, the border between the two directions, small drifts, some jumps over
    the whole screen and, for landings that are held back, the edges of the flick. (Those have one place a read: SPEC-1A does
    not say if each report or each read counts there.)"""
    clamp = lambda x, y: (max(0, min(W - 1, x)), max(BAR + 1, min(H - 1, y)))
    x, y = rnd.randint(k.l + 1, k.r - 1), rnd.choice((rnd.randint(k.t + 1, k.b - 1), rnd.randint(k.t + 1, ZONE[0] - 1)))
    held = y >= ZONE[0]
    landing, (ax, ay), reads, step = (x, y), (x, y), [], rnd.choice((10, 30, 60, 130))
    quiet = rnd.random() < 0.15  # stays inside the limits: a plain space
    for _ in range(rnd.randint(1, 10)):
        places = []
        for _ in range(1 if held else rnd.choice((1, 1, 1, 2, 4))):
            kind = rnd.random()
            if quiet:
                p = (landing[0] + rnd.randint(-23, 23), landing[1] + rnd.randint(-(23 if held else 35), 23 if held else 35))
            elif held and kind < 0.4:  # up from the landing, beside 24 px, 120 px and the slant of 2 to 1
                up = rnd.choice((23, 24, 25, 118, 119, 120, 121, rnd.randint(24, 400)))
                p = (landing[0] + rnd.choice((0, -1, 1)) * (up // 2 + rnd.randint(-1, 1)), landing[1] - up)
            elif kind < 0.35:     # on and beside a step, from the anchor
                p = (ax + rnd.choice((-1, 1)) * (24 * rnd.randint(0, 3) + rnd.randint(-1, 1)),
                     ay + rnd.choice((-1, 1)) * (36 * rnd.randint(0, 3) + rnd.randint(-1, 1)))
            elif kind < 0.6:    # on and beside the border |dx| / 24 = |dy| / 36
                a = rnd.randint(8, 150)
                p = (ax + rnd.choice((-1, 1)) * 2 * a, ay + rnd.choice((-1, 1)) * (3 * a + rnd.randint(-1, 1)))
            elif kind < 0.85:   # a small drift
                p = (x + rnd.randint(-30, 30), y + rnd.randint(-30, 30))
            else:               # a jump
                p = (rnd.randint(0, W - 1), rnd.randint(BAR + 1, H - 1))
            x, y = clamp(*p)
            places.append((x, y))
        reads.append(places)
        _, _, ax, ay = slide(ax, ay, x, y)
    return landing, reads, step


def k1_random():
    """The model above against the stand-in, for a few hundred random paths (fixed seed), 50 to a run. The lift comes in a
    read of its own, but for the last run: there it comes together with the last place. Paths that are a flick end the
    Terminal: some of them are run alone."""
    global LAST
    rnd = random.Random(SEED)
    jobs = [('A', KEY, [], False) for _ in range(6)] + [('B', KEY, [], False)]
    jobs += [('A', APPKEY, ['out \x1b[?1h', 'wait 300'], False), ('A', KEY, [], True)]
    seen, flicks = {}, []
    for n, (layer, key, pre, last) in enumerate(jobs):
        k = space_of(LAY[layer] or [])
        if not k:
            continue
        lk = LAY['layer_key']
        head = ['wait 1000'] + pre + ([f'tap {lk.cx} {lk.cy}', 'wait 500'] if layer == 'B' else []) + ['keys', 'wait 300']
        script, gestures, exps = list(head), [], []
        while len(gestures) < 50:
            landing, reads, step = random_path(rnd, k)
            g = ['down %d %d' % landing, f'wait {step}']
            for i, places in enumerate(reads):
                g += ['move %d %d' % p for p in places]
                if not (last and i == len(reads) - 1):
                    g.append(f'wait {step}')
            newest = [p[-1] for p in reads]
            exp = model(landing, newest[:-1], newest[-1], step) if last else model(landing, newest, None, step)
            if HOME in exp:
                flicks.append((n, layer, head + g + ['up', 'wait 300']))
                continue
            gestures.append(g + ['up', 'wait 100'])
            script += gestures[-1] + ['keys', 'wait 50']
            exps.append(exp)
            for w in exp[0]:
                seen[w[0]] = seen.get(w[0], 0) + 1
            where = 'held' if ZONE[0] <= landing[1] <= ZONE[1] else 'free'
            seen[where] = seen.get(where, 0) + 1
        r = run(f'K1-random-{n}', script)
        segs = r.segments()[1:]
        check(f'K1 random run {n}: a block of writes for each path', len(segs) == len(gestures) + 1, len(gestures) + 1, len(segs))
        bad = []
        for i, (g, exp) in enumerate(zip(gestures, exps)):
            got = words(segs[i], key) if i < len(segs) else ['missing']
            LAST = common.repro(TERM, (), head + g, ENV, WORK)  # the one path alone, so that the command is short
            want = ' or '.join(show(q) for q in exp)
            if not last:
                check(f'K1/4H random path {n}/{i} (seed {SEED}, layer {layer}): {"; ".join(g)}', got in exp, want, show(got))
            elif got not in exp:
                bad.append(('; '.join(g), 'expected ' + want, 'got ' + show(got), LAST))
        if last:  # one check for the rules on a place first seen at the lift
            LAST = bad[0][3] if bad else LAST
            check(f'K1/4H {len(gestures)} random paths whose last place comes in one read with the lift (seed {SEED})', not bad,
                  'the model\'s writes for all', f'{len(bad)} differ, the first: {bad[0][:3] if bad else ""}')
    for n, layer, script in flicks[:8] + flicks[-8:]:  # the last ones: first seen at the lift
        goes_home(f'4H random path that is a flick ({n}, layer {layer}): {"; ".join(script[script.index("keys") + 2:-1])}',
                  run('K1-random-flick', script, strict=None))
    check('K1 the random paths hold every direction, the plain space, landings that are held and that are not, and flicks (else '
          'they test too little)', all(seen.get(w, 0) >= 20 for w in ('R', 'L', 'U', 'D', 'S', 'held', 'free')) and len(flicks) >= 16,
          'at least 20 of each, 16 flicks', (seen, len(flicks)))


SLIDE_C = r"""
#include <stdio.h>
#include "slide.h"
int main(void) {
    int ax, ay, x, y;
    while (scanf("%d %d %d %d", &ax, &ay, &x, &y) == 4) {
        int hor = -7, n = slide_step(&ax, &ay, x, y, &hor);
        printf("%d %d %d %d\n", n, n ? !!hor : 0, ax, ay);
    }
    return 0;
}
"""


def k4_slide_h():
    """SPEC-keys 4: the rule as one pure function in apps/slide.h, with the signature given there."""
    if not check('K4 apps/slide.h exists', os.path.exists(os.path.join(common.APPS, 'slide.h')), 'the file', 'none'):
        return
    src, exe = os.path.join(WORK, 'slide-test.c'), os.path.join(WORK, 'slide-test')
    open(src, 'w').write(SLIDE_C)
    c = subprocess.run(['cc', '-std=gnu11', '-fsanitize=address,undefined', '-Wall', '-Wextra', '-I', common.APPS, '-o',
                        exe, src], capture_output=True, text=True)
    if not check('K4 a program that only includes slide.h and calls `int slide_step(int *, int *, int, int, int *)` '
                 'compiles without warnings', c.returncode == 0 and not c.stderr.strip(), 'no output', c.stderr[-600:]):
        return
    rnd = random.Random(SEED + 1)
    cases = [(0, 0, dx, dy) for dx in range(-75, 76) for dy in range(-110, 111)]  # every place around the anchor
    cases += [(rnd.randint(-3000, 3000), rnd.randint(-3000, 3000), rnd.randint(-3000, 3000), rnd.randint(-3000, 3000))
              for _ in range(5000)]                                               # far ones too: n is not cut to 64
    p = subprocess.run([exe], input='\n'.join('%d %d %d %d' % q for q in cases) + '\n', capture_output=True, text=True)
    got = p.stdout.splitlines()
    bad = []
    for q, g in zip(cases, got):
        n, hor, ax, ay = slide(*q)
        e = f'{n} {int(hor) if n else 0} {ax} {ay}'
        if e != g:
            bad.append(f'ax, ay, x, y = {q}: n, horizontal, ax, ay = {e} expected, {g} got')
    check(f'K4 slide_step equals the contract\'s rule for {len(cases)} places (n signed, not cut; the anchor moves)',
          not bad and len(got) == len(cases) and p.returncode == 0 and not p.stderr, 'no difference',
          (len(bad), bad[:3], p.stderr[-300:]))


# ==== 1d: one read, one write, newest place, 64 ======================================================================

def t1d_one_read():
    s = sp()
    x, y = s.cx, s.cy
    r = scen('1d-newest', [f'down {x} {y}', 'wait 50', f'move {x + 30} {y}', f'move {x + 200} {y}',
                           f'move {x + 96} {y}', 'wait 50', 'up'])
    expect('1d three moves in one read (+30, +200, +96): only the newest (+96) counts: one write R4', r, ['R4'])
    r = scen('1d-newest-left', [f'down {x} {y}', 'wait 50', f'move {x + 200} {y}', f'move {x + 100} {y}',
                                f'move {x - 48} {y}', 'wait 50', 'up'])
    expect('1d +200, +100, -48 in one read: one write L2', r, ['L2'])
    r = scen('1d-landing-read', [f'down {x} {y}', f'move {x + 10} {y}', f'move {x + 50} {y}', 'wait 50', 'up'])
    expect('1d landing and moves to +10, +50 in the same read (landing = the first record): one write R2', r,
           ['R2'])
    r = scen('1d-many', [f'down {x} {y}', 'wait 50'] + [f'move {x + d} {y}' for d in range(4, 125, 4)] +
             ['wait 50', 'up'])
    expect('1d 31 moves to +124 in one read: one write R5', r, ['R5'])
    r = scen('1d-out-in-one-read', [f'down {x} {y}', 'wait 50', f'move {x + 100} {y}', f'move {x} {y}', 'wait 50',
                                    'up'])
    expect('1d/K1 +100 then back to the landing in one read: the newest place counts, no key was due: a space', r,
           ['SPACE'])


def t1d_big_batch():
    s = sp()
    x0, y = s.l + 2, s.cy
    far = W - 1
    n = (far - x0) // X_STEP
    r = scen('1d-big', [f'down {x0} {y}', 'wait 50', f'move {far} {y}', 'wait 50', 'up'])
    expect(f'1d land at the space bar\'s left end ({x0}), one move to x {far}: one write of {n} R keys', r,
           [f'R{n}'])
    x1 = s.r - 2
    n = x1 // X_STEP
    r = scen('1d-big-left', [f'down {x1} {y}', 'wait 50', f'move 0 {y}', 'wait 50', 'up'])
    expect(f'1d land at the right end ({x1}), one move to x 0: one write of {n} L keys', r, [f'L{n}'])


def t1d_cap():
    s = sp()
    x0, y = s.l + 2, s.cy
    far = x0 + 70 * X_STEP  # off the screen: 70 steps
    r = scen('1d-cap', [f'down {x0} {y}', 'wait 50', f'move {far} {y}', 'wait 50', f'move {far + X_STEP} {y}', 'wait 50',
                        'up'], strict=False)
    got = words(r.after_first_keys())
    over = [w for w in got if w[:1] in 'RLUD' and w[1:].isdigit() and int(w[1:]) > 64]
    check('1d no write carries more than 64 cursor keys (move to 70 steps, off the screen)', not over, '<= 64 keys',
          show(over))
    if got and got[0] == 'R64':
        check('1d/K1 70 steps in one read: 64 sent, the anchor moves by all 70: the next step gives one R',
              got == ['R64', 'R1'], show(['R64', 'R1']), show(got))
    else:
        note(f'1d: a move to x {far} (off the screen) gave {show(got)}: the stand-in does not pass places beyond the '
             f'screen, and a 1072 px screen allows at most {(W - 1) // X_STEP} steps, so the 64-key cap is not reached')
    # Across the whole width and back in one read is still at most 44 steps: no cap possible on screen.


# ==== 1e: leaving the space bar and the keyboard ======================================================================

def t1e_leave():
    s = sp()
    A = LAY['A']
    x, y = top_of(s)
    above = max(BAR + 150, min(k.t for k in A) - 200)
    path('1e-leave', f'1e/K1 over the rows above, above the keyboard (y {above}) and down to the last screen row: the slide '
         f'goes on, no space, no other key', [(48, s.t - 1 - y), (72, s.t - 1 - y), (96, above - y), (120, above - 100 - y),
                                              (-24, H - 1 - y)])
    # Lift over another key: that key does not react.
    others = [k for k in A if k.name != 'space' and k.b <= s.t and abs(k.cx - x) >= 2 * X_STEP]
    k = min(others, key=lambda k: (s.t - k.b, k.cx))
    path('1e-lift-on-key', f'1e/1f slide onto key "{k.name}" and lift there: cursor keys only, "{k.name}" types nothing',
         [(k.cx - x, k.cy - y)])
    path('1e-cross-keys', f'1e straight up into the next row, then over "{k.name}" and further up: cursor keys only',
         [(0, k.cy - y), (k.cx - x, k.cy - y), (k.cx - x, k.cy - 72 - y)])


# ==== 1g: drawing and refresh =========================================================================================

def t1g_drawing():
    s = sp()
    A = LAY['A']
    x, y = top_of(s)
    top = min(k.t for k in A)
    others = [k for k in A if k.name != 'space' and k.b <= s.t]
    k = min(others, key=lambda k: (s.t - k.b, abs(k.cx - x) < 48, k.cx)) if others else None
    above = max(BAR + 150, top - 200)
    p2 = f'move {k.cx} {k.cy}' if k else f'move {x + 200} {y}'
    plain = run('1g-plain', ['wait 1000', 'keys', 'wait 300', 'dump before', f'down {x} {y}', 'wait 300', 'dump h1',
                             'wait 300', 'dump h2', 'wait 300', 'dump h3', 'wait 300', 'dump h4', 'up', 'wait 500',
                             'dump after'])
    slide = run('1g-slide', ['wait 1000', 'keys', 'wait 300', 'dump before', f'down {x} {y}', 'wait 300', 'dump h1',
                             f'move {x + 100} {y}', 'wait 300', 'dump h2', p2, 'wait 300', 'dump h3',
                             f'move {x - 100} {above}', 'wait 300', 'dump h4', 'up', 'wait 500', 'dump after'])
    check('1a (1g base) plain hold on space: one space at the lift', plain.after_first_keys() == ['20'],
          show(['20']), show(plain.after_first_keys()))

    def kb_equal(name, a, b):
        if a is None or b is None:
            return check(name, False, 'two dumps', 'a dump is missing')
        diff = [(xx, yy) for yy in range(top, H) for xx in range(W) if a.row(yy)[xx] != b.row(yy)[xx]] \
            if any(a.row(yy) != b.row(yy) for yy in range(top, H)) else []
        return check(name, not diff, 'equal', f'{len(diff)} dots differ, first at x={diff[0][0]} y={diff[0][1]}'
                     if diff else 'equal')

    where = {'h1': 'after the landing', 'h2': 'at +100 on the space bar',
             'h3': f'over key "{k.name}"' if k else 'at +200', 'h4': 'above the keyboard'}
    for d in ('h1', 'h2', 'h3', 'h4'):
        kb_equal(f'1g/1e keyboard rows {top}..{H - 1} while sliding ({where[d]}) look as while a plain press on space '
                 f'is held (space drawn pressed, no other key)', slide.dump(d), plain.dump(d))
    kb_equal('1g keyboard rows after the lift of the slide look as after a plain tap on space', slide.dump('after'),
             plain.dump('after'))
    if LAY.get('echo') is False:
        a, b = plain.refreshes_after_first_keys(), slide.refreshes_after_first_keys()
        check('1g the slide adds no refresh of its own (shell does not echo here): same refresh lines as a plain '
              'press on space held as long', a == b, a, b)
    else:
        note('1g: the scripted shell echoes (or no letter key to test it): the refresh lists of slide and press are '
             'not compared; only the keyboard rows are')


# ==== 1h: layers and hidden keys ======================================================================================

def t1h_layer():
    if not LAY.get('layer_key'):
        return
    B = LAY.get('B') or []
    sB = space_of(B)
    check('1h/3 the ?123 layer has exactly one key named "space"', sB is not None, 'one space',
          [k.name for k in B])
    if sB is None:
        return
    x, y = sB.cx, sB.cy
    r = scen('1h-123-tap', [f'tap {x} {y}'], layer='B')
    blk = r.key_blocks()
    check('1h (setup) the run is on the ?123 layer: its keys block equals the one found before',
          bool(blk) and [repr(k) for k in blk[0]] == [repr(k) for k in B], 'same keys', 'different')
    expect('1h ?123 layer: a tap on space types one space', r, ['SPACE'])
    path('1h-123-slide', '1h ?123 layer: +48, then -24', [(48, 0), (-24, 0)], ['R2', 'L3'], layer='B')
    path('1h-123-up', '1h ?123 layer: 72 px up, then 36 back', [(0, -72), (0, -36)], ['U2', 'D1'], layer='B')
    path('1h-123-23', '1h ?123 layer: 23 px right then lift: one space', [(23, 0)], ['SPACE'], layer='B')


def t1h_hidden():
    s = sp()
    x, y = s.cx, s.cy
    r = run('1h-hidden', ['wait 1000', 'tap %d %d' % HIDE_BTN, 'wait 500', 'keys', 'wait 300', f'down {x} {y}',
                          'wait 50', f'move {x + 48} {y}', 'wait 50', f'move {x + 96} {y}', 'wait 50', 'up',
                          'wait 500'])
    blk = r.key_blocks()
    check('1h (setup) a tap on the "Hide keys" button: no key is on the screen', blk[:1] == [[]], 'no keys',
          [k.name for k in blk[0]] if blk else None)
    got = r.after_first_keys()
    check('1h keys hidden: a slide where the space bar was sends no cursor key and no space', not has_cursor(got) and
          '20' not in got, 'no cursor key, no space', show(got))


# ==== 1i: a finger that lands elsewhere ===============================================================================

def t1i_elsewhere():
    s = sp()
    A = LAY['A']
    y = s.cy
    top = min(k.t for k in A)
    cases = []
    others = [k for k in A if k.name != 'space' and k.b <= s.t and s.l + 48 <= k.cx <= s.r - 48]
    if others:
        k = min(others, key=lambda k: (s.t - k.b, abs(k.cx - s.cx)))
        cases.append((f'key-{k.name}', k.cx, k.cy, f'key "{k.name}" above the space bar'))
    arrowish = lambda k: any(k.name.lower() in v for v in ARROWS.values())
    side = [k for k in A if k.name != 'space' and k.t <= y <= k.b and not arrowish(k)]
    for k in side[:2]:
        cases.append((f'row-{k.name}', k.cx, k.cy, f'key "{k.name}" in the space bar\'s row'))
    ty = max(BAR + 100, top - 300)
    cases.append(('text', s.cx, ty, f'the text area (y {ty})'))
    for tag, lx, ly, what in cases:
        g = [f'down {lx} {ly}', 'wait 50', f'move {s.cx} {y}', 'wait 50', f'move {s.cx + 72} {y}', 'wait 50',
             f'move {s.cx - 72} {y}', 'wait 50', f'move {s.cx} {y}', 'wait 50', 'up']
        r = scen(f'1i-{tag}'.replace('/', '_'), g)
        got = r.after_first_keys()
        check(f'1i finger lands on {what}, slides onto the space bar, along it by +-72 px and lifts on it: no cursor '
              f'key (behaves as now, not as a slide)', not has_cursor(got), 'no R/L bytes', show(got))
    if len(cases) < 2:
        note('1i: few landing places found next to the space bar; only those listed were tested')


# ==== K2: a tap in the text closes the keys, a tap at the bottom opens them (SPEC-keys 2) ================================

TAP = 24           # a tap lifts less than this from its landing, in both axes; also the dead strip above the border
LINES = 120        # lines of output that fill the screen and give the Terminal something to scroll back to
FILL = [f'out line {n} ' + 'x' * (n % 30) for n in range(LINES)]


def rows_of(keys):
    return [sorted((k for k in keys if k.t == t), key=lambda k: k.l) for t in sorted({k.t for k in keys})]


def plain_tap(x, y, layer='A', _seen={}):
    """What a plain tap there sends (the key's own bytes)."""
    if (x, y, layer) not in _seen:
        _seen[x, y, layer] = scen(f'K2-plain-{layer}-{x}-{y}', [f'tap {x} {y}'], layer).after_first_keys()
    return _seen[x, y, layer]


STRIP = 1288  # with the keys hidden, a tap from here to the bottom edge opens them (the lowest 160 px)


def border():
    """The top edge of the extra-keys row on the screen. Its ground is a pattern of black dots since 20 Dec 2026 (apps/keydots.h), with white rows
    between them, so the picture alone does not tell it to the row: "ctrl" draws its whole row again, and that refresh begins at the edge."""
    if 'border' not in LAY:
        top, ctrl = min(k.t for k in LAY['A']), next((k for k in LAY['A'] if k.name.lower() == 'ctrl'), None)
        x, at = ((ctrl.l + ctrl.r) // 2, (ctrl.t + ctrl.b) // 2) if ctrl else (W // 2, top)
        r = run('K2-border', ['wait 1000', 'dump open', f'tap {x} {at}', 'wait 600'])
        tops = [int(l.split()[1][4:]) for l in r.lines if l.startswith('refresh ') and f' left=0 right={W - 1} ' in l and l.split()[1][4:].isdigit()]
        y = next((t for t in reversed(tops) if t > BAR + 200), top)
        LAY['border'] = y
        print(f'keys: the top ones start at y {top}, their ground (the border of SPEC-keys 2) at y {y}', flush=True)
        d = r.dump('open')
        check('K2 (setup) the border lies between the text and the top keys, less than 24 px above them',
              BAR + 200 < y <= top < y + TAP, f'{top - TAP + 1}..{top}', y)
        check('K2 (setup) the ground begins there: black dots within four rows below the border, at the left edge too, none above',
              [any(0 in d.row(v)[:16] for v in range(y + i, y + i + 4)) for i in (-4, 0)] == [False, True], [False, True],
              [any(0 in d.row(v)[:16] for v in range(y + i, y + i + 4)) for i in (-4, 0)])
    return LAY['border']


def finger(x, y, *offsets, at_lift=None, look=True):
    """One finger: a read for the landing, one for each offset from the landing, then the lift (in one read with the place
    at_lift when given). look: a `keys` line before the lift, to see that nothing happens while it is down."""
    g = [f'down {x} {y}', 'wait 50']
    for dx, dy in offsets:
        g += [f'move {x + dx} {y + dy}', 'wait 50']
    g += ['wait 250', 'keys', 'wait 50'] if look else []
    return g + ([f'move {x + at_lift[0]} {y + at_lift[1]}'] if at_lift else []) + ['up']


def k2run(tag, g, hidden=False, layer='A', pre=()):
    """Terminal, its other layer if asked for, the keys hidden by the button if asked for, the lines of pre, then g. Returns
    (keys on the screen? at each `keys` line: before g, where g asks, at the end; the writes since g began; the run)."""
    k = LAY['layer_key']
    head = ['wait 1000'] + ([f'tap {k.cx} {k.cy}', 'wait 500'] if layer == 'B' else [])
    head += ['tap %d %d' % HIDE_BTN, 'wait 500'] if hidden else []
    r = run('K2-' + tag, head + list(pre) + ['keys', 'wait 300'] + g + ['wait 500', 'keys', 'wait 50', 'dump end', 'wait 300'])
    return [bool(b) for b in r.key_blocks()], r.after_first_keys(), r


PENDING = {}  # (layer, lines of pre): the cases that can share one process


def k2case(tag, name, g, hidden, after, layer='A', pre=(), writes=(), now=False):
    """g with the keys open or hidden; after: are they on the screen at the end; before the lift nothing may have changed.
    The case waits for k2_flush(), which runs many of them in one process. now: run it at once, alone, and return the run."""
    case = (tag, name, g, hidden, after, list(writes))
    if now:
        return k2alone(case, layer, pre)
    PENDING.setdefault((layer, tuple(pre)), []).append(case)


def k2exp(case):
    _, _, g, hidden, after, writes = case
    return [not hidden] * (1 + g.count('keys')) + [after], writes


def k2verdict(case, on, got):
    _, name, _, hidden, after, writes = case
    word = lambda s: ['open' if q else 'hidden' for q in s]
    exp, was = k2exp(case)[0], not hidden
    check(f'K2 keys {word([was])[0]}, {name}: {"nothing happens to them" if was == after else "they " + ("open" if after else "hide") + " at the lift"}',
          on == exp, word(exp), word(on))
    check(f'K2 keys {word([was])[0]}, {name}: {"nothing is sent" if not writes else "sends " + show(writes)}', got == writes, show(writes),
          show(got))


def k2alone(case, layer, pre):
    on, got, r = k2run(case[0], case[2], case[3], layer, pre)
    k2verdict(case, on, got)
    return r


def k2_flush():
    """Runs the waiting cases, up to 30 in one process, the keys' button bringing the state each case starts from. A case that
    goes wrong there is run again alone, for a short way to repeat it, and so are the cases after it; when it passes alone, the
    failure of the chain counts."""
    k = LAY['layer_key']
    for (layer, pre), cases in list(PENDING.items()):
        for i in range(0, len(cases), 30):
            part, shown = cases[i:i + 30], True
            script = ['wait 1000'] + ([f'tap {k.cx} {k.cy}', 'wait 500'] if layer == 'B' else []) + list(pre)
            for c in part:
                if shown == c[3]:
                    script += ['tap %d %d' % HIDE_BTN, 'wait 500']
                script += ['keys', 'wait 300'] + c[2] + ['wait 500', 'keys', 'wait 300']
                shown = c[4]
            r = run(f'K2-chain-{layer}-{part[0][0]}', script)
            blocks, segs = [bool(b) for b in r.key_blocks()], r.segments()
            n, good = 0, True  # good: the chain is still in the state that the next case needs
            for c in part:
                m = len(k2exp(c)[0])
                on, got = blocks[n:n + m], [w for s in segs[n + 1:n + m] for w in s]
                n += m
                if not good:
                    k2alone(c, layer, pre)
                    continue
                if (on, got) == k2exp(c):
                    k2verdict(c, on, got)
                    continue
                good, chain, fails = False, LAST, len(FAILS)
                k2alone(c, layer, pre)
                if len(FAILS) == fails:
                    globals()['LAST'] = chain
                    k2verdict((c[0], c[1] + ' (after other taps in the same run; alone it passes)', *c[2:]), on, got)
            check(f'K2 chain {part[0][0]}: a `keys` answer for every case', n == len(blocks), n, len(blocks))
    PENDING.clear()


def k2_landing():
    """Only the landing decides: 24 px or more above the border closes, on or below the border opens."""
    b = border()
    esc = rows_of(LAY['A'])[0][0]
    for layer in 'AB' if LAY['B'] else 'A':
        for x in (500, esc.cx, 2, W - 3) if layer == 'A' else (500,):
            for dy in (-200, -25, -24, -23, -1, 0, 1):
                tag = f'{layer}-{x}-{dy}'
                what = f'layer {layer}, a tap landing at x {x}, {dy:+d} from the border (y {b + dy})'
                k2case('open' + tag, what, finger(x, b + dy), False, dy > -25, layer)
                k2case('hid' + tag, f'layer {layer}, a tap landing at x {x}, {dy:+d} from the bottom strip (y {STRIP + dy})', finger(x, STRIP + dy), True, dy >= 0, layer)
    k2case('open-line1', f'a tap on the first text line (y {text_top() + 8})', finger(500, text_top() + 8), False, False)
    k2case('hid-line1', f'a tap on the first text line (y {text_top() + 8})', finger(500, text_top() + 8), True, False)
    for x, y in ((500, H - 1), (2, H - 2), (W - 1, 1379), (500, 1380), (900, 1410)):
        k2case(f'hid-low-{x}-{y}', f'a tap at ({x},{y}), at the bottom', finger(x, y), True, True)


def text_top():
    """The first row of the text on the screen."""
    if 'text' not in LAY:
        a = run('K2-text0', ['wait 1000', 'dump a', 'wait 100', 'out \x1b[2J\x1b[HMMMM', 'wait 500', 'dump b', 'wait 100',
                             'out \x1b[HWWWW', 'wait 500', 'dump c', 'wait 100'])
        p, q = a.dump('b'), a.dump('c')
        ys = [y for y in range(BAR, border()) if p.row(y) != q.row(y)]
        LAY['text'] = ys[0] if ys else 170
        check('K2 (setup) the first text line is found on the screen', bool(ys) and ys[-1] - ys[0] < 40, 'one line', ys[:1] + ys[-1:])
    return LAY['text']


def k2_movement():
    """A tap lifts less than 24 px from its landing in both axes, also when its last place is first seen at the lift; only the
    landing place decides, wherever it lifts."""
    b = border()
    moves = [(23, 0), (24, 0), (-23, 0), (-24, 0), (0, 23), (0, 24), (0, -23), (0, -24), (23, 23), (-23, -23), (24, 23), (23, 24),
             (-23, 24), (200, 5)]
    for hidden, y, what in ((False, 400, 'in the text'), (False, b - 25, '25 px above the border'),
                            (True, STRIP, 'on the edge of the bottom strip'), (True, STRIP + 60, '60 px below that edge')):
        for dx, dy in moves:
            tap = abs(dx) < TAP and abs(dy) < TAP
            for how, g in (('', finger(500, y, (dx, dy))), (' first seen at the lift', finger(500, y, at_lift=(dx, dy)))):
                k2case(f'mv-{hidden}-{y}-{dx}_{dy}-{bool(how)}', f'landing {what} (y {y}), lifting {dx:+d},{dy:+d} from there{how}', g,
                       hidden, (not hidden) != tap)
    # The landing counts, not the lift.
    for hidden, dy, lift in ((False, -24, -23), (False, -1, -23), (False, -5, 20), (True, -1, 23), (True, -23, 23)):
        k2case(f'land-{hidden}-{dy}', f'landing {dy:+d} from the edge, lifting {dy + lift:+d} from it',
               finger(500, (STRIP if hidden else b) + dy, (0, lift)), hidden, not hidden)
    # More than 24 px away and back, in reads of their own: a drag (K3), which never opens or closes the keys.
    for hidden, y in ((False, 400), (True, STRIP + 60)):
        for out in ((0, 24), (0, -60), (24, 0)):
            k2case(f'back-{hidden}-{out[0]}_{out[1]}', f'a drag from y {y} that goes {out[0]:+d},{out[1]:+d} and comes back to its landing',
                   finger(500, y, out, (0, 0)), hidden, not hidden)
    for hidden, y in ((False, 400), (True, STRIP + 60)):
        k2case(f'read1-{hidden}', f'landing at y {y} and lift in one read', [f'down 500 {y}', 'up'], hidden, hidden)
        k2case(f'long-{hidden}', f'a finger held still for 3 s at y {y}', [f'down 500 {y}', 'wait 3000', 'keys', 'wait 50', 'up'],
               hidden, hidden)


def k2_as_button():
    """Closing and opening by taps leaves the screen that the "Hide keys" and the "Keys" button leave, with the same refreshes."""
    b = border()
    close, opn, btn = ['tap 500 400'], [f'tap 500 {STRIP + 40}'], ['tap %d %d' % HIDE_BTN]
    named = lambda n: next((k for k in LAY['A'] if k.name == n), None)
    on = lambda k: [f'tap {k.cx} {k.cy}', 'wait 500'] if k else []
    back = [f'down 500 {text_top() + 100}', 'wait 50', f'move 500 {text_top() + 500}', 'wait 50', 'up', 'wait 500']
    alt = ['out \x1b[?1049h\x1b[2J\x1b[Hfull-screen program', 'out second line', 'wait 500']
    for tag, what, pre in (('A', 'first screen', []), ('B', '?123 layer', on(LAY['layer_key'])), ('ctrl', 'ctrl tapped', on(named('ctrl'))),
                           ('shift', 'shift tapped', on(named('shift'))), ('full', 'the screen full of text', FILL + ['wait 500']),
                           ('back', 'scrolled back', FILL + ['wait 500'] + back), ('alt', 'a full-screen program', alt)):
        runs = {}
        for how, c, o in (('taps', close, opn), ('buttons', btn, btn)):
            runs[how] = run(f'K2-as-{tag}-{how}', ['wait 1000'] + pre + ['dump start', 'wait 100', 'keys', 'wait 100'] + c + [
                'wait 900', 'keys', 'dump hid', 'wait 100'] + o + ['wait 900', 'keys', 'dump shown', 'wait 300'])
        t, u = runs['taps'], runs['buttons']
        on_ = [[bool(q) for q in r.key_blocks()] for r in (t, u)]
        check(f'K2 {what}: closing and opening by taps and by the buttons', on_ == [[True, False, True]] * 2, [[True, False, True]] * 2, on_)
        for dump, name in (('hid', 'after the tap in the text the screen is as after "Hide keys"'),
                           ('shown', 'closed and opened by taps, the screen is as with the "Hide keys" and "Keys" buttons')):
            d = common.pic_diff(t.dump(dump), u.dump(dump), 0)
            check(f'K2 {what}: {name}', not d, 'equal', d or 'equal')
        d = common.pic_diff(t.dump('shown'), t.dump('start'), BAR)
        if tag != 'back':
            check(f'K2 {what}: closed and opened by taps, the screen is as it was', not d, 'equal', d or 'equal')
        rep = [[[k.name for k in q] for q in r.key_blocks()[2:]] for r in (t, u)]
        check(f'K2 {what}: the same keys as with the buttons, nothing sent', rep[0] == rep[1] and t.after_first_keys() == [],
              'the same keys, []', (rep[0] == rep[1], t.after_first_keys()))
        big = [[l for l in r.refreshes_after_first_keys() if ' bottom=127 ' not in l] for r in (t, u)]  # without the pressed button
        check(f'K2 {what}: the same refreshes as the buttons (but for the button\'s own)', big[0] == big[1], big[1], big[0])


def k2_before():
    """What comes before the rule: the bar, the back button, the keys' button, the "newest lines" button while scrolled back."""
    b = border()
    for hidden in (False, True):
        s = 'hidden' if hidden else 'open'
        k2case(f'bar-{s}', 'a tap on the bar (500,20)', finger(500, 20), hidden, not hidden)
        k2case(f'bar38-{s}', 'a tap on the bar (300,38)', finger(300, 38), hidden, not hidden)
        k2case(f'head-{s}', 'a tap in the header beside its buttons (400,95), which is not the text', finger(400, 95), hidden, not hidden)
        k2case(f'btn-{s}', 'a tap on the keys\' button', ['tap %d %d' % HIDE_BTN], hidden, hidden)
        plain = run(f'K2-back-{s}', ['wait 1000'] + (['tap %d %d' % HIDE_BTN, 'wait 500'] if hidden else []) +
                    ['keys', 'wait 300', 'tap 68 95', 'wait 500', 'keys', 'wait 300'], strict=None)
        left = [l for l in plain.lines if l.startswith('exit')]
        check(f'K2 keys {s}, a tap on the back button: the Terminal ends, as before', len(left) == 1 and len(plain.key_blocks()) == 1
              and plain.after_first_keys() == [], 'one exit line, no second keys block', plain.lines[-3:])
        # Scrolled back: a drag 400 px down in the text.
        y0 = text_top() + 100
        pre = FILL + ['wait 500', 'dump newest', 'wait 100', f'down 500 {y0}', 'wait 50', f'move 500 {y0 + 400}', 'wait 50', 'up', 'wait 800',
                      'dump back', 'wait 100']
        r = k2case(f'newest-{s}', 'scrolled back, a tap on the "newest lines" button', ['tap 650 95'], hidden, not hidden, pre=pre, now=True)
        d0, d1 = (common.pic_diff(r.dump(a), r.dump('newest'), BAR) for a in ('back', 'end'))
        check(f'K2 keys {s}, (setup) the drag scrolled the text back', bool(d0), 'another screen', 'the same screen')
        check(f'K2 keys {s}, the "newest lines" button brings the newest lines', not d1, 'the screen before the drag', d1 or 'equal')
        k2case(f'nobtn-{s}', 'not scrolled back, a tap where that button would be', finger(650, 95), hidden, not hidden)
        k2case(f'backtext-{s}', 'scrolled back, a tap in the text', finger(500, 400), hidden, False, pre=pre, now=True)
        k2case(f'backlow-{s}', 'scrolled back, a tap 12 px above the border', finger(500, b - 12), hidden, not hidden, pre=pre, now=True)
    k2case('backopen', 'scrolled back, a tap on the edge of the bottom strip', finger(500, STRIP), True, True, pre=pre, now=True)


def k2_drags():
    """A drag in the text scrolls and never opens or closes the keys, wherever it goes."""
    b = border()
    low = LAY['A'][-1].cy
    fill = FILL + ['wait 500', 'dump newest', 'wait 100']
    for hidden in (False, True):
        s = 'hidden' if hidden else 'open'
        for what, y, moves in (('200 px down', 300, [(0, 100), (0, 200)]), ('200 px up', 700, [(0, -100), (0, -200)]), ('sideways', 400, [(200, 0)]),
                               ('from the text down over the place of the keys', 500, [(0, 100), (0, low - 500)]),
                               ('from the last place above the dead strip over the border', b - 25, [(0, 24), (0, 80)])):
            r = k2case(f'drag-{s}-{what[:22]}', f'a drag in the text, {what}', finger(500, y, *moves), hidden, not hidden, pre=fill, now=True)
            if moves[-1][1] >= 200:
                check(f'K2 keys {s}, a drag in the text, {what}: it scrolls', bool(common.pic_diff(r.dump('end'), r.dump('newest'), BAR)),
                      'another screen', 'the same screen')
    for what, y, moves in (('200 px up from below the border', b + 100, [(0, -100), (0, -200)]), ('60 px down from the border', b, [(0, 60)]),
                           ('sideways at the bottom (y 1400)', 1400, [(60, 0), (200, 0)]),
                           ('a Home swipe that is too short (y 1400, 40 px up)', 1400, [(0, -40)])):
        k2case(f'low-{what[:18]}', what, finger(500, y, *moves), True, False, pre=fill, now=True)


def k2_from_keys():
    """No swipe hides the keys: a finger that lands on a key types it at the lift wherever it went."""
    for layer in 'AB' if LAY['B'] else 'A':
        for n, row in enumerate(rows_of(LAY[layer])):
            keys = [k for k in row if len(k.name) == 1 or k.name in ('esc', 'tab')]
            for k in [keys[0], keys[-1]] if len(keys) > 1 else keys:
                if k.name == 'space':
                    continue
                exp = plain_tap(k.cx, k.cy, layer)
                check(f'K2 (setup) layer {layer}: a tap on "{k.name}" types it', len(exp) == 1, 'one write', exp)
                down = H - 1 - k.cy
                for what, offs in (('100 px down', [(0, min(100, down))]), ('to the last row', [(0, down // 2), (0, down)]),
                                   ('up into the text', [(0, -100), (0, 400 - k.cy)])):
                    k2case(f'key-{layer}{n}-{keys.index(k)}-{what}', f'layer {layer}, from key "{k.name}" {what} ({offs[-1][1]:+d} px)',
                           finger(k.cx, k.cy, *offs), False, True, layer, writes=exp)
    top, num = rows_of(LAY['A'])[:2]
    for what, x, y in (('the gap between two extra keys', (top[0].r + top[1].l) // 2, top[0].cy),
                       ('the gap between the extra keys and the numbers', num[4].cx, (top[0].b + num[0].t) // 2),
                       ('the gap between two numbers', (num[3].r + num[4].l) // 2, num[3].cy)):
        for dy in (0, 100, 200):
            # Between two keys of a row: the nearest one (SPEC-keys 7). The row of extra keys has no such rule.
            k2case(f'gap-{x}-{y}-{dy}', f'from {what} {dy} px down', finger(x, y, (0, dy)), False, True,
                   writes=plain_tap(num[3].cx, num[3].cy, 'A') if what == 'the gap between two numbers' else ())
    s = sp()
    y = s.t + 1
    on, got, r = k2run('space', finger(s.cx, y, (0, 100 if y + 100 < H else H - 1 - y)))
    n = min(100, H - 1 - y) // Y_STEP
    check(f'K2 from the space bar down: cursor-down keys (section 1), the keys stay', (on, words(got)) == ([True] * 3, [f'D{n}']),
          ([True] * 3, [f'D{n}']), (on, words(got)))
    ctrl = next((k for k in LAY['A'] if k.name == 'ctrl'), None)
    if ctrl:
        k2case('key-ctrl', f'from "ctrl" 100 px down', finger(ctrl.cx, ctrl.cy, (0, 100)), False, True)


def k2_twice():
    """Taps one after the other: the place of the second one is judged by the state the first one left."""
    b = border()
    c = next(k for k in LAY['A'] if k.name == 'c')
    low = max(c.cy, STRIP + 2)  # on "c", and in the bottom strip
    for gap in (120, 600):
        two = lambda p, q: [f'down {p[0]} {p[1]}', 'wait 60', 'up', f'wait {gap}', f'down {q[0]} {q[1]}', 'wait 60', 'up']
        k2case(f'two-text-{gap}', f'two taps in the text {gap} ms apart', two((500, 400), (500, 400)), False, False)
        k2case(f'two-low-{gap}', f'two taps on the place of "c", {gap} ms apart (the first opens, the second types)',
               two((c.cx, low), (c.cx, low)), True, True, writes=plain_tap(c.cx, low))
        k2case(f'close-open-{gap}', f'a tap in the text, then one in the bottom strip, {gap} ms apart', two((500, 400), (500, STRIP)), False, True)
        k2case(f'open-close-{gap}', f'a tap in the bottom strip, then one in the text, {gap} ms apart', two((500, STRIP), (500, 400)), True, False)
    for n, row in enumerate(rows_of(LAY['A'])):
        k = row[len(row) // 2]
        k2case(f'under{n}', f'a tap where "{k.name}" would be (y {k.cy}): types nothing, opens only in the bottom strip', finger(k.cx, k.cy), True, k.cy >= STRIP)


def k2_full_screen():
    """In a full-screen program (the alternate screen) the same rule holds, also when it asks for mouse reports."""
    b = border()
    alt = ['out \x1b[?1049h\x1b[2J\x1b[Hfull-screen program', 'out second line']
    for mode, pre in (('a full-screen program', alt), ('a full-screen program that asks for mouse reports', alt + ['out \x1b[?1000h\x1b[?1002h\x1b[?1006h'])):
        pre = pre + ['wait 500']
        t = 'mouse' if 'mouse' in mode else 'alt'
        for hidden, y, after in ((False, 400, False), (False, b - 25, False), (False, b - 24, True), (False, b, True), (True, 400, False),
                                 (True, STRIP - 1, False), (True, STRIP, True), (True, 1420, True)):
            k2case(f'{t}-{hidden}-{y}', f'{mode}, a tap at y {y} (border {b})', finger(500, y), hidden, after, pre=pre)
        for hidden in (False, True):
            on, _, _ = k2run(f'{t}-drag-{hidden}', finger(500, 300, (0, 100), (0, 300)), hidden, pre=pre)
            check(f'K2 keys {"hidden" if hidden else "open"}, {mode}, a drag of 300 px: the keys stay as they are', on == [not hidden] * 3,
                  [not hidden] * 3, on)


# ==== K3: a drag in the text starts at 24 px ============================================================================

def k3_drag():
    """With the keys hidden a tap at the bottom opens them and a drag does not: so the limit can be seen. With enough output a
    drag also scrolls."""
    x, y = 500, STRIP + 60
    for dx, dy, drag in ((0, 0, False), (0, 23, False), (0, 24, True), (0, -23, False), (0, -24, True), (23, 0, False),
                         (24, 0, True), (-24, 0, True), (23, 23, False), (0, 29, True)):
        r = run(f'K3-{dx}_{dy}', ['wait 1000', 'tap %d %d' % HIDE_BTN, 'wait 500', 'keys', 'wait 300', f'down {x} {y}',
                                  'wait 50', f'move {x + dx} {y + dy}', 'wait 50', 'up', 'wait 500', 'keys'])
        b = [len(q) for q in r.key_blocks()]
        exp = [0, 0 if drag else len(LAY['A'])]
        check(f'K3 keys hidden, a finger moves {dx:+d},{dy:+d} in the bottom strip: a {"drag (the keys stay hidden)" if drag else "tap (the keys come back)"}',
              b == exp, f'keys on screen before and after: {exp}', b)
    r = run('K3-back', ['wait 1000', 'tap %d %d' % HIDE_BTN, 'wait 500', f'down {x} {y}', 'wait 50', f'move {x} {y + 24}',
                        'wait 50', f'move {x} {y}', 'wait 50', 'up', 'wait 500', 'keys'])
    check('K3 24 px and back to the landing is a drag, not a tap', r.key_blocks()[-1] == [], 'no keys',
          len(r.key_blocks()[-1]))


# ==== 4H: a quick flick up over the open keys goes Home (SPEC-1A 4, "Keys open") =========================================

HIS = [(1423, 369, 227), (1414, 458, 455), (1430, 431, 273), (1371, 327, 182), (1402, 360, 319), (1385, 377, 182),  # his own
       (1389, 316, 182), (1366, 313, 141), (1388, 358, 262), (1401, 406, 340), (1404, 454, 317)]  # swipes: y, px up, ms


def up_to(x, y, ups, at=None):
    """One finger that lands at (x, y); ups: (ms after the landing, px up, px aside) for each read; at: ms of the lift, else
    50 ms after the last read. A read at the lift's own time is first seen at the lift."""
    g, now = [f'down {x} {y}'], 0
    for ms, up, dx in ups:
        g += [f'wait {ms - now}'] * (ms > now) + [f'move {x + dx} {y - up}']
        now = ms
    at = now + 50 if at is None else at
    return g + [f'wait {at - now}'] * (at > now) + ['up']


def swipe_up(x, y, up, ms):
    return [f'swipe {x} {y} {x} {y - up} {ms}']


def stays(name, r, exp):
    """No flick: the Terminal is still there, with exp (words, or a list of accepted ones) written."""
    got = words(r.after_first_keys())
    exp = exp if exp and isinstance(exp[0], list) else [exp]
    return check(name, (r.code, r.lines[-1:]) == (0, ['end']) and got in exp, 'no Go Home, ' + ' or '.join(show(q) for q in exp),
                 (r.lines[-1:], show(got)))


def h4_his_swipes():
    """His 11 swipes, measured on the Kindle: all go Home, and nothing is fetched from the shell's history."""
    s = sp()
    for y, up, ms in HIS:
        goes_home(f'4H his swipe from y {y}, {up} px up in {ms} ms', scen(f'4H-his-{y}', swipe_up(s.cx, y, up, ms), strict=None))
    for x, what in ((100, '?123'), (900, 'enter')):
        goes_home(f'4H his swipe from y 1388 over "{what}"', scen(f'4H-his-{x}', swipe_up(x, 1388, 358, 262), strict=None))
    if LAY['B']:
        goes_home('4H his swipe from y 1388 on the ?123 layer', scen('4H-his-B', swipe_up(s.cx, 1388, 358, 262), 'B', strict=None))
    # The same ways, slowly: 120 px take longer than 250 ms.
    for y, up, _ in HIS:
        r = scen(f'4H-slow-{y}', swipe_up(s.cx, y, up, 4 * up), strict=None)
        name = f'4H {up} px up from y {y} in {4 * up} ms (120 px after 480 ms)'
        if y > ZONE[1]:
            goes_home(f'{name}: below the keys there is no time limit', r)
        else:  # how the keys are dealt out over writes is not said: compare the sum. The last 3 px come with the lift: no key
            got = words(r.after_first_keys())
            n, lines = sum(int(w[1:]) for w in got if re.fullmatch(r'U\d+', w)), (up - 3) // Y_STEP if y <= s.b else 0
            check(f'{name}: {"the space bar" if lines else "below the space bar, nothing"}: {lines} lines up',
                  (r.code, n, [w for w in got if w[0] != 'U']) == (0, lines, []), (0, lines, []), (r.code, n, got))


def h4_limits():
    s = sp()
    x = s.cx
    f = lambda tag, y, *ups, at=None: scen('4H-' + tag, up_to(x, y, ups, at), strict=None)
    # The landing.
    for y in (1349, 1350, 1417, 1418):
        r = f(f'land{y}', y, (100, 130, 0))
        (stays if y == 1349 else goes_home)(f'4H landing y {y}, 130 px up after 100 ms', r, *([['U3'] if y <= s.b else []] if y == 1349 else []))
        r = f(f'landslow{y}', y, (400, 130, 0))
        if y == 1418:
            goes_home(f'4H landing y {y}, 130 px up after 400 ms: the usual rule, no time limit', r)
        else:
            stays(f'4H landing y {y}, 130 px up after 400 ms: too slow', r, ['U3'] if y <= s.b else [])
        r = f(f'landshort{y}', y, (100, 80, 0))
        stays(f'4H landing y {y}, 80 px up in 100 ms: {"too short, swallowed" if y == 1418 else "2 lines up, not swallowed, no space"}', r,
              ['U2'] if y <= s.b else [])
    # The way and the time.
    for up in (119, 120):
        r = f(f'up{up}', 1390, (100, up, 0))
        (goes_home if up == 120 else stays)(f'4H {up} px up after 100 ms', r, *([] if up == 120 else [['U3']]))
    for ms in (249, 250, 251):
        for tag, before in (('', []), (', 100 px up before', [(200, 100, 0)])):
            r = f(f'ms{ms}{len(before)}', 1390, *before, (ms, 120, 0))
            (goes_home if ms <= 250 else stays)(f'4H 120 px up after {ms} ms{tag}', r, *([] if ms <= 250 else [['U3']]))
    goes_home('4H 120 px up after 100 ms, the finger goes on for 2 s', f('goon', 1390, (100, 120, 0), (900, 200, 0), (2000, 600, 0)))
    stays('4H 60 px up after 100 ms, 61 px after 251 ms (the Terminal\'s from there on), 300 px after 300 ms',
          f('late', 1390, (100, 60, 0), (251, 61, 0), (300, 300, 0)), ['U1', 'U7'])
    # The slant: 2 to 1.
    for up, dx, home in ((120, 60, 1), (120, -60, 1), (120, 61, 0), (120, -61, 0), (122, 61, 1), (240, 120, 1), (240, 121, 0)):
        r = f(f'slant{up}_{dx}', 1390, (100, up, dx))
        name = f'4H {up} px up and {dx:+d} aside after 100 ms'
        goes_home(name, r) if home else stays(name, r, model((x, 1390), [(x + dx, 1390 - up)], None, 100))
    # First seen at the lift.
    goes_home('4H 120 px up first seen at the lift, after 100 ms', f('lift120', 1390, (100, 120, 0), at=100))
    goes_home('4H 120 px up first seen at the lift, after 250 ms', f('lift250', 1390, (250, 120, 0), at=250))
    stays('4H 120 px up first seen at the lift, after 251 ms (the keys may come or not: not settled)',
          f('lift251', 1390, (251, 120, 0), at=251), [['U3'], []])
    stays('4H 80 px up first seen at the lift, after 100 ms: 2 lines up', f('lift80', 1390, (100, 80, 0), at=100), ['U2'])
    stays('4H 23 px up first seen at the lift: a space', f('lift23', 1390, (100, 23, 0), at=100), ['SPACE'])
    # Not a flick from the start: the finger is the space bar's for good.
    stays('4H 24 px sideways after 40 ms, then 200 px up after 100 ms', f('side', 1390, (40, 0, 24), (100, 200, 24)), ['R1', 'U5'])
    stays('4H 24 px down after 40 ms, then 200 px up after 100 ms', f('down', 1390, (40, -24, 0), (100, 200, 0)), ['U5'])
    stays('4H a cursor slide to the right with drift', f('right', 1390, (40, 5, 30), (80, 12, 60), (120, 20, 100)), ['R1', 'R1', 'R2'])
    stays('4H 36 px up after 60 ms and back to the landing after 120 ms: too quick to see, a space', f('updown', 1390, (60, 36, 0), (120, 0, 0)),
          ['SPACE'])


def h4_bottom_row():
    """Taps, long taps and the pressed look of the bottom row, whose landings are held back from y 1350 on."""
    low = [k for k in LAY['A'] if k.t < 1380 <= k.b]
    enter = next(k for k in low if k.name == 'enter')
    for k, exp in ((sp(), ['20']), (enter, plain_tap(enter.cx, enter.t + 2))):
        check(f'4H (setup) "{k.name}" types one thing', len(exp) == 1, 'one write', exp)
        cases = []
        for y in (k.t, 1349, 1350, 1380, k.b):
            for what, g in (('a tap', [f'tap {k.cx} {y}']), ('landing and lift in one read', [f'down {k.cx} {y}', 'up']),
                            ('held for 1 s', [f'down {k.cx} {y}', 'wait 1000', 'up']),
                            ('held for 1 s with small moves', up_to(k.cx, y, [(100, 3, 2), (260, 5, 1), (600, 2, -3), (950, 0, 0)])),
                            ('23 px aside, up and down', up_to(k.cx, y, [(80, 23, 23), (160, -23, -23)]))):
                cases.append((f'4H "{k.name}", y {y}, {what}: typed once', g, [exp]))
        chain(f'4H-taps-{k.name}', cases)
    lk = LAY['layer_key']
    for y in (lk.t, 1350, lk.b):
        for hold in (60, 1000):
            r = run(f'4H-layer-{y}-{hold}', ['wait 1000', f'down {lk.cx} {y}', f'wait {hold}', 'up', 'wait 500', 'keys', 'wait 100'])
            b = r.key_blocks()
            check(f'4H "?123", y {y}, {hold} ms: the other layer', bool(b) and [q.name for q in b[0]] == [q.name for q in LAY['B']], 'its keys',
                  'others')
    # The pressed look: the same as for a landing above the zone, from the first report later than 250 ms on; gone after the lift.
    top = min(k.t for k in LAY['A'])
    for k in low:
        looks = {}
        for tag, y in (('free', k.t + 2), ('held', 1390)):
            g = ['wait 1000', 'dump before', 'wait 100', f'down {k.cx} {y}', 'wait 260', f'move {k.cx + 2} {y}', 'wait 300', 'dump pressed',
                 'wait 300', 'up', 'wait 600', 'dump after', 'wait 100']
            looks[tag] = run(f'4H-look-{k.name}-{tag}', g)
        a, b = looks['free'], looks['held']
        check(f'4H (setup) "{k.name}" has a pressed look', bool(common.pic_diff(a.dump('pressed'), a.dump('before'), top)), 'another picture', 'the same')
        for d, what in (('pressed', 'held down, after 260 ms'), ('after', 'after the lift')):
            q = common.pic_diff(b.dump(d), a.dump(d), top)
            check(f'4H "{k.name}" landed at y 1390, {what}: looks as when landed above y 1350', not q, 'equal', q or 'equal')


def h4_hidden():
    """Keys hidden: the usual rule from y 1380 on, without a time limit; above it the text's."""
    s = sp()
    for y, ups, home, what in ((1380, [(400, 120, 0)], True, '120 px up after 400 ms'), (1417, [(900, 120, 0)], True, '120 px up after 900 ms'),
                               (1379, [(100, 200, 0)], False, '200 px up after 100 ms'), (1350, [(100, 200, 0)], False, '200 px up after 100 ms'),
                               (1400, [(100, 119, 0)], False, '119 px up after 100 ms')):
        r = run(f'4H-hidden-{y}', ['wait 1000', 'tap %d %d' % HIDE_BTN, 'wait 800', 'keys', 'wait 100'] + up_to(s.cx, y, ups) + ['wait 500', 'keys', 'wait 50'],
                strict=None)
        name = f'4H keys hidden, landing y {y}, {what}'
        if home:
            goes_home(name, r)
        else:
            stays(name, r, [])
            check(f'{name}: the keys stay hidden', r.key_blocks() == [[], []], 'hidden', r.key_blocks())


def h4_two_thumbs():
    """The second landing types the first key, also on the space bar, where a flick goes Home (SPEC-keys 6)."""
    a, l, s = *(next(q for q in LAY['A'] if q.name == n) for n in 'al'), sp()
    spots = {'a': (a.cx, a.cy, '61'), 'l': (l.cx, l.cy, '6c'), 'the space bar at y 1346': (s.cx, s.t + 2, '20'), 'the space bar at y 1400': (s.cx, 1400, '20')}
    cases = []
    for p, q in (('a', 'l'), ('l', 'a'), ('the space bar at y 1400', 'a'), ('a', 'the space bar at y 1400'), ('the space bar at y 1346', 'l')):
        for order in ((0, 1), (1, 0)):
            g = [w for i, n in enumerate((p, q)) for w in (f'slot {i}', 'down %d %d' % spots[n][:2], 'wait 40')]
            g += [w for i in order for w in (f'slot {i}', 'up', 'wait 40')] + ['slot 0', f'tap {a.cx} {a.cy}']
            cases.append((f'4H/7 {p}, 40 ms later {q} before the first lifts, {"first" if order[0] == 0 else "second"} finger up first, then a tap on a', g,
                          [[spots[n][2] for n in (p, q, 'a')]]))
    chain('4H-thumbs', cases)


# ==== K5: holding delete (SPEC-keys 5) ====================================================================================

HOLD, EVERY = 400, 80  # ms: the first delete of a held "del", then one each


def del_of(layer='A'):
    """"del" without the part that lies over another key (on the ?123 layer it covers most of "|")."""
    k = [q for q in LAY[layer] if q.name == 'del']
    if len(k) != 1:
        return None
    k = k[0]
    under = [q.r for q in LAY[layer] if q.name != 'del' and q.t == k.t and q.r >= k.l and q.l < k.l]
    return Key('del', max([k.l] + [q + 1 for q in under]), k.t, k.r, k.b)


def due(ms):
    """The deletes of a finger that stays on the key for ms and lifts: one at the lift before 400 ms, else at 400, 480, ..."""
    return 1 if ms < HOLD else 1 + (ms - HOLD) // EVERY


def hold(ms, *moves, layer='A', lift=True, x=None, y=None):
    """A finger on "del" for ms; moves: (ms after the landing, places...) in one read each, places counted from the key's middle."""
    k = del_of(layer)
    x, y, now = x or k.cx, y or k.cy, 0
    g = [f'down {x} {y}']
    for at, *places in moves:
        g += [f'wait {at - now}'] + [f'move {x + dx} {y + dy}' for dx, dy in places]
        now = at
    return g + [f'wait {ms - now}'] * (ms > now) + ['up'] * lift


def k5_time():
    """400 ms, then every 80 ms, one byte each; nothing more at the lift; below 400 ms one at the lift."""
    for layer in 'AB' if LAY['B'] else 'A':
        k = del_of(layer)
        if not check(f'K5 layer {layer} has one key "del"', k is not None, 'one', [q.name for q in LAY[layer]]):
            continue
        one = plain_tap(k.cx, k.cy, layer)
        check(f'K5 (setup) layer {layer}: a tap on "del" sends one byte', len(one) == 1 and len(one[0]) == 2, 'one byte', one)
        whole = next(q for q in LAY[layer] if q.name == 'del')
        check(f'K5 layer {layer}: a tap on the middle of the "del" that is drawn ({whole.cx},{whole.cy}) deletes', plain_tap(whole.cx, whole.cy, layer) == one,
              one, plain_tap(whole.cx, whole.cy, layer))
        # `keys` lines cut the writes at 390, 410, 470, 490 ... ms.
        g, now = [f'down {k.cx} {k.cy}'], 0
        marks = [HOLD + EVERY * i + d for i in range(5) for d in (-10, 10)]
        for m in marks:
            g += [f'wait {m - now}', 'keys']
            now = m
        r = scen(f'K5-time-{layer}', g + ['up', 'wait 20', 'keys', 'wait 1000', 'keys'], layer)
        exp = [one * (i % 2) for i in range(len(marks))] + [[], []]
        check(f'K5 layer {layer}: one delete within 10 ms of 400, 480, 560, 640 and 720 ms, none at the lift, none later',
              r.segments()[1:1 + len(exp)] == exp, exp, r.segments()[1:1 + len(exp)])
        chain(f'K5-hold-{layer}', [(f'K5 layer {layer}: held for {ms} ms: {due(ms)} delete(s)', hold(ms, layer=layer), [one * due(ms)])
                                   for ms in (0, 60, 300, 395, 405, 475, 485, 555, 565, 1000, 2395, 2405, 10390)], layer)  # the timer may be 2 ms late
        r = scen(f'K5-before-{layer}', [f'down {k.cx} {k.cy}', 'wait 390', 'keys', 'up', 'wait 900'], layer)
        check(f'K5 layer {layer}: lifted after 390 ms: nothing while down, one delete at the lift', r.segments()[1:] == [[], one], [[], one],
              r.segments()[1:])
        r = scen(f'K5-again-{layer}', hold(700, layer=layer) + ['wait 50'] + hold(300, layer=layer) + ['wait 50'] + hold(500, layer=layer), layer)
        n = due(700) + due(300) + due(500)
        check(f'K5 layer {layer}: held for 700, 300 and 500 ms one after the other: each counts from its own landing',
              r.after_first_keys() == one * n, n, len(r.after_first_keys()))


def k5_place():
    """The repeat goes on while the newest place is on the key or less than 24 px outside it."""
    for layer in 'AB' if LAY['B'] else 'A':
        k = del_of(layer)
        one = plain_tap(k.cx, k.cy, layer)
        left, up, down = next(q.l for q in LAY[layer] if q.name == 'del') - k.cx, k.t - k.cy, k.b - k.cy
        cases = []
        add = lambda name, g, *ok: cases.append((f'K5 layer {layer}: ' + name, g, list(ok)))
        for side, at in (('left', lambda d: (left - d, 0)), ('above', lambda d: (0, up - d)), ('below', lambda d: (0, down + d))):
            if k.cy + at(24)[1] >= H:
                continue
            add(f'rolled 23 px out on the {side} side after 200 ms: goes on', hold(1000, (200, at(23)), layer=layer), one * due(1000))
            add(f'rolled 23 px out on the {side} side between 600 and 800 ms: goes on', hold(1000, (600, at(23)), (800, (0, 0)), layer=layer), one * due(1000))
            add(f'24 px out on the {side} side after 600 ms: stops, nothing at the lift', hold(1500, (600, at(24)), layer=layer), one * due(600))
            add(f'24 px out on the {side} side, back on the key after 100 ms: stopped for good', hold(1500, (600, at(24)), (700, (0, 0)), layer=layer), one * due(600))
            add(f'24 px out on the {side} side after 300 ms: no repeat, the key counts as now (one at the lift)', hold(1500, (300, at(24)), layer=layer), one)
            add(f'24 px out on the {side} side after 200 ms and back after 300 ms: no repeat, one at the lift', hold(1500, (200, at(24)), (300, (0, 0)), layer=layer), one)
        add('300 px away and back in one read: goes on or stops (newest of the read, or each report in turn: not settled)', hold(1000, (500, (-300, -300), (0, 0)), layer=layer), one * due(1000), one * due(500))
        add(f'at the right edge of the screen ({W - 1 - k.r} px outside): goes on', hold(1000, (200, (W - 1 - k.cx, 0)), layer=layer), one * due(1000))
        add(f'slid far away over other keys and the text: stops, no other key is typed', hold(1500, (600, (-400, -300)), (900, (-600, -700)), layer=layer), one * due(600))
        for dx, dy in ((0, 0), (k.l - k.cx + 1, up + 21), (k.r - k.cx - 1, down - 1)):
            add(f'landed at ({k.cx + dx},{k.cy + dy}) of the key', hold(900, x=k.cx + dx, y=k.cy + dy), one * due(900))
        # (The top 20 px of a key count for the row above: SPEC-keys 7.)
        # Only a landing on "del" counts; other keys do not repeat.
        whole_l = k.cx + left
        m = next(q for q in reversed(LAY[layer]) if q.b == k.b and len(q.name) == 1 and q.r < whole_l)
        typed = plain_tap(m.cx, m.cy, layer)
        add(f'landed on "{m.name}", slid onto "del" and held there: "{m.name}" once, no delete',
            [f'down {m.cx} {m.cy}', 'wait 100', f'move {k.cx} {k.cy}', 'wait 1500', 'up'], typed)
        chain(f'K5-place-{layer}', cases, layer)
    cases = []
    for name in ('a', '5', 'space', 'enter', 'esc', '←'):
        q = next((q for q in LAY['A'] if q.name == name), None)
        if q:
            y = q.cy if q.b < ZONE[0] else q.t + 2
            cases.append((f'K5 "{name}" held for 2 s: once, at the lift', [f'down {q.cx} {y}', 'wait 2000', 'up'], [plain_tap(q.cx, y)]))
    chain('K5-other', cases)
    k = del_of()
    r = run('K5-hidden', ['wait 1000', 'tap %d %d' % HIDE_BTN, 'wait 500', 'keys', 'wait 100'] + hold(1500, lift=False, y=STRIP + 4) + ['keys', 'up', 'wait 900', 'keys'])
    check('K5 keys hidden, held for 1.5 s where "del" was: no delete (a tap: the keys open at the lift)',
          (r.after_first_keys(), [bool(q) for q in r.key_blocks()]) == ([], [False, False, True]), ([], [False, False, True]),
          (r.after_first_keys(), [bool(q) for q in r.key_blocks()]))


def k5_ctrl():
    """ctrl applies to the first delete only."""
    named = lambda n: next(q for q in LAY['A'] if q.name == n)
    c, a, k = named('ctrl'), named('a'), del_of()
    tap = lambda q: [f'tap {q.cx} {q.cy}', 'wait 200']
    one, ctl = plain_tap(k.cx, k.cy), scen('K5-ctrltap', tap(c) + tap(k)).after_first_keys()
    check('K5 (setup) ctrl and "a" send 01', scen('K5-ctrl-a', tap(c) + tap(a)).after_first_keys() == ['01'], ['01'], 'others')
    for ms in (300, 900):
        got = scen(f'K5-ctrl-{ms}', tap(c) + hold(ms) + ['wait 300'] + tap(a)).after_first_keys()
        exp = ctl + one * (due(ms) - 1) + ['61']
        check(f'K5 ctrl, "del" held for {ms} ms, then "a": ctrl for the first delete only, "a" is a plain a', got == exp, exp, got)
    r = run('K5-ctrl-look', ['wait 1000', 'dump plain', 'wait 100'] + tap(c) + ['dump on', 'wait 100'] + hold(900) + ['wait 600', 'dump after', 'wait 100'])
    d = common.pic_diff(r.dump('after'), r.dump('plain'), min(q.t for q in LAY['A']))
    check('K5 ctrl, then "del" held: afterwards ctrl is off on the screen', not d, 'the keys as at the start', d or 'equal')


def k5_look():
    """The pressed look stays while the finger is down."""
    top = min(q.t for q in LAY['A'])
    for layer in 'AB' if LAY['B'] else 'A':
        k, lk = del_of(layer), LAY['layer_key']
        pre = ['wait 1000'] + ([f'tap {lk.cx} {lk.cy}', 'wait 500'] if layer == 'B' else [])
        g, now = [f'down {k.cx} {k.cy}'], 0
        for ms in (200, 500, 1200, 1900):
            g += [f'wait {ms - now}', f'dump d{ms}']
            now = ms
        r = run(f'K5-look-{layer}', pre + ['dump before', 'wait 100'] + g + ['wait 100', 'up', 'wait 600', 'dump after', 'wait 100'])
        check(f'K5 (setup) layer {layer}: "del" has a pressed look', bool(common.pic_diff(r.dump('d200'), r.dump('before'), top)), 'another picture', 'the same')
        for ms in (500, 1200, 1900):
            d = common.pic_diff(r.dump(f'd{ms}'), r.dump('d200'), top)
            check(f'K5 layer {layer}: after {ms} ms the key looks pressed as after 200 ms', not d, 'equal', d or 'equal')
        d = common.pic_diff(r.dump('after'), r.dump('before'), top)
        check(f'K5 layer {layer}: after the lift it looks as before', not d, 'equal', d or 'equal')


def bar_updates(r):
    """The nonblocking bar refreshes between the first two `keys` lines."""
    out, n = 0, 0
    for l in r.lines:
        n += l == 'keys end'
        out += n == 1 and l == f'refresh top=0 bottom={BAR - 1} left=0 right={W - 1} wf=A2 full=0 wait=0'
    return out


def k5_busy():
    """It never falls behind: what could not be sent in time is dropped; nothing comes after the lift."""
    k = del_of()
    one = plain_tap(k.cx, k.cy)
    # The program prints a lot: 5 lines every 10 ms, through the lift and for a second after it.
    for ms in (390, 700, 1990, 3030):
        noise = lambda n: [q for i in range(n) for q in [f'out line {i} {"y" * (i % 40)} {j}' for j in range(5)] + ['wait 10']]
        g = [f'down {k.cx} {k.cy}'] + noise(ms // 10) + ['up', 'keys'] + noise(100) + ['wait 1000']
        r = scen(f'K5-noise-{ms}', g)
        seg = r.segments()
        n = len(seg[1]) if len(seg) > 1 else -1
        check(f'K5 held for {ms} ms while the program prints 500 lines a second: single deletes, at most {due(ms)}, at least one',
              seg[1] == one * n and 1 <= n <= due(ms), f'1..{due(ms)}', seg[1])
        check(f'K5 ... nothing after the lift, though the program goes on printing', seg[2:] == [[]], [[]], seg[2:])
    # While the keys are open the status refresh must leave the repeat timer free.
    # The one redrawing at ten phases against a hold of 900 ms: before the first delete, among them, across the lift, after it.
    met = 0
    for wait in range(0, 1000, 100):
        r = scen(f'K5-phase-{wait}', [f'wait {wait}', 'battery 33'] + hold(900) + ['keys', 'wait 2000'])
        seg = r.segments()
        n = len(seg[1])
        met += bar_updates(r)
        check(f'K5 held for 900 ms, landing {wait} ms later, the bar redrawn once: single deletes, never more than were due', seg[1] == one * n and
              1 <= n <= due(900), f'1..{due(900)}', seg[1])
        check('K5 ... nothing after the lift', seg[2:] == [[]], [[]], seg[2:])
    check('K5 (setup) in most of these runs the bar was redrawn during the hold', met >= 6, '6 of 10 or more', met)
    g = [f'down {k.cx} {k.cy}', 'wait 500'] + [q for i in range(5) for q in (f'battery {40 + i}', 'wait 1000')] + ['up', 'keys', 'wait 2000']
    r = scen('K5-busy', g)
    seg, busy, n = r.segments(), bar_updates(r), len(r.segments()[1])
    check('K5 (setup) held for 5.5 s, the battery changes every second: the bar is redrawn at least 4 times', busy >= 4, '4 or more', busy)
    check('K5 bar updates do not stall the repeat', seg[1] == one * n and due(5500) - 1 <= n <= due(5500), due(5500), n)
    check('K5 ... and nothing after the lift', seg[2:] == [[]], [[]], seg[2:])


def k5_scrolled():
    """Scrolled back, a held "del" does what a tap on it does, and repeats."""
    k = del_of()
    one, y0 = plain_tap(k.cx, k.cy), text_top() + 100
    back = FILL + ['wait 500', f'down 500 {y0}', 'wait 50', f'move 500 {y0 + 400}', 'wait 50', 'up', 'wait 800', 'dump back', 'wait 100']
    res = {}
    for what, ms in (('tap', 60), ('hold', 1000)):
        res[what] = run(f'K5-back-{what}', ['wait 1000'] + back + ['keys', 'wait 100'] + hold(ms) + ['wait 900', 'dump end', 'wait 100'])
        check(f'K5 scrolled back, "del" held for {ms} ms: {due(ms)} delete(s)', res[what].after_first_keys() == one * due(ms), due(ms),
              res[what].after_first_keys())
    d = common.pic_diff(res['hold'].dump('end'), res['tap'].dump('end'), BAR)
    check('K5 scrolled back: after the hold the screen is as after a tap on "del"', not d, 'equal', d or 'equal')


def k5_taken_away():
    """The repeat stops for good when the shell takes the finger away or the app ends."""
    k = del_of()
    one = plain_tap(k.cx, k.cy)
    others = lambda n: [q for i in range(1, n + 1) for q in (f'slot {i}', f'down {150 * i} {500 + 10 * i}')]
    lifts = [q for i in (0, 1) for q in (f'slot {i}', 'up', 'wait 20')]
    seg = scen('K5-rest', hold(700, lift=False) + others(1) + ['wait 800', 'keys'] + lifts + ['wait 900']).segments()
    check('K5 a second finger rests while "del" is held: ignored, the repeat goes on to the lift', len(seg[1]) in (due(1500) - 1, due(1500)) and seg[2:] == [[]],
          (due(1500), []), (len(seg[1]), seg[2:]))
    r = scen('K5-shot', hold(700, lift=False) + others(1) + ['wait 60', 'slot 0', f'move {k.cx} {k.cy + 61}', 'slot 1', 'move 150 571', 'wait 50', 'keys',
                                                           'wait 1000'] + lifts + ['wait 1500'])
    seg = r.segments()
    check('K5 ... and both go 60 px down for a screenshot: the picture, no delete from there on', len([l for l in r.lines if l.startswith('shot ')]) == 1 and
          seg[2:] == [[]], ('one shot', []), ([l for l in r.lines if l.startswith('shot')], seg[2:]))
    r = run('K5-power', ['wake 5000', 'wait 1000', 'keys', 'wait 100'] + hold(700, lift=False) + ['keys', 'power', 'wait 8000', 'up', 'wait 900'], strict=None)
    check('K5 the power button while "del" is held: no delete after it', r.segments()[1:] == [one * due(700), []], [one * due(700), []], r.segments()[1:])
    # A second finger on the keys' button or pulling a sheet: does the Terminal react to it at all? If so, the repeat stops.
    for tag, what, g in (('keys', 'taps the "Hide keys" button', ['slot 1', 'down %d %d' % HIDE_BTN, 'wait 60', 'up']),
                         ('panel', 'pulls the Control Panel', ['slot 1', 'down 900 0', 'wait 40', 'move 900 120', 'wait 40', 'up'])):
        r = scen(f'K5-second-{tag}', hold(700, lift=False) + g + ['wait 300', 'keys', 'wait 1000', 'keys', 'slot 0', 'up', 'wait 900'])
        seg = r.segments()
        gone = r.key_blocks()[1] == [] if tag == 'keys' else any('top=64 bottom=503' in l for l in r.lines)
        if gone:
            check(f'K5 a second finger {what} while "del" is held: no more deletes', seg[2:] == [[], []], [[], []], seg[2:])
        else:
            check(f'K5 a second finger {what} while "del" is held: the Terminal does not react to it, so the repeat goes on until the lift',
                  len(seg[2]) in (12, 13) and seg[3:] == [[]], '12 or 13 in a second, then none', (len(seg[2]), seg[3:]))
            note(f'K5: a second finger that {what} while "del" is held does nothing: so a repeat cannot meet it here')


END_C = r"""
/* sim-term whose shell ends when the script prints a line "BYE": that read of the pty fails, as it does on Linux. */
#include "fake.h"
static ssize_t my_read(int fd, void *buf, size_t n);
#undef read
#define read my_read
#define main term_main
#include "term.c"
#undef main
#undef read
#define read sim_read
#include "fake.c"
static ssize_t my_read(int fd, void *buf, size_t n) {
    ssize_t r = sim_read(fd, buf, n);
    if (fd == SIM_MASTER && r > 0 && memmem(buf, (size_t)r, "BYE", 3)) { errno = EIO; return -1; }
    return r;
}
"""


def k5_shell_ended():
    """The shell ends: "del" does nothing then (the Terminal waits for enter), so a held one sends nothing either."""
    if KEY_H != 72:
        return
    src = os.path.join(common.APPS, 'build', 'src', 'ui')
    if not os.path.exists(os.path.join(src, 'term.c')):
        note('K5: no apps/build/src/ui/term.c: holding "del" after the shell has ended is not tested')
        return
    sim = open(os.path.join(common.APPS, 'sim', 'sim-term.c')).read()
    c, exe = os.path.join(WORK, 'term-end.c'), os.path.join(WORK, 'term-end')
    open(c, 'w').write(END_C + sim[sim.index('#include "fake.c"') + len('#include "fake.c"'):])
    up = os.path.join(common.ROOT, 'third_party', 'inkwell-1.2.0')
    b = subprocess.run(['cc', '-std=gnu11', '-g', '-O1', '-fsanitize=address,undefined', '-w', f'-DINK_SIM_FONT_DIR="{up}/fonts"', '-Isim/shim', '-Isim', '-I.',
                        '-I../desk', '-Ibuild/src/ui', '-Ibuild/third_party/stb', '-o', exe, c, '-lm'], cwd=common.APPS, capture_output=True, text=True)
    if not check('K5 (setup) a stand-in whose shell can end is built', b.returncode == 0, 'built', b.stderr[-800:]):
        return
    global TERM
    old, TERM = TERM, exe
    try:
        k, a = del_of(), next(q for q in LAY['A'] if q.name == 'a')
        one, enter = plain_tap(k.cx, k.cy), next(q for q in LAY['A'] if q.name == 'enter')
        r = scen('K5-end-tap', ['out BYE', 'wait 500', 'dump end', 'keys', f'tap {k.cx} {k.cy}', 'wait 300', f'tap {a.cx} {a.cy}', 'wait 300'])
        base = scen('K5-end-none', ['wait 500', 'dump end', 'wait 300'])
        check('K5 (setup) the Terminal says that the shell has ended', bool(common.pic_diff(r.dump('end'), base.dump('end'), BAR, border() - 1)), 'a message',
              'the same screen')
        check('K5 (setup) a tap on "del" sends nothing then', r.segments()[2:] == [[]], [[]], r.segments()[2:])
        r = scen('K5-end-hold', ['out BYE', 'wait 500', 'keys'] + hold(1500) + ['wait 900'])
        check('K5 the shell has ended, "del" held for 1.5 s: nothing is sent', r.segments()[2:] == [[]], [[]], r.segments()[2:])
        r = scen('K5-end-while', hold(700, lift=False) + ['out BYE', 'wait 20', 'keys', 'wait 1500', 'keys', 'up', 'wait 500', 'keys',
                                                            f'tap {enter.cx} {enter.t + 2}', 'wait 1500'])
        seg = r.segments()
        check('K5 the shell ends while "del" is held: no more deletes, nothing at the lift, and none for the new shell after enter',
              seg[1][:due(700)] == one * due(700) and len(seg[1]) <= due(700) + 1 and seg[2:4] == [[], []] and not any(w in one for w in seg[4]),
              [one * due(700), [], [], 'no delete'], seg[1:])
    finally:
        TERM = old


# ==== 2: key height (only what the stand-in as built shows) ============================================================

def t2_height():
    letters = [k for k in LAY['A'] if len(k.name) == 1 and k.name.isalpha()]
    if not letters:
        note('2: no single-letter key names: the key height is not checked')
        return
    hs = sorted({k.b - k.t + 1 for k in letters})
    check(f'2 the letter keys are KEY_H = {KEY_H} px high', hs == [KEY_H], [KEY_H], hs)


# ==== 3: SIM_PTY ======================================================================================================

def t3_no_env():
    s = sp()
    r = run('3-no-pty', ['wait 1000', 'keys', 'wait 300', f'tap {s.cx} {s.cy}', 'wait 300', f'down {s.cx} {s.cy}',
                         'wait 50', f'move {s.cx + 48} {s.cy}', 'wait 50', 'up', 'wait 300'], pty=False)
    p = [l for l in r.lines if l.startswith('pty')]
    check('3 without SIM_PTY no pty line is printed', not p, 'none', p)
    check('3 without SIM_PTY `keys` still answers', 'keys end' in r.lines, 'keys end', 'missing')


TESTS = [t3_no_env, t1a_tap, t1a_under, k1_start, k1_counts, k1_direction, k1_drift, k1_back, k1_lift,
         k1_application_mode, k1_random, k4_slide_h, t1d_one_read, t1d_big_batch, t1d_cap, t1e_leave, t1g_drawing,
         t1h_layer, t1h_hidden, t1i_elsewhere, k2_landing, k2_movement, k2_as_button,
         k2_before, k2_drags, k2_from_keys, k2_twice, k2_full_screen, k3_drag, h4_his_swipes, h4_limits, h4_bottom_row, h4_hidden, h4_two_thumbs,
         k5_time, k5_place, k5_ctrl, k5_look, k5_busy, k5_scrolled, k5_taken_away, k5_shell_ended, t2_height]


def main():
    global SHELL_DIR
    part, parts, want = common.take_part(sys.argv[1:])
    missing = [p for p in (TERM, os.path.join(common.SHELL_SRC, 'panel.bit'), os.path.join(common.SHELL_SRC, 'font.json'))
               if not os.path.exists(p)]
    if missing:
        print('missing (build them with apps/build.sh sim, desk/build.sh): ' + ', '.join(missing))
        return 2
    SHELL_DIR = common.shell_copy(WORK, 'shell')
    if not discover():
        check('sim-term answers the `keys` script line (SPEC-space 3; else nothing can be tested)', False, 'keys end', 'none')
        print(f'{CHECKS} checks, {len(FAILS)} failed')
        return 2
    if sp() is None:
        print('no space bar found: the slide tests did not run')
        print(f'{CHECKS} checks, {len(FAILS)} failed')
        return 1
    tests = [t for t in TESTS if not want or any(t.__name__.startswith(w) for w in want)]
    tests = [t for i, t in enumerate(tests) if i % parts == part - 1]
    for t in tests:
        try:
            t()
            k2_flush()
        except Exception as e:  # a crash in one test is a failed check, not the end of the run
            check(f'{t.__name__}: runs without an exception', False, 'no exception', f'{type(e).__name__}: {e}')
    if FAILS:
        common.keep_work(WORK)
        print(f'outputs and dumps kept in {WORK}')
    print(f'{CHECKS} checks, {len(FAILS)} failed')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
