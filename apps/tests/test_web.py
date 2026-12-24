#!/usr/bin/env python3
"""Independent tests of the Kindle side of the web app, from companion/SPEC.md.

Runs apps/out/sim-web, plays the Mac on 127.0.0.1:18080 and drives the
stand-in's script.  Standard library only.  --only NAME repeats one group
(and --seed picks the random groups' seed).
"""
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SIM = os.path.abspath(os.environ.get('WEB_SIM') or os.path.join(ROOT, 'apps', 'out', 'sim-web'))
SHELL_DIR = os.path.join(ROOT, 'desk', 'out')
WORK = os.path.join(ROOT, '.tmp')
def _web_gain():  # the page goes this much further than the finger (web.c GAIN, percent)
    m = re.search(r'GAIN\s*=\s*(\d+)', open(os.path.join(ROOT, 'apps', 'web', 'web.c')).read())
    return int(m.group(1)) if m else 100
PORT = int(os.environ.get('WEB_TEST_PORT') or 18080)  # other suites use 18080 too: set WEB_TEST_PORT to run beside them
SW, SH, VW, VH, VY = 1072, 1448, 1072, 1448, 0  # both bars are hidden while the page shows: the view is the whole screen; the web bar lies over it once SHOW_BAR is tapped
HELLO = b'alpine 1 web 1072 1448'
SHOW_BAR, STRIP, BAR_H = 'tap 500 20\nwait 200\n', 40, 104  # a tap in the rows above STRIP shows the web bar; its buttons are the rows from there to BAR_H
WHITE = bytes(SW * SH)


# ---- small helpers -----------------------------------------------------------------------------------------------

def adj(line):
    """Places in these tests were written for a view that starts 40 rows down; the view starts at VY now."""
    p = line.split()
    d = 40 - VY
    if not d or not p:
        return line
    if p[0] in ('touch', 'tap') or p[:2] in (['page', 'up'], ['page', 'down']):
        i = 2 if p[0] in ('touch', 'tap') else 3
        p[i] = str(int(p[i]) + d)
    elif p[0] == 'drag':
        p[2] = str(int(p[2]) + d)
    elif p[0] == 'swipe':
        p[2], p[4] = str(int(p[2]) + d), str(int(p[4]) + d)
    return ' '.join(p)


def new_root():
    os.makedirs(WORK, exist_ok=True)
    r = tempfile.mkdtemp(prefix='web-test-', dir=WORK)
    for d in ('tmp', 'mnt/us/documents', 'mnt/us/linux', 'root/apps', 'usr/local/bin', 'bin', 'dumps'):
        os.makedirs(os.path.join(r, d), exist_ok=True)
    return r


def drop_roots(roots):
    for r in roots:
        shutil.rmtree(r, ignore_errors=True)


class Conn:
    """A line reader on one accepted Mac connection."""

    def __init__(self, c):
        self.c = c
        self.buf = bytearray()
        self.eof = False
        c.settimeout(0.02)

    def line(self, timeout=1.0, stop=None):
        end = time.time() + timeout
        while True:
            i = self.buf.find(b'\n')
            if i >= 0:
                line = bytes(self.buf[:i])
                del self.buf[:i + 1]
                return line
            if self.eof:
                return None
            if time.time() >= end or (stop is not None and stop.is_set()):
                raise TimeoutError
            try:
                d = self.c.recv(65536)
                if not d:
                    self.eof = True
                else:
                    self.buf.extend(d)
            except (socket.timeout, BlockingIOError):
                pass
            except (ConnectionResetError, BrokenPipeError, OSError):
                self.eof = True

    def raw(self, n, timeout=1.0, stop=None):
        end = time.time() + timeout
        out = bytearray()
        while len(out) < n:
            if self.buf:
                k = min(n - len(out), len(self.buf))
                out.extend(self.buf[:k])
                del self.buf[:k]
                continue
            if self.eof:
                break
            if time.time() >= end or (stop is not None and stop.is_set()):
                break
            try:
                d = self.c.recv(min(65536, n - len(out)))
                if not d:
                    self.eof = True
                    break
                self.buf.extend(d)
            except (socket.timeout, BlockingIOError):
                pass
            except (ConnectionResetError, BrokenPipeError, OSError):
                self.eof = True
        return bytes(out)

    def send(self, data):
        try:
            self.c.sendall(data)
            return True
        except OSError:
            return False

    def wait_eof(self, timeout=0.2, stop=None):
        end = time.time() + timeout
        while time.time() < end and not (stop is not None and stop.is_set()):
            if self.eof:
                return True
            try:
                d = self.c.recv(4096)
                if not d:
                    self.eof = True
                    return True
                self.buf.extend(d)
            except (socket.timeout, BlockingIOError):
                pass
            except (ConnectionResetError, BrokenPipeError, OSError):
                self.eof = True
                return True
        return self.eof


def accept_conn(listener, timeout=1.5, stop=None):
    end = time.time() + timeout
    while time.time() < end and not (stop is not None and stop.is_set()):
        try:
            c, _ = listener.accept()
            return Conn(c)
        except socket.timeout:
            pass
        except OSError:
            return None
    return None


def run_sim(script, handler=None, root=None, listen=True, timeout=6.0, env_extra=None, own_root=True):
    """Runs one sim-web process.  handler(listener, root, res, stop) runs in a thread."""
    if root is None:
        root = new_root()
    res = {'root': root, 'own_root': own_root}
    stop = threading.Event()
    listener = None
    if listen:
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(('127.0.0.1', PORT))
        listener.listen(8)
        listener.settimeout(0.05)
    env = os.environ.copy()
    env.update(SIM_ROOT=root, INK_SHELL_DIR=SHELL_DIR, SIM_SOCK_MS='2', INK_WEB_PORT=str(PORT))
    if env_extra:
        env.update(env_extra)
    errs = []

    def serve():
        try:
            if handler:
                handler(listener, root, res, stop)
        except Exception as e:  # surface test-server faults in reports
            errs.append(repr(e))

    th = threading.Thread(target=serve, daemon=True)
    if handler:
        th.start()
    t0 = time.time()
    try:
        p = subprocess.Popen([SIM], cwd=ROOT, env=env, stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as e:
        res.update(rc=-1, out='', err=str(e), timeout=False, elapsed=0.0)
        return res
    timed_out = False
    try:
        out, err = p.communicate(script.encode(), timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        p.kill()
        out, err = p.communicate()
    elapsed = time.time() - t0
    stop.set()
    if handler:
        th.join(0.5)
    if listener:
        try:
            listener.close()
        except OSError:
            pass
    res.update(rc=p.returncode, out=out.decode('utf-8', 'replace'),
               err=err.decode('utf-8', 'replace'), timeout=timed_out, elapsed=elapsed)
    if errs:
        res['handler_err'] = errs
    return res


def pgm(path):
    data = open(path, 'rb').read()
    a, b, c, px = data.split(b'\n', 3)
    assert a == b'P5' and b == b'1072 1448' and c == b'255' and len(px) == SW * SH
    return px


def view_of(px):
    return px[VY * SW:(VY + VH) * SW]


def refresh_list(out):
    r = []
    for l in out.splitlines():
        if not l.startswith('refresh '):
            continue
        d = {}
        for t in l.split()[1:]:
            k, v = t.split('=')
            d[k] = v if k == 'wf' else int(v)
        r.append(d)
    return r


def app_refreshes(out):
    # the app first paints the shell's bar and its content (its own bar is hidden)
    return refresh_list(out)[2:]


def shown_list(res):
    return res.get('shown', [])


def unpack_bits(data, w, h):
    """raw 1-bit frame data -> w*h bytes of 0/1 (1 = black)."""
    rb = w // 8
    out = bytearray(w * h)
    tab = BYTE_BITS
    for y in range(h):
        row = bytearray()
        for b in data[y * rb:(y + 1) * rb]:
            row.extend(tab[b])
        out[y * w:(y + 1) * w] = row[:w]
    return bytes(out)


BYTE_BITS = [bytes((b >> (7 - k)) & 1 for k in range(8)) for b in range(256)]
DARK_TABLE = bytes.maketrans(bytes(range(2)), bytes([0, 255]))
EXPECTED_TABLE = bytes.maketrans(bytes([0, 1]), bytes([255, 0]))


def apply_box(expected, x, y, w, h, data):
    bits = unpack_bits(data, w, h)
    for r in range(h):
        o = (y + r) * VW + x
        expected[o:o + w] = bits[r * w:(r + 1) * w]


def expected_pixels(expected):
    return bytes(expected).translate(EXPECTED_TABLE)


def packbits(data, skip128=False):
    out = bytearray()
    if skip128:
        out.append(128)
    i, n = 0, len(data)
    while i < n:
        j = i + 1
        while j < n and j - i < 128 and data[j] == data[i]:
            j += 1
        if j - i >= 3:
            out.append(257 - (j - i))
            out.append(data[i])
            i = j
        else:
            start = i
            lit = bytearray()
            while i < n and len(lit) < 128:
                if i + 2 < n and data[i] == data[i + 1] == data[i + 2]:
                    break
                lit.append(data[i])
                i += 1
            out.append(len(lit) - 1)
            out.extend(lit)
    return bytes(out)


def pattern(n, seed):
    out = bytearray()
    k = seed * 13 + 7
    while len(out) < n:
        if (k % 3) == 0:
            out.extend(bytes([(seed * 37 + k) & 255]) * min(n - len(out), 1 + (k % 130)))
        else:
            out.extend(bytes((seed * 29 + k + i * 41) & 255 for i in range(min(n - len(out), 1 + (k % 17)))))
        k += 1
    return bytes(out[:n])


def frame_line(n, x, y, w, h, code, data):
    return f'frame {n} {x} {y} {w} {h} {code} {len(data)}\n'.encode() + data


def raw_frame(n, x, y, w, h, data):
    return frame_line(n, x, y, w, h, 'raw', data)


def pb_frame(n, x, y, w, h, data, skip128=False):
    return frame_line(n, x, y, w, h, 'pb', packbits(data, skip128))


def read_hello(conn, timeout=1.5, stop=None):
    l = conn.line(timeout, stop)
    return l


def wait_shown(conn, n, timeout=1.5, stop=None, seen=None):
    end = time.time() + timeout
    target = f'shown {n}'.encode()
    while time.time() < end:
        try:
            l = conn.line(max(0.01, end - time.time()), stop)
        except TimeoutError:
            break
        if l is None:
            break
        if seen is not None:
            seen.append(l.decode('utf-8', 'replace'))
        if l == target:
            return True
    return False


class Suite:
    def __init__(self):
        self.checks = 0
        self.fails = []
        self.group = ''

    def begin(self, g):
        self.group = g

    def check(self, label, ok, detail=''):
        self.checks += 1
        if not ok:
            self.fails.append((self.group, label, str(detail)))

    def case_ok(self, res, extra_ok=True, extra=''):
        ok = (res['rc'] == 0 and not res['timeout'] and 'handler_err' not in res and
              'AddressSanitizer' not in res['err'] and 'runtime error' not in res['err'] and
              'sim:' not in res['err'] and extra_ok)
        detail = extra or ''
        if not ok:
            detail += f" rc={res['rc']} timeout={res['timeout']} err={res['err'][-300:]!r} h={res.get('handler_err')}"
        return ok, detail


# ---- test groups -------------------------------------------------------------------------------------------------

def t_hello_ok(S):
    S.begin('hello_ok')
    res = {}

    def srv(listener, root, r, stop):
        c = accept_conn(listener, 2, stop)
        if not c:
            r['errs'] = ['no connection']
            return
        r['hello'] = c.line(2, stop)
        r['ahead'] = c.line(2, stop)   # `ahead 1`, right after the hello
        r['live'] = c.line(2, stop)    # `live 1`: it can show a video in its page
        c.send(b'ok\n')
        r['look'] = c.line(2, stop)
        c.wait_eof(0.5, stop)

    x = run_sim('wait 5000\n', srv)
    S.check('hello is alpine 1 web 1072 1448, the view is 1072 x 1448', x.get('hello') == HELLO,
            x.get('hello'))
    S.check('the width is a multiple of 8 and H is the view height',
            1072 % 8 == 0 and x.get('hello') == HELLO)
    S.check('after ok the app asks with look', x.get('look') == b'look', x.get('look'))
    ok, d = S.case_ok(x)
    S.check('hello handshake exits cleanly', ok, d)


def t_hello_no_bad(S):
    S.begin('hello_no_bad')
    for label, reply, want_look in [
        ('no TEXT is accepted as a refusal', b'no busy\n', False),
        ('another first line closes without look', b'wat\n', False),
        ('ok with extra words is not ok', b'ok extra\n', False),
    ]:
        def srv(listener, root, r, stop, reply=reply):
            c = accept_conn(listener, 2, stop)
            r['hello'] = c.line(2, stop)
            c.send(reply)
            r['lines'] = []
            try:
                while True:
                    l = c.line(0.5, stop)
                    if l is None:
                        break
                    r['lines'].append(l)
                    if l == b'look':
                        break
            except TimeoutError:
                pass
            r['eof'] = c.wait_eof(0.2, stop)

        x = run_sim('wait 2000\n', srv)
        lines = x.get('lines', [])
        if os.environ.get('DBG'): print('LINES', lines)
        S.check(label + ': no look', (b'look' in lines) == want_look, lines)
        ok, d = S.case_ok(x, x.get('eof') is True, 'connection did not close: ')
        S.check(label + ': connection closes, app exits cleanly', ok, d)


def t_offline_page(S):
    S.begin('offline_page')
    root = new_root()
    try:
        dump = os.path.join(root, 'dumps', 'off.pgm')
        x = run_sim(f'wait 100\ndump {dump}\nwait 100\n', None, root=root, listen=False)
        ok, d = S.case_ok(x)
        S.check('refused connection exits cleanly', ok, d)
        px = pgm(dump)
        dark = sum(1 for v in px[VY * SW:(VY + VH) * SW] if v < 128)
        S.check('refused connection immediately shows an offline page', dark > 4000, dark)
        # The page has the Try again control and the saved list; tested in the next groups.
    finally:
        drop_roots([root])


def t_offline_saved(S):
    S.begin('offline_saved')
    root = new_root()
    try:
        docs = os.path.join(root, 'mnt/us/documents')
        names = ['Article One.epub', 'Second.epub']
        for n in names:
            open(os.path.join(docs, n), 'wb').write(b'EPUB test')
        open(os.path.join(root, 'mnt/us/linux/web.saved'), 'w').write('\n'.join(names) + '\n')
        log = os.path.join(root, 'books.log')
        fake = os.path.join(root, 'bin/books')
        open(fake, 'w').write('#!/bin/sh\necho "$@" >> "$SIM_ROOT/books.log"\nexit 0\n')
        os.chmod(fake, 0o755)
        dump1 = os.path.join(root, 'dumps', 'saved.pgm')
        x = run_sim(f'wait 100\ndump {dump1}\nwait 100\n', None, root=root, listen=False)
        px = pgm(dump1)
        # Tap the two rows of the saved list (the list starts below the heading).
        for y in (549, 649):
            if os.path.exists(log):
                os.remove(log)
            run_sim(f'wait 100\ntap 100 {y}\nwait 300\n', None, root=root, listen=False)
            S.check(f'saved article row at y={y} is shown and opens with books',
                    os.path.exists(log) and open(log).read().strip().startswith(os.path.join(root, 'mnt/us/documents/')),
                    open(log).read().strip() if os.path.exists(log) else 'no books call')
        # An unsaved EPUB in documents must not be listed: the page stays the same.
        dump2 = os.path.join(root, 'dumps', 'saved_extra.pgm')
        open(os.path.join(docs, 'Unsaved.epub'), 'wb').write(b'EPUB test')
        run_sim(f'wait 100\ndump {dump2}\nwait 100\n', None, root=root, listen=False)
        S.check('only EPUBs listed in web.saved are shown',
                view_of(pgm(dump1)) == view_of(pgm(dump2)))
        # Both /root/apps/books and the fallback must launch.
        open(os.path.join(root, 'root/apps/books'), 'w').write('#!/bin/sh\nexit 0\n')
        os.chmod(os.path.join(root, 'root/apps/books'), 0o755)
        if os.path.exists(log):
            os.remove(log)
        run_sim('wait 100\ntap 100 549\nwait 300\n', None, root=root, listen=False)
        S.check('books at /root/apps/books launches too',
                os.path.exists(log) and len(open(log).read().strip()) > 0)
    finally:
        drop_roots([root])


def _offline_ref(maker):
    r = new_root()
    dump = os.path.join(r, 'dumps', 'ref.pgm')
    run_sim(f'wait 100\ndump {dump}\nwait 50\n', None, root=r, listen=False)
    # copy the file out because the root is removed
    data = pgm(dump)
    drop_roots([r])
    return data


def t_offline_timeout(S):
    S.begin('offline_timeout')
    ref = view_of(_offline_ref(None))
    for name, send_ok in [('silence before ok', False), ('silence after look', True)]:
        root = new_root()
        try:
            d1 = os.path.join(root, 'dumps', 't9999.pgm')
            d2 = os.path.join(root, 'dumps', 't10001.pgm')
            script = f'wait 9999\ndump {d1}\nwait 2\ndump {d2}\nwait 20\n'

            def srv(listener, rootp, r, stop, send_ok=send_ok):
                c = accept_conn(listener, 2, stop)
                h = c.line(1, stop)
                if send_ok:
                    c.send(b'ok\n')
                    c.line(1, stop)  # look, then nothing
                c.wait_eof(0.5, stop)

            x = run_sim(script, srv, root=root)
            S.check(name + ': not offline before 10 s', view_of(pgm(d1)) != ref)
            S.check(name + ': offline page appears after 10 s', view_of(pgm(d2)) == ref)
            ok, d = S.case_ok(x)
            S.check(name + ': exits cleanly', ok, d)
        finally:
            drop_roots([root])


def t_offline_retry(S):
    S.begin('offline_retry')
    # Try again: first connection gets no, tapping the button retries before 5 s.
    root = new_root()
    try:
        def srv(listener, rootp, r, stop):
            c = accept_conn(listener, 1, stop)
            r['hello1'] = c.line(1, stop)
            c.send(b'no nope\n')
            c.c.close()
            c2 = accept_conn(listener, 0.6, stop)
            r['second'] = c2.line(0.5, stop) if c2 else None

        x = run_sim('wait 500\ndump ' + os.path.join(root, 'dumps', 'a.pgm') +
                    '\nwait 500\ntap 895 336\nwait 1000\n', srv, root=root)
        S.check('Try again tap reconnects', x.get('second') == HELLO, x.get('second'))
    finally:
        drop_roots([root])

    # It retries by itself every 5 s: not at 4.9 s, yes at 5.1 s.
    for wait, want in [(4900, False), (5100, True)]:
        root = new_root()
        try:
            def srv(listener, rootp, r, stop, wait=wait):
                c = accept_conn(listener, 1, stop)
                c.line(1, stop)
                c.send(b'no nope\n')
                c.c.close()
                # wait for the process to end at its script time; accept second if it comes
                end = time.time() + 0.5
                while time.time() < end and not stop.is_set():
                    try:
                        c2, _ = listener.accept()
                        c2.settimeout(0.05)
                        d = c2.recv(100)
                        r['second'] = d.split(b'\n')[0]
                        break
                    except socket.timeout:
                        pass
            x = run_sim(f'wait {wait}\n', srv, root=root)
            got = x.get('second') == HELLO
            S.check(f'auto retry after 5 s (script ends at {wait} ms)', got == want, x.get('second'))
        finally:
            drop_roots([root])


def t_frames_full(S):
    S.begin('frames_full_raw_pb')
    for code in ('raw', 'pb'):
        root = new_root()
        try:
            data = pattern(VW // 8 * VH, 5 if code == 'raw' else 9)
            dump = os.path.join(root, 'dumps', 'full.pgm')
            script = f'wait 5000\ndump {dump}\nwait 100\n'

            def srv(listener, rootp, r, stop, code=code, data=data):
                c = accept_conn(listener, 2, stop)
                r['hello'] = c.line(1, stop)
                c.send(b'ok\n')
                r['look'] = c.line(1, stop)
                c.send(raw_frame(1, 0, 0, VW, VH, data) if code == 'raw' else
                       pb_frame(1, 0, 0, VW, VH, data, True))
                r['shown'] = []
                r['shown_ok'] = wait_shown(c, 1, 2, stop, r['shown'])
                c.wait_eof(0.5, stop)

            x = run_sim(script, srv, root=root)
            ok, d = S.case_ok(x, x.get('shown_ok') is True, 'no shown 1: ')
            S.check(f'full view {code} frame is decoded and shown 1 sent', ok, d)
            exp = bytearray(VW * VH)
            apply_box(exp, 0, 0, VW, VH, data)
            px = pgm(dump)
            S.check(f'full view {code} frame has the right dots', view_of(px) == expected_pixels(exp))
            refs = app_refreshes(x['out'])
            S.check(f'full view {code} frame uses A2 over the whole view',
                    bool(refs) and refs[0]['wf'] == 'A2' and refs[0]['top'] == VY and
                    refs[0]['bottom'] == VY + VH - 1 and refs[0]['left'] == 0 and refs[0]['right'] == 1071,
                    refs[:1])
        finally:
            drop_roots([root])


def t_frames_boxes(S):
    S.begin('frames_box_matrix')
    root = new_root()
    try:
        # x, y, w, h: corners, one row/column, odd heights, full width and full height.
        boxes = [
            (0, 0, 8, 1), (1064, 0, 8, 1), (8, VH - 1, 8, 1), (1064, VH - 1, 8, 1),
            (0, 1, 16, 1), (1064, 16, 8, 2), (8, 16, 24, 5), (64, 32, 32, 7),
            (0, 128, 8, 64), (128, 128, 64, 8), (200, 200, 136, 3), (600, 300, 16, 17),
            (1064, 500, 8, 100), (800, 900, 56, 33), (0, 1200, 1072, 1),
            (0, 1210, 1072, 4), (0, 1310, 8, 34), (1064, 1240, 8, 104),
            (0, 0, 8, VH), (1064, 0, 8, VH), (0, VH - 1, 1072, 1),
            (0, 760, 128, 16), (0, 790, 256, 4), (0, 800, 512, 3), (0, 810, 1024, 2),
            (0, 830, 8, 128), (1064, 750, 8, 256), (0, 720, 16, 256), (8, 720, 32, 32),
        ]
        frames = []
        expected = bytearray(VW * VH)
        white = bytes(VW // 8 * VH)
        frames.append((1, 0, 0, VW, VH, 'raw', white))
        apply_box(expected, 0, 0, VW, VH, white)
        n = 1
        for i, (x, y, w, h) in enumerate(boxes):
            for code in ('raw', 'pb'):
                raw = pattern(w // 8 * h, 100 + i * 2 + (0 if code == 'raw' else 1))
                n += 1
                frames.append((n, x, y, w, h, code, raw))
                apply_box(expected, x, y, w, h, raw)
        dump = os.path.join(root, 'dumps', 'boxes.pgm')
        script = f'wait 50000\ndump {dump}\nwait 100\n'

        def srv(listener, rootp, r, stop):
            c = accept_conn(listener, 2, stop)
            r['hello'] = c.line(1, stop)
            c.send(b'ok\n')
            r['look'] = c.line(1, stop)
            idx = [0]
            shown = []
            def send_next():
                N, x, y, w, h, code, raw = frames[idx[0]]
                c.send(raw_frame(N, x, y, w, h, raw) if code == 'raw' else
                       pb_frame(N, x, y, w, h, raw, (idx[0] % 5) == 0))
                idx[0] += 1
            send_next()
            shown = []
            while len(shown) < len(frames):
                l = c.line(1.5, stop)
                if l is None:
                    break
                if l.startswith(b'shown'):
                    shown.append(l.decode())
                    if idx[0] < len(frames):
                        send_next()
            r['shown'] = shown
            c.wait_eof(0.5, stop)

        x = run_sim(script, srv, root=root, timeout=12)
        want_shown = [f'shown {f[0]}' for f in frames]
        S.check('every raw/pb box frame gets shown N in order',
                x.get('shown') == want_shown, (x.get('shown') or [])[:5])
        px = pgm(dump)
        S.check('raw and pb boxes at all sizes draw the exact dots', view_of(px) == expected_pixels(expected))
        refs = app_refreshes(x['out'])
        S.check('each box frame refreshes only its own box: DU, as nobody has touched the page (a picture that plays)',
                len(refs) == len(frames) and all(
                    r['top'] == VY + f[2] and r['bottom'] == VY + f[2] + f[4] - 1 and
                    r['left'] == f[1] and r['right'] == f[1] + f[3] - 1 and r['wf'] == ('A2' if f[4] == VH and f[3] == VW else 'DU') and r['full'] == 0
                    for r, f in zip(refs, frames)),
                refs[:3])
        ok, d = S.case_ok(x)
        S.check('box matrix exits cleanly', ok, d)
    finally:
        drop_roots([root])


def t_refresh_rules(S):
    S.begin('refresh_rules')
    root = new_root()
    try:
        base = bytes(VW // 8 * VH)
        N = 37  # frames 1-24 show the same page, 25-37 each come with another address
        script = 'wait 50000\n'
        def srv(listener, rootp, r, stop):
            c = accept_conn(listener, 2, stop)
            c.line(1, stop)
            c.send(b'ok\n')
            c.line(1, stop)
            shown = []
            for n in range(1, N + 1):
                if n > 24:
                    c.send(('url http://page%d.test/\n' % n).encode())  # another page: only then a flash may come
                data = bytearray(base)
                data[0] = n  # change but full-view frame
                c.send(raw_frame(n, 0, 0, VW, VH, bytes(data)))
                if not wait_shown(c, n, 2, stop):
                    break
                shown.append(f'shown {n}')
            r['shown'] = shown
            c.wait_eof(0.5, stop)
        x = run_sim(script, srv, root=root, timeout=12)
        S.check('37 full-view frames all get shown N', x.get('shown') == [f'shown {i}' for i in range(1, N + 1)])
        refs = [r for r in app_refreshes(x['out']) if r['top'] == VY and r['bottom'] == VY + VH - 1 and r['left'] == 0 and r['right'] == 1071]
        S.check('37 full-view frames make 37 refreshes', len(refs) == N, len(refs))
        good = True
        for i, r in enumerate(refs):
            want_full = (i + 1) in (25, 37)  # 12 whole-view frames counted and another page
            if not (r['wf'] == ('GC16' if want_full else 'A2') and r['full'] == (1 if want_full else 0) and
                    r['top'] == VY and r['bottom'] == VY + VH - 1 and r['left'] == 0 and r['right'] == 1071):
                good = False
                break
        S.check('a full flash (GC16 full=1) only on the first picture of another page after 12 whole-view frames, never while the page stays; the rest A2', good,
                [(i + 1, r['wf'], r['full']) for i, r in enumerate(refs) if r['full'] or (i + 1) in (25, 37)])
        S.check('a new refresh waits for the one before it',
                len(refs) >= 2 and all(r['wait'] == 1 for r in refs[:-1]), [r['wait'] for r in refs[-3:]])
        ok, d = S.case_ok(x)
        S.check('refresh rules exit cleanly', ok, d)
    finally:
        drop_roots([root])


def t_clean_rules(S):
    S.begin('clean_rules')
    white = bytes(VW // 8 * VH)

    def one_clean(clean, desc, check_fn=None):
        root = new_root()
        try:
            def srv(listener, rootp, r, stop):
                c = accept_conn(listener, 2, stop)
                c.line(1, stop)
                c.send(b'ok\n')
                c.line(1, stop)
                c.send(raw_frame(1, 0, 0, VW, VH, white))
                if wait_shown(c, 1, 2, stop):
                    c.send(clean)
                c.wait_eof(0.5, stop)
            x = run_sim('wait 1000\n', srv, root=root)
            refs = app_refreshes(x['out'])
            S.check(desc, check_fn(refs), refs)
            ok, d = S.case_ok(x)
            S.check(desc + ' exits cleanly', ok, d)
        finally:
            drop_roots([root])

    one_clean(b'clean 8 16 32 24\n', 'clean of a box is GC16 on that box after the waiting frame',
              lambda refs: len(refs) == 2 and refs[0]['wf'] == 'A2' and refs[1]['wf'] == 'GC16' and
              refs[1]['full'] == 1 and (refs[1]['top'], refs[1]['bottom'], refs[1]['left'], refs[1]['right']) == (VY + 16, VY + 39, 8, 39))
    one_clean(b'clean 0 0 1072 1448\n', 'clean of the whole view flashes the whole view',
              lambda refs: len(refs) == 2 and refs[1]['wf'] == 'GC16' and refs[1]['full'] == 1 and
              (refs[1]['top'], refs[1]['bottom'], refs[1]['left'], refs[1]['right']) == (VY, VY + VH - 1, 0, 1071))
    one_clean(b'clean 0 1447 1072 1\n', 'clean of the last view row is placed at screen row 1447',
              lambda refs: len(refs) == 2 and refs[1]['wf'] == 'GC16' and
              (refs[1]['top'], refs[1]['bottom'], refs[1]['left'], refs[1]['right']) == (VY + VH - 1, VY + VH - 1, 0, 1071))
    # Invalid cleans are ignored and the connection stays.
    root = new_root()
    try:
        def srv2(listener, rootp, r, stop):
            c = accept_conn(listener, 2, stop)
            c.line(1, stop)
            c.send(b'ok\n')
            c.line(1, stop)
            c.send(raw_frame(1, 0, 0, VW, VH, white))
            if wait_shown(c, 1, 2, stop):
                c.send(b'clean 1000 0 100 10\n'  # outside X
                       b'clean 4 0 16 8\n'      # X not multiple of 8
                       b'clean 0 0 12 8\n'      # W not multiple of 8
                       b'clean 0 1448 8 8\n'    # outside Y
                       b'clean 0 0 0 8\n')      # empty
                c.send(raw_frame(2, 8, 8, 8, 8, b'\xff' * 8))
            r['shown'] = []
            wait_shown(c, 2, 2, stop, r['shown'])
            c.wait_eof(0.5, stop)
        x = run_sim('wait 1000\n', srv2, root=root)
        refs = app_refreshes(x['out'])
        S.check('cleans that do not fit or are unaligned are ignored',
                len(refs) == 2 and refs[0]['wf'] == 'A2' and refs[1]['left'] == 8 and
                refs[1]['right'] == 15 and refs[1]['top'] == VY + 8 and refs[1]['bottom'] == VY + 15 and
                x.get('shown') == ['shown 2'], refs)
        ok, d = S.case_ok(x)
        S.check('invalid cleans keep the connection open', ok, d)
    finally:
        drop_roots([root])


def t_tap_zones(S):
    S.begin('tap_zones')
    root = new_root()
    try:
        white = bytes(VW // 8 * VH)
        # row 80 is the first that is no tap for the bar (his, 21 Dec 2026); page up ends at 120, page down begins 120 above the view's end
        taps = [(500, 80), (500, 100), (500, 119), (500, 120), (500, 460), (500, VH - 121), (500, VH - 120), (500, VH - 1), (230, VH - 1), (1, 460), (1070, 460)]
        expected = [f'{w} {x} {y}' for x, y in taps for w in ('touch', 'page up' if y < 120 else 'page down' if y >= VH - 120 else 'tap')]
        script = 'wait 1000\n' + ''.join(f'tap {x} {y}\nwait 200\n' for x, y in taps)

        def srv(listener, rootp, r, stop):
            c = accept_conn(listener, 2, stop)
            c.line(1, stop)
            c.send(b'ok\nstate back=1 forward=1 reader=0 canread=1 zoom=2.0 loading=0\n')
            c.send(raw_frame(1, 0, 0, VW, VH, white))
            lines = []
            try:
                while True:
                    l = c.line(0.3, stop)
                    if l is None:
                        break
                    lines.append(l.decode())
            except TimeoutError:
                pass
            r['lines'] = [l for l in lines if l not in ('look', 'ahead 1', 'live 1') and not l.startswith('shown ')]
        x = run_sim(script, srv, root=root)
        S.check('taps at both sides of 40/120 px, at the view edges, and touch at landings',
                x.get('lines') == expected, x.get('lines'))
        ok, d = S.case_ok(x)
        S.check('tap zone session exits cleanly', ok, d)
    finally:
        drop_roots([root])


def t_toolbar_actions(S):
    S.begin('toolbar_actions')
    root = new_root()
    try:
        script = ('wait 300\n' + SHOW_BAR +
                  'tap 46 70\nwait 200\ntap 138 70\nwait 200\n'
                  'tap 300 70\nwait 300\nkeys\nwait 100\ntap 500 200\nwait 1000\n'
                  'tap 838 70\nwait 200\ntap 930 70\nwait 200\ntap 742 70\nwait 200\n'
                  'tap 1024 70\nwait 300\n')

        def srv(listener, rootp, r, stop):
            c = accept_conn(listener, 2, stop)
            c.line(1, stop)
            c.send(b'ok\nstate back=1 forward=1 reader=0 canread=1 zoom=2.0 loading=0\nurl https://example.com/\n')
            lines = []
            try:
                while True:
                    l = c.line(0.4, stop)
                    if l is None:
                        break
                    lines.append(l.decode())
            except TimeoutError:
                pass
            r['lines'] = [l for l in lines if l not in ('look', 'ahead 1', 'live 1')]
        x = run_sim(script, srv, root=root)
        S.check('six toolbar buttons send back, forward, save, zoom, reload and To Mac',
                x.get('lines') == ['back', 'forward', 'save', 'zoom 2.5', 'go https://example.com/', 'share'], x.get('lines'))
        refs = app_refreshes(x['out'])
        border = kb_keys()[1]
        S.check('address button opens the address overlay and keyboard',
                any(r['top'] == border - 74 - 96 - 92 and r['bottom'] == border - 74 - 1 for r in refs) and 'key go ' in x['out'])
        S.check('address keyboard shows go, page keyboard shows enter, closed has neither',
                'key go ' in x['out'] and 'key return ' not in x['out'])
        ok, d = S.case_ok(x)
        S.check('toolbar session exits cleanly', ok, d)
    finally:
        drop_roots([root])


def t_toolbar_boundaries(S):
    S.begin('toolbar_boundaries')
    # Each x is one side of every boundary between the buttons and the address box.
    cases = [
        (0, 'back'), (91, 'back'), (92, 'forward'), (183, 'forward'),
        (184, 'address'), (699, 'address'), (700, 'reload'), (791, 'reload'),
        (792, 'save'), (883, 'save'), (884, 'zoom'), (975, 'zoom'),
        (976, 'tomac'), (1071, 'tomac'),
    ]
    for x, kind in cases:
        root = new_root()
        try:
            script = f'wait 200\n{SHOW_BAR}tap {x} 70\nwait 400\nkeys\nwait 100\n'

            def srv(listener, rootp, r, stop):
                c = accept_conn(listener, 2, stop)
                c.line(1, stop)
                c.send(b'ok\nstate back=1 forward=1 reader=0 canread=1 zoom=2.0 loading=0\nurl https://example.com/\n')
                lines = []
                try:
                    while True:
                        l = c.line(0.3, stop)
                        if l is None:
                            break
                        lines.append(l.decode())
                except TimeoutError:
                    pass
                r['lines'] = [l for l in lines if l not in ('look', 'ahead 1', 'live 1')]
            y = run_sim(script, srv, root=root)
            lines = y.get('lines', [])
            refs = app_refreshes(y['out'])
            if kind in ('back', 'forward', 'save', 'zoom'):
                want = [kind if kind != 'zoom' else 'zoom 2.5']
                S.check(f'toolbar boundary x={x} is {kind}', lines == want, lines)
            elif kind == 'address':
                S.check(f'toolbar boundary x={x} is address', lines == [] and 'key go ' in y['out'], lines)
            elif kind == 'reload':
                S.check(f'toolbar boundary x={x} is Reload', lines == ['go https://example.com/'], lines)
            else:
                S.check(f'toolbar boundary x={x} is To Mac', lines == ['share'], lines)
            S.check(f'toolbar boundary x={x} exits cleanly', S.case_ok(y)[0], y['err'][-200:])
        finally:
            drop_roots([root])


def _run_state_tap(S, label, state, x, want):
    root = new_root()
    try:
        script = f'wait 300\n{SHOW_BAR}tap {x} 70\nwait 300\n'
        def srv(listener, rootp, r, stop):
            c = accept_conn(listener, 2, stop)
            c.line(1, stop)
            c.send(('ok\n' + state + '\n').encode())
            lines = []
            try:
                while True:
                    l = c.line(0.3, stop)
                    if l is None:
                        break
                    lines.append(l.decode())
            except TimeoutError:
                pass
            r['lines'] = [l for l in lines if l not in ('look', 'ahead 1', 'live 1')]
        xres = run_sim(script, srv, root=root)
        S.check(label, xres.get('lines') == want, xres.get('lines'))
        return xres
    finally:
        drop_roots([root])


def t_state_gating(S):
    S.begin('state_gating')
    _run_state_tap(S, 'forward=0 greys Forward and sends nothing',
                   'state back=1 forward=0 reader=0 canread=0 zoom=2.0 loading=0', 138, [])
    _run_state_tap(S, 'forward=1 sends forward',
                   'state back=1 forward=1 reader=0 canread=0 zoom=2.0 loading=0', 138, ['forward'])
    # Back is always active and the app closes only on leave.
    white = bytes(VW // 8 * VH)
    back_imgs, back_lines, back_alive = {}, {}, {}
    for v in (0, 1):
        root = new_root()
        try:
            dump = os.path.join(root, 'dumps', 'back.pgm')
            script = f'wait 800\n{SHOW_BAR}tap 46 70\nwait 200\ndump {dump}\nwait 100\ntap 138 70\nwait 200\n'
            def srv(listener, rootp, r, stop, v=v):
                c = accept_conn(listener, 2, stop)
                c.line(1, stop)
                c.send((f'ok\nstate back={v} forward=1 reader=0 canread=1 zoom=2.0 loading=0\n').encode() +
                       raw_frame(1, 0, 0, VW, VH, white))
                lines = []
                try:
                    while True:
                        l = c.line(0.3, stop)
                        if l is None:
                            break
                        lines.append(l.decode())
                except TimeoutError:
                    pass
                r['lines'] = [l for l in lines if l not in ('look', 'ahead 1', 'live 1') and not l.startswith('shown ')]
            x = run_sim(script, srv, root=root)
            back_alive[v] = os.path.exists(dump)
            back_imgs[v] = pgm(dump) if back_alive[v] else None
            back_lines[v] = x.get('lines')
        finally:
            drop_roots([root])
    S.check('back=0 leaves Back active (same toolbar) and tapping it sends back; app stays open',
            back_lines[0] == ['back', 'forward'] and back_lines[1] == ['back', 'forward'] and
            back_alive[0] and back_imgs[0] == back_imgs[1],
            f'lines={back_lines}, alive={back_alive}, same={back_imgs[0] == back_imgs[1]}')
    _run_state_tap(S, 'reader=0 canread=0 greys Reader',
                   'state back=1 forward=0 reader=0 canread=0 zoom=2.0 loading=0', 536, [])
    _run_state_tap(S, 'canread=1 allows reader 1',
                   'state back=1 forward=0 reader=0 canread=1 zoom=2.0 loading=0', 536, ['reader 1'])
    _run_state_tap(S, 'reader=1 allows reader 0 to leave reading view',
                   'state back=1 forward=0 reader=1 canread=0 zoom=2.0 loading=0', 536, ['reader 0'])
    _run_state_tap(S, 'canread=0 reader=0 greys Save',
                   'state back=1 forward=0 reader=0 canread=0 zoom=2.0 loading=0', 838, [])
    _run_state_tap(S, 'canread=1 allows save',
                   'state back=1 forward=0 reader=0 canread=1 zoom=2.0 loading=0', 838, ['save'])
    _run_state_tap(S, 'reader=1 allows save',
                   'state back=1 forward=0 reader=1 canread=0 zoom=2.0 loading=0', 838, ['save'])
    _run_state_tap(S, 'zoom=2.0 sends zoom 2.5',
                   'state back=1 forward=0 reader=0 canread=0 zoom=2.0 loading=0', 930, ['zoom 2.5'])
    _run_state_tap(S, 'zoom=2.5 sends zoom 2.0',
                   'state back=1 forward=0 reader=0 canread=0 zoom=2.5 loading=0', 930, ['zoom 2.0'])


def t_state_visual(S):
    S.begin('state_visual')
    white = bytes(VW // 8 * VH)
    imgs = {}
    for label, st in [
        ('all1', 'state back=1 forward=1 reader=1 canread=1 zoom=2.5 loading=0'),
        ('all0', 'state back=0 forward=0 reader=0 canread=0 zoom=2.0 loading=0'),
        ('load1', 'state back=0 forward=0 reader=0 canread=0 zoom=2.0 loading=1'),
    ]:
        root = new_root()
        try:
            dump = os.path.join(root, 'dumps', 'st.pgm')
            script = f'wait 300\n{SHOW_BAR}dump {dump}\nwait 100\n'
            def srv(listener, rootp, r, stop, st=st):
                c = accept_conn(listener, 2, stop)
                c.line(1, stop)
                c.send(('ok\n' + st + '\n').encode() + raw_frame(1, 0, 0, VW, VH, white))
                c.wait_eof(0.4, stop)
            x = run_sim(script, srv, root=root)
            imgs[label] = pgm(dump)
            ok, d = S.case_ok(x)
            S.check(label + ' visual exits cleanly', ok, d)
        finally:
            drop_roots([root])
    S.check('state changes the toolbar appearance (greyed fields)',
            imgs['all0'][0:BAR_H * SW] != imgs['all1'][0:BAR_H * SW])
    S.check('state loading=0/1 changes the toolbar indicator',
            imgs['load1'][0:BAR_H * SW] != imgs['all0'][0:BAR_H * SW])


_KEYS = None


def kb_keys():
    """Reads the keyboard's key centres, top border and boxes from the stand-in's `keys` line, once."""
    global _KEYS
    if _KEYS is not None:
        return _KEYS
    root = new_root()
    try:
        def srv(listener, rootp, r, stop):
            c = accept_conn(listener, 2, stop)
            if not c:
                return
            c.line(1, stop)
            c.send(b'ok\nfield 1 text\n')
            c.wait_eof(0.5, stop)
        x = run_sim('wait 300\nkeys\nwait 50\n', srv, root=root)
        boxes = {}
        for l in x['out'].splitlines():
            m = re.match(r'^key (\S+) (\d+) (\d+) (\d+) (\d+)$', l)
            if m:
                boxes[m[1]] = tuple(map(int, m.groups()[1:]))
        assert boxes, x['err'][-300:]
        mid = {k: ((l + r) // 2, (t + b) // 2) for k, (l, t, r, b) in boxes.items()}
        border = boxes['q'][1] - 22  # above the letters; the quick row, 74 px, lies above it
        _KEYS = (mid, border, boxes)
        return _KEYS
    finally:
        drop_roots([root])


def t_url_title_address(S):
    S.begin('url_title_address')
    _, border, _ = kb_keys()
    border -= 74
    addr_top = border - 96 - 92
    white = bytes(VW // 8 * VH)
    imgs = {}
    for label, lines in [('base', ''), ('url', 'url http://example.com/a b\n'), ('title', 'title Hello Title\n')]:
        root = new_root()
        try:
            d1 = os.path.join(root, 'dumps', 'main.pgm')
            d2 = os.path.join(root, 'dumps', 'addr.pgm')
            script = f'wait 500\n{SHOW_BAR}dump {d1}\nwait 300\ntap 300 70\nwait 500\ndump {d2}\nwait 100\n'
            def srv(listener, rootp, r, stop, lines=lines):
                c = accept_conn(listener, 2, stop)
                c.line(1, stop)
                c.send(('ok\n' + lines).encode() + raw_frame(1, 0, 0, VW, VH, white))
                c.wait_eof(0.5, stop)
            x = run_sim(script, srv, root=root)
            imgs[label] = (pgm(d1), pgm(d2))
            ok, d = S.case_ok(x)
            S.check(label + ' address display exits cleanly', ok, d)
        finally:
            drop_roots([root])
    base_main, base_addr = imgs['base']
    for label in ('url', 'title'):
        main, addr = imgs[label]
        S.check(f'{label} is drawn in the address box and in the address overlay',
                main[BAR_H * SW:] == base_main[BAR_H * SW:] and main[:BAR_H * SW] != base_main[:BAR_H * SW] and
                addr[addr_top * SW:border * SW] != base_addr[addr_top * SW:border * SW] and
                addr[BAR_H * SW:addr_top * SW] == base_addr[BAR_H * SW:addr_top * SW] and
                addr[border * SW:] == base_addr[border * SW:])


def t_say_saved(S):
    S.begin('say_saved')
    white = bytes(VW // 8 * VH)

    def snap(cmd):
        root = new_root()
        try:
            dump = os.path.join(root, 'dumps', 'toast.pgm')
            script = f'wait 1000\ndump {dump}\nwait 100\n'
            def srv(listener, rootp, r, stop, cmd=cmd):
                c = accept_conn(listener, 2, stop)
                c.line(1, stop)
                c.send(b'ok\nstate back=1 forward=1 reader=0 canread=1 zoom=2.0 loading=0\n')
                c.line(1, stop)
                c.send(raw_frame(1, 0, 0, VW, VH, white))
                if wait_shown(c, 1, 2, stop):
                    if cmd:
                        c.send(cmd.encode() + b'\n')
                c.wait_eof(0.6, stop)
            x = run_sim(script, srv, root=root)
            ok, d = S.case_ok(x)
            S.check((cmd or 'no toast') + ' exits cleanly', ok, d)
            return view_of(pgm(dump))
        finally:
            drop_roots([root])

    base = snap('')
    a = snap('say hello there')
    b = snap('say another line')
    c = snap('saved book.epub')
    d = snap('saved other.epub')
    S.check('say draws one short line on the view', a != base)
    S.check('say shows the different texts differently', a != b)
    S.check('saved shows the file name', c != base)
    S.check('saved shows different file names differently', c != d)


def t_swipes(S):
    G = lambda d: d * _web_gain() // 100  # the finger's way as the app tells it
    S.begin('swipes_limits')
    root = new_root()
    try:
        white = bytes(VW // 8 * VH)
        # Gesture, expected protocol lines in view coordinates.  A marker tap separates them.
        cases = [
            ('swipe right 179 px is not back', 'swipe 60 400 239 400 100', ['touch 60 360']),
            ('swipe right 180 px is back', 'swipe 60 400 240 400 100', ['touch 60 360', 'back']),
            ('swipe right 181 px is back', 'swipe 60 450 241 450 100', ['touch 60 410', 'back']),
            ('swipe left 179 px is not forward', 'swipe 700 500 521 500 100', ['touch 700 460']),
            ('swipe left 180 px from the middle is nothing', 'swipe 700 550 520 550 100', ['touch 700 510']),
            ('swipe left 180 px from the right edge is forward', 'swipe 1040 550 860 550 100', ['forward']),
            ('180 wide and 90 high is still twice as wide', 'swipe 60 600 240 690 100', ['touch 60 560', 'back']),
            ('180 wide and 91 high is not sideways enough', 'swipe 60 650 240 741 100', ['touch 60 610']),
            ('upward diagonal 180 x -90 is back', 'swipe 60 700 240 610 100', ['touch 60 660', 'back']),
            ('upward diagonal 180 x -91 is not sideways', 'swipe 60 750 240 659 100', ['touch 60 710']),
            ('slow sideways swipe is still back', 'swipe 60 800 240 800 1000', ['touch 60 760', 'back']),
            ('sideways swipe from top zone is back', 'swipe 60 100 240 100 100', ['touch 60 60', 'back']),
            ('sideways swipe from bottom zone is back', 'swipe 60 1350 240 1350 100', ['touch 60 1310', 'back']),
            ('sideways swipe on last view row is back', 'swipe 60 1447 240 1447 100', ['touch 60 1407', 'back']),
            ('swipe right from 119 is back', 'swipe 119 400 400 400 100', ['touch 119 360', 'back']),
            ('swipe right from 120 is nothing', 'swipe 120 400 400 400 100', ['touch 120 360']),
            ('swipe right from the middle is nothing', 'swipe 500 400 900 400 100', ['touch 500 360']),
            ('sideways swipe on toolbar does nothing', 'swipe 500 30 680 30 100', []),
            ('movement 23 px is still a tap', 'down 500 500\nwait 10\nmove 523 500\nwait 10\nup', ['touch 500 460', 'tap 500 460']),
            ('24 px sideways is neither tap nor back', 'down 500 500\nwait 10\nmove 524 500\nwait 10\nup', ['touch 500 460']),
            ('movement up 23 px is still a tap', 'down 500 600\nwait 10\nmove 500 577\nwait 10\nup', ['touch 500 560', 'tap 500 560']),
            ('movement up 24 px is a swipe', 'down 500 600\nwait 10\nmove 500 576\nwait 10\nup',
             ['touch 500 560', 'drag 500 560 %d' % -G(24), 'swipe 500 560 500 %d 300' % (560 - G(24))]),
            ('movement down 23 px is still a tap', 'down 500 600\nwait 10\nmove 500 623\nwait 10\nup',
             ['touch 500 560', 'tap 500 560']),
            ('movement down 24 px is a swipe', 'down 500 600\nwait 10\nmove 500 624\nwait 10\nup',
             ['touch 500 560', 'drag 500 560 %d' % G(24), 'swipe 500 560 500 %d 300' % (560 + G(24))]),
            ('down swipe sends landing and lift',
             'swipe 500 600 500 630 100',
             ['touch 500 560', 'drag 500 560 %d' % G(24), 'swipe 500 560 500 %d 300' % (560 + G(24))]),
            ('up swipe sends landing and lift',
             'swipe 500 600 500 570 100',
             ['touch 500 560', 'drag 500 560 %d' % -G(24), 'swipe 500 560 500 %d 300' % (560 - G(24))]),
        ]
        script_parts = ['wait 1000\n']
        markers = []
        for i, (_, gesture, want) in enumerate(cases):
            # an up or down swipe glides on by itself first
            script_parts.append(gesture + ('\nwait 5000\n' if any(w.startswith('drag') for w in want) else '\nwait 60\n'))
            mx = 100 + i * 30
            if mx > 1000:
                mx = 100
            markers.append((mx, 700))
            script_parts.append(f'tap {mx} 700\nwait 60\n')
        script = ''.join(script_parts)

        def srv(listener, rootp, r, stop):
            c = accept_conn(listener, 2, stop)
            c.line(1, stop)
            c.send(b'ok\nstate back=1 forward=1 reader=0 canread=1 zoom=2.0 loading=0\n')
            c.send(raw_frame(1, 0, 0, VW, VH, white))
            lines = []
            try:
                while True:
                    l = c.line(0.4, stop)
                    if l is None:
                        break
                    lines.append(l.decode())
                    # the Mac's answers, as companion/SPEC.md says: a picture stands at every drag
                    if l.startswith(b'drag '):
                        c.send(('at %s 0\n' % l.split()[3].decode()).encode())
                    elif l.startswith(b'swipe ') and any(x.startswith('drag') for x in lines[-3:-1]):
                        c.send(b'at end 0\n')
            except TimeoutError:
                pass
            r['lines'] = [l for l in lines if l not in ('look', 'ahead 1', 'live 1') and not l.startswith('shown ')]
        x = run_sim(script, srv, root=root)
        lines = x.get('lines', [])
        if os.environ.get('DBG'): print('LINES', lines)
        # split at marker taps (the marker's touch and tap lines)
        segs, cur, mi, marker_touch = [], [], 0, False
        for l in lines:
            mx, my = markers[mi] if mi < len(markers) else (-1, -1)
            if mi < len(markers) and l == f'touch {mx} {my - VY}':
                segs.append(cur)
                cur, marker_touch = [], True
            elif marker_touch and l == f'tap {mx} {my - VY}':
                marker_touch, mi = False, mi + 1
            else:
                cur.append(l)
        if cur:
            segs.append(cur)

        def match(actual, expected):
            if actual:  # more drags follow the first while the page glides on
                actual = [l for i, l in enumerate(actual) if not (l.startswith('drag ') and i and actual[i - 1].startswith('drag '))]
            if actual is None or len(actual) != len(expected):
                return False
            for a, e in zip(actual, expected):
                if a == e:
                    continue
                if not (a.startswith('swipe ') and e.startswith('swipe ')):
                    return False
                ap, ep = a.split(), e.split()
                if len(ap) != 6 or len(ep) != 6 or ap[:4] != ep[:4]:
                    return False
                try:
                    if e.endswith(' 300'):  # after a drag: the app glides on, so only the way (at least the finger's) and MS >= 300 are fixed
                        if int(ap[5]) < 300:
                            return False
                        got, want_dy = int(ap[4]) - int(ap[2]), int(ep[4]) - int(ep[2])
                        if got * want_dy <= 0 or abs(got) < abs(want_dy):
                            return False
                    elif abs(int(ap[5]) - int(ep[5])) > 60:
                        return False
                except ValueError:
                    return False
            return True
        for i, (name, _, want) in enumerate(cases):
            got = segs[i] if i < len(segs) else None
            S.check(name, match(got, [adj(w) for w in want]), got)
        ok, d = S.case_ok(x)
        S.check('swipes session exits cleanly', ok, d)
    finally:
        drop_roots([root])


def t_keyboard_text(S):
    S.begin('keyboard_text')
    k, border, _ = kb_keys()
    border -= 74
    ov_top = border - 96
    root = new_root()
    try:
        d1 = os.path.join(root, 'dumps', 'k0.pgm')
        d2 = os.path.join(root, 'dumps', 'k1.pgm')
        # h, i, space, a, b, delete, enter
        pts = [k['h'], k['i'], k['space'], k['a'], k['b'], k['del']]
        ex, ey = k['return']
        script = f'wait 350\nkeys\nwait 50\ndump {d1}\nwait 50\n'
        script += ''.join(f'tap {x} {y}\nwait 180\n' for x, y in pts)
        script += f'wait 200\ndump {d2}\nwait 50\ntap {ex} {ey}\nwait 200\n'

        def srv(listener, rootp, r, stop):
            c = accept_conn(listener, 2, stop)
            c.line(1, stop)
            c.send(b'ok\nfield 1 text\n')
            lines = []
            try:
                while True:
                    l = c.line(0.35, stop)
                    if l is None:
                        break
                    lines.append(l.decode())
            except TimeoutError:
                pass
            r['lines'] = [l for l in lines if l not in ('look', 'ahead 1', 'live 1')]
        x = run_sim(script, srv, root=root)
        want = ['type h', 'type i', 'type  ', 'type a', 'type b', 'key delete', 'key enter']
        S.check('keys type letter by letter, spaces count, delete and enter',
                x.get('lines') == want, x.get('lines'))
        kh = []
        for l in x['out'].splitlines():
            p = l.split()
            if len(p) == 6 and p[0] == 'key' and p[2].isdigit():
                kh.append(int(p[5]) - int(p[3]) + 1)
        S.check('the keys are 84 px high, the quick row 58', sorted(set(kh)) == [58, 84], kh[:5])
        S.check('the keyboard text line visibly changes as text is typed',
                pgm(d1)[ov_top * SW:border * SW] != pgm(d2)[ov_top * SW:border * SW])
        ok, d = S.case_ok(x)
        S.check('keyboard text session exits cleanly', ok, d)
    finally:
        drop_roots([root])


def t_keyboard_types(S):
    S.begin('keyboard_field_types')
    k, _, _ = kb_keys()
    ax, ay = k['a']
    for typ in ('text', 'search', 'url', 'email', 'number', 'password', 'area'):
        root = new_root()
        try:
            script = f'wait 300\nkeys\ntap {ax} {ay}\nwait 300\n'
            def srv(listener, rootp, r, stop, typ=typ):
                c = accept_conn(listener, 2, stop)
                c.line(1, stop)
                c.send(('ok\nfield 1 %s\n' % typ).encode())
                lines = []
                try:
                    while True:
                        l = c.line(0.3, stop)
                        if l is None:
                            break
                        lines.append(l.decode())
                except TimeoutError:
                    pass
                r['lines'] = [l for l in lines if l not in ('look', 'ahead 1', 'live 1')]
            x = run_sim(script, srv, root=root)
            S.check(f'field 1 {typ} opens the page keyboard and types',
                    'key %s ' % {'text': 'return', 'search': 'return', 'area': 'return', 'password': 'done'}.get(typ, 'go') in x['out'] and x.get('lines') == ['type a'], x.get('lines'))
        finally:
            drop_roots([root])


def t_keyboard_arrows(S):
    S.begin('keyboard_space_layers')
    k, _, _ = kb_keys()
    sx, sy = k['space']
    root = new_root()
    try:
        steps = (f'tap {sx} {sy}\nwait 160\n'
                 f'down {sx - 80} {sy}\nwait 10\nmove {sx - 80 + 23} {sy}\nwait 40\nup\nwait 160\n'
                 f'down {sx - 80} {sy}\nwait 10\nmove {sx - 80 + 24} {sy}\nwait 40\nup\nwait 160\n'
                 f'down {sx - 80} {sy}\nwait 10\nmove {sx - 80 + 48} {sy}\nwait 40\nup\nwait 160\n'
                 f'down {sx + 80} {sy}\nwait 10\nmove {sx + 80 - 24} {sy}\nwait 40\nup\nwait 160\n'
                 f'down {sx} {sy + 15}\nwait 10\nmove {sx} {sy - 13}\nwait 40\nup\nwait 160\n'
                 f'down {sx} {sy - 25}\nwait 10\nmove {sx} {sy + 3}\nwait 40\nup\nwait 160\n'
                 f'down {sx} {sy + 15}\nwait 10\nmove {sx} {sy - 12}\nwait 40\nup\nwait 160\n')
        script = 'wait 300\n' + steps
        def srv(listener, rootp, r, stop):
            c = accept_conn(listener, 2, stop)
            c.line(1, stop)
            c.send(b'ok\nfield 1 text\n')
            lines = []
            try:
                while True:
                    l = c.line(0.35, stop)
                    if l is None:
                        break
                    lines.append(l.decode())
            except TimeoutError:
                pass
            r['lines'] = [l for l in lines if l not in ('look', 'ahead 1', 'live 1')]
        x = run_sim(script, srv, root=root)
        want = ['type  ', 'type  ', 'key right', 'key right', 'key right', 'key left', 'key up', 'key down']
        S.check('space bar tap, 23/24 px x, 24 px y, 48 px x and 27/28 px y limits',
                x.get('lines') == want, x.get('lines'))
        ok, d = S.case_ok(x)
        S.check('space bar session exits cleanly', ok, d)
    finally:
        drop_roots([root])
    # shift, uppercase and the ?123 layer
    root = new_root()
    try:
        shx, shy = k['shift']
        ax, ay = k['a']
        symx, symy = k['?123']
        k1x, k1y = k['q']  # 1 lies in its place
        script = (f'wait 300\nkeys\ntap {shx} {shy}\nwait 200\nkeys\ntap {ax} {ay}\nwait 200\n'
                  f'tap {symx} {symy}\nwait 200\nkeys\ntap {k1x} {k1y}\nwait 200\n')
        def srv(listener, rootp, r, stop):
            c = accept_conn(listener, 2, stop)
            c.line(1, stop)
            c.send(b'ok\nfield 1 text\n')
            lines = []
            try:
                while True:
                    l = c.line(0.4, stop)
                    if l is None:
                        break
                    lines.append(l.decode())
            except TimeoutError:
                pass
            r['lines'] = [l for l in lines if l not in ('look', 'ahead 1', 'live 1')]
        x = run_sim(script, srv, root=root)
        S.check('shift gives a capital and ?123 gives numbers',
                x.get('lines') == ['type A', 'type 1'] and 'key A ' in x['out'] and 'key 1 ' in x['out'],
                x.get('lines'))
    finally:
        drop_roots([root])


def t_keyboard_delete(S):
    S.begin('keyboard_delete_hold')
    k, _, _ = kb_keys()
    dx, dy = k['del']
    for hold, want_min, want_max, label in [(399, 1, 1, 'tap/del before 400 ms sends one delete'),
                                            (601, 2, 4, 'holding delete repeats')]:
        root = new_root()
        try:
            script = f'wait 200\ndown {dx} {dy}\nwait {hold}\nup\nwait 250\n'
            def srv(listener, rootp, r, stop):
                c = accept_conn(listener, 2, stop)
                c.line(1, stop)
                c.send(b'ok\nfield 1 text\n')
                lines = []
                try:
                    while True:
                        l = c.line(0.35, stop)
                        if l is None:
                            break
                        lines.append(l.decode())
                except TimeoutError:
                    pass
                r['lines'] = [l for l in lines if l not in ('look', 'ahead 1', 'live 1')]
            x = run_sim(script, srv, root=root)
            ds = x.get('lines', []).count('key delete')
            S.check(label, want_min <= ds <= want_max and all(l == 'key delete' for l in x.get('lines', [])),
                    x.get('lines'))
        finally:
            drop_roots([root])


def t_keyboard_close(S):
    S.begin('keyboard_close')
    _, border, _ = kb_keys()
    ov_top = border - 74 - 96
    # The overlay is 96 px above the keys' border; 25/26 px above closes, 23 px above does nothing.
    for y, should_close, label in [
        (ov_top - 25, True, 'tap 25 px above keys closes the page keyboard'),
        (ov_top - 26, True, 'tap 26 px above keys closes the page keyboard'),
        (ov_top - 23, False, 'tap 23 px above keys does nothing'),
    ]:
        root = new_root()
        try:
            script = f'wait 300\ntap 500 {y}\nwait 400\nkeys\nwait 100\n'
            def srv(listener, rootp, r, stop):
                c = accept_conn(listener, 2, stop)
                c.line(1, stop)
                c.send(b'ok\nfield 1 text\n')
                lines = []
                try:
                    while True:
                        l = c.line(0.3, stop)
                        if l is None:
                            break
                        lines.append(l.decode())
                except TimeoutError:
                    pass
                r['lines'] = [l for l in lines if l not in ('look', 'ahead 1', 'live 1')]
            x = run_sim(script, srv, root=root)
            closed = 'key return ' not in x['out']
            got = x.get('lines')
            if should_close:
                S.check(label, closed and got == ['blur', f'tap 500 {y - VY}'], got)
            else:
                S.check(label, not closed and got == [], got)
            if y == ov_top - 25:
                refs = app_refreshes(x['out'])
                S.check('closing the keys does one full GC16 flash',
                        any(r['wf'] == 'GC16' and r['full'] == 1 and r['top'] == VY and r['bottom'] == 1447 for r in refs),
                        refs[-2:])
        finally:
            drop_roots([root])
    # field 0 closes the keyboard from the Mac side without sending a reply line
    root = new_root()
    try:
        script = 'wait 300\nkeys\nwait 200\n'
        def srv(listener, rootp, r, stop):
            c = accept_conn(listener, 2, stop)
            c.line(1, stop)
            c.send(b'ok\nfield 1 text\n')
            c.line(0.5, stop)
            c.send(b'field 0\n')
            lines = []
            try:
                while True:
                    l = c.line(0.3, stop)
                    if l is None:
                        break
                    lines.append(l.decode())
            except TimeoutError:
                pass
            r['lines'] = [l for l in lines if l not in ('look', 'ahead 1', 'live 1')]
        x = run_sim(script, srv, root=root)
        S.check('field 0 closes the keys', 'key return ' not in x['out'] and x.get('lines') == [],
                x.get('lines'))
    finally:
        drop_roots([root])
    # A tap where the keys would be does not open them when they are closed.
    root = new_root()
    try:
        script = 'wait 300\ntap 488 1330\nwait 300\nkeys\nwait 100\n'
        def srv(listener, rootp, r, stop):
            c = accept_conn(listener, 2, stop)
            c.line(1, stop)
            c.send(b'ok\nstate back=1 forward=1 reader=0 canread=0 zoom=2.0 loading=0\n')
            lines = []
            try:
                while True:
                    l = c.line(0.3, stop)
                    if l is None:
                        break
                    lines.append(l.decode())
            except TimeoutError:
                pass
            r['lines'] = [l for l in lines if l not in ('look', 'ahead 1', 'live 1')]
        x = run_sim(script, srv, root=root)
        S.check('a tap where the keys would be opens nothing (view page down instead)',
                'key return ' not in x['out'] and x.get('lines') == ['page down 488 %d' % (1330 - VY)], x.get('lines'))
    finally:
        drop_roots([root])


def t_password(S):
    S.begin('password_field')
    k, border, _ = kb_keys()
    ov_top, ov_end = border - 74 - 96 + 14, border - 74 - 12  # the line box, above the quick row of 74 px (web.c: line_y())
    ax, ay = k['a']
    qx, qy = k['q']
    white = bytes(VW // 8 * VH)
    shots = {}
    for typ in ('text', 'password'):
        root = new_root()
        try:
            de = os.path.join(root, 'dumps', 'pe.pgm')
            d0 = os.path.join(root, 'dumps', 'p0.pgm')
            d1 = os.path.join(root, 'dumps', 'p1.pgm')
            d2 = os.path.join(root, 'dumps', 'p2.pgm')
            script = (f'wait 300\ndump {de}\nwait 50\ntap {ax} {ay}\nwait 100\ndump {d0}\nwait 1200\ndump {d1}\n'
                      f'wait 500\ntap {qx} {qy}\nwait 100\ndump {d2}\nwait 50\n')
            def srv(listener, rootp, r, stop, typ=typ):
                c = accept_conn(listener, 2, stop)
                c.line(1, stop)
                c.send(('ok\nfield 1 %s\n' % typ).encode())
                c.wait_eof(0.6, stop)
            x = run_sim(script, srv, root=root)
            shots[typ] = (pgm(de), pgm(d0), pgm(d1), pgm(d2))
            ok, d = S.case_ok(x)
            S.check(typ + ' field exits cleanly', ok, d)
        finally:
            drop_roots([root])
    te, t0, t1, t2 = shots['text']
    pe, p0, p1, p2 = shots['password']
    S.check('ordinary text keeps showing the letter after 1 s', t0 == t1 and t0 != te)
    S.check('password shows the last letter then a dot after 1 s',
            p0 != p1 and p1 != pe and p0[ov_top * SW:ov_end * SW] != p1[ov_top * SW:ov_end * SW] and
            p0[:ov_top * SW] == p1[:ov_top * SW] and p0[ov_end * SW:] == p1[ov_end * SW:])
    S.check('typing another password letter changes the line again', p1 != p2)


def t_address(S):
    S.begin('address_field')
    k, border, _ = kb_keys()
    border -= 74
    ov_top = border - 96
    addr_top = ov_top - 92
    line_top, line_bot = ov_top + 14, ov_top + 84
    ax, ay = k['a']
    sx, sy = k['space']
    bx, by = k['b']
    dx, dy = k['del']
    cx, cy = k['c']
    ex, ey = k['return']
    root = new_root()
    try:
        de = os.path.join(root, 'dumps', 'a0.pgm')
        dt = os.path.join(root, 'dumps', 'a1.pgm')
        dg = os.path.join(root, 'dumps', 'a2.pgm')
        steps = (f'wait 300\n{SHOW_BAR}tap 300 70\nwait 400\n' + f'dump {de}\nwait 50\n' +
                 f'tap {ax} {ay}\nwait 150\ntap {sx} {sy}\nwait 150\ntap {bx} {by}\nwait 150\n' + f'dump {dt}\nwait 50\n' +
                 f'tap {dx} {dy}\nwait 150\ntap {cx} {cy}\nwait 150\ntap {ex} {ey}\nwait 500\n' + f'dump {dg}\nwait 100\n')
        def srv(listener, rootp, r, stop):
            c = accept_conn(listener, 2, stop)
            c.line(1, stop)
            c.send(b'ok\n')
            lines = []
            try:
                while True:
                    l = c.line(0.35, stop)
                    if l is None:
                        break
                    lines.append(l.decode())
            except TimeoutError:
                pass
            r['lines'] = [l for l in lines if l not in ('look', 'ahead 1', 'live 1')]
        x = run_sim(steps, srv, root=root)
        S.check('address typing and Enter send go with spaces and delete',
                x.get('lines') == ['go a c'], x.get('lines'))
        S.check('the address text field visibly shows typed text',
                pgm(dt)[line_top * SW:line_bot * SW] != pgm(de)[line_top * SW:line_bot * SW])
        refs = app_refreshes(x['out'])
        S.check('leaving the address field closes the keys with a full flash',
                any(r['wf'] == 'GC16' and r['full'] == 1 and r['top'] == VY and r['bottom'] == 1447 for r in refs))
        ok, d = S.case_ok(x)
        S.check('address go session exits cleanly', ok, d)
    finally:
        drop_roots([root])
    # A tap outside closes the address overlay; 25/26 px above closes, 23 px above does nothing.
    for y, should_close, label in [
        (addr_top - 25, True, 'tap 25 px above address overlay closes it'),
        (addr_top - 26, True, 'tap 26 px above address overlay closes it'),
        (addr_top - 23, False, 'tap 23 px above address overlay does nothing'),
    ]:
        root = new_root()
        try:
            script = f'wait 200\n{SHOW_BAR}tap 300 70\nwait 300\ntap 500 {y}\nwait 400\nkeys\nwait 100\n'
            def srv(listener, rootp, r, stop):
                c = accept_conn(listener, 2, stop)
                c.line(1, stop)
                c.send(b'ok\n')
                lines = []
                try:
                    while True:
                        l = c.line(0.3, stop)
                        if l is None:
                            break
                        lines.append(l.decode())
                except TimeoutError:
                    pass
                r['lines'] = [l for l in lines if l not in ('look', 'ahead 1', 'live 1')]
            x = run_sim(script, srv, root=root)
            is_open = 'key go ' in x['out']
            S.check(label, (not is_open) == should_close and x.get('lines') == [], x.get('lines'))
        finally:
            drop_roots([root])


def t_leave(S):
    S.begin('leave')
    root = new_root()
    try:
        later = os.path.join(root, 'dumps', 'later.pgm')
        script = f'wait 1000\ndump {later}\nwait 1000\n'
        def srv(listener, rootp, r, stop):
            c = accept_conn(listener, 2, stop)
            r['hello'] = c.line(1, stop)
            c.send(b'ok\n')
            r['look'] = c.line(1, stop)
            c.send(b'leave\n')
            r['eof'] = c.wait_eof(0.5, stop)
        x = run_sim(script, srv, root=root)
        S.check('leave closes the app, not the script marker',
                x['rc'] == 0 and not x['timeout'] and not os.path.exists(later) and 'exit 0' in x['out'],
                (x['rc'], x['timeout'], os.path.exists(later), x['out'][-80:]))
    finally:
        drop_roots([root])


def t_leave_cache(S):
    S.begin('leave_cache')
    root = new_root()
    try:
        data = bytearray(VW // 8 * VH)
        for y in range(64, 96):
            for x in range(64, 96):
                data[y * (VW // 8) + x // 8] |= 0x80 >> (x % 8)
        data = bytes(data)
        d_early = os.path.join(root, 'dumps', 'early.pgm')
        d_live = os.path.join(root, 'dumps', 'live.pgm')

        def srvA(listener, rootp, r, stop):
            c = accept_conn(listener, 2, stop)
            c.line(1, stop)
            c.send(b'ok\n')
            c.line(1, stop)
            c.send(raw_frame(1, 0, 0, VW, VH, data))
            if wait_shown(c, 1, 2, stop):
                c.send(b'leave\n')
            c.wait_eof(0.5, stop)
        run_sim('wait 3000\n', srvA, root=root)
        S.check('/tmp/web.last is written after a frame and leave',
                os.path.exists(os.path.join(root, 'tmp/web.last')) and
                os.path.getsize(os.path.join(root, 'tmp/web.last')) > 0)

        data2 = bytearray(VW // 8 * VH)
        for y in range(200, 240):
            for x in range(200, 240):
                data2[y * (VW // 8) + x // 8] |= 0x80 >> (x % 8)
        data2 = bytes(data2)
        script = f'wait 1000\ndump {d_early}\nwait 3000\ndump {d_live}\nwait 100\n'

        def srvB(listener, rootp, r, stop):
            c = accept_conn(listener, 2, stop)
            r['hello'] = c.line(1, stop)
            # hold the new live handshake until the early (RAM) screen is dumped
            end = time.time() + 2
            while not os.path.exists(d_early) and time.time() < end and not stop.is_set():
                time.sleep(0.001)
            c.send(b'ok\n')
            r['look'] = c.line(1, stop)
            c.send(pb_frame(1, 0, 0, VW, VH, data2, True))
            r['shown'] = wait_shown(c, 1, 2, stop)
            c.wait_eof(0.5, stop)
        x = run_sim(script, srvB, root=root)
        exp1 = bytearray(VW * VH)
        apply_box(exp1, 0, 0, VW, VH, data)
        exp2 = bytearray(VW * VH)
        apply_box(exp2, 0, 0, VW, VH, data2)
        S.check('coming back shows the last picture at once from /tmp/web.last',
                view_of(pgm(d_early)) == expected_pixels(exp1))
        S.check('the live picture then replaces the cached one',
                view_of(pgm(d_live)) == expected_pixels(exp2))
        ok, d = S.case_ok(x)
        S.check('cache session exits cleanly', ok, d)
    finally:
        drop_roots([root])


def t_sleep(S):
    S.begin('sleep_wake')
    root = new_root()
    try:
        script = 'wait 200\npower\nwait 1000\nwait 500\n'
        def srv(listener, rootp, r, stop):
            c = accept_conn(listener, 2, stop)
            r['hello1'] = c.line(1, stop)
            c.send(b'ok\n')
            c.line(1, stop)
            c.wait_eof(1, stop)
            c2 = accept_conn(listener, 1.5, stop)
            r['hello2'] = c2.line(1, stop) if c2 else None
            if c2:
                c2.send(b'ok\n')
            res = r
            res['hello1_ok'] = res.get('hello1') == HELLO
        x = run_sim(script, srv, root=root)
        S.check('power closes the connection before sleep',
                'sleep' in x['out'].splitlines() and 'wake' in x['out'].splitlines() and
                x['out'].find('sleep') < x['out'].find('wake'))
        S.check('after wake the connection is opened again', x.get('hello2') == HELLO, x.get('hello2'))
        ok, d = S.case_ok(x)
        S.check('sleep/wake exits cleanly', ok, d)
    finally:
        drop_roots([root])


def t_many_fast(S):
    S.begin('many_frames_fast')
    root = new_root()
    try:
        white = bytes(VW // 8 * VH)
        expected = bytearray(VW * VH)
        apply_box(expected, 0, 0, VW, VH, white)
        frames = [raw_frame(1, 0, 0, VW, VH, white)]
        for i in range(40):
            x = 8 * (i % 10)
            y = 8 * (i // 10) + 200
            data = bytes([(0xA5 + i) & 255]) * 8
            n = i + 2
            if i % 2:
                frames.append(pb_frame(n, x, y, 8, 8, data, i % 5 == 0))
            else:
                frames.append(raw_frame(n, x, y, 8, 8, data))
            apply_box(expected, x, y, 8, 8, data)
        blob = b''.join(frames)
        dump = os.path.join(root, 'dumps', 'many.pgm')
        script = f'wait 50000\ndump {dump}\nwait 100\n'
        def srv(listener, rootp, r, stop):
            c = accept_conn(listener, 2, stop)
            c.line(1, stop)
            c.send(b'ok\n')
            c.line(1, stop)
            c.send(blob)
            shown = []
            try:
                while True:
                    l = c.line(0.5, stop)
                    if l is None:
                        break
                    if l.startswith(b'shown '):
                        shown.append(l.decode())
            except TimeoutError:
                pass
            r['shown'] = shown
            c.wait_eof(0.4, stop)
        x = run_sim(script, srv, root=root, timeout=8)
        S.check('41 frames sent at once all get shown N in order',
                x.get('shown') == [f'shown {i}' for i in range(1, 42)], len(x.get('shown') or []))
        S.check('the screen ends showing all frames of the burst',
                view_of(pgm(dump)) == expected_pixels(expected))
        ok, d = S.case_ok(x)
        S.check('many frames fast exits cleanly', ok, d)
    finally:
        drop_roots([root])


def t_partial_hold(S):
    S.begin('partial_frame_hold')
    root = new_root()
    try:
        white = bytes(VW // 8 * VH)
        data2 = pattern(32 // 8 * 16, 77)
        d1 = os.path.join(root, 'dumps', 's1.pgm')
        d2 = os.path.join(root, 'dumps', 's2.pgm')
        d3 = os.path.join(root, 'dumps', 's3.pgm')
        d4 = os.path.join(root, 'dumps', 's4.pgm')
        script = (f'wait 1000\ndump {d1}\nwait 1500\ndump {d2}\nwait 1000\ndump {d3}\n'
                  f'wait 1000\ndump {d4}\nwait 100\n')
        data3 = bytes([0xff]) * 8
        def srv(listener, rootp, r, stop):
            c = accept_conn(listener, 2, stop)
            c.line(1, stop)
            c.send(b'ok\n')
            c.line(1, stop)
            c.send(raw_frame(1, 0, 0, VW, VH, white))
            if not wait_shown(c, 1, 2, stop):
                r['err'] = 'no shown 1'
                return
            hdr = f'frame 2 8 8 32 16 raw {len(data2)}\n'.encode()
            c.send(hdr + data2[:17])
            # let the script dump the screen while the frame is incomplete
            end = time.time() + 2
            while not os.path.exists(d1) and time.time() < end and not stop.is_set():
                time.sleep(0.001)
            c.send(data2[17:])
            r['shown2'] = wait_shown(c, 2, 2, stop)
            # wait for the next dump, then send a partial header only
            end = time.time() + 2
            while not os.path.exists(d2) and time.time() < end and not stop.is_set():
                time.sleep(0.001)
            c.send(b'frame 3 16 16 8 8 raw 8\n' + bytes([0xFF]) * 3)
            end = time.time() + 2
            while not os.path.exists(d3) and time.time() < end and not stop.is_set():
                time.sleep(0.001)
            c.send(data3[3:])
            r['shown3'] = wait_shown(c, 3, 2, stop)
            end = time.time() + 2
            while not os.path.exists(d4) and time.time() < end and not stop.is_set():
                time.sleep(0.001)
            c.wait_eof(0.4, stop)
        x = run_sim(script, srv, root=root)
        exp2 = bytearray(VW * VH)
        apply_box(exp2, 8, 8, 32, 16, data2)
        exp3 = bytearray(exp2)
        apply_box(exp3, 16, 16, 8, 8, data3)
        white_exp = expected_pixels(bytearray(VW * VH))
        S.check('a frame is drawn only when complete; partial header/data shows previous',
                view_of(pgm(d1)) == white_exp and view_of(pgm(d2)) == expected_pixels(exp2) and
                view_of(pgm(d3)) == expected_pixels(exp2))
        S.check('the rest of the frame draws once it arrives',
                view_of(pgm(d4)) == expected_pixels(exp3) and x.get('shown2') and x.get('shown3'))
        ok, d = S.case_ok(x)
        S.check('partial frame session exits cleanly', ok, d)
    finally:
        drop_roots([root])


def t_line_rules(S):
    S.begin('line_rules')
    probe = raw_frame(99, 0, 0, 8, 8, b'\0' * 8)
    cases = [
        ('unknown line is ignored', b'frobnicate 1 2\n', True),
        ('valid UTF-8 say is accepted', 'say héllo 日本 😀\n'.encode(), True),
        ('unknown line of exactly 4096 bytes is accepted', b'x' * 4095 + b'\n', True),
        ('a say line of exactly 4096 bytes is accepted', b'say ' + b'y' * 4091 + b'\n', True),
        ('unknown line of 4097 bytes closes', b'x' * 4096 + b'\n', False),
        ('multibyte line over 4096 bytes closes', ('é'.encode() * 2048) + b'\n', False),
        ('invalid UTF-8 byte closes', b'say \xff\n', False),
        ('truncated UTF-8 sequence closes', b'say \xc3\n', False),
        ('overlong UTF-8 closes', b'say \xc0\x80\n', False),
    ]
    for name, payload, keep in cases:
        root = new_root()
        try:
            script = 'wait 50000\n'
            def srv(listener, rootp, r, stop, payload=payload):
                c = accept_conn(listener, 2, stop)
                c.line(1, stop)
                c.send(b'ok\n' + payload + probe)
                seen = []
                try:
                    while True:
                        l = c.line(0.5, stop)
                        if l is None:
                            break
                        seen.append(l.decode('utf-8', 'replace'))
                        if l == b'shown 99':
                            break
                except TimeoutError:
                    pass
                r['seen'] = seen
            x = run_sim(script, srv, root=root)
            alive = 'shown 99' in x.get('seen', [])
            S.check(name, alive == keep, x.get('seen'))
            ok, d = S.case_ok(x)
            S.check(name + ' exits cleanly', ok, d)
        finally:
            drop_roots([root])


def t_bad_frames(S):
    S.begin('bad_frames')
    probe = raw_frame(99, 0, 0, 8, 8, b'\0' * 8)
    cases = [
        ('X not multiple of 8', b'frame 2 4 0 8 8 raw 8\n' + bytes(8)),
        ('W not multiple of 8', b'frame 2 0 0 12 8 raw 12\n' + bytes(12)),
        ('box outside X', b'frame 2 8 0 1072 8 raw 1072\n' + bytes(1072)),
        ('box outside Y', b'frame 2 0 8 8 1444 raw 1444\n' + bytes(1444)),
        ('negative X', b'frame 2 -8 0 8 8 raw 8\n' + bytes(8)),
        ('negative Y', b'frame 2 0 -8 8 8 raw 8\n' + bytes(8)),
        ('raw smaller than box', b'frame 2 0 0 8 8 raw 7\n' + bytes(7)),
        ('raw larger than box', b'frame 2 0 0 8 8 raw 9\n' + bytes(9)),
        ('zero width', b'frame 2 0 0 0 8 raw 0\n'),
        ('zero height', b'frame 2 0 0 8 0 raw 0\n'),
        ('pb expands too far', b'frame 2 0 0 8 1 pb 2\n' + bytes([0xff, 0x00])),
        ('pb too short', b'frame 2 0 0 8 2 pb 1\n' + bytes([0x00])),
        ('pb truncated repeat', b'frame 2 0 0 8 1 pb 1\n' + bytes([0xff])),
        ('unknown code', b'frame 2 0 0 8 8 zz 8\n' + bytes(8)),
    ]
    for name, payload in cases:
        root = new_root()
        try:
            script = 'wait 50000\n'
            def srv(listener, rootp, r, stop, payload=payload):
                c = accept_conn(listener, 2, stop)
                c.line(1, stop)
                c.send(b'ok\n')
                c.line(1, stop)
                c.send(payload + probe)
                seen = []
                try:
                    while True:
                        l = c.line(0.5, stop)
                        if l is None:
                            break
                        seen.append(l.decode('utf-8', 'replace'))
                        if l == b'shown 99':
                            break
                except TimeoutError:
                    pass
                r['seen'] = seen
            x = run_sim(script, srv, root=root)
            S.check(name + ' ends the connection', 'shown 99' not in x.get('seen', []), x.get('seen'))
            ok, d = S.case_ok(x)
            S.check(name + ' exits cleanly', ok, d)
        finally:
            drop_roots([root])


def t_cuts(S):
    S.begin('cuts')
    root = new_root()
    try:
        # Every byte of a Mac-to-Kindle conversation after hello.
        conv = (b'ok\n' + 'say hé\n'.encode() +
                raw_frame(1, 0, 0, 8, 1, b'\x80') +
                pb_frame(2, 0, 1, 8, 1, b'\x00', True) +
                b'clean 0 0 8 1\n')
        bad = 0
        for k in range(len(conv) + 1):
            def srv(listener, rootp, r, stop, k=k):
                c = accept_conn(listener, 0.8, stop)
                if not c:
                    return
                c.line(0.5, stop)
                if k:
                    c.send(conv[:k])
                c.c.close()
            x = run_sim('wait 2000\n', srv, root=root, timeout=3)
            ok, d = S.case_ok(x)
            if not ok:
                bad += 1
                S.check(f'cut at Mac conversation byte {k} survives', False, d)
        S.check(f'all {len(conv) + 1} Mac conversation cuts survive without crash or hang', bad == 0, bad)
        # Every byte of what the Kindle sends first (hello, then look after ok).
        hello = HELLO + b'\n'
        bad2 = 0
        for k in range(len(hello) + len(b'look\n')):
            def srv2(listener, rootp, r, stop, k=k):
                c = accept_conn(listener, 0.8, stop)
                if not c:
                    return
                if k < len(hello):
                    c.raw(k, 0.4, stop)
                    c.c.close()
                else:
                    l = c.line(0.5, stop)
                    c.send(b'ok\n')
                    c.raw(k - len(hello), 0.4, stop)
                    c.c.close()
            x = run_sim('wait 2000\n', srv2, root=root, timeout=3)
            ok, d = S.case_ok(x)
            if not ok:
                bad2 += 1
                S.check(f'cut at Kindle byte {k} survives', False, d)
        S.check('all cuts of the Kindle hello and look survive without crash or hang', bad2 == 0, bad2)
    finally:
        drop_roots([root])


def t_random(S):
    S.begin('random')
    base_seed = S.seed
    n_sessions = 3
    cps = 4
    for si in range(n_sessions):
        seed = base_seed * 1000 + si
        rng = random.Random(seed)
        root = new_root()
        try:
            dumps = [os.path.join(root, 'dumps', f'r{i}.pgm') for i in range(cps)]
            script = ''.join(f'wait 2500\ndump {d}\n' for d in dumps) + 'wait 3000\n'
            r = {}

            def srv(listener, rootp, res, stop):
                c = accept_conn(listener, 2, stop)
                h = c.line(1, stop)
                if h != HELLO:
                    res['bad_hello'] = h
                    return
                c.send(b'ok\n')
                c.line(1, stop)
                expected = bytearray(VW * VH)
                white = bytes(VW // 8 * VH)
                c.send(raw_frame(1, 0, 0, VW, VH, white))
                if not wait_shown(c, 1, 1.5, stop):
                    res['err'] = 'no shown 1'
                    return
                apply_box(expected, 0, 0, VW, VH, white)
                next_n = 2
                pending = None
                snaps = []

                def send_complete():
                    nonlocal next_n
                    n = next_n
                    next_n += 1
                    for _ in range(20):
                        x = rng.randrange(0, VW // 8) * 8
                        w = rng.choice([8, 16, 24, 32, 56, 64, 136, 16, 8, 1072])
                        if x + w > VW:
                            x = (VW - w)
                        hgt = rng.choice([1, 2, 4, 5, 8, 17, 33, 100])
                        y = rng.randrange(0, VH - hgt + 1)
                        break
                    raw = pattern(w // 8 * hgt, rng.randrange(1, 100000))
                    code = rng.choice(['raw', 'pb'])
                    data = raw_frame(n, x, y, w, hgt, raw) if code == 'raw' else pb_frame(n, x, y, w, hgt, raw, rng.random() < 0.3)
                    c.send(data)
                    if not wait_shown(c, n, 2, stop):
                        raise RuntimeError(f'no shown {n}')
                    apply_box(expected, x, y, w, hgt, raw)

                def send_random_lines():
                    opts = []
                    if rng.random() < 0.5:
                        opts.append(f'state back={rng.randrange(2)} forward={rng.randrange(2)} reader={rng.randrange(2)} '
                                    f'canread={rng.randrange(2)} zoom={rng.choice(["2.0", "2.5"])} loading={rng.randrange(2)}\n')
                    if rng.random() < 0.4:
                        opts.append('url http://example.com/' + 'a' * rng.randrange(1, 20) + '\n')
                    if rng.random() < 0.4:
                        opts.append('title ' + rng.choice(['Hello', 'Tést', 'A B C']) + '\n')
                    if rng.random() < 0.4:
                        opts.append('frobnicate ' + 'z' * rng.randrange(1, 40) + '\n')
                    if rng.random() < 0.4:
                        # sometimes a valid clean, sometimes one that does not fit
                        if rng.random() < 0.5:
                            opts.append(f'clean {rng.randrange(0, VW // 8) * 8} {rng.randrange(VH)} 8 1\n')
                        else:
                            opts.append('clean 2000 0 8 1\n')
                    for o in opts:
                        c.send(o.encode())

                def wait_dump(path):
                    end = time.time() + 3
                    while not os.path.exists(path) and time.time() < end and not stop.is_set():
                        time.sleep(0.001)
                    return os.path.exists(path)

                for ci, dp in enumerate(dumps):
                    if not wait_dump(dp):
                        raise RuntimeError(f'dump {ci} not written')
                    snaps.append(bytes(expected))
                    if pending is not None:
                        c.send(pending['rest'])
                        if not wait_shown(c, pending['n'], 2, stop):
                            raise RuntimeError(f"no shown {pending['n']}")
                        apply_box(expected, *pending['box'], pending['raw'])
                        pending = None
                    send_random_lines()
                    for _ in range(rng.randrange(1, 3)):
                        send_complete()
                    if ci < cps - 1 and rng.random() < 0.65:
                        # start a frame and leave it incomplete across the next dump
                        n = next_n
                        next_n += 1
                        w = rng.choice([8, 16, 24, 32, 56])
                        hgt = rng.choice([1, 2, 4, 8, 17])
                        x = rng.randrange(0, VW // 8) * 8
                        if x + w > VW:
                            x = VW - w
                        y = rng.randrange(0, VH - hgt + 1)
                        raw = pattern(w // 8 * hgt, rng.randrange(1, 100000))
                        code = rng.choice(['raw', 'pb'])
                        body = raw_frame(n, x, y, w, hgt, raw) if code == 'raw' else pb_frame(n, x, y, w, hgt, raw)
                        cut = rng.randrange(1, len(body))
                        c.send(body[:cut])
                        pending = {'rest': body[cut:], 'n': n, 'box': (x, y, w, hgt), 'raw': raw}
                if pending is not None:
                    c.send(pending['rest'])
                    wait_shown(c, pending['n'], 2, stop)
                res['snaps'] = snaps
                c.wait_eof(0.4, stop)

            x = run_sim(script, srv, root=root, timeout=8)
            ok, d = S.case_ok(x)
            snaps = x.get('snaps')
            if not ok or snaps is None or len(snaps) != cps:
                S.check(f'random conversation seed {seed} survives without crash or hang', False,
                        d + f' snaps={None if snaps is None else len(snaps)}')
            else:
                S.check(f'random conversation seed {seed} survives without crash or hang', True)
                for ci, dp in enumerate(dumps):
                    exp = bytes(snaps[ci]).translate(EXPECTED_TABLE)
                    S.check(f'random seed {seed} dump {ci} shows the last complete frame',
                            view_of(pgm(dp)) == exp)
        finally:
            drop_roots([root])


GROUPS = [
    ('hello_ok', t_hello_ok),
    ('hello_no_bad', t_hello_no_bad),
    ('offline_page', t_offline_page),
    ('offline_saved', t_offline_saved),
    ('offline_timeout', t_offline_timeout),
    ('offline_retry', t_offline_retry),
    ('frames_full_raw_pb', t_frames_full),
    ('frames_box_matrix', t_frames_boxes),
    ('refresh_rules', t_refresh_rules),
    ('clean_rules', t_clean_rules),
    ('tap_zones', t_tap_zones),
    ('toolbar_actions', t_toolbar_actions),
    ('toolbar_boundaries', t_toolbar_boundaries),
    ('state_gating', t_state_gating),
    ('state_visual', t_state_visual),
    ('url_title_address', t_url_title_address),
    ('say_saved', t_say_saved),
    ('swipes_limits', t_swipes),
    ('keyboard_text', t_keyboard_text),
    ('keyboard_field_types', t_keyboard_types),
    ('keyboard_space_layers', t_keyboard_arrows),
    ('keyboard_delete_hold', t_keyboard_delete),
    ('keyboard_close', t_keyboard_close),
    ('password_field', t_password),
    ('address_field', t_address),
    ('leave', t_leave),
    ('leave_cache', t_leave_cache),
    ('sleep_wake', t_sleep),
    ('many_frames_fast', t_many_fast),
    ('partial_frame_hold', t_partial_hold),
    ('line_rules', t_line_rules),
    ('bad_frames', t_bad_frames),
    ('cuts', t_cuts),
    ('random', t_random),
]


def main(argv):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', action='append', default=[], help='run only groups containing this name')
    ap.add_argument('--seed', type=int, default=1)
    args = ap.parse_args(argv)
    S = Suite()
    S.seed = args.seed
    selected = [(n, f) for n, f in GROUPS if not args.only or any(o in n for o in args.only)]
    for name, fn in selected:
        try:
            fn(S)
        except Exception as e:
            S.begin(name)
            S.check('test group did not finish', False, repr(e))
    for g, label, detail in S.fails:
        cmd = f'python3 apps/tests/test_web.py --only {g} --seed {args.seed}'
        print(f'FAIL [{g}] {label}: {detail}')
        print(f'  repeat: {cmd}')
    print(f'{S.checks} checks, {len(S.fails)} failed')
    return 1 if S.fails else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
