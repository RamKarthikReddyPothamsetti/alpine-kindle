/* slides.c: a word slid over the letters without lifting (after SHARK2, Kristensson and Zhai 2004). The path of the finger is cut into PLACES even
 * pieces and compared with the straight path from letter to letter of every word that begins and ends near its ends; the best TOP words get a second,
 * closer look: does the finger pass the letters in this order? Taken over from apps/slide_word.h with its measured numbers. */
#include "words.h"
#include <float.h>
#include <math.h>
#include <string.h>

enum { PLACES = 40, PATH_MOST = 512, ENDS = 10, TOP = 24 };
/* First look: place, shape, length, where he slowed down, how common (one point is one key width). */
static const float LOC = 1.00f, SHAPE = .55f, LENGTH = .45f, SLOW = .04f, OFTEN = .08f, END = 1.50f, CORNER = 2.00f;
static const float OFF_X = .10f, OFF_Y = .20f;  /* the whole path may lie so much beside, in key widths */
/* Where a sliding finger passes beside the middle of a key, measured on his slides of 20 Dec 2026: right and low, and sideways it goes only nine
 * tenths of the way (.21, .28, .108). Seven tenths of that stand here: as good for him, and a straighter finger is still read. */
static const float HAND_X = .15f, HAND_Y = .20f, HAND_IN = .075f;
/* Second look: how far beside a letter, how far off the straight way; the ends say more. Chosen on made-up slides with his way, not on his own. */
static const float PASS_X = .40f, PASS_Y = .28f, WAY = .30f, WAY_WEIGHT = 2.00f, PASS_END = 1.50f, PASS_OFTEN = .45f, PASS_FIRST = 4.00f;
static const float MEANT_TWICE = 8, MEANT = 20;  /* so much better, in the second look, is what he wanted twice, or more often, instead of the word a slide is read as */
static const float MISSED = 14;                 /* a word whose letters he passed so far away cannot win the second look: it is not looked at */
/* Under 60 dots a finger has tapped. The panel joins two quick taps into one touch: one big jump and hardly anything else is no slide. */
static const float TAP_DOTS = 60, JUMP_DOTS = 280;

typedef struct { float x[26], y[26], far[26][26], one[26][26], w, h, m; } board; /* the letters as a slide passes them, how far apart, one divided by that; a key's width, height, and the middle of both */
typedef struct { float x[PLACES], y[PLACES]; } way;
typedef struct { uint32_t at; float score, often; } look;           /* at: a word of the list, or his own (MINE | number); often: how common, as ln of a count */
#define MINE (1u << 31)

static float ln_of(int prior) { return (float)prior * 10 / (float)words_prior(100); } /* how common, as ln of a count */
static float far_of(float x, float y) { return sqrtf(x * x + y * y); } /* hypotf is slow on the Kindle */
static void board_of(board *b, const word_hand *h) {
    b->w = (h->x['p' - 'a'] - h->x['q' - 'a']) / 9, b->h = (h->y['z' - 'a'] - h->y['q' - 'a']) / 2, b->m = (b->w + b->h) / 2;
    float mid = (h->x['p' - 'a'] + h->x['q' - 'a']) / 2;
    for (int c = 0; c < 26; c++) b->x[c] = h->x[c] + HAND_X * b->w + HAND_IN * (mid - h->x[c]), b->y[c] = h->y[c] + HAND_Y * b->h;
    for (int i = 0; i < 26; i++) for (int j = 0; j < 26; j++) b->far[i][j] = far_of(b->x[i] - b->x[j], b->y[i] - b->y[j]), b->one[i][j] = i == j ? 0 : 1 / b->far[i][j];
}
/* PLACES places at even distances on the line through n corners; sum: the way up to each corner. */
static void even(const float *x, const float *y, const float *sum, int n, way *out) {
    float step = sum[n - 1] / (PLACES - 1);
    int j = 0;
    for (int i = 0; i < PLACES; i++) {
        float at = step * (float)i;
        while (j + 1 < n - 1 && sum[j + 1] < at) j++;
        float leg = sum[j + 1] - sum[j], f = leg > 1e-6f ? (at - sum[j]) / leg : 0;
        f = f < 0 ? 0 : f > 1 ? 1 : f;
        out->x[i] = x[j] + (x[j + 1] - x[j]) * f, out->y[i] = y[j] + (y[j + 1] - y[j]) * f;
    }
}
/* Where he was clearly slower than on average: a weak hint that the letter there is meant. */
static int slow_places(const board *b, const int (*p)[2], const int *ms, int n, float all, float slow[26], float when[26]) {
    float mean = all / (float)(ms[n - 1] - ms[0] > 1 ? ms[n - 1] - ms[0] : 1), limit = .6f * mean, gone = 0, near = .75f * b->m, wide = .405f * b->m * b->m;
    int any = 0;
    memset(slow, 0, 26 * sizeof *slow), memset(when, 0, 26 * sizeof *when);
    for (int i = 1; i < n - 1 && n >= 6; i++) {
        gone += far_of((float)(p[i][0] - p[i - 1][0]), (float)(p[i][1] - p[i - 1][1]));
        float t = gone / all;
        if (t < .08f || t > .92f) continue;
        int from = i < 2 ? 0 : i - 2, to = i + 2 >= n ? n - 1 : i + 2;
        float dt = (float)(ms[to] - ms[from]), v = far_of((float)(p[to][0] - p[from][0]), (float)(p[to][1] - p[from][1])) / (dt > 1 ? dt : 1);
        if (v >= limit) continue;
        for (int c = 0; c < 26; c++) {
            float dx = (float)p[i][0] - b->x[c], dy = (float)p[i][1] - b->y[c], d = dx * dx + dy * dy, w;
            if (d < near * near && (w = (limit - v) / limit / (1 + d / wide)) > slow[c]) slow[c] = w, when[c] = t, any = 1;
        }
    }
    return any;
}
/* The finger passes these letters in order: the cheapest way to say which place belongs to which letter. */
static float passes(const board *b, const way *p, const uint8_t *l, int m) {
    float cost[PLACES], next[PLACES], ix = 1 / (PASS_X * b->w), iy = 1 / (PASS_Y * b->h), iw = 1 / (WAY * b->m), dx = (p->x[0] - b->x[l[0]]) * ix, dy = (p->y[0] - b->y[l[0]]) * iy;
    for (int i = 0; i < PLACES; i++) cost[i] = FLT_MAX;
    cost[0] = .5f * PASS_END * (dx * dx + dy * dy);
    for (int j = 1; j < m; j++) {
        float ax = b->x[l[j - 1]], ay = b->y[l[j - 1]], bx = b->x[l[j]], by = b->y[l[j]], ux = bx - ax, uy = by - ay, l2 = ux * ux + uy * uy, open = FLT_MAX;
        next[0] = FLT_MAX;
        for (int i = 1; i < PLACES; i++) { /* open: the cheapest start of this leg, with the way since */
            next[i] = FLT_MAX;
            if (cost[i - 1] < open) open = cost[i - 1];
            if (open == FLT_MAX) continue;
            if (j < m - 1 || i == PLACES - 1) {
                dx = (p->x[i] - bx) * ix, dy = (p->y[i] - by) * iy;
                next[i] = open + .5f * (j == m - 1 ? PASS_END : 1) * (dx * dx + dy * dy);
            }
            float qx = p->x[i] - ax, qy = p->y[i] - ay, t = l2 > 0 ? (qx * ux + qy * uy) / l2 : 0;
            t = t < 0 ? 0 : t > 1 ? 1 : t, qx -= t * ux, qy -= t * uy;
            open += .5f * WAY_WEIGHT * (qx * qx + qy * qy) * iw * iw * (8.f / PLACES);
        }
        memcpy(cost, next, sizeof cost);
    }
    return cost[PLACES - 1];
}

/* The path as the first look needs it. */
typedef struct {
    board b;
    way p, shape;               /* shape: moved to the middle and made one big */
    float weight[PLACES], cx, cy, len, slow[26], when[26];
    float miss[26];             /* what passing by this letter costs at least, in the second look */
    int hints, many;
    look top[TOP];
} slide;

/* The letters of a word, two in a row once. 0: it has other signs, or it is too short. */
static int letters_of(const uint8_t *w, int n, uint8_t l[WORD_LONG]) {
    int m = 0;
    for (int i = 0; i < n; i++) if (!m || l[m - 1] != w[i]) l[m++] = w[i];
    return m;
}
/* The words of a bucket begin and end with the same letters: what they cost at least, of the first look. */
static float ends_cost(const slide *s, int from, int to) {
    const board *b = &s->b;
    float x = fmaxf(0, fabsf(s->p.x[0] - b->x[from]) - OFF_X * b->w), y = fmaxf(0, fabsf(s->p.y[0] - b->y[from]) - OFF_Y * b->h);
    float u = fmaxf(0, fabsf(s->p.x[PLACES - 1] - b->x[to]) - OFF_X * b->w), v = fmaxf(0, fabsf(s->p.y[PLACES - 1] - b->y[to]) - OFF_Y * b->h);
    return LOC * sqrtf(s->weight[0] * (x * x + y * y) + s->weight[PLACES - 1] * (u * u + v * v)) / b->m;
}
/* least: what every word like this costs. 0: this one cannot be among the best, nor can one that is less common. */
static int look_at(slide *s, const uint8_t *w, int n, float often, uint32_t at, float least) {
    const board *b = &s->b;
    uint8_t l[WORD_LONG];
    float sum[WORD_LONG], limit = s->many == TOP ? s->top[TOP - 1].score + OFTEN * often + SLOW * 1.5f : FLT_MAX, len = 0, cx = 0, cy = 0, miss = 0;
    if (least >= limit) return 0;
    int m = letters_of(w, n, l);
    if (m < 2) return 1;
    for (int i = 0; i < m; i++) {
        float x = b->x[l[i]], y = b->y[l[i]];
        if ((miss += s->miss[l[i]]) > MISSED) return 1;
        if (i) { float leg = b->far[l[i - 1]][l[i]]; len += leg, cx += leg * (x + b->x[l[i - 1]]), cy += leg * (y + b->y[l[i - 1]]); }
        sum[i] = len;
    }
    if (len < s->len * .45f - .9f * b->m || len > s->len * 1.95f + 1.6f * b->m) return 1;
    float off = LENGTH * fabsf(s->len - len) / (s->len + len + b->m), left = (limit - off) / LOC * b->m, one = 1 / len;
    if (left <= 0) return 1;
    left = limit < 1e6f ? left * left : FLT_MAX;
    cx *= .5f * one, cy *= .5f * one; /* the middle of the word's line */
    float dx = fmaxf(-OFF_X * b->w, fminf(OFF_X * b->w, s->cx - cx)), dy = fmaxf(-OFF_Y * b->h, fminf(OFF_Y * b->h, s->cy - cy));
    float far = 0, xs = 0, ys = 0, size = 0, same = 0, step = len / (PLACES - 1), go = 0;
    for (int i = 0, j = 0; i < PLACES; ) { /* PLACES places at even distances on the line from letter to letter */
        while (j < m - 2 && sum[j + 1] < go) j++;
        float ax = b->x[l[j]], ay = b->y[l[j]], k = b->one[l[j]][l[j + 1]], ux = (b->x[l[j + 1]] - ax) * k, uy = (b->y[l[j + 1]] - ay) * k, end = j < m - 2 ? sum[j + 1] : 1e9f;
        for (; i < PLACES && go <= end; i++, go = step * (float)i) {
            float t = go - sum[j], x = ax + ux * t, y = ay + uy * t, ex = s->p.x[i] - dx - x, ey = s->p.y[i] - dy - y;
            far += s->weight[i] * (ex * ex + ey * ey), xs += x, ys += y, x -= s->cx, y -= s->cy, size += x * x + y * y, same += s->shape.x[i] * x + s->shape.y[i] * y;
        }
        if (far >= left) return 1;
    }
    xs = xs / PLACES - s->cx, ys = ys / PLACES - s->cy, size = sqrtf(fmaxf(0, size / PLACES - xs * xs - ys * ys));
    float score = LOC * sqrtf(far) / b->m + SHAPE * sqrtf(fmaxf(0, 2 - (size > 1e-3f ? 2 * same / PLACES / size : 0))) + off, hint = 0;
    if (score >= limit) return 1;
    for (int i = 1; s->hints && i < m - 1; i++) {
        float t = fabsf(sum[i] * one - s->when[l[i]]);
        if (s->slow[l[i]] > 0 && t < .25f) hint += s->slow[l[i]] * (1 - 4 * t);
    }
    score -= SLOW * fminf(hint, 1.5f) + OFTEN * often;
    if (s->many == TOP && score >= s->top[TOP - 1].score) return 1;
    for (int i = 0; i < s->many; i++) if (s->top[i].at == at) return 1; /* it was here as one that often follows the word before */
    int i = s->many < TOP ? s->many++ : TOP - 1;
    for (; i > 0 && s->top[i - 1].score > score; i--) s->top[i] = s->top[i - 1];
    s->top[i] = (look){at, score, often};
    return 1;
}
/* The letters a path may begin or end with, the nearest first. */
static int near_letters(const board *b, float x, float y, uint8_t out[ENDS]) {
    float d[ENDS], best = FLT_MAX;
    int n = 0, nearest = 0;
    for (int c = 0; c < 26; c++) {
        float far = far_of(x - b->x[c], y - b->y[c]);
        if (far < best) best = far, nearest = c;
        if (far > 1.65f * b->m || (n == ENDS && far >= d[n - 1])) continue;
        int i = n < ENDS ? n++ : ENDS - 1;
        for (; i > 0 && d[i - 1] > far; i--) d[i] = d[i - 1], out[i] = out[i - 1];
        d[i] = far, out[i] = (uint8_t)c;
    }
    if (!n && best <= 2.6f * b->m) out[n++] = (uint8_t)nearest;
    return n;
}
/* Everything the first look wants to know about the path. 0: it goes nowhere. */
static int prepare(slide *s, const word_hand *h, const int (*path)[2], const int *ms, int n) {
    float x[PATH_MOST], y[PATH_MOST], sum[PATH_MOST], px = 0, py = 0, all = 0;
    int m = 0;
    board_of(&s->b, h);
    for (int i = 0; i < n; i++) {
        float a = (float)path[i][0], b = (float)path[i][1];
        if (i) all += far_of(a - (float)path[i - 1][0], b - (float)path[i - 1][1]);
        if (!m || far_of(a - x[m - 1], b - y[m - 1]) >= 1) x[m] = a, y[m++] = b;
    }
    if (m < 2) return 0;
    sum[0] = 0;
    for (int i = 1; i < m; i++) { /* a little smoother inside; px, py: the place before, as it was */
        if (i == 1) px = x[0], py = y[0];
        float ox = x[i], oy = y[i];
        if (i < m - 1 && m >= 4) x[i] = .2f * px + .6f * ox + .2f * x[i + 1], y[i] = .2f * py + .6f * oy + .2f * y[i + 1];
        px = ox, py = oy, sum[i] = sum[i - 1] + far_of(x[i] - x[i - 1], y[i] - y[i - 1]);
    }
    if ((s->len = sum[m - 1]) < 1) return 0;
    even(x, y, sum, m, &s->p);
    const float *X = s->p.x, *Y = s->p.y;
    s->cx = s->cy = 0;
    for (int i = 0; i < PLACES; i++) s->cx += X[i] / PLACES, s->cy += Y[i] / PLACES;
    for (int c = 0; c < 26; c++) {
        s->miss[c] = FLT_MAX;
        for (int i = 0; i < PLACES; i++) { float dx = (X[i] - s->b.x[c]) / (PASS_X * s->b.w), dy = (Y[i] - s->b.y[c]) / (PASS_Y * s->b.h); s->miss[c] = fminf(s->miss[c], .5f * (dx * dx + dy * dy)); }
    }
    float size = 0, total = 0;
    for (int i = 0; i < PLACES; i++) size += (X[i] - s->cx) * (X[i] - s->cx) + (Y[i] - s->cy) * (Y[i] - s->cy);
    size = fmaxf(sqrtf(size / PLACES), .2f * s->b.m);
    for (int i = 0; i < PLACES; i++) { /* the ends and the corners weigh more */
        float u = 2 * (float)i / (PLACES - 1) - 1, turn = 0;
        s->shape.x[i] = (X[i] - s->cx) / size, s->shape.y[i] = (Y[i] - s->cy) / size;
        for (int k = 1; k <= 2 && i > 0 && i < PLACES - 1; k++) {
            int a = i < k ? 0 : i - k, b = i + k >= PLACES ? PLACES - 1 : i + k;
            float d = far_of(X[i] - X[a], Y[i] - Y[a]), e = far_of(X[b] - X[i], Y[b] - Y[i]);
            if (d > 1e-3f && e > 1e-3f) turn = fmaxf(turn, .5f * (1 - ((X[i] - X[a]) * (X[b] - X[i]) + (Y[i] - Y[a]) * (Y[b] - Y[i])) / (d * e)));
        }
        total += s->weight[i] = 1 + END * (i && i < PLACES - 1 ? u * u : 1.5f) + CORNER * turn;
    }
    for (int i = 0; i < PLACES; i++) s->weight[i] /= total;
    s->hints = slow_places(&s->b, path, ms, n, all, s->slow, s->when), s->many = 0;
    return 1;
}
int slide_word(const word_store *w, const word_hand *h, const char *before, const int (*path)[2], const int *ms, int n, char out[3][WORD_ROOM], char read[WORD_ROOM]) {
    slide s;
    char text[TOP][WORD_ROOM];
    uint8_t from[ENDS], to[ENDS], l[WORD_LONG];
    float best[3], worth[TOP];
    int many = 0, first = 0, last = pairs_before(w, before);
    if (n > PATH_MOST) n = PATH_MOST;
    if (!w->pool || n < 2 || !prepare(&s, h, path, ms, n)) return 0;
    int a = near_letters(&s.b, s.p.x[0], s.p.y[0], from), b = near_letters(&s.b, s.p.x[PLACES - 1], s.p.y[PLACES - 1], to);
    for (const word_two *o = 0; (o = words_two(w, TWO_PAIR, before, o));) { /* what he himself writes behind the word before */
        int len = words_codes(o->b, l), p;
        if (memchr(l, 26, (size_t)len) || !memchr(from, l[0], (size_t)a) || !memchr(to, l[len - 1], (size_t)b) || (p = words_worth(w, o->b)) < 0) continue;
        const word_mine *m = words_own(w, o->b);
        look_at(&s, l, len, ln_of(p) + .1f * (float)pairs_his(w, o, last), m && words_mine_prior(m) >= 0 ? MINE | (uint32_t)(m - w->mine) : words_place(w, l, len), 0);
    }
    for (int i = 0; i < w->mines; i++) {
        const word_mine *m = &w->mine[i];
        int p = words_mine_prior(m), len = 0;
        for (; p >= 0 && m->s[len]; len++) if ((l[len] = (uint8_t)words_code(m->s[len])) == 26) p = -1;
        if (p >= 0 && memchr(from, l[0], (size_t)a) && memchr(to, l[len - 1], (size_t)b)) look_at(&s, l, len, ln_of(p) + .1f * (float)pairs_more(w, last, m->pair), MINE | (uint32_t)i, 0);
    }
    word_next next;
    for (uint32_t i = 0; (next = pairs_next(w, last, i)).more >= 0; i++) {
        const uint8_t *q = w->pool + (next.place & 0xFFFFFF);
        int len = (int)(next.place >> 24);
        if (len < 2 || !*q || !memchr(from, q[1], (size_t)a) || !memchr(to, q[len], (size_t)b) || memchr(q + 1, 26, (size_t)len)) continue;
        look_at(&s, q + 1, len, .1f * (float)(*q + next.more), next.place, 0);
    }
    for (int near = 0; near < a + b - 1; near++) for (int i = near < b ? 0 : near - b + 1; i <= near && i < a; i++) { /* the nearest ends first: then most of the rest can be left out */
        int k = from[i] * 26 + to[near - i];
        float least = ends_cost(&s, from[i], to[near - i]);
        for (uint32_t at = w->first[k]; at < w->first[k + 1]; at++) {
            const uint8_t *q = w->pool + (w->order[at] & 0xFFFFFF);
            if (!look_at(&s, q + 1, (int)(w->order[at] >> 24), .1f * *q, w->order[at], least)) break;
        }
    }
    for (int i = 0; i < s.many; i++) {
        uint32_t at = s.top[i].at;
        char *t = text[i];
        int len = 0;
        if (at & MINE) { const word_mine *m = &w->mine[at & ~MINE]; len = m->len, memcpy(t, m->s, (size_t)len + 1); for (int j = 0; j < len; j++) l[j] = (uint8_t)words_code(t[j]); }
        else { const uint8_t *q = w->pool + (at & 0xFFFFFF); len = (int)(at >> 24), memcpy(l, q + 1, (size_t)len), t[len] = 0; for (int j = 0; j < len; j++) t[j] = (char)('a' + l[j]); }
        uint8_t once[WORD_LONG];
        worth[i] = passes(&s.b, &s.p, once, letters_of(l, len, once)) - PASS_OFTEN * s.top[i].often + PASS_FIRST * s.top[i].score;
        if (worth[i] < worth[first]) first = i;
    }
    if (!s.many) return 0;
    strcpy(read, text[first]);
    const word_two *meant = words_meant(w, TWO_SLID, read);
    for (int i = 0; i < s.many; i++) {
        const char *t = text[i];
        float score = worth[i] - (!meant || strcmp(meant->b, t) ? 0 : meant->n < 3 ? MEANT_TWICE : MEANT);
        int k = 0;
        while (k < many && strcmp(out[k], t)) k++;
        if (k < many && best[k] <= score) continue;
        if (k == many) { if (many < 3) many++; else if (score >= best[k = 2]) continue; }
        for (; k > 0 && best[k - 1] > score; k--) best[k] = best[k - 1], memcpy(out[k], out[k - 1], WORD_ROOM);
        best[k] = score, memcpy(out[k], t, WORD_ROOM);
    }
    return many;
}
int slide_is(const int (*p)[2], int n) {
    float x0 = FLT_MAX, x1 = -FLT_MAX, y0 = FLT_MAX, y1 = -FLT_MAX, all = 0, most = 0, second = 0;
    if (n < 4) return 0;
    for (int i = 0; i < n; i++) {
        int a = i < 2 ? 0 : i - 2, b = i + 2 >= n ? n - 1 : i + 2; /* the middle of five places: one that trembles does not count */
        float x = 0, y = 0;
        for (int j = a; j <= b; j++) x += (float)p[j][0] / (float)(b - a + 1), y += (float)p[j][1] / (float)(b - a + 1);
        x0 = fminf(x0, x), x1 = fmaxf(x1, x), y0 = fminf(y0, y), y1 = fmaxf(y1, y);
        if (!i) continue;
        float d = far_of((float)(p[i][0] - p[i - 1][0]), (float)(p[i][1] - p[i - 1][1]));
        all += d;
        if (d > most) second = most, most = d;
        else if (d > second) second = d;
    }
    if (far_of(x1 - x0, y1 - y0) <= TAP_DOTS) return 0;
    return !(most > JUMP_DOTS || (most > 160 && most > .45f * all) || (most > 55 && most > .6f * all && second < 15));
}
