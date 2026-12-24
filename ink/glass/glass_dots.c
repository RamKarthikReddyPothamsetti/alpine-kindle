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
    uint8_t soft = 0, other = 0, told = 0;
    for (int y = b.y; y < b.y + b.h; y++) {
        const uint8_t *s = g->state[y];
        for (int x = b.x; x < b.x + b.w; x++) {
            soft |= (s[x] == DARK) | (s[x] == LIGHT);
            told |= (s[x] == TOLD_BLACK) | (s[x] == TOLD_WHITE) | (s[x] == LAST_BLACK) | (s[x] == LAST_WHITE);
            other |= !(s[x] & 1) & (s[x] != BLACK) & (s[x] != WHITE) & (s[x] != DARK) & (s[x] != LIGHT);
        }
    }
    return (soft ? SOFT_GREYS : 0) | (other ? PICTURE_GREYS : 0) | (told ? TOLD_DOTS : 0);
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

/* ---- all other refreshes: which pass takes a dot on, and to what? ---- */
/* The tables of glass_rules.c for one reason. NEON cannot look up in tables of 32 x 32, but most of them can be said
 * in a few comparisons; only the unfinished states need a table, and for those only the side matters that is wanted,
 * light or dark. */
typedef struct {
    const uint8_t (*pass)[32], (*next)[32];                   /* [state][wanted] */
    int rests;                                                /* what DU4 leaves pale is finished later, and not by this page */
#ifdef NEON
    int simple;                                               /* it can be said that way */
    int settles;                                              /* a dark page that moved: its clean dots are settled, too */
    uint8x8x4_t odd[2];                                       /* [light wanted][state]: the pass in the upper three bits, then the state after it */
#endif
} ways;
static ways ways_for(const glass *g, box b, int why) {
    ways t = {.pass = g->pass[why], .next = g->next[why], .rests = why == AT_REST};
#ifdef NEON
    t.simple = why != BEFORE_MOVING && !overlap(g->unknown, b);
    t.settles = why == AFTER_MOVING && g->own;
    for (int l = 0; l < 2; l++) {
        uint8_t odd[32];
        for (int s = 0; s < 32; s++) odd[s] = t.pass[s][l * WHITE] << 5 | t.next[s][l * WHITE];
        t.odd[l] = table32(odd);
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
    if (t->settles) {
        uint8x16_t clean = vorrq_u8(is(s, BLACK), is(s, WHITE)), same_side = vceqq_u8(light(w), light(s));
        pass = vbslq_u8(vandq_u8(vandq_u8(clean, same_side), text), vdupq_n_u8(SETTLE), pass);
    }
    if (odd) {
        uint8x16_t unfinished = vtstq_u8(s, vdupq_n_u8(1));
        uint8x16_t both = vbslq_u8(light(w), look_up(t->odd[1], s), look_up(t->odd[0], s));
        uint8x16_t p = vshrq_n_u8(both, 5), n = vandq_u8(both, vdupq_n_u8(31));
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

/* What a stretch needs: for each pass how many dots, and from where to where. greys: those that the dots now have which were taken on. */
typedef struct { int n[GLASS_PASSES], turned, more, pale, greys; span at[GLASS_PASSES]; } tally;
static inline int grey_of(int state) {
    if (is_told(state)) return TOLD_DOTS;
    if (is_soft(state)) return SOFT_GREYS;
    return is_unfinished(state) || state == BLACK || state == WHITE ? 0 : PICTURE_GREYS;
}
/* Counts, and takes the dots of the pass `take` on to their next state (NONE: none). odd: there may be unfinished dots. counts 0: it looks
 * at nothing but that pass. */
static void walk_plain(const ways *t, const uint8_t *want, uint8_t *state, int i, int n, int odd, int take, int counts, tally *here) {
    (void)odd;
    for (; i < n; i++) {
        const int w = want[i], s = state[i], pass = t->pass[s][w], next = t->next[s][w];
        const int pale = pass != TELL && is_unfinished(next);
        if (w == s || pass == NONE || (!counts && pass != take)) continue;
        here->n[pass]++, widen(&here->at[pass], i, i + 1);
        if (pass == take) state[i] = next, here->greys |= grey_of(next);
        if (!counts) continue;
        here->pale |= pale;
        here->more |= next != w && !(pale && pass == DU4 && t->rests);
        here->turned += pass == DU4 && is_light(s) != is_light(w);
    }
}
/* A page of text comes over dots that are all clean: each becomes what it wants, by DU4. That is most of what he sees, so it has a loop
 * of its own. */
static void renew_plain(const uint8_t *want, uint8_t *state, int i, int n, tally *here) {
    for (; i < n; i++) {
        if (want[i] == state[i]) continue;
        here->n[DU4]++, widen(&here->at[DU4], i, i + 1);
        here->turned += is_light(want[i]) != is_light(state[i]);
        here->greys |= grey_of(want[i]);
        state[i] = want[i];
    }
}
#ifdef NEON
/* All 16 bytes in one: which bits are set in any of them? */
static inline int bits_in(uint8x16_t v) {
    uint64_t all = bits_of(vorr_u8(vget_low_u8(v), vget_high_u8(v)));
    all |= all >> 32, all |= all >> 16;
    return (all | all >> 8) & 0xFF;
}
static inline void walk_neon(const ways *t, const uint8_t *want, uint8_t *state, int i, int n, int odd, int take, int counts, tally *here) {
    static const uint8_t bit[8] = {1, 2, 4, 8, 16, 32, 64, 0};
    enum { MORE = 1, PALE = 2, SOFT = 4 };
    const uint8x8_t kind = vld1_u8(bit);
    const uint8x16_t rests = vdupq_n_u8(t->rests ? 0xFF : 0), taken = vdupq_n_u8(take);
    uint8x16_t kinds = vdupq_n_u8(0), says = kinds, turned = kinds;
    uint8_t passes[GLASS_CELL_W];                             /* 0xFF: it is right already */
    int blocks = 0;
    for (; !t->simple && i + 16 <= n; i += 16)
        if (any(veorq_u8(vld1q_u8(want + i), vld1q_u8(state + i)))) walk_plain(t, want, state, i, i + 16, odd, take, counts, here);
    for (; i + 16 <= n; i += 16, blocks++) {
        uint8x16_t w = vld1q_u8(want + i), s = vld1q_u8(state + i), next, pale = vdupq_n_u8(0);
        const uint8x16_t pass = passes_of(t, w, s, odd, &next), hit = vceqq_u8(pass, taken);
        const uint8x16_t du4 = is(pass, DU4);
        if (odd) pale = vandq_u8(vtstq_u8(next, vdupq_n_u8(1)), vcltq_u8(pass, vdupq_n_u8(TELL)));
        const uint8x16_t done = vorrq_u8(vceqq_u8(next, w), vorrq_u8(is(pass, 0xFF), vandq_u8(rests, vandq_u8(pale, du4))));
        const uint8x16_t soft = vandq_u8(hit, vorrq_u8(is(next, DARK), is(next, LIGHT)));
        vst1q_u8(passes + i, pass);
        kinds = vorrq_u8(kinds, vcombine_u8(vtbl1_u8(kind, vget_low_u8(pass)), vtbl1_u8(kind, vget_high_u8(pass))));
        says = vorrq_u8(says, vbicq_u8(vdupq_n_u8(MORE), done));
        says = vorrq_u8(says, vorrq_u8(vandq_u8(pale, vdupq_n_u8(PALE)), vandq_u8(soft, vdupq_n_u8(SOFT))));
        turned = vsubq_u8(turned, vandq_u8(du4, veorq_u8(light(w), light(s))));
        if (take != NONE) vst1q_u8(state + i, vbslq_u8(hit, next, s));
    }
    const int seen = (blocks ? bits_in(kinds) : 0) & (counts ? 0x7F : 1 << take), said = seen ? bits_in(says) : 0;
    for (int p = 0; p < NONE; p++) {
        if (!(seen >> p & 1)) continue;
        uint64_t bits[GLASS_CELL_W / 16 + 1];                 /* by way of memory: that is faster than from register to register */
        uint8x16_t hits = vdupq_n_u8(0);
        for (int k = 0; k < blocks; k++) {
            const uint8x16_t hit = is(vld1q_u8(passes + k * 16), p);
            hits = vsubq_u8(hits, hit);                       /* a hit is 0xFF, which is -1 */
            vst1_u8((uint8_t *)&bits[k], as_bits(hit));
        }
        here->n[p] += sum(hits);
        for (int k = 0; k < blocks; k++) widen_neon(&here->at[p], k * 16, bits[k]);
    }
    if (counts && seen >> DU4 & 1) here->turned += sum(turned);
    if (counts) here->more |= (said & MORE) != 0, here->pale |= (said & PALE) != 0;
    if (take != NONE && seen >> take & 1) here->greys |= take == GL16 ? PICTURE_GREYS : take == TELL ? TOLD_DOTS : said & SOFT ? SOFT_GREYS : 0;
    walk_plain(t, want, state, i, n, odd, take, counts, here);
}
static void renew_neon(const uint8_t *want, uint8_t *state, int i, int n, tally *here) {
    uint64_t bits[GLASS_CELL_W / 16 + 1];
    uint8x16_t hits = vdupq_n_u8(0), turned = hits, soft = hits;
    int blocks = 0;
    for (; i + 16 <= n; i += 16) {
        __builtin_prefetch(state + i + 256);
        const uint8x16_t w = vld1q_u8(want + i), other = veorq_u8(w, vld1q_u8(state + i)), hit = vtstq_u8(other, other);
        hits = vsubq_u8(hits, hit);                           /* a hit is 0xFF, which is -1 */
        turned = vsubq_u8(turned, vtstq_u8(other, vdupq_n_u8(16)));
        soft = vorrq_u8(soft, vandq_u8(hit, veorq_u8(w, vshrq_n_u8(w, 1))));  /* bit 1: of 0, 10, 20 and 30 only the greys have it */
        vst1_u8((uint8_t *)&bits[blocks++], as_bits(hit));
        vst1q_u8(state + i, w);
    }
    span *at = &here->at[DU4];
    for (int k = 0; k < blocks; k++) widen_neon(at, k * 16, bits[k]);
    if (at->to) here->n[DU4] += sum(hits), here->turned += sum(turned), here->greys |= bits_in(soft) & 2 ? SOFT_GREYS : 0;
    renew_plain(want, state, i, n, here);
}
#endif
/* counts: note in the cells what there is to do. */
static glass_tally walk(glass *g, glass_page page, box b, int why, int take, int counts) {
    const ways t = ways_for(g, b, why);
    const int renews = page.dots && page.look == LOOK_TEXT && take == DU4;
    glass_tally all = {{0}, 0, 0, 0};
    for (int y = b.y; y < b.y + b.h; y++) {
        span done = {0, 0};
        if (page.dots) keep_row(g, page, b, y);
        for (int x = b.x, n; x < b.x + b.w; x += n) {
            const uint8_t *want = g->want[y] + x;
            uint8_t *state = g->state[y] + x;
            tally here = {{0}, 0, 0, 0, 0, {{0, 0}}};
            n = stretch(x, b);
            const int seen = BEST(glance)(want, state, 0, n);
            if (!(seen & DIFFERENT)) continue;
            /* said twice, so that the compiler makes a shorter loop for the usual case, in which nothing is unfinished */
            if (seen & UNFINISHED) BEST(walk)(&t, want, state, 0, n, 1, take, counts, &here);
            else if (!renews) BEST(walk)(&t, want, state, 0, n, 0, take, counts, &here);
            else BEST(renew)(want, state, 0, n, &here);
            if (take != NONE && here.n[take]) {
                widen(&done, x + here.at[take].from, x + here.at[take].to);
                g->greys[y / GLASS_CELL_H][x / GLASS_CELL_W] |= here.greys;
            }
            if (!counts) continue;
            for (int p = 0; p < GLASS_PASSES; p++) {
                if (!here.n[p]) continue;
                mark(g, p, y, x + here.at[p].from, x + here.at[p].to, here.n[p]);
                all.count[p] += here.n[p];
            }
            all.turned += here.turned;
            all.more |= here.more, all.pale |= here.pale;
        }
        if (!done.to) continue;
        BEST(codes)(g->line, g->state[y], done.from, done.to, g->shine);
        g->out.row(g->out.me, done.from, y, done.to - done.from, g->line + done.from);
    }
    return all;
}
glass_tally glass_scan(glass *g, glass_page page, box b, int why, int take) { return walk(g, page, b, why, take, 1); }
void glass_pass_rows(glass *g, box b, int why, int pass) { walk(g, (glass_page){0}, b, why, pass, 0); }
