/* house.h: Home is a house cut open, each room an app (his pick, SPEC.md section 0, nos. 79 and 80). The Mac draws every piece beforehand
 * (design/inkos/round2/src/house-kit.js -> house.bin): the page awake without its clock and date, the night page, every digit of the clock in every place
 * and state, and the movements, as boxes of dots that lie opaque on the page. This file only puts them together, in a page of its own (house_page, a byte
 * a dot); the host copies the boxes to the screen. Time never comes from here: the host calls house_step() once per picture, HOUSE_MS apart. */
#ifndef DESK_HOUSE_INCLUDED
#define DESK_HOUSE_INCLUDED
#include "pen.h"
#include "house_places.h"

enum { HOUSE_W = 1072, HOUSE_H = 1448, HOUSE_MS = 167, HOUSE_MOST = 24, HOUSE_BAR = 40 /* the rows above belong to the top bar */ };
enum { HS_GLOBE, HS_GEARS, HS_ROBOT, HS_READER, HS_DRAWER, HS_PENCIL, HS_SCREEN, HS_RUNNER, HS_ROOMS, HS_SLEEPER = HS_ROOMS, HS_PIECES, HS_BUILD = HS_PIECES, HS_FALL };
enum { HP_PILE_NONE, HP_PILE_BOTH, HP_PILE_PLANKS };
typedef struct { int x, y, w, h; } house_box;

static uint8_t house_page[HOUSE_W * HOUSE_H];
static struct {
    uint8_t *file; const int *n; long size; /* house.bin; its numbers; its length */
    const int *digit; int digits; const int *pile; int clips; const int *clip[HS_ROOMS]; /* where they begin */
    int count, d[4];                        /* the clock: how many digits, which */
    int s[4], piled;                        /* what stands of each digit: its state, -1 nothing; the pile */
    int step, until;                        /* the picture that comes next; the programme ends before this one. until 0: nothing moves */
    struct { int what, at; } plan[12]; int plans;
    int last;                               /* the piece that moved last by itself */
} hs = {.last = -1};

static const uint8_t *house_dots(int at) { return hs.file + hs.n[0] + at; }
static void house_put_from(const int *b, int top) { /* x, y, w, h, where its dots are; nothing above row top */
    if (!b || !b[2]) return;
    const uint8_t *p = house_dots(b[4]);
    for (int y = b[1]; y < b[1] + b[3]; y++) {
        if (y < top) { p += b[2] / 8; continue; }
        uint8_t *d = house_page + y * HOUSE_W + b[0];
        for (int i = 0; i < b[2]; i++) d[i] = p[i >> 3] & (128 >> (i & 7)) ? 0 : 255;
        p += b[2] / 8;
    }
}
static void house_put(const int *b) { house_put_from(b, HOUSE_BAR); }
/* Rows y0 .. y1 - 1 of the awake or the night page. */
static void house_rows(int night, int y0, int y1) {
    int b[5] = {0, y0, HOUSE_W, y1 - y0, hs.n[night ? 2 : 1] + y0 * HOUSE_W / 8};
    house_put_from(b, 0);
}
static const int *house_digit(int i, int state) {
    for (const int *d = hs.digit, *e = d + 9 * hs.digits; d < e; d += 9) if (d[0] == hs.count && d[1] == i && d[2] == hs.d[i] && d[3] == state) return d + 4;
    return 0;
}
/* Is the file whole? Every box must lie on the page and its dots in the file. */
static int house_check(void) {
    const int *n = hs.n, *e = (const int *)(hs.file + hs.size);
    if (n[0] < 64 || n[0] > hs.size || n[1] != 0 || n[2] != HOUSE_W * HOUSE_H / 8) return 0;
    e = n + (n[0] - 4) / 4;
    long dots = hs.size - n[0];
#define HOUSE_OK(b) ((b)[0] >= 0 && (b)[1] >= 0 && (b)[2] >= 0 && (b)[3] >= 0 && !((b)[0] & 7) && !((b)[2] & 7) && (b)[0] + (b)[2] <= HOUSE_W && (b)[1] + (b)[3] <= HOUSE_H && (b)[4] >= 0 && (b)[4] + (long)(b)[2] / 8 * (b)[3] <= dots)
    if (dots < 2L * HOUSE_W * HOUSE_H / 8) return 0;
    const int *p = n + 4;
    hs.digits = n[3], hs.digit = p;
    if (hs.digits < 1 || hs.digits > 2000 || p + 9 * hs.digits + 11 > e) return 0;
    for (int i = 0; i < hs.digits; i++, p += 9) if (!HOUSE_OK(p + 4)) return 0;
    hs.pile = p;
    if (!HOUSE_OK(p) || !HOUSE_OK(p + 5)) return 0;
    p += 10, hs.clips = *p++;
    if (hs.clips != HS_ROOMS) return 0;
    for (int c = 0; c < HS_ROOMS; c++) {
        if (p >= e || *p < 1 || *p > 99) return 0;
        hs.clip[c] = p;
        for (int k = *p++; k > 0; k--) {
            if (p >= e || *p < 0 || *p > HOUSE_MOST) return 0;
            int boxes = *p++;
            if (p + 5 * boxes > e) return 0;
            for (; boxes > 0; boxes--, p += 5) if (!HOUSE_OK(p)) return 0;
        }
    }
    return 1;
#undef HOUSE_OK
}
/* Reads the house. Returns 0, or -1 (then there is no Home to show). */
static int house_load(const char *dir) {
    char path[256];
    snprintf(path, sizeof path, "%s/house.bin", dir);
    FILE *f = fopen(path, "rb");
    if (!f) { fprintf(stderr, "desk: no %s\n", path); return -1; }
    fseek(f, 0, SEEK_END), hs.size = ftell(f), rewind(f);
    int ok = hs.size > 64 && hs.size < 16000000 && (hs.file = malloc(hs.size)) && (long)fread(hs.file, 1, hs.size, f) == hs.size && !memcmp(hs.file, "HSE1", 4);
    fclose(f);
    if (ok) hs.n = (const int *)(hs.file + 4), ok = house_check();
    if (!ok) fprintf(stderr, "desk: %s is damaged\n", path);
    return ok ? 0 : -1;
}

/* The time of the clock: 12 hours, no zero in front. Returns 1 if it is another one than before. */
static int house_time(int hour, int minute) {
    int h = hour % 12 ? hour % 12 : 12, d[4] = {h / 10, h % 10, minute / 10, minute % 10}, skip = h < 10, new = hs.count != 4 - skip;
    hs.count = 4 - skip;
    for (int i = 0; i < hs.count; i++) { if (hs.d[i] != d[i + skip]) new = 1; hs.d[i] = d[i + skip]; }
    return new;
}
enum { HOUSE_BRICKS = 5, HOUSE_PLANKS = 2, HOUSE_PENCILS = 3 }; /* the states in which a digit stands complete */
static int house_kind(int i) { return i == hs.count - 1 ? HOUSE_PENCILS : i == hs.count - 2 ? HOUSE_PLANKS : HOUSE_BRICKS; }

static void house_add(house_box *out, int *n, const int *a, const int *b) { /* the box around both */
    int l = 1 << 20, t = 1 << 20, r = -1, u = -1;
    for (int k = 0; k < 2; k++) {
        const int *q = k ? b : a;
        if (!q || !q[2]) continue;
        if (q[0] < l) l = q[0];
        if (q[1] < t) t = q[1];
        if (q[0] + q[2] > r) r = q[0] + q[2];
        if (q[1] + q[3] > u) u = q[1] + q[3];
    }
    if (t < HOUSE_BAR) t = HOUSE_BAR;
    if (r > l && u > t && *n < HOUSE_MOST) out[(*n)++] = (house_box){l, t, r - l, u - t};
}
/* Brings the clock into this state: rows of bricks, planks, pencils (-1 nothing), the pile. Adds what changes to out. */
static void house_clock(int bricks, int planks, int pencils, int pile, house_box *out, int *n) {
    const int *old[4], *was = hs.piled ? hs.pile + 5 * (hs.piled - 1) : 0;
    int moved[4];
    for (int i = 0; i < hs.count; i++) {
        int k = house_kind(i), s = k == HOUSE_BRICKS ? bricks : k == HOUSE_PLANKS ? planks : pencils;
        old[i] = hs.s[i] >= 0 ? house_digit(i, hs.s[i]) : 0, moved[i] = s != hs.s[i], hs.s[i] = s;
    }
    house_rows(0, HOUSE_BAR, HOUSE_DATE_TOP); /* all above the roof, and its upper line: what stands there touches it */
    const int *now = pile ? hs.pile + 5 * (pile - 1) : 0;
    house_put(now);
    for (int i = 0; i < hs.count; i++) {
        const int *b = hs.s[i] >= 0 ? house_digit(i, hs.s[i]) : 0;
        house_put(b);
        if (moved[i]) house_add(out, n, old[i], b);
    }
    if (pile != hs.piled) house_add(out, n, was, now);
    hs.piled = pile;
}
static void house_date(const char *date, int night) {
    pen_on(house_page, HOUSE_W, HOUSE_W, HOUSE_H), pen_seed(41);
    pen_write(date, HOUSE_W / 2, HOUSE_DATE_Y, 1.85f, 1, 0, !night);
}
/* The whole page at rest, or asleep. Nothing moves afterwards. */
static void house_draw(int night, const char *date) {
    house_box out[HOUSE_MOST];
    int n = 0;
    hs.until = hs.plans = 0;
    house_rows(night, 0, HOUSE_H);
    if (!night) {
        hs.piled = 0;
        for (int i = 0; i < 4; i++) hs.s[i] = -1;
        house_clock(HOUSE_BRICKS, HOUSE_PLANKS, HOUSE_PENCILS, 0, out, &n);
    }
    house_date(date, night);
}

/* ---- movements ---------------------------------------------------------------------------------------------------- */

static int house_moves(void) { return hs.until > 0; }
static int house_length(int what) { return what < HS_ROOMS ? *hs.clip[what] : what == HS_SLEEPER ? 6 : what == HS_BUILD ? 12 : 6; }
static void house_plan(int what, int at) {
    if (hs.plans >= 12) return;
    hs.plan[hs.plans].what = what, hs.plan[hs.plans++].at = at;
    if (at + house_length(what) > hs.until) hs.until = at + house_length(what);
}
static void house_begin(void) { hs.step = hs.until = hs.plans = 0; }
/* Coming Home: everything once within ten seconds, at most two at a time (design: moves.js HOME). waking: the clock is built first. */
static void house_home(int waking) {
    static const struct { int what, at; } all[] = {{HS_GLOBE, 11}, {HS_DRAWER, 18}, {HS_ROBOT, 21}, {HS_PENCIL, 28}, {HS_RUNNER, 30}, {HS_GEARS, 33}, {HS_READER, 45}, {HS_SCREEN, 47}, {HS_SLEEPER, 54}};
    house_begin();
    if (waking) house_plan(HS_BUILD, 0);
    for (int i = 0; i < (int)(sizeof all / sizeof *all); i++) house_plan(all[i].what, all[i].at - (waking ? 0 : 8));
}
/* Now and then one piece, never the same twice in a row. r: any number. */
static int house_piece(unsigned r) {
    int what = r % (HS_PIECES - 1);
    if (hs.last >= 0 && what >= hs.last) what++;
    hs.last = what;
    house_begin(), house_plan(what, 0);
    return what;
}
static void house_falls(void) { house_begin(), house_plan(HS_FALL, 0); }

static void house_dark(const char *name) { /* the light in this room goes out, or on again */
    for (int i = 0; i < (int)(sizeof house_rooms / sizeof *house_rooms); i++) {
        if (strcmp(house_rooms[i].name, name)) continue;
        int x = house_rooms[i].x + 4, y = house_rooms[i].y + 4, w = house_rooms[i].w - 8, h = house_rooms[i].h - 58;
        for (int j = y; j < y + h; j++) for (int k = x; k < x + w; k++) house_page[j * HOUSE_W + k] ^= 255;
    }
}
static void house_dark_box(const char *name, house_box *out, int *n) {
    house_dark(name);
    for (int i = 0; i < (int)(sizeof house_rooms / sizeof *house_rooms); i++)
        if (!strcmp(house_rooms[i].name, name) && *n < HOUSE_MOST) out[(*n)++] = (house_box){house_rooms[i].x + 4, house_rooms[i].y + 4, house_rooms[i].w - 8, house_rooms[i].h - 58};
}
/* The next picture: draws it into house_page and returns how many boxes of it changed. After the last one everything is at rest (house_moves() is 0). */
static int house_step(house_box *out) {
    static const signed char build[12][4] = {{0, -1, -1, HP_PILE_BOTH}, {0, -1, -1, HP_PILE_BOTH}, {1, -1, -1, HP_PILE_PLANKS}, {2, -1, -1, HP_PILE_PLANKS}, {3, -1, -1, HP_PILE_PLANKS}, {4, 0, -1, 0}, {5, 1, -1, 0}, {5, 2, -1, 0}, {5, 2, 1, 0}, {5, 2, 3, 0}, {5, 2, 2, 0}, {5, 2, 3, 0}};
    static const signed char fall[6][4] = {{5, 2, 4, 0}, {5, 2, -1, 0}, {4, 1, -1, 0}, {3, 0, -1, 0}, {2, -1, -1, HP_PILE_PLANKS}, {1, -1, -1, HP_PILE_PLANKS}};
    int n = 0, step = hs.step++;
    for (int p = 0; p < hs.plans; p++) {
        int k = step - hs.plan[p].at, what = hs.plan[p].what;
        if (k < 0 || k >= house_length(what)) continue;
        if (what == HS_BUILD) house_clock(build[k][0], build[k][1], build[k][2], build[k][3], out, &n);
        else if (what == HS_FALL) {
            house_clock(fall[k][0], fall[k][1], fall[k][2], fall[k][3], out, &n);
            if (k == 1) house_dark_box("Files", out, &n), house_dark_box("Settings", out, &n);
            if (k == 3) house_dark_box("Notes", out, &n), house_dark_box("Terminal", out, &n);
            if (k == 5) house_dark_box("Web", out, &n), house_dark_box("Sonnet", out, &n);
        } else if (what == HS_SLEEPER) {
            const int *b = house_digit(0, k < 5 ? 100 + k : 100);
            if (k < 5) house_put(b), house_add(out, &n, b, 0);
            else hs.s[0] = -1, house_clock(HOUSE_BRICKS, HOUSE_PLANKS, HOUSE_PENCILS, 0, out, &n), house_add(out, &n, b, 0);
        } else {
            const int *b = hs.clip[what] + 1;
            for (int j = 0; j < k; j++) b += 1 + 5 * *b;
            for (int j = 0, boxes = *b++; j < boxes; j++, b += 5) house_put(b), house_add(out, &n, b, 0);
        }
    }
    if (hs.step >= hs.until) hs.until = hs.plans = 0;
    return n;
}
#endif
