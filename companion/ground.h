/* ground.h: a drawing on black (slides, 3Blue1Brown, a black board) becomes one on white, and white paper in the same picture stays white (his, 21 Dec 2026: "half of the image
 * is black and half of it is white"). Each picture is judged by itself, so a cut from a black to a white scene is right at once. Used by film.c (films) and fast.c (the page).
 *   Two grounds are looked for: flat light paper and one flat dark shade. All that is drawn belongs to the ground that is nearest to it.
 *   What stands on the dark one is turned round; the paper stays as it is and gets a thin line around it. A photo has its greys spread, so it stays. */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
enum { GB = 4 };                       /* px in a block */
typedef struct { int w, h, bw, bh, on, white, must; /* white: % of it that is paper; must: 1 + the shade of its dark ground, when that is known already (a film that stands as it played): then nothing is looked for */ uint8_t *light, *t, *paper, *was, *px; int *q; } ground_t; /* was: the paper of the picture before; on: that one was turned */
static void ground_free(ground_t *g) { free(g->light), free(g->t), free(g->paper), free(g->was), free(g->px), free(g->q), memset(g, 0, sizeof *g); }
static int ground_size(ground_t *g, int w, int h) {
    if (g->w == w && g->h == h) return 0;
    int must = g->must; ground_free(g); g->must = must; int bw = (w + GB - 1) / GB, bh = (h + GB - 1) / GB; size_t n = (size_t)bw * bh;
    g->light = malloc(n), g->t = malloc(n), g->paper = malloc(n), g->was = calloc(n, 1), g->px = malloc((size_t)w * h), g->q = malloc(n * sizeof *g->q);
    if (!g->light || !g->t || !g->paper || !g->was || !g->px || !g->q) { ground_free(g); return -1; }
    g->w = w, g->h = h, g->bw = bw, g->bh = bh; return 0;
}
/* In one block: 1 when all of it is flat paper, 2 when all of it is as dark as the ground, else 0. */
static int ground_block(const uint8_t *a, int w, int h, int pitch, int x, int y, int dark) {
    int lo = 255, hi = 0;
    for (int j = y * GB; j < (y + 1) * GB && j < h; j++) for (int i = x * GB; i < (x + 1) * GB && i < w; i++) { int v = a[j * pitch + i]; if (v < lo) lo = v; if (v > hi) hi = v; }
    return lo >= 200 && hi - lo <= 24 ? 1 : dark >= 0 && hi <= dark + 24 ? 2 : 0;
}
/* Out of the blocks of one kind: those whose neighbours are all of it (no strokes of letters), in parts of at least `few` of 1000 (known: that was paper before). */
static long ground_parts(ground_t *g, int kind, int few, int known) {
    int bw = g->bw, bh = g->bh, nb = bw * bh; long all = 0;
    for (int y = 0; y < bh; y++) for (int x = 0; x < bw; x++) {
        int in = 1;
        for (int j = y - 1; in && j <= y + 1; j++) for (int i = x - 1; i <= x + 1; i++) if (j >= 0 && j < bh && i >= 0 && i < bw && g->light[j * bw + i] != kind) { in = 0; break; }
        g->t[y * bw + x] = (uint8_t)in;
    }
    for (int s = 0; s < nb; s++) if (g->t[s]) {
        int n = 0, old = 0; g->q[n++] = s, g->t[s] = 0;
        for (int k = 0; k < n; k++) { int p = g->q[k], x = p % bw; old += g->was[p] == kind;
            if (x && g->t[p - 1]) g->t[p - 1] = 0, g->q[n++] = p - 1;
            if (x < bw - 1 && g->t[p + 1]) g->t[p + 1] = 0, g->q[n++] = p + 1;
            if (p >= bw && g->t[p - bw]) g->t[p - bw] = 0, g->q[n++] = p - bw;
            if (p < nb - bw && g->t[p + bw]) g->t[p + bw] = 0, g->q[n++] = p + bw; }
        if ((long)n * 1000 >= (long)nb * (old * 2 > n ? known : few)) { all += n; for (int k = 0; k < n; k++) g->paper[g->q[k]] = (uint8_t)kind; }
    }
    return all;
}
/* a: w x h greys, a row every `pitch` bytes. Returns the shade that the ground has now (nearly white), or -1: nothing was changed. */
static int ground_light(ground_t *g, uint8_t *a, int w, int h, int pitch) {
    if (w < 32 || h < 32 || ground_size(g, w, h)) return -1;
    int bw = g->bw, bh = g->bh, nb = bw * bh, at = 0; long n[256] = {0}, best = 0;
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) n[a[y * pitch + x]]++;
    for (int i = 0; i <= 70; i++) { long s = 0; for (int j = i - 6 < 0 ? 0 : i - 6; j <= i + 6; j++) s += n[j]; if (s > best || (s == best && n[i] > n[at])) best = s, at = i; }
    for (int j = at < 6 ? 0 : at - 6, m = at, e = at + 6; j <= e; j++) { if (n[j] > n[m]) m = j; if (j == e) at = m; }   /* the shade itself */
    if (g->must) at = g->must - 1;
    if (!g->must && best * 1000 > (long)w * h * 996) {                          /* nothing but black: it says nothing, so it is shown as the picture before it was */
        if (g->on) for (int y = 0; y < h; y++) memset(a + y * pitch, 255 - at, w);
        return g->on ? 255 - at : -1;
    }
    long flat = 0; for (int i = at < 2 ? 0 : at - 2; i <= at + 2; i++) flat += n[i];
    /* Drawn black is one shade; black that was filmed is many. */
    if (!g->must && (best * 100 < (long)w * h * 6 || flat * 100 < best * (g->on ? 55 : 70))) { g->on = 0, memset(g->was, 0, nb); return -1; }
    for (int y = 0; y < bh; y++) for (int x = 0; x < bw; x++) g->light[y * bw + x] = (uint8_t)ground_block(a, w, h, pitch, x, y, at);
    memset(g->paper, 0, nb);
    long black = ground_parts(g, 2, 10, 6); ground_parts(g, 1, 30, 18);
    memcpy(g->was, g->paper, nb);
    for (int y = 0; y < bh; y++) for (int x = 0; x < bw; x++) {      /* how light each block is */
        int sum = 0, c = 0; for (int j = y * GB; j < (y + 1) * GB && j < h; j++) for (int i = x * GB; i < (x + 1) * GB && i < w; i++) sum += a[j * pitch + i], c++;
        g->t[y * bw + x] = (uint8_t)(sum / c);
    }
    /* Everything else belongs to the ground that is nearest to it: first along what looks like it (writing on paper is light on the whole), then anyhow. */
    int m = 0;
    for (int p = 0; p < nb; p++) if (g->paper[p]) g->q[m++] = p;
    for (int any = 0; any < 2; any++) {
        for (int k = 0; k < m; k++) { int p = g->q[k], x = p % bw, z = g->paper[p], to[4] = {x ? p - 1 : -1, x < bw - 1 ? p + 1 : -1, p - bw, p < nb - bw ? p + bw : -1};
            for (int i = 0; i < 4; i++) if (to[i] >= 0 && !g->paper[to[i]] && (any || (g->t[to[i]] >= 128) == (z == 1))) g->paper[to[i]] = (uint8_t)z, g->q[m++] = to[i]; }
    }
    long rest = 0; for (int p = 0; p < nb; p++) g->paper[p] = g->paper[p] == 1, rest += !g->paper[p];
    g->white = (int)((nb - rest) * 100 / nb);
    g->on = g->must || (black && black * 100 >= rest * (g->on ? 28 : 36));        /* less: a photo with a dark corner */
    if (!g->on) return -1;
    /* Dot by dot: the edge blocks of the paper hold both. */
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
        int b = y / GB * bw + x / GB, v = a[y * pitch + x], in = g->paper[b];
        if (!in && v >= 150) in = (x >= GB && g->paper[b - 1]) || (x / GB < bw - 1 && g->paper[b + 1]) || (y >= GB && g->paper[b - bw]) || (y / GB < bh - 1 && g->paper[b + bw]);
        else if (in && v <= at + 60 && ((x >= GB && !g->paper[b - 1]) || (x / GB < bw - 1 && !g->paper[b + 1]) || (y >= GB && !g->paper[b - bw]) || (y / GB < bh - 1 && !g->paper[b + bw]))) in = 0;
        g->px[y * w + x] = (uint8_t)in;
    }
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
        uint8_t *p = a + y * pitch + x; const uint8_t *m = g->px + y * w + x;
        if (!*m) { int v = 255 - *p; *p = (uint8_t)(v > 255 - at ? 255 - at : v); }
        else if ((x > 1 && !m[-2]) || (x < w - 2 && !m[2]) || (y > 1 && !m[-2 * w]) || (y < h - 2 && !m[2 * w]) || (x && !m[-1]) || (x < w - 1 && !m[1])) *p = 0;
    }
    return 255 - at;
}
