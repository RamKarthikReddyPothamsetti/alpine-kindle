/* glass_dots.c: everything that looks at single bytes. A page has 1.5 million of them, and the Kindle needs it done
 * in a few milliseconds.
 *
 * So each loop over dots is there twice: NAME_plain says what is done, NAME_neon does the same for 16 dots at once
 * and leaves the rest of the row to NAME_plain. glass_dots_test.c runs both on the same dots. To understand the file,
 * read only the plain ones.
 *
 * NEON in short: a uint8x16_t is 16 bytes; a comparison gives 0xFF or 0 in each; vbslq_u8(mask, a, b) is mask ? a : b
 * in each; vtbl looks up bytes in a table of 32. Moving a result back to the ordinary part of the processor is slow
 * on this chip, so it is done as seldom as possible. */
#include <string.h>
#include "glass_inside.h"

#if defined(__ARM_NEON) && !defined(GLASS_PLAIN)
#include <arm_neon.h>
#define NEON 1
#define BEST(name) name##_neon
#else
#define BEST(name) name##_plain
#endif

/* The first and the last dot (not included) that something was done to; to 0: none. */
typedef struct { int from, to; } span;
static inline void widen(span *s, int from, int to) {
    if (!s->to) s->from = from;
    s->to = to;
}

#ifdef NEON
static inline uint8x16_t is(uint8x16_t v, int n) { return vceqq_u8(v, vdupq_n_u8(n)); }
static inline uint8x16_t light(uint8x16_t v) { return vcgeq_u8(v, vdupq_n_u8(16)); }
static inline uint64_t bits_of(uint8x8_t v) { return vget_lane_u64(vreinterpret_u64_u8(v), 0); }
static inline int any(uint8x16_t v) { return bits_of(vorr_u8(vget_low_u8(v), vget_high_u8(v))) != 0; }
static inline int sum(uint8x16_t v) {
    uint64x2_t two = vpaddlq_u32(vpaddlq_u16(vpaddlq_u8(v)));
    return vgetq_lane_u64(two, 0) + vgetq_lane_u64(two, 1);
}
static inline uint8x8x4_t table32(const uint8_t *t) {
    return (uint8x8x4_t){{vld1_u8(t), vld1_u8(t + 8), vld1_u8(t + 16), vld1_u8(t + 24)}};
}
static inline uint8x16_t look_up(uint8x8x4_t t, uint8x16_t i) {
    return vcombine_u8(vtbl4_u8(t, vget_low_u8(i)), vtbl4_u8(t, vget_high_u8(i)));
}
/* A mask of 16 bytes as 64 bits, 4 for each: the lowest and the highest bit tell the first and the last dot. */
static inline uint8x8_t as_bits(uint8x16_t mask) { return vshrn_n_u16(vreinterpretq_u16_u8(mask), 4); }
static inline void widen_neon(span *s, int i, uint64_t bits) {
    if (bits) widen(s, i + __builtin_ctzll(bits) / 4, i + 16 - __builtin_clzll(bits) / 4);
}
#endif

/* ---- from the bytes of a page to the shades it wants ---- */
/* even, odd: for each of 16 greys the shade, for even and odd places in the row. */
static void shades_plain(uint8_t *to, const uint8_t *from, int i, int n, const uint8_t *even, const uint8_t *odd) {
    for (; i < n; i++) to[i] = (i & 1 ? odd : even)[from[i] >> 4];
}
#ifdef NEON
static void shades_neon(uint8_t *to, const uint8_t *from, int i, int n, const uint8_t *even, const uint8_t *odd) {
    const uint8x8x2_t t_even = {{vld1_u8(even), vld1_u8(even + 8)}};
    const uint8x8x2_t t_odd = {{vld1_u8(odd), vld1_u8(odd + 8)}};
    const uint8x8_t at_odd = vreinterpret_u8_u16(vdup_n_u16(0xFF00));
    for (; i + 16 <= n; i += 16) {
        __builtin_prefetch(from + i + 256);
        __builtin_prefetch(to + i + 256);
        uint8x16_t grey = vshrq_n_u8(vld1q_u8(from + i), 4);
        uint8x8_t left = vtbl2_u8(t_even, vget_low_u8(grey));
        uint8x8_t right = vtbl2_u8(t_even, vget_high_u8(grey));
        if (even != odd) {
            left = vbsl_u8(at_odd, vtbl2_u8(t_odd, vget_low_u8(grey)), left);
            right = vbsl_u8(at_odd, vtbl2_u8(t_odd, vget_high_u8(grey)), right);
        }
        vst1q_u8(to + i, vcombine_u8(left, right));
    }
    shades_plain(to, from, i, n, even, odd);
}
#endif
static void keep_row(glass *g, glass_page page, box b, int y) {
    static const uint8_t text[16] = {0, 0, 0, 10, 10, 10, 10, 10, 20, 20, 20, 20, 20, 30, 30, 30};
    static const uint8_t film[16] = {0, 0, 0, 0, 0, 0, 0, 0, 30, 30, 30, 30, 30, 30, 30, 30};
    /* Pictures may not have 10 and 20 (enum state says why): a chessboard of 8 and 12, or 18 and 22, looks the same. */
    static const uint8_t picture[2][16] = {
        {0, 2, 4, 6, 8,  8, 12, 14, 16, 18, 18, 22, 24, 26, 28, 30},
        {0, 2, 4, 6, 8, 12, 12, 14, 16, 18, 22, 22, 24, 26, 28, 30},
    };
    const uint8_t *even = page.look == LOOK_FILM ? film : text, *odd = even;
    if (page.look == LOOK_PICTURE) even = picture[(b.x + y) & 1], odd = picture[(b.x + y + 1) & 1];
    BEST(shades)(g->want[y] + b.x, page.dots + (long)y * page.stride + b.x, 0, b.w, even, odd);
}
void glass_keep(glass *g, glass_page page, box b) {
    for (int y = b.y; y < b.y + b.h; y++) keep_row(g, page, b, y);
}

/* Is there a grey in this box that the fast mode cannot move? The compiler makes both loops fast enough by itself. */
int glass_greys_in(const glass *g, box b) {
    uint8_t soft = 0, other = 0, half = 0;
    for (int y = b.y; y < b.y + b.h; y++) {
        const uint8_t *s = g->state[y];
        for (int x = b.x; x < b.x + b.w; x++) {
            soft |= (s[x] == DARK) | (s[x] == LIGHT);
            half |= (s[x] == HALF_BLACK) | (s[x] == HALF_WHITE);
            other |= !(s[x] & 1) & (s[x] != BLACK) & (s[x] != WHITE) & (s[x] != DARK) & (s[x] != LIGHT);
        }
    }
    return (soft ? SOFT_GREYS : 0) | (other ? PICTURE_GREYS : 0) | (half ? HALF_DOTS : 0);
}
/* A soft grey that a moving page wants as it is: the next picture will not. So it is to go with the others. */
void glass_loosen(glass *g, box b) {
    for (int y = b.y; y < b.y + b.h; y++) {
        const uint8_t *s = g->state[y];
        uint8_t *w = g->want[y];
        for (int x = b.x; x < b.x + b.w; x++) w[x] = s[x] == w[x] && s[x] == DARK ? BLACK : s[x] == w[x] && s[x] == LIGHT ? WHITE : w[x];
    }
}

/* ---- cells ---- */
/* A row is looked at in stretches that end where a cell ends: how long is the one from x on? */
static inline int stretch(int x, box b) {
    int end = (x / GLASS_CELL_W + 1) * GLASS_CELL_W, right = b.x + b.w;
    return (end < right ? end : right) - x;
}
/* n dots of this row, all of them between x0 and x1, belong to a pass. Rows come from top to bottom. */
static inline void mark(glass *g, int pass, int y, int x0, int x1, int n) {
    glass_cell *cell = &g->cell[pass][y / GLASS_CELL_H][x0 / GLASS_CELL_W];
    if (!cell->n) {
        *cell = (glass_cell){x0, y, x1, y + 1, n};
        return;
    }
    if (x0 < cell->x0) cell->x0 = x0;
    if (x1 > cell->x1) cell->x1 = x1;
    cell->y1 = y + 1;
    cell->n += n;
}

/* ---- from states to the bytes in the frame buffer ---- */
static void codes_plain(uint8_t *codes, const uint8_t *state, int i, int n, const uint8_t *shine) {
    for (; i < n; i++) codes[i] = shine[state[i]];
}
#ifdef NEON
static void codes_neon(uint8_t *codes, const uint8_t *state, int i, int n, const uint8_t *shine) {
    const uint8x8x4_t t = table32(shine);
    for (; i + 16 <= n; i += 16) vst1q_u8(codes + i, look_up(t, vld1q_u8(state + i)));
    codes_plain(codes, state, i, n, shine);
}
#endif

/* ---- fast refreshes ---- */
/* Takes a stretch to where the fast mode takes it: new states, and their bytes. Says what changed. */
static inline void fast_plain(const glass *g, const uint8_t *want, uint8_t *state, uint8_t *codes, int i, int n,
                              span *changed) {
    for (; i < n; i++) {
        int s = state[i];
        if (s != want[i]) s = (is_light(want[i]) ? g->to_white : g->to_black)[s];
        if (s != state[i]) widen(changed, i, i + 1);
        state[i] = s;
        codes[i] = g->shine[s];
    }
}
#ifdef NEON
static inline void fast_neon(const glass *g, const uint8_t *want, uint8_t *state, uint8_t *codes, int i, int n,
                             span *changed) {
    const uint8x8x4_t to_white = table32(g->to_white), to_black = table32(g->to_black);
    const uint8x8x4_t shine = table32(g->shine);
    /* by way of memory: that is faster than from register to register */
    uint64_t bits[GLASS_CELL_W / 16 + 1];
    int blocks = 0;
    for (; i + 16 <= n; i += 16) {
        __builtin_prefetch(state + i + 256);
        uint8x16_t w = vld1q_u8(want + i), s = vld1q_u8(state + i);
        uint8x16_t next = vbslq_u8(light(w), look_up(to_white, s), look_up(to_black, s));
        next = vbslq_u8(vceqq_u8(w, s), s, next);
        vst1_u8((uint8_t *)&bits[blocks++], as_bits(vmvnq_u8(vceqq_u8(next, s))));
        vst1q_u8(state + i, next);
        vst1q_u8(codes + i, look_up(shine, next));
    }
    for (int k = 0; k < blocks; k++) widen_neon(changed, k * 16, bits[k]);
    fast_plain(g, want, state, codes, i, n, changed);
}
#endif
void glass_fast_rows(glass *g, glass_page page, box b) {
    for (int y = b.y; y < b.y + b.h; y++) {
        span row = {0, 0};
        if (page.dots) keep_row(g, page, b, y);
        for (int x = b.x, n; x < b.x + b.w; x += n) {
            span changed = {0, 0};
            n = stretch(x, b);
            BEST(fast)(g, g->want[y] + x, g->state[y] + x, g->line + x, 0, n, &changed);
            if (!changed.to) continue;
            mark(g, FAST, y, x + changed.from, x + changed.to, 1);
            widen(&row, x + changed.from, x + changed.to);
        }
        if (row.to) g->out.row(g->out.me, row.from, y, row.to - row.from, g->line + row.from);
    }
}

/* ---- all other refreshes: which pass takes a dot on? ---- */
/* The tables of glass_rules.c for one reason. NEON cannot look up in tables of 32 x 32, but most of them can be said
 * in a few comparisons; only the unfinished states need a table, and for those only the side matters that is wanted,
 * light or dark. */
typedef struct {
    const uint8_t (*pass)[32], (*next)[32];                   /* [state][wanted] */
#ifdef NEON
    int simple;                                               /* it can be said that way */
    uint8x8x4_t odd_pass[2], odd_next[2];                     /* [light wanted][state] */
#endif
} ways;
static ways ways_for(const glass *g, box b, int why) {
    ways t = {.pass = g->pass[why], .next = g->next[why]};
#ifdef NEON
    t.simple = why != BEFORE_MOVING && !(why == AFTER_MOVING && g->own) && !overlap(g->unknown, b);
    for (int l = 0; l < 2; l++) {
        uint8_t pass[32], next[32];
        for (int s = 0; s < 32; s++) pass[s] = t.pass[s][l * WHITE], next[s] = t.next[s][l * WHITE];
        t.odd_pass[l] = table32(pass), t.odd_next[l] = table32(next);
    }
#else
    (void)b;
#endif
    return t;
}
#ifdef NEON
/* The pass of each dot (0xFF: it is right already), and its state after that. Only if the ways are simple. odd: there
 * may be unfinished dots. */
static inline uint8x16_t passes_of(const ways *t, uint8x16_t w, uint8x16_t s, int odd, uint8x16_t *next) {
    uint8x16_t soft = vorrq_u8(is(s, DARK), is(s, LIGHT));
    uint8x16_t text = vorrq_u8(vorrq_u8(is(w, BLACK), is(w, WHITE)), vorrq_u8(is(w, DARK), is(w, LIGHT)));
    uint8x16_t solid = vandq_u8(light(w), vdupq_n_u8(WHITE));
    uint8x16_t pass = vbslq_u8(vorrq_u8(text, soft), vdupq_n_u8(DU4), vdupq_n_u8(GL16));
    *next = vbslq_u8(vbicq_u8(soft, text), solid, w);
    if (odd) {
        uint8x16_t unfinished = vtstq_u8(s, vdupq_n_u8(1));
        uint8x16_t p = vbslq_u8(light(w), look_up(t->odd_pass[1], s), look_up(t->odd_pass[0], s));
        uint8x16_t n = vbslq_u8(light(w), look_up(t->odd_next[1], s), look_up(t->odd_next[0], s));
        n = vbslq_u8(vandq_u8(is(p, SETTLE), text), w, n);
        pass = vbslq_u8(unfinished, p, pass);
        *next = vbslq_u8(unfinished, n, *next);
    }
    return vorrq_u8(pass, vceqq_u8(w, s));
}
#endif

/* A first look at a stretch: is there anything to do? */
enum { DIFFERENT = 1, UNFINISHED = 2 };
static inline int glance_plain(const uint8_t *want, const uint8_t *state, int i, int n) {
    int all = 0, odd = 0;
    for (; i < n; i++) all |= want[i] ^ state[i], odd |= state[i] & 1;
    return (all ? DIFFERENT : 0) | (odd ? UNFINISHED : 0);
}
#ifdef NEON
static inline int glance_neon(const uint8_t *want, const uint8_t *state, int i, int n) {
    uint8x16_t all = vdupq_n_u8(0), odd = all;
    for (int ahead = 192; ahead <= 224; ahead += 32) {        /* a line of the processor's memory has 32 bytes */
        __builtin_prefetch(want + ahead);
        __builtin_prefetch(state + ahead);
    }
    for (; i + 16 <= n; i += 16) {
        uint8x16_t s = vld1q_u8(state + i);
        all = vorrq_u8(all, veorq_u8(vld1q_u8(want + i), s));
        odd = vorrq_u8(odd, s);
    }
    int rest = i < n ? glance_plain(want, state, i, n) : 0;
    /* mostly: then the second answer is not worth its time */
    if (!any(all)) return rest;
    return rest | DIFFERENT | (any(vandq_u8(odd, vdupq_n_u8(1))) ? UNFINISHED : 0);
}
#endif

/* What a stretch needs: for each pass how many dots, and from where to where. */
typedef struct { int n[GLASS_PASSES], turned, more; span at[GLASS_PASSES]; } tally;
static void count_plain(const ways *t, const uint8_t *want, const uint8_t *state, int i, int n, int odd,
                        tally *here) {
    (void)odd;
    for (; i < n; i++) {
        int w = want[i], s = state[i];
        if (w == s) continue;
        int pass = t->pass[s][w];
        if (pass != NONE) here->n[pass]++, widen(&here->at[pass], i, i + 1);
        here->more |= t->next[s][w] != w;
        here->turned += pass == DU4 && is_light(s) != is_light(w);
    }
}
#ifdef NEON
static void count_neon(const ways *t, const uint8_t *want, const uint8_t *state, int i, int n, int odd,
                       tally *here) {
    if (!t->simple) {
        count_plain(t, want, state, i, n, odd, here);
        return;
    }
    const int last = odd ? FINISH : DU4;                      /* without unfinished dots there is only GL16 and DU4 */
    const uint8x16_t zero = vdupq_n_u8(0);
    uint8x16_t hits[GLASS_PASSES], turned = zero, more = zero;
    for (int p = GL16; p <= last; p++) hits[p] = zero;
    for (; i + 16 <= n; i += 16) {
        uint8x16_t w = vld1q_u8(want + i), s = vld1q_u8(state + i), next;
        uint8x16_t pass = passes_of(t, w, s, odd, &next);
        more = vorrq_u8(more, vbicq_u8(veorq_u8(next, w), is(pass, 0xFF)));
        turned = vsubq_u8(turned, vandq_u8(is(pass, DU4), veorq_u8(light(w), light(s))));
        for (int p = GL16; p <= last; p++) {
            uint8x16_t hit = is(pass, p);
            hits[p] = vsubq_u8(hits[p], hit);                 /* a hit is 0xFF, which is -1 */
            widen_neon(&here->at[p], i, bits_of(as_bits(hit)));
        }
    }
    for (int p = GL16; p <= last; p++)
        if (here->at[p].to) here->n[p] += sum(hits[p]);
    here->turned += sum(turned);
    here->more |= any(more);
    count_plain(t, want, state, i, n, odd, here);
}
#endif
glass_tally glass_scan(glass *g, box b, int why) {
    const ways t = ways_for(g, b, why);
    glass_tally all = {{0}, 0, 0};
    for (int y = b.y; y < b.y + b.h; y++)
        for (int x = b.x, n; x < b.x + b.w; x += n) {
            const uint8_t *want = g->want[y] + x, *state = g->state[y] + x;
            n = stretch(x, b);
            int seen = BEST(glance)(want, state, 0, n);
            if (!(seen & DIFFERENT)) continue;
            tally here = {{0}, 0, 0, {{0, 0}}};
            BEST(count)(&t, want, state, 0, n, seen & UNFINISHED, &here);
            for (int p = 0; p < GLASS_PASSES; p++) {
                if (!here.n[p]) continue;
                mark(g, p, y, x + here.at[p].from, x + here.at[p].to, here.n[p]);
                all.count[p] += here.n[p];
            }
            all.turned += here.turned;
            all.more |= here.more;
        }
    return all;
}

/* ---- the rows of one pass ---- */
/* Takes the dots of one pass on to their next state. Greys that the fast mode cannot move are noted for their cells
 * (`greys`: those of this row). */
static void advance_plain(const ways *t, const uint8_t *want, uint8_t *state, int x, int i, int n, int pass,
                          uint8_t *greys, span *done) {
    for (; i < n; i++) {
        int w = want[i], s = state[i];
        if (w == s || t->pass[s][w] != pass) continue;
        s = state[i] = t->next[s][w];
        widen(done, i, i + 1);
        if (s == BLACK || s == WHITE || (is_unfinished(s) && !is_half(s))) continue;
        greys[(x + i) / GLASS_CELL_W] |= is_half(s) ? HALF_DOTS : is_soft(s) ? SOFT_GREYS : PICTURE_GREYS;
    }
}
#ifdef NEON
static void advance_neon(const ways *t, const uint8_t *want, uint8_t *state, int x, int i, int n, int pass,
                         uint8_t *greys, span *done) {
    for (; i + 16 <= n; i += 16) {
        uint8x16_t w = vld1q_u8(want + i), s = vld1q_u8(state + i), next;
        if (!t->simple) {
            if (any(veorq_u8(w, s))) advance_plain(t, want, state, x, i, i + 16, pass, greys, done);
            continue;
        }
        uint8x16_t hit = is(passes_of(t, w, s, pass > DU, &next), pass);
        /* No unfinished dot needs one of the first passes: that saves looking into the tables. */
        if (pass <= DU) hit = vbicq_u8(hit, vtstq_u8(s, vdupq_n_u8(1)));
        uint64_t bits = bits_of(as_bits(hit));
        if (!bits) continue;
        widen_neon(done, i, bits);
        vst1q_u8(state + i, vbslq_u8(hit, next, s));
        const int one = pass == FINISH ? HALF_BLACK : DARK, other = pass == FINISH ? HALF_WHITE : LIGHT;
        const int found = any(vandq_u8(hit, vorrq_u8(is(next, one), is(next, other))));
        const int grey = pass == GL16 ? PICTURE_GREYS : !found ? 0 : pass == FINISH ? HALF_DOTS : SOFT_GREYS;
        greys[(x + i) / GLASS_CELL_W] |= grey;                /* the 16 dots may lie in two cells: both are noted */
        greys[(x + i + 15) / GLASS_CELL_W] |= grey;
    }
    advance_plain(t, want, state, x, i, n, pass, greys, done);
}
#endif
void glass_pass_rows(glass *g, box b, int why, int pass) {
    const ways t = ways_for(g, b, why);
    for (int y = b.y; y < b.y + b.h; y++) {
        uint8_t *state = g->state[y] + b.x;
        span done = {0, 0};
        BEST(advance)(&t, g->want[y] + b.x, state, b.x, 0, b.w, pass, g->greys[y / GLASS_CELL_H], &done);
        if (!done.to) continue;
        BEST(codes)(g->line, state, done.from, done.to, g->shine);
        g->out.row(g->out.me, b.x + done.from, y, done.to - done.from, g->line + done.from);
    }
}

/* The bytes for a detour: the dots of this pass get those of `detour`, all others the ones they have. The states
 * stay. */
static void detour_plain(const ways *t, const uint8_t *want, const uint8_t *state, uint8_t *codes, int i, int n,
                         int pass, const uint8_t *shine, const uint8_t *detour, span *done) {
    for (; i < n; i++) {
        int s = state[i], hit = want[i] != s && t->pass[s][want[i]] == pass;
        codes[i] = (hit ? detour : shine)[s];
        if (hit) widen(done, i, i + 1);
    }
}
#ifdef NEON
static void detour_neon(const ways *t, const uint8_t *want, const uint8_t *state, uint8_t *codes, int i, int n,
                        int pass, const uint8_t *shine, const uint8_t *detour, span *done) {
    const uint8x8x4_t usual = table32(shine), other = table32(detour);
    for (; t->simple && i + 16 <= n; i += 16) {
        uint8x16_t s = vld1q_u8(state + i), next;
        uint8x16_t hit = is(passes_of(t, vld1q_u8(want + i), s, 1, &next), pass);
        vst1q_u8(codes + i, vbslq_u8(hit, look_up(other, s), look_up(usual, s)));
        widen_neon(done, i, bits_of(as_bits(hit)));
    }
    detour_plain(t, want, state, codes, i, n, pass, shine, detour, done);
}
#endif
void glass_detour_rows(glass *g, box b, int why, int pass) {
    const ways t = ways_for(g, b, why);
    const glass_finish *finish = glass_finish_of(g, pass);
    uint8_t detour[32];
    for (int s = 0; s < 32; s++) detour[s] = (is_light(s) ? finish->white : finish->black) / 2 * 17;
    for (int y = b.y; y < b.y + b.h; y++) {
        span done = {0, 0};
        BEST(detour)(&t, g->want[y] + b.x, g->state[y] + b.x, g->line, 0, b.w, pass, g->shine, detour, &done);
        if (done.to) g->out.row(g->out.me, b.x + done.from, y, done.to - done.from, g->line + done.from);
    }
}
