/* glass_dots_test: does each NEON loop of glass_dots.c do what its plain twin says? Both run on the same random dots, for
 * every reason, every pass, light and dark pages, and rows of every length. It takes the file in, to reach the loops. */
#include <stdio.h>
#include <string.h>
#include "glass_dots.c"

#ifndef NEON
int main(void) {
    printf("0 checks, 0 failed (no NEON here)\n");
    return 0;
}
#else
enum { MOST = 100 };
static int checks, failed;
static void ok(int good, const char *what, int n) {
    checks++;
    if (!good && failed++ < 12) printf("FAIL %s, %d dots\n", what, n);
}
static unsigned seed = 1;
static int rnd(int n) {
    seed ^= seed << 13;
    seed ^= seed >> 17;
    seed ^= seed << 5;
    return seed % n;
}
static double now(void *me) {
    (void)me;
    return 0;
}
static int same_span(span a, span b) { return a.to == b.to && (!a.to || a.from == b.from); }

static glass g;
static uint8_t want[MOST], state[MOST];
/* A row of dots as it can really be: some right, some not, and only states that this kind of page has. */
static void new_row(int n, int with_unknown) {
    static const uint8_t light_page[] = {PALE_BLACK, PALE_WHITE, HALF_BLACK, HALF_WHITE};
    static const uint8_t dark_page[] = {FAST_BLACK, FAST_WHITE};
    const int right = rnd(5), text = rnd(2), odd = rnd(3);
    for (int i = 0; i < n; i++) {
        want[i] = text ? rnd(4) * 10 : rnd(16) * 2;
        state[i] = rnd(2) ? rnd(4) * 10 : rnd(16) * 2;
        if (odd && !rnd(3)) state[i] = g.own ? dark_page[rnd(2)] : light_page[rnd(4)];
        if (with_unknown && !rnd(4)) state[i] = UNKNOWN;
        if (rnd(4) < right) state[i] = want[i];
    }
}
static void test_rows(int n, int why) {
    uint8_t a[MOST], b[MOST], codes_a[MOST] = {0}, codes_b[MOST] = {0};
    span in_a = {0, 0}, in_b = {0, 0};
    ways t = ways_for(&g, (box){0, 0, 1, 1}, why);
    new_row(n, !t.simple);

    int seen = glance_plain(want, state, 0, n);
    ok(seen == glance_neon(want, state, 0, n), "glance", n);
    if (n <= GLASS_CELL_W) {
        tally one = {{0}, 0, 0, {{0, 0}}}, two = one;
        count_plain(&t, want, state, 0, n, seen & UNFINISHED, &one);
        count_neon(&t, want, state, 0, n, seen & UNFINISHED, &two);
        int same = one.turned == two.turned && one.more == two.more && !memcmp(one.n, two.n, sizeof one.n);
        for (int p = 0; p < GLASS_PASSES; p++) same &= same_span(one.at[p], two.at[p]);
        ok(same, "count", n);

        memcpy(a, state, n);
        memcpy(b, state, n);
        fast_plain(&g, want, a, codes_a, 0, n, &in_a);
        fast_neon(&g, want, b, codes_b, 0, n, &in_b);
        ok(same_span(in_a, in_b) && !memcmp(a, b, n) && !memcmp(codes_a, codes_b, n), "fast", n);
    }

    const int pass = rnd(GLASS_PASSES), x = rnd(200);
    uint8_t greys_a[20] = {0}, greys_b[20] = {0};
    in_a = in_b = (span){0, 0};
    memcpy(a, state, n);
    memcpy(b, state, n);
    advance_plain(&t, want, a, x, 0, n, pass, greys_a, &in_a);
    advance_neon(&t, want, b, x, 0, n, pass, greys_b, &in_b);
    ok(same_span(in_a, in_b) && !memcmp(a, b, n), "advance", n);
    int missing = 0;                /* NEON may note a cell too many, never one too few */
    for (int c = 0; c < 20; c++) missing |= greys_a[c] & ~greys_b[c];
    ok(!missing, "advance: the cells with greys", n);

    uint8_t detour[32];
    for (int s = 0; s < 32; s++) detour[s] = rnd(256);
    in_a = in_b = (span){0, 0};
    detour_plain(&t, want, state, codes_a, 0, n, pass, g.shine, detour, &in_a);
    detour_neon(&t, want, state, codes_b, 0, n, pass, g.shine, detour, &in_b);
    ok(same_span(in_a, in_b) && !memcmp(codes_a, codes_b, n), "detour", n);

    codes_plain(codes_a, state, 0, n, g.shine);
    codes_neon(codes_b, state, 0, n, g.shine);
    ok(!memcmp(codes_a, codes_b, n), "codes", n);

    uint8_t bytes[MOST], one[16], two[16];
    const uint8_t *odd = rnd(2) ? one : two;
    for (int i = 0; i < n; i++) bytes[i] = rnd(256);
    for (int i = 0; i < 16; i++) one[i] = rnd(256), two[i] = rnd(256);
    shades_plain(a, bytes, 0, n, one, odd);
    shades_neon(b, bytes, 0, n, one, odd);
    ok(!memcmp(a, b, n), "shades", n);
}
int main(void) {
    static const int told[] = {0, 10, 18, 26};
    g.out.now = now;
    g.told = -1;
    for (int k = 0; k < 8; k++) {
        g.dark = k >= 4;
        g.pushes = g.dark ? 10 + k % 4 * 2 : 0;
        g.warm = g.dark ? 24 + k % 4 % 3 : told[k];
        glass_set_rules(&g);
        for (int i = 0; i < 8000; i++) test_rows(1 + rnd(MOST), i % 3);
    }
    printf("%d checks, %d failed\n", checks, failed);
    return failed > 0;
}
#endif
