#!/usr/bin/env python3
"""Self-written checks of apps/more on the Mac stand-in: what is listed, what is started, which exit codes go on."""
import os, stat, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); APPS = os.path.dirname(HERE)
EXE = os.path.join(os.environ.get('SIM_DIR', APPS + '/out'), 'sim-more'); sys.path.insert(0, APPS + '/tests')
import common
bad = total = 0
def check(name, ok, got=''):
    global bad, total; total += 1; bad += not ok
    if not ok: print('FAIL', name, '\n   ', got)
def run(installed, lines, code=0):
    with tempfile.TemporaryDirectory() as d:
        for p in installed:
            for q in (d + p, d + '/bin/' + os.path.basename(p)):  # the stand-in runs DIR/bin/NAME for every path
                os.makedirs(os.path.dirname(q), exist_ok=True)
                open(q, 'w').write(f'#!/bin/sh\necho "started {p}" >> "{d}/log"\nexit {code}\n'); os.chmod(q, 0o755)
        s = d + '/script'; open(s, 'w').write('\n'.join(lines) + '\n')
        r = subprocess.run([EXE], stdin=open(s), env=dict(os.environ, SIM_ROOT=d, INK_SHELL_DIR=common.SHELL_SRC), capture_output=True, text=True, timeout=30)
        log = open(d + '/log').read().split('\n')[:-1] if os.path.exists(d + '/log') else []
        return r.returncode, log, r.stdout + r.stderr
def tap(i, n=3):
    y = 400 + 380 * i if i < n else 259 + 380 * n
    return f'tap 500 {y}'
HEAD = int(os.environ.get('HEADER_H', 150))
OURS = ['/root/apps/' + n for n in ('sketch', 'wifi', 'video')]
for i, p in enumerate(OURS):
    c, log, out = run(OURS, ['wait 500', tap(i), 'wait 800', 'tap 68 115', 'wait 500'])
    check(f'row {i} starts {p}, and Back ends with 0', c == 0 and log == [f'started {p}'], (c, log, out[-300:]))
for code in (10, 11, 12, 13):
    c, log, out = run(OURS, ['wait 500', tap(0), 'wait 800'], code)
    check(f'exit code {code} goes on', c == code and len(log) == 1, (c, log, out[-300:]))
for code in (0, 1, 127):
    c, log, out = run(OURS, ['wait 500', tap(0), 'wait 800', tap(1), 'wait 800', 'tap 68 115', 'wait 500'], code)
    check(f'after exit code {code} the list goes on', c == 0 and len(log) == 2, (c, log, out[-300:]))
c, log, out = run(OURS, ['wait 500', tap(3), 'wait 500']); check("Inkwell's home screen: 14", c == 14 and not log, (c, log, out[-300:]))
c, log, out = run([], ['wait 500', tap(0, 0), 'wait 500']); check('nothing installed: only that row', c == 14, (c, out[-300:]))
old = ['/usr/local/bin/sketch', '/usr/local/bin/wifi']
c, log, out = run(old, ['wait 500', tap(0, 2), 'wait 800', 'tap 68 115', 'wait 500']); check("without ours, Inkwell's app", log == ['started /usr/local/bin/sketch'], (c, log, out[-300:]))
c, log, out = run(OURS, ['wait 500', 'swipe 200 600 700 610 200', 'wait 500']); check('swipe right: back', c == 0 and not log, (c, log, out[-300:]))
c, log, out = run(OURS, ['wait 500', f'down 500 300', 'wait 50', 'move 500 360', 'wait 50', 'up', 'wait 500', 'tap 68 115', 'wait 300']); check('a moved finger starts nothing', c == 0 and not log, (c, log, out[-300:]))
c, log, out = run(OURS, ['wait 500', 'swipe 500 1440 500 1200 200', 'wait 500']); check('swipe up from the bottom: Go Home', c == 13, (c, out[-300:]))
c, log, out = run(OURS, ['wait 500', tap(0), 'wait 800', 'tap 68 115', 'wait 500'])
lines = out.splitlines()
bar_after = sum(l.startswith('refresh top=0 bottom=39 ') for l in lines) >= 2
check('top bar repainted after a child returns', bar_after, out[-500:])
src = open(os.path.join(APPS, 'more', 'more.c')).read()
body = src[src.index('static int run'):src.index('int main')]
check('run() checks for a missing path before fork', 'if (!path)' in body and body.index('if (!path)') < body.index('fork()'), body[:160])
print(f'{total} checks, {bad} failed (self-written)'); sys.exit(bad > 0)
