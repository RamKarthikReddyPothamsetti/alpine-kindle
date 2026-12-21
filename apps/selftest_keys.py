#!/usr/bin/env python3
"""Self-tests for apps/SPEC-keys.md (2D space-bar trackpad, DRAG_MIN=24). The checks of the old rule, a swipe that
hides the keys, are gone since that rule was replaced (section 2, 09:40); the taps of the new rule are in tests/test_space.py.
Runs out/sim-term with SIM_PTY=1 against desk/out and checks sections 1 to 3 including both sides of each limit.
Prints failures (if any), then "N checks, M failed"."""
import os
import subprocess
import sys

APPS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(APPS)
TERM = os.path.join(APPS, 'out', 'sim-term')
SHELL_DIR = os.path.join(ROOT, 'desk', 'out')

# Normal cursor sequences (ESC [ A/B/C/D) and application cursor sequences (ESC O A/B/C/D).
U, D, R, L = '1b5b41', '1b5b42', '1b5b43', '1b5b44'
AU, AD, AR, AL = '1b4f41', '1b4f42', '1b4f43', '1b4f44'
SP = '20'

CHECKS = 0
FAILS = 0


def check(name, ok, expected=None, got=None):
    global CHECKS, FAILS
    CHECKS += 1
    if not ok:
        FAILS += 1
        detail = '' if expected is None and got is None else f': expected {expected!r}, got {got!r}'
        print(f'FAIL {name}{detail}', flush=True)
    return bool(ok)


class Key:
    def __init__(self, name, l, t, r, b):
        self.name, self.l, self.t, self.r, self.b = name, l, t, r, b

    @property
    def cx(self):
        return (self.l + self.r) // 2

    @property
    def cy(self):
        return (self.t + self.b) // 2


def run_sim(script_lines, pty=True, cwd=None):
    env = {k: v for k, v in os.environ.items() if k not in ('INK_NO_SHELL', 'INK_SHELL_DIR', 'SIM_TOUCH', 'SIM_PTY')}
    env['INK_SHELL_DIR'] = SHELL_DIR
    if pty:
        env['SIM_PTY'] = '1'
    p = subprocess.run([TERM], input='\n'.join(script_lines) + '\n', env=env, cwd=cwd,
                       capture_output=True, text=True, errors='replace', timeout=30)
    lines = p.stdout.splitlines()
    bad_san = [l for l in p.stderr.splitlines() if 'Sanitizer' in l or 'runtime error' in l]
    if p.returncode != 0 or not lines or lines[-1] != 'end' or bad_san:
        check('sim-term clean exit', False, ('rc=0', 'end', 'no sanitizer'),
              (p.returncode, lines[-1:] if lines else [], bad_san[:2]))
    return lines, p.stderr


def pty_segments(lines):
    segs = [[]]
    for l in lines:
        if l == 'keys end':
            segs.append([])
        elif l.startswith('pty '):
            segs[-1].append(l[4:])
    return segs


def pty_after_first_keys(lines):
    return [w for seg in pty_segments(lines)[1:] for w in seg]


def key_blocks(lines):
    blocks, cur = [], []
    for l in lines:
        if l == 'keys end':
            blocks.append(cur)
            cur = []
        elif l.startswith('key '):
            p = l.split()
            cur.append(Key(' '.join(p[1:-4]), *map(int, p[-4:])))
    return blocks


def find_key(keys, name):
    hits = [k for k in keys if k.name == name]
    return hits[0] if hits else None


def scen(gesture, pre=None):
    script = ['wait 1000'] + (pre or []) + ['keys', 'wait 300'] + gesture + ['wait 400']
    return run_sim(script)


def main():
    if not os.path.exists(TERM):
        print(f'missing {TERM}')
        return 2

    lines, _ = run_sim(['wait 1000', 'keys', 'wait 300'])
    A = key_blocks(lines)[0]
    sp = find_key(A, 'space')
    check('setup: space bar found', sp is not None)
    if sp is None:
        print(f'{CHECKS} checks, {FAILS} failed')
        return 1

    # Find keys across rows: extra-keys row, row 0 (1234567890), row 1 (q), row 2 (a), row 3 (z), ?123.
    k_esc = find_key(A, 'esc')
    k_tab = find_key(A, 'tab')
    k_ctrl = find_key(A, 'ctrl')
    k_up = find_key(A, '\u2191')
    k_dn = find_key(A, '\u2193')
    k_rt = find_key(A, '\u2192')
    k_lt = find_key(A, '\u2190')
    k_4 = find_key(A, '4')
    k_5 = find_key(A, '5')
    k_q = find_key(A, 'q')
    k_a = find_key(A, 'a')
    k_b = find_key(A, 'b')
    k_c = find_key(A, 'c')
    k_z = find_key(A, 'z')
    k_123 = find_key(A, '?123')
    check('setup: all expected keys found', all([k_esc, k_tab, k_ctrl, k_up, k_dn, k_rt, k_lt, k_4, k_5, k_q, k_a, k_b, k_c, k_z, k_123]))

    # Discover ?123 layer keys.
    lines_b, _ = run_sim(['wait 1000', f'tap {k_123.cx} {k_123.cy}', 'wait 400', 'keys', 'wait 300'])
    B = key_blocks(lines_b)[0]
    sp_b = find_key(B, 'space')
    k_bang = find_key(B, '!')
    k_5_b = find_key(B, '5')
    check('setup: ?123 layer keys found', all([sp_b, k_bang, k_5_b]))

    x, y = sp.cx, sp.cy
    # near top edge of space bar so +36 px down stays well on screen; also above y 1350: from there on a quick way up is held
    # back first, as it may be the Home flick (desk/SPEC-1A.md section 4, "Keys open"; its tests are in tests/test_space.py)
    ytop = sp.t + 2

    # =========================================================================
    # SECTION 1: 2D space-bar trackpad
    # =========================================================================

    # 1a. Horizontal threshold: 23 px vs 24 px (both directions)
    for tag, dx, exp in [
        ('h +23 (under limit -> space)', 23, [SP]),
        ('h -23 (under limit -> space)', -23, [SP]),
        ('h +24 (at limit -> R, no space)', 24, [R]),
        ('h -24 (at limit -> L, no space)', -24, [L]),
        ('h +47 (trunc 1 -> R)', 47, [R]),
        ('h +48 (trunc 2 -> R*2)', 48, [R * 2]),
        ('h -47 (trunc -1 -> L)', -47, [L]),
        ('h -48 (trunc -2 -> L*2)', -48, [L * 2]),
    ]:
        out, _ = scen([f'down {x} {y}', 'wait 50', f'move {x + dx} {y}', 'wait 50', 'up'])
        check(f'1 {tag}', pty_after_first_keys(out) == exp, exp, pty_after_first_keys(out))

    # Sent while down, nothing at lift
    out, _ = scen([f'down {x} {y}', 'wait 50', f'move {x + 24} {y}', 'wait 200', 'keys', 'wait 200', 'up'])
    segs = pty_segments(out)
    check('1 h +24 sent while down, nothing at lift', segs[1:] == [[R], []], [[R], []], segs[1:])

    # 1b. Vertical threshold: 35 px vs 36 px (both up and down)
    for tag, sy, dy, exp in [
        ('v -35 up (under limit -> space)', y, -35, [SP]),
        ('v +35 down (under limit -> space)', ytop, 35, [SP]),
        ('v -36 up (at limit -> U, no space)', y, -36, [U]),
        ('v +36 down (at limit -> D, no space)', ytop, 36, [D]),
        ('v -71 up (trunc -1 -> U)', y, -71, [U]),
        ('v -72 up (trunc -2 -> U*2)', y, -72, [U * 2]),
        ('v +71 down (trunc 1 -> D)', ytop, 71, [D]),
        ('v +72 down (trunc 2 -> D*2)', ytop, 72, [D * 2]),
    ]:
        out, _ = scen([f'down {x} {sy}', 'wait 50', f'move {x} {sy + dy}', 'wait 50', 'up'])
        check(f'1 {tag}', pty_after_first_keys(out) == exp, exp, pty_after_first_keys(out))

    # Vertical sent while down, nothing at lift
    out, _ = scen([f'down {x} {ytop}', 'wait 50', f'move {x} {ytop - 36}', 'wait 200', 'keys', 'wait 200', 'up'])
    segs = pty_segments(out)
    check('1 v -36 sent while down, nothing at lift', segs[1:] == [[U], []], [[U], []], segs[1:])

    # Both axes just under limit simultaneously: (+23, -35) -> space
    out, _ = scen([f'down {x} {y}', 'wait 50', f'move {x + 23} {y - 35}', 'wait 50', 'up'])
    check('1 (+23, -35) both under limit -> space', pty_after_first_keys(out) == [SP], [SP], pty_after_first_keys(out))

    # 1c. Slanted moves, exact fractions (nx >= ny), and perpendicular drift forgetting
    for tag, sy, dx, dy, exp in [
        ('slant tie (+24, -36): nx=1==ny=1 -> horiz R', y, 24, -36, [R]),
        ('slant tie (-24, +36): nx=1==ny=1 -> horiz L', ytop, -24, 36, [L]),
        ('slant (+24, -37): nx=1 < ny=37/36 -> vert U', y, 24, -37, [U]),
        ('slant (-24, +37): nx=1 < ny=37/36 -> vert D', ytop, -24, 37, [D]),
        ('slant (+23, -36): |dx|<24 -> vert U', y, 23, -36, [U]),
        ('slant exact frac (+47, -70): 47/24 > 70/36 -> horiz R', y, 47, -70, [R]),
        ('slant exact frac (+47, -71): 47/24 < 71/36 -> vert U', y, 47, -71, [U]),
    ]:
        out, _ = scen([f'down {x} {sy}', 'wait 50', f'move {x + dx} {sy + dy}', 'wait 50', 'up'])
        check(f'1 {tag}', pty_after_first_keys(out) == exp, exp, pty_after_first_keys(out))

    # Repeated slanted horizontal drift must NOT trigger vertical history jumps (ay = y at each h-step)
    out, _ = scen([
        f'down {x} {y}', 'wait 50',
        f'move {x + 24} {y - 20}', 'wait 50',
        f'move {x + 48} {y - 40}', 'wait 50',
        f'move {x + 72} {y - 60}', 'wait 50',
        'up',
    ])
    check('1 slanted horizontal forgets vertical drift (no U)', pty_after_first_keys(out) == [R, R, R],
          [R, R, R], pty_after_first_keys(out))

    # Verify ay really reset to y-20 after (+24, -20): -35 more sends nothing, -36 more sends U
    out, _ = scen([
        f'down {x} {y}', 'wait 50',
        f'move {x + 24} {y - 20}', 'wait 50',
        f'move {x + 24} {y - 55}', 'wait 50',
        f'move {x + 24} {y - 56}', 'wait 50',
        'up',
    ])
    check('1 after (+24,-20), ay=y-20: -35 nothing, -36 sends U', pty_after_first_keys(out) == [R, U],
          [R, U], pty_after_first_keys(out))

    # Repeated slanted vertical drift must NOT trigger horizontal keys (ax = x at each v-step)
    out, _ = scen([
        f'down {x} {ytop}', 'wait 50',
        f'move {x + 15} {ytop - 36}', 'wait 50',
        f'move {x + 30} {ytop - 72}', 'wait 50',
        f'move {x + 45} {ytop - 108}', 'wait 50',
        'up',
    ])
    check('1 slanted vertical forgets horizontal drift (no R)', pty_after_first_keys(out) == [U, U, U],
          [U, U, U], pty_after_first_keys(out))

    # Verify ax really reset to x+15 after (+15, -36): +23 more nothing, +24 more sends R
    out, _ = scen([
        f'down {x} {ytop}', 'wait 50',
        f'move {x + 15} {ytop - 36}', 'wait 50',
        f'move {x + 38} {ytop - 36}', 'wait 50',
        f'move {x + 39} {ytop - 36}', 'wait 50',
        'up',
    ])
    check('1 after (+15,-36), ax=x+15: +23 nothing, +24 sends R', pty_after_first_keys(out) == [U, R],
          [U, R], pty_after_first_keys(out))

    # 1d. Going back needs a full step (and never types a space on return to landing)
    out, _ = scen([
        f'down {x} {y}', 'wait 50',
        f'move {x + 24} {y}', 'wait 50',
        f'move {x + 1} {y}', 'wait 50',   # dx = -23 from ax=x+24 -> nothing
        f'move {x} {y}', 'wait 50',       # dx = -24 from ax=x+24 -> L
        'up',
    ])
    check('1 going back horiz: +24, +1 (nothing), 0 (L), lift (no space)', pty_after_first_keys(out) == [R, L],
          [R, L], pty_after_first_keys(out))

    out, _ = scen([
        f'down {x} {y}', 'wait 50',
        f'move {x + 30} {y}', 'wait 50',  # R, ax=x+24
        f'move {x + 23} {y}', 'wait 50',  # dx=-1 -> nothing (old spec would send L here)
        f'move {x + 1} {y}', 'wait 50',   # dx=-23 -> nothing
        f'move {x} {y}', 'wait 50',       # dx=-24 -> L
        'up',
    ])
    check('1 going back horiz with remainder: +30, +23, +1, 0 -> [R, L]', pty_after_first_keys(out) == [R, L],
          [R, L], pty_after_first_keys(out))

    out, _ = scen([
        f'down {x} {ytop}', 'wait 50',
        f'move {x} {ytop - 36}', 'wait 50',  # U, ay=y-36
        f'move {x} {ytop - 1}', 'wait 50',   # dy=+35 -> nothing
        f'move {x} {ytop}', 'wait 50',       # dy=+36 -> D
        'up',
    ])
    check('1 going back vert: -36, -1 (nothing), 0 (D), lift (no space)', pty_after_first_keys(out) == [U, D],
          [U, D], pty_after_first_keys(out))

    # Multi-step out and back across origin (vertical)
    out, _ = scen([
        f'down {x} {ytop}', 'wait 50',
        f'move {x} {ytop - 72}', 'wait 50',
        f'move {x} {ytop}', 'wait 50',
        'up',
    ])
    check('1 vert out -72 then back to 0 -> [U*2, D*2]', pty_after_first_keys(out) == [U * 2, D * 2],
          [U * 2, D * 2], pty_after_first_keys(out))

    # 1e. One read: newest place only, one write; in-read bounce back to origin never starts slide
    out, _ = scen([
        f'down {x} {y}', 'wait 50',
        f'move {x + 200} {y}', f'move {x + 48} {y}', 'wait 50',
        'up',
    ])
    check('1 one read (+200 then +48) -> single write R*2', pty_after_first_keys(out) == [R * 2],
          [R * 2], pty_after_first_keys(out))

    out, _ = scen([
        f'down {x} {y}', 'wait 50',
        f'move {x + 120} {y - 120}', f'move {x} {y}', 'wait 50',
        'up',
    ])
    check('1 one read out-and-back to origin -> space at lift', pty_after_first_keys(out) == [SP],
          [SP], pty_after_first_keys(out))

    # 1f. Application cursor mode via "out" of ESC [ ? 1 h (and reset via ESC [ ? 1 l)
    out, _ = scen([
        f'down {x} {ytop}', 'wait 50',
        f'move {x + 24} {ytop}', 'wait 50',
        f'move {x} {ytop}', 'wait 50',
        f'move {x} {ytop - 36}', 'wait 50',
        f'move {x} {ytop}', 'wait 50',
        'up',
    ], pre=['out \x1b[?1h', 'wait 200'])
    check('1 app mode (ESC[?1h): R/L/U/D send ESC O C/D/A/B', pty_after_first_keys(out) == [AR, AL, AU, AD],
          [AR, AL, AU, AD], pty_after_first_keys(out))

    # Cross-check against Terminal's own arrow keys in app mode
    out, _ = scen([
        f'tap {k_rt.cx} {k_rt.cy}', 'wait 100',
        f'tap {k_lt.cx} {k_lt.cy}', 'wait 100',
        f'tap {k_up.cx} {k_up.cy}', 'wait 100',
        f'tap {k_dn.cx} {k_dn.cy}', 'wait 100',
    ], pre=['out \x1b[?1h', 'wait 200'])
    check('1 app mode: Terminal own arrow keys match ESC O C/D/A/B', pty_after_first_keys(out) == [AR, AL, AU, AD],
          [AR, AL, AU, AD], pty_after_first_keys(out))

    # Leave app mode via ESC [ ? 1 l -> back to ESC [ C/D/A/B
    out, _ = scen([
        f'down {x} {y}', 'wait 50',
        f'move {x + 24} {y}', 'wait 50',
        f'move {x + 24} {y - 36}', 'wait 50',
        'up',
    ], pre=['out \x1b[?1h', 'wait 100', 'out \x1b[?1l', 'wait 200'])
    check('1 exit app mode (ESC[?1l): back to ESC [ C/A', pty_after_first_keys(out) == [R, U],
          [R, U], pty_after_first_keys(out))

    # 1g. 70-step jump cut to 64, anchor still moves by all 70
    out, _ = scen([
        f'down {x} {y}', 'wait 50',
        f'move {x + 70 * 24} {y}', 'wait 50',   # 70 right -> 64 sent, anchor at x+70*24
        f'move {x + 71 * 24} {y}', 'wait 50',   # +1 more -> 1 R (not 7!)
        f'move {x + 70 * 24} {y}', 'wait 50',   # -1 back -> 1 L
        'up',
    ])
    check('1 70-step jump right cut to 64, anchor moved by 70', pty_after_first_keys(out) == [R * 64, R, L],
          ['R*64', 'R', 'L'], [len(w) // 6 for w in pty_after_first_keys(out)])

    out, _ = scen([
        f'down {x} {y}', 'wait 50',
        f'move {x - 70 * 24} {y}', 'wait 50',   # 70 left -> 64 sent, anchor at x-70*24
        f'move {x - 71 * 24} {y}', 'wait 50',   # -1 more -> 1 L
        'up',
    ])
    check('1 70-step jump left cut to 64, anchor moved by 70', pty_after_first_keys(out) == [L * 64, L],
          ['L*64', 'L'], pty_after_first_keys(out))

    out, _ = scen([
        f'down {x} {ytop}', 'wait 50',
        f'move {x} {ytop + 70 * 36}', 'wait 50',  # 70 down -> 64 sent, anchor at ytop+70*36
        f'move {x} {ytop + 71 * 36}', 'wait 50',  # +1 more -> 1 D
        'up',
    ])
    check('1 70-step jump down cut to 64, anchor moved by 70', pty_after_first_keys(out) == [D * 64, D],
          ['D*64', 'D'], pty_after_first_keys(out))

    # 1h. ?123 layer: 2D slide works too
    out, _ = scen([
        f'down {sp_b.cx} {sp_b.cy}', 'wait 50',
        f'move {sp_b.cx + 24} {sp_b.cy}', 'wait 50',
        f'move {sp_b.cx + 24} {sp_b.cy - 36}', 'wait 50',
        'up',
    ], pre=[f'tap {k_123.cx} {k_123.cy}', 'wait 400'])
    check('1 ?123 layer: 2D slide R then U, no space', pty_after_first_keys(out) == [R, U],
          [R, U], pty_after_first_keys(out))

    # =========================================================================
    # SECTION 2: No swipe hides the keys (checks left from the old swipe rule that still hold)
    # =========================================================================

    # 2a. Extra-keys row: 99 px stays open and types key
    out, _ = scen([
        f'down {k_esc.cx} {k_esc.cy}', 'wait 50',
        f'move {k_esc.cx} {k_esc.cy + 99}', 'wait 100',
        'up', 'wait 200', 'keys',
    ])
    bl = key_blocks(out)
    check('2 extra key (esc) down 99 px: keys stay open and esc typed',
          len(bl) == 2 and len(bl[1]) > 0 and pty_after_first_keys(out) == ['1b'],
          ('keys open', ['1b']), (len(bl[1]) if len(bl) > 1 else None, pty_after_first_keys(out)))

    # Gap between two extra keys (esc and tab)
    gx_extra = (k_esc.r + k_tab.l) // 2
    out, _ = scen([
        f'down {gx_extra} {k_esc.cy}', 'wait 50',
        f'move {gx_extra} {k_esc.cy + 99}', 'wait 100', 'up', 'wait 200', 'keys',
    ])
    check('2 gap between extra keys down 99 px: keys stay open', len(key_blocks(out)[1]) > 0)

    # 2b. First keyboard row (number row 1234567890): 99 px
    out, _ = scen([
        f'down {k_5.cx} {k_5.cy}', 'wait 50',
        f'move {k_5.cx} {k_5.cy + 99}', 'wait 100', 'up', 'wait 200', 'keys',
    ])
    check('2 first row (5) down 99 px: stays open and types 5',
          len(key_blocks(out)[1]) > 0 and pty_after_first_keys(out) == ['35'],
          ('open', ['35']), (len(key_blocks(out)[1]), pty_after_first_keys(out)))

    # The first place of row 1 that is its own: 20 px higher belongs to the numbers (SPEC-keys 7)
    out, _ = scen([
        f'down {k_q.cx} {k_q.t + 21}', 'wait 50',
        f'move {k_q.cx} {k_q.t + 121}', 'wait 200', 'up', 'wait 200', 'keys',
    ])
    check('2 row 1 from 21 px under its top down 100 px: stays open, types q',
          len(key_blocks(out)[1]) > 0 and pty_after_first_keys(out) == ['71'])

    # 2c. Slanted and upward
    for tag, dx, dy, should_hide in [
        ('cone dy=100 dx=+51 -> stay open, type 5', 51, 100, False),
        ('cone dy=100 dx=-51 -> stay open, type 5', -51, 100, False),
        ('cone dy=120 dx=+61 -> stay open, type 5', 61, 120, False),
        ('upward dy=-100 dx=0 -> stay open, type 5', 0, -100, False),
    ]:
        out, _ = scen([
            f'down {k_5.cx} {k_5.cy}', 'wait 50',
            f'move {k_5.cx + dx} {k_5.cy + dy}', 'wait 200',
            'up', 'wait 200', 'keys',
        ])
        hidden = key_blocks(out)[1] == []
        pty = pty_after_first_keys(out)
        exp_pty = [] if should_hide else ['35']
        check(f'2 {tag}', hidden == should_hide and pty == exp_pty, (should_hide, exp_pty), (hidden, pty))

    # In-read bounce: down 120 then back to +40 in ONE read -> newest place is +40 -> does not hide, types 5
    out, _ = scen([
        f'down {k_5.cx} {k_5.cy}', 'wait 50',
        f'move {k_5.cx} {k_5.cy + 120}', f'move {k_5.cx} {k_5.cy + 40}', 'wait 100',
        'up', 'wait 200', 'keys',
    ])
    check('2 in-read bounce (+120 then +40): stays open and types 5',
          len(key_blocks(out)[1]) > 0 and pty_after_first_keys(out) == ['35'])

    # 2d. Rows below first row and space bar NEVER hide the keys
    for tag, k, dy, exp_hex, pre in [
        ('row 1 (q) down 200 px -> stays open, types q', k_q, 200, ['71'], None),
        ('row 1 ?123 (!) down 200 px -> stays open, types !', k_bang, 200, ['21'], [f'tap {k_123.cx} {k_123.cy}', 'wait 400']),
        ('row 2 (a) down 200 px -> stays open, types a', k_a, 200, ['61'], None),
        ('row 3 (z) down 150 px -> stays open, types z', k_z, 150, ['7a'], None),
    ]:
        out, _ = scen([
            f'down {k.cx} {k.cy}', 'wait 50',
            f'move {k.cx} {k.cy + dy}', 'wait 200',
            'up', 'wait 200', 'keys',
        ], pre=pre)
        check(f'2 {tag}', len(key_blocks(out)[1]) > 0 and pty_after_first_keys(out) == exp_hex,
              ('open', exp_hex), (len(key_blocks(out)[1]), pty_after_first_keys(out)))

    # Space bar swiped down 108 px: stays open, sends D*3
    out, _ = scen([
        f'down {x} {ytop}', 'wait 50',
        f'move {x} {ytop + 108}', 'wait 200',
        'up', 'wait 200', 'keys',
    ])
    check('2 space bar down 108 px -> stays open, sends D*3',
          len(key_blocks(out)[1]) > 0 and pty_after_first_keys(out) == [D * 3],
          ('open', [D * 3]), (len(key_blocks(out)[1]), pty_after_first_keys(out)))

    # 2f. Keys hidden with the Hide keys button while typing
    out, _ = scen([
        f'tap {k_a.cx} {k_a.cy}', 'wait 100',
        'tap 900 95', 'wait 300', 'keys', 'wait 100',
        f'down {x} {y}', 'wait 50', f'move {x} {y - 72}', 'wait 100', 'up', 'wait 200', 'keys', 'wait 100',
        f'tap {k_b.cx} {k_b.cy}', 'wait 300', 'keys', 'wait 100',
        f'tap {k_c.cx} {k_c.cy}',
    ])
    bl = key_blocks(out)
    check('2 keys hidden while typing (button): a sent; vert drag ignored; tap old b reopens without typing b; c sent',
          len(bl) == 4 and bl[1] == [] and bl[2] == [] and len(bl[3]) > 0 and pty_after_first_keys(out) == ['61', '63'],
          (['[]', '[]', 'open'], ['61', '63']),
          ([len(b) for b in bl[1:]], pty_after_first_keys(out)))

    # =========================================================================
    # SECTION 3: Terminal's drag size (DRAG_MIN = 24, was 30)
    # =========================================================================
    # With keys hidden, a tap at the bottom reopens keys (section 2); a drag (>= 24 px) does NOT reopen them.
    hide_pre = ['tap 900 95', 'wait 400']
    tx, ty, low = 500, 600, 1320  # low: in the bottom strip of section 2
    for tag, moves, should_reopen in [
        ('drag +23 x -> tap, reopens keys', [(23, 0)], True),
        ('drag -23 x -> tap, reopens keys', [(-23, 0)], True),
        ('drag +23 y -> tap, reopens keys', [(0, 23)], True),
        ('drag -23 y -> tap, reopens keys', [(0, -23)], True),
        ('drag +24 x -> drag, stays hidden', [(24, 0)], False),
        ('drag -24 x -> drag, stays hidden', [(-24, 0)], False),
        ('drag +24 y -> drag, stays hidden', [(0, 24)], False),
        ('drag -24 y -> drag, stays hidden', [(0, -24)], False),
        ('drag +23 then back to 0 -> tap, reopens keys', [(23, 0), (0, 0)], True),
        ('drag +24 then back to 0 -> drag, stays hidden', [(24, 0), (0, 0)], False),
    ]:
        g = [f'down {tx} {low}', 'wait 50']
        for mdx, mdy in moves:
            g += [f'move {tx + mdx} {low + mdy}', 'wait 50']
        g += ['up', 'wait 300', 'keys']
        out, _ = scen(g, pre=hide_pre)
        reopened = len(key_blocks(out)[1]) > 0
        check(f'3 {tag}', reopened == should_reopen, should_reopen, reopened)

    # Scrollback drag works cleanly with DRAG_MIN=24 (output 40 lines, drag down 100 px)
    out_lines = [f'out line {i}' for i in range(40)]
    out, _ = scen([
        f'down {tx} {ty}', 'wait 50',
        f'move {tx} {ty + 100}', 'wait 300',
        'up', 'wait 300',
    ], pre=out_lines + ['wait 400'])
    check('3 scrollback drag produces A2 redraw and clean exit',
          any('wf=A2' in l for l in out))

    print(f'{CHECKS} checks, {FAILS} failed')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
