/* pen.h: the uneven pen and the handwriting of InkOS, on the Kindle. The same sums as design/inkos/round2/src/pen.js, so that what a program draws here
 * looks like the pictures from the Mac. Draws black or white dots into an 8-bit picture (0 = black). pen_on() says where. */
#ifndef PEN_H
#define PEN_H
#include <math.h>
#include <stdint.h>
#include <string.h>

typedef struct { float x, y; } pen_pt;
#define PEN_U __attribute__((unused))
static struct { uint8_t *px; int pitch, w, h; unsigned seed; float k, kx, ky, kl; int calm; } pen_is PEN_U = {.k = 1, .kl = 1};
static pen_pt pen_c[6000], pen_tmp[128]; /* the line being drawn; its corners */

static PEN_U void pen_on(void *px, int pitch, int w, int h) { pen_is.px = px, pen_is.pitch = pitch, pen_is.w = w, pen_is.h = h; }
static PEN_U void pen_seed(unsigned n) { pen_is.seed = n; }
/* 0,0 at x,y and everything k times as big; lines grow by the root of k. pen_zoom(1, 0, 0) ends it. */
static PEN_U void pen_zoom(float k, float x, float y) { pen_is.k = k, pen_is.kx = x, pen_is.ky = y, pen_is.kl = sqrtf(k); }

static inline float pen_h2(int a, int b) {
    uint32_t n = (uint32_t)a * 374761393u + (uint32_t)b * 668265263u;
    n = (n ^ (n >> 13)) * 1274126177u;
    return ((n ^ (n >> 16)) & 65535) / 65535.f;
}
static inline float pen_n1(float x, int s) {
    int i = (int)floorf(x);
    float u = x - i;
    u = u * u * (3 - 2 * u);
    return (pen_h2(i, s) * (1 - u) + pen_h2(i + 1, s) * u) * 2 - 1;
}
/* A round dot of ink (v: 1 black, 0 white), already in the picture's dots. */
static void pen_dot(float x, float y, float r, int v) {
    int y0 = (int)ceilf(y - r), y1 = (int)floorf(y + r);
    if (y0 < 0) y0 = 0;
    if (y1 >= pen_is.h) y1 = pen_is.h - 1;
    for (int j = y0; j <= y1; j++) {
        float d = r * r - (j - y) * (j - y);
        if (d < 0) continue;
        d = sqrtf(d);
        int a = (int)ceilf(x - d), b = (int)floorf(x + d);
        if (a < 0) a = 0;
        if (b >= pen_is.w) b = pen_is.w - 1;
        if (b >= a) memset(pen_is.px + (size_t)j * pen_is.pitch + a, v ? 0 : 255, b - a + 1);
    }
}
static PEN_U void pen_disc(float x, float y, float r, int v) {
    if (pen_is.k != 1 || pen_is.kx != 0 || pen_is.ky != 0) x = pen_is.kx + pen_is.k * x, y = pen_is.ky + pen_is.k * y, r *= r > 9 ? pen_is.k : pen_is.kl;
    pen_dot(x, y, r, v);
}
/* A soft line through the places; a place given twice is a corner. Returns how many dots pen_c holds. */
static int pen_curve(const pen_pt *p, int n) {
    int c = 0, a = 0;
    const int most = (int)(sizeof pen_c / sizeof *pen_c) - 1;
    float step = 2 / (pen_is.k > 1 ? pen_is.k : 1);
    for (int i = 1; i <= n; i++) {
        if (i < n && (p[i].x != p[i - 1].x || p[i].y != p[i - 1].y)) continue;
        const pen_pt *q = p + a;
        int m = i - a;
        a = i;
        if (m < 2) continue;
        for (int s = 0; s < m - 1; s++) {
            pen_pt A = q[s ? s - 1 : 0], B = q[s], C = q[s + 1], D = q[s + 2 < m ? s + 2 : s + 1];
            int k = (int)ceilf(hypotf(C.x - B.x, C.y - B.y) / step);
            if (k < 1) k = 1;
            for (int j = 0; j < k && c < most; j++) {
                float t = (float)j / k, t2 = t * t, t3 = t2 * t;
                pen_c[c].x = .5f * (2 * B.x + (C.x - A.x) * t + (2 * A.x - 5 * B.x + 4 * C.x - D.x) * t2 + (3 * B.x - A.x - 3 * C.x + D.x) * t3);
                pen_c[c++].y = .5f * (2 * B.y + (C.y - A.y) * t + (2 * A.y - 5 * B.y + 4 * C.y - D.y) * t2 + (3 * B.y - A.y - 3 * C.y + D.y) * t3);
            }
        }
        if (c < most) pen_c[c++] = q[m - 1];
    }
    return c;
}
/* Draws pen_c. w: width; wob: how far the hand shakes. */
static void pen_ink(int n, float w, float wob, int v, unsigned s) {
    float d = 0;
    for (int i = 0; i < n; i++) {
        if (i) d += hypotf(pen_c[i].x - pen_c[i - 1].x, pen_c[i].y - pen_c[i - 1].y);
        float r = w / 2 * (1 + .2f * pen_n1(d / 34, s + 7000));
        pen_disc(pen_c[i].x + wob * pen_n1(d / 46, s), pen_c[i].y + wob * pen_n1(d / 46, s + 3000), r < .6f ? .6f : r, v);
    }
}
static PEN_U void pen_line(const pen_pt *p, int n, float w, float wob, int v) {
    unsigned s = ++pen_is.seed;
    pen_ink(pen_curve(p, n), w, wob, v, s);
}
/* The same with straight pieces from place to place. */
static int pen_corners(const pen_pt *p, int n, int closed) {
    int c = 0, all = n + closed;
    for (int i = 0; i < all && c < 126; i++) {
        pen_tmp[c++] = p[i % n];
        if (i && i < all - 1) pen_tmp[c++] = p[i % n];
    }
    return c;
}
static PEN_U void pen_lines(const pen_pt *p, int n, float w, float wob, int v) {
    unsigned s = ++pen_is.seed;
    pen_ink(pen_curve(pen_tmp, pen_corners(p, n, 0)), w, wob, v, s);
}
#define PEN_P(...) (const pen_pt[]){__VA_ARGS__}, (int)(sizeof((pen_pt[]){__VA_ARGS__}) / sizeof(pen_pt))
/* Colours the inside of pen_c (a closed line). */
static void pen_fill(int n, int v) {
    float lo = 1e9f, hi = -1e9f;
    for (int i = 0; i < n; i++) {
        float y = pen_is.ky + pen_is.k * pen_c[i].y;
        if (y < lo) lo = y;
        if (y > hi) hi = y;
    }
    int y0 = (int)ceilf(lo), y1 = (int)floorf(hi);
    if (y0 < 0) y0 = 0;
    if (y1 >= pen_is.h) y1 = pen_is.h - 1;
    for (int y = y0; y <= y1; y++) {
        float xs[64], Y = y + .01f;
        int m = 0;
        for (int i = 0, j = n - 1; i < n; j = i++) {
            float ay = pen_is.ky + pen_is.k * pen_c[i].y, by = pen_is.ky + pen_is.k * pen_c[j].y;
            if ((ay > Y) == (by > Y) || m >= 64) continue;
            float ax = pen_is.kx + pen_is.k * pen_c[i].x, bx = pen_is.kx + pen_is.k * pen_c[j].x, x = ax + (Y - ay) / (by - ay) * (bx - ax);
            int k = m++;
            while (k && xs[k - 1] > x) xs[k] = xs[k - 1], k--;
            xs[k] = x;
        }
        for (int i = 0; i + 1 < m; i += 2) {
            int a = (int)ceilf(xs[i]), b = (int)floorf(xs[i + 1]);
            if (a < 0) a = 0;
            if (b >= pen_is.w) b = pen_is.w - 1;
            if (b >= a) memset(pen_is.px + (size_t)y * pen_is.pitch + a, v ? 0 : 255, b - a + 1);
        }
    }
}
/* A closed thing with straight sides: inside v_in (1 black, 0 white, -1 as it was), the pen around it. */
static PEN_U void pen_shape(const pen_pt *p, int n, float w, int v_in) {
    int c = pen_curve(pen_tmp, pen_corners(p, n, 1));
    if (v_in >= 0) pen_fill(c, v_in);
    unsigned s = ++pen_is.seed;
    pen_ink(c, w, 1.3f, 1, s);
}
static PEN_U void pen_box(float x, float y, float w, float h, float thick, int v_in) { pen_shape(PEN_P({x, y}, {x + w, y}, {x + w, y + h}, {x, y + h}), thick, v_in); }
static PEN_U void pen_oval(float x, float y, float rx, float ry, float w, int v_in) {
    pen_pt p[13];
    for (int i = 0; i < 13; i++) { float a = (i - 1) * (float)(2 * M_PI / 10); p[i] = (pen_pt){x + rx * cosf(a), y + ry * sinf(a)}; }
    int c = pen_curve(p, 13), cut = 0; /* one round more than needed at both ends, then cut: no corner where it closes */
    float side = hypotf(p[1].x - p[0].x, p[1].y - p[0].y), step = 2 / (pen_is.k > 1 ? pen_is.k : 1);
    cut = (int)ceilf(side / step);
    if (cut * 2 < c) memmove(pen_c, pen_c + cut, (c - cut) * sizeof *pen_c), c -= cut * 2 - 1;
    if (v_in >= 0) pen_fill(c, v_in);
    unsigned s = ++pen_is.seed;
    pen_ink(c, w, 1.3f, 1, s);
}

/* ---- the handwriting: strokes on a grid, baseline 0, small letters 10 high, capitals 16 (tenths) ---- */
#include "pen_font.h" /* made by design/inkos/round2/src/kindle-kit.js out of pen.js */

static int pen_next(const char **t) {
    const unsigned char *s = (const unsigned char *)*t;
    int c = *s, n = c < 0x80 ? 1 : c >= 0xF0 ? 4 : c >= 0xE0 ? 3 : c >= 0xC0 ? 2 : 1;
    if (n > 1) c &= 0x7F >> n;
    for (int i = 1; i < n; i++) { if ((s[i] & 0xC0) != 0x80) { *t += 1; return '?'; } c = c << 6 | (s[i] & 0x3F); }
    *t += n;
    return c;
}
static const short *pen_glyph(int c) {
    for (int i = 0; i < PEN_GLYPHS; i++) if (pen_at[i].c == c) return pen_strokes + pen_at[i].at;
    return 0;
}
/* 1 if the handwriting has every letter of t. */
static PEN_U int pen_can(const char *t) { while (*t) if (!pen_glyph(pen_next(&t))) return 0; return 1; }
static PEN_U float pen_width(const char *t, float k) {
    float w = 0;
    if (!*t) return 0;
    while (*t) { const short *g = pen_glyph(pen_next(&t)); w += ((g ? g[0] : pen_glyph('?')[0]) / 10.f + 2.6f) * k; }
    return w - 2.6f * k;
}
/* Writes t with its baseline at y. align: 0 from x on, 1 around x, 2 up to x. w 0: the width that fits the size. Returns where it ends. */
static PEN_U float pen_write(const char *t, float x, float y, float k, int align, float w, int v) {
    if (w <= 0) w = 1.15f + k * 1.05f;
    if (align) x -= pen_width(t, k) / (align == 1 ? 2 : 1);
    while (*t) {
        const short *g = pen_glyph(pen_next(&t));
        if (!g) g = pen_glyph('?');
        unsigned s = ++pen_is.seed;
        float dy = pen_is.calm ? 0 : pen_n1(s * .37f, 5) * .5f * k;
        const short *q = g + 2;
        for (int i = 0; i < g[1]; i++) {
            pen_pt p[32];
            int n = *q++;
            for (int j = 0; j < n; j++, q += 2) p[j] = (pen_pt){x + (q[0] / 10.f - q[1] / 10.f * .06f) * k, y + q[1] / 10.f * k + dy};
            pen_line(p, n, w, (pen_is.calm ? .1f : .28f) * k, v);
        }
        x += (g[0] / 10.f + 2.6f) * k;
    }
    return x;
}
#endif
