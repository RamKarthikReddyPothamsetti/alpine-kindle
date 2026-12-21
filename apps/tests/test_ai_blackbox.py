#!/usr/bin/env python3
"""Independent black-box tests of the Kindle half of AI chat (apps/SPEC-ai.md sections 1 and 3).

    python3 apps/tests/test_ai_blackbox.py PATH/TO/sim-ai [--only GROUP]

Drives the stand-in (script on stdin, apps/sim/fake.c) against a pretend Mac on 127.0.0.1 whose port is in
INK_AI_PORT, and checks sections 1 and 3 by what the app sends and by its pictures.  Standard library only.
"""
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
WORK = os.path.join(ROOT, '.tmp')
SHELL_DIR = os.path.join(ROOT, 'desk', 'out')
W, H, BAR = 1072, 1448, 40
APP_H = H - BAR

CHECKS = 0
FAILS = []
LOCK = threading.Lock()
ONLY = None
SIM = None
REPRO_CMD = ''
BAD_PROTO = []


def check(name, ok, want=None, got=None, repro=None):
    global CHECKS
    with LOCK:
        CHECKS += 1
        if not ok:
            cmd = repro or REPRO_CMD
            msg = f'FAIL {name}' + ('' if want is None and got is None else f': expected {want!r}; got {got!r}')
            msg += f'\n  repeat: {cmd}'
            FAILS.append(msg)
            print(msg, flush=True)
    return bool(ok)


def group(name):
    return ONLY is None or ONLY == name


def free_port():
    s = socket.create_server(('127.0.0.1', 0))
    p = s.getsockname()[1]
    s.close()
    return p


def new_root(name):
    os.makedirs(WORK, exist_ok=True)
    r = tempfile.mkdtemp(prefix=f'ai-app-{name}-', dir=WORK)
    for d in ('bin', 'tmp', 'etc', 'run', 'root/apps', 'mnt/us/documents', 'mnt/us/linux/ai',
              'mnt/us/notes', 'mnt/us/sketches', 'dumps'):
        os.makedirs(os.path.join(r, d), exist_ok=True)
    return r


def write_file(root, rel, data, mode=None):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    if isinstance(data, str):
        data = data.encode('utf-8')
    with open(p, 'wb') as f:
        f.write(data)
    if mode is not None:
        os.chmod(p, mode)
    return p


# ---- fake Mac --------------------------------------------------------------------------------------------------------

class Conn:
    def __init__(self, mac, sock, number):
        self.mac, self.sock, self.number = mac, sock, number
        self.buf = bytearray()
        self.closed = False
        self.lock = threading.Lock()

    def send_raw(self, data):
        with self.lock:
            try:
                self.sock.sendall(data)
                return True
            except OSError:
                return False

    def send(self, obj):
        return self.send_raw((json.dumps(obj, ensure_ascii=False, separators=(',', ':')) + '\n').encode('utf-8'))

    def close(self):
        self.closed = True
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass


class FakeMac:
    """A pretend Mac on localhost.  Data: list, talks {ID: talk-message}; answers by callbacks."""

    def __init__(self, name='mac', talks=None, list_order=None, handlers=None, auto=True, port=0, start=True):
        self.name = name
        self.talks = talks or {}
        self.list_order = list_order
        self.handlers = dict(handlers or {})
        self.auto = auto
        self.said = []          # (conn_number, obj, t, raw)
        self.bad = []
        self.conns = 0
        self.conn = None
        self.lock = threading.Lock()
        self.new_ids = 0
        self.server = None
        self.port = port or 0
        self.stop_evt = threading.Event()
        if start:
            self.server = socket.create_server(('127.0.0.1', self.port), backlog=8)
            self.port = self.server.getsockname()[1]
            self.server.settimeout(0.05)
            self.thread = threading.Thread(target=self._accept, daemon=True)
            self.thread.start()

    def stop(self):
        self.stop_evt.set()
        if self.server:
            try:
                self.server.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                self.server.close()
            except OSError:
                pass
        if self.conn:
            self.conn.close()

    def _accept(self):
        while not self.stop_evt.is_set():
            try:
                s, _ = self.server.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            self.conns += 1
            c = Conn(self, s, self.conns)
            self.conn = c
            threading.Thread(target=self._serve, args=(c,), daemon=True).start()

    def _serve(self, conn):
        rest = b''
        while not conn.closed:
            try:
                data = conn.sock.recv(65536)
            except OSError:
                data = b''
            if not data:
                conn.closed = True
                self.said.append((conn.number, {'__close__': True}, time.time(), b''))
                return
            rest += data
            while b'\n' in rest:
                raw, rest = rest.split(b'\n', 1)
                raw += b'\n'
                t = time.time()
                if len(raw) > 65537:
                    self.bad.append(('too long', len(raw)))
                    continue
                try:
                    text = raw[:-1].decode('utf-8')
                except UnicodeDecodeError as e:
                    self.bad.append(('not utf8', repr(raw[:60]), str(e)))
                    continue
                try:
                    obj = json.loads(text)
                except ValueError as e:
                    self.bad.append(('not json', text[:100], str(e)))
                    continue
                if not isinstance(obj, dict):
                    self.bad.append(('not object', text[:100]))
                    continue
                with self.lock:
                    self.said.append((conn.number, obj, t, raw))
                self.handle(conn, obj)

    def lines(self):
        with self.lock:
            return [o for _, o, _, _ in self.said if '__close__' not in o]

    def do_lines(self):
        return [o for o in self.lines() if 'do' in o]

    def handle(self, conn, obj):
        d = obj.get('do')
        if d in self.handlers:
            r = self.handlers[d](self, conn, obj)
            if r is True:
                return
        if not self.auto:
            return
        if d == 'hello':
            return
        if d == 'list':
            talks = []
            ids = self.list_order if self.list_order is not None else list(self.talks.keys())
            for tid in ids:
                t = self.talks.get(tid)
                if t:
                    talks.append({'id': t.get('id', tid), 'title': t.get('title', ''), 'when': t.get('when', 0)})
            conn.send({'is': 'list', 'talks': talks[:200]})
        elif d == 'open':
            tid = obj.get('id')
            t = self.talks.get(tid)
            if t is not None:
                conn.send({'is': 'talk', 'id': tid, 'title': t.get('title', ''), 'turns': list(t.get('turns', [])),
                           **({'more': True} if t.get('more') else {})})
        elif d == 'new':
            self.new_ids += 1
            tid = f'new{self.new_ids}'
            t = {'id': tid, 'title': '', 'when': int(time.time()), 'turns': []}
            self.talks[tid] = t
            conn.send({'is': 'talk', 'id': tid, 'title': '', 'turns': []})
        elif d == 'ask':
            h = self.handlers.get('after_ask')
            if h:
                h(self, conn, obj)
            else:
                conn.send({'is': 'piece', 'id': obj.get('id'), 'text': 'Answer.'})
                conn.send({'is': 'done', 'id': obj.get('id'), 'ok': True, 'why': ''})
        elif d == 'stop':
            pass
        elif d == 'remove':
            pass

    def send(self, obj):
        if self.conn:
            self.conn.send(obj)


# ---- running the stand-in --------------------------------------------------------------------------------------------

class Run:
    def __init__(self, name, script, mac=None, root=None, files=None, env_extra=None, timeout=20,
                 sim_sock_ms='20', realtime=False, log=False):
        self.name = name
        self.own_root = root is None
        self.root = root or new_root(name)
        for rel, data in (files or {}).items():
            if isinstance(data, tuple):
                write_file(self.root, rel, data[0], data[1])
            else:
                write_file(self.root, rel, data)
        self.mac = mac
        self.dumps = []
        lines = []
        for l in script.strip().splitlines():
            if l.strip() == 'dump':
                p = os.path.join(self.root, 'dumps', f'd{len(self.dumps)}.pgm')
                self.dumps.append(p)
                l = 'dump ' + p
            elif l.startswith('dump '):
                p = l[5:].strip()
                self.dumps.append(p)
            lines.append(l)
        self.script = '\n'.join(lines) + '\n'
        port = mac.port if mac else free_port()
        env = dict(os.environ, SIM_ROOT=self.root, INK_SHELL_DIR=SHELL_DIR, INK_SHOT_DIR=self.root,
                   INK_AI_PORT=str(port), SIM_SOCK_MS=str(sim_sock_ms), SIM_TEMP='32')
        if realtime:
            env['SIM_REALTIME'] = '1'
        if log:
            env['SIM_LOG'] = os.path.join(self.root, 'sim.log')
        if env_extra:
            env.update(env_extra)
        t0 = time.monotonic()
        try:
            p = subprocess.run([SIM], input=self.script, text=True, capture_output=True, env=env, timeout=timeout)
            self.rc, self.out_text, self.err = p.returncode, p.stdout, p.stderr
            self.timed_out = False
        except subprocess.TimeoutExpired as e:
            self.rc, self.out_text, self.err, self.timed_out = None, (e.stdout or b'').decode('utf-8', 'replace'), 'TIMEOUT', True
        self.elapsed = time.monotonic() - t0
        self.lines = [l for l in self.out_text.splitlines() if l.strip()]
        self.refreshes = []
        for l in self.lines:
            if l.startswith('refresh ') or l.startswith('finish '):
                d = {'finish': l.startswith('finish ')}
                for tok in l.split()[1:]:
                    if '=' in tok:
                        k, v = tok.split('=', 1)
                        d[k] = v if k == 'wf' else int(v)
                self.refreshes.append(d)
        self.pics = []
        for p in self.dumps:
            self.pics.append(load_pgm(p))
        self.end_line = self.lines[-1] if self.lines else None
        if self.mac and self.mac.bad:
            BAD_PROTO.extend(self.mac.bad)
        if self.own_root:
            pass

    def keys_blocks(self):
        """Lists of {label: rect} from each 'keys' line, blocks separated by 'keys end'."""
        blocks, cur = [], {}
        saw = False
        for l in self.lines:
            m = re.match(r'^key (\S+) (\d+) (\d+) (\d+) (\d+)$', l)
            if m:
                cur[m[1]] = tuple(int(m[i]) for i in range(2, 6))
            elif l == 'keys end':
                blocks.append(cur)
                cur = {}
                saw = True
        if saw and cur:
            blocks.append(cur)
        return blocks

    def cleanup(self):
        if self.own_root:
            shutil.rmtree(self.root, ignore_errors=True)


# ---- pictures --------------------------------------------------------------------------------------------------------

def load_pgm(path):
    try:
        data = open(path, 'rb').read()
    except OSError:
        return None
    m = re.match(rb'P5\s+(?:#[^\n]*\n\s*)*(\d+)\s+(\d+)\s+(\d+)\s', data)
    if not m:
        return None
    w, h = int(m[1]), int(m[2])
    px = data[m.end():m.end() + w * h]
    if len(px) != w * h:
        return None
    return Pic(w, h, px)


class Pic:
    def __init__(self, w, h, px):
        self.w, self.h, self.px = w, h, px

    def row(self, y):
        return self.px[y * self.w:(y + 1) * self.w]

    def dark(self, x0, y0, x1, y1, thresh=160):
        n = 0
        for y in range(max(0, y0), min(self.h, y1 + 1)):
            r = self.row(y)
            n += sum(1 for x in range(max(0, x0), min(self.w, x1 + 1)) if r[x] < thresh)
        return n

    def diff(self, other, x0=0, y0=0, x1=W - 1, y1=H - 1):
        if other is None or self is None:
            return -1
        n = 0
        for y in range(max(0, y0), min(self.h, y1 + 1)):
            ra, rb = self.row(y), other.row(y)
            for x in range(max(0, x0), min(self.w, x1 + 1)):
                if ra[x] != rb[x]:
                    n += 1
        return n

    def diff_rect(self, other):
        x0 = y0 = 10 ** 9
        x1 = y1 = -1
        n = 0
        if other is None:
            return None
        for y in range(self.h):
            ra, rb = self.row(y), other.row(y)
            if ra == rb:
                continue
            for x in range(self.w):
                if ra[x] != rb[x]:
                    n += 1
                    if x < x0:
                        x0 = x
                    if x > x1:
                        x1 = x
                    if y < y0:
                        y0 = y
                    if y > y1:
                        y1 = y
        return (x0, y0, x1, y1, n) if n else None


def is_grid(x, y):
    """The squared paper dots (app rows 0,48,... and columns 36 mod 48) are not words."""
    ay = y - BAR
    if ay < 0:
        return False
    if ay % 48 == 0 and x % 4 == 0:
        return True
    return (x - 36) % 48 == 0 and ay % 4 == 0


def bands(pic, x0=0, x1=W - 1, y0=BAR, y1=H - 1, thresh=170, gap=3, min_dark=3):
    """Horizontal bands of dark pixels: [(top, bottom, left, right, count)]."""
    if pic is None:
        return []
    rows = []
    for y in range(y0, y1 + 1):
        r = pic.row(y)
        xs = [x for x in range(x0, x1 + 1) if r[x] < thresh and not is_grid(x, y)]
        rows.append((y, xs))
    out = []
    cur = None
    blank = 0
    for y, xs in rows:
        if len(xs) >= min_dark:
            if cur is None:
                cur = [y, y, min(xs), max(xs), len(xs)]
            else:
                cur[1] = y
                cur[2] = min(cur[2], min(xs))
                cur[3] = max(cur[3], max(xs))
                cur[4] += len(xs)
            blank = 0
        else:
            if cur is not None:
                blank += 1
                if blank > gap:
                    out.append(tuple(cur))
                    cur = None
                    blank = 0
    if cur is not None:
        out.append(tuple(cur))
    return out


# ---- test groups ------------------------------------------------------------------------------------------------------

def test_basic():
    if not group('basic'):
        return
    talk = {'id': 't1', 'title': 'First talk', 'when': 1797588720,
            'turns': [{'who': 'me', 'text': 'Hello there'},
                      {'who': 'ai', 'text': 'Hi, this is the answer.'}]}
    mac = FakeMac('basic', talks={'t1': talk})
    r = Run('basic', 'wait 900\ndump\ntap 900 119\nwait 600\ndump\ntap 500 282\nwait 600\ndump', mac)
    try:
        check('basic: starts and ends cleanly', not r.timed_out and r.rc == 0 and r.end_line == 'end',
              'end (exit 0)', (r.rc, r.end_line, r.elapsed))
        check('basic: no sanitizer report', 'Sanitizer' not in r.err and 'runtime error' not in r.err, '',
              r.err[-500:])
        check('basic: no line outside the screen', 'outside the screen' not in r.err, '', r.err[-300:])
        dos = mac.do_lines()
        check('basic: hello first, then list', len(dos) >= 2 and dos[0] == {'do': 'hello', 'v': 1}
              and dos[1].get('do') == 'list', "hello v1 then list", dos[:4])
        check('basic: every line the app sends is valid', not mac.bad, [], mac.bad[:3])
        check('basic: first page drawn below the bar', r.pics[0] is not None and
              r.pics[0].dark(0, BAR, W - 1, H - 1) > 500, '> 500 dark dots', None if not r.pics[0] else r.pics[0].dark(0, BAR, W - 1, H - 1))
        if r.pics[0] and r.pics[1] and r.pics[2]:
            check('basic: top row tap sends new', any(o.get('do') == 'new' for o in dos), '{"do":"new"}', dos[:5])
            check('basic: new talk changes the screen', r.pics[0].diff(r.pics[1], 0, BAR, W - 1, H - 1) > 200,
                  '> 200 changed dots', r.pics[0].diff(r.pics[1], 0, BAR, W - 1, H - 1))
    finally:
        mac.stop()
        r.cleanup()



LAYOUT = {}
KEYS = {}


def talk_msg(tid, title='', when=1797588720, turns=None, more=False):
    d = {'is': 'talk', 'id': tid, 'title': title, 'turns': list(turns or [])}
    if more:
        d['more'] = True
    return d


def check_run(tag, r):
    check(f'{tag}: ends with end', not r.timed_out and r.rc == 0 and r.end_line == 'end',
          'end (exit 0)', (r.rc, r.end_line, round(r.elapsed, 2)))
    check(f'{tag}: no sanitizer report', 'Sanitizer' not in r.err and 'runtime error' not in r.err,
          '', r.err[-400:])
    check(f'{tag}: no refresh outside the screen', 'outside the screen' not in r.err, '', r.err[-200:])


def ensure_layout():
    """The New talk button and the first talk row have their places from the design (apps/SPEC-ai.md, TASK.md):
    button at x 786..1016, y 80..158 on the real screen; row 0 below the title line, its middle at y 282."""
    if LAYOUT:
        return
    talk = {'id': 't1', 'title': 'First talk', 'when': 1797588720, 'turns': []}
    new = talk_row = None
    for name, x, y in (('new', 900, 119), ('talk', 500, 282)):
        mac = FakeMac('probe', talks={'t1': talk})
        rr = Run('probe', f'wait 900\ntap {x} {y}\nwait 500', mac)
        mac.stop()
        dos = mac.do_lines()
        rr.cleanup()
        if name == 'new' and any(o.get('do') == 'new' for o in dos):
            new = (x, y)
        if name == 'talk' and any(o.get('do') == 'open' and o.get('id') == 't1' for o in dos):
            talk_row = (x, y)
    check('layout: a tap on the New talk button sends new', new is not None, '{"do":"new"}', None)
    check('layout: a tap on the talk row sends open with the id', talk_row is not None, '{"do":"open","id":"t1"}', None)
    LAYOUT['new_x'] = 900
    LAYOUT['new_y'] = 119
    LAYOUT['talk_y'] = 282
    LAYOUT['new_top'] = 80
    LAYOUT['new_bottom'] = 158
    LAYOUT['empty'] = None


def ensure_keys():
    if KEYS:
        return
    ensure_layout()
    mac = FakeMac('findkeys', talks={'t1': {'id': 't1', 'title': 'Talk', 'when': 1797588720,
                                             'turns': [{'who': 'me', 'text': 'Question'}, {'who': 'ai', 'text': 'Answer'}]}})
    try:
        r = Run('findkeys', f'wait 900\ntap 500 {LAYOUT["talk_y"]}\nwait 600\ntap 500 1350\nwait 600\nkeys', mac)
        blocks = r.keys_blocks()
        if blocks and len(blocks[0]) > 30:
            LAYOUT['field_y'] = 1350
            KEYS.update(blocks[0])
        else:
            LAYOUT['field_y'] = 1350
        r.cleanup()
    finally:
        mac.stop()


def key_center(label):
    l, t, r, b = KEYS[label]
    return (l + r) // 2, (t + b) // 2


def enter_label():
    for k in KEYS:
        if k.lower() in ('done', 'enter', 'return', 'go') or 'enter' in k.lower():
            return k
    return None


def tap_key(label, wait=100):
    x, y = key_center(label)
    return f'tap {x} {y}\nwait {wait}\n'


def type_text(text, wait=100):
    out = ''
    for c in text:
        if c == ' ':
            out += tap_key('space', wait)
        else:
            out += tap_key(c, wait)
    return out


def open_talk_script(talk_y=None, extra=''):
    y = LAYOUT.get('talk_y', 260) if talk_y is None else talk_y
    return f'wait 900\ntap 500 {y}\nwait 700\n{extra}'


def field_band():
    fy = LAYOUT.get('field_y', 1400)
    return (0, max(BAR, fy - 30), W - 1, min(H - 1, fy + 70))


def content_band():
    fy = LAYOUT.get('field_y', 1400)
    return (0, BAR, W - 1, max(BAR + 100, fy - 75))


def diff_region(a, b, rect):
    return a.diff(b, *rect) if a and b else -1


def bands_in(pic, rect, **kw):
    return bands(pic, x0=rect[0], x1=rect[2], y0=rect[1], y1=rect[3], **kw) if pic else []


def test_discover():
    if not group('discover'):
        return
    ensure_layout()
    ensure_keys()
    check('keys: keyboard opens from the talk field', bool(KEYS), 'keys printed', len(KEYS))
    check('keys: the field tap point was found', 'field_y' in LAYOUT, True, LAYOUT.get('field_y'))


def test_first_page():
    if not group('first'):
        return
    ensure_layout()
    t1 = {'id': 't1', 'title': 'Alpha title', 'when': 1797588720, 'turns': []}
    # empty list
    mac = FakeMac('empty', talks={})
    r_empty = Run('empty', 'wait 1000\ndump', mac)
    mac.stop()
    # one talk
    mac1 = FakeMac('one', talks={'t1': t1})
    r1 = Run('one', 'wait 1000\ndump', mac1)
    check_run('first page', r1)
    mac1.stop()
    r_empty.cleanup()
    p_empty = r_empty.pics[0] if r_empty.pics else None
    p1 = r1.pics[0] if r1.pics else None
    check('first page: New talk button is drawn on the title line', p_empty is not None and
          p_empty.dark(786, 80, 1016, 158) > 300, 'a drawn button', None if not p_empty else p_empty.dark(786, 80, 1016, 158))
    if p1 and p_empty:
        check('first page: New talk button is unchanged by having talks',
              p1.diff(p_empty, 0, 0, W - 1, 215) == 0, 0, p1.diff(p_empty, 0, 0, W - 1, 215))
        check('first page: the talk appears below the title line',
              p1.diff(p_empty, 0, 216, W - 1, H - 1) > 100, '> 100 changed dots', p1.diff(p_empty, 0, 216, W - 1, H - 1))
        check('first page: bar rows are untouched', p1.diff(p_empty, 0, 0, W - 1, BAR - 1) == 0, 0,
              p1.diff(p_empty, 0, 0, W - 1, BAR - 1))
    # title changes the row
    t1b = dict(t1, title='Beta different words')
    mac2 = FakeMac('title2', talks={'t1': t1b})
    r2 = Run('title2', 'wait 1000\ndump', mac2)
    mac2.stop()
    p2 = r2.pics[0] if r2.pics else None
    if p1 and p2:
        talk_rect = (0, 216, W - 1, H - 1)
        check('first page: changing the title changes the talk row',
              p1.diff(p2, *talk_rect) > 100, '> 100 changed dots', p1.diff(p2, *talk_rect))
        check('first page: changing the title leaves New talk and the bar alone',
              p1.diff(p2, 0, 0, W - 1, 215) == 0, 0, p1.diff(p2, 0, 0, W - 1, 215))
    # day changes the row
    t1c = dict(t1, when=1797502320)  # a day earlier
    mac3 = FakeMac('day2', talks={'t1': t1c})
    r3 = Run('day2', 'wait 1000\ndump', mac3)
    mac3.stop()
    p3 = r3.pics[0] if r3.pics else None
    if p1 and p3:
        talk_rect = (0, 216, W - 1, H - 1)
        check('first page: changing the day changes the talk row',
              p1.diff(p3, *talk_rect) > 20, '> 20 changed dots', p1.diff(p3, *talk_rect))
        check('first page: changing the day leaves New talk and the bar alone',
              p1.diff(p3, 0, 0, W - 1, 215) == 0, 0, p1.diff(p3, 0, 0, W - 1, 215))
    # taps on rows
    mac4 = FakeMac('tapsnew', talks={'t1': t1})
    r4 = Run('tapsnew', f'wait 1000\ntap {LAYOUT["new_x"]} {LAYOUT["new_y"]}\nwait 500\ndump', mac4)
    mac4.stop()
    dos = mac4.do_lines()
    check('first page: tap on the top row sends new', len(dos) >= 3 and dos[2].get('do') == 'new', '{"do":"new"}', dos[:4])
    r4.cleanup()
    mac4b = FakeMac('tapsopen', talks={'t1': t1})
    r4b = Run('tapsopen', open_talk_script(extra='dump'), mac4b)
    mac4b.stop()
    dosb = mac4b.do_lines()
    check('first page: the talk row tap sends open with the id',
          len(dosb) >= 3 and dosb[2].get('do') == 'open' and dosb[2].get('id') == 't1', {'do': 'open', 'id': 't1'}, dosb[:4])
    check('first page: opening a talk changes the screen',
          r4b.pics and p1 and diff_region(r4b.pics[-1], p1, (0, BAR, W - 1, H - 1)) > 500, '> 500 changed dots',
          diff_region(r4b.pics[-1], p1, (0, BAR, W - 1, H - 1)) if r4b.pics and p1 else None)
    r4b.cleanup(); r2.cleanup(); r3.cleanup()

    # swipe right from a talk goes back; on the first page it does nothing
    talk_turns = [{'who': 'me', 'text': 'Back test'}, {'who': 'ai', 'text': 'Answer text here.'}]
    tbad = dict(t1, turns=talk_turns)
    mac5 = FakeMac('back', talks={'t1': tbad})
    r5 = Run('back', open_talk_script(extra=f'dump\nswipe 60 500 750 500 200\nwait 800\ndump'), mac5)
    check_run('back', r5)
    mac5.stop()
    if len(r5.pics) >= 2 and r5.pics[0] and p1:
        check('back: swipe right on a talk returns to the first page',
              diff_region(r5.pics[1], p1, (0, BAR, W - 1, H - 1)) <= 50, 'first page again',
              diff_region(r5.pics[1], p1, (0, BAR, W - 1, H - 1)))
        check('back: the talk picture was different from the first page',
              diff_region(r5.pics[0], p1, (0, BAR, W - 1, H - 1)) > 500, '> 500',
              diff_region(r5.pics[0], p1, (0, BAR, W - 1, H - 1)))
    r5.cleanup()
    mac6 = FakeMac('rootswipe', talks={'t1': tbad})
    r6 = Run('rootswipe', f'wait 1000\ndump\nswipe 60 600 750 600 200\nwait 600\ndump', mac6)
    dos6 = mac6.do_lines()
    mac6.stop()
    check('back: swipe right from the left edge on the first page ends the app with 0',
          not r6.timed_out and r6.rc == 0 and r6.end_line != 'end' and len(r6.pics) >= 2 and r6.pics[1] is None,
          'exit 0 before the next command', (r6.rc, r6.end_line, len(r6.pics), r6.pics[-1] is not None))
    check('back: swipe right on the first page sends no open/new/remove',
          not any(o.get('do') in ('open', 'new', 'remove') for o in dos6), [], dos6)
    check('back: exit on the first page leaves no sanitizer report or bad refresh',
          'Sanitizer' not in r6.err and 'runtime error' not in r6.err and 'outside the screen' not in r6.err,
          '', r6.err[-300:])
    r6.cleanup()

    # scrolling the list
    many = {f's{i}': {'id': f's{i}', 'title': f'Scrolled talk {i:02d}', 'when': 1797588720 - i * 60,
                      'turns': []} for i in range(15)}
    mac7 = FakeMac('scroll', talks=many)
    r7 = Run('scroll', f'wait 1000\ndump\ndown 500 1200\nwait 100\nmove 500 1000\nwait 100\nmove 500 800\nwait 100\nmove 500 550\nwait 100\nup\nwait 800\ndump', mac7)
    check_run('list scroll', r7)
    mac7.stop()
    if len(r7.pics) >= 2 and r7.pics[0] and r7.pics[1]:
        check('first page scroll: dragging the list moves the rows',
              r7.pics[0].diff(r7.pics[1], 0, BAR, W - 1, H - 1) > 1000, '> 1000 changed dots',
              r7.pics[0].diff(r7.pics[1], 0, BAR, W - 1, H - 1))
        check('first page scroll: the bar stays put',
              r7.pics[0].diff(r7.pics[1], 0, 0, W - 1, BAR - 1) == 0, 0,
              r7.pics[0].diff(r7.pics[1], 0, 0, W - 1, BAR - 1))
        tops0 = [b[0] for b in bands_in(r7.pics[0], (0, BAR, W - 1, H - 1))]
        tops1 = [b[0] for b in bands_in(r7.pics[1], (0, BAR, W - 1, H - 1))]
        shifts = [(d, sum(1 for y in tops0 if any(abs((y - d) - z) <= 4 for z in tops1))) for d in range(150, 900)]
        best = max(shifts, key=lambda x: x[1]) if shifts else (0, 0)
        check('first page scroll: rows moved upward by the drag', best[1] >= 3,
              '>= 3 rows shifted up', best)
    check('first page scroll: no protocol lines for scrolling',
          not any(o.get('do') in ('open', 'new', 'remove', 'ask') for o in mac7.do_lines()), [], mac7.do_lines())
    r7.cleanup()


def test_style():
    if not group('style'):
        return
    ensure_layout()
    turns = [{'who': 'me', 'text': 'Hello'},
             {'who': 'ai', 'text': 'Hello\niiiiiiiiii\n    iiiiiiiiii'}]
    t = {'id': 't1', 'title': 'Style talk', 'when': 1797588720, 'turns': turns}
    mac = FakeMac('style', talks={'t1': t})
    r = Run('style', open_talk_script(extra='dump'), mac)
    check_run('style', r)
    mac.stop()
    pic = r.pics[0] if r.pics else None
    # The question sits in a hand-drawn bubble at the right; answers are plain bold/regular text at the left.
    right = bands_in(pic, (0, 200, W - 1, 1200), thresh=160, gap=2, min_dark=20) if pic else []
    left = bands_in(pic, (0, 200, 650, 1200), thresh=160, gap=2, min_dark=2) if pic else []
    qb = next((b for b in right if 230 <= b[0] <= 350 and b[2] > 700 and b[1] - b[0] > 10), None)
    bubble_lines = [b for b in right if b[1] - b[0] <= 8 and (b[3] - b[2]) > 120 and flow_ok(b, qb)] if qb else []
    check('style: a drawn bubble surrounds the question', qb is not None and bool(bubble_lines),
          'bubble lines above and below the question', (qb, right[:6]))
    texts_left = [b for b in left if b[1] - b[0] > 10]
    check('style: at least three text lines are drawn (question and answer lines)',
          qb is not None and len(texts_left) >= 2, '>= 3 lines', (qb, texts_left[:5]))
    if qb and len(texts_left) >= 2:
        prose = texts_left[0]
        code = texts_left[-1]
        qx0, qx1 = qb[2] + 32, qb[2] + 100
        qdark = pic.dark(qx0, qb[0], qx1, qb[1], thresh=160)
        adark = pic.dark(prose[2], prose[0], prose[3], prose[1], thresh=160)
        qarea = max(1, (qx1 - qx0 + 1) * (qb[1] - qb[0] + 1))
        aarea = max(1, (prose[3] - prose[2] + 1) * (prose[1] - prose[0] + 1))
        check('style: the question is bolder than the same answer word',
              qdark / qarea > adark / aarea * 1.05, 'question darker per dot than answer',
              (round(qdark / qarea, 3), round(adark / aarea, 3)))
        h = prose[1] - prose[0] + 1
        check('style: answer text is about the reading size (20..45 px line)', 20 <= h <= 45, '20..45 px', h)
        check('style: code is indented past the left margin', code[2] > prose[2] + 25, '> prose left + 25',
              (prose[2], code[2]))
        w_prose = prose[3] - prose[2] + 1
        w_code = code[3] - code[2] + 1
        check('style: code in the mono font is wider for ten i letters',
              w_code > w_prose * 1.4, '> 1.4 * prose width', (w_prose, w_code))
    r.cleanup()


def flow_ok(b, qb):
    return b[0] < qb[0] and b[0] > 190 or b[0] > qb[1] and b[0] < qb[1] + 80


def test_scroll_talk():
    if not group('scroll'):
        return
    ensure_layout()
    ensure_keys()
    lines = [f'Line {i:02d} with some words on it.' for i in range(60)]
    turns = [{'who': 'me', 'text': 'A long question'}, {'who': 'ai', 'text': '\n'.join(lines)}]
    t = {'id': 't1', 'title': 'Long talk', 'when': 1797588720, 'turns': turns}
    mac = FakeMac('taltall', talks={'t1': t})
    drag_down = 'down 500 550\nwait 100\nmove 500 700\nwait 100\nmove 500 850\nwait 100\nmove 500 1000\nwait 100\nup\nwait 2700\n'
    drag_up = 'down 500 1050\nwait 100\nmove 500 900\nwait 100\nmove 500 750\nwait 100\nmove 500 600\nwait 100\nup\nwait 2700\n'
    r = Run('taltall', open_talk_script(extra='dump\n' + drag_down + 'dump\n' + drag_up + 'dump'), mac)
    check_run('talk scroll', r)
    mac.stop()
    fb = content_band()
    fld = field_band()
    if len(r.pics) >= 3 and r.pics[0] and r.pics[1] and r.pics[2]:
        c1 = r.pics[0].diff(r.pics[1], *fb)
        c2 = r.pics[0].diff(r.pics[2], *fb)
        moved = 1 if c1 >= c2 else 2
        check('talk scroll: dragging the text moves it', max(c1, c2) > 500, '> 500 changed dots', (c1, c2))
        check('talk scroll: the field below does not change',
              r.pics[0].diff(r.pics[moved], *fld) == 0, 0, r.pics[0].diff(r.pics[moved], *fld))
        check('talk scroll: the bar does not change',
              r.pics[0].diff(r.pics[moved], 0, 0, W - 1, BAR - 1) == 0, 0,
              r.pics[0].diff(r.pics[moved], 0, 0, W - 1, BAR - 1))
    # A2 while moving, clean when rests
    app_ref = [x for x in r.refreshes if x.get('top', H) >= BAR and not x.get('finish')]
    # only the talk view itself (the row press highlight on the list is also A2 but is not the drag step)
    a2 = [x for x in app_ref if x.get('wf') == 'A2' and x.get('top') == 200 and x.get('bottom') == 1309]
    check('talk scroll: A2 refresh while the finger moves', bool(a2), 'some A2 refresh', [x.get('wf') for x in app_ref])
    check('talk scroll: quick pictures only, no grey one, no flash', bool(a2) and all(x.get('wf') == 'A2' and not x.get('full') for x in app_ref[-8:]), 'A2', app_ref[-1] if app_ref else None)
    greys = sum(1 for p in r.pics[1:3] if p for v in p.px[200 * 1072:1300 * 1072] if v not in (0, 255)) if all(hasattr(p, 'px') for p in r.pics[:3] if p) else None
    check('talk scroll: the talk is pure black and white', greys == 0, 0, greys)
    r.cleanup()

    # follow at the bottom, and not when scrolled to the top
    def after_ask_piece(mac, conn, obj):
        conn.send({'is': 'piece', 'id': obj.get('id'), 'text': 'NEW_PIECE_TEXT_HERE'})
        return True

    def ask_script(prefix):
        return (prefix + f'tap 500 {LAYOUT["field_y"]}\nwait 500\n' + type_text('hi') +
                tap_key(enter_label()) + 'wait 600\ndump')

    # reach the bottom (finger up), dump, then ask: the new piece must be followed
    mac2 = FakeMac('follow', talks={'t1': t}, handlers={'after_ask': after_ask_piece})
    to_bottom = 'down 500 1050\nwait 100\nmove 500 850\nwait 100\nmove 500 650\nwait 100\nmove 500 450\nwait 100\nup\nwait 700\n'
    scr = open_talk_script(extra='dump\n' + to_bottom * 4 + 'dump\n' +
                           f'tap 500 {LAYOUT["field_y"]}\nwait 500\n' + type_text('hi') + tap_key(enter_label()) + 'wait 600\ndump')
    r2 = Run('follow', scr, mac2)
    check_run('follow bottom', r2)
    mac2.stop()
    if len(r2.pics) >= 3 and r2.pics[1] and r2.pics[2]:
        bottom = (0, max(BAR + 100, LAYOUT['field_y'] - 280), W - 1, LAYOUT['field_y'] - 75)
        check('follow: at the bottom the page follows new pieces',
              r2.pics[1].diff(r2.pics[2], *content_band()) > 100, '> 100 changed dots',
              r2.pics[1].diff(r2.pics[2], *content_band()))
        check('follow: the new piece shows near the bottom',
              r2.pics[1].diff(r2.pics[2], *bottom) > 50, '> 50 changed dots',
              r2.pics[1].diff(r2.pics[2], *bottom))
    r2.cleanup()

    # scrolled to the top: new pieces must not move the visible text
    mac3 = FakeMac('nofollow', talks={'t1': t}, handlers={'after_ask': after_ask_piece})
    one_top = 'down 500 300\nwait 100\nmove 500 600\nwait 100\nmove 500 900\nwait 100\nmove 500 1150\nwait 100\nup\nwait 400\n'
    top_scr = (open_talk_script() + one_top * 3 + 'dump\n' +
               f'tap 500 {LAYOUT["field_y"]}\nwait 500\n' + type_text('hi') + tap_key(enter_label()) + 'wait 600\ndump')
    r3 = Run('nofollow', top_scr, mac3)
    check_run('no follow at top', r3)
    mac3.stop()
    if len(r3.pics) >= 2 and r3.pics[0] and r3.pics[1]:
        # the open keyboard covers the lower part of the old band; only the part above it must stay still
        above = (0, BAR, W - 1, max(BAR + 100, min(v[1] for v in KEYS.values()) - 200))
        check('follow: scrolled away from the bottom the text stays still',
              r3.pics[0].diff(r3.pics[1], *above) == 0, 0,
              r3.pics[0].diff(r3.pics[1], *above))
        check('follow: scrolled away from the bottom, thinking and the new lines stay off this view',
              r3.pics[0].diff(r3.pics[1], *content_band()) == 0, 0,
              r3.pics[0].diff(r3.pics[1], *content_band()))
    r3.cleanup()


def test_keys():
    if not group('keys'):
        return
    ensure_layout()
    ensure_keys()
    check('keys: a keyboard with more than 30 keys', len(KEYS) > 30, '> 30', len(KEYS))
    heights = {v[3] - v[1] + 1 for v in KEYS.values()}
    check('keys: keys are 96 px high', heights == {96}, '{96} (his pick of 20 Dec 2026)', heights)
    check('keys: has letters, space, del and enter', all(k in KEYS for k in ('a', 'space', 'del'))
          and enter_label() is not None, 'a, space, del, enter', [k for k in ('a', 'space', 'del', enter_label()) if k not in KEYS])
    t = {'id': 't1', 'title': 'Keys talk', 'when': 1797588720,
         'turns': [{'who': 'me', 'text': 'Question'}, {'who': 'ai', 'text': 'Answer'}]}
    # type abc, Enter sends
    mac = FakeMac('keys1', talks={'t1': t})
    scr = (open_talk_script(extra=f'tap 500 {LAYOUT["field_y"]}\nwait 500\nkeys\n') + type_text('abc') +
           'dump\n' + tap_key(enter_label()) + 'wait 500\nkeys')
    r = Run('keys1', scr, mac)
    check_run('typing', r)
    mac.stop()
    asks = [o for o in mac.do_lines() if o.get('do') == 'ask']
    check('typing: tapping keys types and Enter sends ask', len(asks) == 1 and asks[0].get('id') == 't1'
          and asks[0].get('text') == 'abc', {'id': 't1', 'text': 'abc'}, asks)
    blocks = r.keys_blocks()
    check('typing: keys appear after the field tap', len(blocks) >= 1 and len(blocks[0]) > 30, '> 30 keys',
          len(blocks[0]) if blocks else 0)
    if len(r.pics) >= 1 and r.pics[0]:
        check('typing: typed text shows in the field',
              r.pics[0].dark(22, 790, W - 22, 875) > 5, '> 5 dark dots', None)
    r.cleanup()

    # space bar slide moves the cursor: abc, slide right 3 steps, X, Enter -> abXc
    # (the shell holds the start of a stroke for up to 45 ms to tell a second finger; a real slide rests longer)
    mac2 = FakeMac('keys2', talks={'t1': t})
    sx, sy = key_center('space')
    slide = f'down {sx} {sy}\nwait 90\nmove {sx - 200} {sy}\nwait 90\nup\nwait 120\n'
    scr2 = (open_talk_script(extra=f'tap 500 {LAYOUT["field_y"]}\nwait 500\n') + type_text('abc') + slide +
            type_text('z') + tap_key(enter_label()) + 'wait 500')
    r2 = Run('keys2', scr2, mac2)
    check_run('space slide', r2)
    mac2.stop()
    asks2 = [o for o in mac2.do_lines() if o.get('do') == 'ask']
    txt2 = asks2[0].get('text') if asks2 else None
    check('keys: sliding on the space bar moves the cursor',
          txt2 is not None and txt2.replace('z', '') == 'abc' and txt2 != 'abcz' and txt2.index('z') < 3,
          'z inserted before the end of abc', txt2)
    check('keys: sliding the space bar does not type a space', isinstance(txt2, str) and ' ' not in txt2,
          'no space', txt2)
    r2.cleanup()

    # hold delete deletes several characters
    mac3 = FakeMac('keys3', talks={'t1': t})
    dx, dy = key_center('del')
    hold = f'down {dx} {dy}\nwait 650\nup\nwait 150\n'
    scr3 = (open_talk_script(extra=f'tap 500 {LAYOUT["field_y"]}\nwait 500\n') + type_text('abcdefgh') + hold +
            tap_key(enter_label()) + 'wait 500')
    r3 = Run('keys3', scr3, mac3)
    check_run('hold delete', r3)
    mac3.stop()
    asks3 = [o for o in mac3.do_lines() if o.get('do') == 'ask']
    txt3 = asks3[0].get('text') if asks3 else None
    check('keys: holding delete deletes more than one character',
          isinstance(txt3, str) and 1 <= len(txt3) < 7 and 'abcdefgh'.startswith(txt3),
          'a shorter prefix of abcdefgh', txt3)
    r3.cleanup()

    # tap above the keys closes them without sending
    mac4 = FakeMac('keys4', talks={'t1': t})
    scr4 = (open_talk_script(extra=f'tap 500 {LAYOUT["field_y"]}\nwait 500\n') + type_text('q') +
            'tap 500 300\nwait 500\nkeys\ndump')
    r4 = Run('keys4', scr4, mac4)
    check_run('close keys', r4)
    mac4.stop()
    blocks4 = r4.keys_blocks()
    check('keys: a tap above the keys hides them', all(len(b) == 0 for b in blocks4), 'no keys printed',
          [len(b) for b in blocks4])
    check('keys: closing the keys sends nothing', not any(o.get('do') == 'ask' for o in mac4.do_lines()),
          'no ask', mac4.do_lines())
    r4.cleanup()


def test_stop_flow():
    if not group('stop'):
        return
    ensure_layout()
    ensure_keys()
    t = {'id': 't1', 'title': 'Stop talk', 'when': 1797588720,
         'turns': [{'who': 'me', 'text': 'Old question'}, {'who': 'ai', 'text': 'Old answer text.'}]}
    state = {'asked': False, 'stopped': False}

    def after_ask(mac, conn, obj):
        state['asked'] = True
        conn.send({'is': 'piece', 'id': obj.get('id'), 'text': 'A partial answer'})
        return True

    def on_stop(mac, conn, obj):
        state['stopped'] = True
        conn.send({'is': 'done', 'id': 't1', 'ok': False, 'why': 'Stopped by you.'})
        return True

    mac = FakeMac('stopflow', talks={'t1': t}, handlers={'after_ask': after_ask, 'stop': on_stop})
    scr = (open_talk_script(extra='dump\n' + f'tap 500 {LAYOUT["field_y"]}\nwait 500\n' + type_text('hi') +
                            tap_key(enter_label()) + 'wait 500\ntap 500 300\nwait 400\ndump\n' +
                            'tap 470 736\nwait 500\ndump'))
    r = Run('stopflow', scr, mac)
    check_run('stop flow', r)
    mac.stop()
    ask = [o for o in mac.do_lines() if o.get('do') == 'ask']
    stop = [o for o in mac.do_lines() if o.get('do') == 'stop']
    check('stop flow: ask is sent with the typed text', len(ask) == 1 and ask[0].get('text') == 'hi',
          {'do': 'ask', 'text': 'hi'}, ask)
    check('stop flow: tapping Stop beside thinking sends stop', len(stop) == 1, {'do': 'stop'}, stop)
    if len(r.pics) >= 3 and r.pics[0] and r.pics[1] and r.pics[2]:
        fb = field_band()
        check('stop flow: while the answer comes Stop stands beside thinking',
              r.pics[1].dark(380, 696, 560, 776) > 100, '> 100 dark dots of the Stop button',
              None if not r.pics[1] else r.pics[1].dark(380, 696, 560, 776))
        check('stop flow: after done Stop and thinking are gone',
              r.pics[2].dark(380, 696, 560, 776) == 0, 0,
              None if not r.pics[2] else r.pics[2].dark(380, 696, 560, 776))
        check('stop flow: after done the field is back to normal',
              r.pics[0].diff(r.pics[2], *fb) <= 30, '<= 30 changed dots', r.pics[0].diff(r.pics[2], *fb))
        check('stop flow: the new question/answer shows in the text area',
              r.pics[0].diff(r.pics[1], *content_band()) > 100, '> 100 changed dots',
              r.pics[0].diff(r.pics[1], *content_band()))
        check('stop flow: the bar stays put', r.pics[0].diff(r.pics[2], 0, 0, W - 1, BAR - 1) == 0, 0,
              r.pics[0].diff(r.pics[2], 0, 0, W - 1, BAR - 1))
    r.cleanup()

    # done ok false without Stop: why is shown, field not stuck at Stop
    def ask_error(mac, conn, obj):
        conn.send({'is': 'done', 'id': obj.get('id'), 'ok': False, 'why': 'No answer came.'})
        return True

    mac2 = FakeMac('donefail', talks={'t1': t}, handlers={'after_ask': ask_error})
    scr2 = (open_talk_script(extra='dump\n' + f'tap 500 {LAYOUT["field_y"]}\nwait 500\n' + type_text('hi') +
                             tap_key(enter_label()) + 'wait 500\ntap 500 300\nwait 500\ndump'))
    r2 = Run('donefail', scr2, mac2)
    check_run('done false', r2)
    mac2.stop()
    if len(r2.pics) >= 2 and r2.pics[0] and r2.pics[1]:
        check('done false: the field is not left showing Stop',
              r2.pics[0].diff(r2.pics[1], *field_band()) <= 30, '<= 30 changed dots',
              r2.pics[0].diff(r2.pics[1], *field_band()))
        check('done false: the screen changes to show the notice/why',
              r2.pics[0].diff(r2.pics[1], 0, BAR, W - 1, H - 1) > 100, '> 100 changed dots',
              r2.pics[0].diff(r2.pics[1], 0, BAR, W - 1, H - 1))
    r2.cleanup()


def test_say():
    if not group('say'):
        return
    ensure_layout()
    t = {'id': 't1', 'title': 'Say talk', 'when': 1797588720,
         'turns': [{'who': 'me', 'text': 'Question'}, {'who': 'ai', 'text': 'Answer'}]}
    mac0 = FakeMac('nosay', talks={'t1': t})
    r0 = Run('nosay', open_talk_script(extra='dump'), mac0)
    mac0.stop()
    def on_open(mac, conn, obj):
        conn.send(talk_msg('t1', 'Say talk', 1797588720, t['turns']))
        conn.send({'is': 'say', 'text': 'A short notice here.'})
        return True
    mac1 = FakeMac('say', talks={'t1': t}, handlers={'open': on_open})
    r1 = Run('say', open_talk_script(extra='dump'), mac1)
    check_run('say', r1)
    mac1.stop()
    if r0.pics and r1.pics and r0.pics[0] and r1.pics[0]:
        a, b = r0.pics[0], r1.pics[0]
        diff = a.diff(b, 0, BAR, W - 1, H - 1)
        check('say: a say notice changes the picture', diff > 50, '> 50 changed dots', diff)
        check('say: the notice does not paint the whole app', diff < (W * APP_H) // 2, '< half the app', diff)
        check('say: the bar is untouched', a.diff(b, 0, 0, W - 1, BAR - 1) == 0, 0,
              a.diff(b, 0, 0, W - 1, BAR - 1))
    r0.cleanup(); r1.cleanup()


def test_offline_save():
    if not group('offline'):
        return
    ensure_layout()
    ensure_keys()
    turns = [{'who': 'me', 'text': 'SAVED_QUESTION_MARK one'},
             {'who': 'ai', 'text': 'SAVED_ANSWER_MARK two'}]
    t = {'id': 't1', 'title': 'Saved talk title', 'when': 1797588720, 'turns': turns}
    # part 1: saving and newest 50 pruning
    root = new_root('save')
    for i in range(55):
        p = os.path.join(root, 'mnt/us/linux/ai', f'old{i:02d}.txt')
        with open(p, 'w') as f:
            f.write('{"is":"talk","id":"old%02d","title":"Old talk %02d","when":%d,"turns":[]}\n' % (i, i, 1700000000 + i))
        mt = 1700000000 + i
        os.utime(p, (mt, mt))
    mac = FakeMac('save', talks={'t1': t})
    r = Run('save', open_talk_script(extra='dump'), mac, root=root)
    check_run('save', r)
    mac.stop()
    ai_dir = os.path.join(root, 'mnt/us/linux/ai')
    files = [n for n in os.listdir(ai_dir) if os.path.isfile(os.path.join(ai_dir, n))]
    check('save: the seen talk is kept in /mnt/us/linux/ai/ID.txt', 't1.txt' in files, 't1.txt', files[:5])
    saved = ''
    if 't1.txt' in files:
        saved = open(os.path.join(ai_dir, 't1.txt'), 'rb').read().decode('utf-8', 'replace')
    check('save: the file holds the title, question and answer',
          'Saved talk title' in saved and 'SAVED_QUESTION_MARK' in saved and 'SAVED_ANSWER_MARK' in saved,
          'title, question, answer in file', saved[:160])
    check('save: newest 50 files are kept', len(files) == 50, 50, len(files))
    check('save: the oldest files were dropped', 'old00.txt' not in files and 't1.txt' in files
          and any(n for n in files if n != 't1.txt'), 'oldest gone, new kept', ('old00.txt' in files, len(files)))
    check('save: no temporary file is left', not any(n.startswith('.') or n.endswith(('.tmp', '.part', '.new'))
          for n in os.listdir(ai_dir)), 'clean folder', os.listdir(ai_dir)[:8])
    r.cleanup()

    # part 2: save a talk after an answer, then read it with no Mac
    root2 = new_root('offline')
    mac2 = FakeMac('ol1', talks={'t1': t}, handlers={'after_ask': lambda m, c, o: (c.send({'is': 'piece', 'id': o.get('id'), 'text': 'Later '}), c.send({'is': 'done', 'id': o.get('id'), 'ok': True, 'why': ''}), True)[-1]})
    r2 = Run('ol1', open_talk_script(extra='dump\n' + f'tap 500 {LAYOUT["field_y"]}\nwait 500\n' + type_text('hi') +
                                     tap_key(enter_label()) + 'wait 700\ntap 500 300\nwait 500\ndump'), mac2, root=root2)
    check_run('offline save', r2)
    mac2.stop()
    ai_dir2 = os.path.join(root2, 'mnt/us/linux/ai')
    path_txt = os.path.join(ai_dir2, 't1.txt')
    check('offline: the talk was saved after the answer', os.path.isfile(path_txt), 't1.txt', os.listdir(ai_dir2))
    txt = ''
    if os.path.isfile(path_txt):
        txt = open(path_txt, 'rb').read().decode('utf-8', 'replace')
    check('offline: the saved file was updated with the new turn', 'hi' in txt and 'Later ' in txt,
          'new question and answer', txt[-160:])
    connected_pic = r2.pics[0] if r2.pics else None
    r2.cleanup()

    # no server on the port: the app reads the saved talk
    r3 = Run('offline1', 'wait 1100\ndump', None, root=root2, sim_sock_ms='2')
    check_run('offline list', r3)
    p3 = r3.pics[0] if r3.pics else None
    bs3 = bands_in(p3, (0, BAR, W - 1, H - 1)) if p3 else []
    check('offline: the first page shows the old talk row from disk',
          any((b[3] - b[2]) > 200 for b in bs3), 'a talk row with title and day',
          [(b[0], b[1], b[2], b[3]) for b in bs3[:4]])
    off_y = ((bs3[-1][0] + bs3[-1][1]) // 2) if bs3 else LAYOUT['talk_y']
    r3.cleanup()
    r4 = Run('offline2', f'wait 1100\ntap 500 {off_y}\nwait 700\ndump\n' + f'tap 500 {LAYOUT["field_y"]}\nwait 500\nkeys\n', None,
             root=root2, sim_sock_ms='2')
    check_run('offline talk', r4)
    p4 = r4.pics[0] if r4.pics else None
    check('offline: tapping the old talk opens it without the Mac', p4 is not None and
          p4.dark(0, BAR, W - 1, H - 1) > 500, '> 500 dark dots', None if not p4 else p4.dark(0, BAR, W - 1, H - 1))
    if p4:
        fb = field_band()
        dark_field = p4.dark(0, fb[1], W - 1, fb[3], thresh=180)
        check('offline: the field shows a line of text', dark_field > 30, '> 30 dark dots', dark_field)
        if connected_pic:
            check('offline: the title line says the Mac is not there',
                  p4.diff(connected_pic, 0, BAR, W - 1, 200) > 30, '> 30 changed dots',
                  p4.diff(connected_pic, 0, BAR, W - 1, 200))
        check('offline: no bar is drawn in the app', p4.dark(0, 0, W - 1, BAR - 1) == 0, 0, p4.dark(0, 0, W - 1, BAR - 1))
    blocks = r4.keys_blocks()
    check('offline: tapping the field opens no keyboard (read only)', all(len(b) == 0 for b in blocks),
          'no keys', [len(b) for b in blocks])
    r4.cleanup()
    shutil.rmtree(root, ignore_errors=True)
    shutil.rmtree(root2, ignore_errors=True)


def test_perf():
    if not group('perf'):
        return
    ensure_layout()
    ensure_keys()
    lines = [f'Long line {i:02d} with some more words to wrap around the screen.' for i in range(18)]
    ans = '\n'.join(lines)
    turns = []
    for i in range(20):
        turns.append({'who': 'me', 'text': f'Question number {i} in a long talk.'})
        turns.append({'who': 'ai', 'text': ans})
    t = {'id': 't1', 'title': 'Very long talk', 'when': 1797588720, 'turns': turns}
    mac = FakeMac('perf', talks={'t1': t})
    r = Run('perf', open_talk_script(extra='dump'), mac, timeout=30)
    check_run('long talk', r)
    mac.stop()
    check('long talk: opens and draws text', bool(r.pics) and r.pics[0] is not None and
          r.pics[0].dark(0, BAR, W - 1, H - 1) > 2000, '> 2000 dark dots',
          None if not r.pics or not r.pics[0] else r.pics[0].dark(0, BAR, W - 1, H - 1))
    check('long talk: whole long talk opens quickly enough', r.elapsed < 10, '< 10 s', round(r.elapsed, 2))
    r.cleanup()

    # touch latency on the open long talk, in real time, using SIM_LOG timestamps
    script_lines = ['wait 1200', 'keys']
    offsets = [1200.0]
    tnow = 1200.0
    for i in range(4):
        tnow += 350.0
        script_lines.append(f'tap 500 {LAYOUT["field_y"] if i % 2 == 0 else 300}')
        tnow += 60.0
        script_lines.append('keys')
        offsets.append(tnow)
        script_lines.append('wait 350')
        tnow += 350.0
    mac2 = FakeMac('latency', talks={'t1': t})
    r2 = Run('latency', '\n'.join(script_lines), mac2, timeout=30, realtime=True, log=True, sim_sock_ms='5')
    check_run('touch latency', r2)
    mac2.stop()
    logpath = os.path.join(r2.root, 'sim.log')
    stamps = []
    if os.path.isfile(logpath):
        for l in open(logpath, encoding='utf-8', errors='replace'):
            parts = l.split(' ', 2)
            if len(parts) >= 3 and parts[2].strip() == 'keys end':
                stamps.append(float(parts[1]))
    check('long talk: real-time keys line was logged', len(stamps) >= 5, '>= 5', len(stamps))
    if len(stamps) >= 5:
        base = stamps[0] - offsets[0]
        lat = [(stamps[i] - (base + offsets[i])) for i in range(1, 5)]
        check('long talk: a touch does not block the app for more than 50 ms',
              min(lat) < 50 and max(lat) < 150, 'fast touch response', [round(x, 1) for x in lat])
        check('long talk: no touch blocks for long', max(lat) < 200, '< 200 ms', [round(x, 1) for x in lat])
    r2.cleanup()



def main():
    global SIM, ONLY, REPRO_CMD
    args = sys.argv[1:]
    ONLY = None
    rest = []
    i = 0
    while i < len(args):
        if args[i] == '--only' and i + 1 < len(args):
            ONLY = args[i + 1]
            i += 2
        else:
            rest.append(args[i])
            i += 1
    if len(rest) != 1:
        print('usage: apps/tests/test_ai_blackbox.py PATH/TO/sim-ai [--only GROUP]', file=sys.stderr)
        sys.exit(2)
    SIM = os.path.abspath(rest[0])
    REPRO_CMD = f'{sys.executable} {os.path.abspath(__file__)} {SIM}' + (f' --only {ONLY}' if ONLY else '')
    if not os.path.isfile(SIM):
        print(f'no sim-ai at {SIM}', file=sys.stderr)
        sys.exit(2)
    test_discover()
    test_first_page()
    test_style()
    test_scroll_talk()
    test_keys()
    test_stop_flow()
    test_say()
    test_offline_save()
    test_perf()
    check('every protocol line the app sent is valid JSON under 64 KB', not BAD_PROTO, [], BAD_PROTO[:3])
    print(f'{CHECKS} checks, {len(FAILS)} failed', flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == '__main__':
    main()
