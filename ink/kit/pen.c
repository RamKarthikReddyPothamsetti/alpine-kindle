/* pen.c: the uneven pen, and the letters written by hand. The sums are those of desk/pen.h (and of design/inkos/round2/src/pen.js), so what
 * is drawn here lies where it lies in v1.0. A line is a row of round dots. */
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "inside.h"
#include "data_hand.h"
#define PI 3.14159265f
enum { PLACES = 3000, CORNERS = 128, /* of one line; a frame around the whole screen has 1260 */
       STEP = 4 };                      /* dots from one place of a line to the next */
typedef struct { int n, x, y; float px, py; kit_pt p[PLACES]; } path; /* x, y: whole dots, for every place of it; px, py: what is left of the pen's own place */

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

/* A thing is the same dots wherever it lies. A number far down on a long page has fewer places after the point than one at the top, and a dot at the edge of a line then
 * was grey here and black there: the page seemed to have changed. So the whole dots are kept apart, and the sums are done near 0, in steps of 1/64 of a dot. */
static float even(float v) { return roundf(v * 64) / 64; }
kit_pen kit_near(const kit_pen *k, float *x, float *y) { /* the same pen, nearer: x and y become small */
    kit_pen near = *k;
    if (k->k == 1) near.x += floorf(*x), near.y += floorf(*y), *x = even(*x - floorf(*x)), *y = even(*y - floorf(*y));
    return near;
}
static void whole(const kit_pen *k, path *l) { l->x = (int)floorf(k->x), l->y = (int)floorf(k->y), l->px = even(k->x - l->x), l->py = even(k->y - l->y); }
static box seen(const kit_pen *k, const path *l) { box c = kit_clip(k->on); return (box){c.x - l->x, c.y - l->y, c.w, c.h}; }

/* From one round dot to the next, as one piece. It has a smooth edge: where it covers a third of a dot of the paper, or two, that dot becomes a grey between ground
 * and ink. A dot only ever gets nearer to the ink, so many pieces in a row are one even line. A pale one is plain grey. */
typedef struct { float x, y, r; } end;
static void across(end e, float more, int j, float *a, float *b) { /* the part of row j that lies in this end */
    float r = e.r + more, d = r * r - (j - e.y) * (j - e.y);
    if (r > 0 && d >= 0) d = sqrtf(d), *a = fminf(*a, e.x - d), *b = fmaxf(*b, e.x + d);
}
static void piece(const kit_pen *k, const path *l, box c, end p, end q, int v) {
    enum { EDGE = 3 };
    static const float more[EDGE] = {1 / 3.f, 0, -1 / 3.f};
    const uint8_t pale = kit_shade(k->turned ? 2 : 1, 1), full = kit_shade(3, v);
    const float R = fmaxf(p.r, q.r) + more[0], length = hypotf(q.x - p.x, q.y - p.y), nx = length > 0 ? (p.y - q.y) / length : 0, ny = length > 0 ? (q.x - p.x) / length : 0;
    if (!(fmaxf(p.x, q.x) + R >= c.x && fminf(p.x, q.x) - R < c.x + c.w && fmaxf(p.y, q.y) + R >= c.y && fminf(p.y, q.y) - R < c.y + c.h)) return;
    int y0 = (int)ceilf(fminf(p.y, q.y) - R), y1 = (int)floorf(fmaxf(p.y, q.y) + R);
    if (y0 < c.y) y0 = c.y;
    if (y1 >= c.y + c.h) y1 = c.y + c.h - 1;
    for (int j = y0; j <= y1; j++) {
        uint8_t *row = kit_at(k->on, j + l->y) + l->x;
        int a[EDGE], b[EDGE]; /* from here to there it covers at least so much. Nothing: a after b */
        for (int s = 0; s < EDGE; s++) {
            float lo = 1e9f, hi = -1e9f;
            across(p, more[s], j, &lo, &hi), across(q, more[s], j, &lo, &hi);
            for (int side = -1; side <= 1 && length > 0; side += 2) { /* its two long edges */
                float P = p.r + more[s], Q = q.r + more[s], ya = p.y + side * P * ny, yb = q.y + side * Q * ny, xa = p.x + side * P * nx, xb = q.x + side * Q * nx;
                if (P <= 0 || Q <= 0 || (ya > j) == (yb > j)) continue;
                float x = xa + (j - ya) / (yb - ya) * (xb - xa);
                lo = fminf(lo, x), hi = fmaxf(hi, x);
            }
            a[s] = lo > hi ? c.x + c.w : lo < c.x ? c.x : (int)ceilf(lo), b[s] = lo > hi ? c.x - 1 : hi >= c.x + c.w ? c.x + c.w - 1 : (int)floorf(hi);
        }
        if (k->pale && (v || k->turned)) { if (b[1] >= a[1]) memset(row + a[1], pale, (size_t)(b[1] - a[1] + 1)); continue; } /* never what lies behind the thing */
        for (int i = a[0]; i <= b[0]; i++) {
            if (i == a[2] && b[2] >= a[2]) { memset(row + a[2], full, (size_t)(b[2] - a[2] + 1)), i = b[2]; continue; }
            kit_nearer(row + i, 1 + (i >= a[1] && i <= b[1]), v);
        }
    }
}
static end placed(const kit_pen *k, const path *l, float x, float y, float r) { /* lines grow by the root */
    return k->k == 1 ? (end){l->px + x, l->py + y, r} : (end){l->px + k->k * x, l->py + k->k * y, r * (r > 9 ? k->k : sqrtf(k->k))};
}
void kit_disc(kit_pen *k, float x, float y, float r, int v) {
    path l;
    kit_pen near = kit_near(k, &x, &y);
    whole(&near, &l);
    end e = placed(k, &l, x, y, r);
    piece(k, &l, seen(k, &l), e, e, v ^ k->turned);
}

static kit_pt beside(kit_pt p, float x, float y) { return (kit_pt){even(p.x - x), even(p.y - y)}; }
/* A soft line through the places; a place given twice is a corner. */
static void curve(const kit_pen *k, const kit_pt *p, int n, path *to) {
    int c = 0, a = 0, near = k->k == 1 && n > 0;
    float step = (float)STEP / (k->k > 1 ? k->k : 1), x = near ? floorf(p[0].x) : 0, y = near ? floorf(p[0].y) : 0;
    whole(k, to), to->x += (int)x, to->y += (int)y;
    for (int i = 1; i <= n; i++) {
        if (i < n && (p[i].x != p[i - 1].x || p[i].y != p[i - 1].y)) continue;
        const kit_pt *q = p + a;
        int m = i - a;
        a = i;
        if (m < 2) continue;
        for (int s = 0; s < m - 1; s++) {
            kit_pt A = q[s ? s - 1 : 0], B = q[s], C = q[s + 1], D = q[s + 2 < m ? s + 2 : s + 1];
            if (near) A = beside(A, x, y), B = beside(B, x, y), C = beside(C, x, y), D = beside(D, x, y);
            int many = (int)ceilf(hypotf(C.x - B.x, C.y - B.y) / step);
            if (many < 1) many = 1;
            for (int j = 0; j < many && c < PLACES - 1; j++) {
                float t = (float)j / many, t2 = t * t, t3 = t2 * t;
                to->p[c].x = .5f * (2 * B.x + (C.x - A.x) * t + (2 * A.x - 5 * B.x + 4 * C.x - D.x) * t2 + (3 * B.x - A.x - 3 * C.x + D.x) * t3);
                to->p[c++].y = .5f * (2 * B.y + (C.y - A.y) * t + (2 * A.y - 5 * B.y + 4 * C.y - D.y) * t2 + (3 * B.y - A.y - 3 * C.y + D.y) * t3);
            }
        }
        if (c < PLACES - 1) to->p[c++] = near ? beside(q[m - 1], x, y) : q[m - 1];
    }
    to->n = c;
}
static void ink(kit_pen *k, const path *l, float w, float shake, int v) {
    unsigned s = ++k->seed;
    box c = seen(k, l);
    float d = 0, far = (w + shake + 4) * (k->k > 1 ? k->k : 1);
    end last = {0, 0, 0};
    int near = 0; /* `last` is the place before this one */
    v ^= k->turned;
    for (int i = 0; i < l->n; i++) {
        if (i) d += hypotf(l->p[i].x - l->p[i - 1].x, l->p[i].y - l->p[i - 1].y);
        float X = l->px + k->k * l->p[i].x, Y = l->py + k->k * l->p[i].y;
        if (X < c.x - far || X > c.x + c.w + far || Y < c.y - far || Y > c.y + c.h + far) { near = 0; continue; } /* most of a line when one row is drawn anew */
        float r = w / 2 * (1 + .2f * stray(d / 34, s + 7000));
        end now = placed(k, l, l->p[i].x + shake * stray(d / 46, s), l->p[i].y + shake * stray(d / 46, s + 3000), r < .6f ? .6f : r);
        piece(k, l, c, near ? last : now, now, v), last = now, near = 1;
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
    box c = seen(k, l);
    for (int i = 0; i < l->n; i++) lo = fminf(lo, l->py + k->k * l->p[i].y), hi = fmaxf(hi, l->py + k->k * l->p[i].y);
    if (!(hi >= c.y && lo < c.y + c.h)) return;
    int y0 = lo < c.y ? c.y : (int)ceilf(lo), y1 = hi > c.y + c.h - 1 ? c.y + c.h - 1 : (int)floorf(hi);
    for (int y = y0; y <= y1; y++) {
        float xs[64], Y = y + .01f;
        int m = 0;
        for (int i = 0, j = l->n - 1; i < l->n; j = i++) {
            float ay = l->py + k->k * l->p[i].y, by = l->py + k->k * l->p[j].y;
            if ((ay > Y) == (by > Y) || m >= 64) continue;
            float ax = l->px + k->k * l->p[i].x, bx = l->px + k->k * l->p[j].x, x = ax + (Y - ay) / (by - ay) * (bx - ax);
            int at = m++;
            while (at && xs[at - 1] > x) xs[at] = xs[at - 1], at--;
            xs[at] = x;
        }
        for (int i = 0; i + 1 < m; i += 2) {
            int a = xs[i] < c.x ? c.x : (int)ceilf(xs[i]), b = xs[i + 1] >= c.x + c.w ? c.x + c.w : (int)floorf(xs[i + 1]) + 1;
            if (b <= a) continue;
            if (v) kit_row_filled(k, y + l->y, a + l->x, b + l->x); else kit_row_inside(k->on, y + l->y, a + l->x, b + l->x);
        }
    }
}
void kit_shape(kit_pen *k, const kit_pt *p, int n, float w, int inside) {
    kit_pt t[CORNERS]; path l;
    curve(k, t, corners(p, n, 1, t), &l);
    if (inside >= 0) fill(k, &l, inside);
    if (w > 0) ink(k, &l, w, 1.3f, 1);
}
void kit_oval(kit_pen *k, float x, float y, float rx, float ry, float w, int inside) {
    kit_pt p[13]; path l;
    kit_pen near = kit_near(k, &x, &y);
    for (int i = 0; i < 13; i++) { float a = (i - 1) * 2 * PI / 10; p[i] = (kit_pt){x + rx * cosf(a), y + ry * sinf(a)}; }
    curve(&near, p, 13, &l); /* one round more than needed at both ends, then cut: no corner where it closes */
    int cut = (int)ceilf(hypotf(p[1].x - p[0].x, p[1].y - p[0].y) * (k->k > 1 ? k->k : 1) / STEP);
    if (cut * 2 < l.n) l.n -= cut * 2 - 1, memmove(l.p, l.p + cut, (size_t)l.n * sizeof *l.p);
    if (inside >= 0) fill(k, &l, inside);
    ink(k, &l, w, 1.3f, 1);
}
/* A long line in pieces of 32 places; each piece knows the place before and after it, so no corner shows where they meet. */
void kit_stroke(paper *p, const float *xy, int n, float w, unsigned seed) {
    kit_pen k = kit_take(p, seed);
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
    float left = pen->k == 1 ? floorf(x) : 0;
    kit_pen near = kit_near(pen, &x, &y);
    while (*t) {
        const short *g = strokes(kit_letter(&t)), *q = g + 2;
        unsigned s = ++near.seed;
        float dy = pen->calm ? 0 : stray(s * .37f, 5) * .5f * k;
        for (int i = 0; i < g[1]; i++) {
            kit_pt p[32];
            int n = *q++;
            for (int j = 0; j < n; j++, q += 2) p[j] = (kit_pt){x + (q[0] / 10.f - q[1] / 10.f * .06f) * k, y + q[1] / 10.f * k + dy};
            kit_line(&near, p, n, w, (pen->calm ? .1f : .28f) * k, v);
        }
        x += (g[0] / 10.f + 2.6f) * k;
    }
    pen->seed = near.seed;
    return left + x;
}
/* The words decide how the hand shakes, not the place: the same words look the same wherever they are, also while they move. */
void kit_hand(paper *p, const char *t, float x, float y, float size, int align) {
    unsigned s = 1;
    for (const char *c = t; *c; c++) s = s * 31 + (unsigned char)*c;
    kit_pen k = kit_take(p, s % 4999 + 1);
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
