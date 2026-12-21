#!/usr/bin/env python3
"""Repair 3: a backward wall-clock jump after a screenshot must not swallow later taps (Desk).
Runs desk.c's stand-in (sim.h). Standard library only."""
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'apps', 'tests'))
import common

WORK = common.work_dir('settlejump')
CHECKS, FAILS = 0, []


def check(name, ok, expected=None, got=None):
    global CHECKS
    CHECKS += 1
    if not ok:
        FAILS.append(name)
        print('FAIL ' + name + ('' if expected is None else f': expected {expected}; got {got}'), flush=True)
    return ok


exe, err = common.desk_sim(WORK)
if err:
    print("FAIL Desk's stand-in builds\n" + err[-1500:])
    print('0 checks, 1 failed')
    sys.exit(1)
shell = common.shell_copy(WORK, 'pictures')
shutil.copy(os.path.join(common.SHELL_SRC, 'house.bin'), shell)
dirn = os.path.join(WORK, 'run')
os.makedirs(dirn, exist_ok=True)
script = """installed /root/apps/ai
app 0 500
after 1000
down 0 300 600
after 20
down 1 500 620
after 20
move 0 300 680
after 20
move 1 500 700
after 20
up 0
after 5
up 1
after 150
jump -600000
after 1000
tap 268 346
after 1500
power
"""
path = os.path.join(dirn, 'script.txt')
open(path, 'w').write(script)
env = {**os.environ, 'DESK_SIM_SCRIPT': path, 'INK_SHOT_DIR': os.path.join(dirn, 'shots')}
p = subprocess.run([exe, shell], env=env, capture_output=True, text=True, timeout=45)
out = p.stdout
check('screenshot was taken before the jump', 'shot ' in out and 'shot failed' not in out, 'a shot line', [l for l in out.splitlines() if 'shot' in l][:3])
check('the tap after the backward jump reaches AI', 'tap 536,692 on home: Sonnet' in out and 'start /root/apps/ai' in out, 'AI tap and start lines', [l for l in out.splitlines() if 'tap ' in l or 'start ' in l][-4:])
check('the screen shows Home again after AI returns', any('picture=home' in l and l.startswith('[') and int(l.split(']')[0][1:]) > 1500 for l in out.splitlines() if '] screen' in l), 'picture=home after the app', [l for l in out.splitlines() if 'screen' in l])
check('Desk ends normally', p.returncode == 0 and 'desk ends with 0' in out, (0, 'desk ends with 0'), (p.returncode, out.splitlines()[-2:]))
print('%d checks, %d failed' % (CHECKS, len(FAILS)))
sys.exit(1 if FAILS else 0)
