#!/usr/bin/env python3
"""Tests for apps/SPEC.md (the top bar and the Control Panel inside Inkwell's apps), written from the contract only.

They run the Mac stand-ins apps/out/sim-probe and apps/out/sim-term (built by `apps/build.sh sim`) with a script on
stdin, and check the output lines and the screen dumps. The bar and the panel are checked by the rules of desk/SPEC-house.md nos. 7 and 8 (which rows and columns change,
what stays equal, "Sure?" makes the button mostly black, Home leaves the time out of its bar), never by a picture
drawn by Chrome. Dumps go to a temporary folder of this run, which is kept when a check fails.

    python3 apps/tests/test_shell.py              all tests
    python3 apps/tests/test_shell.py t5 t6_sure   only the tests whose name starts with one of these words

Prints for each failed check its name, what was expected, what came and the command that repeats the run, then
"N checks, M failed".
Exit code: 0 all passed, 1 some failed, 2 the stand-ins (or desk/out's shell files) are missing.
Section numbers in check names are those of apps/SPEC.md; "v3 N" = section N of desk/SPEC-v3.md, which moved the
Control Panel zone's left limit to x 715 (SPLIT) and made the rest of the band the Glance zone. These runs use a copy of
desk/out WITHOUT glance.bit, so the Glance zone does not exist here (v3 1, last point): the Glance sheet itself is
tested in test_glance.py. desk/SPEC-1A.md (20 Dec 2026) wins over both: a tap on the bar now means something (so the
swallowed bar taps here stand at x >= 160 and more than 400 ms apart) and the greyed Dark mode cell is the Screenshot
button (so it is not tapped in passing any more). What is new in SPEC-1A is tested in test_gestures.py.
desk/SPEC-shell2.md (21 Dec 2026) wins over all of them: in an app there is no bar any more, rows 0..39 of an inset page
stay blank whatever changes, and on the open keys nothing is held back (t5_keys_...).
Standard library only.
"""
import os
import shutil
import subprocess
import sys

import common
from common import PROBE, TERM

SRC_SHELL_DIR = common.SHELL_SRC
WORK = common.work_dir('shell')
SHELL_DIR = None  # main() makes a copy of desk/out without glance.bit (desk/SPEC-v3.md 2) here

W, H, BAR = 1072, 1448, 40
SPLIT = 715  # desk/SPEC-v3.md 1: the Control Panel zone is x >= SPLIT
RUN_TIMEOUT = 300  # s of real time per stand-in run

# ---- checks ----------------------------------------------------------------------------------------------------

CHECKS = 0
FAILS = []
LAST = ''  # the command that repeats the newest stand-in run


def check(name, ok, expected=None, got=None):
    global CHECKS
    CHECKS += 1
    if not ok:
        msg = name if expected is None and got is None else f'{name}: expected {expected}; got {got}'
        FAILS.append(msg)
        print('FAIL ' + msg + (f'\n     repeat: {LAST}' if LAST else ''), flush=True)
    return bool(ok)


# ---- stand-in runs ---------------------------------------------------------------------------------------------

def parse_refresh(line):
    p = line.split()
    if not p or p[0] != 'refresh':
        return None
    d = {'line': line}
    for kv in p[1:]:
        k, _, v = kv.partition('=')
        try:
            d[k] = v if k == 'wf' else int(v)
        except ValueError:
            d[k] = v
    return d


class Run:
    def __init__(self, tag, lines, err, code, dumps):
        self.tag, self.lines, self.err, self.code, self._dumps = tag, lines, err, code, dumps
        self._loaded = {}

    def refreshes(self):
        return [d for d in (parse_refresh(l) for l in self.lines) if d]

    def app(self):
        return [l for l in self.lines if l.startswith('app ')]

    def events(self):  # every line that is not a refresh, without the final "end"
        return [l for l in self.lines if not l.startswith('refresh ') and l != 'end']

    def starting(self, word):
        return [l for l in self.lines if l.startswith(word)]

    def dump(self, name):
        if name not in self._loaded:
            path = self._dumps.get(name)
            d = common.load_pgm(path)
            if d is not None and (d.w, d.h) != (W, H):
                check(f'9 dump {self.tag}/{name} is {W} x {H}', False, f'{W} x {H}', f'{d.w} x {d.h}')
                d = None
            self._loaded[name] = d
        return self._loaded[name]


def run(tag, prog, script, args=(), env=None, shell=True):
    """Runs a stand-in. script: list of lines; `dump NAME` lines get a file in WORK. env: extra variables.
    shell=False leaves INK_SHELL_DIR unset."""
    global LAST
    dumps, lines = {}, []
    for line in script:
        p = line.split()
        if p and p[0] == 'dump':
            fname = f'{tag}-{p[1]}.pgm'
            path = os.path.join(WORK, fname)
            dumps[p[1]] = path
            line = f'dump {fname}'
        lines.append(line)
    e = {k: v for k, v in os.environ.items() if k not in ('INK_NO_SHELL', 'INK_SHELL_DIR', 'SIM_TOUCH')}
    if shell:
        e['INK_SHELL_DIR'] = SHELL_DIR
    e['INK_SHOT_DIR'] = os.path.join(WORK, 'shots')  # SPEC-1A 7: never /mnt/us on the Mac
    e.update(env or {})
    LAST = common.repro(prog, args, lines, e, WORK)
    try:
        p = subprocess.run([prog, *args], input='\n'.join(lines) + '\n', env=e, cwd=WORK, capture_output=True,
                           text=True, errors='replace', timeout=RUN_TIMEOUT)
        out, err, code = p.stdout, p.stderr, p.returncode
    except subprocess.TimeoutExpired as x:
        out = x.stdout.decode(errors='replace') if isinstance(x.stdout, bytes) else (x.stdout or '')
        err, code = 'TIMEOUT', None
        check(f'9 {tag}: the stand-in ends', False, f'end within {RUN_TIMEOUT} s', 'still running (killed)')
    with open(os.path.join(WORK, f'{tag}.out'), 'w') as f:  # kept for reading after a failure
        f.write(out + '\n---- stderr ----\n' + err)
    return Run(tag, out.splitlines(), err, code, dumps)


def std_end(r, exited=False):
    """Section 9: `end` and exit 0 at the end of the script; section 10: no sanitizer report."""
    bad = [l for l in r.err.splitlines() if 'Sanitizer' in l or 'runtime error' in l]
    check(f'10 {r.tag}: no sanitizer report on stderr', not bad, 'none', bad[:2])
    if not exited:
        last = r.lines[-1] if r.lines else None
        check(f'9 {r.tag}: last output line is "end"', last == 'end', 'end', last)
        check(f'9 {r.tag}: exit code 0', r.code == 0, 0, r.code)


# ---- refresh patterns (real px, both ends included) -------------------------------------------------------------

def rows(top, bottom, wf, wait=None, full=None):
    d = dict(top=top, bottom=bottom, left=0, right=W - 1, wf=wf)
    if wait is not None:
        d['wait'] = wait
    if full is not None:
        d['full'] = full
    return d


BAR_START = rows(0, 39, 'A2', wait=0)            # 3: in fb_open, not waited
BAR_UP = rows(0, 39, 'A2', wait=1)               # 3: sh_tick's update, waited
PAGE = rows(40, H - 1, 'GC16', wait=0, full=1)   # 2: the probe's flip_flash; 6: the close after an app refresh
FLASH = rows(0, H - 1, 'GC16', wait=1, full=1)   # 6 Clean screen, 7 sleep flashes
OPEN = rows(64, 503, 'A2', wait=1)               # 6: panel opens (full not specified)
SLIDER = rows(102, 247, 'A2', wait=1)
SWITCH = rows(250, 363, 'A2', wait=1)
BUTTONS = rows(366, 495, 'A2', wait=1)
CLOSE_SMALL = rows(64, 503, 'GC16', wait=0, full=1)
TICK = dict(rows(240, 279, 'A2', wait=0, full=0))  # 9: probe ticker, app rows 200..239


def match(d, pat):
    return d is not None and all(d.get(k) == v for k, v in pat.items())


def show(d):
    return d['line'] if isinstance(d, dict) and 'line' in d else d


def square(x, y):  # 9: the probe's tap square for app x, y, clipped as upstream, in real px
    x0, y0, x1, y1 = max(x - 10, 0), max(y - 10, 0), min(x + 9, W - 1), min(y + 9, H - BAR - 1)
    return dict(left=x0, right=x1, top=y0 + BAR, bottom=y1 + BAR, wf='A2', full=0, wait=0)


def light_for_level(level):  # 6: round((level / 10)^2 * 4095), halves up
    return int((level / 10) ** 2 * 4095 + 0.5)


# ---- screen comparisons -----------------------------------------------------------------------------------------

PAGE_ROWS = [bytes(((x // 8 + k) % 16) * 17 for x in range(W)) for k in range(16)]
BW = common.BW  # grey -> 1 = black


def page_row(app_y):  # 9: the probe's page: app dot (x, y) has grey ((x / 8 + y / 8) % 16) * 17
    return PAGE_ROWS[(app_y // 8) % 16]


def _report(name, diff, first, what):
    if diff == 0:
        return check(name, True)
    x, y, got, exp = first
    return check(name, False, what, f'{diff} dots differ, first at x={x} y={y} (got {got}, expected {exp})')


def cmp_page(name, dump, y0, y1, offset=BAR, holes=()):
    """Real rows y0..y1 equal the probe's page at app row (y - offset), grey for grey, except inside holes
    (x0, y0, x1, y1), which are checked elsewhere."""
    if dump is None:
        return check(name, False, 'a dump', 'no dump file')
    diff, first = 0, None
    for y in range(y0, y1 + 1):
        exp, got = page_row(y - offset), dump.row(y)
        if got == exp:
            continue
        exp = bytearray(exp)
        for (hx0, hy0, hx1, hy1) in holes:
            if hy0 <= y <= hy1:
                exp[hx0:hx1 + 1] = got[hx0:hx1 + 1]
        if got == bytes(exp):
            continue
        for x in range(W):
            if got[x] != exp[x]:
                diff += 1
                first = first or (x, y, got[x], exp[x])
    return _report(name, diff, first, "the probe's page")


def cmp_fill(name, dump, x0, y0, x1, y1, value):
    if dump is None:
        return check(name, False, 'a dump', 'no dump file')
    diff, first = 0, None
    for y in range(y0, y1 + 1):
        seg = dump.row(y)[x0:x1 + 1]
        for i, v in enumerate(seg):
            if v != value:
                diff += 1
                first = first or (x0 + i, y, v, value)
    return _report(name, diff, first, f'all {value}')


def cmp_dumps(name, a, b, y0, y1, equal=True):
    if a is None or b is None:
        return check(name, False, 'two dumps', 'a dump is missing')
    diff, first = 0, None
    for y in range(y0, y1 + 1):
        ra, rb = a.row(y), b.row(y)
        if ra == rb:
            continue
        for x in range(W):
            if ra[x] != rb[x]:
                diff += 1
                first = first or (x, y, rb[x], ra[x])
    if equal:
        return _report(name, diff, first, 'the earlier dump')
    return check(name, diff > 0, 'some dots changed', 'no change')


DARK_HOLE = (288, 272, 527, 332)  # the Dark switch's hit box, unchanged by SPEC-house 8
DARK_BOX = (304, 284, 390, 328)  # the Dark toggle drawn by hand


def dark_box_state(dump):
    """'off' (empty square), 'on' (a cross inside) or what is wrong, for a dump of the open panel in light."""
    x0, y0, x1, y1 = DARK_BOX
    black = lambda x, y: dump.row(y)[x] < 128
    frame = all(black(x, y) for x in range(x0, x1 + 1) for y in (y0, y0 + 1, y1 - 1, y1)) and \
        all(black(x, y) for y in range(y0, y1 + 1) for x in (x0, x0 + 1, x1 - 1, x1))
    if not frame:
        return 'no frame'
    inside = sum(1 for y in range(y0 + 4, y1 - 3) for x in range(x0 + 4, x1 - 3) if black(x, y))
    return 'off' if inside == 0 else 'on' if inside > 100 else f'{inside} dots inside'


def check_margin(name, dump):
    """SPEC-shell2 1: in an app no bar, ever: the 40 rows above an inset page are white."""
    dots = None if dump is None else sum(v != 255 for y in range(BAR) for v in dump.row(y))
    return check(name, dots == 0, 'rows 0..39 white', 'no dump' if dump is None else f'{dots} other dots')

def region_equal(a, b, x0, x1, y0, y1):
    if a is None or b is None: return False
    return all(a.row(y)[x0:x1 + 1] == b.row(y)[x0:x1 + 1] for y in range(y0, y1 + 1))

def same_outside(a, b, y0, y1, x0=24, x1=1047):
    """All dots equal except the rectangle x0..x1, y0..y1."""
    if a is None or b is None: return False
    for y in range(H):
        ra, rb = a.row(y), b.row(y)
        if y0 <= y <= y1:
            if ra[:x0] != rb[:x0] or ra[x1 + 1:] != rb[x1 + 1:]: return False
        elif ra != rb: return False
    return True

def black_frac(dump, x0, y0, x1, y1):
    if dump is None: return 0.0
    n = sum(1 for y in range(y0, y1 + 1) for x in range(x0, x1 + 1) if dump.row(y)[x] < 128)
    return n / ((x1 - x0 + 1) * (y1 - y0 + 1))

def cmp_panel(name, dump, level=0, wifi=0, armed=0, skip_slider=False):
    """SPEC-house 8 and apps/SPEC.md 6: the panel covers rows 64..503, leaves columns 0..23 and 1048..1071 and
    rows outside its window as the probe's page has them; it is a drawn black-and-white picture."""
    if dump is None:
        return check(name, False, 'a dump', 'no dump file')
    diff, first = 0, None
    def bad(x, y, got, exp):
        nonlocal diff, first
        diff += 1
        first = first or (x, y, got, exp)
    for y in list(range(BAR, 64)) + list(range(504, H)):
        exp, got = page_row(y - BAR), dump.row(y)
        if got != exp:
            for x in range(W):
                if got[x] != exp[x]: bad(x, y, got[x], exp[x])
    for y in range(64, 504):
        exp, got = page_row(y - BAR), dump.row(y)
        for x in list(range(0, 24)) + list(range(1048, W)):
            if got[x] != exp[x]: bad(x, y, got[x], exp[x])
    black = sum(1 for y in range(64, 504) for x in range(24, 1048) if dump.row(y)[x] < 128)
    white = sum(dump.row(y)[24:1048].count(255) for y in range(64, 504))
    ok = diff == 0 and black > 1000 and white > 1000
    return check(name, ok, 'page outside the panel window and margins, drawn panel inside',
                 f'{diff} dots differ from the page, first {first}, black {black}, white {white}')

def cmp_panel_against(name, dump, base):
    """The panel over an app's own page: everything outside rows 64..503 x 24..1047 equals base; inside is drawn."""
    if dump is None or base is None:
        return check(name, False, 'two dumps', 'a dump is missing')
    diff, first = 0, None
    for y in range(H):
        ra, rb = dump.row(y), base.row(y)
        if 64 <= y <= 503:
            if ra[:24] != rb[:24] or ra[1048:] != rb[1048:]: diff += 1; first = first or (y, 'margins')
        elif ra != rb:
            diff += 1; first = first or (y, 'row')
    black = sum(1 for y in range(64, 504) for x in range(24, 1048) if dump.row(y)[x] < 128)
    white = sum(dump.row(y)[24:1048].count(255) for y in range(64, 504))
    ok = diff == 0 and black > 1000 and white > 1000
    return check(name, ok, 'unchanged outside the panel window, drawn panel inside', f'diff {diff} first {first}, black {black}, white {white}')

# ---- scripts used often -----------------------------------------------------------------------------------------

# Opens the panel: a landing in the zone (real 800, 0), 100 px down to y 100 (above the slider band, so that this
# finger cannot be taken for a slider move), lift.
OPEN_SCRIPT = ['down 800 0', 'wait 20', 'move 800 100', 'wait 20', 'up', 'wait 300']
CLOSE_TAP = 'tap 500 1000'  # real y >= 504: closes (shell.h ctl_action_at)
PROBE_TAP = ['wait 300', 'tap 500 700', 'wait 300']
PROBE_TAP_APP = ['app down 500 660', 'app tap 500 660 500 660']
DEFAULT_LEVEL = 9  # light 3238: round(10 * sqrt(3238 / 4095)) = 9


def idx(lst, pred, start=0):
    for i in range(start, len(lst)):
        if pred(lst[i]):
            return i
    return -1


# ==== section 2: the app's area ====================================================================================

def t2_page():
    r = run('t2-page', PROBE, ['dump p0', 'wait 200', 'tap 500 700', 'wait 200', 'dump p1'])
    std_end(r)
    p0, p1 = r.dump('p0'), r.dump('p1')
    cmp_page('2 page lands 40 rows down (real rows 40..1447 = page at app y = real y - 40)', p0, BAR, H - 1)
    check_margin('shell2 1: rows 0..39 are blank', p0)
    rf = r.refreshes()
    check('3 start-up bar refresh is the first refresh: rows 0..39, A2, not waited',
          rf and match(rf[0], BAR_START), BAR_START, show(rf[0]) if rf else None)
    full = [d for d in rf if d.get('full') == 1]
    check('2 first full refresh covers real rows 40..1447 (GC16, not waited)',
          full and match(full[0], PAGE), PAGE, show(full[0]) if full else None)
    check('2 tap gives app coordinates (real y - 40)', r.app() == PROBE_TAP_APP, PROBE_TAP_APP, r.app())
    sq = square(500, 660)
    check('2 tap square refresh at real y + 40 (rows 690..709)', any(match(d, sq) for d in rf), sq,
          [show(d) for d in rf])
    cmp_fill('2 tap square is black at real rows 690..709', p1, 490, 690, 509, 709, 0)
    cmp_page('2 the rest of the page is unchanged after the tap', p1, BAR, H - 1, holes=[(490, 690, 509, 709)])
    cmp_dumps('3 bar rows unchanged after the tap', p1, p0, 0, BAR - 1)
    ev = r.events()
    check('5 upstream tap: down, touchfile in real px at the lift, tap', ev ==
          ['app down 500 660', 'touchfile 500 700', 'app tap 500 660 500 660'],
          ['app down 500 660', 'touchfile 500 700', 'app tap 500 660 500 660'], ev)


def t2_fallback():
    # Without the shell: upstream, whole screen, no bar, no panel.
    script = ['dump f0', 'tap 300 500', 'wait 200', 'tap 100 20', 'wait 200',
              'down 800 20', 'wait 20', 'move 800 300', 'wait 20', 'up', 'wait 500']
    exp_app = ['app down 300 500', 'app tap 300 500 300 500', 'app down 100 20', 'app tap 100 20 100 20',
               'app down 800 20', 'app tap 800 20 800 300']
    r = run('t2-fallback-no-shell', PROBE, script, env={'INK_NO_SHELL': '1', 'SIM_TOUCH': '300 500'})
    n = '2 fallback (no-shell)'
    std_end(r)
    check(f'{n}: a message on stderr', r.err.strip() != '', 'a message', 'nothing')
    cmp_page(f'{n}: page from real row 0, whole screen', r.dump('f0'), 0, H - 1, offset=0)
    rf = r.refreshes()
    full = [d for d in rf if d.get('full') == 1]
    exp = rows(0, H - 1, 'GC16', wait=0, full=1)
    check(f'{n}: first full refresh is the whole screen as upstream', full and match(full[0], exp), exp, show(full[0]) if full else None)
    check(f'{n}: no bar refresh', not [d for d in rf if d.get('top') == 0 and d.get('bottom') == 39], 'none', [show(d) for d in rf if d.get('top') == 0])
    check(f'{n}: app coordinates unshifted, no panel', r.app() == exp_app, exp_app, r.app())
    check(f'{n}: no panel refresh on a swipe', not [d for d in rf if d.get('top') == 64], 'none', [show(d) for d in rf if d.get('top') == 64])
    sq = dict(square(100, 20), top=10, bottom=29)
    check(f'{n}: tap square refreshed at unshifted rows', any(match(d, sq) for d in rf), sq, [show(d) for d in rf])
    tf = r.starting('touchfile')
    exp_tf = ['touchfile 300 500', 'touchfile 100 20', 'touchfile 800 300']
    check(f'{n}: touchfile at every lift', tf == exp_tf, exp_tf, tf)
    # SPEC-house 8: panel.bit and font.json are no longer read: a missing folder, no files or short files still work.
    no_files = os.path.join(WORK, 'shell-no-files'); os.makedirs(no_files, exist_ok=True)
    short_panel = os.path.join(WORK, 'shell-short-panel'); os.makedirs(short_panel, exist_ok=True)
    for name, data in (('panel.bit', b'\0' * 10), ('font.json', b'{}')):
        with open(os.path.join(short_panel, name), 'wb') as f: f.write(data)
    script2 = ['dump f0', 'wait 100', 'down 800 0', 'wait 20', 'move 800 100', 'wait 20', 'up', 'wait 400', 'dump f1',
               'tap 500 1000', 'wait 300', 'tap 300 500', 'wait 200', 'dump f2']
    for tag, d in (('bad-dir', os.path.join(WORK, 'no-such-dir')), ('no-files', no_files), ('short-panel', short_panel)):
        r = run(f't2-files-{tag}', PROBE, script2, env={'INK_SHELL_DIR': d})
        n = f'2 no shell files needed ({tag})'
        std_end(r)
        rf = r.refreshes()
        check(f'{n}: still the shell (bar refresh, full page rows 40..1447)',
              bool(rf) and match(rf[0], BAR_START) and any(match(x, PAGE) for x in rf), [BAR_START, PAGE], [show(x) for x in rf[:3]])
        check_margin(f'{n}: no bar drawn in rows 0..39', r.dump('f0'))
        cmp_page(f'{n}: page below the bar is the probe page', r.dump('f0'), BAR, H - 1)
        opens = [d for d in rf if match(d, OPEN)]
        check(f'{n}: a top-right swipe opens the panel (rows 64..503)', len(opens) == 1, 1, len(opens))
        cmp_panel(f'{n}: open panel on the probe page', r.dump('f1'), DEFAULT_LEVEL, 1, 0)
        check(f'{n}: the closing tap and a later tap reach the app (real y - 40)', r.app() == ['app down 300 460', 'app tap 300 460 300 460'], 'app down/tap at 300,460', r.app())

# ==== section 3: the bar ==========================================================================================

def t3_status_pictures():
    r = run('t3-status', PROBE, [
        'dump d0', 'wait 1000',
        'battery 45', 'charging 1', 'wifi 0', 'wait 3000', 'dump d1',
        'battery 72', 'charging 0', 'wifi 1', 'mac 0', 'wait 3000', 'dump d2',
        'mac 1', 'wait 3000', 'dump d3'])
    std_end(r)
    d0, d1, d2, d3 = (r.dump(x) for x in ('d0', 'd1', 'd2', 'd3'))
    check_margin('shell2 1: no bar in the app', d0)
    check_margin('shell2 1: no bar after battery 45 charging and Wi-Fi off', d1)
    check_margin('shell2 1: no bar after the Mac link off', d2)
    check('shell2 1: status changes alter nothing in rows 0..39', region_equal(d0, d1, 0, W - 1, 0, BAR - 1) and region_equal(d0, d2, 0, W - 1, 0, BAR - 1), 'equal', 'changed')
    cmp_dumps('3 back to defaults: the bar is as at the start', d3, d0, 0, BAR - 1)
    cmp_dumps('3 back to defaults: the whole screen is as at the start', d3, d0, 0, H - 1)
    for k in ('d1', 'd2', 'd3'):
        cmp_page(f'3 page under the bar untouched by bar updates ({k})', r.dump(k), BAR, H - 1)
    ups = [d for d in r.refreshes() if match(d, BAR_UP)]
    check('shell2 1: no bar refresh for any of the three status changes', len(ups) == 0, 0, len(ups))


def t3_battery():
    r = run('t3-battery', PROBE, ['wait 1000', 'dump d0', 'wait 1000', 'battery 50', 'wait 3000', 'dump d'])
    std_end(r)
    rf = r.refreshes()
    bars = [d for d in rf if d.get('top') == 0 and d.get('bottom') == 39]
    check('shell2 1: battery change: only the start-up refresh of rows 0..39',
          len(bars) == 1 and match(bars[0], BAR_START), [BAR_START], [show(d) for d in bars])
    check_margin('shell2 1: no bar after the battery change', r.dump('d'))
    cmp_dumps('3 battery change leaves the screen exactly as it was (no bar to update)', r.dump('d0'), r.dump('d'), 0, H - 1)
    check('shell2 1: a battery change alters nothing in rows 0..39', region_equal(r.dump('d0'), r.dump('d'), 0, W - 1, 0, BAR - 1), 'equal', 'changed')


def t3_nothing_changed():
    r = run('t3-quiet', PROBE, ['wait 2000', 'battery 72', 'charging 0', 'wifi 1', 'mac 1', 'light 1000',
                                'wifioff 1', 'wait 20000', 'dump d'])
    std_end(r)
    bars = [show(d) for d in r.refreshes() if d.get('top', 99) < BAR]
    check('3 no bar refresh when nothing shown changed (only the start-up one)', len(bars) == 1, 1, bars)
    check_margin('shell2 1: still no bar after 20 s', r.dump('d'))


def t3_minute():
    # With the ticker, so that the bar update is seen while the app waits in input_wait (section 4).
    r = run('t3-minute', PROBE, ['dump d0', 'wait 62500', 'dump d'], args=['ticker'])
    std_end(r)
    rf = r.refreshes()
    ups = [d for d in rf if match(d, BAR_UP)]
    check('shell2 1: minute change: no bar update while the app waits', len(ups) == 0,
          0, [show(d) for d in rf if d.get('top') == 0])
    check_margin('shell2 1: no bar after the minute', r.dump('d'))
    check('shell2 1: a new minute changes nothing in rows 0..39', region_equal(r.dump('d0'), r.dump('d'), 0, W - 1, 0, BAR - 1), 'equal', 'changed')
    ticks = [d for d in rf if match(d, TICK)]
    check('4 ticker: one EV_NONE per 1000 ms also across the bar update (62 by 62.5 s)', len(ticks) == 62, 62,
          len(ticks))


# ==== section 4: waiting ==========================================================================================

def t4_ticker():
    r = run('t4-ticker', PROBE, ['wait 3500', 'tap 500 700', 'wait 2500', 'tap 500 900', 'wait 500', 'dump d'],
            args=['ticker'])
    std_end(r)
    toks = []
    for l in r.lines:
        d = parse_refresh(l)
        if d and d.get('top') == 240:
            toks.append('T' if match(d, TICK) else show(d))
        elif l.startswith('app '):
            toks.append(l)
    exp = ['T', 'T', 'T', 'app down 500 660', 'app tap 500 660 500 660', 'T', 'T', 'app down 500 860',
           'app tap 500 860 500 860']
    check('4 ticker refreshes (T, rows 240..279) and app lines come at the times the timeouts ask', toks == exp, exp,
          toks)
    d = r.dump('d')
    cmp_fill('4 ticker drew app rows 200..239 at real rows 240..279, black after 5 ticks', d, 0, 240, W - 1, 279, 0)
    cmp_page('4 page elsewhere unchanged', d, BAR, H - 1,
             holes=[(0, 240, W - 1, 279), (490, 690, 509, 709), (490, 890, 509, 909)])


# ==== section 5: touch ============================================================================================

def t5_cases():
    # Probe without `moves`. Each gesture, then 500 ms: two bar taps within 400 ms would be a Clean Screen (SPEC-1A 3).
    # No glance.bit: a band landing at x < SPLIT is swallowed in the bar, else handled as outside the band (v3 1).
    g = [
        ['tap 300 20'],                                                          # v3 1: bar left of SPLIT, swallowed
        ['tap 800 100'],                                                         # b: zone, lifted early, below bar
        ['down 800 100', 'wait 20', 'move 850 150', 'wait 20', 'up'],            # b: reach 50, lift elsewhere
        ['tap 800 20'],                                                          # b: zone landing in the bar
        ['down 800 20', 'wait 20', 'move 800 80', 'wait 20', 'up'],              # b: in the bar, reach 60
        ['tap 800 39'], ['tap 800 40'],                                          # b: real y 39 vs 40
        ['tap 535 39'], ['tap 535 40'],                                          # v3 1 vs c: real y 39 vs 40
        ['down 535 60', 'wait 20', 'move 535 200', 'wait 20', 'up'],             # x 535: not the panel zone
        ['down 800 120', 'wait 20', 'move 800 260', 'wait 20', 'up'],            # y 120: not the zone
        ['down 800 60', 'wait 20', 'move 800 159', 'wait 20', 'up'],             # reach 99: no panel
        ['tap 714 39'], ['tap 715 39'],                                          # v3 1: both sides of SPLIT, bar
        ['down 714 60', 'wait 20', 'move 714 200', 'wait 20', 'up'],             # v3 1: x 714 not the panel zone
        ['down 715 60', 'wait 20', 'move 715 150', 'wait 20', 'up'],             # v3 1: x 715 held, reach 90
    ]
    script = ['dump d0']
    for x in g:
        script += x + ['wait 500']
    script.append('dump d')
    r = run('t5-cases', PROBE, script)
    std_end(r)
    exp = ['app down 800 60', 'app tap 800 60 800 60',
           'app down 800 60', 'app tap 800 60 850 110',
           'app down 800 0', 'app tap 800 0 800 0',
           'app down 535 0', 'app tap 535 0 535 0',
           'app down 535 20', 'app tap 535 20 535 160',
           'app down 800 80', 'app tap 800 80 800 220',
           'app down 800 20', 'app tap 800 20 800 119',
           'app down 714 20', 'app tap 714 20 714 160',
           'app down 715 20', 'app tap 715 20 715 110']
    check('5 b/c, v3 1 (no glance.bit): app lines for bar, zone and boundary gestures incl. x 714/715 (see t5_cases)',
          r.app() == exp, exp, r.app())
    rf = r.refreshes()
    pan = [show(d) for d in rf if d.get('top') == 64]
    check('5 b, v3 1: no panel for reach 99, x 535, x 714, y 120 or short drags', not pan, 'none', pan)
    exp_tf = ['touchfile 300 20', 'touchfile 800 100', 'touchfile 850 150', 'touchfile 800 20', 'touchfile 800 80',
              'touchfile 800 39', 'touchfile 800 40', 'touchfile 535 39', 'touchfile 535 40', 'touchfile 535 200',
              'touchfile 800 260', 'touchfile 800 159', 'touchfile 714 39', 'touchfile 715 39', 'touchfile 714 200',
              'touchfile 715 150']
    tf = r.starting('touchfile')
    check('5 /run/own/touch written at every lift, in real px', tf == exp_tf, exp_tf, tf)
    sq = square(800, 0)
    check('2 square for app y 0 is clipped to the app area (real rows 40..49)', any(match(d, sq) for d in rf), sq,
          [show(d) for d in rf if d.get('left') == 790])
    full = [show(d) for d in rf if d.get('full') == 1]
    check('5 b, SPEC-1A 3: single bar taps flash nothing (only the page\'s own first refresh is full)', len(full) == 1,
          1, full)
    neg = [l for l in r.app() if any(int(v) < 0 for v in l.split()[2:])]
    check('5 app coordinates never negative', not neg, 'none', neg)
    cmp_dumps('2 app squares never reach the bar rows', r.dump('d'), r.dump('d0'), 0, BAR - 1)
    check_margin('shell2 1: taps and pulls at the top show no bar', r.dump('d'))


def t5_held_tap_timing():
    # A held zone landing is given to the app at the lift; an ordinary one at the landing (ticker shows the time).
    r = run('t5-held-timing', PROBE, ['down 800 100', 'wait 1500', 'up', 'wait 300',
                                      'down 500 700', 'wait 1500', 'up', 'wait 300'], args=['ticker'])
    std_end(r)
    toks = []
    for l in r.lines:
        d = parse_refresh(l)
        if d and match(d, TICK):
            toks.append('T')
        elif l.startswith('app '):
            toks.append(l)
    exp = ['T', 'app down 800 60', 'app tap 800 60 800 60', 'app down 500 660', 'T', 'app tap 500 660 500 660']
    check('5 b: held landing comes as down + tap at the lift; c: ordinary down at the landing', toks == exp, exp, toks)
    sq = square(800, 60)
    check('2 held tap square at real rows 90..109', any(match(d, sq) for d in r.refreshes()), sq,
          [show(d) for d in r.refreshes()])
    # v3 1 boundary: x 714 (no glance.bit: as outside the band, down at the landing) vs x 715 (held, down at the lift).
    r = run('t5-held-timing-split', PROBE, ['down 714 100', 'wait 1500', 'up', 'wait 300',
                                            'down 715 100', 'wait 1500', 'up', 'wait 300'], args=['ticker'])
    std_end(r)
    toks = []
    for l in r.lines:
        d = parse_refresh(l)
        if d and match(d, TICK):
            toks.append('T')
        elif l.startswith('app '):
            toks.append(l)
    a, b = 'app down 714 60', 'app tap 714 60 714 60'
    ok = a in toks and b in toks and toks.index(a) < toks.index(b) and 'T' in toks[toks.index(a):toks.index(b)]
    check('v3 1: x 714 (no glance.bit) is not held: down at the landing, a tick before the tap', ok,
          f'{a}, T, {b}', toks)
    a, b = 'app down 715 60', 'app tap 715 60 715 60'
    ok = a in toks and b in toks and toks.index(b) == toks.index(a) + 1 and 'T' in toks[:toks.index(a)]
    check('v3 1: x 715 is held: down and tap together at the lift, ticks before them', ok, f'T, {a}, {b}', toks)


def t5_moves():
    g = [
        ['down 100 20', 'wait 20', 'move 100 300', 'wait 20', 'move 100 500', 'wait 20', 'up'],      # v3 1, drags
        ['down 800 100', 'wait 20', 'move 820 150', 'wait 20', 'move 840 190', 'wait 20', 'up'],     # b: reach 90
        ['down 300 600', 'wait 20', 'move 320 640', 'wait 20', 'move 340 680', 'wait 20', 'up'],     # c: as upstream
        ['down 300 300', 'wait 20', 'move 300 200', 'wait 20', 'move 300 10', 'wait 20', 'up'],      # c: into the bar
        ['down 800 20', 'wait 20', 'move 800 80', 'wait 20', 'move 800 140', 'wait 20', 'up'],       # b: opens
        [CLOSE_TAP],
        ['tap 500 700'],
    ]
    script = []
    for x in g:
        script += x + ['wait 300']
    r = run('t5-moves', PROBE, script, args=['moves'])
    std_end(r)
    exp = ['app down 800 60', 'app tap 800 60 840 150',
           'app down 300 560', 'app move 320 600', 'app move 340 640', 'app tap 300 560 340 640',
           'app down 300 260', 'app move 300 160', 'app move 300 0', 'app tap 300 260 300 0'] + PROBE_TAP_APP
    check('5 with moves: nothing for a bar finger, no move for a held finger, moves as upstream elsewhere, '
          'app y 0 in the bar, nothing for the opening swipe and the closing tap', r.app() == exp, exp, r.app())
    opens = [d for d in r.refreshes() if match(d, OPEN)]
    check('5 b: the swipe (reach 120) opened the panel', len(opens) == 1, 1, len(opens))


def t5_open_variants():
    variants = [
        ('reach-while-down', ['down 800 20', 'wait 20', 'move 800 130', 'wait 500', 'dump d', 'wait 20', 'up']),
        ('one-read', ['down 800 20', 'move 800 200', 'up', 'wait 500', 'dump d']),
        ('reach-at-lift', ['down 800 20', 'wait 100', 'move 800 200', 'up', 'wait 500', 'dump d']),
        ('y119', ['down 800 119', 'wait 20', 'move 800 260', 'wait 20', 'up', 'wait 500', 'dump d']),
        ('x715', ['down 715 60', 'wait 20', 'move 715 200', 'wait 20', 'up', 'wait 500', 'dump d']),  # v3 1: SPLIT
        ('x715-bar', ['down 715 0', 'wait 20', 'move 715 100', 'wait 20', 'up', 'wait 500', 'dump d']),
        ('reach100', ['down 800 60', 'wait 20', 'move 800 160', 'wait 20', 'up', 'wait 500', 'dump d']),
        ('swipe', ['swipe 900 10 900 400 300', 'wait 500', 'dump d']),
    ]
    for tag, script in variants:
        r = run(f't5-open-{tag}', PROBE, script + ['wait 300', CLOSE_TAP] + PROBE_TAP)
        n = f'5 b: panel opens ({tag})'
        std_end(r)
        opens = [d for d in r.refreshes() if d.get('top') == 64 and d.get('wf') == 'A2']
        check(f'{n}: one open refresh rows 64..503, A2, waited', len(opens) == 1 and match(opens[0], OPEN), OPEN,
              [show(d) for d in opens])
        what = 'panel on screen before the lift' if tag == 'reach-while-down' else 'panel on screen'
        cmp_panel(f'{n}: {what}', r.dump('d'), DEFAULT_LEVEL, 1, 0, skip_slider=True)
        check(f'{n}: the app gets nothing for the opening finger nor the closing tap; a later tap is the app\'s',
              r.app() == PROBE_TAP_APP, PROBE_TAP_APP, r.app())


def t5_panel_landings():
    r = run('t5-panel-landings', PROBE, OPEN_SCRIPT + [
        'tap 470 170', 'wait 300',      # slider
        'down 300 170', 'wait 20', 'move 700 170', 'wait 300', 'up', 'wait 300',  # slider drag
        'tap 200 300', 'wait 300',      # Wi-Fi (x 288..527 is the Dark mode box)
        'tap 535 400', 'wait 300',      # in the gap between two buttons (x 524..547): nothing. (500 was the Sleep button)
        'tap 100 20', 'wait 300',       # in the bar: closes (on the word Alpine: SPEC-1A 2.1, it does only that)
    ] + OPEN_SCRIPT + [
        'tap 800 300', 'wait 300',      # Screenshot (SPEC-1A 7; it was the greyed Dark mode): closes the panel too
    ] + PROBE_TAP, args=['moves'])
    std_end(r)
    check('5 d: landings while the panel is open (also the closing ones: in the bar, on Screenshot) give the app nothing',
          r.app() == PROBE_TAP_APP, PROBE_TAP_APP, r.app())


def t5_quiet_read():
    # e: a held zone finger is dropped by the quiet read after the wake; its later drag does not open the panel.
    r = run('t5-quiet', PROBE, ['wake 5000', 'down 800 20', 'power', 'wait 10000', 'move 800 300', 'wait 20', 'up',
                                'wait 500'] + PROBE_TAP)
    std_end(r)
    exp = ['app power'] + PROBE_TAP_APP
    check('5 e: held finger dropped by the quiet read: no app lines for it', r.app() == exp, exp, r.app())
    pan = [show(d) for d in r.refreshes() if d.get('top') == 64]
    check('5 e: the panel does not open from a dropped finger', not pan, 'none', pan)


def t5_touch_file_start():
    r = run('t5-sim-touch', PROBE, ['tap 300 500', 'wait 300'], env={'SIM_TOUCH': '300 500'})
    std_end(r)
    exp = ['app down 300 460', 'app tap 300 460 300 460']
    check('5 /run/own/touch read at start in real px (SIM_TOUCH 300 500, tap there)', r.app() == exp, exp, r.app())
    tf = r.starting('touchfile')
    check('5 /run/own/touch written in real px', tf == ['touchfile 300 500'], ['touchfile 300 500'], tf)


# ==== SPEC-shell2 5 and 6: the open keys ============================================================================

KB = ['kb 1', 'wait 100']   # the keys begin at y 860 (KEY_H 96) or 1010 (KEY_H 72): the fingers here land lower
MARK = ['wait 10', 'keys']  # prints "keys end" 10 ms later: what stands before it has reached the app by then
BACK_TAP = 'app tap -1000 -1000 -1000 -1000'  # the letter is taken back


def told(r):
    return ['|' if l == 'keys end' else l[4:] for l in r.lines if l.startswith('app ') or l == 'keys end']


def t5_keys_at_once():
    """A finger on the keys reaches the app at its landing, its moves and its lift at once, also where the flick to Home begins."""
    for y in (1030, 1100, 1349, 1350, 1400, 1417, 1430):
        a = y - BAR
        r = run('t5-keys-once', PROBE, KB + [f'down 500 {y}'] + MARK + [f'move 530 {y}'] + MARK + ['up'] + MARK, args=['moves'])
        exp = [f'down 500 {a}', '|', f'move 530 {a}', '|', f'tap 500 {a} 530 {a}', '|']
        check(f'shell2 6: keys open, a finger at y {y}: landing, move and lift each within 10 ms', told(r) == exp, exp, told(r))
    r = run('t5-keys-thumbs', PROBE, KB + ['down 300 1060'] + MARK + ['slot 1', 'down 700 1100'] + MARK +
            ['slot 0', 'up'] + MARK + ['slot 1', 'up'] + MARK)
    exp = ['down 300 1020', '|', 'tap 300 1020 300 1020', 'down 700 1060', '|', '|', 'tap 700 1060 700 1060', '|']
    check('shell2 6: keys open, the second thumb: the first key is typed and the second lands at once', told(r) == exp, exp, told(r))
    r = run('t5-keys-rest', PROBE, KB + ['down 300 1060', 'wait 20', 'slot 1', 'down 700 400', 'wait 200', 'slot 0', 'up', 'wait 50', 'slot 1', 'up'])
    exp = ['down 300 1020', 'tap 300 1020 300 1020']
    check('shell2 6: keys open, a finger that rests on the page does not lose the letter', told(r) == exp, exp, told(r))


def t5_wipe():
    """Two fingers to one side clear the screen: one full flash. Nothing else reaches the app but the cancelled first finger."""
    two = lambda a, b, a2, b2, steps=5: (['down %d %d' % a, 'wait 20', 'slot 1', 'down %d %d' % b, 'wait 20'] +
        [x for i in range(1, steps + 1) for x in ('slot 0', 'move %d %d' % tuple(p + (q - p) * i // steps for p, q in zip(a, a2)), 'slot 1',
                                                  'move %d %d' % tuple(p + (q - p) * i // steps for p, q in zip(b, b2)), 'wait 15')] + ['up', 'slot 0', 'up', 'wait 900'])
    say = '2 fingers sideways: clear the screen'
    flashes = lambda r: [d for d in r.refreshes()[1:] if match(d, FLASH)]
    cases = [('right', two((200, 700), (420, 760), (600, 720), (820, 770)), 1), ('left, from the edge', two((1060, 500), (900, 560), (500, 480), (400, 560)), 1),
             ('right, with a drop of 40 px in 100', two((200, 500), (420, 560), (600, 660), (820, 720)), 1), ('80 px only', two((200, 700), (420, 760), (280, 700), (500, 760)), 0),
             ('apart', two((500, 700), (560, 700), (200, 700), (860, 700)), 0), ('one rests', two((500, 700), (700, 700), (500, 700), (780, 700)), 0),
             ('down', two((300, 500), (600, 500), (340, 800), (640, 800)), 0)]
    for what, script, n in cases:
        r = run('t5-wipe', PROBE, ['wait 300'] + script)
        got = (r.err.count(say), len(flashes(r)), bool(r.starting('exit 1')))
        check(f'139: two fingers {what}: {"one full flash" if n else "no flash"}', got == (n, n, False), (n, n, False), got)
    r = run('t5-wipe-tap', PROBE, ['wait 300'] + cases[0][1] + ['tap 500 900', 'wait 300'])
    check('139: after it the next tap counts, and no picture was taken', told(r)[-1:] == ['tap 500 860 500 860'] and not r.starting('shot'), 'a tap', told(r)[-3:])
    r = run('t5-wipe-keys', PROBE, KB + two((200, 1100), (420, 1100), (500, 1110), (720, 1110)))
    check('139: on the open keys it is typing', say not in r.err and not flashes(r), 'no flash', r.err[-200:])


def t5_keys_gestures():
    """What begins on the keys and is a gesture takes the letter back; what only looks like one stays typing."""
    two = lambda dy, gap=20: (['down 300 1100', f'wait {gap}', 'slot 1', 'down 460 1100', 'wait 20', 'slot 0', f'move 300 {1100 + dy}', 'slot 1',
                               f'move 460 {1100 + dy}', 'wait 20', 'up', 'slot 0', 'up', 'wait 600'])
    first = ['down 300 1060', 'tap 300 1060 300 1060', 'down 460 1060']
    r = run('t5-keys-send', PROBE, KB + two(-100), args=['handle'])
    exp = first + ['send', BACK_TAP[4:]]
    check('shell2 6: keys open, two fingers up: Send, and the open letter is taken back', told(r) == exp and not r.starting('shot'), exp, told(r))
    for what, script in (('down 100 px', two(100)), ('up 100 px, landed 200 ms apart', two(-100, 200))):
        r = run('t5-keys-type', PROBE, KB + script, args=['handle'])
        exp = first + ['tap 460 1060 460 %d' % (1160 if 'down' in what else 960)]
        check(f'shell2 6: keys open, two fingers {what}: typing, no gesture', told(r) == exp and not r.starting('shot'), exp, told(r))
    for y in (1360, 1430):
        r = run('t5-keys-home', PROBE, KB + [f'swipe 500 {y} 500 {y - 200} 100', 'wait 300'], args=['moves'])
        got = [l for l in told(r) if not l.startswith('move 500 %d' % (y - BAR - 20))]
        check(f'shell2 6: keys open, a flick up from y {y}: Home, and no climb reaches the app', r.starting('exit') == ['exit 13'] and
              got == [f'down 500 {y - BAR}'], 'the landing, then exit 13', (told(r), r.starting('exit')))
    r = run('t5-keys-short', PROBE, KB + ['down 500 1430', 'wait 50', 'move 500 1350', 'wait 50', 'up', 'wait 100'], args=['moves'])
    exp = ['down 500 1390', BACK_TAP[4:]]
    check('shell2 6: keys open, a swipe from below the keys that is too short for Home is taken back', told(r) == exp, exp, told(r))
    for x, x2, ms, want in ((1040, 700, 150, 'next'), (1040, 700, 400, None), (60, 400, 150, 'back'), (60, 400, 400, None)):
        r = run('t5-keys-edge', PROBE, KB + [f'swipe {x} 1060 {x2} 1060 {ms}', 'wait 100'], args=['events'])
        exp = [f'down {x} 1020'] + ([want, BACK_TAP[4:]] if want else [f'tap {x} 1020 {x2} 1020'])
        check(f'shell2 5: keys open, from x {x} to {x2} in {ms} ms: ' + (want or 'a word slid over the keys'), told(r) == exp, exp, told(r))
    r = run('t5-keys-back', PROBE, KB + ['swipe 60 1060 400 1060 150', 'wait 100'])
    exp = ['down 60 1020', BACK_TAP[4:], 'down 40 469', 'tap 40 469 340 469']
    check('shell2 5: keys open, Back for an app without a handler: the letter is taken back, then a swipe beside the keys', told(r) == exp, exp, told(r))


# ==== section 6: the panel ========================================================================================

def t6_panel():
    r = run('t6-panel', PROBE, ['dump pre'] + OPEN_SCRIPT + [
        'dump open',
        'tap 470 170', 'wait 300', 'dump l5',          # slider to level 5
        'tap 200 300', 'wait 300', 'dump w0',          # Wi-Fi off
        'tap 200 300', 'wait 300',                     # Wi-Fi on
        'tap 150 430', 'wait 1000', 'dump clean',      # Clean screen
        CLOSE_TAP, 'wait 300', 'dump closed'])
    std_end(r)
    cmp_panel('6 panel on opening: window drawn, page and margins untouched', r.dump('open'), DEFAULT_LEVEL, 1, 0)
    check_margin('shell2 1: no bar above the open panel', r.dump('open'))
    cmp_page('6 page above the panel untouched (rows 40..63)', r.dump('open'), BAR, 63)
    cmp_panel('6 slider at level 5: window drawn, page and margins untouched', r.dump('l5'), 5, 1, 0)
    cmp_panel('6 Wi-Fi off: window drawn, page and margins untouched', r.dump('w0'), 5, 0, 0)
    cmp_panel('6 panel still open after Clean screen, Wi-Fi back on', r.dump('clean'), 5, 1, 0)
    check('6 a slider tap changes only rows 102..247 of the panel', same_outside(r.dump('open'), r.dump('l5'), 102, 247) and not region_equal(r.dump('open'), r.dump('l5'), 0, W - 1, 102, 247), 'only slider band changed')
    check('6 a Wi-Fi tap changes only rows 250..363 of the panel', same_outside(r.dump('l5'), r.dump('w0'), 250, 363) and not region_equal(r.dump('l5'), r.dump('w0'), 0, W - 1, 250, 363), 'only switch band changed')
    cmp_dumps('6 Clean screen leaves the panel as it was (Wi-Fi back on)', r.dump('clean'), r.dump('l5'), 0, H - 1)
    cmp_page('6 after closing, the page is restored exactly (rows 40..1447)', r.dump('closed'), BAR, H - 1)
    cmp_dumps('6 after closing, the whole page equals the page before opening', r.dump('closed'), r.dump('pre'), 0, H - 1)
    check_margin('shell2 1: no bar after closing', r.dump('closed'))
    v = light_for_level(5)
    side = [l for l in r.lines if l.split()[:1] in (['light'], ['save'], ['wifi'])]
    exp = [f'light {v}', f'save light {v}', 'wifi off', 'wifi on']
    check('6 output: light, save light (V = round((5/10)^2 * 4095) = 1024), wifi off, wifi on',
          side == exp, exp, side)
    rf = r.refreshes()
    i = idx(rf, lambda d: match(d, OPEN))
    after = [d for d in rf[i + 1:] if not (d.get('top') == 0 and d.get('bottom') == 39)] if i >= 0 else []
    pats = [SLIDER, SWITCH, SWITCH, FLASH, CLOSE_SMALL]
    ok = len(after) == len(pats) and all(match(d, p) for d, p in zip(after, pats))
    check('6 refreshes after opening: slider 102..247, switch 250..363 twice, Clean screen (whole screen GC16 '
          'full=1 waited), close 64..503 (GC16 full=1 not waited, no app refresh in between)', ok, pats,
          [show(d) for d in after] if i >= 0 else 'no open refresh')
    check('6 no app lines while the panel is open', r.app() == [], [], r.app())


def t6_dark_box():
    """The Dark mode checkbox (not in the design, so cmp_panel leaves its rectangle out): drawn, ticked by a tap, and nothing else moves."""
    r = run('t6-dark-box', PROBE, OPEN_SCRIPT + [
        'dump off', 'tap 400 300', 'wait 1500', 'dump on', 'tap 400 300', 'wait 1500', 'dump off2'])
    std_end(r)
    a, b, c = r.dump('off'), r.dump('on'), r.dump('off2')
    if a is None or b is None or c is None:
        return check('6 dark box: three dumps', False, 'dumps', [a is None, b is None, c is None])
    check('6 dark switch: drawn on the open panel (ink in its cell)', black_frac(a, DARK_BOX[0], DARK_BOX[1], DARK_BOX[2], DARK_BOX[3]) > 0.05, '> 5% black', round(black_frac(a, DARK_BOX[0], DARK_BOX[1], DARK_BOX[2], DARK_BOX[3]), 3))
    cmp_panel('6 dark switch: open panel window drawn, page and margins untouched', a, DEFAULT_LEVEL, 1, 0)
    bi = common.Dump(b.w, b.h, bytes(255 - v for v in b.px))  # the dump shows what the panel shows: inverted while dark
    check('6 dark switch: while dark the panel shows the same picture inverted, nothing else moved',
          common.pic_diff(a, bi, 0, H - 1, holes=[DARK_HOLE]) == '' and common.pic_diff(a, bi, DARK_HOLE[1], DARK_HOLE[3]) != '',
          'only the Dark cell changes in the logical picture', common.pic_diff(a, bi, 0, H - 1, holes=[DARK_HOLE]))
    check('6 dark switch: a second tap restores it, the whole screen is as before',
          common.pic_diff(a, c) == '', '', common.pic_diff(a, c))
    check('6 dark box: the app saw no touch of it and no Wi-Fi line came', r.app() == [] and not [l for l in r.lines if l.startswith('wifi')],
          [], (r.app(), [l for l in r.lines if l.startswith('wifi')]))
    flashes = [d for d in r.refreshes() if d.get('wf') == 'GC16' and d.get('full') == 1 and d.get('top') == 0 and d.get('bottom') == H - 1]
    check('6 dark box: each switch is one whole-screen GC16 full flash', len(flashes) == 2, 2, [show(d) for d in r.refreshes()])


def t6_slider_drag():
    l1, l5 = light_for_level(1), light_for_level(5)
    r = run('t6-slider-drag', PROBE, OPEN_SCRIPT + ['down 200 170', 'wait 300', 'move 470 170', 'wait 300', 'up',
                                                    'wait 300', 'dump d'])
    std_end(r)
    lights = r.starting('light ')
    check('6 slider landing and drag write the light for each new level', lights == [f'light {l1}', f'light {l5}'],
          [f'light {l1}', f'light {l5}'], lights)
    saves = r.starting('save light')
    ok = (bool(saves) and saves[-1] == f'save light {l5}' and f'light {l5}' in r.lines
          and r.lines.index(saves[-1]) > r.lines.index(f'light {l5}'))
    check('6 the last light is saved (save light V after light V)', ok, f'save light {l5} last', saves)
    sl = [d for d in r.refreshes() if d.get('top') == 102]
    check('6 one slider refresh (rows 102..247, A2, waited) per level change', len(sl) == 2 and
          all(match(d, SLIDER) for d in sl), [SLIDER, SLIDER], [show(d) for d in sl])
    cmp_panel('6 slider at level 5 after the drag: window drawn, page and margins untouched', r.dump('d'), 5, 1, 0)


def t6_newest_place():
    l1, l6 = light_for_level(1), light_for_level(6)
    r = run('t6-newest', PROBE, OPEN_SCRIPT + ['down 200 170', 'wait 300',
                                               'move 300 170', 'move 400 170', 'move 500 170', 'move 600 170',
                                               'wait 500', 'up', 'wait 300', 'dump d'])
    std_end(r)
    lights = r.starting('light ')
    check('5 d / 6 many moves in one read: only the newest place is used', lights == [f'light {l1}', f'light {l6}'],
          [f'light {l1}', f'light {l6}'], lights)
    sl = [d for d in r.refreshes() if d.get('top') == 102]
    check('5 d / 6 many moves in one read give one slider refresh (plus the landing\'s)', len(sl) == 2, 2,
          [show(d) for d in sl])
    cmp_panel('6 slider at level 6: window drawn, page and margins untouched', r.dump('d'), 6, 1, 0)
    # Weaker check for "always at a lift, before a later landing in the same read": the second finger wins.
    r = run('t6-lift-then-landing', PROBE, OPEN_SCRIPT + ['down 200 170', 'move 600 170', 'up', 'down 1000 170',
                                                          'wait 300', 'up', 'wait 300'])
    std_end(r)
    lights = r.starting('light ')
    v = light_for_level(10)
    check('5 d: lift then a new landing in the same read: the new landing is handled last (light 4095)',
          lights and lights[-1] == f'light {v}', f'last light {v}', lights)


def t6_sure():
    r = run('t6-sure', PROBE, OPEN_SCRIPT + ['tap 650 430', 'wait 4000', 'dump armed', 'wait 3000', 'dump disarmed',
                                             'tap 900 430', 'wait 300', 'dump armed_p'])
    std_end(r)
    armed, disarmed, armed_p = r.dump('armed'), r.dump('disarmed'), r.dump('armed_p')
    cmp_panel('6 Restart armed: window drawn, page and margins untouched', armed, DEFAULT_LEVEL, 1, 1)
    cmp_panel('6 "Sure?" ended after 5000 ms: window drawn, page and margins untouched', disarmed, DEFAULT_LEVEL, 1, 0)
    cmp_panel('6 Power off armed: window drawn, page and margins untouched', armed_p, DEFAULT_LEVEL, 1, 2)
    check('6 Restart armed ("Sure?") makes the Restart button mostly black', black_frac(armed, 548, 366, 767, 495) > 0.5, '> 50% black', round(black_frac(armed, 548, 366, 767, 495), 3))
    check('6 after "Sure?" ends the Restart button is mostly light again', black_frac(disarmed, 548, 366, 767, 495) < 0.3, '< 30% black', round(black_frac(disarmed, 548, 366, 767, 495), 3))
    check('6 Power off armed makes the Power off button mostly black, Restart light', black_frac(armed_p, 792, 366, 1011, 495) > 0.5 and black_frac(armed_p, 548, 366, 767, 495) < 0.3, 'Power off black, Restart light', (round(black_frac(armed_p, 792, 366, 1011, 495), 3), round(black_frac(armed_p, 548, 366, 767, 495), 3)))
    check('6 arming and disarming change only the button band rows 366..495', same_outside(armed, disarmed, 366, 495) and same_outside(armed, armed_p, 366, 495), 'only rows 366..495 changed')
    bt = [d for d in r.refreshes() if d.get('top') == 366]
    check('6 button band refreshes (rows 366..495, A2, waited): arm, end of "Sure?", arm', len(bt) == 3 and
          all(match(d, BUTTONS) for d in bt), 3, [show(d) for d in bt])
    check('6 no exit while only armed', not r.starting('exit'), 'none', r.starting('exit'))
    # After "Sure?" has ended, a tap on Restart arms again instead of restarting.
    r = run('t6-sure-expired', PROBE, OPEN_SCRIPT + ['tap 650 430', 'wait 7000', 'tap 650 430', 'wait 300',
                                                     'dump d'])
    std_end(r)
    check('6 a tap after "Sure?" ended does not restart', not r.starting('exit'), 'no exit', r.starting('exit'))
    cmp_panel('6 ... it arms Restart again: window drawn, page and margins untouched', r.dump('d'), DEFAULT_LEVEL, 1, 1)
    check('6 ... Restart is mostly black again', black_frac(r.dump('d'), 548, 366, 767, 495) > 0.5, '> 50% black', round(black_frac(r.dump('d'), 548, 366, 767, 495), 3))


def t6_ticker_while_open():
    # Tick 1 at 1000 ms (black); then the panel; two ticks while it is open (n = 3, black); close at about 4.3 s.
    r = run('t6-ticker', PROBE, ['wait 1500', 'down 800 0', 'wait 20', 'move 800 100', 'wait 20', 'up',
                                 'wait 500', 'dump a', 'wait 2240', 'dump b', 'wait 100', CLOSE_TAP, 'dump c'],
            args=['ticker'])
    std_end(r)
    rf = r.refreshes()
    i = idx(rf, lambda d: match(d, OPEN))
    j = idx(rf, lambda d: d.get('wf') == 'GC16' and d.get('full') == 1, max(i, 0))
    between = [show(d) for d in rf[i + 1:j]] if i >= 0 and j >= 0 else 'no open or close refresh'
    check('6 the app\'s drawing while the panel is open sends no refresh', between == [], [], between)
    check('6 close after an app refresh: real rows 40..1447, GC16, full=1, not waited', j >= 0 and match(rf[j], PAGE),
          PAGE, show(rf[j]) if j >= 0 else None)
    ticks_before = [d for d in rf[:max(i, 0)] if match(d, TICK)]
    check('4 one tick before the panel opened', len(ticks_before) == 1, 1, len(ticks_before))
    cmp_dumps('6 the app\'s drawing while the panel is open does not change the screen', r.dump('b'), r.dump('a'),
              0, H - 1)
    c = r.dump('c')
    cmp_fill('6 after closing, the screen shows the ticker\'s latest state (n = 3: black rows 240..279)', c,
             0, 240, W - 1, 279, 0)
    cmp_page('6 after closing, the rest of the page is restored exactly', c, BAR, H - 1, holes=[(0, 240, W - 1, 279)])
    check('6 no app lines', r.app() == [], [], r.app())


# ==== section 7: sleep ============================================================================================

def sleep_tokens(r):
    toks = []
    for l in r.lines:
        d = parse_refresh(l)
        if d and d.get('top') == 0 and d.get('bottom') == H - 1:
            toks.append('FLASH' if match(d, FLASH) else show(d))
        elif l.split()[:1] in (['light'], ['sleep'], ['wake']):
            toks.append(l)
    return toks


SLEEP_SEQ = ['FLASH', 'light 0', 'sleep', 'wake', 'light 3238', 'FLASH']


def t7_power():
    r = run('t7-power', PROBE, ['dump d0', 'wake 3600000', 'wait 500', 'power', 'wait 3630000', 'dump d'] + PROBE_TAP)
    std_end(r)
    t = sleep_tokens(r)
    check('7 power: full flash (whole screen GC16 full=1 waited), light 0, sleep, wake, light back, full flash',
          t == SLEEP_SEQ, SLEEP_SEQ, t)
    exp = ['app power'] + PROBE_TAP_APP
    check('7 power: app lines', r.app() == exp, exp, r.app())
    cmp_page('7 page restored exactly after the wake', r.dump('d'), BAR, H - 1)
    check_margin('shell2 1: no bar after the wake', r.dump('d'))
    check('shell2 1: the wake leaves rows 0..39 as they were', region_equal(r.dump('d0'), r.dump('d'), 0, W - 1, 0, BAR - 1), 'equal', 'changed')


def t7_panel_sleep():
    r = run('t7-panel-sleep', PROBE, ['dump d0', 'wake 90000'] + OPEN_SCRIPT + ['tap 413 430', 'wait 100000', 'dump d']
            + PROBE_TAP)
    std_end(r)
    t = sleep_tokens(r)
    check('7 panel Sleep: flash, light 0, sleep, wake, light back, flash', t == SLEEP_SEQ, SLEEP_SEQ, t)
    rf = r.refreshes()
    i = idx(rf, lambda d: match(d, OPEN))
    nxt = rf[i + 1] if 0 <= i < len(rf) - 1 else None
    check('7 the panel closes without a refresh: the next refresh after opening is the sleep flash',
          match(nxt, FLASH), FLASH, show(nxt))
    check('7 panel closed after the wake: only the later tap reaches the app', r.app() == PROBE_TAP_APP,
          PROBE_TAP_APP, r.app())
    cmp_page('7 page restored exactly after the wake, no panel', r.dump('d'), BAR, H - 1)
    check_margin('shell2 1: no bar after the panel\'s Sleep', r.dump('d'))
    check('shell2 1: the panel\'s Sleep leaves rows 0..39 as they were', region_equal(r.dump('d0'), r.dump('d'), 0, W - 1, 0, BAR - 1), 'equal', 'changed')


def t7_power_panel_open():
    r = run('t7-power-open', PROBE, ['wake 90000'] + OPEN_SCRIPT + ['power', 'wait 100000', 'dump d'] + PROBE_TAP)
    std_end(r)
    t = sleep_tokens(r)
    check('7 power with the panel open: flash, light 0, sleep, wake, light back, flash', t == SLEEP_SEQ, SLEEP_SEQ, t)
    rf = r.refreshes()
    i = idx(rf, lambda d: match(d, OPEN))
    nxt = rf[i + 1] if 0 <= i < len(rf) - 1 else None
    check('7 step 1: the open panel closes without a refresh', match(nxt, FLASH), FLASH, show(nxt))
    exp = ['app power'] + PROBE_TAP_APP
    check('7 power reaches the app as upstream; panel closed after the wake', r.app() == exp, exp, r.app())
    cmp_page('7 page restored exactly, no panel', r.dump('d'), BAR, H - 1)
    check_margin('shell2 1: no bar after a sleep with the panel open', r.dump('d'))


def t7_idle():
    r = run('t7-idle-not-yet', PROBE, ['wait 880000'] + PROBE_TAP)
    std_end(r)
    check('7 no idle sleep before 15 minutes (880 s)', 'sleep' not in r.lines, 'no sleep', 'sleep')
    check('7 app still gets taps at 880 s', r.app() == PROBE_TAP_APP, PROBE_TAP_APP, r.app())
    r = run('t7-idle', PROBE, ['dump d0', 'wake 5000', 'wait 920000', 'dump d'] + PROBE_TAP)
    std_end(r)
    t = sleep_tokens(r)
    check('7 idle 15 min: flash, light 0, sleep, wake, light back, flash', t == SLEEP_SEQ, SLEEP_SEQ, t)
    check('7 idle: taps after the wake reach the app', r.app() == PROBE_TAP_APP, PROBE_TAP_APP, r.app())
    cmp_page('7 idle: page restored exactly', r.dump('d'), BAR, H - 1)
    check_margin('shell2 1: no bar after the idle sleep', r.dump('d'))
    check('shell2 1: the idle sleep leaves rows 0..39 as they were', region_equal(r.dump('d0'), r.dump('d'), 0, W - 1, 0, BAR - 1), 'equal', 'changed')


# ==== section 8: Restart and Power off ============================================================================

def t8_leave():
    for tag, x, code in (('restart', 650, 11), ('poweroff', 900, 12)):
        r = run(f't8-{tag}', PROBE, OPEN_SCRIPT + [f'tap {x} 430', 'wait 4500', f'tap {x} 430', 'wait 300'])
        std_end(r, exited=True)
        ex = r.starting('exit')
        check(f'8 confirmed {tag}: exit {code}', ex == [f'exit {code}'], [f'exit {code}'], ex)
        ev = [l for l in r.events() if not l.startswith('refresh')]
        k = ev.index(f'exit {code}') if f'exit {code}' in ev else -1
        before = ev[k - 1] if k > 0 else None
        check(f'8 {tag}: /run/own/touch written with the last finger place just before the exit',
              before == f'touchfile {x} 430', f'touchfile {x} 430', before)
        after = r.lines[r.lines.index(f'exit {code}') + 1:] if k >= 0 else []
        after = [l for l in after if l != 'end']
        check(f'8 {tag}: the app ends at once (nothing after exit)', after == [], [], after)
        check(f'8 {tag}: no app lines', r.app() == [], [], r.app())


# ==== section 9: the Terminal stand-in =============================================================================

def t9_term():
    r = run('t9-term', TERM, ['wait 1000', 'dump t0', 'out HELLO FROM THE SHELL TEST', 'wait 1000', 'dump t1',
                              'down 800 0', 'wait 20', 'move 800 100', 'wait 20', 'up', 'wait 500', 'dump t2'])
    std_end(r)
    t0, t1 = r.dump('t0'), r.dump('t1')
    check_margin('shell2 1: sim-term: rows 0..39 are blank', t0)
    nonwhite = t0 is not None and any(v != 255 for y in range(BAR, BAR + 100) for v in t0.row(y))
    check('9 sim-term: the Terminal\'s header is drawn below row 40 (rows 40..139 not all white)', nonwhite,
          'some non-white dots', 'all white' if t0 else 'no dump')
    cmp_dumps('9 sim-term: `out TEXT` appears on the screen (rows 40..1447 change)', t1, t0, BAR, H - 1, equal=False)
    cmp_dumps('9 sim-term: bar rows unchanged by the output', t1, t0, 0, BAR - 1)
    opens = [d for d in r.refreshes() if match(d, OPEN)]
    check('5/6 sim-term: the top-right swipe opens the panel in the Terminal too', len(opens) == 1, 1, len(opens))
    cmp_panel_against('6 sim-term: panel over the Terminal page (drawn window, rest as before)', r.dump('t2'), t1)


TESTS = [t2_page, t2_fallback, t3_status_pictures, t3_battery, t3_nothing_changed, t3_minute, t4_ticker,
         t5_cases, t5_held_tap_timing, t5_moves, t5_open_variants, t5_panel_landings, t5_quiet_read,
         t5_touch_file_start, t5_keys_at_once, t5_wipe, t5_keys_gestures, t6_panel, t6_dark_box, t6_slider_drag, t6_newest_place, t6_sure, t6_ticker_while_open,
         t7_power, t7_panel_sleep, t7_power_panel_open, t7_idle, t8_leave, t9_term]


def main():
    global SHELL_DIR
    missing = [p for p in (PROBE, TERM) if not os.path.exists(p)]
    if missing:
        print('missing (build them with apps/build.sh sim): ' + ', '.join(missing))
        return 2
    want = sys.argv[1:]
    tests = [t for t in TESTS if not want or any(t.__name__.startswith(w) for w in want)]
    SHELL_DIR = common.shell_copy(WORK, 'shell')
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
