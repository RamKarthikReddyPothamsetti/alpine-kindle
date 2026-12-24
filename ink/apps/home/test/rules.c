/* rules.c: Home with a clock of its own, so that a night takes a moment. Ink is played by the few functions below: one page, painted as app.c paints it.
 * ours against today's house, every picture of every movement; what he sees is always what the house is; and the times, the alarms, the taps. */
#define HOME_TEST
#include "../home.c"
#include "old.h"
#include <math.h>

static double steady = 1e6, wall; /* ms */
static int reads, battery_now = 72, checks, failed, wakes, alarms_off = 1, paints, films, texts;
static double alarm_at;
static int idle;
static char opened[32];
static uint8_t seen[WIRE_PAGE], before[HOUSE_W * HOUSE_H];
static box dirty;
static home h;
static ink_app a;

static void ok(int good, const char *what, long n) { checks++; if (!good) failed++, printf("FAILED: %s (%ld)\n", what, n); }

double facts_steady(const facts *f) { (void)f; return steady; }
double facts_clock(const facts *f) { (void)f; return wall; }
void facts_open(facts *f, const char *root) { (void)root, memset(f, 0, sizeof *f); }
void facts_read(facts *f, bar_facts *b) { (void)f; reads++, *b = (bar_facts){battery_now, 0, 3, 1}; }

void ink_change(ink_app *x, box b) { (void)x; dirty = box_join(dirty, box_cut(b, ink_all(x))); }
void ink_timer(ink_app *x, int ms) { (void)x; alarms_off = ms < 0, alarm_at = steady + ms; }
void ink_open_app(ink_app *x, const char *name) { (void)x; snprintf(opened, sizeof opened, "%s", name); }
static int saver;
int ink_saver(const ink_app *x) { (void)x; return saver; }
void ink_leaves(ink_app *x) { (void)x; }
void ink_leave(ink_app *x) { (void)x; ok(0, "Home leaves", 0); }
void ink_look(ink_app *x, int look, box b) { (void)x; ok(!box_empty(b), "a look for nothing", look); if (look == INK_FILM) films++; else texts++; }
int ink_run(ink_app *x, const ink_calls *c, void *me) { (void)x, (void)c, (void)me; return 0; }

static void paint(void) {
    if (!a.visible || box_empty(dirty)) return;
    paper p = {seen, WIRE_W, WIRE_H, WIRE_STRIDE, dirty};
    for (int y = dirty.y; y < dirty.y + dirty.h; y++) memset(seen + y * WIRE_STRIDE + dirty.x, 255, (size_t)dirty.w);
    calls.draw(&a, &p, dirty), dirty = (box){0, 0, 0, 0}, paints++;
}
static int right(void) { /* he sees what `out` holds, turned over in the dark look: the page, with grey only where black and white meet */
    uint8_t turn = a.dark && h.page != NIGHT ? 255 : 0;
    for (int y = 0; y < HOUSE_H; y++) for (int x = 0; x < HOUSE_W; x++) if ((seen[y * WIRE_STRIDE + x] ^ turn) != h.house.out[y * HOUSE_W + x]) return 0;
    for (int y = 0; y < HOUSE_H; y++) for (int x = 0; x < HOUSE_W; x++) {
        int v = h.house.out[y * HOUSE_W + x], black = 0, white = 0;
        if (v == h.house.page[y * HOUSE_W + x]) continue;
        for (int j = y ? y - 1 : 0; j <= y + 1 && j < HOUSE_H; j++) for (int i = x ? x - 1 : 0; i <= x + 1 && i < HOUSE_W; i++) if (h.house.page[j * HOUSE_W + i]) white = 1; else black = 1;
        if ((v != 85 && v != 170) || !black || !white) return 0;
    }
    return 1;
}
static int same_page = -1; /* what Home said when he came back: may he see the page as he left it? */
static void come(int kind) { static int look; a.visible = 1, same_page = kind == WIRE_AGAIN ? !calls.same || calls.same(&a) : -1; if (kind == WIRE_NIGHT || look != a.dark) dirty = ink_all(&a); look = a.dark; calls.show(&a, "", kind), paint(); }
static void go(void) { char place[WIRE_TEXT] = ""; calls.hide(&a, place), a.visible = 0; }
/* Lets time pass; the alarm rings when it is due. */
static void pass(double ms) {
    double end = steady + ms;
    while (!alarms_off && alarm_at <= end) {
        if (alarm_at <= steady && ++idle > 1000) { ok(0, "it wakes up again and again for nothing", h.page); exit(1); }
        if (alarm_at > steady) idle = 0;
        double t = alarm_at > steady ? alarm_at : steady;
        wall += t - steady, steady = t, alarms_off = 1, wakes++;
        calls.timer(&a), paint();
    }
    wall += end - steady, steady = end;
}
static void set(int day, int hour, int minute, int second) { wall = 1797532200e3 + ((day * 24. + hour) * 60 + minute) * 60e3 + second * 1e3; } /* day 0: Friday 18 December 2026, at midnight here */

static long differs(void) { long n = 0; for (int i = HOUSE_BAR * HOUSE_W; i < HOUSE_W * HOUSE_H; i++) n += h.house.page[i] != old_page[i]; return n; }
/* One programme, ours beside today's: the same dots after every picture, the same boxes, and all that changed lies in what Ink was told. */
static void beside(const char *what, int nr) {
    int k = 0;
    for (; h.house.until && old_moves(); k++) {
        int q[24][4], m = old_step(q), n;
        box b[24], told = {0, 0, 0, 0};
        memcpy(before, h.house.out, sizeof before);
        n = house_step(&h.house, b);
        ok(n == m && differs() == 0, what, nr * 1000 + k);
        for (int i = 0; i < n && i < m; i++) ok(b[i].x == q[i][0] && b[i].y == q[i][1] && b[i].w == q[i][2] && b[i].h == q[i][3], "the same boxes", nr * 1000 + k);
        for (int i = 0; i < n; i++) told = box_join(told, house_out(&h.house, b[i]));
        int beyond = 0;
        for (int y = 0; y < HOUSE_H; y++) for (int x = 0; x < HOUSE_W; x++) beyond += before[y * HOUSE_W + x] != h.house.out[y * HOUSE_W + x] && !box_has(told, x, y);
        ok(!beyond, "changed without a word to Ink", beyond);
        if (k % 6 == 0) memcpy(before, h.house.out, sizeof before), ok(box_empty(house_out(&h.house, ink_all(&a))) && !memcmp(before, h.house.out, sizeof before), "the part is as the whole page would be", nr * 1000 + k);
    }
    ok(!h.house.until && !old_moves(), "both end together", nr);
}
/* He ducks, comes up and waves: only in his room, and in the end everything stands as before. */
static void waves(void) {
    static uint8_t rest[HOUSE_W * HOUSE_H];
    const box r = {house_rooms[HOUSE_SONNET].x, house_rooms[HOUSE_SONNET].y, house_rooms[HOUSE_SONNET].w, house_rooms[HOUSE_SONNET].h};
    int pictures = 0, moved = 0, beyond = 0;
    house_out(&h.house, ink_all(&a)), memcpy(rest, h.house.out, sizeof rest);
    for (; h.house.until; pictures++) {
        box b[24], told = {0, 0, 0, 0};
        for (int i = 0, n = house_step(&h.house, b); i < n; i++) told = box_join(told, house_out(&h.house, b[i]));
        moved += !box_empty(told), beyond += !box_empty(told) && box_cut(told, r).w * box_cut(told, r).h != told.w * told.h;
    }
    ok(pictures == 17 && moved == 17 && !beyond, "the wave: 17 pictures, all in his room", pictures * 100 + moved + beyond);
    ok(!memcmp(rest, h.house.out, sizeof rest), "after the wave all is as before", 0);
}
static void same_as_today(void) {
    static const int at[][2] = {{0, 5}, {7, 0}, {10, 25}, {13, 7}, {18, 48}, {21, 41}, {23, 59}, {12, 30}};
    for (int i = 0; i < 8; i++) for (int how = HOUSE_RESTS; how <= HOUSE_NIGHT; how++) {
        house_time(&h.house, at[i][0], at[i][1]), house_draw(&h.house, how), words_date(h.house.page, "Tuesday 22 December", how == HOUSE_NIGHT);
        old_draw(at[i][0], at[i][1], how == HOUSE_NIGHT, "Tuesday 22 December");
        if (how == HOUSE_PIECES) old_pieces();
        ok(differs() == 0, "the page as today", i * 10 + how);
    }
    for (int waking = 0; waking < 2; waking++) for (int i = 0; i < 2; i++) {
        house_time(&h.house, at[i + 2][0], at[i + 2][1]), house_draw(&h.house, waking ? HOUSE_PIECES : HOUSE_RESTS), house_out(&h.house, ink_all(&a));
        old_draw(at[i + 2][0], at[i + 2][1], 0, "");
        if (waking) old_pieces();
        house_come(&h.house, waking), old_come(waking), ok(h.house.until <= 60, "within ten seconds", h.house.until), beside("he comes Home, picture", waking * 10 + i);
    }
    int waved = 0;
    for (int i = 0, last = -1; i < 40; i++) {
        int w = house_piece(&h.house, (unsigned)(i / 2) * 7919u);
        ok(w != last && w >= 0 && w < HS_PIECES, "never the same twice", w), last = w;
        if (w == HS_WAVE) waves(), waved++;
        else old_piece(w > HS_WAVE ? w - 1 : w), beside("one piece, picture", 100 + i); /* the house of before has no wave */
    }
    ok(waved > 0, "now and then he waves by himself", waved);
    h.house.last = -1;
}

int main(int argc, char **argv) {
    char list[400], dir[300], old[310];
    snprintf(dir, sizeof dir, "%s", argc > 1 ? argv[1] : "."), snprintf(old, sizeof old, "%s/old", dir), snprintf(list, sizeof list, "%s/home", dir);
    home_open(&h, list, "");
    if (!h.house.file || old_open(old)) { printf("1 checks, 1 failed: no house.bin in %s\n", dir); return 1; }
    setvbuf(stdout, 0, _IOLBF, 0), a.me = &h, memset(seen, 255, sizeof seen);
    same_as_today();

    /* the first time: at rest, then all moves once, then rest; the minute goes on */
    memset(h.house.out, 255, sizeof h.house.out);
    set(0, 15, 42, 3), come(WIRE_NEW), ok(right() && h.house.until, "the first page", 0), ok(!strcmp(h.date, "Friday 18 December"), h.date, 0);
    pass(10500), ok(!h.house.until && right(), "after ten seconds all is still", h.house.until), ok(films > 20 && films <= 60 && texts == 1, "what moves is a film, and in the end text again", films * 100 + texts);
    int p = paints;
    pass(6000), ok(paints == p, "then nothing is painted", paints - p);
    pass(43000), ok(h.house.d[2] == 3 && right(), "a minute later the clock is right", h.house.d[2]);
    p = paints, wakes = 0;
    pass(10 * 60000), ok(paints - p > 60 && wakes < 700, "ten minutes: minutes and pieces", wakes);
    pass(20 * 60000), p = paints, wakes = 0;
    pass(60000 - fmod(wall, 60000) + 100), p = paints, wakes = 0;
    pass(10 * 60000), ok(paints - p == 10, "untouched for long: only the minutes", paints - p), ok(wakes <= 10 + 60 + 31, "so often it wakes up in ten minutes", wakes);
    printf("at rest Home wakes up %.1f times a minute, paints %.1f times\n", wakes / 10., (paints - p) / 10.);
    int r = reads;
    pass(60000), ok(reads - r <= 7, "the bar's facts are read seldom", reads - r);
    battery_now = 71, p = paints, pass(11000), ok(paints > p && h.bar.battery == 71 && right(), "the bar follows", h.bar.battery);

    /* he holds the crab: it waves, also in the middle of something else; any other room does nothing when held */
    p = paints, held(&a, 300, 700, -1), ok(!h.house.until, "Web held: nothing", 0);
    held(&a, 780, 700, -1), ok(h.house.until == 17, "the crab held: he waves", h.house.until), pass(3500), ok(!h.house.until && right() && paints - p >= 17, "and then he rests", paints - p);
    go(), come(WIRE_AGAIN), pass(4000), held(&a, 780, 700, -1), pass(3500), ok(!h.house.until && right(), "held while others move: all in its place", h.house.until);

    /* midnight */
    set(0, 23, 59, 40), go(), come(WIRE_AGAIN), pass(15000), ok(h.house.count == 4 && h.house.d[0] == 1 && h.house.d[1] == 1, "before midnight", h.house.d[1]);
    pass(10000), ok(h.house.d[1] == 2 && h.house.d[2] == 0 && h.house.d[3] == 0 && !strcmp(h.date, "Saturday 19 December") && right(), h.date, 0);
    pass(3600e3), ok(h.house.count == 3 && h.house.d[0] == 1 && right(), "one o'clock has three digits", h.house.count);

    /* behind another app: no alarm at all. An hour later the page is right at once */
    pass(1000), go(), wakes = 0, p = paints, r = reads, pass(3600e3), ok(alarms_off && !wakes && paints == p && reads == r, "nothing in the background", wakes);
    come(WIRE_AGAIN), ok(right() && h.house.d[0] == 2 && h.house.until, "back after an hour", h.house.d[0]), ok(!same_page, "he never sees the old time first", same_page);
    pass(3000), go(), come(WIRE_AGAIN), ok(same_page == 1, "back in the same minute: he sees the page at once", same_page), old_draw(2, h.house.d[1] * 10 + h.house.d[2], 0, h.date), ok(differs() == 0 && right(), "broken off in the middle, and back: all in its place", differs());

    /* night */
    for (int from = 0; from < 2; from++) {
        if (from) go();
        come(WIRE_NIGHT), old_draw(2, h.house.d[1] * 10 + h.house.d[2], 1, h.date), ok(differs() == 0 && right() && alarms_off, "asleep as today", differs());
        if (from) { go(), come(WIRE_AGAIN), ok(h.house.s[0] == 5, "it was woken in another app: the clock stands", h.house.s[0]); continue; }
        pass(8 * 3600e3), come(WIRE_AGAIN), ok(right() && h.house.s[0] == 0 && h.house.piled, "awake: the clock lies in pieces", h.house.s[0]);
        pass(2500), ok(h.house.s[0] == 5 && right() && h.house.d[0] == 1 && h.house.d[1] == 0, "and is built", h.house.d[0]), pass(8000), ok(!h.house.until, "then still", 0);
    }
    /* taps */
    static const char *const to[] = {"web", "sonnet", "books", "notes", "terminal", "files", "settings"};
    pass(12000);
    for (int i = 0; i < HOUSE_MORE; i++) {
        int x = house_rooms[i].x + house_rooms[i].w / 2, y = house_rooms[i].y + 100;
        opened[0] = 0, tapped(&a, x, y, -1), ok(!strcmp(opened, to[i]), house_rooms[i].name, 0), opened[0] = 0, tapped(&a, x, y + 130, -1), ok(!strcmp(opened, to[i]), "its name", i);
        box b = thing(&a, x, y + 130, -1);
        ok(box_has(b, x, y) && !box_has(b, x, y + 130) && b.w == house_rooms[i].w - 8, "its lamp goes out", i);
    }
    opened[0] = 0, p = paints;
    for (int i = 0; i < 4; i++) { int x[] = {300, 536, 20, 300}, y[] = {300, 520, 700, 1400}; opened[0] = 0, tapped(&a, x[i], y[i], -1), ok(i < 2 ? !strcmp(opened, "clock") : !opened[0], "the clock and the date open Clock, the margin and the ground nothing", i); ok(box_empty(thing(&a, x[i], y[i], -1)), "and none of them turns dark", i); }
    opened[0] = 0, tapped(&a, 300, HOUSE_BAR - 1, -1), ok(!opened[0], "the bar on top opens nothing", 0);
    ok(back(&a) && h.page == THE_HOUSE, "there is nothing behind the house", 0);
    tapped(&a, 870, 1360, -1), paint(), ok(h.page == MORE && right() && alarms_off, "more: nothing wakes it there", h.page);
    for (int k = 0; k < h.more.n; k++) {
        const more_row *q = &more_rows[h.more.row[k]];
        box b = more_box(&h.more, h.more.row[k]);
        opened[0] = 0, tapped(&a, b.x + b.w / 2, b.y + b.h / 2, -1), ok(!strcmp(opened, q->app), q->says, k);
        box c = thing(&a, b.x + b.w / 2, b.y + b.h / 2, -1);
        ok(!memcmp(&b, &c, sizeof b) && b.x >= 0 && b.y >= 0 && b.x + b.w <= HOUSE_W && b.y + b.h <= HOUSE_H, "its row turns dark", k);
    }
    ok(h.more.n == (argc > 2 ? atoi(argv[2]) : 0), "as many rows as programs", h.more.n);
    ok(back(&a) && h.page == THE_HOUSE, "back from more", h.page), paint(), old_draw(10, 0, 0, ""), house_time(&h.house, 10, 0), ok(right() && h.house.until, "the house again", 0);
    tapped(&a, 870, 1360, -1), paint(), tapped(&a, 60, 80, -1), paint(), ok(h.page == THE_HOUSE && right(), "the arrow leads back, too", h.page);
    tapped(&a, 870, 1360, -1), paint(), p = paints, pass(100000), ok(paints == p && right(), "more, in the middle of a movement: still", paints - p), go(), come(WIRE_AGAIN), ok(h.page == THE_HOUSE && right(), "from another app always to the house", h.page);
    go(), come(WIRE_AGAIN), pass(3000), p = h.house.step, a.dark = 1, come(WIRE_AGAIN), ok(right() && h.house.step == p && h.house.until, "the dark look: at once, and what moves goes on", h.house.step);
    pass(9000), ok(right() && !h.house.until, "dark at rest", 0), tapped(&a, 870, 1360, -1), paint(), ok(right() && h.house.out[88 * HOUSE_W + 4 * 100] == 255, "more, dark: without squares", 0);
    a.dark = 0, come(WIRE_AGAIN), ok(right() && h.page == MORE && h.house.out[88 * HOUSE_W + 4 * 100] == 0, "more, light again: still more, with squares", h.page), back(&a), paint();
    for (int i = 0; i < 120; i++) pass(i * 37 % 9000), go(), a.dark = i % 5 == 0, pass(i * 991 % 400000), come(i % 7 ? WIRE_AGAIN : WIRE_NIGHT), ok(right(), "in and out, at any moment", i);

    /* the battery saver: the house keeps still, and the bar is looked at seldom */
    long f;
    saver = 0, go(), come(WIRE_AGAIN), pass(20000), f = films, r = reads, pass(300000);
    ok(films > f && reads - r > 20, "without the saver a piece moves now and then, and the bar is looked at every 10 seconds", films - f);
    saver = 1, go(), come(WIRE_AGAIN), ok(!h.house.until && right(), "the saver: Home does not move when he comes", 0);
    f = films, r = reads, pass(300000), ok(films == f && !h.house.until && right(), "and no piece moves by itself", films - f), ok(reads - r <= 8, "the bar is looked at once a minute", reads - r);
    saver = 0;

    /* without the drawing */
    house_open(&h.house, "/nowhere"), go(), dirty = ink_all(&a), come(WIRE_AGAIN), pass(100000), opened[0] = 0, tapped(&a, 200, 600, -1), ok(right() && !strcmp(opened, "web"), "no house.bin: plain rooms that work", 0);
    printf("%d checks, %d failed\n", checks, failed);
    return failed != 0;
}
