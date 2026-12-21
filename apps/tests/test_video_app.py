#!/usr/bin/env python3
"""Independent tests of the Video app (apps/video/video.c) from apps/SPEC-video.md.

Drives apps/out/sim-video (cd apps && sh build.sh simapp video) through its
script on stdin and plays the Mac half on 127.0.0.1 (INK_VIDEO_PORT): the app
sends its lines, this test sends framed L/M/F/C/S/E/I messages and checks the
real screen dumps. Standard library only.

    python3 apps/tests/test_video_app.py [--part K/N]

Prints one line per check, then the last line "N checks, M failed".
"""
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
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
APPS = os.path.join(ROOT, 'apps')
SIM = os.path.abspath(os.environ.get('VIDEO_SIM') or os.path.join(APPS, 'out', 'sim-video'))
SHELL = os.path.join(ROOT, 'desk', 'out')
WORK = os.path.join(ROOT, '.tmp', 'opencode', 'video-test')
W, H, BAR = 1072, 1448, 40

CHECKS = 0
FAILS = []


def check(rule, ok, expected=None, got=None):
    global CHECKS
    CHECKS += 1
    if ok:
        print(f'ok   {rule}', flush=True)
    else:
        msg = rule if expected is None and got is None else f'{rule} | expected: {short(expected)} | got: {short(got)}'
        print(f'FAIL {msg}', flush=True)
        FAILS.append(msg)
    return bool(ok)


def short(v, n=260):
    s = v if isinstance(v, str) else repr(v)
    return s if len(s) <= n else s[:n] + ' ...'


# ---- the Mac half's wire format (SPEC-video 2) ----------------------------------------------------

def frame(kind, body):
    if isinstance(kind, str):
        kind = kind.encode()
    return kind + struct.pack('<I', len(body)) + body


def msg_list(text):
    return frame('L', text.encode())


def msg_m(gen, fields, dot, turned, x, y, w, h, rate, flags, length_ms, title):
    body = struct.pack('<BBBBHHHHHHI', gen, fields, dot, turned, x, y, w, h, rate, flags, length_ms)
    return frame('M', body + title.encode())


def msg_f(gen, field, time_ms, data):
    return frame('F', struct.pack('<BBHI', gen, field, 0, time_ms) + data)


def msg_c(gen, paused, place_ms):
    return frame('C', struct.pack('<BBHI', gen, paused, 0, place_ms))


def msg_s(gen, from_ms, to_ms, text):
    return frame('S', struct.pack('<BBHII', gen, 0, 0, from_ms, to_ms) + text.encode())


def msg_e(text):
    return frame('E', text.encode())


def msg_i(text):
    return frame('I', text.encode())


# ---- screen dumps -----------------------------------------------------------------------------------

class Pic:
    def __init__(self, w, h, px):
        self.w, self.h, self.px = w, h, px

    def row(self, y):
        return self.px[y * self.w:(y + 1) * self.w]

    def at(self, x, y):
        return self.px[y * self.w + x]


def load_pgm(path):
    try:
        data = path if isinstance(path, (bytes, bytearray)) else open(path, 'rb').read()
    except OSError:
        return None
    m = re.match(rb'P5\s+(\d+)\s+(\d+)\s+255\s', data)
    if not m:
        return None
    w, h = int(m.group(1)), int(m.group(2))
    px = data[m.end():m.end() + w * h]
    return Pic(w, h, px) if len(px) == w * h else None


def dark(pic, x0=0, y0=0, x1=W - 1, y1=H - 1):
    n = 0
    for y in range(max(0, y0), min(pic.h - 1, y1) + 1):
        row = pic.row(y)
        for x in range(max(0, x0), min(pic.w - 1, x1) + 1):
            if row[x] < 128:
                n += 1
    return n


def diff_box(pic, ref, x0, y0, x1, y1):
    """Number of pixels in the box that differ by more than 2 grey levels, first difference."""
    n, first = 0, None
    for y in range(y0, y1 + 1):
        a, b = pic.row(y), ref.row(y)
        for x in range(x0, x1 + 1):
            if abs(a[x] - b[x]) > 2:
                n += 1
                if first is None:
                    first = (x, y, a[x], b[x])
    return n, first


# ---- the Mac stand-in -------------------------------------------------------------------------------

class Conn:
    def __init__(self, sock, no):
        self.sock, self.no = sock, no
        self.sock.settimeout(0.02)
        self.closed = False
        self.buf = bytearray()
        self.lines = []

    def send(self, data):
        if not self.closed:
            try:
                self.sock.sendall(data)
            except OSError:
                self.closed = True

    def close(self):
        if not self.closed:
            self.closed = True
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                self.sock.close()
            except OSError:
                pass


class Mac:
    """Listens on an ephemeral 127.0.0.1 port, accepts the app's (re)connections, and calls
    handler(mac, conn, line) for every line the app sends. handler may call conn.send()."""
    def __init__(self, handler=None):
        os.makedirs(WORK, exist_ok=True)
        self.dir = os.path.join(WORK, f'run-{os.getpid()}-{threading.get_ident()}-{int(time.time() * 1000) % 100000}')
        os.makedirs(os.path.join(self.dir, 'root', 'apps'), exist_ok=True)
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.listener.bind(('127.0.0.1', 0))
        self.port = self.listener.getsockname()[1]
        self.listener.listen(8)
        self.listener.settimeout(0.05)
        self.handler = handler
        self.received = []      # all lines, in order
        self.conns = []
        self.conn = None
        self.stop_ev = threading.Event()
        self.thread = threading.Thread(target=self.loop, daemon=True)
        self.thread.start()

    def loop(self):
        while not self.stop_ev.is_set():
            try:
                s, _ = self.listener.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            c = Conn(s, len(self.conns) + 1)
            self.conns.append(c)
            self.conn = c
            buf = bytearray()
            while not self.stop_ev.is_set() and not c.closed:
                try:
                    d = s.recv(65536)
                except socket.timeout:
                    continue
                except OSError:
                    break
                if not d:
                    break
                buf.extend(d)
                while b'\n' in buf and not c.closed:
                    i = buf.find(b'\n')
                    line = bytes(buf[:i]).decode('utf-8', 'replace')
                    del buf[:i + 1]
                    c.lines.append(line)
                    self.received.append(line)
                    if self.handler:
                        try:
                            self.handler(self, c, line)
                        except Exception as e:
                            self.received.append(('HANDLER-ERROR', repr(e)))
            c.closed = True
            try:
                s.close()
            except OSError:
                pass
        try:
            self.listener.close()
        except OSError:
            pass

    def stop(self):
        self.stop_ev.set()
        if self.conn:
            self.conn.close()
        try:
            self.listener.close()
        except OSError:
            pass
        self.thread.join(1.0)
        shutil.rmtree(self.dir, ignore_errors=True)


class Run:
    def __init__(self, rc, out, err, mac, dumps, timed_out=False):
        self.rc, self.out, self.err, self.mac, self.dumps, self.pics = rc, out, err, mac, dumps, {}
        self.lines = mac.received
        self.timed_out = timed_out

    def app_lines(self):
        return [l for l in self.lines if isinstance(l, str)]

    def refreshes(self):
        return [parse_refresh(l) for l in self.out.splitlines() if l.startswith(('refresh ', 'finish '))]

    def clean(self):
        bad = ('AddressSanitizer', 'UndefinedBehaviorSanitizer', 'runtime error:', 'ERROR:', 'sim: ')
        return not any(k in self.err for k in bad)


def parse_refresh(line):
    m = re.match(r'(refresh|finish) top=(\d+) bottom=(\d+) left=(\d+) right=(\d+) wf=(\w+) full=(\d) wait=(\d)', line)
    if not m:
        return {'raw': line}
    return {'kind': m.group(1), 'top': int(m.group(2)), 'bottom': int(m.group(3)), 'left': int(m.group(4)),
            'right': int(m.group(5)), 'wf': m.group(6), 'full': int(m.group(7)), 'wait': int(m.group(8))}


def run_app(script, handler=None, args=(), env_extra=None, timeout=12, sim=None):
    mac = Mac(handler)
    env = dict(os.environ, INK_SHELL_DIR=SHELL, SIM_ROOT=os.path.join(mac.dir, 'root'),
               SIM_SOCK_MS='40', SIM_TEMP='32', INK_VIDEO_PORT=str(mac.port))
    if env_extra:
        env.update(env_extra)
    exe = sim or SIM
    dumps = {}
    if not isinstance(script, str):
        script = '\n'.join(script)
    # resolve `dump NAME` lines against this run's folder and remember them
    out_lines = []
    for line in script.splitlines():
        w = line.split()
        if len(w) == 2 and w[0] == 'dump':
            p = w[1] if os.path.isabs(w[1]) else os.path.join(mac.dir, w[1])
            dumps[w[1]] = p
            line = f'dump {p}'
        out_lines.append(line)
    script = '\n'.join(out_lines) + '\n'
    timed_out = False
    try:
        p = subprocess.run([exe, *args], cwd=ROOT, env=env, input=script.encode(),
                           capture_output=True, timeout=timeout)
        rc, out, err = p.returncode, p.stdout.decode('utf-8', 'replace'), p.stderr.decode('utf-8', 'replace')
    except subprocess.TimeoutExpired as e:
        timed_out = True
        rc, out, err = -9, (e.stdout or b'').decode('utf-8', 'replace'), (e.stderr or b'').decode('utf-8', 'replace')
    run = Run(rc, out, err, mac, dumps, timed_out)
    for name, p in dumps.items():
        try:
            run.pics[name] = load_pgm(open(p, 'rb').read())
        except OSError:
            run.pics[name] = None
    stop_mac(mac)
    return run


def stop_mac(mac):
    # copy received before stop() clears anything (it does not clear)
    mac.stop()


# ---- reference picture from fields (SPEC-video 2 M/F, 4) -------------------------------------------

FX = (0, 1, 1, 0)
FY = (0, 1, 0, 1)


def blank(w=W, h=H, v=255):
    return Pic(w, h, bytes([v]) * (w * h))


def paint_dot(pic, x, y, dot, value=0):
    for yy in range(y, min(pic.h, y + dot)):
        row = bytearray(pic.row(yy))
        for xx in range(x, min(pic.w, x + dot)):
            row[xx] = value
        pic.px = pic.px[:yy * pic.w] + bytes(row) + pic.px[(yy + 1) * pic.w:]


def reference_fields(w, h, fields, dot, x, y, turned, field_bytes, bg=255):
    """Draw M/F fields 0..(fields-1) into a W x H screen as SPEC-video 2 says.
    field_bytes[field] is the bytes of the F message for that field (without header).
    turned=1 is the Mac's rotated picture: the callers give fields already in screen memory
    (SPEC-video 2 M: w, h are dots as they lie in the screen's memory), so the raster is drawn upright."""
    pic = blank()
    if bg != 255:
        pic.px = bytes([bg]) * (W * H)
    for field in range(fields):
        data = field_bytes[field]
        if fields == 1:
            rb, rows = w // 8, h
            if field != 0:
                continue
        else:
            rb = w // 16
            rows = h // 2 if fields == 4 else h
        if len(data) < rb * rows:
            data = data + bytes(rb * rows - len(data))
        pos = 0
        for r in range(rows):
            if fields == 4:
                yy = r * 2 + FY[field]
            else:
                yy = r
            for k in range(w // (1 if fields == 1 else 2)):
                byte = data[pos + k // 8]
                if not (byte & (0x80 >> (k % 8))):
                    continue
                if fields == 1:
                    xx = k
                elif fields == 2:
                    xx = k * 2 + ((yy + field) & 1)
                else:
                    xx = k * 2 + FX[field]
                paint_dot(pic, x + xx * dot, y + yy * dot, dot, 0)
            pos += rb
    return pic


def make_field_bytes(w, h, fields, seed=1, fn=None):
    """Deterministic pseudo-random field payloads (bytes), one per field."""
    rb = w // 8 if fields == 1 else w // 16
    rows = h if fields != 4 else h // 2
    out = []
    for f in range(fields):
        data = bytearray()
        for r in range(rows):
            for b in range(rb):
                v = (seed * 73 + f * 29 + r * 11 + b * 3 + (r * b) % 7) & 0xff
                if fn:
                    v = fn(f, r, b, v) & 0xff
                data.append(v)
        out.append(bytes(data))
    return out


# ---- script helpers ---------------------------------------------------------------------------------

TAP_ROW1 = 'tap 300 260'
TAP_ROW2 = 'tap 300 420'
TAP_SHOW = 'tap 536 760'  # near the film's bottom edge: the controls
TAP_PLAY = 'tap 279 1270'
TAP_MINUS = 'tap 109 1270'
TAP_PLUS = 'tap 449 1270'
TAP_TURN = 'swipe 900 10 900 250 200\nwait 900\ntap 650 306\nwait 400\ntap 536 1100\nwait 400'  # Rotate in the Control Panel (his, 21 Dec 2026)
TAP_COARSE = 'tap 536 1370'
TAP_PAPER = 'tap 900 1370'
SWIPE_CLOSE = 'swipe 80 500 1000 500 300'
SWIPE_SHEET = 'swipe 900 10 900 250 200'

LIST_TWO = 'id1\tFirst Film\t60000\t10000\nid2\tSecond Film\t120000\t5000\n'
ZERO_FULL = [bytes(1072 // 16 * (804 // 2))] * 4


class PlayMac:
    """A small Mac half for the usual flow: answers list, open, view, pause/play/seek."""
    def __init__(self, gen=1, fields=4, dot=1, turned=0, x=0, y=40, w=1072, h=804, rate=2100, flags=0,
                 length=60000, title='First Film', list_text=LIST_TWO):
        self.gen, self.fields, self.dot, self.turned = gen, fields, dot, turned
        self.box = (x, y, w, h)
        self.rate, self.flags, self.length, self.title = rate, flags, length, title
        self.paused, self.place = 0, 0
        self.list_text = list_text
        self.open_frames = []      # extra bytes sent right after open's M and C
        self.view_hook = None      # callable(mac_handler, conn, view_tokens) instead of the default
        self.open_hook = None      # callable(handler, conn) instead of the default
        self.pause_hook = None
        self.seek_hook = None
        self.ingest_ink = True
        self.opens, self.views, self.inks, self.states = [], [], [], []
        self.lines = []            # every app line, with type
        self.other = []

    def send_m(self, conn, **kw):
        x, y, w, h = self.box
        opts = dict(gen=self.gen, fields=self.fields, dot=self.dot, turned=self.turned, x=x, y=y, w=w, h=h,
                    rate=self.rate, flags=self.flags, length_ms=self.length, title=self.title)
        opts.update(kw)
        conn.send(msg_m(**opts))

    def send_c(self, conn, paused=None, place=None):
        conn.send(msg_c(self.gen, self.paused if paused is None else paused,
                        self.place if place is None else place))

    def __call__(self, mac, conn, line):
        self.lines.append(line)
        if line == 'video 1':
            return
        if line == 'list':
            conn.send(msg_list(self.list_text))
            return
        if line.startswith('open '):
            self.opens.append(line)
            if self.open_hook:
                self.open_hook(self, conn)
                return
            self.gen += 1
            self.send_m(conn)
            self.send_c(conn)
            for b in self.open_frames:
                conn.send(b)
            return
        if line.startswith('view '):
            self.views.append(line)
            v = line.split()[1:]
            if self.view_hook:
                self.view_hook(self, conn, v)
                return
            self.gen += 1
            self.box = (int(v[0]), int(v[1]), int(v[2]), int(v[3]))
            self.turned, self.dot = int(v[4]), int(v[5])
            if len(v) >= 6:
                self.rate = int(round(float(v[6]) * 100))
            self.send_m(conn)
            self.send_c(conn)
            return
        if line == 'pause':
            self.paused = 1
            if self.pause_hook:
                self.pause_hook(self, conn)
            else:
                self.send_c(conn)
            return
        if line == 'play':
            self.paused = 0
            if self.pause_hook:
                self.pause_hook(self, conn)
            else:
                self.send_c(conn)
            return
        if line.startswith('seek '):
            ms = int(line.split()[1])
            self.gen += 1
            if self.seek_hook:
                self.seek_hook(self, conn, ms)
            else:
                self.send_c(conn, paused=self.paused, place=ms)
            return
        if line.startswith('ink '):
            self.inks.append(line.split()[1])
            return
        if line.startswith('state '):
            self.states.append(line)
            return
        self.other.append(line)


def run_with(script, handler=None, **kw):
    return run_app(script, handler, **kw)


# ---- tests -------------------------------------------------------------------------------------------

def open_film(conn, gen=1, fields=4, dot=1, turned=0, x=0, y=40, w=1072, h=804, rate=2100, flags=0,
              length_ms=60000, title='First Film', place=0, paused=0, frames=(), extras=()):
    """Sends M, C and the F frames (each (time_ms, field_bytes_list))."""
    conn.send(msg_m(gen, fields, dot, turned, x, y, w, h, rate, flags, length_ms, title))
    conn.send(msg_c(gen, paused, place))
    for t, fb in frames:
        for f, data in enumerate(fb):
            conn.send(msg_f(gen, f, t, data))


def same(a, b):
    return a is not None and b is not None and a.px == b.px


def state_lines(run):
    return [tuple(map(int, re.match(r'state (\d+) (\d+) (\d+)$', l).groups()))
            for l in run.app_lines() if re.match(r'state \d+ \d+ \d+$', l)]


def t_handshake():
    r = run_with(['wait 200'], PlayMac())
    lines = r.app_lines()
    check('2 app sends video 1 first', lines[:1] == ['video 1'], ['video 1'], lines[:3])
    check('2 app sends list after video 1', lines[1:2] == ['list'], ['list'], lines[:4])
    check('2 app stays alive on the bare handshake', r.rc == 0 and r.clean() and not r.timed_out,
          'exit 0, clean stderr, no timeout', (r.rc, r.err[:120], r.timed_out))
    rf = r.refreshes()
    check('2 the bar is drawn first (rows 0..39, A2)', bool(rf) and rf[0].get('top') == 0 and rf[0].get('bottom') == 39
          and rf[0].get('wf') == 'A2', 'A2 rows 0..39', rf[:2])


def t_list_and_open():
    # The list shows the rows from L; tapping a row opens its ID.
    r = run_with(['wait 300', TAP_ROW1, 'wait 200'], PlayMac())
    lines = r.app_lines()
    check('2 tap on first list row sends open ID and view', 'open id1' in lines and any(x.startswith('view ') for x in lines),
          'open id1 + view', [x for x in lines if x.startswith(('open', 'view'))][:4])
    check('2 tapping the first row opens the first ID', 'open id1' in lines, 'open id1', lines[:8])
    # second row: close first (or return list) is needed: use argument? Better open new app run tapping row 2 directly.
    r2 = run_with(['wait 300', TAP_ROW2, 'wait 300'], PlayMac())
    l2 = r2.app_lines()
    check('2 tapping the second row opens its ID', 'open id2' in l2, 'open id2', l2[:8])
    # L updates the list (different rows change the picture)
    h1 = PlayMac(list_text='id1\tAAAA\t60000\t0\n')
    h2 = PlayMac(list_text='id1\tBBBBBBBB\t120000\t59000\nid9\tCCCC\t1000\t0\n')
    ra = run_with(['wait 400', 'dump a', 'wait 50'], h1)
    rb = run_with(['wait 400', 'dump a', 'wait 50'], h2)
    ima, imb = ra.pics.get('a'), rb.pics.get('a')
    check('2 L message changes the list drawn (rows/titles)', ima is not None and imb is not None and ima.px != imb.px,
          'different pictures', 'same' if ima and imb and ima.px == imb.px else 'different/missing')
    check('2 list screen has drawn rows below the bar', ima is not None and dark(ima, 0, 80, W - 1, 600) > 500,
          'dark text/rows', None if ima is None else dark(ima, 0, 80, W - 1, 600))
    # back arrow on the list leaves the app (no frame line, exit 0)
    r3 = run_with(['wait 300', 'tap 65 125', 'wait 300'], PlayMac())
    check('2 list back button leaves the app (exit 0)', r3.rc == 0 and 'exit 0' in r3.out, 0, r3.rc)
    check('2 list back tap sends no new line', not [x for x in r3.app_lines() if x not in ('video 1', 'list')],
          'only video 1, list', r3.app_lines()[:5])


def t_initial_view_line():
    r = run_with(['wait 300', TAP_ROW1, 'wait 300'], PlayMac())
    lines = r.app_lines()
    view = next((x for x in lines if x.startswith('view ')), None)
    check('2 first view line has box, dot, turned, rate fields', view is not None and len(view.split()) in (7, 8, 9),
          'view X Y W H TURNED DOT [RATE [FIELDS]]', view)
    if view:
        v = view.split()[1:]
        check('2 initial view: upright box below the bar, dot 1, rate 21', [int(x) for x in v[:6]] == [16, 16, 1040, 812, 0, 1],
              '[16, 16, 1040, 812, 0, 1]', v[:6])
        check('2 initial view carries RATE at temp 32', len(v) >= 7 and 1 <= float(v[6]) <= 30, '1..30 fields a second', v[6:])


def t_film_take_bad_alloc():
    """A failed allocation in film_take must leave no half-made film (old buffers vs new size)."""
    src = open(os.path.join(APPS, 'video', 'video.c')).read()
    def cut(a, b):
        i = src.index(a)
        return src[i:src.index(b, i)]
    harness = r'''
#include <limits.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
enum { WHITE = 255, PITCH = 1088, W = 1072, H = 1448, UNDER_WAY = 4, ROOM = 14 << 20, SLOTS = 1024, B_INK = 5 };
static unsigned char screen_[PITCH * 1448] __attribute__((aligned(8))), *fb = screen_ + 40 * PITCH;
static int ink_off = 40, turned, aside, sub_on, paused, have_m, size, row, rows, cap, head, count, prime, mem_row, have_glass, way, turn_no, owed, nsubs, ink_paper;
static int into = -1, into_n, skip, have_place; static double place;
static unsigned sent[4]; static unsigned char *mem, *glass, *target, *turning;
static struct { char id[40], title[200]; int length, place, seen; } on;
static struct { int gen, fields, dot, turned, x, y, w, h, rate, length; } m;
static int alloc_calls, fail_at = -1;
static void *test_malloc(size_t n) { alloc_calls++; return alloc_calls == fail_at ? NULL : malloc(n); }
static void *test_calloc(size_t a, size_t b) { alloc_calls++; return alloc_calls == fail_at ? NULL : calloc(a, b); }
static unsigned u16_(const unsigned char *p) { return p[0] | p[1] << 8; }
static unsigned u32_(const unsigned char *p) { return p[0] | p[1] << 8 | p[2] << 16 | (unsigned)p[3] << 24; }
static int clampi(int v, int a, int b) { return v < a ? a : v > b ? b : v; }
static void raw_wait(unsigned *k) { *k = 0; }
static int dot_ms(void) { return 188; }
static void title_draw(int s) { (void)s; }
static void subs_draw(int s) { (void)s; }
static void key_show(int i) { (void)i; }
static void wide_make(void) {}
static int view_wait;
static void page_draw(void) {}
''' + cut('static void film_rest(void)', 'static uint32_t wide') + cut('static void film_forget(void)', 'static void film_open(') + r'''
#define malloc test_malloc
#define calloc test_calloc
''' + cut('static int film_bad(void)', 'static int message(') + r'''
#undef malloc
#undef calloc
static int make(unsigned char *b, int gen, int fields, int dot, int x, int y, int w, int h, int rate) {
    memset(b, 0, 20); b[0] = gen, b[1] = fields, b[2] = dot, b[3] = 0;
    b[4] = x, b[5] = x >> 8, b[6] = y, b[7] = y >> 8, b[8] = w, b[9] = w >> 8, b[10] = h, b[11] = h >> 8, b[12] = rate, b[13] = rate >> 8, b[16] = 0x60, b[17] = 0xea;
    return 20;
}
int main(void) {
    unsigned char a[20], b[20];
    make(a, 1, 4, 1, 0, 40, 32, 16, 2400); make(b, 2, 4, 1, 0, 40, 64, 32, 2400);
    int first = film_take(a, 20);
    fail_at = alloc_calls + 1;
    int bad = film_take(b, 20);
    int clean = !have_m && !mem && !glass && !target && !turning;
    film_rest();
    printf("first %d bad %d have_m %d clean %d\n", first, bad, have_m, clean);
    return !(first == 0 && bad == -1 && clean);
}'''
    os.makedirs(WORK, exist_ok=True)
    c, exe = os.path.join(WORK, 'film_take_oom.c'), os.path.join(WORK, 'film_take_oom')
    open(c, 'w').write(harness)
    r = subprocess.run([os.environ.get('CC', 'cc'), '-std=gnu11', '-g', '-O1', '-fsanitize=address,undefined', '-fno-omit-frame-pointer',
                        '-Wall', '-Wextra', '-Wno-unused-function', '-Wno-unused-variable', '-o', exe, c, '-lm'], capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        check('4 film_take allocation failure harness builds', False, 'compiles', r.stderr[-300:])
        return
    r = subprocess.run([exe], capture_output=True, text=True, timeout=30, env=dict(os.environ, ASAN_OPTIONS='detect_leaks=0'))
    check('4 a failed allocation leaves no half-made film and no stale buffers',
          r.returncode == 0 and 'bad -1 have_m 0 clean 1' in r.stdout, 'bad -1 have_m 0 clean 1', (r.stdout[-120:], r.stderr[-200:]))


def t_turned_controls_and_gestures():
    """No. 125, 126: turned, the keys and every gesture lie as he holds it. held(x, y): x along the long side from its left end, y down from the film's top."""
    held = lambda x, y: (1071 - y, x)
    tap = lambda x, y: 'tap %d %d' % held(x, y)
    swipe = lambda x, y, x2, y2: 'swipe %d %d %d %d 200' % (*held(x, y), *held(x2, y2))
    key = lambda i: tap(32 + i * 134 + 59, 1072 - 240 + 187)
    turn = ['wait 300', TAP_ROW1, 'wait 200', TAP_TURN, 'wait 500']
    show = [tap(700, 771), 'wait 300']  # the controls are hidden until a tap near the film's bottom edge
    lines = lambda r: [l for l in r.app_lines() if l.split()[0] in ('seek', 'pause', 'play', 'speed', 'close', 'ink', 'mute')]
    base = len(lines(run_with(turn, PlayMac())))
    r = run_with(turn + show + ['dump on', key(2), 'wait 300', key(0), 'wait 300', key(1), 'wait 300', key(5), 'wait 300', key(3), 'wait 300', key(6), 'wait 300', key(6), 'wait 300'], PlayMac())
    got = lines(r)[base:]
    check('turned: + 10 s, - 10 s, pause, faster, slower, mute and sound again', [l.split()[0] for l in got] == ['seek', 'seek', 'pause', 'speed', 'speed', 'mute', 'mute'] and got[-2:] == ['mute 1', 'mute 0'], 'one line for each key', got)
    r = run_with(turn + show + [tap(724, 1072 - 240 + 120), 'wait 300', swipe(500, 1072 - 240 + 120, 182, 1072 - 240 + 120), 'wait 300'], PlayMac())
    got = lines(r)[base:]
    at = [int(l.split()[1]) for l in got if l.startswith('seek')]
    check('turned: the time line: its middle, and a slide to its beginning', len(at) == 2 and abs(at[0] - 30000) < 600 and at[1] < 300, 'seek 30000, seek 0', got)
    # the Control Panel: a pull down from the top right end, as he holds it; Rotate and a tap beside it; upright again
    r = run_with(turn + [swipe(1300, 10, 1300, 260), 'wait 900', 'dump panel', tap(376 + 650, 306), 'wait 400', tap(700, 900), 'wait 900', 'dump up', 'wait 100'], PlayMac())
    views = [l.split()[1:] for l in r.app_lines() if l.startswith('view ')]
    check('turned: the pull from the held top right opens the panel, Rotate there turns it upright', [v[4] for v in views] == ['0', '1', '0'], '0 1 0', views)
    check('the turned view leaves the keys their strip', len(views) > 1 and views[1][:4] == ['240', '16', '816', '1416'], '240 16 816 1416', views[1:2])
    p = r.pics.get('panel')
    dot = lambda x, y: p.at(*held(376 + x, y)) == 0
    check('turned: the panel stands upright at the right end (its frame)', p is not None and sum(dot(x, 71) or dot(x, 70) or dot(x, 72) for x in range(60, 1000)) > 900 and
          sum(dot(33, y) or dot(31, y) or dot(32, y) for y in range(100, 480)) > 350, 'top and left line', None)
    two = lambda y, y2: ['slot 0', 'down %d %d' % held(500, y), 'slot 1', 'down %d %d' % held(800, y), 'wait 60', 'slot 0', 'move %d %d' % held(500, y2), 'slot 1', 'move %d %d' % held(800, y2), 'wait 60', 'slot 0', 'up', 'slot 1', 'up', 'wait 900']
    r = run_with(turn + two(500, 250), PlayMac())
    check('turned: two fingers up, as he holds it: Send to Mac', '2 fingers up: Send to Mac' in r.err and 'fingers down' not in r.err, 'Send', r.err[-300:])
    r = run_with(turn + two(250, 500), PlayMac())
    r2 = run_with(turn + ['slot 0', 'down %d %d' % held(300, 400), 'slot 1', 'down %d %d' % held(500, 450), 'wait 60', 'slot 0', 'move %d %d' % held(600, 410), 'slot 1', 'move %d %d' % held(800, 455), 'wait 60', 'up', 'slot 0', 'up', 'wait 900'], PlayMac())
    check('turned: two fingers to the right, as he holds it: the screen is cleared', r2.err.count('2 fingers sideways: clear the screen') == 1 and '2 fingers up' not in r2.err and '2 fingers down' not in r2.err, 'cleared', r2.err[-300:])
    check('turned: two fingers down: a picture', '2 fingers down: screenshot' in r.err, 'screenshot', r.err[-300:])
    # Back: right from the held left edge; nowhere else; the glass's own left edge does nothing
    r = run_with(turn + [swipe(700, 400, 1100, 400), 'wait 300', 'swipe 20 700 500 700 200', 'wait 300'], PlayMac())
    check('turned: a swipe from the middle, or up from the held bottom edge, is no Back', 'close' not in lines(r), 'no close', lines(r)[base:])
    r = run_with(turn + [swipe(60, 400, 500, 400), 'wait 500', 'dump list'], PlayMac())
    check('turned: right from the held left edge: Back to the list', lines(r)[-1:] == ['close'], 'close', lines(r)[base:])


def t_mute():
    r = run_with(['wait 300', TAP_ROW1, 'wait 400', TAP_SHOW, 'wait 300', 'dump a', 'tap 190 1370', 'wait 300', 'dump b', SWIPE_CLOSE, 'wait 400', TAP_ROW1, 'wait 400', TAP_SHOW, 'wait 300', 'dump c', 'tap 190 1370', 'wait 300', 'dump d'], PlayMac())
    said = [l for l in r.app_lines() if l.startswith('mute')]
    box = (32, 1330, 356, 1424)
    d = lambda x, y: diff_box(r.pics[x], r.pics[y], *box)[0]
    check('131 the mute button: off, and on again in the next film', said == ['mute 1', 'mute 0'], ['mute 1', 'mute 0'], said)
    check('131 its picture tells: a cross while muted, also in the next film', d('a', 'b') > 50 and d('b', 'c') == 0 and d('a', 'd') == 0, 'changes, stays, back', (d('a', 'b'), d('b', 'c'), d('a', 'd')))


def t_ring_full_skips_extra_field():
    # 32x16 with four fields is 16 bytes a field: 1024 fields fill every place (ROOM / size > SLOTS).
    w, h, bx, by = 32, 16, 32, 80
    size, cap = (w // 2 // 8) * (h // 2), 1024
    zero, black = bytes(size), b'\xff' * size

    def mac_h(mac, conn, line):
        if line == 'list':
            conn.send(msg_list(LIST_TWO))
        elif line.startswith('open '):
            gen, out = 1, msg_m(1, 4, 1, 0, bx, by, w, h, 2400, 0, 60000, 'First Film') + msg_c(1, 0, 0)
            for f in range(4):
                out += msg_f(gen, f, 0, zero)
            for i in range(cap):
                out += msg_f(gen, i % 4, 2000, black)
            out += msg_f(gen, 0, 2000, black)  # one field too many: dropped, not written over the head
            conn.send(out)

    r = run_with(['wait 300', TAP_ROW1, 'wait 2600', 'dump a', 'wait 50'], mac_h)
    pic = r.pics.get('a')
    n = dark(pic, bx, by, bx + w - 1, by + h - 1) if pic else None
    st = state_lines(r)
    check('3 a field with every place full is dropped: the queued pictures stay whole',
          bool(st) and (st[-1][0], st[-1][1]) == (8, 1016) and n == w * h, '(8, 1016) and 512 dark', (st[-1] if st else None, n))


def t_picture_fields4_dots_upright_turned():
    # Reference drawing of fields 0..3 with 1 px and 2 px dots, upright and in the turned view.
    for dot in (1, 2):
        for turned in (0, 1):
            w, h = 32, 16
            bx, by = 320 if turned else 32, 80   # turned: the controls stand in columns 0 to 239
            fb = make_field_bytes(w, h, 4, seed=3 + dot * 7 + turned * 11)
            ref = reference_fields(w, h, 4, dot, bx, by, turned, fb)
            def on_open(hd, conn, dot=dot, turned=turned, w=w, h=h, bx=bx, by=by, fb=fb):
                hd.gen += 1
                hd.fields, hd.dot, hd.turned = 4, dot, turned
                hd.box = (bx, by, w, h)
                hd.title = 'X'
                hd.send_m(conn)
                hd.send_c(conn, paused=0, place=0)
                # keep the film going at the same place in the new view: fields at 500 ms
                for f in range(4):
                    conn.send(msg_f(hd.gen, f, 500, fb[f]))
            pm = PlayMac()
            pm.open_hook = on_open
            # in turned mode, first open upright, then tap Turn to send view TURNED 1 and repeat the picture
            if turned:
                fb2 = fb
                def on_view(hd, conn, v):
                    hd.gen += 1
                    hd.dot, hd.turned = dot, 1
                    hd.box = (bx, by, w, h)
                    hd.send_m(conn)
                    hd.send_c(conn, paused=0, place=0)
                    for f in range(4):
                        conn.send(msg_f(hd.gen, f, 500, fb2[f]))
                pm.view_hook = on_view
                script = ['wait 300', TAP_ROW1, 'wait 200', TAP_TURN, 'wait 900', 'dump a', 'wait 50']
            else:
                script = ['wait 300', TAP_ROW1, 'wait 900', 'dump a', 'wait 50']
            r = run_with(script, pm)
            pic = r.pics.get('a')
            label = f"4 fields 0..3 dot {dot} {'turned' if turned else 'upright'}"
            if pic is None:
                check(label + ': dump', False, 'a dump', 'missing')
                continue
            n, first = diff_box(pic, ref, bx - 2, by - 2, bx + w * dot + 2, by + h * dot + 2)
            check(label + ': picture equals the reference drawing', n == 0, '0 differing px', f'{n} differ, first {first}')
            ring = dark(pic, bx - 6, by - 6, bx + w * dot + 6, by - 3) + dark(pic, bx - 6, by + h * dot + 3,
                  bx + w * dot + 6, by + h * dot + 6) + dark(pic, bx - 6, by - 6, bx - 3, by + h * dot + 6) + \
                dark(pic, bx + w * dot + 3, by - 6, bx + w * dot + 6, by + h * dot + 6)
            check(label + ': nothing painted just outside the picture box', ring == 0, '0 dark px', ring)


def t_picture_fields_1_2():
    for fields, w, h in ((1, 32, 8), (2, 32, 16)):
        bx, by, dot = 48, 96, 1
        fb = make_field_bytes(w, h, fields, seed=5 + fields)
        ref = reference_fields(w, h, fields, dot, bx, by, 0, fb)
        def on_open(hd, conn, fields=fields, w=w, h=h, bx=bx, by=by, dot=dot, fb=fb):
            hd.gen += 1
            hd.fields, hd.dot, hd.turned = fields, dot, 0
            hd.box = (bx, by, w, h)
            hd.send_m(conn)
            hd.send_c(conn, paused=0, place=0)
            for f in range(fields):
                conn.send(msg_f(hd.gen, f, 500, fb[f]))
        pm = PlayMac(); pm.open_hook = on_open
        r = run_with(['wait 300', TAP_ROW1, 'wait 900', 'dump a', 'wait 50'], pm)
        pic = r.pics.get('a')
        label = f'2 fields={fields} picture'
        if pic is None:
            check(label + ': dump', False, 'a dump', 'missing')
            continue
        n, first = diff_box(pic, ref, bx - 2, by - 2, bx + w * dot + 2, by + h * dot + 2)
        check(label + ' equals reference drawing', n == 0, '0 differing px', f'{n} differ, first {first}')


def t_list_scroll():
    lines = ''.join(f'id{i}\tFilm Number {i}\t{60000 + i * 1000}\t{i * 5000}\n' for i in range(1, 16))
    r1 = run_with(['wait 300', 'dump a', 'wait 100', 'tap 300 260', 'wait 300'], PlayMac(list_text=lines))
    check('2 list top row is the first L entry (newest first)', 'open id1' in r1.app_lines(), 'open id1',
          [x for x in r1.app_lines() if x.startswith('open')])
    r2 = run_with(['wait 300', 'dump a', 'swipe 536 1200 536 250 300', 'wait 2500', 'dump b', 'tap 300 260', 'wait 300'],
                  PlayMac(list_text=lines))
    pa, pb = r2.pics.get('a'), r2.pics.get('b')
    check('2 swipe up on the list scrolls it (picture changes)', pa is not None and pb is not None and not same(pa, pb),
          'different list pictures', 'same/missing')
    opened = [x for x in r2.app_lines() if x.startswith('open ')]
    check('2 after scrolling, the top row opens a later ID', opened and opened[-1] != 'open id1', 'not open id1', opened)
    # scrolling back down shows the first rows again
    r3 = run_with(['wait 300', 'swipe 536 1200 536 250 300', 'wait 2500', 'swipe 536 250 536 1200 300',
                   'wait 2500', 'tap 300 260', 'wait 300'], PlayMac(list_text=lines))
    op3 = [x for x in r3.app_lines() if x.startswith('open ')]
    check('2 swipe down scrolls the list back to the top', op3 and op3[-1] == 'open id1', 'open id1', op3)
    check('2 the scrolled list keeps drawing rows', pb is not None and dark(pb, 120, 180, 1000, 1000) > 500,
          'dark list rows', None if pb is None else dark(pb, 120, 180, 1000, 1000))


def t_m_title_length_place_flags():
    def snap(title='First Film', length=60000, place=0, paused=1, flags=0):
        def h(mac, conn, line):
            if line == 'list':
                conn.send(msg_list(LIST_TWO))
            elif line.startswith('open '):
                open_film(conn, title=title, length_ms=length, place=place, paused=paused, flags=flags,
                          frames=[(0, ZERO_FULL)])
        return run_with(['wait 300', TAP_ROW1, 'wait 300', 'dump a', 'wait 50'], h)
    a = snap(title='Alpha')
    b = snap(title='Beta movie')
    pa, pb = a.pics.get('a'), b.pics.get('a')
    n, _ = diff_box(pa, pb, 0, 820, W - 1, 1020) if pa and pb else (0, None)
    check('2 M title is drawn in the player', n > 100, 'title pixels differ', n)
    c = snap(length=120000)
    d = snap(length=60000)
    pc, pd = c.pics.get('a'), d.pics.get('a')
    n, _ = diff_box(pc, pd, 0, 1121, W - 1, 1202) if pc and pd else (0, None)
    check('2 M length_ms sets the length shown on the slider', n > 100, 'duration/time pixels differ', n)
    e = snap(place=30000)
    f = snap(place=0)
    pe, pf = e.pics.get('a'), f.pics.get('a')
    n, _ = diff_box(pe, pf, 0, 1121, W - 1, 1202) if pe and pf else (0, None)
    check('2 C place_ms moves the shown place/slider', n > 100, 'place pixels differ', n)
    g, hg = snap(flags=0), snap(flags=1)
    pg, ph = g.pics.get('a'), hg.pics.get('a')
    n, _ = diff_box(pg, ph, 760, 1328, W - 1, 1423) if pg and ph else (0, None)
    check('2 M flags bit 0 changes the White paper/As filmed button', n > 100, 'button pixels differ', n)


def t_buttons_play_pause():
    st = {'gen': 1, 'paused': 0}

    def h(mac, conn, line):
        if line == 'list':
            conn.send(msg_list(LIST_TWO))
        elif line.startswith('open '):
            open_film(conn, gen=1, place=0, paused=0, frames=[])
        elif line == 'pause':
            st['paused'] = 1
            conn.send(msg_c(1, 1, 0))
        elif line == 'play':
            st['paused'] = 0
            conn.send(msg_c(1, 0, 0))
    script = ['wait 300', TAP_ROW1, 'wait 300', TAP_SHOW, 'wait 200', 'dump a', TAP_PLAY, 'wait 200', 'dump b',
              TAP_PLAY, 'wait 200', 'dump c', 'wait 50']
    r = run_with(script, h)
    events = [x for x in r.app_lines() if x in ('pause', 'play')]
    check('2 a tap on Play/Pause while playing sends pause', events[:1] == ['pause'], ['pause'], events)
    check('2 a tap on the same button while paused sends play', events[1:2] == ['play'], ['play'], events)
    pa, pb, pc = r.pics.get('a'), r.pics.get('b'), r.pics.get('c')
    lab = (210, 1222, 348, 1306)
    n, _ = diff_box(pa, pb, *lab) if pa and pb else (0, None)
    check('2 the button changes from Pause to Play after C paused=1', n > 50, 'button label pixels differ', n)
    check('2 after play the button label returns to Pause', pa is not None and pc is not None and
          diff_box(pa, pc, *lab)[0] == 0, 'same Pause label', diff_box(pa, pc, *lab) if pa and pc else None)
    # tapping the film picture (not a button) also toggles pause/play
    r2 = run_with(['wait 300', TAP_ROW1, 'wait 200', 'tap 536 125', 'wait 200', 'tap 536 125', 'wait 200'], h)
    ev2 = [x for x in r2.app_lines() if x in ('pause', 'play')]
    check('2 a tap on the picture toggles pause then play', ev2 == ['pause', 'play'], ['pause', 'play'], ev2)


def t_buttons_seek():
    def seek_run(place, paused, length, script):
        st = {'gen': 1}

        def h(mac, conn, line):
            if line == 'list':
                conn.send(msg_list(LIST_TWO))
            elif line.startswith('open '):
                open_film(conn, gen=1, length_ms=length, place=place, paused=paused, frames=[])
            elif line.startswith('seek '):
                ms = int(line.split()[1])
                st['gen'] += 1
                # the Mac's begin() after a seek: new GEN, M, new fields, then C
                conn.send(msg_m(st['gen'], 4, 1, 0, 0, 40, 1072, 804, 2100, 0, length, 'First Film'))
                conn.send(msg_c(st['gen'], paused, ms))
        r = run_with(script, h)
        return [x for x in r.app_lines() if x.startswith('seek ')]
    base = ['wait 300', TAP_ROW1, 'wait 200']
    got = seek_run(10000, 1, 60000, base + [TAP_MINUS, 'wait 200'])
    check('2 - 10 s sends seek 10 s earlier', got == ['seek 0'], ['seek 0'], got)
    got = seek_run(10000, 1, 60000, base + [TAP_PLUS, 'wait 200'])
    check('2 + 10 s sends seek 10 s later', got == ['seek 20000'], ['seek 20000'], got)
    got = seek_run(0, 1, 60000, base + [TAP_MINUS, 'wait 200'])
    check('2 - 10 s does not go below the start', got == ['seek 0'], ['seek 0'], got)
    got = seek_run(59000, 1, 60000, base + [TAP_PLUS, 'wait 200'])
    check('2 + 10 s stops at the film length', got == ['seek 60000'], ['seek 60000'], got)
    got = seek_run(25000, 1, 30000, base + [TAP_PLUS, 'wait 200'])
    check('2 seek uses M length_ms (not the list length)', got == ['seek 30000'], ['seek 30000'], got)
    two = seek_run(10000, 1, 60000, base + [TAP_MINUS, 'wait 200', TAP_PLUS, 'wait 200'])
    check('2 after Mac C moves the place, the next seek uses it', two == ['seek 0', 'seek 10000'],
          ['seek 0', 'seek 10000'], two)


def t_buttons_view_ink():
    def handler_for_view():
        st = {'gen': 1}

        def h(mac, conn, line):
            if line == 'list':
                conn.send(msg_list(LIST_TWO))
            elif line.startswith('open '):
                open_film(conn, gen=1, place=0, paused=1, frames=[])
            elif line.startswith('view '):
                v = [int(x) for x in line.split()[1:]]
                st['gen'] += 1
                x, y, wb, hb, turned, dot = v[:6]
                gw = max(16, (wb // dot // 16) * 16)
                gh = max(2, (hb // dot // 2) * 2)
                gx = x + max(0, (wb - gw * dot) // 2 // 8 * 8)
                gy = y
                open_film(conn, gen=st['gen'], dot=dot, turned=turned, x=gx, y=gy, w=gw, h=gh,
                          place=0, paused=1, frames=[])
        return h

    r = run_with(['wait 300', TAP_ROW1, 'wait 200', TAP_TURN, 'wait 300'], handler_for_view())
    views = [x for x in r.app_lines() if x.startswith('view ')]
    initial = views[0].split()[1:] if views else []
    turned = views[1].split()[1:] if len(views) > 1 else []
    check('2 initial view is zero turn, dot 1, 4:3-like box below bar',
          len(initial) >= 6 and [int(x) for x in initial[:6]] == [16, 16, 1040, 812, 0, 1], '[16,16,1040,812,0,1]', initial)
    check('2 Rotate in the Control Panel sends another view line with TURNED=1', len(turned) >= 6 and int(turned[4]) == 1,
          'TURNED 1', turned)
    check('2 turned view keeps dot 1 and enlarges the box to the turned screen',
          len(turned) >= 6 and int(turned[5]) == 1 and int(turned[3]) >= 804 and int(turned[2]) <= 1072,
          'dot 1, box inside screen', turned)

    r = run_with(['wait 300', TAP_ROW1, 'wait 200', TAP_COARSE, 'wait 300', TAP_COARSE, 'wait 300', TAP_COARSE, 'wait 300'],  # Clearer, Coarser dots, Smoother
                 handler_for_view())
    views = [x for x in r.app_lines() if x.startswith('view ')]
    v0 = views[1].split()[1:] if len(views) > 1 else []
    check('2 it begins smooth: four fields, more than 16 a second', views[0].split()[6:] == ['1', views[0].split()[7], '4'] and int(views[0].split()[7]) > 16, 'DOT 1, RATE > 16, FIELDS 4', views[0])
    check('2 Clearer sends view with whole pictures, 16 a second', len(v0) == 8 and v0[5:] == ['1', '16', '1'], 'DOT 1, RATE 16, FIELDS 1', v0)
    v1 = views[2].split()[1:] if len(views) > 2 else []
    v2 = views[3].split()[1:] if len(views) > 3 else []
    check('2 Smoother sends view with four fields again', len(v1) == 8 and v1[4:6] == ['0', '1'] and v1[7] == '4',
          'upright, FIELDS 4', v1)
    check('2 Clearer once more: whole pictures', len(v2) == 8 and v2[5] == '1' and v2[7] == '1',
          'dot 1, FIELDS 1', v2)
    check('2 the two view lines carry a rate and keep the box', len(v1) >= 7 and len(v2) >= 7 and
          v1[:4] == v2[:4], 'same box and rate', (v1, v2))

    st = {'gen': 1, 'flags': 0}

    def h_ink(mac, conn, line):
        if line == 'list':
            conn.send(msg_list(LIST_TWO))
        elif line.startswith('open '):
            open_film(conn, gen=1, place=0, paused=1, flags=0, frames=[])
        elif line.startswith('ink '):
            st['flags'] = 1 if line.split()[1] == 'paper' else 0
            conn.send(msg_m(1, 4, 1, 0, 0, 40, 1072, 804, 2100, st['flags'], 60000, 'First Film'))
    script = ['wait 300', TAP_ROW1, 'wait 200', TAP_PAPER, 'wait 200', TAP_PAPER, 'wait 200', TAP_PAPER, 'wait 200']
    r = run_with(script, h_ink)
    inks = [x for x in r.app_lines() if x.startswith('ink ')]
    check('2 White paper button sends ink paper when grey paper is off', inks[:1] == ['ink paper'],
          ['ink paper'], inks)
    check('2 with M flags bit0, the button sends ink film', inks[1:2] == ['ink film'], ['ink film'], inks)
    check('2 with flags bit0 off again, the button sends ink paper once more', inks[2:3] == ['ink paper'],
          ['ink paper'], inks)


def t_swipe_close_and_argument():
    r = run_with(['wait 300', TAP_ROW1, 'wait 300', 'dump a', SWIPE_CLOSE, 'wait 400', 'dump b', 'wait 100'],
                 PlayMac())
    lines = r.app_lines()
    check('2 a swipe to the right sends close', 'close' in lines, 'close', lines[-5:])
    check('2 after close the app asks for the list again', 'list' in lines[lines.index('close') + 1:],
          'list after close', lines[lines.index('close'):] if 'close' in lines else lines)
    pa, pb = r.pics.get('a'), r.pics.get('b')
    check('2 the screen after close is the list, not the film', pa is not None and pb is not None and not same(pa, pb)
          and dark(pb, 120, 180, 1000, 1000) > 500, 'list drawn', None if pb is None else dark(pb, 120, 180, 1000, 1000))
    r_left = run_with(['wait 300', TAP_ROW1, 'wait 300', 'swipe 900 500 200 500 300', 'wait 400'], PlayMac())
    check('2 a swipe to the left does not close', 'close' not in r_left.app_lines(), 'no close', r_left.app_lines()[-4:])

    # argument: /root/apps/video ID plays at once and ends on closing
    r = run_with(['wait 400', 'dump a', 'wait 50'], PlayMac(), args=['id1'])
    lines = r.app_lines()
    check('6 argument mode starts with video 1 and list', lines[:2] == ['video 1', 'list'], ['video 1', 'list'], lines[:4])
    check('6 argument mode sends view and open ID with no tap', any(x.startswith('view ') for x in lines) and
          'open id1' in lines, 'view + open id1', [x for x in lines if x.startswith(('view', 'open'))])
    pa = r.pics.get('a')
    check('6 argument mode draws the player at once', pa is not None and dark(pa, 0, 40, W - 1, 1100) > 500,
          'player drawn', None if pa is None else dark(pa, 0, 40, W - 1, 1100))
    r = run_with(['wait 300', SWIPE_CLOSE, 'wait 300'], PlayMac(), args=['id1'])
    lines = r.app_lines()
    check('6 closing an argument-mode film sends close', 'close' in lines, 'close', lines[-5:])
    check('6 closing an argument-mode film ends the app (exit 0)', r.rc == 0 and 'exit 0' in r.out,
          'exit 0', (r.rc, r.out.splitlines()[-2:]))
    after_close = lines[lines.index('close') + 1:] if 'close' in lines else []
    check('6 after closing an argument-mode film there is no list', 'list' not in after_close,
          'no list after close', after_close)


def t_fields_wait_for_clock():
    w, h, bx, by = 32, 16, 32, 80
    zero = [bytes(w // 16 * (h // 2))] * 4
    full = [bytes([0xff] * (w // 16 * (h // 2)))] * 4
    # First future group (time 5000 ms) must wait for the sound clock.
    def h_first(mac, conn, line):
        if line == 'list':
            conn.send(msg_list(LIST_TWO))
        elif line.startswith('open '):
            open_film(conn, x=bx, y=by, w=w, h=h, place=0, paused=0, frames=[(5000, full)])
    r = run_with(['wait 300', TAP_ROW1, 'wait 100', 'dump e', 'wait 5000', 'dump l', 'wait 50'], h_first)
    pe, pl = r.pics.get('e'), r.pics.get('l')
    check('3 the first picture after an M is shown at once, without the clock (he sees where he is)', pe is not None and
          dark(pe, bx, by, bx + w - 1, by + h - 1) == 512, 512, None if pe is None else dark(pe, bx, by, bx + w - 1, by + h - 1))
    check('3 the same frame is drawn once the clock has passed its time', pl is not None and
          dark(pl, bx, by, bx + w - 1, by + h - 1) == 512, 512,
          None if pl is None else dark(pl, bx, by, bx + w - 1, by + h - 1))
    # A second frame at 1000 ms appears at time-60 ms, not before (60 ms before 1000 = 940; dumps at 300..1200 ms).
    def h_second(mac, conn, line):
        if line == 'list':
            conn.send(msg_list(LIST_TWO))
        elif line.startswith('open '):
            open_film(conn, x=bx, y=by, w=w, h=h, place=0, paused=0, frames=[(0, zero), (1000, full)])
    script = ['wait 300', TAP_ROW1]
    for i in range(6):
        script += ['wait 300', f'dump d{i}']
    script += ['wait 50']
    r = run_with(script, h_second)
    d = [r.pics.get(f'd{i}') for i in range(6)]
    vals = [None if p is None else dark(p, bx, by, bx + w - 1, by + h - 1) for p in d]
    check('3 a following frame is still not drawn 60-300 ms before its time', len(vals) >= 3 and vals[0] == 0 and vals[1] == 0 and vals[2] == 0,
          '[0, 0, 0]', vals[:3])
    check('3 the following frame is drawn after time_ms - 60 ms', len(vals) >= 4 and vals[3] == 512, 512, vals[:4])


PATS = {name: [bytes([v] * (32 // 16 * (16 // 2))) for v in vals]
        for name, vals in {'zero': (0, 0, 0, 0), 'A': (0xff, 0x0f, 0xf0, 0xaa), 'B': (0x55, 0xaa, 0xff, 0x00),
                           'C': (0x0f, 0xf0, 0x33, 0xcc), 'D': (0xf0, 0x0f, 0x5a, 0xa5)}.items()}


def _late_run(seq):
    st = {'sent': False}

    def h(mac, conn, line):
        if line == 'list':
            conn.send(msg_list(LIST_TWO))
        elif line.startswith('open '):
            open_film(conn, x=32, y=80, w=32, h=16, place=0, paused=0, frames=[(0, PATS['zero'])])
            for t, name in seq:
                for f in range(4):
                    conn.send(msg_f(1, f, t, PATS[name][f]))
        elif line.startswith('state ') and not st['sent']:
            st['sent'] = True
            conn.send(msg_c(1, 0, 7000))
    script = ['wait 300', TAP_ROW1]
    for i in range(10):
        script += ['wait 500', f'dump d{i}']
    script += ['wait 100']
    return run_with(script, h)


def t_late_drop_and_state():
    # Baseline at 0, frames at 2, 3, 4, 5 s. At the first state line the clock jumps to 7 s; the latest due
    # frame D is shown and two whole frames (8 fields) are left out in 4s.
    r = _late_run([(2000, 'A'), (3000, 'B'), (4000, 'C'), (5000, 'D')])
    st = state_lines(r)
    pic = r.pics.get('d9')
    ref = reference_fields(32, 16, 4, 1, 32, 80, 0, PATS['D'])
    n, first = diff_box(pic, ref, 32, 80, 63, 95) if pic else (999, None)
    check('3 late fields: the latest due frame is on screen', n == 0, 'frame D', f'{n} differ, first {first}')
    check('3 late fields: state LEFT_OUT counts two frames dropped (8 fields)', len(st) >= 2 and st[-1][1] == 8,
          8, st)
    check('3 late fields: SHOWN counts the drawn fields too', len(st) >= 2 and st[-1][0] == 12, 12, st)
    check('3 late fields: state lines preserve multiples of 4 fields', all(len(s) == 3 and s[1] % 4 == 0 for s in st),
          'all LEFT_OUT multiples of 4', st)
    # Three frames due after the jump: one shown, one frame (4 fields) left out, final C.
    r = _late_run([(2000, 'A'), (3000, 'B'), (4000, 'C')])
    st = state_lines(r)
    pic = r.pics.get('d9')
    ref = reference_fields(32, 16, 4, 1, 32, 80, 0, PATS['C'])
    n = diff_box(pic, ref, 32, 80, 63, 95)[0] if pic else 999
    check('3 late fields: 4 fields are left out when one frame is late and the latest is drawn', n == 0 and
          len(st) >= 2 and st[-1][1] == 4, 'C, LEFT_OUT 4', (n, st))
    # Five frames: 12 fields left out, latest A2 shown.
    r = _late_run([(2000, 'A'), (3000, 'B'), (4000, 'C'), (5000, 'D'), (6000, 'A')])
    st = state_lines(r)
    pic = r.pics.get('d9')
    ref = reference_fields(32, 16, 4, 1, 32, 80, 0, PATS['A'])
    n = diff_box(pic, ref, 32, 80, 63, 95)[0] if pic else 999
    check('3 late fields: three late frames leave out 12 fields and show the latest', n == 0 and
          len(st) >= 2 and st[-1][1] == 12, 'A, LEFT_OUT 12', (n, st))


def field_counts(pic, bx, by, w, h):
    counts = [0, 0, 0, 0]
    for yy in range(h):
        for xx in range(w):
            f = next(i for i in range(4) if FX[i] == xx % 2 and FY[i] == yy % 2)
            if pic.at(bx + xx, by + yy) < 128:
                counts[f] += 1
    return counts


def t_fields_order():
    w, h, bx, by = 32, 16, 32, 80
    full = [bytes([0xff] * (w // 16 * (h // 2)))] * 4
    zero = [bytes(w // 16 * (h // 2))] * 4

    def cb(mac, conn, line):
        if line == 'list':
            conn.send(msg_list(LIST_TWO))
        elif line.startswith('open '):
            open_film(conn, x=bx, y=by, w=w, h=h, place=0, paused=0, frames=[(0, zero)])
            for f, t in [(3, 1000), (2, 1200), (1, 1400), (0, 1600)]:
                conn.send(msg_f(1, f, t, full[f]))
    script = ['wait 300', TAP_ROW1]
    for i in range(18):
        script += ['wait 100', f'dump d{i}']
    script += ['wait 50']
    r = run_with(script, cb)
    cs = [field_counts(r.pics[f'd{i}'], bx, by, w, h) for i in range(18)]
    for f, t, before_i, after_i in ((3, 1000, 8, 9), (2, 1200, 10, 11), (1, 1400, 12, 13), (0, 1600, 14, 15)):
        check(f'3 field {f} with time {t} waits for its clock', cs[before_i][f] == 0, 0, cs[before_i])
        check(f'3 field {f} appears at its own time {t} - 60 ms', cs[after_i][f] > 0, '> 0', cs[after_i])
    # Same time, fields sent in reverse arrival order all appear together at their due time.
    def h2(mac, conn, line):
        if line == 'list':
            conn.send(msg_list(LIST_TWO))
        elif line.startswith('open '):
            open_film(conn, x=bx, y=by, w=w, h=h, place=0, paused=0, frames=[(0, zero)])
            for f in (3, 2, 1, 0):
                conn.send(msg_f(1, f, 1000, full[f]))
    r2 = run_with(['wait 300', TAP_ROW1, 'wait 300', 'dump e', 'wait 800', 'dump a', 'wait 50'], h2)
    pe, pa = r2.pics.get('e'), r2.pics.get('a')
    check('3 fields with the same time wait together (sent 3,2,1,0)', pe is not None and
          dark(pe, bx, by, bx + w - 1, by + h - 1) == 0, 0, None if pe is None else dark(pe, bx, by, bx + w - 1, by + h - 1))
    ref = reference_fields(w, h, 4, 1, bx, by, 0, full)
    check('3 fields 0..3 sent out of order draw the complete reference picture', pa is not None and
          diff_box(pa, ref, bx, by, bx + w - 1, by + h - 1)[0] == 0, 0,
          None if pa is None else diff_box(pa, ref, bx, by, bx + w - 1, by + h - 1))


def t_paused_nothing_moves():
    w, h, bx, by = 32, 16, 32, 80
    A = make_field_bytes(w, h, 4, seed=21)
    B = make_field_bytes(w, h, 4, seed=47)
    refA = reference_fields(w, h, 4, 1, bx, by, 0, A)
    refB = reference_fields(w, h, 4, 1, bx, by, 0, B)

    def cb(mac, conn, line):
        if line == 'list':
            conn.send(msg_list(LIST_TWO))
        elif line.startswith('open '):
            open_film(conn, x=bx, y=by, w=w, h=h, place=0, paused=0, frames=[(0, A), (1000, B)])
        elif line == 'pause':
            conn.send(msg_c(1, 1, 2000))
        elif line == 'play':
            conn.send(msg_c(1, 0, 700))
    script = ['wait 300', TAP_ROW1, 'wait 550', 'dump a', TAP_PLAY, 'wait 60', TAP_PLAY, 'wait 2000', 'dump b', TAP_PLAY,  # the first tap only shows the controls
              'wait 1200', 'dump c', 'wait 50']
    r = run_with(script, cb)
    ev = [x for x in r.app_lines() if x in ('pause', 'play')]
    pa, pb, pc = r.pics.get('a'), r.pics.get('b'), r.pics.get('c')
    check('3 before pause the first frame is shown', pa is not None and diff_box(pa, refA, bx, by, bx + w - 1, by + h - 1)[0] == 0,
          'frame A', None if pa is None else diff_box(pa, refA, bx, by, bx + w - 1, by + h - 1))
    check('2 tap Pause sends pause', ev[:1] == ['pause'], ['pause'], ev)
    check('3 nothing moves while paused (a due later frame is not drawn after 2 s)', pb is not None and
          diff_box(pb, refA, bx, by, bx + w - 1, by + h - 1)[0] == 0, 'still frame A',
          None if pb is None else diff_box(pb, refA, bx, by, bx + w - 1, by + h - 1))
    check('2 tap Play after pause sends play', ev[1:2] == ['play'], ['play'], ev)
    check('3 after play the clock runs and the next frame is drawn', pc is not None and
          diff_box(pc, refB, bx, by, bx + w - 1, by + h - 1)[0] == 0, 'frame B',
          None if pc is None else diff_box(pc, refB, bx, by, bx + w - 1, by + h - 1))


def _sub_run(texts, script):
    def h(mac, conn, line):
        if line == 'list':
            conn.send(msg_list(LIST_TWO))
        elif line.startswith('open '):
            open_film(conn, x=0, y=40, w=1072, h=804, place=0, paused=0,
                      frames=[(0, [bytes([0]) * (1072 // 16 * 804 // 2)] * 4)])
            for a, b, text in texts:
                conn.send(msg_s(1, a, b, text))
    return run_with(script, h)


SUB_REGION = (300, 930, 770, 1080)


def t_subtitles():
    r = _sub_run([(500, 1500, 'Hello there'), (2000, 2500, 'Second line')],
                 ['wait 300', TAP_ROW1] + sum([['wait 300', f'dump d{i}'] for i in range(12)], []) + ['wait 50'])
    ds = [r.pics.get(f'd{i}') for i in range(12)]
    sub = [None if p is None else dark(p, *SUB_REGION) for p in ds]
    check('2 S subtitle is not drawn before its from_ms', len(sub) >= 1 and sub[0] == 0, 0, sub[:2])
    check('2 S subtitle appears inside its time window', len(sub) >= 2 and sub[1] is not None and sub[1] > 100, '>100', sub[:5])
    check('2 the first subtitle is still there at its end-300 ms', len(sub) >= 4 and sub[3] > 100, '>100', sub[:5])
    check('2 subtitle goes away after to_ms', len(sub) >= 6 and sub[5] == 0, 0, sub[4:7])
    check('2 a second subtitle with a later window comes and goes', len(sub) >= 9 and sub[6] > 100 and sub[8] == 0,
          '(d6>100, d8=0)', sub[6:10])
    p1, p2 = ds[1], ds[6]
    check('2 a different subtitle changes the drawn text', p1 is not None and p2 is not None and
          diff_box(p1, p2, *SUB_REGION)[0] > 100, 'different pixels', None if p1 is None or p2 is None else
          diff_box(p1, p2, *SUB_REGION)[0])
    # multi-line subtitle (text may have \n)
    def height(text):
        r = _sub_run([(500, 5000, text)], ['wait 300', TAP_ROW1, 'wait 800', 'dump a', 'wait 50'])
        p = r.pics.get('a')
        if p is None:
            return None, None
        ys = [y for y in range(930, 1080) for x in range(300, 770) if p.at(x, y) < 128]
        return (len(ys), max(ys) - min(ys) + 1 if ys else 0)
    one_n, one_h = height('One line')
    two_n, two_h = height('Two\nLines')
    check('2 subtitle text may contain a newline (two lines are taller)', one_h is not None and two_h is not None and
          two_h >= one_h + 15, f'>= {None if one_h is None else one_h + 15} px tall', (one_h, two_h))
    check('2 subtitle does not paint over the film pixels above it', r.pics.get('d1') is not None and
          dark(r.pics['d1'], 0, 40, W - 1, 840) == 0, 0,
          None if r.pics.get('d1') is None else dark(r.pics['d1'], 0, 40, W - 1, 840))


def t_notice_I():
    st = {'n': 0}

    def h(mac, conn, line):
        if line == 'list':
            conn.send(msg_list(LIST_TWO))
        elif line.startswith('open '):
            open_film(conn, place=0, paused=0, frames=[(0, ZERO_FULL)])
        elif line.startswith('state '):
            st['n'] += 1
            if st['n'] == 1:
                conn.send(msg_i('Getting the film ...'))
            elif st['n'] == 2:
                conn.send(msg_i(''))
    script = ['wait 300', TAP_ROW1] + sum([['wait 500', f'dump d{i}'] for i in range(10)], []) + ['wait 100']
    r = run_with(script, h)
    ds = [r.pics.get(f'd{i}') for i in range(10)]
    reg = (300, 930, 770, 1010)
    darkv = [None if p is None else dark(p, *reg) for p in ds]
    base = ds[0]
    check('2 I notice is drawn while it is set', any(v is not None and v > 100 for v in darkv[1:]), 'notice dark', darkv)
    check('2 notice disappears when I sends empty text', ds[-1] is not None and dark(ds[-1], *reg) == 0, 0, darkv[-1])
    check('2 after I clears, the screen returns to the same notice-free pixels', base is not None and ds[-1] is not None and
          diff_box(base, ds[-1], *reg)[0] == 0, 0, None if base is None or ds[-1] is None else diff_box(base, ds[-1], *reg))
    # different notice text changes the drawing
    def run_notice(text):
        def hh(mac, conn, line):
            if line == 'list':
                conn.send(msg_list(LIST_TWO))
            elif line.startswith('open '):
                open_film(conn, place=0, paused=0, frames=[(0, ZERO_FULL)])
            elif line.startswith('state '):
                if not hh.sent:
                    hh.sent = True
                    conn.send(msg_i(text))
        hh.sent = False
        return run_with(['wait 300', TAP_ROW1, 'wait 2600', 'dump a', 'wait 100'], hh)
    ra, rb = run_notice('Getting the film ...'), run_notice('Another longer notice')
    pa, pb = ra.pics.get('a'), rb.pics.get('a')
    check('2 a different I text changes the notice pixels', pa is not None and pb is not None and
          diff_box(pa, pb, *reg)[0] > 50, '>50 differing px', None if pa is None or pb is None else diff_box(pa, pb, *reg)[0])
    check('2 notice leaves the bar rows untouched', pa is not None and pb is not None and
          diff_box(pa, pb, 0, 0, W - 1, 39)[0] == 0, 0, None if pa is None or pb is None else diff_box(pa, pb, 0, 0, W - 1, 39))


def t_error_E():
    def h(text, opens):
        def hh(mac, conn, line):
            if line == 'list':
                conn.send(msg_list(LIST_TWO))
            elif line.startswith('open '):
                opens.append(line)
                open_film(conn, place=0, paused=0, frames=[(0, ZERO_FULL)])
                conn.send(msg_e(text))
        return hh
    opens = []
    r = run_with(['wait 300', TAP_ROW1, 'wait 500', 'dump a', 'wait 100', TAP_ROW1, 'wait 300'], h('No network. Try again.', opens))
    pa = r.pics.get('a')
    mid = (0, 600, W - 1, 820)
    check('2 E shows the error text on the list screen', pa is not None and dark(pa, *mid) > 100, '>100 dark px', None if pa is None else dark(pa, *mid))
    def long_dark_run(pic, y0, y1, n=80):
        for y in range(y0, y1 + 1):
            run = 0
            for x in range(W):
                run = run + 1 if pic.at(x, y) < 128 else 0
                if run >= n:
                    return (x, y)
        return None
    gone = pa is not None and long_dark_run(pa, 1121, 1447) is None
    check('2 E closes the film: player controls are gone', gone, 'no long drawn control line', None if pa is None else long_dark_run(pa, 1121, 1447))
    check('2 E returns to the list rows (top rows have list text)', pa is not None and dark(pa, 120, 180, 1000, 520) > 500, '>500 dark px',
          None if pa is None else dark(pa, 120, 180, 1000, 520))
    check('2 a list row can be tapped again after E', len([x for x in opens if x.startswith('open ')]) >= 2,
          '>=2 opens', opens)
    check('6 E error test exits cleanly', r.rc == 0 and r.clean() and not r.timed_out, 'exit 0 clean', (r.rc, r.err[:100]))
    # two different E texts differ
    r1 = run_with(['wait 300', TAP_ROW1, 'wait 500', 'dump a', 'wait 50'], h('No network. Try again.', []))
    r2 = run_with(['wait 300', TAP_ROW1, 'wait 500', 'dump a', 'wait 50'], h('This file is missing.', []))
    p1, p2 = r1.pics.get('a'), r2.pics.get('a')
    check('2 different E texts are drawn differently', p1 is not None and p2 is not None and
          diff_box(p1, p2, *mid)[0] > 100, '>100 differing px', None if p1 is None or p2 is None else diff_box(p1, p2, *mid)[0])


def t_old_gen_dropped():
    w, h, bx, by = 32, 16, 32, 80
    A = make_field_bytes(w, h, 4, seed=31)
    B = make_field_bytes(w, h, 4, seed=57)
    C = make_field_bytes(w, h, 4, seed=71)
    zero = [bytes(w // 16 * (h // 2))] * 4
    full = [bytes([0xff] * (w // 16 * (h // 2)))] * 4
    refB = reference_fields(w, h, 4, 1, bx, by, 0, B)

    def old_run(extra):
        def cb(mac, conn, line):
            if line == 'list':
                conn.send(msg_list(LIST_TWO))
            elif line.startswith('open '):
                open_film(conn, gen=1, x=bx, y=by, w=w, h=h, place=0, paused=0, frames=[(0, A)])
                conn.send(msg_m(2, 4, 1, 0, bx, by, w, h, 2100, 0, 60000, 'Two'))
                conn.send(msg_c(2, 0, 1000))
                for f in range(4):
                    conn.send(msg_f(2, f, 1100, B[f]))
                extra(conn)
        return run_with(['wait 300', TAP_ROW1, 'wait 1200', 'dump a', 'wait 50'], cb).pics.get('a')
    base = old_run(lambda conn: None)
    check('2 newer GEN (gen 2) M/F/C are accepted', base is not None and
          diff_box(base, refB, bx, by, bx + w - 1, by + h - 1)[0] == 0, 'frame B',
          None if base is None else diff_box(base, refB, bx, by, bx + w - 1, by + h - 1))
    pf = old_run(lambda c: [c.send(msg_f(1, f, 0, C[f])) for f in range(4)])
    check('2 F messages of an older GEN are dropped', base is not None and pf is not None and base.px == pf.px,
          'same screen', None if base is None or pf is None else diff_box(base, pf, 0, 0, W - 1, H - 1))
    ps = old_run(lambda c: c.send(msg_s(1, 0, 100000, 'OLD SUB')))
    check('2 an old GEN S does not draw a subtitle', ps is not None and dark(ps, *SUB_REGION) == 0, 0,
          None if ps is None else dark(ps, *SUB_REGION))
    # An M always opens something newer (the line keeps its order), so there is no older one to drop.

    # old C must not jump the newer GEN's clock: prime gen 2, then queue a far future frame and send old C
    def cb_c(mac, conn, line):
        if line == 'list':
            conn.send(msg_list(LIST_TWO))
        elif line.startswith('open '):
            open_film(conn, gen=1, x=bx, y=by, w=w, h=h, place=0, paused=0, frames=[(0, zero)])
            conn.send(msg_m(2, 4, 1, 0, bx, by, w, h, 2100, 0, 60000, 'Two'))
            conn.send(msg_c(2, 0, 0))
            for f in range(4):
                conn.send(msg_f(2, f, 0, zero[f]))
            for f in range(4):
                conn.send(msg_f(2, f, 60000, full[f]))
            conn.send(msg_c(1, 0, 500000))
    r = run_with(['wait 300', TAP_ROW1, 'wait 1500', 'dump a', 'wait 50'], cb_c)
    p = r.pics.get('a')
    check('2 an old GEN C does not move the clock of the newer GEN', p is not None and
          dark(p, bx, by, bx + w - 1, by + h - 1) == 0, 0,
          None if p is None else dark(p, bx, by, bx + w - 1, by + h - 1))


def t_state_line():
    def h(mac, conn, line):
        if line == 'list':
            conn.send(msg_list(LIST_TWO))
        elif line.startswith('open '):
            open_film(conn, x=32, y=80, w=32, h=16, place=0, paused=0,
                      frames=[(0, PATS['zero']), (5000, PATS['zero'])])
    r = run_with(['wait 300', TAP_ROW1, 'wait 5000', 'dump a', 'wait 100'], h)
    raw = [x for x in r.app_lines() if x.startswith('state')]
    st = state_lines(r)
    check('2 state lines have the form state SHOWN LEFT_OUT AHEAD_MS', len(raw) >= 2 and len(st) == len(raw),
          '>=2 well-formed state lines', raw)
    check('2 state lines print about every 2 s while the film runs', 2 <= len(st) <= 4, '2..4 lines in 5 s', len(st))
    check('2 state SHOWN starts at 4 for the first four fields and LEFT_OUT is 0', bool(st) and st[0][0] >= 4 and st[0][1] == 0,
          'SHOWN>=4 LEFT_OUT=0', st[:2])
    check('2 state AHEAD_MS shows the future field ahead and drops about 2000 ms between lines',
          len(st) >= 2 and st[0][2] - st[1][2] >= 1500 and st[0][2] > st[1][2], 'about 2000 ms apart', st[:3])


def t_bad_f_header_reports_mac_gone():
    def cb(mac, conn, line):
        if line == 'list':
            conn.send(msg_list(LIST_TWO))
        elif line.startswith('open '):
            open_film(conn, gen=1, x=32, y=80, w=32, h=16, place=0, paused=1, frames=[(0, PATS['zero'])])
            conn.send(msg_f(1, 0, 0, b'\x00'))  # wrong field size: 1 byte instead of 16
    r = run_with(['wait 300', TAP_ROW1, 'wait 250', 'dump gone', 'wait 50'], cb)
    pic = r.pics.get('gone')
    n = dark(pic, *SUB_REGION) if pic else None
    check('5 a bad F header shows the Mac-is-gone notice instead of a frozen film',
          pic is not None and n > 100 and r.clean(), '>100 dark pixels in subtitle area', n)


def t_reconnect_every_message():
    for kind in ('L', 'M', 'F', 'C', 'S', 'E', 'I'):
        st = {'dropped': False}
        partial = {
            'M': struct.pack('<BBBBHHHHHHI', 1, 4, 1, 0, 0, 40, 1072, 804, 2100, 0, 60000)[:8],
            'F': struct.pack('<BBHI', 1, 0, 0, 0)[:4],
            'C': struct.pack('<BBHI', 1, 0, 0, 0)[:3],
            'S': struct.pack('<BBHII', 1, 0, 0, 0, 100)[:7],
            'E': b'No net', 'I': b'Getting'}.get(kind, b'')

        def h(mac, conn, line, kind=kind, st=st, partial=partial):
            if line == 'video 1':
                return
            if line == 'list':
                if kind == 'L' and not st['dropped']:
                    st['dropped'] = True
                    conn.send(b'L' + struct.pack('<I', 100) + b'id1\tP')
                    conn.close()
                else:
                    conn.send(msg_list(LIST_TWO))
                return
            if line.startswith('open '):
                open_film(conn, x=32, y=80, w=32, h=16, place=0, paused=0,
                          frames=[(0, PATS['zero'])])
                return
            if kind != 'L' and line.startswith('state ') and not st['dropped']:
                st['dropped'] = True
                conn.send(kind.encode() + struct.pack('<I', 50) + partial)
                conn.close()
        script = (['wait 300'] if kind == 'L' else ['wait 300', TAP_ROW1]) + ['wait 6500', 'dump a', 'wait 100']
        r = run_with(script, h)
        conns = r.mac.conns
        second = conns[1].lines if len(conns) > 1 else []
        check(f'2 Mac goes away in the middle of {kind} and comes back: app reconnects',
              len(conns) >= 2 and second[:2] == ['video 1', 'list'], "conn 2 starts video 1, list", second[:4])
        check(f'2 truncation in {kind}: app survives with exit 0 and clean stderr',
              r.rc == 0 and r.clean() and not r.timed_out, 'exit 0, clean', (r.rc, r.err[:100]))
        pic = r.pics.get('a')
        if kind == 'L':
            check('2 truncation in L: the list is drawn after coming back', pic is not None and
                  dark(pic, 120, 180, 1000, 1000) > 500, '>500 dark', None if pic is None else dark(pic, 120, 180, 1000, 1000))
        else:
            check(f'2 truncation in {kind}: the film view is opened again after reconnecting',
                  any(x.startswith('view ') for x in second) and any(x.startswith('open ') for x in second),
                  'view + open', second[:8])
            check(f'2 truncation in {kind}: the screen is drawn after coming back', pic is not None and
                  dark(pic, 0, 40, W - 1, 1100) > 500, '>500 dark', None if pic is None else dark(pic, 0, 40, W - 1, 1100))


def t_sheet_over_film():
    w, h, bx, by = 32, 16, 32, 600
    full = [bytes([0xff] * (w // 16 * (h // 2)))] * 4

    def cb(mac, conn, line):
        if line == 'list':
            conn.send(msg_list(LIST_TWO))
        elif line.startswith('open '):
            open_film(conn, x=bx, y=by, w=w, h=h, place=0, paused=1, frames=[(0, full)])
    open_p = [SWIPE_SHEET]
    script = ['wait 300', TAP_ROW1, 'wait 300', 'dump pre'] + open_p + \
             ['wait 200', 'dump s', 'wait 300', 'tap 500 1000', 'wait 400', 'dump after', 'wait 50']
    r = run_with(script, cb)
    pre, ps, pa = r.pics.get('pre'), r.pics.get('s'), r.pics.get('after')
    check('6 film is on screen before the sheet', pre is not None and dark(pre, bx, by, bx + w - 1, by + h - 1) == 512,
          512, None if pre is None else dark(pre, bx, by, bx + w - 1, by + h - 1))
    check('6 the Control Panel swipe opens the sheet over the film (top=64..503, A2, waited)',
          any(x.get('top') == 64 and x.get('bottom') == 503 and x.get('wf') == 'A2' and x.get('wait') == 1
              for x in r.refreshes()), 'panel open refresh', None)
    # The Control Panel is drawn by hand now (desk/SPEC-house 8): rows 64..503, inside columns 24..1047, black on white,
    # and columns 0..23 and 1048..1071 stay as the page has them.
    panel_ok = margins_ok = diff = 0
    if ps is not None and pre is not None:
        margins_ok = all(ps.row(y)[:24] == pre.row(y)[:24] and ps.row(y)[1048:] == pre.row(y)[1048:] for y in range(64, 504))
        panel_ok = all(v in (0, 255) for y in range(64, 504) for v in ps.row(y)[24:1048])
        black = sum(ps.row(y)[24:1048].count(0) for y in range(64, 504))
        white = sum(ps.row(y)[24:1048].count(255) for y in range(64, 504))
        diff = diff_box(pre, ps, 0, 64, W - 1, 503)[0]
        panel_ok = panel_ok and black > 1000 and white > 1000
    check('6 sheet pixels cover the film: hand-drawn panel rows 64..503 black on white, page margins kept',
          ps is not None and panel_ok and margins_ok and diff > 1000, 'drawn panel, margins unchanged', (panel_ok, margins_ok, diff))
    check('6 the film below the sheet stays on screen while the sheet is open', ps is not None and
          dark(ps, bx, by, bx + w - 1, by + h - 1) == 512, 512,
          None if ps is None else dark(ps, bx, by, bx + w - 1, by + h - 1))
    check('6 the sheet actually covers the film area (screen changed in rows 64..503)',
          pre is not None and ps is not None and diff_box(pre, ps, 0, 64, W - 1, 503)[0] > 1000, '>1000 differing px',
          None if pre is None or ps is None else diff_box(pre, ps, 0, 64, W - 1, 503)[0])
    closing = False
    seen_panel = False
    for x in r.refreshes():
        if x.get('top') == 64 and x.get('bottom') == 503 and x.get('wf') == 'A2':
            seen_panel = True
        elif seen_panel and x.get('wf') == 'GC16' and x.get('full') == 1:
            closing = True
    check('6 closing the sheet sends a GC16 full=1 closing refresh', closing, 'GC16 full=1', None)
    check('6 after closing, the sheet is gone (panel rows return to the film screen)', pre is not None and
          pa is not None and diff_box(pre, pa, 0, 64, W - 1, 101)[0] == 0, 0,
          None if pre is None or pa is None else diff_box(pre, pa, 0, 64, W - 1, 101)[0])
    check('6 after closing, the film is still drawn (not erased by the sheet)', pa is not None and
          dark(pa, bx, by, bx + w - 1, by + h - 1) == 512, 512,
          None if pa is None else dark(pa, bx, by, bx + w - 1, by + h - 1))


TESTS = [t_turned_controls_and_gestures, t_mute, t_handshake, t_list_and_open, t_list_scroll, t_initial_view_line, t_m_title_length_place_flags,
         t_buttons_play_pause, t_buttons_seek, t_buttons_view_ink, t_picture_fields4_dots_upright_turned,
         t_picture_fields_1_2, t_film_take_bad_alloc, t_ring_full_skips_extra_field, t_swipe_close_and_argument, t_fields_wait_for_clock, t_late_drop_and_state,
         t_fields_order, t_paused_nothing_moves, t_subtitles, t_notice_I, t_error_E, t_old_gen_dropped,
         t_state_line, t_reconnect_every_message, t_sheet_over_film, t_bad_f_header_reports_mac_gone]


def main():
    from common import take_part
    args, only = [], []
    it = iter(sys.argv[1:])
    for a in it:
        if a == '--only':
            only.append(next(it, ''))
        elif a.startswith('--only='):
            only.append(a.split('=', 1)[1])
        else:
            args.append(a)
    k, n, _ = take_part(args)
    for i, t in enumerate(TESTS):
        if i % n != k - 1:
            continue
        if only and not any(s in t.__name__ for s in only):
            continue
        print(f'-- {t.__name__}', flush=True)
        try:
            t()
        except Exception as e:
            check(f'{t.__name__} raised', False, 'no exception', repr(e))
    print(f'{CHECKS} checks, {len(FAILS)} failed')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
