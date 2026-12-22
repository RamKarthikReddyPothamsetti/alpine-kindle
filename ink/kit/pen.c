/* pen.c: the uneven pen, clean or in chalk, and the letters written by hand. The sums are those of desk/pen.h (and of design/inkos/round2/src/pen.js), so what
 * is drawn here lies where it lies in v1.0. A line is a row of round dots. In chalk each dot leaves a grain of the paper free where there is less chalk than
 * grain; how much chalk depends only on how far inside the line it lies, so a row of dots gives one even line and drawing it again changes nothing. */
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "inside.h"
#include "data_hand.h"
#define PI 3.14159265f
enum { PLACES = 3000, CORNERS = 128 }; /* of one line; a frame around the whole screen has 2520 */
typedef struct { int n; kit_pt p[PLACES]; } path;

kit_pen kit_take(paper *p, unsigned seed) { return (kit_pen){.on = p, .seed = seed, .k = 1}; }

/* A number for a place, always the same one; and a soft line through such numbers, from -1 to 1. */
static float number(int a, int b) {
    uint32_t n = (uint32_t)a * 374761393u + (uint32_t)b * 668265263u;
    n = (n ^ (n >> 13)) * 1274126177u;
    return ((n ^ (n >> 16)) & 65535) / 65535.f;
}
static float stray(float x, unsigned s) {
    int i = (int)floorf(x);
    float u = x - i;
    u = u * u * (3 - 2 * u);
    return (number(i, (int)s) * (1 - u) + number(i + 1, (int)s) * u) * 2 - 1;
}

/* One round dot, in dots of the paper. press: how hard the hand presses, of 256. */
static void dot(const kit_pen *k, box c, float x, float y, float r, int v, int press) {
    const kit_look *look = kit_now();
    int chalk = v && k->chalk && look->chalk;
    if (chalk) r = r * look->wider + look->more;
    if (!(x + r >= c.x && x - r < c.x + c.w && y + r >= c.y && y - r < c.y + c.h)) return;
    int y0 = (int)ceilf(y - r), y1 = (int)floorf(y + r), full = look->full * press >> 8;
    if (y0 < c.y) y0 = c.y;
    if (y1 >= c.y + c.h) y1 = c.y + c.h - 1;
    float slope = chalk ? 1.f / look->slope : 0;
    for (int j = y0; j <= y1; j++) {
        float up = (j - y) * (j - y), d = r * r - up;
        if (d < 0) continue;
        d = sqrtf(d);
        int a = (int)ceilf(x - d), b = (int)floorf(x + d);
        if (a < c.x) a = c.x;
        if (b >= c.x + c.w) b = c.x + c.w - 1;
        if (b < a) continue;
        uint8_t *q = kit_at(k->on, j), ink = look->line;
        if (!v) { kit_row_inside(k->on, j, a, b + 1); continue; }
        if (!chalk && !k->pale) { memset(q + a, ink, (size_t)(b - a + 1)); continue; }
        const uint8_t *g = kit_grain[(j + k->from) & 255];
        for (int i = a; i <= b; i++) { /* rim + slope * (how far inside) > grain, without the root */
            if (k->pale && ((i + j + k->from) & 1)) { q[i] = look->inside; continue; } /* never what lies behind the thing */
            if (chalk) {
                int grain = g[i & 255];
                if (grain >= full) continue;
                float left = grain < look->rim ? r : r - (grain - look->rim + 1) * slope;
                if (left < 0 || (i - x) * (i - x) + up > left * left) continue;
            }
            q[i] = ink;
        }
    }
}
static void disc(const kit_pen *k, box c, float x, float y, float r, int v, int press) {
    if (k->k != 1 || k->x != 0 || k->y != 0) x = k->x + k->k * x, y = k->y + k->k * y, r *= r > 9 ? k->k : sqrtf(k->k); /* lines grow by the root */
    dot(k, c, x, y, r, v, press);
}
void kit_disc(kit_pen *k, float x, float y, float r, int v) { disc(k, kit_clip(k->on), x, y, r, v ^ k->turned, 256); }

/* A soft line through the places; a place given twice is a corner. */
static void curve(const kit_pen *k, const kit_pt *p, int n, path *to) {
    int c = 0, a = 0;
    float step = 2 / (k->k > 1 ? k->k : 1);
    for (int i = 1; i <= n; i++) {
        if (i < n && (p[i].x != p[i - 1].x || p[i].y != p[i - 1].y)) continue;
        const kit_pt *q = p + a;
        int m = i - a;
        a = i;
        if (m < 2) continue;
        for (int s = 0; s < m - 1; s++) {
            kit_pt A = q[s ? s - 1 : 0], B = q[s], C = q[s + 1], D = q[s + 2 < m ? s + 2 : s + 1];
            int many = (int)ceilf(hypotf(C.x - B.x, C.y - B.y) / step);
            if (many < 1) many = 1;
            for (int j = 0; j < many && c < PLACES - 1; j++) {
                float t = (float)j / many, t2 = t * t, t3 = t2 * t;
                to->p[c].x = .5f * (2 * B.x + (C.x - A.x) * t + (2 * A.x - 5 * B.x + 4 * C.x - D.x) * t2 + (3 * B.x - A.x - 3 * C.x + D.x) * t3);
                to->p[c++].y = .5f * (2 * B.y + (C.y - A.y) * t + (2 * A.y - 5 * B.y + 4 * C.y - D.y) * t2 + (3 * B.y - A.y - 3 * C.y + D.y) * t3);
            }
        }
        if (c < PLACES - 1) to->p[c++] = q[m - 1];
    }
    to->n = c;
}
static void ink(kit_pen *k, const path *l, float w, float shake, int v) {
    unsigned s = ++k->seed;
    box c = kit_clip(k->on);
    float d = 0, far = (w + shake + 4) * (k->k > 1 ? k->k : 1);
    int chalk = k->chalk && kit_now()->chalk;
    v ^= k->turned;
    for (int i = 0; i < l->n; i++) {
        if (i) d += hypotf(l->p[i].x - l->p[i - 1].x, l->p[i].y - l->p[i - 1].y);
        float X = k->x + k->k * l->p[i].x, Y = k->y + k->k * l->p[i].y;
        if (X < c.x - far || X > c.x + c.w + far || Y < c.y - far || Y > c.y + c.h + far) continue; /* most of a line when one row is drawn anew */
        float r = w / 2 * (1 + .2f * stray(d / 34, s + 7000));
        disc(k, c, l->p[i].x + shake * stray(d / 46, s), l->p[i].y + shake * stray(d / 46, s + 3000), r < .6f ? .6f : r, v, chalk ? 244 + (int)(12 * stray(d / 60, s + 9000)) : 256);
    }
}
/* The same places with a corner at each. */
static int corners(const kit_pt *p, int n, int closed, kit_pt *to) {
    int c = 0, all = n + closed;
    for (int i = 0; i < all && c < CORNERS - 2; i++) {
        to[c++] = p[i % n];
        if (i && i < all - 1) to[c++] = p[i % n];
    }
    return c;
}
void kit_line(kit_pen *k, const kit_pt *p, int n, float w, float shake, int v) { path l; curve(k, p, n, &l), ink(k, &l, w, shake, v); }
void kit_lines(kit_pen *k, const kit_pt *p, int n, float w, float shake, int v) {
    kit_pt t[CORNERS]; path l;
    curve(k, t, corners(p, n, 0, t), &l), ink(k, &l, w, shake, v);
}
static void fill(const kit_pen *k, const path *l, int v) {
    float lo = 1e9f, hi = -1e9f;
    v ^= k->turned;
    box c = kit_clip(k->on);
    for (int i = 0; i < l->n; i++) lo = fminf(lo, k->y + k->k * l->p[i].y), hi = fmaxf(hi, k->y + k->k * l->p[i].y);
    if (!(hi >= c.y && lo < c.y + c.h)) return;
    int y0 = lo < c.y ? c.y : (int)ceilf(lo), y1 = hi > c.y + c.h - 1 ? c.y + c.h - 1 : (int)floorf(hi);
    for (int y = y0; y <= y1; y++) {
        float xs[64], Y = y + .01f;
        int m = 0;
        for (int i = 0, j = l->n - 1; i < l->n; j = i++) {
            float ay = k->y + k->k * l->p[i].y, by = k->y + k->k * l->p[j].y;
            if ((ay > Y) == (by > Y) || m >= 64) continue;
            float ax = k->x + k->k * l->p[i].x, bx = k->x + k->k * l->p[j].x, x = ax + (Y - ay) / (by - ay) * (bx - ax);
            int at = m++;
            while (at && xs[at - 1] > x) xs[at] = xs[at - 1], at--;
            xs[at] = x;
        }
        for (int i = 0; i + 1 < m; i += 2) {
            int a = xs[i] < c.x ? c.x : (int)ceilf(xs[i]), b = xs[i + 1] >= c.x + c.w ? c.x + c.w : (int)floorf(xs[i + 1]) + 1;
            if (b <= a) continue;
            if (v) kit_row_filled(k, y, a, b); else kit_row_inside(k->on, y, a, b);
        }
    }
}
void kit_shape(kit_pen *k, const kit_pt *p, int n, float w, int inside) {
    kit_pt t[CORNERS]; path l;
    curve(k, t, corners(p, n, 1, t), &l);
    if (inside >= 0) fill(k, &l, inside);
    ink(k, &l, w, 1.3f, 1);
}
void kit_oval(kit_pen *k, float x, float y, float rx, float ry, float w, int inside) {
    kit_pt p[13]; path l;
    for (int i = 0; i < 13; i++) { float a = (i - 1) * 2 * PI / 10; p[i] = (kit_pt){x + rx * cosf(a), y + ry * sinf(a)}; }
    curve(k, p, 13, &l); /* one round more than needed at both ends, then cut: no corner where it closes */
    int cut = (int)ceilf(hypotf(p[1].x - p[0].x, p[1].y - p[0].y) * (k->k > 1 ? k->k : 1) / 2);
    if (cut * 2 < l.n) l.n -= cut * 2 - 1, memmove(l.p, l.p + cut, (size_t)l.n * sizeof *l.p);
    if (inside >= 0) fill(k, &l, inside);
    ink(k, &l, w, 1.3f, 1);
}
/* A long line in pieces of 32 places; each piece knows the place before and after it, so no corner shows where they meet. */
void kit_stroke(paper *p, const float *xy, int n, float w, unsigned seed) {
    kit_pen k = kit_take(p, seed);
    k.chalk = KIT.chalk.drawing;
    if (n == 1) kit_disc(&k, xy[0], xy[1], w / 2, 1);
    for (int from = 0; from < n - 1; from += 29) {
        kit_pt t[32]; path l;
        int m = 0;
        for (int i = from; i < n && m < 30; i++) if (!m || t[m - 1].x != xy[2 * i] || t[m - 1].y != xy[2 * i + 1]) t[m++] = (kit_pt){xy[2 * i], xy[2 * i + 1]}; /* twice the same place is no corner here */
        if (m == 1) kit_disc(&k, t[0].x, t[0].y, w / 2, 1);
        curve(&k, t, m, &l), ink(&k, &l, w, 1.3f, 1), k.seed--;
    }
}
void kit_rule(paper *p, int x0, int x1, int y, float w, unsigned seed) {
    kit_pen k = kit_take(p, seed);
    k.chalk = KIT.chalk.row;
    kit_line(&k, KIT_P({(float)x0, (float)y}, {(x0 + x1) / 2.f, y + 2.f}, {(float)x1, y - 1.f}), w, 1.3f, 1);
}

/* ---- by hand: strokes on a grid, baseline 0, small letters 10 high, capitals 16, written in tenths ---- */
#define CAPITAL 16.f
int kit_letter(const char **t) {
    const unsigned char *s = (const unsigned char *)*t;
    int c = *s, n = c < 0x80 ? 1 : c >= 0xF8 || c < 0xC2 ? 0 : c >= 0xF0 ? 4 : c >= 0xE0 ? 3 : 2;
    if (n > 1) c &= 0x7F >> n;
    for (int i = 1; i < n; i++) { if ((s[i] & 0xC0) != 0x80) { n = 0; break; } c = c << 6 | (s[i] & 0x3F); }
    *t += n ? n : 1;
    return n ? c : '?';
}
static const short *strokes(int c) {
    for (size_t i = 0; i < sizeof hand_at / sizeof *hand_at; i++) if (hand_at[i].c == c) return hand_strokes + hand_at[i].at;
    return 0;
}
int kit_can(const char *t) { while (*t) if (!strokes(kit_letter(&t))) return 0; return 1; }
static int type_px(float size) { return (int)(size * 14 / CAPITAL); } /* the bold type that takes over */
float kit_hand_width(const char *t, float size) {
    float w = 0, k = size / CAPITAL;
    if (!*t) return 0;
    if (!kit_can(t)) return (float)kit_width(KIT_BOLD, type_px(size), t);
    while (*t) w += (strokes(kit_letter(&t))[0] / 10.f + 2.6f) * k;
    return w - 2.6f * k;
}
float kit_write(kit_pen *pen, const char *t, float x, float y, float size, int align, float w, int v) {
    float k = size / CAPITAL;
    if (align) x -= kit_hand_width(t, size) / (align == KIT_MIDDLE ? 2 : 1);
    if (!kit_can(t)) return (float)kit_text(pen->on, KIT_BOLD, type_px(size), (int)x, (int)y - kit_above(KIT_BOLD, type_px(size)), t, v ^ pen->turned ? pen->pale ? kit_now()->hint : kit_now()->line : kit_now()->inside);
    if (w <= 0) w = 1.15f + k * 1.05f;
    while (*t) {
        const short *g = strokes(kit_letter(&t)), *q = g + 2;
        unsigned s = ++pen->seed;
        float dy = pen->calm ? 0 : stray(s * .37f, 5) * .5f * k;
        for (int i = 0; i < g[1]; i++) {
            kit_pt p[32];
            int n = *q++;
            for (int j = 0; j < n; j++, q += 2) p[j] = (kit_pt){x + (q[0] / 10.f - q[1] / 10.f * .06f) * k, y + q[1] / 10.f * k + dy};
            kit_line(pen, p, n, w, (pen->calm ? .1f : .28f) * k, v);
        }
        x += (g[0] / 10.f + 2.6f) * k;
    }
    return x;
}
/* The words decide how the hand shakes, not the place: the same words look the same wherever they are, also while they move. */
void kit_hand(paper *p, const char *t, float x, float y, float size, int align) {
    unsigned s = 1;
    for (const char *c = t; *c; c++) s = s * 31 + (unsigned char)*c;
    kit_pen k = kit_take(p, s % 4999 + 1);
    k.chalk = KIT.chalk.label;
    kit_write(&k, t, x, y, size, align, 0, 1);
}
void kit_hand_fit(const char *t, float size, int room, char *out, size_t cap) {
    if (!cap) return;
    snprintf(out, cap, "%s", t);
    size_t l = strlen(out), all = strlen(t);
    if (l == all && kit_hand_width(out, size) <= room) return;
    while (l) {
        for (l--; l && ((unsigned char)out[l] & 0xC0) == 0x80; l--);
        while (l && out[l - 1] == ' ') l--;
        if (l + 4 > cap) continue;
        strcpy(out + l, "...");
        if (kit_hand_width(out, size) <= room) return;
    }
    out[0] = 0;
}
