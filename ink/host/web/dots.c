/* A page is ground, things that stand on it, and photos.
 *  - An area is all that runs together without a step in colour (a colour gradient, too, is one area).
 *  - It is GROUND when words or a sign stand on it, when it is wide, when it is a strip of the ground of something large, or when it is the largest of all. Ground is white. Where two grounds meet there is a thin line.
 *  - What stands on the ground is black, or a pattern of dots, by how much it stands out from the ground nearest to it. Letters are always black.
 *  - A picture is a photo when much of what stands on its ground is neither one flat colour nor the edge of one. Photos keep their shades.
 * No size of the window and no place in it plays a part, so the same rows of a page give the same dots again. */
#include "dots.h"
#include "noise.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

enum { STEP = 3,          /* neighbours that differ by no more belong to one area */
       WIDE = 40, STRIP = 20, LARGE = 32000,  /* dots: an area that holds a square of this size is wide; or of half of it, when it has the ground of a box of so many dots */
       SAME = 16,         /* so near to the colour of a word, it belongs to it */
       BESIDE = 4,        /* dots: behind the soft edge of a letter */
       SEEN = 10,         /* a smaller distance from the ground is nothing */
       FAINT = 40, PALE = 110, DEEP = 160,  /* below: one dot in four, two in four, three in four; above: black */
       EDGE = 16,         /* two grounds that differ by more get a line between them */
       SOFT = 8,          /* dots: the soft edge of something flat ends within this */
       TILES = 10, LEAST = 300, FEW = 20, PIECES = 4,  /* a picture is looked at in TILES x TILES pieces, too: where fewer than FEW of 100 dots are exactly like their neighbours, that piece is photographed; and so many of those make a photo. LEAST: every second dot of every second row; smaller pieces say nothing */
       PHOTO = 20, SHARE = 3 };  /* of 100: in a photo at least so many of the calm dots drift (a sky that is too bright is flat there, too), and so many of all */

typedef struct { int32_t n, in, votes; uint8_t ground, of_large, doubt; } area;   /* in: so many of its n dots lie within lines of words; of_large: it is ground of a large box; doubt: where the window cuts it, it could be the other */
typedef struct { int w, h; const int *row; const uint8_t *px; int32_t *of, *near; uint8_t *photo, *d, *most;   /* photo: how many photos lie there */
    const uint8_t **edge;                                        /* two for every row: room for of_large */
    area *a; } sheet;

static int far_from(const uint8_t *a, const uint8_t *b) {
    int r = abs(a[0] - b[0]), g = abs(a[1] - b[1]), c = abs(a[2] - b[2]);
    r = r > g ? r : g;
    return r > c ? r : c;
}

static int shade(const uint8_t *q) { return (q[0] * 54 + q[1] * 183 + q[2] * 19) >> 8; }

/* How much darker or lighter a thing is than its ground. Colour alone counts for something, too: a yellow line on white is a line. */
static int stands_out(const uint8_t *q, const uint8_t *ground) {
    const int light = abs(shade(q) - shade(ground)), colour = far_from(q, ground) * 3 / 5;
    return light > colour ? light : colour;
}

static int32_t root(int32_t *up, int32_t i) {
    while (up[i] != i) i = up[i] = up[up[i]];
    return i;
}

/* Which dots of a row are nearly like the one before them (in memory, by back bytes). */
static void alike(const uint8_t *q, int back, int w, uint8_t *to) {
    for (int x = 0; x < w; x++) {
        const uint8_t *a = q + x * 3;
        to[x] = far_from(a, a - back) <= STEP;
    }
}

/* Every dot gets the number of its area. Row by row in runs: a run is dots side by side without a step; it joins the runs above it that it touches without one.
 * Of two that join, at least one has no step to any of its four neighbours. Else a pale letter would run into its ground along a flat curve, where its edge comes up slowly. */
static void areas(sheet *s) {
    const int w = s->w;
    int32_t *up = s->near, runs = 0;                       /* near is free until nearest() */
    uint8_t *left = s->most, *above = left + w + 1, *below = above + w, *calm = below + w, *before = calm + w;      /* and so is most */
    memset(above, 0, w), memset(before, 0, w);
    for (int y = 0; y < s->h; y++) {
        int32_t *of = s->of + (size_t)y * w, *top = of - w, joined = -1;
        const uint8_t *q = s->px + (size_t)y * w * 3;
        alike(q + 3, 3, w - 1, left + 1), left[0] = left[w] = 0;
        if (y < s->h - 1) alike(q + w * 3, w * 3, w, below); else memset(below, 1, w);
        for (int x = 0; x < w; x++) calm[x] = (left[x] || !x) && (left[x + 1] || x == w - 1) && (above[x] || !y) && below[x];
        for (int x = 0; x < w; x++) {
            if (!left[x] || !(calm[x] || calm[x - 1])) up[runs] = runs, runs++, joined = -1;
            const int32_t me = runs - 1;
            of[x] = me, s->a[me].n++;
            if (!above[x] || !(calm[x] || before[x])) continue;
            if (top[x] != joined) {
                int32_t p = root(up, joined = top[x]), q = root(up, me);
                if (p < q) up[q] = p; else up[p] = q;
            }
        }
        uint8_t *t = above; above = below, below = t, t = before, before = calm, calm = t;
    }
    for (int32_t r = 0; r < runs; r++) {
        const int32_t t = up[r] = root(up, r);
        if (t != r) s->a[t].n += s->a[r].n;
    }
    for (int i = 0; i < w * s->h; i++) s->of[i] = up[s->of[i]];
}

typedef struct { int x0, y0, x1, y1; picture *of; } part;
static part cut(const sheet *s, int x, int y, int w, int h) {
    part p = {x < 0 ? 0 : x, y < 0 ? 0 : y, x + w > s->w ? s->w : x + w, y + h > s->h ? s->h : y + h, 0};
    if (p.x1 < p.x0) p.x1 = p.x0;
    if (p.y1 < p.y0) p.y1 = p.y0;
    return p;
}

/* The ground of a line of words: the area that lies beside most of its letters, however the line is turned. When nothing there has the colour of the letters, the one that holds most of its box. -1: none does. */
static int32_t under(const sheet *s, const letters *l, part p) {
    static const int way[4][2] = {{-BESIDE, 0}, {BESIDE, 0}, {0, -BESIDE}, {0, BESIDE}};
    const uint8_t word[3] = {l->r, l->g, l->b};
    for (int any = 0; any < 2; any++) {
        int32_t best = -1;
        int all = 0, most = 0;
        for (int turn = 0; turn < 2; turn++)     /* count, then leave nothing behind */
            for (int y = p.y0; y < p.y1; y += 1 + any)
                for (int x = p.x0; x < p.x1; x += 1 + any) {
                    const int letter = far_from(s->px + ((size_t)y * s->w + x) * 3, word) <= SAME;
                    for (int k = 0; k < (any ? 1 : letter ? 4 : 0); k++) {
                        const int u = any ? x : x + way[k][0], v = any ? y : y + way[k][1];
                        if (u < 0 || v < 0 || u >= s->w || v >= s->h || (!any && far_from(s->px + ((size_t)v * s->w + u) * 3, word) <= SAME)) continue;
                        const int32_t of = s->of[v * s->w + u];
                        if (turn) s->a[of].votes = 0;
                        else if (all++, ++s->a[of].votes > most) most = s->a[of].votes, best = of;
                    }
                }
        if (all > 20 && most * 3 > all) return best;
    }
    return -1;
}

/* The ground of a sign: the area that has most of the dots just outside its box. -1: none has. */
static int32_t around(const sheet *s, part p) {
    int32_t best = -1;
    int all = 0, most = 0;
    for (int turn = 0; turn < 2; turn++)           /* the votes; then they are taken back */
        for (int k = 0; k < 2 * (p.x1 - p.x0 + p.y1 - p.y0); k++) {
            const int wide = p.x1 - p.x0, across = k < 2 * wide, i = across ? k : k - 2 * wide, x = across ? p.x0 + i / 2 : i & 1 ? p.x1 + 1 : p.x0 - 2, y = !across ? p.y0 + i / 2 : i & 1 ? p.y1 + 1 : p.y0 - 2;
            if (x < 0 || y < 0 || x >= s->w || y >= s->h || s->photo[y * s->w + x]) continue;
            area *a = s->a + s->of[y * s->w + x];
            if (turn) a->votes = 0;
            else if (all++, ++a->votes > most) most = a->votes, best = s->of[y * s->w + x];
        }
    return most * 2 > all ? best : -1;
}

/* What this column of a box shows from y0 to y1: the area that has most of it, or -1 when none has much. q: the colour of that area in every row; where something else lies there, the last one before it. */
static int32_t side(const sheet *s, int x, int y0, int y1, const uint8_t **q) {
    int32_t best = -1;
    int most = 0;
    if (x < 0 || x >= s->w) return -1;
    for (int turn = 0; turn < 2; turn++)           /* the votes; then they are taken back */
        for (int y = y0; y < y1; y += 4) {
            area *a = s->a + s->of[y * s->w + x];
            if (turn) a->votes = 0;
            else if (++a->votes > most) most = a->votes, best = s->of[y * s->w + x];
        }
    if (most * 4 * 3 <= y1 - y0) return -1;         /* not even a third of it: a bar can stand in front of much of it */
    const uint8_t *last = 0;
    for (int y = y0; y < y1; y++) {
        const int i = y * s->w + x;
        if (s->of[i] == best) { if (!last) for (int v = y0; v < y; v++) q[v] = s->px + i * 3; last = s->px + i * 3; }
        q[y] = last;
    }
    return best;
}

/* The areas that have the ground of a large box: that is what lies along its left and its right edge (between them the colour can drift from one to the other). How large the box is does not hang on where the window cuts it; how much
 * of a strip can be seen does. */
static void of_large(sheet *s, const box *b, int nb) {
    const uint8_t **q = s->edge, **r = q + s->h;
    for (int i = 0; i < nb; i++) {
        const part p = cut(s, b[i].x, b[i].y, b[i].w, b[i].h);
        if ((int64_t)b[i].w * b[i].h < LARGE || b[i].w < STRIP || b[i].h < STRIP || p.x1 <= p.x0 || p.y1 <= p.y0) continue;
        const int x0 = b[i].x + STRIP / 2, x1 = b[i].x + b[i].w - 1 - STRIP / 2;
        const int32_t left = side(s, x0, p.y0, p.y1, q), right = side(s, x1, p.y0, p.y1, r);
        if ((left < 0 || s->a[left].of_large) && (right < 0 || s->a[right].of_large)) continue;      /* the same ground as that of a box around it */
        for (int y = p.y0; y < p.y1; y += 4) {
            const uint8_t *l = left < 0 ? r[y] : q[y], *m = right < 0 ? q[y] : r[y];
            for (int x = p.x0; x < p.x1; x += 4) {
                const uint8_t *me = s->px + (y * s->w + x) * 3;
                const int t = x < x0 ? 0 : x > x1 ? x1 - x0 : x - x0, whole = x1 > x0 ? x1 - x0 : 1;
                const uint8_t between[3] = {l[0] + (m[0] - l[0]) * t / whole, l[1] + (m[1] - l[1]) * t / whole, l[2] + (m[2] - l[2]) * t / whole};
                if (far_from(me, l) <= STEP || far_from(me, m) <= STEP || far_from(me, between) <= STEP) s->a[s->of[y * s->w + x]].of_large = 1;
            }
        }
    }
}

static void grounds(sheet *s, const letters *l, int nl, const box *b, int nb) {
    const int w = s->w, h = s->h;
    of_large(s, b, nb);
    for (int i = 0; i < nl; i++) {
        const part p = cut(s, l[i].x, l[i].y, l[i].w, l[i].h);
        const int32_t g = l[i].signs == 2 ? around(s, p) : under(s, l + i, p);
        if (g >= 0) s->a[g].ground = 1;
        if (l[i].signs == 2) continue;
        for (int y = p.y0; y < p.y1; y++)
            for (int x = p.x0; x < p.x1; x++) {
                const int32_t k = s->of[y * w + x];
                if (k != g) s->a[k].in++;
            }
    }
    int32_t most = -1;
    /* wide: a square of WIDE dots (STRIP for a strip) ends in this row; down: how far up a column stays in the area. Every fourth row of the page is enough. */
    uint8_t *down = s->most;
    memset(down, 1, w);
    for (int y = 0; y < h; y++) {
        const int32_t *of = s->of + (size_t)y * w;
        if (y) for (int x = 0; x < w; x++) down[x] = of[x] == of[x - w] ? down[x] + (down[x] < 255) : 1;
        if (s->row[y] & 3) continue;
        for (int x = 0, wide = 0, half = 0; x < w; x++) {
            if (x && of[x] != of[x - 1]) wide = half = 0;
            wide = down[x] >= WIDE ? wide + 1 : 0, half = down[x] >= STRIP ? half + 1 : 0;
            if (half < STRIP || s->photo[(size_t)y * w + x]) continue;
            area *a = s->a + of[x];
            if ((wide >= WIDE || a->of_large) && a->in * 10 < a->n * 9) a->ground = 1;     /* else it is a letter, however big */
            if (most < 0 || a->n > s->a[most].n) most = of[x];
        }
    }
    if (most >= 0) s->a[most].ground = 1;
}

/* For every dot the nearest dot of a ground (two passes, good to a dot or so). */
static void nearest(sheet *s) {
    const int w = s->w, h = s->h, n = w * h;
    uint16_t *way = (uint16_t *)calloc(n, 2);
    if (!way) return;
    for (int i = 0; i < n; i++) s->near[i] = s->a[s->of[i]].ground && !s->photo[i] ? i : -1, way[i] = s->near[i] < 0 ? 60000 : 0;
#define FROM(j, c) if (way[j] + (c) < way[i]) way[i] = way[j] + (c), s->near[i] = s->near[j]
    for (int y = 0, i = 0; y < h; y++)
        for (int x = 0; x < w; x++, i++) if (way[i]) {
            if (x) FROM(i - 1, 5);
            if (y) { FROM(i - w, 5); if (x) FROM(i - w - 1, 7); if (x < w - 1) FROM(i - w + 1, 7); }
        }
    for (int y = h - 1, i = n - 1; y >= 0; y--)
        for (int x = w - 1; x >= 0; x--, i--) if (way[i]) {
            if (x < w - 1) FROM(i + 1, 5);
            if (y < h - 1) { FROM(i + w, 5); if (x < w - 1) FROM(i + w + 1, 7); if (x) FROM(i + w - 1, 7); }
        }
#undef FROM
    free(way);
}

static int exactly(const uint8_t *q, int w) { return !memcmp(q, q - 3, 3) && !memcmp(q, q - w * 3, 3); }

/* Is something flat near this dot? */
static int by_flat(const sheet *s, part p, int x, int y) {
    static const int way[4][2] = {{-SOFT, 0}, {SOFT, 0}, {0, -SOFT}, {0, SOFT}};
    for (int k = 0; k < 4; k++) {
        const int u = x + way[k][0], v = y + way[k][1];
        if (u > p.x0 && u < p.x1 && v > p.y0 && v < p.y1 && exactly(s->px + ((size_t)v * s->w + u) * 3, s->w)) return 1;
    }
    return 0;
}

/* Is it a photo? Neighbours that are nearly alike are exactly alike in a drawing or a picture of text: it is painted. In a photo they drift. (In a drawing, too, along its soft edges,
 * but there something flat is near.) The picture's ground does not count (a photo may have a black one), nor what lies in other photos: only what this picture alone shows. */
static int is_photo(const sheet *s, part p, int counted) {
    const int w = s->w;
    const uint8_t *most = 0;
    int all = 0, calm = 0, drift = 0, votes = 0;
    int in[TILES][TILES] = {{0}}, same[TILES][TILES] = {{0}}, pieces = 0;     /* the same for each piece of the picture */
    for (int turn = 0; turn < 2; turn++)       /* the commonest colour is the ground, if any is common */
        for (int y = p.y0 + 1; y < p.y1; y += 2)
            for (int x = p.x0 + 1; x < p.x1; x += 2) {
                const size_t i = (size_t)y * w + x;
                const uint8_t *q = s->px + i * 3, *a = q - 3, *b = q - w * 3;
                if (s->photo[i] > counted) continue;
                const int exact = exactly(q, w);
                if (!turn) { if (exact) { if (!votes) most = q, votes = 1; else votes += far_from(q, most) <= STEP ? 1 : -1; } continue; }
                const int i1 = (y - p.y0) * TILES / (p.y1 - p.y0), i2 = (x - p.x0) * TILES / (p.x1 - p.x0);
                all++, in[i1][i2]++;
                if (exact) same[i1][i2]++;
                if (most && far_from(q, most) <= STEP) continue;
                if (exact) calm++;
                else if (far_from(q, a) <= STEP && far_from(q, b) <= STEP && !by_flat(s, p, x, y)) calm++, drift++;
            }
    /* Something photographed on an even ground is a photo, too. */
    for (int i = 0; i < TILES * TILES; i++) pieces += in[0][i] > LEAST && same[0][i] * 100 < in[0][i] * FEW;
    return pieces >= PIECES || (drift * 100 > all * SHARE && drift * 100 > calm * PHOTO);
}

/* A photo's shades as dots: each dot against its own threshold, which hangs on its place in the page, so that a photo never changes when the window moves. */
static void photo_dots(const sheet *s, part p, uint8_t *out) {
    static uint8_t curve[256];
    const int w = s->w;
    if (!curve[255]) for (int i = 255; i >= 0; i--) { const float v = i / 255.f; curve[i] = v < .04f ? 0 : v > .96f ? 255 : (uint8_t)(255 * powf(v, 1.25f)); }
    for (int y = p.y0; y < p.y1; y++) {
        const uint8_t *up = y > p.y0 ? s->px + (y - 1) * w * 3 : s->px + y * w * 3, *mid = s->px + y * w * 3, *down = y < p.y1 - 1 ? mid + w * 3 : mid, *t = NOISE[s->row[y] & 63];
        for (int x = p.x0; x < p.x1; x++) {
            const int l = shade(mid + x * 3), a = x > p.x0 ? x - 1 : x, b = x < p.x1 - 1 ? x + 1 : x;
            int v = l + (4 * l - shade(mid + a * 3) - shade(mid + b * 3) - shade(up + x * 3) - shade(down + x * 3)) / 2;     /* edges sharper: dots blur them */
            v = curve[v < 0 ? 0 : v > 255 ? 255 : v];
            out[y * w + x] = v <= t[x & 63];
        }
    }
}

/* How far a dot has gone from its ground to the colour of the words (0 to 1), and how far off that way it lies. */
static float to_word(const sheet *s, const letters *l, int k, float *off) {
    const int word[3] = {l->r, l->g, l->b};
    const uint8_t *q = s->px + k * 3, *g = s->px + s->near[k] * 3;
    float up = 0, all = 0, t;
    for (int c = 0; c < 3; c++) up += (float)(q[c] - g[c]) * (word[c] - g[c]), all += (float)(word[c] - g[c]) * (word[c] - g[c]);
    t = all > 0 ? up / all : 0, *off = 0;
    for (int c = 0; c < 3; c++) { const float o = fabsf(q[c] - (g[c] + t * (word[c] - g[c]))); if (o > *off) *off = o; }
    return t;
}

/* A dot of a coloured sign (emoji): a small drawing with a black outline and three shades inside. */
static int sign_dot(const sheet *s, int x, int y) {
    const int k = y * s->w + x, light = shade(s->px + k * 3);
    for (int v = y > 1 ? y - 2 : 0; v <= y + 2 && v < s->h; v += 2)
        for (int u = x > 1 ? x - 2 : 0; u <= x + 2 && u < s->w; u += 2) if (s->d[v * s->w + u] < SEEN) return s->d[k] * 2 >= s->most[k];
    return light < 80 ? 1 : light < 160 ? (x + s->row[y]) & 1 : 0;
}

/* A line of words: black, however pale. Something else that lies there (a flake of snow, the light rim of a word on a map) stays what it is. */
static void words(const sheet *s, const letters *l, uint8_t *out) {
    const part p = cut(s, l->x, l->y, l->w, l->h);
    float off;
    int all = 0, true_colour = 0;
    for (int y = p.y0; y < p.y1; y += 2) for (int x = p.x0; x < p.x1; x += 2) { const int k = y * s->w + x; all++; if (s->most[k] >= SEEN && !s->photo[k]) true_colour += to_word(s, l, k, &off) > .6f && off < 40; }
    const int known = true_colour * 100 > all;         /* else the page paints its words in another way than it says */
    for (int y = p.y0; y < p.y1; y++)
        for (int x = p.x0; x < p.x1; x++) {
            const int k = y * s->w + x;
            if (s->photo[k] || s->most[k] < SEEN) continue;
            const float t = known ? to_word(s, l, k, &off) : 0;
            if (known && off < 40 && t > .3f) out[k] = t > .45f;
            else if (l->signs) out[k] = sign_dot(s, x, y);
            else if (!known) out[k] = s->d[k] * 2 >= s->most[k];
        }
}

static void cover(sheet *s, part p, int more) {
    for (int y = p.y0; y < p.y1; y++) for (int x = p.x0; x < p.x1; x++) { uint8_t *k = s->photo + (size_t)y * s->w + x; if (more > 0 ? *k < 255 : *k > 0) *k += more; }
}

static int smaller(const void *a, const void *b) {
    const part *p = (const part *)a, *q = (const part *)b;
    return (p->x1 - p->x0) * (p->y1 - p->y0) - (q->x1 - q->x0) * (q->y1 - q->y0);
}

int dots_make(const uint8_t *px, int w, int h, const letters *l, int nl, picture *p, int np, const box *b, int nb, const int *row, int flags, uint8_t *out, uint8_t *wide) {
    const int n = w * h, dark = !!(flags & DOTS_DARK);
    sheet s = {.w = w, .h = h, .row = row, .px = px};
    s.of = (int32_t *)malloc(n * 4), s.near = (int32_t *)malloc(n * 4), s.a = (area *)calloc(n, sizeof *s.a), s.photo = (uint8_t *)calloc(n * 3 + w * 6, 1);      /* (areas() needs some rows, also where the piece is lower than that) */
    s.edge = (const uint8_t **)malloc(2 * h * sizeof *s.edge);
    part *by_size = (part *)malloc((np + 1) * sizeof *by_size);
    if (!s.of || !s.near || !s.a || !s.photo || !s.edge || !by_size) { free(s.of), free(s.near), free(s.a), free(s.photo), free(s.edge), free(by_size); return -1; }
    s.d = s.photo + n, s.most = s.d + n;
    areas(&s);
    /* The photos that are not known yet: the small pictures first, so that a layer over the whole page is not one because of a photo below it. Then each once more: is it one without the others? */
    int photos = 0, kept = 0;
    for (int i = 0; i < np; i++) by_size[i] = cut(&s, p[i].x, p[i].y, p[i].w, p[i].h), by_size[i].of = p + i;
    qsort(by_size, np, sizeof *by_size, smaller);
    for (int i = 0; i < np; i++) {
        picture *me = by_size[i].of;
        if (me->photo < 0 ? is_photo(&s, by_size[i], 0) : me->photo) cover(&s, by_size[photos++] = by_size[i], 1);
        else me->photo = 0;
    }
    for (int i = 0; i < photos; i++) {
        picture *me = by_size[i].of;
        if (me->photo < 0) me->photo = is_photo(&s, by_size[i], 1);
        if (me->photo) by_size[kept++] = by_size[i];
        else cover(&s, by_size[i], -1);
    }
    grounds(&s, l, nl, b, nb);
    nearest(&s);
    for (int y = 0, i = 0; y < h; y++)       /* what is anywhere as wide as a strip, and no ground or a small one */
        for (int x = 0, run = 0; x < w; x++, i++) {
            run = x && s.of[i] == s.of[i - 1] ? run + 1 : 1;
            if (run == STRIP && !s.photo[i] && (!s.a[s.of[i]].ground || s.a[s.of[i]].n < LARGE)) s.a[s.of[i]].doubt = 1;
        }
    for (int y = 0; y < h; y++) {
        const int32_t *of = s.of + (size_t)y * w;
        int x = 0;
        while (x < w && !s.a[of[x]].doubt) x++;
        wide[y] = x < w;
    }
    for (int i = 0; i < n; i++) s.d[i] = s.near[i] < 0 || s.photo[i] ? 0 : stands_out(px + i * 3, px + s.near[i] * 3);
    /* the darkest within two dots: the soft edge of a letter belongs to the letter, whatever its colour */
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++) {
            int m = 0;
            if (s.d[y * w + x] >= SEEN)
                for (int v = y > 2 ? y - 2 : 0; v <= y + 2 && v < h; v++)
                    for (int u = x > 2 ? x - 2 : 0; u <= x + 2 && u < w; u++) if (s.d[v * w + u] > m) m = s.d[v * w + u];
            s.most[y * w + x] = m;
        }
    for (int y = 0, i = 0; y < h; y++)
        for (int x = 0; x < w; x++, i++) {
            const int m = s.most[i];
            int on = s.d[i] * 2 >= m && m >= SEEN;
            if (on && m < DEEP) {
                const int v = row[y] & 1, u = x & 1;
                on = m < FAINT ? !u && !v : m < PALE ? u ^ v : u || v;
            }
            out[i] = on;
        }
    for (int i = 0; i < nl; i++) if (l[i].signs != 2) words(&s, l + i, out);
    for (int y = 0, i = 0; y < h; y++)       /* a thin line where two grounds meet */
        for (int x = 0; x < w; x++, i++) {
            if (s.near[i] < 0) continue;
            const int a = x < w - 1 ? s.near[i + 1] : -1, b = y < h - 1 ? s.near[i + w] : -1, me = s.of[s.near[i]];
            const int over = a >= 0 && s.of[a] != me && far_from(px + a * 3, px + s.near[i] * 3) > EDGE, down = b >= 0 && s.of[b] != me && far_from(px + b * 3, px + s.near[i] * 3) > EDGE;
            if (over) out[i] = out[i + 1] = 1;
            if (down) out[i] = out[i + w] = 1;
        }
    if (dark) for (int i = 0; i < n; i++) if (!s.photo[i]) out[i] = !out[i];
    while (kept) photo_dots(&s, by_size[--kept], out);     /* the large ones first, the smaller ones lie in them */
    free(s.of), free(s.near), free(s.a), free(s.photo), free(s.edge), free(by_size);
    return 0;
}
