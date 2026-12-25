/* rules.c: Home with a clock of its own, so that a night takes a moment. Ink is played by the few functions below: the bar is painted as app.c paints a page, and of the house below it only the rows that are asked for: those Home said look different.
 * What he sees is always what the house is; whatever moves ends in the page at rest; and the times, the alarms, the taps, upright and on its side. Its folder holds the drawings;
 * with a second word every picture of a few movements is written there (P5), to look at. */
#define HOME_TEST
#include "../home.c"
#include <math.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <time.h>

static double steady = 1e6, wall; /* ms */
static int reads, battery_now = 72, checks, failed, wakes, alarms_off = 1, paints, films, texts;
static double alarm_at;
static int cable, linked = 1;
static room_facts rooms_now = {.notes = 2};
static int idle;
static char opened[32];
static uint8_t glass[WIRE_PAGE];
static uint8_t sheet[HOUSE_DOTS], old[HOUSE_DOTS / 1072]; /* the paper with the house on it, and which of its rows look different by now */
static int going = -1; /* it glides there */
static const char *film; static int film_n;
static box dirty;
static home h;
static ink_app a;

static void ok(int good, const char *what, long n) { checks++; if (!good) failed++, printf("FAILED: %s (%ld)\n", what, n); }

double facts_steady(const facts *f) { (void)f; return steady; }
double facts_clock(const facts *f) { (void)f; return wall; }
void facts_open(facts *f, const char *root) { (void)root, memset(f, 0, sizeof *f); }
void facts_read(facts *f, bar_facts *b) { (void)f; reads++, *b = (bar_facts){battery_now, cable, 3, linked}; }
void facts_rooms(const facts *f, room_facts *r) { (void)f; *r = rooms_now; }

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
void ink_paper(ink_app *x, box window, int rows, int place) {
    x->window = window, x->rows = rows, going = -1;
    ok(!window.h || (window.y == HOUSE_BAR && window.h == ink_all(x).h - HOUSE_BAR && rows == h.house.h - HOUSE_BAR && rows <= (int)sizeof old), "a paper as long as the house", rows);
    ok(place >= 0 && place <= (rows > window.h ? rows - window.h : 0), "it lies within its ends", place), x->place = place, memset(old, 1, sizeof old);
}
void ink_rows(ink_app *x, int from, int to) { ok(x->window.h && from >= 0 && from < to && to <= x->rows, "rows of the house", from), memset(old + from, 1, (size_t)(to - from)); }
void ink_glide(ink_app *x, int place) { ok(x->window.h && place >= 0, "a paper to move", place), going = place; }
int ink_run(ink_app *x, const ink_calls *c, void *me) { (void)x, (void)c, (void)me; return 0; }

/* It lies there now: he has scrolled. */
static void lies(int place) { a.place = place, going = -1, calls.moved(&a, place); }
static void paint(void) {
    if (!a.visible) return;
    const int stride = wire_stride(a.turned), w = ink_all(&a).w, tall = ink_all(&a).h;
    int news = !box_empty(dirty);
    if (news) {
        paper p = {glass, w, tall, stride, dirty};
        for (int y = dirty.y; y < dirty.y + dirty.h; y++) if (!a.window.h || y < HOUSE_BAR) memset(glass + y * stride + dirty.x, 255, (size_t)dirty.w);
        calls.draw(&a, &p, dirty), dirty = (box){0, 0, 0, 0};
    }
    for (int y = a.place, to; a.window.h && y < a.place + a.window.h; y = to) { /* what he sees and what is no longer right */
        for (to = y + 1; to < a.place + a.window.h && old[to] == old[y]; to++) {}
        if (!old[y]) continue;
        memset(sheet + (long)y * w, 255, (size_t)(to - y) * (size_t)w), news = 1;
        calls.strip(&a, &(paper){sheet + (long)y * w, w, to - y, w, {0, 0, w, to - y}}, y, to), memset(old + y, 0, (size_t)(to - y));
    }
    for (int y = 0; y < a.window.h; y++) memcpy(glass + (long)(HOUSE_BAR + y) * stride, sheet + (long)(a.place + y) * w, (size_t)w);
    if (!news) return;
    paints++;
    if (!film) return;
    char f[400];
    snprintf(f, sizeof f, "%s%03d.pgm", film, film_n++);
    FILE *o = fopen(f, "w");
    if (!o) return;
    fprintf(o, "P5 %d %d 255\n", w, tall);
    for (int y = 0; y < tall; y++) fwrite(glass + y * stride, 1, (size_t)w, o);
    fclose(o);
}
static int right(void) { /* he sees what `out` holds from his place on, turned over in the dark look; and `out` is `page`, with grey only at the steps of a line */
    uint8_t turn = a.dark && h.page != PAGE_NIGHT ? 255 : 0;
    const int w = h.house.w, tall = h.house.screen, stride = wire_stride(a.turned);
    if (w != ink_all(&a).w || tall != ink_all(&a).h || !a.window.h != (h.page == PAGE_NIGHT)) { printf("  not its shape: %d %d, window %d\n", w, tall, a.window.h); return 0; }
    for (int y = 0; y < tall; y++) for (int x = 0; x < w; x++) {
        const long row = y < HOUSE_BAR ? y : y + (h.page == PAGE_NIGHT ? 0 : a.place);
        int v = h.house.out[row * w + x], d = h.house.page[row * w + x];
        if ((glass[y * stride + x] ^ turn) != v || (v != d && v != 85 && v != 170)) { printf("  not right at %d %d, place %d: seen %d out %d page %d; second %d ticking %d until %d stands %d\n", x, y, a.place, glass[y * stride + x], v, d, h.second, h.ticking, h.house.until, h.house.at[0].stands); return 0; }
    }
    return 1;
}
/* Is the page the one that is painted when nothing has moved? */
static int at_rest(void) {
    static uint8_t now[HOUSE_DOTS];
    size_t n = (size_t)(h.house.w * (h.page == PAGE_NIGHT ? h.house.screen : h.house.h));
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
static int seen_all(box b) { return b.y >= a.place + HOUSE_BAR && b.y + b.h <= a.place + h.house.screen; }
enum { UPPER_LINES = 10 }; /* house.c: UPPER */
static int last(void) { return h.house.h - h.house.screen; }
static void glides(void) { if (going >= 0) lies(going), paint(); }
static void sees(int room) { box b = house_room(&h.house, room); int to = b.y + b.h / 2 - h.house.screen / 2; if (!seen_all(b)) lies(to < 0 ? 0 : to > last() ? last() : to), paint(); }
static void touch(void (*f)(ink_app *, int, int, int), int x, int row) { f(&a, x, row - a.place, row >= HOUSE_BAR + a.place ? row - HOUSE_BAR : -1), paint(); }
static void press(int room) { sees(room); box b = house_room(&h.house, room); opened[0] = 0, touch(tapped, b.x + b.w / 2, b.y + b.h / 2), glides(); }

/* What facts.c finds in the Kindle's files, with files of our own. */
void real_rooms(const facts *, room_facts *);
static void file(const char *root, const char *name, const char *what, long ago) { /* ago: s; what 0: a folder */
    char at[500];
    snprintf(at, sizeof at, "%s%s", root, name);
    if (!what) mkdir(at, 0700);
    else { FILE *f = fopen(at, "w"); if (f) fputs(what, f), fclose(f); }
    struct timeval t[2] = {{time(0) - ago, 0}, {time(0) - ago, 0}};
    ok(!utimes(at, t), name, ago);
}
static int finds(const char *root, int notes, int asks, int answer, int new, int sand) {
    facts f = {.sock = -1};
    room_facts r;
    snprintf(f.root, sizeof f.root, "%s", root), real_rooms(&f, &r);
    if (r.notes == notes && r.asks == asks && r.answer == answer && r.file == new && r.sand == sand) return 1;
    printf("  notes %d asks %d answer %d file %d sand %d\n", r.notes, r.asks, r.answer, r.file, r.sand);
    return 0;
}
static void real_files(const char *in) {
    char root[440], line[100];
    static const char *const folder[] = {"/mnt", "/mnt/us", "/mnt/us/notes", "/root", "/root/chalk", "/root/chalk/places", "/root/chalk/sonnet-own"};
    snprintf(root, sizeof root, "%s/rooms-XXXXXX", in);
    if (!mkdtemp(root)) { ok(0, "a folder", 0); return; }
    ok(finds(root, 0, 0, 0, 0, 0), "nothing there at all", 0);
    for (int i = 0; i < 7; i++) file(root, folder[i], 0, 0);
    file(root, "/mnt/us/notes/a.txt", "x", 0), file(root, "/mnt/us/notes/.hidden", "x", 0), file(root, "/mnt/us/documents", 0, 50), file(root, "/root/chalk/places/files", "0", 40), file(root, "/root/chalk/places/sonnet", "0", 40), file(root, "/root/chalk/sonnet-own/asked", "", 50);
    snprintf(line, sizeof line, "minutes 10\ntimer 1 %ld 0\nwatch 0 0 0\n", (long)time(0) + 590), file(root, "/root/chalk/clock", line, 0);
    ok(finds(root, 1, 0, 0, 0, 3), "he has seen all; the timer has just begun", 1);
    file(root, "/mnt/us/notes/b.txt", "x", 0), file(root, "/mnt/us/documents", 0, 30), file(root, "/root/chalk/sonnet-own/asked", "a question", 30), file(root, "/root/chalk/clock", "minutes 10\ntimer 2 0 250\n", 0);
    ok(finds(root, 2, 1, 0, 1, 2), "a file came; a question waits; the timer stands", 2);
    file(root, "/mnt/us/notes/c.txt", "x", 0), file(root, "/mnt/us/notes/d.txt", "x", 0), file(root, "/root/chalk/places/files", "0", 20), file(root, "/root/chalk/sonnet-own/asked", "", 30), file(root, "/root/chalk/clock", "minutes 10\ntimer 1 100 0\n", 0);
    ok(finds(root, 3, 0, 1, 0, 0), "he looked into Files; the answer is there; the timer is long over", 3);
    file(root, "/root/chalk/places/sonnet", "0", 10), file(root, "/root/chalk/clock", "minutes 10\ntimer 2 0 60\n", 0), ok(finds(root, 3, 0, 0, 0, 1), "he has read it", 4);
}
/* Whatever is true: it stands there when he comes, whatever moves then ends in the page at rest, and it goes away again before his eyes. */
static void what_is_true(void) {
    static const struct { int cable, linked; room_facts r; unsigned marks; } now[] = {
        {1, 1, {.notes = 2}, 1u << MARK_BIKE}, {0, 0, {.notes = 3, .asks = 1}, 1u << MARK_SNAIL | 1u << MARK_ASKS | 1u << MARK_THREE}, {0, 1, {.notes = 0, .answer = 1, .sand = 3}, 1u << MARK_DONE | 1u << MARK_NO_NOTE | 4u << MARK_SAND},
        {1, 0, {.notes = 1, .file = 1, .sand = 1, .asks = 1, .answer = 1}, 1u << MARK_BIKE | 1u << MARK_SNAIL | 1u << MARK_PARCEL | 1u << MARK_SAND | 1u << MARK_ASKS | 1u << MARK_ONE}, {0, 1, {.notes = 2, .file = 1, .sand = 2}, 1u << MARK_PARCEL | 2u << MARK_SAND}, {0, 1, {.notes = 2}, 0}};
    for (int i = 0; i < (int)(sizeof now / sizeof *now); i++) {
        go(), a.place = 0, steady += 5000, wall += 5000, cable = now[i].cable, linked = now[i].linked, rooms_now = now[i].r, come(WIRE_AGAIN);
        ok(h.house.marks == now[i].marks, "what is true", i), ok(same_page == (i ? 0 : 0), "the page he left is no longer right", i), ok(right(), "he sees it", i);
        pass(30000), quiet(), ok(right() && !h.house.brings && at_rest(), "it rests as it is", i);
        for (int c = 0; c < HS_CLIPS; c++) if (c != HS_FINDS && c != HS_MARKS && c != HS_RIDE && c != HS_DOTS && c != HS_PORTER && c != HS_BUILDER) {
            settle(&a, &h, 0), house_play(&h.house, c), h.next_step = steady, sleep_until_next(&a, &h, steady), pass(900), ok(right(), "in the middle of it", c), pass(4500), quiet(), ok(at_rest(), "a movement leaves it as it is", 100 * i + c);
        }
        go(), steady += 5000, wall += 5000, come(WIRE_AGAIN), ok(same_page == 1 || (int)(wall / 60000) != (int)((wall - 5000) / 60000), "nothing has changed", i), pass(30000), quiet();
    }
    for (int i = 0; i < 6; i++) for (int ms = 400; ms < 9000; ms += 1100) { /* it becomes true, or no longer is, in the middle of what moves when he comes */
        go(), a.place = 0, steady += 5000, wall += 5000, cable = now[i].cable, linked = now[i].linked, rooms_now = now[i].r, come(WIRE_AGAIN), pass(ms);
        int j = (i + 1 + ms % 5) % 6;
        cable = now[j].cable, linked = now[j].linked, rooms_now = now[j].r, pass(13000), ok(right(), "in the middle of a movement", 10 * i + j), pass(12000), quiet(), ok(h.house.marks == now[j].marks && right() && at_rest(), "and it rests as it is", 10 * i + j);
    }
    go(), steady += 5000, cable = 0, linked = 1, rooms_now = (room_facts){.notes = 2, .file = 1}, come(WIRE_AGAIN), pass(20000), quiet(), go(), steady += 5000, come(WIRE_AGAIN), rooms_now.file = 0, pass(1900), ok(!h.house.marks, "he comes out of Files: the parcel is gone soon", h.house.marks), pass(30000), quiet(), ok(at_rest(), "and all is as it was", 0);
    cable = 1, rooms_now = (room_facts){.notes = 3, .file = 1}, pass(12000), ok(h.house.marks == (1u << MARK_BIKE | 1u << MARK_THREE | 1u << MARK_PARCEL), "it comes while he looks", h.house.marks), pass(4000), quiet(), ok(right() && at_rest(), "and is brought", 0);
    cable = 0, rooms_now = (room_facts){.notes = 2}, pass(12000), quiet(), ok(!h.house.marks && right() && at_rest(), "it goes while he looks", h.house.marks);
    sees(CLOCK), pass(65000), quiet(), ok(right() && at_rest(), "the true time in the room of the clock", h.minute), lies(0), paint(), pass(1000), quiet();
}
/* One way to hold the Kindle, from the first look to the night. */
static void all_of_it(int turned) {
    static const int at[][2] = {{9, 41}, {9, 49}, {9, 59}, {10, 25}, {12, 59}, {23, 59}, {0, 9}, {7, 0}};
    wish = turned, set(0, 15, 42, 3), h.here = 0, come(WIRE_AGAIN), ok(right() && h.house.until, "the first page", turned);
    pass(10500), ok(right() && at_rest(), "after ten seconds all is still, and as if nothing had moved", h.house.until);
    int hows = 0;
    for (int i = 0; i < 8; i++) for (int k = 0; k < 4; k++) { /* the minute changes before his eyes: every way it can */
        set(0, at[i][0], at[i][1], 48), go(), come(WIRE_AGAIN), pass(11500), h.next_piece = 1e18, touch(tapped, 2, 60), go(), come(WIRE_AGAIN), h.house.until = h.house.plans = 0, settle(&a, &h, 0), paint();
        for (h.any = (unsigned)(i * 91 + k * 7 + 5); (any(&h), h.any) % 4 != (unsigned)k;) {}
        unsigned keep = h.any;
        house_digit old[4]; memcpy(old, h.house.at, sizeof old);
        steady += 100, wall += 13000, look_at_clock(&h), h.any = keep;
        int pictures = 0, longer = i == 2 || i == 4 || i == 5; /* 9:59, 12:59, 23:59: one digit more, or less, or another day: it is painted anew */
        if (!longer) house_minute(&h.house, (unsigned)k), hows |= 1 << h.house.change;
        for (; h.house.until && pictures < 40; pictures++) { step(&a, &h), paint(); if (!right()) ok(0, "a picture of the change is not what he sees", i * 1000 + k * 100 + pictures); }
        settle(&a, &h, 0), paint(); /* the day may be another one */
        ok((longer || pictures > 6) && pictures <= 20 && right(), "the minute changes", i * 1000 + k * 100 + pictures);
    }
    ok(hows == (turned ? 1 << BY_HAND : 1 << BY_ROPE | 1 << FALLS | 1 << BY_HAND), "in all its ways", hows);
    set(0, 9, 41, 30), go(), come(WIRE_AGAIN), pass(20000);
    for (int i = 0, n = 0; i < 40; i++) { house_piece(&h.house, any(&h), 0, h.house.h), h.next_step = steady, sleep_until_next(&a, &h, steady), pass(7000); while (h.house.until) pass(200); n += !right() || !at_rest(); if (i == 39) ok(!n, "every piece ends as it began", n); }
    pass(16 * 60000), wakes = 0; int p = paints; pass(10 * 60000), ok(paints - p == 10 && wakes <= 100 && right() && at_rest(), "untouched for long: only the minutes", paints - p);
    set(0, 9, 30, 5), go(), come(WIRE_AGAIN), pass(12000), h.next_piece = 1e18, p = paints; int s = h.second; pass(9000), ok(h.second == s && s >= 0 && paints == p, "the seconds stand still", h.second);
    press(SKY), p = paints, pass(9000), ok(h.second != s && paints - p >= 8 && right() && at_rest() && !opened[0], "a tap on the time: they run", paints - p), press(SKY), s = h.second, pass(3000), ok(h.second == s, "the next one stops them", h.second);

    static const char *const to[] = {"web", "sonnet", "books", "notes", "terminal", "files", "settings", "sketch", "clock", "video", "illusions"};
    for (int i = WEB; i <= ILLUSIONS; i++) press(i), ok(!strcmp(opened, to[i]) && right(), "a room opens its app", i);
    press(DATE), ok(!strcmp(opened, "clock") && !a.place, "the date opens Clock", a.place), pass(12000);
    for (int i = WEB; i <= ILLUSIONS; i += ILLUSIONS) { sees(i); box l = house_lamp(&h.house, i), t = thing(&a, l.x + 9, 0, l.y + 9 - HOUSE_BAR); ok(l.w > 200 && t.x == l.x && t.y == l.y - HOUSE_BAR && t.w == l.w && t.h == l.h, "its lamp goes out under his finger", l.w); }
    ok(last() > 400, "it is longer than the screen", last());
    for (int y = 0; y <= last(); y += y + 97 > last() && y < last() ? last() - y : 97) lies(y), paint(), ok(right(), "scrolled", y);
    pass(9000), quiet(), ok(a.place == last() && right() && at_rest(), "it stays where he leaves it", a.place);
    { /* the lower floors: each room that he sees moves once when he gets there, then all is quiet for a while; and again when he comes Home anew */
        unsigned all = 0;
        for (int i = SKETCH; i <= ILLUSIONS; i++) all |= 1u << (UPPER_LINES + i - SKETCH);
        for (int k = 0; k < 2; k++) {
            lies(0), go(), come(WIRE_AGAIN), pass(12000), quiet(), ok(!(h.house.told & all), "above, nothing further down has moved", (int)h.house.told);
            for (int y = 0; y <= last(); y += last() / 3) lies(y), paint(), calls.moved(&a, y), pass(15000), quiet();
            ok((h.house.told & all) == all, "every room of the lower floors has moved", (int)h.house.told), p = paints, h.next_piece = steady + 20000, calls.moved(&a, last()), pass(15000), ok(paints - p <= 1 && right() && at_rest(), "and no second time at once", paints - p);
        }
        lies(last()), paint();
    }
    p = paints, h.next_piece = 1e18, h.active = steady, pass(130000), ok(paints - p <= (seen(&a, &h, house_room(&h.house, CLOCK)) ? 3 : 1) && right() && at_rest(), "the clock out of sight: the minutes go by quietly", paints - p);
    go(), come(WIRE_AGAIN), ok(a.place == last() && right(), "from another app: he is where he was", a.place);
    come(WIRE_AGAIN), ok(going == 0, "the Home gesture: up to the clock", going), glides(), quiet(), ok(!a.place && right() && at_rest(), "and there it is right", a.place);
    lies(300), paint(), back(&a), ok(going == 0, "Back, too", going), glides(), back(&a), ok(going < 0 && right(), "at the top there is nothing to do", going);
    h.digs = h.house.found = 0, settle(&a, &h, 0), paint();
    for (int i = 1; i <= 21; i++) { press(DIGGER), pass(3000); if (i == 2 || i == 3 || i == 21) quiet(), ok(h.house.found == (i < 3 ? 0 : i < 7 ? 1 : 4) && right() && at_rest(), "he digs, and finds something", i * 10 + h.house.found); }
    sees(DIGGER), h.digs = h.house.found = 0, house_play(&h.house, HS_ILLUSIONS), h.next_step = steady, sleep_until_next(&a, &h, steady), pass(600), press(DIGGER), ok(h.digs == 1 && h.house.plan[0].what == HS_DIG && right(), "a poke counts although the room beside him moves", h.digs), pass(3000), quiet(), h.house.found = 4, settle(&a, &h, 0), paint();
    for (int k = 0; k < 3; k++) { /* the ball: the first time all of it, then in the middle of digging, then he scrolls away while it turns */
        sees(DIGGER); box b = house_room(&h.house, DIGGER); if (k == 1) press(DIGGER), pass(400);
        touch(tapped, b.x + b.w / 2, b.y + 70), p = paints, pass(k == 2 ? 900 : 6000);
        if (k == 2) back(&a), glides(), pass(14000), quiet(), sees(DIGGER);
        quiet(), ok((k == 2 || paints - p >= 20) && right() && at_rest() && h.house.found == 4, "the ball turns, he dances, and all is as before", k * 100 + paints - p);
    }
    for (int k = 0; k < 40; k++) { /* he scrolls while something moves */
        h.next_piece = steady, h.active = steady, pass(200 + k * 57 % 900), lies(k * 211 % (last() + 1)), paint();
        if (!right()) ok(0, "scrolled in the middle of a movement", k);
    }
    pass(12000), quiet(), ok(right() && at_rest(), "and all is at rest again", 0);
    { /* what moves by itself moves where he looks */
        int blind = 0, n = 0;
        for (int k = 0; k < 60; k++) { lies(k % 3 * last() / 2), paint(), h.house.until = 0; if (house_piece(&h.house, any(&h), a.place + HOUSE_BAR, a.place + h.house.screen) < 0) continue; n++, p = paints, h.next_step = steady, sleep_until_next(&a, &h, steady), pass(1500), blind += paints == p, quiet(); }
        ok(n >= 40 && !blind, "a piece moves where he sees it", n * 100 + blind), pass(12000), quiet(), ok(right() && at_rest(), "at rest", 0);
    }
    lies(last()), a.dark = 1, come(WIRE_AGAIN), paint(), ok(a.place == last() && right(), "the lower floors in the dark look", a.place), lies(0), paint(), ok(right(), "and the clock", 0), a.dark = 0, come(WIRE_AGAIN), ok(right(), "and back", 0);
    pass(12000), sees(SONNET), touch(held, house_room(&h.house, SONNET).x + 100, house_room(&h.house, SONNET).y + 90), ok(h.house.until == 17, "the crab held: he waves", h.house.until), pass(4000), quiet(), ok(right() && at_rest(), "and rests", 0);
    for (int i = WEB; i <= DATE; i++) for (int k = 0; k < 2; k++) { /* every room answers, also in the middle of another answer */
        sees(i); box r = house_room(&h.house, i); int p2 = paints; h.next_piece = 1e18;
        touch(held, k ? r.x + 9 : r.x + r.w - 40, r.y + (i == SKY ? 60 : r.h / 2)); ok(h.house.until > 2, "held: it answers", i * 10 + k), pass(i % 2 ? 500 : 12000); if (i % 2) continue;
        quiet();
        ok(right() && at_rest() && paints > p2 && h.house.at[0].stands == 9, "and all is as before", i * 10 + k);
    }
    pass(12000), ok(right() && at_rest(), "all rooms at rest", 0);

    { int whole = last(); lies(whole / 2), paint(), wish = !turned, come(WIRE_AGAIN), quiet(), ok(right() && at_rest() && abs(a.place - last() / 2) < 3, "Rotate in the middle: he sees the same rooms", a.place), wish = turned, come(WIRE_AGAIN), quiet(), ok(right() && abs(a.place - whole / 2) < 6, "and back", a.place), lies(0), paint(); }
    wish = !turned, come(WIRE_AGAIN), ok(right() && at_rest() && h.house.w == (turned ? 1072 : 1448), "Rotate, while he looks at it", h.house.w), wish = turned, come(WIRE_AGAIN), ok(right() && at_rest(), "and back", 0);
    lies(last()), paint(), come(WIRE_NIGHT), ok(right() && !a.place && alarms_off && h.house.page[60 * h.house.w + 2] == 0, "asleep", 0), pass(3600e3), come(WIRE_AGAIN), ok(right() && h.house.at[0].stands == 0 && h.house.piled, "awake: the clock lies in pieces", 0), pass(2500), ok(h.house.at[0].stands == 9 && right(), "and is built", 0), pass(9000), quiet(), ok(at_rest() && right(), "all in its place", 0);
    go(), come(WIRE_NIGHT), go(), come(WIRE_AGAIN), ok(h.house.at[0].stands == 9 && right(), "it was woken in another app: the clock stands", 0);
    for (int i = 0; i < 80; i++) { pass(i * 37 % 9000); if (i % 3 == 0) press(i % ROOMS); go(), a.dark = i % 5 == 0, wish = turned ^ (i % 11 == 0), pass(i * 991 % 400000), come(i % 7 ? WIRE_AGAIN : WIRE_NIGHT); if (!right()) ok(0, "in and out, at any moment", i); }
    a.dark = 0, wish = turned, go(), come(WIRE_AGAIN);
    long f = films; saver = 1, go(), come(WIRE_AGAIN), pass(300000), ok(films == f && right() && at_rest(), "the battery saver: nothing moves", films - f), saver = 0;
    what_is_true();
}
int main(int argc, char **argv) {
    char program[400], roll[420];
    snprintf(program, sizeof program, "%s/home", argc > 1 ? argv[1] : "."), home_open(&h, program, "");
    setvbuf(stdout, 0, _IOLBF, 0), a.me = &h, memset(glass, 255, sizeof glass), set(0, 9, 41, 0);
    if (argc > 2 && argv[2][0] != 'b') { /* only the pictures. b0: only upright, b1: only turned */
        wish = argv[2][0] == 'w', set(7, 9, 41, 57), come(WIRE_AGAIN), h.house.until = h.house.plans = 0, settle(&a, &h, 0), paint(), snprintf(roll, sizeof roll, "%s/%s", argv[1], argv[2]), film = roll;
        for (int k = 0; k < 4; k += 2) wall += 60000, look_at_clock(&h), house_minute(&h.house, (unsigned)k), h.next_step = steady, sleep_until_next(&a, &h, steady), pass(4000);
        press(DIGGER), pass(2000); return 0;
    }
    real_files(argc > 1 ? argv[1] : ".");
    come(WIRE_NEW), ok(h.house.file && right() && !strcmp(h.date, "Friday 18 December"), "the drawing", h.house.size);
    if (argc < 3 || !argv[2][1] || argv[2][1] == '0') all_of_it(0);
    if (argc < 3 || !argv[2][1] || argv[2][1] == '1') all_of_it(1);
    snprintf(h.folder, sizeof h.folder, "/nowhere/"), wish = 1, go(), h.laid = 0, a.place = 0, dirty = ink_all(&a), come(WIRE_AGAIN), pass(100000), press(WEB), ok(right() && !strcmp(opened, "web"), "no drawing: plain rooms that work", 0), press(VIDEO), ok(!strcmp(opened, "video") && right() && last() == 0, "all on one page", last());
    printf("%d checks, %d failed\n", checks, failed);
    return failed != 0;
}
