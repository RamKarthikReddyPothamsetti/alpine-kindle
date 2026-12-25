/* clock.c: Clock of InkOS. Three pages side by side, a swipe or a tap on their names goes from one to the next: a timer, a stopwatch, and up to four alarms. The time stands small above
 * them. Then a page to edit one alarm; and the page that shows while something rings.
 * What is due is kept by Ink (ink_ring), so a timer or an alarm works while this app is not running, and while the Kindle sleeps or is off. This program keeps the
 * list of alarms, the timer and the stopwatch in one small file (rules.c) and tells Ink what is due when it changes. When something rings Ink brings this app to the front (rang). */
#include "app.h"
#include "shape.h"
#include "rules.h"
#include "../../crab/crab.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

enum page { P_MAIN, P_EDIT, P_RING };
enum tab { T_TIMER, T_WATCH, T_ALARMS, TABS };
enum { TIMER_ID = 100, SLOTS = 8, SNOOZE_S = 300, LATE_S = 120, EDGE = 56, SWITCH_W = 104, TOGGLE_W = 212, HITS = 24 };
/* An alarm has two places in Ink (ids i + 1 and i + 9), so that the next ring of a daily alarm can be kept while this one rings. */
enum act { A_NONE, A_LESS, A_MORE, A_QUICK, A_GO, A_STOP, A_OPEN, A_TOGGLE, A_NEW, A_HOUR, A_MINUTE, A_REPEAT, A_RING_STOP, A_SNOOZE, A_TAB, A_WATCH, A_RESET };
static const int QUICK[3] = {5, 10, 25};
typedef struct { box at; int act, arg; const char *label; int state; } hit;
typedef struct {
    ink_app *a;
    clock_state s;
    char file[200];
    enum page page;
    int tab;                                             /* which of the three; it is still the one when he comes back */
    int turned;                                          /* how the page was at the last `show` */
    int editing, menu;                                   /* the alarm that is edited; the alarm whose menu is open, -1 none */
    struct ringing { int id, late; long when; char text[96]; } ringing[SLOTS + 1]; /* the alarms, and last the timer: several may ring at once. id 0: this one does not */
    crab_play party;                                     /* the timer is over, and somebody is glad about it */
    char shown_time[16], shown_number[16];               /* as painted: only what differs is painted again */
} face;

/* The clock of the tests runs ahead by the seconds that the file named in INK_AHEAD holds. */
static long long wall_ms(void) {
    const char *path = getenv("INK_AHEAD");
    FILE *f = path ? fopen(path, "r") : 0;
    long ahead = 0;
    if (f && fscanf(f, "%ld", &ahead) != 1) ahead = 0;
    if (f) fclose(f);
    struct timespec t;
    clock_gettime(CLOCK_REALTIME, &t);
    return (t.tv_sec + (long long)ahead) * 1000 + t.tv_nsec / 1000000;
}
static long wall(void) { return (long)(wall_ms() / 1000); }
static long timer_left(const face *c) { return c->s.timer == TIMER_RUNNING ? c->s.end - wall() : c->s.timer == TIMER_PAUSED ? c->s.left : 0; }
static struct ringing *ringing(face *c) { /* the one he sees: the newest. 0: nothing rings */
    struct ringing *r = 0;
    for (int i = 0; i <= SLOTS; i++) if (c->ringing[i].id && (!r || c->ringing[i].when > r->when)) r = &c->ringing[i];
    return r;
}
static void alarm_words(const alarm_def *al, char out[96]) { char t[16]; rules_time_text(al->hour, al->minute, t), snprintf(out, 96, "Alarm %s", t); }

/* ---- what Ink keeps ---- */
static void keep(face *c) { if (!rules_save(&c->s, c->file)) fprintf(stderr, "clock: cannot write %s\n", c->file); }
static void alarm_set(face *c, int i) { /* both places are made new: the alarm is as it stands now */
    char words[96];
    ink_ring(c->a, i + 1, 0, ""), ink_ring(c->a, i + 1 + SLOTS, 0, "");
    if (c->s.alarm[i].on) alarm_words(&c->s.alarm[i], words), ink_ring(c->a, i + 1, rules_next(&c->s.alarm[i], wall()), words);
}
static void alarms_set_from(face *c, int from) { for (int i = from; i < ALARMS; i++) { if (i < c->s.n) alarm_set(c, i); else ink_ring(c->a, i + 1, 0, ""), ink_ring(c->a, i + 1 + SLOTS, 0, ""); } }
static void timer_set(face *c) { ink_ring(c->a, TIMER_ID, c->s.timer == TIMER_RUNNING ? c->s.end : 0, "Timer finished"); }

/* ---- where things are ---- */
/* From top to bottom: the day and the time, small; the names of the three pages; then the one large number and its buttons, or the alarms. */
static int page_w(const face *c) { return ink_all(c->a).w; }
static int lies(const face *c) { const box all = ink_all(c->a); return all.w > all.h; }
typedef struct { int line, tabs, size, foot, set, go, go_h, rows; } sizes; /* line, foot: where letters stand; the others: where things begin */
static sizes sizes_of(const face *c) { return lies(c) ? (sizes){296, 330, 200, 668, 722, 832, 108, 440} : (sizes){300, 356, 240, 796, 876, 1000, 128, 480}; }
enum { SET_H = 88, GAP = 20, TIME = 190, TIME_FOOT = 448 };
static box part_of(const face *c, int y, int h, int n, int i) { const int w = (page_w(c) - 2 * EDGE - (n - 1) * GAP) / n; return (box){EDGE + i * (w + GAP), y, w, h}; }
static box go_box(const face *c, int second) { /* the large button, and the smaller one beside it when there are two */
    const sizes z = sizes_of(c);
    const int all = page_w(c) - 2 * EDGE, large = (all - GAP) * 2 / 3;
    return second ? (box){EDGE + large + GAP, z.go, all - GAP - large, z.go_h} : (box){EDGE, z.go, large, z.go_h};
}
static box go_alone(const face *c) { const sizes z = sizes_of(c); return (box){EDGE, z.go, page_w(c) - 2 * EDGE, z.go_h}; }
static box line_box(const face *c) { return (box){0, 226, page_w(c), sizes_of(c).tabs - 226 - 8}; }
static int row_h(const face *c) { return lies(c) ? KIT.row_hand : KIT.row_two; }
static box row_of(const face *c, int i) { return (box){0, sizes_of(c).rows + i * row_h(c), page_w(c), row_h(c)}; } /* where a finger hits it */
static kit_row row_words(const face *c, int i, char name[16]) {
    const alarm_def *al = &c->s.alarm[i];
    const char *often = rules_repeat_text(al->repeat);
    rules_time_text(al->hour, al->minute, name);
    return (kit_row){.name = name, .second = lies(c) ? 0 : often, .right = lies(c) ? often : 0, .by_hand = 1, .toggle = 1 + (al->on ? KIT_ON : KIT_FREE), .marked = i == c->menu};
}
static kit_head head_of(const face *c) {
    kit_head h = {.title = c->page == P_EDIT ? "Alarm" : "Clock", .w = page_w(c)};
    if (c->page == P_MAIN && c->tab == T_ALARMS) h.tool[0] = "+ New alarm", h.state[0] = c->s.n < ALARMS ? KIT_FREE : KIT_NOT;
    return h;
}
/* The page of one alarm: three groups of buttons, each with its name. */
enum { GROUP_H = 84 };
static int group_foot(const face *c, int i) { return lies(c) ? 536 + i * 172 : 580 + i * 204; }
static int places(const face *c, hit h[HITS]) {
    int n = 0;
    if (c->page == P_RING) {
        h[n++] = (hit){{EDGE, 700, page_w(c) - 2 * EDGE, 140}, A_RING_STOP, 0, "Stop", KIT_FREE};
        h[n++] = (hit){{EDGE, 872, page_w(c) - 2 * EDGE, 100}, A_SNOOZE, 0, "In 5 minutes", KIT_FREE};
    } else if (c->page == P_EDIT) {
        const alarm_def *al = &c->s.alarm[c->editing];
        static const char *const hour[2] = {"-1", "+1"}, *const minute[4] = {"-5", "-1", "+1", "+5"};
        static const int step[4] = {-5, -1, 1, 5};
        for (int i = 0; i < 2; i++) h[n++] = (hit){part_of(c, group_foot(c, 0) + 24, GROUP_H, 2, i), A_HOUR, i ? 1 : -1, hour[i], KIT_FREE};
        for (int i = 0; i < 4; i++) h[n++] = (hit){part_of(c, group_foot(c, 1) + 24, GROUP_H, 4, i), A_MINUTE, step[i], minute[i], KIT_FREE};
        for (int i = 0; i < REPEATS; i++) h[n++] = (hit){part_of(c, group_foot(c, 2) + 24, GROUP_H, REPEATS, i), A_REPEAT, i, rules_repeat_text(i), al->repeat == i ? KIT_ON : KIT_FREE};
    } else {
        static const char *const name[TABS] = {"Timer", "Stopwatch", "Alarms"}, *const set[5] = {"-1 min", "5 min", "10 min", "25 min", "+1 min"};
        const sizes z = sizes_of(c);
        for (int i = 0; i < TABS; i++) h[n++] = (hit){part_of(c, z.tabs, SET_H, TABS, i), A_TAB, i, name[i], c->tab == i ? KIT_ON : KIT_FREE};
        if (c->tab == T_TIMER && c->s.timer == TIMER_IDLE) {
            for (int i = 0; i < 5; i++) h[n++] = (hit){part_of(c, z.set, SET_H, 5, i), i == 0 ? A_LESS : i == 4 ? A_MORE : A_QUICK, i - 1, set[i], i > 0 && i < 4 && c->s.minutes == QUICK[i - 1] ? KIT_ON : KIT_FREE};
            h[n++] = (hit){go_alone(c), A_GO, 0, "Start", KIT_FREE};
        } else if (c->tab == T_TIMER) {
            h[n++] = (hit){go_box(c, 0), A_GO, 0, c->s.timer == TIMER_RUNNING ? "Pause" : "Continue", KIT_FREE};
            h[n++] = (hit){go_box(c, 1), A_STOP, 0, "Stop", KIT_FREE};
        } else if (c->tab == T_WATCH && c->s.watch != TIMER_PAUSED) h[n++] = (hit){go_alone(c), A_WATCH, 0, c->s.watch == TIMER_RUNNING ? "Stop" : "Start", KIT_FREE};
        else if (c->tab == T_WATCH) {
            h[n++] = (hit){go_box(c, 0), A_WATCH, 0, "Continue", KIT_FREE};
            h[n++] = (hit){go_box(c, 1), A_RESET, 0, "Reset", KIT_FREE};
        } else for (int i = 0; i < c->s.n; i++) {
            box r = row_of(c, i);
            h[n++] = (hit){{r.x, r.y, r.w - TOGGLE_W, r.h}, A_OPEN, i, 0, KIT_FREE};
            h[n++] = (hit){{r.x + r.w - TOGGLE_W, r.y, TOGGLE_W, r.h}, A_TOGGLE, i, 0, c->s.alarm[i].on ? KIT_ON : KIT_FREE};
        }
    }
    return n;
}
static int hit_at(const face *c, int x, int y, hit *out) { /* the button nearest to his finger, within what a finger may miss */
    hit h[HITS];
    box b[HITS];
    int n = places(c, h);
    for (int i = 0; i < n; i++) b[i] = h[i].at;
    int i = kit_nearest(b, n, x, y);
    if (i >= 0) *out = h[i];
    return i >= 0;
}
static kit_menu menu_of(const face *c) { static const char *const tool[1] = {"Delete"}; return (kit_menu){.thing = kit_row_face(row_of(c, c->menu)), .tool = tool, .n = 1}; }

/* ---- drawing ---- */
static void words(paper *p, int px, int x, int top, const char *t) { kit_type(p, KIT_PLAIN, px, x, top + kit_above(KIT_PLAIN, px), t, kit_now()->text); }
/* The large number. Every digit has a place of its own, as wide as the widest one, so that nothing moves while it runs, and only the digits that differ are painted anew.
 * A tenth of a second stands small behind it, and the number stays where it is. */
static float place_w(char of, int size) {
    static float digit; /* of size 100 */
    if (digit == 0) for (char d[2] = "0"; *d <= '9'; ++*d) { const float w = kit_hand_width(d, 100); if (w > digit) digit = w; }
    return (of == ':' ? .30f * 100 : digit + 9) * size / 100;
}
static void number_text(const face *c, char t[16]) {
    if (c->tab == T_TIMER) rules_left_text(c->s.timer == TIMER_IDLE ? c->s.minutes * 60L : timer_left(c), t);
    else rules_watch_text(rules_watch_ms(&c->s, wall_ms()), c->s.watch == TIMER_PAUSED, t);
}
static int number_size(const face *c, const char *t, float *left) { /* as large as the page has room for; left: where it begins */
    int size = sizes_of(c).size;
    float w = 0;
    const int n = (int)strcspn(t, ".");
    for (int i = 0; i < n; i++) w += place_w(t[i], size);
    const float room = page_w(c) - 2 * EDGE - 40;
    if (w > room) size = (int)(size * room / w), w = room;
    *left = (page_w(c) - w) / 2;
    return size;
}
static box number_box(const face *c) { const sizes z = sizes_of(c); return (box){0, z.foot - z.size * 112 / 100 - 8, page_w(c), z.size * 12 / 10 + 24}; }
static void draw_number(face *c, paper *p) {
    char t[16];
    float x;
    number_text(c, t), snprintf(c->shown_number, sizeof c->shown_number, "%s", t);
    const int size = number_size(c, t, &x), n = (int)strcspn(t, "."), foot = sizes_of(c).foot;
    const box all = number_box(c);
    float end = x;
    for (int i = 0; i < n; i++) end += place_w(t[i], size);
    kit_bare(p, (box){(int)x - 16, all.y, (int)(end - x) + 32, all.h});
    for (int i = 0; i < n; i++) { const float w = place_w(t[i], size); kit_hand(p, (char[2]){t[i], 0}, x + w / 2, foot, size, KIT_MIDDLE), x += w; }
    if (t[n]) kit_title(p, t + n, x + 8, foot, size * .36f, 200, KIT_LEFT);
}
static void number_runs(face *c) { /* what differs from what he sees */
    char t[16];
    float x;
    number_text(c, t);
    if (!strcmp(t, c->shown_number)) return;
    if (strlen(t) != strlen(c->shown_number) || strchr(t, '.')) { ink_change(c->a, number_box(c)); return; }
    const int size = number_size(c, t, &x);
    box all = number_box(c), new = {0, 0, 0, 0};
    for (int i = 0; t[i]; i++) { const float w = place_w(t[i], size); if (t[i] != c->shown_number[i]) new = box_join(new, (box){(int)x, all.y, (int)w + 2, all.h}); x += w; }
    ink_change(c->a, new);
}
/* The time as it is written by hand, and what stands behind it ("AM", "min") smaller; its middle at x. */
static void by_hand(paper *p, const char *t, int x, int foot, int size) {
    char first[16];
    const char *gap = strchr(t, ' ');
    snprintf(first, sizeof first, "%.*s", gap ? (int)(gap - t) : (int)strlen(t), t);
    const float small = size * .4f, away = size * .16f, w = kit_hand_width(first, size), all = w + (gap ? away + kit_hand_width(gap + 1, small) : 0), left = x - all / 2;
    kit_bare(p, (box){(int)left - 16, foot - (int)(size * 1.12f) - 8, (int)all + 32, (int)(size * 1.2f) + 24});
    kit_hand(p, first, left, foot, size, KIT_LEFT);
    if (gap) kit_hand(p, gap + 1, left + w + away, foot, small, KIT_LEFT);
}
static void now_text(char t[16], char date[40]) {
    time_t s = wall();
    struct tm tm;
    localtime_r(&s, &tm);
    rules_time_text(tm.tm_hour, tm.tm_min, t), strftime(date, 40, tm.tm_mday < 10 ? "%A%e %B" : "%A %e %B", &tm);
}
static void draw_main(face *c, paper *p) {
    char t[16], date[40], name[16];
    const sizes z = sizes_of(c);
    const kit_head head = head_of(c);
    kit_header(p, &head);
    now_text(t, date), snprintf(c->shown_time, sizeof c->shown_time, "%s", t);
    kit_title(p, date, EDGE, z.line, 44, 640, KIT_LEFT), kit_title(p, t, p->w - EDGE, z.line, 52, 300, KIT_RIGHT);
    hit h[HITS];
    for (int i = 0, n = places(c, h); i < n; i++) if (h[i].label) kit_button(p, h[i].at, h[i].label, h[i].state);
    if (c->tab != T_ALARMS) { draw_number(c, p); return; }
    if (!c->s.n) kit_empty(p, (box){0, z.rows, p->w, p->h - z.rows}, "No alarms yet.", 0);
    for (int i = 0; i < c->s.n; i++) { const kit_row r = row_words(c, i, name); kit_row_draw(p, row_of(c, i).y, 0, &r); }
    if (c->menu >= 0) { kit_menu m = menu_of(c); kit_menu_draw(p, &m); }
}
static void draw_edit(face *c, paper *p) {
    char t[16];
    const alarm_def *al = &c->s.alarm[c->editing];
    static const char *const group[3] = {"Hour", "Minute", "Repeat"};
    const kit_head head = head_of(c);
    kit_header(p, &head);
    rules_time_text(al->hour, al->minute, t), by_hand(p, t, p->w / 2, 452, TIME);
    for (int i = 0; i < 3; i++) kit_title(p, group[i], EDGE, group_foot(c, i), KIT.heading, 500, KIT_LEFT);
    hit h[HITS];
    for (int i = 0, n = places(c, h); i < n; i++) kit_button(p, h[i].at, h[i].label, h[i].state);
}
enum { PARTY_FOOT = 670, PARTY_WAITS = 6000 };
#define PARTY_BIG 1.5f
static box party_box(const face *c) { return crab_covers(CRAB_WAVES, page_w(c) / 2, PARTY_FOOT, PARTY_BIG); }
static double now_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static void draw_ring(face *c, paper *p) {
    char t[16];
    const struct ringing *r = ringing(c);
    time_t when = r->when;
    struct tm tm;
    localtime_r(&when, &tm);
    rules_time_text(tm.tm_hour, tm.tm_min, t);
    if (r->id == TIMER_ID) {
        kit_title(p, "Timer finished", p->w / 2, 300, 100, p->w - 2 * EDGE, KIT_MIDDLE);
        if (!r->late) crab_draw(p, c->party.move ? CRAB_WAVES : -1, c->party.picture, p->w / 2, PARTY_FOOT, PARTY_BIG);
        if (c->party.move) ink_look(c->a, INK_FILM, party_box(c));
    }
    else by_hand(p, t, p->w / 2, 420, 230), kit_title(p, "Alarm", p->w / 2, 524, 60, 600, KIT_MIDDLE);
    if (r->late) { /* it was off, or an old app had the screen */
        char late[64];
        snprintf(late, sizeof late, "It couldn't ring at %s.", t);
        words(p, 34, p->w / 2 - kit_width(KIT_PLAIN, 34, late) / 2, 560, late);
    }
    hit h[HITS];
    for (int i = 0, n = places(c, h); i < n; i++) kit_button(p, h[i].at, h[i].label, h[i].state);
}
static void draw(ink_app *a, paper *p, box part) {
    face *c = a->me;
    (void)part;
    if (c->page == P_RING) draw_ring(c, p); else if (c->page == P_EDIT) draw_edit(c, p); else draw_main(c, p);
}

/* ---- what the time does ---- */
static int number_goes(const face *c) { return c->page == P_MAIN && ((c->tab == T_TIMER && c->s.timer == TIMER_RUNNING) || (c->tab == T_WATCH && c->s.watch == TIMER_RUNNING)); }
static void tick(ink_app *a) {
    face *c = a->me;
    char t[16], date[40];
    now_text(t, date);
    if (c->page == P_MAIN && strcmp(t, c->shown_time)) ink_change(a, line_box(c));
    if (c->s.timer == TIMER_RUNNING && timer_left(c) <= 0) c->s.timer = TIMER_IDLE, keep(c), ink_change(a, ink_all(a)); /* it rang while we were not here, or Ink gave up on it */
    else if (number_goes(c)) number_runs(c);
    if (!a->visible) { ink_timer(a, -1); return; }
    if (c->page != P_RING) c->party.move = 0;
    if (c->party.move && crab_goes(&c->party, now_ms())) ink_change(a, party_box(c));
    if (c->party.move) { const double left_ms = c->party.at - now_ms(); ink_timer(a, left_ms > 0 ? (int)left_ms + 1 : 0); return; }
    const long long now = wall_ms(), since = c->tab == T_WATCH ? rules_watch_ms(&c->s, now) : now; /* the stopwatch has seconds of its own */
    const int step = !number_goes(c) ? 60000 : ink_saver(a) == 2 ? 10000 : 1000; /* ultra: the running number is painted every ten seconds */
    ink_timer(a, (int)(number_goes(c) ? step - since % step : step - now % step) + 15);
}
static void show(ink_app *a, const char *place, int kind) {
    face *c = a->me;
    (void)kind;
    ink_can_turn(a, 1);
    if (*place >= '0' && *place < '0' + TABS) c->tab = *place - '0';
    if (c->turned != a->turned) c->turned = a->turned, c->menu = -1;
    ink_change(a, ink_all(a));
    tick(a);
}
/* A wrong time is worse than a moment of waiting. */
static int same(ink_app *a) {
    face *c = a->me;
    char t[16], date[40];
    now_text(t, date);
    return c->page == P_EDIT || (c->page == P_MAIN && !number_goes(c) && !strcmp(t, c->shown_time));
}
static void hide(ink_app *a, char place[WIRE_TEXT]) {
    face *c = a->me;
    snprintf(place, WIRE_TEXT, "%d", c->tab), ink_timer(a, -1), c->party.move = 0;
    if (c->menu >= 0) c->menu = -1, ink_leaves(a);
}
static void rang(ink_app *a, int id, long when, const char *text) {
    face *c = a->me;
    int i = id == TIMER_ID ? SLOTS : (id - 1) % SLOTS;
    if (i < 0) return;
    if (i == SLOTS) c->s.timer = TIMER_IDLE;
    else if (i < c->s.n) { /* else our file could not be written, and only Ink knows this alarm: it rings all the same */
        alarm_def *al = &c->s.alarm[i];
        if (al->repeat == REPEAT_ONCE) al->on = 0;
        else { long now = wall(); ink_ring(a, id > SLOTS ? id - SLOTS : id + SLOTS, rules_next(al, when > now ? when : now), text); } /* the next one is kept in the other place */
    }
    keep(c);
    c->ringing[i] = (struct ringing){.id = id, .late = wall() - when > LATE_S, .when = when}, snprintf(c->ringing[i].text, sizeof c->ringing[i].text, "%s", text);
    c->page = P_RING, c->menu = -1;
    if (i == SLOTS && !c->ringing[i].late) crab_begin(&c->party, CRAB_WAVES, 6, now_ms() + PARTY_WAITS); /* the screen flashes three times first */
    ink_change(a, ink_all(a)), tick(a);
}

/* ---- his fingers ---- */
static box thing(ink_app *a, int x, int y, int row) {
    face *c = a->me;
    hit h;
    const kit_head head = head_of(c);
    box dark = {0, 0, 0, 0};
    (void)row;
    if (c->page != P_RING && kit_header_hit(&head, x, y, &dark) >= 0) return dark;
    if (c->menu >= 0) { paper p = page_paper(a, ink_all(a).h); kit_menu m = menu_of(c); return kit_menu_hit(&p, &m, x, y, &dark) >= 0 ? dark : (box){0, 0, 0, 0}; }
    if (!hit_at(c, x, y, &h)) return (box){0, 0, 0, 0};
    if (h.act == A_TOGGLE) return kit_switch_box(page_w(c) - KIT.right - SWITCH_W, row_of(c, h.arg).y + row_h(c) / 2 + 1, 0, "");
    return h.at;
}
static int back(ink_app *a) {
    face *c = a->me;
    if (c->menu >= 0) c->menu = -1, ink_change(a, ink_all(a));
    else if (c->page == P_EDIT) c->page = P_MAIN, ink_change(a, ink_all(a));
    else return 0;
    return 1;
}
static void turn_to(face *c, int tab) { if (tab >= 0 && tab < TABS && tab != c->tab) c->tab = tab, c->menu = -1, ink_change(c->a, ink_all(c->a)), tick(c->a); }
static void delete_alarm(face *c, int i) {
    memmove(c->s.alarm + i, c->s.alarm + i + 1, (size_t)(--c->s.n - i) * sizeof *c->s.alarm);
    alarms_set_from(c, i), keep(c);
}
static void finish_ring(face *c, int again) { /* Stop, or In 5 minutes: then he sees what else rings, or is where he was */
    ink_app *a = c->a;
    struct ringing *r = ringing(c);
    if (again) ink_ring(a, r->id, wall() + SNOOZE_S, r->text); else ink_ring(a, r->id, 0, "");
    r->id = 0;
    if (ringing(c)) ink_change(a, ink_all(a)); else c->page = P_MAIN, ink_leave(a);
}
static void tapped(ink_app *a, int x, int y, int row) {
    face *c = a->me;
    hit h;
    const kit_head head = head_of(c);
    box dark;
    (void)row;
    const int part = c->page != P_RING ? kit_header_hit(&head, x, y, &dark) : -1;
    if (part == 0) { if (!back(a)) ink_leave(a); return; }
    if (c->menu >= 0) {
        paper p = page_paper(a, ink_all(a).h);
        kit_menu m = menu_of(c);
        int i = c->menu, yes = kit_menu_hit(&p, &m, x, y, &dark) == 0;
        c->menu = -1;
        if (yes) delete_alarm(c, i);
        ink_change(a, ink_all(a));
        return;
    }
    if (part == 1) h = (hit){.act = A_NEW}; else if (!hit_at(c, x, y, &h)) return;
    alarm_def *al = c->page == P_EDIT ? &c->s.alarm[c->editing] : h.arg >= 0 && h.arg < c->s.n ? &c->s.alarm[h.arg] : 0;
    switch (h.act) {
    case A_LESS: case A_MORE: c->s.minutes += h.act == A_MORE ? 1 : -1, c->s.minutes = c->s.minutes < 1 ? 1 : c->s.minutes > TIMER_MOST ? TIMER_MOST : c->s.minutes; break;
    case A_QUICK: c->s.minutes = QUICK[h.arg]; break;
    case A_GO:
        if (c->s.timer == TIMER_IDLE) c->s.timer = TIMER_RUNNING, c->s.end = wall() + c->s.minutes * 60L;
        else if (c->s.timer == TIMER_RUNNING) c->s.left = c->s.end - wall(), c->s.timer = TIMER_PAUSED;
        else c->s.timer = TIMER_RUNNING, c->s.end = wall() + c->s.left;
        timer_set(c);
        break;
    case A_STOP: c->s.timer = TIMER_IDLE, timer_set(c); break;
    case A_TAB: turn_to(c, h.arg); return;
    case A_WATCH: { const long long now = wall_ms(); c->s.ran = rules_watch_ms(&c->s, now), c->s.since = now, c->s.watch = c->s.watch == TIMER_RUNNING ? TIMER_PAUSED : TIMER_RUNNING; break; }
    case A_RESET: c->s.watch = TIMER_IDLE, c->s.ran = 0; break;
    case A_TOGGLE: al->on = !al->on, alarm_set(c, h.arg); break;
    case A_OPEN: c->editing = h.arg, c->page = P_EDIT; break;
    case A_NEW: c->s.alarm[c->s.n] = (alarm_def){1, 7, 0, REPEAT_ONCE}, c->editing = c->s.n++, c->page = P_EDIT, alarm_set(c, c->editing); break;
    case A_HOUR: al->hour = (al->hour + h.arg + 24) % 24, alarm_set(c, c->editing); break;
    case A_MINUTE: al->minute = ((al->minute + h.arg) % 60 + 60) % 60, alarm_set(c, c->editing); break;
    case A_REPEAT: al->repeat = h.arg, alarm_set(c, c->editing); break;
    case A_RING_STOP: case A_SNOOZE: finish_ring(c, h.act == A_SNOOZE); return;
    default: return;
    }
    keep(c), ink_change(a, ink_all(a)), tick(a);
}
static void held(ink_app *a, int x, int y, int row) {
    face *c = a->me;
    hit h;
    (void)row;
    if (c->page != P_MAIN || c->menu >= 0 || !hit_at(c, x, y, &h) || (h.act != A_OPEN && h.act != A_TOGGLE)) return;
    c->menu = h.arg, ink_change(a, ink_all(a));
}
/* A swipe to the left shows the page at the right, and the other way round; so does Next from the right edge. */
static void other(ink_app *a, const wire *m) {
    face *c = a->me;
    if (c->page != P_MAIN || c->menu >= 0) return;
    if (m->kind == WIRE_FORWARD) turn_to(c, c->tab + 1);
    else if (m->kind == WIRE_DRAG_END && abs(m->at.w) >= 80 && abs(m->at.w) > 2 * abs(m->at.h)) turn_to(c, c->tab + (m->at.w < 0 ? 1 : -1));
}

int main(void) {
    static ink_app app;
    static face c;
    const char *file = getenv("INK_CLOCK_FILE");
    c.a = &app, c.menu = -1;
    snprintf(c.file, sizeof c.file, "%s", file ? file : "/root/chalk/alarms");
    rules_load(&c.s, c.file);
    return ink_run(&app, &(ink_calls){.show = show, .draw = draw, .thing = thing, .tapped = tapped, .held = held, .other = other, .back = back, .same = same, .hide = hide, .timer = tick, .rang = rang}, &c);
}
