/* bench.c: how long the computing takes. For the Kindle, in /tmp: it opens no screen and no finger, it only prints.   bench FOLDER_WITH_THE_FONTS */
#include "terminal.h"
#include "vt.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static void quiet(const char *b, size_t n, void *me) { (void)b, (void)n, (void)me; }
int main(int argc, char **argv) {
    static ink_app a;
    enum { ROWS_ALL = 38 };
    static terminal t = {.a = &a, .rows = ROWS_ALL, .cols = 80, .id = 1, .many = 1};
    static uint8_t dots[WIRE_PAGE];
    static vt_shell vt;
    enum { MB = 1 << 20 };
    char *b = malloc(MB);
    if (argc < 2 || kit_open(argv[1])) return 1;
    a.me = &t, t.share = calloc(1, sizeof *t.share), t.share->many = 1, t.share->s[0].id = 1;
    if (!vt_open(&vt, &t.share->s[0], ROWS_ALL, 80, quiet, 0)) return 1;
    for (int i = 0; i < MB; i++) b[i] = i % 72 == 71 ? '\n' : (char)(33 + i * 7 % 94);
    double from = now();
    vt_feed(&vt, b, MB), printf("1 MB of text understood: %.0f ms\n", now() - from);
    for (int i = 0; i < 38 * 80; i++) b[i] = (char)(33 + i * 7 % 94);
    vt_feed(&vt, "\033[H\033[2J", 7);
    from = now(), vt_feed(&vt, b, 38 * 80), printf("a full screen understood: %.1f ms\n", now() - from);
    from = now(), vt_publish(&vt), printf("and handed over: %.1f ms\n", now() - from);
    t.hist = t.base = t.share->s[0].hist;
    for (int r = 0; r < ROWS_ALL; r++) memcpy(t.line[r], t.share->s[0].line[(t.hist + r) % LINES], sizeof t.line[r]);
    paper p = {dots, WIRE_W, ROWS_ALL * LINE_H, WIRE_STRIDE, {0, 0, WIRE_W, ROWS_ALL * LINE_H}};
    for (int i = 0; i < 3; i++) from = now(), terminal_strip(&a, &p, 0, p.h), printf("%d letters drawn: %.1f ms%s\n", 38 * 80, now() - from, i ? "" : " (each made for the first time)");
    p.h = p.clip.h = LINE_H, from = now(), terminal_strip(&a, &p, 0, LINE_H), printf("one line drawn: %.2f ms\n", now() - from);
    return 0;
}
