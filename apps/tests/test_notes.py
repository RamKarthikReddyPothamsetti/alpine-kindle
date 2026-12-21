#!/usr/bin/env python3
"""Tests for Notes (apps/SPEC-1B.md sections 0 and 2, apps/SPEC-keys.md, apps/SPEC-space.md), written from the contract
before the patch was read. First rule: no note is ever lost or cut.

    python3 apps/tests/test_notes.py              all tests
    python3 apps/tests/test_notes.py s e2         only the tests whose name starts with one of these words (s = saving, e = editor)

Needs `./build.sh simapp notes` (out/sim-notes and build/simapp-notes). A second stand-in is built from the same copy without
the sanitizers, with a small library in front of the file calls (STOP below): it ends the process at the n-th file call in the
notes folder, or makes the disk full. Prints each failed check, then "N checks, M failed". Exit: 0 passed, 1 failed, 2 not built.
"""
import itertools
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import common
from common import SIM_DIR, W, H, APPS, ROOT

APP = os.path.join(SIM_DIR, 'sim-notes')
WORK = common.work_dir('notes')
SHELL = common.shell_copy(WORK, 'shell')
STOPAPP, STOPLIB = os.path.join(WORK, 'sim-notes-plain'), os.path.join(WORK, 'stop.dylib')
MAXTEXT = 16384          # Inkwell's notes.c; the longest text it holds is one byte less
CHECKS, FAILS = 0, []
SERIAL = itertools.count()

STOP = r'''
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/param.h>
/* STOP_AT=n STOP_HOW=kill|half|term: at the n-th call. STOP_FULL=file: while it exists, writes fail half way with ENOSPC. STOP_LOG=file
   STOP_READ=1: a.txt gives a read error after 4096 bytes */
static int count; static char mine[256];
static int ours(const char *p) { return p && strstr(p, "mnt/us/notes"); }
static int due(const char *what, const char *p) {
    const char *l = getenv("STOP_LOG"), *a = getenv("STOP_AT"), *h = getenv("STOP_HOW");
    count++;
    if (l) { int f = open(l, O_WRONLY | O_CREAT | O_APPEND, 0644); char b[1200]; int n = snprintf(b, sizeof b, "%d %s %s\n", count, what, p ? p : ""); write(f, b, n); close(f); }
    if (!a || atoi(a) != count) return 0;
    if (h && !strcmp(h, "term")) { raise(SIGTERM); return 0; }
    if (h && !strcmp(h, "half") && !strcmp(what, "write")) return 1;
    raise(SIGKILL); return 0;
}
static int my_open(const char *p, int fl, ...) {
    va_list v; va_start(v, fl); int m = fl & O_CREAT ? va_arg(v, int) : 0; va_end(v);
    int w = ours(p) && (fl & (O_WRONLY | O_RDWR | O_CREAT | O_TRUNC));
    if (w) due("open", p);
    int f = open(p, fl, m);
    if (f >= 0 && f < 256) mine[f] = w != 0;
    return f;
}
static ssize_t my_write(int f, const void *b, size_t n) {
    if (f < 0 || f > 255 || !mine[f]) return write(f, b, n);
    int half = due("write", 0);
    const char *full = getenv("STOP_FULL");
    if (full && !access(full, F_OK)) { static int part; if (!(part++ & 1) && n > 1) return write(f, b, n / 2); errno = ENOSPC; return -1; }
    if (half) { write(f, b, n / 2); raise(SIGKILL); }
    return write(f, b, n);
}
static int my_fsync(int f) { if (f >= 0 && f < 256 && mine[f]) due("fsync", 0); return fsync(f); }
static int my_close(int f) { if (f >= 0 && f < 256 && mine[f]) { due("close", 0); mine[f] = 0; } return close(f); }
static int my_rename(const char *a, const char *b) { if (ours(a)) due("rename", a); return rename(a, b); }
static int my_unlink(const char *a) { if (ours(a)) due("unlink", a); return unlink(a); }
static ssize_t my_read(int f, void *b, size_t n) {
    static int done[256]; char p[MAXPATHLEN];
    if (!getenv("STOP_READ") || f < 3 || f > 255 || fcntl(f, F_GETPATH, p) || !strstr(p, "mnt/us/notes/a.txt")) return read(f, b, n);
    off_t at = lseek(f, 0, SEEK_CUR); (void)done;
    if (at >= 4096) { errno = EIO; return -1; }
    return read(f, b, n < (size_t)(4096 - at) ? n : (size_t)(4096 - at));
}
extern ssize_t read_nc(int, void *, size_t) __asm("_read$NOCANCEL");
extern int open_nc(const char *, int, ...) __asm("_open$NOCANCEL");
extern ssize_t write_nc(int, const void *, size_t) __asm("_write$NOCANCEL");
extern int close_nc(int) __asm("_close$NOCANCEL");
#define I(a, b) {(void *)a, (void *)b}
__attribute__((used, section("__DATA,__interpose"))) static const struct { void *n, *o; } table[] = {
    I(my_open, open), I(my_open, open_nc), I(my_write, write), I(my_write, write_nc), I(my_close, close), I(my_close, close_nc),
    I(my_read, read), I(my_read, read_nc), I(my_fsync, fsync), I(my_rename, rename), I(my_unlink, unlink)};
'''


def check(name, ok, expected=None, got=None, run=None):
    global CHECKS
    CHECKS += 1
    if not ok:
        msg = name if expected is None and got is None else f'{name}: expected {str(expected)[:200]}; got {str(got)[:300]}'
        FAILS.append(msg)
        print('FAIL ' + msg + (f'\n     repeat: {run.repeat[:1500]}' if run else ''), flush=True)
    return bool(ok)


class Run:
    """One session. files: name -> bytes in the notes folder before it (old: go on in the folder of that run). In the script a
    callable gets this object while the stand-in stops there (a dump into a pipe); its folder then shows what is on disk."""
    def __init__(self, name, script, files=None, old=None, env=None, folder=True, age=1000, sig=None):
        self.name, self.dir = name, old.dir if old else os.path.join(WORK, f'{next(SERIAL):04}-' + re.sub(r'\W+', '-', name)[:60])
        self.folder = os.path.join(self.dir, 'mnt/us/notes')
        if not old:
            shutil.rmtree(self.dir, ignore_errors=True)
            for d in ('bin', 'tmp', 'etc', 'run', 'proc', 'sys', 'mnt/us'):
                os.makedirs(os.path.join(self.dir, d))
            if folder:
                os.makedirs(self.folder)
        for i, (n, data) in enumerate((files or {}).items()):
            with open(self.path(n), 'wb') as f:
                f.write(data)
            os.utime(self.path(n), (1797500000 - i * age, 1797500000 - i * age))  # the first one is the newest: row 0
        self.snap, self.shots, lines, pipes = {}, {}, [], []
        for s in script:
            if callable(s) or s.startswith(('look ', 'snap ')):
                p = os.path.join(self.dir, f'pipe{len(pipes)}')
                if os.path.exists(p):
                    os.remove(p)
                os.mkfifo(p)
                pipes.append((p, s))
                lines.append('dump ' + p)
            else:
                lines.append(s)
        e = dict(os.environ, INK_SHELL_DIR=SHELL, SIM_ROOT=self.dir, INK_SHOT_DIR=os.path.join(self.dir, 'tmp'), TZ='Asia/Kolkata')
        e.pop('INK_NO_SHELL', None)
        exe = STOPAPP if env else APP
        if env:
            e.update(env, DYLD_INSERT_LIBRARIES=STOPLIB)
        self.repeat = common.repro(exe, [], lines, e, self.dir).replace(' | ', f" | SIM_ROOT='{self.dir}' ", 1) + (f'  {env}' if env else '')
        self.p = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=e, errors='replace')
        threading.Thread(target=self.serve, args=(pipes,), daemon=True).start()
        try:
            out, self.err = self.p.communicate('\n'.join(lines) + '\n', timeout=50)
            self.code = self.p.returncode
        except subprocess.TimeoutExpired:
            self.p.kill()
            out, self.err = self.p.communicate()
            self.code = -99
        self.out = out.splitlines()
        self.clean = not re.search(r'AddressSanitizer|runtime error', self.err) and self.code != -99
        ex = [x for x in self.out if x.startswith('exit ')]
        self.exit = int(ex[-1].split()[1]) if ex else None

    def serve(self, pipes):
        for p, s in pipes:
            with open(p, 'rb') as f:
                head = f.read(16)
                if callable(s):
                    s(self)
                elif s.startswith('snap '):
                    self.snap[s[5:]] = self.files()
                data = head + f.read()
            m = re.match(rb'P5\s+(\d+)\s+(\d+)\s+255\s', data)
            if m and not callable(s):
                self.shots[s[5:]] = common.Dump(W, H, data[m.end():])

    def path(self, n):
        return os.path.join(self.folder, n)

    def files(self):
        return {n: open(self.path(n), 'rb').read() for n in sorted(os.listdir(self.folder)) if os.path.isfile(self.path(n)) and
                os.access(self.path(n), os.R_OK)} if os.path.isdir(self.folder) else {}

    def stamp(self, n):
        s = os.stat(self.path(n))
        return s.st_mtime_ns, s.st_ino, s.st_size


def pmap(fn, items):
    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(fn, items))


# ---- places (real px) -------------------------------------------------------------------------------------------------

KEYS = {}


def discover():
    r = Run('keys', ['wait 300', 'tap 888 120', 'wait 900', 'keys'])
    for line in r.out:
        m = re.match(r'key (\S+) (\d+) (\d+) (\d+) (\d+)$', line)
        if m:
            a, b, c, d = map(int, m.groups()[1:])
            KEYS[m[1]] = ((a + c) // 2, (b + d) // 2, b)
    KEYS[' '] = KEYS.get('space')
    KEYS['\n'] = KEYS.get('return')


def typ(s, gap=40):
    out = []
    for c in s:
        out += [f'tap {KEYS[c][0]} {KEYS[c][1]}', f'wait {gap}']
    return out


def dele(n=1):
    return [x for _ in range(n) for x in (f'tap {KEYS["del"][0]} {KEYS["del"][1]}', 'wait 40')]


TOP, LINE, LEFT = 220, 54, 56   # first text line, height of a line, margin


def row(i):
    return ['wait 500', f'tap 400 {300 + 184 * i}', 'wait 1200']


def at(line, x):                # a tap in the text
    return ['wait 450', f'tap {x} {TOP + LINE * line + 27}', 'wait 450']


def slide(*steps):              # steps: (right, down) in cursor steps, from the space bar
    x, y = KEYS['space'][0], KEYS['space'][1]
    out = ['wait 300', f'down {x} {y}', 'wait 400']
    for dx, dy in steps:
        x, y = x + 24 * dx, y + 36 * dy
        out += [f'move {x} {y}', 'wait 60']
    return out + ['up', 'wait 100']


OPEN, NEW, BACK, DEL = row(0), ['wait 500', 'tap 888 120', 'wait 1200'], ['wait 400', 'tap 68 115', 'wait 1200'], ['tap 900 120', 'wait 300']
PANEL = ['wait 400', 'swipe 900 20 900 320 300', 'wait 900']
LEAVE = {
    'back': (BACK, None), 'swipe right': (['wait 400', 'swipe 60 600 440 610 200', 'wait 1200'], None),
    'home swipe': (['wait 400', 'swipe 500 1435 500 1100 150', 'wait 900'], 13),
    'restart': (PANEL + ['tap 650 430', 'wait 900', 'tap 650 430', 'wait 900'], 11),
    'power off': (PANEL + ['tap 900 430', 'wait 900', 'tap 900 430', 'wait 900'], 12),
    'power button': (['wait 400', 'power', 'wait 1500'], None), 'ten seconds': (['wait 10400'], None),
    'sleep after 15 min': (['wait 920000'], None),
}
OLD = b'First line\nsecond line\n\nthe end'
TWO = {'a.txt': OLD, 'b.txt': b'other note'}


def only(r, want, name, run=None, snap=None):
    """The folder holds exactly these files."""
    got = r.files() if snap is None else r.snap.get(snap)
    return check(name, got == want, want, got, r)


# ---- saving -------------------------------------------------------------------------------------------------------------

def s1_ways():
    """Every way out saves, an old note and a new one; nothing else changes; no temporary file stays."""
    def one(c):
        way, new = c
        script, _ = LEAVE[way]
        return c, Run(f's1 {way} {new}', (NEW if new else OPEN) + typ('abc') + script + ['snap s', lambda q: q.p.kill()], TWO)
    for (way, new), r in pmap(one, [(w, n) for w in LEAVE for n in (0, 1)]):
        got = r.snap.get('s') or r.files()
        if new:
            extra = [v for k, v in got.items() if k not in TWO]
            check(f's1 {way}: a new note is saved, the others stay', extra == [b'abc'] and all(got.get(k) == v for k, v in TWO.items()), 'abc', got, r)
        else:
            check(f's1 {way}: an old note is saved', got == {**TWO, 'a.txt': OLD + b'abc'}, 'old + abc', got, r)
        code = LEAVE[way][1]
        check(f's1 {way}: exit {code}', r.exit == code and r.clean, code, (r.exit, r.err[-300:]), r)
    # The bar is gone in an app: a tap in the top rows is no way out and saves nothing.
    r = Run('s1 top rows', OPEN + typ('abc') + ['wait 400', 'tap 60 20', 'wait 900', 'snap s'], TWO)
    only(r, TWO, 's1 a tap in the top rows is no way out: nothing saved, the old note stays', snap='s')
    check('s1 a tap in the top rows does not end the app (no Go Home)', r.exit is None and r.clean, 'still open', (r.exit, r.clean), r)


def s1_power_idle():
    """The power button sleeps with the note open; ten seconds, not before; the stamp only moves with a change."""
    r = Run('s1p', OPEN + typ('a') + ['wait 400', 'power', 'wait 1500', 'snap p'] + typ('b') + ['wait 10400', 'snap i'] + BACK + ['snap e'], TWO)
    check('s1 power: one sleep, the note is still open after it', r.out.count('sleep') == 1 and r.snap.get('e', {}).get('a.txt') == OLD + b'ab', 'old + ab', r.snap.get('e'), r)
    r = Run('s1i', OPEN + typ('a') + ['wait 9000', 'snap n'] + typ('b') + ['wait 9000', 'snap m', 'wait 1500', 'snap y'], TWO)
    check('s1 idle: a key starts the ten seconds anew', r.snap['m'].get('a.txt') != OLD + b'ab' and r.snap['y'].get('a.txt') == OLD + b'ab', 'saved at 10 s', (r.snap['m'], r.snap['y']), r)
    s = {}
    r = Run('s1j', OPEN + typ('a') + ['wait 10500', lambda q: s.update(a=q.stamp('a.txt')), 'wait 60000', lambda q: s.update(b=q.stamp('a.txt'))] + BACK +
            [lambda q: s.update(c=q.stamp('a.txt'))], TWO)
    check('s1 idle: nothing is written again without a change', s['a'] == s['b'] == s['c'], s.get('a'), s, r)


def s1_term():
    """SIGTERM: what was typed less than ten seconds ago is saved."""
    for new in (0, 1):
        r = Run(f's1t{new}', (NEW if new else OPEN) + typ('abc') + [lambda q: (q.p.terminate(), time.sleep(.2)), 'wait 500', 'wait 3000', lambda q: q.p.kill()], TWO)
        got = r.files()
        check(f's1 SIGTERM, {"new" if new else "old"} note: the typed text is saved', (b'abc' if new else OLD + b'abc') in got.values(), '...abc', got, r)
        check('s1 SIGTERM ends the app', r.code not in (-9, -99), 'ended by itself', r.code, r)


ZOO = {
    'CRLF': b'one\r\ntwo\r\n\r\nthree\r\n', 'no final newline': b'one\ntwo', 'newlines at the end': b'one\n\n\n', 'only newlines': b'\n\n',
    'UTF-8': 'caf\u00e9 \u2014 \u0928\u092e\u0938\u094d\u0924\u0947 \U0001f600 e\u0301\n\u65e5\u672c'.encode(), 'a BOM': b'\xef\xbb\xbfhello\n',
    'NUL bytes': b'before\0after the nul\nand more\0\0end', 'a NUL first': b'\0hidden text', 'invalid bytes': b'a\xff\xfeb\x80c\xc3(\xe2\x82 end \xf0\x9f',
    'a cut UTF-8 letter at the end': b'end \xe2\x82', 'control bytes': bytes(range(1, 32)) + b'x\x7f', 'tabs': b'a\tb\t\tc\n', 'spaces at the ends': b'  a  \n  b  ',
    'UTF-16': 'hello\nworld'.encode('utf-16'), 'only spaces': b'   ', 'nothing': b'',
    'a long line': b'x' * 9000, 'the most that fits': (b'0123456789abcde\n' * 1024)[:MAXTEXT - 1],
    'one byte too many': (b'0123456789abcde\n' * 1025)[:MAXTEXT], 'two bytes too many': (b'0123456789abcde\n' * 1025)[:MAXTEXT + 1],
    '100 kB': b'0123456789abcde\n' * 6250, 'a letter across the limit': b'x' * (MAXTEXT - 2) + '\u20ac\u20ac'.encode(),
}


def s2_bytes():
    """Opening changes nothing on disk (bytes, time stamp, the file itself). A letter adds that letter only, or the file is read-only."""
    def one(c):
        k, mode = c
        s, data = {}, ZOO[k]
        first = [lambda q: s.update(a=q.stamp('a.txt'))]
        do = {'look': [], 'move': at(0, 60) + slide((3, 0), (0, 2), (-2, 0)), 'type': typ('q'), 'typedel': typ('q') + dele(), 'front': at(0, LEFT + 1) + typ('q')}[mode]
        return c, s, Run(f's2 {k} {mode}', first + OPEN + do + ['wait 11000'] + BACK + ['snap e'] + OPEN + BACK, {'a.txt': data, 'b.txt': b'other'})
    for (k, mode), s, r in pmap(one, [(k, m) for k in ZOO for m in ('look', 'move', 'type', 'typedel', 'front')]):
        data, got = ZOO[k], r.files()
        check(f's2 {k}, {mode}: no crash', r.clean and r.code == 0, 0, (r.code, r.err[-300:]), r)
        check(f's2 {k}, {mode}: the other note stays', got.get('b.txt') == b'other' and len(got) <= 2, 'b.txt', list(got), r)
        a = got.get('a.txt')
        if mode in ('look', 'move') or len(data) > MAXTEXT - 1:
            check(f's2 {k}, {mode}: same bytes, same stamp, same file', a == data and r.stamp('a.txt') == s['a'], (len(data), s['a']),
                  'gone' if a is None else (len(a), r.stamp('a.txt')), r)
        elif mode == 'typedel' and len(data) == MAXTEXT - 1:
            check(f's2 {k}: the letter does not fit, del takes the last one', a == data[:-1], len(data) - 1, a and len(a), r)
        elif mode == 'typedel':
            check(f's2 {k}: a letter typed and deleted leaves the text', a == data or (not data and a is None), data[:60], a and a[:60], r)
        else:
            want = (data + b'q', data) if mode == 'type' else (b'q' + data, data, b'\xef\xbb\xbfq' + data[3:])
            one = mode == 'front' and a and a.count(b'q') == data.count(b'q') + 1 and a.replace(b'q', b'', 1) == data  # the view may start lower down
            check(f's2 {k}, {mode}: that letter and nothing else', a in want or one, data[:60], a and (len(a), a[:60]), r)


def s2_limit():
    """A text that grows to the limit: what does not fit is not typed; nothing is cut."""
    full = ZOO['the most that fits']
    r = Run('s2 limit', OPEN + typ('abcdefgh') + BACK, {'a.txt': full[:-4]})
    check('s2 typing at the limit: the first letters that fit', r.files().get('a.txt') == full[:-4] + b'abcd', 'four more', r.files().get('a.txt', b'')[-12:], r)
    r = Run('s2 limit mid', OPEN + at(0, LEFT + 1) + typ('abcdefgh') + BACK, {'a.txt': full})
    check('s2 typing in the middle of a full note cuts nothing at its end', r.files().get('a.txt') == full, 'unchanged', r.files().get('a.txt', b'')[-12:], r)


NAMES = ['with space.txt', '.txt', '.hidden.txt', 'per%cent %s %n.txt', "quote'\"`$(x).txt", 'uml\u00e4ut \u0939\u093f.txt', 'two.dots.txt.txt', 'UPPER.TXT', '-dash.txt',
         'back\\slash.txt', 'x' * 59 + '.txt', 'x' * 60 + '.txt', 'y' * 70 + '.txt', 'z' * 150 + '.txt', 'z' * 251 + '.txt', 'new\nline.txt', 'note.txt.tmp', 'note.md']


def s3_names():
    """Odd names: the note that is edited is written back under its own name, and nothing else changes."""
    def one(n):
        return n, Run('s3 ' + str(NAMES.index(n)), OPEN + typ('q') + BACK + ['snap e'], {n: OLD, 'zz-other.txt': b'other'})
    for n, r in pmap(one, NAMES):
        got = r.files()
        ok = [{n: OLD + b'q', 'zz-other.txt': b'other'}, {n: OLD, 'zz-other.txt': b'otherq'}, {n: OLD, 'zz-other.txt': b'other'}]
        check(f's3 a note named {n[:30]!r} ({len(n)} bytes): edited under its own name, or not shown', got in ok and r.clean, 'no other file', {k[:40]: v for k, v in got.items()}, r)
    a, b = 'x' * 70 + 'A.txt', 'x' * 70 + 'B.txt'
    r = Run('s3 twins', OPEN + typ('q') + BACK, {a: OLD, b: b'the other'})
    got = r.files()
    check('s3 two long names that start alike do not mix', got in ({a: OLD + b'q', b: b'the other'}, {a: OLD, b: b'the other'}), 'both whole', got, r)
    many = {f'n{i:03}.txt': b'note %d' % i for i in range(230)}
    r = Run('s3 many', OPEN + typ('q') + BACK + NEW + typ('w') + BACK, many, age=10)
    got = r.files()
    check('s3 230 notes: one edited, one new, the rest untouched', [v for k, v in got.items() if k not in many] == [b'w'] and
          {k: v for k, v in got.items() if k in many} == {**many, 'n000.txt': b'note 0q'}, '231 notes', len(got), r)


def s4_folder():
    r = Run('s4 missing', NEW + typ('abc') + BACK, folder=False)
    check('s4 the folder is missing: it is made and the note saved', list(r.files().values()) == [b'abc'], 'abc', r.files(), r)
    r = Run('s4 gone', OPEN + typ('abc') + [lambda q: shutil.rmtree(q.folder)] + BACK, TWO)
    check('s4 the folder vanishes while the note is open: saved', OLD + b'abc' in r.files().values(), 'old + abc', r.files(), r)

    def unread(q):
        os.chmod(q.path('a.txt'), 0)
    for name, do in (('look', []), ('type', typ('q')), ('delete key', dele(2))):
        r = Run('s4 unreadable ' + name, [unread] + OPEN + do + ['wait 11000'] + BACK, TWO)
        if os.path.exists(r.path('a.txt')):
            os.chmod(r.path('a.txt'), 0o644)
        check(f's4 a note that cannot be read ({name}): it is not replaced or removed', OLD in r.files().values(), 'the old text', r.files(), r)
    big = OLD * 300
    r = Run('s4 read error', OPEN + typ('q') + BACK, {'a.txt': big, 'b.txt': b'other'}, env={'STOP_READ': '1'})
    check('s4 a read error after 4096 of 9300 bytes, then a letter: the note is not cut', len(r.files().get('a.txt', b'')) >= len(big), len(big), len(r.files().get('a.txt', b'')), r)
    for mode, name in ((0o555, 'read-only'), (0, 'closed')):
        r = Run('s4 folder ' + name, [lambda q: os.chmod(q.folder, mode)] + OPEN + typ('abc') + BACK + BACK + [lambda q: os.chmod(q.folder, 0o755)], TWO)
        os.chmod(r.folder, 0o755)
        check(f's4 a folder that is {name}: no crash, the old notes stay', r.clean and all(v in r.files().values() or v + b'abc' in r.files().values() for v in TWO.values()), 'both', r.files(), r)


def s4_failed_save():
    """A save that fails must not lose the typed text: once there is room again the app can still save it."""
    ro, rw = (lambda q: os.chmod(q.folder, 0o555)), (lambda q: os.chmod(q.folder, 0o755))
    for new in (0, 1):
        want = b'abc' if new else OLD + b'abc'
        for way in ('back', 'swipe right', 'power button', 'ten seconds'):
            r = Run(f's4f {way}{new}', (NEW if new else OPEN) + typ('abc') + [ro] + LEAVE[way][0] + ['look a', rw] + BACK + ['snap e'], TWO)
            check(f's4 a save by {way} fails ({"new" if new else "old"} note): the text is still there and saved by a later Back', want in r.snap.get('e', {}).values(),
                  want, r.snap.get('e'), r)
            check(f's4 ... ({way}, {new}) no other note is touched', all(r.files().get(k) == v for k, v in TWO.items() if new or k != 'a.txt'), 'kept', r.files(), r)


def s5_full():
    """The disk is full in the middle of a save: the old file stays whole, and the text is saved once there is room."""
    big = OLD * 300
    for way in ('back', 'ten seconds', 'power button', 'home swipe', 'restart'):
        for new in (0, 1):
            full = os.path.join(WORK, f'full-{way}-{new}')
            open(full, 'w').close()
            r = Run(f's5 {way}{new}', (NEW if new else OPEN) + typ('abc') + LEAVE[way][0] + ['snap f', lambda q: os.remove(full)] + BACK + ['snap e'], {'a.txt': big, 'b.txt': b'other'},
                    env={'STOP_FULL': full})
            f = r.snap.get('f') or r.files()
            check(f's5 full disk, {way}: the old note is whole', f.get('a.txt') == big and f.get('b.txt') == b'other', (len(big), 'whole'), {k: len(v) for k, v in f.items()}, r)
            check(f's5 full disk, {way}: no cut note in the list\'s folder', all(k in ('a.txt', 'b.txt') or not k.endswith('.txt') for k in f), 'none', list(f), r)
            if way in ('back', 'ten seconds', 'power button'):
                want = b'abc' if new else big + b'abc'
                check(f's5 full disk, {way}, {"new" if new else "old"}: the text is saved by Back once there is room', want in r.snap.get('e', {}).values(), len(want), {k: len(v) for k, v in r.snap.get('e', {}).items()}, r)


def calls(name, script, files):
    log = os.path.join(WORK, name + '.log')
    r = Run(name, script, files, env={'STOP_LOG': log})
    return r, open(log).read().splitlines() if os.path.exists(log) else []


def s6_kill():
    """SIGKILL before every file call of a save, and in the middle of every write; also SIGTERM there (a save inside a save)."""
    big = OLD * 300
    jobs = {'old note': (OPEN + typ('abc') + BACK, {'a.txt': big, 'b.txt': b'other'}, [big, big + b'abc']),
            'two saves': (OPEN + typ('a') + ['wait 10500'] + typ('b') + BACK, {'a.txt': big, 'b.txt': b'other'}, [big, big + b'a', big + b'ab']),
            'new note': (NEW + typ('abc') + BACK, {'b.txt': b'other'}, [None, b'abc'])}
    for k, (script, files, want) in jobs.items():
        r, log = calls('s6 log ' + k, script, files)
        check(f's6 {k}: the stand-in with the file calls in view saves', want[-1] in r.files().values() and len(log) >= 3, 'saved', (r.files().keys(), log), r)

        def one(c):
            return c, Run(f's6 {k} {c[0]} {c[1]}', script + ['wait 100'], files, env={'STOP_AT': str(c[0]), 'STOP_HOW': c[1]})
        for (n, how), r in pmap(one, [(n, h) for n in range(1, len(log) + 1) for h in ('kill', 'half', 'term') if h != 'half' or ' write' in log[n - 1]]):
            got = r.files()
            notes = {a: b for a, b in got.items() if a.endswith('.txt')}
            mine = notes.get('a.txt') if 'a.txt' in files else next((v for a, v in notes.items() if a not in files), None)
            ok = want  # whether SIGTERM saves: s1_term
            check(f's6 {k}, {how} at call {log[n - 1]!r}: the file is the old or the new text, whole', mine in ok and notes.get('b.txt') == b'other' and len(notes) <= 2,
                  [w and len(w) for w in ok], {a: len(v) for a, v in got.items()}, r)
            if how == 'term':
                check(f's6 {k}, SIGTERM at call {n}: no hang, no crash', r.code not in (-99, -11, -6, -10), 'ends', r.code, r)
            else:  # the next start: the note opens, and the rest of the broken save is no note
                r2 = Run('', ['wait 500', 'tap 400 300', 'wait 1200'] + BACK, old=r)
                check(f's6 {k}, {how} at {n}: the next visit changes nothing', {a: b for a, b in r2.files().items() if a.endswith('.txt')} == notes, 'same', {a: len(v) for a, v in r2.files().items()}, r2)


def s7_behind():
    """The note changes on disk while it is open (USB, ssh, the Mac): neither text may vanish without a trace."""
    def put(q):
        common.put_file(q.path('a.txt'), b'written by the Mac')
    r = Run('s7 look', OPEN + [put] + BACK + ['snap e'], TWO)
    check('s7 changed behind, nothing typed: the new file stays', r.files() == {**TWO, 'a.txt': b'written by the Mac'}, 'the Mac\'s text', r.files(), r)
    for way in ('back', 'ten seconds', 'home swipe'):
        r = Run('s7 both ' + way, OPEN + typ('abc') + [put] + LEAVE[way][0], TWO)
        v = list(r.files().values())
        check(f's7 changed behind and typed ({way}): my text is saved', OLD + b'abc' in v, 'old + abc', r.files(), r)
        check(f's7 changed behind and typed ({way}): the other text is kept too', b'written by the Mac' in v, 'a copy', r.files(), r)
    r = Run('s7 gone', OPEN + [lambda q: os.remove(q.path('a.txt'))] + typ('abc') + BACK, TWO)
    check('s7 deleted behind, then typed: saved', OLD + b'abc' in r.files().values(), 'old + abc', r.files(), r)
    r = Run('s7 gone list', ['wait 500', lambda q: os.remove(q.path('a.txt')), 'tap 400 300', 'wait 1200'] + typ('abc') + BACK, TWO)
    check('s7 deleted before it is opened: the other note stays, what is typed is saved or refused', r.clean and r.files().get('b.txt') in (b'other note', b'other noteabc'), 'kept', r.files(), r)


def s8_names_taken():
    """New notes never take the name of a note that exists: two in one second, or a clock that went back."""
    q = ['tap 888 120', 'wait 1']
    b = ['tap 68 115', 'wait 1']
    r = Run('s8 fast', ['wait 500'] + q + typ('a', 1) + b + q + typ('b', 1) + b + q + typ('c', 1) + b + ['wait 900'], {})
    check('s8 three new notes in one second: three files', sorted(r.files().values()) == [b'a', b'b', b'c'], 'a, b, c', r.files(), r)
    made = next(iter(r.files()), 'note-20261218-154200.txt')
    taken = {re.sub(r'\d{6}(?=\D*$)', f'1542{s:02}', made, count=1): b'kept %d' % s for s in range(60)}
    r = Run('s8 clock', NEW + typ('abc') + BACK, taken)
    got = r.files()
    check('s8 the clock went back: no old note is replaced', all(got.get(k) == v for k, v in taken.items()) and b'abc' in got.values(), '60 old, 1 new',
          [k for k, v in taken.items() if got.get(k) != v] or len(got), r)
    r = Run('s8 empty', NEW + BACK + ['snap e'] + NEW + ['wait 11000'] + BACK, TWO)
    only(r, TWO, 's8 a new note left empty makes no file')
    # the temporary name is taken: by a leftover, and by a folder
    _, log = calls('s8 log', OPEN + typ('abc') + BACK, TWO)
    tmp = next((os.path.basename(x.split(' ', 2)[2]) for x in log if x.split()[1] == 'rename'), None)
    if check('s8 a save writes another name first, then renames', tmp and tmp != 'a.txt', 'a temporary name', log):
        r = Run('s8 left', OPEN + typ('abc') + BACK, {**TWO, tmp: b'left over ' * 400})
        check('s8 a leftover temporary file does no harm', r.files().get('a.txt') == OLD + b'abc' and r.files().get('b.txt') == b'other note', 'saved', r.files().get('a.txt'), r)
        r = Run('s8 dir', [lambda q: os.mkdir(q.path(tmp))] + OPEN + typ('abc') + BACK + ['snap e', lambda q: os.rmdir(q.path(tmp))] + BACK, TWO)
        check('s8 a folder with the temporary name: the old or the new text, whole', r.files().get('a.txt') in (OLD, OLD + b'abc'), 'whole', r.files(), r)


def s9_two():
    """Two notes one after another never mix; a deleted note stays deleted and takes no other with it."""
    r = Run('s9 two', OPEN + typ('abc') + BACK + ['snap a'] + row(1) + typ('x') + BACK + NEW + typ('new') + BACK + ['snap e'], TWO)
    got = r.snap.get('e', {})
    check('s9 first note', r.snap.get('a') == {**TWO, 'a.txt': OLD + b'abc'}, 'a', r.snap.get('a'), r)
    check('s9 a, b and a new one', sorted(got.values()) == sorted([OLD + b'abc', b'other notex', b'new']), '3 texts', got, r)
    r = Run('s9 shorter', OPEN + typ('a') + BACK + row(1) + typ('x') + BACK, {'a.txt': OLD * 50, 'b.txt': b'hi'})
    only(r, {'a.txt': OLD * 50 + b'a', 'b.txt': b'hix'}, 's9 a short note after a long one has nothing of it')


def s10_delete():
    """Delete asks once, for 5 s."""
    cases = {
        'one tap': (DEL, 0), 'two taps': (DEL + DEL, 1), 'two taps 4.5 s apart': (DEL + ['wait 4100'] + DEL, 1), 'two taps 5.6 s apart': (DEL + ['wait 5300'] + DEL, 0),
        'after 5.6 s it asks again': (DEL + ['wait 5300'] + DEL + DEL, 1), 'a drag off the button does not count': (DEL + ['swipe 900 120 900 300 200', 'wait 300'], 0),
        'two drags': (['swipe 900 120 900 160 100', 'wait 300'] * 2, 0), 'typed, then deleted': (typ('abc') + DEL + DEL, 1),
        'one tap, then sleep, then one tap': (DEL + ['power', 'wait 700'] + DEL, 0),
    }

    def one(k):
        return k, Run('s10 ' + k, OPEN + cases[k][0] + ['snap s'] + BACK + ['wait 11000'], TWO)
    for k, r in pmap(one, cases):
        text = OLD + b'abc' if k.startswith('typed') else OLD
        want = {'b.txt': b'other note'} if cases[k][1] else {**TWO, 'a.txt': text}
        check(f's10 {k}: {"deleted" if cases[k][1] else "kept"}, the other note stays', r.files() == want and r.clean, want, r.files(), r)
    r = Run('s10 new', NEW + typ('abc') + DEL + DEL + ['wait 11000', 'snap s'], TWO)
    only(r, TWO, 's10 a new note, typed and deleted, leaves nothing', snap='s')
    r = Run('s10 next', OPEN + DEL + BACK + row(1) + DEL + BACK, TWO)
    only(r, TWO, 's10 "Sure?" of one note does not count for the next')
    r = Run('s10 all', OPEN + typ('abc') + DEL + ['wait 400', 'swipe 500 1435 500 1100 150'], TWO)
    only(r, {**TWO, 'a.txt': OLD + b'abc'}, 's10 leaving with "Sure?" on saves and deletes nothing')


# ---- the editor: where the cursor is shows in the saved text ------------------------------------------------------------------

def edit_all(cases):
    """cases: name -> (old text, script, wanted text or a tuple of them, or a function of the text)."""
    def one(k):
        return k, Run('e ' + k, OPEN + cases[k][1] + BACK, {'a.txt': cases[k][0]})
    for k, r in pmap(one, cases):
        want, got = cases[k][2], r.files().get('a.txt')
        ok = want(got) if callable(want) else got in want if isinstance(want, tuple) else got == want
        check('e ' + k, ok and r.clean, '' if callable(want) else want, got if got is None or len(got) < 200 else (len(got), got[:60], got[-60:]), r)


def e1_cursor():
    t = b'aaaa\nbbbb\ncccc'
    x2 = lambda n: LEFT + n * 22  # about; a and b are nearly as wide
    edit_all({
        'a note opens with the cursor at its end': (t, typ('x'), t + b'x'),
        'tap left of a line: its start': (t, at(1, LEFT + 1) + typ('x'), b'aaaa\nxbbbb\ncccc'),
        'tap right of a line: its end': (t, at(1, 900) + typ('x'), b'aaaa\nbbbbx\ncccc'),
        'tap below the text closes the keys, a tap at the bottom opens them, the cursor stays': (t, at(1, 900) + at(8, 500) + ['tap 500 1400', 'wait 900'] + typ('x'), b'aaaa\nbbbbx\ncccc'),
        'left 1': (t, slide((-1, 0)) + typ('x'), b'aaaa\nbbbb\ncccxc'),
        'left 5 goes over the line end': (t, slide((-5, 0)) + typ('x'), b'aaaa\nbbbbx\ncccc'),
        'left 80 stops at the start': (t, slide((-15, 0), (-10, 0)) + slide((-15, 0)) + typ('x'), b'x' + t),
        'right at the end stays': (t, slide((5, 0)) + typ('x'), t + b'x'),
        'right 6 from the start': (t, at(0, LEFT + 1) + slide((6, 0)) + typ('x'), b'aaaa\nbxbbb\ncccc'),
        'there and back': (t, slide((-3, 0), (2, 0)) + typ('x'), b'aaaa\nbbbb\ncccxc'),
        'up 1 keeps the place at the line end': (b'aaaa\naaaa\naaaa', slide((0, -1)) + typ('x'), b'aaaa\naaaax\naaaa'),
        'up 2, down 1': (b'aaaa\naaaa\naaaa', slide((0, -2), (0, 1)) + typ('x'), b'aaaa\naaaax\naaaa'),
        'up from the middle': (b'aaaa\naaaa', slide((-2, 0)) + slide((0, -1)) + typ('x'), b'aaxaa\naaaa'),
        'down from the middle': (b'aaaa\naaaa', at(0, LEFT + 1) + slide((2, 0)) + slide((0, 1)) + typ('x'), b'aaaa\naaxaa'),
        'down over a short line keeps the x place': (b'aaaaaa\na\naaaaaa', at(0, 900) + slide((0, 2)) + typ('x'), b'aaaaaa\na\naaaaaax'),
        'down over an empty line, two slides': (b'aaaaaa\n\naaaaaa', at(0, 900) + slide((0, 1)) + slide((0, 1)) + typ('x'), b'aaaaaa\n\naaaaaax'),
        'onto the short line: its end': (b'aaaaaa\na\naaaaaa', at(0, 900) + slide((0, 1)) + typ('x'), b'aaaaaa\nax\naaaaaa'),
        'left and right make a new x place': (b'aaaaaa\na\naaaaaa', at(0, 900) + slide((0, 1)) + slide((-1, 0)) + slide((0, 1)) + typ('x'), b'aaaaaa\na\nxaaaaaa'),
        'up on the first line: no harm': (t, at(0, 900) + slide((0, -3)) + typ('x'), (b'aaaax\nbbbb\ncccc', b'x' + t)),
        'down on the last line: no harm': (t, at(2, LEFT + 1) + slide((0, 3)) + typ('x'), (b'aaaa\nbbbb\nxcccc', t + b'x')),
        'a slide types no space': (t, slide((1, 0), (-1, 0)), t),
        'a short press on the space bar types one': (t, typ(' '), t + b' '),
        'down to an empty last line': (b'aaaa\n', at(0, 900) + slide((0, 1)) + typ('x'), b'aaaa\nx'),
        'typing in the middle goes on there': (t, at(1, LEFT + 1) + typ('xyz'), b'aaaa\nxyzbbbb\ncccc'),
        'return in the middle': (t, at(1, LEFT + 1) + slide((2, 0)) + typ('\n'), b'aaaa\nbb\nbb\ncccc'),
        'return at the end, then a letter': (t, typ('\nx'), t + b'\nx'),
        'del in the middle': (t, at(1, LEFT + 1) + slide((2, 0)) + dele(), b'aaaa\nbbb\ncccc'),
        'del at a line start joins': (t, at(1, LEFT + 1) + dele(), b'aaaabbbb\ncccc'),
        'del at the start does nothing': (t, at(0, LEFT + 1) + dele(3), t),
        'del takes a whole letter': ('a\u00e9\u20ac\U0001f600'.encode(), dele(), 'a\u00e9\u20ac'.encode()),
        'left goes over whole letters': ('a\u00e9\u20ac\U0001f600'.encode(), slide((-2, 0)) + typ('x') , 'a\u00e9x\u20ac\U0001f600'.encode()),
        'right goes over whole letters': ('\u00e9\u20aca'.encode(), at(0, LEFT + 1) + slide((1, 0)) + typ('x'), '\u00e9x\u20aca'.encode()),
        'an empty note: every direction, del, a tap': (b'', slide((-2, 0), (0, -2), (4, 0), (0, 4)) + dele(2) + at(0, 500) + typ('x'), b'x'),
    })


def e2_wrap():
    """Wrapped lines. All letters are the same, so the width of a line is found by a tap at the start of the second line."""
    big = b'm' * 220
    r = Run('e2 width', OPEN + at(1, LEFT + 1) + typ('x') + BACK, {'a.txt': big})
    n = r.files()['a.txt'].find(b'x')
    if not check('e2 a very long word is broken over the lines', 10 < n < 100, '10..100 letters a line', n, r):
        return
    cases = {}
    for k in (1, 2, 4):
        cases[f'long word: tap at the start of line {k}'] = (big, at(k, LEFT + 1) + typ('x'), lambda g, k=k: g and g.find(b'x') in (k * n, k * n - 1, k * n + 1) and len(g) == 221)
    for d in (1, 2, -1, -3):
        a = 4
        cases[f'long word: {d} lines from line {a}, letter 5'] = (big, at(a, LEFT + 1) + slide((5, 0)) + slide((0, d)) + typ('x'), big[:(a + d) * n + 5] + b'x' + big[(a + d) * n + 5:])
    cases['long word: down and up again'] = (big, at(2, LEFT + 1) + slide((7, 0)) + slide((0, 3)) + slide((0, -3)) + typ('x'), big[:2 * n + 7] + b'x' + big[2 * n + 7:])
    w = (b'm' * 9 + b' ') * 30  # words of ten: whole words on each line
    per = n // 10 + (1 if n % 10 >= 9 else 0)
    for d in (1, 2):
        cases[f'words: down {d} from letter 3'] = (w, at(0, LEFT + 1) + slide((3, 0)) + slide((0, d)) + typ('x'), lambda g, d=d: g and g.find(b'x') % 10 == 3 and g.find(b'x') > 10 * d and len(g) == 301)
    cases['words: each step down is one line'] = (w, at(0, LEFT + 1) + slide((3, 0)) + slide((0, 1)) + typ('x') + slide((-1, 0)) + slide((0, 1)) + typ('y'),
                                                  lambda g: g and abs((g.find(b'y') - g.find(b'x')) - (g.find(b'x') - 3)) <= 2)
    edit_all(cases)


def ink(d, y0, y1):
    return sum(1 for y in range(y0, y1 + 1) for v in d.row(y) if v < 128) if d else -1


def lines(d, n=13):
    return [d.px[(TOP + LINE * i) * W:(TOP + LINE * (i + 1)) * W] for i in range(n)]


def e3_scroll():
    """The cursor's line shows after every change; a drag scrolls and changes nothing."""
    t = b'\n'.join(b'line %d %s' % (i, b'a' * (i % 17)) for i in range(60))
    r = Run('e3 a', OPEN + ['look end'] + ['swipe 400 400 400 800 400', 'wait 900', 'look up'] + typ('x') + ['wait 900', 'look back'] + BACK, {'a.txt': t})
    s = r.shots
    check('e3 opens at the end: the last line shows', ink(s.get('end'), TOP, 900) > 500, run=r)
    check('e3 a drag down of 400 px shows other lines', common.pic_diff(s['end'], s['up'], TOP, 880) != '', run=r)
    n = (KEYS['1'][2] - 22 - 74 - 8 - TOP) // LINE
    same = [k for k in range(5, min(10, n)) if lines(s['end'], n)[:n - k] == lines(s['up'], n)[k:]]
    check('e3 ... the text moved with the finger by about 400 px (6 to 9 lines)', bool(same), '6..9', same, r)
    check('e3 ... the keys stay as they are', common.pic_diff(s['end'], s['up'], 930, 1400) == '', run=r)
    check('e3 a letter typed after that goes to the cursor and the view comes back to it', r.files()['a.txt'] == t + b'x' and
          lines(s['back'], 11)[2:9] in (lines(s['end'], 11)[2:9],), 'the end shows', '', r)
    r = Run('e3 b', OPEN + ['swipe 400 300 400 900 300', 'wait 300'] * 12 + at(0, LEFT + 1) + typ('x') + ['wait 800', 'look top'] + BACK, {'a.txt': t})
    check('e3 scrolled to the start: a tap on the first line', r.files()['a.txt'] == b'x' + t, 'x first', r.files()['a.txt'][:30], r)
    r = Run('e3 c', OPEN + ['swipe 400 300 400 900 300', 'wait 300'] * 12 + at(0, LEFT + 1) + slide((0, 10)) + slide((0, 10)) + slide((0, 10)) + typ('x') + ['wait 800', 'look mid'] + BACK, {'a.txt': t})
    g = r.files()['a.txt'].split(b'\n')
    # KEYS['space'] is 64 px above the edge of the screen: the last steps of a long slide are lost there
    k = next((i for i, v in enumerate(g) if b'x' in v), None)
    check('e3 down 30 lines in three slides', k is not None and g[k].startswith(b'x'), 'a line start', (k, len(g)), r)
    r = Run('e3 d', OPEN + sum([slide((0, -10)) for _ in range(8)], []) + typ('x') + ['wait 800', 'look top'] + BACK, {'a.txt': t})
    g = r.files()['a.txt'].split(b'\n')
    check('e3 up 80 lines: the first line, and it shows', b'x' in g[0] and ink(r.shots['top'], TOP, TOP + LINE) > 100, 'line 0', [i for i, v in enumerate(g) if b'x' in v], r)
    for n, sw in (('23 px is a tap', 'swipe 400 340 400 363 100'), ('24 px is a drag', 'swipe 400 340 400 364 100')):
        r = Run('e3 ' + n, OPEN + at(1, LEFT + 1) + [sw, 'wait 400'] + typ('x') + BACK, {'a.txt': b'aaaa\nbbbb\ncccc'})
        want = b'aaaa\nbbbb\nccccx' if '23' in n else b'aaaa\nxbbbb\ncccc'
        check('e3 ' + n, r.files()['a.txt'] == want, want, r.files(), r)


def e4_hold():
    """Holding del: one at 400 ms, then one every 80 ms; it stops for good when it should."""
    t = b'0123456789' * 20
    x, y, _ = KEYS['del']
    top = y - 44
    d = f'down {x} {y}'
    stop3 = ['slot 1', 'down 300 400', 'slot 0', f'move {x} {y + 30}', 'slot 1', 'move 300 480', 'slot 0']
    cases = {  # name -> (script, fewest, most)
        '390 ms': ([d, 'wait 390', 'up'], 1, 1), '410 ms': ([d, 'wait 410', 'up'], 1, 1), '470 ms': ([d, 'wait 470', 'up'], 1, 1),
        '490 ms': ([d, 'wait 490', 'up'], 2, 2), '1210 ms': ([d, 'wait 1210', 'up'], 8, 11), '2 s, then nothing more': ([d, 'wait 2000', 'up', 'wait 2000'], 16, 21),
        'rolls 20 px off the key: goes on': ([d, 'wait 500', f'move {x} {top - 20}', 'wait 800', 'up'], 8, 12),
        'rolls 40 px off and back: stops for good': ([d, 'wait 500', f'move {x} {top - 40}', 'wait 300', f'move {x} {y}', 'wait 1000', 'up'], 2, 2),
        'a sheet cannot open, power button: stops': ([d, 'wait 500', 'power', 'wait 1500', 'up', 'wait 500'], 2, 3),
        'shift key does not repeat': ([f'down {KEYS["shift"][0]} {KEYS["shift"][1]}', 'wait 1500', 'up'], 0, 0),
    }

    def one(k):
        return k, Run('e4 ' + k, OPEN + cases[k][0] + ['wait 600'] + BACK, {'a.txt': t})
    for k, r in pmap(one, cases):
        g = r.files().get('a.txt')
        lost = len(t) - len(g) if g is not None and t.startswith(g) else None
        check(f'e4 hold del, {k}', lost is not None and cases[k][1] <= lost <= cases[k][2], cases[k][1:], lost if lost is not None else g, r)
    r = Run('e4 start', OPEN + [d, 'wait 1500', 'up'] + BACK + ['snap e'], {'a.txt': 'a\u20acb'.encode(), 'b.txt': b'other'})
    check('e4 hold del to the start of the text: no crash, the other note stays', r.clean and r.files().get('b.txt') == b'other', 'other', r.files(), r)
    r = Run('e4 mid', OPEN + at(1, 900) + [d, 'wait 1500', 'up'] + BACK, {'a.txt': b'aaaa\nbb\ncccc'})
    check('e4 hold del in the middle: what is behind the cursor stays', r.files().get('a.txt') == b'\ncccc', '\\ncccc', r.files(), r)


def e5_keys():
    """The keys close and open; with them closed no letter can be typed, and Home works from the bottom."""
    q = KEYS['q']
    t = b'aaaa\nbbbb'
    shut = [f'tap 500 {KEYS["1"][2] - 22 - 74 - 60}', 'wait 900']  # between the text and the keys (SPEC-keys 2: 24 px or more above the border)
    r = Run('e5', OPEN + ['look a'] + shut + ['look b', 'tap 500 1400', 'wait 900', 'look c'] + typ('x') + BACK, {'a.txt': t})
    s = r.shots
    check('e5 a tap above the keys closes them', common.pic_diff(s['a'], s['b'], 930, 1400) != '', run=r)
    check('e5 a tap at the bottom opens them again', common.pic_diff(s['a'], s['c'], 930, 1400) == '', run=r)
    r = Run('e5 q', OPEN + shut + [f'tap {q[0]} {q[1]}', 'wait 900', 'look d'] + BACK, {'a.txt': t})
    check('e5 with the keys closed a tap where a key was types nothing', r.files()['a.txt'] == t, t, r.files(), r)
    r = Run('e5 home', OPEN + typ('x') + shut + ['swipe 500 1390 500 1100 600', 'wait 900'], {'a.txt': t})
    check('e5 keys closed: a slow swipe up from y 1390 goes Home and saves', r.exit == 13 and r.files()['a.txt'] == t + b'x', (13, t + b'x'), (r.exit, r.files()), r)
    r = Run('e5 sw', OPEN + [f'swipe {q[0]} {q[1]} {q[0]} {q[1] + 150} 200', 'wait 500'] + ['look d'] + BACK, {'a.txt': t})
    check('e5 a swipe down hides nothing (SPEC-keys 2)', common.pic_diff(Run('e5 ref', OPEN + ['look a'], {'a.txt': t}).shots['a'], r.shots['d'], 1030, 1130) == '', run=r)
    r = Run('e5 cancel', OPEN + typ('x') + ['wait 300', f'down {q[0]} {q[1]}', 'wait 30', 'slot 1', 'down 500 500', 'move 500 600', 'slot 0', f'move {q[0]} {q[1] + 90}', 'wait 800', 'up', 'slot 1', 'up', 'wait 900'] + BACK, {'a.txt': t})
    check('e5 a screenshot with two fingers types nothing', r.files()['a.txt'] == t + b'x', t + b'x', r.files(), r)


def e6_list():
    many = {f'n{i:02}.txt': b'title %02d\nbody' % i for i in range(14)}
    r = Run('e6 rows', ['wait 500', 'look a'] + row(3) + typ('q') + BACK + ['look b'], many)
    check('e6 the fourth row is the fourth newest note', r.files() == {**many, 'n03.txt': b'title 03\nbodyq'}, 'n03', [k for k, v in r.files().items() if many.get(k) != v], r)
    r = Run('e6 drag', ['wait 500', 'swipe 400 430 400 470 100', 'wait 1200'] + typ('q') + ['wait 11000'], TWO)
    only(r, TWO, 'e6 a finger that moved 40 px opens no note')
    r = Run('e6 first', ['wait 500', 'swipe 200 600 600 600 200', 'wait 900', 'snap s'], TWO)
    check('e6 swipe right on the list does nothing', r.exit is None and 's' in r.snap, 'still there', r.exit, r)
    r = Run('e6 back', BACK, TWO)
    check('e6 Back on the list ends with 0', r.exit == 0, 0, r.exit, r)
    r = Run('e6 ro', OPEN + ['look a', 'wait 300'] + typ('q') + ['look b'], {'a.txt': ZOO['100 kB']})
    r0 = Run('e6 rw', OPEN + ['look a'], {'a.txt': ZOO['100 kB'][:4096]})
    check('e6 a note that is too long shows a message', common.pic_diff(r.shots['a'], r0.shots['a'], 40, 1400) != '' and r.files()['a.txt'] == ZOO['100 kB'], run=r)


def s11_remove():
    """Long press on a note in the list opens the remove box; only Remove removes that note."""
    held = {}
    r = Run('s11 box', ['wait 500', 'look before', 'down 400 300', 'wait 700', 'look box', lambda q: held.update(q.files()), 'up', 'wait 300', 'look lift'], TWO)
    check('s11 long press opens a box and removes nothing yet', common.pic_diff(r.shots['before'], r.shots['box'], 40) != '' and held == TWO and r.clean, TWO, held, r)
    check('s11 lifting the holding finger leaves the box, not the editor', common.pic_diff(r.shots['box'], r.shots['lift'], 40) == '' and r.clean, 'same page', r.out[-3:], r)
    r = Run('s11 remove', ['wait 500', 'down 400 300', 'wait 700', 'up', 'wait 300', 'tap 649 575', 'wait 900'], TWO)
    only(r, {'b.txt': b'other note'}, 's11 Remove removes the long-pressed note and keeps the other')
    r = Run('s11 second', ['wait 500', 'down 400 480', 'wait 700', 'up', 'wait 300', 'tap 649 759', 'wait 900'], TWO)
    only(r, {'a.txt': OLD}, 's11 the box belongs to the note that was held')
    r = Run('s11 cancel', ['wait 500', 'look before', 'down 400 300', 'wait 700', 'up', 'wait 300', 'tap 871 575', 'wait 700', 'look after'], TWO)
    check('s11 Cancel closes the box and keeps both notes', r.files() == TWO and common.pic_diff(r.shots['before'], r.shots['after'], 40) == '' and r.clean, TWO, r.files(), r)
    r = Run('s11 outside', ['wait 500', 'look before', 'down 400 300', 'wait 700', 'up', 'wait 300', 'tap 300 1200', 'wait 700', 'look after'], TWO)
    check('s11 a tap elsewhere closes the box and keeps both notes', r.files() == TWO and common.pic_diff(r.shots['before'], r.shots['after'], 40) == '' and r.clean, TWO, r.files(), r)
    r = Run('s11 swipe', ['wait 500', 'look before', 'down 400 300', 'wait 700', 'up', 'wait 300', 'swipe 60 600 440 610 200', 'wait 700', 'look after'], TWO)
    check('s11 swipe right closes the box, not the app', r.exit is None and r.files() == TWO and common.pic_diff(r.shots['before'], r.shots['after'], 40) == '' and r.clean, TWO, (r.exit, r.files()), r)
    moved = {}
    r = Run('s11 moved', ['wait 500', 'down 400 300', 'wait 700', 'up', 'wait 300', 'down 649 575', 'wait 50', 'move 720 578', 'wait 50', 'up', 'wait 700',
                          lambda q: moved.update(q.files()), 'tap 871 575', 'wait 600'], TWO)
    check('s11 a finger that moved on Remove removes nothing', moved == TWO and r.files() == TWO and r.clean, TWO, (moved, r.files()), r)
    r = Run('s11 drag', ['wait 500', 'look before', 'down 400 300', 'wait 200', 'move 400 450', 'wait 600', 'up', 'wait 500', 'look after'], TWO)
    check('s11 a finger that moved before 600 ms opens no box or note', r.files() == TWO and common.pic_diff(r.shots['before'], r.shots['after'], 40) == '' and r.exit is None and r.clean, TWO, r.files(), r)


# ---- main ----------------------------------------------------------------------------------------------------------------

def build_plain():
    src = os.path.join(WORK, 'stop.c')
    with open(src, 'w') as f:
        f.write(STOP)
    b = 'build/simapp-notes'
    for cmd in (['cc', '-dynamiclib', '-w', '-o', STOPLIB, src],
                ['cc', '-std=gnu11', '-O1', '-w', f'-DINK_SIM_FONT_DIR="{ROOT}/third_party/inkwell-1.2.0/fonts"', '-DINK_APP="notes.c"', '-DINK_APP_NAME="notes"', '-Isim/shim', '-I.',
                 '-I../desk', f'-I{b}/src/ui', f'-I{b}/third_party/stb', '-o', STOPAPP, 'sim/sim-app.c', '-lm']):
        p = subprocess.run(cmd, cwd=APPS, capture_output=True, text=True)
        if p.returncode:
            sys.exit(p.stderr[-2000:])


def main():
    if not os.path.exists(APP):
        print(f'{APP} is missing: run ./build.sh simapp notes')
        return 2
    build_plain()
    discover()
    if 'del' not in KEYS:
        print('FAIL no keys on the page of a new note')
        return 1
    words = sys.argv[1:]
    for n, fn in list(globals().items()):
        if re.match(r'[se]\d+_', n) and (not words or n.startswith(tuple(words))):
            t = time.time()
            fn()
            print(f'{n}: {time.time() - t:.1f} s', flush=True)
    if FAILS:
        common.keep_work(WORK)
        print('outputs in ' + WORK)
    print(f'{CHECKS} checks, {len(FAILS)} failed')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
