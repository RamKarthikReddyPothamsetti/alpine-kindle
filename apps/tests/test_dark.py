#!/usr/bin/env python3
"""Tests for dark mode: state file, panel switch, sleep/restart, pictures and flash counters.

    python3 apps/tests/test_dark.py [--part K/N] [NAME ...]

Standard library only. Stand-ins come from SIM_DIR (default apps/out). Each app and Desk are run in their own SIM_ROOT.
Prints failed checks and ends with "N checks, M failed".
"""
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import zlib

import common
from common import W, H, BAR

WORK = common.work_dir('dark')
SHELL = common.shell_copy(WORK, 'shell')
shutil.copy(os.path.join(common.SHELL_SRC, 'house.bin'), SHELL)
SIM = common.SIM_DIR
APPS = ['notes', 'books', 'web', 'files', 'wifi', 'settings', 'sketch', 'more', 'term']
CHECKS = 0
FAILS = []
LAST = ''


def check(name, ok, expected=None, got=None):
    global CHECKS
    CHECKS += 1
    if not ok:
        msg = name if expected is None and got is None else f'{name}: expected {expected}; got {got}'
        FAILS.append(msg)
        print('FAIL ' + msg + (f'\n     repeat: {LAST}' if LAST else ''), flush=True)
    return bool(ok)


def near(a, b, tol=0.001):
    return abs(a - b) <= tol


# ---- stand-in output ---------------------------------------------------------------------------------------------

APP_RE = re.compile(r'^refresh top=(\d+) bottom=(\d+) left=(\d+) right=(\d+) wf=(A2|DU|GC16|GL16) full=([01]) wait=([01])( inv=1)?$')


def app_refreshes(lines):
    out = []
    for i, l in enumerate(lines):
        if not l.startswith('refresh '):
            continue
        m = APP_RE.match(l)
        if not check(f'refresh line has the agreed form: {l}', m is not None):
            continue
        out.append({'i': i, 'line': l, 'top': int(m[1]), 'bottom': int(m[2]), 'left': int(m[3]),
                    'right': int(m[4]), 'wf': m[5], 'full': int(m[6]), 'wait': int(m[7]), 'inv': bool(m[8])})
    return out


def all_inv(tag, rs, want):
    bad = [r['line'] for r in rs if r['inv'] != want]
    return check(f'{tag}: every update has inv={"1" if want else "none"}', not bad,
                 f'inv={1 if want else 0}', bad[:3])


# ---- roots and running apps --------------------------------------------------------------------------------------

def make_root(app):
    root = tempfile.mkdtemp(prefix=f'{app}-', dir=WORK)
    for d in ('bin', 'tmp', 'etc', 'proc', 'sys', 'root/desk', 'run/own', 'shots',
              'mnt/us/documents', 'mnt/us/notes', 'mnt/us/sketches', 'mnt/us/screenshots',
              'mnt/us/saved', 'mnt/us/linux/reader'):
        os.makedirs(os.path.join(root, d), exist_ok=True)
    for name, src in (('mutool', os.path.join(common.APPS, 'sim', 'fake-mutool.py')),
                      ('wpa_cli', os.path.join(common.APPS, 'sim', 'fake-wpa_cli'))):
        os.symlink(src, os.path.join(root, 'bin', name))
    if app == 'notes':
        open(os.path.join(root, 'mnt/us/notes/hello.txt'), 'w').write('Hello dark world\n')
    elif app == 'books':
        open(os.path.join(root, 'mnt/us/documents/b.epub'), 'w').write(json.dumps({'pages': 8, 'reflow': 1, 'title': 'Dark Book'}) + '\n')
    return root


def dark_root(root, on, saved=True, live=True):
    for path, use in ((os.path.join(root, 'run/own/dark'), live), (os.path.join(root, 'root/desk/dark'), saved)):
        if on and use:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            open(path, 'w').write('1\n')
        elif not on or not use:
            if os.path.exists(path):
                os.remove(path)


def run_app(app, script, root, extra=None, timeout=30):
    global LAST
    prog = os.path.join(SIM, f'sim-{app}')
    env = {k: v for k, v in os.environ.items() if k not in ('INK_NO_SHELL', 'INK_SESSION_DIR')}
    env.update(SIM_ROOT=root, INK_SHELL_DIR=SHELL, INK_SHOT_DIR=os.path.join(root, 'shots'),
               TZ='Asia/Kolkata', INK_SESSION_DIR='/nowhere/x')
    if extra:
        env.update(extra)
    lines = (script if isinstance(script, list) else script.strip().splitlines())
    LAST = common.repro(prog, [], lines, env, root)
    try:
        p = subprocess.run([prog], input='\n'.join(lines) + '\n', env=env, cwd=root, text=True,
                           capture_output=True, timeout=timeout)
        out, err, rc = p.stdout, p.stderr, p.returncode
    except subprocess.TimeoutExpired:
        out, err, rc = '', 'TIMEOUT', None
    bad = any(x in err for x in ('AddressSanitizer', 'UndefinedBehaviorSanitizer', 'runtime error:', 'ERROR:'))
    check(f'{app}: no sanitizer report', not bad, 'clean', err[-200:])
    return out.splitlines(), err, rc


def simple(app):
    if app == 'term':
        return ['out hello', 'wait 400']
    if app == 'wifi':
        return ['wait 2500']
    if app == 'web':
        return ['wait 300']
    return ['wait 150']


PANEL_OPEN = ['down 800 0', 'wait 20', 'move 800 100', 'wait 20', 'up', 'wait 300']
PANEL_OFF = ['tap 500 1000', 'wait 300']


def press(app, what):
    """A tap on a button of the open Control Panel: Web has InkOS's (web/inkpanel.c), the others have the shell's (desk/shell.h, ctl_action_at)."""
    own = os.path.exists(os.path.join(common.APPS, app, 'inkpanel.c'))
    return {'dark': 'tap 232 290', 'sleep': 'tap 720 290'}[what] if own else {'dark': 'tap 350 300', 'sleep': 'tap 413 430'}[what]


# ---- Desk's stand-in ---------------------------------------------------------------------------------------------

DESK = None


def desk_exe():
    global DESK
    if DESK is None:
        exe, err = common.desk_sim(WORK)
        check('Desk stand-in builds with -Wall -Wextra -Werror', not err, 'no message', err[-300:])
        DESK = exe if not err else ''
    return DESK


DESK_SCREEN = re.compile(r'^\[ *(-?\d+)\] screen (\S+) full=(\d) picture=(\S+?)(?: dump=(\d+))?( inv=1)?$')
DESK_PART = re.compile(r'^\[ *(-?\d+)\] part (\S+) rows=(\d+)-(\d+) what=(\S+?)(?: dump=(\d+))?( inv=1)?$')


def run_desk(script, root, shell=None, dumps=False, timeout=30):
    global LAST
    exe = desk_exe()
    if not exe:
        return [], '', None, root
    path = os.path.join(root, 'script.txt')
    text = script if isinstance(script, str) else '\n'.join(script) + '\n'
    open(path, 'w').write(text)
    env = {k: v for k, v in os.environ.items() if k not in ('INK_NO_SHELL',)}
    env.update(SIM_ROOT=root, DESK_SIM_SCRIPT=path, INK_SHOT_DIR=os.path.join(root, 'shots'))
    if dumps:
        env['DESK_SIM_DUMP'] = os.path.join(root, 'dumps')
    LAST = f"cd '{root}' && SIM_ROOT='{root}' DESK_SIM_SCRIPT='{path}' '{exe}' '{shell or SHELL}'"
    try:
        p = subprocess.run([exe, shell or SHELL], env=env, cwd=root, text=True, capture_output=True, timeout=timeout)
        out, err, rc = p.stdout, p.stderr, p.returncode
    except subprocess.TimeoutExpired:
        out, err, rc = '', 'TIMEOUT', None
    bad = any(x in err for x in ('AddressSanitizer', 'UndefinedBehaviorSanitizer', 'runtime error:', 'ERROR:'))
    check('Desk: no sanitizer report', not bad, 'clean', err[-200:])
    ev = []
    for l in out.splitlines():
        m = DESK_SCREEN.match(l)
        if m:
            ev.append({'kind': 'screen', 't': int(m[1]), 'wf': m[2], 'full': int(m[3]), 'pic': m[4],
                       'dump': m[5], 'inv': bool(m[6]), 'line': l})
            continue
        m = DESK_PART.match(l)
        if m:
            ev.append({'kind': 'part', 't': int(m[1]), 'wf': m[2], 'top': int(m[3]), 'bottom': int(m[4]),
                       'what': m[5], 'dump': m[6], 'inv': bool(m[7]), 'line': l})
    return ev, err, rc, out


# ---- all apps: start dark/light, panel switch, sleep, restart -----------------------------------------------------

def t_apps():
    for app in APPS:
        tag = f'{app}'
        # light: no update with the bit
        root = make_root(app)
        lines, err, rc = run_app(app, simple(app), root)
        rs = app_refreshes(lines)
        check(f'{tag}: starts and draws in light mode', rc == 0 and len(rs) >= 2 and lines[-1:] == ['end'], 'end, >=2 refreshes', (rc, lines[-1:], len(rs)))
        all_inv(f'{tag} light', rs, False)
        shutil.rmtree(root, ignore_errors=True)

        # started in dark from the runtime file only
        root = make_root(app)
        dark_root(root, True, saved=False, live=True)
        lines, err, rc = run_app(app, simple(app), root)
        rs = app_refreshes(lines)
        all_inv(f'{tag} started in dark', rs, True)
        check(f'{tag}: end after dark run', lines[-1:] == ['end'], 'end', lines[-1:])
        shutil.rmtree(root, ignore_errors=True)

        # after a restart: saved only; the shell copies it to /run/own/dark
        root = make_root(app)
        dark_root(root, True, saved=True, live=False)
        lines, err, rc = run_app(app, simple(app), root)
        rs = app_refreshes(lines)
        all_inv(f'{tag} after restart', rs, True)
        check(f'{tag}: saved dark copied to /run/own/dark', os.path.exists(os.path.join(root, 'run/own/dark')))
        shutil.rmtree(root, ignore_errors=True)

        # switched in its Control Panel and back; also persists over a restart
        root = make_root(app)
        script = simple(app) + PANEL_OPEN + [press(app, 'dark'), 'wait 300']
        lines, err, rc = run_app(app, script, root)
        rs = app_refreshes(lines)
        toggles = [r for r in rs if r['top'] == 0 and r['bottom'] == H - 1 and r['wf'] == 'GC16' and r['full'] == 1 and r['wait'] == 1]
        check(f'{tag}: panel switch on refreshes the whole screen once', len(toggles) == 1 and toggles[0]['inv'],
              '1 GC16 full=1 wait=1 inv=1', [r['line'] for r in toggles])
        check(f'{tag}: both dark files exist after switching on',
              os.path.exists(os.path.join(root, 'run/own/dark')) and os.path.exists(os.path.join(root, 'root/desk/dark')))
        # restart light state from the saved file: remove /run's file
        if os.path.exists(os.path.join(root, 'run/own/dark')):
            os.remove(os.path.join(root, 'run/own/dark'))
        script = simple(app) + PANEL_OPEN + [press(app, 'dark'), 'wait 300']
        lines, err, rc = run_app(app, script, root)
        rs = app_refreshes(lines)
        toggles = [r for r in rs if r['top'] == 0 and r['bottom'] == H - 1 and r['wf'] == 'GC16' and r['full'] == 1 and r['wait'] == 1]
        check(f'{tag}: panel switch off refreshes the whole screen once without the bit',
              len(toggles) == 1 and not toggles[0]['inv'], '1 GC16 full=1 wait=1, no inv',
              [r['line'] for r in toggles])
        before = [r for r in rs if toggles and r['i'] < toggles[0]['i']]
        after = [r for r in rs if toggles and r['i'] > toggles[0]['i']]
        all_inv(f'{tag} before switching off', before, True)
        all_inv(f'{tag} after switching off', after, False)
        check(f'{tag}: both dark files gone after switching off',
              not os.path.exists(os.path.join(root, 'run/own/dark')) and not os.path.exists(os.path.join(root, 'root/desk/dark')))
        shutil.rmtree(root, ignore_errors=True)

        # after a sleep in the stand-in (panel Sleep): night picture normal, page dark again on wake
        root = make_root(app)
        dark_root(root, True, saved=True, live=True)
        script = simple(app) + PANEL_OPEN + [press(app, 'sleep'), 'wait 200']
        lines, err, rc = run_app(app, script, root)
        rs = app_refreshes(lines)
        try:
            isleep, iwake = lines.index('sleep'), lines.index('wake')
        except ValueError:
            isleep = iwake = -1
        check(f'{tag}: sleep and wake reached the stand-in', isleep >= 0 and iwake > isleep, 'sleep then wake', lines[-8:])
        if isleep >= 0:
            before_sleep = [r for r in rs if r['i'] < isleep]
            after_wake = [r for r in rs if r['i'] > iwake]
            sleep_r = before_sleep[-1] if before_sleep else None
            wake_r = after_wake[0] if after_wake else None
            check(f'{tag}: the sleep picture is a whole-screen GC16 update without the bit',
                  sleep_r is not None and sleep_r['top'] == 0 and sleep_r['bottom'] == H - 1 and sleep_r['wf'] == 'GC16'
                  and sleep_r['full'] == 1 and not sleep_r['inv'], 'whole GC16 full=1, no inv', sleep_r['line'] if sleep_r else None)
            check(f'{tag}: the page comes back dark after the wake',
                  wake_r is not None and wake_r['top'] == 0 and wake_r['bottom'] == H - 1 and wake_r['wf'] == 'GC16'
                  and wake_r['full'] == 1 and wake_r['inv'], 'whole GC16 full=1 inv=1', wake_r['line'] if wake_r else None)
            all_inv(f'{tag} before sleep', before_sleep[:-1], True)
            all_inv(f'{tag} after wake', after_wake[1:], True)
        shutil.rmtree(root, ignore_errors=True)


# ---- Terminal: hidden and shown again -----------------------------------------------------------------------------

def wait_file(path, secs=3):
    end = time.time() + secs
    while time.time() < end:
        if os.path.exists(path):
            return True
        time.sleep(0.02)
    return os.path.exists(path)


def t_hidden():
    # A Unix socket path must stay under 104 bytes on a Mac: use the work folder when it is short enough, else /tmp.
    root = None
    for base in (WORK, '/tmp'):
        try: root = tempfile.mkdtemp(prefix='d-', dir=base)
        except OSError: continue
        if len(os.path.join(root, 'run/alpine/term.sock').encode()) < 104: break
        shutil.rmtree(root, ignore_errors=True); root = None
    if root is None: raise RuntimeError('no short folder for the Terminal socket')
    for d in ('bin', 'tmp', 'etc', 'proc', 'sys', 'root/desk', 'run/own', 'run/alpine',
              'mnt/us/documents', 'mnt/us/linux/reader', 'shots'):
        os.makedirs(os.path.join(root, d), exist_ok=True)
    session = os.path.join(root, 'run/alpine')
    env = {k: v for k, v in os.environ.items() if k not in ('INK_NO_SHELL', 'INK_SESSION_DIR')}
    env.update(SIM_ROOT=root, INK_SHELL_DIR=SHELL, INK_SESSION_DIR=session, INK_SHOT_DIR=os.path.join(root, 'shots'), TZ='Asia/Kolkata')
    prog = os.path.join(SIM, 'sim-term')
    lock = os.path.join(session, 'term.lock')
    sock = os.path.join(session, 'term.sock')
    pid = None
    try:
        def front(script):
            p = subprocess.run([prog], input='\n'.join(script) + '\n', env=env, cwd=root, text=True,
                               capture_output=True, timeout=30)
            return p.stdout.splitlines(), p.stderr, p.returncode
        # start light, then hide with the Home swipe
        lines, err, rc = front(['out hello', 'wait 300', 'tap 500 700', 'wait 500',
                                'swipe 500 1430 500 1000 100', 'wait 100'])
        rs = app_refreshes(lines)
        all_inv('term hidden: first show light', rs, False)
        check('term hidden: session is hidden and alive', wait_file(sock) and os.path.exists(lock), 'socket and lock', (sock, lock))
        if os.path.exists(lock):
            try:
                pid = int(open(lock).read())
            except ValueError:
                pid = None
        # switch dark while hidden
        dark_root(root, True, saved=True, live=True)
        lines, err, rc = front(['wait 500', 'swipe 500 1430 500 1000 100', 'wait 100'])
        rs = app_refreshes(lines)
        check('term hidden: show again after dark was switched on', len(rs) >= 2, '>=2 refreshes', rs)
        all_inv('term hidden: shown dark', rs, True)
        # switch light while hidden again (remove runtime only; hidden reload reads /run/own/dark)
        os.remove(os.path.join(root, 'run/own/dark'))
        lines, err, rc = front(['wait 500', 'swipe 500 1430 500 1000 100', 'wait 100'])
        rs = app_refreshes(lines)
        all_inv('term hidden: shown light again', rs, False)
    finally:
        if pid:
            try:
                os.kill(pid, 9)
            except OSError:
                pass
        shutil.rmtree(root, ignore_errors=True)


# ---- Desk ---------------------------------------------------------------------------------------------------------

def t_desk():
    # started in dark and light; dumps show what the panel shows
    root_l = tempfile.mkdtemp(prefix='desk-l-', dir=WORK)
    root_d = tempfile.mkdtemp(prefix='desk-d-', dir=WORK)
    for r in (root_l, root_d):
        for d in ('run/own', 'root/desk', 'shots'):
            os.makedirs(os.path.join(r, d), exist_ok=True)
    dark_root(root_d, True, saved=True, live=False)
    script = ['clock 15:42', 'after 1000', 'power']
    ev_l, _, rc_l, _ = run_desk(script, root_l, dumps=True)
    ev_d, _, rc_d, _ = run_desk(script, root_d, dumps=True)
    check('Desk light starts with one full flash', rc_l == 0 and ev_l and ev_l[0]['kind'] == 'screen' and ev_l[0]['pic'] == 'home'
          and ev_l[0]['wf'] == 'GC16' and ev_l[0]['full'] == 1 and not ev_l[0]['inv'], 'home, GC16 full=1, no inv', ev_l[:2])
    check('Desk dark starts with one full flash with the bit', rc_d == 0 and ev_d and ev_d[0]['kind'] == 'screen' and ev_d[0]['pic'] == 'home'
          and ev_d[0]['wf'] == 'GC16' and ev_d[0]['full'] == 1 and ev_d[0]['inv'], 'home, GC16 full=1 inv=1', ev_d[:2])
    check('Desk after restart copied saved dark to /run/own/dark', os.path.exists(os.path.join(root_d, 'run/own/dark')))
    try:
        dl = open(os.path.join(root_l, 'dumps/0001.bit'), 'rb').read()
        dd = open(os.path.join(root_d, 'dumps/0001.bit'), 'rb').read()
        check('Desk dump writes what the panel shows (dark = inverted light)', dd == bytes((b ^ 0xFF) for b in dl))
    except OSError as e:
        check('Desk dumps exist', False, 'dumps', e)
    shutil.rmtree(root_l, ignore_errors=True)
    shutil.rmtree(root_d, ignore_errors=True)

    # panel switch on and back, persisted over a restart
    root = tempfile.mkdtemp(prefix='desk-p-', dir=WORK)
    for d in ('run/own', 'root/desk', 'shots'):
        os.makedirs(os.path.join(root, d), exist_ok=True)
    open_script = ['clock 15:42', 'after 1000', 'swipe 400 10 400 75 260', 'after 1500', 'tap 175 150', 'after 2000', 'power']
    ev, _, rc, _ = run_desk(open_script, root)
    check('Desk panel: opened and switched dark on', rc == 0 and any(e['kind'] == 'part' and e['what'] == 'panel' for e in ev), 'panel refresh', [e['line'] for e in ev])
    last = [e for e in ev if e['kind'] == 'screen'][-1] if [e for e in ev if e['kind'] == 'screen'] else None
    check('Desk panel switch on = one whole-screen GC16 full=1 with the new bit',
          last is not None and last['wf'] == 'GC16' and last['full'] == 1 and last['inv'], 'GC16 full=1 inv=1', last)
    check('Desk panel switch on writes both dark files',
          os.path.exists(os.path.join(root, 'run/own/dark')) and os.path.exists(os.path.join(root, 'root/desk/dark')))
    os.remove(os.path.join(root, 'run/own/dark'))  # restart
    ev, _, rc, _ = run_desk(open_script, root)
    screens = [e for e in ev if e['kind'] == 'screen']
    check('Desk restarted dark after the switch', rc == 0 and screens and screens[0]['inv'], 'first screen inv=1', screens[:1])
    last = screens[-1] if screens else None
    check('Desk panel switch off = one whole-screen GC16 full=1 without the bit',
          last is not None and last['wf'] == 'GC16' and last['full'] == 1 and not last['inv'], 'GC16 full=1, no inv', last)
    check('Desk panel switch off removes both dark files',
          not os.path.exists(os.path.join(root, 'run/own/dark')) and not os.path.exists(os.path.join(root, 'root/desk/dark')))
    # before the switch off in the dark run, the page and the panel's opening all had the bit
    first_light = next((i for i, e in enumerate(ev) if not e['inv']), len(ev))
    check('Desk panel open in dark has the bit', first_light > 0 and any(e['kind'] == 'part' and e['what'] == 'panel' for e in ev[:first_light])
          and all(e['inv'] for e in ev[:first_light]), [e['line'] for e in ev[:first_light + 1]])

    # night and sleep pictures stay as they are; other pages dark
    root2 = tempfile.mkdtemp(prefix='desk-n-', dir=WORK)
    for d in ('run/own', 'root/desk', 'shots'):
        os.makedirs(os.path.join(root2, d), exist_ok=True)
    dark_root(root2, True, saved=True, live=True)
    ev, _, rc, _ = run_desk(['clock 22:00', 'after 1000'], root2)
    check('Desk at 22:00 shows the one home picture, inverted in dark mode (no old night page)',
          rc == 0 and ev and ev[0]['pic'] == 'home' and ev[0]['inv'], 'home, inv=1', ev[:2])
    ev, _, rc, out = run_desk(['clock 15:42', 'after 1000', 'swipe 400 10 400 75 260', 'after 1500',
                               'tap 207 216', 'after 2000', 'tap 268 346', 'after 1000', 'power'], root2)
    asleep = [e for e in ev if e['kind'] == 'screen' and e['pic'] == 'asleep']
    after = [e for e in ev if e['kind'] == 'screen' and e['t'] > (asleep[0]['t'] if asleep else 10 ** 9)]
    check('Desk sleep picture stays normal in dark mode', len(asleep) == 1 and not asleep[0]['inv'], 'asleep, no inv', asleep)
    check('Desk comes back dark after sleep', after and after[0]['inv'], 'dark page', after[:1])
    check('Desk other updates in dark all have the bit',
          all(e['inv'] for e in ev if not (e['kind'] == 'screen' and e['pic'] == 'asleep')), [e['line'] for e in ev if not e['inv'] and not (e['kind'] == 'screen' and e['pic'] == 'asleep')][:2])
    shutil.rmtree(root, ignore_errors=True)
    shutil.rmtree(root2, ignore_errors=True)

    # dark flash counter: every 6th page change flashes
    root3 = tempfile.mkdtemp(prefix='desk-f-', dir=WORK)
    for d in ('run/own', 'root/desk', 'shots'):
        os.makedirs(os.path.join(root3, d), exist_ok=True)
    dark_root(root3, True, saved=True, live=True)
    script = ['clock 15:42']
    for _ in range(12):  # each sheet close is one page change (show HOME)
        script += ['after 1000', 'swipe 400 10 400 75 260', 'after 1000', 'tap 268 300']
    script += ['after 1000', 'tap 471 650']
    ev, _, rc, _ = run_desk(script, root3)
    scr = [e for e in ev if e['kind'] == 'screen']
    kinds = [(e['wf'], e['full']) for e in scr[1:]]
    want = [('GC16', 1) if n in (6, 12) else ('A2', 0) for n in range(1, 13)]
    check('Desk dark: 12 changes flash at 6 and 12 (twice as often as 12)', rc == 14 and len(kinds) == 12 and kinds == want, want, kinds)
    check('Desk dark: all page updates have the bit', all(e['inv'] for e in ev if e['kind'] == 'screen' and e['pic'] != 'asleep'))
    shutil.rmtree(root3, ignore_errors=True)

    # Glance's picture stays normal in dark mode
    glance_shell = common.shell_copy(WORK, 'shell-glance')
    shutil.copy(os.path.join(common.SHELL_SRC, 'house.bin'), glance_shell)
    open(os.path.join(glance_shell, 'glance.bit'), 'wb').write(open(os.path.join(common.SHELL_SRC, 'home-night.bit'), 'rb').read()[:200 * 134])
    root4 = tempfile.mkdtemp(prefix='desk-g-', dir=WORK)
    for d in ('run/own', 'root/desk', 'shots'):
        os.makedirs(os.path.join(root4, d), exist_ok=True)
    dark_root(root4, True, saved=True, live=True)
    ev, _, rc, _ = run_desk(['clock 15:42', 'after 1000', 'swipe 200 10 200 75 260', 'after 2000', 'tap 268 300', 'after 2000', 'power'], root4, shell=glance_shell)
    gl = [e for e in ev if e['kind'] == 'part' and e['what'] == 'glance']
    check('Desk Glance opens with a normal update in dark mode', len(gl) == 1 and not gl[0]['inv'], 'glance no inv', gl)
    closed = [e for e in ev if e['kind'] == 'screen' and e['t'] > (gl[0]['t'] if gl else 10 ** 9)]
    check('Desk after Glance is dark again', closed and closed[0]['inv'], 'inv=1', closed[:1])
    shutil.rmtree(root4, ignore_errors=True)


# ---- pictures in Files and screenshots -----------------------------------------------------------------------------

def write_png_grey(path, w, h, px):
    def chunk(tag, payload):
        return len(payload).to_bytes(4, 'big') + tag + payload + (zlib.crc32(tag + payload) & 0xFFFFFFFF).to_bytes(4, 'big')
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw.extend(px[y * w:(y + 1) * w])
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', __import__('struct').pack('>IIBBBBB', w, h, 8, 0, 0, 0, 0))
                + chunk(b'IDAT', zlib.compress(bytes(raw), 6)) + chunk(b'IEND', b''))


def t_pictures():
    # picture view in Files stays as it is; leaving it is dark again
    results = {}
    for name, dark in (('light', False), ('dark', True)):
        root = make_root('files')
        if dark:
            dark_root(root, True, saved=True, live=True)
        pic = os.path.join(root, 'mnt/us/documents/pic.png')
        w, h = 240, 300
        px = bytes((x * 255 // (w - 1)) if y < h // 2 else (x + y) % 256 for y in range(h) for x in range(w))
        write_png_grey(pic, w, h, px)
        script = ['wait 150', 'tap 400 272', 'wait 800', 'tap 400 260', 'wait 900',
                  f'dump {os.path.join(root, "picture.pgm")}',
                  'tap 400 500', 'wait 900', f'dump {os.path.join(root, "list.pgm")}']
        lines, err, rc = run_app('files', script, root)
        rs = app_refreshes(lines)
        d_pic = common.load_pgm(os.path.join(root, 'picture.pgm'))
        d_list = common.load_pgm(os.path.join(root, 'list.pgm'))
        results[name] = (lines, rs, d_pic, d_list)
        if dark:
            all_inv('files dark list start', rs[:2], True)
        else:
            all_inv('files light', rs, False)
        shutil.rmtree(root, ignore_errors=True)
    l_lines, l_rs, l_pic, _ = results['light']
    d_lines, d_rs, d_pic, d_list = results['dark']
    # the last refresh before the dump at picture time is the picture view: find it by splitting at touchfile events
    # (all dark refreshes except the picture view are inv=1; the picture view is the only long stretch without the bit)
    picture_view_dark = [r for r in d_rs if not r['inv']]
    check('Files picture view: its update is normal (no bit) in dark mode', len(picture_view_dark) >= 1, 'a normal picture update', [r['line'] for r in d_rs])
    # dumps at picture time: app area equal light/dark, bar inverted in dark
    if l_pic and d_pic:
        equal = all(l_pic.row(y) == d_pic.row(y) for y in range(BAR, H))
        check('Files picture view dump: picture rows equal in light and dark', equal, 'rows 40..1447 equal')
        if os.environ.get('INK_BAR_STAYS'):
            invbar = all(l_pic.px[y * W + x] == 255 - d_pic.px[y * W + x] for y in range(0, BAR, 4) for x in range(0, W, 17))
            check('Files picture view dump: the bar above is inverted in dark', invbar)
        else:  # the picture view hides the bar: rows 0..39 belong to the picture and stay as they are
            check('Files picture view dump: rows 0..39 are the picture, equal in light and dark',
                  all(l_pic.row(y) == d_pic.row(y) for y in range(0, BAR)))
    else:
        check('Files picture view dumps exist', False, 'two PGM dumps', (bool(l_pic), bool(d_pic)))
    # after leaving the picture, the list is dark again
    check('Files after leaving the picture: dark updates use the bit again',
          bool(d_rs) and d_rs[-1]['inv'], 'last refresh inv=1', d_rs[-1]['line'] if d_rs else None)

    # screenshot saves what the panel shows
    shots = {}
    for name, dark in (('light', False), ('dark', True)):
        root = tempfile.mkdtemp(prefix='shot-', dir=WORK)
        for d in ('run/own', 'root/desk', 'shots'):
            os.makedirs(os.path.join(root, d), exist_ok=True)
        if dark:
            dark_root(root, True, saved=True, live=True)
        script = ['wait 150', 'down 800 0', 'wait 20', 'move 800 100', 'wait 20', 'up', 'wait 300',
                  'tap 800 300', 'wait 600']
        env = {k: v for k, v in os.environ.items() if k not in ('INK_NO_SHELL', 'INK_SESSION_DIR')}
        env.update(SIM_ROOT=root, INK_SHELL_DIR=SHELL, INK_SHOT_DIR=os.path.join(root, 'shots'), TZ='Asia/Kolkata')
        prog = os.path.join(SIM, 'sim-probe')
        p = subprocess.run([prog], input='\n'.join(script) + '\n', env=env, cwd=root, text=True, capture_output=True, timeout=30)
        files = [os.path.join(root, 'shots', f) for f in os.listdir(os.path.join(root, 'shots')) if f.endswith('.png')]
        if not files:
            shots[name] = None
        else:
            im, meta = common.read_png(files[0])
            shots[name] = im
        shutil.rmtree(root, ignore_errors=True)
    if shots['light'] and shots['dark']:
        x, y = 100, 100  # probe page grey at app row 60, same in both
        grey = ((x // 8 + (y - BAR) // 8) % 16) * 17
        got_l = shots['light'].px[y * W + x]
        got_d = shots['dark'].px[y * W + x]
        check('screenshot in light saves the memory picture', abs(got_l - grey) <= 2, grey, got_l)
        check('screenshot in dark saves what the panel shows (inverted)', abs(got_d - (255 - grey)) <= 2, 255 - grey, got_d)
    else:
        check('screenshot files exist in light and dark', False, 'two PNGs', bool(shots['light']), bool(shots['dark']))

    # Glance picture in an app stays normal
    root = tempfile.mkdtemp(prefix='glance-', dir=WORK)
    for d in ('run/own', 'root/desk', 'shots'):
        os.makedirs(os.path.join(root, d), exist_ok=True)
    dark_root(root, True, saved=True, live=True)
    open(os.path.join(SHELL, 'glance.bit'), 'wb').write(open(os.path.join(common.SHELL_SRC, 'home-night.bit'), 'rb').read()[:200 * 134])
    try:
        script = ['wait 100', 'swipe 400 0 400 100 100', 'wait 100', 'tap 500 1000', 'wait 100']
        env = {k: v for k, v in os.environ.items() if k not in ('INK_NO_SHELL', 'INK_SESSION_DIR')}
        env.update(SIM_ROOT=root, INK_SHELL_DIR=SHELL, INK_SHOT_DIR=os.path.join(root, 'shots'))
        p = subprocess.run([os.path.join(SIM, 'sim-probe')], input='\n'.join(script) + '\n', env=env, cwd=root, text=True, capture_output=True, timeout=30)
        rs = app_refreshes(p.stdout.splitlines())
        gl = [r for r in rs if r['top'] == BAR and r['bottom'] != H - 1 and r['wf'] == 'A2' and r['wait'] == 1]
        check('Glance picture in an app is a normal update in dark mode',
              len(gl) >= 1 and not gl[0]['inv'], 'glance no inv', [r['line'] for r in rs])
        all_inv('app around Glance', [r for r in rs if r is not gl[0]], True)
    finally:
        try:
            os.remove(os.path.join(SHELL, 'glance.bit'))
        except OSError:
            pass
        shutil.rmtree(root, ignore_errors=True)


# ---- flash counters in Web and Books ------------------------------------------------------------------------------

def web_flash_count():
    root = tempfile.mkdtemp(prefix='web-f-', dir=WORK)
    for d in ('run/own', 'root/desk', 'shots', 'tmp', 'mnt/us', 'mnt/us/linux', 'mnt/us/documents'):
        os.makedirs(os.path.join(root, d), exist_ok=True)
    dark_root(root, True, saved=True, live=True)
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(('127.0.0.1', 0))
    listener.listen(2)
    port = listener.getsockname()[1]
    N = 12
    STAYS = bool(os.environ.get('INK_BAR_STAYS'))  # the shell's margin stands: the view is what lies below it; else the whole glass. The browser's own bar lies over the view
    VY = BAR if STAYS else 0
    VW, VH = W, H - VY
    base = bytes(VW // 8 * VH)
    state = {'shown': 0, 'err': ''}

    def read_line(c, buf, timeout=1):
        end = time.time() + timeout
        while b'\n' not in buf:
            if time.time() > end:
                return None
            c.settimeout(0.05)
            try:
                d = c.recv(65536)
                if not d:
                    return None
                buf.extend(d)
            except (socket.timeout, BlockingIOError):
                pass
        i = buf.index(b'\n')
        line = bytes(buf[:i])
        del buf[:i + 1]
        return line

    def srv():
        try:
            listener.settimeout(3)
            c, _ = listener.accept()
            buf = bytearray()
            read_line(c, buf)          # hello
            c.sendall(b'ok\n')
            read_line(c, buf)          # look
            for n in range(1, N + 1):
                data = bytearray(base)
                data[0] = n
                c.sendall(f'url http://p{n}.test/\n'.encode())  # a flash only comes with the first picture of another page
                c.sendall(f'frame {n} 0 0 {VW} {VH} raw {len(data)}\n'.encode() + data)
                end = time.time() + 2
                seen = False
                while time.time() < end:
                    l = read_line(c, buf, 0.2)
                    if l is None:
                        continue
                    if l == f'shown {n}'.encode():
                        seen = True
                        state['shown'] += 1
                        break
                if not seen:
                    state['err'] = f'no shown {n}'
                    break
            time.sleep(0.05)
            c.close()
        except Exception as e:
            state['err'] = repr(e)
        finally:
            listener.close()

    th = threading.Thread(target=srv, daemon=True)
    th.start()
    try:
        env = {k: v for k, v in os.environ.items() if k not in ('INK_NO_SHELL', 'INK_SESSION_DIR')}
        env.update(SIM_ROOT=root, INK_SHELL_DIR=SHELL, INK_WEB_PORT=str(port), SIM_SOCK_MS='2', INK_SHOT_DIR=os.path.join(root, 'shots'))
        p = subprocess.run([os.path.join(SIM, 'sim-web')], input='wait 50000\n', env=env, cwd=root, text=True, capture_output=True, timeout=15)
        th.join(1)
        rs = app_refreshes(p.stdout.splitlines())
        frames = [r for r in rs if r['top'] == VY and r['bottom'] == VY + VH - 1 and r['left'] == 0 and r['right'] == W - 1]
        kinds = [(r['wf'], r['full']) for r in frames]
        want = [('GC16', 1) if n in (6, 12) else ('A2', 0) for n in range(1, N + 1)]
        check('Web dark: every 6th full-view picture flashes (counter 12 -> 6)', state['shown'] == N and kinds == want,
              (N, want), (state['shown'], state['err'], kinds))
        all_inv('Web dark', rs, True)
    finally:
        shutil.rmtree(root, ignore_errors=True)


def books_flash_count():
    try:
        import test_books as tb
    except Exception as e:
        check('Books counter test helper available', False, 'import test_books', e)
        return
    root = tempfile.mkdtemp(prefix='books-f-', dir=WORK)
    for d in ('bin', 'tmp', 'etc', 'proc', 'sys', 'root/desk', 'run/own', 'shots',
              'mnt/us/linux/reader', 'mnt/us/documents'):
        os.makedirs(os.path.join(root, d), exist_ok=True)
    dark_root(root, True, saved=True, live=True)
    helper = os.path.join(root, 'bin/mutool')
    open(helper, 'w').write(tb.HELPER)
    os.chmod(helper, 0o755)
    open(os.path.join(root, 'helper.json'), 'w').write(json.dumps({'b.epub': {'pages': 60}}))
    open(os.path.join(root, 'mnt/us/documents/b.epub'), 'w').close()
    open(os.path.join(root, 'mnt/us/linux/books.scroll'), 'w').close()
    script = ['wait 2000']
    for _ in range(12):
        script += ['swipe 500 1200 500 1000 250', 'wait 2500']
    env = {k: v for k, v in os.environ.items() if k not in ('INK_NO_SHELL', 'INK_SESSION_DIR')}
    env.update(SIM_ROOT=root, INK_SHELL_DIR=SHELL, INK_SHOT_DIR=os.path.join(root, 'shots'), TZ='Asia/Kolkata')
    try:
        p = subprocess.run([os.path.join(SIM, 'sim-books'), '/mnt/us/documents/b.epub'],
                           input='\n'.join(script) + '\n', env=env, cwd=root, text=True, capture_output=True, timeout=40)
        lines = p.stdout.splitlines()
        rs = app_refreshes(lines)
        # settled refreshes are the GC16 whole-page updates; dragging ones are A2
        top = BAR if os.environ.get('INK_BAR_STAYS') else 0  # the reading page hides the bar
        settled = [r for r in rs if r['wf'] == 'GC16' and r['top'] == top and r['bottom'] == H - 1]
        kinds = [('GC16', r['full']) for r in settled]
        # the first flip_flash at book open is full=1; the 12 settled moves follow
        moves = kinds[1:] if kinds and kinds[0] == ('GC16', 1) and len(kinds) == 13 else kinds
        want = [('GC16', 1) if n in (6, 12) else ('GC16', 0) for n in range(1, 13)]
        check('Books dark: every 6th settled scroll flashes (counter 12 -> 6)', len(moves) == 12 and moves == want, want, kinds)
        all_inv('Books dark', rs, True)
    finally:
        shutil.rmtree(root, ignore_errors=True)


def t_video():
    """Video draws past refresh() with its own ioctl (raw_refresh) and shows a film as filmed: it switches dark mode off for itself,
    so none of its updates (its page, buttons, the shell's bar, and the dots panel.h finishes) may carry the inversion bit, in light or in dark."""
    if not os.path.isfile(os.path.join(SIM, 'sim-video')):
        return check('video: sim-video is built', False, 'apps/out/sim-video', 'missing')
    for dark in (False, True):
        root = make_root('video')
        dark_root(root, dark, saved=dark, live=dark)
        lines, err, rc = run_app('video', ['wait 1500', 'tap 500 700', 'wait 800', 'tap 300 300', 'wait 800'], root)
        rs = app_refreshes(lines)
        tag = 'video in dark' if dark else 'video in light'
        check(f'{tag}: starts, draws and ends', rc == 0 and len(rs) >= 1 and lines[-1:] == ['end'], 'end, >=1 refresh', (rc, lines[-1:], len(rs)))
        all_inv(tag, rs, False)
        bad = [l for l in lines if l.startswith('finish ') and l.endswith(' inv=1')]
        check(f'{tag}: no finishing update with the bit', not bad, 'none', bad[:3])
        shutil.rmtree(root, ignore_errors=True)


def t_web_video():
    """An inline video playing is right in dark mode; paused (brought to rest with `clean`), playing again, scrolled,
    and with dark mode switched off and on while paused, its box keeps the picture's true tones and the page stays dark."""
    sys.path.insert(0, os.path.join(common.APPS, 'web'))
    from fake_mac import FakeMac
    INK_OFF = BAR if os.environ.get('INK_BAR_STAYS') else 0  # the app area's top
    VY = INK_OFF + 64  # the browser's own bar is 64 rows at the top of the app area; the view starts below it
    VH = H - INK_OFF - 64
    BOX, BOX2 = (32, 120, 640, 360), (32, 0, 640, 360)
    FX, FY = (0, 1, 1, 0), (0, 1, 0, 1)

    def pattern(w, h):
        rows = []
        for j in range(h):
            b = bytearray(w // 8)
            for i in range(w):
                k, v = i * 8 // w, j
                bit = {0: 1, 1: 0, 2: (i + v) % 2, 3: i % 2, 4: (i + v) % 2 == 0,
                       5: i % 4 == 0 and v % 4 == 0, 6: (i + v) % 4 == 0, 7: (i // 16 + v // 16) % 2}[k]
                if bit:
                    b[i // 8] |= 0x80 >> (i % 8)
            rows.append(bytes(b))
        return b''.join(rows)

    def page_bits(box):
        row = W // 8
        out = bytearray(row * VH)
        for y in range(VH):
            if y % 96 < 10:
                out[y * row:y * row + row] = b'\xff' * row
        x, y, w, h = box
        pat = pats[box]
        for j in range(h):
            out[(y + j) * row + x // 8:(y + j) * row + x // 8 + w // 8] = pat[j * (w // 8):(j + 1) * (w // 8)]
        return bytes(out)

    def field_dots(pat, k, w, h):
        out = bytearray()
        for y in range(FY[k], h, 2):
            bits = 0
            for i in range(FX[k], w, 2):
                bits = bits << 1 | (pat[y * (w // 8) + i // 8] >> (7 - i % 8)) & 1
            out += bits.to_bytes(w // 16, 'big')
        return bytes(out)

    pats = {BOX: pattern(BOX[2], BOX[3]), BOX2: pattern(BOX2[2], BOX2[3])}
    page1, page2 = page_bits(BOX), page_bits(BOX2)

    class Mac(FakeMac):
        def __init__(self):
            self.seen, self.cv = [], threading.Condition()
            super().__init__()

        def page_answer(self, conn, line):
            with self.cv:
                self.seen.append(line)
                self.cv.notify_all()
            word = line.split(' ', 1)[0]
            if word == 'alpine':
                conn.line('ok')
                conn.line('state back=0 forward=0 reader=0 canread=1 zoom=2.0 loading=0 scale=100 video=1',
                          'url https://example.test/v', 'title Video page')
            elif word == 'shown':
                conn.shown()

        def seen_line(self, test, timeout=5):
            end = time.time() + timeout
            with self.cv:
                while True:
                    if any(test(l) for l in self.seen):
                        return True
                    left = end - time.time()
                    if left <= 0:
                        return False
                    self.cv.wait(left)

        def send_frame(self, data, at=None):
            if self.now is None:
                raise RuntimeError('no Mac connection')
            self.now.frame(0, 0, W, VH, data, at=at)
            n = self.now.n
            if not self.seen_line(lambda l: l == f'shown {n}', 8):
                raise RuntimeError(f'frame {n} not shown')

    class Ear:
        def __init__(self):
            self.srv, self.conn, self.lines, self.cv = socket.create_server(('127.0.0.1', 0)), None, [], threading.Condition()
            self.port = self.srv.getsockname()[1]
            threading.Thread(target=self.accept, daemon=True).start()

        def accept(self):
            while True:
                try:
                    c, _ = self.srv.accept()
                except OSError:
                    return
                self.conn = c
                threading.Thread(target=self.read, args=(c,), daemon=True).start()

        def read(self, c):
            buf = b''
            while True:
                try:
                    d = c.recv(65536)
                except OSError:
                    return
                if not d:
                    return
                *ls, buf = (buf + d).split(b'\n')
                with self.cv:
                    self.lines += [l.decode() for l in ls]
                    self.cv.notify_all()

        def count(self):
            with self.cv:
                return len(self.lines)

        def wait_view(self, box, since):
            want = f'view {box[0]} {box[1] + VY} {box[2]} {box[3]} '
            end = time.time() + 4
            with self.cv:
                while True:
                    if any(l.startswith(want) for l in self.lines[since:]):
                        return True
                    left = end - time.time()
                    if left <= 0:
                        return False
                    self.cv.wait(left)

        def msg(self, kind, body):
            self.conn.sendall(kind + struct.pack('<I', len(body)) + body)

        def show(self, gen, box, pat):
            x, y, w, h = box
            self.msg(b'M', struct.pack('<BBBBHHHHHHI', gen, 4, 1, 0, x, y + VY, w, h, 2100, 0, 60000))
            self.msg(b'C', struct.pack('<BBHI', gen, 0, 0, 750))
            for k in range(4):
                self.msg(b'F', struct.pack('<BBHI', gen, k, 0, 1000 + k * 1000 // 21) + field_dots(pat, k, w, h))

        def stop(self):
            try:
                self.srv.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            self.srv.close()

    root = make_root('web')
    dark_root(root, True, saved=True, live=True)
    mac, ear, dumps, faults = Mac(), Ear(), {}, []

    def run_script():
        lines, now = [], 0

        def at_time(ms):
            nonlocal now
            if ms > now:
                lines.append(f'wait {ms - now}')
                now = ms

        def dump(name):
            path = os.path.join(root, name + '.pgm')
            dumps[name] = path
            lines.append('dump ' + path)

        at_time(1800); dump('playing')
        at_time(3400); dump('paused')
        at_time(5000); dump('playing2')
        at_time(5200); lines.append('swipe 900 900 900 820 400'); now += 400
        at_time(7200); dump('scrolled')
        at_time(8200); lines.append('down 800 0')
        at_time(8220); lines.append('move 800 200')
        at_time(8240); lines.append('up')
        at_time(8640); lines.append('tap 350 300'); now += 60
        at_time(9200); lines.append('tap 500 1000'); now += 60
        at_time(10460); dump('after_off')
        at_time(10660); lines.append('down 800 0')
        at_time(10680); lines.append('move 800 200')
        at_time(10700); lines.append('up')
        at_time(11020); lines.append('tap 350 300'); now += 60
        at_time(11580); lines.append('tap 500 1000'); now += 60
        at_time(12780); dump('after_on')
        at_time(13000)
        return '\n'.join(lines) + '\n'

    script = run_script()

    def say(line):
        if mac.now is None:
            raise RuntimeError('no Mac connection')
        mac.now.line(line)

    def drive(t0):
        at = lambda s: time.sleep(max(0, t0 + s - time.monotonic()))
        try:
            if not mac.seen_line(lambda l: l == 'look', 5):
                raise RuntimeError('no look')
            mac.send_frame(page1)
            at(0.9)
            say(f'live {BOX[0]} {BOX[1]} {BOX[2]} {BOX[3]}')
            n = ear.count()
            if not ear.wait_view(BOX, n):
                raise RuntimeError('no view for the first film')
            ear.show(1, BOX, pats[BOX])
            at(2.0)
            say('live 0 0 0 0')
            mac.send_frame(page1)
            say(f'clean {BOX[0]} {BOX[1]} {BOX[2]} {BOX[3]}')
            at(3.6)
            n = ear.count()
            say(f'live {BOX[0]} {BOX[1]} {BOX[2]} {BOX[3]}')
            if not ear.wait_view(BOX, n):
                raise RuntimeError('no view for the second film')
            ear.show(2, BOX, pats[BOX])
            if not mac.seen_line(lambda l: l.startswith('swipe '), 5):
                raise RuntimeError('no swipe')
            time.sleep(0.25)
            mac.send_frame(page2, at='end')
            time.sleep(0.15)
            n = ear.count()
            say(f'live {BOX2[0]} {BOX2[1]} {BOX2[2]} {BOX2[3]}')
            if not ear.wait_view(BOX2, n):
                raise RuntimeError('no view for the scrolled film')
            ear.show(3, BOX2, pats[BOX2])
            at(7.4)
            say('live 0 0 0 0')
            mac.send_frame(page2)
            say(f'clean {BOX2[0]} {BOX2[1]} {BOX2[2]} {BOX2[3]}')
        except Exception as e:
            faults.append(repr(e))

    if not os.path.isfile(os.path.join(SIM, 'sim-web')):
        return check('web video: sim-web is built', False, 'apps/out/sim-web', 'missing')
    env = {k: v for k, v in os.environ.items() if k not in ('INK_NO_SHELL', 'INK_SESSION_DIR')}
    env.update(SIM_ROOT=root, INK_SHELL_DIR=SHELL, INK_SHOT_DIR=os.path.join(root, 'shots'), TZ='Asia/Kolkata',
               INK_WEB_PORT=str(mac.port), INK_LIVE_PORT=str(ear.port), SIM_REALTIME='1', SIM_SOCK_MS='0', SIM_TEMP='31')
    t0 = time.monotonic()
    try:
        p = subprocess.Popen([os.path.join(SIM, 'sim-web')], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, env=env, cwd=root)
        threading.Thread(target=drive, args=(t0,), daemon=True).start()
        try:
            out, err = p.communicate(script, timeout=25)
        except subprocess.TimeoutExpired:
            p.kill()
            out, err = p.communicate()
        lines = out.splitlines()
        check('web video: no sanitizer report', not any(x in err for x in ('AddressSanitizer', 'UndefinedBehaviorSanitizer', 'runtime error:', 'ERROR:')), 'clean', err[-200:])
        check('web video: fake Mac drove every stage', not faults, 'no fault', faults[:1])
        check('web video: starts and ends', p.returncode == 0 and lines[-1:] == ['end'], 'end', (p.returncode, lines[-1:], err[-200:]))
        check('web video: every refresh on the screen', 'outside the screen' not in err, 'none', err[-200:])
        exp = [bytes(0 if b >> (7 - i) & 1 else 255 for i in range(8)) for b in range(256)]
        invtab = bytes(255 - i for i in range(256))

        def pixels(bits):
            row = W // 8
            return [b''.join(exp[b] for b in bits[y * row:(y + 1) * row]) for y in range(VH)]

        pages = {BOX: pixels(page1), BOX2: pixels(page2)}
        states = [('playing', BOX, True), ('paused', BOX, True), ('playing2', BOX, True), ('scrolled', BOX2, True),
                  ('after_off', BOX2, False), ('after_on', BOX2, True)]
        for name, box, dark in states:
            im = common.load_pgm(dumps.get(name))
            if not check(f'web video {name}: dump exists', im is not None and im.w == W and im.h == H, 'a PGM dump', im is not None):
                continue
            x, y, w, h = box
            bad_box = bad_page = 0
            first = None
            for ry in range(VH):
                got, normal = im.row(VY + ry), pages[box][ry]
                if dark:
                    around = normal.translate(invtab)
                    want = around[:x] + normal[x:x + w] + around[x + w:] if y <= ry < y + h else around
                else:
                    want = normal
                if got[:W] != want:
                    for i in range(W):
                        if got[i] != want[i]:
                            if x <= i < x + w and y <= ry < y + h:
                                bad_box += 1
                            else:
                                bad_page += 1
                            if first is None:
                                first = (i, ry, got[i], want[i])
            check(f'web video {name}: the video box keeps its true tones', bad_box == 0, '0 wrong dots', (bad_box, first))
            check(f'web video {name}: the page around is {"dark" if dark else "light"}', bad_page == 0, '0 wrong dots', (bad_page, first))
    finally:
        mac.stop()
        ear.stop()
        shutil.rmtree(root, ignore_errors=True)


TESTS = [('apps', t_apps), ('hidden', t_hidden), ('desk', t_desk), ('pictures', t_pictures),
         ('web', web_flash_count), ('webvideo', t_web_video), ('books', books_flash_count), ('video', t_video)]


def main():
    args = sys.argv[1:]
    k, n = 1, 1
    rest = []
    i = 0
    while i < len(args):
        if args[i] == '--part' or args[i].startswith('--part='):
            v = args[i][7:] if '=' in args[i] else (args[i + 1] if i + 1 < len(args) else '')
            if i + 1 < len(args) and '=' not in args[i]:
                i += 1
            m = re.fullmatch(r'(\d+)/(\d+)', v)
            if not m:
                sys.exit('usage: test_dark.py [--part K/N] [NAME...]')
            k, n = int(m[1]), int(m[2])
        else:
            rest.append(args[i])
        i += 1
    needed = [os.path.join(SIM, f'sim-{a}') for a in APPS + ['probe']]
    missing = [p for p in needed if not os.path.isfile(p)]
    if missing:
        print('missing sim binaries (build with apps/build.sh sim and simapp NAME):', ', '.join(missing), file=sys.stderr)
        sys.exit(2)
    todo = [(name, fn) for name, fn in TESTS if not rest or any(name.startswith(r) for r in rest)]
    for idx, (name, fn) in enumerate(todo):
        if idx % n != k - 1:
            continue
        fn()
    print(f'{CHECKS} checks, {len(FAILS)} failed', flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == '__main__':
    main()
