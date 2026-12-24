/* words.c: see words.h. Which word did he mean? Every word that is as long as what he typed, or one letter shorter or longer, gets a cost: how far
 * the fingers were from its letters, and what a lost, a doubled or two exchanged letters cost. Then the common words get a bonus.
 * The list lies in memory by length and by how common the words are, so a look at all of them stops early and takes a few ms. */
#include "words.h"
#include <fcntl.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define NAT(x) ((int)((x) * 32 + .5))
/* Set on made-up typing with his way of landing and with a finger that lands in the middle (tests/typing_eval.c), not on his recordings. */
static const float SD_X = 24, SD_Y = 20, SPACE_AT = 35;         /* how widely he lands around his own middle of a key: 22 and 18 dots in his recordings; so far below its upper edge he hits the space bar */
enum {
    COST_MOST = NAT(6),                          /* a letter that is simply wrong */
    COST_LOST = NAT(3.2), COST_LOST_TWIN = NAT(2.5), COST_LOST_SLOW = NAT(.7), COST_LOST_SIGN = NAT(1.5), /* the panel joins two quick taps: the second l of "hello" gets lost */
    COST_MORE = NAT(5.5), COST_MORE_TWIN = NAT(1), COST_SWAP = NAT(3), COST_NO_SPACE = NAT(3.5), COST_GROW = NAT(.55),
    UNKNOWN = 96, UNKNOWN_LETTER = 3,            /* a word of nobody's list counts as this common (10 ln), and less with each letter */
    SURE = NAT(1.2), SURE_LISTED = NAT(4), SURE_FITS = NAT(2), SURE_NEXT = NAT(.35), SURE_SHORT = NAT(1.5), WORSE = NAT(2.5), /* a word that fits so much worse than the letters as they are is not offered */
    MEANT_TWICE = NAT(1.5), MEANT = NAT(6),      /* what he wanted instead of these letters twice, or more often, beats the best by so much: enough against letters nobody knows, then against a word of the list, too */
    FAR = 1 << 28
};
static const float COMMON = .62f, PAIR = 27;     /* what being common is worth; ln of all words counted together */

int words_prior(int common) { return (int)(common * COMMON * 3.2f); }
int words_code(int c) { return c >= 'a' && c <= 'z' ? c - 'a' : c >= 'A' && c <= 'Z' ? c - 'A' : c == '\'' ? 26 : -1; }
static char letter(int c) { return c == 26 ? '\'' : (char)('a' + c); }

/* ---- the list ---- */
static uint32_t hash(const uint8_t *w, int n) { uint32_t h = 2166136261u; while (n--) h = (h ^ *w++) * 16777619u; return h ^ h >> 15; }
uint32_t words_place(const word_store *s, const uint8_t *w, int n) {
    if (!s->slot || n < 1 || n > WORD_LONG) return 0;
    for (uint32_t i = hash(w, n) & s->mask, v; (v = s->slot[i]); i = (i + 1) & s->mask)
        if ((int)(v >> 24) == n && !memcmp(s->pool + (v & 0xFFFFFF) + 1, w, (size_t)n)) return v;
    return 0;
}
/* One line of the list: "word TAB count". Returns its length, 0 for a line that is none. */
static int line_of(const char **p, const char *end, uint8_t w[WORD_LONG], int *common) {
    const char *a = *p, *e = memchr(a, '\n', (size_t)(end - a));
    if (!e) e = end;
    *p = e < end ? e + 1 : end;
    int n = 0;
    for (; a < e && *a != '\t'; a++) { int c = words_code(*a); if (c < 0 || n == WORD_LONG) return 0; w[n++] = (uint8_t)c; }
    double many = 0;
    for (a++; a < e && *a >= '0' && *a <= '9'; a++) many = many * 10 + (*a - '0');
    *common = many < 1 ? 0 : (int)fmin(255, fmax(1, 10 * log(many)));
    return n;
}
void words_close(word_store *s) { free(s->pool), free(s->slot), free(s->order), s->pool = 0, s->slot = s->order = 0, s->many = 0, pairs_close(&s->pairs); }
int words_open(word_store *s, const char *file) {
    memset(s, 0, sizeof *s);
    int fd = open(file, O_RDONLY | O_CLOEXEC);
    struct stat st;
    if (fd < 0) return 0;
    char *text = !fstat(fd, &st) && st.st_size > 0 && st.st_size < 1 << 24 ? malloc((size_t)st.st_size) : 0;
    long got = 0, r;
    while (text && got < st.st_size && (r = read(fd, text + got, (size_t)(st.st_size - got))) > 0) got += r;
    close(fd);
    if (!text || !got) { free(text); return 0; }
    enum { LEVELS = 256 };
    uint32_t *at = calloc((size_t)(WORD_LONG + 1) * LEVELS, sizeof *at), size = 0, slots = 1024;
    uint8_t w[WORD_LONG];
    int common, n;
    const char *p, *end = text + got;
    if (!at) { free(text); return 0; }
    for (p = text; p < end;) if ((n = line_of(&p, end, w, &common))) at[n * LEVELS + 255 - common]++, s->many++;
    for (n = 1; n <= WORD_LONG; n++) {
        s->start[n] = size;
        for (int l = 0; l < LEVELS; l++) { uint32_t many = at[n * LEVELS + l]; at[n * LEVELS + l] = size, size += many * (uint32_t)(n + 1); }
    }
    s->start[WORD_LONG + 1] = size;
    while (slots < s->many * 3 / 2) slots *= 2;
    s->pool = malloc(size + 1), s->slot = calloc(slots, sizeof *s->slot), s->order = malloc((s->many + 1) * sizeof *s->order), s->mask = slots - 1;
    if (!s->many || !s->pool || !s->slot || !s->order) { free(text), free(at), words_close(s); return 0; }
    for (p = text; p < end;) {
        if (!(n = line_of(&p, end, w, &common))) continue;
        uint32_t o = at[n * LEVELS + 255 - common];
        at[n * LEVELS + 255 - common] += (uint32_t)n + 1;
        s->pool[o] = (uint8_t)common, memcpy(s->pool + o + 1, w, (size_t)n);
    }
    free(text), free(at);
    /* The table to find a word, and the words by their first and last letter, the commonest first. */
    for (n = 1; n <= WORD_LONG; n++) for (uint32_t o = s->start[n]; o < s->start[n + 1]; o += (uint32_t)n + 1) {
        const uint8_t *q = s->pool + o;
        uint32_t i = hash(q + 1, n) & s->mask;
        while (s->slot[i]) i = (i + 1) & s->mask;
        s->slot[i] = o | (uint32_t)n << 24;
        if (*q && n > 1 && !memchr(q + 1, 26, (size_t)n)) s->first[q[1] * 26 + q[n] + 1]++;
    }
    for (int i = 0; i < 676; i++) s->first[i + 1] += s->first[i];
    uint32_t next[676], from[WORD_LONG + 1];
    memcpy(next, s->first, sizeof next), memcpy(from, s->start, sizeof from);
    for (int l = 255; l > 0; l--) for (n = 2; n <= WORD_LONG; n++)
        for (; from[n] < s->start[n + 1] && s->pool[from[n]] == l; from[n] += (uint32_t)n + 1) {
            const uint8_t *q = s->pool + from[n] + 1;
            if (!memchr(q, 26, (size_t)n)) s->order[next[q[0] * 26 + q[n - 1]]++] = from[n] | (uint32_t)n << 24;
        }
    return 1;
}
int words_codes(const char *s, uint8_t w[WORD_LONG]) {
    int n = 0;
    for (; s[n]; n++) { int c = words_code(s[n]); if (c < 0 || n == WORD_LONG) return 0; w[n] = (uint8_t)c; }
    return n;
}
int words_have(const word_store *s, const char *t) {
    uint8_t w[WORD_LONG];
    uint32_t v = words_place(s, w, words_codes(t, w));
    return v ? s->pool[v & 0xFFFFFF] : -1;
}
int words_known(const word_store *s, const char *t) {
    const word_mine *m = words_own(s, t);
    return words_have(s, t) >= 0 || (m && m->n >= WORD_KNOWN);
}

/* ---- which word ---- */
typedef struct { int most, many, bound; word_hit *h; } best;
typedef struct {
    int n;
    best row, fix;
    uint16_t cost[WORD_LONG + 1][27];             /* how badly touch i fits letter c */
    int lost[WORD_LONG + 1], more[WORD_LONG + 1]; /* after touch i - 1 its letter was meant twice; touch i is one too many */
} search;

static void keep(best *b, const char *t, int len, int score) {
    if (score >= b->bound) return;
    int at = b->many;
    for (int i = 0; i < b->many; i++) if (!memcmp(b->h[i].s, t, (size_t)len) && !b->h[i].s[len]) { if (b->h[i].score <= score) return; at = i; break; }
    if (at == b->many && b->many < b->most) b->many++;
    if (at >= b->most) at = b->most - 1;
    while (at > 0 && b->h[at - 1].score > score) b->h[at] = b->h[at - 1], at--;
    memcpy(b->h[at].s, t, (size_t)len), b->h[at].s[len] = 0, b->h[at].score = score;
    if (b->many == b->most && b->h[b->most - 1].score < b->bound) b->bound = b->h[b->most - 1].score;
}
static int lost_cost(const search *f, const uint8_t *w, int j) { return w[j] == 26 ? COST_LOST_SIGN : j && w[j] == w[j - 1] ? f->lost[j] : COST_LOST; }
/* What a word costs that is as long as the touches (two letters may be exchanged), one longer (a letter was lost), one shorter (one came too much).
 * a: letter by letter so far; e: with the one mistake behind it. FAR when it cannot get under most. */
static int same_cost(const search *f, const uint8_t *w, int most) {
    int a = 0, before = 0, e = FAR;
    for (int i = 0; i < f->n; i++) {
        int c = f->cost[i][w[i]], swap = i ? before + f->cost[i - 1][w[i]] + f->cost[i][w[i - 1]] + COST_SWAP : FAR;
        e = e + c < swap ? e + c : swap, before = a, a += c;
        if (before >= most && e >= most) return FAR;
    }
    return a < e ? a : e;
}
static int lost_one(const search *f, const uint8_t *w, int most) {
    int a = 0, e = FAR;
    for (int j = 0; j <= f->n; j++) {
        int with = j ? e + f->cost[j - 1][w[j]] : FAR, now = a + lost_cost(f, w, j);
        e = with < now ? with : now;
        if (a >= most && e >= most) return FAR;
        if (j < f->n) a += f->cost[j][w[j]];
    }
    return e;
}
static int more_one(const search *f, const uint8_t *w, int most) {
    int a = 0, e = FAR;
    for (int j = 0; j < f->n - 1; j++) {
        int now = a + f->more[j];
        e = (e < now ? e : now) + f->cost[j + 1][w[j]];
        a += f->cost[j][w[j]];
        if (a >= most && e >= most) return FAR;
    }
    a += f->more[f->n - 1];
    return a < e ? a : e;
}
static int begins(const search *f, const uint8_t *w, int len, int most) {
    int a = COST_GROW * (len - f->n);
    for (int i = 0; i < f->n && a < most; i++) a += f->cost[i][w[i]];
    return a;
}
/* One word, p: its bonus, what being common is worth to it. */
static void look(search *f, const uint8_t *w, int len, int p) {
    int most = (f->row.bound > f->fix.bound ? f->row.bound : f->fix.bound) + p, b = FAR;
    int c = len == f->n ? same_cost(f, w, most) : len == f->n + 1 ? lost_one(f, w, most) : len == f->n - 1 ? more_one(f, w, most) : FAR;
    if (len > f->n) b = begins(f, w, len, f->row.bound + p);
    if (c - p >= f->fix.bound && (b < c ? b : c) - p >= f->row.bound) return;
    char t[WORD_LONG + 1];
    for (int i = 0; i < len; i++) t[i] = letter(w[i]);
    keep(&f->fix, t, len, c - p), keep(&f->row, t, len, (b < c ? b : c) - p);
}
static void prepare(search *f, const word_hand *h, const word_tap *t, int n) {
    const float sx = SD_X * h->wide, sy = SD_Y * h->high; /* wider keys, wider misses: else a turned page would correct less than an upright one */
    f->n = n;
    for (int i = 0; i < n; i++) {
        int c = t[i].c;
        float x = t[i].x, y = t[i].y;
        if (!t[i].at && c < 26) x = h->x[c] + h->dx[c], y = h->y[c] + h->dy[c];
        for (int k = 0; k < 26; k++) {
            float dx = (x - h->x[k] - h->dx[k]) / sx, dy = (y - h->y[k] - h->dy[k]) / sy, d = 16 * (dx * dx + dy * dy);
            f->cost[i][k] = c == 26 || d > COST_MOST ? COST_MOST : (uint16_t)d;
        }
        f->cost[i][26] = c == 26 ? 0 : COST_MOST;
        f->lost[i + 1] = t[i].slow ? COST_LOST_SLOW : COST_LOST_TWIN;
        f->more[i] = t[i].twin ? COST_MORE_TWIN : COST_MORE;
    }
    f->lost[0] = COST_LOST;
}
/* "inthe": the space was lost, or it became a letter of the row above it (his thumb landed too high). */
static void two_words(const word_store *s, search *f, const word_hand *h, const word_tap *t, const uint8_t *w, const int *sum) {
    int n = f->n;
    for (int k = 1; k < n; k++) for (int as = 0; as < 2 && k + as < n; as++) {
        int cost = COST_NO_SPACE;
        if (as) {
            float d = t[k].at ? (h->low + SPACE_AT * h->high - t[k].y) / (SD_Y * h->high) : 9;
            if (d > 3 || w[k] == 26) continue;
            cost = (int)(16 * d * d);
        }
        uint32_t a = words_place(s, w, k), b = words_place(s, w + k + as, n - k - as);
        if (!a || !b || !(a = s->pool[a & 0xFFFFFF]) || !(b = s->pool[b & 0xFFFFFF])) continue;
        if ((k == 1 && w[0] != 0 && w[0] != 8) || (n - k - as == 1 && w[n - 1] != 0 && w[n - 1] != 8)) continue; /* one letter alone: only a and i */
        char both[WORD_LONG + 2];
        int m = 0;
        for (int i = 0; i < n; i++) { if (i == k) { both[m++] = ' '; if (as) continue; } both[m++] = letter(w[i]); }
        cost += sum[n] - (as ? sum[k + 1] - sum[k] : 0) - words_prior((int)(a + b) - (int)(10 * PAIR));
        keep(&f->fix, both, m, cost), keep(&f->row, both, m, cost);
    }
}
static int least_of(int a, int b, int c, int d) { a = a < b ? a : b, c = c < d ? c : d; return a < c ? a : c; }
/* What a word costs at least that begins with these two letters, when it is as long as the touches (0), longer (1) or shorter (2). One look here spares
 * most words the full sum: about twice as fast. */
static void begin_costs(const search *f, const int least[3], uint16_t low[3][27 * 27]) {
    int n = f->n, slip = least[1] > COST_LOST_SLOW ? COST_LOST_SLOW : least[1];
    for (int a = 0; a < 27; a++) for (int b = 0; b < 27; b++) {
        const uint16_t *x = f->cost[0], *y = f->cost[1], *z = f->cost[2];
        int as = x[a] + y[b], third = n > 2 ? z[b] : 0, at = a * 27 + b;
        low[0][at] = (uint16_t)least_of(as, x[b] + y[a] + COST_SWAP, x[a] + COST_SWAP, FAR);
        low[1][at] = (uint16_t)least_of(as + slip, (a == 26 ? COST_LOST_SIGN : COST_LOST) + x[b], x[a] + (b == 26 ? COST_LOST_SIGN : a == b ? f->lost[1] : COST_LOST), FAR);
        low[2][at] = (uint16_t)least_of(as + least[2], y[a] + f->more[0] + third, x[a] + f->more[1] + third, FAR);
    }
}
void words_find(const word_store *s, const word_hand *h, const char *before, const word_tap *t, int n, word_found *out) {
    search f;
    uint8_t w[WORD_LONG];
    int sum[WORD_LONG + 1] = {0}, prior[256];
    char as[WORD_ROOM] = "";
    out->rows = out->fixes = out->typed = out->fits = 0;
    if (!s->pool || n < 1 || n > WORD_LONG) return;
    prepare(&f, h, t, n);
    for (int i = 0; i < n; i++) w[i] = t[i].c, sum[i + 1] = sum[i] + f.cost[i][w[i]], as[i] = letter(w[i]), as[i + 1] = 0;
    for (int i = 0; i < 256; i++) prior[i] = words_prior(i);
    const word_mine *m = words_own(s, as);
    int common = words_have(s, as), mine = m ? words_mine_prior(m) : -1, last = pairs_before(s, before), more = pairs_all(s, last, before, as);
    out->typed = sum[n] - (mine > 0 ? mine : words_prior(common > 0 ? common : UNKNOWN - UNKNOWN_LETTER * n)) - words_prior(more);
    if (!common) return; /* a word never to offer: what he typed stays */
    f.row = (best){WORD_ROW, 0, out->typed + WORSE, out->row}, f.fix = (best){WORD_FIX, 0, out->typed + WORSE, out->fix};
    /* What he himself writes behind the word before, and his own words first: they are few, and a good one makes the rest shorter. */
    for (const word_two *o = 0; (o = words_two(s, TWO_PAIR, before, o));) {
        uint8_t q[WORD_LONG];
        int len = words_codes(o->b, q), p = len < n - 1 ? -1 : words_worth(s, o->b);
        if (p >= 0) look(&f, q, len, p + words_prior(pairs_his(s, o, last)));
    }
    for (int i = 0; i < s->mines; i++) {
        uint8_t q[WORD_LONG];
        int p = words_mine_prior(&s->mine[i]), len = s->mine[i].len;
        if (p >= 0 && len >= n - 1) words_codes(s->mine[i].s, q), look(&f, q, len, p + words_prior(pairs_more(s, last, s->mine[i].pair)));
    }
    two_words(s, &f, h, t, w, sum);
    int least[3] = {0, COST_GROW, FAR}; /* what the best fitting letters would cost, what one letter more or one less costs at least */
    for (int i = 0; i < n; i++) {
        int low = COST_MOST;
        for (int k = 0; k < 26; k++) if (f.cost[i][k] < low) low = f.cost[i][k];
        least[0] += low;
        if (f.more[i] < least[2]) least[2] = f.more[i];
    }
    static const int turn[] = {0, 1, -1};
    uint16_t low[3][27 * 27];
    if (n > 1) begin_costs(&f, least, low);
    /* The words that often follow the one before: they are worth more than their place in the list says, which ends the search below early. */
    word_next next;
    for (uint32_t i = 0; (next = pairs_next(s, last, i)).more >= 0; i++) {
        const uint8_t *q = s->pool + (next.place & 0xFFFFFF);
        int len = (int)(next.place >> 24), p, k = len == n ? 0 : len == n - 1 ? 2 : 1, bound = f.fix.bound > f.row.bound ? f.fix.bound : f.row.bound;
        if (len < 1 || len < n - 1 || !*q) continue;
        p = words_prior(*q + next.more);
        if (n < 2 || len < 2 || low[k][q[1] * 27 + q[2]] - p < bound) look(&f, q + 1, len, p);
    }
    for (int k = 0; k < 2 + WORD_LONG; k++) {
        int len = k < 3 ? n + turn[k] : n + k - 1, cost = k < 3 ? least[k] : COST_GROW * (len - n) + least[0];
        if (len > WORD_LONG) break;
        for (const uint8_t *q = s->pool + s->start[len > 0 ? len : 1], *end = len > 0 ? s->pool + s->start[len + 1] : q; q < end && *q; q += len + 1) {
            int p = prior[*q], bound = k < 3 && f.fix.bound > f.row.bound ? f.fix.bound : f.row.bound;
            if (cost - p >= bound) break; /* the rest is less common */
            if (n < 2 || len < 2 || (k < 3 ? low[k][q[1] * 27 + q[2]] : f.cost[0][q[1]] + f.cost[1][q[2]] + cost - least[0]) - p < bound) look(&f, q + 1, len, p);
        }
    }
    const word_two *meant = words_meant(s, TWO_TYPED, as);
    if (meant && words_known(s, meant->b)) {
        int best = f.fix.many && out->fix[0].score < out->typed ? out->fix[0].score : out->typed, len = (int)strlen(meant->b);
        best -= meant->n < 3 ? MEANT_TWICE : MEANT;
        keep(&f.fix, meant->b, len, best), keep(&f.row, meant->b, len, best);
    }
    out->rows = f.row.many, out->fixes = f.fix.many;
    out->fits = !more && out->fixes && pairs_all(s, last, before, out->fix[0].s) > 0;
}
int words_sure(const word_store *s, const word_tap *t, int n, const word_found *f) {
    char as[WORD_ROOM] = "";
    const word_hit *h = f->fix;
    if (!f->fixes || n < 2) return 0;
    for (int i = 0; i < n; i++) { if (!t[i].at) return 0; as[i] = letter(t[i].c), as[i + 1] = 0; } /* only what he has just typed */
    if (!strcmp(as, h[0].s)) return 0;
    int need = words_known(s, as) ? f->fits ? SURE_FITS : SURE_LISTED : SURE;
    if (n == 2) need += SURE_SHORT;
    return f->typed - h[0].score > need && (f->fixes < 2 || h[1].score - h[0].score > SURE_NEXT);
}
