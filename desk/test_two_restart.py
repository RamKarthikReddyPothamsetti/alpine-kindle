#!/usr/bin/env python3
"""Repair 8: two fingers landing together on Desk's Restart must not bypass "Sure?" (Desk).
Runs desk.c's stand-in (sim.h). Standard library only."""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'apps', 'tests'))
import common

WORK = common.work_dir('tworestart')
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
d = os.path.join(WORK, 'run')
os.makedirs(d, exist_ok=True)
script = """after 1000
swipe 400 10 400 75 260
after 1400
down 0 650 430
down 1 660 435
after 100
up 0
up 1
after 1000
power
"""
path = os.path.join(d, 'script.txt')
open(path, 'w').write(script)
env = {**os.environ, 'DESK_SIM_SCRIPT': path, 'INK_SHOT_DIR': os.path.join(d, 'shots')}
p = subprocess.run([exe, shell], env=env, capture_output=True, text=True, timeout=45)
out = p.stdout
taps = [l for l in out.splitlines() if 'tap ' in l and 'restart' in l]
check('only one landing reaches Restart', len(taps) == 1, 1, taps)
check('the twin landing does not confirm Restart (Desk ends 0, not 11)', p.returncode == 0 and 'desk ends with 0' in out,
      (0, 'desk ends with 0'), (p.returncode, out.splitlines()[-2:]))
print('%d checks, %d failed' % (CHECKS, len(FAILS)))
sys.exit(1 if FAILS else 0)
