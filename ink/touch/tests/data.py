#!/usr/bin/env python3
"""His recorded typing and slides (apps/tests/real-*.json) as a C header: {ms, x, y}, x -1 = lifted. One touch stays one touch, also where the panel joined two taps."""
import json, sys
from pathlib import Path
at = Path(sys.argv[1])
typing, letters = [], []
for one in json.loads((at / 'real-typing.json').read_text()):
    t, run = 0, []
    for word in (line.split() for line in one['touches']):
        if not word: continue
        if word[0] == 'wait': t += float(word[1])
        elif word[0] == 'up': run.append((t, -1, 0))
        else: run.append((t, int(word[1]), int(word[2])))
    typing.append(run), letters.append(sum(a != b for a, b in zip(one['text'], ' ' + one['text'])))  # two of one letter stay one tap on a page
slides = [[(p[0], p[1], p[2]) for p in s['points']] + [(s['points'][-1][0] + 22, -1, 0)] for s in json.loads((at / 'real-slides.json').read_text())['slides']]
print('typedef struct { double t; int x, y; } point;')
def out(name, runs):
    flat = [p for r in runs for p in r]
    print(f'static const point {name}[] = {{' + ','.join('{%g,%d,%d}' % p for p in flat) + '};')
    print(f'static const int {name}_n[] = {{' + ','.join(str(len(r)) for r in runs) + '};')
out('typing', typing), out('slides', slides)
print('static const int typing_letters[] = {' + ','.join(map(str, letters)) + '};')
