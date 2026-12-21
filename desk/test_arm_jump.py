#!/usr/bin/env python3
"""Repair 4: Restart/Power-off "Sure?" uses steady time, not wall clock jumps (Desk).
Runs desk.c's stand-in (sim.h). Standard library only."""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'apps', 'tests'))
import common

WORK = common.work_dir('armjump')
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


def run(tag, script):
    d = os.path.join(WORK, tag)
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, 'script.txt')
    open(path, 'w').write(script)
    env = {**os.environ, 'DESK_SIM_SCRIPT': path, 'INK_SHOT_DIR': os.path.join(d, 'shots')}
    return subprocess.run([exe, shell], env=env, capture_output=True, text=True, timeout=45)


OPEN = 'after 1000\nswipe 400 10 400 75 260\n'
ARM = 'after 1400\ntap 329 216\n'
# Back 10 minutes after arming: the 5 s timeout still runs in steady time, so the 2nd tap re-arms.
s_back = OPEN + ARM + 'after 500\njump -600000\nafter 5200\ntap 329 216\nafter 1000\npower\n'
r = run('back', s_back)
out = r.stdout
parts = [l for l in out.splitlines() if 'what=buttons' in l]
check('backward jump: first tap arms, timeout disarms, second tap arms again (no exit 11)',
      r.returncode == 0 and 'desk ends with 0' in out and len(parts) >= 3, (0, 'desk ends with 0', '>=3 buttons parts'),
      (r.returncode, out.splitlines()[-3:], len(parts)))
# Forward jump 10 minutes after arming: 1 s in steady time has passed, so the 2nd tap still confirms (exit 11).
s_fwd = OPEN + ARM + 'after 1000\njump 600000\nafter 1000\ntap 329 216\nafter 1000\npower\n'
r = run('fwd', s_fwd)
out = r.stdout
check('forward jump: a second tap 2 s after arming still confirms Restart (exit 11)',
      r.returncode == 11 and 'desk ends with 11' in out, (11, 'desk ends with 11'), (r.returncode, out.splitlines()[-2:]))
print('%d checks, %d failed' % (CHECKS, len(FAILS)))
sys.exit(1 if FAILS else 0)
