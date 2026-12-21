#!/usr/bin/env python3
"""Tests for the proven faults in Web, AI, Video and live.h (FINDINGS-web.md, FINDINGS-media.md, live audit).
Standard library only.  Run: python3 apps/tests/test_fixes.py [NAME ...]
"""
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
APPS = os.path.join(ROOT, 'apps')
WORK = os.path.join(ROOT, '.tmp', 'opencode', 'fix-tests')
os.makedirs(WORK, exist_ok=True)
WEB = os.path.join(APPS, 'out', 'sim-web')
sys.path.insert(0, HERE)
import test_ai_app as ta  # noqa: E402
import test_video_app as tv  # noqa: E402

CHECKS = 0
FAILS = []


def check(name, ok, detail=''):
    global CHECKS
    CHECKS += 1
    if not ok:
        FAILS.append(name)
        print('FAIL ' + name + (': ' + str(detail) if detail != '' else ''), flush=True)
    return bool(ok)


def free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    p = s.getsockname()[1]
    s.close()
    return p


class WebConn:
    def __init__(self, sock):
        self.sock, self.buf = sock, b''
        self.sock.settimeout(0.05)

    def line(self, timeout=2.0, stop=None):
        end = time.time() + timeout
        while True:
            i = self.buf.find(b'\n')
            if i >= 0:
                out, self.buf = self.buf[:i], self.buf[i + 1:]
                return out
            if time.time() >= end or (stop is not None and stop.is_set()):
                return None
            try:
                d = self.sock.recv(65536)
            except socket.timeout:
                continue
            except OSError:
                return None
            if not d:
                return None
            self.buf += d

    def send(self, data):
        try:
            self.sock.sendall(data)
        except OSError:
            pass


def web_run(script, handler=None, listen=True, timeout=8.0, env_extra=None):
    root = tempfile.mkdtemp(prefix='web-', dir=WORK)
    for d in ('tmp', 'mnt/us/documents', 'mnt/us/linux', 'root/apps', 'usr/local/bin', 'bin', 'dumps'):
        os.makedirs(os.path.join(root, d), exist_ok=True)
    listener = None
    if listen:
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(('127.0.0.1', 0))
        listener.listen(8)
        port = listener.getsockname()[1]
    else:
        port = free_port()
    res = {}
    stop = threading.Event()
    errs = []

    def serve():
        try:
            if handler:
                handler(listener, root, res, stop)
        except Exception as e:  # show handler faults as test failures
            errs.append(repr(e))

    th = threading.Thread(target=serve, daemon=True)
    if handler:
        th.start()
    env = dict(os.environ, SIM_ROOT=root, INK_SHELL_DIR=os.path.join(ROOT, 'desk', 'out'),
               INK_WEB_PORT=str(port), INK_LIVE_PORT=str(free_port()), SIM_SOCK_MS='10', SIM_TEMP='32')
    if env_extra:
        env.update(env_extra)
    timed_out = False
    try:
        p = subprocess.run([WEB], cwd=root, env=env, input=script.encode(), capture_output=True, timeout=timeout)
        rc, out, err = p.returncode, p.stdout.decode('utf-8', 'replace'), p.stderr.decode('utf-8', 'replace')
    except subprocess.TimeoutExpired as e:
        timed_out = True
        rc, out, err = -9, (e.stdout or b'').decode('utf-8', 'replace'), (e.stderr or b'').decode('utf-8', 'replace')
    stop.set()
    if handler:
        th.join(1.0)
    if listener:
        try:
            listener.close()
        except OSError:
            pass
    res.update(rc=rc, out=out, err=err, timeout=timed_out, handler_err=errs, root=root)
    return res


def web_clean(x, name):
    return check(name + ': exits cleanly', x['rc'] == 0 and not x['timeout'] and not x['handler_err']
                 and 'AddressSanitizer' not in x['err'] and 'UndefinedBehaviorSanitizer' not in x['err']
                 and 'runtime error' not in x['err'] and 'outside the screen' not in x['err'],
                 (x['rc'], x['timeout'], x['handler_err'], x['err'][-500:]))


def accept_web(listener, stop):
    listener.settimeout(0.05)
    while not stop.is_set():
        try:
            s, _ = listener.accept()
            return WebConn(s)
        except socket.timeout:
            continue
        except OSError:
            return None
    return None


def web_hello(listener, stop):
    c = accept_web(listener, stop)
    if not c:
        return None
    for _ in range(3):
        c.line(1.0, stop)
    c.send(b'ok\n')
    c.line(1.0, stop)  # look
    return c


def t_web_pinch():
    script = ('wait 500\nslot 0\ndown 500 700\nwait 20\nslot 1\ndown 700 700\nwait 20\n'
              'slot 0\nmove 450 700\nwait 20\nslot 1\nmove 750 700\nwait 100\n')
    x = web_run(script, listen=False, timeout=5)
    check('web pinch offline: does not hang', not x['timeout'], 'timed out after 5 s')
    web_clean(x, 'web pinch offline')


def t_web_caret():
    def handler(listener, root, res, stop):
        c = web_hello(listener, stop)
        if not c:
            return
        c.send(b'caret 0 100 -2147483648 44 90 900 40\n')
        time.sleep(0.2)
        c.send(b'leave\n')
        time.sleep(0.1)

    x = web_run('wait 1200\n', handler)
    web_clean(x, 'web caret INT_MIN')


def t_web_mark():
    def handler(listener, root, res, stop):
        c = accept_web(listener, stop)
        if not c:
            return
        for _ in range(3):
            c.line(1.0, stop)
        c.send(b'ok\n')
        c.line(1.0, stop)  # look
        c.send(b'frame 1 0 0 8 8 raw 8\n' + b'\x80' * 8)
        sent = False
        while not stop.is_set():
            l = c.line(0.05, stop)
            if l and l.startswith(b'touch') and not sent:
                c.send(b'mark 2147483647 0 1 1\n')
                sent = True

    script = 'wait 500\ndown 500 500\nwait 200\nup\nwait 100\n'
    x = web_run(script, handler, timeout=6)
    web_clean(x, 'web mark bounds overflow')


def web_at(kind):
    def handler(listener, root, res, stop):
        c = accept_web(listener, stop)
        if not c:
            return
        for _ in range(3):
            c.line(1.0, stop)
        c.send(b'ok\n')
        c.line(1.0, stop)
        c.send(b'frame 1 0 0 8 8 raw 8\n' + b'\x80' * 8)
        sent = False
        while not stop.is_set():
            l = c.line(0.05, stop)
            if l and l.startswith(b'drag') and not sent:
                line = b'at 0 1 -2147483648\n' if kind == 'e' else b'at -2147483648 1 0\n'
                c.send(line + b'frame 2 0 0 8 8 raw 8\n' + b'\x80' * 8)
                sent = True

    script = 'wait 500\ndown 500 800\nwait 20\nmove 500 700\nwait 200\nup\nwait 50\n'
    x = web_run(script, handler, timeout=6)
    web_clean(x, 'web at INT_MIN ' + kind)


def ai_root():
    root = ta.new_root()
    return root


def t_ai_offline_readonly():
    root = ai_root()
    try:
        p = os.path.join(root, 'mnt/us/linux/ai/s1.txt')
        before = (b'{"is":"talk","id":"s1","title":"Saved","turns":[{"who":"me","text":"q"},'
                  b'{"who":"ai","text":"a"}],"extra":"keep-me"}\n')
        with open(p, 'wb') as f:
            f.write(before)
        script = 'wait 300\ntap 300 389\nwait 300\npower\nwait 300\ndump p\nwait 50\n'
        x = ta.run_sim(script, None, root=root, listen=False, timeout=8)
        after = open(p, 'rb').read()
        check('ai offline: power does not rewrite read-only saved talk', after == before, after)
        check('ai offline: clean exit', x.get('rc') == 0 and not x.get('timeout')
              and 'AddressSanitizer' not in x.get('err', '') and 'runtime error' not in x.get('err', ''),
              (x.get('rc'), x.get('err', '')[-300:]))
    finally:
        ta.drop_roots([root])


def t_ai_lost_readonly():
    root = ai_root()
    try:
        p = os.path.join(root, 'mnt/us/linux/ai/s1.txt')
        before = (b'{"is":"talk","id":"s1","title":"Saved","turns":[{"who":"me","text":"q"},'
                  b'{"who":"ai","text":"a"}],"extra":"keep-me"}\n')
        with open(p, 'wb') as f:
            f.write(before)

        def srv(listener, rootp, res, stop):
            c = ta.accept_conn(listener, 2, stop)
            if not c:
                return
            c.line(2, stop)
            c.line(2, stop)
            c.send(ta.jline({'is': 'list', 'talks': [{'id': 's1', 'title': 'Saved', 'when': ta.T0}]}))
            # wait for open, then drop without a talk message
            end = time.time() + 3
            while time.time() < end and not stop.is_set():
                try:
                    l = c.line(0.1, stop)
                except TimeoutError:
                    continue
                if l and b'"do":"open"' in l:
                    break
            c.close()

        x = ta.run_sim('wait 300\ntap 300 389\nwait 500\n', srv, root=root, timeout=8)
        after = open(p, 'rb').read()
        check('ai lost line: dropping connection does not rewrite read-only saved talk', after == before, after)
        check('ai lost line: clean exit', x.get('rc') == 0 and not x.get('timeout')
              and 'AddressSanitizer' not in x.get('err', '') and 'runtime error' not in x.get('err', ''),
              (x.get('rc'), x.get('err', '')[-300:]))
    finally:
        ta.drop_roots([root])


def t_ai_collision():
    root = ai_root()
    try:
        p = os.path.join(root, 'mnt/us/linux/ai/a%2Fb.txt')
        before = (b'{"is":"talk","id":"a/b","title":"Old Saved Talk","turns":[{"who":"me","text":"kept question"},'
                  b'{"who":"ai","text":"kept answer"}]}\n')
        with open(p, 'wb') as f:
            f.write(before)

        def srv(listener, rootp, res, stop):
            c = ta.accept_conn(listener, 2, stop)
            if not c:
                return
            c.line(2, stop)
            c.line(2, stop)
            c.send(ta.jline({'is': 'list', 'talks': [{'id': 'a%2Fb', 'title': 'Collide', 'when': ta.T0}]}))
            end = time.time() + 3
            while time.time() < end and not stop.is_set():
                try:
                    l = c.line(0.1, stop)
                except TimeoutError:
                    continue
                if l and b'"do":"open"' in l:
                    c.send(ta.jline({'is': 'talk', 'id': 'a%2Fb', 'title': 'Collide',
                                     'turns': [{'who': 'me', 'text': 'new'}, {'who': 'ai', 'text': 'overwrite'}]}))
                    break
            c.wait_eof(0.4, stop)

        x = ta.run_sim('wait 300\ntap 300 389\nwait 400\ndump p\nwait 50\n', srv, root=root, timeout=8)
        after = open(p, 'rb').read()
        check('ai collision: other saved talk file is not overwritten', after == before, after)
        check('ai collision: clean exit', x.get('rc') == 0 and not x.get('timeout')
              and 'AddressSanitizer' not in x.get('err', '') and 'runtime error' not in x.get('err', ''),
              (x.get('rc'), x.get('err', '')[-300:]))
    finally:
        ta.drop_roots([root])


def t_ai_row():
    root = ai_root()
    try:
        talks = [{'id': 't%d' % i, 'title': 'Talk %d' % i, 'when': ta.T0 - i * 60} for i in range(12)]

        def srv(listener, rootp, res, stop):
            c = ta.accept_conn(listener, 2, stop)
            if not c:
                return
            c.line(2, stop)
            c.line(2, stop)
            c.send(ta.jline({'is': 'list', 'talks': talks}))
            c.wait_eof(0.5, stop)

        script = 'wait 300\ntap 500 1392\nwait 100\ndump p\nwait 50\n'
        x = ta.run_sim(script, srv, root=root, timeout=8)
        check('ai row bottom: no over-read below frame buffer',
              x.get('rc') == 0 and not x.get('timeout') and 'AddressSanitizer' not in x.get('err', '')
              and 'runtime error' not in x.get('err', '') and 'outside the screen' not in x.get('err', ''),
              (x.get('rc'), x.get('err', '')[-500:]))
    finally:
        ta.drop_roots([root])


def t_video_remove():
    films = ''.join('id%d\tFilm Number %d\t%d\t0\n' % (i, i, 60000 + i * 1000) for i in range(16))

    def h(mac, conn, line):
        if line == 'list':
            conn.send(tv.msg_list(films))

    script = ('wait 400\ndown 536 1000\nwait 20\nmove 536 566\nwait 250\nup\nwait 300\n'
              'down 500 1370\nwait 700\nup\nwait 250\ntap 900 1430\nwait 250\ndump p\nwait 50\n')
    r = tv.run_with(script, h, timeout=10)
    check('video remove bottom: no over-read below frame buffer',
          r.rc == 0 and not r.timed_out and r.clean(), (r.rc, r.timed_out, r.err[-500:]))


def t_video_turn():
    full = tv.ZERO_FULL

    def handler(mac, conn, line):
        if line == 'list':
            conn.send(tv.msg_list('id1\tFirst Film\t60000\t0\n'))
        elif line.startswith('open '):
            tv.open_film(conn, gen=1, place=0, paused=0, frames=[(0, full)])

    script = 'wait 300\ntap 300 260\nwait 200\ntap 194 1376\nwait 150\ndump p\nwait 50\n'
    r = tv.run_app(script, handler, timeout=10)
    pic = r.pics.get('p')
    dark = tv.dark(pic, 0, 40, tv.W - 1, tv.H - 1) if pic is not None else 0
    check('video turn: waiting for new view is not blank white', pic is not None and dark > 500, dark)
    check('video turn: clean exit', r.rc == 0 and not r.timed_out and r.clean(),
          (r.rc, r.timed_out, r.err[-500:]))


def t_live():
    exe = os.path.join(WORK, 'live_fix_test')
    c = subprocess.run(['cc', '-std=gnu11', '-Wall', '-Wextra', '-Wno-unused-function', '-Wno-unused-variable',
                        '-o', exe, os.path.join(HERE, 'live_fix_test.c'), '-lm'], capture_output=True, text=True)
    if not check('live harness builds', c.returncode == 0, c.stderr[-800:]):
        return
    for mode in ('backoff', 'sigpipe'):
        r = subprocess.run([exe, mode], capture_output=True, text=True, timeout=10)
        check('live ' + mode, r.returncode == 0, (r.returncode, r.stdout[-500:], r.stderr[-500:]))


TESTS = [
    ('web_pinch', t_web_pinch),
    ('web_caret', t_web_caret),
    ('web_mark', t_web_mark),
    ('web_at_e', lambda: web_at('e')),
    ('web_at_d', lambda: web_at('d')),
    ('ai_offline', t_ai_offline_readonly),
    ('ai_lost', t_ai_lost_readonly),
    ('ai_collision', t_ai_collision),
    ('ai_row', t_ai_row),
    ('video_remove', t_video_remove),
    ('video_turn', t_video_turn),
    ('live', t_live),
]

if __name__ == '__main__':
    want = sys.argv[1:]
    for name, fn in TESTS:
        if want and not any(w in name for w in want):
            continue
        try:
            fn()
        except Exception as e:
            check(name + ': test finished', False, repr(e))
    for f in FAILS:
        print('FAILED: ' + f)
    print('%d checks, %d failed' % (CHECKS, len(FAILS)))
    sys.exit(1 if FAILS else 0)
