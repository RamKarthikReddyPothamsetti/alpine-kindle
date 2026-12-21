#!/usr/bin/env python3
"""Edge-Back rule for every screen of every app (apps/gest.h gest_nav, apps/SPEC-1B.md section 0).

A swipe to the right is Back only when it begins within 120 px of the left edge; one that begins elsewhere
does nothing at all. In Books no swipe turns a page.

First-screen table (what a swipe from x < 120 does on the app's first screen):
    app / screen          first-screen edge swipe
    notes / list          nothing
    files / home          nothing
    books / library       nothing
    wifi                  nothing
    video / list          same as its Back button (leaves the app, exit 0)
    ai / list             nothing
    more                  same as its Back button (leaves the app, exit 0)
    settings              nothing
    web / page            same as its Back button (sends back to the Mac)

For every other screen listed below the swipe from x = 0, 60 and 119 (300 px right) must give exactly the
same picture, files and exit status as the screen's Back button. The video film has no Back button drawn on
its screen; its Back action closes the film to the list, so the edge swipes must show the list picture. A
swipe from x = 121, 300 or 700 must leave the screen dot for dot, change no file under /mnt/us and send
nothing that is not routine link/picture traffic (fake_mac.lines() hides touch, look and shown). A 170 px
swipe and a 300 right / 200 down swipe from the edge are not Back.

    python3 apps/tests/test_edge_back.py

Prints failures, then "N checks, M failed (self-written)". Standard library only.
"""
import ctypes
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import zlib
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault('ALPINE_WORK', os.path.join(os.path.dirname(os.path.dirname(HERE)), '.tmp', 'opencode'))
import common  # noqa: E402
from common import APPS, H, W, pic_diff  # noqa: E402

WORK = common.work_dir('edge-back')
SHELL = common.shell_copy(WORK, 'shell')
TMP = os.path.join(WORK, 'runs')
os.makedirs(TMP, exist_ok=True)
CHECK_LOCK = threading.Lock()
CHECKS = 0
FAILS = []
_SERIAL = [0]


def check(name, ok, detail=''):
    global CHECKS
    with CHECK_LOCK:
        CHECKS += 1
        if not ok:
            msg = name if detail == '' else f'{name}: {detail}'
            FAILS.append(msg)
            print('FAIL ' + msg, flush=True)
    return bool(ok)


def same_pic(a, b):
    return a is not None and b is not None and a.w == b.w and a.h == b.h and a.px == b.px


def pic_diff_detail(a, b):
    if a is None or b is None:
        return f'picture missing ({a is not None}, {b is not None})'
    return pic_diff(a, b)


def snapshot_us(root):
    """Every name, kind and byte under SIM_ROOT/mnt/us (dates are real time, not the virtual clock)."""
    top = os.path.join(root, 'mnt', 'us')
    out = {}
    if not os.path.isdir(top):
        return out
    for base, dirs, files in os.walk(top):
        dirs.sort()
        rel = os.path.relpath(base, top)
        if rel != '.':
            out[rel + '/'] = ('d', None)
        for name in sorted(files) + [d for d in dirs if os.path.islink(os.path.join(base, d))]:
            p = os.path.join(base, name)
            key = os.path.relpath(p, top)
            if os.path.islink(p):
                out[key] = ('l', os.readlink(p))
            else:
                with open(p, 'rb') as f:
                    out[key] = ('f', f.read())
    return out


def diff_snaps(a, b):
    if a == b:
        return ''
    lost = sorted(k for k in a if k not in b)
    new = sorted(k for k in b if k not in a)
    changed = sorted(k for k in a if k in b and a[k] != b[k])
    bits = []
    if lost:
        bits.append('gone ' + ', '.join(lost[:4]))
    if new:
        bits.append('new ' + ', '.join(new[:4]))
    if changed:
        bits.append('changed ' + ', '.join(changed[:4]))
    return '; '.join(bits)


# ---- network fakes and helpers ----------------------------------------------------------------------------------------

class VideoServer:
    """Tiny Mac half: answers `list` with two films and records every line."""
    def __init__(self):
        self.lines = []
        self.stop_evt = threading.Event()
        self.sock = socket.create_server(('127.0.0.1', 0))
        self.port = self.sock.getsockname()[1]
        self.sock.settimeout(0.05)
        self.conns = []
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while not self.stop_evt.is_set():
            try:
                c, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            self.conns.append(c)
            threading.Thread(target=self._serve, args=(c,), daemon=True).start()

    def _send(self, c, data):
        try:
            c.sendall(data)
        except OSError:
            pass

    def _serve(self, c):
        c.settimeout(0.05)
        buf = b''
        while not self.stop_evt.is_set():
            try:
                d = c.recv(65536)
            except socket.timeout:
                continue
            except OSError:
                break
            if not d:
                break
            buf += d
            while b'\n' in buf:
                raw, buf = buf.split(b'\n', 1)
                line = raw.decode('utf-8', 'replace')
                self.lines.append(line)
                if line == 'list':
                    body = b'id1\tFirst Film\t60000\t5000\nid2\tSecond Film\t120000\t0\n'
                    self._send(c, b'L' + struct.pack('<I', len(body)) + body)
        try:
            c.close()
        except OSError:
            pass

    def stop(self):
        self.stop_evt.set()
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()
        for c in self.conns:
            try:
                c.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                c.close()
            except OSError:
                pass


class AiServer:
    """Tiny Mac half for the AI JSON line: one talk on the list, a short talk when opened."""
    def __init__(self):
        self.lines = []
        self.stop_evt = threading.Event()
        self.sock = socket.create_server(('127.0.0.1', 0))
        self.port = self.sock.getsockname()[1]
        self.sock.settimeout(0.05)
        self.conns = []
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while not self.stop_evt.is_set():
            try:
                c, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            self.conns.append(c)
            threading.Thread(target=self._serve, args=(c,), daemon=True).start()

    def _send(self, c, obj):
        try:
            c.sendall((json.dumps(obj, ensure_ascii=False, separators=(',', ':')) + '\n').encode())
        except OSError:
            pass

    def _serve(self, c):
        c.settimeout(0.05)
        buf = b''
        while not self.stop_evt.is_set():
            try:
                d = c.recv(65536)
            except socket.timeout:
                continue
            except OSError:
                break
            if not d:
                break
            buf += d
            while b'\n' in buf:
                raw, buf = buf.split(b'\n', 1)
                line = raw.decode('utf-8', 'replace')
                self.lines.append(line)
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                what = obj.get('do')
                if what == 'list':
                    self._send(c, {'is': 'list', 'talks': [{'id': 't1', 'title': 'Alpha talk', 'when': 1797588720}]})
                elif what == 'open':
                    self._send(c, {'is': 'talk', 'id': obj.get('id', 't1'), 'title': 'Alpha talk',
                                   'turns': [{'who': 'me', 'text': 'Hello there'},
                                             {'who': 'ai', 'text': 'A short answer from the Mac.'}]})
        try:
            c.close()
        except OSError:
            pass

    def stop(self):
        self.stop_evt.set()
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()
        for c in self.conns:
            try:
                c.close()
            except OSError:
                pass


class WebServer:
    """apps/web/fake_mac.py with a page and one page behind it, so Back really changes the picture."""
    def __init__(self):
        sys.path.insert(0, os.path.join(APPS, 'web'))
        from fake_mac import FakeMac, Page
        self.mac = FakeMac()
        self.port = self.mac.port
        self.mac.here = Page(2)
        self.mac.back = [Page(1)]

    def stop(self):
        self.mac.stop()

    def lines(self):
        return self.mac.lines()


# ---- templates --------------------------------------------------------------------------------------------------------

def _dirs(root, *names):
    for n in names:
        os.makedirs(os.path.join(root, n), exist_ok=True)


def _put(root, rel, data, mode=None):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'wb') as f:
        f.write(data if isinstance(data, bytes) else data.encode())
    if mode is not None:
        os.chmod(p, mode)
    return p


def _write_png_grey(path, w, h, px):
    def chunk(tag, payload):
        return struct.pack('>I', len(payload)) + tag + payload + struct.pack('>I', zlib.crc32(tag + payload) & 0xffffffff)
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw.extend(px[y * w:(y + 1) * w])
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n')
        f.write(chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 0, 0, 0, 0)))
        f.write(chunk(b'IDAT', zlib.compress(bytes(raw), 6)))
        f.write(chunk(b'IEND', b''))


def _base_root(root):
    _dirs(root, 'bin', 'tmp', 'etc', 'run', 'proc', 'sys', 'root/apps', 'mnt/us/documents', 'mnt/us/notes',
          'mnt/us/sketches', 'mnt/us/screenshots', 'mnt/us/saved', 'mnt/us/system', 'mnt/us/linux',
          'mnt/us/linux/reader', 'mnt/us/linux/ai')


def _fnv_path(path):
    h = 2166136261
    mask = (1 << (ctypes.sizeof(ctypes.c_ulong) * 8)) - 1
    for b in path.encode():
        h = ((h ^ b) * 16777619) & mask
    return f'{h:08x}'


def build_template(app):
    root = os.path.join(WORK, 'templates', app)
    shutil.rmtree(root, ignore_errors=True)
    _base_root(root)
    if app == 'notes':
        a = _put(root, 'mnt/us/notes/a.txt', 'Alpha note\nsecond line\n')
        b = _put(root, 'mnt/us/notes/b.txt', 'Beta note\n')
        os.utime(a, (1797580000, 1797580000))
        os.utime(b, (1797570000, 1797570000))
    elif app == 'files':
        _put(root, 'mnt/us/documents/note.txt', ''.join(f'line {i} of the text file\n' for i in range(60)))
        px = bytes(((x * 7 + y * 13) & 0xff) for y in range(64) for x in range(64))
        _write_png_grey(os.path.join(root, 'mnt/us/documents/picture.png'), 64, 64, px)
    elif app == 'books':
        book = {'pages': 40, 'reflow': 1, 'title': 'Coded', 'author': 'Me'}
        _put(root, 'mnt/us/documents/b.epub', json.dumps(book) + '\n')
        shutil.copy(os.path.join(APPS, 'sim', 'fake-mutool.py'), os.path.join(root, 'bin', 'mutool'))
        os.chmod(os.path.join(root, 'bin', 'mutool'), 0o755)
        state = ('path /mnt/us/documents/b.epub\ntitle Coded\npage 10\nem 30\nmode 0\n'
                 'opened 1797500000\nmark 3\nmark 20\nmark 30\n')
        _put(root, f'mnt/us/linux/reader/{_fnv_path("/mnt/us/documents/b.epub")}.txt', state)
    elif app == 'wifi':
        os.symlink(os.path.join(APPS, 'sim', 'fake-wpa_cli'), os.path.join(root, 'bin', 'wpa_cli'))
    elif app == 'settings':
        _put(root, 'etc/alpine-release', '3.21.0\n')
        _put(root, 'sys/devices/system/cpu/cpu0/cpufreq/scaling_governor', 'ondemand\n')
        _put(root, 'sys/class/power_supply/max77696-battery/cycle_count', '42\n')
    return root


_TEMPLATES = {}


def template(app):
    if app not in _TEMPLATES:
        _TEMPLATES[app] = build_template(app)
    return _TEMPLATES[app]


# ---- one run of one app -----------------------------------------------------------------------------------------------

class Result:
    def __init__(self, started, before, after, snap_before, snap_after, off, code, out, err, mac_lines, timed_out):
        self.started = started
        self.before, self.after = before, after
        self.snap_before, self.snap_after = snap_before, snap_after
        self.off, self.code = off, code
        self.out, self.err = out, err
        self.mac_lines = mac_lines
        self.timed_out = timed_out

    def ended(self):
        return any(l.startswith('exit ') for l in self.out.splitlines())

    def exit_code(self):
        ex = [l for l in self.out.splitlines() if l.startswith('exit ')]
        return int(ex[-1].split()[1]) if ex else None

    def outcome(self):
        return (self.ended(), self.exit_code(), None if self.after is None else (self.after.w, self.after.h, self.after.px), self.snap_after)


def run_case(case, action, setup=None, wait_after=None):
    app = case['app']
    global _SERIAL
    with CHECK_LOCK:
        _SERIAL[0] += 1
        serial = _SERIAL[0]
    root = os.path.join(TMP, f'{serial:04d}-{app}')
    shutil.rmtree(root, ignore_errors=True)
    shutil.copytree(template(app), root, symlinks=True)
    if case.get('prepare'):
        case['prepare'](root)
    fifo = os.path.join(root, 'before.pgm.fifo')
    os.mkfifo(fifo)
    after_path = os.path.join(root, 'after.pgm')
    server = None
    env = {k: v for k, v in os.environ.items()
           if not k.startswith('INK_') and k not in ('SIM_ROOT', 'SIM_LOG', 'SIM_PTY', 'SIM_TOUCH', 'SIM_REALTIME',
                                                      'SIM_DRAW_MS', 'SIM_TEMP')}
    env.update(INK_SHELL_DIR=SHELL, SIM_ROOT=root, INK_SHOT_DIR=os.path.join(root, 'tmp'),
               TZ='Asia/Kolkata', SIM_SOCK_MS='20')
    if app == 'video':
        server = VideoServer()
        env['INK_VIDEO_PORT'] = str(server.port)
    elif app == 'ai':
        server = AiServer()
        env['INK_AI_PORT'] = str(server.port)
    elif app == 'web':
        server = WebServer()
        env['INK_WEB_PORT'] = str(server.port)
        env['SIM_TEMP'] = '32'
    setup_lines = list(case['setup'] if setup is None else setup)
    settle = case.get('settle', 400) if wait_after is None else wait_after
    script = setup_lines + ['wait 100', f'dump {fifo}'] + list(action) + [f'wait {settle}', f'dump {after_path}']
    exe = os.path.join(common.SIM_DIR, f'sim-{app}')
    out_path, err_path = os.path.join(root, 'stdout.txt'), os.path.join(root, 'stderr.txt')
    fo, fe = open(out_path, 'w'), open(err_path, 'w')
    timed_out = False
    started = time.monotonic()
    p = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=fo, stderr=fe, text=True, env=env, cwd=root)
    before_data = None
    snap_before = {}
    try:
        p.stdin.write('\n'.join(script) + '\n')
        p.stdin.close()
        opened = {'ev': threading.Event(), 'fd': None, 'err': None}
        def opener():
            try:
                opened['fd'] = os.open(fifo, os.O_RDONLY)
            except Exception as e:
                opened['err'] = e
            opened['ev'].set()
        th = threading.Thread(target=opener, daemon=True)
        th.start()
        deadline = time.monotonic() + 15
        while not opened['ev'].is_set() and time.monotonic() < deadline and p.poll() is None:
            time.sleep(0.005)
        if not opened['ev'].is_set():
            p.kill()
            timed_out = True
        else:
            fd = opened['fd']
            snap_before = snapshot_us(root)
            chunks = []
            while True:
                b = os.read(fd, 1 << 20)
                if not b:
                    break
                chunks.append(b)
            os.close(fd)
            before_data = b''.join(chunks)
        try:
            p.wait(timeout=15)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
            timed_out = True
    finally:
        fo.close()
        fe.close()
    after = None
    if os.path.exists(after_path) and os.path.getsize(after_path) > 0:
        after = common.load_pgm(after_path)
    before = None
    if before_data:
        bp = os.path.join(root, 'before.pgm')
        with open(bp, 'wb') as f:
            f.write(before_data)
        before = common.load_pgm(bp)
    snap_after = snapshot_us(root)
    with open(out_path, errors='replace') as f:
        out = f.read()
    with open(err_path, errors='replace') as f:
        err = f.read()
    mac_lines = []
    if server is not None:
        server.stop()
        mac_lines = server.lines() if callable(getattr(server, 'lines', None)) else list(server.lines)
    code = p.returncode
    if os.environ.get('EDGE_KEEP') != '1':
        shutil.rmtree(root, ignore_errors=True)
    return Result(started, before, after, snap_before, snap_after, time.monotonic() - started, code, out, err,
                  mac_lines, timed_out)


# ---- screens ----------------------------------------------------------------------------------------------------------

def back_tap(real_x=80, real_y=120):
    return [f'tap {real_x} {real_y}', ]


def screen(app, name, setup, back_action=None, first=None, prepare=None, settle=400, mac_check=None,
           ref_setup=None, ref_action=None, holes=()):
    return {'app': app, 'name': f'{app} / {name}', 'setup': setup, 'back_action': back_tap() if back_action is None else back_action,
            'first': first, 'prepare': prepare, 'settle': settle, 'mac_check': mac_check,
            'ref_setup': ref_setup, 'ref_action': ref_action, 'holes': holes}


def notes_screens():
    return [
        screen('notes', 'list', ['wait 400'], first='nothing'),
        screen('notes', 'open note', ['wait 400', 'tap 400 300', 'wait 400']),
    ]


def files_screens():
    docs = ['wait 300', 'tap 400 272', 'wait 300']
    def scroll_on(root):
        open(os.path.join(root, 'mnt/us/linux/books.scroll'), 'w').close()
    return [
        screen('files', 'home', ['wait 300'], first='nothing'),
        # the home footer shows the host disk's free space, which moves between processes
        screen('files', 'folder', docs, holes=[(0, H - 158, W - 1, H - 1)]),
        screen('files', 'text file', docs + ['tap 400 260', 'wait 300']),
        screen('files', 'picture', docs + ['tap 400 372', 'wait 300']),
        screen('files', 'menu of a file', docs + ['tap 968 260', 'wait 300']),
    ], scroll_on


def books_screens(scroll_on):
    opened = ['wait 500', 'tap 400 270', 'wait 1500']
    menu = opened + ['tap 536 100', 'wait 400']
    page_back = ['tap 536 100', 'wait 400', 'tap 68 123', 'wait 600']
    return [
        screen('books', 'library', ['wait 500'], first='nothing'),
        screen('books', 'page', opened, back_action=page_back, settle=500),
        screen('books', 'scroll mode', opened, back_action=page_back, prepare=scroll_on, settle=500),
        screen('books', 'contents', menu + ['tap 658 1366', 'wait 600'], settle=500),
        screen('books', 'bookmarks', menu + ['tap 903 1366', 'wait 600'], settle=500),
    ]


def other_screens():
    video_list = ['wait 500']
    return [
        screen('wifi', 'networks', ['wait 3000'], first='nothing'),
        screen('video', 'list', video_list, first='same as Back', mac_check=True),
        screen('video', 'film', video_list + ['tap 400 276', 'wait 500'], settle=500, mac_check=True,
               ref_setup=video_list, ref_action=[]),
        screen('ai', 'list', ['wait 400'], first='nothing', mac_check=True),
        screen('ai', 'talk', ['wait 400', 'tap 300 380', 'wait 500'], settle=500, mac_check=True),
        screen('more', 'list', ['wait 300'], first='same as Back'),
        screen('settings', 'main', ['wait 300'], first='nothing'),
        screen('web', 'page', ['wait 800'], back_action=['tap 77 1416'], first='same as Back',
               settle=800, mac_check=lambda lines: lines == []),
    ]


def all_screens():
    files, scroll_on = files_screens()
    return notes_screens() + files + books_screens(scroll_on) + other_screens()


SCREENS = all_screens()


# ---- checks for one screen -------------------------------------------------------------------------------------------

SWIPE_Y = 600
EDGE_X = (0, 60, 119)
AWAY_X = (121, 300, 700)


def swipe(x0, y0, x1, y1, ms=200):
    return [f'swipe {x0} {y0} {x1} {y1} {ms}']


def pics_equal(a, b, sc):
    if a is None or b is None or a.w != b.w or a.h != b.h:
        return False
    holes = sc.get('holes') or ()
    return not pic_diff(a, b, holes=holes)


def same_outcome(r, ref, sc):
    same_picture = (r.after is None and ref.after is None) or pics_equal(r.after, ref.after, sc)
    return (r.ended() == ref.ended() and r.exit_code() == ref.exit_code() and same_picture
            and r.snap_after == ref.snap_after)


def run_screen(sc):
    name = sc['name']
    app = sc['app']
    ref_setup = sc.get('ref_setup')
    ref_action = sc.get('ref_action')
    if ref_action is None:
        ref_action = sc['back_action']
    ref = run_case(sc, ref_action, setup=ref_setup)
    clean_err = lambda r: not any(k in r.err for k in ('AddressSanitizer', 'UndefinedBehaviorSanitizer', 'runtime error:', 'ERROR:'))
    if not clean_err(ref) or ref.timed_out:
        check(f'{name}: Back reference runs cleanly', False, ref.err[-300:] if ref.err else 'timeout')
    baseline = None
    if sc['mac_check'] is not None:
        baseline = run_case(sc, [])
    expectation = sc['first']
    for x in EDGE_X:
        r = run_case(sc, swipe(x, SWIPE_Y, x + 300, SWIPE_Y))
        if not clean_err(r) or r.timed_out:
            check(f'{name}: edge swipe x={x} runs cleanly', False, r.err[-300:] if r.err else 'timeout')
        if expectation == 'nothing':
            ok = (not r.ended() and same_pic(r.before, r.after) and r.snap_before == r.snap_after
                  and (baseline is None or r.mac_lines == baseline.mac_lines) and (baseline is not None or r.mac_lines == []))
            check(f'{name}: edge x={x} on first screen does nothing', ok,
                  f'ended={r.ended()} pic_diff={pic_diff_detail(r.before, r.after)} files={diff_snaps(r.snap_before, r.snap_after)!r} mac={r.mac_lines[:3]}')
        else:
            ok = same_outcome(r, ref, sc)
            check(f'{name}: edge x={x} goes back as Back does', ok,
                  f'Ended/exit {r.ended()}/{r.exit_code()} vs Back {ref.ended()}/{ref.exit_code()}; '
                  f'picture diff: {pic_diff_detail(r.after, ref.after) if not ((r.after is None and ref.after is None) or pics_equal(r.after, ref.after, sc)) else "same"}; '
                  f'files: {diff_snaps(r.snap_after, ref.snap_after) or "same"}')
    for x in AWAY_X:
        r = run_case(sc, swipe(x, SWIPE_Y, x + 300, SWIPE_Y))
        if not clean_err(r) or r.timed_out:
            check(f'{name}: away swipe x={x} runs cleanly', False, r.err[-300:] if r.err else 'timeout')
        check(f'{name}: away x={x} screen stays dot for dot', (not r.ended()) and same_pic(r.before, r.after),
              f'ended={r.ended()} {pic_diff_detail(r.before, r.after)}')
        check(f'{name}: away x={x} changes no file', r.snap_before == r.snap_after,
              diff_snaps(r.snap_before, r.snap_after))
        if sc['mac_check']:
            if baseline is not None:
                sent = r.mac_lines == baseline.mac_lines
                have = r.mac_lines
            else:
                sent = sc['mac_check'](r.mac_lines)
                have = r.mac_lines
            check(f'{name}: away x={x} sends nothing', sent, f'{have[:6]}')
    r = run_case(sc, swipe(0, SWIPE_Y, 170, SWIPE_Y))
    check(f'{name}: 170 px from the edge is not Back', not same_outcome(r, ref, sc),
          f'got {r.ended()}/{r.exit_code()} and {pic_diff_detail(r.after, ref.after)}')
    r = run_case(sc, swipe(0, SWIPE_Y, 300, SWIPE_Y + 200))
    check(f'{name}: 300 right / 200 down from the edge is not Back', not same_outcome(r, ref, sc),
          f'got {r.ended()}/{r.exit_code()} and {pic_diff_detail(r.after, ref.after)}')


def main():
    t0 = time.monotonic()
    for app in ('notes', 'files', 'books', 'wifi', 'video', 'ai', 'more', 'settings', 'web'):
        template(app)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(run_screen, SCREENS))
    # failures are printed as they happen
    print(f'{CHECKS} checks, {len(FAILS)} failed (self-written)', flush=True)
    if os.environ.get('EDGE_TIME') == '1':
        print(f'{time.monotonic() - t0:.1f} s', flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == '__main__':
    main()
