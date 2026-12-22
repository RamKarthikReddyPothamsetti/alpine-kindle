/* glass.c: picks the display's modes, and knows for every dot what is really there.
 *
 * THE ONE IDEA. Every shade is a number of pushes away from black (white: 21 at 24 degrees). The maker's table holds to it in every mode and in all
 * its 14 ranges: a change pushes exactly the difference (glass_test.c adds it up). So a dot may take any way through the modes, as long as each mode
 * starts from what is REALLY there. The driver only believes what it was told last. So this file keeps a state for each dot that says both:
 *
 *   state                          the driver has    how the ink got there, and what may take it on
 *   0, 30        black, white      0, 30             all its pushes; everything
 *   10, 20       soft greys        10, 20            by DU4: 11 and 17 pushes; DU4, and our own pulses
 *   2 to 28      picture greys     2 to 28           by GL16 or GC16; DU, DU4, GL16. Never 10 or 20: for those GL16 counts 15 and 19 pushes, not 11 and 17.
 *                                                    A picture gets those two shades as a chessboard of their two neighbours
 *   PALE_W/B     fast white/black  30, 0             by A2: 9 pushes of 21, but the driver believes it is done. A2 (back), or finishing
 *   HALF_W/B     half finished     30, 0             in the cold finishing takes two steps
 *   FAST_W/B     the same, dark    28, 2             by our own pulses on a dark page; only these take it on
 *   UNKNOWN      after opening     anything          GC16, full: it starts from what the driver believes and passes through black and white
 *
 *   (why the table must be read [to][from], 1 = towards black: in GC16 a dot that stays black ends with 17 pushes of kind 1, one that stays white with
 *   16 of kind 2. NOTES.md 31 read it the other way round. DU4 therefore takes EVERY picture grey to its four, and moves nothing towards other greys.)
 *
 * RULES FOR SENDING, each one with its test:
 *   1. Dots that are right already are not sent. Boxes fit tightly around what changed; two become one when that is cheaper.
 *   2. Before dots are written for another mode, the driver must have read the last ones (`taken`): it reads the frame buffer late.
 *   3. A refresh with a dot that still moves waits in the driver, and what waits may be joined with the next one, whatever mode that has. So over a
 *      refresh that had to wait only the same mode may follow, and only modes where a skipped step does no harm: the fast one and DU4. These two may
 *      also go over any refresh that did not have to wait: a page follows a tap at once.
 *   4. All others wait until everything in their box stands still. That is asked (`done`), not only reckoned.
 *   5. The display holds 16 refreshes at once. When it is full, a page waits here and not in the driver, and only the newest is sent.
 *   6. A flash comes when nothing is unfinished and nothing moved for a while. */
#include <string.h>
#include "glass.h"
#if defined(__ARM_NEON) && !defined(GLASS_PLAIN)
#include <arm_neon.h>
#define NEON 1
#endif
enum { BLACK = 0, DARK = 10, LIGHT = 20, WHITE = 30, PALE_B = 1, FAST_B = 3, HALF_B = 5, UNKNOWN = 15, HALF_W = 25, FAST_W = 29, PALE_W = 31 };
/* The refreshes, in the order in which one round sends them: what one leaves for the next round must not be taken on by a later one of this round. */
enum { INIT, GL16, DU4, DU, SETTLE, FAST, FINISH2, FINISH, NONE };
enum { AT_REST, AFTER_MOVING, BEFORE_MOVING };
static const box SCREEN = {0, 0, GLASS_W, GLASS_H};
#define FRAME 11.77

/* ---- DARK PAGES: all that is only for them (and one line each in frames, rule, rules, mode_of and warm) ----
 * A dark page moves with our own pulses, mode 8 told 0, and is settled with mode 8 told 3, both from tools/wave/own.py: they know the two soft greys, so
 * nothing has to be done before a movement, and settling brings the greys along. */
static int dark_frames(const glass *g, int told) { return told == 3 ? 12 : g->pushes + 1; }
static void dark_next(glass *g) {                                                     /* TO_WHITE and to_black(p) of own.py */
    g->to_white[BLACK] = FAST_W, g->to_white[FAST_B] = g->to_white[DARK] = g->to_white[LIGHT] = WHITE;
    g->to_black[WHITE] = g->to_black[LIGHT] = FAST_B, g->to_black[FAST_W] = BLACK, g->to_black[DARK] = g->pushes >= 11 ? BLACK : FAST_B;
}
/* As rule() below; -1: the same as on a light page. */
static int dark_rule(int why, int s, int w, int *next) {
    int text = w % 10 == 0, same = (w >= 16) == (s > 16), full = s == BLACK || s == WHITE;
    if (why == BEFORE_MOVING) return s == DARK || s == LIGHT ? NONE : -1;
    if (same && (s == FAST_W || s == FAST_B)) return *next = text ? w : w >= 16 ? WHITE : BLACK, SETTLE;
    return same && full && text && why == AFTER_MOVING ? *next = w, SETTLE : -1;
}

/* From which told temperature: frames of each mode, and how pale dots are finished. A2 takes them to a grey without a push (only the driver's
 * belief changes), and from there DU, told another temperature, has exactly the pushes that are missing (told, from for white, from for black).
 * desk/panel.h did the same with 15 pushes where 12 were missing; these are exact. Found by trying all, fewest frames and fewest pushes back first. */
static const struct { int told, a2, du, gc, du4; struct { int told, white, black; } step[2]; } range[] = {
    {0, 35, 73, 131, 84, {{12, 2, 10}, {21, 2, 4}}},  {3, 31, 65, 116, 75, {{21, 2, 4}, {21, 2, 22}}}, {6, 28, 57, 102, 65, {{18, 2, 8}, {43, 2, 16}}},
    {9, 24, 51, 90, 58, {{15, 2, 6}, {-1, 0, 0}}},    {12, 21, 43, 77, 49, {{27, 2, 4}, {30, 2, 4}}},  {15, 17, 37, 66, 42, {{21, 2, 4}, {43, 4, 24}}},
    {18, 15, 31, 55, 35, {{24, 4, 2}, {38, 28, 4}}},  {21, 12, 26, 46, 29, {{30, 4, 4}, {38, 2, 2}}},  {24, 10, 22, 38, 24, {{27, 2, 4}, {-1, 0, 0}}},
    {27, 10, 19, 38, 24, {{0}}}, {30, 10, 17, 38, 24, {{0}}}, {33, 10, 15, 38, 24, {{0}}}, {38, 10, 13, 38, 24, {{0}}}, {43, 10, 12, 38, 24, {{0}}}};
static int at(int told) { int i = 13; while (range[i].told > told) i--; return i; }
static int frames(const glass *g, int mode, int told) {
    if (mode == 8) return dark_frames(g, told);
    int i = at(told);
    return mode == 4 ? range[i].a2 : mode == 1 ? range[i].du : mode == 7 ? range[i].du4 : range[i].gc;
}

/* ---- from state, wanted, why: which refresh, and what the dot is then ---- */
static int rule(const glass *g, int why, int s, int w, int *next) {
    int white = w >= 16, solid = white ? WHITE : BLACK, soft = s == DARK || s == LIGHT, loose = s & 1, p;
    *next = s;
    if (s == w) return NONE;
    if (s == UNKNOWN) return *next = w == DARK ? 8 : w == LIGHT ? 22 : w, INIT;       /* the soft edges come with DU4 right after */
    if (g->own && (p = dark_rule(why, s, w, next)) >= 0) return p;
    if (why == BEFORE_MOVING) return loose || s == BLACK || s == WHITE ? NONE : (*next = solid, soft ? DU4 : DU); /* A2 cannot move greys */
    if (s == HALF_W || s == HALF_B) return *next = s == HALF_W ? WHITE : BLACK, FINISH2;
    if (loose && white != (s > 16)) return *next = (white ? g->to_white : g->to_black)[s], FAST;
    if (loose) return *next = range[at(g->told)].step[1].told < 0 ? solid : white ? HALF_W : HALF_B, FINISH;
    if (w % 10 == 0) return *next = w, DU4;                                           /* text: one of the four greys */
    if (soft) return *next = solid, DU4;
    return *next = w, GL16;
}
static void rules(glass *g) {
    static const uint8_t used[] = {0, 1, 2, 3, 4, 5, 6, 8, 10, 12, 14, 15, 16, 18, 20, 22, 24, 25, 26, 28, 29, 30, 31};
    for (int s = 0; s < 32; s++) g->to_white[s] = g->to_black[s] = s, g->shine[s] = (s >> 1) * 17;
    g->shine[UNKNOWN] = 0, g->shine[PALE_B] = g->shine[HALF_B] = 0, g->shine[HALF_W] = 255;
    if (g->own) dark_next(g);
    else g->to_white[BLACK] = PALE_W, g->to_white[PALE_B] = WHITE, g->to_black[WHITE] = PALE_B, g->to_black[PALE_W] = BLACK;
    memset(g->pass, NONE, sizeof g->pass);
    for (int why = 0; why < 3; why++)
        for (unsigned i = 0; i < sizeof used; i++)
            for (int w = 0; w <= 30; w += 2) { int n; g->pass[why][used[i]][w] = rule(g, why, used[i], w, &n), g->next[why][used[i]][w] = n; }
}
/* How pages move, decided by his eyes (22 Dec 2026, six duels at 26 degrees): a light page in A2, a dark one with our own 16 pushes.
 * A light page that rests has soft greys, and A2 moves nothing out of them. So the first moving picture takes those dots to black or white by DU4 (11, 10,
 * 17 or 4 pushes, 0.28 s, once for each movement), at the same time as A2 takes the others; and they come back by DU4 when all is finished.
 * It needs nothing loaded and works at every temperature. A page of pure black and white has no such dots: then none of this happens.
 * Another temperature or way to move changes the numbers of the unfinished states, so it waits until there are none. */
static void warm(glass *g) {
    int own = g->pushes && g->warm >= 24 && g->dark;
    if (g->jobs || (g->told == g->warm && g->own == own)) return;
    for (int i = 0; i < g->runs; i++) if (g->run[i].end > g->out.now(g->out.me)) return;
    g->told = g->warm, g->own = own, rules(g);
}

/* ---- boxes ---- */
static int area(box b) { return b.w * b.h; }
static int over(box a, box b) { return !box_empty(box_cut(a, b)); }
static int near(box a, box b) { return !box_empty(b) && over((box){a.x - 1, a.y - 1, a.w + 2, a.h + 2}, b); } /* the driver joins boxes that only touch, too */
static int inside(box in, box out) { box c = box_cut(in, out); return c.w == in.w && c.h == in.h; }
static int growth(box a, box b) { return over(a, b) ? -1 : area(box_join(a, b)) - area(a) - area(b); }
/* The cells of a pass become at most 8 boxes; empties the cells. */
static int boxes(glass *g, int pass, box b, box out[8]) {
    int n = 0;
    for (int r = b.y / GLASS_CELL_H; r * GLASS_CELL_H < b.y + b.h; r++) for (int c = b.x / GLASS_CELL_W; c * GLASS_CELL_W < b.x + b.w; c++) {
        glass_cell *l = &g->cell[pass][r][c];
        if (!l->n) continue;
        box q = {l->x0, l->y0, l->x1 - l->x0, l->y1 - l->y0};
        l->n = 0;
        int best = -1;
        for (int i = 0; i < n; i++) if (best < 0 || growth(out[i], q) < growth(out[best], q)) best = i;
        if (best >= 0 && (n == 8 || growth(out[best], q) < GLASS_JOIN)) out[best] = box_join(out[best], q);
        else out[n++] = q;
    }
    for (int i = 0; i < n; i++) for (int j = i + 1; j < n; j++) if (growth(out[i], out[j]) < GLASS_JOIN) out[i] = box_join(out[i], out[j]), out[j] = out[--n], i = -1, j = n;
    return n;
}
static void mark(glass *g, int pass, int r, int c, int y, int x0, int x1, int n) {
    glass_cell *l = &g->cell[pass][r][c];
    if (!l->n) *l = (glass_cell){x0, y, x1, y + 1, n};
    else { if (x0 < l->x0) l->x0 = x0; if (x1 > l->x1) l->x1 = x1; l->y1 = y + 1, l->n += n; }
}

/* ---- sending ---- */
/* Rule 2. All of them, not only the last: the last may have been joined with an early one and be read before those between. */
static void read_all(glass *g) {
    double s = g->out.now(g->out.me), t;
    for (int i = 0; i < g->runs; i++) {
        glass_run *r = &g->run[i];
        if (!r->unread) continue;
        g->out.taken(g->out.me, r->marker), r->unread = 0, t = g->out.now(g->out.me);
        if (t > s + 2 && r->end < t + r->length * (1 + r->waits)) r->end = t + r->length * (1 + r->waits);   /* it is only read now, so it is done later than reckoned */
    }
}
static void ready(glass *g, int mode, int told) { if (g->last_mode != mode || g->last_told != told) read_all(g); }
static void drop(glass *g, int i) { g->out.done(g->out.me, g->run[i].marker), g->run[i] = g->run[--g->runs]; }
/* The driver makes one box of this one and those of the same mode that it has not read yet, if they touch: also the dots between them. */
static box joined(const glass *g, box b, int mode, int told) {
    for (int i = 0; i < g->runs; i++) {
        const glass_run *r = &g->run[i];
        if (r->unread && r->mode == mode && r->told == told && near(b, r->b) && !inside(r->b, b)) b = box_join(b, r->b), i = -1;
    }
    return b;
}
/* How many the display holds now. One that waits for some of its dots can take two places. */
static int held(const glass *g) { int n = g->runs; for (int i = 0; i < g->runs; i++) n += g->run[i].waits; return n; }
/* Until when a refresh of this mode has to wait before it may go to this box; 0: it may go now. (Rules 3 to 5) */
static double blocked(glass *g, box b, int mode, int told, int joins) {
    double now = g->out.now(g->out.me), t = 0;
    b = joined(g, b, mode, told);
    for (int i = 0; i < g->runs; i++) {
        glass_run *r = &g->run[i];
        if (!near(b, r->b) || (r->round == g->round && !r->waits)) continue;          /* one round never sends the same dot twice */
        if (now >= r->end) { drop(g, i--); continue; }
        if (joins && (!r->waits || (r->mode == mode && r->told == told && !r->full))) continue;
        if (r->end > t) t = r->end;
    }
    for (int i = 0; held(g) > GLASS_RUNS - 3; i = 0) {                                /* no place free (finishing needs three): wait for the first that is done */
        for (int k = 1; k < g->runs; k++) if (g->run[k].end < g->run[i].end) i = k;
        if (now < g->run[i].end) return t > g->run[i].end ? t : g->run[i].end;
        drop(g, i);
    }
    return t;
}
static int send(glass *g, box b, int mode, int full, int told, unsigned behind) {
    unsigned m = g->out.send(g->out.me, b, mode, full, told);
    if (!m) return 0;
    double now = g->out.now(g->out.me), get = 5 + 27.0 * area(b) / area(SCREEN), len = frames(g, mode, told) * FRAME, start = now;
    int waits = 0;
    for (int i = 0; i < g->runs; i++) {
        glass_run *r = &g->run[i];
        int same = r->mode == mode && r->told == told;
        if (!near(b, r->b) || (r->round == g->round && r->marker != behind) || r->end <= now) continue;
        waits = 1;
        double end = same && r->end > now + get + len ? now + get + len : r->end;      /* of the same kind one moves and one waits; more are joined */
        if (end > start) start = end;
    }
    b = joined(g, b, mode, told);
    for (int k = 0; k < 2; k++) for (int i = 0; i < g->runs; i++) {                   /* all of one box waits if a part of it does */
        glass_run *r = &g->run[i];
        if (!r->unread || r->mode != mode || r->told != told || !inside(r->b, b)) continue;
        waits |= r->waits, r->waits = waits;
        if (r->end > start + get + len) start = r->end - get - len;
        r->end = start + get + len, r->b = b;
    }
    for (int i = 0; i < g->runs; i++) {                                               /* one that waits takes the newest dots, so it may have to wait for these, too */
        glass_run *r = &g->run[i];
        if (r->waits && r->mode == mode && r->told == told && near(b, r->b) && r->end < start + get + len) r->end = start + get + len;
    }
    g->run[g->runs++] = (glass_run){b, mode, full, told, g->round, waits, 1, m, start + get + len, len};
    g->last = m, g->last_mode = mode, g->last_told = told;
    if (full) read_all(g);                                                            /* joined, it would flash what lies between, too */
    return 1;
}
/* A refresh that did not go out: nobody knows now what is there. */
static void add(glass *, box, int moved, double due);
static void lost(glass *g, box b) {
    for (int y = b.y; y < b.y + b.h; y++) memset(g->state[y] + b.x, UNKNOWN, b.w);
    g->unknown = box_join(g->unknown, b), add(g, b, 0, g->out.now(g->out.me) + 500);
}

/* ---- dots ---- */
static const uint8_t look_text[16] = {0, 0, 0, 10, 10, 10, 10, 10, 20, 20, 20, 20, 20, 30, 30, 30}, look_film[16] = {0, 0, 0, 0, 0, 0, 0, 0, 30, 30, 30, 30, 30, 30, 30, 30},
    look_even[16] = {0, 2, 4, 6, 8, 8, 12, 14, 16, 18, 18, 22, 24, 26, 28, 30}, look_odd[16] = {0, 2, 4, 6, 8, 12, 12, 14, 16, 18, 22, 22, 24, 26, 28, 30};
/* What a row of the page wants, as shades of the display. */
static void wish(uint8_t *to, const uint8_t *from, int n, enum look look, int odd) {
    const uint8_t *t[2] = {look_text, look_text};
    if (look == LOOK_FILM) t[0] = t[1] = look_film;
    if (look == LOOK_PICTURE) t[odd & 1] = look_even, t[~odd & 1] = look_odd;
    int i = 0;
#ifdef NEON
    uint8x8x2_t a = {{vld1_u8(t[0]), vld1_u8(t[0] + 8)}}, b = {{vld1_u8(t[1]), vld1_u8(t[1] + 8)}};
    uint8x8_t second = vreinterpret_u8_u16(vdup_n_u16(0xFF00));
    for (; i + 16 <= n; i += 16) {
        __builtin_prefetch(from + i + 256), __builtin_prefetch(to + i + 256);
        uint8x16_t v = vshrq_n_u8(vld1q_u8(from + i), 4);
        uint8x8_t l = vget_low_u8(v), h = vget_high_u8(v);
        if (look == LOOK_PICTURE) l = vbsl_u8(second, vtbl2_u8(b, l), vtbl2_u8(a, l)), h = vbsl_u8(second, vtbl2_u8(b, h), vtbl2_u8(a, h));
        else l = vtbl2_u8(a, l), h = vtbl2_u8(a, h);
        vst1q_u8(to + i, vcombine_u8(l, h));
    }
#endif
    for (; i < n; i++) to[i] = t[i & 1][from[i] >> 4];
}
static void keep(glass *g, const uint8_t *page, int stride, box b, enum look look) {
    for (int y = b.y; y < b.y + b.h; y++) wish(g->want[y] + b.x, page + (long)y * stride + b.x, b.w, look, b.x + y);
}
#ifdef NEON
static inline uint8x8x4_t table32(const uint8_t *t) { return (uint8x8x4_t){{vld1_u8(t), vld1_u8(t + 8), vld1_u8(t + 16), vld1_u8(t + 24)}}; }
static inline uint8x16_t look32(uint8x8x4_t t, uint8x16_t i) { return vcombine_u8(vtbl4_u8(t, vget_low_u8(i)), vtbl4_u8(t, vget_high_u8(i))); }
static inline uint8x8_t nibbles(uint8x16_t same) { return vshrn_n_u16(vreinterpretq_u16_u8(vmvnq_u8(same)), 4); }   /* 4 bits for each dot that differs */
#endif
/* One stretch of the fast mode: the new states and the bytes for the glass. First and last dot that changed in *from, *to. */
static inline void fast_dots(const glass *g, const uint8_t *w, uint8_t *s, uint8_t *c, int n, int *from, int *to) {
    int i = 0, a = n, b = 0;
#ifdef NEON
    uint8x8x4_t tw = table32(g->to_white), tb = table32(g->to_black), sh = table32(g->shine);
    uint64_t m[GLASS_CELL_W / 16 + 1];
    for (; i + 16 <= n; i += 16) {
        __builtin_prefetch(s + i + 256);
        uint8x16_t ws = vld1q_u8(w + i), ss = vld1q_u8(s + i);
        uint8x16_t nx = vbslq_u8(vcgeq_u8(ws, vdupq_n_u8(16)), look32(tw, ss), look32(tb, ss));
        nx = vbslq_u8(vceqq_u8(ws, ss), ss, nx);
        vst1_u8((uint8_t *)&m[i / 16], nibbles(vceqq_u8(nx, ss)));
        vst1q_u8(s + i, nx), vst1q_u8(c + i, look32(sh, nx));
    }
    for (int k = 0; k < i / 16; k++) if (m[k]) { a = k * 16 + __builtin_ctzll(m[k]) / 4; break; }
    if (a < n) for (int k = i / 16; k-- > 0;) if (m[k]) { b = k * 16 + 16 - __builtin_clzll(m[k]) / 4; break; }
#endif
    for (; i < n; i++) {
        uint8_t nx = s[i] == w[i] ? s[i] : (w[i] >= 16 ? g->to_white : g->to_black)[s[i]];
        if (nx != s[i]) { if (i < a) a = i; b = i + 1; }
        s[i] = nx, c[i] = g->shine[nx];
    }
    *from = a, *to = b;
}
/* The fast mode for a box. page: what is wanted comes from there and is kept; 0: it is kept already. */
static void rush(glass *g, const uint8_t *page, int stride, box b, enum look look) {
    int mode = g->own ? 8 : 4, told = g->own ? 0 : g->told, n;
    for (int y = b.y; y < b.y + b.h; y++) {
        int first = GLASS_W, last = 0;
        if (page) wish(g->want[y] + b.x, page + (long)y * stride + b.x, b.w, look, b.x + y);
        for (int x = b.x, m; x < b.x + b.w; x += m) {
            int c = x / GLASS_CELL_W, f, t;
            m = (c + 1) * GLASS_CELL_W; m = (m < b.x + b.w ? m : b.x + b.w) - x;
            fast_dots(g, g->want[y] + x, g->state[y] + x, g->line + x, m, &f, &t);
            if (f >= t) continue;
            mark(g, FAST, y / GLASS_CELL_H, c, y, x + f, x + t, 1);
            if (x + f < first) first = x + f;
            last = x + t;
        }
        if (last > first) g->out.row(g->out.me, first, y, last - first, g->line + first);
    }
    box o[8];
    n = boxes(g, FAST, b, o);
    if (n > 1 && held(g) + 2 * n > GLASS_RUNS) { while (n > 1) o[0] = box_join(o[0], o[--n]); }   /* no place for so many */
    for (int i = 0; i < n; i++) if (!send(g, o[i], mode, 0, told, 0)) lost(g, o[i]);
}
#ifdef NEON
/* The tables pass and next for 16 dots at once, where they are simple: not for a box with unknown dots, not before a movement, not after one on a dark page. */
typedef struct { uint8x8x4_t pass[2], next[2]; } quick;                               /* [light or dark wanted], for the unfinished states */
static int quick_open(const glass *g, quick *q, box b, int why) {
    uint8_t t[4][32];
    if (why == BEFORE_MOVING || (why == AFTER_MOVING && g->own) || over(g->unknown, b)) return 0;
    for (int i = 0; i < 32; i++) for (int l = 0; l < 2; l++) t[l][i] = g->pass[why][i][l ? 30 : 0], t[2 + l][i] = g->next[why][i][l ? 30 : 0];
    for (int l = 0; l < 2; l++) q->pass[l] = table32(t[l]), q->next[l] = table32(t[2 + l]);
    return 1;
}
static inline uint8x16_t is(uint8x16_t v, int n) { return vceqq_u8(v, vdupq_n_u8(n)); }
/* Which pass takes each dot (0xFF: none, it is right), and what it is then. */
static inline uint8x16_t quick_pass(const quick *q, uint8x16_t w, uint8x16_t s, int loose, uint8x16_t *next) {
    uint8x16_t white = vcgeq_u8(w, vdupq_n_u8(16)), solid = vandq_u8(white, vdupq_n_u8(WHITE)), soft = vorrq_u8(is(s, DARK), is(s, LIGHT));
    uint8x16_t text = vorrq_u8(vorrq_u8(is(w, BLACK), is(w, WHITE)), vorrq_u8(is(w, DARK), is(w, LIGHT)));
    uint8x16_t p = vbslq_u8(vorrq_u8(text, soft), vdupq_n_u8(DU4), vdupq_n_u8(GL16)), n = vbslq_u8(vbicq_u8(soft, text), solid, w);
    if (loose) {
        uint8x16_t odd = vtstq_u8(s, vdupq_n_u8(1)), lp = vbslq_u8(white, look32(q->pass[1], s), look32(q->pass[0], s)), ln = vbslq_u8(white, look32(q->next[1], s), look32(q->next[0], s));
        ln = vbslq_u8(vandq_u8(is(lp, SETTLE), text), w, ln);
        p = vbslq_u8(odd, lp, p), n = vbslq_u8(odd, ln, n);
    }
    *next = n;
    return vorrq_u8(p, vceqq_u8(w, s));
}
static inline int sum(uint8x16_t v) { uint64x2_t a = vpaddlq_u32(vpaddlq_u16(vpaddlq_u8(v))); return vgetq_lane_u64(a, 0) + vgetq_lane_u64(a, 1); }
static inline int any(uint8x16_t v) { return vget_lane_u64(vreinterpret_u64_u8(vorr_u8(vget_low_u8(v), vget_high_u8(v))), 0) != 0; }
static inline uint64_t where(uint8x16_t mask) { return vget_lane_u64(vreinterpret_u64_u8(vshrn_n_u16(vreinterpretq_u16_u8(mask), 4)), 0); }
#endif
/* Looks at every dot of a box that is not as wanted: which refresh takes it on? Marks the cells, counts the dots of each. Returns 1 if they need more than this round.
 * turned: how many go from light to dark or back. */
static int scan(glass *g, box b, int why, int count[NONE + 1], int *turned) {
    int more = 0;
    memset(count, 0, (NONE + 1) * sizeof *count), *turned = 0;
#ifdef NEON
    quick q;
    int fast = quick_open(g, &q, b, why);
#endif
    for (int y = b.y; y < b.y + b.h; y++)
        for (int x = b.x, m; x < b.x + b.w; x += m) {
            int c = x / GLASS_CELL_W, lo[NONE + 1], hi[NONE + 1], n[NONE + 1], some = 0;
            m = (c + 1) * GLASS_CELL_W; m = (m < b.x + b.w ? m : b.x + b.w) - x;
            const uint8_t *w = g->want[y] + x, *s = g->state[y] + x;
            int i = 0;
#ifdef NEON
            uint8x16_t d = vdupq_n_u8(0), l = d;
            __builtin_prefetch(w + 192), __builtin_prefetch(s + 192), __builtin_prefetch(w + 224), __builtin_prefetch(s + 224);
            for (; i + 16 <= m; i += 16) { uint8x16_t v = vld1q_u8(s + i); d = vorrq_u8(d, veorq_u8(vld1q_u8(w + i), v)), l = vorrq_u8(l, v); }
            if (!i || !any(d)) { if (i == m) continue; }
            else if (!fast) i = 0;
            else {
                int loose = any(vandq_u8(l, vdupq_n_u8(1)));
                uint8x16_t sums[NONE], turn = vdupq_n_u8(0), rest = turn;
                some = 1, memset(n, 0, sizeof n);
                for (int p = GL16; p < NONE; p++) sums[p] = turn;
                for (int k = 0; k + 16 <= m; k += 16) {
                    uint8x16_t ws = vld1q_u8(w + k), ss = vld1q_u8(s + k), nx, ps = quick_pass(&q, ws, ss, loose, &nx), hit;
                    rest = vorrq_u8(rest, vbicq_u8(veorq_u8(nx, ws), is(ps, 0xFF)));
                    turn = vsubq_u8(turn, vandq_u8(is(ps, DU4), veorq_u8(vcgeq_u8(ws, vdupq_n_u8(16)), vcgeq_u8(ss, vdupq_n_u8(16)))));
                    for (int p = GL16; p < (loose ? NONE : DU); p++) {
                        uint64_t a;
                        sums[p] = vsubq_u8(sums[p], hit = is(ps, p));
                        if (!(a = where(hit))) continue;
                        if (!n[p]) n[p] = 1, lo[p] = k + __builtin_ctzll(a) / 4;
                        hi[p] = k + 16 - __builtin_clzll(a) / 4;
                    }
                }
                more |= any(rest), *turned += sum(turn);
                for (int p = GL16; p < NONE; p++) if (n[p]) n[p] = sum(sums[p]);
            }
#endif
            for (; i < m; i++) {
                if (w[i] == s[i]) continue;
                int p = g->pass[why][s[i]][w[i]], k = g->next[why][s[i]][w[i]];
                if (!some) some = 1, memset(n, 0, sizeof n);
                if (!n[p]++) lo[p] = i;
                hi[p] = i + 1, more |= k != w[i], *turned += p == DU4 && (s[i] >= 16) != (w[i] >= 16);
            }
            if (some) for (int p = 0; p < NONE; p++) if (n[p]) mark(g, p, y / GLASS_CELL_H, c, y, x + lo[p], x + hi[p], n[p]), count[p] += n[p];
        }
    return more;
}
/* One pass over a box: its dots, then the refresh. */
static void rows(glass *g, box b, int why, int pass, int step, int silent) {
#ifdef NEON
    quick q;
    int fast = quick_open(g, &q, b, why);
    uint8_t grey[32];
    memcpy(grey, g->shine, 32), grey[PALE_W] = grey[HALF_W] = range[at(g->told)].step[step].white / 2 * 17, grey[PALE_B] = grey[HALF_B] = range[at(g->told)].step[step].black / 2 * 17;
    uint8x8x4_t sh = table32(g->shine), way = table32(grey);
#endif
    for (int y = b.y; y < b.y + b.h; y++) {
        uint8_t *w = g->want[y] + b.x, *s = g->state[y] + b.x, *c = g->line;
        int first = b.w, last = 0, i = 0;
        for (; i < b.w; i++) {
#ifdef NEON
            if (i + 16 <= b.w) {
                uint8x16_t ws = vld1q_u8(w + i), ss = vld1q_u8(s + i), nx, hit;
                uint64_t a;
                if (fast) {
                    hit = is(quick_pass(&q, ws, ss, pass > DU, &nx), pass);
                    if (pass <= DU) hit = vbicq_u8(hit, vtstq_u8(ss, vdupq_n_u8(1)));
                    if ((a = where(hit))) {
                        if (first == b.w) first = i + __builtin_ctzll(a) / 4;
                        last = i + 16 - __builtin_clzll(a) / 4;
                        if (!silent) {
                            vst1q_u8(s + i, vbslq_u8(hit, nx, ss));
                            uint8x16_t soft = vandq_u8(hit, vorrq_u8(is(nx, DARK), is(nx, LIGHT)));
                            int k = pass == GL16 ? 2 : any(soft);
                            if (k) g->cell[NONE][y / GLASS_CELL_H][(b.x + i) / GLASS_CELL_W].n |= k, g->cell[NONE][y / GLASS_CELL_H][(b.x + i + 15) / GLASS_CELL_W].n |= k;
                        }
                    }
                }
                if (fast || !any(veorq_u8(ws, ss))) { i += 15; continue; }
            }
#endif
            for (int e = i + 16 < b.w ? i + 16 : b.w; i < e; i++) {
                if (w[i] == s[i] || g->pass[why][s[i]][w[i]] != pass) continue;
                int k = g->next[why][s[i]][w[i]];
                if (i < first) first = i;
                last = i + 1;
                if (silent) continue;                                                 /* its state stays, its grey is put in below */
                if (s[i] = k, k && k != WHITE && !(k & 1)) g->cell[NONE][y / GLASS_CELL_H][(b.x + i) / GLASS_CELL_W].n |= k == DARK || k == LIGHT ? 1 : 2;
            }
            i--;
        }
        if (last <= first) continue;
        i = first;
        if (silent) {
            int a = at(g->told);
#ifdef NEON
            for (uint8x16_t nx; fast && i + 16 <= last; i += 16) {
                uint8x16_t ws = vld1q_u8(w + i), ss = vld1q_u8(s + i);
                vst1q_u8(c + i, vbslq_u8(is(quick_pass(&q, ws, ss, 1, &nx), pass), look32(way, ss), look32(sh, ss)));
            }
#endif
            for (; i < last; i++) c[i] = w[i] != s[i] && g->pass[why][s[i]][w[i]] == pass ? (s[i] > 16 ? range[a].step[step].white : range[a].step[step].black) / 2 * 17 : g->shine[s[i]];
        }
#ifdef NEON
        for (; i + 16 <= last; i += 16) vst1q_u8(c + i, look32(sh, vld1q_u8(s + i)));
#endif
        for (; i < last; i++) c[i] = g->shine[s[i]];
        g->out.row(g->out.me, b.x + first, y, last - first, c + first);
    }
}
/* The driver's mode and temperature for a pass; for the two finishing ones that of their first part, the way to a grey: told 26 it is the shortest. */
static int mode_of(const glass *g, int pass, int *told) {
    static const uint8_t mode[] = {[INIT] = 2, [GL16] = 5, [DU4] = 7, [DU] = 1, [SETTLE] = 8, [FAST] = 4, [FINISH2] = 4, [FINISH] = 4};
    *told = pass == FINISH || pass == FINISH2 ? 26 : pass == SETTLE ? 3 : pass == FAST && g->own ? 0 : g->told;
    return pass == FAST && g->own ? 8 : mode[pass];
}
static void paint(glass *g, box b, int why, int pass, int full) {
    int told, mode = mode_of(g, pass, &told), ok = 1;
    unsigned behind = 0;
    if (pass == FINISH || pass == FINISH2) {
        int step = pass == FINISH2;
        rows(g, b, why, pass, step, 1);
        ok = send(g, b, mode, 0, told, 0), behind = g->last, mode = 1, told = range[at(g->told)].step[step].told;
        ready(g, mode, told);
    }
    rows(g, b, why, pass, 0, 0);
    if (!ok || !send(g, b, mode, full, told, behind)) lost(g, b);
}

/* ---- jobs ---- */
static void leave(glass *g, int i) { g->job[i] = g->job[--g->jobs]; }
/* A part that has to be finished. What moves in one place is one job; a page that rests takes over what is unfinished inside it. */
static void add(glass *g, box b, int moved, double due) {
    int fast = 0;
    box all = b;
    for (int i = 0; i < g->jobs; i++) {
        glass_job *j = &g->job[i];
        if (!(moved ? j->moved && near(b, j->b) : inside(j->b, b) || (!j->moved && near(b, j->b)))) continue;
        b = box_join(b, j->b), fast |= moved && j->fast && !inside(j->b, all), leave(g, i), i = -1;
    }
    if (g->jobs == GLASS_JOBS) {
        int k = 0;
        for (int i = 1; i < g->jobs; i++) if (growth(b, g->job[i].b) < growth(b, g->job[k].b)) k = i;
        b = box_join(b, g->job[k].b), moved = moved && g->job[k].moved, leave(g, k);
    }
    g->job[g->jobs++] = (glass_job){b, due, fast && moved, moved, 0};
}
static void back(glass *g, glass_job j) { if (g->jobs < GLASS_JOBS) g->job[g->jobs++] = j; else add(g, j.b, j.moved, j.due); }
static int cap(int r, int c) {                                                        /* so many changed dots make one change of a place */
    int w = GLASS_W - c * GLASS_PLACE, h = GLASS_H - r * GLASS_PLACE;
    return ((w < GLASS_PLACE ? w : GLASS_PLACE) * (h < GLASS_PLACE ? h : GLASS_PLACE) + 15) / 16;
}
static int limit(const glass *g, int r, int c) { return (g->dark ? GLASS_CHANGES_DARK : GLASS_CHANGES) * cap(r, c); }
/* What a change wears out. A page of letters counts once, a letter as much as it has dots; pictures clean up after themselves. */
static void wear(glass *g, box b, int turned) {
    int full = 0;
    for (int r = b.y / GLASS_PLACE; r * GLASS_PLACE < b.y + b.h; r++) for (int c = b.x / GLASS_PLACE; c * GLASS_PLACE < b.x + b.w; c++) {
        int n = 0;
        box q = box_cut(b, (box){c * GLASS_PLACE, r * GLASS_PLACE, GLASS_PLACE, GLASS_PLACE});
        for (int y = q.y / GLASS_CELL_H; y * GLASS_CELL_H < q.y + q.h; y++) for (int x = q.x / GLASS_CELL_W; x * GLASS_CELL_W < q.x + q.w; x++)
            n += g->cell[DU4][y][x].n + g->cell[SETTLE][y][x].n + g->cell[FINISH][y][x].n;
        g->worn[r][c] += n < cap(r, c) ? n : cap(r, c), full |= g->worn[r][c] >= limit(g, r, c);
    }
    if (full) for (int r = 0; r < GLASS_PROWS; r++) for (int c = 0; c < GLASS_PCOLS; c++)
        if (g->worn[r][c] * 2 >= limit(g, r, c)) g->flash = box_join(g->flash, box_cut(SCREEN, (box){c * GLASS_PLACE, r * GLASS_PLACE, GLASS_PLACE, GLASS_PLACE}));
    if (turned * 2 >= area(SCREEN)) g->flash = SCREEN;                                 /* light and dark changed places */
}
/* One round for a part that rests. Returns when to come back, 0: it is finished. */
static double work(glass *g, glass_job *j) {
    int count[NONE + 1], turned, why = j->moved ? AFTER_MOVING : AT_REST, kinds = 0, half = 0, missed = 0;
    double wait = 0, now = g->out.now(g->out.me);
    box b = j->b, o[8];
    g->round++;
    int more = scan(g, b, why, count, &turned);
    if (!j->counted && !count[INIT]) j->counted = 1, wear(g, b, turned);
    for (int p = 0; p < NONE; p++) kinds += !!count[p];
    for (int p = 0; p < NONE; p++) {
        if (!count[p]) continue;
        int n = boxes(g, p, b, o), full = p == INIT || (p == GL16 && kinds == 1);      /* full refreshes all dots of its box, so they must all stand still */
        if ((p != INIT && count[INIT]) || (p == FINISH && half)) { more = 1; continue; }
        for (int i = 0; i < n; i++) {
            int told, mode = mode_of(g, p, &told);
            ready(g, mode, told);                                                      /* first, because it may show that something is late */
            double t = blocked(g, o[i], mode, told, p == DU4 || p == FAST);
            if (t > wait) wait = t;
            if (t > 0) missed = 1;
            else paint(g, o[i], why, p, full), half |= p == FINISH2;
        }
    }
    if (count[INIT] && !missed) {
        if (inside(g->unknown, b)) g->unknown = (box){0, 0, 0, 0};
        if (inside(g->flash, b)) g->flash = (box){0, 0, 0, 0};                         /* that was one */
    }
    if (missed) return wait;
    if (!more) return 0;
    for (int i = 0; i < g->runs; i++) if (g->run[i].round == g->round && g->run[i].end > wait) wait = g->run[i].end;
    return wait > now ? wait : now + 50;
}
/* The fast mode for a part that moves. page as in rush(). Returns until when it has to wait, 0: it is sent. */
static double move(glass *g, const uint8_t *page, int stride, box b, enum look look) {
    int soft = 0, mask = g->own ? 2 : 3;
    g->round++;
    for (int r = b.y / GLASS_CELL_H; r * GLASS_CELL_H < b.y + b.h; r++) for (int c = b.x / GLASS_CELL_W; c * GLASS_CELL_W < b.x + b.w; c++) soft |= g->cell[NONE][r][c].n & mask;
    if (soft) {
        int count[NONE + 1], turned, missed = 0; box o[8];
        if (page) keep(g, page, stride, b, look), page = 0;
        scan(g, b, BEFORE_MOVING, count, &turned);
        for (int p = DU4; p <= DU; p++) for (int i = 0, n = count[p] ? boxes(g, p, b, o) : 0; i < n; i++)
            if (ready(g, p == DU4 ? 7 : 1, g->told), blocked(g, o[i], p == DU4 ? 7 : 1, g->told, p == DU4) > 0) missed = 1; /* the next picture takes them along */
            else paint(g, o[i], BEFORE_MOVING, p, 0);
        if (!missed) for (int r = 0; r < GLASS_ROWS; r++) for (int c = 0; c < GLASS_COLS; c++)
            if (inside(box_cut(SCREEN, (box){c * GLASS_CELL_W, r * GLASS_CELL_H, GLASS_CELL_W, GLASS_CELL_H}), b)) g->cell[NONE][r][c].n &= ~mask;
    }
    int told, mode = mode_of(g, FAST, &told);
    ready(g, mode, told);
    double t = blocked(g, b, mode, told, 1);
    if (t > 0) { if (page) keep(g, page, stride, b, look); return t; }
    rush(g, page, stride, b, look);
    return 0;
}

/* ---- what the others call ---- */
int glass_open(glass *g, const glass_out *out, int own) {
    int bad = own && (own < 10 || own > 17);
    memset(g, 0, sizeof *g);
    g->out = *out, g->pushes = bad ? 0 : own, g->told = -1, g->warm = 18, g->moved = -1e18, g->unknown = SCREEN;
    memset(g->state, UNKNOWN, sizeof g->state), memset(g->want, WHITE, sizeof g->want);
    warm(g);
    return bad ? -1 : 0;
}
void glass_show(glass *g, const uint8_t *page, int stride, box b, enum look look, int moving) {
    b = box_cut(b, SCREEN);
    if (box_empty(b)) return;
    double now = g->out.now(g->out.me);
    int fast = (moving || look == LOOK_FILM || look == LOOK_PRESS) && !over(b, g->unknown);   /* films: their own way (several refreshes under way at once) begins here one day */
    warm(g);
    if (g->dark_new) g->flash = SCREEN, g->dark_new = 0;
    if (!fast) {
        keep(g, page, stride, b, look), add(g, b, 0, now);
        glass_job j = g->job[--g->jobs];
        j.due = work(g, &j);
        if (j.due > 0) back(g, j);
        return;
    }
    if (look != LOOK_PRESS) g->moved = now;
    double t = move(g, page, stride, b, look);
    add(g, b, 1, t > 0 ? t : now + (g->own ? GLASS_REST_OWN : GLASS_REST_A2));
    glass_job *j = &g->job[g->jobs - 1];
    if (j->fast && t <= 0) j->due = now;                                              /* another part of it still waits for its picture */
    j->fast |= t > 0;
}
/* The flash goes when nothing is unfinished and all stands still. */
static double flash_at(const glass *g) {
    double t = g->moved + GLASS_QUIET;
    if (g->jobs || box_empty(g->flash) || over(g->flash, g->unknown)) return 1e18;       /* unknown dots: the first page brings a flash with it */
    for (int i = 0; i < g->runs; i++) if (near(g->flash, g->run[i].b) && g->run[i].end > t) t = g->run[i].end;
    return t;
}
double glass_next(const glass *g) {
    double t = flash_at(g);
    for (int i = 0; i < g->jobs; i++) if (g->job[i].due < t) t = g->job[i].due;
    return t;
}
void glass_turn(glass *g) {
    double now = g->out.now(g->out.me);
    for (int left = g->jobs; left > 0; left--) {
        int i = 0;
        for (int k = 1; k < g->jobs; k++) if (g->job[k].due < g->job[i].due) i = k;
        if (!g->jobs || g->job[i].due > now) break;
        glass_job j = g->job[i];
        leave(g, i);
        double t = j.fast ? move(g, 0, 0, j.b, LOOK_TEXT) : work(g, &j);
        if (j.fast) j.fast = t > 0, j.due = t > 0 ? t : now + (g->own ? GLASS_REST_OWN : GLASS_REST_A2);
        else if (t > 0) j.due = t; else continue;
        back(g, j);
    }
    if (flash_at(g) > now) return;
    warm(g), g->round++;
    ready(g, 2, g->told);
    if (blocked(g, g->flash, 2, g->told, 0) > 0) return;
    box b = g->flash;
    g->flash = (box){0, 0, 0, 0};
    for (int r = 0; r < GLASS_PROWS; r++) for (int c = 0; c < GLASS_PCOLS; c++) if (inside(box_cut(SCREEN, (box){c * GLASS_PLACE, r * GLASS_PLACE, GLASS_PLACE, GLASS_PLACE}), b)) g->worn[r][c] = 0;
    if (!send(g, b, 2, 1, g->told, 0)) lost(g, b);
}
void glass_flash(glass *g) { g->flash = SCREEN, g->moved = -1e18, glass_turn(g); }
/* The ink gets the sensor's degrees less 2, so rather a little more than it needs; above 26 nothing gets faster. Without a sensor, or with one that
 * cannot be right: 18, what the driver takes by itself (desk/panel.h, measured at 32 degrees). */
void glass_warm(glass *g, int c) { g->warm = c >= 60 || c < -30 ? 18 : c >= 28 ? 26 : c > 2 ? c - 2 : 0; }
void glass_dark(glass *g, int on) { if (g->dark != !!on) g->dark = !!on, g->dark_new = 1; }
