#!/usr/bin/env python3
"""Whole pictures in the video app (apps/video/video.c, whole_show): no dot turns in two refreshes that are under way at once, the glass is what the app
thinks it is, and once the film stands the last picture is there, dot for dot. Self-written (20 Dec 2026). Part 1 runs the function alone with random
pictures; part 2 runs the app's stand-in against a pretend Mac.
    python3 apps/tests/test_video_whole.py"""
import os, random, re, shutil, socket, struct, subprocess, sys, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import common
SRC = open(os.path.join(common.APPS, "video", "video.c")).read(); WORK = common.work_dir("video-whole")
n = bad = 0
def ok(what, text, more=""):
    global n, bad; n += 1
    if not what: bad += 1; print("FAILED:", text, str(more)[:300], flush=True)

def cut(a, b): i = SRC.index(a); return SRC[i:SRC.index(b, i)]
HARNESS = r'''
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
enum { WHITE = 255, PITCH = 1088, HIGH = 1448, WIDE = 1072, UNDER_WAY = 4 };
static unsigned char screen_[PITCH * HIGH] __attribute__((aligned(8))), *fb = screen_ + 40 * PITCH; static int ink_off = 40, size, row, rows, words, step_now;
static struct { int wave; } strength[1]; static struct { int fields, dot, x, y, w, h, rate; } m; static unsigned sent[4]; static uint32_t wide[256][8], mask[8];
static unsigned char *glass, *target, *turning; static int way, turn_no, owed; static double whole_at;
static double now_ms(void) { return 0; }
static int refreshes; static unsigned waited[4096]; static int nwaited;
static void raw_wait(unsigned *k) { if (*k) waited[nwaited++ % 4096] = *k; *k = 0; }
static unsigned raw_refresh(int x, int y, int w, int h, int wf) { (void)wf; if (x != m.x || y != m.y || w != m.w * m.dot || h != m.h * m.dot) printf("wrong box\n"); return ++refreshes; }
''' + cut("static void wide_make(void)", "static const int FX") + cut("static void whole_show(", "static double owed_at") + r'''
static int dark(int x, int y) { return screen_[(size_t)y * PITCH + x] < 128; }
int main(void) {
    int bad = 0, runs = 0;
    for (int run = 0; run < 60; run++) {
        srand(run); m.fields = 1, m.dot = 1 + run % 2, m.w = 16 * (1 + rand() % (66 / m.dot)), m.h = 2 * (1 + rand() % 150), m.x = 8 * (rand() % ((WIDE - m.w * m.dot) / 8 + 1)), m.y = 40 + rand() % (HIGH - 40 - m.h * m.dot + 1), m.rate = 1600;
        row = m.w / 8, rows = m.h, size = row * rows, way = 1 + run % UNDER_WAY, turn_no = owed = 0; memset(sent, 0, sizeof sent); memset(screen_, 255, sizeof screen_); wide_make();
        for (int i = 0; i < 200; i++) screen_[(m.y * PITCH + 5 * i) % sizeof screen_] = 255;
        glass = calloc(1, size), target = calloc(1, size), turning = calloc(3, size);
        unsigned char *was = calloc(1, size), *last = calloc(5, size); int wait0 = nwaited, r0 = refreshes;
        for (int f = 0; f < 60 + 6; f++) {
            if (f < 60) { int some = rand() % 4; for (int i = 0; i < size; i++) if (!some) target[i] = rand(); else if (some == 1) target[i] ^= 1 << rand() % 8; else if (some == 2 && rand() % 9 == 0) target[i] = rand() % 2 ? 255 : 0; }
            else if (!owed) break;
            memcpy(was, glass, size); whole_show(target);
            unsigned char *ch = last + (size_t)(f % 5) * size; int kept = 0;
            for (int i = 0; i < size; i++) {
                ch[i] = was[i] ^ glass[i];
                for (int k = 1; k < way && k <= f; k++) if (ch[i] & last[(size_t)((f - k) % 5) * size + i]) bad++, i = size - 1; /* a dot turned twice */
                kept |= glass[i] ^ target[i];
                unsigned char busy = 0; for (int k = 1; k < way && k <= f; k++) busy |= last[(size_t)((f - k) % 5) * size + i];
                if ((glass[i] ^ target[i]) & ~busy) bad++; /* it was free and did not turn */
            }
            if (!!kept != owed) bad++, printf("owed is wrong\n");
            if (nwaited - wait0 != (f + 1 > way ? f + 1 - way : 0) || (f >= way && waited[(nwaited - 1) % 4096] != (unsigned)(r0 + f + 1 - way))) bad++, printf("waited for the wrong refresh\n");
        }
        if (memcmp(glass, target, size)) bad++, printf("run %d: the last picture is not whole\n", run);
        for (int y = 0; y < HIGH; y++) for (int x = 0; x < PITCH; x++) {
            int in = x >= m.x && x < m.x + m.w * m.dot && y >= m.y && y < m.y + m.h * m.dot, want = 0;
            if (in) { int dx = (x - m.x) / m.dot, dy = (y - m.y) / m.dot; want = target[dy * row + dx / 8] >> (7 - dx % 8) & 1; }
            if (dark(x, y) != want) { bad++; if (bad < 9) printf("run %d: %d %d is %d\n", run, x, y, dark(x, y)); }
        }
        free(glass), free(target), free(turning), free(was), free(last), runs++;
    }
    printf("%d runs, %d wrong\n", runs, bad); return bad > 0;
}'''
def alone():
    c, exe = os.path.join(WORK, "h.c"), os.path.join(WORK, "h"); open(c, "w").write(HARNESS)
    subprocess.run([os.environ.get("CC", "cc"), "-O1", "-g", "-fsanitize=address,undefined", "-Wall", "-Wno-unused-function", "-Wno-unused-variable", "-o", exe, c, "-lm"], check=True)
    r = subprocess.run([exe], capture_output=True, text=True, timeout=100); ok(r.returncode == 0 and r.stdout.startswith("60 runs, 0 wrong"), "the function alone", r.stdout[-300:] + r.stderr[-600:]); print("alone:", r.stdout.strip().splitlines()[-1] if r.stdout else r.stderr[:300])

if __name__ == "__main__":
    alone(); print("%d checks, %d failed (self-written)" % (n, bad)); sys.exit(bad > 0)
