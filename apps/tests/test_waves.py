#!/usr/bin/env python3
"""The waveform page (apps/waves/waves.c): does each band go out in its own way, with only the greys that way can move, and are the picks saved right?"""
import os, re, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
bad = n = 0
def ok(what, good, more=''):
    global bad, n
    n += 1
    if not good: bad += 1; print('FAIL', what, more)
SRC = open(os.path.join(HERE, 'waves/waves.c')).read()
ORDER = [[int(x) for x in m.split(',')] for m in re.findall(r'\{(\d, \d, \d, \d, \d)\}\}', SRC)]
GREYS = [2, 4, 16, 16, 16]
WAY = [(4, 0), (7, 0), (2, 0), (5, 1), (2, 1)]
ok('six pages, each with all five ways', len(ORDER) == 6 and all(sorted(o) == list(range(5)) for o in ORDER), ORDER)
def go(script):
    td = tempfile.mkdtemp(prefix='waves-')
    for d in 'root tmp run etc mnt/us sys/class/power_supply/max77696-battery'.split(): os.makedirs(os.path.join(td, d), exist_ok=True)
    e = dict(os.environ, INK_SHELL_DIR=os.path.join(HERE, '../desk/out'), SIM_ROOT=td, TZ='UTC')
    p = subprocess.run([os.path.join(HERE, 'out/sim-waves')], input='\n'.join(x.strip().replace('TD', td) for x in script.split(';')) + '\n', capture_output=True, text=True, env=e, timeout=90)
    return td, p
def picture(td, name):
    b = open(os.path.join(td, name), 'rb').read(); h = re.match(rb'P5\s+(\d+)\s+(\d+)\s+255\s', b); return int(h[1]), b[h.end():]
def shades(pic, w, x0, y0, x1, y1): return set(b''.join(pic[y * w + x0:y * w + x1] for y in range(y0, y1)))
allowed = lambda g: {round(i * 255 / (g - 1)) for i in range(g)}
NEXT = 'tap 880 1400; wait 900; '
td, p = go('wait 700; tap 500 600; wait 60; dump TD/a0; wait 1000; dump TD/a; tap 130 1300; tap 540 1300; ' + NEXT + 'tap 500 600; wait 1200; dump TD/b; tap 740 1300; tap 740 1300; ' + NEXT + 'tap 500 600; wait 1200; dump TD/c; ' + NEXT + 'tap 500 600; wait 7200; dump TD/d; tap 500 600; wait 7800; dump TD/d2; ' + NEXT + 'tap 330 1300; wait 900; tap 250 1400; tap 500 600; wait 1200; dump TD/e; ' + NEXT + 'dump TD/f; ' + NEXT)
ok('it ends well', p.returncode == 0 and 'ERROR' not in p.stderr and 'runtime error' not in p.stderr, p.stderr[-400:])
for s, f in enumerate('abcd'):
    w, pic = picture(td, f)
    for b in range(5):
        got = shades(pic, w, 96, 122 + b * 224, 1072, 122 + b * 224 + 218)
        ok(f'page {s + 1}, band {b + 1}: only greys its way can move', got <= allowed(GREYS[ORDER[s][b]]) and len(got) > 1, sorted(got)[:20])
for s, now, f in ((4, 1, 'e'), (5, 0, 'f')):
    w, pic = picture(td, f); got = shades(pic, w, 0, 122, 1072, 1242)
    ok(f'page {s + 1}: only greys its way can move', got <= allowed(GREYS[ORDER[s][now]]) and len(got) > 1, sorted(got)[:20])
log = open(os.path.join(td, 'root/waves.log')).read().splitlines() if os.path.exists(os.path.join(td, 'root/waves.log')) else []
names = re.findall(r'\{"([^"]+)", (?:WF_\w+), \d, \d+, \d+\}', SRC)
ok('six lines of picks', len(log) == 6, log)
if len(log) == 6:
    ok('page 1: number 1 best, number 3 second', log[0].endswith(f'1 taps: 1. {names[ORDER[0][0]]}; 2. {names[ORDER[0][2]]}'), log[0])
    ok('page 2: a number tapped twice is no pick', log[1].endswith('none'), log[1])
    ok('page 5: the way on show is the pick', log[4].endswith('best: ' + names[ORDER[4][1]]), log[4])
out = p.stdout + p.stderr
sent = re.findall(r'(?:refresh|send|update)[^\n]*', out)
name = {4: 'A2', 7: '?', 2: 'GC16', 5: 'GL16'} # the stand-in has no name for DU4
first = [re.search(r'wf=(\S+) full=(\d)', l).groups() for l in sent if 'left=96' in l][:5]
ok('page 1: each band goes out in its own way', first == [(name[WAY[w][0]], str(WAY[w][1])) for w in ORDER[0]], first)
print('\n'.join(sent[:12]) if '-v' in sys.argv else '', end='')
print(f'{n} checks, {bad} failed'); sys.exit(bad > 0)
