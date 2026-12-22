#!/usr/bin/env python3
"""The waveform page, round 2 (apps/waves/waves.c): does it ask our pulses only for changes that own.py has proven, do both halves end clean and on the same rows, and does the right one win?"""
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
ok('two grounds, each with all four ways', len(ORDER) == 2 and all(sorted(o) == [0, 1, 2, 3] for o in ORDER), ORDER)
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
ANS = {'up': 'tap 190 1340', 'same': 'tap 536 1340', 'low': 'tap 870 1340'}
def duels(orders, answers):
    """What must happen: the pairs (above, below) in turn, and the winner of each ground."""
    pairs, wins, a = [], [], iter(answers)
    for o in orders:
        best = o[0]
        for k in range(3):
            pair = (best, o[k + 1]) if k % 2 == 0 else (o[k + 1], best)
            pairs.append(pair); x = next(a)
            if x != 'same': best = pair[x == 'low']
        wins.append(best)
    return pairs, wins
SAID = ['low', 'same', 'up', 'up', 'low', 'low']
pairs, wins = duels(ORDER, SAID)
script = 'wait 900; dump TD/first; '
for i, a in enumerate(SAID):
    script += f'down 500 1100; wait 40; move 500 1000; wait 130; move 500 850; wait 130; move 500 700; wait 130; dump TD/mid{i}; move 500 600; wait 300; up; wait 900; dump TD/rest{i}; '
    if i == 0: script += 'swipe 500 1100 500 500 150; wait 3500; dump TD/flick; '
    script += ANS[a] + '; wait 900; '
td, p = go(script + 'dump TD/end; swipe 5 700 700 700 200; wait 500')
ok('it ends well', p.returncode == 0 and 'ERROR' not in p.stderr and 'runtime error' not in p.stderr, p.stderr[-300:])
half = lambda pic, w, b: part(pic, w, 0, 122 + b * 568, 1072, 122 + b * 568 + 556)
soft, black_white, moving = {0, 0x55, 0xAA, 0xFF}, {0, 0xFF}, {0, 0x10, 0xE0, 0xFF}
two = lambda x: bytes(255 if v >= 0x98 else 0 for v in x)
for i, pair in enumerate(pairs):
    w, rest = picture(td, 'rest%d' % i); _, mid = picture(td, 'mid%d' % i)
    for b, k in enumerate(pair):
        ok('duel %d, half %d: at rest only greys that belong there' % (i + 1, b + 1), set(half(rest, w, b)) == (soft if k else black_white), sorted(set(half(rest, w, b))))
        ok('duel %d, half %d: moving only what our pulses know' % (i + 1, b + 1), set(half(mid, w, b)) <= (moving if k else black_white), sorted(set(half(mid, w, b))))
    a, b = half(rest, w, 0), half(rest, w, 1); differ = sum(x != y for x, y in zip(two(a), two(b))) / len(a)
    ok('duel %d: both halves rest on the same rows' % (i + 1), differ < .02, differ)
    ok('duel %d: the text has moved' % (i + 1), half(rest, w, 0) != half(mid, w, 0) or i)
w, first = picture(td, 'first'); _, r0 = picture(td, 'rest0'); _, fl = picture(td, 'flick')
def rows(pic): return [pic[y * w:(y + 1) * w].count(0) > 0 for y in range(122, 678)]
def moved(a, b, lo, hi):
    A, B = half(a, w, 0), half(b, w, 0); good = []
    for d in range(lo, hi, 1):
        n = (556 - d) * 1072
        if n > 50000 and A[d * 1072:d * 1072 + n:97] == B[:n:97]: good.append(d)
    return good
k0 = pairs[0][0]
ok('the paper follows the finger dot for dot (500 up)', moved(first, r0, 480, 520) == [500], moved(first, r0, 1, 540))
ok('a flick runs on after the finger has left', half(fl, w, 0) != half(r0, w, 0) and not moved(r0, fl, 1, 540), moved(r0, fl, 1, 540))
used = [tuple(map(int, l.split())) for l in open(os.path.join(td, 'tmp/used'))] if os.path.exists(os.path.join(td, 'tmp/used')) else []
ok('the ways of all duels were used', {u[0] for u in used} == {WAY[k][0] for q in pairs for k in q if k}, used)
for pushes, a, b, how in used:
    num = own.numbers(pushes); known = a in num and b in num
    ok('%d pushes, %d to %d: known' % (pushes, a, b), known)
    if not known: continue
    if how & 1: ok('%d pushes, %d to %d while moving: proven' % (pushes, a, b), b in (own.TO_WHITE[a], own.to_black(pushes)[a]) and (a == b or abs(num[b] - num[a]) < own.frames_fast(pushes)), (a, b))
    if how & 2: ok('%d pushes, %d to %d settling: proven' % (pushes, a, b), a == b or abs(num[b] - num[a]) < own.frames_rest(pushes), (a, b))
sent = re.findall(r'refresh [^\n]*', p.stdout + p.stderr)
log = open(os.path.join(td, 'root/waves.log')).read().splitlines() if os.path.exists(os.path.join(td, 'root/waves.log')) else []
names = re.findall(r'\{"([^"]+)", \d+, -?\d+, \d+\}', SRC)
ok('one line for each duel', len(log) == 6, log)
WORD = {'up': 'BETTER THAN', 'same': 'SAME AS', 'low': 'WORSE THAN'}
for i, l in enumerate(log): ok('duel %d is written down right' % (i + 1), l.endswith(f'{names[pairs[i][0]]} {WORD[SAID[i]]} {names[pairs[i][1]]}'), l)
print(f'{n} checks, {bad} failed ({len(used)} kinds of change, {len(sent)} refreshes)'); sys.exit(bad > 0)
