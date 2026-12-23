/* A page is ground, things that stand on it, and photos.
 *  - An area is all that runs together without a step in colour (a colour gradient, too, is one area).
 *  - It is GROUND when words stand on it, when it is wide, or when it is the largest of all. Ground is white. Where two grounds meet there is a thin line.
 *  - What stands on the ground is black, or a pattern of dots, by how much it stands out from the ground nearest to it. Letters are always black.
 *  - A picture is a photo when much of what stands on its ground is neither one flat colour nor the edge of one. Photos keep their shades.
 * No size of the window and no place in it plays a part, so the same rows of a page give the same dots again. */
#include "dots.h"
#include "noise.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

enum { STEP = 3,          /* neighbours that differ by no more belong to one area */
       WIDE = 40, STRIP = 20, LONG = 32000,  /* dots: an area that holds a square of this size is wide; or of half of it, when it is a long strip */
       SEEN = 10,         /* a smaller distance from the ground is nothing */
       FAINT = 40, PALE = 110, DEEP = 160,  /* below: one dot in four, two in four, three in four; above: black */
       EDGE = 16,         /* two grounds that differ by more get a line between them */
       PHOTO = 50 };      /* of 100: when so many of the calm neighbours in a picture are not exactly alike, it is a photo */

typedef struct { int32_t n, in; uint8_t ground; } area;   /* in: so many of its n dots lie within lines of words */
typedef struct { int w, h, row; const uint8_t *px; int32_t *of, *near; uint8_t *photo, *d, *most;   /* photo: how many photos lie there */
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

/* Every dot gets the number of its area. Row by row in runs: a run is dots side by side without a step; it joins the runs above it that it touches without one. */
static void areas(sheet *s) {
    const int w = s->w;
    int32_t *up = s->near, runs = 0;                       /* near is free until nearest() */
    uint8_t *left = s->most, *above = s->most + w;         /* and so is most */
    memset(above, 0, w);
    for (int y = 0; y < s->h; y++) {
        int32_t *of = s->of + (size_t)y * w, *top = of - w, joined = -1;
        alike(s->px + (size_t)y * w * 3 + 3, 3, w - 1, left + 1), left[0] = 0;
        if (y) alike(s->px + (size_t)y * w * 3, w * 3, w, above);
        for (int x = 0; x < w; x++) {
            if (!left[x]) up[runs] = runs, runs++, joined = -1;
            const int32_t me = runs - 1;
            of[x] = me, s->a[me].n++;
            if (!above[x]) continue;
            if (top[x] != joined) {
                int32_t p = root(up, joined = top[x]), q = root(up, me);
                if (p < q) up[q] = p; else up[p] = q;
            }
        }
    }
    for (int32_t r = 0; r < runs; r++) {
        const int32_t t = up[r] = root(up, r);
        if (t != r) s->a[t].n += s->a[r].n;
    }
    for (int i = 0; i < w * s->h; i++) s->of[i] = up[s->of[i]];
}

typedef struct { int x0, y0, x1, y1; } part;
static part cut(const sheet *s, int x, int y, int w, int h) {
    part p = {x < 0 ? 0 : x, y < 0 ? 0 : y, x + w > s->w ? s->w : x + w, y + h > s->h ? s->h : y + h};
    if (p.x1 < p.x0) p.x1 = p.x0;
    if (p.y1 < p.y0) p.y1 = p.y0;
    return p;
}

/* The area that holds most of a line of words (its ground), -1: none does. */
static int32_t under(const sheet *s, part p) {
    int32_t best = -1;
    int votes = 0, all = 0, mine = 0;
    for (int turn = 0; turn < 2; turn++)     /* the one that may have more than half, then the count; samples do */
        for (int y = p.y0; y < p.y1; y += 2)
            for (int x = p.x0; x < p.x1; x += 2) {
                const int32_t k = s->of[y * s->w + x];
                if (turn) all++, mine += k == best;
                else if (!votes) best = k, votes = 1;
                else votes += k == best ? 1 : -1;
            }
    return mine * 3 > all ? best : -1;
}

static void grounds(sheet *s, const letters *l, int nl) {
    const int w = s->w, h = s->h;
    for (int i = 0; i < nl; i++) {
        const part p = cut(s, l[i].x, l[i].y, l[i].w, l[i].h);
        const int32_t g = under(s, p);
        if (g >= 0) s->a[g].ground = 1;
        for (int y = p.y0; y < p.y1; y++)
            for (int x = p.x0; x < p.x1; x++) {
                const int32_t k = s->of[y * w + x];
                if (k != g) s->a[k].in++;
            }
    }
    int32_t most = -1;
    /* wide: a square of WIDE dots (STRIP for a long strip) ends in this row; down: how far up a column stays in the area. Every fourth row of the page is enough. */
    uint8_t *down = s->most;
    memset(down, 1, w);
    for (int y = 0; y < h; y++) {
        const int32_t *of = s->of + (size_t)y * w;
        if (y) for (int x = 0; x < w; x++) down[x] = of[x] == of[x - w] ? down[x] + (down[x] < 255) : 1;
        if ((y + s->row) & 3) continue;
        for (int x = 0, wide = 0, half = 0; x < w; x++) {
            if (x && of[x] != of[x - 1]) wide = half = 0;
            wide = down[x] >= WIDE ? wide + 1 : 0, half = down[x] >= STRIP ? half + 1 : 0;
            if (half < STRIP || s->photo[(size_t)y * w + x]) continue;
            area *a = s->a + of[x];
            if ((wide >= WIDE || a->n >= LONG) && a->in * 10 < a->n * 9) a->ground = 1;     /* else it is a letter, however big */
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

/* Is it a photo? Neighbours that are nearly alike are exactly alike in a drawing or a picture of text: it is painted. In a photo they drift. The picture's ground does not count
 * (a photo may have a black one), nor what lies in other photos: only what this picture alone shows. */
static int is_photo(const sheet *s, part p, int counted) {
    const int w = s->w;
    const uint8_t *most = 0;
    int all = 0, calm = 0, drift = 0, votes = 0;
    for (int turn = 0; turn < 2; turn++)       /* the commonest colour is the ground, if any is common */
        for (int y = p.y0 + 1; y < p.y1; y += 2)
            for (int x = p.x0 + 1; x < p.x1; x += 2) {
                const size_t i = (size_t)y * w + x;
                const uint8_t *q = s->px + i * 3, *a = q - 3, *b = q - w * 3;
                if (s->photo[i] > counted) continue;
                const int exact = !memcmp(q, a, 3) && !memcmp(q, b, 3);
                if (!turn) { if (exact) { if (!votes) most = q, votes = 1; else votes += far_from(q, most) <= STEP ? 1 : -1; } continue; }
                all++;
                if (most && far_from(q, most) <= STEP) continue;
                if (exact) calm++;
                else if (far_from(q, a) <= STEP && far_from(q, b) <= STEP) calm++, drift++;
            }
    return drift * 25 > all && drift * 100 > calm * PHOTO;
}

/* A photo's shades as dots: each dot against its own threshold, which hangs on its place in the page, so that a photo never changes when the window moves. */
static void photo_dots(const sheet *s, part p, uint8_t *out) {
    static uint8_t curve[256];
    const int w = s->w;
    if (!curve[255]) for (int i = 255; i >= 0; i--) { const float v = i / 255.f; curve[i] = v < .04f ? 0 : v > .96f ? 255 : (uint8_t)(255 * powf(v, 1.25f)); }
    for (int y = p.y0; y < p.y1; y++) {
        const uint8_t *up = y > p.y0 ? s->px + (y - 1) * w * 3 : s->px + y * w * 3, *mid = s->px + y * w * 3, *down = y < p.y1 - 1 ? mid + w * 3 : mid, *t = NOISE[(y + s->row) & 63];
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
    return light < 80 ? 1 : light < 160 ? (x + y + s->row) & 1 : 0;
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

int dots_make(const uint8_t *px, int w, int h, const letters *l, int nl, const picture *p, int np, int row, int flags, uint8_t *out) {
    const int n = w * h, dark = !!(flags & DOTS_DARK);
    sheet s = {.w = w, .h = h, .row = row, .px = px};
    s.of = (int32_t *)malloc(n * 4), s.near = (int32_t *)malloc(n * 4), s.a = (area *)calloc(n, sizeof *s.a), s.photo = (uint8_t *)calloc(n, 3);
    part *by_size = (part *)malloc((np + 1) * sizeof *by_size);
    if (!s.of || !s.near || !s.a || !s.photo || !by_size) { free(s.of), free(s.near), free(s.a), free(s.photo), free(by_size); return -1; }
    s.d = s.photo + n, s.most = s.d + n;
    areas(&s);
    /* The photos: the small pictures first, so that a layer over the whole page is not one because of a photo below it. Then each once more: is it one without the others? */
    int photos = 0, kept = 0;
    for (int i = 0; i < np; i++) by_size[i] = cut(&s, p[i].x, p[i].y, p[i].w, p[i].h);
    qsort(by_size, np, sizeof *by_size, smaller);
    for (int i = 0; i < np; i++) if (is_photo(&s, by_size[i], 0)) cover(&s, by_size[photos++] = by_size[i], 1);
    for (int i = 0; i < photos; i++) {
        if (is_photo(&s, by_size[i], 1)) by_size[kept++] = by_size[i];
        else cover(&s, by_size[i], -1);
    }
    grounds(&s, l, nl);
    nearest(&s);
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
                const int v = (y + row) & 1, u = x & 1;
                on = m < FAINT ? !u && !v : m < PALE ? u ^ v : u || v;
            }
            out[i] = on;
        }
    for (int i = 0; i < nl; i++) words(&s, l + i, out);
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
    free(s.of), free(s.near), free(s.a), free(s.photo), free(by_size);
    return 0;
}
