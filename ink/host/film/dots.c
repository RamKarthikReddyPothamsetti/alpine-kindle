/* dots: a grey picture of a film becomes black and white dots, a quarter of them for each picture (DESIGN.md: "From colours to dots"). A library for dots.py.
 *   dots_new()     for a film of w x h dots. fields: 4, they take turns, or 1, all dots every time
 *   dots_take()    the next picture, one byte a dot, `ms` after the last one
 *   dots_field()   the dots of one field of it, packed against the last ones of that field
 * A film has one rule. Nothing here knows which film it is. */
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

enum { N = 64, Q = 6, FAR = 16, DARK = 80, LIGHT = 170, FADE_MS = 280, STAYS_MS = 250 }; /* Q: `calm` has so many bits behind the point */
enum { AS_FILMED, AUTO };                                                /* way */
static const int FX[4] = {0, 1, 1, 0}, FY[4] = {0, 1, 0, 1};             /* where in a square of 2 x 2 dots a field lies: opposite corners first */

typedef struct {
    int w, h, fields, bw, bh, fw, fh, size;                              /* bw, bh: in squares of 4; fw, fh: in squares of FAR; size: bytes of a field */
    uint16_t *calm;                                                      /* the film without its grain */
    uint8_t *tone, *from, *last;                                         /* as bright as it will be; the picture it fades from; the dots of each field as sent */
    float *moves, *weight, *far, *blur, *row, *near;
    double lo, hi, bend, against, fade, mean;                            /* against: ms that the picture has spoken against `ground` */
    int hist[64], begun, turned, ground;                                 /* turned: it is shown the other way round; ground: a flat paper is there */
} dots;

/* ---- the pattern: blue noise by "void and cluster" (Ulichney 1993). Any part of it, at any shade, is spread evenly ---- */
static uint8_t noise[N * N];
static void put(double *e, const double *g, int p, double sign) {
    for (int y = 0; y < N; y++) for (int x = 0; x < N; x++) e[y * N + x] += sign * g[(y - p / N + N) % N * N + (x - p % N + N) % N];
}
static int most(const double *e, const uint8_t *on, int of, double sign) {
    int best = -1;
    for (int p = 0; p < N * N; p++) if (on[p] == of && (best < 0 || sign * e[p] > sign * e[best])) best = p;
    return best;
}
static void noise_make(void) {
    static double e[N * N], e0[N * N], g[N * N];
    static uint8_t on[N * N], on0[N * N];
    const int first = N * N / 10;
    if (noise[0] | noise[1] | noise[2]) return;
    for (int y = 0; y < N; y++) for (int x = 0; x < N; x++) {
        int dx = x < N / 2 ? x : N - x, dy = y < N / 2 ? y : N - y;
        g[y * N + x] = exp(-(dx * dx + dy * dy) / 4.5);
    }
    unsigned seed = 1;
    for (int k = 0; k < first;) { seed = seed * 1103515245u + 12345u; int p = (int)(seed >> 8) % (N * N); if (!on[p]) on[p] = 1, k++, put(e, g, p, 1); }
    for (int cluster, gap;; ) {
        cluster = most(e, on, 1, 1), on[cluster] = 0, put(e, g, cluster, -1);
        gap = most(e, on, 0, -1), on[gap] = 1, put(e, g, gap, 1);
        if (gap == cluster) break;
    }
    memcpy(e0, e, sizeof e), memcpy(on0, on, sizeof on);
    for (int r = first - 1; r >= 0; r--) { int p = most(e, on, 1, 1); on[p] = 0, put(e, g, p, -1), noise[p] = (uint8_t)((r * 255 + 127) / (N * N)); }
    memcpy(e, e0, sizeof e), memcpy(on, on0, sizeof on);
    for (int r = first; r < N * N; r++) { int p = most(e, on, 0, -1); on[p] = 1, put(e, g, p, 1), noise[p] = (uint8_t)((r * 255 + 127) / (N * N)); }
}

void dots_free(dots *d) {
    if (!d) return;
    free(d->calm), free(d->tone), free(d->from), free(d->last), free(d->moves), free(d->weight), free(d->far), free(d->blur), free(d->row), free(d->near), free(d);
}
int dots_size(const dots *d) { return d->size; }
dots *dots_new(int w, int h, int fields) {
    if (w < 16 || h < 16 || w % 16 || h % 2 || w > 4096 || h > 4096 || (fields != 1 && fields != 4)) return 0;
    dots *d = calloc(1, sizeof *d);
    if (!d) return 0;
    size_t n = (size_t)w * (size_t)h;
    d->w = w, d->h = h, d->fields = fields, d->bw = w / 4, d->bh = (h + 3) / 4, d->fw = w / FAR, d->fh = (h + FAR - 1) / FAR, d->size = w / 8 * h / fields;
    size_t b = (size_t)(d->bw * d->bh), f = (size_t)(d->fw * d->fh);
    d->calm = calloc(n, 2), d->tone = calloc(n, 1), d->from = calloc(n, 1), d->last = calloc((size_t)d->size, (size_t)fields);
    d->moves = calloc(b, 4), d->weight = calloc(b, 4), d->far = calloc(f, 4), d->blur = calloc(f, 4), d->row = calloc((size_t)w, 4), d->near = calloc((size_t)w, 4);
    if (!d->calm || !d->tone || !d->from || !d->last || !d->moves || !d->weight || !d->far || !d->blur || !d->row || !d->near) { dots_free(d); return 0; }
    d->hi = 255, d->bend = 1;
    noise_make();
    return d;
}

/* ---- 1: calm. A square follows the film as fast as its dots move together; dots that dance alone are grain ---- */
static void calm(dots *d, const uint8_t *in, double ms, int at_once) {
    const int w = d->w, h = d->h;
    if (at_once) { for (int i = 0; i < w * h; i++) d->calm[i] = (uint16_t)(in[i] << Q); return; }
    for (int by = 0; by < d->bh; by++) {
        int sum[1024] = {0}, rows = h - by * 4 < 4 ? h - by * 4 : 4;
        for (int y = by * 4; y < by * 4 + rows; y++) {
            const uint8_t *a = in + y * w;
            const uint16_t *c = d->calm + y * w;
            for (int bx = 0; bx < d->bw; bx++) for (int k = 0; k < 4; k++) sum[bx] += (a[bx * 4 + k] << Q) - c[bx * 4 + k];
        }
        for (int bx = 0; bx < d->bw; bx++) { float m = (float)sum[bx] / (float)(rows * 4 << Q); d->moves[by * d->bw + bx] = m * m; }
    }
    const float slow = (float)fmin(1, .06 * ms / 47.6);                  /* 11 steps of 255 are surely a movement */
    for (int by = 0; by < d->bh; by++) for (int bx = 0; bx < d->bw; bx++) {
        float own = d->moves[by * d->bw + bx], beside = 0;               /* what moves pulls its neighbours along: no hard squares */
        for (int j = by ? by - 1 : 0; j <= by + 1 && j < d->bh; j++) for (int i = bx ? bx - 1 : 0; i <= bx + 1 && i < d->bw; i++) if (d->moves[j * d->bw + i] > beside) beside = d->moves[j * d->bw + i];
        float m = (own > .5f * beside ? own : .5f * beside) / 121 + slow;
        d->weight[by * d->bw + bx] = m > .94f ? 1 : m;
    }
    for (int y = 0; y < h; y++) {
        const uint8_t *a = in + y * w;
        const float *m = d->weight + y / 4 * d->bw;
        uint16_t *c = d->calm + y * w;
        for (int bx = 0; bx < d->bw; bx++) {
            const int k = (int)(m[bx] * 256);
            for (int i = bx * 4; i < bx * 4 + 4; i++) c[i] = (uint16_t)(c[i] + ((((a[i] << Q) - c[i]) * k) >> 8));
        }
    }
}

/* ---- 2: ground. Is one shade flat over most of the picture, and is something drawn on it? The shade, or -1 ---- */
typedef struct { int shade; double flat, drawn, soft; } ground_found;
static ground_found ground(const dots *d) {
    int flat[256] = {0}, drawn = 0, soft = 0, all = 0;
    ground_found g = {-1, 0, 0, 0};
    for (int y = 0; y + 8 <= d->h; y += 8) for (int x = 0; x + 8 <= d->w; x += 8, all++) {
        unsigned lo = 65535, hi = 0, sum = 0;
        for (int j = 0; j < 8; j++) {
            const uint16_t *c = d->calm + (y + j) * d->w + x;
            for (int i = 0; i < 8; i++) { if (c[i] < lo) lo = c[i]; if (c[i] > hi) hi = c[i]; sum += c[i]; }
        }
        int range = (int)(hi - lo) >> Q;
        if (range <= 10) flat[sum >> (6 + Q)]++; else if (range >= 70) drawn++; else soft++;
    }
    int best = 0, at = 0;
    for (int s = 0; s < 256; s++) {
        int n = 0;
        for (int k = s < 5 ? 0 : s - 5; k <= s + 5 && k < 256; k++) n += flat[k];
        if (n > best) best = n, at = s;
    }
    if (!all) return g;
    return (ground_found){at, (double)best / all, (double)drawn / all, (double)soft / all};
}
/* Paper: at least half of it flat, with letters or lines on it. A photograph and a night flow from shade to shade, a drawing has edges: a dark ground is only turned when
 * there is more drawn on it than flows. A light one may have a photograph on it; it is white anyway. */
static int is_paper(const ground_found *g, int already) {
    double flows = g->shade <= DARK ? g->drawn * (already ? 1.3 : 1) : .3;
    return g->flat >= (already ? .42 : .5) && g->drawn >= .0008 && g->soft <= flows && (g->shade <= DARK || g->shade >= LIGHT);
}

/* ---- 3: brightness ---- */
static double share(const int n[256], double size, double lo, double hi, double bend) { /* how light the picture is as a whole, 0 to 1 */
    double sum = 0;
    for (int i = 0; i < 256; i++) if (n[i]) { double u = (i - lo) / (hi - lo); sum += n[i] * (u <= 0 ? 0 : u >= 1 ? 1 : pow(u, bend)); }
    return sum / size;
}
static void brightness(const int n[256], double size, int paper, double *lo, double *hi, double *bend) {
    int a = 0, b = 255;
    for (double s = 0; a < 255 && (s += n[a]) < size / 100; a++) {}
    for (double s = 0; b > 0 && (s += n[b]) < size / 200; b--) {}
    if (paper >= 0) { /* the ground is pure white, and what is drawn on it dark enough to read */
        *hi = paper - 6, *lo = a < *hi - 110 ? a : *hi - 110, *lo = *lo < 0 ? 0 : *lo, *bend = 1.25;
        return;
    }
    if (b - a < 90) { if (b < 90) b = a + 90; else a = b - 90; }         /* a pale or a black scene must not become a noisy one */
    double light = share(n, size, a, b, 1), want = light < .03 ? light : .17 + .6 * light, g1 = .5, g2 = 1.8;
    for (int i = 0; i < 12; i++) { double g = (g1 + g2) / 2; if (share(n, size, a, b, g) > want) g1 = g; else g2 = g; }
    *lo = a, *hi = b, *bend = (g1 + g2) / 2;
}

/* ---- 4: how light it is around a place, seen from far ---- */
static void far_make(dots *d) {
    const int w = d->w, fw = d->fw, fh = d->fh;
    for (int y = 0; y < fh; y++) for (int x = 0; x < fw; x++) {
        int sum = 0, rows = d->h - y * FAR < FAR ? d->h - y * FAR : FAR;
        for (int j = y * FAR; j < y * FAR + rows; j++) { const uint8_t *t = d->tone + j * w + x * FAR; for (int i = 0; i < FAR; i++) sum += t[i]; }
        d->blur[y * fw + x] = (float)sum / (float)(rows * FAR);
    }
    int r = (w < d->h ? w : d->h) / (10 * FAR);
    r = r < 1 ? 1 : r;
    for (int y = 0; y < fh; y++) for (int x = 0; x < fw; x++) {
        float sum = 0; int n = 0;
        for (int j = y - r; j <= y + r; j++) for (int i = x - r; i <= x + r; i++) if (j >= 0 && j < fh && i >= 0 && i < fw) sum += d->blur[j * fw + i], n++;
        d->far[y * fw + x] = sum / (float)n;
    }
}
static void far_row(const dots *d, int y) { /* into d->row: soft from square to square */
    float v = (float)y / FAR - .5f;
    int j = v < 0 ? 0 : (int)v, k = j + 1 < d->fh ? j + 1 : j;
    float fy = v < 0 ? 0 : v - (float)j;
    const float *a = d->far + j * d->fw, *b = d->far + k * d->fw;
    for (int x = 0; x < d->w; x++) {
        float u = (float)x / FAR - .5f;
        int i = u < 0 ? 0 : (int)u, l = i + 1 < d->fw ? i + 1 : i;
        float fx = u < 0 ? 0 : u - (float)i, up = a[i] + (a[l] - a[i]) * fx, low = b[i] + (b[l] - b[i]) * fx;
        d->row[x] = up + (low - up) * fy;
    }
}

/* The next picture. way: AS_FILMED, or AUTO: white ink on black is turned into black on white. Returns 1 when it is shown turned. */
int dots_take(dots *d, const uint8_t *in, double ms, int way) {
    const int size = d->w * d->h;
    int n[256] = {0}, coarse[64] = {0}, other = 0;
    for (int i = 0; i < size; i++) n[in[i]]++;
    for (int i = 0; i < 256; i++) coarse[i / 4] += n[i];
    for (int i = 0; i < 64; i++) other += abs(coarse[i] - d->hist[i]);
    memcpy(d->hist, coarse, sizeof coarse);
    int cut = !d->begun || other > size * 7 / 10;                        /* other: 0 to 2 x size */
    calm(d, in, ms, cut);

    ground_found g = ground(d);
    int paper = is_paper(&g, d->ground), turned = way == AUTO && paper && g.shade <= DARK;
    int empty = g.flat > .97 && g.drawn < .0008;                         /* nothing is drawn yet, or no more: it stays what it was */
    if (paper && g.shade <= DARK && !turned) paper = 0;                  /* as filmed: a dark ground is a dark picture */
    if (empty && d->begun) paper = d->ground, turned = d->turned && way == AUTO;
    d->against = paper != d->ground || turned != d->turned ? d->against + ms : 0;
    if (cut || d->against > STAYS_MS || (d->turned && way != AUTO)) {
        if (d->begun && turned != d->turned) d->fade = FADE_MS, memcpy(d->from, d->tone, (size_t)size), cut = 1;
        d->ground = paper, d->turned = turned, d->against = 0;
    }

    memset(n, 0, sizeof n);
    for (int i = 0; i < size; i++) n[d->calm[i] >> Q]++;
    if (d->turned) for (int i = 0; i < 128; i++) { int t = n[i]; n[i] = n[255 - i], n[255 - i] = t; }
    double lo, hi, bend, k = cut ? 1 : fmin(1, .06 * ms / 47.6);
    brightness(n, size, d->ground ? d->turned ? 255 - g.shade : g.shade : -1, &lo, &hi, &bend);
    d->lo += (lo - d->lo) * k, d->hi += (hi - d->hi) * k, d->bend += (bend - d->bend) * k;

    static uint8_t curve[256 << Q];                                      /* one thread uses this library */
    for (int i = 0; i < 256 << Q; i += 4) {
        double u = ((double)(d->turned ? (255 << Q) - i : i) / (1 << Q) - d->lo) / (d->hi - d->lo);
        curve[i] = curve[i + 1] = curve[i + 2] = curve[i + 3] = (uint8_t)(255 * pow(u < 0 ? 0 : u > 1 ? 1 : u, d->bend) + .5);
    }
    for (int i = 0; i < size; i++) d->tone[i] = curve[d->calm[i]];
    if (d->fade > 0) {
        int u = (int)(256 * d->fade / FADE_MS);
        for (int i = 0; i < size; i++) d->tone[i] = (uint8_t)(d->tone[i] + ((d->from[i] - d->tone[i]) * u >> 8));
        d->fade -= ms;
    }
    far_make(d), d->begun = 1;
    return d->turned;
}

/* The dots of one field: 1 is black. They are packed against the last ones of this field: n < 128: n + 1 bytes of what differs follow; n > 127: n - 127 bytes are as they were.
 * Returns how many bytes; `out` needs dots_size() * 129 / 128 + 2. */
int dots_field(dots *d, int field, uint8_t *out) {
    const int w = d->w, h = d->h, step = d->fields == 4 ? 2 : 1, x0 = step == 2 ? FX[field] : 0, bytes = w / step / 8, hold = step == 2 ? 8 : 16;
    uint8_t *last = d->last + field * d->size;
    int n = 0, run = -1;                                                 /* run: where the present one began */
    for (int y = step == 2 ? FY[field] : 0; y < h; y += step) {
        const uint8_t *t = d->tone + y * w, *up = y ? t - w : t, *low = y + 1 < h ? t + w : t, *pattern = noise + y % N * N;
        far_row(d, y);
        for (int x = 1; x < w - 1; x++) d->near[x] = (float)(up[x - 1] + up[x] + up[x + 1] + t[x - 1] + t[x] + t[x + 1] + low[x - 1] + low[x] + low[x + 1]) / 9;
        d->near[0] = t[0], d->near[w - 1] = t[w - 1];
        for (int b = 0; b < bytes; b++) {
            unsigned bits = 0, was = last[b];
            for (int i = 0; i < 8; i++) {
                int x = (b * 8 + i) * step + x0;
                float v = t[x] + 1.8f * (t[x] - d->near[x]) + .9f * (t[x] - d->row[x]);
                int black = v < 10 ? 1 : v > 244 ? 0 : v + (was >> (7 - i) & 1 ? -hold : hold) <= pattern[x % N]; /* a dot turns only when it is clear; none stands alone in black or white */
                bits = bits << 1 | (unsigned)black;
            }
            uint8_t change = (uint8_t)(bits ^ was);
            last[b] = (uint8_t)bits;
            int kind = change ? 0 : 128;
            if (run >= 0 && (out[run] & 128) == kind && (out[run] & 127) < 127) out[run]++;
            else run = n, out[n++] = (uint8_t)kind;
            if (change) out[n++] = change;
        }
        last += bytes;
    }
    return n;
}
