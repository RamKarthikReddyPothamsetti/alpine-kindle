/* How long one report costs, on the Kindle: computes and prints, touches nothing. */
#define _GNU_SOURCE
#include "../touch.h"
#include <stdio.h>
#include <time.h>
static double ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
int main(void) {
    static touch t;
    touch_rules r = touch_usual();
    gesture g[8];
    double at = 0, start = ms();
    int n = 0, came = 0;
    touch_open(&t, &r);
    for (int k = 0; k < 5000; k++, at += 500) {
        for (int i = 0; i < 40; i++, at += 22.5) came += touch_feed(&t, (touch_raw){at, 0, 1, 500, 1000 - i * 15}, g), came += touch_time(&t, at + 1, g), n++;
        came += touch_feed(&t, (touch_raw){at, 0, 0, 0, 0}, g), n++;
    }
    printf("%d reports, %d gestures, %.2f microseconds each\n", n, came, (ms() - start) * 1000 / n);
    return 0;
}
