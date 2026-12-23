/* glass_bench: how much of the Kindle's processor glass needs for a whole screen. It draws nothing and opens no display: the
 * frame buffer is ordinary memory. Build it for the Kindle and run it there in /tmp:
 *   zig cc -target arm-linux-musleabihf -mcpu=cortex_a9 -O2 -static -I. glass.c glass_rules.c glass_send.c \
 *       glass_dots.c glass_jobs.c glass_film.c glass_bench.c -o glass-bench */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "glass.h"
static glass g;
static uint8_t page[GLASS_H + 200][GLASS_W], fb[GLASS_H][1088];
static double ahead;
static double cpu(void) {
    struct timespec t;
    clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &t);
    return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}

static void row(void *me, int x, int y, int w, const uint8_t *c) {
    (void)me;
    memcpy(fb[y] + x, c, w);
}

static unsigned send(void *me, box b, int mode, int full, int told) {
    static unsigned m;
    (void)me;
    (void)b;
    (void)mode;
    (void)full;
    (void)told;
    return ++m;
}

static void nothing(void *me, unsigned m) {
    (void)me;
    (void)m;
}

static double now(void *me) {
    (void)me;
    return ahead;
}

static void letters(int soft) {
    unsigned s = 5;
    memset(page, 255, sizeof page);
    for (int l = 0; l + 40 < GLASS_H + 200; l += 40)
        for (int x = 60; x < GLASS_W - 60; x += 18) {
            s = s * 1103515245 + 12345;
            for (int y = l + 8; y < l + 32; y++)
                if (s >> (16 + (y - l) / 4) & 1) {
                    memset(page[y] + x + 2, 0, 9);
                    if (soft) {
                        page[y][x + 1] = 85;
                        page[y][x + 11] = 170;
                    }
                }
        }
}

int main(void) {
    glass_out o = {0, row, send, nothing, now, nothing};
    const box all = {0, 0, GLASS_W, GLASS_H};
    for (int dark = 0; dark < 2; dark++) {
        double t, sum = 0, most = 0;
        int n = 40;
        glass_open(&g, &o, 16);
        glass_warm(&g, 30);
        glass_dark(&g, dark);
        letters(1);
        if (dark)
            for (int y = 0; y < GLASS_H + 200; y++)
                for (int x = 0; x < GLASS_W; x++) page[y][x] ^= 255;
        glass_show(&g, page[0], GLASS_W, all, LOOK_TEXT, 0);
        for (int i = 0; i < 20 && glass_next(&g) < 1e17; i++) {
            ahead = glass_next(&g) + 500;
            glass_turn(&g);
        }
        printf("%s page\n", dark ? "dark" : "light");
        t = cpu();
        glass_show(&g, page[3], GLASS_W, all, LOOK_TEXT, 1);
        printf("  a movement begins              %5.1f ms\n", cpu() - t);
        for (int i = 0; i < n; i++) {
            ahead += 143;
            t = cpu();
            if (glass_next(&g) <= now(0)) glass_turn(&g);
            glass_show(&g, page[6 + i * 3 % 190], GLASS_W, all, LOOK_TEXT, 1);
            t = cpu() - t;
            sum += t;
            if (t > most) most = t;
        }
        printf("  each picture while it moves    %5.1f ms (longest %.1f)\n", sum / n, most);
        t = cpu();
        glass_show(&g, page[6 + 39 * 3], GLASS_W, all, LOOK_TEXT, 1);
        printf("  the same picture again         %5.1f ms\n", cpu() - t);
        sum = most = 0;
        for (int i = 0; i < 20 && glass_next(&g) < 1e17; i++) {
            ahead = glass_next(&g) + 500;
            t = cpu();
            glass_turn(&g);
            t = cpu() - t;
            sum += t;
            if (t > most) most = t;
        }
        printf("  it comes to rest, all rounds   %5.1f ms (longest %.1f)\n", sum, most);
        t = cpu();
        glass_show(&g, page[20], GLASS_W, all, LOOK_TEXT, 0);
        printf("  another page of text           %5.1f ms\n", cpu() - t);
        for (int i = 0; i < 20 && glass_next(&g) < 1e17; i++) ahead = glass_next(&g) + 500, glass_turn(&g);
        t = cpu();
        glass_show(&g, page[20], GLASS_W, all, LOOK_TEXT, 0);
        printf("  the same page again            %5.1f ms\n", cpu() - t);
    }
    for (int y = 0; y < GLASS_H; y++)
        for (int x = 0; x < GLASS_W; x++) page[y][x] = (x + y) / 9 + rand() % 9;
    ahead += 3000;
    double t = cpu();
    glass_show(&g, page[0], GLASS_W, all, LOOK_PICTURE, 0);
    printf("a picture on the whole screen    %5.1f ms\n", cpu() - t);
    return 0;
}
