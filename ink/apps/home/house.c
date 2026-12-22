/* house.c: see house.h. The movements, their order and the boxes are those of desk/house.h (contract: desk/SPEC-house.md 3 to 5). */
#include <fcntl.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#include "grain.h"
#include "house.h"
#include "pen.h"

/* ---- the file ---- */

/* Every box must lie on the page and its dots in the file: only then nothing below has to ask again. */
static int box_fits(const house *h, const int32_t *b) {
    long dots = h->size - h->n[0];
    return b[0] >= 0 && b[1] >= 0 && b[2] >= 0 && b[3] >= 0 && b[2] <= HOUSE_W && b[3] <= HOUSE_H && !((b[0] | b[2]) & 7) && b[0] <= HOUSE_W - b[2] && b[1] <= HOUSE_H - b[3] && b[4] >= 0 && b[4] + (long)b[2] / 8 * b[3] <= dots;
}
static int whole(house *h) {
    const int32_t *n = h->n, *p = n + 4;
    if (n[0] < 64 || (n[0] & 3) || n[0] > h->size || n[1] || n[2] != HOUSE_W * HOUSE_H / 8 || h->size - n[0] < 2L * HOUSE_W * HOUSE_H / 8) return 0;
    const int32_t *end = n + (n[0] - 4) / 4;
    h->digits = n[3], h->digit = p;
    if (h->digits < 1 || h->digits > 2000 || end - p < 9 * h->digits + 11) return 0;
    for (int i = 0; i < h->digits; i++, p += 9) if (!box_fits(h, p + 4)) return 0;
    h->pile = p;
    if (!box_fits(h, p) || !box_fits(h, p + 5)) return 0;
    p += 10;
    if (*p++ != HS_CLIPS) return 0;
    for (int c = 0; c < HS_CLIPS; c++) {
        if (p >= end || *p < 1 || *p > 99) return 0;
        h->clip[c] = p;
        for (int k = *p++; k > 0; k--) {
            if (p >= end || *p < 0 || *p > 24) return 0;
            int boxes = *p++;
            if (end - p < 5 * boxes) return 0;
            for (; boxes > 0; boxes--, p += 5) if (!box_fits(h, p)) return 0;
        }
    }
    return 1;
}
int house_open(house *h, const char *file) {
    struct stat st;
    int fd = open(file, O_RDONLY | O_CLOEXEC);
    h->file = 0, h->last = -1;
    for (int i = 0; i < 256; i++) for (int k = 0; k < 8; k++) ((uint8_t *)&h->eight[i])[k] = i & (128 >> k) ? 0 : 255;
    memset(h->page, 255, sizeof h->page), memset(h->out, 255, sizeof h->out);
    if (fd < 0) return -1;
    if (!fstat(fd, &st) && st.st_size > 64 && st.st_size < 16000000) {
        void *m = mmap(0, (size_t)st.st_size, PROT_READ, MAP_PRIVATE, fd, 0);
        if (m != MAP_FAILED) h->file = m, h->size = (long)st.st_size, h->n = (const int32_t *)(const void *)(h->file + 4);
    }
    close(fd);
    if (h->file && (memcmp(h->file, "HSE1", 4) || !whole(h))) munmap((void *)(uintptr_t)h->file, (size_t)h->size), h->file = 0;
    return h->file ? 0 : -1;
}

/* ---- the page ---- */

/* b: x, y, w, h, where its dots are. Nothing above row top is touched. */
static void put(house *h, const int32_t *b, int top) {
    if (!b || !b[2]) return;
    const uint8_t *p = h->file + h->n[0] + b[4];
    for (int y = b[1]; y < b[1] + b[3]; y++, p += b[2] / 8) {
        if (y < top) continue;
        uint8_t *to = h->page + y * HOUSE_W + b[0];
        for (int i = 0; i < b[2] / 8; i++) memcpy(to + i * 8, &h->eight[p[i]], 8);
    }
}
static void rows(house *h, int night, int y0, int y1) { put(h, (int32_t[]){0, y0, HOUSE_W, y1 - y0, h->n[night ? 2 : 1] + y0 * HOUSE_W / 8}, 0); }
static const int32_t *digit(const house *h, int i, int state) {
    for (const int32_t *d = h->digit, *e = d + 9 * h->digits; d < e; d += 9) if (d[0] == h->count && d[1] == i && d[2] == h->d[i] && d[3] == state) return d + 4;
    return 0;
}
int house_time(house *h, int hour, int minute) { /* 12 hours, no zero in front */
    int o = hour % 12 ? hour % 12 : 12, d[4] = {o / 10, o % 10, minute / 10, minute % 10}, skip = o < 10, new = h->count != 4 - skip;
    h->count = 4 - skip;
    for (int i = 0; i < h->count; i++) new |= h->d[i] != d[i + skip], h->d[i] = d[i + skip];
    return new;
}
enum { BRICKS = 5, PLANKS = 2, PENCILS = 3, NO_PILE = 0, BOTH, ONLY_PLANKS }; /* the states in which a digit stands complete; what lies on the roof */
static void add(box *out, int *n, const int32_t *a, const int32_t *b) {
    box q = {0, 0, 0, 0};
    if (a && a[2]) q = (box){a[0], a[1], a[2], a[3]};
    if (b && b[2]) q = box_join(q, (box){b[0], b[1], b[2], b[3]});
    q = box_cut(q, (box){0, HOUSE_BAR, HOUSE_W, HOUSE_H - HOUSE_BAR});
    if (!box_empty(q) && *n < 24) out[(*n)++] = q;
}
/* Brings the clock into this state: rows of bricks, planks, pencils (-1 nothing), the pile. */
static void clock_put(house *h, const signed char to[4], box *out, int *n) {
    const int32_t *old[4], *was = h->piled ? h->pile + 5 * (h->piled - 1) : 0, *now = to[3] ? h->pile + 5 * (to[3] - 1) : 0;
    int moved[4];
    for (int i = 0; i < h->count; i++) {
        int s = to[i == h->count - 1 ? 2 : i == h->count - 2 ? 1 : 0];
        old[i] = h->s[i] >= 0 ? digit(h, i, h->s[i]) : 0, moved[i] = s != h->s[i], h->s[i] = s;
    }
    rows(h, 0, HOUSE_BAR, HOUSE_DATE_TOP); /* all above the roof, and its upper line: what stands there touches it */
    put(h, now, HOUSE_BAR);
    for (int i = 0; i < h->count; i++) {
        const int32_t *b = h->s[i] >= 0 ? digit(h, i, h->s[i]) : 0;
        put(h, b, HOUSE_BAR);
        if (moved[i]) add(out, n, old[i], b);
    }
    if (to[3] != h->piled) add(out, n, was, now);
    h->piled = to[3];
}
static const signed char stands[4] = {BRICKS, PLANKS, PENCILS, NO_PILE}, lies[4] = {0, -1, -1, BOTH};
void house_draw(house *h, int how) {
    box out[24];
    int n = 0;
    h->until = h->plans = 0;
    if (!h->file) { memset(h->page, 255, sizeof h->page); return; }
    rows(h, how == HOUSE_NIGHT, 0, HOUSE_H);
    if (how == HOUSE_NIGHT) return;
    h->piled = 0;
    for (int i = 0; i < 4; i++) h->s[i] = -1;
    if (how == HOUSE_CLOCKLESS) return;
    clock_put(h, stands, out, &n);
    if (how == HOUSE_PIECES) clock_put(h, lies, out, &n);
}
int house_room(int x, int y) {
    for (int i = 0; i < HOUSE_ROOMS; i++) if (box_has((box){house_rooms[i].x, house_rooms[i].y, house_rooms[i].w, house_rooms[i].h}, x, y)) return i;
    return -1;
}
box house_lamp(int i) {
    if (i == HOUSE_MORE) return (box){774, 1322, 216, 80}; /* the board of the sign */
    return (box){house_rooms[i].x + 4, house_rooms[i].y + 4, house_rooms[i].w - 8, house_rooms[i].h - 58};
}

/* ---- movements ---- */

static int length(const house *h, int what) { return what < HS_CLIPS ? *h->clip[what] : what == HS_SLEEPER ? 6 : 12; }
static void plan(house *h, int what, int at) {
    if (h->plans >= 12) return;
    h->plan[h->plans].what = what, h->plan[h->plans++].at = at;
    if (at + length(h, what) > h->until) h->until = at + length(h, what);
}
static void begin(house *h) { h->step = h->until = h->plans = 0; }
void house_come(house *h, int waking) { /* at most two at a time */
    static const struct { int what, at; } all[] = {{HS_GLOBE, 11}, {HS_DRAWER, 18}, {HS_ROBOT, 21}, {HS_PENCIL, 28}, {HS_RUNNER, 30}, {HS_GEARS, 33}, {HS_READER, 45}, {HS_SCREEN, 47}, {HS_SLEEPER, 54}};
    begin(h);
    if (!h->file) return;
    if (waking) plan(h, HS_BUILD, 0);
    for (int i = 0; i < (int)(sizeof all / sizeof *all); i++) plan(h, all[i].what, all[i].at - (waking ? 0 : 8));
}
int house_piece(house *h, unsigned any) {
    int what = (int)(any % (HS_PIECES - 1));
    if (h->last >= 0 && what >= h->last) what++;
    begin(h);
    if (h->file) h->last = what, plan(h, what, 0);
    return what;
}
int house_step(house *h, box *out) {
    static const signed char build[12][4] = {{0, -1, -1, BOTH}, {0, -1, -1, BOTH}, {1, -1, -1, ONLY_PLANKS}, {2, -1, -1, ONLY_PLANKS}, {3, -1, -1, ONLY_PLANKS}, {4, 0, -1, 0}, {5, 1, -1, 0}, {5, 2, -1, 0}, {5, 2, 1, 0}, {5, 2, 3, 0}, {5, 2, 2, 0}, {5, 2, 3, 0}};
    int n = 0, step = h->step++;
    for (int p = 0; p < h->plans; p++) {
        int k = step - h->plan[p].at, what = h->plan[p].what;
        if (k < 0 || k >= length(h, what)) continue;
        if (what == HS_BUILD) clock_put(h, build[k], out, &n);
        else if (what == HS_SLEEPER) {
            const int32_t *b = digit(h, 0, k < 5 ? 100 + k : 100);
            if (k < 5) put(h, b, HOUSE_BAR);
            else h->s[0] = -1, clock_put(h, stands, out, &n);
            add(out, &n, b, 0);
        } else {
            const int32_t *b = h->clip[what] + 1;
            for (int j = 0; j < k; j++) b += 1 + 5 * *b;
            for (int j = 0, boxes = *b++; j < boxes; j++, b += 5) put(h, b, HOUSE_BAR), add(out, &n, b, 0);
        }
    }
    if (h->step >= h->until) h->until = h->plans = 0;
    return n;
}

/* ---- chalk ---- */

/* The chalk is laid over the finished drawing, so no line can stand elsewhere than today, and it only takes dots away. A dot belongs to
 * a wide line when a square of HOME_CHALK_FROM dots of ink fits in there. The grain lies still on the page, so a thing drawn again gets the same dots. */
#if HOME_CHALK_FROM > 0
enum { K = HOME_CHALK_FROM };
_Static_assert(K <= 8, "the store for the rows is 8 deep");
static uint8_t most(uint8_t a, uint8_t b) { return a > b ? a : b; }
static uint8_t least(uint8_t a, uint8_t b) { return a < b ? a : b; }
static const uint8_t *row_at(const house *h, int y) { return h->page + (y < 0 ? 0 : y >= HOUSE_H ? HOUSE_H - 1 : y) * HOUSE_W; }
/* wide[y & 7][x]: 0 where the K dots from x on are ink. low[y & 7][x]: 0 where that is so in the K rows up to y, too. */
static void chalk_row(house *h, int y, int x0, int x1) {
    const uint8_t *p = row_at(h, y);
    uint8_t *w = h->wide[y & 7], *l = h->low[y & 7];
    memcpy(w + x0, p + x0, (size_t)(x1 - x0)), memset(w + x1, p[x1 - 1], K);
    for (int k = 1; k < K; k++) for (int x = x0; x < x1; x++) w[x] = most(w[x], w[x + 1]);
    memcpy(l + x0, w + x0, (size_t)(x1 - x0));
    for (int k = 1; k < K; k++) { const uint8_t *q = h->wide[(y - k) & 7]; for (int x = x0; x < x1; x++) l[x] = most(l[x], q[x]); }
}
static void chalk_lay(house *h, int y, int x0, int x1, uint8_t *to) { /* low is there up to row y + K - 1 */
    const uint8_t *p = row_at(h, y), *up = row_at(h, y - 1), *down = row_at(h, y + 1), *g = chalk_grain[y & 255];
    uint8_t in[HOUSE_W + 16];
    memcpy(in + K, h->low[y & 7] + x0, (size_t)(x1 - x0)), memset(in, 255, K);
    for (int k = 1; k < K; k++) { const uint8_t *q = h->low[(y + k) & 7] + x0; for (int x = 0; x < x1 - x0; x++) in[x + K] = least(in[x + K], q[x]); }
    for (int k = 1; k < K; k++) for (int x = x1 - x0 - 1 + K; x > 0; x--) in[x] = least(in[x], in[x - 1]);
    for (int x = x0; x < x1; x++) {
        uint8_t rim = (uint8_t)(up[x] | down[x] | p[x ? x - 1 : 0] | p[x < HOUSE_W - 1 ? x + 1 : x]), much = rim ? CHALK_EDGE : CHALK_FULL;
        to[x] = (uint8_t)(p[x] | (in[x - x0 + K] ? 0 : much > g[x & 255] ? 0 : 255));
    }
}
/* The rooms stay clean: what lies this far inside their walls. */
static box clean(int i) { return (box){house_rooms[i].x + 8, house_rooms[i].y + 8, house_rooms[i].w - 16, 184}; }
static int inside(box a, box b) { return a.x >= b.x && a.y >= b.y && a.x + a.w <= b.x + b.w && a.y + a.h <= b.y + b.h; }
#endif

box house_out(house *h, box b, int chalk) {
    box changed = {0, 0, 0, 0};
    b = box_cut(b, (box){0, 0, HOUSE_W, HOUSE_H});
    if (box_empty(b)) return changed;
#if HOME_CHALK_FROM > 0
    uint8_t line[HOUSE_W];
    for (int i = 0; i < HOUSE_MORE; i++) if (inside(b, clean(i))) chalk = 0;
    if (chalk) b = box_cut((box){b.x - K, b.y - K, b.w + 2 * K, b.h + 2 * K}, (box){0, 0, HOUSE_W, HOUSE_H}); /* a line that goes on beside it may be wide or narrow now */
    int a0 = b.x - 2 * K < 0 ? 0 : b.x - 2 * K, a1 = b.x + b.w + 2 * K > HOUSE_W ? HOUSE_W : b.x + b.w + 2 * K;
    if (chalk) for (int y = b.y - K + 1; y < b.y + K - 1; y++) chalk_row(h, y, a0, a1);
#else
    (void)chalk;
#endif
    int l = HOUSE_W, r = -1, t = -1, u = -1, x1 = b.x + b.w;
    for (int y = b.y; y < b.y + b.h; y++) {
        const uint8_t *from = h->page + y * HOUSE_W;
        uint8_t *to = h->out + y * HOUSE_W;
#if HOME_CHALK_FROM > 0
        if (chalk) {
            chalk_row(h, y + K - 1, a0, a1);
            if (y < HOUSE_BAR) memcpy(line, from, sizeof line);
            else chalk_lay(h, y, a0, a1, line);
            for (int i = 0; i < HOUSE_MORE; i++) { box c = clean(i); if (y >= c.y && y < c.y + c.h) memcpy(line + c.x, from + c.x, (size_t)c.w); }
            from = line;
        }
#endif
        if (!memcmp(from + b.x, to + b.x, (size_t)b.w)) continue;
        int i = b.x, j = x1 - 1;
        while (from[i] == to[i]) i++;
        while (from[j] == to[j]) j--;
        l = i < l ? i : l, r = j > r ? j : r, t = t < 0 ? y : t, u = y;
        memcpy(to + i, from + i, (size_t)(j - i + 1));
    }
    if (u >= 0) changed = (box){l, t, r - l + 1, u - t + 1};
    return changed;
}
