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

static int same_tally(const tally *a, const tally *b) {
    int same = a->turned == b->turned && a->more == b->more && a->pale == b->pale && a->greys == b->greys && !memcmp(a->n, b->n, sizeof a->n);
    for (int p = 0; p < GLASS_PASSES; p++) same &= same_span(a->at[p], b->at[p]);
    return same;
}

static glass g;
static uint8_t want[MOST], state[MOST];
/* A row of dots as it can really be: some right, some not, and only states that this kind of page has. */
static void new_row(int n, int with_unknown) {
    static const uint8_t loose[] = {PALE_BLACK, PALE_WHITE, HALF_BLACK, HALF_WHITE, TOLD_BLACK, TOLD_WHITE, LAST_BLACK, LAST_WHITE, FAST_BLACK, FAST_WHITE};
    const int right = rnd(5), text = rnd(2), odd = rnd(3);
    for (int i = 0; i < n; i++) {
        want[i] = text ? rnd(4) * 10 : rnd(16) * 2;
        state[i] = rnd(2) ? rnd(4) * 10 : rnd(16) * 2;
        if (odd && !rnd(3)) state[i] = loose[rnd(g.own ? 10 : 8)];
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
        tally one = {{0}, 0, 0, 0, 0, {{0, 0}}}, two = one;
        const int take = rnd(NONE + 1), counts = take == NONE || rnd(2);
        memcpy(a, state, n);
        memcpy(b, state, n);
        walk_plain(&t, want, a, 0, n, seen & UNFINISHED, take, counts, &one);
        walk_neon(&t, want, b, 0, n, (seen & UNFINISHED) || !rnd(4), take, counts, &two);
        ok(same_tally(&one, &two), "walk: what it counts", n);
        ok(!memcmp(a, b, n), "walk: what it takes on", n);

        uint8_t text[MOST];
        for (int i = 0; i < n; i++) text[i] = rnd(3) ? want[i] / 8 * 10 : state[i] & 1 ? 30 : state[i] / 8 * 10, a[i] = b[i] = state[i] & 1 ? text[i] : state[i];
        one = two = (tally){{0}, 0, 0, 0, 0, {{0, 0}}};
        renew_plain(text, a, 0, n, &one);
        renew_neon(text, b, 0, n, &two);
        ok(same_tally(&one, &two) && !memcmp(a, b, n) && !memcmp(a, text, n), "renew", n);

        memcpy(a, state, n);
        memcpy(b, state, n);
        fast_plain(&g, want, a, codes_a, 0, n, &in_a);
        fast_neon(&g, want, b, codes_b, 0, n, &in_b);
        ok(same_span(in_a, in_b) && !memcmp(a, b, n) && !memcmp(codes_a, codes_b, n), "fast", n);
    }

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
