#!/usr/bin/env python3
"""More: does every row and every entry in the bottom line open its own program, with and without the tests that come and go?"""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
bad = n = 0
def go(there, x, y, shot=None):
    td = tempfile.mkdtemp(prefix='more-')
    for d in 'bin root/apps tmp run etc mnt/us usr/local/bin'.split(): os.makedirs(os.path.join(td, d), exist_ok=True)
    for a in there:
        for w in ('root/apps', 'bin'): # More looks in the first, the stand-in starts programs only from the second
            p = os.path.join(td, w, a); open(p, 'w').write(f'#!/bin/sh\necho {a} >> {td}/told\n'); os.chmod(p, 0o755)
    s = 'wait 500\n' + (f'dump {shot}\n' if shot else '') + f'tap {x} {y}\nwait 900\n'
    p = subprocess.run([os.path.join(HERE, 'out/sim-more')], input=s, capture_output=True, text=True, env=dict(os.environ, INK_SHELL_DIR=os.path.join(HERE, '../desk/out'), SIM_ROOT=td), timeout=60)
    return p.returncode, open(td + '/told').read().split() if os.path.exists(td + '/told') else []
SCENES, TRIAL = ['sketch', 'wifi', 'video', 'illusions'], ['chalk', 'waves', 'ghosting-rub', 'ghosting-film']
for k in range(5):
    trial = TRIAL[:k]; w = 1072 // (k + 1)
    for i, want in enumerate(SCENES + trial[:1] + ['inkwell'] + trial[1:]):
        x, y = (500, 200 + i * 295 + 60) if i < 4 else ((i - 4) * w + 80, 1392)
        rc, got = go(SCENES + trial, x, y) # chalk stands before Inkwell's home, the others behind it
        n += 1
        if (rc == 14 and not got) if want == 'inkwell' else (got == [want] and rc == 0): continue
        bad += 1; print('FAIL', trial, 'tap', (x, y), 'wanted', want, 'got', got, rc)
if len(sys.argv) > 1: go(SCENES + TRIAL, 5, 5, sys.argv[1])
print(f'{n} checks, {bad} failed'); sys.exit(bad > 0)
