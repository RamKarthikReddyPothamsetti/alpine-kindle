#!/usr/bin/env python3
"""His recorded typing and slides (apps/tests/real-*.json) as a C header, moved onto the new keys: x stays, the rows of 96 dots (typing) and 104 dots (slides)
become the 94 of ink/keys. {ms, x, y}, x -1 = lifted. A touch stays as the panel sent it, also where it joined two taps."""
import json, sys
from pathlib import Path
at = Path(sys.argv[1])
UPPER, STEP = 984, 94                     # the middle of the upper row of letters, from row to row: ink/keys/layout.h
typed = lambda y: round(UPPER + (int(y) - 1081) * STEP / 96)
slid = lambda y: round(UPPER + (int(y) - 1053) * STEP / 104)
print('typedef struct { double t; int x, y; } point;')
typing = json.loads((at / 'real-typing.json').read_text())
runs = []
for one in typing:
    t, run = 0, []
    for w in (l.split() for l in one['touches']):
        if not w: continue
        if w[0] == 'wait': t += float(w[1])
        elif w[0] == 'up': run.append((t, -1, 0))
        else: run.append((t, int(w[1]), typed(w[2])))
    runs.append(run)
slides = json.loads((at / 'real-slides.json').read_text())['slides']
paths = [[(p[0], p[1], slid(p[2])) for p in s['points']] + [(max(s['ms'], s['points'][-1][0] + 1), -1, 0)] for s in slides]
def out(name, runs):
    print(f'static const point {name}[] = {{' + ','.join('{%g,%d,%d}' % p for r in runs for p in r) + '};')
    print(f'static const int {name}_n[] = {{' + ','.join(str(len(r)) for r in runs) + '};')
out('typing', runs), out('slides', paths)
print('static const char *const typing_text[] = {' + ','.join(json.dumps(o['text']) for o in typing) + '};')
print('static const struct { const char *word; int set; } slides_word[] = {' + ','.join('{"%s", %d}' % (s['word'], s['set']) for s in slides) + '};')
