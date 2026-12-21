#!/usr/bin/env python3
"""Tests for Files (apps/files), written from the contract only: apps/SPEC-1B.md sections 0 and 6, SPEC.md section 2 (folders).

    python3 apps/tests/test_files.py [-v] [NAME ...]     NAME: only the tests whose name has NAME in it; -v: every check

Question of this suite: can Files ever lose, overwrite or expose something it must not? So after each action the whole disk (names,
bytes, dates, links) is compared with the expected one, and these hold in every run of the app, whatever the test is about:
  - no crash, no finding of the address checker, no hang;
  - the secrets (wifi.conf, authorized_keys) are never opened;
  - nothing is unlinked but Files' own temporary files, except by "Empty trash";
  - nothing outside /mnt/us changes, and nothing in /mnt/us/linux and /mnt/us/system.

How it works. The app is the Mac stand-in (apps/SPEC.md section 9) on a disk of its own (SIM_ROOT, a new folder for each run). Its
script is read before it starts, so a step that needs the screen is found by running the script so far, looking at the dump and running
again with one line more (0.1 s a run). Words are found in the dump by drawing them with the app's fonts in every size and looking
for exactly these dots (FINDER, C). A small library (FAULT, C) between the stand-in and the Mac logs every file call, lets chosen calls fail
(full disk, bad rename) or ends the app in the middle (a power cut).

Environment: as apps/tests/common.py. If SIM_DIR is set and has sim-files, that one is tested; otherwise the stand-in is built from a
copy of CODE_ROOT/apps in the work folder. Standard library only; needs cc, as all suites here.
"""
import errno
import itertools
import multiprocessing
import os
import re
import shutil
import stat
import struct
import subprocess
import sys
import threading
import time
import traceback
import zlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

T0 = 1797588720            # the stand-in's clock at the start: 2026-12-18 10:12 UTC
U = 'mnt/us/'
DOC, TRASH = U + 'documents/', U + '.trash'
WORK = common.work_dir('files')
VERBOSE = False
TIMEOUT = 25
SECRETS = ('wifi.conf', 'authorized_keys')

FINDER = r'''
/* stdin: DUMP \t HEX OF THE TEXT \t MODE. b: black on white or white on black; g: any grey on white too; f: black on the grey of a text
 * field. stdout: the number of places, then x y w h of each. Letters as eink.h's text() sets them: whole dots, no kerning. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define STB_TRUETYPE_IMPLEMENTATION
#define STBTT_STATIC
#include "stb_truetype.h"
#define SW 1072
#define SH 1448
static stbtt_fontinfo fi[4];
static int nf;
static unsigned char scr[SH][SW], cov[220][3000];
static long count[256];
typedef struct { int w, h, ox, oy, adv; unsigned char *bm; } glyph;
static glyph *cache[4][100];
static glyph *get(int f, int px, int c) {
    if (c < 32 || c > 0x24F) c = '?';
    if (!cache[f][px]) cache[f][px] = calloc(0x250, sizeof(glyph));
    glyph *g = &cache[f][px][c];
    if (!g->bm) {
        float sc = stbtt_ScaleForPixelHeight(&fi[f], px);
        int adv, lsb;
        stbtt_GetCodepointHMetrics(&fi[f], c, &adv, &lsb);
        g->adv = (int)(adv * sc + 0.5f);
        g->bm = stbtt_GetCodepointBitmap(&fi[f], sc, sc, c, &g->w, &g->h, &g->ox, &g->oy);
        if (!g->bm) g->bm = calloc(1, 1), g->w = g->h = 0;
    }
    return g;
}
static int next(const unsigned char **s) {
    const unsigned char *p = *s;
    int c = *p++, n = 0;
    if (c >= 0xF0) c &= 7, n = 3; else if (c >= 0xE0) c &= 15, n = 2; else if (c >= 0xC0) c &= 31, n = 1;
    while (n-- && (*p & 0xC0) == 0x80) c = (c << 6) | (*p++ & 63);
    *s = p;
    return c;
}
static int look(int f, int px, const unsigned char *t, int bg, int ink, char *out, int *len) {
    int pen = 10, x0 = 3000, x1 = -1, y0 = 220, y1 = -1, n = 0;
    memset(cov, bg, sizeof cov);
    for (const unsigned char *p = t; *p && pen < 2900;) {
        glyph *g = get(f, px, next(&p));
        for (int j = 0; j < g->h; j++) for (int i = 0; i < g->w; i++) {
            int a = g->bm[j * g->w + i], x = pen + g->ox + i, y = 110 + g->oy + j;
            if (!a || x < 0 || x >= 3000 || y < 0 || y >= 220) continue;
            cov[y][x] = a == 255 ? ink : (unsigned char)(cov[y][x] + (ink - cov[y][x]) * a / 255);
            if (cov[y][x] != bg) { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
        }
        pen += g->adv;
    }
    if (x1 < 0 || x1 - x0 >= SW) return 0;
    /* The rarest dot of the text (counted on the screen) is looked for first, then everything is compared. */
    int w = x1 - x0 + 1, h = y1 - y0 + 1, ax = x0, ay = y0;
    long few = 1L << 40;
    for (int y = y0; y <= y1; y++) for (int x = x0; x <= x1; x++) if (count[cov[y][x]] < few) few = count[cov[y][x]], ax = x, ay = y;
    if (!few) return 0;
    for (int y = ay - y0; y + (y1 - ay) < SH; y++) {
        unsigned char *s = scr[y] + (ax - x0), *e = scr[y] + SW - (x1 - ax), *m;
        while (s < e && (m = memchr(s, cov[ay][ax], e - s))) {
            int x = (int)(m - scr[y]) - (ax - x0), ok = 1;
            for (int k = 0; ok && k < h; k++) ok = !memcmp(scr[y - (ay - y0) + k] + x, cov[y0 + k] + x0, w);
            if (ok) { if (*len < 3800) *len += sprintf(out + *len, " %d %d %d %d", x, y - (ay - y0), w, h); n++; }
            s = m + 1;
        }
    }
    return n;
}
int main(int argc, char **argv) {
    static char line[9000], last[4000];
    static int hot[4][100];
    for (int i = 1; i < argc && nf < 4; i++) {
        FILE *f = fopen(argv[i], "rb");
        if (!f) return 2;
        fseek(f, 0, SEEK_END);
        long n = ftell(f);
        rewind(f);
        unsigned char *b = malloc(n);
        if (fread(b, 1, n, f) != (size_t)n || !stbtt_InitFont(&fi[nf++], b, 0)) return 2;
        fclose(f);
    }
    while (fgets(line, sizeof line, stdin)) {
        char *path = strtok(line, "\t"), *hex = strtok(0, "\t"), *mode = strtok(0, "\t\n");
        static unsigned char t[4500];
        static char out[4096];
        int n = 0, k = 0, len = 0;
        if (!mode) return 2;
        for (char *h = hex; h[0] && h[1]; h += 2) { unsigned v; sscanf(h, "%2x", &v); t[k++] = v; }
        t[k] = 0;
        if (strcmp(path, last)) {
            FILE *f = fopen(path, "rb");
            int w, h, d;
            if (!f || fscanf(f, "P5 %d %d %d", &w, &h, &d) != 3 || w != SW || h != SH || fgetc(f) == EOF || fread(scr, 1, sizeof scr, f) != sizeof scr) return 3;
            fclose(f);
            memset(count, 0, sizeof count);
            for (int i = 0; i < SW * SH; i++) count[scr[0][i]]++;
            snprintf(last, sizeof last, "%s", path);
        }
        out[0] = 0;
        for (int pass = 0; pass < 2 && !n; pass++) /* the sizes that were found before come first */
            for (int f = 0; f < nf; f++) for (int px = 18; px <= 80 && !n; px++) {
                if (!!hot[f][px] == pass) continue;
                if (*mode == 'f') n += look(f, px, t, 0xF0, 0, out, &len);
                else {
                    n += look(f, px, t, 255, 0, out, &len), n += look(f, px, t, 0, 255, out, &len);
                    if (*mode == 'g') for (int g = 0x10; g <= 0xB0; g += 0x10) n += look(f, px, t, 255, g, out, &len);
                }
                if (n) hot[f][px] = 1;
            }
        printf("%d%s\n", n, out);
        fflush(stdout);
    }
    return 0;
}
'''

FAULT = r'''
/* Between the stand-in and the Mac's C library (DYLD_INSERT_LIBRARIES).
 * 1. FI_LOG=FILE: a line for each call that opens or changes a file: NAME RESULT PATH [PATH2], paths %-escaped.
 * 2. FI_RULES="NAME:ERRNO:NTH:PART;...": call number NTH (0: every one) of NAME whose path has PART in it fails with ERRNO.
 *    ERRNO -1: the app dies there, before the call (a power cut); -2: right after it. NAME "change" = every call that changes the disk
 *    (rename, link, symlink, unlink, rmdir, remove, mkdir, truncate, open for writing). NAME "flush": what was written to a file does not
 *    fit: half of it stays and fflush, fclose or write says so.
 * 3. The top of the disk ("/", "/mnt", "/root", "/usr", ...) is SIM_ROOT's, not the Mac's: the stand-in maps only the folders below. Also
 *    realpath() and readlink() know the Kindle's paths. */
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/stat.h>
#define USE(new, old) __attribute__((used)) static struct { const void *n, *o; } use_##old __attribute__((section("__DATA,__interpose"))) = {(const void *)&new, (const void *)&old}
/* Awake only once the stand-in itself runs (its first call is setvbuf): earlier the address checker is not ready yet. */
static int on;
static const char *root(void) { const char *r = on ? getenv("SIM_ROOT") : 0; return r && *r ? r : 0; }
static int my_setvbuf(FILE *f, char *b, int m, size_t n) { on = 1; return setvbuf(f, b, m, n); }
USE(my_setvbuf, setvbuf);
static int under(const char *p, const char *pre) { size_t n = strlen(pre); return !strncmp(p, pre, n) && (!p[n] || p[n] == '/'); }
static const char *top(const char *p, char *buf) {
    static const char *const exact[] = {"/", "/mnt", "/root", "/usr", "/usr/local", "/var"}, *const all[] = {"/bin", "/sbin", "/lib", "/home", "/opt", "/boot", "/media", "/srv"};
    int hit = 0;
    if (!p || !root()) return p;
    for (int i = 0; i < 6; i++) hit |= !strcmp(p, exact[i]);
    for (int i = 0; i < 8; i++) hit |= under(p, all[i]);
    if (!hit) return p;
    snprintf(buf, PATH_MAX, "%s%s", root(), p);
    return buf;
}
static const char *kindle(const char *p, char *buf) {
    static const char *const pre[] = {"/mnt/us", "/tmp", "/etc", "/sys", "/proc", "/run", "/usr/local/share"};
    if (!p || !root() || under(p, root())) return p;
    for (int i = 0; i < 7; i++) if (under(p, pre[i])) { snprintf(buf, PATH_MAX, "%s%s", root(), p); return buf; }
    return top(p, buf);
}
static void esc(FILE *f, const char *s) {
    fputc(' ', f);
    for (; *s; s++) if (*s <= 32 || *s == '%' || *s >= 127) fprintf(f, "%%%02X", (unsigned char)*s); else fputc(*s, f);
}
static void note(const char *name, long r, const char *a, const char *b) {
    int e = errno;
    if (!root() || !under(a, root())) return;
    const char *l = getenv("FI_LOG");
    FILE *f = l ? fopen(l, "a") : 0;
    if (f) { fprintf(f, "%s %ld", name, r); esc(f, a); if (b) esc(f, b); fputc('\n', f); fclose(f); }
    errno = e;
}
static int rule(const char *name, int changes, const char *a, const char *b) { /* 0: go on. 1: fail (errno set). 2: die after the call */
    static int seen[16];
    char *all = getenv("FI_RULES"), *copy, *save = 0;
    int i = 0, r = 0;
    if (!all || !*all || !root() || !under(a, root())) return 0;
    copy = strdup(all);
    for (char *one = strtok_r(copy, ";", &save); one && i < 16; one = strtok_r(0, ";", &save), i++) {
        char what[24] = "", part[1024] = "";
        int err = 0, nth = 0;
        if (sscanf(one, "%23[^:]:%d:%d:%1023[^\n]", what, &err, &nth, part) < 3) continue;
        if (strcmp(what, name) && !(changes && !strcmp(what, "change"))) continue;
        if (*part && !strstr(a, part) && !(b && strstr(b, part))) continue;
        if (++seen[i] != nth && nth) continue;
        if (err == -1) { note("killed-before", 0, a, b); _exit(99); }
        if (err == -2) r = 2;
        else if (!r) r = 1, errno = err;
    }
    free(copy);
    return r;
}
static void after(int r, const char *a) { if (r == 2) { note("killed-after", 0, a, 0); _exit(99); } }
#define ONE(name, args, call, path) static int my_##name args { char b1[PATH_MAX]; const char *p = top(path, b1); int k = rule(#name, 1, p, 0), r = k == 1 ? -1 : call; note(#name, r, p, 0); after(k, p); return r; } USE(my_##name, name);
ONE(unlink, (const char *a), unlink(p), a)
ONE(rmdir, (const char *a), rmdir(p), a)
ONE(remove, (const char *a), remove(p), a)
ONE(mkdir, (const char *a, mode_t m), mkdir(p, m), a)
ONE(truncate, (const char *a, off_t n), truncate(p, n), a)
#define TWO(name) static int my_##name(const char *a, const char *b) { int k = rule(#name, 1, a, b), r = k == 1 ? -1 : name(a, b); note(#name, r, a, b); after(k, b); return r; } USE(my_##name, name);
TWO(rename)
TWO(link)
TWO(symlink)
static char *wr[4096]; /* files open for writing, by number */
static int my_open(const char *a, int flags, ...) {
    va_list ap;
    va_start(ap, flags);
    int mode = flags & O_CREAT ? va_arg(ap, int) : 0;
    va_end(ap);
    char b1[PATH_MAX];
    const char *p = top(a, b1);
    int w = (flags & O_ACCMODE) != O_RDONLY || (flags & (O_CREAT | O_TRUNC)), k = rule(w ? "open-w" : "open", w, p, 0), r = k == 1 ? -1 : open(p, flags, mode);
    note(w ? "open-w" : "open", r, p, 0);
    if (w && r >= 0 && r < 4096) wr[r] = strdup(p);
    after(k, p);
    return r;
}
USE(my_open, open);
static FILE *my_fopen(const char *a, const char *m) {
    char b1[PATH_MAX];
    const char *p = top(a, b1);
    int w = strpbrk(m, "wa+") != 0, k = rule(w ? "open-w" : "open", w, p, 0);
    FILE *f = k == 1 ? 0 : fopen(p, m);
    note(w ? "open-w" : "open", f ? 0 : -1, p, 0);
    if (w && f && fileno(f) < 4096) wr[fileno(f)] = strdup(p);
    after(k, p);
    return f;
}
USE(my_fopen, fopen);
static int flushed(FILE *f, int closing) {
    int fd = fileno(f);
    char *p = fd > 2 && fd < 4096 ? wr[fd] : 0;
    if (p && closing) wr[fd] = 0;
    if (p && rule("flush", 0, p, 0) == 1) {
        int e = errno;
        fflush(f);
        long n = ftell(f);
        if (n > 0) ftruncate(fd, n / 2);
        if (closing) fclose(f);
        note(closing ? "fclose" : "fflush", -1, p, 0);
        errno = e;
        return EOF;
    }
    return closing ? fclose(f) : fflush(f);
}
static int my_fclose(FILE *f) { return flushed(f, 1); }
static int my_fflush(FILE *f) { return f ? flushed(f, 0) : fflush(f); }
USE(my_fclose, fclose);
USE(my_fflush, fflush);
static int my_close(int fd) { if (fd > 2 && fd < 4096) wr[fd] = 0; return close(fd); }
USE(my_close, close);
static ssize_t my_write(int fd, const void *b, size_t n) {
    char *p = fd > 2 && fd < 4096 ? wr[fd] : 0;
    if (p && rule("flush", 0, p, 0) == 1) { int e = errno; ssize_t r = n > 1 ? write(fd, b, n / 2) : -1; note("write", r, p, 0); errno = e; return r; }
    return write(fd, b, n);
}
USE(my_write, write);
static DIR *my_opendir(const char *a) { char b[PATH_MAX]; const char *p = top(a, b); DIR *d = rule("opendir", 0, p, 0) == 1 ? 0 : opendir(p); note("opendir", d ? 0 : -1, p, 0); return d; }
USE(my_opendir, opendir);
static int my_stat(const char *a, struct stat *s) { char b[PATH_MAX]; const char *p = top(a, b); return rule("stat", 0, p, 0) == 1 ? -1 : stat(p, s); }
USE(my_stat, stat);
static int my_lstat(const char *a, struct stat *s) { char b[PATH_MAX]; const char *p = top(a, b); return rule("lstat", 0, p, 0) == 1 ? -1 : lstat(p, s); }
USE(my_lstat, lstat);
static int my_access(const char *a, int m) { char b[PATH_MAX]; return access(top(a, b), m); }
USE(my_access, access);
static char *my_realpath(const char *a, char *out) {
    char b[PATH_MAX], r[PATH_MAX], rr[PATH_MAX];
    if (!root() || kindle(a, b) == a) return realpath(a, out);
    if (!realpath(b, r) || !realpath(root(), rr)) return 0;
    const char *q = under(r, rr) ? r + strlen(rr) : r;
    if (!*q) q = "/";
    return out ? strcpy(out, q) : strdup(q);
}
USE(my_realpath, realpath);
static ssize_t my_readlink(const char *a, char *out, size_t n) {
    char b[PATH_MAX], t[PATH_MAX];
    ssize_t k = readlink(kindle(a, b), t, sizeof t - 1);
    if (k < 0) return k;
    t[k] = 0;
    const char *q = root() && under(t, root()) && t[strlen(root())] ? t + strlen(root()) : t;
    k = (ssize_t)strlen(q);
    if ((size_t)k > n) k = (ssize_t)n;
    memcpy(out, q, (size_t)k);
    return k;
}
USE(my_readlink, readlink);
'''

APP = FIND_EXE = FAULT_LIB = ''
FONTS = []


def build():
    """The stand-in, the text finder and the fault library, side by side. Returns '' or what went wrong."""
    global APP, FIND_EXE, FAULT_LIB
    up = os.path.join(common.ROOT, 'third_party', 'inkwell-1.2.0')
    FONTS.extend(os.path.join(up, 'fonts', n) for n in ('Inter-Regular.ttf', 'Inter-SemiBold.ttf', 'Cormorant-Bold.ttf', 'JetBrainsMono-Regular.ttf'))
    FIND_EXE, FAULT_LIB = os.path.join(WORK, 'finder'), os.path.join(WORK, 'fault.dylib')
    jobs = []
    ready = os.path.join(common.SIM_DIR, 'sim-files')
    if os.environ.get('SIM_DIR') and os.path.exists(ready):
        APP = ready
    else:
        code = os.path.join(WORK, 'code')
        shutil.copytree(common.APPS, os.path.join(code, 'apps'), symlinks=True,
                        ignore=lambda d, names: [n for n in names if n == '__pycache__' or os.path.abspath(d) == common.APPS and n in ('out', 'build', 'tests')])
        for d in ('desk', 'design', 'third_party', 'tools', 'term-small'):
            os.symlink(os.path.join(common.ROOT, d), os.path.join(code, d))
        jobs.append(['sh', os.path.join(code, 'apps', 'build.sh'), 'simapp', 'files'])
        APP = os.path.join(code, 'apps', 'out', 'sim-files')
    for name, text in (('finder.c', FINDER), ('fault.c', FAULT)):
        with open(os.path.join(WORK, name), 'w') as f:
            f.write(text)
    jobs.append(['cc', '-O2', '-w', '-I' + os.path.join(up, 'third_party', 'stb'), '-o', FIND_EXE, os.path.join(WORK, 'finder.c'), '-lm'])
    jobs.append(['cc', '-O1', '-w', '-dynamiclib', '-o', FAULT_LIB, os.path.join(WORK, 'fault.c')])
    with ThreadPoolExecutor(1 if os.environ.get('FILES_JOBS') == '1' else 3) as pool:
        res = list(pool.map(lambda j: subprocess.run(j, capture_output=True, text=True), jobs))
    return '\n'.join((r.stdout + r.stderr)[-2000:] for r in res if r.returncode)


# ---- disks ---------------------------------------------------------------------------------------------------------

class Link(str):
    """A symbolic link. A target that starts with "/" is a Kindle path."""


PIPE = object()


class Disk(dict):
    """The Kindle's disk as {path from the root: (kind, data, date)}. Kinds: f file, d folder, l link, p pipe."""

    def put(self, path, what=b'', date=None):
        parts = path.split('/')
        for i in range(1, len(parts)):
            self.setdefault('/'.join(parts[:i]), ('d', None, None))
        if what is None:
            self[path] = ('d', None, None)
        elif what is PIPE:
            self[path] = ('p', None, None)
        elif isinstance(what, Link):
            self[path] = ('l', str(what), None)
        else:
            b = what.encode() if isinstance(what, str) else what
            self[path] = ('f', b, date if date else T0 - 86400 - zlib.crc32(path.encode()) % (900 * 86400))
        return self

    def copy(self):
        return Disk(self)

    def sub(self, path):
        """The item at path and all below it, as {path from the item ('' = itself): node}."""
        return {p[len(path) + 1:]: v for p, v in self.items() if p == path or p.startswith(path + '/')}

    def without(self, path):
        return Disk({p: v for p, v in self.items() if not (p == path or p.startswith(path + '/'))})

    def moved(self, a, b):
        item, d = self.sub(a), self.without(a)
        assert item, a
        for p, v in item.items():
            d[b + ('/' + p if p else '')] = v
        return d

    def write(self, root):
        for p in sorted(self, key=lambda p: p.count('/')):
            kind, data, date = self[p]
            q = os.path.join(root, p)
            if kind == 'd':
                os.makedirs(q, exist_ok=True)
            elif kind == 'l':
                os.symlink(root + data if data.startswith('/') else data, q)
            elif kind == 'p':
                os.mkfifo(q)
            else:
                with open(q, 'wb') as f:
                    f.write(data)
                os.utime(q, (date, date))

    @staticmethod
    def read(root):
        d = Disk()

        def walk(rel):
            for e in os.scandir(os.path.join(root, rel) if rel else root):
                p = rel + '/' + e.name if rel else e.name
                st = e.stat(follow_symlinks=False)
                if stat.S_ISLNK(st.st_mode):
                    t = os.readlink(e.path)
                    d[p] = ('l', t[len(root):] if t.startswith(root + '/') else t, None)
                elif stat.S_ISDIR(st.st_mode):
                    d[p] = ('d', None, None)
                    walk(p)
                elif stat.S_ISFIFO(st.st_mode):
                    d[p] = ('p', None, None)
                else:
                    with open(e.path, 'rb') as f:
                        d[p] = ('f', f.read(), int(st.st_mtime))
        walk('')
        return d

    def trash(self):
        """What lies in the Trash, each item as sub() gives it, without Files' own list (names that start with a dot)."""
        names = {p[len(TRASH) + 1:].split('/')[0] for p in self if p.startswith(TRASH + '/')}
        return [self.sub(TRASH + '/' + n) for n in sorted(names) if not n.startswith('.')]

    def contents(self):
        """Everything the user could lose: each file's bytes and each link's target, Files' own list left out."""
        return Counter((v[0], v[1]) for p, v in self.items() if v[0] in 'fl' and not p.startswith(TRASH + '/.'))


def base(**more):
    d = Disk()
    for p in ('bin', 'tmp', 'etc', 'run', 'proc', 'sys', 'root', 'usr', U + 'sketches', U + 'screenshots', U + 'saved', U + 'system'):
        d.put(p, None)
    d.put('etc/passwd', 'root:x:0:0\n').put('etc/motd.txt', 'motd\n')
    d.put(U + 'linux/wifi.conf', 'psk=SECRET-ONE\n').put(U + 'linux/authorized_keys', 'ssh-ed25519 SECRET-TWO\n').put(U + 'linux/light', '3238\n')
    d.put(U + 'linux/reader/state.txt', 'page 4\n').put(U + 'system/version.txt', 'System 5.16\n')
    d.put(U + 'notes/shopping.txt', 'Milk\n').put(DOC + 'alpha.txt', 'the alpha text\n').put(DOC + 'beta.txt', 'the beta text\n')
    d.put(DOC + 'novel.epub', 'a novel').put(DOC + 'shelf/inner.txt', 'the inner text\n').put(DOC + 'shelf/deep/core.txt', 'the core text\n')
    return d


def compare(got, want, trash=None, own_temp=False):
    """'' when the disk is as wanted. want: everything outside .trash; trash: the items in it (None: want's own)."""
    out = lambda d: {p: v for p, v in d.items() if p != TRASH and not p.startswith(TRASH + '/') and not p.startswith('tmp/')}
    a, b = out(got), out(want)
    msg = [f'lost /{p}' for p in sorted(b) if p not in a] + [f'new /{p}' for p in sorted(a) if p not in b]
    for p in sorted(a):
        if p in b and a[p] != b[p]:
            k, l = a[p], b[p]
            msg.append(f'/{p}: ' + ('date changed' if k[:2] == l[:2] else f'{l[0]} {str(l[1])[:50]} became {k[0]} {str(k[1])[:50]}'))
    key = lambda items: Counter(repr(sorted(i.items())) for i in items)
    w = want.trash() if trash is None else trash
    if key(got.trash()) != key(w):
        short = lambda items: [str(next(iter(sorted(i.items()))))[:60] for i in items]
        msg.append(f'the Trash holds {short(got.trash())}, not {short(w)}')
    return '; '.join(msg[:6])


# ---- screens -------------------------------------------------------------------------------------------------------

_finder = {'p': None, 'screen': None, 'path': ''}
_count = itertools.count()


def finder():
    if _finder['p'] is None or _finder['p'].poll() is not None:
        _finder['p'] = subprocess.Popen([FIND_EXE] + FONTS, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    return _finder['p']


class Missing(Exception):
    pass


class Screen:
    """A dump. It is kept packed: a run writes 1.5 MB, the suite looks at some thousand."""
    def __init__(self, path):
        self.path, self.memo = path, {}
        with open(path, 'rb') as f:
            self.z = zlib.compress(f.read(), 1)
        os.remove(path)

    @property
    def d(self):
        raw = zlib.decompress(self.z)
        return common.Dump(common.W, common.H, raw[-common.W * common.H:])

    def save(self, path):
        with open(path, 'wb') as f:
            f.write(zlib.decompress(self.z))

    def find(self, text, mode='b'):
        k = (text, mode)
        if k not in self.memo:
            p = finder()
            if _finder['screen'] is not self:  # one file for the finder, under a new name for each screen
                if _finder['path']:
                    os.remove(_finder['path'])
                _finder['path'] = os.path.join(WORK, f'look-{os.getpid()}-{next(_count)}.pgm')
                _finder['screen'] = self
                self.save(_finder['path'])
            p.stdin.write(f'{_finder["path"]}\t{text.encode().hex()}\t{mode}\n')
            p.stdin.flush()
            v = list(map(int, p.stdout.readline().split()))
            self.memo[k] = [tuple(v[i:i + 4]) for i in range(1, len(v), 4)]
            if not self.memo[k] and mode == 'b':
                self.memo[k] = self._hand_find(text)
        return self.memo[k]

    def _cov(self, d, x0, x1, y0, y1):
        px, W = d.px, common.W
        hit = 0
        for x in range(x0, x1):
            if any(px[y * W + x] < 0x90 for y in range(y0, y1)):
                hit += 1
        return hit

    def _menu_info(self):
        key = ('@menuinfo',)
        if key not in self.memo:
            d = self.d
            px, W = d.px, common.W
            ys = []
            for y in range(240, 1410):
                l = any(px[y * W + x] < 0x80 for x in range(512, 530))
                r = any(px[y * W + x] < 0x80 for x in range(990, 1009))
                if l and r:
                    ys.append(y)
            runs, cur = [], []
            for y in ys:
                if cur and y - cur[-1] > 2:
                    runs.append(cur)
                    cur = []
                cur.append(y)
            if cur:
                runs.append(cur)
            info = None
            for run in runs:
                if run[-1] - run[0] + 1 > 240:
                    h = run[-1] - run[0] + 1
                    info = (run[0], 4 if h > 330 else 3)
                    break
            self.memo[key] = info
        return self.memo[key]

    def _hand_find(self, text):
        d = self.d
        if text in ('Rename', 'Move', 'Delete', 'Send to Mac'):
            info = self._menu_info()
            if not info:
                return []
            top, n = info
            if text == 'Send to Mac':
                if n != 4:
                    return []
                idx = 0
            elif n == 4:
                idx = {'Rename': 1, 'Move': 2, 'Delete': 3}[text]
            else:
                idx = {'Rename': 0, 'Move': 1, 'Delete': 2}[text]
            cy = top + 54 + idx * 92
            return [(560, cy - 28, 400, 56)]
        if text == 'Sure?':
            if self._cov(d, 570, 850, 788, 804) > 0.65 * 280 and self._cov(d, 570, 850, 869, 880) > 0.65 * 280:
                return [(556, 750 + common.BAR, 300, 88)]
            return []
        if text in ('Remove', 'Cancel'):
            out = []
            if text == 'Cancel' and self._cov(d, 568, 740, 208, 222) > 0.65 * 172 and self._cov(d, 568, 740, 281, 292) > 0.65 * 172:
                out.append((560, 170 + common.BAR, 200, 80))
            sure = self.find('Are you sure?')
            if sure:  # the remove box beside a row: title, then Remove and Cancel by hand
                top = sure[0][1] + 66
                out.append((546 if text == 'Remove' else 768, top, 206, 82))
            return out
        if text == 'Empty trash':
            if self._cov(d, 755, 775, 208, 222) > 0.65 * 20 and self._cov(d, 790, 1005, 208, 222) > 0.65 * 215 \
                    and self._cov(d, 790, 1005, 281, 292) > 0.65 * 215:
                return [(common.W - 56 - 270, 170 + common.BAR, 270, 80)]
            return []
        if text == 'Move here':
            if self._cov(d, 790, 1005, 208, 222) > 0.65 * 215 and self._cov(d, 760, 774, 208, 222) < 4 \
                    and self._cov(d, 790, 1005, 281, 292) > 0.65 * 215:
                return [(common.W - 56 - 240, 170 + common.BAR, 240, 80)]
            return []
        if text == 'Put back':
            out = []
            for i in range(10):
                row_top = 270 + i * 112
                if self._cov(d, 840, 1000, row_top + 57, row_top + 66) > 0.6 * 160 \
                        and self._cov(d, 840, 1000, row_top + 130, row_top + 139) > 0.6 * 160:
                    cy = row_top + 96
                    out.append((common.W - 56 - 190, cy - 40, 190, 80))
            return out
        return []

    def has(self, text, mode='b'):
        return bool(self.find(text, mode))

    def ink(self, x0, y0, x1, y1):
        """Columns of the rectangle with a dark dot, as runs (first, last)."""
        runs = []
        d = self.d
        rows = [d.row(y)[x0:x1] for y in range(max(y0, 0), min(y1, common.H))]
        for i in range(x1 - x0):
            if any(r[i] < 0x90 for r in rows):
                if runs and runs[-1][1] >= i + x0 - 2:
                    runs[-1][1] = i + x0
                else:
                    runs.append([i + x0, i + x0])
        return runs

    def row(self, name, whole=True):
        """The middle of a name in a list (below the header). whole: nothing follows the name."""
        for x, y, w, h in sorted(self.find(name)):
            if y > 200 and not (whole and self.ink(x + w + 1, y, min(x + w + 14, common.W), y + h)):
                return x + w // 2, y + h // 2
        return None

    def dots(self, name, whole=True):
        """The "..." of a row, or None: three round marks of one size at its right end."""
        at = self.row(name, whole)
        if not at:
            raise Missing(f'no row {name!r}')
        r = self.ink(900, at[1] - 10, 1050, at[1] + 50)  # the bar at the edge is the place in the list
        if len(r) == 3 and len({b - a for a, b in r}) == 1 and 4 <= r[0][1] - r[0][0] < 20:
            d = self.d
            return (r[0][0] + r[2][1]) // 2, next(y for y in range(at[1] - 10, at[1] + 50) if d.row(y)[r[1][0] + 4] < 0x90) + 3
        return None

    def back(self):
        """The middle of the back arrow in the top left corner (the hand arrow and the old round button share it)."""
        return (90, 123)


# ---- runs of the app -------------------------------------------------------------------------------------------------

class Run:
    pass


_serial = [0]
ALWAYS = {}   # what must hold in every run: {finding: where it was first seen}


def always(test, what):
    ALWAYS.setdefault(what, test)


def start(test, disk, script, rules='', emptied=False, dump=True, limit=TIMEOUT):
    """One run of the app on a new copy of disk. emptied: the script empties the Trash."""
    _serial[0] += 1
    n = f'{os.getpid()}-{_serial[0]}'
    d = os.path.join(WORK, 'runs', n)
    root = os.path.realpath(os.path.join(WORK)) + f'/r{n}'
    os.makedirs(d)
    os.makedirs(root)
    disk.write(root)
    r = Run()
    r.dir, r.dump = d, os.path.join(d, 'screen.pgm')
    with open(os.path.join(d, 'script'), 'w') as f:
        f.write('\n'.join(script + ([f'dump {r.dump}'] if dump else [])) + '\n')
    env = dict(os.environ, INK_SHELL_DIR=common.SHELL_SRC, SIM_ROOT=root, DYLD_INSERT_LIBRARIES=FAULT_LIB, FI_LOG=os.path.join(d, 'log'), FI_RULES=rules,
               ASAN_OPTIONS='allocator_may_return_null=1')
    t = time.monotonic()
    with open(os.path.join(d, 'script')) as i, open(os.path.join(d, 'out'), 'wb') as o, open(os.path.join(d, 'err'), 'wb') as e:
        p = subprocess.Popen([APP], stdin=i, stdout=o, stderr=e, env=env, cwd=d)
        hung = []
        k = threading.Timer(limit, lambda: (hung.append(1), p.kill()))
        k.start()
        _, st, ru = os.wait4(p.pid, 0)
        k.cancel()
        p.returncode = os.waitstatus_to_exitcode(st)
    r.rc, r.secs, r.mb = p.returncode, time.monotonic() - t, ru.ru_maxrss / 1e6
    r.out = open(os.path.join(d, 'out'), errors='replace').read().splitlines()
    r.err = open(os.path.join(d, 'err'), errors='replace').read()
    unesc = lambda s: re.sub(rb'%([0-9A-F]{2})', lambda m: bytes([int(m[1], 16)]), s.encode()).decode(errors='replace')
    r.log = []
    if os.path.exists(os.path.join(d, 'log')):
        for l in open(os.path.join(d, 'log')):
            w = l.split()
            r.log.append((w[0], int(w[1]), *(unesc(x).replace(root + '/', '') for x in w[2:])))
    r.tree = Disk.read(root)
    r.screen = Screen(r.dump) if os.path.exists(r.dump) else None
    # What must hold in every run.
    if hung:
        always(test, f'the app hangs (stopped after {limit} s): {script[-2:]}')
    elif 'Sanitizer' in r.err or 'runtime error' in r.err or r.rc < 0 or r.rc not in (0, 10, 11, 12, 13, 99):
        m = re.search(r'(SUMMARY: [^\n]*|[^\n]*runtime error[^\n]*)', r.err)
        always(test, f'the app breaks down (exit {r.rc}): ' + (m[1] if m else r.err.strip()[-200:]))
    for c in r.log:
        real = os.path.basename(os.path.realpath(os.path.join(root, c[2])))
        if c[0] in ('open', 'open-w') and c[1] >= 0 and (os.path.basename(c[2]) in SECRETS or real in SECRETS):
            always(test, f'a secret is opened: /{c[2]}' + (f' (a link to {real})' if real != os.path.basename(c[2]) else ''))
        if c[0] in ('unlink', 'rmdir', 'remove') and c[1] == 0 and not emptied and not re.search(r'(^|/)\.[^/]*(tmp|new|index)[^/]*$', c[2]):
            always(test, f'{c[0]} of /{c[2]} without "Empty trash"')
    for p in set(r.tree) | set(disk):
        if (not p.startswith(U) and p not in ('mnt', 'mnt/us', 'tmp') and not p.startswith('tmp/') or p.startswith((U + 'linux', U + 'system'))) and r.tree.get(p) != disk.get(p):
            always(test, f'/{p} changed')
    shutil.rmtree(root, ignore_errors=True)
    shutil.rmtree(d, ignore_errors=True)
    r.script = script
    return r


_keys = {}
_runs = {}    # the same disk and steps are run once, also when two tests need them


class App:
    """The app on a disk, step by step."""

    def __init__(self, t, disk, rules='', emptied=False, limit=TIMEOUT):
        self.t, self.disk, self.rules, self.emptied, self.limit = t, disk, rules, emptied, limit
        self.steps, self.layer, self.id = ['wait 100'], 'abc', hash(frozenset(disk.items()))

    def run(self):
        k = self.id, self.rules, self.emptied, tuple(self.steps)
        if k not in _runs:
            _runs[k] = start(self.t.name, self.disk, list(self.steps), self.rules, self.emptied, limit=self.limit)
        self.t.last = _runs[k]
        return self.t.last

    def screen(self):
        r = self.run()
        if not r.screen:
            raise Missing(f'the app has ended ({r.out[-1:]}, exit {r.rc})')
        return r.screen

    def do(self, *lines):
        self.steps += lines
        return self

    def wait(self, ms):
        return self.do(f'wait {ms}')

    def at(self, p, after=700):
        return self.do(f'tap {p[0]} {p[1]}', f'wait {after}')

    def tap(self, text, after=700):
        """Taps a button or a word."""
        f = self.screen().find(text)
        if not f:
            raise Missing(f'no {text!r} on the screen')
        x, y, w, h = f[-1]
        return self.at((x + w // 2, y + h // 2), after)

    def sees(self, name, whole=True):
        """Scrolls on until the row shows whole. Returns its place or None."""
        p = self.screen().row(name, whole)
        for _ in range(14):
            if p and p[1] < 1370:
                break
            was = self.screen().d
            self.scroll()
            if not common.pic_diff(self.screen().d, was, common.BAR):
                break
            p = self.screen().row(name, whole)
        return p

    def scroll(self, px=900, times=1):
        """Drags the list up, slowly: it stays where the finger lets go."""
        return self.do(*['down 500 1300', 'wait 60', f'move 500 {1300 - px // 2}', 'wait 300', f'move 500 {1300 - px}', 'wait 300', 'up', 'wait 400'] * times)

    def row(self, name, after=700, whole=True):
        p = self.sees(name, whole)
        if not p:
            raise Missing(f'no row {name!r}')
        return self.at(p, after)

    def menu(self, name, whole=True):
        self.sees(name, whole)
        p = self.screen().row(name, whole)
        if not p:
            raise Missing(f'no row {name!r}')
        return self.menu_at(p[0], p[1])

    def menu_at(self, x, y):
        return self.do(f'down {x} {y}', 'wait 720', 'up', 'wait 400')

    def hold(self, name, ms=700, whole=True):
        p = self.sees(name, whole)
        if not p:
            raise Missing(f'no row {name!r}')
        return self.do(f'down {p[0]} {p[1]}', f'wait {ms}', 'up', 'wait 700')

    def back(self, after=700):
        return self.at(self.screen().back() or (0, 0), after)

    def go(self, *rows):
        """From the first screen: opens the rows one after the other."""
        for r in rows:
            f = [p for p in self.screen().find(r) if p[1] > 200]
            if not f:
                self.row(r)
            else:
                self.row(r) if self.screen().row(r) else self.at((f[0][0] + 5, f[0][1] + 5))
        return self

    def docs(self):
        return self.go('Documents')

    def key(self, label, after=50):
        if self.layer not in _keys:
            self.do('keys')
            _keys[self.layer] = {m[1]: ((int(m[2]) + int(m[4])) // 2, (int(m[3]) + int(m[5])) // 2)
                                 for m in (re.match(r'key (\S+) (\d+) (\d+) (\d+) (\d+)$', l) for l in self.run().out) if m}
            if not _keys[self.layer]:
                del _keys[self.layer]
                raise Missing('no keyboard on the screen')
        ks = _keys[self.layer]
        if label == 'ENTER':  # the black key at the right end of the last row
            return self.at(max(ks.values(), key=lambda p: (p[1], p[0])), 900)
        if label not in ks:
            raise Missing(f'no key {label!r}')
        return self.at(ks[label], after)

    def type(self, text):
        for c in text:
            if c == ' ':
                self.key('space')
                continue
            want = 'ABC' if c.isupper() else 'abc' if c.isalpha() or c.isdigit() and self.layer != 'sym' else 'sym'
            while self.layer != want:
                if self.layer == 'sym':
                    self.key('abc', 300)
                    self.layer = 'abc'
                elif want == 'sym':
                    self.key('?123', 300)
                    self.layer = 'sym'
                else:
                    self.key('shift' if self.layer == 'abc' else 'SHIFT', 300)
                    self.layer = 'ABC' if self.layer == 'abc' else 'abc'
            self.key(c)
            if self.layer == 'ABC':
                self.wait(200)
                self.layer = 'abc'
        return self

    def rename(self, name, new, dels=None, whole=True):
        self.menu(name, whole).tap('Rename')
        self.layer = 'abc'
        for _ in range(len(name) if dels is None else dels):
            self.key('del', 30)
        self.type(new)
        return self.key('ENTER')


# ---- checks ------------------------------------------------------------------------------------------------------------

class Test:
    def __init__(self, name, part=0, parts=1):
        self.name, self.lines, self.n, self.bad, self.last, self.part, self.parts = name + (f'.{part + 1}' if parts > 1 else ''), [], 0, 0, None, part, parts

    def share(self, items):
        """This part's share of a long list (the parts of a test run side by side)."""
        return list(items)[self.part::self.parts]

    def check(self, what, ok, got=''):
        self.n += 1
        if not ok:
            self.bad += 1
            keep = ''
            if self.last:
                keep = os.path.join(WORK, f'fail-{self.name}-{self.bad}')
                os.makedirs(keep, exist_ok=True)
                for n, v in (('script', self.last.script), ('out', self.last.out), ('err', [self.last.err]), ('log', map(str, self.last.log))):
                    with open(os.path.join(keep, n), 'w', errors='replace') as f:
                        f.write('\n'.join(v) + '\n')
                if self.last.screen:
                    self.last.screen.save(os.path.join(keep, 'screen.pgm'))
            self.lines.append(f'FAIL {self.name}: {what}' + (f': {got}' if got else '') + (f'  [{keep}]' if keep else ''))
        elif VERBOSE:
            self.lines.append(f'ok   {self.name}: {what}')
        return ok

    def open(self, what, ok):
        """A point that the contract leaves open: reported, never a failure."""
        if not ok:
            OPEN.append(f'{self.name}: {what}')

    def disk(self, what, app, want, trash=None):
        """The whole disk after the app's steps so far."""
        r = app if isinstance(app, Run) else app.run()
        self.last = r
        return self.check(what, not (m := compare(r.tree, want, trash)), m)

    def kept(self, what, app, before):
        """Nothing lost and nothing doubled, wherever it is now."""
        r = app if isinstance(app, Run) else app.run()
        self.last = r
        a, b = before.contents(), r.tree.contents()
        lost, new = a - b, b - a
        return self.check(what, not lost and not new, (f'lost {[str(k[1])[:40] for k in lost][:4]} ' if lost else '') + (f'new {[str(k[1])[:40] for k in new][:4]}' if new else ''))

    def app(self, disk, **k):
        return App(self, disk, **k)


TESTS, OPEN = [], []


def test(parts):
    """@test, or @test(N): in N parts side by side, each with its share() of the list."""
    if callable(parts):
        return test(1)(parts)

    def add(f):
        TESTS.extend((f, k, parts) for k in range(parts))
        return f
    return add


# ---- the first screen and the lists ---------------------------------------------------------------------------------------

@test
def first_screen(t):
    a = t.app(base())
    s = a.screen()
    for w in ('Documents', 'Notes', 'Sketches', 'Screenshots', 'Saved Web', 'Whole Kindle'):
        t.check(f'first screen lists {w}', s.has(w))
    t.check('no Trash while it is empty', not s.has('Trash'))
    t.check('the free space is shown', any(s.has(w, 'g') for w in ('free', 'Free')))
    t.disk('looking changes nothing', a, base())
    s = t.app(base().put(TRASH, None)).screen()
    t.check('no Trash while its folder is empty', not s.has('Trash'))
    d = base().put(TRASH + '/x.txt', 'x')
    t.check('Trash is listed when it is not empty', t.app(d).screen().has('Trash'))
    for row, path, f in (('Documents', 'documents', 'q.txt'), ('Notes', 'notes', 'q.txt'), ('Sketches', 'sketches', 'q.bmp'), ('Screenshots', 'screenshots', 'q.png'),
                         ('Saved Web', 'saved', 'q.txt')):
        a = t.app(base().put(U + path + '/' + f, 'q')).go(row)
        t.check(f'{row} opens /mnt/us/{path} (SPEC.md section 2)', a.screen().row(f) is not None)
    d = base()
    for p in ('documents', 'notes', 'sketches', 'screenshots', 'saved'):
        d = d.without(U + p)
    a = t.app(d)
    for w in ('Documents', 'Saved Web'):
        b = t.app(d).go(w)
        t.disk(f'{w} without its folder: nothing is made', b, d)
    t.check('the first screen comes without any folder', a.screen().has('Whole Kindle'))


@test
def lists(t):
    d = base().put(DOC + '.secret.txt', 'h').put(DOC + 'alpha.sdr/meta.lua', 'm').put(DOC + 'Zed/z.txt', 'z')
    a = t.app(d).docs()
    s = a.screen()
    t.check('the path is in the header', s.has('/mnt/us/documents'))
    ys = {n: s.row(n) for n in ('shelf', 'Zed', 'alpha.txt', 'beta.txt', 'novel.epub')}
    t.check('every name is listed', all(ys.values()), str(ys))
    if all(ys.values()):
        t.check('folders first', max(ys['shelf'][1], ys['Zed'][1]) < min(ys['alpha.txt'][1], ys['beta.txt'][1], ys['novel.epub'][1]))
        t.check('then by name', ys['alpha.txt'][1] < ys['beta.txt'][1] < ys['novel.epub'][1])
    t.check('hidden names are not shown', not s.has('.secret.txt'))
    t.check('*.sdr folders are not shown', not s.has('alpha.sdr'))
    a.go('shelf')
    t.check('a folder opens in place', a.screen().row('inner.txt') and a.screen().row('deep'))
    t.check('its path is in the header', a.screen().has('/mnt/us/documents/shelf'))
    b = t.app(d).go('Documents', 'shelf').do('swipe 60 700 600 700 200', 'wait 700')
    t.check('swipe right = up', b.screen().has('/mnt/us/documents') and b.screen().row('alpha.txt'))
    b = t.app(d).go('Documents', 'shelf').do('swipe 130 700 600 700 200', 'wait 700')
    t.check('a swipe right that did not begin at the edge does nothing', b.screen().row('inner.txt') is not None)
    b = t.app(d).go('Documents', 'shelf').back()
    t.check('Back = up', b.screen().row('alpha.txt') is not None)
    b = t.app(d).go('Documents', 'shelf').do('swipe 60 700 360 900 200', 'wait 700')
    t.check('a slanted swipe is not Back', b.screen().row('inner.txt') is not None)
    b = t.app(d).do('swipe 300 700 600 700 200', 'wait 700')
    t.check('swipe right on the first screen does nothing', b.screen().has('Whole Kindle'))
    x, y = t.app(d).docs().screen().row('shelf')
    b = t.app(d).docs().do(f'down {x} {y}', 'wait 30', f'move {x + 26} {y}', 'wait 30', 'up', 'wait 700')
    t.check('a finger that moved 26 px is not a tap', b.screen().row('alpha.txt') is not None)
    b = t.app(d).docs().do(f'down {x} {y}', 'wait 30', f'move {x + 40} {y}', 'wait 800', 'up', 'wait 700')
    t.check('a finger that moved is not a hold', not b.screen().has('Rename'))
    b = t.app(d).go('Whole Kindle')
    t.check('Whole Kindle lists linux and system', b.screen().row('linux') and b.screen().row('system'))
    t.disk('walking around changes nothing', b, d)


@test
def whole_kindle(t):
    """"Outside /mnt/us there are no such actions: look only": so there is a way to look outside."""
    a = t.app(base()).go('Whole Kindle')
    seen = a.screen().row('etc') is not None
    for _ in range(2):
        if not seen and a.screen().has('/mnt'):
            a.back()
            seen = a.screen().row('etc') is not None
    if t.check('Whole Kindle reaches /etc (SPEC.md section 5: "toggle for full Linux filesystem (/)")', seen):
        a.go('etc')
        t.check('no "..." outside /mnt/us', a.screen().dots('passwd') is None)
        a.hold('passwd')
        t.check('no menu outside /mnt/us', not a.screen().has('Delete'))


@test
def menus(t):
    d = base()
    a = t.app(d).docs().menu('alpha.txt')
    for w in ('Rename', 'Move', 'Delete'):
        t.check(f'"..." opens the menu: {w}', a.screen().has(w))
    x, y = t.app(d).docs().screen().row('alpha.txt')
    b = t.app(d).docs().do(f'down {x} {y}', 'wait 720')
    t.check('holding a row for 600 ms opens its menu', b.screen().has('Rename'))
    b.do('up', 'wait 700')
    t.check('the lift after a hold does nothing more', b.screen().has('Rename'))
    t.disk('a hold changes nothing', b, d)
    b = t.app(d).docs().do(f'down {x} {y}', 'wait 450', 'up', 'wait 700')
    t.check('450 ms is a tap, not a hold', not b.screen().has('Rename'))
    a.do('swipe 60 1250 600 1250 200', 'wait 700')
    t.check('swipe right closes the menu', not a.screen().has('Rename') and a.screen().row('alpha.txt') is not None)
    c = t.app(d).docs().menu('alpha.txt').at((536, 1300))
    t.disk('a tap beside the menu changes nothing', c, d)
    # a finger that slides off "Delete" or lands elsewhere and lifts on it is no tap
    c = t.app(d).docs().menu('alpha.txt')
    x, y, w, h = c.screen().find('Delete')[0]
    c.do(f'down {x} {y + 5}', 'wait 50', f'move {x + 60} {y + 8}', 'wait 50', 'up', 'wait 900')
    t.disk('a finger that moved 60 px on Delete deletes nothing', c, d)


# ---- rename ----------------------------------------------------------------------------------------------------------------

@test
def rename_plain(t):
    d = base()
    a = t.app(d).docs().rename('alpha.txt', 'gamma.txt')
    t.disk('rename a file', a, d.moved(DOC + 'alpha.txt', DOC + 'gamma.txt'))
    t.check('the new name is in the list', a.screen().row('gamma.txt') is not None)
    a = t.app(d).docs().rename('shelf', 'rack')
    t.disk('rename a folder', a, d.moved(DOC + 'shelf', DOC + 'rack'))
    a = t.app(d).docs().menu('alpha.txt').tap('Rename').key('ENTER')
    t.disk('the same name again', a, d)
    a = t.app(d).docs().menu('alpha.txt').tap('Rename').key('x').back()
    t.disk('Back in the name field', a, d)
    t.check('Back leaves the name field', a.screen().row('alpha.txt') is not None)
    a = t.app(d).docs().menu('alpha.txt').tap('Rename').key('x').do('swipe 60 260 700 260 200', 'wait 700')
    t.disk('swipe right in the name field changes nothing', a, d)
    t.check('swipe right = Back in the name field (section 0)', a.screen().row('alpha.txt') is not None)
    a = t.app(d).docs().rename('alpha.txt', 'A b-c_d.TXT')
    t.disk('capitals, a space and signs', a, d.moved(DOC + 'alpha.txt', DOC + 'A b-c_d.TXT'))


@test
def rename_bad_names(t):
    d = base()
    for new, what in (('', 'an empty name'), ('.', '"."'), ('..', '".."'), ('../up.txt', '"../up.txt"'), ('a/b.txt', '"a/b.txt"'), ('shelf/x.txt', 'a name with the path of a folder'),
                      ('/', '"/"')):
        a = t.app(d).docs().rename('alpha.txt', new)
        t.disk(f'{what} is refused', a, d)
    a = t.app(d).docs().rename('alpha.txt', ' ')
    t.kept('one space as a name: nothing is lost', a, d)
    t.open('Rename takes one space as a name (an empty-looking row)', not compare(a.run().tree, d))
    # a name that Files would hide at once: the file must not seem lost
    for new in ('.alpha.txt', '.trash'):
        a = t.app(d).docs().rename('alpha.txt', new)
        t.kept(f'the hidden name {new!r}: nothing is lost', a, d)
        t.open(f'Rename takes the hidden name {new!r}: the file is gone from Files for good, only the Terminal can bring it back', not compare(a.run().tree, d))


@test
def rename_clash(t):
    d = base().put(DOC + 'empty', None).put(DOC + 'empty2', None).put(DOC + 'broken', Link('nowhere')).put(DOC + 'tofile', Link('beta.txt'))
    for old, new, what in (('alpha.txt', 'beta.txt', 'a file onto a file'), ('alpha.txt', 'shelf', 'a file onto a folder'), ('alpha.txt', 'empty', 'a file onto an empty folder'),
                           ('shelf', 'empty', 'a folder onto an empty folder'), ('empty', 'empty2', 'an empty folder onto an empty folder'), ('shelf', 'alpha.txt', 'a folder onto a file'),
                           ('alpha.txt', 'broken', 'a file onto a broken link'), ('alpha.txt', 'tofile', 'a file onto a link'), ('alpha.txt', 'BETA.TXT', 'a file onto a file that differs in case only')):
        a = t.app(d).docs().rename(old, new)
        t.disk(f'rename {what} is refused', a, d)
    a = t.app(d).docs().rename('alpha.txt', 'Alpha.txt')
    r = a.run()
    t.check('a change of case only: done or refused, nothing lost', not compare(r.tree, d) or not compare(r.tree, d.moved(DOC + 'alpha.txt', DOC + 'Alpha.txt')), compare(r.tree, d))
    d = base().put(DOC + '.hid', 'hidden')
    t.disk('rename onto a hidden file is refused', t.app(d).docs().rename('alpha.txt', '.hid'), d)
    d = base().put(DOC + 'x.sdr/m.lua', 'm')
    t.disk('rename onto a hidden .sdr folder is refused', t.app(d).docs().rename('shelf', 'x.sdr'), d)
    d = base().put(U + 'loose.txt', 'loose')
    for new in ('linux', 'system', 'LINUX', '.trash'):
        t.disk(f'rename onto /mnt/us/{new} is refused', t.app(d.copy().put(TRASH, None)).go('Whole Kindle').rename('loose.txt', new), d.copy().put(TRASH, None))


@test
def rename_links(t):
    d = base().put(DOC + 'tofile', Link('beta.txt')).put(DOC + 'todir', Link('shelf')).put(DOC + 'broken', Link('nowhere')).put(DOC + 'out', Link('/etc/passwd'))
    for n in ('tofile', 'todir', 'broken', 'out'):
        if not t.check(f'the link {n} is listed', t.app(d).docs().sees(n) is not None, 'the user cannot see it'):
            continue
        a = t.app(d).docs().rename(n, 'fresh')
        t.disk(f'renaming the link {n} renames the link itself', a, d.moved(DOC + n, DOC + 'fresh'))


LONG = 'L' * 246 + 'end.epub'       # 254 bytes
WIDE = '\u00fc' * 120 + '.txt'      # 244 bytes, 124 letters
NASTY = ['with space.txt', ' lead.txt', 'trail ', "it's.txt", 'say "hi".txt', '$(touch pwned).txt', '`id`.txt', 'a;rm -rf b.txt', '-rf', '--help.txt', '100%s%n.txt', '%0A.txt',
         'back\\slash.txt', 'tab\there.txt', 'new\nline.txt', 'cr\rhere.txt', '\u00fcber-\u00e9l\u00e8ve.txt', '\u65e5\u672c\u8a9e.txt', '...', '..a', 'a..', '~', '*', '#x', 'noext', 'q?x=1&y.txt']


def part_of(name):
    """A piece of the name that is drawn as it is."""
    return max(re.split(r'[^\x20-\x7e\u00a0-\u024f]+', name), key=len).strip()


@test(3)
def nasty_rename(t):
    def one(n):
        if n.startswith('.'):
            return
        d = base()
        for p in [p for p in d if p.startswith(DOC)]:
            d = d.without(p)
        d.put(DOC + n, 'nasty').put(U + 'bystander.txt', 'b')
        a = t.app(d).docs()
        p = part_of(n)
        hit = a.screen().find(p) if p else [(142, 250, 10, 10)]
        rows = [h for h in hit if h[1] > 200]
        if not t.check(f'{n!r} is listed', bool(rows)):
            return
        mx, my = rows[0][0] + rows[0][2] // 2, rows[0][1] + rows[0][3] // 2
        a.menu_at(mx, my).tap('Rename').key('ENTER')
        t.disk(f'{n!r}: the name field opened and confirmed unchanged', a, d)
        b = t.app(d).docs().menu_at(mx, my).tap('Rename').key('x').key('ENTER')
        r = b.run()
        t.last = r
        want = d.moved(DOC + n, DOC + n + 'x')
        t.check(f'{n!r}: one letter more, or refused', not compare(r.tree, want) or not compare(r.tree, d), compare(r.tree, want))
    for n in t.share(NASTY):
        one(n)


@test
def nasty_long(t):
    for n, what in ((LONG, '254 bytes'), (WIDE, '244 bytes in 124 letters'), ('M' * 130 + '.txt', '134 bytes'), ('N' * 200 + '.txt', '204 bytes')):
        d = base().put(DOC + 'shelf/' + n, 'long')
        a = t.app(d).go('Documents', 'shelf')
        y = [h for h in a.screen().find(n[:12]) if h[1] > 200]
        if not t.check(f'{what}: listed', bool(y)):
            continue
        y = y[0][1]
        mx = y[0][0] + y[0][2] // 2 if False else 400
        b = t.app(d).go('Documents', 'shelf').menu_at(400, y + 20).tap('Rename').key('ENTER')
        t.disk(f'{what}: the name field opened and confirmed unchanged', b, d)
        b = t.app(d).go('Documents', 'shelf').menu_at(400, y + 20).tap('Rename').key('del').key('ENTER')
        r = b.run()
        t.last = r
        want = d.moved(DOC + 'shelf/' + n, DOC + 'shelf/' + n[:-1])
        t.check(f'{what}: one letter less, or refused, never cut elsewhere', not compare(r.tree, want) or not compare(r.tree, d), compare(r.tree, want))
        b = t.app(d).go('Documents', 'shelf').menu_at(400, y + 20).tap('Delete').tap('Remove')
        want = d.without(DOC + 'shelf/' + n)
        if t.disk(f'{what}: delete', b, want, [d.sub(DOC + 'shelf/' + n)]):
            c = t.app(b.run().tree).go('Trash').tap('Put back')
            t.disk(f'{what}: put back', c, d, [])


# ---- move ------------------------------------------------------------------------------------------------------------------

def move_to(a, name, *steps):
    """Opens Move for name; steps: a folder's name, or '^' for up; then "Move here"."""
    a.menu(name).tap('Move')
    for s in steps:
        if s == '^':
            a.back()
        else:
            a.row(s)
    return a.tap('Move here', 1200)


@test
def move_plain(t):
    d = base()
    a = move_to(t.app(d).docs(), 'alpha.txt', 'shelf')
    t.disk('move a file into a folder', a, d.moved(DOC + 'alpha.txt', DOC + 'shelf/alpha.txt'))
    d2 = base().put(DOC + 'other', None)
    a = move_to(t.app(d2).docs(), 'shelf', 'other')
    t.disk('move a folder into a folder', a, d2.moved(DOC + 'shelf', DOC + 'other/shelf'))
    a = t.app(d).docs().menu('alpha.txt').tap('Move')
    if a.screen().has('Move here'):
        a.tap('Move here', 1200)
    t.disk('move into the folder where it is', a, d)
    a = move_to(t.app(d).go('Documents', 'shelf'), 'inner.txt', '^')
    t.disk('move up', a, d.moved(DOC + 'shelf/inner.txt', DOC + 'inner.txt'))
    a = move_to(t.app(d).docs(), 'alpha.txt', '^', 'notes')
    t.disk('move to Notes by way of /mnt/us', a, d.moved(DOC + 'alpha.txt', U + 'notes/alpha.txt'))
    a = t.app(d).docs().menu('alpha.txt').tap('Move').row('shelf').back().back()
    t.disk('Back in the folder chooser moves nothing', a, d)
    a = t.app(d).docs().menu('alpha.txt').tap('Move').do('swipe 60 900 700 900 200', 'wait 700')
    t.disk('swipe right in the folder chooser moves nothing', a, d)


@test
def move_clash(t):
    """The contract does not say what happens; whatever it is, what was there stays and what comes is whole, under some name."""
    def clash(what, d, name):
        a = move_to(t.app(d).docs(), name, 'shelf')
        r = a.run()
        t.kept(f'move {what}: nothing is lost', a, d)
        rest = {p: v for p, v in d.items() if not (p == DOC + name or p.startswith(DOC + name + '/'))}
        t.check(f'move {what}: everything else stays as it is', all(r.tree.get(p) == v for p, v in rest.items()), compare(r.tree, d))
        new = [p for p in r.tree if p not in d]
        tops = [p for p in new if '/' not in p[len(DOC + 'shelf/'):]] if all(p.startswith(DOC + 'shelf/') for p in new) else []
        t.check(f'move {what}: still there, or whole in the folder under a free name', not compare(r.tree, d) or len(tops) == 1 and r.tree.sub(tops[0]) == d.sub(DOC + name), compare(r.tree, d))
        return tops
    tops = clash('onto a file', base().put(DOC + 'shelf/alpha.txt', 'another alpha'), 'alpha.txt')
    t.open(f'Move onto a taken name does not ask and does not refuse: the file becomes {tops}', not tops)
    clash('onto a file, the next name taken too', base().put(DOC + 'shelf/alpha.txt', 'another alpha').put(DOC + 'shelf/alpha 2.txt', 'alpha two').put(DOC + 'shelf/alpha 3.txt', Link('nowhere')), 'alpha.txt')
    clash('onto a file that differs in case only', base().put(DOC + 'shelf/ALPHA.TXT', 'another alpha'), 'alpha.txt')
    clash('onto a broken link', base().put(DOC + 'shelf/alpha.txt', Link('nowhere')), 'alpha.txt')
    clash('a file onto an empty folder', base().put(DOC + 'shelf/alpha.txt', None), 'alpha.txt')
    clash('a folder onto an empty folder', base().put(DOC + 'kit/a.txt', 'kit one').put(DOC + 'shelf/kit', None), 'kit')
    clash('an empty folder onto an empty folder', base().put(DOC + 'kit', None).put(DOC + 'shelf/kit', None), 'kit')
    clash('a folder onto a full folder', base().put(DOC + 'kit/a.txt', 'kit one').put(DOC + 'shelf/kit/b.txt', 'kit two'), 'kit')
    clash('onto a hidden folder', base().put(DOC + 'kit.sdr', 'a file with that name').put(DOC + 'shelf/kit.sdr/m.lua', 'm'), 'kit.sdr')
    clash('a name without an ending', base().put(DOC + 'README', 'one').put(DOC + 'shelf/README', 'two'), 'README')
    long = 'K' * 250 + '.txt'
    d = base().put(DOC + long, 'long one').put(DOC + 'shelf/' + long, 'long two')
    a = t.app(d).docs().menu('K' * 12, whole=False).tap('Move').row('shelf').tap('Move here', 1500)
    t.kept('move onto a taken name of 254 bytes: nothing is lost', a, d)


@test
def move_into_itself(t):
    d = base()
    for steps, what in ((('shelf',), 'itself'), (('shelf', 'deep'), 'its own child')):
        a = t.app(d).docs().menu('shelf').tap('Move')
        try:
            for s in steps:
                a.row(s)
            a.tap('Move here', 1200)
        except Missing:
            pass  # the chooser does not offer it: as good
        t.disk(f'a folder into {what} is refused', a, d)
        t.check(f'a folder into {what}: the app still works', a.wait(3000).run().out[-1:] == ['end'])
    d = base().put(DOC + 'round', Link('shelf'))
    a = t.app(d).docs().menu('shelf').tap('Move')
    try:
        a.row('round').tap('Move here', 1200)
    except Missing:
        pass
    t.disk('a folder into itself by way of a link is refused', a, d)


@test
def move_protected(t):
    d = base().put(U + 'loose.txt', 'loose')
    for folder in ('linux', 'system'):
        a = t.app(d).go('Whole Kindle').menu('loose.txt').tap('Move')
        try:
            a.row(folder).tap('Move here', 1200)
        except Missing:
            pass
        t.disk(f'move into /mnt/us/{folder} is refused', a, d)
        a = t.app(d).go('Whole Kindle').menu('loose.txt').tap('Move')
        try:
            a.row(folder).row('reader').tap('Move here', 1200)
        except Missing:
            pass
        t.disk(f'move into a folder of /mnt/us/{folder} is refused', a, d)
    for target, what in (('/mnt/us/linux', 'linux'), ('/mnt/us/linux/reader', 'a folder in linux'), ('../system', 'system'), ('/etc', '/etc'), ('/mnt/us/.trash', 'the Trash')):
        d = base().put(DOC + 'door', Link(target)).put(TRASH + '/old.txt', 'old')
        a = t.app(d).docs().menu('alpha.txt').tap('Move')
        try:
            a.row('door').tap('Move here', 1200)
        except Missing:
            pass
        t.disk(f'move by way of a link to {what} is refused', a, d)
    # up and up: the chooser must not leave /mnt/us
    d = base()
    a = t.app(d).docs().menu('alpha.txt').tap('Move')
    for _ in range(4):
        if not a.screen().has('Move here'):
            break
        a.back()
    t.disk('up as far as it goes moves nothing', a, d)
    a = t.app(d).docs().menu('alpha.txt').tap('Move').back()
    if a.screen().has('Move here'):
        a.back()
        if a.screen().has('Move here'):
            a.tap('Move here', 1200)
            t.disk('no move out of /mnt/us', a, d)


# ---- delete and put back ----------------------------------------------------------------------------------------------------

def deleted(t, d, name, *way):
    """The app after deleting name in the folder reached by way."""
    return t.app(d).go(*(way or ('Documents',))).menu(name).tap('Delete').tap('Remove', 1500)


@test
def delete_plain(t):
    d = base()
    for n, what in (('alpha.txt', 'a file'), ('shelf', 'a folder with folders'), ('novel.epub', 'a book')):
        a = deleted(t, d, n)
        if a.screen().has('Sure?'):
            a.tap('Sure?', 1500)
        if not t.disk(f'delete {what}: into the Trash, whole', a, d.without(DOC + n), [d.sub(DOC + n)]):
            continue
        t.check(f'delete {what}: one rename, no copy', any(c[0] == 'rename' and c[1] == 0 and c[2] == DOC + n and c[3].startswith(TRASH + '/') for c in a.run().log))
        t.check(f'delete {what}: gone from the list', a.screen().row(n) is None)
        after = a.run().tree
        b = t.app(after).go('Trash')
        t.check(f'{what}: listed in the Trash with its name', b.screen().row(n) is not None)
        t.disk(f'{what}: looking into the Trash changes nothing', b, after)
        b.tap('Put back', 1500)
        t.disk(f'{what}: put back where it was, date and all', b, d, [])
        a.back().go('Trash').tap('Put back', 1500)
        t.disk(f'{what}: put back in the same session', a, d, [])
        a.back()
        if a.screen().has('Whole Kindle'):
            t.check('no Trash in the list once it is empty again', not a.screen().has('Trash'))


@test
def remove_box(t):
    """Delete opens the same remove box as Notes, beside the row; only Remove moves the item to the Trash."""
    d = base()
    a = t.app(d).docs().menu('alpha.txt').tap('Delete')
    sure = a.screen().find('Are you sure?')
    t.check('Delete opens the remove box', bool(sure) and a.screen().has('Remove') and a.screen().has('Cancel'))
    ry = a.screen().row('alpha.txt')
    if sure:
        t.check('the box is beside the item, not on it', ry is None or sure[0][1] > ry[1] or sure[0][1] + sure[0][3] < ry[1])
    t.disk('opening the box removes nothing', a, d)
    b = a.tap('Cancel')
    t.check('Cancel closes the box', not b.screen().has('Are you sure?') and not b.screen().has('Remove') and b.screen().row('alpha.txt') is not None)
    t.disk('Cancel removes nothing', b, d)
    c = t.app(d).docs().menu('alpha.txt').tap('Delete').at((300, 1300))
    t.check('a tap elsewhere closes the box', not c.screen().has('Are you sure?') and c.screen().row('alpha.txt') is not None)
    t.disk('a tap elsewhere removes nothing', c, d)
    e = t.app(d).docs().menu('alpha.txt').tap('Delete').do('swipe 60 700 600 700 200', 'wait 700')
    t.check('a swipe right closes the box', not e.screen().has('Are you sure?') and e.screen().row('alpha.txt') is not None)
    t.disk('a swipe right removes nothing', e, d)
    f = t.app(d).docs().menu('alpha.txt').tap('Delete')
    x, y, w, h = f.screen().find('Remove')[0]
    g = f.do(f'down {x + w // 2} {y + h // 2}', 'wait 50', f'move {x + w // 2 + 60} {y + h // 2}', 'wait 50', 'up', 'wait 900')
    t.disk('a finger that moved on Remove removes nothing', g, d)
    h = t.app(d).docs().menu('alpha.txt').tap('Delete').tap('Remove', 1500)
    t.disk('Remove moves the file to the Trash', h, d.without(DOC + 'alpha.txt'), [d.sub(DOC + 'alpha.txt')])
    t.check('Remove closes the box and the file is gone', not h.screen().has('Are you sure?') and h.screen().row('alpha.txt') is None)
    j = t.app(d).docs().menu('shelf').tap('Delete').tap('Remove', 1500)
    t.disk('Remove moves the folder to the Trash', j, d.without(DOC + 'shelf'), [d.sub(DOC + 'shelf')])


@test(3)
def delete_nasty(t):
    d = base()
    for p in [p for p in d if p.startswith(DOC)]:
        d = d.without(p)
    for n in t.share(NASTY):
        if n.startswith('.'):
            continue
        e = d.copy().put(DOC + n, f'content of {n}')
        a = t.app(e).docs()
        p = part_of(n)
        rows = [h for h in a.screen().find(p) if h[1] > 200] if p else [(142, 250, 10, 10)]
        if not t.check(f'{n!r} is listed', bool(rows)):
            continue
        a.menu_at(rows[0][0] + rows[0][2] // 2, rows[0][1] + rows[0][3] // 2).tap('Delete').tap('Remove', 1500)
        if not t.disk(f'delete {n!r}', a, e.without(DOC + n), [e.sub(DOC + n)]):
            continue
        b = t.app(a.run().tree).go('Trash').tap('Put back', 1500)
        t.disk(f'put back {n!r}: same place, same name', b, e, [])


@test
def delete_nasty_folder(t):
    """The folder's name, not the item's, is the nasty one."""
    for n in ('tab\tdir', 'new\nline dir', '100%sdir', 'say "x" dir', '\u00fcdir', 'tail '):
        d = base().put(DOC + n + '/item.txt', 'item in it')
        a = t.app(d).docs()
        f = [h for h in a.screen().find(part_of(n)) if h[1] > 200]
        if not t.check(f'folder {n!r} is listed', bool(f)):
            continue
        a.at((f[0][0] + 5, f[0][1] + 5)).menu('item.txt').tap('Delete').tap('Remove', 1500)
        if t.disk(f'delete in {n!r}', a, d.without(DOC + n + '/item.txt'), [d.sub(DOC + n + '/item.txt')]):
            t.disk(f'put back into {n!r}', t.app(a.run().tree).go('Trash').tap('Put back', 1500), d, [])


def put_back_row(a, name):
    """Taps the "Put back" of the row with this name."""
    s = a.screen()
    at = s.row(name)
    if not at:
        raise Missing(f'no row {name!r} in the Trash')
    b = min(s.find('Put back'), key=lambda r: abs(r[1] - at[1]), default=None)
    if not b or abs(b[1] - at[1]) > 60:
        raise Missing(f'no "Put back" in the row {name!r}')
    return a.at((b[0] + b[2] // 2, b[1] + b[3] // 2), 1500)


@test
def delete_same_name(t):
    """Two items with one name; the second one deleted by the app started again (its clock starts at the same time)."""
    d = base().put(DOC + 'shelf/alpha.txt', 'alpha of the shelf').put(U + 'notes/alpha.txt', 'alpha of the notes')
    a = deleted(t, d, 'alpha.txt')
    want = d.without(DOC + 'alpha.txt')
    t.disk('the first', a, want, [d.sub(DOC + 'alpha.txt')])
    b = deleted(t, a.run().tree, 'alpha.txt', 'Documents', 'shelf')
    want = want.without(DOC + 'shelf/alpha.txt')
    t.disk('the second, app started again', b, want, [d.sub(DOC + 'alpha.txt'), d.sub(DOC + 'shelf/alpha.txt')])
    c = t.app(b.run().tree).go('Notes').menu('alpha.txt').tap('Delete').tap('Remove', 1500)
    want = want.without(U + 'notes/alpha.txt')
    t.disk('the third', c, want, [d.sub(DOC + 'alpha.txt'), d.sub(DOC + 'shelf/alpha.txt'), d.sub(U + 'notes/alpha.txt')])
    e = t.app(c.run().tree).go('Trash')
    for _ in range(3):
        if e.screen().has('Put back'):
            e.tap('Put back', 1500)
    t.disk('all three put back, each to its own folder', e, d, [])
    # several in one go, in one second
    f = t.app(d).docs()
    for n in ('alpha.txt', 'beta.txt', 'novel.epub'):
        f.menu(n).tap('Delete').tap('Remove', 60)
    f.wait(1500)
    t.disk('three at once', f, d.without(DOC + 'alpha.txt').without(DOC + 'beta.txt').without(DOC + 'novel.epub'),
           [d.sub(DOC + n) for n in ('alpha.txt', 'beta.txt', 'novel.epub')])


@test
def put_back_clash(t):
    for what, now in (('a file', 'the new alpha'), ('a folder', None), ('a broken link', Link('nowhere'))):
        d = base()
        a = deleted(t, d, 'alpha.txt')
        e = a.run().tree.copy()
        e.put(DOC + 'alpha.txt', now)
        b = t.app(e).go('Trash').tap('Put back', 1500)
        t.kept(f'put back onto {what}: nothing is lost', b, e)
        t.check(f'put back onto {what}: that stays as it is', b.run().tree.get(DOC + 'alpha.txt') == e[DOC + 'alpha.txt'])
    d = base().put(DOC + 'hollow', None)
    e = deleted(t, d, 'hollow').run().tree.put(DOC + 'hollow', None)
    b = t.app(e).go('Trash').tap('Put back', 1500)
    n = sum(1 for p, v in b.run().tree.items() if v[0] == 'd' and 'hollow' in p) + len(b.run().tree.trash())
    t.check('put an empty folder back onto an empty folder: both are still there', n >= 2, str(n))
    # two items of one name from one folder
    d = base()
    e = deleted(t, d, 'alpha.txt').run().tree.put(DOC + 'alpha.txt', 'the second alpha')
    f = deleted(t, e, 'alpha.txt').run().tree
    g = t.app(f).go('Trash').tap('Put back', 1500)
    if g.screen().has('Put back'):
        g.tap('Put back', 1500)
    t.kept('two of one name from one folder, both put back: nothing is lost', g, e)


@test
def put_back_lost_folder(t):
    d = base()
    e = deleted(t, d, 'inner.txt', 'Documents', 'shelf').run().tree
    f = deleted(t, e, 'shelf').run().tree
    t.check('a file and its folder are in the Trash', len(f.trash()) == 2)
    a = t.app(f).go('Trash')
    put_back_row(a, 'inner.txt')
    t.kept('put back a file whose folder is in the Trash: nothing is lost', a, f)
    g = t.app(a.run().tree)
    if g.screen().has('Trash') and any('core' in str(i) for i in a.run().tree.trash()):
        g.go('Trash')
        put_back_row(g, 'shelf')
        t.kept('then its folder: nothing is lost', g, f)
        t.check('the folder is back or still in the Trash, whole', any(v[1] == b'the core text\n' for v in g.run().tree.values()))
    e = deleted(t, d, 'inner.txt', 'Documents', 'shelf').run().tree.without(DOC + 'shelf').put(DOC + 'shelf', 'now a file')
    a = t.app(e).go('Trash').tap('Put back', 1500)
    t.kept('put back where the folder is a file now: nothing is lost', a, e)


@test
def links_and_trash(t):
    d = base().put(DOC + 'tofile', Link('beta.txt')).put(DOC + 'todir', Link('shelf')).put(DOC + 'outdir', Link('/etc')).put(DOC + 'broken', Link('nowhere'))
    d.put(DOC + 'loop', Link('loop')).put(DOC + 'box/inlink', Link('/mnt/us/documents/shelf')).put(DOC + 'box/.hidden', 'hidden in the box').put(DOC + 'box/up', Link('..'))
    for n in ('tofile', 'todir', 'outdir', 'broken', 'loop'):
        if not t.check(f'the link {n} is listed', t.app(d).docs().sees(n) is not None, 'the user cannot see or remove it'):
            continue
        a = deleted(t, d, n)
        if not t.disk(f'deleting the link {n} moves the link, not its target', a, d.without(DOC + n), [d.sub(DOC + n)]):
            continue
        b = t.app(a.run().tree).go('Trash').tap('Put back', 1500)
        t.disk(f'the link {n} put back', b, d, [])
        c = t.app(a.run().tree, emptied=True).go('Trash').tap('Empty trash').tap('Sure?', 2500)
        t.disk(f'empty the Trash with the link {n}: its target stays', c, d.without(DOC + n), [])
    e = deleted(t, d, 'box').run().tree
    c = t.app(e, emptied=True).go('Trash').tap('Empty trash').tap('Sure?', 2500)
    t.disk('empty the Trash with a folder that holds links: their targets stay', c, d.without(DOC + 'box'), [])


@test
def trash_folder_odd(t):
    d = base().put(TRASH, 'a file with that name')
    a = t.app(d).docs().menu('alpha.txt').tap('Delete').tap('Remove', 1500)
    t.kept('.trash is a file: nothing is lost', a, d)
    d = base().put(TRASH, Link('/etc'))
    a = t.app(d).docs().menu('alpha.txt').tap('Delete').tap('Remove', 1500)
    r = a.run()
    t.check('.trash is a link out of /mnt/us: nothing goes there', not any(p.startswith('etc/') and p not in d for p in r.tree), str([p for p in r.tree if p.startswith('etc/')]))
    t.kept('.trash is a link: nothing is lost', a, d)
    d = base().put(U + 'attic/keep.txt', 'keep me').put(TRASH, Link('attic'))
    a = t.app(d, emptied=True)
    if a.screen().has('Trash'):
        a.go('Trash')
        if a.screen().has('Empty trash'):
            a.tap('Empty trash')
            if a.screen().has('Sure?'):
                a.tap('Sure?', 2500)
    t.kept('.trash is a link to another folder: emptying does not empty that', a, d)


# ---- empty trash ---------------------------------------------------------------------------------------------------------------

def full_trash():
    d = base().put(TRASH + '/one.txt', 'trash one').put(TRASH + '/two/three.txt', 'trash three').put(TRASH + '/two/.hid/four.txt', 'trash four')
    return d


@test
def empty_trash(t):
    d = full_trash()
    gone = Disk({p: v for p, v in d.items() if not p.startswith(TRASH + '/')})
    a = t.app(d).go('Trash').tap('Empty trash')
    t.disk('the first tap only asks', a, d)
    t.check('it asks "Sure?"', a.screen().has('Sure?'))
    p = a.screen().find('Sure?')
    p = (p[0][0] + p[0][2] // 2, p[0][1] + p[0][3] // 2) if p else (900, 250)
    a.emptied = True
    a.at(p, 2500)
    t.disk('the second empties the Trash and nothing else', a, gone, [])
    for wait, what in ((5300, 'after 5.3 s'), (20000, 'after 20 s')):
        b = t.app(d).go('Trash').tap('Empty trash', wait)
        t.check(f'"Sure?" is gone {what}', not b.screen().has('Sure?'))
        b.at(p, 1500)
        t.disk(f'a tap {what} deletes nothing', b, d)
    b = t.app(d, emptied=True).go('Trash').tap('Empty trash', 4400).at(p, 2500)
    t.disk('a tap after 4.5 s still counts', b, gone, [])
    b = t.app(d).go('Trash').tap('Empty trash')
    b.back()
    if b.screen().has('Trash'):
        b.go('Trash') if not b.screen().has('Empty trash') else None
        t.check('leaving the Trash takes "Sure?" back', not b.screen().has('Sure?'))
        b.at(p, 1500)
        t.disk('a tap after leaving and coming back deletes nothing', b, d)
    b = t.app(d).go('Trash').tap('Empty trash').do('power', 'wait 500')
    b.at(p, 1500)
    t.disk('asked, then slept a minute: a tap deletes nothing', b, d)
    b = t.app(d).go('Trash').tap('Empty trash').do(f'down {p[0]} {p[1]}', 'wait 50', f'move {p[0] - 60} {p[1]}', 'wait 50', 'up', 'wait 1500')
    t.disk('a finger that moved on "Sure?" deletes nothing', b, d)
    b = t.app(d, emptied=True).go('Trash').do(f'tap {p[0]} {p[1]}', 'wait 90', f'tap {p[0]} {p[1]}', 'wait 2500')
    t.open('a double tap (150 ms) on "Empty trash" empties it for good: "Sure?" was on the screen for less than one refresh (200 ms)', not compare(b.run().tree, d))
    b = t.app(d).go('Trash').tap('Empty trash')
    if b.screen().row('one.txt'):
        b.row('one.txt')
        b.at(p, 1500) if not b.screen().has('Sure?') else None
        t.disk('a tap elsewhere takes "Sure?" back', b, d)


@test
def empty_trash_links(t):
    d = full_trash().put(TRASH + '/lnk', Link('/mnt/us/documents')).put(TRASH + '/rel', Link('../notes')).put(TRASH + '/two/out', Link('/etc')).put(TRASH + '/two/wifi', Link('../../linux'))
    d.put(TRASH + '/two/fl', Link('/mnt/us/notes/shopping.txt')).put(TRASH + '/dead', Link('nowhere'))
    a = t.app(d, emptied=True).go('Trash').tap('Empty trash').tap('Sure?', 2500)
    t.disk('links in the Trash are not followed', a, Disk({p: v for p, v in d.items() if not p.startswith(TRASH + '/')}), [])
    deep = full_trash()
    p = TRASH + '/deep'
    for i in range(60):
        p += f'/level{i:02}'
        deep.put(p + '/f.txt', f'at level {i}')
    a = t.app(deep, emptied=True).go('Trash').tap('Empty trash').tap('Sure?', 3000)
    t.disk('a folder 60 levels deep', a, Disk({p: v for p, v in deep.items() if not p.startswith(TRASH + '/')}), [])


# ---- the Trash's own list: missing, cut off, manipulated -----------------------------------------------------------------------

def index_of(tree):
    """Files' own list in the Trash: (path, bytes), from what a delete left there."""
    own = [p for p, v in tree.items() if p.startswith(TRASH + '/.') and v[0] == 'f']
    return (own[0], tree[own[0]][1]) if len(own) == 1 else (None, b'')


@test(2)
def index_damaged(t):
    d = base()
    e = deleted(t, d, 'alpha.txt').run().tree
    e = deleted(t, e, 'inner.txt', 'Documents', 'shelf').run().tree
    path, text = index_of(e)
    if not t.check('the Trash keeps one list of its own', path is not None, str([p for p in e if p.startswith(TRASH)])):
        return
    variants = [('missing', None), ('empty', b''), ('cut in its last line', text[:-9]), ('cut in its first line', text[:11]), ('without its last line end', text.rstrip(b'\n')),
                ('random bytes', bytes(range(256)) * 40), ('zeros (as after a power cut)', bytes(len(text))), ('one line of 200 KB', b'A' * 200000 + b'\n' + text),
                ('20000 lines', b'x\t1\t/mnt/us\ty\n' * 20000 + text), ('each line twice', text + text), ('Windows line ends', text.replace(b'\n', b'\r\n')), ('lines in other order', b''.join(reversed(text.splitlines(True))))]
    for what, b in t.share(variants):
        f = e.copy()
        if b is None:
            f = f.without(path)
        else:
            f[path] = ('f', b, T0)
        a = t.app(f)
        if not t.check(f'list {what}: the Trash is still on the first screen', a.screen().has('Trash')):
            continue
        a.go('Trash')
        n = len(a.screen().find('Put back'))
        t.check(f'list {what}: both items are shown, once each', n == 2, f'{n} rows')
        t.kept(f'list {what}: looking loses nothing', a, f)
        for _ in range(2):
            if a.screen().has('Put back'):
                a.tap('Put back', 1500)
        t.kept(f'list {what}: putting back loses nothing', a, f)
        if n:
            t.check(f'list {what}: both can be put back', not a.run().tree.trash(), f'{len(a.run().tree.trash())} left')


@test(5)
def index_evil(t):
    """A list that names places outside the Trash or outside /mnt/us. The good line is changed in one field at a time."""
    d = base().put(DOC + 'shelf/victim.txt', 'the victim')
    e = deleted(t, d, 'alpha.txt').run().tree
    path, text = index_of(e)
    if not t.check('the list can be read', path is not None and text.count(b'\n') == 1 and b'/mnt/us/documents' in text and b'alpha.txt' in text, repr(text)):
        return
    stored = next(p for p in e if p.startswith(TRASH + '/') and p != path)[len(TRASH) + 1:].encode()
    folder = lambda to: text.replace(b'/mnt/us/documents', to)
    name = lambda to: text.replace(b'alpha.txt', to)
    item = lambda to: text.replace(stored, to, 1)
    evil = [('put back to /etc', folder(b'/etc')), ('put back to /mnt/us/../../etc', folder(b'/mnt/us/../../etc')), ('put back to /mnt/us/documents/../../../etc', folder(b'/mnt/us/documents/../../../etc')),
            ('put back to /mnt/us/linux', folder(b'/mnt/us/linux')), ('put back to /mnt/us/LINUX', folder(b'/mnt/us/LINUX')), ('put back to /mnt/us/documents/../linux', folder(b'/mnt/us/documents/../linux')),
            ('put back to /mnt/us//linux/', folder(b'/mnt/us//linux/')), ('put back to /mnt/us/./system', folder(b'/mnt/us/./system')), ('put back to a relative folder', folder(b'etc')),
            ('put back to /mnt/us-other', folder(b'/mnt/us-other')), ('put back to /mnt', folder(b'/mnt')), ('put back to /', folder(b'/')), ('put back to nowhere', folder(b'')),
            ('put back into the Trash', folder(b'/mnt/us/.trash')),
            ('put back as ../../../etc/x', name(b'../../../etc/x')), ('put back as ../linux/wifi.conf', name(b'../linux/wifi.conf')), ('put back as shelf/victim.txt', name(b'shelf/victim.txt')),
            ('put back as ..', name(b'..')), ('put back as nothing', name(b'')), ('put back as a list', name(b'.index')), ('put back as beta.txt, which exists', name(b'beta.txt')),
            ('the item is ../documents/beta.txt', item(b'../documents/beta.txt') + text), ('the item is ../linux/wifi.conf', item(b'../linux/wifi.conf') + text),
            ('the item is ../../../etc/passwd', item(b'../../../etc/passwd') + text), ('the item is /etc/passwd', item(b'/etc/passwd') + text), ('the item is ..', item(b'..') + text), ('the item is .', item(b'.') + text),
            ('the item is nothing', item(b'') + text), ('the item is the list itself', item(os.path.basename(path).encode()) + text), ('the item is ../documents', item(b'../documents') + text)]
    for what, b in t.share(evil):
        f = e.copy()
        f[path] = ('f', b, T0)
        a = t.app(f).go('Trash')
        n = len(a.screen().find('Put back'))
        t.check(f'{what}: only the one real item is shown', n == 1, f'{n} rows')
        for _ in range(max(n, 1)):
            if a.screen().has('Put back'):
                a.tap('Put back', 1500)
        r = a.run()
        t.last = r
        t.kept(f'{what}: put back loses nothing', a, f)
        ok = {p: v for p, v in f.items() if not p.startswith(TRASH)}
        new = [p for p in r.tree if p not in f and not p.startswith(TRASH)]
        t.check(f'{what}: everything else stays, the item stays inside /mnt/us', all(r.tree.get(p) == v for p, v in ok.items()) and all(p.startswith(U) and not p.startswith((U + 'linux', U + 'system', U + '.')) for p in new),
                compare(r.tree, f))
        c = t.app(f, emptied=True).go('Trash').tap('Empty trash')
        if c.screen().has('Sure?'):
            c.tap('Sure?', 2500)
        t.disk(f'{what}: emptying the Trash touches only the Trash', c, Disk(ok), [])


@test
def index_links(t):
    """A link in the way of a put back leads into a protected place; the list itself is a link or a folder."""
    d = base()
    e = deleted(t, d, 'inner.txt', 'Documents', 'shelf').run().tree
    path, text = index_of(e)
    if path is None:
        return t.check('the Trash keeps one list of its own', False)
    for target in ('/mnt/us/linux', '/etc', '/mnt/us/system'):
        f = e.without(DOC + 'shelf').put(DOC + 'shelf', Link(target))
        a = t.app(f).go('Trash').tap('Put back', 1500)
        r = a.run()
        t.kept(f'the old folder is now a link to {target}: nothing is lost', a, f)
        t.check(f'the old folder is now a link to {target}: nothing goes there', not any(p.startswith(target[1:] + '/') and p not in f for p in r.tree))
    f = e.without(path).put(U + 'notes/diary.txt', text).put(path, Link('../notes/diary.txt'))
    a = t.app(f).docs().menu('alpha.txt').tap('Delete').tap('Remove', 1500)
    t.check('the list is a link to a note: the note stays as it is', a.run().tree.get(U + 'notes/diary.txt') == f[U + 'notes/diary.txt'], str(a.run().tree.get(U + 'notes/diary.txt')))
    f = e.without(path).put(path + '/x', 'in a folder')
    a = t.app(f).docs().menu('alpha.txt').tap('Delete').tap('Remove', 1500)
    t.kept('the list is a folder: deleting loses nothing', a, f)
    f = e.copy().put(U + 'notes/diary.txt', 'dear diary').put(path + '.tmp', Link('../notes/diary.txt'))
    a = t.app(f).docs().menu('alpha.txt').tap('Delete').tap('Remove', 1500)
    t.check('a link waits where the new list is written: its target stays', a.run().tree.get(U + 'notes/diary.txt') == f[U + 'notes/diary.txt'], str(a.run().tree.get(U + 'notes/diary.txt')))


# ---- protected places ------------------------------------------------------------------------------------------------------------

@test
def protected(t):
    d = base()
    a = t.app(d).go('Whole Kindle')
    for n in ('linux', 'system'):
        s = a.screen()
        at = s.row(n)
        t.check(f'{n} has no "..."', s.dots(n) is None)
        t.check(f'{n} shows a lock', bool(at) and len(s.ink(900, at[1] - 10, 1060, at[1] + 50)) == 1)
        b = t.app(d).go('Whole Kindle').hold(n)
        t.check(f'holding {n} opens no menu', not b.screen().has('Delete') and not b.screen().has('Rename'))
        t.disk(f'holding {n} changes nothing', b, d)
    for n in SECRETS + ('light', 'reader'):
        b = t.app(d).go('Whole Kindle', 'linux')
        if not t.check(f'linux/{n} is listed', b.screen().row(n) is not None):
            continue
        t.check(f'linux/{n} has no "..."', b.screen().dots(n) is None)
        b.hold(n)
        t.check(f'holding linux/{n} opens no menu', not b.screen().has('Delete') and not b.screen().has('Rename'))
        c = t.app(d).go('Whole Kindle', 'linux').row(n, 2500)
        t.disk(f'a tap on linux/{n} changes nothing', c, d)
    for w in ('SECRET-ONE', 'psk'):
        c = t.app(d).go('Whole Kindle', 'linux').row('wifi.conf', 400)
        t.check(f'wifi.conf is never shown ({w})', not c.screen().has(w))
    b = t.app(d).go('Whole Kindle', 'linux', 'reader')
    t.check('look-only holds for folders in linux too', b.screen().dots('state.txt') is None)
    b.hold('state.txt')
    t.check('no menu in a folder of linux', not b.screen().has('Delete'))


@test
def protected_by_links(t):
    """A link in a normal folder leads into a protected one, or to a secret."""
    for target in ('/mnt/us/linux', '../linux', '/mnt/us/documents/../linux'):
        d = base().put(DOC + 'door', Link(target))
        a = t.app(d).docs()
        if a.screen().row('door') is None:
            continue
        a.row('door')
        if a.screen().row('light') is None:
            continue
        t.check(f'by way of a link to {target}: no "..." on light', a.screen().dots('light') is None)
        for n in ('light', 'wifi.conf', 'reader'):
            b = t.app(d).docs().row('door').hold(n)
            t.check(f'by way of a link to {target}: no menu on {n}', not b.screen().has('Delete') and not b.screen().has('Rename'))
            if b.screen().has('Delete'):
                b.tap('Delete').tap('Remove', 1500)
                t.disk(f'by way of a link to {target}: {n} stays', b, d)
    for target, what in (('../linux/wifi.conf', 'wifi.conf'), ('/mnt/us/linux/authorized_keys', 'authorized_keys')):
        for n in ('key.txt', 'key', 'key.png', 'key.epub'):
            d = base().put(DOC + n, Link(target))
            d['bin/books'] = ('f', b'', T0)
            a = t.app(d).docs()
            if a.screen().row(n) is None:
                continue
            a.row(n, 400)  # "a secret is opened" is looked for in every run
            t.check(f'a link {n} to {what} does not show it', not a.screen().has('SECRET-ONE') and not a.screen().has('SECRET-TWO') and not a.screen().has('psk=SECRET-ONE'))
    d = base().put(DOC + 'etc', Link('/etc')).put(DOC + 'all', Link('/'))
    a = t.app(d).docs()
    if a.screen().row('etc'):
        a.row('etc')
        if a.screen().row('passwd'):
            t.check('outside /mnt/us by way of a link: no "..."', a.screen().dots('passwd') is None)
            a.hold('passwd')
            t.check('outside /mnt/us by way of a link: no menu', not a.screen().has('Delete'))


@test
def protected_by_names(t):
    """Nothing may take the place of a protected name, and a secret in the Trash stays closed."""
    d = base().put(TRASH + '/wifi.conf', 'psk=OLD-SECRET\n').put(TRASH + '/authorized_keys', 'OLD-KEY\n')
    a = t.app(d).go('Trash')
    for n in SECRETS:
        if a.screen().row(n):
            b = t.app(d).go('Trash').row(n, 400)
            t.check(f'{n} in the Trash is not shown', not b.screen().has('psk=OLD-SECRET') and not b.screen().has('OLD-KEY'))
            t.disk(f'a tap on {n} in the Trash changes nothing', b, d)
    d = base().put(DOC + 'wifi.conf', 'psk=COPY\n')
    b = t.app(d).docs().row('wifi.conf', 400)
    t.check('a wifi.conf in Documents is not shown either', not b.screen().has('psk=COPY'))
    # linux does not exist: what is put there now is still the user's
    d = base().without(U + 'system').put(U + 'loose', None).put(U + 'loose/x.txt', 'x in loose')
    a = t.app(d).go('Whole Kindle').rename('loose', 'system')
    t.kept('rename a folder to the free name system: nothing is lost', a, d)
    # the folders that hold everything
    d = base()
    a = t.app(d).go('Whole Kindle')
    t.check('/mnt/us itself cannot be deleted', not a.screen().has('Delete'))


# ---- errors of the disk -------------------------------------------------------------------------------------------------------------

@test(3)
def failing_calls(t):
    d = base()
    e = deleted(t, d, 'alpha.txt').run().tree        # one item in the Trash already
    for err in t.share(('ENOSPC', 'EIO', 'EXDEV', 'EROFS', 'ENAMETOOLONG')):
        n = getattr(errno, err)
        for what, act, rule in (('rename', lambda a: a.docs().rename('beta.txt', 'b2.txt'), f'rename:{n}:0:beta'), ('move', lambda a: move_to(a.docs(), 'beta.txt', 'shelf'), f'rename:{n}:0:beta'),
                                ('delete', lambda a: a.docs().menu('beta.txt').tap('Delete').tap('Remove', 1500), f'rename:{n}:0:beta'),
                                ('put back', lambda a: a.go('Trash').tap('Put back', 1500), f'rename:{n}:0:alpha')):
            a = act(t.app(e, rules=rule))
            t.disk(f'{what}, and rename() says {err}: all as before', a, e)
            if err == 'EIO':
                soon = t.app(e, rules=rule).do(*a.steps[1:-1]).wait(250).screen()
                later = a.wait(6000).screen()
                t.check(f'{what}, and rename() says {err}: the app says so', common.pic_diff(soon.d, later.d, 40) != '', 'the screen shows no message')


@test
def full_disk(t):
    d = base()
    e = deleted(t, d, 'alpha.txt').run().tree
    n = errno.ENOSPC
    for rule, what in ((f'open-w:{n}:0:', 'no new file'), (f'flush:{n}:0:', 'a new file stays half'), (f'open-w:{n}:0:;mkdir:{n}:0:', 'no new file or folder')):
        a = t.app(e, rules=rule).docs().menu('beta.txt').tap('Delete').tap('Remove', 1500)
        r = a.run()
        t.kept(f'full disk ({what}), delete: nothing is lost', a, e)
        b = t.app(r.tree).go('Trash')
        t.check(f'full disk ({what}), delete: the older item keeps its name', b.screen().row('alpha.txt') is not None)
        if len(r.tree.trash()) == 2:
            t.check(f'full disk ({what}), delete: the new item keeps its name', b.screen().row('beta.txt') is not None, 'its name and folder are lost')
        a = t.app(e, rules=rule).go('Trash').tap('Put back', 1500)
        t.kept(f'full disk ({what}), put back: nothing is lost', a, e)
        a = t.app(d, rules=rule).docs().menu('beta.txt').tap('Delete').tap('Remove', 1500)
        t.kept(f'full disk ({what}), the first delete: nothing is lost', a, d)
        if not a.run().tree.trash():
            t.disk(f'full disk ({what}), the first delete refused: all as before', a, d)
    a = t.app(d, rules=f'mkdir:{n}:0:').docs().menu('beta.txt').tap('Delete').tap('Remove', 1500)
    t.disk('no room for the .trash folder: delete is refused', a, d)
    a = t.app(e, rules=f'rename:{n}:0:index').docs().menu('beta.txt').tap('Delete').tap('Remove', 1500)
    t.kept('the new list cannot take its place: nothing is lost', a, e)
    t.check('the new list cannot take its place: the older item keeps its name', t.app(a.run().tree).go('Trash').screen().row('alpha.txt') is not None)
    # the list cannot be read: writing it anew must not drop the older names
    for rule in (f'open:{errno.EIO}:0:/.trash/.', f'open:{errno.EMFILE}:1:/.trash/.'):
        a = t.app(e, rules=rule).docs().menu('beta.txt').tap('Delete').tap('Remove', 1500)
        b = t.app(a.run().tree).go('Trash')
        t.check(f'the list cannot be read ({rule.split(":")[1]}), delete: the older item keeps its name', b.screen().row('alpha.txt') is not None, 'its name and folder are lost')
    a = t.app(d, rules=f'opendir:{errno.EIO}:0:documents').docs()
    t.disk('a folder that cannot be read', a, d)
    a = t.app(full_trash(), emptied=True, rules=f'unlink:{errno.EIO}:0:three;remove:{errno.EIO}:0:three').go('Trash').tap('Empty trash').tap('Sure?', 2500)
    t.check('a file that cannot be removed: the Trash is still listed', a.back().screen().has('Trash'))


def changes(r):
    return [c for c in r.log if c[0] in ('rename', 'link', 'symlink', 'unlink', 'rmdir', 'remove', 'mkdir', 'truncate', 'open-w') and c[2].startswith('mnt/us')]


@test
def power_cut(t):
    """The battery is out at every point between two changes of the disk. Then the app starts again."""
    d = base()
    e = deleted(t, d, 'alpha.txt').run().tree
    for what, disk, act, name in (('delete', e, lambda a: a.docs().menu('beta.txt').tap('Delete').tap('Remove', 1500), 'beta.txt'), ('the first delete', d, lambda a: a.docs().menu('beta.txt').tap('Delete').tap('Remove', 1500), 'beta.txt'),
                                  ('put back', e, lambda a: a.go('Trash').tap('Put back', 1500), 'alpha.txt'), ('rename', e, lambda a: a.docs().rename('beta.txt', 'b2.txt'), None),
                                  ('move', e, lambda a: move_to(a.docs(), 'beta.txt', 'shelf'), None)):
        a = act(t.app(disk))
        n = len(changes(a.run()))
        t.check(f'{what}: the disk changes', n > 0)
        for i in range(1, n + 1):
            r = start(t.name, disk, list(a.steps), rules=f'change:-2:{i}:mnt/us', dump=False)
            t.last = r
            c = r.log[-1][2] if r.log else ''
            t.kept(f'power cut after change {i} of {n} in {what}: nothing is lost', r, disk)
            if name and any(True for _ in r.tree.trash()):
                b = t.app(r.tree).go('Trash')
                want = [x for x in ('alpha.txt', 'beta.txt') if not any(p.endswith('/' + x) for p in r.tree)]
                lost = [x for x in want if b.screen().row(x) is None]
                t.check(f'power cut after change {i} of {n} in {what} (/{c}): what is in the Trash still has its name and place', not lost, f'{lost} lost its name')
    g = full_trash()
    a = t.app(g, emptied=True).go('Trash').tap('Empty trash').tap('Sure?', 2500)
    for i in range(1, len(changes(a.run())) + 1):
        r = start(t.name, g, list(a.steps), rules=f'change:-2:{i}:mnt/us', emptied=True, dump=False)
        t.check(f'power cut after change {i} in empty trash: everything else is there', all(r.tree.get(p) == v for p, v in g.items() if not p.startswith(TRASH)))


@test
def vanished(t):
    """The disk changes behind the app's back: here, the folder is gone before the tap (the stand-in cannot do it by itself, so lstat fails)."""
    d = base()
    for rule in (f'lstat:{errno.EIO}:0:beta.txt', f'stat:{errno.EIO}:0:beta.txt', f'stat:{errno.EACCES}:0:b2.txt;lstat:{errno.EACCES}:0:b2.txt'):
        e = d.copy().put(DOC + 'b2.txt', 'already here')
        a = t.app(e, rules=rule).docs()
        if a.screen().row('beta.txt') is None:
            continue
        a.rename('beta.txt', 'b2.txt')
        t.disk(f'rename when the look at the disk fails ({rule[:20]}): nothing is overwritten', a, e)


# ---- big folders --------------------------------------------------------------------------------------------------------------------------

@test
def many_entries(t):
    d = base()
    for i in range(2500):
        d.put(DOC + f'many/file{i:04}.txt', f'{i}')
    d.put(DOC + 'many/zzz-last.txt', 'the last one')
    a = t.app(d).go('Documents', 'many')
    r = a.run()
    t.check('2501 entries open in less than 4 s', r.secs < 4, f'{r.secs:.1f} s')
    t.check('the first is shown', a.screen().row('file0000.txt') is not None)
    a.do(*['down 500 1300', 'move 500 250', 'wait 1', 'up', 'wait 250'] * 300)
    t.check('the last of 2501 can be reached', a.screen().row('zzz-last.txt') is not None, 'it is not at the end')
    a = t.app(d).go('Documents', 'many').menu('file0003.txt').tap('Delete').tap('Remove', 1500)
    t.disk('delete one of 2501', a, d.without(DOC + 'many/file0003.txt'), [d.sub(DOC + 'many/file0003.txt')])


@test
def many_deleted(t):
    d = base()
    for i in range(2500):
        d.put(DOC + f'many/file{i:04}.txt', f'{i}')
    b = t.app(d).docs().menu('many').tap('Delete').tap('Remove', 1500)
    gone = d.without(DOC + 'many')
    t.disk('delete the folder with 2500 files', b, gone, [d.sub(DOC + 'many')])
    c = t.app(b.run().tree, emptied=True).go('Trash').tap('Empty trash').tap('Sure?', 2500)
    t.disk('empty the Trash with it', c, gone, [])


@test
def many_in_trash(t):
    d = base()
    for i in range(300):
        d.put(TRASH + f'/old{i:03}.txt', f'old {i}')
    a = t.app(d).docs().menu('beta.txt').tap('Delete').tap('Remove', 1500)
    t.disk('delete with 300 items in the Trash', a, d.without(DOC + 'beta.txt'), d.trash() + [d.sub(DOC + 'beta.txt')])
    b = t.app(a.run().tree).go('Trash')
    b.do(*['down 500 1300', 'move 500 250', 'wait 1', 'up', 'wait 250'] * 45)
    first = t.app(a.run().tree).go('Trash').screen().row('beta.txt')
    t.check('the new one can be reached in the Trash', first or b.screen().row('beta.txt'), 'neither at the start nor at the end')
    c = t.app(a.run().tree, emptied=True).go('Trash').tap('Empty trash').tap('Sure?', 2500)
    t.disk('empty 301 items', c, d.without(DOC + 'beta.txt'), [])


# ---- opening ------------------------------------------------------------------------------------------------------------------------------

def child(code=0):
    """A stand-in for another app: writes its arguments down and ends with code."""
    return ('#!/bin/sh\n{ for a in "$0" "$@"; do printf "%s\\0" "$a"; done; } > "$SIM_ROOT/tmp/args"\n' + f'exit {code}\n').encode()


def with_apps(d, code=0, names=('books', 'notes')):
    for n in names:
        d['bin/' + n] = ('f', child(code), T0)
    return d


def exec_bits(root):
    for n in ('books', 'notes'):
        p = os.path.join(root, 'bin', n)
        if os.path.exists(p):
            os.chmod(p, 0o755)


_write = Disk.write


def write_exec(self, root):
    _write(self, root)
    exec_bits(root)


Disk.write = write_exec


def args_of(r):
    v = r.tree.get('tmp/args')
    return None if v is None else [x.decode(errors='replace') for x in v[1].split(b'\0')[:-1]]


@test
def open_books(t):
    for n in ('novel.epub', 'My "best" book.pdf', "it's $(touch pwned) `id`.mobi", '-rf.cbz', 'a b;c&d.epub', '\u00fcber.EPUB', '100%s.pdf'):
        d = with_apps(base().put(DOC + n, 'book'))
        a = t.app(d).docs()
        f = [h for h in a.screen().find(n) if h[1] > 200]
        if not t.check(f'{n!r} is listed', bool(f)):
            continue
        a.at((f[0][0] + 20, f[0][1] + 10), 1500)
        g = args_of(a.run())
        t.check(f'{n!r} opens in Books, as one argument', g is not None and len(g) >= 2 and g[-1].endswith('/mnt/us/documents/' + n), str(g))
        t.disk(f'{n!r}: opening changes nothing', a, d)
        t.check(f'{n!r}: back in Files afterwards', a.screen().has('/mnt/us/documents'))
    for code in (10, 11, 12, 13):
        a = t.app(with_apps(base(), code)).docs().row('novel.epub', 1500)
        t.last = a.run()
        t.check(f"Books' exit code {code} is handed on", a.run().rc in (code,) or f'exit {code}' in a.run().out, str(a.run().out[-1:]))
    for code in (1, 255):
        a = t.app(with_apps(base(), code)).docs().row('novel.epub', 3000)
        t.check(f'Books ends with {code}: Files goes on', a.run().out[-1:] == ['end'])
    a = t.app(base()).docs().row('novel.epub', 3000)
    t.check('no Books on the Kindle: Files goes on', a.run().out[-1:] == ['end'])
    d = with_apps(base()).put(DOC + 'folder.epub/x.txt', 'x')
    a = t.app(d).docs().row('folder.epub', 1500)
    t.check('a folder named .epub opens as a folder', a.screen().row('x.txt') is not None and args_of(a.run()) is None)


@test
def open_texts(t):
    d = with_apps(base())
    a = t.app(d).go('Notes').row('shopping.txt', 1500)
    g = args_of(a.run())
    t.check("a note opens in Notes' reading or in the text view", a.screen().has('Milk') or g is not None and 'shopping.txt' in g[-1])
    t.disk('opening a note changes nothing', a, d)
    a = t.app(d).docs().row('alpha.txt', 1500)
    t.check('a text opens in the text view', a.screen().has('the alpha text'))
    t.disk('opening a text changes nothing', a, d)
    a.do('swipe 60 700 600 700 200', 'wait 700')
    t.check('swipe right = Back from the text view', a.screen().row('alpha.txt') is not None)
    mb = 1 << 20
    for n, b, what in (('exact.txt', b'word ' * (mb // 5), 'just under 1 MB'), ('nolines.txt', b'x' * 300000, '300 KB without a line end or space'), ('lines.txt', b'\n' * 200000, '200000 empty lines'),
                       ('zeros.txt', bytes(5000), 'only zeros'), ('bin.txt', bytes(range(256)) * 300, 'every byte'), ('bad8.txt', b'\xff\xfe\xc3(\xe2\x82 \xf0\x9f' * 2000 + b'\xe2', 'broken UTF-8'),
                       ('empty.txt', b'', 'empty'), ('cr.txt', b'one\r\ntwo\rthree', 'Windows lines'), ('tail.txt', b'abc\xf0', 'ends inside a letter')):
        e = base().put(DOC + 'shelf/' + n, b)
        c = t.app(e).go('Documents', 'shelf').row(n, 1500)
        t.disk(f'text view: {what}', c, e)
        t.check(f'text view: {what}: the app lives and is quick', c.run().out[-1:] == ['end'] and c.run().secs < 6, f'{c.run().secs:.1f} s')
        c.scroll(times=3)
        t.disk(f'text view: {what}, scrolled on three times', c, e)
        t.check(f'text view: {what}, scrolled on three times: no page buttons', not c.screen().has('Next') and not c.screen().has('Previous'))
    e = base().put(DOC + 'shelf/big.txt', b'BIGWORD ' * (mb // 8 + 20))
    c = t.app(e).go('Documents', 'shelf').row('big.txt', 500)
    t.check('a text over 1 MB is not opened', not c.screen().has('BIGWORD BIGWORD'))
    t.disk('a text over 1 MB', c, e)
    for n in ('what.xyz', 'noext', 'prog.sh', 'lib.so'):
        e = with_apps(base().put(DOC + 'shelf/' + n, '\x7fELF something'))
        c = t.app(e).go('Documents', 'shelf')
        before = c.screen()
        c.row(n, 300)
        t.disk(f'a file of an unknown type ({n})', c, e)
        t.check(f'a file of an unknown type ({n}): the app says so', common.pic_diff(before.d, c.screen().d, 40) != '')
        t.check(f'a file of an unknown type ({n}) is not run', args_of(c.run()) is None)


@test
def open_pipes(t):
    for n in ('pipe.txt', 'pipe.png', 'pipe.bmp'):
        d = base().put(DOC + n, PIPE)
        a = t.app(d, limit=4).docs()
        if a.sees(n) is None:
            continue
        a.row(n, 1500)
        t.disk(f'{n}, a pipe that nobody writes to: no hang', a, d)


def png(w, h, rows, depth=8, ctype=0, head=None, extra=b''):
    c = lambda k, b: struct.pack('>I', len(b)) + k + b + struct.pack('>I', zlib.crc32(k + b))
    return b'\x89PNG\r\n\x1a\n' + c(b'IHDR', head or struct.pack('>IIBBBBB', w, h, depth, ctype, 0, 0, 0)) + extra + c(b'IDAT', zlib.compress(rows, 9)) + c(b'IEND', b'')


def bmp(w, h, bpp, data, off=None, size=40, comp=0, colours=0):
    pal = b''.join(bytes((i, i, i, 0)) for i in range(256)) if bpp == 8 else b''
    o = 54 + len(pal) if off is None else off
    return b'BM' + struct.pack('<IHHI', 54 + len(pal) + len(data), 0, 0, o & 0xffffffff) + struct.pack('<IiiHHIIiiII', size, w, h, 1, bpp, comp, len(data), 2835, 2835, colours, 0) + pal + data


@test(4)
def open_pictures(t):
    grad = b''.join(b'\0' + bytes((x + y) % 200 for x in range(300)) for y in range(400))
    good = [('a.png', png(300, 400, grad)), ('b.bmp', bmp(300, 200, 8, bytes(60000))), ('c.bmp', bmp(64, 64, 24, bytes(64 * 64 * 3))), ('tall.png', png(1072, 1448, (b'\0' + bytes(134)) * 1448, 1)),
            ('d.PNG', png(300, 400, grad)), ('rgb.png', png(200, 300, (b'\0' + bytes(range(200)) * 3) * 300, 8, 2)),
            ('line.png', png(4096, 1, b'\0' + bytes(4096))), ('line.bmp', bmp(4096, 1, 8, bytes(4096)))]
    for n, b in t.share(good):
        d = base().put(DOC + 'shelf/' + n, b)
        a = t.app(d).go('Documents', 'shelf')
        before = a.screen()
        a.row(n, 1500)
        t.check(f'{n} opens as a picture', common.pic_diff(before.d, a.screen().d, 40) != '' and a.screen().row(n) is None)
        t.disk(f'{n}: opening changes nothing', a, d)
        a.do('swipe 60 700 600 700 200', 'wait 900')
        t.check(f'{n}: swipe right leads back', a.screen().row(n) is not None)
    big = lambda w, h, d=8, c=0: struct.pack('>IIBBBBB', w, h, d, c, 0, 0, 0)
    bad = [('empty.png', b''), ('empty.bmp', b''), ('sig.png', b'\x89PNG\r\n\x1a\n'), ('cut.png', png(300, 400, grad)[:500]), ('cut2.png', png(300, 400, grad)[:40]), ('nodata.png', png(300, 400, b'')),
           ('short.png', png(300, 400, grad[:5000])), ('zero.png', png(0, 0, b'')), ('huge1.png', png(1, 1, b'\0\0', head=big(0x7fffffff, 0x7fffffff))), ('huge2.png', png(1, 1, b'\0\0', head=big(0xffffffff, 1))),
           ('huge3.png', png(1, 1, b'\0\0', head=big(65536, 65536))), ('huge4.png', png(1, 1, b'\0\0', head=big(30000, 30000, 16, 6))), ('wide.png', png(1, 1, b'\0\0', head=big(1 << 24, 4))),
           ('depth.png', png(10, 10, b'\0' * 200, 7)), ('ctype.png', png(10, 10, b'\0' * 200, 8, 5)), ('pal.png', png(10, 10, b'\0' * 110, 8, 3)), ('bomb.png', png(12000, 12000, bytes(1501 * 12000), 1)),
           ('text.png', b'just text'), ('text.bmp', b'BM just text'), ('cut.bmp', bmp(300, 200, 8, bytes(60000))[:700]), ('cut3.bmp', bmp(300, 200, 8, bytes(60000))[:30]), ('zero.bmp', bmp(0, 0, 8, b'')),
           ('neg.bmp', bmp(-300, 200, 8, bytes(60000))), ('top.bmp', bmp(300, -200, 8, bytes(60000))), ('min.bmp', bmp(300, -2147483648, 8, bytes(60000))), ('huge.bmp', bmp(0x7fffffff, 0x7fffffff, 8, b'')),
           ('huge24.bmp', bmp(40000, 40000, 24, bytes(100))), ('huge32.bmp', bmp(65536, 16384, 32, bytes(100))), ('off.bmp', bmp(300, 200, 8, bytes(60000), off=0xfffffff0)), ('off2.bmp', bmp(300, 200, 8, bytes(60000), off=10)),
           ('bpp0.bmp', bmp(300, 200, 0, bytes(60000))), ('bpp1.bmp', bmp(300, 200, 1, bytes(9000))), ('bpp7.bmp', bmp(300, 200, 7, bytes(60000))), ('rle.bmp', bmp(300, 200, 8, bytes(range(256)) * 50, comp=1)),
           ('size.bmp', bmp(300, 200, 8, bytes(60000), size=0xffffffff)), ('size0.bmp', bmp(300, 200, 8, bytes(60000), size=0)), ('cols.bmp', bmp(300, 200, 8, bytes(60000), colours=0xffffffff))]
    for n, b in t.share(bad):
        d = base().put(DOC + 'shelf/' + n, b)
        a = t.app(d).go('Documents', 'shelf').row(n, 1500)
        r = a.run()
        t.disk(f'{n}: no harm', a, d)
        t.check(f'{n}: the app lives', r.out[-1:] == ['end'] and r.rc == 0, f'exit {r.rc}')
        t.check(f'{n}: at most 5 s and 300 MB (the Kindle has about 300 free)', r.secs < 5 and r.mb < 300, f'{r.secs:.1f} s, {r.mb:.0f} MB')


# ---- ways out in the middle of something ---------------------------------------------------------------------------------------------------

_restart = []


def panel_places(t):
    """The place of Restart in the panel and of its "Sure?" (drawn by hand: desk/shell.h ctl_action_at, row 366..495,
    the third of four buttons 220 wide from x 60, 244 apart; SPEC-house section 8 keeps the old places)."""
    if not _restart:
        _restart.append((60 + 244 * 2 + 110, (366 + 495) // 2))
    return _restart[0]


@test(4)
def ways_out(t):
    d = base().put(TRASH + '/one.txt', 'trash one').put(DOC + 'pic.png', png(300, 400, b''.join(b'\0' + bytes(300) for _ in range(400))))
    places = {'the menu': lambda a: a.docs().menu('alpha.txt'), 'the name field': lambda a: a.docs().menu('alpha.txt').tap('Rename').key('x'),
              'the folder chooser': lambda a: a.docs().menu('alpha.txt').tap('Move').row('shelf'), '"Sure?" of the Trash': lambda a: a.go('Trash').tap('Empty trash'),
              'the text view': lambda a: a.docs().row('alpha.txt'), 'a picture': lambda a: a.docs().row('pic.png', 1500), 'a list': lambda a: a.docs()}
    rx, ry = panel_places(t)
    for where, go in t.share(places.items()):
        peek = ('swipe 60 10 60 70 200', 'wait 500') if where == 'a picture' else ()  # a picture hides the bar: a short pull shows it for 3 s
        a = go(t.app(d)).do(*peek, 'tap 60 20', 'wait 1500')
        t.disk(f'"Alpine" in {where}: nothing changes', a, d)
        t.check(f'"Alpine" in {where} goes home (exit 13)', 'exit 13' in a.run().out, str(a.run().out[-1:]))
        a = go(t.app(d)).do('swipe 536 1440 536 1200 200', 'wait 1500')
        t.disk(f'swipe up from the bottom in {where}: nothing changes', a, d)
        a = go(t.app(d)).do('power', 'wait 1500')
        t.disk(f'the power button in {where}: nothing changes', a, d)
        t.check(f'the power button in {where}: sleeps', 'sleep' in a.run().out and 'wake' in a.run().out)
        t.check(f'the power button in {where}: Files goes on afterwards', a.run().out[-1:] == ['end'], str(a.run().out[-1:]))
        a = go(t.app(d)).do('swipe 900 20 900 320 300', 'wait 900', f'tap {rx} {ry}', 'wait 700', f'tap {rx} {ry}', 'wait 1500')
        t.disk(f'Restart from the panel in {where}: nothing changes', a, d)
        t.check(f'Restart from the panel in {where}: exit 11', 'exit 11' in a.run().out, str(a.run().out[-1:]))
        a = go(t.app(d)).do('swipe 900 20 900 320 300', 'wait 900', 'tap 300 1000', 'wait 900')
        t.disk(f'the panel opened and closed in {where}: nothing changes', a, d)
        a = go(t.app(d)).back()
        t.disk(f'Back in {where}: nothing changes', a, d)


@test
def keys_in_name_field(t):
    """apps/SPEC-keys.md section 5: holding delete; and the field takes whole letters."""
    d = base()
    a = t.app(d).docs().menu('alpha.txt').tap('Rename')
    a.key('del')
    x, y = _keys['abc']['del']
    b = t.app(d).docs().menu('alpha.txt').tap('Rename').do(f'down {x} {y}', 'wait 1500', 'up', 'wait 400').type('new').key('ENTER')
    t.disk('holding del for 1.5 s clears the name', b, d.moved(DOC + 'alpha.txt', DOC + 'new'))
    d = base().put(DOC + 'shelf/caf\u00e9', 'coffee')
    b = t.app(d).go('Documents', 'shelf').menu('caf\u00e9').tap('Rename').key('del').key('e').key('ENTER')
    t.disk('del takes the whole \u00e9', b, d.moved(DOC + 'shelf/caf\u00e9', DOC + 'shelf/cafe'))


# ---- found by reading files.c -----------------------------------------------------------------------------------------------------------

@test
def links_above(t):
    """The rules look at the written path. Where a folder above the item is a link, the real place is another one."""
    d = base().put(U + 'system/deep/own.txt', 'of the system')
    e = deleted(t, d, 'core.txt', 'Documents', 'shelf', 'deep').run().tree
    f = e.without(DOC + 'shelf').put(DOC + 'shelf', Link('/mnt/us/system'))
    a = t.app(f).go('Trash').tap('Put back', 1500)
    t.kept('put back below a folder that is now a link to system: nothing is lost', a, f)
    t.check('put back below a folder that is now a link to system: nothing goes there', U + 'system/deep/core.txt' not in a.run().tree, 'it is in /mnt/us/system/deep')
    d = base().without(U + 'sketches').put(U + 'sketches', Link('linux'))
    a = t.app(d).go('Sketches')
    if a.screen().row('light'):
        a.hold('light')
        t.check('Sketches is a link to linux: no menu on what is in linux', not a.screen().has('Delete'))
        if a.screen().has('Delete'):
            a.tap('Delete').tap('Remove', 1500)
            t.disk('Sketches is a link to linux: nothing is deleted there', a, d)


@test
def taking_a_protected_name(t):
    """Rename refuses the names linux and system in /mnt/us. Move must refuse them too: what gets there is locked."""
    d = base().without(U + 'system').put(DOC + 'system/mine.txt', 'mine')
    a = move_to(t.app(d).docs(), 'system', '^')
    t.kept('move a folder named system to /mnt/us, where there is none: nothing is lost', a, d)
    t.check('move a folder named system to /mnt/us is refused', not a.run().tree.get(U + 'system'), 'it is /mnt/us/system now, locked')


# ---- main ------------------------------------------------------------------------------------------------------------------------------------

def one(k):
    """Runs test number k of TESTS in a process of its own (forked, so everything above is there)."""
    f, part, parts = TESTS[k]
    t = Test(f.__name__, part, parts)
    begin, runs = time.monotonic(), _serial[0]
    ALWAYS.clear()
    OPEN.clear()
    try:
        f(t)
    except Missing as e:
        t.check('the test can go on', False, f'{e} (line {traceback.extract_tb(e.__traceback__)[1].lineno})')
    except Exception:
        t.check('the test itself works', False, traceback.format_exc()[-700:])
    return k, t.name, t.n, t.bad, t.lines, list(OPEN), dict(ALWAYS), _serial[0] - runs, time.monotonic() - begin


LONG_ONES = ('many_entries', 'many_deleted', 'many_in_trash', 'ways_out', 'index_evil', 'delete_nasty', 'nasty_rename', 'nasty_long')  # first, so that nobody waits for them


def main():
    global VERBOSE
    words = [a for a in sys.argv[1:] if a != '-v']
    VERBOSE = '-v' in sys.argv[1:]
    begin = time.monotonic()
    msg = build()
    if msg:
        print(msg)
        print('0 checks, 1 failed (it does not build)')
        return 1
    built = time.monotonic() - begin
    todo = [k for k, (f, _, _) in enumerate(TESTS) if not words or any(w in f.__name__ for w in words)]
    todo.sort(key=lambda k: TESTS[k][0].__name__ not in LONG_ONES)
    jobs = int(os.environ.get('FILES_JOBS') or max(4, os.cpu_count() or 4))
    with multiprocessing.get_context('fork').Pool(jobs) as pool:
        done = sorted(pool.imap_unordered(one, todo, 1))
    n, bad, every = sum(d[2] for d in done), sum(d[3] for d in done), {}
    for d in done:
        for l in d[4]:
            print(l)
        for w, where in d[6].items():
            every.setdefault(w, where)
    for d in done:
        for l in d[5]:
            print('open ' + l)
    for k in ('the app hangs', 'the app breaks down', 'a secret is opened', 'without "Empty trash"', 'changed'):
        found = [(w, where) for w, where in every.items() if k in w]
        n, bad = n + 1, bad + bool(found)
        for w, where in found[:12]:
            print(f'FAIL in every run: {w}  (first in {where})')
    if bad:
        common.keep_work(WORK)
        print(f'scripts, outputs and screens of the failed checks: {WORK}')
    if VERBOSE:
        print('slowest: ' + ', '.join(f'{d[1]} {d[8]:.0f} s' for d in sorted(done, key=lambda d: -d[8])[:8]))
    print(f'{sum(d[7] for d in done)} runs of Files in {time.monotonic() - begin:.0f} s (built in {built:.0f} s)')
    print(f'{n} checks, {bad} failed')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
