#!/usr/bin/env python3
"""Repair 1: a finger that goes more than GEST_DEAD away and returns is no tap (Notes Delete drag).
Needs apps/out/sim-notes (apps/build.sh simapp notes) and desk/out. Standard library only."""
import os
import re
import subprocess
import sys
import tempfile

import common

APP = os.path.join(common.SIM_DIR, 'sim-notes')
WORK = common.work_dir('gestdrag')
SHELL = common.shell_copy(WORK, 'shell')
CHECKS, FAILS = 0, []


def check(name, ok, expected=None, got=None):
    global CHECKS
    CHECKS += 1
    if not ok:
        FAILS.append(name)
        print('FAIL ' + name + ('' if expected is None else f': expected {expected}; got {got}'), flush=True)
    return ok


def run(script, files):
    root = tempfile.mkdtemp(prefix='root-', dir=WORK)
    for d in ('bin', 'tmp', 'etc', 'run', 'proc', 'sys', 'mnt/us/notes', 'mnt/us/linux', 'root/apps'):
        os.makedirs(os.path.join(root, d), exist_ok=True)
    for n, b in files.items():
        with open(os.path.join(root, 'mnt/us/notes', n), 'wb') as f:
            f.write(b)
    env = {**os.environ, 'SIM_ROOT': root, 'INK_SHELL_DIR': SHELL, 'INK_SHOT_DIR': os.path.join(root, 'tmp'), 'TZ': 'Asia/Kolkata'}
    env.pop('INK_NO_SHELL', None)
    p = subprocess.run([APP], input=script, text=True, capture_output=True, env=env, timeout=45)
    bad = bool(re.search(r'AddressSanitizer|runtime error', p.stderr))
    return p, root, bad


if not os.path.exists(APP):
    print(f'{APP} is missing: run apps/build.sh simapp notes')
    print('0 checks, 1 failed')
    sys.exit(2)

DRAG = ('down 900 120', 'wait 20', 'move 900 200', 'wait 20', 'move 900 300', 'wait 20',
        'move 900 200', 'wait 20', 'move 900 120', 'wait 20', 'up', 'wait 300')
SCRIPT = '\n'.join(['wait 500', 'tap 400 300', 'wait 1200'] + list(DRAG) + list(DRAG) +
                   ['tap 68 115', 'wait 1200']) + '\n'
NOTE = b'First line\n'
p, root, bad = run(SCRIPT, {'a.txt': NOTE})
check('no sanitizer error', not bad, 'clean stderr', p.stderr[-300:])
check('process exits 0', p.returncode == 0, 0, p.returncode)
left = os.path.exists(os.path.join(root, 'mnt/us/notes/a.txt'))
check('two drags off Delete and back do not delete the note', left, True, sorted(os.listdir(os.path.join(root, 'mnt/us/notes'))))
if left:
    data = open(os.path.join(root, 'mnt/us/notes/a.txt'), 'rb').read()
    check('the note keeps its text', data == NOTE, NOTE, data)
print('%d checks, %d failed' % (CHECKS, len(FAILS)))
sys.exit(1 if FAILS else 0)
