/* The new C of films and moving things over many sizes, in buffers of exactly the right size: built with -fsanitize=address,undefined. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../dots.h"

static int checks, bad;
static void ok(int good, const char *what, int a, int b, int c) { checks++; if (!good && ++bad < 9) printf("FAILED: %s: %d %d %d\n", what, a, b, c); }
static int upto(int n) { return n > 0 ? rand() % (n + 1) : 0; }

int main(void) {
    for (int round = 0; round < 600; round++) {
        srand((unsigned)round);
        const int w = 1 + upto(round % 3 ? 90 : 400), h = 1 + upto(90), a = 1 + upto(120), b = 1 + upto(120), turned = round & 1, cell = 1 + upto(40);
        uint8_t *p = malloc((size_t)(w * h * 3)), *q = malloc((size_t)(w * h * 3)), *g = malloc((size_t)(a * b)), *same = malloc((size_t)(w * h));
        for (int i = 0; i < w * h * 3; i++) p[i] = (uint8_t)rand();
        /* any piece, also one that reaches beyond the picture */
        const double x = upto(w) - 2.5, y = upto(h) - 1.25, at[4] = {x, y, x + .3 + upto(w), y + .3 + upto(h)}, all[4] = {0, 0, w, h};
        colours_piece(p, w, h, at, a, b, turned, g);
        int least = 255, most = 0; for (int i = 0; i < a * b; i++) { if (g[i] < least) least = g[i]; if (g[i] > most) most = g[i]; }
        ok(least <= most, "greys", least, most, round);
        /* all of it, as large as it is: each dot is the grey of its own colour. Turned: the top is the right edge */
        colours_piece(p, w, h, all, turned ? h : w, turned ? w : h, turned, same);
        int off = 0;
        for (int j = 0; j < h; j++) for (int i = 0; i < w; i++) {
            const uint8_t *c = p + (j * w + i) * 3; const int grey = (c[0] * 77 + c[1] * 150 + c[2] * 29) / 256, got = turned ? same[i * h + h - 1 - j] : same[j * w + i];
            if (abs(grey - got) > 1) off++;
        }
        ok(!off, "the same size, the same greys", w, h, off);
        /* one dot is different: its square, and no other; not at all where it does not count */
        const int across = (w + cell - 1) / cell, down = (h + cell - 1) / cell, i = upto(w - 1), j = upto(h - 1); uint8_t *out = malloc((size_t)(across * down)); const double none[4] = {0}, there[4] = {i - 3, j - 2, i, j};
        memcpy(q, p, (size_t)(w * h * 3)); q[(j * w + i) * 3 + rand() % 3] ^= 0x80;
        colours_differ(p, q, w, h, cell, none, out); int many = 0; for (int n = 0; n < across * down; n++) many += out[n];
        ok(many == 1 && out[j / cell * across + i / cell], "one dot, one square", i, j, many);
        colours_differ(p, q, w, h, cell, there, out); many = 0; for (int n = 0; n < across * down; n++) many += out[n];
        ok(!many, "what touches the box does not count", i, j, many);
        free(p); free(q); free(g); free(same); free(out);
    }
    printf("%d checks, %d failed\n", checks, bad); return bad != 0;
}
