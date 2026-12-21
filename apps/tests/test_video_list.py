#!/usr/bin/env python3
"""Tests for the video app's list page (apps/SPEC-video.md): scrolling with the finger, holding a row for Remove and
forget ID, and a film seen to its end shown as "seen".

The app is the Mac stand-in (`sh build.sh simapp video`), connected to a pretend Mac on INK_VIDEO_PORT. Standard
library only (plus cc for the small text finder from test_files.py).

    python3 apps/tests/test_video_list.py
"""
import atexit
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common
from test_files import FINDER

ROOT = common.ROOT
APPS = common.APPS
SIM = os.path.join(common.SIM_DIR, 'sim-video')
SHELL = os.path.join(ROOT, 'desk', 'out')
UP = os.path.join(ROOT, 'third_party', 'inkwell-1.2.0')
FONTS = [os.path.join(UP, 'fonts', n) for n in ('Inter-Regular.ttf', 'Inter-SemiBold.ttf', 'Cormorant-Bold.ttf', 'JetBrainsMono-Regular.ttf')]
WORK = common.work_dir('video-list')
W, H, BAR = 1072, 1448, 40
TOP, ROW_H, MARGIN = 174, 176, 56
CHECKS, FAILS = 0, []


def check(what, ok, got=''):
    global CHECKS
    CHECKS += 1
    if not ok:
        FAILS.append(what + (': ' + str(got) if got != '' else ''))
        print('FAIL ' + FAILS[-1], flush=True)
    return bool(ok)


def row_center(i):
    return TOP + i * ROW_H + ROW_H // 2 + BAR


def remove_center(i):
    return W - MARGIN - 110, row_center(i)


def has_remove(sc, i):
    """The drawn Remove button: a long hand-drawn box with a white inside across the right of row i."""
    top = BAR + TOP + i * ROW_H + ROW_H // 2 - 40
    line = any(sum(1 for x in range(W - MARGIN - 220, W - MARGIN) if sc.px[y * W + x] < 128) >= 150
               for y in list(range(top + 2, top + 16)) + list(range(top + 64, top + 78)))
    inside = sum(1 for y in range(top + 20, top + 60) for x in range(805, 1010) if sc.px[y * W + x] >= 128) > 1000
    return line and inside


# ---- the text finder (stb_truetype, as apps/tests/test_files.py's) ------------------------------------------------

def build_finder():
    src = os.path.join(WORK, 'finder.c')
    exe = os.path.join(WORK, 'finder')
    with open(src, 'w') as f:
        f.write(FINDER)
    c = subprocess.run(['cc', '-O2', '-w', '-I' + os.path.join(UP, 'third_party', 'stb'), '-o', exe, src, '-lm'], capture_output=True, text=True)
    if c.returncode:
        sys.exit('test_video_list: cannot build the text finder:\n' + c.stderr[-1000:])
    return exe


FINDER_EXE = build_finder()
_finder = {'p': None, 'path': None}
_shot = [0]


def finder():
    if _finder['p'] is None or _finder['p'].poll() is not None:
        _finder['p'] = subprocess.Popen([FINDER_EXE] + FONTS, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        _finder['path'] = None
    return _finder['p']


def finish_finder():
    if _finder['p'] and _finder['p'].poll() is None:
        _finder['p'].terminate()


atexit.register(finish_finder)


class Screen:
    """One dump (PGM 1072 x 1448), with the words found on it."""
    def __init__(self, path):
        data = open(path, 'rb').read()
        head, self.px = data.split(b'255\n', 1)
        m = re.match(rb'P5\s+(\d+)\s+(\d+)\s+$', head)
        if not m or int(m[1]) != W or int(m[2]) != H or len(self.px) != W * H:
            sys.exit('test_video_list: bad dump ' + path)
        _shot[0] += 1
        self.path = os.path.join(WORK, 'screen-%d.pgm' % _shot[0])
        with open(self.path, 'wb') as f:
            f.write(data)
        self.memo = {}

    def find(self, text, mode='b'):
        k = (text, mode)
        if k not in self.memo:
            p = finder()
            p.stdin.write('%s\t%s\t%s\n' % (self.path, text.encode().hex(), mode))
            p.stdin.flush()
            v = list(map(int, p.stdout.readline().split()))
            self.memo[k] = [tuple(v[i:i + 4]) for i in range(1, len(v), 4)]
        return self.memo[k]

    def has(self, text):
        return bool(self.find(text))


# ---- a pretend Mac ---------------------------------------------------------------------------------------------------

def message(kind, body):
    return kind + struct.pack('<I', len(body)) + body


class FakeMac:
    """The Mac's side of section 2: answers list and forget with L, and remembers every line."""
    def __init__(self, films):
        self.films = [dict(f) for f in films]      # newest first: id, title, length, place
        self.lines = []
        self.cond = threading.Condition()
        self.stop = threading.Event()
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.listener.bind(('127.0.0.1', 0))
        self.listener.listen(1)
        self.listener.settimeout(0.05)
        self.port = self.listener.getsockname()[1]
        self.conn = None
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def list_body(self):
        return ''.join('%s\t%s\t%d\t%d\n' % (f['id'], f['title'], f['length'], f['place']) for f in self.films).encode()

    def say_L(self):
        if self.conn:
            try:
                self.conn.sendall(message(b'L', self.list_body()))
            except OSError:
                pass

    def take(self, line):
        with self.cond:
            self.lines.append(line)
            self.cond.notify_all()
        if line == 'list':
            self.say_L()
        elif line.startswith('forget '):
            fid = line.split(' ', 1)[1]
            self.films = [f for f in self.films if f['id'] != fid]
            self.say_L()

    def serve(self):
        try:
            while not self.stop.is_set():
                try:
                    c, _ = self.listener.accept()
                    break
                except socket.timeout:
                    continue
        except OSError:
            return
        self.conn = c
        c.settimeout(0.05)
        buf = b''
        try:
            while not self.stop.is_set():
                try:
                    d = c.recv(65536)
                except socket.timeout:
                    continue
                if not d:
                    break
                buf += d
                while b'\n' in buf:
                    line, buf = buf.split(b'\n', 1)
                    self.take(line.decode('utf-8', 'replace'))
        except OSError:
            pass
        finally:
            try:
                c.close()
            except OSError:
                pass

    def close(self):
        self.stop.set()
        try:
            self.listener.close()
        except OSError:
            pass
        if self.conn:
            try:
                self.conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                self.conn.close()
            except OSError:
                pass
        self.thread.join(1)


def make_root():
    r = os.path.join(WORK, 'run-%d' % (_shot[0] + int(time.time() * 1000) % 100000))
    for d in ('bin', 'tmp', 'etc', 'run', 'proc', 'sys', 'mnt/us'):
        os.makedirs(os.path.join(r, d), exist_ok=True)
    return r


def run_case(films, script):
    """Runs the stand-in on a script (dumps are paths already in it). Returns (rc, stderr, macros, screens)."""
    if not os.path.exists(SIM):
        sys.exit('test_video_list: build the stand-in first: cd apps && sh build.sh simapp video')
    mac = FakeMac(films)
    root = make_root()
    env = dict(os.environ, SIM_ROOT=root, INK_SHELL_DIR=SHELL, INK_VIDEO_PORT=str(mac.port), SIM_SOCK_MS='40')
    env.pop('INK_NO_SHELL', None)
    try:
        p = subprocess.run([SIM], input='\n'.join(script) + '\n', text=True, capture_output=True, env=env, timeout=25)
    finally:
        time.sleep(0.05)
        mac.close()
        shutil.rmtree(root, ignore_errors=True)
    bad = [k for k in ('AddressSanitizer', 'UndefinedBehaviorSanitizer', 'runtime error:') if k in p.stderr]
    return p.returncode, p.stderr, mac, bad


def dump(case, name):
    return os.path.join(WORK, '%s-%s.pgm' % (case, name))


def screen(case, name):
    return Screen(dump(case, name))


FILMS = [
    dict(id='id-watched', title='Watched Film', length=60000, place=60000),
    dict(id='id-half', title='Half Film', length=60000, place=30000),
    dict(id='id-fresh', title='Fresh Film', length=45000, place=0),
]


def test_seen():
    s = dump('seen', 'a')
    rc, err, mac, bad = run_case(FILMS, ['wait 800', 'dump ' + s, 'wait 100'])
    check('seen: exit 0', rc == 0, (rc, err[-300:]))
    check('seen: no sanitizer complaint', not bad, (bad, err[-300:]))
    check('seen: list asked', 'video 1' in mac.lines and 'list' in mac.lines, mac.lines)
    sc = screen('seen', 'a')
    header_ink = sum(1 for y in range(80, 170) for x in range(140, 500) if sc.px[y * W + x] < 128)
    check('seen: the header says Video', header_ink > 300, header_ink)
    for f in FILMS:
        check('seen: row ' + f['title'], sc.has(f['title']))
    p = sc.find('watched')
    # the word stands on the subtitle line of the first row (real y 320..360)
    on_row0 = [b for b in p if 310 <= b[1] <= 365 and 170 <= b[0] <= 500]
    check('seen: the watched film shows watched', len(on_row0) == 1, p)
    q = sc.find('watched to 0:30')
    on_row1 = [b for b in q if 485 <= b[1] <= 540 and 170 <= b[0] <= 500]
    check('seen: the half-watched film says watched to 0:30', len(on_row1) == 1, q)
    n = sc.find('new')
    on_row2 = [b for b in n if 660 <= b[1] <= 715 and 170 <= b[0] <= 500]
    check('seen: a fresh film says new', len(on_row2) == 1, n)
    check('seen: the fresh film does not say watched', not [b for b in p if 660 <= b[1] <= 715], p)


def test_hold_and_take_back():
    s1, s2, s3, s4 = (dump('hold', n) for n in ('a', 'b', 'c', 'd'))
    script = [
        'wait 800', 'dump ' + s1,
        'down 400 %d' % row_center(1), 'wait 500', 'dump ' + s2,
        'wait 180', 'up', 'wait 250', 'dump ' + s3,
        'tap 400 %d' % row_center(0), 'wait 500', 'dump ' + s4,
        'wait 100',
    ]
    rc, err, mac, bad = run_case(FILMS, script)
    check('hold: exit 0', rc == 0, (rc, err[-300:]))
    check('hold: no sanitizer complaint', not bad, (bad, err[-300:]))
    a, b, c, d = (screen('hold', n) for n in ('a', 'b', 'c', 'd'))
    check('hold: no Remove before the hold', not has_remove(a, 1) and not has_remove(b, 1))
    check('hold 600 ms: the row shows Remove after the lift too', has_remove(c, 1))
    check('hold: Remove is on the right of the held row', has_remove(c, 1) and not has_remove(c, 0) and not has_remove(c, 2))
    check('hold: a tap elsewhere takes Remove back', not has_remove(d, 1))
    check('hold: no film was opened and nothing forgotten yet', not any(l.startswith('open ') or l.startswith('forget ') for l in mac.lines), mac.lines)
    check('hold: the list still has all three films on screen', all(d.has(f['title']) for f in FILMS))


def test_remove():
    s1, s2 = dump('remove', 'a'), dump('remove', 'b')
    script = [
        'wait 800',
        'down 400 %d' % row_center(1), 'wait 700', 'up', 'wait 250', 'dump ' + s1,
        'tap %d %d' % remove_center(1), 'wait 600', 'dump ' + s2,
        'wait 100',
    ]
    rc, err, mac, bad = run_case(FILMS, script)
    check('remove: exit 0', rc == 0, (rc, err[-300:]))
    check('remove: no sanitizer complaint', not bad, (bad, err[-300:]))
    a, b = screen('remove', 'a'), screen('remove', 'b')
    check('remove: the held row offers Remove', has_remove(a, 1))
    got = [l for l in mac.lines if l.startswith('forget ')]
    check('remove: a tap on Remove sends forget ID', got == ['forget id-half'], mac.lines)
    check('remove: the film is off the list', all(f['id'] != 'id-half' for f in mac.films), mac.films)
    check('remove: the row went from the screen', not b.has('Half Film') and not has_remove(b, 1))
    check('remove: the other rows stay', b.has('Watched Film') and b.has('Fresh Film'))
    check('remove: nothing was opened', not any(l.startswith('open ') for l in mac.lines), mac.lines)


def test_scroll():
    films = [dict(id='id%02d' % i, title='Film %02d' % i, length=60000, place=0) for i in range(18)]
    s1, s2, s3 = (dump('scroll', n) for n in ('a', 'b', 'c'))
    script = [
        'wait 800', 'dump ' + s1,
        'down 500 1200', 'wait 80', 'move 500 1050', 'wait 80', 'move 500 900', 'wait 350', 'up', 'wait 500', 'dump ' + s2,
        'down 500 1200', 'wait 50', 'move 500 1100', 'wait 40', 'move 500 1000', 'wait 40', 'move 500 900', 'wait 40', 'up', 'wait 600', 'dump ' + s3,
        'wait 100',
    ]
    rc, err, mac, bad = run_case(films, script)
    check('scroll: exit 0', rc == 0, (rc, err[-300:]))
    check('scroll: no sanitizer complaint', not bad, (bad, err[-300:]))
    a, b, c = (screen('scroll', n) for n in ('a', 'b', 'c'))
    pa, pb = a.find('Film 03'), b.find('Film 03')
    check('scroll: Film 03 is on the first screen and after the drag', bool(pa) and bool(pb), (pa, pb))
    if pa and pb:
        moved = pa[0][1] - pb[0][1]
        check('scroll: the finger moves the list by its 300 px', 280 <= moved <= 320, moved)
    check('scroll: Film 08 was below the screen and comes up after scrolling', not a.has('Film 08') and b.has('Film 08'))
    bc, cc = b.find('Film 08'), c.find('Film 08')
    check('scroll: a quick flick goes on further', bool(bc) and bool(cc) and cc[0][1] < bc[0][1] - 60, (bc, cc))
    check('scroll: no film opened', not any(l.startswith('open ') for l in mac.lines), mac.lines)


def test_glide():
    films = [dict(id='id%02d' % i, title='Film %02d' % i, length=60000, place=0) for i in range(18)]
    s1, s2, s3, s4, s5, s6 = (dump('glide', n) for n in ('a', 'b', 'c', 'd', 'e', 'f'))
    flick = ['down 500 1200', 'wait 15'] + sum((['move 500 %d' % (1200 - 20 * i), 'wait 15'] for i in range(1, 6)), [])
    script = ['wait 800', 'dump ' + s1, *flick, 'up',
              'wait 250', 'dump ' + s2, 'wait 500', 'dump ' + s3, 'wait 500', 'dump ' + s4,
              'wait 2000', 'dump ' + s5, 'wait 300', 'dump ' + s6, 'wait 100']
    rc, err, mac, bad = run_case(films, script)
    check('glide: exit 0', rc == 0, (rc, err[-300:]))
    check('glide: no sanitizer complaint', not bad, (bad, err[-300:]))
    a, b, c, d, e, f = (screen('glide', n) for n in ('a', 'b', 'c', 'd', 'e', 'f'))
    pa = a.find('Film 06')
    pb, pc, pd, pe, pf = (sc.find('Film 06') for sc in (b, c, d, e, f))
    check('glide: the film is on the first screen and still there after the flick', all((pa, pb, pc, pd, pe, pf)),
          (pa, pb, pc, pd, pe, pf))
    if all((pa, pb, pc, pd, pe, pf)):
        check('glide: the list went with the finger', pb[0][1] < pa[0][1] - 80, (pa, pb))
        check('glide: after the lift it goes on by itself', pc[0][1] < pb[0][1] and pd[0][1] < pc[0][1], (pb, pc, pd))
        check('glide: the steps get shorter', pb[0][1] - pc[0][1] > pc[0][1] - pd[0][1] > 0, (pb, pc, pd))
        check('glide: it comes to rest', e.px == f.px, (pe, pf))
    check('glide: no film opened', not any(l.startswith('open ') for l in mac.lines), mac.lines)


def test_stop_by_touch():
    films = [dict(id='id%02d' % i, title='Film %02d' % i, length=60000, place=0) for i in range(18)]
    s1, s2 = dump('stop', 'a'), dump('stop', 'b')
    flick = ['down 500 1200', 'wait 15'] + sum((['move 500 %d' % (1200 - 40 * i), 'wait 15'] for i in range(1, 9)), [])
    script = ['wait 800', *flick, 'up', 'wait 200',
              'down 400 800', 'wait 60', 'up', 'wait 300', 'dump ' + s1,
              'wait 1200', 'dump ' + s2, 'wait 100']
    rc, err, mac, bad = run_case(films, script)
    check('stop: exit 0', rc == 0, (rc, err[-300:]))
    check('stop: no sanitizer complaint', not bad, (bad, err[-300:]))
    a, b = screen('stop', 'a'), screen('stop', 'b')
    check('stop: the touch stops the glide at once', a.px == b.px)
    check('stop: the touch presses nothing', not any(l.startswith('open ') or l.startswith('forget ') or l.startswith('close') for l in mac.lines), mac.lines)
    check('stop: the list is still on the screen', a.has('Film 03') or a.has('Film 04') or a.has('Film 05'))
    s3 = dump('stop', 'c')
    script = ['wait 800', *flick, 'up', 'wait 200',
              'down 400 800', 'wait 60', 'up', 'wait 400',
              'tap 400 800', 'wait 700', 'dump ' + s3, 'wait 100']
    rc, err, mac, bad = run_case(films, script)
    check('stop: next touch exit 0', rc == 0, (rc, err[-300:]))
    check('stop: next touch no sanitizer complaint', not bad, (bad, err[-300:]))
    opens = [l for l in mac.lines if l.startswith('open ')]
    check('stop: the stopping touch pressed nothing; the next tap opens one film', len(opens) == 1, mac.lines)
    check('stop: after the next tap the player is shown', screen('stop', 'c').px != a.px)


def test_ends():
    films = [dict(id='id%02d' % i, title='Film %02d' % i, length=60000, place=0) for i in range(18)]
    s1, s2, s3, s4 = (dump('ends', n) for n in ('a', 'b', 'c', 'd'))
    drag_up = ['down 500 1300', 'wait 50'] + sum((['move 500 %d' % (1300 - 1000 * i // 4), 'wait 60'] for i in range(1, 5)), []) + ['wait 300', 'up', 'wait 500']
    script = ['wait 800', 'dump ' + s1,
              'down 500 400', 'wait 50', 'move 500 700', 'wait 80', 'move 500 1000', 'wait 80', 'up', 'wait 400', 'dump ' + s2,
              *drag_up * 3, 'dump ' + s3, *drag_up, 'dump ' + s4,
              'wait 100']
    rc, err, mac, bad = run_case(films, script)
    check('ends: exit 0', rc == 0, (rc, err[-300:]))
    check('ends: no sanitizer complaint', not bad, (bad, err[-300:]))
    a, b, c, d = (screen('ends', n) for n in ('a', 'b', 'c', 'd'))
    check('ends: a drag down at the top does not move the list', a.px == b.px)
    check('ends: the list reached the end', c.px != a.px)
    check('ends: a drag up at the end does not move the list', c.px == d.px)
    check('ends: no film opened', not any(l.startswith('open ') for l in mac.lines), mac.lines)
    # a quick flick up stops at the end; a flick back stops at the top
    flick_up = ['down 500 1300', 'wait 15'] + sum((['move 500 %d' % (1300 - 50 * i), 'wait 15'] for i in range(1, 9)), [])
    flick_down = ['down 500 400', 'wait 15'] + sum((['move 500 %d' % (400 + 50 * i), 'wait 15'] for i in range(1, 9)), [])
    s7, s8 = dump('ends', 'g'), dump('ends', 'h')
    script = ['wait 800', *flick_up, 'up', 'wait 3500', 'dump ' + s7,
              *flick_down, 'up', 'wait 3500', 'dump ' + s8,
              'wait 100']
    rc, err, mac, bad = run_case(films, script)
    check('ends: flick exit 0', rc == 0, (rc, err[-300:]))
    check('ends: flick no sanitizer complaint', not bad, (bad, err[-300:]))
    g, h = screen('ends', 'g'), screen('ends', 'h')
    check('ends: a quick flick up comes softly to rest at the end', g.px == c.px)
    check('ends: a quick flick down comes softly to rest at the top', h.px == a.px)


def test_place_kept():
    films = [dict(id='id%02d' % i, title='Film %02d' % i, length=60000, place=0) for i in range(18)]
    s1, s2, s3 = (dump('place', n) for n in ('a', 'b', 'c'))
    script = ['wait 800',
              'down 500 1200', 'wait 60', 'move 500 1100', 'wait 80', 'move 500 900', 'wait 100', 'move 500 700', 'wait 350', 'up', 'wait 500',
              'dump ' + s1,
              'tap 400 1034', 'wait 600', 'dump ' + s2,
              'swipe 40 700 600 700 200', 'wait 600', 'dump ' + s3,
              'wait 100']
    rc, err, mac, bad = run_case(films, script)
    check('place: exit 0', rc == 0, (rc, err[-300:]))
    check('place: no sanitizer complaint', not bad, (bad, err[-300:]))
    a, b, c = screen('place', 'a'), screen('place', 'b'), screen('place', 'c')
    check('place: scrolling moved the list', not a.has('Film 00') and a.has('Film 07'))
    check('place: the tap opened a film', 'open id07' in mac.lines, mac.lines)
    check('place: the film page is not the list', b.px != a.px)
    check('place: after closing the film the list is at the same place', c.px == a.px)
    check('place: close was told to the Mac', 'close' in mac.lines, mac.lines)


def main():
    test_seen()
    test_hold_and_take_back()
    test_remove()
    test_scroll()
    test_glide()
    test_stop_by_touch()
    test_ends()
    test_place_kept()
    finish_finder()
    print('%d checks, %d failed' % (CHECKS, len(FAILS)), flush=True)
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
