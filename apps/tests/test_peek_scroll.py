#!/usr/bin/env python3
"""Repair 2: scrolling a hidden-bar page while the peek bar is up must not restore stale top rows.
Needs apps/out/sim-books (apps/build.sh simapp books) and desk/out. Standard library only."""
import json
import os
import re
import subprocess
import sys
import tempfile

import common
from common import W, H

BOOKS = os.path.join(common.SIM_DIR, 'sim-books')
WORK = common.work_dir('peekscroll')
SHELL = common.shell_copy(WORK, 'shell')
CHECKS, FAILS = 0, []


def check(name, ok, expected=None, got=None):
    global CHECKS
    CHECKS += 1
    if not ok:
        FAILS.append(name)
        print('FAIL ' + name + ('' if expected is None else f': expected {expected}; got {got}'), flush=True)
    return ok


def make_root():
    root = tempfile.mkdtemp(prefix='root-', dir=WORK)
    for d in ('bin', 'tmp', 'etc', 'run', 'proc', 'sys', 'mnt/us/documents', 'mnt/us/linux', 'root/apps'):
        os.makedirs(os.path.join(root, d), exist_ok=True)
    os.symlink(os.path.abspath(os.path.join(common.APPS, 'sim', 'fake-mutool.py')), os.path.join(root, 'bin', 'mutool'))
    with open(os.path.join(root, 'mnt/us/documents/alice.epub'), 'w') as f:
        f.write(json.dumps({'pages': 12, 'reflow': 1, 'title': 'Alice', 'author': 'L'}) + '\n')
    open(os.path.join(root, 'mnt/us/linux/books.scroll'), 'w').close()
    return root


def run(root, script):
    env = {**os.environ, 'INK_SHELL_DIR': SHELL, 'INK_SHOT_DIR': os.path.join(root, 'tmp'), 'SIM_ROOT': root, 'TZ': 'Asia/Kolkata'}
    env.pop('INK_NO_SHELL', None)
    p = subprocess.run([BOOKS], input='\n'.join(script) + '\n', text=True, capture_output=True, env=env, timeout=45)
    return p


def load(root, name):
    return common.load_pgm(os.path.join(root, 'tmp', name + '.pgm'))


def dump(root, name):
    return f'dump {os.path.join(root, "tmp", name + ".pgm")}'


if not os.path.exists(BOOKS):
    print(f'{BOOKS} is missing: run apps/build.sh simapp books')
    print('0 checks, 1 failed')
    sys.exit(2)

root = make_root()
scroll = lambda root: ['down 500 900', 'wait 20', 'move 500 600', 'wait 20', 'up', 'wait 500', dump(root, 'scrolled'), 'wait 3100', dump(root, 'after')]
script = ['wait 100', dump(root, 'lib'), 'tap 400 270', 'wait 250', dump(root, 'read'),
          'down 500 0', 'wait 20', 'move 500 60', 'wait 20', 'up', 'wait 100', dump(root, 'peek')] + scroll(root)
p = run(root, script)
err = p.stderr
check('no sanitizer error', not re.search(r'AddressSanitizer|runtime error', err), 'clean stderr', err[-300:])
check('process exits 0', p.returncode == 0, 0, p.returncode)
read, peek, scrolled, after = (load(root, n) for n in ('read', 'peek', 'scrolled', 'after'))
root2 = make_root()
script2 = ['wait 100', dump(root2, 'lib'), 'tap 400 270', 'wait 250', dump(root2, 'read'), 'wait 140'] + scroll(root2)
p2 = run(root2, script2)
base = load(root2, 'after')
check('baseline run exits 0', p2.returncode == 0 and not re.search(r'AddressSanitizer|runtime error', p2.stderr), 0, p2.returncode)
check('all pictures were dumped', None not in (read, peek, scrolled, after, base))
if None not in (read, peek, scrolled, after, base):
    check('the short pull shows the peek bar', common.pic_diff(peek, read, 0, 39) != '')
    check('the scroll moved the page', common.pic_diff(scrolled, read, 40, H - 1) != '')
    d = common.pic_diff(base, after, 0, H - 1)
    check('after the peek ends the page is the scrolled page, top rows current', d == '', 'rows 0..1447 equal', d)
print('%d checks, %d failed' % (CHECKS, len(FAILS)))
sys.exit(1 if FAILS else 0)
