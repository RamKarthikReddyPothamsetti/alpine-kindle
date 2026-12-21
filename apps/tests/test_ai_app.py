#!/usr/bin/env python3
"""Tests of the Kindle AI chat app (apps/ai/ai.c, apps/ai/json.h) against the contract apps/SPEC-ai.md.

A fake Mac of our own speaks the JSON lines in a thread on 127.0.0.1; the app runs on the Mac stand-in
(apps/out/sim-ai). Standard library only; needs cc for the JSON header harness and the text finder.
--only NAME runs groups whose name contains NAME.
"""
import argparse
import json
import os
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
APPS = os.path.join(ROOT, 'apps')
SIM = os.path.abspath(os.environ.get('AI_SIM') or os.path.join(APPS, 'out', 'sim-ai'))
SHELL_DIR = os.path.join(ROOT, 'desk', 'out')
STB = os.path.join(ROOT, 'third_party', 'inkwell-1.2.0', 'third_party', 'stb')
FONTS = os.path.join(ROOT, 'third_party', 'inkwell-1.2.0', 'fonts')
WORK = os.path.join(ROOT, '.tmp')
SW, SH, BAR, AW, AH = 1072, 1448, 40, 1072, 1408
FIELD_Y_APP = 1408 - 138
VIEW_TOP_APP = 160
T0 = 1797588720

FONT_UI = os.path.join(FONTS, 'Inter-Regular.ttf')
FONT_BOLD = os.path.join(FONTS, 'Inter-SemiBold.ttf')
FONT_SERIF_BOLD = os.path.join(FONTS, 'Cormorant-Bold.ttf')
FONT_MONO = os.path.join(FONTS, 'JetBrainsMono-Regular.ttf')

CHECK_COUNT = 0
FAILS = []


def check(name, ok, detail=''):
    global CHECK_COUNT
    CHECK_COUNT += 1
    if not ok:
        FAILS.append((name, str(detail)))
        print('FAIL ' + name + (': ' + str(detail) if detail != '' else ''), flush=True)
    return bool(ok)


def new_root():
    os.makedirs(WORK, exist_ok=True)
    r = tempfile.mkdtemp(prefix='ai-test-', dir=WORK)
    for d in ('tmp', 'mnt/us/linux', 'mnt/us/linux/ai', 'dumps'):
        os.makedirs(os.path.join(r, d), exist_ok=True)
    return r


def drop_roots(roots):
    for r in roots:
        shutil.rmtree(r, ignore_errors=True)


# ---- fake Mac over a real TCP socket --------------------------------------------------------------------------------

class Conn:
    def __init__(self, sock):
        self.s = sock
        self.buf = bytearray()
        self.eof = False
        sock.settimeout(0.02)

    def send(self, data):
        if isinstance(data, str):
            data = data.encode()
        try:
            self.s.sendall(data)
            return True
        except OSError:
            self.eof = True
            return False

    def line(self, timeout=2.0, stop=None):
        end = time.time() + timeout
        while True:
            i = self.buf.find(b'\n')
            if i >= 0:
                out = bytes(self.buf[:i])
                del self.buf[:i + 1]
                return out
            if self.eof:
                return None
            if time.time() >= end or (stop is not None and stop.is_set()):
                raise TimeoutError
            try:
                d = self.s.recv(65536)
                if not d:
                    self.eof = True
                else:
                    self.buf.extend(d)
            except (socket.timeout, BlockingIOError):
                pass
            except OSError:
                self.eof = True

    def close(self):
        try:
            self.s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.s.close()

    def wait_eof(self, timeout=0.4, stop=None):
        end = time.time() + timeout
        while time.time() < end and not (stop is not None and stop.is_set()):
            if self.eof:
                return True
            try:
                d = self.s.recv(4096)
                if not d:
                    self.eof = True
                    return True
                self.buf.extend(d)
            except (socket.timeout, BlockingIOError):
                pass
            except OSError:
                self.eof = True
                return True
        return self.eof


def accept_conn(listener, timeout=2.0, stop=None):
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


def jline(obj, ensure_ascii=False):
    return (json.dumps(obj, ensure_ascii=ensure_ascii, separators=(',', ':')) + '\n').encode()


def run_sim(script, handler=None, root=None, listen=True, timeout=12.0, env_extra=None):
    if root is None:
        root = new_root()
    res = {'root': root}
    stop = threading.Event()
    listener = None
    if listen:
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(('127.0.0.1', 0))
        listener.listen(16)
        listener.settimeout(0.05)
        port = listener.getsockname()[1]
    else:
        port = 18082
    env = dict(os.environ, SIM_ROOT=root, INK_SHELL_DIR=SHELL_DIR, INK_AI_PORT=str(port), SIM_SOCK_MS='2')
    if env_extra:
        env.update(env_extra)
    errs = []

    def serve():
        try:
            if handler:
                handler(listener, root, res, stop)
        except Exception as e:
            import traceback
            errs.append(traceback.format_exc())

    th = threading.Thread(target=serve, daemon=True)
    if handler:
        th.start()
    t0 = time.monotonic()
    try:
        p = subprocess.Popen([SIM], cwd=root, env=env, stdin=subprocess.PIPE,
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
    elapsed = time.monotonic() - t0
    stop.set()
    if handler:
        th.join(1.0)
    if listener:
        try:
            listener.close()
        except OSError:
            pass
    res.update(rc=p.returncode, out=out.decode('utf-8', 'replace'), err=err.decode('utf-8', 'replace'),
               timeout=timed_out, elapsed=elapsed)
    if errs:
        res['handler_err'] = errs
    return res


def case_ok(res, name='case'):
    ok = (res.get('rc') == 0 and not res.get('timeout') and 'handler_err' not in res and
          'AddressSanitizer' not in res.get('err', '') and 'UndefinedBehaviorSanitizer' not in res.get('err', '') and
          'runtime error' not in res.get('err', '') and 'sim:' not in res.get('err', ''))
    detail = f"rc={res.get('rc')} timeout={res.get('timeout')} h={res.get('handler_err')} err={res.get('err', '')[-400:]}"
    check(name + ': exits cleanly', ok, detail)
    return ok


def refreshes(out):
    r = []
    for l in out.splitlines():
        if l.startswith('refresh '):
            d = {}
            for t in l.split()[1:]:
                k, v = t.split('=')
                d[k] = v if k in ('wf',) else int(v)
            r.append(d)
    return r


def pgm(path):
    try:
        data = open(path, 'rb').read()
    except OSError:
        return None
    head, px = data.split(b'\n', 3)[0:1], None
    parts = data.split(b'\n', 3)
    if len(parts) < 4 or parts[0] != b'P5' or parts[1] != b'1072 1448' or parts[2] != b'255':
        # PGM header has only two newlines before data: P5\n1072 1448\n255\n
        m = re.match(rb'P5\s+(\d+)\s+(\d+)\s+(\d+)\s', data)
        if not m or int(m[1]) != SW or int(m[2]) != SH or int(m[3]) != 255:
            return None
        px = data[m.end():]
    else:
        px = data[data.find(b'255\n') + 4:]
    return px if px is not None and len(px) == SW * SH else None


def dark_box_in(px, x0, y0, x1, y1, thresh=250):
    pts = []
    for y in range(y0, y1):
        row = px[y * SW + x0:y * SW + x1]
        for i, v in enumerate(row):
            if v < thresh:
                pts.append((x0 + i, y))
    if not pts:
        return None
    return (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))


def box_overlap(a, b):
    return not (a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0] or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1])


# ---- text finder (C, stb_truetype) ----------------------------------------------------------------------------------

FINDER_C = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define STB_TRUETYPE_IMPLEMENTATION
#define STBTT_STATIC
#include "stb_truetype.h"
#define SW 1072
#define SH 1448
static unsigned char scr[SH][SW];
static char last[2000];
static long cnt[256];
static int nextc(const unsigned char **s) {
    const unsigned char *p = *s; int c = *p++, n = 0;
    if (c >= 0xF0) c &= 7, n = 3; else if (c >= 0xE0) c &= 15, n = 2; else if (c >= 0xC0) c &= 31, n = 1;
    while (n-- && (*p & 0xC0) == 0x80) c = (c << 6) | (*p++ & 63);
    *s = p; return c;
}
int main(int argc, char **argv) {
    if (argc < 2) return 2;
    stbtt_fontinfo fi;
    FILE *ff = fopen(argv[1], "rb");
    if (!ff) return 2;
    fseek(ff, 0, SEEK_END); long fn = ftell(ff); rewind(ff);
    unsigned char *fb = malloc(fn);
    if (fread(fb, 1, fn, ff) != (size_t)fn || !stbtt_InitFont(&fi, fb, 0)) return 2;
    fclose(ff);
    char line[12000];
    while (fgets(line, sizeof line, stdin)) {
        char *dump = strtok(line, "\t"), *pxs = strtok(0, "\t"), *inks = strtok(0, "\t"), *hex = strtok(0, "\t\r\n"), *mode = strtok(0, "\t\r\n");
        if (!dump || !pxs || !inks || !hex) return 2;
        int pure = mode && mode[0] == 'p';
        int px = atoi(pxs), ink = (int)strtol(inks, 0, 16);
        if (strcmp(dump, last)) {
            FILE *f = fopen(dump, "rb");
            int w, h, d;
            if (!f || fscanf(f, "P5 %d %d %d", &w, &h, &d) != 3 || w != SW || h != SH || d != 255) return 3;
            int c0 = fgetc(f); (void)c0;
            if (fread(scr, 1, sizeof scr, f) != sizeof scr) return 3;
            fclose(f);
            memset(cnt, 0, sizeof cnt);
            for (int i = 0; i < SW * SH; i++) cnt[scr[0][i]]++;
            snprintf(last, sizeof last, "%s", dump);
        }
        unsigned char txt[4000]; int tn = 0;
        for (char *h = hex; h[0] && h[1]; h += 2) { unsigned v; sscanf(h, "%2x", &v); txt[tn++] = (unsigned char)v; }
        txt[tn] = 0;
        static unsigned char cv[300][4000];
        for (int y = 0; y < 300; y++) memset(cv[y], 255, 4000);
        int pen = 10, x0 = 4000, x1 = -1, y0 = 300, y1 = -1;
        float sc = stbtt_ScaleForPixelHeight(&fi, px);
        const unsigned char *tp = txt;
        while (*tp) {
            int c = nextc(&tp), adv, lsb;
            stbtt_GetCodepointHMetrics(&fi, c, &adv, &lsb);
            int gw, gh, gox, goy;
            unsigned char *bm = stbtt_GetCodepointBitmap(&fi, sc, sc, c, &gw, &gh, &gox, &goy);
            if (bm) {
                for (int j = 0; j < gh; j++) for (int i = 0; i < gw; i++) {
                    int a = bm[j * gw + i], x = pen + gox + i, y = 110 + goy + j;
                    if (!a || x < 0 || x >= 4000 || y < 0 || y >= 300) continue;
                    if (pure && a <= 110) continue;
                    unsigned char v = pure ? (unsigned char)ink : (unsigned char)(cv[y][x] + (ink - cv[y][x]) * a / 255);
                    cv[y][x] = v;
                    if (v != 255) { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
                }
                stbtt_FreeBitmap(bm, 0);
            }
            pen += (int)(adv * sc + 0.5f);
        }
        if (mode && mode[0] == 'b') { /* the talk's letters: snapped to black and white (ai.c, talk_ink) */
            int a0 = x0, a1 = x1, b0 = y0, b1 = y1;
            x0 = 4000, x1 = -1, y0 = 300, y1 = -1;
            for (int y = b0; y <= b1; y++) for (int x = a0; x <= a1; x++) {
                cv[y][x] = cv[y][x] < 235 ? 0 : 255;
                if (!cv[y][x]) { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
            }
        }
        if (x1 < 0) { printf("0\n"); fflush(stdout); continue; }
        int w = x1 - x0 + 1, h = y1 - y0 + 1, ax = x0, ay = y0;
        long few = 1L << 40;
        for (int y = y0; y <= y1; y++) for (int x = x0; x <= x1; x++)
            if (cnt[cv[y][x]] < few) few = cnt[cv[y][x]], ax = x, ay = y;
        printf("n");
        int n = 0;
        if (few) for (int y = ay - y0; y + (y1 - ay) < SH; y++) {
            unsigned char *s = scr[y] + (ax - x0), *e = scr[y] + SW - (x1 - ax), *m;
            while (s < e && (m = memchr(s, cv[ay][ax], (size_t)(e - s)))) {
                int x = (int)(m - scr[y]) - (ax - x0), ok = 1;
                for (int k = 0; ok && k < h; k++)
                    if (memcmp(scr[y - (ay - y0) + k] + x, &cv[y0 + k][x0], (size_t)w)) ok = 0;
                if (ok) { printf(" %d %d %d %d", x, y - (ay - y0), w, h); n++; }
                s = m + 1;
            }
        }
        if (!n) printf(" none");
        printf("\n"); fflush(stdout);
    }
    return 0;
}
'''

_finder = None


def finder_path():
    global _finder
    if _finder:
        return _finder
    d = os.path.join(WORK, 'ai-finder')
    os.makedirs(d, exist_ok=True)
    src = os.path.join(d, 'findtext.c')
    exe = os.path.join(d, 'findtext')
    if not os.path.exists(exe) or os.path.getmtime(exe) < os.path.getmtime(__file__):
        open(src, 'w').write(FINDER_C)
        p = subprocess.run(['cc', '-O2', '-I', STB, '-o', exe, src], capture_output=True, text=True)
        if p.returncode:
            raise RuntimeError(p.stderr)
    _finder = exe
    return exe


def find_text_boxes(dump, font, px, text, ink='00', mode='a'):
    hx = text.encode('utf-8').hex()
    q = f'{dump}\t{px}\t{ink}\t{hx}\t{mode}\n'
    p = subprocess.run([finder_path(), font], input=q, capture_output=True, text=True, timeout=10)
    if p.returncode or not p.stdout.startswith('n'):
        return None
    out = []
    parts = p.stdout.strip().split()[1:]
    if parts == ['none']:
        return find_text_boxes(dump, font, px, text, ink, 'b') if mode == 'a' else out
    for i in range(0, len(parts), 4):
        out.append(tuple(int(x) for x in parts[i:i + 4]))
    return out


def find_one(dump, font, px, text, ink='00', label=None, mode='a'):
    b = find_text_boxes(dump, font, px, text, ink, mode)
    name = label or f'text {text!r} ({os.path.basename(font)} {px})'
    if not check(name + ': drawn', b is not None and len(b) >= 1, b):
        return None
    return b[0]


def check_boxes(name, boxes, region=None):
    ok = True
    for b in boxes:
        if b[0] < 0 or b[1] < 0 or b[0] + b[2] > SW or b[1] + b[3] > SH:
            ok = False
        if region:
            x0, y0, x1, y1 = region
            if b[0] < x0 or b[1] < y0 or b[0] + b[2] > x1 or b[1] + b[3] > y1:
                ok = False
    check(name, ok, (boxes, region))
    return ok


def check_no_overlap(name, boxes):
    bad = []
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            if box_overlap(boxes[i], boxes[j]):
                bad.append((boxes[i], boxes[j]))
    check(name, not bad, bad)


# ---- JSON header harness --------------------------------------------------------------------------------------------

JSON_C = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "ai/json.h"
static void hex(const jstr *s) {
    if (!s->p) { printf("-"); return; }
    for (int i = 0; i < s->n; i++) printf("%02x", (unsigned char)s->p[i]);
    if (!s->n) printf("empty");
}
int main(void) {
    char *line = 0; size_t cap = 0; ssize_t n;
    while ((n = getline(&line, &cap, stdin)) > 0) {
        while (n && (line[n - 1] == '\n' || line[n - 1] == '\r')) line[--n] = 0;
        jmsg m;
        if (j_parse_msg(line, (int)n, &m)) { printf("bad\n"); fflush(stdout); continue; }
        printf("%d", m.kind);
        if (m.kind == J_MSG_LIST) { printf(" %d", m.ntalks); for (int i = 0; i < m.ntalks; i++) { printf(" "); hex(&m.talks[i].id); printf(" "); hex(&m.talks[i].title); printf(" %lld", m.talks[i].when); } }
        else if (m.kind == J_MSG_TALK) { printf(" "); hex(&m.id); printf(" "); hex(&m.title); printf(" %d %d", m.nturns, m.more); for (int i = 0; i < m.nturns; i++) { printf(" %d ", m.turns[i].who); hex(&m.turns[i].text); } }
        else if (m.kind == J_MSG_PIECE) { printf(" "); hex(&m.id); printf(" "); hex(&m.text); }
        else if (m.kind == J_MSG_DONE) { printf(" "); hex(&m.id); printf(" %d ", m.ok); hex(&m.why); }
        else if (m.kind == J_MSG_SAY) { printf(" "); hex(&m.text); }
        printf("\n"); fflush(stdout);
        jmsg_free(&m);
    }
    return 0;
}
'''

_json_exe = None


def json_exe():
    global _json_exe
    if _json_exe:
        return _json_exe
    d = os.path.join(WORK, 'ai-json')
    os.makedirs(d, exist_ok=True)
    src = os.path.join(d, 'harness.c')
    exe = os.path.join(d, 'harness')
    if not os.path.exists(exe) or os.path.getmtime(exe) < os.path.getmtime(__file__):
        open(src, 'w').write(JSON_C)
        p = subprocess.run(['cc', '-std=gnu11', '-Wall', '-Wextra', '-I', APPS, '-o', exe, src], capture_output=True, text=True)
        if p.returncode:
            raise RuntimeError(p.stderr)
    _json_exe = exe
    return exe


def json_probe(lines):
    data = b'\n'.join(x if isinstance(x, bytes) else x.encode('utf-8') for x in lines) + b'\n'
    p = subprocess.run([json_exe()], input=data, capture_output=True, timeout=10)
    if p.returncode:
        raise RuntimeError(p.stderr)
    return p.stdout.decode('utf-8', 'replace').splitlines()


def hx(s):
    return s.encode('utf-8').hex() or 'empty'


# ---- test groups ---------------------------------------------------------------------------------------------------

def t_json(S):
    S.begin('json')
    cases = [
        # (input, expected)
        ('{"is":"list","talks":[{"id":"a","title":"T","when":12,"extra":{"x":[true,false,null,-1.5e2]}}],"other":"x"}',
         f'1 1 {hx("a")} {hx("T")} 12'),
        ('{"is":"talk","id":"i","title":"t","turns":[{"who":"me","text":"q"},{"who":"ai","text":"a"}],"more":true,"z":1}',
         f'2 {hx("i")} {hx("t")} 2 1 0 {hx("q")} 1 {hx("a")}'),
        ('{"is":"talk","id":"i","title":"t","turns":[]}',
         f'2 {hx("i")} {hx("t")} 0 0'),
        ('{"is":"piece","id":"i","text":"hi"}', f'3 {hx("i")} {hx("hi")}'),
        ('{"is":"done","id":"i","ok":false,"why":"No network"}', f'4 {hx("i")} 0 {hx("No network")}'),
        ('{"is":"done","id":"i","ok":true,"why":""}', f'4 {hx("i")} 1 empty'),
        ('{"is":"say","text":"hello"}', f'5 {hx("hello")}'),
        ('{"is":"weird","text":1,"a":[{"b":true}]}', '0'),
        # escapes: quote, slash, backslash, controls, surrogate pair
        ('{"is":"say","text":"a\\"b\\/c\\\\d\\b\\f\\n\\r\\te\\u00e9\\ud83d\\ude00"}',
         '5 ' + hx('a"b/c\\d\b\f\n\r\teé😀')),
        # raw UTF-8
        ('{"is":"say","text":"héllo 😀 中文"}', '5 ' + hx('héllo 😀 中文')),
        # \u0000 decodes to a NUL byte, length kept
        ('{"is":"say","text":"a\\u0000b"}', '5 ' + hx('a\x00b')),
        # keys in odd order and unknown keys skipped
        ('{"extra":123,"text":"ok","is":"say"}', '5 ' + hx('ok')),
        # numbers in skipped values
        ('{"is":"x","n":-0.0e+10,"true":true,"false":false,"null":null}', '0'),
        # bad ones
        ('{"is":"say","text":"\\ud800"}', 'bad'),
        ('{"is":"say","text":"\\udc00"}', 'bad'),
        ('{"is":"say","text":"\\ud83d\\u0041"}', 'bad'),
        ('{"is":"say","text":"\\x41"}', 'bad'),
        ('{"is":"say","text":"\\u12"}', 'bad'),
        ('{"is":"say","text":"a\x01b"}', 'bad'),
        (b'{"is":"say","text":"\xc0\x80"}', 'bad'),
        (b'{"is":"say","text":"\xed\xa0\x80"}', 'bad'),
        (b'{"is":"say","text":"\xf4\x90\x80\x80"}', 'bad'),
        ('{"is":"say","text":"a",}', 'bad'),
        ('{"is":"say","text":"a"} x', 'bad'),
        ('[]', 'bad'),
        ('{"is":"say"}', 'bad'),
        ('{"is":"say","text":1}', 'bad'),
        ('{"is":"say","text":"a","is":"say"}', 'bad'),
        ('{"is":1}', 'bad'),
        ('{"is":"list","talks":[{"id":"a","title":"b"}]}', 'bad'),
        ('{"is":"list","talks":[{"id":"a","title":"b","when":01}]}', 'bad'),
        ('{"is":"list","talks":[{"id":"a","title":"b","when":1e3}]}', 'bad'),
        ('{"is":"list","talks":[{"id":"a","title":"b","when":true}]}', 'bad'),
        ('{"is":"list","talks":{}}', 'bad'),
        ('{"is":"talk","id":"a","title":"b","turns":[{"who":"you","text":"x"}]}', 'bad'),
        ('{"is":"talk","id":"a","title":"b","turns":[{"who":"me"}]}', 'bad'),
        ('{"is":"talk","id":"a","title":"b","turns":[],"more":"yes"}', 'bad'),
        ('{"is":"done","id":"i","ok":1,"why":""}', 'bad'),
        ('{"is":"done","id":"i","ok":true}', 'bad'),
        ('{"is":"piece","id":"i","text":"ok"', 'bad'),
        ('', 'bad'),
        ('{"is":"say","text":"a"', 'bad'),
        ('{"is":"say","text":"a","x":tru}', 'bad'),
        ('  {"is":"say","text":" ws "}  ', '5 ' + hx(' ws ')),
        ('{"is":"list","talks":[{"id":"a","title":"b","when":-5}]}', f'1 1 {hx("a")} {hx("b")} -5'),
    ]
    got = json_probe([c[0] for c in cases])
    for (src, want), g in zip(cases, got):
        check(f'json: {src[:60]!r}', g == want, f'want {want!r} got {g!r}')
    # 200 talks accepted, 201 rejected
    talks = ','.join('{"id":"%d","title":"t","when":%d}' % (i, i) for i in range(200))
    talks2 = talks + ',{"id":"200","title":"t","when":200}'
    g = json_probe(['{"is":"list","talks":[' + talks + ']}', '{"is":"list","talks":[' + talks2 + ']}'])
    check('json: 200 talks accepted', g[0].startswith('1 200 '), g[0][:30])
    check('json: 201 talks rejected', g[1] == 'bad', g[1])
    # trailing / leading ws and unknown fields on each message
    g = json_probe(['{"is":"piece","id":"i","text":"x","extra":{"deep":[1,2,3]}}'])
    check('json: unknown nested object skipped', g[0] == f'3 {hx("i")} {hx("x")}', g)


def t_list_messages(S):
    S.begin('list_messages')
    root = new_root()
    try:
        dump = os.path.join(root, 'dumps', 'list.pgm')
        script = f'wait 150\ndump {dump}\nwait 100\n'
        def srv(listener, rootp, res, stop):
            c = accept_conn(listener, 2, stop)
            res['l1'] = c.line(2, stop)
            res['l2'] = c.line(2, stop)
            c.send(jline({'is': 'list', 'talks': [
                {'id': 'a', 'title': 'First talk', 'when': T0},
                {'id': 'b', 'title': 'Café naïve', 'when': T0 - 86400},
                {'id': 'c', 'title': 'A much longer title that will need to fit in one row cleanly', 'when': T0 - 172800},
            ]}))
            c.wait_eof(0.5)
        x = run_sim(script, srv, root=root)
        check('hello is first', x.get('l1') == b'{"do":"hello","v":1}', x.get('l1'))
        check('list follows hello', x.get('l2') == b'{"do":"list"}', x.get('l2'))
        px = pgm(dump)
        check('list dump exists', px is not None)
        boxes = []
        if px:
            for text, font, pxs in [('First talk', FONT_BOLD, 36), ('Café naïve', FONT_BOLD, 36)]:
                b = find_one(dump, font, pxs, text)
                if b:
                    boxes.append(b)
            check_boxes('list texts inside screen', boxes)
            check_no_overlap('list texts do not overlap', boxes)
            check('list New talk button drawn by hand on the title line',
                  dark_box_in(px, 786, 80, 1016, 158, 160) is not None)
            for text in ('First talk', 'Café naïve'):
                b = find_text_boxes(dump, FONT_BOLD, 36, text)
                check(f'list row {text!r} below header and above bottom', bool(b) and all(190 <= q[1] < SH - 20 for q in b), b)
        case_ok(x, 'list_messages')
    finally:
        drop_roots([root])

    # tap New talk, a talk row, and swipe right to leave
    root = new_root()
    try:
        got = []
        def srv(listener, rootp, res, stop):
            c = accept_conn(listener, 2, stop)
            c.line(2, stop); c.line(2, stop)
            c.send(jline({'is': 'list', 'talks': [{'id': 'a', 'title': 'Alpha', 'when': T0}]}))
            lines = []
            end = time.time() + 3
            while time.time() < end and not stop.is_set():
                try:
                    l = c.line(0.1, stop)
                except TimeoutError:
                    continue
                if l is None:
                    break
                lines.append(l.decode())
                if b'"do":"open"' in l:
                    c.send(jline({'is': 'talk', 'id': 'a', 'title': 'Alpha', 'turns': [{'who': 'me', 'text': 'Hello'}, {'who': 'ai', 'text': 'Answer here'}]}))
                if b'"do":"new"' in l:
                    c.send(jline({'is': 'talk', 'id': 'n', 'title': 'New talk', 'turns': []}))
            res['lines'] = lines
        # row 0 app y 284..416 -> real 324..456; New talk app 168..272 -> real 208..312
        script = 'wait 200\ntap 300 282\nwait 300\nswipe 60 700 950 700 300\nwait 300\ntap 900 119\nwait 300\nswipe 60 700 950 700 300\nwait 200\nswipe 60 700 950 700 300\nwait 200\n'
        x = run_sim(script, srv, root=root)
        lines = x.get('lines', [])
        check('tap talk row sends open', any(l == '{"do":"open","id":"a"}' for l in lines), lines[:10])
        check('tap New talk sends new', any(l == '{"do":"new"}' for l in lines), lines[:10])
        check('swipe right on list exits 0', x.get('rc') == 0 and not x.get('timeout'), x.get('rc'))
        case_ok(x, 'list actions')
    finally:
        drop_roots([root])

    # Back (a swipe right that lands at the left edge) on the first screen ends the app with 0
    root = new_root()
    try:
        dump = os.path.join(root, 'dumps', 'after_back.pgm')
        script = f'wait 250\nswipe 60 600 750 600 200\nwait 200\ndump {dump}\nwait 100\n'
        x = run_sim(script, list_server([{'id': 'a', 'title': 'Alpha', 'when': T0}]), root=root)
        check('Back on the talk list ends the app with 0',
              x.get('rc') == 0 and not x.get('timeout') and not os.path.exists(dump) and 'end' not in x.get('out', '').splitlines(),
              (x.get('rc'), x.get('timeout'), os.path.exists(dump), x.get('err', '')[-200:]))
        case_ok(x, 'list back')
    finally:
        drop_roots([root])


def t_talk_draw_fonts(S):
    S.begin('talk_fonts')
    root = new_root()
    try:
        dump = os.path.join(root, 'dumps', 'talk.pgm')
        msg = {
            'is': 'talk', 'id': 't1', 'title': 'Font Talk',
            'turns': [
                {'who': 'me', 'text': 'My question in bold'},
                {'who': 'ai', 'text': '# Head line\nPlain answer line with words\n- list item one\n1. numbered item\n    code line here'},
            ]}
        def srv(listener, rootp, res, stop):
            c = accept_conn(listener, 2, stop); c.line(2, stop); c.line(2, stop)
            c.send(jline({'is': 'list', 'talks': [{'id': 't1', 'title': 'Font Talk', 'when': T0}]}))
            l = c.line(2, stop)
            res['open'] = l
            c.send(jline(msg))
            c.wait_eof(0.5)
        script = f'wait 150\ntap 300 282\nwait 300\ndump {dump}\nwait 100\n'
        x = run_sim(script, srv, root=root)
        check('open line exact', x.get('open') == b'{"do":"open","id":"t1"}', x.get('open'))
        px = pgm(dump)
        boxes = []
        if check('talk dump exists', px is not None):
            # header title and robot drawn by hand on the title line
            check('header title drawn by hand at top', dark_box_in(px, 140, 60, 270, 150, 160) is not None)
            check('robot sits on the title line', dark_box_in(px, 460, 60, 590, 190, 160) is not None)
            # question bold
            bq = find_one(dump, FONT_BOLD, 34, 'My question in bold')
            if bq: boxes.append(bq); check_boxes('question in body', [bq], (0, 200, SW, 1310))
            # answer normal 34
            ba = find_one(dump, FONT_UI, 34, 'Plain answer line with words')
            if ba: boxes.append(ba); check_boxes('answer in body', [ba], (0, 200, SW, 1310))
            # heading cormorant bold 44
            bh = find_one(dump, FONT_BOLD, 36, 'Head line')
            if bh: boxes.append(bh); check_boxes('heading in body', [bh], (0, 200, SW, 1310))
            # code mono 29
            bc = find_one(dump, FONT_MONO, 29, 'code line here')
            if bc: boxes.append(bc); check_boxes('code in body', [bc], (0, 200, SW, 1310))
            # list items
            bl = find_one(dump, FONT_UI, 34, 'list item one')
            if bl: boxes.append(bl)
            bn = find_one(dump, FONT_UI, 34, 'numbered item')
            if bn: boxes.append(bn)
            check_no_overlap('talk texts do not overlap', boxes)
            if bq:
                # the drawn bubble has a top line above the question and a tail at the right
                qy = bq[1]
                line_found = False
                for y in range(max(200, qy - 60), qy):
                    row = px[y * SW + 500:y * SW + 1024]
                    if sum(1 for v in row if v < 160) > 250 and any(v < 160 for v in row[460:]):
                        line_found = True
                check('drawn bubble around his question', line_found, bq)
            # field placeholder at bottom
            bf = find_one(dump, FONT_UI, 32, 'Type a question', '40')
            if bf: check_boxes('field placeholder in field bar', [bf], (0, 1310, SW, SH))
        case_ok(x, 'talk_fonts')
    finally:
        drop_roots([root])


_KEYS = None


KEYS_UP = 4 * (96 - 88)  # keys are 96 px high since 20 Dec 2026 (the boxes below were made for 88): the keyboard starts 4 rows of 8 px higher


def get_keys():
    global _KEYS
    if _KEYS:
        return _KEYS
    keys = {}
    for _ in range(4):
        root = new_root()
        try:
            dump = os.path.join(root, 'dumps', 'keys.pgm')
            def srv(listener, rootp, res, stop):
                c = accept_conn(listener, 2, stop); c.line(2, stop); c.line(2, stop)
                c.send(jline({'is': 'list', 'talks': [{'id': 'k', 'title': 'Keys', 'when': T0}]}))
                c.line(2, stop)
                c.send(jline({'is': 'talk', 'id': 'k', 'title': 'Keys', 'turns': [{'who': 'me', 'text': 'q'}, {'who': 'ai', 'text': 'a'}]}))
                c.wait_eof(0.5)
            script = f'wait 600\ntap 300 282\nwait 500\ntap 500 1350\nwait 500\nkeys\nwait 100\ndump {dump}\nwait 100\n'
            x = run_sim(script, srv, root=root)
            for l in x['out'].splitlines():
                m = re.match(r'^key (\S+) (\d+) (\d+) (\d+) (\d+)$', l)
                if m:
                    x0, y0, x1, y1 = map(int, m.groups()[1:])
                    keys[m.group(1)] = ((x0 + x1) // 2, (y0 + y1) // 2)
        finally:
            drop_roots([root])
        if len(keys) >= 40:
            break
    _KEYS = keys
    check('keys: keyboard opened over talk', len(keys) >= 40 and 'space' in keys and 'enter' in keys, len(keys))
    return keys


def type_script(keys, word, wait=30):
    return ''.join(f'tap {keys["space" if ch == " " else ch][0]} {keys["space" if ch == " " else ch][1]}\nwait {wait}\n' for ch in word)


def srv_open_talk(c, stop, talk, lines=None):
    for _ in range(2):
        l = c.line(2, stop)
        if lines is not None and l is not None:
            lines.append(l)
    if lines is not None:
        lines.append(talk)


def t_keys_ask_stop(S):
    S.begin('keys_ask')
    keys = get_keys()
    root = new_root()
    got = []
    try:
        # 1. type with space bar slide, backspace, hold delete; ask text exact
        dump = os.path.join(root, 'dumps', 'typed.pgm')
        def srv(listener, rootp, res, stop):
            c = accept_conn(listener, 2, stop); c.line(2, stop); c.line(2, stop)
            c.send(jline({'is': 'list', 'talks': [{'id': 't1', 'title': 'Keys Talk', 'when': T0}]}))
            c.line(2, stop)
            c.send(jline({'is': 'talk', 'id': 't1', 'title': 'Keys Talk', 'turns': [{'who': 'me', 'text': 'old q'}, {'who': 'ai', 'text': 'old a'}]}))
            while True:
                try:
                    l = c.line(2, stop)
                except TimeoutError:
                    break
                if l is None:
                    break
                got.append(l.decode())
                if b'"do":"ask"' in l:
                    c.send(jline({'is': 'piece', 'id': 't1', 'text': 'Answer begins'}))
                    c.wait_eof(1.0, stop)
                    return
            res['done'] = True
        script = ('wait 200\ntap 300 282\nwait 300\ntap 500 1350\nwait 250\n'
                  + type_script(keys, 'hi')
                  + type_script(keys, 'x')
                  + f'tap {keys["del"][0]} {keys["del"][1]}\nwait 120\n'
                  + type_script(keys, ' there')
                  + f'dump {dump}\nwait 80\n'
                  + f'tap {keys["enter"][0]} {keys["enter"][1]}\nwait 350\ndump {root}/dumps/answer.pgm\n'
                  + 'wait 300\n')
        x = run_sim(script, srv, root=root)
        asks = [json.loads(l) for l in got if '"do":"ask"' in l]
        check('ask sent after typing with delete and spaces', asks and asks[0].get('id') == 't1' and asks[0].get('text') == 'hi there', asks)
        px = pgm(dump)
        if check('typed dump exists', px is not None):
            b = find_one(dump, FONT_UI, 32, 'hi there', mode='p')
            if b: check_boxes('typed text in line box above keys', [b], (0, 718, SW, 798))  # entry_top 806 - TALK_LINE_H 96 + 8, 80 high
        # after ask: Answer begins findable, field shows Stop
        ans = os.path.join(root, 'dumps', 'answer.pgm')
        b = find_one(ans, FONT_UI, 34, 'Answer begins')
        if b: check_boxes('streamed piece text in view', [b], (0, 200, SW, 1310))
        apx = pgm(ans)
        check('Stop drawn beside thinking while answer comes',
              apx is not None and dark_box_in(apx, 380, 696, 560, 776, 160) is not None)
        case_ok(x, 'keys ask')
    finally:
        drop_roots([root])

    # 2. space bar slide moves cursor, hold delete repeats; Enter sends; Stop sends stop and keeps text
    root = new_root()
    try:
        got = []
        def srv2(listener, rootp, res, stop):
            c = accept_conn(listener, 2, stop); c.line(2, stop); c.line(2, stop)
            c.send(jline({'is': 'list', 'talks': [{'id': 't2', 'title': 'Stop Talk', 'when': T0}]}))
            c.line(2, stop)
            c.send(jline({'is': 'talk', 'id': 't2', 'title': 'Stop Talk', 'turns': []}))
            stopped = False
            end = time.time() + 5
            while time.time() < end and not stop.is_set():
                try:
                    l = c.line(0.2, stop)
                except TimeoutError:
                    continue
                if l is None:
                    break
                got.append(l.decode())
                if b'"do":"ask"' in l:
                    c.send(jline({'is': 'piece', 'id': 't2', 'text': 'Kept partial'}))
                if b'"do":"stop"' in l:
                    stopped = True
                    c.send(jline({'is': 'done', 'id': 't2', 'ok': False, 'why': 'Stopped by you'}))
            res['stopped'] = stopped
        sp = keys['space']
        script = ('wait 200\ntap 300 282\nwait 300\ntap 500 1350\nwait 250\n'
                  + type_script(keys, 'ab')
                  + f'down {sp[0]} {sp[1]}\nwait 30\nmove {sp[0] - 30} {sp[1]}\nwait 30\nup\nwait 150\n'
                  + type_script(keys, 'c')
                  + f'tap {keys["del"][0]} {keys["del"][1]}\nwait 120\n'
                  + f'tap {keys["enter"][0]} {keys["enter"][1]}\nwait 400\ndump {root}/dumps/stop.pgm\nwait 50\n'
                  + 'tap 500 1350\nwait 400\nwait 600\ndump ' + root + '/dumps/after_stop.pgm\nwait 100\n')
        x = run_sim(script, srv2, root=root)
        asks = [json.loads(l) for l in got if '"do":"ask"' in l]
        check('space slide moved cursor and delete removed c: acb -> ab', asks and asks[0].get('text') == 'ab', asks)
        check('Stop tap sends {"do":"stop"}', any(l.strip() == '{"do":"stop"}' for l in got), got)
        spx = pgm(os.path.join(root, 'dumps', 'stop.pgm'))
        check('Stop shown beside thinking while answer comes',
              spx is not None and dark_box_in(spx, 380, 430, 560, 510, 160) is not None)
        after = os.path.join(root, 'dumps', 'after_stop.pgm')
        apx = pgm(after)
        bp = find_one(after, FONT_UI, 34, 'Kept partial')
        if bp: check_boxes('partial answer kept after Stop', [bp], (0, 200, SW, 1310))
        check('Stop gone after done', apx is not None and dark_box_in(apx, 380, 430, 560, 510, 160) is None)
        bw = find_one(after, FONT_UI, 30, 'Stopped by you')
        if bw: check_boxes('done why notice shown in view', [bw], (0, 200, SW, 1310))
        case_ok(x, 'stop')
    finally:
        drop_roots([root])


def t_pieces_done_say(S):
    S.begin('pieces_done_say')
    root = new_root()
    try:
        got = []
        text = 'Streaming pieces assemble.'
        def srv(listener, rootp, res, stop):
            c = accept_conn(listener, 2, stop); c.line(2, stop); c.line(2, stop)
            c.send(jline({'is': 'list', 'talks': [{'id': 't1', 'title': 'Pieces', 'when': T0}]}))
            c.line(2, stop)
            c.send(jline({'is': 'talk', 'id': 't1', 'title': 'Pieces', 'turns': []}))
            while True:
                l = c.line(2, stop)
                if l is None:
                    break
                got.append(l.decode())
                if b'"do":"ask"' in l:
                    for ch in text:
                        c.send(jline({'is': 'piece', 'id': 't1', 'text': ch}))
                    c.send(jline({'is': 'done', 'id': 't1', 'ok': True, 'why': ''}))
                    c.send(jline({'is': 'say', 'text': 'Short notice here'}))
                    break
            c.wait_eof(1.0, stop)
        script = ('wait 200\ntap 300 282\nwait 300\ntap 500 1350\nwait 250\n'
                  + type_script(get_keys(), 'go')
                  + f'tap {get_keys()["enter"][0]} {get_keys()["enter"][1]}\n'
                  + f'wait 500\ndump {root}/dumps/pieces.pgm\nwait 100\n'
                  + f'tap 300 282\nwait 500\ndump {root}/dumps/expired.pgm\nwait 100\n')
        # second tap may be ignored; just use separate run for say expiry? here just first dump
        script = ('wait 200\ntap 300 282\nwait 300\ntap 500 1350\nwait 250\n'
                  + type_script(get_keys(), 'go')
                  + f'tap {get_keys()["enter"][0]} {get_keys()["enter"][1]}\n'
                  + f'wait 500\ndump {root}/dumps/pieces.pgm\nwait 5000\ndump {root}/dumps/expired.pgm\nwait 100\n')
        x = run_sim(script, srv, root=root)
        p1 = os.path.join(root, 'dumps', 'pieces.pgm')
        b = find_one(p1, FONT_UI, 34, text)
        if b: check_boxes('one-byte pieces assembled into one answer', [b], (0, 200, SW, 1310))
        p2 = os.path.join(root, 'dumps', 'expired.pgm')
        q1, q2 = pgm(p1), pgm(p2)
        hdiff = 0
        if q1 and q2:
            hdiff = sum(1 for y in range(60, 150) for x in range(140, 475) if q1[y * SW + x] != q2[y * SW + x])
        check('say shown in header', hdiff > 50, hdiff)
        check('say disappears after 5 s', q2 is not None and dark_box_in(q2, 140, 60, 270, 150, 160) is not None)
        check('piece edits all A2 (no GC16 after key close except clean)',
              any(r['wf'] == 'A2' for r in refreshes(x['out'])))
        case_ok(x, 'pieces_done_say')
    finally:
        drop_roots([root])

    # done false with why, done true with empty answer
    for okv, why, label in [(False, 'No network on the Mac', 'done false'), (True, '', 'done true empty')]:
        root = new_root()
        try:
            def srv2(listener, rootp, res, stop, okv=okv, why=why):
                c = accept_conn(listener, 2, stop); c.line(2, stop); c.line(2, stop)
                c.send(jline({'is': 'list', 'talks': [{'id': 't1', 'title': 'Done', 'when': T0}]}))
                c.line(2, stop)
                c.send(jline({'is': 'talk', 'id': 't1', 'title': 'Done', 'turns': []}))
                l = c.line(2, stop)
                if l and b'"do":"ask"' in l:
                    if okv:
                        c.send(jline({'is': 'piece', 'id': 't1', 'text': 'fine answer'}))
                    c.send(jline({'is': 'done', 'id': 't1', 'ok': okv, 'why': why}))
                c.wait_eof(1.0, stop)
            script = ('wait 200\ntap 300 282\nwait 300\ntap 500 1350\nwait 250\n'
                      + type_script(get_keys(), 'q')
                      + f'tap {get_keys()["enter"][0]} {get_keys()["enter"][1]}\nwait 500\ndump {root}/dumps/d.pgm\nwait 100\n')
            x = run_sim(script, srv2, root=root)
            dump = os.path.join(root, 'dumps', 'd.pgm')
            if okv:
                b = find_one(dump, FONT_UI, 34, 'fine answer')
                if b: check_boxes('done true answer shown', [b], (0, 200, SW, 1310))
            else:
                bw = find_one(dump, FONT_UI, 30, why)
                if bw: check_boxes('done false why shown', [bw], (0, 200, SW, 1310))
            # field is normal again: placeholder found
            bp = find_one(dump, FONT_UI, 32, 'Type a question', '40')
            if bp: check_boxes('field returns after ' + label, [bp], (0, 1310, SW, SH))
            case_ok(x, label)
        finally:
            drop_roots([root])


def saved_row(root, row):
    path = os.path.join(root, 'mnt/us/linux/ai', row['id'] + '.txt')
    with open(path, 'wb') as f:
        f.write(jline({**row, 'is': 'talk', 'turns': [{'who': 'me', 'text': 'Question'}]}))
    os.utime(path, (row['when'], row['when']))
    return path


def list_server(*lists, disconnect=False):
    def serve(listener, root, res, stop):
        c = accept_conn(listener, 2, stop)
        c.line(2, stop); c.line(2, stop)
        for rows in lists:
            c.send(jline({'is': 'list', 'talks': rows}))
        if disconnect:
            c.close()
        else:
            c.wait_eof(2, stop)
    return serve


def t_list_refresh(S):
    S.begin('list_refresh')
    root = new_root()
    try:
        def count(label, expected, handler=None):
            x = run_sim('wait 3300\n' if not handler else 'wait 500\n', handler, root, listen=bool(handler))
            case_ok(x, label)
            draws = [r for r in refreshes(x['out']) if r['bottom'] > BAR + 180]
            check(label, len(draws) == expected, draws)
        row = {'id': 'a', 'title': 'Alpha', 'when': T0}
        saved_row(root, row)
        count('one draw through offline retries', 1)
        count('no repaint for link up, same rows, same day or link down', 1,
              list_server([row], [row], [dict(row, when=T0 + 1)], disconnect=True))
        changed = dict(row, title='Beta')
        count('one draw per title, day and empty state change', 4,
              list_server([changed], [changed], [dict(changed, when=T0 + 86400)], [], []))
        long_title = 'W' * 58
        count('no repaint for a change beyond the ellipsis', 2,
              list_server([dict(row, title=long_title + 'A')], [dict(row, title=long_title + 'B')]))
        rows = [dict(row, id=str(i)) for i in range(14)]
        count('offscreen title change does not paint', 2,
              list_server(rows, rows[:-1] + [dict(rows[-1], title='Offscreen')]))
    finally:
        drop_roots([root])


HOLD_FIRST = 'wait 250\ndown 500 282\nwait 700\nup\nwait 150\n'
DELETE_TAP = 'tap 920 282\nwait 150\n'


def remove_server(rows, reply=None):
    def serve(listener, root, res, stop):
        c = accept_conn(listener, 2, stop)
        c.line(2, stop); c.line(2, stop)
        c.send(jline({'is': 'list', 'talks': rows}))
        res['requests'] = []
        while not stop.is_set():
            try:
                line = c.line(0.1, stop)
            except TimeoutError:
                continue
            if line is None:
                break
            req = json.loads(line)
            res['requests'].append(req)
            if req['do'] == 'list' and reply is not None:
                c.send(jline({'is': 'list', 'talks': reply}))
    return serve


def t_remove_restart(S):
    S.begin('remove_restart')
    root = new_root()
    try:
        rows = [{'id': 'a', 'title': 'Alpha', 'when': T0}, {'id': 'b', 'title': 'Beta', 'when': T0 - 86400}]
        a, b = [saved_row(root, r) for r in rows]
        x = run_sim(HOLD_FIRST + DELETE_TAP * 2, remove_server(rows), root)
        case_ok(x, 'stop before acknowledgement')
        check('ask the Mac for confirmation after remove',
              x.get('requests') == [{'do': 'remove', 'id': 'a'}, {'do': 'list'}], x.get('requests'))

        def restart(label, handler=None, visible=False):
            dump = os.path.join(root, 'dumps', label + '.pgm')
            x = run_sim(f'wait 1200\ndumpd {dump}\nwait 50\n', handler, root, listen=bool(handler))
            case_ok(x, label)
            check(label + ' keeps Beta', bool(find_text_boxes(dump, FONT_BOLD, 36, 'Beta')))
            check(label + ' shows Alpha only if restored',
                  bool(find_text_boxes(dump, FONT_BOLD, 36, 'Alpha')) == visible)
            if not visible:
                check(label + ' never flashes the hidden row',
                      len([r for r in refreshes(x['out']) if r['bottom'] > BAR + 180]) == 1, x['out'])

        restart('offline')
        restart('stale', list_server(rows, rows))
        check('unconfirmed file survives stale replies', os.path.isfile(a))
        restart('lost', list_server(rows, disconnect=True))
        restart('confirmed', list_server(rows[1:]))
        check('only confirmed copy removed', not os.path.exists(a) and os.path.isfile(b))
        restart('offline-again')
        restart('restored', list_server(rows), visible=True)
    finally:
        drop_roots([root])


def t_notes_delete(S):
    S.begin('notes_delete')
    rows = [{'id': 'a', 'title': 'Alpha', 'when': T0}, {'id': 'b', 'title': 'Beta', 'when': T0 - 86400}]
    root = new_root()
    try:
        def picture(name):
            return os.path.join(root, 'dumps', name + '.pgm')
        def dump(name):
            return f'dumpd {picture(name)}\n'
        script = ('wait 250\n' + dump('initial') + HOLD_FIRST + dump('delete') + DELETE_TAP + dump('sure') +
                  'wait 5100\n' + dump('expired') + DELETE_TAP + dump('again') +
                  'swipe 920 282 920 450 200\nwait 100\ntap 500 600\nwait 100\n' + dump('cancel'))
        x = run_sim(script, remove_server(rows), root)
        case_ok(x, 'Notes confirmation')
        check('timeout, drag and outside tap send nothing', x.get('requests') == [], x.get('requests'))
        def button(name):
            px = pgm(picture(name))
            return b''.join(px[y * SW + 826:y * SW + 1016] for y in range(242, 322))
        def dark(name):
            return sum(v < 128 for v in button(name))
        check('outlined Delete beside held row', 1000 < dark('delete') < 7000, dark('delete'))
        check('first tap fills the same button', dark('sure') > 9000, dark('sure'))
        check('five seconds restores Delete', button('delete') == button('expired'))
        check('next tap asks again', button('sure') == button('again'))
        check('tap elsewhere restores the list', pgm(picture('cancel')) == pgm(picture('initial')))
        check('title stays in normal letters', bool(find_text_boxes(picture('sure'), FONT_BOLD, 36, 'Alpha')))
        small = [r for r in refreshes(x['out']) if r['wf'] == 'GL16' and
                 (r['left'], r['top'], r['right'], r['bottom']) == (826, 242, 1015, 321)]
        check('arm, timeout and rearm refresh just the Notes button', len(small) >= 3, small)
        b = saved_row(root, rows[1])
        script = (HOLD_FIRST.replace('500 282', '500 414') + DELETE_TAP.replace('282', '414') +
                  'wait 4100\n' + DELETE_TAP.replace('282', '414') + 'wait 300\n' + dump('after'))
        x = run_sim(script, remove_server(rows, rows[:1]), root)
        case_ok(x, 'second row')
        check('two taps within five seconds remove only the held talk',
              x.get('requests') == [{'do': 'remove', 'id': 'b'}, {'do': 'list'}], x.get('requests'))
        check('immediate confirmation drops its copy', not os.path.exists(b))
        check('other talk stays', bool(find_text_boxes(picture('after'), FONT_BOLD, 36, 'Alpha')))
    finally:
        drop_roots([root])


def t_remove_safety(S):
    S.begin('remove_safety')
    rows = [{'id': 'a', 'title': 'Alpha', 'when': T0}, {'id': 'b', 'title': 'Beta', 'when': T0 - 86400}]
    root = new_root()
    try:
        a, b = [saved_row(root, r) for r in rows]
        dump = os.path.join(root, 'dumps', 'rows.pgm')
        # The Mac can still list both ids when the user removes the next one.
        script = (HOLD_FIRST + DELETE_TAP * 2) * 2 + f'wait 300\ndumpd {dump}\n'
        x = run_sim(script, remove_server(rows, rows), root)
        case_ok(x, 'two stale replies')
        check('stale replies do not put the first row back',
              [r['id'] for r in x['requests'] if r['do'] == 'remove'] == ['a', 'b'], x['requests'])
        check('empty after both removals', bool(find_text_boxes(dump, FONT_BOLD, 36, 'No saved talks.', '40')))
        x = run_sim('wait 500\n', list_server(rows[1:]), root)
        case_ok(x, 'partial confirmation')
        check('only the first id was confirmed', not os.path.exists(a) and os.path.isfile(b))
        x = run_sim(f'wait 250\ndumpd {dump}\n', root=root, listen=False)
        case_ok(x, 'partial restart')
        check('other id still hidden on restart', bool(find_text_boxes(dump, FONT_BOLD, 36, 'No saved talks.', '40')))
    finally:
        drop_roots([root])

    root = new_root()
    try:
        # A different id with the same text must not inherit the first tap.
        armed = os.path.join(root, 'dumps', 'armed.pgm')
        def replace(listener, root, res, stop):
            c = accept_conn(listener, 2, stop)
            c.line(2, stop); c.line(2, stop)
            c.send(jline({'is': 'list', 'talks': rows}))
            while not os.path.exists(armed):
                if stop.wait(0.002):
                    return
            c.send(jline({'is': 'list', 'talks': [dict(rows[0], id='new'), rows[1]]}))
            c.wait_eof(2, stop)
            res['sent'] = bytes(c.buf)
        x = run_sim(HOLD_FIRST + DELETE_TAP + f'dumpd {armed}\nwait 850\n' + DELETE_TAP, replace, root)
        case_ok(x, 'changed target')
        check('no delete after row replacement', b'"remove"' not in x['sent'], x['sent'])
        script = (HOLD_FIRST + DELETE_TAP + 'swipe 200 500 750 500 200\nwait 100\n' +
                  f'dumpd {armed}\nswipe 60 500 750 500 200\nwait 100\n' + DELETE_TAP)
        x = run_sim(script, remove_server(rows), root)
        case_ok(x, 'back on confirmation')
        px = pgm(armed)
        check('middle swipe keeps Sure?', sum(v < 128 for y in range(242, 322)
                                             for v in px[y * SW + 826:y * SW + 1016]) > 9000)
        check('only a left edge Back dismisses the button', x.get('requests') == [{'do': 'open', 'id': 'a'}],
              x.get('requests'))
        os.mkdir(os.path.join(root, 'mnt/us/linux/ai/removed.new'))
        x = run_sim(HOLD_FIRST + DELETE_TAP * 2, remove_server(rows), root)
        case_ok(x, 'failed write')
        check('no request if removal cannot be saved', x.get('requests') == [], x.get('requests'))
    finally:
        drop_roots([root])


def t_remove_edges(S):
    S.begin('remove_edges')
    root = new_root()
    try:
        rows = [{'id': str(i), 'title': f'Talk {i}', 'when': T0 - i} for i in range(10)]
        # scroll the list up 60 px so row 9 is cut off at the bottom, above the shell's Home edge (y < 1380)
        script = ('wait 250\nswipe 500 1200 500 1140 150\nwait 250\n'
                  'down 500 1360\nwait 700\nup\nwait 150\n' +
                  'tap 920 1362\nwait 150\n' * 2)
        x = run_sim(script, remove_server(rows), root)
        case_ok(x, 'partly visible row')
        check('bring the held row into view with its whole button',
              x.get('requests') == [{'do': 'remove', 'id': '9'}, {'do': 'list'}], x.get('requests'))

        # Saving another talk runs the 50-file prune before the Mac confirms this removal.
        pending = saved_row(root, dict(rows[9], when=T0 - 100))
        for i in range(51):
            saved_row(root, dict(rows[0], id=f'kept{i}', when=T0 - i))
        def serve(listener, root, res, stop):
            c = accept_conn(listener, 2, stop)
            c.line(2, stop); c.line(2, stop)
            c.send(jline({'is': 'list', 'talks': rows}))
            res['opened'] = json.loads(c.line(2, stop))
            c.send(jline({'is': 'talk', 'id': '0', 'title': 'Talk 0', 'turns': [{'who': 'me', 'text': 'Hello'}]}))
            c.wait_eof(2, stop)
        x = run_sim('wait 250\ntap 500 282\nwait 300\n', serve, root)
        case_ok(x, 'prune while pending')
        check('opened the other talk', x.get('opened') == {'do': 'open', 'id': '0'})
        files = os.listdir(os.path.dirname(pending))
        check('prune keeps pending copy and newest 50 others',
              os.path.isfile(pending) and '0.txt' in files and len([f for f in files if f.endswith('.txt')]) == 51,
              (os.path.isfile(pending), '0.txt' in files, len([f for f in files if f.endswith('.txt')]), sorted(files)[:8]))
    finally:
        drop_roots([root])


def t_hold_remove(S):
    S.begin('hold_remove')
    # 1. hold, tap Delete once: the same button says Sure? (filled), no remove yet
    root = new_root()
    try:
        got = []
        def srv0(listener, rootp, res, stop):
            c = accept_conn(listener, 2, stop); c.line(2, stop); c.line(2, stop)
            c.send(jline({'is': 'list', 'talks': [
                {'id': 'a', 'title': 'Alpha', 'when': T0},
                {'id': 'b', 'title': 'Beta', 'when': T0 - 3600}]}))
            end = time.time() + 2
            while time.time() < end and not stop.is_set():
                try:
                    l = c.line(0.1, stop)
                except TimeoutError:
                    continue
                if l is None:
                    break
                got.append(l.decode())
        script = ('wait 250\n'
                  f'down 500 282\nwait 700\nup\nwait 250\ndump {root}/dumps/menu.pgm\n'
                  'tap 920 282\nwait 300\ndump ' + root + '/dumps/confirm.pgm\nwait 150\n')
        x = run_sim(script, srv0, root=root)
        mpx = pgm(os.path.join(root, 'dumps', 'menu.pgm'))
        cpx = pgm(os.path.join(root, 'dumps', 'confirm.pgm'))
        dark_m = sum(v < 128 for y in range(242, 322) for v in mpx[y * SW + 826:y * SW + 1016]) if mpx else 0
        dark_c = sum(v < 128 for y in range(242, 322) for v in cpx[y * SW + 826:y * SW + 1016]) if cpx else 0
        check('hold shows Delete button beside the row', 1000 < dark_m < 7000, dark_m)
        check('first Delete tap fills the same button (Sure?)', dark_c > 9000, dark_c)
        check('held row still titles the talk', bool(find_text_boxes(os.path.join(root, 'dumps', 'menu.pgm'), FONT_BOLD, 36, 'Alpha')))
        check('no remove sent on first Delete tap', not any('"do":"remove"' in l for l in got), got)
        case_ok(x, 'remove confirm')
    finally:
        drop_roots([root])
    # 2. hold, tap Delete twice: remove sent; list changes
    root = new_root()
    try:
        got = []
        def srv(listener, rootp, res, stop):
            c = accept_conn(listener, 2, stop); c.line(2, stop); c.line(2, stop)
            c.send(jline({'is': 'list', 'talks': [
                {'id': 'a', 'title': 'Alpha', 'when': T0},
                {'id': 'b', 'title': 'Beta', 'when': T0 - 3600}]}))
            end = time.time() + 5
            while time.time() < end and not stop.is_set():
                try:
                    l = c.line(0.2, stop)
                except TimeoutError:
                    continue
                if l is None:
                    break
                got.append(l.decode())
                if b'"do":"remove"' in l:
                    c.send(jline({'is': 'list', 'talks': [{'id': 'b', 'title': 'Beta', 'when': T0 - 3600}]}))
        script = ('wait 250\n'
                  f'down 500 282\nwait 700\nup\nwait 250\n'
                  'tap 920 282\nwait 250\n'
                  'tap 920 282\nwait 400\ndump ' + root + '/dumps/after.pgm\nwait 200\n')
        x = run_sim(script, srv, root=root)
        rem = [json.loads(l) for l in got if '"do":"remove"' in l]
        check('second Delete tap sends remove with id', rem and rem[0] == {'do': 'remove', 'id': 'a'}, rem)
        af = os.path.join(root, 'dumps', 'after.pgm')
        check('removed row gone after list update', find_text_boxes(af, FONT_BOLD, 36, 'Alpha') == [],
              find_text_boxes(af, FONT_BOLD, 36, 'Alpha'))
        check('remaining row still shown', find_text_boxes(af, FONT_BOLD, 36, 'Beta') != [])
        case_ok(x, 'remove')
    finally:
        drop_roots([root])
    # 3. tap elsewhere cancels Delete and sends no remove
    root = new_root()
    try:
        got = []
        def srv2(listener, rootp, res, stop):
            c = accept_conn(listener, 2, stop); c.line(2, stop); c.line(2, stop)
            c.send(jline({'is': 'list', 'talks': [{'id': 'a', 'title': 'Alpha', 'when': T0}]}))
            end = time.time() + 2
            while time.time() < end and not stop.is_set():
                try:
                    l = c.line(0.1, stop)
                except TimeoutError:
                    continue
                if l is None:
                    break
                got.append(l.decode())
        script = ('wait 250\ndown 500 282\nwait 700\nup\nwait 250\n'
                  'tap 920 282\nwait 200\n'
                  'tap 500 600\nwait 200\n'
                  'tap 300 282\nwait 300\n')
        x = run_sim(script, srv2, root=root)
        check('tap elsewhere cancels Delete and sends no remove', not any('"do":"remove"' in l for l in got), got)
        check('row opens after cancelling Delete', any('"do":"open"' in l and '"id":"a"' in l for l in got), got)
        case_ok(x, 'remove cancel')
    finally:
        drop_roots([root])
    # 4. a list push keeps the open Delete button and its armed Sure? on the same talk
    root = new_root()
    try:
        got = []
        def srv3(listener, rootp, res, stop):
            c = accept_conn(listener, 2, stop); c.line(2, stop); c.line(2, stop)
            c.send(jline({'is': 'list', 'talks': [
                {'id': 'a', 'title': 'Alpha', 'when': T0},
                {'id': 'b', 'title': 'Beta', 'when': T0 - 3600}]}))
            time.sleep(1.6)
            c.send(jline({'is': 'list', 'talks': [
                {'id': 'a', 'title': 'Alpha', 'when': T0},
                {'id': 'b', 'title': 'Beta', 'when': T0 - 3600},
                {'id': 'c', 'title': 'Gamma', 'when': T0 - 7200}]}))
            end = time.time() + 2
            while time.time() < end and not stop.is_set():
                try:
                    l = c.line(0.1, stop)
                except TimeoutError:
                    continue
                if l is None:
                    break
                got.append(l.decode())
        dump = os.path.join(root, 'dumps', 'still_card.pgm')
        script = ('wait 250\n'
                  'down 500 282\nwait 700\nup\nwait 250\n'
                  'tap 920 282\nwait 250\nwait 500\n'
                  f'dump {dump}\nwait 100\n')
        x = run_sim(script, srv3, root=root, env_extra={'SIM_REALTIME': '1'})
        px = pgm(dump)
        dark = sum(v < 128 for y in range(242, 322) for v in px[y * SW + 826:y * SW + 1016]) if px else 0
        check('list push keeps the open armed Delete button', dark > 9000, dark)
        check('list push sends no remove by itself', not any('"do":"remove"' in l for l in got), got)
        case_ok(x, 'remove button survives list')
    finally:
        drop_roots([root])
    # 5. the local copy goes only after the Mac's list no longer has the talk
    for label, reject in (('remove rejected', True), ('remove confirmed', False)):
        root = new_root()
        try:
            d = os.path.join(root, 'mnt/us/linux/ai')
            fp = os.path.join(d, 'a.txt')
            open(fp, 'w').write(json.dumps({'is': 'talk', 'id': 'a', 'title': 'Alpha', 'turns': [{'who': 'me', 'text': 'q'}]}, separators=(',', ':')) + '\n')
            def srv4(listener, rootp, res, stop, reject=reject):
                c = accept_conn(listener, 2, stop); c.line(2, stop); c.line(2, stop)
                c.send(jline({'is': 'list', 'talks': [
                    {'id': 'a', 'title': 'Alpha', 'when': T0},
                    {'id': 'b', 'title': 'Beta', 'when': T0 - 3600}]}))
                end = time.time() + 4
                while time.time() < end and not stop.is_set():
                    try:
                        l = c.line(0.2, stop)
                    except TimeoutError:
                        continue
                    if l is None:
                        break
                    if b'"do":"remove"' in l:
                        talks = [{'id': 'a', 'title': 'Alpha', 'when': T0}] if reject else []
                        talks.append({'id': 'b', 'title': 'Beta', 'when': T0 - 3600})
                        c.send(jline({'is': 'list', 'talks': talks}))
            script = ('wait 250\n'
                      'down 500 282\nwait 700\nup\nwait 250\n'
                      'tap 920 282\nwait 250\n'
                      'tap 920 282\nwait 400\nwait 250\n')
            x = run_sim(script, srv4, root=root)
            check(f'{label}: local copy ' + ('kept' if reject else 'removed'), os.path.exists(fp) == reject, os.path.exists(fp))
            case_ok(x, label)
        finally:
            drop_roots([root])


def t_saved_offline(S):
    S.begin('saved_offline')
    root = new_root()
    try:
        def srv(listener, rootp, res, stop):
            c = accept_conn(listener, 2, stop); c.line(2, stop); c.line(2, stop)
            c.send(jline({'is': 'list', 'talks': [{'id': 's1', 'title': 'Saved Talk', 'when': T0}]}))
            c.line(2, stop)
            c.send(jline({'is': 'talk', 'id': 's1', 'title': 'Saved Talk', 'turns': [
                {'who': 'me', 'text': 'My old question'},
                {'who': 'ai', 'text': 'Saved answer line\n    code in saved'}]}))
            c.wait_eof(0.5)
        x = run_sim('wait 200\ntap 300 282\nwait 400\n', srv, root=root)
        case_ok(x, 'save talk')
        path = os.path.join(root, 'mnt/us/linux/ai/s1.txt')
        check('saved talk file ID.txt written', os.path.isfile(path), os.listdir(os.path.join(root, 'mnt/us/linux/ai')))
        check('no tmp file left', not os.path.exists(path + '.new'))
        if os.path.isfile(path):
            j = json.loads(open(path).read())
            check('saved file is JSON with id, title, turns', j.get('id') == 's1' and j.get('title') == 'Saved Talk' and len(j.get('turns', [])) == 2, j)
        # offline second run
        dump1 = os.path.join(root, 'dumps', 'off_list.pgm')
        dump2 = os.path.join(root, 'dumps', 'off_talk.pgm')
        x2 = run_sim(f'wait 250\ndump {dump1}\nwait 100\ntap 300 282\nwait 350\ndump {dump2}\nwait 100\ntap 500 1350\nwait 250\nkeys\nwait 100\nswipe 60 700 950 700 300\nwait 150\n', None, root=root, listen=False)
        b = find_one(dump1, FONT_BOLD, 36, 'Saved Talk')
        if b: check_boxes('offline list shows saved talk', [b], (0, 200, SW, 1310))
        day = time.strftime('%-d %b %Y', time.localtime(os.path.getmtime(path)))
        bd = find_one(dump1, FONT_UI, 28, day, '40', 'offline day')
        if bd: check_boxes('offline list shows day', [bd], (0, 200, SW, 1310))
        ba = find_one(dump2, FONT_UI, 34, 'Saved answer line')
        if ba: check_boxes('offline saved talk opens read-only', [ba], (0, 200, SW, 1310))
        bq = find_one(dump2, FONT_BOLD, 34, 'My old question')
        if bq: check_boxes('offline saved question shown', [bq], (0, 200, SW, 1310))
        bc = find_one(dump2, FONT_MONO, 29, 'code in saved')
        if bc: check_boxes('offline code in mono', [bc], (0, 200, SW, 1310))
        bf = find_one(dump2, FONT_BOLD, 28, 'The Mac is not there', '40')
        if bf: check_boxes('offline status on the title line', [bf], (0, 40, SW, 200))
        check('offline field tap opens no keyboard', 'keys end' in x2['out'] and not re.search(r'^key ', x2['out'], re.M), x2['out'][-300:])
        case_ok(x2, 'offline saved')
    finally:
        drop_roots([root])

    # newest 50 kept
    root = new_root()
    try:
        d = os.path.join(root, 'mnt/us/linux/ai')
        base = time.time() - 5000
        for i in range(55):
            p = os.path.join(d, f'i{i}.txt')
            open(p, 'w').write(json.dumps({'is': 'talk', 'id': f'i{i}', 'title': f'Talk {i}', 'turns': [{'who': 'me', 'text': 'q'}]}, separators=(',', ':')) + '\n')
            os.utime(p, (base + i, base + i))
        def srv2(listener, rootp, res, stop):
            c = accept_conn(listener, 2, stop); c.line(2, stop); c.line(2, stop)
            c.send(jline({'is': 'list', 'talks': [{'id': 'i0', 'title': 'Talk 0', 'when': T0}]}))
            c.line(2, stop)
            c.send(jline({'is': 'talk', 'id': 'i0', 'title': 'Talk 0', 'turns': [{'who': 'me', 'text': 'new'}]}))
            c.wait_eof(0.5)
        x = run_sim('wait 200\ntap 300 282\nwait 350\n', srv2, root=root)
        files = sorted(f for f in os.listdir(d) if f.endswith('.txt'))
        check('saved talks pruned to newest 50', len(files) == 50, len(files))
        check('newest talk kept and oldest removed', 'i0.txt' in files and 'i1.txt' not in files and 'i5.txt' not in files and 'i54.txt' in files, files[:6])
        case_ok(x, 'prune 50')
    finally:
        drop_roots([root])

    # pruning deletes only our talk files named by safe_name, never a foreign note or a file parse_saved rejects
    root = new_root()
    try:
        d = os.path.join(root, 'mnt/us/linux/ai')
        base = time.time() - 9000
        for i in range(55):
            p = os.path.join(d, f'i{i}.txt')
            open(p, 'w').write(json.dumps({'is': 'talk', 'id': f'i{i}', 'title': f'Talk {i}', 'turns': [{'who': 'me', 'text': 'q'}]}, separators=(',', ':')) + '\n')
            os.utime(p, (base + 100 + i, base + 100 + i))
        open(os.path.join(d, 'todo.txt'), 'w').write('my own note\n')
        open(os.path.join(d, 'broken.txt'), 'w').write('{not json\n')
        open(os.path.join(d, 'renamed.txt'), 'w').write(json.dumps({'is': 'talk', 'id': 'other', 'title': 'Renamed', 'turns': [{'who': 'me', 'text': 'q'}]}, separators=(',', ':')) + '\n')
        for n in ('todo.txt', 'broken.txt', 'renamed.txt'):
            os.utime(os.path.join(d, n), (base, base))
        def srv3(listener, rootp, res, stop):
            c = accept_conn(listener, 2, stop); c.line(2, stop); c.line(2, stop)
            c.send(jline({'is': 'list', 'talks': [{'id': 'i54', 'title': 'Talk 54', 'when': T0}]}))
            c.line(2, stop)
            c.send(jline({'is': 'talk', 'id': 'i54', 'title': 'Talk 54', 'turns': [{'who': 'me', 'text': 'new'}]}))
            c.wait_eof(0.5)
        x = run_sim('wait 200\ntap 300 282\nwait 350\n', srv3, root=root)
        left = sorted(os.listdir(d))
        check('prune keeps foreign and unreadable .txt files', all(n in left for n in ('todo.txt', 'broken.txt', 'renamed.txt')), left[:8])
        check('prune still keeps the newest 50 real talks', sum(1 for n in left if n.startswith('i')) == 50 and 'i4.txt' not in left and 'i5.txt' in left, [n for n in left if n.startswith('i')][:8])
        case_ok(x, 'prune safe')
    finally:
        drop_roots([root])

    # pruning is not repeated on every save within a minute
    root = new_root()
    try:
        d = os.path.join(root, 'mnt/us/linux/ai')
        base = time.time() - 5000
        talks = [('t', 'Target')] + [(f'i{i}', f'Talk {i}') for i in range(50)]
        for k, (tid, title) in enumerate(talks):
            p = os.path.join(d, f'{tid}.txt')
            open(p, 'w').write(json.dumps({'is': 'talk', 'id': tid, 'title': title, 'turns': [{'who': 'me', 'text': 'q'}]}, separators=(',', ':')) + '\n')
            os.utime(p, (base + k, base + k))
        tp = os.path.join(d, 't.txt')
        def srv4(listener, rootp, res, stop):
            c = accept_conn(listener, 3, stop); c.line(3, stop); c.line(3, stop)
            c.send(jline({'is': 'list', 'talks': [{'id': 't', 'title': 'Target', 'when': T0}]}))
            end = time.time() + 3
            while time.time() < end and not stop.is_set():
                try:
                    l = c.line(0.05, stop)
                except TimeoutError:
                    continue
                if l is None:
                    break
                if b'"do":"open"' in l:
                    break
            first_mt = os.stat(tp).st_mtime_ns
            c.send(jline({'is': 'talk', 'id': 't', 'title': 'Target', 'turns': [{'who': 'me', 'text': 'new'}]}))
            end = time.time() + 2
            while time.time() < end and os.stat(tp).st_mtime_ns == first_mt and not stop.is_set():
                time.sleep(0.02)
            xp = os.path.join(d, 'x.txt')
            open(xp, 'w').write(json.dumps({'is': 'talk', 'id': 'x', 'title': 'Extra', 'turns': [{'who': 'me', 'text': 'q'}]}, separators=(',', ':')) + '\n')
            os.utime(xp, (base, base))
            second_mt = os.stat(tp).st_mtime_ns
            c.send(jline({'is': 'talk', 'id': 't', 'title': 'Target', 'turns': [{'who': 'me', 'text': 'again'}]}))
            end = time.time() + 2
            while time.time() < end and os.stat(tp).st_mtime_ns == second_mt and not stop.is_set():
                time.sleep(0.02)
            c.wait_eof(2, stop)
        x = run_sim('wait 200\ntap 300 282\nwait 1500\n', srv4, root=root, timeout=12, env_extra={'SIM_REALTIME': '1'})
        check('second save within a minute does not prune again', os.path.exists(os.path.join(d, 'x.txt')) and not os.path.exists(os.path.join(d, 'i0.txt')),
              sorted(os.listdir(d))[:5])
        case_ok(x, 'prune throttle')
    finally:
        drop_roots([root])

    # opening the list reads only the header, not every turn of 50 large files
    root = new_root()
    try:
        d = os.path.join(root, 'mnt/us/linux/ai')
        txt = 'word ' * 20000
        for i in range(50):
            obj = {'is': 'talk', 'id': f'b{i}', 'title': f'Big Title {i}', 'turns': [{'who': 'ai', 'text': txt}]}
            open(os.path.join(d, f'b{i}.txt'), 'w').write(json.dumps(obj, separators=(',', ':')) + '\n')
        x = run_sim(f'wait 50\ndump {root}/dumps/biglist.pgm\nwait 10\n', None, root=root, listen=False, timeout=20)
        check('opening the list skips turns', x.get('elapsed', 99) < 2.0, round(x.get('elapsed', 99), 2))
        case_ok(x, 'list header only')
    finally:
        drop_roots([root])
    src = open(os.path.join(APPS, 'ai', 'ai.c')).read()
    cmp_part = src[src.index('static int cmp_mtime'):src.index('static void prune_saved')]
    check('cmp_mtime uses the file-scope Item type', 'const struct Item *' in cmp_part and 'const struct {' not in cmp_part, cmp_part[:120])


def t_big_talk(S):
    S.begin('big_talk')
    root = new_root()
    try:
        chunk = 'word ' * 180000
        def srv(listener, rootp, res, stop):
            c = accept_conn(listener, 4, stop); c.line(4, stop); c.line(4, stop)
            c.send(jline({'is': 'list', 'talks': [{'id': 'big', 'title': 'Big', 'when': T0}]}))
            end = time.time() + 4
            while time.time() < end and not stop.is_set():
                try:
                    l = c.line(0.2, stop)
                except TimeoutError:
                    continue
                if l is None:
                    break
                if b'"do":"open"' in l:
                    break
            c.send(jline({'is': 'talk', 'id': 'big', 'title': 'Big', 'turns': []}))
            for _ in range(5):
                c.send(jline({'is': 'piece', 'id': 'big', 'text': chunk}))
                time.sleep(0.05)
            c.send(jline({'is': 'done', 'id': 'big', 'ok': True, 'why': ''}))
            c.wait_eof(4, stop)
        dump = os.path.join(root, 'dumps', 'big.pgm')
        before = os.path.join(root, 'dumps', 'before.pgm')
        script = f'wait 250\ndump {before}\ntap 300 282\nwait 4000\ndump {dump}\nwait 100\n'
        x = run_sim(script, srv, root=root, timeout=30, env_extra={'SIM_REALTIME': '1'})
        path = os.path.join(root, 'mnt/us/linux/ai/big.txt')
        check('big talk over 4 MB is not saved unreadable', not os.path.exists(path) and not os.path.exists(path + '.new'),
              os.path.getsize(path) if os.path.exists(path) else 'missing')
        p0, p1 = pgm(before), pgm(dump)
        diff = sum(1 for y in range(60, 150) for x in range(140, 475) if p0[y * SW + x] != p1[y * SW + x]) if p0 and p1 else 0
        check('big talk refusal is shown', diff > 50, diff)
        case_ok(x, 'big talk')
    finally:
        drop_roots([root])


def t_mac_goes_comes(S):
    S.begin('mac_goes_comes')
    root = new_root()
    try:
        state = {'conns': 0, 'said': []}
        def srv(listener, rootp, res, stop):
            # first Mac
            c = accept_conn(listener, 2, stop)
            state['conns'] += 1
            c.line(2, stop); c.line(2, stop)
            c.send(jline({'is': 'list', 'talks': [{'id': 't1', 'title': 'Comes Back', 'when': T0}]}))
            c.line(2, stop)
            c.send(jline({'is': 'talk', 'id': 't1', 'title': 'Comes Back', 'turns': [{'who': 'me', 'text': 'first q'}, {'who': 'ai', 'text': 'first answer'}]}))
            time.sleep(0.4)
            c.close()
            time.sleep(0.05)
            c2 = accept_conn(listener, 3, stop)
            if not c2:
                res['second'] = None
                return
            state['conns'] += 1
            res['second'] = []
            while True:
                l = c2.line(1.5, stop)
                if l is None:
                    break
                state['said'].append(l.decode())
                res['second'].append(l.decode())
                if b'"do":"open"' in l:
                    c2.send(jline({'is': 'talk', 'id': 't1', 'title': 'Comes Back', 'turns': [{'who': 'me', 'text': 'first q'}, {'who': 'ai', 'text': 'Back again '}]}))
                    c2.send(jline({'is': 'piece', 'id': 't1', 'text': 'answer'}))
                    c2.send(jline({'is': 'done', 'id': 't1', 'ok': True, 'why': ''}))
                    break
            c2.wait_eof(0.5, stop)
        script = (f'wait 250\ntap 300 282\nwait 250\ndump {root}/dumps/one.pgm\nwait 500\ndump {root}/dumps/two.pgm\nwait 1700\ndump {root}/dumps/three.pgm\nwait 100\n')
        x = run_sim(script, srv, root=root, timeout=10, env_extra={'SIM_REALTIME': '1'})
        check('first online talk shown then offline text', find_text_boxes(os.path.join(root, 'dumps', 'one.pgm'), FONT_UI, 34, 'first answer') != [], find_text_boxes(os.path.join(root, 'dumps', 'one.pgm'), FONT_UI, 34, 'first answer'))
        check('after Mac goes field says not there', find_text_boxes(os.path.join(root, 'dumps', 'two.pgm'), FONT_BOLD, 28, 'The Mac is not there', '40') != [])
        check('after Mac comes again hello and list are sent', any('"do":"hello"' in l for l in x.get('second', [])) and any('"do":"list"' in l for l in x.get('second', [])), x.get('second'))
        check('open is sent again for the talk on screen', any('"do":"open"' in l for l in x.get('second', [])), x.get('second'))
        check('reconnected talk shows fresh answer', find_text_boxes(os.path.join(root, 'dumps', 'three.pgm'), FONT_UI, 34, 'Back again answer') != [], find_text_boxes(os.path.join(root, 'dumps', 'three.pgm'), FONT_UI, 34, 'Back again answer'))
        case_ok(x, 'mac goes comes')
    finally:
        drop_roots([root])

    # cut and odd lines: no crash; malformed line loses the connection and the offline page shows
    for label, badbytes in [('cut mid line', b'{"is":"say","text":"cut'), ('bad json', b'{"is":"say","text":}\n'),
                            ('lone surrogate', b'{"is":"say","text":"\\ud800"}\n'), ('unknown is skipped', b'{"is":"future","x":[1,2]}\n')]:
        root = new_root()
        try:
            def srv2(listener, rootp, res, stop, badbytes=badbytes):
                c = accept_conn(listener, 2, stop); c.line(2, stop); c.line(2, stop)
                c.send(jline({'is': 'list', 'talks': [{'id': 'a', 'title': 'Odd', 'when': T0}]}))
                time.sleep(0.05)
                c.send(jline({'is': 'say', 'text': 'before'}))
                c.send(badbytes)
                if label == 'unknown is skipped' or label == 'cut mid line':
                    c.wait_eof(0.5)
                c.close()
            x = run_sim(f'wait 400\ndump {root}/dumps/odd.pgm\nwait 150\n', srv2, root=root)
            case_ok(x, label)
            px = pgm(os.path.join(root, 'dumps', 'odd.pgm'))
            check(label + ': screen still valid', px is not None)
        finally:
            drop_roots([root])


def t_long_talk_perf(S):
    S.begin('long_talk')
    root = new_root()
    try:
        # 40 turns of 3,000 characters each (20 questions, 20 answers)
        turns = []
        for i in range(40):
            if i % 2 == 0:
                words = ('Question %02d ' % i) + ('alpha beta gamma delta ' * 200)
            else:
                words = ('Answer %02d STARTMARK ' % i) + ('word lorem ipsum dolor sit amet ' * 122)
            txt = words[:3000]
            turns.append({'who': 'me' if i % 2 == 0 else 'ai', 'text': txt})
        last_ai = turns[-1]['text']
        turns[-1]['text'] = turns[-1]['text'][:2900] + ' ENDMARK'
        talk = {'is': 'talk', 'id': 'long1', 'title': 'Long Talk', 'turns': turns}
        payload = jline(talk)
        log = os.path.join(root, 'sim.log')
        dump = os.path.join(root, 'dumps', 'long.pgm')
        dump2 = os.path.join(root, 'dumps', 'scrolled.pgm')
        times = {}
        def srv(listener, rootp, res, stop):
            c = accept_conn(listener, 2, stop); c.line(2, stop); c.line(2, stop)
            c.send(jline({'is': 'list', 'talks': [{'id': 'long1', 'title': 'Long Talk', 'when': T0}]}))
            l = c.line(2, stop)
            res['open'] = l
            times['send'] = time.clock_gettime(time.CLOCK_MONOTONIC) * 1000.0
            c.send(payload)
            c.wait_eof(3.0, stop)
        # open: wait 200, tap row, wait 500 dump (opens at the end); then drag down in 120 drags of
        # 4 steps (1,248 px each) to scroll up to the first line; lift, wait, dump
        drag = 'down 500 200\nwait 30\n' + ''.join(f'move 500 {y}\nwait 40\n' for y in (512, 824, 1136, 1448)) + 'wait 80\nup\nwait 100\n'
        script = f'wait 200\ntap 300 282\nwait 500\ndump {dump}\nwait 100\n' + drag * 120 + f'dump {dump2}\nwait 100\n'
        x = run_sim(script, srv, root=root, timeout=60, env_extra={'SIM_LOG': log})
        check('long talk open line exact', x.get('open') == b'{"do":"open","id":"long1"}', x.get('open'))
        check('long talk 120k accepted', case_ok(x, 'long talk'))
        # parse SIM_LOG timestamps
        send_ms = times.get('send', 0)
        loglines = []
        try:
            for l in open(log):
                parts = l.rstrip('\n').split(' ', 2)
                if len(parts) == 3 and parts[1].replace('.', '').isdigit():
                    try:
                        loglines.append((float(parts[1]), parts[2]))
                    except ValueError:
                        pass
        except OSError:
            pass
        shown = [(t, s) for t, s in loglines if s.startswith('refresh ') and 'wf=GC16' in s and 'full=1' in s and 'top=40' in s and 'bottom=1447' in s]
        after = [t for t, s in shown if t >= send_ms - 2]
        if not check('long talk has a full refresh logged', len(after) >= 1, (send_ms, shown[-4:])) and after:
            pass
        if after:
            check('long talk opens in under 400 ms', after[0] - send_ms <= 400, after[0] - send_ms)
        # drag refresh gaps, kept apart from the rests between drags
        runs, run = [], []
        for t, s in loglines:
            if s.startswith('refresh ') and 'wf=A2' in s and 'top=200' in s and 'bottom=1309' in s:
                run.append(t)
            elif s.startswith('touchfile '):
                if run: runs.append(run); run = []
        if run: runs.append(run)
        steps = sum(len(r) for r in runs)
        gaps = [r[i + 1] - r[i] for r in runs for i in range(len(r) - 1)]
        check('long talk drag emits A2 steps', len(runs) >= 2 and steps >= 4, (len(runs), steps))
        if gaps:
            check('drag steps at most 60 ms apart on the Mac', max(gaps) <= 60.0, max(gaps))
        clean = [s for t, s in loglines if s.startswith('refresh ') and 'top=200' in s and 'wf=GL16' in s and 'bottom=1309' in s]
        check('scrolling sends quick black-and-white pictures only: a GL16 would cancel the finishing (panel.h)', not clean, clean[-2:])
        flash = [s for t, s in loglines if s.startswith('refresh ') and 'top=200' in s and 'bottom=1309' in s and 'full=1' in s]
        check('scrolling a talk never flashes (his, 21 Dec 2026)', not flash, flash[-2:])
        px = pgm(dump)
        if check('long talk dump valid', px is not None):
            be = find_one(dump, FONT_UI, 34, 'ENDMARK')
            boxes = [be] if be else []
            check_boxes('long talk text stays inside the view', boxes, (0, 200, SW, 1310))
            check('long talk opens at the end with the last answer',
                  be is not None and be[1] >= 1200 and find_text_boxes(dump, FONT_BOLD, 34, 'Question 00') == [], be)
            # answer text is normal body regular 34; find a few words from it
            for w in ('lorem ipsum dolor', 'dolor sit amet'):
                ws = find_text_boxes(dump, FONT_UI, 34, w)
                if ws:
                    check_boxes('long talk words inside view', ws, (0, 200, SW, 1310))
            boxes2 = []
            for w in ('ENDMARK', 'lorem ipsum dolor'):
                bs = find_text_boxes(dump, FONT_UI, 34, w)
                if bs: boxes2.append(bs[0])
            check_no_overlap('long talk texts do not overlap', boxes2)
        px2 = pgm(dump2)
        if check('scrolled dump valid', px2 is not None):
            q0 = find_text_boxes(dump2, FONT_BOLD, 34, 'Question 00')
            check('dragging up reaches the first line', bool(q0), q0)
            check('talk end is scrolled out of view', find_text_boxes(dump2, FONT_UI, 34, 'ENDMARK') == [],
                  find_text_boxes(dump2, FONT_UI, 34, 'ENDMARK'))
            check('scrolling changed the body pixels', px != px2)
            ws = find_text_boxes(dump2, FONT_BOLD, 34, 'alpha beta gamma')
            check('text still fills the scrolled view', len(ws) > 0, len(ws))
            if ws:
                check_boxes('scrolled text inside view', ws, (0, 200, SW, 1310))
                check('first line sits at the top of the view', bool(q0) and q0[0][1] < 300, q0[:1])
        # ensure header and field intact after scroll
        d2px = pgm(dump2)
        check('header title still drawn after scroll', d2px is not None and dark_box_in(d2px, 140, 60, 270, 150, 160) is not None)
    finally:
        drop_roots([root])


def t_list_scroll_new(S):
    S.begin('list_scroll')
    root = new_root()
    try:
        got = []
        talks = [{'id': f't{i}', 'title': f'Talk {i:02d}', 'when': T0 - i * 3600} for i in range(25)]
        def srv(listener, rootp, res, stop):
            c = accept_conn(listener, 2, stop); c.line(2, stop); c.line(2, stop)
            c.send(jline({'is': 'list', 'talks': talks}))
            end = time.time() + 3
            while time.time() < end and not stop.is_set():
                try:
                    l = c.line(0.1, stop)
                except TimeoutError:
                    continue
                if l is None:
                    break
                got.append(l.decode())
        script = (f'wait 250\ndump {root}/dumps/a.pgm\nwait 100\n'
                  f'swipe 500 1150 500 550 200\nwait 350\ndump {root}/dumps/b.pgm\nwait 100\n')
        x = run_sim(script, srv, root=root)
        pa = os.path.join(root, 'dumps', 'a.pgm')
        pb = os.path.join(root, 'dumps', 'b.pgm')
        b0 = find_one(pa, FONT_BOLD, 36, 'Talk 00')
        if b0: check_boxes('list row 0 inside list area', [b0], (0, 216, SW, 1428))
        pax = pgm(pa)
        check('New talk button inside top area', pax is not None and dark_box_in(pax, 786, 80, 1016, 158, 160) is not None)
        later = []
        for i in range(1, 25):
            bs = find_text_boxes(pb, FONT_BOLD, 36, f'Talk {i:02d}')
            if bs:
                later += [b for b in bs if 216 <= b[1] < 1428]
        check('swipe moves the list to later talks', len(later) >= 3 and find_text_boxes(pb, FONT_BOLD, 36, 'Talk 00') == [], len(later))
        check_boxes('scrolled list rows stay in list area', later, (0, 216, SW, 1428))
        pbx = pgm(pb)
        check('New talk stays on top after list scroll', pbx is not None and dark_box_in(pbx, 786, 80, 1016, 158, 160) is not None)
        case_ok(x, 'list scroll')
    finally:
        drop_roots([root])

    # New talk -> empty talk -> ask with its new id
    root = new_root()
    try:
        got = []
        keys = get_keys()
        def srv2(listener, rootp, res, stop):
            c = accept_conn(listener, 2, stop); c.line(2, stop); c.line(2, stop)
            c.send(jline({'is': 'list', 'talks': []}))
            end = time.time() + 4
            while time.time() < end and not stop.is_set():
                try:
                    l = c.line(0.2, stop)
                except TimeoutError:
                    continue
                if l is None:
                    break
                got.append(l.decode())
                if b'"do":"new"' in l:
                    c.send(jline({'is': 'talk', 'id': 'n1', 'title': '', 'turns': []}))
                if b'"do":"ask"' in l:
                    c.send(jline({'is': 'piece', 'id': 'n1', 'text': 'new answer'}))
                    c.send(jline({'is': 'done', 'id': 'n1', 'ok': True, 'why': ''}))
        # the finger lands beside the button and wiggles: still a tap (21 Dec 2026: the move was measured from an older landing)
        script = ('wait 250\ndown 770 130\nwait 40\nmove 773 127\nwait 40\nmove 768 131\nwait 40\nup\nwait 350\ntap 500 1350\nwait 250\n'
                  + type_script(keys, 'new')
                  + f'tap {keys["enter"][0]} {keys["enter"][1]}\nwait 450\ndump {root}/dumps/new.pgm\nwait 200\n')
        x = run_sim(script, srv2, root=root)
        check('tap New talk sends new', any(l.strip() == '{"do":"new"}' for l in got), got)
        asks = [json.loads(l) for l in got if '"do":"ask"' in l]
        check('ask after New talk uses returned id and typed text', asks and asks[0] == {'do': 'ask', 'id': 'n1', 'text': 'new'}, asks)
        b = find_one(os.path.join(root, 'dumps', 'new.pgm'), FONT_UI, 34, 'new answer')
        if b: check_boxes('answer in new talk shown', [b], (0, 200, SW, 1310))
        case_ok(x, 'new talk ask')
    finally:
        drop_roots([root])
    # Enter before the new talk has its id says why nothing was sent
    root = new_root()
    try:
        got = []
        keys = get_keys()
        def srv3(listener, rootp, res, stop):
            c = accept_conn(listener, 2, stop); c.line(2, stop); c.line(2, stop)
            c.send(jline({'is': 'list', 'talks': []}))
            end = time.time() + 2
            while time.time() < end and not stop.is_set():
                try:
                    l = c.line(0.2, stop)
                except TimeoutError:
                    continue
                if l is None:
                    break
                got.append(l.decode())
        dump = os.path.join(root, 'dumps', 'starting.pgm')
        before = os.path.join(root, 'dumps', 'before.pgm')
        script = ('wait 250\ntap 900 119\nwait 350\ntap 500 1350\nwait 250\n'
                  + type_script(keys, 'hi')
                  + f'dump {before}\nwait 80\n'
                  + f'tap {keys["enter"][0]} {keys["enter"][1]}\nwait 200\ndump {dump}\nwait 100\n')
        x = run_sim(script, srv3, root=root)
        check('Enter before talk id sends no ask', not any('"do":"ask"' in l for l in got), got)
        p0, p1 = pgm(before), pgm(dump)
        diff = sum(1 for y in range(60, 150) for x in range(140, 475) if p0[y * SW + x] != p1[y * SW + x]) if p0 and p1 else 0
        check('Enter before talk id says Still starting the talk', diff > 50, diff)
        case_ok(x, 'ask before talk id')
    finally:
        drop_roots([root])


def t_stream_follow(S):
    S.begin('stream_follow')
    piece1 = 'TOPMARK ' + ('filler words here for the answer body ' * 130) + 'TAILONE'
    piece2 = ' and TAILTWO'
    for drag_away in (False, True):
        root = new_root()
        try:
            def srv(listener, rootp, res, stop, drag_away=drag_away):
                c = accept_conn(listener, 2, stop); c.line(2, stop); c.line(2, stop)
                c.send(jline({'is': 'list', 'talks': [{'id': 's', 'title': 'Stream', 'when': T0}]}))
                c.line(2, stop)
                c.send(jline({'is': 'talk', 'id': 's', 'title': 'Stream', 'turns': []}))
                while True:
                    l = c.line(2, stop)
                    if l is None:
                        break
                    res.setdefault('lines', []).append(l.decode())
                    if b'"do":"ask"' in l:
                        c.send(jline({'is': 'piece', 'id': 's', 'text': piece1}))
                        time.sleep(1.5)
                        c.send(jline({'is': 'piece', 'id': 's', 'text': piece2}))
                        time.sleep(0.08)
                        c.send(jline({'is': 'done', 'id': 's', 'ok': True, 'why': ''}))
                        break
                    if b'"do":"stop"' in l:
                        break
            keys = get_keys()
            p1 = os.path.join(root, 'dumps', 'p1.pgm')
            p2 = os.path.join(root, 'dumps', 'p2.pgm')
            pre = ('wait 200\ntap 300 282\nwait 250\ntap 500 1350\nwait 250\n'
                   + type_script(keys, 'go')
                   + f'tap {keys["enter"][0]} {keys["enter"][1]}\n')
            if drag_away:
                body = f'wait 320\nswipe 500 500 500 1250 180\nwait 1100\ndump {p1}\nwait 1400\ndump {p2}\nwait 150\n'
            else:
                body = f'wait 340\ndump {p1}\nwait 1700\ndump {p2}\nwait 150\n'
            x = run_sim(pre + body, srv, root=root, timeout=8, env_extra={'SIM_REALTIME': '1'})
            if drag_away:
                a = pgm(p1); b = pgm(p2)
                # rows 1307..1309 are the field border redrawn on done, not the talk view
                same = a is not None and b is not None and a[200 * SW:1300 * SW] == b[200 * SW:1300 * SW]
                check('scrolled-up talk does not jump when new piece comes', same)
                check('scrolled-up talk still has its text', find_text_boxes(p1, FONT_UI, 34, 'filler words here') != [])
            else:
                b1 = find_text_boxes(p1, FONT_UI, 34, 'TAILONE')
                check('at the bottom the first piece tail is visible', bool(b1), b1)
                if b1: check_boxes('first piece tail inside view', b1, (0, 200, SW, 1310))
                b2 = find_text_boxes(p2, FONT_UI, 34, 'TAILTWO')
                check('at the bottom the page follows new piece', bool(b2), b2)
                if b2: check_boxes('followed tail inside view', b2, (0, 200, SW, 1310))
                check('field returns after done', find_text_boxes(p2, FONT_UI, 32, 'Type a question', '40') != [])
            case_ok(x, 'stream follow ' + str(drag_away))
        finally:
            drop_roots([root])


_SYMKEYS = None


def get_symbol_keys():
    global _SYMKEYS
    if _SYMKEYS:
        return _SYMKEYS
    keys = get_keys()
    root = new_root()
    try:
        def srv(listener, rootp, res, stop):
            c = accept_conn(listener, 2, stop); c.line(2, stop); c.line(2, stop)
            c.send(jline({'is': 'list', 'talks': [{'id': 'k', 'title': 'Keys', 'when': T0}]}))
            c.line(2, stop)
            c.send(jline({'is': 'talk', 'id': 'k', 'title': 'Keys', 'turns': []}))
            c.wait_eof(0.5)
        togg = keys['?123']
        script = f'wait 200\ntap 300 282\nwait 300\ntap 500 1350\nwait 250\ntap {togg[0]} {togg[1]}\nwait 200\nkeys\nwait 100\n'
        x = run_sim(script, srv, root=root)
        sym = {}
        for l in x['out'].splitlines():
            m = re.match(r'^key (\S+) (\d+) (\d+) (\d+) (\d+)$', l)
            if m:
                x0, y0, x1, y1 = map(int, m.groups()[1:])
                sym[m.group(1)] = ((x0 + x1) // 2, (y0 + y1) // 2)
        _SYMKEYS = sym
        check('symbol keys include quote, backslash and abc', all(k in sym for k in ('"', '\\', 'abc')), sorted(sym)[:10])
        return sym
    finally:
        drop_roots([root])


def t_escapes_hold_stop_no_done(S):
    S.begin('escapes_hold')
    keys = get_keys()
    sym = get_symbol_keys()
    # 1. quote and backslash in the typed ask, odd id with escapes in open/ask
    root = new_root()
    try:
        got = []
        odd_id = 'i"d\\x'
        def srv(listener, rootp, res, stop):
            c = accept_conn(listener, 2, stop); c.line(2, stop); c.line(2, stop)
            c.send(jline({'is': 'list', 'talks': [{'id': odd_id, 'title': 'Esc "Talk"', 'when': T0}]}))
            end = time.time() + 4
            while time.time() < end and not stop.is_set():
                try:
                    l = c.line(0.2, stop)
                except TimeoutError:
                    continue
                if l is None:
                    break
                obj = json.loads(l)
                got.append(obj)
                if obj.get('do') == 'open':
                    c.send(jline({'is': 'talk', 'id': odd_id, 'title': 'Esc "Talk"', 'turns': [], 'odd': {'a': [1]}}))
                if obj.get('do') == 'ask':
                    c.send(jline({'is': 'piece', 'id': odd_id, 'text': 'got it'}))
                    c.send(jline({'is': 'done', 'id': odd_id, 'ok': True, 'why': ''}))
        script = ('wait 200\ntap 300 282\nwait 300\ntap 500 1350\nwait 250\n'
                  f'tap {keys["?123"][0]} {keys["?123"][1]}\nwait 160\n'
                  f'tap {sym["\""][0]} {sym["\""][1]}\nwait 100\n'
                  f'tap {sym["\\"][0]} {sym["\\"][1]}\nwait 100\n'
                  f'tap {sym["abc"][0]} {sym["abc"][1]}\nwait 160\n'
                  + type_script(keys, 'a')
                  + f'tap {keys["enter"][0]} {keys["enter"][1]}\nwait 400\n')
        x = run_sim(script, srv, root=root)
        op = [o for o in got if o.get('do') == 'open']
        aq = [o for o in got if o.get('do') == 'ask']
        check('open escapes an id with quote and backslash', op and op[0].get('id') == odd_id, op)
        check('ask escapes quote, backslash and keeps text exact', aq and aq[0] == {'do': 'ask', 'id': odd_id, 'text': '"\\a'}, aq)
        case_ok(x, 'ask escapes')
    finally:
        drop_roots([root])
    # 2. hold del deletes repeatedly; repeated key types nothing on lift
    root = new_root()
    try:
        got = []
        def srv2(listener, rootp, res, stop):
            c = accept_conn(listener, 2, stop); c.line(2, stop); c.line(2, stop)
            c.send(jline({'is': 'list', 'talks': [{'id': 'h', 'title': 'Hold', 'when': T0}]}))
            c.line(2, stop)
            c.send(jline({'is': 'talk', 'id': 'h', 'title': 'Hold', 'turns': []}))
            end = time.time() + 4
            while time.time() < end and not stop.is_set():
                try:
                    l = c.line(0.2, stop)
                except TimeoutError:
                    continue
                if l is None:
                    break
                got.append(json.loads(l))
        script = ('wait 200\ntap 300 282\nwait 300\ntap 500 1350\nwait 250\n'
                  + type_script(keys, 'abc')
                  + f'down {keys["del"][0]} {keys["del"][1]}\nwait 700\nup\nwait 150\n'
                  + type_script(keys, 'z')
                  + f'tap {keys["enter"][0]} {keys["enter"][1]}\nwait 350\n')
        x = run_sim(script, srv2, root=root)
        aq = [o for o in got if o.get('do') == 'ask']
        check('holding del repeats and deletes abc, then z is sent', aq and aq[0].get('text') == 'z', aq)
        case_ok(x, 'hold del')
    finally:
        drop_roots([root])
    # 3. Stop tap returns the field at once even when no done comes
    root = new_root()
    try:
        got = []
        def srv3(listener, rootp, res, stop):
            c = accept_conn(listener, 2, stop); c.line(2, stop); c.line(2, stop)
            c.send(jline({'is': 'list', 'talks': [{'id': 'q', 'title': 'Quit', 'when': T0}]}))
            c.line(2, stop)
            c.send(jline({'is': 'talk', 'id': 'q', 'title': 'Quit', 'turns': []}))
            end = time.time() + 3
            while time.time() < end and not stop.is_set():
                try:
                    l = c.line(0.2, stop)
                except TimeoutError:
                    continue
                if l is None:
                    break
                obj = json.loads(l); got.append(obj)
                if obj.get('do') == 'ask':
                    c.send(jline({'is': 'piece', 'id': 'q', 'text': 'partial kept'}))
        script = ('wait 200\ntap 300 282\nwait 300\ntap 500 1350\nwait 250\n'
                  + type_script(keys, 'q')
                  + f'tap {keys["enter"][0]} {keys["enter"][1]}\nwait 400\n'
                  + 'tap 500 1350\nwait 350\ndump ' + root + '/dumps/nd.pgm\nwait 150\n')
        x = run_sim(script, srv3, root=root)
        check('Stop sent without done', any(o.get('do') == 'stop' for o in got), got)
        d = os.path.join(root, 'dumps', 'nd.pgm')
        check('field normal after Stop with no done', find_text_boxes(d, FONT_UI, 32, 'Type a question', '40') != [])
        check('partial kept after Stop with no done', find_text_boxes(d, FONT_UI, 34, 'partial kept') != [])
        case_ok(x, 'stop no done')
    finally:
        drop_roots([root])


def t_piece_rate(S):
    S.begin('piece_rate')
    root = new_root()
    try:
        text = 'PACEDPIECES'
        log = os.path.join(root, 'sim.log')
        dump = os.path.join(root, 'dumps', 'rate.pgm')
        def srv(listener, rootp, res, stop):
            c = accept_conn(listener, 2, stop); c.line(2, stop); c.line(2, stop)
            c.send(jline({'is': 'list', 'talks': [{'id': 'r', 'title': 'Rate', 'when': T0}]}))
            c.line(2, stop)
            c.send(jline({'is': 'talk', 'id': 'r', 'title': 'Rate', 'turns': []}))
            while True:
                l = c.line(2, stop)
                if l is None:
                    break
                if b'"do":"ask"' in l:
                    for ch in text:
                        c.send(jline({'is': 'piece', 'id': 'r', 'text': ch}))
                        time.sleep(0.06)
                    time.sleep(0.06)
                    c.send(jline({'is': 'done', 'id': 'r', 'ok': True, 'why': ''}))
                    break
            c.wait_eof(0.5, stop)
        keys = get_keys()
        script = ('wait 600\ntap 300 282\nwait 500\ntap 500 1350\nwait 500\n'
                  + type_script(keys, 'go')
                  + f'tap {keys["enter"][0]} {keys["enter"][1]}\nwait 4000\ndump {dump}\nwait 150\n')
        x = run_sim(script, srv, root=root, timeout=12, env_extra={'SIM_REALTIME': '1', 'SIM_LOG': log})
        b = find_one(dump, FONT_UI, 34, text)
        if b: check_boxes('paced pieces all arrive in order', [b], (0, 200, SW, 1310))
        loglines = []
        try:
            for l in open(log):
                parts = l.rstrip('\n').split(' ', 2)
                if len(parts) == 3 and parts[1].replace('.', '').isdigit():
                    try: loglines.append((float(parts[1]), parts[2]))
                    except ValueError: pass
        except OSError:
            pass
        send_centers = [t for t, s in loglines if s.startswith('touchfile ') and s.endswith(f'{keys["enter"][0]} {keys["enter"][1]}')]
        ask_t = send_centers[-1] if send_centers else 0
        # one viewport A2 refresh per piece update; its log time is when the next update flushes it
        stamps = [t for t, s in loglines if t >= ask_t - 1 and s.startswith('refresh ') and 'top=200 ' in s and 'bottom=1309 ' in s and 'wf=A2' in s]
        uniq = sorted(set(stamps))
        gaps = [uniq[i + 1] - uniq[i] for i in range(len(uniq) - 1)]
        most = max((sum(1 for t in uniq if a <= t < a + 1000) for a in uniq), default=0)
        check('piece refreshes are at least 250 ms apart (at most 4 a second)',
              len(uniq) >= 2 and all(g >= 240 for g in gaps) and most <= 4, (len(stamps), gaps, most))
        case_ok(x, 'piece rate')
    finally:
        drop_roots([root])


def _free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    p = s.getsockname()[1]
    s.close()
    return p


def _late_mac(port):
    """A fake Mac whose first connection is refused (closed) and that serves the next one."""
    def serve(listener, root, res, stop):
        res['lines'] = []
        ls = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        ls.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        ls.settimeout(0.05)
        try:
            ls.bind(('127.0.0.1', port))
            ls.listen(8)
        except OSError as e:
            res['mac_err'] = repr(e)
            ls.close()
            return
        conn = None
        try:
            end = time.time() + 4
            first = True
            while time.time() < end and not stop.is_set():
                try:
                    c, _ = ls.accept()
                except socket.timeout:
                    continue
                if first:
                    first = False
                    try:
                        c.close()
                    except OSError:
                        pass
                    continue
                conn = Conn(c)
                break
            if not conn:
                return
            end = time.time() + 5
            while time.time() < end and not stop.is_set():
                try:
                    l = conn.line(0.1, stop)
                except TimeoutError:
                    continue
                if l is None:
                    break
                res['lines'].append(l.decode())
                try:
                    obj = json.loads(l)
                except ValueError:
                    continue
                if obj.get('do') == 'new':
                    conn.send(jline({'is': 'talk', 'id': 'n1', 'title': '', 'turns': []}))
                elif obj.get('do') == 'ask':
                    conn.send(jline({'is': 'piece', 'id': 'n1', 'text': 'answer one'}))
                    conn.send(jline({'is': 'done', 'id': 'n1', 'ok': True, 'why': ''}))
        finally:
            if conn:
                conn.close()
            ls.close()
    return serve


def t_ask_early(S):
    S.begin('ask_early')
    keys = get_keys()
    # 1. without the Mac: a tap shows the pressed button in one A2 refresh and opens the new-talk page at once
    root = new_root()
    try:
        port = _free_port()
        before = os.path.join(root, 'dumps', 'before.pgm')
        pressed = os.path.join(root, 'dumps', 'pressed.pgm')
        page = os.path.join(root, 'dumps', 'page.pgm')
        script = (f'wait 200\ndump {before}\ndown 900 140\nwait 60\ndump {pressed}\nup\n'
                  f'wait 150\ndump {page}\nwait 100\n')
        x = run_sim(script, None, root=root, listen=False, env_extra={'INK_AI_PORT': str(port)})
        case_ok(x, 'new talk offline')
        refs = refreshes(x['out'])
        press = [(i, r) for i, r in enumerate(refs) if r['wf'] == 'A2' and
                 (r['left'], r['top'], r['right'], r['bottom']) == (786, 80, 1015, 157)]
        full = [i for i, r in enumerate(refs) if r['wf'] == 'GC16' and r['top'] == 40 and r['bottom'] == 1447]
        check('offline New talk: pressed look is one fast A2 refresh of the button',
              len(press) == 1 and bool(full) and press[0][0] < full[-1], refs[:6])
        p0, p1, p2 = pgm(before), pgm(pressed), pgm(page)
        d0 = sum(v < 128 for y in range(80, 158) for v in p0[y * SW + 786:y * SW + 1016]) if p0 else 0
        d1 = sum(v < 128 for y in range(80, 158) for v in p1[y * SW + 786:y * SW + 1016]) if p1 else 0
        check('offline New talk: pressed look is drawn at once', d1 > d0 + 3000, (d0, d1))
        b = find_one(page, FONT_UI, 32, 'Connecting to the Mac ...', '40')
        if b:
            check_boxes('offline new talk: quiet Connecting line', [b], (0, 200, SW, 1310))
        check('offline new talk page is open with its field', p2 is not None and dark_box_in(p2, 40, 1310, 932, 1390, 160) is not None)
    finally:
        drop_roots([root])

    # 2. after 20 s without a link the quiet line says the Mac is not there and that it keeps trying
    root = new_root()
    try:
        port = _free_port()
        early = os.path.join(root, 'dumps', 'early.pgm')
        almost = os.path.join(root, 'dumps', 'almost.pgm')
        late = os.path.join(root, 'dumps', 'late.pgm')
        script = (f'wait 300\ntap 900 140\nwait 300\ndump {early}\n'
                  f'wait 19000\ndump {almost}\nwait 1200\ndump {late}\nwait 100\n')
        x = run_sim(script, None, root=root, listen=False, env_extra={'INK_AI_PORT': str(port)})
        case_ok(x, 'new talk 20 s')
        b0 = find_one(early, FONT_UI, 32, 'Connecting to the Mac ...', '40')
        if b0:
            check_boxes('slow link: Connecting line at first', [b0], (0, 200, SW, 1310))
        check('slow link: still Connecting after 19 s',
              find_text_boxes(almost, FONT_UI, 32, 'Connecting to the Mac ...', '40') != [] and
              find_text_boxes(almost, FONT_UI, 32, 'The Mac is not there. I keep trying.', '40') == [])
        b1 = find_one(late, FONT_UI, 32, 'The Mac is not there. I keep trying.', '40')
        if b1:
            check_boxes('slow link: after 20 s says he keeps trying', [b1], (0, 200, SW, 1310))
        check('slow link: Connecting line is gone after 20 s',
              find_text_boxes(late, FONT_UI, 32, 'Connecting to the Mac ...', '40') == [])
    finally:
        drop_roots([root])

    # 3. he can type while the Mac is away; the question goes out by itself when the link comes up
    root = new_root()
    try:
        port = _free_port()
        dump = os.path.join(root, 'dumps', 'early_answer.pgm')
        script = ('wait 100\ntap 900 140\nwait 30\ntap 500 1350\nwait 120\nkeys\nwait 50\n'
                  + type_script(keys, 'early', 10)
                  + f'tap {keys["enter"][0]} {keys["enter"][1]}\nwait 1800\ndump {dump}\nwait 100\n')
        x = run_sim(script, _late_mac(port), root=root, listen=False, timeout=15,
                    env_extra={'INK_AI_PORT': str(port), 'SIM_REALTIME': '1'})
        case_ok(x, 'typing before link')
        lines = x.get('lines') or []
        asks = [json.loads(l) for l in lines if '"do":"ask"' in l]
        check('offline new talk: keys open and accept typing before the link',
              'keys end' in x['out'] and sum(1 for l in x['out'].splitlines() if l.startswith('key ')) > 30)
        check('offline question goes out by itself when the link comes up',
              sum(1 for l in lines if '"do":"new"' in l) == 1 and asks == [{'do': 'ask', 'id': 'n1', 'text': 'early'}],
              (lines, asks))
        b = find_one(dump, FONT_UI, 34, 'answer one')
        if b:
            check_boxes('early question gets its answer', [b], (0, 200, SW, 1310))
    finally:
        drop_roots([root])

    # 4. tap Ask five times before the link is up; link comes up; one talk, one question
    root = new_root()
    try:
        port = _free_port()
        conn_pic = os.path.join(root, 'dumps', 'connecting.pgm')
        ans_pic = os.path.join(root, 'dumps', 'answer.pgm')
        script = ('wait 100\n' + 'tap 900 140\nwait 20\n' * 5 + f'dump {conn_pic}\nwait 1100\n'
                  'tap 500 1350\nwait 200\n' + type_script(keys, 'hi')
                  + f'tap {keys["enter"][0]} {keys["enter"][1]}\nwait 900\ndump {ans_pic}\nwait 100\n')
        x = run_sim(script, _late_mac(port), root=root, listen=False, timeout=15,
                    env_extra={'INK_AI_PORT': str(port), 'SIM_REALTIME': '1'})
        case_ok(x, 'spam before link')
        lines = x.get('lines') or []
        asks = [json.loads(l) for l in lines if '"do":"ask"' in l]
        check('five taps before the link send one new', sum(1 for l in lines if '"do":"new"' in l) == 1, lines)
        check('after the link one ask with the typed question', asks == [{'do': 'ask', 'id': 'n1', 'text': 'hi'}], asks)
        b0 = find_one(conn_pic, FONT_UI, 32, 'Connecting to the Mac ...', '40')
        if b0:
            check_boxes('spam page still says Connecting', [b0], (0, 200, SW, 1310))
        b = find_one(ans_pic, FONT_UI, 34, 'answer one')
        if b:
            check_boxes('spammed question gets its answer', [b], (0, 200, SW, 1310))
    finally:
        drop_roots([root])

    # 5. five taps on an already empty new talk do nothing more: no second new, no ask, no redraw
    root = new_root()
    try:
        got = []
        def srv(listener, rootp, res, stop):
            c = accept_conn(listener, 2, stop); c.line(2, stop); c.line(2, stop)
            c.send(jline({'is': 'list', 'talks': []}))
            end = time.time() + 3
            while time.time() < end and not stop.is_set():
                try:
                    l = c.line(0.1, stop)
                except TimeoutError:
                    continue
                if l is None:
                    break
                got.append(l.decode())
                if b'"do":"new"' in l:
                    c.send(jline({'is': 'talk', 'id': 'n1', 'title': '', 'turns': []}))
        dump1 = os.path.join(root, 'dumps', 'before.pgm')
        dump2 = os.path.join(root, 'dumps', 'after.pgm')
        script = ('wait 250\ntap 900 140\nwait 400\n' + f'dump {dump1}\nwait 50\n'
                  + 'tap 900 140\nwait 80\n' * 5 + f'dump {dump2}\nwait 150\n')
        x = run_sim(script, srv, root=root)
        case_ok(x, 'spam empty talk')
        check('five taps on an empty talk send nothing more', got == ['{"do":"new"}'], got)
        p1, p2 = pgm(dump1), pgm(dump2)
        check('five taps on an empty talk redraw nothing', p1 is not None and p1 == p2)
        refs = refreshes(x['out'])
        btn = [r for r in refs if r['wf'] == 'A2' and (r['left'], r['top'], r['right'], r['bottom']) == (786, 80, 1015, 157)]
        check('five taps on an empty talk show no extra pressed refresh', len(btn) == 1 and len(refs) <= 5,
              (len(btn), len(refs)))
    finally:
        drop_roots([root])


# ---- main ----------------------------------------------------------------------------------------------------------

GROUPS = [
    ('json', t_json),
    ('list_messages', t_list_messages),
    ('talk_fonts', t_talk_draw_fonts),
    ('keys_ask_stop', t_keys_ask_stop),
    ('pieces_done_say', t_pieces_done_say),
    ('list_refresh', t_list_refresh),
    ('remove_restart', t_remove_restart),
    ('notes_delete', t_notes_delete),
    ('remove_safety', t_remove_safety),
    ('remove_edges', t_remove_edges),
    ('hold_remove', t_hold_remove),
    ('saved_offline', t_saved_offline),
    ('big_talk', t_big_talk),
    ('mac_goes_comes', t_mac_goes_comes),
    ('long_talk_perf', t_long_talk_perf),
    ('list_scroll_new', t_list_scroll_new),
    ('stream_follow', t_stream_follow),
    ('escapes_hold_stop_no_done', t_escapes_hold_stop_no_done),
    ('piece_rate', t_piece_rate),
    ('ask_early', t_ask_early),
]


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', action='append', default=[])
    args = ap.parse_args(argv)
    os.makedirs(WORK, exist_ok=True)
    selected = [(n, f) for n, f in GROUPS if not args.only or any(o in n for o in args.only)]
    class S:
        def begin(self, g):
            self.group = g
    for name, fn in selected:
        try:
            fn(S())
        except Exception as e:
            import traceback
            traceback.print_exc()
            check(f'{name}: group finished', False, repr(e))
    for n, detail in FAILS:
        print(f'FAIL [{n}] {detail}'[:1000])
    print(f'{CHECK_COUNT} checks, {len(FAILS)} failed')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
