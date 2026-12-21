#!/usr/bin/env python3
"""Tests for desk/SPEC-v3.md (two swipe zones and the Glance sheet) with the points desk/SPEC-1A.md section 6 settled,
written from the contracts only.

They run the Mac stand-ins apps/out/sim-probe and apps/out/sim-term (apps/SPEC.md section 9) with a script on stdin.
Every stand-in run gets its own temporary shell folder (a copy of desk/out's pictures and font, plus the test's own
glance.bit or none) and INK_SHELL_DIR points at it. The test pictures are made here: every row is a different
pseudo-random pattern (sha256 of picture name and row), so a screen dump proves which picture row sits on which
screen row. Dumps and outputs go to a temporary folder of this run, which is kept when a check fails.

    python3 apps/tests/test_glance.py              all tests
    python3 apps/tests/test_glance.py t1 t3_sleep  only the tests whose name starts with one of these words

Prints one line per check: ok/FAIL, the rule (section of SPEC-v3.md, "SPEC n" for apps/SPEC.md, "1A n" for
desk/SPEC-1A.md), the expected and the actual result, and after a FAIL the command that repeats the run. Then notes for
what could not be tested, then "N checks, M failed".
Exit code: 0 all passed, 1 some failed, 2 the stand-ins are missing or do not know the Glance sheet yet.
Standard library only.
"""
import hashlib
import os
import re
import subprocess
import sys
import threading
import time

import common
from common import PROBE, TERM, load_pgm

SRC_SHELL_DIR = common.SHELL_SRC
WORK = common.work_dir('glance')

W, H, BAR, SPLIT = 1072, 1448, 40, 715
ROWB = 134                # bytes a picture row
RUN_TIMEOUT = 300         # s of real time per stand-in run
SYNC_TIMEOUT = 30         # s of real time to let go of a pipe that a phased run never reached

# ---- checks ----------------------------------------------------------------------------------------------------

CHECKS = 0
FAILS = []
NOTES = []
LAST = ''  # the command that repeats the newest stand-in run


def short(v, n=400):
    s = v if isinstance(v, str) else repr(v)
    return s if len(s) <= n else s[:n] + ' ...'


def check(rule, ok, expected, got):
    global CHECKS
    CHECKS += 1
    print(f'{"ok  " if ok else "FAIL"} {rule} | expected: {short(expected)} | got: {short(got)}', flush=True)
    if not ok:
        FAILS.append(rule)
        print(f'     repeat: {LAST}', flush=True)
    return bool(ok)


def note(msg):
    NOTES.append(msg)
    print('NOTE ' + msg, flush=True)


# ---- test pictures (SPEC-v3 2: 1 bit a dot, 1 = black, 134 bytes a row, MSB = leftmost dot, no header) ------------

def picture(n, name):
    out = bytearray()
    for r in range(n):
        row, k = b'', 0
        while len(row) < ROWB:
            row += hashlib.sha256(f'{name}/{r}/{k}'.encode()).digest()
            k += 1
        out += row[:ROWB]
    return bytes(out)


UNPACK, BW = common.UNPACK, common.BW  # rows of dots, 1 = black


def pic_row(pic, i):
    return b''.join(UNPACK[b] for b in pic[i * ROWB:(i + 1) * ROWB])


# ---- the probe's page (SPEC 9: app dot (x, y) has grey ((x / 8 + y / 8) % 16) * 17) ---------------------------

PAGE_ROWS = [bytes(((x // 8 + k) % 16) * 17 for x in range(W)) for k in range(16)]


def page_row(app_y):
    return PAGE_ROWS[(app_y // 8) % 16]


# ---- dumps ------------------------------------------------------------------------------------------------------

def _diff(rows_iter):
    """rows_iter yields (y, got, expected) byte rows; returns (dots differing, first (x, y, got, expected))."""
    diff, first = 0, None
    for y, got, exp in rows_iter:
        if got == exp:
            continue
        for x in range(min(len(got), len(exp))):
            if got[x] != exp[x]:
                diff += 1
                first = first or (x, y, got[x], exp[x])
    return diff, first


def _res(rule, dump, diff, first, what):
    if dump is None:
        return check(rule, False, what, 'no dump file')
    got = 'equal' if diff == 0 else f'{diff} dots differ, first at x={first[0]} y={first[1]} ' \
                                    f'(got {first[2]}, expected {first[3]})'
    return check(rule, diff == 0, what, got)


def cmp_sheet(rule, dump, pic, n):
    """Real rows 40..40+n-1 show picture rows 0..n-1 (black/white: dump grey < 128 = black)."""
    if dump is None:
        return _res(rule, None, 0, None, f'picture rows 0..{n - 1} at real rows 40..{39 + n}')
    diff, first = _diff((BAR + i, dump.row(BAR + i).translate(BW), pic_row(pic, i)) for i in range(n))
    return _res(rule, dump, diff, first, f'picture rows 0..{n - 1} at real rows 40..{39 + n} (1 = black)')


def cmp_page(rule, dump, y0, y1, skip=None, holes=()):
    """Real rows y0..y1 equal the probe's page (grey for grey), leaving out real rows skip = (a, b) and the
    rectangles holes = [(x0, y0, x1, y1)] (the probe's own tap squares)."""
    if dump is None:
        return _res(rule, None, 0, None, "the probe's page")
    ys = [y for y in range(y0, y1 + 1) if not (skip and skip[0] <= y <= skip[1])]

    def rowpair(y):
        got, exp = dump.row(y), bytearray(page_row(y - BAR))
        for (hx0, hy0, hx1, hy1) in holes:
            if hy0 <= y <= hy1:
                exp[hx0:hx1 + 1] = got[hx0:hx1 + 1]
        return y, got, bytes(exp)
    diff, first = _diff(rowpair(y) for y in ys)
    extra = (f' except rows {skip}' if skip else '') + (f' and holes {list(holes)}' if holes else '')
    return _res(rule, dump, diff, first, f"the probe's page, real rows {y0}..{y1}" + extra)


def cmp_dumps(rule, a, b, y0, y1):
    if a is None or b is None:
        return check(rule, False, f'rows {y0}..{y1} equal to the earlier dump', 'a dump is missing')
    diff, first = _diff((y, a.row(y), b.row(y)) for y in range(y0, y1 + 1))
    return _res(rule, a, diff, first, f'rows {y0}..{y1} equal to the earlier dump')


def uniform(dump, y0, y1):
    if dump is None:
        return None
    vals = set()
    for y in range(y0, y1 + 1):
        vals |= set(dump.row(y))
    return vals


# ---- refreshes --------------------------------------------------------------------------------------------------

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


def rows(top, bottom, wf, wait=None, full=None):
    d = dict(top=top, bottom=bottom, left=0, right=W - 1, wf=wf)
    if wait is not None:
        d['wait'] = wait
    if full is not None:
        d['full'] = full
    return d


def match(d, pat):
    return d is not None and all(d.get(k) == v for k, v in pat.items())


def show(d):
    return d['line'] if isinstance(d, dict) and 'line' in d else d


def g_open(n):    # 3: opening, rows 40..40+N-1, whole width, A2, waited; 1A 6: full 0
    return rows(BAR, BAR + n - 1, 'A2', wait=1, full=0)


def g_close(n):   # 3: closing with no app refresh meanwhile
    return rows(BAR, BAR + n - 1, 'GC16', wait=0, full=1)


PAGE_CLOSE = rows(BAR, H - 1, 'GC16', wait=0, full=1)   # 3: closing after the app asked for a refresh
P_OPEN = rows(64, 503, 'A2', wait=1)                    # apps/SPEC 6: the Control Panel opens
FLASH = rows(0, H - 1, 'GC16', wait=1, full=1)          # apps/SPEC 7: sleep flashes
TICK = rows(240, 279, 'A2', wait=0, full=0)             # SPEC 9: the probe's ticker, app rows 200..239


def is_g_open(d):  # any opening of the sheet: top = 40, A2, waited (no other refresh of ours has that)
    return d.get('top') == BAR and d.get('wf') == 'A2' and d.get('wait') == 1


def is_bar(d):
    return d.get('top') == 0 and d.get('bottom') == BAR - 1


# ---- stand-in runs ----------------------------------------------------------------------------------------------

class Run:
    def __init__(self, tag, lines, err, code, dumps, synced):
        self.tag, self.lines, self.err, self.code, self._dumps, self.synced = tag, lines, err, code, dumps, synced
        self._loaded = {}

    def refreshes(self):
        return [d for d in (parse_refresh(l) for l in self.lines) if d]

    def app(self):
        return [l for l in self.lines if l.startswith('app ')]

    def starting(self, word):
        return [l for l in self.lines if l.startswith(word)]

    def opens_logged(self):  # 3: `glance opens: N rows` (the log may carry a prefix)
        return [int(m.group(1)) for m in (re.search(r'glance opens: (\d+) rows', l) for l in self.err.splitlines())
                if m]

    def no_picture_logged(self):
        return sum(1 for l in self.err.splitlines() if 'glance: no picture' in l)

    def dump(self, name):
        if name not in self._loaded:
            path = self._dumps.get(name)
            d = load_pgm(path) if path else None
            if d is not None and (d.w, d.h) != (W, H):
                d = None
            self._loaded[name] = d
        return self._loaded[name]


def run(tag, prog, phases, args=(), env=None, glance=None):
    """Runs a stand-in. phases: a list of script lines, or a list of (glance, lines) pairs. With pairs, the first
    glance goes into the shell folder before the start, and each later one (bytes, or None = remove) takes its place
    exactly between two phases: there the script dumps the screen into a named pipe, so the stand-in stands still until
    this test has replaced the file and has read the pipe empty. `dump NAME` lines get a file in WORK."""
    global LAST
    if phases and isinstance(phases[0], str):
        phases = [(glance, phases)]
    tag = 'gl-' + re.sub(r'[^A-Za-z0-9_-]', '_', tag)
    sdir = common.shell_copy(WORK, tag + '-shell', phases[0][0])
    gfile = os.path.join(sdir, 'glance.bit')
    dumps, texts, syncs = {}, [], []

    def conv(line):
        p = line.split()
        if p and p[0] == 'dump':
            fname = f'{tag}-{p[1]}.pgm'
            path = os.path.join(WORK, fname)
            dumps[p[1]] = path
            return f'dump {fname}'
        return line

    for k, (_, lines) in enumerate(phases):
        lines = [conv(l) for l in lines]
        if k < len(phases) - 1:
            # The dump is written when the app next waits: a wait longer than the probe's input_wait(1000) makes
            # sure the app starts a new wait before the stand-in needs the next script line.
            lines += [conv(f'dump _sync{k}'), 'wait 1100']
            syncs.append(dumps[f'_sync{k}'])
            os.mkfifo(syncs[-1])
        texts.append('\n'.join(lines) + '\n')

    e = {k: v for k, v in os.environ.items() if k not in ('INK_NO_SHELL', 'INK_SHELL_DIR', 'SIM_TOUCH')}
    e['INK_SHELL_DIR'] = sdir
    e['INK_SHOT_DIR'] = os.path.join(WORK, 'shots')
    e.update(env or {})
    LAST = common.repro(prog, args, ''.join(texts).splitlines(), e, WORK)
    if len(phases) > 1:
        LAST += '   (the _sync dumps are named pipes: glance.bit is replaced there, see the phases in the test)'
    out, err, reached = [], [], []
    proc = subprocess.Popen([prog, *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            env=e, cwd=WORK, text=True, errors='replace')

    def swapper():
        for k, fifo in enumerate(syncs):
            with open(fifo, 'rb') as f:  # returns when the stand-in has opened it for its dump
                if proc.poll() is None:
                    common.put_file(gfile, phases[k + 1][0])
                    reached.append(len(f.read()) > W * H)

    threads = [threading.Thread(target=lambda: out.append(proc.stdout.read())),
               threading.Thread(target=lambda: err.append(proc.stderr.read())), threading.Thread(target=swapper)]
    for t in threads:
        t.start()
    try:
        proc.stdin.write(''.join(texts))
        proc.stdin.close()
    except (BrokenPipeError, OSError):
        pass
    timed_out = False
    try:
        proc.wait(timeout=RUN_TIMEOUT)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
        timed_out = True
    t0 = time.time()
    while threads[2].is_alive() and time.time() - t0 < SYNC_TIMEOUT:  # the stand-in ended before a pipe: let go of it
        for fifo in syncs:
            try:
                os.close(os.open(fifo, os.O_WRONLY | os.O_NONBLOCK))
            except OSError:
                pass
        time.sleep(0.01)
    for t in threads:
        t.join()
    synced = reached == [True] * len(syncs)
    out, err = ''.join(out), ''.join(err) + ('\nTIMEOUT' if timed_out else '')
    with open(os.path.join(WORK, f'{tag}.out'), 'w') as f:  # kept for reading after a failure
        f.write(out + '\n---- stderr ----\n' + err)
    r = Run(tag, out.splitlines(), err, None if timed_out else proc.returncode, dumps, synced)
    if timed_out:
        check(f'SPEC 9 {tag}: the stand-in ends', False, f'end within {RUN_TIMEOUT} s', 'still running (killed)')
    if not synced:
        check(f'(setup) {tag}: the stand-in reaches every dump where glance.bit is replaced', False, len(syncs), len(reached))
    std_end(r)
    return r


def std_end(r):
    bad = [l for l in r.err.splitlines() if 'Sanitizer' in l or 'runtime error' in l]
    check(f'SPEC 10 {r.tag}: no sanitizer report on stderr', not bad, 'none', bad[:2])
    last = r.lines[-1] if r.lines else None
    check(f'SPEC 9 {r.tag}: last output line is "end", exit code 0', last == 'end' and r.code == 0,
          'end, 0', f'{last}, {r.code}')


# ---- scripts and values used often --------------------------------------------------------------------------------

N0 = 300
PIC = picture(N0, 'A')
OPEN_G = ['down 300 0', 'wait 20', 'move 300 110', 'wait 20', 'up', 'wait 300']   # Glance zone, reach 110
OPEN_P = ['down 800 0', 'wait 20', 'move 800 100', 'wait 20', 'up', 'wait 300']   # Control Panel zone, reach 100
CLOSE_TAP = 'tap 500 1000'
PROBE_TAP = ['wait 300', 'tap 500 700', 'wait 300']
PROBE_TAP_APP = ['app down 500 660', 'app tap 500 660 500 660']
SLEEP_SEQ = ['FLASH', 'light 0', 'sleep', 'wake', 'light 3238', 'FLASH']


def D(name):
    """A dump, then a wait longer than the probe's input_wait(1000): the dump is written when the app next waits
    (SPEC 9), so this makes sure it is taken before the script's next action."""
    return [f'dump {name}', 'wait 1100']


def swipe_lines(x, y0, y1):
    return ['down %d %d' % (x, y0), 'wait 20', 'move %d %d' % (x, y1), 'wait 20', 'up', 'wait 300']


def g_opens(r):
    return [d for d in r.refreshes() if is_g_open(d)]


def p_opens(r):
    return [d for d in r.refreshes() if match(d, P_OPEN)]


def next_after(r, pred_index_of, skip_bar=True):
    """The first refresh after the first one that matches pred_index_of, bar refreshes left out."""
    rf = r.refreshes()
    for i, d in enumerate(rf):
        if pred_index_of(d):
            rest = [x for x in rf[i + 1:] if not (skip_bar and is_bar(x))]
            return rest[0] if rest else None
    return None


def sleep_tokens(r):
    toks = []
    for l in r.lines:
        d = parse_refresh(l)
        if d and d.get('top') == 0 and d.get('bottom') == H - 1:
            toks.append('FLASH' if match(d, FLASH) else show(d))
        elif l.split()[:1] in (['light'], ['sleep'], ['wake']):
            toks.append(l)
    return toks


# ==== section 1: zones and holding rules (picture usable) ==========================================================

def t1_holding():
    # Probe with `moves`: a held finger must never give EV_MOVE. Each gesture, then 300 ms. None reaches 100 px.
    g = [
        ['down 300 20', 'wait 20', 'move 300 80', 'wait 20', 'up'],                             # bar, reach 60
        ['down 300 60', 'wait 20', 'move 320 100', 'wait 20', 'move 340 150', 'wait 20', 'up'],  # below bar, reach 90
        ['tap 300 119'],                                                                        # y 119: in the band
        ['down 300 120', 'wait 20', 'move 300 260', 'wait 20', 'up'],                           # y 120: outside
        ['down 300 60', 'wait 20', 'move 300 159', 'wait 20', 'up'],                            # reach 99
        ['down 0 39', 'wait 20', 'move 0 80', 'wait 20', 'up'],                                 # bar, x 0 (no tap:
        ['tap 160 39'], ['tap 714 39'], ['tap 160 0'],                                          # 1A 3), 160 .. 714
        ['tap 714 40'],                                                                         # below bar, x 714
    ]
    script = []
    for x in g:
        script += x + ['wait 500']  # 1A 3: two bar taps within 400 ms would be a Clean Screen
    r = run('t1-holding', PROBE, script, args=['moves'], glance=PIC)
    exp = ['app down 300 20', 'app tap 300 20 340 110',
           'app down 300 79', 'app tap 300 79 300 79',
           'app down 300 80', 'app move 300 220', 'app tap 300 80 300 220',
           'app down 300 20', 'app tap 300 20 300 119',
           'app down 714 0', 'app tap 714 0 714 0']
    check('1 Glance zone lifted before 100 px: bar landing swallowed, other landing = down + tap at the lift, never '
          'a move; y 120 is outside the band (as upstream, with moves)', r.app() == exp, exp, r.app())
    check('1 no sheet opens for reach 60, 90, 99, taps or a landing at y 120', not g_opens(r), 'no opening refresh',
          [show(d) for d in g_opens(r)])
    check('1 no Control Panel for landings at x < 715', not p_opens(r), 'none', [show(d) for d in p_opens(r)])
    check('3 no `glance opens` log line when nothing opens', r.opens_logged() == [], [], r.opens_logged())
    check('3 no `glance: no picture` log line while the picture is usable', r.no_picture_logged() == 0, 0,
          r.no_picture_logged())
    exp_tf = ['touchfile 300 80', 'touchfile 340 150', 'touchfile 300 119', 'touchfile 300 260', 'touchfile 300 159',
              'touchfile 0 80', 'touchfile 160 39', 'touchfile 714 39', 'touchfile 160 0', 'touchfile 714 40']
    tf = r.starting('touchfile')
    check('SPEC 5 /run/own/touch written at every lift, real px (unchanged by v3)', tf == exp_tf, exp_tf, tf)


def ticker_tokens(r):
    toks = []
    for l in r.lines:
        d = parse_refresh(l)
        if d and match(d, TICK):
            toks.append('T')
        elif l.startswith('app '):
            toks.append(l)
    return toks


def t1_hold_timing():
    a, b = 'app down 300 60', 'app tap 300 60 300 60'
    script = ['down 300 100', 'wait 1500', 'up', 'wait 300']
    r = run('t1-hold-timing', PROBE, script, args=['ticker'], glance=PIC)
    toks = ticker_tokens(r)
    ok = a in toks and b in toks and toks.index(b) == toks.index(a) + 1 and 'T' in toks[:toks.index(a)]
    check('1 Glance zone landing below the bar is held: down and tap come together at the lift (ticks before)', ok,
          f'T ..., {a}, {b}', toks)
    r = run('t1-hold-timing-nopic', PROBE, script, args=['ticker'], glance=None)
    toks = ticker_tokens(r)
    ok = a in toks and b in toks and toks.index(a) < toks.index(b) and 'T' in toks[toks.index(a):toks.index(b)]
    check('1 no glance.bit: the same landing is handled as outside the band: down at the landing, tick, tap', ok,
          f'{a}, T, {b}', toks)


def open_checks(r, n, pic, label, d, pre=None, close=None):
    """The sheet of n rows opened once (no panel), dump d shows it, and the close came after it."""
    go = g_opens(r)
    check(f'3 {label}: one opening refresh, rows 40..{39 + n}, whole width, A2, waited',
          len(go) == 1 and match(go[0], g_open(n)), show_pat(g_open(n)), [show(x) for x in go])
    check(f'1 {label}: no Control Panel', not p_opens(r), 'none', [show(x) for x in p_opens(r)])
    cmp_sheet(f'2 {label}: sheet drawn at real rows 40..{39 + n}', d, pic, n)
    if pre is not None:
        cmp_dumps(f'2 {label}: bar rows 0..39 untouched', d, pre, 0, BAR - 1)
    if BAR + n <= H - 1:
        cmp_page(f'2 {label}: rows below the sheet untouched ({40 + n}..{H - 1})', d, BAR + n, H - 1)
    check(f'3 {label}: log line `glance opens: {n} rows` once', r.opens_logged() == [n], [n], r.opens_logged())
    if close is not None:
        nx = next_after(r, is_g_open)
        check(f'3 {label}: closing refresh (no app refresh meanwhile): rows 40..{39 + n}, GC16, full=1, not waited',
              match(nx, g_close(n)), show_pat(g_close(n)), show(nx))
        cmp_page(f'3 {label}: after closing, the page is back (rows 40..{H - 1})', close, BAR, H - 1)


def show_pat(p):
    return ' '.join(f'{k}={v}' for k, v in p.items())


def t1_open_variants():
    after = ['wait 300', CLOSE_TAP, 'wait 300'] + D('c') + PROBE_TAP
    variants = [
        ('reach-while-down', ['down 300 20', 'wait 20', 'move 300 130', 'wait 300'] + D('d') + ['up']),
        ('one-read', ['down 300 20', 'move 300 200', 'up', 'wait 500'] + D('d')),
        ('reach-at-lift', ['down 300 20', 'wait 100', 'move 300 200', 'up', 'wait 500'] + D('d')),
        ('below-bar-reach100', ['down 300 60', 'wait 20', 'move 300 160', 'wait 20', 'up', 'wait 500'] + D('d')),
        ('y119', ['down 300 119', 'wait 20', 'move 300 260', 'wait 20', 'up', 'wait 500'] + D('d')),
        ('x0', ['down 0 0', 'wait 20', 'move 0 150', 'wait 20', 'up', 'wait 500'] + D('d')),
        ('x714', ['down 714 60', 'wait 20', 'move 714 200', 'wait 20', 'up', 'wait 500'] + D('d')),
        ('swipe', ['swipe 200 10 200 400 300', 'wait 500'] + D('d')),
    ]
    for tag, script in variants:
        r = run(f't1-open-{tag}', PROBE, D('pre') + script + after, args=['moves'], glance=PIC)
        label = f'opens ({tag})'
        if tag == 'reach-while-down':
            label += ', on screen before the lift'
        open_checks(r, N0, PIC, label, r.dump('d'), r.dump('pre'), r.dump('c'))
        check(f'1/3 {label}: the app gets nothing for the opening finger (no move either) nor the closing tap; '
              f'a later tap is the app\'s', r.app() == PROBE_TAP_APP, PROBE_TAP_APP, r.app())
    # x 715 is the Control Panel's zone, not the Glance zone.
    r = run('t1-x715', PROBE, ['down 715 60', 'wait 20', 'move 715 200', 'wait 20', 'up', 'wait 500', CLOSE_TAP]
            + PROBE_TAP, glance=PIC)
    check('1 x 715 (SPLIT): the Control Panel opens, not the sheet', len(p_opens(r)) == 1 and not g_opens(r),
          'one panel opening, no sheet opening', [show(d) for d in r.refreshes() if d.get('wf') == 'A2'
                                                  and d.get('wait') == 1])


# ==== section 2: the picture ======================================================================================

def t2_usable_sizes():
    for n in (200, 1280):
        pic = picture(n, f'size{n}')
        r = run(f't2-n{n}', PROBE, D('pre') + OPEN_G + D('d') + [CLOSE_TAP, 'wait 300'] + D('c') + PROBE_TAP,
                glance=pic)
        open_checks(r, n, pic, f'N = {n} is usable', r.dump('d'), r.dump('pre'), r.dump('c'))
        check(f'3 N = {n}: no `glance: no picture` line', r.no_picture_logged() == 0, 0, r.no_picture_logged())
        check(f'3 N = {n}: the app gets nothing for opening and closing fingers', r.app() == PROBE_TAP_APP,
              PROBE_TAP_APP, r.app())


def t2_unusable():
    cases = [
        ('missing', None),
        ('not-multiple', picture(N0, 'odd') + b'\0'),
        ('n199', picture(199, 'n199')),
        ('n1281', picture(1281, 'n1281')),
        ('empty', b''),
    ]
    # Two swipes that would open the sheet: from the bar (swallowed) and from below the bar (as outside the band,
    # so with `moves` the app gets down, move, tap). Then the Control Panel still opens from its own zone.
    script = (D('pre') + swipe_lines(300, 20, 200) + swipe_lines(300, 60, 200) + D('d') + OPEN_P
              + [CLOSE_TAP, 'wait 300'] + PROBE_TAP)
    exp = ['app down 300 20', 'app move 300 160', 'app tap 300 20 300 160'] + PROBE_TAP_APP
    for tag, data in cases:
        r = run(f't2-bad-{tag}', PROBE, script, args=['moves'], glance=data)
        label = f'no usable picture ({tag})'
        check(f'2 {label}: nothing opens', not g_opens(r), 'no opening refresh', [show(d) for d in g_opens(r)])
        check(f'1 {label}: bar landing swallowed; landing below the bar as outside the band (down, move, tap)',
              r.app() == exp, exp, r.app())
        cmp_page(f'2 {label}: nothing drawn (rows 40..{H - 1} = page, but for the app\'s tap square)', r.dump('d'),
                 BAR, H - 1, holes=[(290, 50, 309, 69)])
        cmp_dumps(f'2 {label}: bar rows untouched', r.dump('d'), r.dump('pre'), 0, BAR - 1)
        check(f'1A 6 {label}: `glance: no picture` once per finger that got 100 px below its landing (2)',
              r.no_picture_logged() == 2, 2, r.no_picture_logged())
        check(f'3 {label}: no `glance opens` line', r.opens_logged() == [], [], r.opens_logged())
        check(f'1 {label}: the Control Panel zone still works', len(p_opens(r)) == 1, 1,
              [show(d) for d in p_opens(r)])


def t2_no_picture_log():
    """1A 6: logged once per finger that landed at y < 120, x < 715 and got 100 px or more below its landing while no
    picture could be shown."""
    cases = [
        ('short taps', ['tap 300 20', 'wait 500', 'tap 300 60', 'wait 500', 'tap 500 119'], 0),
        ('99 px down from the bar', ['down 300 20', 'wait 20', 'move 300 119', 'wait 20', 'up'], 0),
        ('100 px down from the bar', ['down 300 20', 'wait 20', 'move 300 120', 'wait 20', 'up'], 1),
        ('99 px down from below the bar (y 60 to 159)', ['down 300 60', 'wait 20', 'move 300 159', 'wait 20', 'up'], 0),
        ('100 px down from below the bar (y 60 to 160)', ['down 300 60', 'wait 20', 'move 300 160', 'wait 20', 'up'], 1),
        ('y 119 to 218 (99 px)', ['down 300 119', 'wait 20', 'move 300 218', 'wait 20', 'up'], 0),
        ('y 119 to 219 (100 px)', ['down 300 119', 'wait 20', 'move 300 219', 'wait 20', 'up'], 1),
        ('landing at y 120', ['down 300 120', 'wait 20', 'move 300 400', 'wait 20', 'up'], 0),
        ('landing at x 714', ['down 714 20', 'wait 20', 'move 714 200', 'wait 20', 'up'], 1),
        ('200 px seen only at the lift', ['down 300 20', 'wait 50', 'move 300 220', 'up'], 1),
        ('one finger down, up and down again', ['down 300 20', 'wait 20', 'move 300 200', 'wait 100', 'move 300 30',
                                                'wait 100', 'move 300 300', 'wait 100', 'move 300 400', 'wait 20',
                                                'up'], 1),
        ('two fingers one after the other', swipe_lines(300, 20, 200) + swipe_lines(300, 20, 200), 2),
    ]
    for name, g, n in cases:
        r = run('t2-nolog-' + name, PROBE, g + ['wait 500'], glance=None)
        check(f'1A 6 no glance.bit, {name}: `glance: no picture` {n} time(s)', r.no_picture_logged() == n, n,
              r.no_picture_logged())
    r = run('t2-nolog-right', PROBE, ['down 715 20', 'wait 20', 'move 715 200', 'wait 20', 'up', 'wait 500'], glance=None)
    check('1A 6 no glance.bit, a swipe at x 715: the panel opens and nothing about Glance is logged',
          r.no_picture_logged() == 0 and len(p_opens(r)) == 1, '0 lines, 1 panel',
          f'{r.no_picture_logged()} lines, {len(p_opens(r))} panel')


def t2_between_landing_and_opening():
    """1A 6: the zone is decided at the landing; the picture is read when the sheet opens."""
    pb = picture(500, 'B')
    bad = picture(199, 'short')
    for y in (20, 60):
        where = 'in the bar' if y < BAR else 'below the bar'
        for tag, later in (('removed', None), ('made unusable', bad)):
            r = run(f't2-gone-{y}-{tag}', PROBE, [
                (PIC, [f'down 300 {y}', 'wait 50']),
                (later, ['move 300 200', 'wait 300'] + D('d') + ['up', 'wait 300'] + PROBE_TAP)], args=['moves'])
            if not r.synced:
                return
            label = f'landing {where}, picture {tag} before the finger is 100 px down'
            check(f'1A 6 {label}: nothing opens', not g_opens(r) and r.opens_logged() == [], 'no opening',
                  [show(d) for d in g_opens(r)] + r.opens_logged())
            check(f'1A 6 {label}: the finger is swallowed', r.app() == PROBE_TAP_APP, PROBE_TAP_APP, r.app())
            check(f'1A 6 {label}: `glance: no picture` once', r.no_picture_logged() == 1, 1, r.no_picture_logged())
            cmp_page(f'1A 6 {label}: nothing drawn', r.dump('d'), BAR, H - 1)
        r = run(f't2-other-{y}', PROBE, [
            (PIC, [f'down 300 {y}', 'wait 50']),
            (pb, ['move 300 200', 'wait 300'] + D('d') + ['up', 'wait 300', CLOSE_TAP, 'wait 300'])])
        go = g_opens(r)
        check(f'1A 6 landing {where}, another picture (500 rows) before 100 px: the new one opens',
              len(go) == 1 and match(go[0], g_open(500)), show_pat(g_open(500)), [show(d) for d in go])
        cmp_sheet(f'1A 6 ... and is what is drawn ({where})', r.dump('d'), pb, 500)
        r = run(f't2-late-{y}', PROBE, [
            (None, [f'down 300 {y}', 'wait 50']),
            (PIC, ['move 300 200', 'wait 300'] + D('d') + ['up', 'wait 300'])])
        exp = [] if y < BAR else ['app down 300 20', 'app tap 300 20 300 160']
        check(f'1A 6 landing {where} without a picture, a usable one comes before 100 px: the zone did not exist at the '
              f'landing, so nothing opens', not g_opens(r), 'no opening', [show(d) for d in g_opens(r)])
        check(f'1A 6 ... and the finger stays what it was at its landing ({where})', r.app() == exp, exp, r.app())


def t2_read_every_opening():
    pa, pb, pc = PIC, picture(500, 'B'), picture(N0, 'C')
    phases = [
        (None, swipe_lines(300, 20, 200)),                                      # no file: nothing
        (pa, OPEN_G + D('a') + [CLOSE_TAP, 'wait 300']),                        # A, 300 rows
        (pb, OPEN_G + D('b') + [CLOSE_TAP, 'wait 300']),                        # B, 500 rows
        (pc, OPEN_G + D('c') + [CLOSE_TAP, 'wait 300']),                        # C, 300 rows, other dots than A
        (None, swipe_lines(300, 20, 200) + D('e') + PROBE_TAP),                 # removed again: nothing
    ]
    r = run('t2-reread', PROBE, phases)
    if not r.synced:
        return
    go = g_opens(r)
    exp = [g_open(N0), g_open(500), g_open(N0)]
    check('2 read at every opening: openings follow the file of that moment (none, 300, 500, 300 rows, none)',
          len(go) == 3 and all(match(d, p) for d, p in zip(go, exp)), [show_pat(p) for p in exp],
          [show(d) for d in go])
    cmp_sheet('2 first opening shows picture A', r.dump('a'), pa, N0)
    cmp_sheet('2 after replacing the file: picture B (500 rows)', r.dump('b'), pb, 500)
    cmp_page('2 picture B: rows below it untouched', r.dump('b'), BAR + 500, H - 1)
    cmp_sheet('2 after replacing again (same size, new dots): picture C', r.dump('c'), pc, N0)
    cmp_page('2 file removed: nothing drawn, page restored', r.dump('e'), BAR, H - 1)
    check('3 log: `glance opens` 300, 500, 300', r.opens_logged() == [N0, 500, N0], [N0, 500, N0], r.opens_logged())
    check('3 log: `glance: no picture` for the two swipes without a file', r.no_picture_logged() == 2, 2,
          r.no_picture_logged())
    rf = r.refreshes()
    first = next((i for i, d in enumerate(rf) if is_g_open(d)), 0)  # before it: the page's own first refresh
    cl = [d for d in rf[first:] if d.get('wf') == 'GC16' and d.get('full') == 1 and d.get('top') == BAR]
    exp = [g_close(N0), g_close(500), g_close(N0)]
    check('3 closing refreshes follow each sheet\'s rows', len(cl) == 3 and all(match(d, p) for d, p in zip(cl, exp)),
          [show_pat(p) for p in exp], [show(d) for d in cl])
    check('1/3 app lines: only the last tap', r.app() == PROBE_TAP_APP, PROBE_TAP_APP, r.app())


# ==== section 3: the sheet when open ==============================================================================

def t3_landings_close():
    landings = [
        ('bar left', ['tap 100 20']),
        ('bar right', ['tap 1000 20']),
        ('inside the sheet', ['tap 500 150']),
        ('last sheet row', ['tap 500 339']),
        ('first row below', ['tap 500 340']),
        ('screen bottom', ['tap 500 1400']),
        ('drag', ['down 500 600', 'wait 300'] + D('mid') + ['move 500 900', 'wait 20', 'move 600 1000', 'wait 20',
                                                           'up']),
        ('Glance-zone swipe', ['down 300 20', 'wait 20', 'move 300 200', 'wait 20', 'up']),
        ('Control-zone swipe', ['down 800 20', 'wait 20', 'move 800 200', 'wait 20', 'up']),
    ]
    script = D('pre')
    for _, l in landings:
        script += OPEN_G + l + ['wait 300']
    script += D('d') + PROBE_TAP
    r = run('t3-landings', PROBE, script, args=['moves'], glance=PIC)
    k = len(landings)
    toks, rf = [], [d for d in r.refreshes() if not is_bar(d)]
    for d in rf[next((i for i, d in enumerate(rf) if is_g_open(d)), 0):]:  # from the first opening on
        toks.append('OPEN' if match(d, g_open(N0)) else 'CLOSE' if match(d, g_close(N0)) else show(d))
    exp = ['OPEN', 'CLOSE'] * k
    check(f'3 every landing while open closes it ({", ".join(n for n, _ in landings)}): open/close refreshes '
          f'alternate, no other refresh, no reopening by the closing finger', toks[:2 * k] == exp, exp, toks[:2 * k])
    check('3 only one open: the Control-zone swipe on the open sheet does not open the panel', not p_opens(r), 'none',
          [show(d) for d in p_opens(r)])
    check(f'3 log: `glance opens: {N0} rows` once per opening ({k})', r.opens_logged() == [N0] * k, [N0] * k,
          r.opens_logged())
    check('3 the app gets nothing for any landing while open, not at its lift, no moves; a later tap is the app\'s',
          r.app() == PROBE_TAP_APP, PROBE_TAP_APP, r.app())
    cmp_page('3 the landing itself closes the sheet (finger still down: page back)', r.dump('mid'), BAR, H - 1)
    cmp_page('3 after all: page restored', r.dump('d'), BAR, H - 1)
    cmp_dumps('3 bar rows untouched', r.dump('d'), r.dump('pre'), 0, BAR - 1)


def t3_only_one():
    r = run('t3-panel-then-glance', PROBE, OPEN_P + swipe_lines(300, 20, 200) + D('d') + PROBE_TAP, glance=PIC)
    check('3 only one open: a Glance-zone swipe while the panel is open does not open the sheet', not g_opens(r),
          'no sheet opening', [show(d) for d in g_opens(r)])
    check('3 ... and no `glance opens` line', r.opens_logged() == [], [], r.opens_logged())
    check('3 ... the panel had opened once', len(p_opens(r)) == 1, 1, [show(d) for d in p_opens(r)])
    cmp_page('3 ... that landing went to the panel (closed it): page restored, no sheet', r.dump('d'), BAR, H - 1)
    check('3 ... app lines: only the later tap', r.app() == PROBE_TAP_APP, PROBE_TAP_APP, r.app())
    r = run('t3-glance-then-panel', PROBE, OPEN_G + swipe_lines(800, 20, 200) + D('d') + PROBE_TAP, glance=PIC)
    check('3 only one open: a Control-zone swipe while the sheet is open does not open the panel', not p_opens(r),
          'no panel opening', [show(d) for d in p_opens(r)])
    nx = next_after(r, is_g_open)
    check('3 ... it closes the sheet instead', match(nx, g_close(N0)), show_pat(g_close(N0)), show(nx))
    cmp_page('3 ... page restored', r.dump('d'), BAR, H - 1)
    check('3 ... app lines: only the later tap', r.app() == PROBE_TAP_APP, PROBE_TAP_APP, r.app())


def t3_app_refresh_meanwhile():
    # Ticker: the app redraws app rows 200..239 every second and asks for a refresh, also while the sheet is open.
    for n in (N0, 1280):
        pic = PIC if n == N0 else picture(n, 'big')
        r = run(f't3-ticker-n{n}', PROBE, ['wait 1500', 'down 300 0', 'wait 20', 'move 300 110', 'wait 20', 'up',
                                           'wait 500'] + D('a') + ['wait 1100'] + D('b') + [CLOSE_TAP, 'wait 50']
                + D('c'), args=['ticker'], glance=pic)
        rf = r.refreshes()
        i = next((k for k, d in enumerate(rf) if is_g_open(d)), -1)
        j = next((k for k in range(max(i, 0) + 1, len(rf)) if rf[k].get('wf') == 'GC16' and rf[k].get('full') == 1),
                 -1)
        between = [show(d) for d in rf[i + 1:j] if not is_bar(d)] if i >= 0 and j >= 0 else 'no open or close refresh'
        check(f'3 N = {n}: the app\'s drawing while the sheet is open sends no refresh', between == [], [], between)
        check(f'3 N = {n}: closing after the app asked for a refresh: rows 40..1447, GC16, full=1, not waited',
              j >= 0 and match(rf[j], PAGE_CLOSE), show_pat(PAGE_CLOSE), show(rf[j]) if j >= 0 else None)
        check(f'3 N = {n}: a tick happened before the opening (the ticker runs)',
              any(match(d, TICK) for d in rf[:max(i, 0)]), 'a tick refresh', 'none')
        cmp_sheet(f'3 N = {n}: sheet on screen', r.dump('a'), pic, n)
        cmp_dumps(f'3 N = {n}: the app draws into the off-screen copy: screen unchanged while open', r.dump('b'),
                  r.dump('a'), 0, H - 1)
        u = uniform(r.dump('c'), 240, 279)
        check(f'3 N = {n}: after closing, the ticker rows (240..279) show one ticker state (all black or all white)',
              u in ({0}, {255}), '{0} or {255}', u)
        cmp_page(f'3 N = {n}: after closing, the rest of the page is restored', r.dump('c'), BAR, H - 1, (240, 279))
        check(f'3 N = {n}: no app lines', r.app() == [], [], r.app())


def t3_sleep():
    # Power button while the sheet is open.
    r = run('t3-sleep-power', PROBE, ['wake 5000'] + OPEN_G + ['power', 'wait 10000'] + D('d') + OPEN_G
            + D('re') + [CLOSE_TAP, 'wait 300'] + PROBE_TAP, glance=PIC)
    t = sleep_tokens(r)
    check('3 sleep while open (power): flash, light 0, sleep, wake, light back, flash', t == SLEEP_SEQ, SLEEP_SEQ, t)
    nx = next_after(r, is_g_open)
    check('3 sleep while open: the sheet closes without a refresh (next refresh = the sleep flash)', match(nx, FLASH),
          show_pat(FLASH), show(nx))
    cmp_page('3 after the wake the sheet is closed: page restored', r.dump('d'), BAR, H - 1)
    cmp_sheet('3 after the wake the Glance zone works again', r.dump('re'), PIC, N0)
    check('3 power reaches the app as upstream; later only the last tap', r.app() == ['app power'] + PROBE_TAP_APP,
          ['app power'] + PROBE_TAP_APP, r.app())
    check('3 log: two openings', r.opens_logged() == [N0, N0], [N0, N0], r.opens_logged())
    # Idle sleep (15 minutes) while the sheet is open.
    r = run('t3-sleep-idle', PROBE, ['wake 5000'] + OPEN_G + ['wait 920000'] + D('d') + PROBE_TAP, glance=PIC)
    t = sleep_tokens(r)
    check('3 idle sleep while open: flash, light 0, sleep, wake, light back, flash', t == SLEEP_SEQ, SLEEP_SEQ, t)
    nx = next_after(r, is_g_open)
    check('3 idle sleep while open: no closing refresh before the sleep flash', match(nx, FLASH), show_pat(FLASH),
          show(nx))
    cmp_page('3 idle sleep: page restored after the wake, sheet closed', r.dump('d'), BAR, H - 1)
    check('3 idle sleep: only the later tap reaches the app', r.app() == PROBE_TAP_APP, PROBE_TAP_APP, r.app())
    # A finger that closed the sheet lifts while the Kindle sleeps (its lift is read by the quiet read after the wake).
    r = run('t3-sleep-lift', PROBE, ['wake 3000'] + OPEN_G + ['down 500 1000', 'wait 300', 'power', 'wait 1000', 'up',
                                                              'wait 10000'] + D('d') + PROBE_TAP, glance=PIC)
    check('3 the closing finger gives the app nothing, also when it lifts across a sleep',
          r.app() == ['app power'] + PROBE_TAP_APP, ['app power'] + PROBE_TAP_APP, r.app())
    cmp_page('3 ... page restored, sheet closed', r.dump('d'), BAR, H - 1)


# ==== other apps and the fallback ==================================================================================

def t4_term():
    # sim-term's own wait times are not known: `out` makes it draw (into the off-screen copy while the sheet is open)
    # and wait again, so that dump t1 is taken while the sheet is open.
    r = run('t4-term', TERM, ['wait 1000', 'dump t0', 'wait 1000'] + OPEN_G + ['dump t1', 'out GLANCE TEST',
                                                                              'wait 500', CLOSE_TAP, 'wait 500',
                                                                              'dump t2'], glance=PIC)
    go = g_opens(r)
    check('1/3 sim-term: the Glance swipe opens the sheet in the Terminal too: rows 40..339, A2, waited',
          len(go) == 1 and match(go[0], g_open(N0)), show_pat(g_open(N0)), [show(d) for d in go])
    cmp_sheet('2 sim-term: sheet drawn', r.dump('t1'), PIC, N0)
    cmp_dumps('2 sim-term: bar rows untouched', r.dump('t1'), r.dump('t0'), 0, BAR - 1)
    cmp_dumps('2 sim-term: rows below the sheet untouched', r.dump('t1'), r.dump('t0'), BAR + N0, H - 1)
    nx = next_after(r, is_g_open)
    ok = nx is not None and (match(nx, g_close(N0)) or match(nx, PAGE_CLOSE))
    check('3 sim-term: closing refresh GC16 full=1 not waited, rows 40..339 or 40..1447', ok,
          f'{show_pat(g_close(N0))} or {show_pat(PAGE_CLOSE)}', show(nx))
    t2 = r.dump('t2')
    same = sum(1 for i in range(N0) if t2 is not None and t2.row(BAR + i).translate(BW) == pic_row(PIC, i))
    check('3 sim-term: after closing, the sheet is gone (no picture row left on screen)', t2 is not None and same == 0,
          0, same if t2 is not None else 'no dump')


def t4_fallback():
    r = run('t4-fallback', PROBE, swipe_lines(300, 20, 200), env={'INK_NO_SHELL': '1'}, glance=PIC)
    exp = ['app down 300 20', 'app tap 300 20 300 200']
    check('SPEC 2 fallback (INK_NO_SHELL) with a usable glance.bit: no sheet', not g_opens(r) and not r.opens_logged(),
          'no opening', [show(d) for d in g_opens(r)] + r.opens_logged())
    check('SPEC 2 fallback: the swipe is the app\'s, unshifted (as upstream)', r.app() == exp, exp, r.app())


TESTS = [t1_holding, t1_hold_timing, t1_open_variants, t2_usable_sizes, t2_unusable, t2_no_picture_log,
         t2_between_landing_and_opening, t2_read_every_opening,
         t3_landings_close, t3_only_one, t3_app_refresh_meanwhile, t3_sleep, t4_term, t4_fallback]


def supported():
    """True when the probe opens the sheet: a refresh with top=40 and A2 for a Glance swipe."""
    r = run('support', PROBE, ['wait 200'] + swipe_lines(300, 0, 200), glance=PIC)
    return any(d.get('top') == BAR and d.get('wf') == 'A2' for d in r.refreshes())


def main():
    missing = [p for p in (PROBE, TERM, os.path.join(SRC_SHELL_DIR, 'panel.bit'),
                           os.path.join(SRC_SHELL_DIR, 'font.json')) if not os.path.exists(p)]
    if missing:
        print('missing (build them with apps/build.sh sim, desk/build.sh): ' + ', '.join(missing))
        return 2
    if not supported():
        check('the stand-ins know the Glance sheet (else nothing can be tested)', False,
              'a refresh with top=40, A2 for a Glance swipe', 'none')
        print(f'{CHECKS} checks, {len(FAILS)} failed')
        return 2
    want = sys.argv[1:]
    tests = [t for t in TESTS if not want or any(t.__name__.startswith(w) for w in want)]
    for t in tests:
        try:
            t()
        except Exception as e:  # a crash in one test is a failed check, not the end of the run
            check(f'{t.__name__}: runs without an exception', False, 'no exception', f'{type(e).__name__}: {e}')
    for n in NOTES:
        print('NOTE ' + n)
    if FAILS:
        common.keep_work(WORK)
        print(f'outputs and dumps kept in {WORK}')
    print(f'{CHECKS} checks, {len(FAILS)} failed')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
