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
static int bad;
/* Pushes by the maker's table (apps/tests/fps/waveform.py): A2 and DU between black and white; DU one way only, from which grey and how many. */
static const struct { int below, a2, du; struct { int grey, n; } white[2], black[3]; } table[] = {
    {3, 34, 72, {{0}}, {{0}}}, {6, 30, 64, {{0}}, {{0}}}, {9, 27, 56, {{0}}, {{0}}}, {12, 23, 50, {{0}}, {{0}}}, {15, 20, 42, {{0}}, {{0}}},
    {18, 16, 36, {{2, 27}}, {{6, 27}, {8, 28}}}, {21, 14, 30, {{2, 24}}, {{10, 24}, {12, 24}}}, {24, 11, 25, {{2, 17}}, {{10, 18}}}, {0x1000, 9, 21, {{4, 15}}, {{8, 15}, {10, 15}, {12, 16}}}, {0x1001, 14, 30, {{0}}, {{0}}}};
static int range(int t) { int i = 0; while (t >= table[i].below) i++; return i; }
static int way(int told, int grey, int white) { /* 0: the table has no one-way push from there */
    for (int i = 0; i < (white ? 2 : 3); i++) if (grey && (white ? table[range(told)].white[i].grey : table[range(told)].black[i].grey) == grey) return white ? table[range(told)].white[i].n : table[range(told)].black[i].n;
    return 0;
}
/* The ink, as his film showed it: A2 there and back does not bring a dot home. So each dot lacks pushes towards the side it went to last, until it has had them all. `side`: that side. */
static int lack[P * HH], all, dark, idle; static unsigned char side[P * HH];
static void send(int x, int y, int w, int h, int a2) {
    int told = panel_temp(), r = range(told);
    for (int j = y; j < y + h; j++) for (int i = x; i < x + w; i++) {
        int k = j * P + i, a = mem[k], b = dark ? 255 - glass[k] : glass[k], full = (a == 0 || a == 255) && (b == 0 || b == 255);
        if (a == b) continue;
        if (a2 && full) lack[k] = all - table[r].a2, side[k] = b;
        else if (a2) { if (told < 24 || told > 26) bad++; idle += !lack[k]; } /* free of pushes: looked up for 24 to 27 only. A dot that lacks nothing is left alone */
        else if (full) lack[k] = 0, side[k] = b;
        else if (b == side[k] && way(told, a >> 3, b == 255)) lack[k] -= way(told, a >> 3, b == 255);
        else bad++;
        mem[k] = b;
    }
}
static void fresh(void) { memset(glass, dark ? 0 : 255, sizeof glass), memset(mem, 255, sizeof mem), memset(side, 255, sizeof side), memset(lack, 0, sizeof lack), bad = idle = 0, panel_dark = dark, panel_start(glass, P, WW, HH); }
static int steps(const char *degrees, int finishes_at_all) {
    now = degrees; for (int k = 0; k < 60; k++) panel_temp();
    int own = panel_told, done = 0, r = range(own), finishes = 0; unsigned seed = 1; double at = 0;
    all = table[r].a2;
    for (int k = 0; panel_range[r].step[k] && k < 2; k++) { int s = panel_range[r].step[k]; all += way(panel_step[s].told, panel_step[s].to_white >> 3, 1); }
    if (finishes_at_all >= 0 && (all * 100 < table[r].du * 93 || all * 100 > table[r].du * 116)) { printf("FAIL %s degrees: %d pushes, the table wants %d\n", degrees, all, table[r].du); return -1; }
    fresh();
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
                if (mem[i] != (dark ? 255 - panel_it.shown[i] : panel_it.shown[i])) { printf("FAIL %s degrees, step %d: the display holds %d, not %d\n", degrees, step, mem[i], panel_it.shown[i]); return -1; }
                if (panel_play.on && i % P >= panel_play.x && i % P < panel_play.x + panel_play.w && i / P >= panel_play.y && i / P < panel_play.y + panel_play.h) continue; /* what plays comes later */
                if (lack[i] > 0) { printf("FAIL %s degrees%s, step %d: a dot at %d still lacks %d pushes\n", degrees, dark ? ", dark" : "", step, mem[i], lack[i]); return -1; }
                lack[i] = 0;
            }
        }
        for (int j = y; j < y + h; j++) for (int i = x; i < x + w; i++) glass[j * P + i] = (seed >> ((i + j) % 23)) & 1 ? 255 : 0;
        if (kind == 5) continue; /* drawn, but not sent yet */
        int fast = kind != 4;
        send(x, y, w, h, fast), panel_sent(x, y, w, h, fast, 0, at);
    }
    if (bad || idle) { printf("FAIL %s degrees%s: %d moves that the table has not, %d dots pushed that lacked nothing\n", degrees, dark ? ", dark" : "", bad, idle); return -1; }
    return done ? finishes : 0;
}
/* Boxes that are left alone: nothing is sent there, all around gets its pushes; later, without the boxes, they get theirs. */
static int holed;
static void send_around(int x, int y, int w, int h, int a2) {
    for (int k = 0; k < panel_holes; k++) { int *o = panel_hole[k]; if (x < o[0] + o[2] && o[0] < x + w && y < o[1] + o[3] && o[1] < y + h) holed++; }
    send(x, y, w, h, a2);
}
static int holes(void) {
    now = "32"; for (int k = 0; k < 60; k++) panel_temp();
    unsigned seed = 7; all = 9 + 15;
    for (int round = 0; round < 400; round++) {
        fresh(), holed = 0;
        for (int times = 0; times < 2; times++) { /* there, and for some of them back */
            for (int j = 0; j < HH; j++) for (int i = 0; i < WW; i++) if ((i * 7 + j * 3 + round) % (times ? 3 : 5)) glass[j * P + i] ^= 255;
            send(0, 0, WW, HH, 1), panel_sent(0, 0, WW, HH, 1, 0, 1);
        }
        panel_holes = round % 4;
        for (int k = 0; k < panel_holes; k++) for (int c = 0; c < 4; c++) seed = seed * 1103515245u + 12345u, panel_hole[k][c] = (int)(seed >> 9) % (c % 2 ? HH : WW) - (c < 2 ? 5 : 0) + (c > 1);
        panel_finish(send_around);
        if (holed || bad || idle) { printf("FAIL holes: %d sent into a hole, %d wrong ways, %d for nothing\n", holed, bad, idle); return -1; }
        for (int j = 0; j < HH; j++) for (int i = 0; i < WW; i++) {
            int k = j * P + i, in = panel_spared(i, j) > 0, moved = (i * 7 + j * 3 + round) % 5 || (i * 7 + j * 3 + round) % 3;
            if (mem[k] != (dark ? 255 - glass[k] : glass[k]) || (lack[k] > 0) != (in && moved)) { printf("FAIL holes, round %d: dot %d %d, in a hole %d, lacks %d\n", round, i, j, in, lack[k]); return -1; }
        }
        panel_holes = 0, panel_sent(0, 0, 1, 1, 1, 0, 2), panel_it.x0 = panel_it.y0 = 0, panel_it.x1 = WW, panel_it.y1 = HH, panel_finish(send_around);
        for (int k = 0; k < P * HH; k++) if (lack[k] > 0) { puts("FAIL holes: not finished afterwards"); return -1; }
    }
    return 0;
}
/* A page that has moved, and in it a picture that plays on: all around it is finished in time, nothing is sent into it, and it is finished when it stops. */
static int plays(void) {
    now = "32"; for (int k = 0; k < 60; k++) panel_temp();
    unsigned seed = 3; all = 9 + 15;
    for (int round = 0; round < 200; round++) {
        fresh(), holed = 0;
        for (int k = 0; k < P * HH; k++) if (k % P < WW && k % 3) glass[k] ^= 255;
        double at = 1000, done = 0;
        send(0, 0, WW, HH, 1), panel_sent(0, 0, WW, HH, 1, 0, at);
        seed = seed * 1103515245u + 12345u;
        int w = 3 + (seed >> 9) % (WW / 3), h = 3 + (seed >> 14) % (HH / 3), x = (seed >> 18) % (WW - w), y = (seed >> 23) % (HH - h), gap = 60 + round;
        for (int n = 0; n < 30; n++) {
            at += gap;
            for (int j = y; j < y + h; j++) for (int i = x; i < x + w; i++) glass[j * P + i] ^= 255;
            send(x, y, w, h, 1), panel_sent(x, y, w, h, 1, 0, at);
            if (panel_due(at + 1) > 0) continue;
            if (done) { printf("FAIL plays, round %d: finished again while it plays\n", round); return -1; }
            panel_finish(send), done = at;
            for (int j = 0; j < HH; j++) for (int i = 0; i < WW; i++) if ((lack[j * P + i] > 0) != (i >= x && i < x + w && j >= y && j < y + h)) { printf("FAIL plays, round %d: dot %d %d lacks %d\n", round, i, j, lack[j * P + i]); return -1; }
        }
        if (!done || done > 1000 + PANEL_REST_MS + 4 * gap) { printf("FAIL plays, round %d: the page around it was finished at %.0f\n", round, done); return -1; }
        if (panel_due(at + 1) <= 0 || panel_due(at + PANEL_REST_MS) > 0) { printf("FAIL plays, round %d: when it has stopped\n", round); return -1; }
        panel_finish(send);
        for (int k = 0; k < P * HH; k++) if (lack[k] > 0) { printf("FAIL plays, round %d: not finished afterwards\n", round); return -1; }
        if (bad || idle || panel_due(at + 9999) < 1e8) { printf("FAIL plays, round %d: %d wrong ways, %d for nothing, due %.0f\n", round, bad, idle, panel_due(at + 9999)); return -1; }
    }
    return 0;
}
/* Dark mode is switched, and the page sent again in the fast mode: every dot has moved, though the frame buffer is the same. */
static int switched(void) {
    now = "32"; for (int k = 0; k < 60; k++) panel_temp();
    all = 9 + 15, fresh();
    for (int k = 0; k < P * HH; k++) if (k % P < WW && k % 3) glass[k] ^= 255;
    for (int times = 0; times < 3; times++) {
        send(0, 0, WW, HH, 1), panel_sent(0, 0, WW, HH, 1, 0, times), panel_finish(send);
        for (int k = 0; k < P * HH; k++) if (lack[k] > 0) { printf("FAIL switched %d times: dot %d lacks %d pushes\n", times, k, lack[k]); return -1; }
        dark = panel_dark = !dark;
    }
    dark = panel_dark = !dark;
    if (bad || idle) puts("FAIL switched: wrong ways, or for nothing");
    return bad || idle;
}
/* Two small pictures that move by turns: the page around them does not wait for ever. A film (panel_hold) is never disturbed. */
static int by_turns(int film) {
    fresh();
    for (int k = 0; k < P * HH; k++) if (k % P < WW && k % 3) glass[k] ^= 255;
    send(0, 0, WW, HH, 1), panel_sent(0, 0, WW, HH, 1, 0, 0);
    double done = 0;
    for (double at = 100; at < 9000 && !done; at += 100) {
        int x = (int)(at / 100) % 2 ? 0 : 40;
        for (int j = 0; j < 8; j++) for (int i = x; i < x + 8; i++) glass[j * P + i] ^= 255;
        send(x, 0, 8, 8, 1), panel_sent(x, 0, 8, 8, 1, 0, at);
        if (film) panel_hold(at);
        if (panel_due(at) <= 0) panel_finish(send), done = at;
    }
    if (film ? done != 0 : done < 3500 || done > 4500) { printf("FAIL by turns%s: finished at %.0f\n", film ? ", a film" : "", done); return -1; }
    for (int k = 0; k < P * HH && !film; k++) if (lack[k] > 0) { printf("FAIL by turns: dot %d lacks %d\n", k, lack[k]); return -1; }
    return 0;
}
int main(void) {
    struct { const char *s; int told, a2, gc; } t[] = {{"32\n",26,145,469},{"28",26,145,469},{"26",24,145,469},{"25",23,168,563},{"23",21,168,563},{"20",18,204,670},{"10",8,357,1224},{"2",0,440,1566},{"0",0,440,1566},{"-5",0,440,1566},{"60",0x1000,204,670},{"junk",0x1000,204,670},{0,0x1000,204,670}};
    for (unsigned i = 0; i < sizeof t / sizeof *t; i++) {
        now = t[i].s; int v = 0; opened = 0;
        for (int k = 0; k < 51; k++) v = panel_temp();
        if (v != t[i].told || panel_ms(1) != t[i].a2 || panel_ms(0) != t[i].gc || opened != 1) { printf("FAIL %s: %d %d %d opened %d\n", now ? now : "(none)", v, panel_ms(1), panel_ms(0), opened); return 1; }
    }
    static const char *warm[] = {"32", "25", "21", "18", "15", "12", "10", "7", "1", "-3"};
    for (dark = 0; dark < 2; dark++) for (unsigned i = 0; i < sizeof warm / sizeof *warm; i++) { int n = steps(warm[i], 1); if (n < 100) { printf("FAIL %s degrees: finished %d times\n", warm[i], n); return 1; } }
    dark = 0;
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
    for (dark = 0; dark < 2; dark++) if (holes() || plays() || switched() || by_turns(0) || by_turns(1)) return 1;
    dark = panel_dark = 0;
    puts("panel: 13 temperatures, 4000 steps at each of 10, light and dark, 400 pages with boxes that are left alone, 0 failed"); return 0;
}
