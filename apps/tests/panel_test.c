#include <stdio.h>
#include <string.h>
#include <assert.h>
#include <stdlib.h>
static const char *now; static int opened;
static FILE *fake(const char *p, const char *m) { (void)p; opened++; return now ? fmemopen((void *)now, strlen(now), m) : 0; }
#define fopen fake
#include "panel.h"
enum { WW = 64, HH = 40, P = 70 };
static unsigned char glass[P * HH], mem[P * HH];
static int pushes[P * HH], bad;
/* Pushes by the maker's table (apps/tests/fps/waveform.py): A2 and DU between black and white; DU one way only, from which grey and how many. */
static const struct { int below, a2, du; struct { int grey, n; } white[2], black[3]; } table[] = {
    {3, 34, 72, {{0}}, {{0}}}, {6, 30, 64, {{0}}, {{0}}}, {9, 27, 56, {{0}}, {{0}}}, {12, 23, 50, {{0}}, {{0}}}, {15, 20, 42, {{0}}, {{0}}},
    {18, 16, 36, {{2, 27}}, {{6, 27}, {8, 28}}}, {21, 14, 30, {{2, 24}}, {{10, 24}, {12, 24}}}, {24, 11, 25, {{2, 17}}, {{10, 18}}}, {0x1000, 9, 21, {{4, 15}}, {{8, 15}, {10, 15}, {12, 16}}}, {0x1001, 14, 30, {{0}}, {{0}}}};
static int range(int t) { int i = 0; while (t >= table[i].below) i++; return i; }
static int way(int told, int grey, int white) { /* 0: the table has no one-way push from there */
    for (int i = 0; i < (white ? 2 : 3); i++) if (grey && (white ? table[range(told)].white[i].grey : table[range(told)].black[i].grey) == grey) return white ? table[range(told)].white[i].n : table[range(told)].black[i].n;
    return 0;
}
static void send(int x, int y, int w, int h, int a2) {
    int told = panel_temp(), r = range(told);
    for (int j = y; j < y + h; j++) for (int i = x; i < x + w; i++) {
        int k = j * P + i, a = mem[k], b = glass[k], full = (a == 0 || a == 255) && (b == 0 || b == 255);
        if (a == b) continue;
        if (a2 && full) pushes[k] += b ? -table[r].a2 : table[r].a2;
        else if (a2) { if (told < 24 || told > 26) bad++; } /* free of pushes: looked up for 24 to 27 only */
        else if (full) pushes[k] = b ? 0 : 1000;  /* the maker's own way: ends where it should; 1000 = "fully black" */
        else if (way(told, a >> 3, b == 255)) pushes[k] += b ? -way(told, a >> 3, 1) : way(told, a >> 3, 0);
        else bad++;
        mem[k] = b;
    }
}
static int steps(const char *degrees, int to_black) {
    now = degrees; for (int k = 0; k < 60; k++) panel_temp();
    int own = panel_told, done = 0, r = range(own), all = 0, finishes = 0; unsigned seed = 1; double at = 0;
    for (int k = 0; panel_range[r].step[k] && k < 2; k++) { int s = panel_range[r].step[k]; all += way(panel_step[s].told, panel_step[s].to_white >> 3, 1); }
    all += table[r].a2;
    if (to_black >= 0 && (all * 100 < table[r].du * 93 || all * 100 > table[r].du * 116)) { printf("FAIL %s degrees: %d pushes, the table wants %d\n", degrees, all, table[r].du); return -1; }
    memset(glass, 255, sizeof glass), memset(mem, 255, sizeof mem), memset(pushes, 0, sizeof pushes), bad = 0;
    panel_start(glass, P, WW, HH);
    for (int step = 0; step < 4000; step++) {
        seed = seed * 1103515245u + 12345u; unsigned q = seed >> 8;
        int x = q % WW, y = (q >> 7) % HH, w = 1 + (q >> 13) % (WW - x), h = 1 + (q >> 17) % (HH - y), kind = (q >> 20) % 12;
        at += kind == 3 ? 1000 : 145;
        double due = panel_due(at);
        if (due <= 0) {
            unsigned char before[P * HH]; memcpy(before, glass, sizeof glass);
            int ms = panel_finish(send); finishes += ms > 0, done = 1;
            if (memcmp(before, glass, sizeof glass) || panel_temp() != own) { printf("FAIL %s degrees, step %d: the picture or the temperature is not put back\n", degrees, step); return -1; }
            for (int i = 0; i < P * HH; i++) if (i % P < WW) {
                if (mem[i] != panel_it.shown[i]) { printf("FAIL %s degrees, step %d: the display holds %d, not %d\n", degrees, step, mem[i], panel_it.shown[i]); return -1; }
                int full = pushes[i] >= 500 ? 1000 : all, off = (pushes[i] + 5000) % full;  /* every way there and back adds up to nothing */
                if (pushes[i] != (mem[i] ? 0 : all) && pushes[i] != (mem[i] ? 1000 - all : 1000)) { printf("FAIL %s degrees, step %d: %d pushes at %d, want %d (%d)\n", degrees, step, pushes[i], mem[i], mem[i] ? 0 : all, off); return -1; }
                if (pushes[i] >= 500) pushes[i] = mem[i] ? 0 : all;
            }
        }
        for (int j = y; j < y + h; j++) for (int i = x; i < x + w; i++) glass[j * P + i] = (seed >> ((i + j) % 23)) & 1 ? 255 : 0;
        if (kind == 5) continue; /* drawn, but not sent yet */
        int fast = kind != 4;
        send(x, y, w, h, fast), panel_sent(x, y, w, h, fast, 0, at);
    }
    if (bad) { printf("FAIL %s degrees: %d moves that the table has not\n", degrees, bad); return -1; }
    return done ? finishes : 0;
}
int main(void) {
    struct { const char *s; int told, a2, gc; } t[] = {{"32\n",26,145,469},{"28",26,145,469},{"26",24,145,469},{"25",23,168,563},{"23",21,168,563},{"20",18,204,670},{"10",8,357,1224},{"2",0,440,1566},{"0",0,440,1566},{"-5",0,440,1566},{"60",0x1000,204,670},{"junk",0x1000,204,670},{0,0x1000,204,670}};
    for (unsigned i = 0; i < sizeof t / sizeof *t; i++) {
        now = t[i].s; int v = 0; opened = 0;
        for (int k = 0; k < 51; k++) v = panel_temp();
        if (v != t[i].told || panel_ms(1) != t[i].a2 || panel_ms(0) != t[i].gc || opened != 1) { printf("FAIL %s: %d %d %d opened %d\n", now ? now : "(none)", v, panel_ms(1), panel_ms(0), opened); return 1; }
    }
    static const char *warm[] = {"32", "25", "21", "18", "15", "12", "10", "7", "1", "-3"};
    for (unsigned i = 0; i < sizeof warm / sizeof *warm; i++) { int n = steps(warm[i], 1); if (n < 100) { printf("FAIL %s degrees: finished %d times\n", warm[i], n); return 1; } }
    if (steps("junk", -1)) { puts("FAIL no sensor: nothing is to be finished"); return 1; }
    /* Out-of-bounds boxes are clipped at the start of panel_sent: no dot outside the screen is touched. */
    memset(glass, 255, sizeof glass), panel_start(glass, P, WW, HH);
    glass[0] = 0;
    panel_sent(-5, -5, 10, 10, 1, 0, 1.0);
    if (panel_it.shown[0] != 0 || panel_it.shown[5 * P + 5] != 255 || panel_it.x0 != 0 || panel_it.y0 != 0 || panel_it.x1 != 5 || panel_it.y1 != 5) {
        puts("FAIL clip: negative corner not clipped"); return 1;
    }
    memset(glass, 255, sizeof glass), panel_start(glass, P, WW, HH);
    glass[(HH - 1) * P + WW - 1] = 0;
    panel_sent(WW - 5, HH - 5, 10, 10, 1, 0, 2.0);
    if (panel_it.shown[(HH - 1) * P + WW - 1] != 0 || panel_it.shown[(HH - 1) * P + WW] != 255 ||
        panel_it.x0 != WW - 5 || panel_it.y0 != HH - 5 || panel_it.x1 != WW || panel_it.y1 != HH) {
        puts("FAIL clip: far corner not clipped"); return 1;
    }
    memset(glass, 255, sizeof glass), panel_start(glass, P, WW, HH);
    panel_sent(WW + 5, HH + 5, 10, 10, 1, 0, 3.0);
    panel_sent(0, 0, 0, 10, 1, 0, 3.0);
    panel_sent(0, 0, 10, -5, 1, 0, 3.0);
    if (panel_it.x1 > panel_it.x0) { puts("FAIL clip: outside box marked dirty"); return 1; }
    puts("panel: 13 temperatures, and 4000 steps at each of 10, 0 failed"); return 0;
}
