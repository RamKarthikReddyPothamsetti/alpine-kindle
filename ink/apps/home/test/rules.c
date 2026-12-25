/* rules.c: Home with a clock of its own, so that a night takes a moment. Ink is played by the few functions below: one page, painted as app.c paints it.
 * What he sees is always what the house is; whatever moves ends in the page at rest; and the times, the alarms, the taps, upright and on its side. Its folder holds the drawings;
 * with a second word every picture of a few movements is written there (P5), to look at. */
#define HOME_TEST
#include "../home.c"
#include <math.h>

static double steady = 1e6, wall; /* ms */
static int reads, battery_now = 72, checks, failed, wakes, alarms_off = 1, paints, films, texts;
static double alarm_at;
static int idle;
static char opened[32];
static uint8_t seen[WIRE_PAGE];
static int laid, laid_at, going = -1; /* the two pages in one: they are there; the row he sees; the row they go to */
static const char *film; static int film_n;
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
static int wish;
void ink_can_turn(ink_app *x, int can) { if (x->turned != (can && wish)) x->turned = can && wish, dirty = ink_all(x); } /* in the other shape all is painted anew */
void ink_leave(ink_app *x) { (void)x; ok(0, "Home leaves", 0); }
void ink_look(ink_app *x, int look, box b) { (void)x; ok(!box_empty(b), "a look for nothing", look); if (look == INK_FILM) films++; else texts++; }
void ink_pair(ink_app *x, int bar, int place) { (void)x, (void)bar, ok(!laid, "one sheet at a time", 0), laid = 1, laid_at = place, going = -1; }
void ink_pair_go(ink_app *x, int place) { (void)x, ok(laid, "a sheet to move", place), going = place; }
void ink_pair_ends(ink_app *x) { laid = 0, ink_change(x, ink_all(x)); }
int ink_run(ink_app *x, const ink_calls *c, void *me) { (void)x, (void)c, (void)me; return 0; }

static void paint(void) {
    if (!a.visible || box_empty(dirty)) return;
    const int stride = wire_stride(a.turned);
    paper p = {seen, ink_all(&a).w, ink_all(&a).h, stride, dirty};
    for (int y = dirty.y; y < dirty.y + dirty.h; y++) memset(seen + y * stride + dirty.x, 255, (size_t)dirty.w);
    calls.draw(&a, &p, dirty), dirty = (box){0, 0, 0, 0}, paints++;
    if (laid) { /* under the bar he sees the sheet */
        static uint8_t sheet[2 * WIRE_PAGE];
        const int half = ink_pair_far(&a, HOUSE_BAR);
        calls.strip(&a, &(paper){sheet, p.w, 2 * half, stride, {0, 0, p.w, 2 * half}}, 0, 2 * half);
        for (int y = 0; y < half; y++) memcpy(seen + (long)(HOUSE_BAR + y) * stride, sheet + (long)(laid_at + y) * stride, (size_t)p.w);
    }
    if (!film) return;
    char f[400];
    snprintf(f, sizeof f, "%s%03d.pgm", film, film_n++);
    FILE *o = fopen(f, "w");
    if (!o) return;
    fprintf(o, "P5 %d %d 255\n", p.w, p.h);
    for (int y = 0; y < p.h; y++) fwrite(seen + y * stride, 1, (size_t)p.w, o);
    fclose(o);
}
static int right(void) { /* he sees what `out` holds, turned over in the dark look; and `out` is `page`, with grey only at the steps of a line */
    uint8_t turn = a.dark && h.page != PAGE_NIGHT ? 255 : 0;
    const int w = h.house.w, tall = h.house.h, stride = wire_stride(a.turned);
    if (w != ink_all(&a).w || tall != ink_all(&a).h) return 0;
    for (int y = 0; y < tall; y++) for (int x = 0; x < w; x++) {
        int v = h.house.out[y * w + x], d = h.house.page[y * w + x];
        if ((seen[y * stride + x] ^ turn) != v || (v != d && v != 85 && v != 170)) { printf("  not right at %d %d: seen %d out %d page %d; second %d ticking %d until %d stands %d\n", x, y, seen[y * stride + x], v, d, h.second, h.ticking, h.house.until, h.house.at[0].stands); return 0; }
    }
    return 1;
}
/* Is the page the one that is painted when nothing has moved? */
static int at_rest(void) {
    static uint8_t now[HOUSE_DOTS];
    size_t n = (size_t)(h.house.w * h.house.h);
    if (h.house.until) { printf("  still moving: %d\n", h.house.until); return 0; }
    memcpy(now, h.house.page, n), house_draw(&h.house, h.page, CLOCK_STANDS), words(&h); if (h.second >= 0 && h.page == PAGE_DAY) words_seconds(&h.house, h.second);
    if (!memcmp(now, h.house.page, n)) return 1;
    int l = 9999, t = 9999, r = 0, u = 0;
    for (int i = 0; i < (int)n; i++) if (now[i] != h.house.page[i]) { int x = i % h.house.w, y = i / h.house.w; l = x < l ? x : l, r = x > r ? x : r, t = y < t ? y : t, u = y; }
    printf("  not at rest: %d to %d, %d to %d\n", l, r, t, u);
    return 0;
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
static void quiet(void) { for (int i = 0; i < 20 && h.house.until; i++) pass(1000); } /* a new minute may just be going up */
static void set(int day, int hour, int minute, int second) { wall = 1797532200e3 + ((day * 24. + hour) * 60 + minute) * 60e3 + second * 1e3; } /* day 0: Friday 18 December 2026, at midnight here */
/* The way into the cellar or out of it, to its end: the sheet that Ink moves begins with what he sees, and ends with what he sees then. */
static void slides(void) {
    static uint8_t sheet[2 * WIRE_PAGE];
    if (!h.pair) return;
    const int half = ink_pair_far(&a, HOUSE_BAR), stride = wire_stride(a.turned), w = h.house.w;
    ok(laid && going >= 0, "the sheet moves", going);
    paper p = {sheet, w, 2 * half, stride, {0, 0, w, 2 * half}};
    calls.strip(&a, &p, 0, 2 * half);
    int bad = 0;
    for (int y = 0; y < half; y++) bad += !!memcmp(seen + (long)(HOUSE_BAR + y) * stride, sheet + (long)(laid_at + y) * stride, (size_t)w);
    ok(!bad, "it begins with what he sees", bad), pass(700);
    ok(h.pair && alarms_off, "and Home waits for its end", 0), calls.moved(&a, going), bad = 0, paint();
    for (int y = 0; y < half; y++) bad += !!memcmp(seen + (long)(HOUSE_BAR + y) * stride, sheet + (long)(going + y) * stride, (size_t)w);
    ok(!h.pair && !laid && bad <= 60 && right(), "it ends with what he sees then", bad); /* the seconds may be others */
}
static void press(int room) { box b = house_room(&h.house, room); opened[0] = 0, tapped(&a, b.x + b.w / 2, b.y + b.h / 2, -1), paint(), slides(); }
static void pulls(int kind, int far, int more) { wire m = {.kind = kind, .at = {500, 700, 10, far}, .more = more}; other(&a, &m), paint(); }
static int taken; /* every other time Ink takes the finger over; the others are flicks, over before it could */
static void pull(int far) {
    pulls(WIRE_DRAG_BEGIN, far < 0 ? -20 : 20, 0);
    if (h.pair && (taken = !taken)) pulls(WIRE_CANCEL, far / 2, -1), going = abs(far) < 80 ? laid_at : laid_at ? 0 : ink_pair_far(&a, HOUSE_BAR); else pulls(WIRE_DRAG_END, far, 0);
    if (h.pair && going == laid_at) { calls.moved(&a, going), paint(); return; }
    slides();
}

/* One way to hold the Kindle, from the first look to the night. */
static void all_of_it(int turned) {
    static const int at[][2] = {{9, 41}, {9, 49}, {9, 59}, {10, 25}, {12, 59}, {23, 59}, {0, 9}, {7, 0}};
    wish = turned, set(0, 15, 42, 3), h.here = 0, come(WIRE_AGAIN), ok(right() && h.house.until, "the first page", turned);
    pass(10500), ok(right() && at_rest(), "after ten seconds all is still, and as if nothing had moved", h.house.until);
    int hows = 0;
    for (int i = 0; i < 8; i++) for (int k = 0; k < 4; k++) { /* the minute changes before his eyes: every way it can */
        set(0, at[i][0], at[i][1], 48), go(), come(WIRE_AGAIN), pass(11500), h.next_piece = 1e18, calls.tapped(&a, 2, 60, -1), go(), come(WIRE_AGAIN), h.house.until = h.house.plans = 0, settle(&a, &h, 0), paint();
        for (h.any = (unsigned)(i * 91 + k * 7 + 5); (any(&h), h.any) % 4 != (unsigned)k;) {}
        unsigned keep = h.any;
        house_digit old[4]; memcpy(old, h.house.at, sizeof old);
        steady += 100, wall += 13000, look_at_clock(&h), h.any = keep;
        int pictures = 0, longer = i == 2 || i == 4; /* 9:59 and 12:59: one digit more, or less, and all stand elsewhere: it is painted anew */
        if (!longer) house_minute(&h.house, (unsigned)k), hows |= 1 << h.house.change;
        for (box b[24]; h.house.until && pictures < 40; pictures++) { for (int j = 0, n = house_step(&h.house, b); j < n; j++) ink_change(&a, house_out(&h.house, b[j])); paint(); if (!right()) ok(0, "a picture of the change is not what he sees", i * 1000 + k * 100 + pictures); }
        settle(&a, &h, 0), box_empty(dirty) ? (void)0 : paint(); /* the day may be another one */
        ok((longer || pictures > 6) && pictures <= 20 && right(), "the minute changes", i * 1000 + k * 100 + pictures);
    }
    ok(hows == (turned ? 1 << BY_HAND : 1 << BY_ROPE | 1 << FALLS | 1 << BY_HAND), "in all its ways", hows);
    set(0, 9, 41, 30), go(), come(WIRE_AGAIN), pass(20000);
    for (int i = 0, n = 0; i < 40; i++) { house_piece(&h.house, any(&h)), h.next_step = steady, sleep_until_next(&a, &h, steady), pass(7000); while (h.house.until) pass(200); n += !right() || !at_rest(); if (i == 39) ok(!n, "every piece ends as it began", n); }
    pass(16 * 60000), wakes = 0; int p = paints; pass(10 * 60000), ok(paints - p == 10 && wakes <= 100 && right() && at_rest(), "untouched for long: only the minutes", paints - p);
    set(0, 9, 30, 5), go(), come(WIRE_AGAIN), pass(12000), h.next_piece = 1e18, p = paints; int s = h.second; pass(9000), ok(h.second == s && s >= 0 && paints == p, "the seconds stand still", h.second);
    press(SKY), p = paints, pass(9000), ok(h.second != s && paints - p >= 8 && right() && at_rest() && !opened[0], "a tap on the time: they run", paints - p), press(SKY), s = h.second, pass(3000), ok(h.second == s, "the next one stops them", h.second);

    static const char *const to[] = {"web", "sonnet", "books", "notes", "terminal", "files", "settings"};
    for (int i = WEB; i <= SETTINGS; i++) press(i), ok(!strcmp(opened, to[i]), "a room opens its app", i);
    int which = h.shelves; press(DATE), ok(h.shelves != which && right() && !opened[0], "the date shows the other house", 0), press(DATE), ok(h.shelves == which && right(), "and this one again", 0), pass(12000);
    box l = house_lamp(&h.house, WEB), t = thing(&a, l.x + 9, l.y + 9, -1); ok(!memcmp(&l, &t, sizeof l) && l.w > 200, "its lamp goes out under his finger", l.w);
    press(SIGN), ok(h.page == PAGE_CELLAR && right() && at_rest() && !opened[0], "more leads into the cellar", h.page);
    static const char *const low[] = {"sketch", "clock", "video", "illusions"};
    for (int i = SKETCH; i <= ILLUSIONS; i++) press(i), ok(!strcmp(opened, low[i - SKETCH]), "a room under the house", i);
    h.digs = h.house.found = 0, settle(&a, &h, 0), paint();
    for (int i = 1; i <= 21; i++) { press(DIGGER), pass(3000); if (i == 2 || i == 3 || i == 21) ok(h.house.found == (i < 3 ? 0 : i < 7 ? 1 : 4) && right() && at_rest(), "he digs, and finds something", i * 10 + h.house.found); }
    p = paints, pass(200000), ok(paints - p <= 1, "it is quiet down there", paints - p), press(LADDER), ok(h.page == PAGE_DAY && right(), "the ladder leads up", h.page);
    pull(-300), ok(h.page == PAGE_CELLAR && right(), "pulled up: the cellar", 0), pull(-300), ok(h.page == PAGE_CELLAR, "there is nothing below it", 0), pull(300), ok(h.page == PAGE_DAY && right(), "pulled down: the house", 0);
    pull(-300), back(&a), paint(), slides(), ok(h.page == PAGE_DAY && right(), "Back, too", 0), pull(-300), go(), come(WIRE_AGAIN), ok(h.page == PAGE_DAY && right(), "from another app always to the house", 0);
    for (int k = 0; k < 6; k++) { /* he does something in the middle of the way */
        box s = house_room(&h.house, SIGN), l2 = house_room(&h.house, LADDER);
        tapped(&a, s.x + s.w / 2, s.y + s.h / 2, -1), paint(), pass(150 + k * 260), ok(h.pair, "on the way", k);
        if (k == 1) go(), come(WIRE_AGAIN); else if (k == 2) wish = !turned, come(WIRE_AGAIN), wish = turned, come(WIRE_AGAIN); else if (k == 3) a.dark = 1, come(WIRE_AGAIN), a.dark = 0, come(WIRE_AGAIN); else if (k == 4) come(WIRE_AGAIN); else tapped(&a, l2.x + l2.w / 2, l2.y + 60, -1), paint();
        slides(), pass(14000), ok(right() && at_rest(), "in the middle of the way he does something else", k); if (h.page == PAGE_CELLAR) press(LADDER), pass(14000);
        ok(h.page == PAGE_DAY && right() && at_rest(), "and is in the house again", k);
    }
    a.dark = 1, come(WIRE_AGAIN), press(SIGN), ok(right(), "the cellar in the dark look", 0), press(LADDER), a.dark = 0, come(WIRE_AGAIN), ok(right(), "and back", 0);
    pass(12000), held(&a, house_room(&h.house, SONNET).x + 100, house_room(&h.house, SONNET).y + 90, -1), ok(h.house.until == 17, "the crab held: he waves", h.house.until), pass(4000), ok(right() && at_rest(), "and rests", 0);
    for (int i = WEB; i <= DATE; i++) for (int k = 0; k < 2; k++) { /* every room answers, also in the middle of another answer */
        box r = house_room(&h.house, i); int p2 = paints; h.next_piece = 1e18;
        held(&a, k ? r.x + 9 : r.x + r.w - 40, r.y + (i == SKY ? 60 : r.h / 2), -1), ok(h.house.until > 2, "held: it answers", i * 10 + k), pass(i % 2 ? 500 : 12000); if (i % 2) continue;
        quiet();
        ok(right() && at_rest() && paints > p2 && h.house.at[0].stands == 9, "and all is as before", i * 10 + k);
    }
    pass(12000), ok(right() && at_rest(), "all rooms at rest", 0);

    wish = !turned, come(WIRE_AGAIN), ok(right() && at_rest() && h.house.w == (turned ? 1072 : 1448), "Rotate, while he looks at it", h.house.w), wish = turned, come(WIRE_AGAIN), ok(right() && at_rest(), "and back", 0);
    come(WIRE_NIGHT), ok(right() && alarms_off && h.house.page[60 * h.house.w + 2] == 0, "asleep", 0), pass(3600e3), come(WIRE_AGAIN), ok(right() && h.house.at[0].stands == 0 && h.house.piled, "awake: the clock lies in pieces", 0), pass(2500), ok(h.house.at[0].stands == 9 && right(), "and is built", 0), pass(9000), quiet(), ok(at_rest() && right(), "all in its place", 0);
    go(), come(WIRE_NIGHT), go(), come(WIRE_AGAIN), ok(h.house.at[0].stands == 9 && right(), "it was woken in another app: the clock stands", 0);
    for (int i = 0; i < 80; i++) { pass(i * 37 % 9000); if (i % 3 == 0) press(i % ROOMS); go(), a.dark = i % 5 == 0, wish = turned ^ (i % 11 == 0), pass(i * 991 % 400000), come(i % 7 ? WIRE_AGAIN : WIRE_NIGHT); if (!right()) ok(0, "in and out, at any moment", i); }
    a.dark = 0, wish = turned, go(), come(WIRE_AGAIN);
    long f = films; saver = 1, go(), come(WIRE_AGAIN), pass(300000), ok(films == f && right() && at_rest(), "the battery saver: nothing moves", films - f), saver = 0;
}
int main(int argc, char **argv) {
    char program[400], roll[420];
    snprintf(program, sizeof program, "%s/home", argc > 1 ? argv[1] : "."), home_open(&h, program, "");
    setvbuf(stdout, 0, _IOLBF, 0), a.me = &h, memset(seen, 255, sizeof seen), set(0, 9, 41, 0);
    if (argc > 2 && argv[2][0] != 's' && argv[2][0] != 'b') { /* only the pictures. s, b: the shelves or the blocks, 0 upright, 1 turned */
        wish = argv[2][0] == 'w', set(7, 9, 41, 57), come(WIRE_AGAIN), h.house.until = h.house.plans = 0, settle(&a, &h, 0), paint(), snprintf(roll, sizeof roll, "%s/%s", argv[1], argv[2]), film = roll;
        for (int k = 0; k < 4; k += 2) wall += 60000, look_at_clock(&h), house_minute(&h.house, (unsigned)k), h.next_step = steady, sleep_until_next(&a, &h, steady), pass(4000);
        pull(-300), press(DIGGER), pass(2000); return 0;
    }
    come(WIRE_NEW), ok(h.house.file && right() && !strcmp(h.date, "Friday 18 December"), "the drawing", h.house.size);
    if (argc > 2) h.shelves = argv[2][0] == 's'; /* the other house */
    if (argc < 3 || !argv[2][1] || argv[2][1] == '0') all_of_it(0);
    if (argc < 3 || !argv[2][1] || argv[2][1] == '1') all_of_it(1);
    snprintf(h.folder, sizeof h.folder, "/nowhere/"), wish = 1, come(WIRE_AGAIN), pass(100000), press(WEB), ok(right() && !strcmp(opened, "web"), "no drawing: plain rooms that work", 0), press(SIGN), press(VIDEO), ok(!strcmp(opened, "video") && right(), "under the house, too", 0), press(LADDER), ok(h.page == PAGE_DAY, "and up again", 0);
    printf("%d checks, %d failed\n", checks, failed);
    return failed != 0;
}
