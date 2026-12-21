#!/usr/bin/env python3
"""Tests of apps/share.h against the contract apps/SPEC-share.md section 1.

A small C probe (apps/tests/share_probe.c) includes "share.h" from SHARE_H_DIR
(default: apps/) and runs with SHARE_DIR, SHARE_PORT and SHARE_ROOT set to a
temporary queue folder, a fake Mac port and a temporary root (share.h reads
them from the environment).  The fake Mac listens on 127.0.0.1 and can answer
ok, answer after 2 s, refuse, say nothing, or send rubbish.  Items written into
the fake queue are checked byte for byte.

    python3 apps/tests/test_share_contract.py [name ...]

Names select tests whose title contains the word(s).  Standard library only.
Set SHARE_H_DIR to use another share.h (the stand-in in .tmp/ is only for
showing that these tests work and that faults in it are found).
"""
import atexit
import os
import re
import select
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
APPS = os.path.join(ROOT, 'apps')
PROBE_SRC = os.path.join(HERE, 'share_probe.c')
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import common

ITEM_RE = re.compile(r'^\d{10}-\d{7}-\d{6}\.item$')
ITEM_PARTS = re.compile(r'^(\d{10})-(\d{7})-(\d{6})\.item$')
RESULT_RE = re.compile(r'^rc (-?\d+) ms ([0-9]+(?:\.[0-9]+)?) pid (\d+) toast (.*)$')

CHECKS = 0
FAILS = []


def short(x, n=260):
    s = x if isinstance(x, str) else repr(x)
    return s if len(s) <= n else s[:n] + f'... [{len(s)} chars]'


def check(name, ok, expected=None, got=None):
    global CHECKS
    CHECKS += 1
    if not ok:
        msg = name if expected is None and got is None else \
            f'{name}: expected {short(expected)}; got {short(got)}'
        FAILS.append(msg)
        print('FAIL ' + msg, flush=True)
    return bool(ok)


# ---- fake Mac on 127.0.0.1 --------------------------------------------------------------------------------------

class FakeMac:
    """One listening port, switched between kinds of behaviour for each test."""

    def __init__(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(('127.0.0.1', 0))
        self.port = s.getsockname()[1]
        self._configure(s)
        self.sock = s
        self.mode = 'ok'
        self.requests = []
        self.lock = threading.Lock()
        self.running = True
        self.paused = False
        self.thread = threading.Thread(target=self._accept_loop, daemon=True)
        self.thread.start()

    def _configure(self, s):
        s.listen(64)
        s.settimeout(0.2)

    def _listen(self, port):
        last = None
        for _ in range(100):
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                s.bind(('127.0.0.1', port))
                self._configure(s)
                return s
            except OSError as e:
                last = e
                s.close()
                time.sleep(0.02)
        raise OSError(f'cannot listen on 127.0.0.1:{port}: {last}')

    def _accept_loop(self):
        while self.running:
            try:
                conn, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            if not self.running:
                try:
                    conn.close()
                except OSError:
                    pass
                break
            mode = self.mode
            threading.Thread(target=self._handle, args=(conn, mode), daemon=True).start()

    def _read_go(self, conn):
        conn.settimeout(0.5)
        data = b''
        while b'\n' not in data and len(data) < 64:
            try:
                chunk = conn.recv(64)
            except (socket.timeout, OSError):
                break
            if not chunk:
                break
            data += chunk
        with self.lock:
            self.requests.append(data)
        return data

    def _handle(self, conn, mode):
        self._read_go(conn)
        if mode == 'ok':
            try:
                conn.sendall(b'ok\n')
            except OSError:
                pass
            conn.close()
        elif mode == 'slow':
            end = time.monotonic() + 2.0
            while time.monotonic() < end:
                left = end - time.monotonic()
                try:
                    rd, _, _ = select.select([conn], [], [], min(0.05, max(0.0, left)))
                except (OSError, ValueError):
                    conn.close()
                    return
                if rd:
                    try:
                        more = conn.recv(64)
                    except OSError:
                        more = b''
                    if not more:  # the client gave up
                        conn.close()
                        return
            try:
                conn.sendall(b'ok\n')
            except OSError:
                pass
            conn.close()
        elif mode == 'silent':
            try:
                while conn.recv(64):
                    pass
            except OSError:
                pass
            conn.close()
        elif mode == 'rubbish':
            try:
                conn.sendall(b'not-ok\n')
            except OSError:
                pass
            conn.close()
        else:
            conn.close()

    def clear(self):
        with self.lock:
            self.requests = []

    def wait_requests(self, n, timeout=1.0):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            with self.lock:
                if len(self.requests) >= n:
                    break
            time.sleep(0.005)
        with self.lock:
            return list(self.requests)

    def pause(self):
        if self.paused:
            return
        self.paused = True
        self.running = False
        try:
            self.sock.close()
        except OSError:
            pass
        self.thread.join(timeout=1.0)

    def resume(self):
        if not self.paused:
            return
        self.sock = self._listen(self.port)
        self.paused = False
        self.running = True
        self.thread = threading.Thread(target=self._accept_loop, daemon=True)
        self.thread.start()

    def ensure_up(self):
        if self.paused:
            self.resume()

    def close(self):
        self.running = False
        try:
            self.sock.close()
        except OSError:
            pass
        if self.thread is not None:
            self.thread.join(timeout=1.0)
        self.paused = True


# ---- the probe ---------------------------------------------------------------------------------------------------

PROBE_ENV = dict(os.environ, ASAN_OPTIONS='detect_leaks=0', UBSAN_OPTIONS='print_stacktrace=0')


def build_probe(work, inc_dir, queue_dir, port, root):
    exe = os.path.join(work, 'share-probe')
    if not os.path.isfile(os.path.join(inc_dir, 'share.h')):
        sys.exit(f'share.h not found in {inc_dir} (set SHARE_H_DIR to the folder holding share.h)')

    cmd = ['cc', '-std=gnu11', '-O1', '-g', '-fsanitize=address,undefined',
           '-fno-omit-frame-pointer', '-Wall', '-Wextra',
           '-I', inc_dir,
           PROBE_SRC, '-o', exe]
    PROBE_ENV.update(SHARE_DIR=queue_dir, SHARE_PORT=str(port), SHARE_ROOT=root)
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        sys.exit('cannot compile share_probe.c against ' + inc_dir + '/share.h:\n' + p.stderr[-4000:])
    return exe


def bval(x):
    return x if isinstance(x, bytes) else str(x).encode('utf-8')


def make_payload(specs):
    out = bytearray()
    for s in specs:
        if s[0] == 'text':
            _, app, title, frm, text = s
            fields = ['text', app, title, frm, text]
        elif s[0] == 'file':
            _, app, path, title, frm = s
            fields = ['file', app, path, title, frm]
        else:
            raise ValueError(s)
        for f in fields:
            b = bval(f)
            out += struct.pack('>I', len(b)) + b
    return bytes(out)


def spec_text(app, title, frm, text):
    return ('text', app, title, frm, text)


def spec_file(app, path, title, frm):
    return ('file', app, path, title, frm)


def check_probe_proc(p, n, label):
    err = p.stderr.decode('utf-8', 'replace')
    check(f'{label}: probe exit code', p.returncode == 0, 0,
          f'{p.returncode} {short(err.strip()[-300:], 340)}')
    bad = [k for k in ('AddressSanitizer', 'UndefinedBehaviorSanitizer',
                       'LeakSanitizer', 'runtime error:') if k in err]
    check(f'{label}: no sanitizer error', not bad, 'clean stderr', short(err.strip()[:300]))
    lines = [l.strip() for l in p.stdout.decode('utf-8', 'replace').splitlines() if l.strip()]
    results, bad_lines = [], []
    for i in range(n):
        m = RESULT_RE.match(lines[i]) if i < len(lines) else None
        if m:
            results.append({'rc': int(m.group(1)), 'ms': float(m.group(2)),
                            'pid': int(m.group(3)), 'toast': m.group(4)})
        else:
            if i < len(lines):
                bad_lines.append(lines[i])
            results.append({'rc': None, 'ms': float('inf'), 'pid': -1, 'toast': None})
    check(f'{label}: one result per call', len(lines) == n and not bad_lines, n,
          f'{len(lines)} lines, bad {bad_lines[:2]}')
    max_ms = max(r['ms'] for r in results) if results else float('inf')
    check(f'{label}: every call under 400 ms', max_ms <= 400.0, '<= 400 ms',
          f'max {max_ms:.1f} ms')
    return results


def run_calls(probe, specs, label, timeout=10.0):
    payload = make_payload(specs)
    try:
        p = subprocess.run([probe], input=payload, capture_output=True, timeout=timeout, env=PROBE_ENV)
    except subprocess.TimeoutExpired:
        check(f'{label}: probe returned within {timeout:g} s', False, f'<= {timeout:g} s', 'timeout')
        return [{'rc': None, 'ms': float('inf'), 'pid': -1, 'toast': None} for _ in specs]
    return check_probe_proc(p, len(specs), label)


# ---- the fake queue ----------------------------------------------------------------------------------------------

def clear_queue(q):
    if not os.path.isdir(q):
        if os.path.lexists(q):
            os.unlink(q)
        os.mkdir(q)
    os.chmod(q, 0o755)
    for n in os.listdir(q):
        p = os.path.join(q, n)
        if os.path.isdir(p) and not os.path.islink(p):
            shutil.rmtree(p)
        else:
            os.unlink(p)


def item_names(q):
    try:
        return sorted(n for n in os.listdir(q) if n.endswith('.item'))
    except OSError:
        return []


def queue_check(q, label, count=None):
    try:
        names = os.listdir(q)
    except OSError as e:
        check(f'{label}: queue folder is readable', False, 'readable folder', str(e))
        return
    parts = sorted(n for n in names if '.part' in n)
    check(f'{label}: no .part left behind', not parts, 'no .part files', parts[:6])
    stray = sorted(n for n in names if not ITEM_RE.match(n))
    check(f'{label}: only SECONDS-PID-N.item files in queue', not stray, 'item names only', stray[:6])
    if count is not None:
        n = len([x for x in names if x.endswith('.item')])
        check(f'{label}: queue holds {count} item(s)', n == count, count, n)


def read_item(q, name):
    with open(os.path.join(q, name), 'rb') as f:
        return f.read()


def body_of(data):
    if b'\n\n' not in data:
        return None
    return data.split(b'\n\n', 1)[1]


# ---- the tests ---------------------------------------------------------------------------------------------------

def test_item_form(ctx):
    q, probe, mac = ctx['q'], ctx['probe'], ctx['mac']
    clear_queue(q)
    mac.clear()

    text = 'First line\nSecond line — ünïcode'
    r = run_calls(probe, [spec_text('Books', 'A Title', 'Books p. 1', text)], label='form text')
    check('form text: rc 0 when Mac says ok', r[0]['rc'] == 0, 0, r[0]['rc'])
    check('form text: toast is Copied', r[0]['toast'] == 'Copied', 'Copied', r[0]['toast'])
    check('form text: Mac received go\\n', mac.wait_requests(1) == [b'go\n'], [b'go\n'], mac.requests)
    queue_check(q, 'form text', 1)
    names = item_names(q)
    if len(names) == 1:
        data = read_item(q, names[0])
        expected = ('kind text\napp Books\ntitle A Title\nfrom Books p. 1\n\n' + text).encode('utf-8')
        check('form text: exact bytes (lines, empty line, text)', data == expected, expected, data)
        m = ITEM_PARTS.match(names[0])
        check('form text: name is SECONDS-PID-N.item', bool(m), 'SECONDS-PID-N.item', names[0])
        if m:
            check('form text: seconds is now', abs(int(m.group(1)) - time.time()) <= 120,
                  'near now', m.group(1))
            check('form text: PID is the writer', int(m.group(2)) == r[0]['pid'],
                  r[0]['pid'], m.group(2))

    clear_queue(q)
    mac.clear()
    r = run_calls(probe, [spec_text('Notes', 'Why is the sky blue?', '', 'A question?\nTwo lines')],
                  label='form notes')
    check('form notes: rc 0 when Mac says ok', r[0]['rc'] == 0, 0, r[0]['rc'])
    queue_check(q, 'form notes', 1)
    names = item_names(q)
    if len(names) == 1:
        data = read_item(q, names[0])
        expected = b'kind text\napp Notes\ntitle Why is the sky blue?\nfrom \n\nA question?\nTwo lines'
        check('form notes: kind text and empty from line', data == expected, expected, data)

    clear_queue(q)
    mac.clear()
    docdir = os.path.join(ctx['root'], 'documents')
    os.makedirs(docdir, exist_ok=True)
    path = os.path.join(docdir, 'My Book.epub')
    with open(path, 'wb') as f:
        f.write(b'epub')
    r = run_calls(probe, [spec_file('Files', path, 'My Book', 'Files')], label='form file')
    check('form file: rc 0 when Mac says ok', r[0]['rc'] == 0, 0, r[0]['rc'])
    queue_check(q, 'form file', 1)
    names = item_names(q)
    if len(names) == 1:
        data = read_item(q, names[0])
        expected = f'kind file\napp Files\ntitle My Book\nfrom Files\npath {path}\n\n'.encode('utf-8')
        check('form file: exact bytes with app and path lines and empty text', data == expected,
              expected, data)


def test_names_order(ctx):
    q, probe, mac = ctx['q'], ctx['probe'], ctx['mac']
    n = 15
    specs = [spec_text('Names', f'Title {i}', 'Names', f'item {i}') for i in range(n)]
    results, names = [], []
    for attempt in range(4):
        clear_queue(q)
        mac.clear()
        mac.mode = 'ok'
        results = run_calls(probe, specs, label='names' if attempt == 0 else f'names retry {attempt + 1}')
        names = item_names(q)
        good = (len(results) == n and all(r['rc'] == 0 for r in results)
                and len(names) == n and all(ITEM_RE.match(x) for x in names))
        if not good:
            break
        if len({x.split('-')[0] for x in names}) == 1:
            break
    check('names: all calls return 0', all(r['rc'] == 0 for r in results), '0',
          [r['rc'] for r in results[:5]])
    queue_check(q, 'names', n)
    check('names: names are distinct', len(set(names)) == len(names), len(names), len(set(names)))
    pids = {r['pid'] for r in results}
    check('names: all items name the writer PID',
          len(names) == n and {int(x.split('-')[1]) for x in names} == pids, list(pids),
          sorted({int(x.split('-')[1]) for x in names}))
    by_body = {}
    for name in names:
        body = body_of(read_item(q, name))
        by_body[body] = name
    expected_bodies = {f'item {i}'.encode('utf-8'): i for i in range(n)}
    ordered = []
    for name in sorted(names):
        body = body_of(read_item(q, name))
        if body in expected_bodies:
            ordered.append(expected_bodies[body])
    check('names: sorting file names gives the order of making', ordered == list(range(n)),
          list(range(n)), ordered)
    check('names: every item content is present once', len(by_body) == n,
          n, len(by_body))


def test_part_never_left(ctx):
    q, probe, mac = ctx['q'], ctx['probe'], ctx['mac']
    clear_queue(q)
    mac.mode = 'ok'
    r = run_calls(probe, [spec_text('Tests', 'Part', 'Tests', 'body')], label='part success')
    check('part: successful call returns 0', r[0]['rc'] == 0, 0, r[0]['rc'])
    queue_check(q, 'part success', 1)
    # A failed write must not leave a .part either: a path with no queue folder
    # is not changed here, instead make the folder unwritable and check.
    clear_queue(q)
    os.chmod(q, 0o555)
    try:
        r = run_calls(probe, [spec_text('Tests', 'Part', 'Tests', 'body')], label='part unwritable')
        check('part: failed write returns -1', r[0]['rc'] == -1, -1, r[0]['rc'])
        check('part: failed write toast is Could not be saved',
              r[0]['toast'] == 'Could not be saved', 'Could not be saved', r[0]['toast'])
        queue_check(q, 'part unwritable', 0)
    finally:
        os.chmod(q, 0o755)


def test_queue_full(ctx):
    q, probe, mac = ctx['q'], ctx['probe'], ctx['mac']
    clear_queue(q)
    mac.mode = 'ok'
    specs = [spec_text('Tests', f'Full {i}', 'Tests', f'item {i}') for i in range(201)]
    results = run_calls(probe, specs, label='full', timeout=30.0)
    bad = [(i + 1, results[i]['rc']) for i in range(200) if results[i]['rc'] != 0]
    check('full: first 200 items return 0', not bad, 'all 0', bad[:6])
    check('full: item 201 returns -1', results[200]['rc'] == -1, -1, results[200]['rc'])
    check('full: item 201 toast is queue full',
          results[200]['toast'] == 'The queue to the Mac is full',
          'The queue to the Mac is full', results[200]['toast'])
    names = item_names(q)
    queue_check(q, 'full', 200)
    check('full: 200 item files after the full answer', len(names) == 200, 200, len(names))
    bodies = {body_of(read_item(q, x)) for x in names}
    expected = {f'item {i}'.encode('utf-8') for i in range(200)}
    check('full: items 0..199 intact, item 200 not written', bodies == expected,
          '200 distinct bodies', f'{len(bodies)} bodies, item 200 present={b"item 200" in bodies}')
    if names:
        os.remove(os.path.join(q, names[0]))
    r = run_calls(probe, [spec_text('Tests', 'After', 'Tests', 'item 200')], label='full after remove')
    check('full: a new item fits after the Mac removes one', r[0]['rc'] == 0, 0, r[0]['rc'])
    queue_check(q, 'full after remove', 200)


def test_64k(ctx):
    q, probe, mac = ctx['q'], ctx['probe'], ctx['mac']
    mac.mode = 'ok'

    def body_for(label, text):
        clear_queue(q)
        r = run_calls(probe, [spec_text('Tests', label, 'Tests', text)], label=f'64k {label}')
        check(f'64k {label}: rc 0', r[0]['rc'] == 0, 0, r[0]['rc'])
        queue_check(q, f'64k {label}', 1)
        names = item_names(q)
        return read_item(q, names[0]) if len(names) == 1 else None

    def refused_for(label, text):
        clear_queue(q)
        r = run_calls(probe, [spec_text('Tests', label, 'Tests', text)], label=f'64k {label}')
        check(f'64k {label}: refused with -1', r[0]['rc'] == -1, -1, r[0]['rc'])
        check(f'64k {label}: toast says Too long to send',
              r[0]['toast'] == 'Too long to send', 'Too long to send', r[0]['toast'])
        entries = os.listdir(q) if os.path.isdir(q) else None
        check(f'64k {label}: nothing written', entries == [], 'empty queue', entries)
        queue_check(q, f'64k {label}', 0)

    exact = b'a' * 65536
    data = body_for('exact', exact)
    check('64k exact: 64 KB kept whole', data is not None and body_of(data) == exact,
          f'{len(exact)} a bytes', None if data is None else f'{len(body_of(data) or b"")} bytes')

    refused_for('ascii-over', b'a' * 65537)
    refused_for('ascii-long', b'a' * 70000)

    euro = '€'.encode('utf-8')
    data = body_for('three-byte-under', euro * 21845)
    body = body_of(data) if data is not None else None
    check('64k three-byte under: whole letter at 65535 bytes kept',
          body == euro * 21845 and len(body) == 65535, 65535,
          None if body is None else (len(body), short(body[-6:])))
    if body is not None:
        try:
            body.decode('utf-8')
            valid = True
        except UnicodeDecodeError:
            valid = False
        check('64k three-byte under: stored text is valid UTF-8', valid, 'valid UTF-8',
              short(body[-12:]))
    refused_for('three-byte-over', euro * 21846)

    face = '😀'.encode('utf-8')
    data = body_for('four-byte-exact', face * 16384)
    body = body_of(data) if data is not None else None
    check('64k four-byte exact: 64 KB on whole letters kept',
          body == face * 16384 and len(body) == 65536, 65536,
          None if body is None else (len(body), short(body[-8:])))
    refused_for('four-byte-over', face * 16385)


def test_broken_utf8(ctx):
    q, probe, mac = ctx['q'], ctx['probe'], ctx['mac']
    mac.mode = 'ok'

    def one(label, spec):
        clear_queue(q)
        r = run_calls(probe, [spec], label=f'utf8 {label}')
        rc = r[0]['rc']
        names = item_names(q)
        if rc == -1:
            entries = os.listdir(q) if os.path.isdir(q) else None
            check(f'utf8 {label}: refused and nothing written', entries == [], 'empty queue', entries)
        else:
            check(f'utf8 {label}: accepted answer is 0 or 1', rc in (0, 1), '0 or 1, or -1', rc)
            check(f'utf8 {label}: one item written', len(names) == 1, 1, len(names))
            if len(names) == 1:
                data = read_item(q, names[0])
                try:
                    data.decode('utf-8')
                    ok, detail = True, 'strict UTF-8'
                except UnicodeDecodeError as e:
                    ok, detail = False, str(e)
                check(f'utf8 {label}: item is valid UTF-8', ok, 'strict UTF-8', detail)
                check(f'utf8 {label}: raw bad bytes not kept',
                      b'\xff' not in data and b'\xfe' not in data, 'no 0xff/0xfe bytes', short(data))
        queue_check(q, f'utf8 {label}')

    one('text', spec_text('Tests', 'Broken', 'Tests', b'good \xff\xfe bad \x80 end'))
    one('title-from', spec_text('Tests', b'Bad \xff title', b'Bad \xfe from', b'fine'))
    docdir = os.path.join(ctx['root'], 'documents')
    os.makedirs(docdir, exist_ok=True)
    bad_path = os.fsencode(docdir) + b'/\xff.txt'
    try:
        with open(bad_path, 'wb') as f:
            f.write(b'x')
    except OSError:
        pass
    one('file-path', spec_file('Files', bad_path, 'Bad', 'Files'))


def test_headers(ctx):
    q, probe, mac = ctx['q'], ctx['probe'], ctx['mac']
    mac.mode = 'ok'

    clear_queue(q)
    app = 'Books\r\napp'
    title = 'First line\nSecond line\rThird\r\nEnd'
    frm = 'Books\r\npage 4'
    text = 'Body line 1\nBody line 2\r\nEnd'
    r = run_calls(probe, [spec_text(app, title, frm, text)], label='headers line breaks')
    check('headers line breaks: rc 0', r[0]['rc'] == 0, 0, r[0]['rc'])
    queue_check(q, 'headers line breaks', 1)
    names = item_names(q)
    if len(names) == 1:
        data = read_item(q, names[0])
        if b'\n\n' not in data:
            check('headers line breaks: empty line before text', False, '\\n\\n present', short(data))
        else:
            head, body = data.split(b'\n\n', 1)
            lines = head.split(b'\n')
            check('headers line breaks: four header lines only', len(lines) == 4, 4,
                  [short(x, 80) for x in lines])
            if len(lines) >= 1:
                check('headers line breaks: kind line', lines[0] == b'kind text', b'kind text',
                      short(lines[0]))
            if len(lines) >= 2:
                check('headers line breaks: app stays one line',
                      lines[1].startswith(b'app ') and b'\r' not in lines[1],
                      'app ... without CR/LF', short(lines[1]))
            if len(lines) >= 3:
                check('headers line breaks: title stays one line',
                      lines[2].startswith(b'title ') and b'\r' not in lines[2],
                      'title ... without CR/LF', short(lines[2]))
            if len(lines) >= 4:
                check('headers line breaks: from stays one line',
                      lines[3].startswith(b'from ') and b'\r' not in lines[3],
                      'from ... without CR/LF', short(lines[3]))
            check('headers line breaks: text after empty line kept exactly',
                  body == text.encode('utf-8'), text, short(body))

    clear_queue(q)
    long_title = 'T' * 10000
    long_from = 'F' * 10000
    r = run_calls(probe, [spec_text('Tests', long_title, long_from, 'short text')],
                  label='headers 10000 letters')
    check('headers 10000 letters: rc 0', r[0]['rc'] == 0, 0, r[0]['rc'])
    queue_check(q, 'headers 10000 letters', 1)
    names = item_names(q)
    if len(names) == 1:
        data = read_item(q, names[0])
        expected = (b'kind text\napp Tests\ntitle ' + b'T' * 10000 + b'\nfrom ' + b'F' * 10000 +
                    b'\n\nshort text')
        check('headers 10000 letters: title and from kept whole', data == expected,
              f'{len(expected)} bytes', f'{len(data)} bytes, {short(data[:90], 100)}')


def test_path_outside(ctx):
    q, probe, mac = ctx['q'], ctx['probe'], ctx['mac']
    root = ctx['root']
    docs = os.path.join(root, 'documents')
    os.makedirs(docs, exist_ok=True)
    work = ctx['work']
    mnt = os.path.join(work, 'mnt')
    usx = os.path.join(mnt, 'usx')
    os.makedirs(usx, exist_ok=True)
    outside = os.path.join(work, 'outside.txt')
    sibling = os.path.join(usx, 'a.txt')
    inside = os.path.join(docs, 'a.txt')
    dotdot_out = os.path.join(mnt, 'outside.txt')
    for p in (outside, sibling, inside, dotdot_out):
        with open(p, 'wb') as f:
            f.write(b'x')
    line_nl = os.path.join(docs, 'line\nbreak.txt')
    line_cr = os.path.join(docs, 'carriage\rreturn.txt')
    for p in (line_nl, line_cr):
        with open(p, 'wb') as f:
            f.write(b'x')
    bad_paths = [
        outside,                              # outside SHARE_ROOT
        os.path.join(usx, 'a.txt'),           # sibling whose name starts like root
        'relative.txt',                       # not absolute
        '/etc/passwd',                        # outside root
        os.path.join(root, '..', 'outside.txt'),             # .. leading out
        os.path.join(root, 'documents', '..', 'documents', 'a.txt'),  # .. that stays in
        os.path.join(root, '..'),             # ends with /..
        line_nl,                              # line break in path
        line_cr,                              # carriage return in path
    ]
    mac.mode = 'ok'
    for p in bad_paths:
        clear_queue(q)
        r = run_calls(probe, [spec_file('Files', p, 'Title', 'Files')], label=f'path {p!r}')
        check(f'path refused {p!r}: returns -1', r[0]['rc'] == -1, -1, r[0]['rc'])
        check(f'path refused {p!r}: toast is Could not be saved',
              r[0]['toast'] == 'Could not be saved', 'Could not be saved', r[0]['toast'])
        entries = os.listdir(q) if os.path.isdir(q) else None
        check(f'path refused {p!r}: nothing written', entries == [], 'empty queue', entries)
        queue_check(q, f'path {p!r}', 0)


def test_file_name_letters(ctx):
    q, probe, mac = ctx['q'], ctx['probe'], ctx['mac']
    docs = os.path.join(ctx['root'], 'documents')
    os.makedirs(docs, exist_ok=True)
    name = 'Café 日本語 Привет Ελληνικά العربية हिन्दी 한국어 😀.txt'
    path = os.path.join(docs, name)
    with open(path, 'wb') as f:
        f.write(b'letters')
    clear_queue(q)
    mac.mode = 'ok'
    mac.clear()
    title = 'Café 日本語'
    r = run_calls(probe, [spec_file('Files', path, title, 'Files')], label='file name letters')
    check('file name letters: rc 0', r[0]['rc'] == 0, 0, r[0]['rc'])
    queue_check(q, 'file name letters', 1)
    names = item_names(q)
    if len(names) == 1:
        data = read_item(q, names[0])
        expected = (f'kind file\napp Files\ntitle {title}\nfrom Files\npath {path}\n\n').encode('utf-8')
        check('file name letters: exact UTF-8 path and title kept', data == expected, expected, data)
        try:
            data.decode('utf-8')
            valid = True
        except UnicodeDecodeError:
            valid = False
        check('file name letters: item is valid UTF-8', valid, 'valid UTF-8', short(data))


def test_concurrent(ctx):
    q, probe, mac = ctx['q'], ctx['probe'], ctx['mac']
    clear_queue(q)
    mac.clear()
    mac.mode = 'ok'
    n = 20
    # Two apps share at the same moment, each from its own process.
    specs_a = [spec_text('Books', f'A {i}', 'Books', f'writer A item {i}') for i in range(n)]
    specs_b = [spec_text('Notes', f'B {i}', 'Notes', f'writer B item {i}') for i in range(n)]
    payloads = [make_payload(specs_a), make_payload(specs_b)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        futs = [pool.submit(subprocess.run, [probe], input=pl, capture_output=True,
                            timeout=20, env=PROBE_ENV) for pl in payloads]
        procs = []
        for label, fut in zip(('concurrent Books', 'concurrent Notes'), futs):
            try:
                procs.append(fut.result())
            except subprocess.TimeoutExpired:
                check(f'{label}: probe returned within 20 s', False, '<= 20 s', 'timeout')
                procs.append(None)
    sizes = [n, n]
    all_results = []
    for label, p, size in zip(('concurrent Books', 'concurrent Notes'), procs, sizes):
        if p is None:
            all_results.append([{'rc': None, 'ms': float('inf'), 'pid': -1, 'toast': None}
                                for _ in range(size)])
        else:
            all_results.append(check_probe_proc(p, size, label))
    res_a, res_b = all_results
    check('concurrent: Books all return 0', all(r['rc'] == 0 for r in res_a), 0,
          [r['rc'] for r in res_a[:5]])
    check('concurrent: Notes all return 0', all(r['rc'] == 0 for r in res_b), 0,
          [r['rc'] for r in res_b[:5]])
    queue_check(q, 'concurrent', 2 * n)
    names = item_names(q)
    check('concurrent: 40 distinct item files', len(names) == 40 and len(set(names)) == 40,
          40, (len(names), len(set(names))))
    queue_check(q, 'concurrent names', 2 * n)
    dir_pids = {int(x.split('-')[1]) for x in names if ITEM_RE.match(x)}
    want_pids = {res_a[0]['pid'], res_b[0]['pid']}
    check('concurrent: both writer PIDs appear in names', dir_pids == want_pids,
          sorted(want_pids), sorted(dir_pids))
    body_key, bodies = {}, []
    ok_parse = True
    app_by_body = {}
    for name in names:
        data = read_item(q, name)
        body = body_of(data)
        if body is None or b'\n\n' not in data:
            ok_parse = False
        else:
            head = data.split(b'\n\n', 1)[0]
            lines = head.split(b'\n')
            app_line = next((l[4:] for l in lines if l.startswith(b'app ')), None)
            app_by_body[body] = app_line
        bodies.append(body)
        body_key[body] = name
    expected_a = {f'writer A item {i}'.encode('utf-8'): ('A', i) for i in range(n)}
    expected_b = {f'writer B item {i}'.encode('utf-8'): ('B', i) for i in range(n)}
    expected = {**expected_a, **expected_b}
    check('concurrent: all 40 items complete and unique', ok_parse and set(bodies) == set(expected),
          '40 complete item bodies', f'{len(set(bodies))} distinct bodies')
    check('concurrent: each item names its app',
          all(app_by_body.get(b) == (b'Books' if b in expected_a else b'Notes')
              for b in expected),
          'Books for A, Notes for B', short(app_by_body, 200))
    seq_a, seq_b = [], []
    for name in sorted(names):
        body = body_of(read_item(q, name))
        if body in expected_a:
            seq_a.append(expected_a[body][1])
        if body in expected_b:
            seq_b.append(expected_b[body][1])
    check('concurrent: Books items sort in making order', seq_a == list(range(n)),
          list(range(n)), seq_a)
    check('concurrent: Notes items sort in making order', seq_b == list(range(n)),
          list(range(n)), seq_b)


def test_no_space(ctx):
    q, probe, mac = ctx['q'], ctx['probe'], ctx['mac']
    clear_queue(q)
    mac.mode = 'ok'
    os.chmod(q, 0o555)
    can_write = False
    try:
        with open(os.path.join(q, '.probe-write'), 'wb') as f:
            f.write(b'x')
        can_write = True
    except OSError:
        pass
    if can_write:
        try:
            os.unlink(os.path.join(q, '.probe-write'))
        except OSError:
            pass
        os.chmod(q, 0o755)
        backup = q + '.backup'
        os.rename(q, backup)

        def undo():
            if os.path.isfile(q):
                os.unlink(q)
            os.rename(backup, q)
        with open(q, 'wb'):
            pass  # a file where the folder should be: fails even for root
    else:
        def undo():
            os.chmod(q, 0o755)
    try:
        r = run_calls(probe, [spec_text('Tests', 'No Space', 'Tests', 'hello')], label='nospace')
        check('nospace: unwritable folder returns -1', r[0]['rc'] == -1, -1, r[0]['rc'])
        if os.path.isdir(q):
            entries = os.listdir(q)
            check('nospace: nothing left in the unwritable folder', entries == [], [], entries)
            check('nospace: no .part left behind', not any('.part' in n for n in entries),
                  'no .part', entries)
    finally:
        undo()
    check('nospace: queue folder usable again', os.path.isdir(q), 'folder', q)


def test_mac_answers(ctx):
    q, probe, mac = ctx['q'], ctx['probe'], ctx['mac']

    def one(label, mode, expected, pause=False, text='case'):
        clear_queue(q)
        mac.mode = mode
        mac.clear()
        if pause:
            mac.pause()
        try:
            r = run_calls(probe, [spec_text('Books', 'Mac Test', 'Tests', text)],
                          label=f'mac {label}', timeout=1.5)
        finally:
            if pause:
                mac.resume()
        check(f'mac {label}: answer is {expected}', r[0]['rc'] == expected, expected, r[0]['rc'])
        want_toast = 'Copied' if expected == 0 else 'Waits for the Mac'
        check(f'mac {label}: toast is {want_toast}', r[0]['toast'] == want_toast,
              want_toast, r[0]['toast'])
        queue_check(q, f'mac {label}', 1)
        if not pause:
            reqs = mac.wait_requests(1)
            check(f'mac {label}: sent exactly go\\n', reqs == [b'go\n'], [b'go\n'], reqs)
        return r[0]

    mac.ensure_up()
    one('ok', 'ok', 0)
    # Slow: the helper's run_calls already checks the call stayed under 400 ms;
    # timeout 1.5 s keeps a call that wrongly waits 2 s from hanging the suite.
    one('after 2 s', 'slow', 1)
    one('refuses', 'refused', 1, pause=True)
    one('silent', 'silent', 1)
    one('rubbish', 'rubbish', 1)


TESTS = [
    ('item form', test_item_form),
    ('names order', test_names_order),
    ('part left', test_part_never_left),
    ('queue full', test_queue_full),
    ('64k limit', test_64k),
    ('broken utf8', test_broken_utf8),
    ('headers', test_headers),
    ('path outside', test_path_outside),
    ('file name letters', test_file_name_letters),
    ('concurrent', test_concurrent),
    ('no space', test_no_space),
    ('mac answers', test_mac_answers),
]


def main():
    wanted = [a.lower() for a in sys.argv[1:]]
    work = common.work_dir('share')
    root = os.path.join(work, 'mnt', 'us')
    queue = os.path.join(root, 'to-mac')
    os.makedirs(queue, exist_ok=True)
    inc_dir = os.path.abspath(os.environ.get('SHARE_H_DIR') or APPS)
    mac = FakeMac()
    try:
        probe = build_probe(work, inc_dir, queue, mac.port, root + os.sep)
        ctx = {'work': work, 'root': root, 'q': queue, 'probe': probe, 'mac': mac}
        for title, fn in TESTS:
            if wanted and not any(w in title for w in wanted) and \
                    not any(w in fn.__name__ for w in wanted):
                continue
            clear_queue(queue)
            mac.ensure_up()
            mac.mode = 'ok'
            mac.clear()
            fn(ctx)
    finally:
        mac.close()
        try:
            os.chmod(queue, 0o755)
        except OSError:
            pass
    print(f'{CHECKS} checks, {len(FAILS)} failed', flush=True)
    if FAILS:
        common.keep_work(work)
        print(f'work folder kept: {work}', flush=True)
        sys.exit(1)


if __name__ == '__main__':
    main()
