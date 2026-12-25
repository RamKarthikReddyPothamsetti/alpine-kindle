/* house.c: see house.h. The file is described at the top of design/inkos/home/src/build.js. */
#include <fcntl.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#include "house.h"
#include "kit.h"

/* ---- the file ---- */

enum { N_W = 1, N_SCREEN, N_H, N_PAGE, N_DATE = 6, N_SECONDS = 8, N_CLOCK = 11, N_HANDS = 15, N_ROOMS = 18, N_ROOM, ROOM_N = 8, DIGIT_N = 9, WHOLE = 9 };

/* Every box must lie on the page and its dots in the file: only then nothing below has to ask again. */
static int fits(const house *h, const int32_t *b) {
    long dots = h->size - h->n[0];
    return b[0] >= 0 && b[1] >= 0 && b[2] >= 0 && b[3] >= 0 && b[2] <= h->w && b[3] <= h->h && !((b[0] | b[2]) & 7) && b[0] <= h->w - b[2] && b[1] <= h->h - b[3] && b[4] >= 0 && b[4] + (long)b[2] / 8 * b[3] <= dots;
}
static int whole(house *h, int w, int screen) {
    const int32_t *n = h->n, *p = n + N_ROOM, *end;
    if (n[0] < 512 || (n[0] & 3) || n[0] > h->size || n[N_W] != w || n[N_SCREEN] != screen || n[N_H] < screen || n[N_H] > HOUSE_DOTS / w || n[N_ROOMS] != ROOMS) return 0;
    h->w = w, h->h = n[N_H], h->screen = screen, end = n + (n[0] - 4) / 4;
    if (!fits(h, (int32_t[]){0, 0, w, h->h, n[N_PAGE + PAGE_DAY]}) || !fits(h, (int32_t[]){0, 0, w, screen, n[N_PAGE + PAGE_NIGHT]})) return 0;
    if (!fits(h, (int32_t[]){(n[N_HANDS] - 72) & ~7, n[N_HANDS + 1] - 72, 144, 144, 0}) || n[N_HANDS + 2] < 100 || n[N_HANDS + 2] > 1000) return 0;
    h->room = p, p += ROOMS * ROOM_N;
    if (p + 1 > end || !fits(h, (int32_t[]){n[N_CLOCK], n[N_CLOCK + 1], n[N_CLOCK + 2], n[N_CLOCK + 3], 0})) return 0;
    h->digits = *p++, h->digit = p;
    if (h->digits < 1 || h->digits > 5000 || end - p < DIGIT_N * h->digits + 11) return 0;
    for (int i = 0; i < h->digits; i++, p += DIGIT_N) if (!fits(h, p + 4)) return 0;
    h->pile = p;
    if (!fits(h, p) || !fits(h, p + 5)) return 0;
    p += 10;
    if (*p++ != HS_CLIPS) return 0;
    for (int c = 0; c < HS_CLIPS; c++) {
        if (p >= end || *p < 1 || *p > 99) return 0;
        h->clip[c] = p;
        for (int k = *p++; k > 0; k--) {
            if (p >= end || *p < 0 || *p > 24) return 0;
            int boxes = *p++;
            if (end - p < 5 * boxes) return 0;
            for (; boxes > 0; boxes--, p += 5) if (!fits(h, p)) return 0;
        }
        if (c == HS_MARKS && *h->clip[c] != MARKS) return 0;
    }
    return 1;
}
int house_open(house *h, const char *file, int w, int screen) {
    struct stat st;
    int fd = open(file, O_RDONLY | O_CLOEXEC);
    if (h->file) munmap((void *)(uintptr_t)h->file, (size_t)h->size);
    h->file = 0, h->last = -1, h->until = h->plans = 0, h->w = w, h->h = h->screen = screen;
    for (int i = 0; i < 256; i++) for (int k = 0; k < 8; k++) ((uint8_t *)&h->eight[i])[k] = i & (128 >> k) ? 0 : 255;
    memset(h->page, 255, sizeof h->page), memset(h->out, 255, sizeof h->out);
    if (fd < 0) return -1;
    if (!fstat(fd, &st) && st.st_size > 512 && st.st_size < 32000000) {
        void *m = mmap(0, (size_t)st.st_size, PROT_READ, MAP_PRIVATE, fd, 0);
        if (m != MAP_FAILED) h->file = m, h->size = (long)st.st_size, h->n = (const int32_t *)(const void *)(h->file + 4);
    }
    close(fd);
    if (h->file && (memcmp(h->file, "HSE7", 4) || !whole(h, w, screen))) munmap((void *)(uintptr_t)h->file, (size_t)h->size), h->file = 0, h->h = screen;
    return h->file ? 0 : -1;
}

/* ---- the page ---- */

static int rows(const house *h) { return h->where == PAGE_NIGHT ? h->screen : h->h; }
static const int32_t *clock_box(const house *h) { return h->n + N_CLOCK; }
/* b: x, y, w, h, where its dots are; up: so many rows above its place. Only what lies under the bar. */
static void put(house *h, const int32_t *b, int up) {
    if (!b || !b[2]) return;
    const uint8_t *p = h->file + h->n[0] + b[4], *empty = h->file + h->n[0] + h->n[N_PAGE + h->where] + b[1] * (h->w / 8) + b[0] / 8;
    for (int y = b[1] - up; y < b[1] + b[3] - up; y++, p += b[2] / 8, empty += h->w / 8) {
        if (y < HOUSE_BAR || y >= rows(h)) continue;
        uint8_t *to = h->page + y * h->w + b[0];
        if (!up) for (int i = 0; i < b[2] / 8; i++) memcpy(to + i * 8, &h->eight[p[i]], 8);
        else for (int i = 0; i < b[2] / 8; i++) { /* in the air: only what is its own, not the roof it stood on */
            uint64_t there, not_its_own = h->eight[p[i] ^ empty[i]];
            memcpy(&there, to + i * 8, 8), there = (there & not_its_own) | (h->eight[p[i]] & ~not_its_own), memcpy(to + i * 8, &there, 8);
        }
    }
}
/* The empty page in this box: x and w count in whole bytes. */
static void ground(house *h, box b) {
    const uint8_t *p = h->file + h->n[0] + h->n[N_PAGE + h->where];
    for (int y = b.y; y < b.y + b.h; y++) for (int i = b.x / 8; i < (b.x + b.w) / 8; i++) memcpy(h->page + y * h->w + i * 8, &h->eight[p[y * (h->w / 8) + i]], 8);
}
static const int32_t *shape_of(const house *h, int i, house_digit d) {
    for (const int32_t *q = h->digit, *e = q + DIGIT_N * h->digits; q < e; q += DIGIT_N) if (q[0] == h->count && q[1] == i && q[2] == d.digit && q[3] == d.stands) return q + 4;
    return 0;
}
static int pieces(const house *h, int i, house_digit d) { /* of how many pieces it is made */
    int most = 0;
    for (const int32_t *q = h->digit, *e = q + DIGIT_N * h->digits; q < e; q += DIGIT_N) if (q[0] == h->count && q[1] == i && q[2] == d.digit && q[3] < WHOLE && q[3] > most) most = q[3];
    return most + 1;
}
int house_time(house *h, int hour, int minute) { /* 12 hours, no zero in front */
    int o = hour % 12 ? hour % 12 : 12, d[4] = {o / 10, o % 10, minute / 10, minute % 10}, skip = o < 10, fresh = h->count != 4 - skip, new = fresh ? 2 : 0;
    h->count = 4 - skip;
    for (int i = 0; i < h->count; i++) {
        h->was[i] = h->at[i];
        if (h->at[i].digit == d[i + skip] && !fresh) continue;
        h->at[i] = (house_digit){(signed char)d[i + skip], WHOLE, 0}, new |= 1;
    }
    return new;
}
/* ---- what is true ---- */

static const int32_t *picture(const house *h, int what, int k) { /* how many boxes, then the boxes */
    const int32_t *b = h->clip[what] + 1;
    for (; k > 0; k--) b += 1 + 5 * *b;
    return b;
}
/* What a movement shows instead of the mark, picture by picture. */
static unsigned instead(int what) { return what == HS_RIDE ? 1u << MARK_BIKE : what == HS_DOTS ? 1u << MARK_ASKS : what == HS_PORTER ? 1u << MARK_PARCEL : 0; }
static void marks(house *h, unsigned which) {
    for (int m = 0; m < MARKS; m++) if (which >> m & 1) { const int32_t *b = picture(h, HS_MARKS, m); for (int j = *b++; j > 0; j--, b += 5) put(h, b, 0); }
}
static unsigned seen_marks(const house *h) { return h->marks & ~(h->brings ? 1u << MARK_PARCEL : 0); }
int house_true(house *h, unsigned now, box *out) {
    unsigned was = seen_marks(h), is;
    int n = 0;
    for (int p = 0; h->until && p < h->plans; p++) if (instead(h->plan[p].what) & (h->marks ^ now)) return 0;
    h->marks = now, is = seen_marks(h);
    if (!h->file || h->where != PAGE_DAY || was == is) return 0;
    for (int m = 0; m < MARKS; m++) {
        if (!((was ^ is) >> m & 1)) continue;
        box all = {0, 0, 0, 0};
        const int32_t *b = picture(h, HS_MARKS, m);
        for (int j = *b++; j > 0; j--, b += 5) { box q = {b[0], b[1], b[2], b[3]}; if (!(is >> m & 1)) ground(h, q); all = box_join(all, q); }
        out[n++] = all;
    }
    return marks(h, is), n;
}
box house_hands(house *h, int *x, int *y, int *size) {
    if (!h->file || h->where != PAGE_DAY) return (box){0, 0, 0, 0};
    const int32_t *n = h->n + N_HANDS;
    *x = n[0] + h->shakes / 1000, *y = n[1], *size = n[2];
    box b = {(n[0] - 72) & ~7, n[1] - 72, 144, 144};
    if (!h->shakes) ground(h, b); /* while it rings the picture itself has just put the empty face there */
    return b;
}

enum { NO_PILE, BOTH, ONLY_PLANKS };
static void add(box *out, int *n, const house *h, const int32_t *b, int up) {
    if (!b || !b[2] || *n >= 24) return;
    box q = box_cut((box){b[0], b[1] - up, b[2], b[3]}, (box){0, HOUSE_BAR, h->w, rows(h) - HOUSE_BAR});
    if (!box_empty(q)) out[(*n)++] = q;
}
static int alike(house_digit a, house_digit b) { return a.digit == b.digit && a.stands == b.stands && a.up == b.up; }
/* Brings the clock into this state. */
static void clock_put(house *h, const house_digit to[4], int piled, box *out, int *n) {
    const int32_t *c = clock_box(h);
    int first = *n;
    for (int i = 0; i < h->count; i++) if (!alike(h->at[i], to[i])) add(out, n, h, shape_of(h, i, h->at[i]), h->at[i].up), add(out, n, h, shape_of(h, i, to[i]), to[i].up), h->at[i] = to[i];
    if (piled != h->piled) { if (h->piled) add(out, n, h, h->pile + 5 * (h->piled - 1), 0); if (piled) add(out, n, h, h->pile + 5 * (piled - 1), 0); h->piled = piled; }
    if (*n == first) return;
    for (int i = first; i < *n; i++) ground(h, box_cut(out[i], (box){c[0], c[1], c[2], c[3]})); /* the clock's box ends in the line it stands on; what is below stays as it is: the date */
    if (piled) put(h, h->pile + 5 * (piled - 1), 0);
    for (int i = 0; i < h->count; i++) put(h, shape_of(h, i, h->at[i]), h->at[i].up); /* all of them: they stand close */
}
static void all_stand(const house *h, house_digit to[4]) { for (int i = 0; i < 4; i++) to[i] = h->at[i], to[i].stands = WHOLE, to[i].up = 0; }
static void in_pieces(const house *h, house_digit to[4]) { for (int i = 0; i < 4; i++) to[i] = h->at[i], to[i].stands = i ? -1 : 0, to[i].up = 0; }
void house_draw(house *h, int page, int clock) {
    box out[24];
    int n = 0;
    house_digit to[4];
    h->until = h->plans = h->shakes = 0, h->where = page;
    if (!h->file) { memset(h->page, 255, sizeof h->page); return; }
    ground(h, (box){0, 0, h->w, rows(h)});
    if (page != PAGE_DAY) return;
    if (h->found) house_find(h, h->found);
    marks(h, seen_marks(h));
    if (clock == CLOCK_NONE) return;
    if (clock == CLOCK_PIECES) in_pieces(h, to); else all_stand(h, to);
    h->piled = 0;
    for (int i = 0; i < 4; i++) h->at[i].stands = -1;
    clock_put(h, to, clock == CLOCK_PIECES ? BOTH : NO_PILE, out, &n);
}
void house_ground(house *h, box b) { if (h->file) ground(h, b); else for (int y = b.y; y < b.y + b.h; y++) memset(h->page + y * h->w + b.x, 255, (size_t)b.w); }
int house_seconds(const house *h, int *x, int *foot) { return h->file ? *x = h->n[N_SECONDS + (h->count == 4)], *foot = h->n[N_SECONDS + 2], 1 : 0; }
void house_date(const house *h, int *middle, int *foot) { *middle = h->file ? h->n[N_DATE] : h->w / 2, *foot = h->file ? h->n[N_DATE + 1] : 90; }

/* Without the drawing: two columns of plain rooms. */
box house_room(const house *h, int i) {
    if (h->file) return (box){h->room[i * ROOM_N], h->room[i * ROOM_N + 1], h->room[i * ROOM_N + 2], h->room[i * ROOM_N + 3]};
    int tall = (h->h - 120) / 6;
    return i > ILLUSIONS ? (box){0, 0, 0, 0} : (box){i % 2 * h->w / 2, 120 + i / 2 * tall, h->w / 2, tall};
}
int house_hit(const house *h, int x, int y) {
    for (int i = 0; i < ROOMS; i++) if (box_has(house_room(h, i), x, y)) return i;
    return -1;
}
box house_lamp(const house *h, int i) {
    if (h->file) return (box){h->room[i * ROOM_N + 4], h->room[i * ROOM_N + 5], h->room[i * ROOM_N + 6], h->room[i * ROOM_N + 7]};
    box b = house_room(h, i);
    return (box){b.x + 10, b.y + 10, b.w > 20 ? b.w - 20 : 0, b.h > 20 ? b.h - 20 : 0};
}

/* ---- the clock changes ---- */

enum { ROPE = 20, UP = 5, DOWN = 10 }; /* pictures; in which ones the old digit goes up and the new one comes down */
static int hangs(const house *h) { return h->clip[HS_BUILDER][0] == ROPE && h->count == 3; } /* the builder and his rope need the room at the right end of the roof */
/* What stands at place i in picture k of the change, k counted from its own beginning. */
static house_digit changing(const house *h, int i, int k, const house_digit *new) {
    static const short up[] = {26, 120, 270, 440}, down[] = {400, 270, 150, 62, 20, 0}, fall[] = {260, 90, 0, 24, 0};
    house_digit old = h->was[i], d = *new;
    int n = pieces(h, i, old), m = pieces(h, i, d);
    if (k < 0) return old;
    if (h->change == BY_ROPE) {
        if (k < UP) return old;
        if (k < UP + 4) { old.up = up[k - UP]; return old; }
        if (k < DOWN) { d.stands = -1; return d; }
        d.up = k < DOWN + 6 ? down[k - DOWN] : 0;
        return d;
    }
    if (k < 2) { old.stands = (signed char)(k ? n / 3 : n * 2 / 3); if (!old.stands) old.stands = -1; return old; } /* the old one is taken down in two goes */
    k -= 2;
    if (h->change == FALLS) d.up = k < 5 ? fall[k] : 0;
    else if (k < m - 1) d.stands = (signed char)(k + 1);
    return d;
}
static int change_takes(const house *h) { return h->change == BY_ROPE ? ROPE : (h->change == FALLS ? 8 : 9) + h->late * 3; }
static void rope(house *h, int k, box *out, int *n) {
    static int was_x, was_y; /* the rope of the picture before */
    const int32_t *c = clock_box(h), *q = shape_of(h, h->count - 1, h->at[h->count - 1]);
    if (was_y) { int32_t b[5] = {was_x, HOUSE_BAR, 16, was_y - HOUSE_BAR, 0}; box a = {b[0], b[1], b[2], b[3]}; ground(h, box_cut(a, (box){c[0], c[1], c[2], c[3]})), add(out, n, h, b, 0); if (q) put(h, q, h->at[h->count - 1].up); }
    was_y = 0;
    if (k < 2 || k > 16 || (k >= UP + 4 && k < DOWN) || !q) return;
    int top = q[1] - h->at[h->count - 1].up, end = k == 2 ? (HOUSE_BAR + top) / 2 : k == 16 ? (HOUSE_BAR + top) / 2 : top + 8, x = (q[0] + q[2] / 2) & ~7;
    if (end <= HOUSE_BAR + 2) return;
    for (int y = HOUSE_BAR; y < end; y++) { int lean = x + 6 + (y / 23 & 1); memset(h->page + y * h->w + lean, 0, 4); }
    was_x = x, was_y = end;
    add(out, n, h, (int32_t[]){x, HOUSE_BAR, 16, end - HOUSE_BAR, 0}, 0);
}

/* ---- movements ---- */

static int length(const house *h, int what) { return what < HS_CLIPS ? *h->clip[what] : what == HS_SLEEPER ? 6 : what == HS_BUILD ? 12 : change_takes(h); }
static void plan(house *h, int what, int at) {
    if (h->plans >= 12) return;
    if (what == HS_GEARS && h->marks >> MARK_BIKE & 1) what = HS_RIDE;
    if (what == HS_ROBOT && h->marks >> MARK_ASKS & 1) what = HS_DOTS;
    if (what == HS_ROBOT && h->marks >> MARK_DONE & 1) what = HS_WAVE; /* he has something to say */
    if (what == HS_DRAWER && h->brings) what = HS_PORTER, h->brings = 0;
    h->plan[h->plans].what = what, h->plan[h->plans++].at = at;
    if (at + length(h, what) > h->until) h->until = at + length(h, what);
}
static void begin(house *h) { h->shakes = h->step = h->until = h->plans = 0; }
void house_play(house *h, int what) { begin(h); if (h->file) plan(h, what, 0); }
enum { UPPER = 10 }; /* so many lines of alone[] belong to rooms that move by themselves when he comes Home (or never do so at once) */
static const struct { signed char what, room; } alone[] = {{HS_GLOBE, WEB}, {HS_GEARS, SETTINGS}, {HS_ROBOT, SONNET}, {HS_READER, BOOKS}, {HS_DRAWER, FILES}, {HS_PENCIL, NOTES}, {HS_SCREEN, TERMINAL}, {HS_WAVE, SONNET}, {HS_SLEEPER, SKY}, {HS_DISCO, DIGGER},
    {HS_SKETCH, SKETCH}, {HS_CLOCK, CLOCK}, {HS_VIDEO, VIDEO}, {HS_ILLUSIONS, ILLUSIONS}};
enum { ALONE = sizeof alone / sizeof *alone };
static int sees(const house *h, int i, int top, int foot) { box b = house_room(h, alone[i].room); return b.w && b.y >= top - b.h / 4 && b.y + b.h <= foot + b.h / 4; } /* he sees most of it */
int house_new(const house *h, int top, int foot) { for (int i = UPPER; h->file && i < ALONE; i++) if (!(h->told >> i & 1) && sees(h, i, top, foot)) return 1; return 0; }
void house_come(house *h, int waking) { /* at most two at a time */
    static const struct { int what, at; } all[] = {{HS_GLOBE, 11}, {HS_DRAWER, 18}, {HS_ROBOT, 21}, {HS_PENCIL, 28}, {HS_GEARS, 33}, {HS_READER, 45}, {HS_SCREEN, 47}, {HS_SLEEPER, 54}};
    begin(h);
    if (!h->file) return;
    if (waking) plan(h, HS_BUILD, 0);
    for (int i = 0; i < (int)(sizeof all / sizeof *all); i++) plan(h, all[i].what, all[i].at - (waking ? 0 : 8));
}
void house_minute(house *h, unsigned any) {
    int new[4], n = 0;
    begin(h);
    if (!h->file) return;
    for (int i = 0; i < h->count; i++) if (!alike(h->at[i], h->was[i])) new[n++] = i;
    if (!n) return;
    h->change = n == 1 && new[0] == h->count - 1 && hangs(h) && any % 4 < 2 ? BY_ROPE : n == 1 && h->screen > h->w && any % 4 == 2 ? FALLS : BY_HAND; /* on its side the page has no sky over the minutes to fall from */
    h->late = n - 1;
    plan(h, HS_CHANGE, 0);
    if (h->change == BY_ROPE) plan(h, HS_BUILDER, 0);
}
int house_piece(house *h, unsigned any, int top, int foot) {
    int can[ALONE], n = 0, new = house_new(h, top, foot);
    for (int i = new ? UPPER : 0; i < ALONE; i++) {
        if (!sees(h, i, top, foot) || (new ? (int)(h->told >> i & 1) : i == h->last)) continue;
        can[n++] = i;
        if (new) break; /* the new ones from above to below, each once */
    }
    if (!n) return -1;
    h->last = can[any % (unsigned)n], h->told |= 1u << h->last, house_play(h, alone[h->last].what);
    return alone[h->last].what;
}
void house_find(house *h, int what) {
    h->found = what;
    if (!h->file || what < 1 || what > FINDS || what > *h->clip[HS_FINDS]) return;
    const int32_t *b = picture(h, HS_FINDS, what - 1);
    for (int j = 0, boxes = *b++; j < boxes; j++, b += 5) put(h, b, 0);
}
int house_step(house *h, box *out) {
    static const struct { signed char bricks, planks, pencils; short up; signed char pile; } build[12] = /* the clock is built again when he wakes it */
        {{0, 0, 0, 0, BOTH}, {0, 0, 0, 0, BOTH}, {1, 0, 0, 0, ONLY_PLANKS}, {2, 0, 0, 0, ONLY_PLANKS}, {3, 0, 0, 0, ONLY_PLANKS}, {4, 1, 0, 0, 0}, {5, 2, 0, 0, 0}, {5, 3, 0, 0, 0}, {5, 3, 1, 110, 0}, {5, 3, 1, 0, 0}, {5, 3, 1, 22, 0}, {5, 3, 1, 0, 0}};
    static house_digit new[4];
    int n = 0, step = h->step++;
    unsigned still = seen_marks(h), drawn = 0; /* the marks that nothing moves now */
    if (!step) memcpy(new, h->at, sizeof new); /* what will stand there in the end */
    for (int p = 0; p < h->plans; p++) if (step < h->plan[p].at + length(h, h->plan[p].what) && (step >= h->plan[p].at || h->plan[p].what == HS_PORTER)) still &= ~instead(h->plan[p].what);
    for (int p = 0; p < h->plans; p++) {
        int k = step - h->plan[p].at, what = h->plan[p].what;
        house_digit to[4];
        if (k < 0 || k >= length(h, what)) continue;
        if (what == HS_BUILD) {
            for (int i = 0; i < h->count; i++) {
                int m = pieces(h, i, h->at[i]), last = h->count - 1, stands = i < last - 1 ? (build[k].bricks == 5 ? WHOLE : build[k].bricks) : i < last ? (build[k].planks == 3 ? WHOLE : (m * build[k].planks + 2) / 3) : build[k].pencils ? WHOLE : 0;
                to[i] = h->at[i], to[i].stands = (signed char)(stands || !i ? stands == m ? WHOLE : stands : -1), to[i].up = i == last && h->screen > h->w ? build[k].up : 0;
            }
            clock_put(h, to, build[k].pile, out, &n);
        } else if (what == HS_CHANGE) {
            if (!k) for (int i = 0; i < h->count; i++) h->at[i] = h->was[i]; /* what he sees until now */
            for (int i = 0, late = 0; i < h->count; i++) to[i] = alike(h->was[i], new[i]) ? new[i] : changing(h, i, k - 3 * late++, &new[i]);
            clock_put(h, to, 0, out, &n);
            if (h->change == BY_ROPE) rope(h, k, out, &n);
        } else if (what == HS_SLEEPER) {
            house_digit d = h->at[0];
            d.stands = (signed char)(100 + k);
            const int32_t *b = k < 5 ? shape_of(h, 0, d) : 0;
            if (b) put(h, b, 0), add(out, &n, h, b, 0);
            else if (k == 5) { b = shape_of(h, 0, h->at[0]); if (b) put(h, b, 0), add(out, &n, h, b, 0); }
        } else {
            const int32_t *b = picture(h, what, k);
            for (int j = 0, boxes = *b++; j < boxes; j++, b += 5) put(h, b, 0), add(out, &n, h, b, 0), drawn = 1;
            if (what == HS_CLOCK) h->shakes = k == length(h, what) - 1 ? 0 : (k % 2 ? 5 : -5) * h->n[N_HANDS + 2];
            if (what == HS_DISCO || what == HS_DIG) house_find(h, h->found); /* the light runs over the whole room, and he stands close to it: what he has found lies there still */
        }
    }
    if (drawn) marks(h, still); /* a movement lies opaque over what stood there */
    if (h->step >= h->until) h->until = h->plans = h->shakes = 0;
    return n;
}

/* ---- what he sees ---- */

box house_out(house *h, box b) {
    box changed = {0, 0, 0, 0};
    const int w = h->w, tall = rows(h);
    b = box_cut((box){b.x - 1, b.y - 1, b.w + 2, b.h + 2}, (box){0, 0, w, tall}); /* the dots around it may look different, too */
    if (box_empty(b)) return changed;
    uint8_t from[1448];
    int l = w, r = -1, t = -1, u = -1, x1 = b.x + b.w;
    for (int y = b.y; y < b.y + b.h; y++) {
        const uint8_t *at = h->page + y * w;
        kit_smooth(y ? at - w : at, at, y + 1 < tall ? at + w : at, b.x, x1, w, from);
        uint8_t *to = h->out + y * w;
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
