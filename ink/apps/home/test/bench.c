/* bench.c: how long Home needs, for the Kindle: only computes and prints, touches no screen.   bench house.bin */
#include "../words.h"
#include <stdio.h>
#include <string.h>
#include <time.h>
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static uint8_t page[1088 * HOUSE_H], *volatile to = page; /* volatile: or the compiler leaves the copying out */
static void copy(const house *h, box b) { /* as home.c paints */
    for (int y = b.y; y < b.y + b.h; y++) memset(to + y * 1088 + b.x, 255, (size_t)b.w);
    for (int y = b.y; y < b.y + b.h; y++) memcpy(to + y * 1088 + b.x, h->out + y * HOUSE_W + b.x, (size_t)b.w);
}
int main(int argc, char **argv) {
    static house h;
    const box all = {0, 0, HOUSE_W, HOUSE_H};
    double t = now(), sum = 0, worst = 0;
    int n = 0, over = 0;
    if (argc < 2 || house_open(&h, argv[1])) { puts("no house.bin"); return 1; }
    printf("open %.1f ms\n", now() - t);
    for (int i = 0; i < 6; i++) {
        double a = now();
        house_time(&h, 10, i * 9), house_draw(&h, HOUSE_RESTS);
        double b = now();
        words_date(h.page, "Wednesday 30 September", 0), words_bar(h.page, &(bar_facts){72, 0, 3, 1});
        double c = now();
        box q = house_out(&h, all, 1);
        double d = now();
        copy(&h, all);
        double e = now();
        printf("whole page %.1f ms: house %.1f, date and bar %.1f, out %.1f (%d x %d changed), copy %.1f\n", e - a, b - a, c - b, d - c, q.w, q.h, e - d);
    }
    for (int waking = 0; waking < 2; waking++) for (house_draw(&h, waking ? HOUSE_PIECES : HOUSE_RESTS), house_come(&h, waking); h.until; n++) {
        box b[24], u = {0, 0, 0, 0};
        t = now();
        for (int i = 0, m = house_step(&h, b); i < m; i++) u = box_join(u, house_out(&h, b[i], 1));
        copy(&h, u), t = now() - t, sum += t, over += t > 5;
        if (t > worst) worst = t;
    }
    printf("%d pictures of movement: %.1f ms in the mean, %.1f at worst, %d over 5 ms\n", n, sum / n, worst, over);
    static more m = {7, 4, {0, 1, 2, 3, 4, 5, 6}};
    t = now(), more_draw(h.page, &m, 1);
    double d = now();
    house_out(&h, all, 0), copy(&h, all), printf("more %.1f ms, of it drawing %.1f\n", now() - t, d - t);
    return 0;
}
