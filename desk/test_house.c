/* house.h against the Mac's own pictures (house-kit.js DIR check): the resting page at five times, every picture of every movement, and: nothing is left behind after
 * any programme, broken off anywhere or not.   cc -O2 -I desk -o test_house desk/test_house.c -lm && ./test_house desk/out */
#include <stdio.h>
#include <stdlib.h>
#include "house.h"
static uint8_t want[HOUSE_W * HOUSE_H], rest[HOUSE_W * HOUSE_H];
static int checks, failed;
static void ok(int good, const char *what, int a, int b) { checks++; if (!good) failed++, printf("FAIL %s %d %d\n", what, a, b); }
static int same(const uint8_t *g) { int n = 0; for (int i = HOUSE_W * 40; i < HOUSE_W * HOUSE_H; i++) { int y = i / HOUSE_W; if (y >= HOUSE_DATE_TOP && y < HOUSE_DATE_TOP + HOUSE_DATE_ROWS) continue; n += (house_page[i] == 0) != g[i]; } return n; }
int main(int argc, char **argv) {
    char p[300]; house_box b[HOUSE_MOST];
    const char *dir = argc > 1 ? argv[1] : "desk/out";
    if (house_load(dir)) return 1;
    snprintf(p, sizeof p, "%s/check.raw", dir);
    FILE *f = fopen(p, "rb");
    if (!f) { printf("no %s\n", p); return 1; }
    static const int t[5][2] = {{21, 41}, {10, 25}, {13, 7}, {0, 58}, {23, 11}};
    for (int i = 0; i < 5; i++) { house_time(t[i][0], t[i][1]); house_draw(0, ""); if (fread(want, 1, sizeof want, f) != sizeof want) return 1; int d = same(want); ok(!d, "the page at rest, time no., dots", i, d); }
    house_time(9, 41), house_draw(0, "Monday 21 December"), memcpy(rest, house_page, sizeof rest);
    for (int w = 0; w < HS_ROOMS; w++) {
        house_begin(), house_plan(w, 0);
        for (int k = 0; house_moves(); k++) { static uint8_t before[sizeof house_page]; memcpy(before, house_page, sizeof before); int n = house_step(b); if (fread(want, 1, sizeof want, f) != sizeof want) return 1; int d = same(want); ok(!d, "movement, picture", w, k);
            for (int i = 0; i < n; i++) for (int y = b[i].y; y < b[i].y + b[i].h; y++) memset(before + y * HOUSE_W + b[i].x, 1, b[i].w); /* every changed dot lies in a reported box */
            int out = 0; for (int i = 0; i < HOUSE_W * HOUSE_H; i++) out += before[i] != 1 && before[i] != house_page[i]; ok(!out, "dots outside the boxes", w, k); }
        ok(!memcmp(rest, house_page, sizeof rest), "at rest again after movement", w, 0);
    }
    fclose(f);
    int longest = 0;
    for (int h = 0; h < 12; h++) for (int m = 0; m < 60; m += 7) for (int wake = 0; wake < 2; wake++) {
        house_time(h, m), house_draw(0, "Wednesday 30 September"), memcpy(rest, house_page, sizeof rest), house_home(wake);
        int k = 0;
        while (house_moves()) k++, house_step(b);
        if (k > longest) longest = k;
        ok(!memcmp(rest, house_page, sizeof rest), "at rest again after coming Home", h * 100 + m, wake);
        house_home(wake); for (int j = 0; j < (h * 7 + m) % 50; j++) house_step(b); house_draw(0, "Wednesday 30 September"), ok(!memcmp(rest, house_page, sizeof rest) && !house_moves(), "broken off, then drawn", h * 100 + m, wake);
    }
    ok(longest <= 60, "within ten seconds", longest, 60);
    for (int i = 0, last = -1; i < 400; i++) { int w = house_piece(rand()); ok(w != last && w >= 0 && w < HS_PIECES, "never the same twice", w, last), last = w; while (house_moves()) house_step(b); }
    house_falls(); while (house_moves()) house_step(b); house_draw(1, "Monday 21 December");
    if (argc > 2) { f = fopen(argv[2], "wb"); fprintf(f, "P5 %d %d 255\n", HOUSE_W, HOUSE_H), fwrite(house_page, 1, sizeof house_page, f), fclose(f); }
    printf("%d checks, %d failed; longest %d pictures\n", checks, failed, longest);
    return failed != 0;
}
