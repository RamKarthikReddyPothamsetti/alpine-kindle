#!/usr/bin/env python3
"""The waveform page, round 2 (apps/waves/waves.c): does it ask our pulses only for changes that own.py has proven, and does every strip end clean and in the right place?"""
import os, re, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, '../tools/wave'))
import own
bad = n = 0
def ok(what, good, more=''):
    global bad, n
    n += 1
    if not good: bad += 1; print('FAIL', what, str(more)[:300])
SRC = open(os.path.join(HERE, 'waves/waves.c')).read()
ORDER = [[int(x) for x in m.split(',')] for m in re.findall(r'\{(\d, \d, \d, \d)\}\}', SRC)]
WAY = [(int(a), int(b), int(c)) for a, b, c in re.findall(r'\{"[^"]+", (\d+), (-?\d+), (\d+)\}', SRC)]
ok('four pages, each with all four ways', len(ORDER) == 4 and all(sorted(o) == [0, 1, 2, 3] for o in ORDER), ORDER)
ok('a picture is never sent before the one before can be done', all(ms >= own.frames_fast(p) * 11.76 + 20 for p, told, ms in WAY[1:]), WAY)
def go(script):
    td = tempfile.mkdtemp(prefix='waves-')
    for d in 'root tmp run etc mnt/us sys/class/power_supply/max77696-battery'.split(): os.makedirs(os.path.join(td, d), exist_ok=True)
    e = dict(os.environ, INK_SHELL_DIR=os.path.join(HERE, '../desk/out'), SIM_ROOT=td, TZ='UTC', WAVES_NO_LOAD='1', WAVES_USED='/tmp/used')
    p = subprocess.run([os.path.join(HERE, 'out/sim-waves')], input='\n'.join(x.strip().replace('TD', td) for x in script.split(';')) + '\n', capture_output=True, text=True, env=e, timeout=90)
    return td, p
def picture(td, name):
    b = open(os.path.join(td, name), 'rb').read(); h = re.match(rb'P5\s+(\d+)\s+(\d+)\s+255\s', b); return int(h[1]), b[h.end():]
def part(pic, w, x0, y0, x1, y1): return b''.join(pic[y * w + x0:y * w + x1] for y in range(y0, y1))
NEXT = 'tap 880 1400; wait 900; '
MOVE = 'tap 500 600; wait 1300; dump TD/%s-mid; wait 2600; dump TD/%s; '
drag = 'swipe 500 1100 500 300 700; wait 1200; dump TD/%s; '
td, p = go('wait 900; dump TD/start; ' + MOVE % ('a', 'a') + 'tap 500 600; wait 4000; dump TD/back; tap 130 1300; tap 640 1300; ' + NEXT + MOVE % ('b', 'b') + NEXT + drag % 'c1' + 'tap 400 1300; wait 900; ' + drag % 'c2' + 'swipe 500 400 500 1100 400; wait 1000; tap 640 1300; wait 900; ' + drag % 'c3' +
           'tap 250 1400; ' + NEXT + drag % 'd1' + 'tap 400 1300; wait 900; ' + drag % 'd2' + NEXT + 'dump TD/end; swipe 5 700 700 700 200; wait 500')
ok('it ends well', p.returncode == 0 and 'ERROR' not in p.stderr and 'runtime error' not in p.stderr, p.stderr[-300:])
strip = lambda pic, w, b: part(pic, w, 96, 122 + b * 280, 1072, 122 + b * 280 + 272)
soft, black_white, moving = {0, 0x55, 0xAA, 0xFF}, {0, 0xFF}, {0, 0x10, 0xE0, 0xFF}
for s, f in ((0, 'a'), (1, 'b')):
    w, pic = picture(td, f); _, mid = picture(td, f + '-mid'); _, first = picture(td, 'start')
    ours = [strip(pic, w, b) for b in range(4) if ORDER[s][b]]
    ok('page %d: our three strips show the same at rest' % (s + 1), ours[0] == ours[1] == ours[2])
    for b in range(4):
        k = ORDER[s][b]
        ok('page %d, strip %d: at rest only greys that belong there' % (s + 1, b + 1), set(strip(pic, w, b)) == (soft if k else black_white), sorted(set(strip(pic, w, b))))
        ok('page %d, strip %d: moving only what our pulses know' % (s + 1, b + 1), set(strip(mid, w, b)) <= (moving if k else black_white), sorted(set(strip(mid, w, b))))
        if not s: ok('page 1, strip %d: it has moved' % (b + 1), strip(pic, w, b) != strip(first, w, b))
_, back = picture(td, 'back'); ok('page 1: and back again to the first rows', all(strip(back, w, b) == strip(first, w, b) for b in range(4)))
pages = [part(picture(td, f)[1], w, 0, 122, 1072, 1242) for f in ('c1', 'c2', 'c3', 'd1', 'd2')]
ok('the page under the finger rests with the right greys', [set(x) == (soft if ORDER[2 + (i > 2)][(0, 1, 2, 0, 1)[i]] else black_white) for i, x in enumerate(pages)] == [True] * 5, [sorted(set(x)) for x in pages])
used = [tuple(map(int, l.split())) for l in open(os.path.join(td, 'tmp/used'))] if os.path.exists(os.path.join(td, 'tmp/used')) else []
ok('all three of our ways were used', {u[0] for u in used} == {10, 13, 16}, used)
for pushes, a, b, how in used:
    num = own.numbers(pushes); known = a in num and b in num
    ok('%d pushes, %d to %d: known' % (pushes, a, b), known)
    if not known: continue
    if how & 1: ok('%d pushes, %d to %d while moving: proven' % (pushes, a, b), b in (own.TO_WHITE[a], own.to_black(pushes)[a]) and (a == b or abs(num[b] - num[a]) < own.frames_fast(pushes)), (a, b))
    if how & 2: ok('%d pushes, %d to %d settling: proven' % (pushes, a, b), a == b or abs(num[b] - num[a]) < own.frames_rest(pushes), (a, b))
sent = re.findall(r'refresh [^\n]*', p.stdout + p.stderr)
log = open(os.path.join(td, 'root/waves.log')).read().splitlines() if os.path.exists(os.path.join(td, 'root/waves.log')) else []
names = re.findall(r'\{"([^"]+)", \d+, -?\d+, \d+\}', SRC)
ok('four lines of picks', len(log) == 4, log)
if len(log) == 4:
    ok('page 1: number 1 best, number 3 second', log[0].endswith(f'1. {names[ORDER[0][0]]}; 2. {names[ORDER[0][2]]}'), log[0])
    ok('page 3: the way on show is the pick', log[2].endswith('best: ' + names[ORDER[2][2]]), log[2])
print(f'{n} checks, {bad} failed ({len(used)} kinds of change, {len(sent)} refreshes)'); sys.exit(bad > 0)
