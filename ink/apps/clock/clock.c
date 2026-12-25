/* clock.c: Clock of InkOS. One page with the time, a timer and up to four alarms; a page to edit one alarm; and the page that shows while something rings.
 * What is due is kept by Ink (ink_ring), so a timer or an alarm works while this app is not running, and while the Kindle sleeps or is off. This program keeps the
 * list of alarms and the timer in one small file (rules.c) and tells Ink what is due when it changes. When something rings Ink brings this app to the front (rang). */
#include "app.h"
#include "shape.h"
#include "rules.h"
#include "../../acts/acts.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

enum page { P_MAIN, P_EDIT, P_RING };
enum { TIMER_ID = 100, SLOTS = 8, SNOOZE_S = 300, LATE_S = 120, EDGE = 56, SWITCH_W = 104, TOGGLE_W = 212, HITS = 24 };
/* An alarm has two places in Ink (ids i + 1 and i + 9), so that the next ring of a daily alarm can be kept while this one rings. */
enum act { A_NONE, A_LESS, A_MORE, A_QUICK, A_GO, A_STOP, A_OPEN, A_TOGGLE, A_NEW, A_HOUR, A_MINUTE, A_REPEAT, A_RING_STOP, A_SNOOZE };
static const int QUICK[3] = {5, 10, 25};
typedef struct { box at; int act, arg; const char *label; int state; } hit;
typedef struct {
    ink_app *a;
    clock_state s;
    char file[200];
    enum page page;
    int turned;                                          /* how the page was at the last `show` */
    int editing, menu;                                   /* the alarm that is edited; the alarm whose menu is open, -1 none */
    struct ringing { int id, late; long when; char text[96]; } ringing[SLOTS + 1]; /* the alarms, and last the timer: several may ring at once. id 0: this one does not */
    act_play party;                                      /* the timer is over, and somebody is glad about it */
    char shown_time[16], shown_left[16];                 /* as painted: only what differs is painted again */
} face;

/* The clock of the tests runs ahead by the seconds that the file named in INK_AHEAD holds. */
static long wall(void) {
    const char *path = getenv("INK_AHEAD");
    FILE *f = path ? fopen(path, "r") : 0;
    long ahead = 0;
    if (f && fscanf(f, "%ld", &ahead) != 1) ahead = 0;
    if (f) fclose(f);
    return (long)time(0) + ahead;
}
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
/* The first page has two parts: the time with the timer, and the alarms below them. A turned page is not high enough for both: there the alarms stand at the right. */
typedef struct { int x, w; } part_of_page;
static int page_w(const face *c) { return ink_all(c->a).w; }
static int side_by_side(const face *c) { box all = ink_all(c->a); return c->page == P_MAIN && all.w > all.h; }
static part_of_page timer_part(const face *c) { return (part_of_page){EDGE, side_by_side(c) ? 674 : page_w(c) - 2 * EDGE}; }
static part_of_page alarm_part(const face *c) { int x = side_by_side(c) ? 2 * EDGE + 674 : EDGE; return (part_of_page){x, page_w(c) - EDGE - x}; }
/* From top to bottom: the time and the day, the timer, the alarms. Room between them, and little in each (his, 25 Dec 2026). */
enum { TIME = 190, TIME_FOOT = 448, DAY_FOOT = 536, TIMER_FOOT = 656, SET_Y = 686, SET_H = 88, GO_Y = 806, GO_H = 84 };
static int step_w(const face *c) { return side_by_side(c) ? 170 : 210; } /* of -1 min and +1 min */
static box timer_number(const face *c) { part_of_page t = timer_part(c); int b = c->s.timer == TIMER_IDLE ? step_w(c) + 20 : 0; return (box){t.x + b, SET_Y - 24, t.w - 2 * b, SET_H + 40}; }
static box time_block(const face *c) { return (box){0, 226, side_by_side(c) ? alarm_part(c).x - EDGE : page_w(c), 320}; }
static int row_y(const face *c, int i) { return (side_by_side(c) ? 300 : 1000) + i * KIT.row_one; }
static box row_of(const face *c, int i) { int x = side_by_side(c) ? alarm_part(c).x - EDGE : 0; return (box){x, row_y(c, i), page_w(c) - x, KIT.row_one}; } /* where a finger hits it */
static kit_head head_of(const face *c) { return c->page == P_EDIT ? (kit_head){.title = "Alarm", .w = page_w(c)} : (kit_head){.title = "Clock", .tool = {"+ New alarm"}, .state = {c->s.n < ALARMS ? KIT_FREE : KIT_NOT}, .w = page_w(c)}; }
static box button_row(const face *c, int y, int n, int i) { part_of_page t = timer_part(c); int w = (t.w - (n - 1) * 24) / n; return (box){t.x + i * (w + 24), y, w, GO_H}; }
/* The three quick ones are small, and Start is the large one beside them. */
static box quick(const face *c, int i) { part_of_page t = timer_part(c); const int w = side_by_side(c) ? 136 : 180; return i < 3 ? (box){t.x + i * (w + 20), GO_Y, w, GO_H} : (box){t.x + 3 * (w + 20) + 4, GO_Y, t.w - 3 * (w + 20) - 4, GO_H}; }
/* The page of one alarm: three groups of buttons, each with its name. */
static int group_foot(const face *c, int i) { const box all = ink_all(c->a); return all.w > all.h ? 536 + i * 172 : 580 + i * 204; }
static int places(const face *c, hit h[HITS]) {
    int n = 0;
    if (c->page == P_RING) {
        h[n++] = (hit){{EDGE, 700, page_w(c) - 2 * EDGE, 140}, A_RING_STOP, 0, "Stop", KIT_FREE};
        h[n++] = (hit){{EDGE, 872, page_w(c) - 2 * EDGE, 100}, A_SNOOZE, 0, "In 5 minutes", KIT_FREE};
    } else if (c->page == P_EDIT) {
        const alarm_def *al = &c->s.alarm[c->editing];
        static const char *const hour[2] = {"-1", "+1"}, *const minute[4] = {"-5", "-1", "+1", "+5"};
        static const int step[4] = {-5, -1, 1, 5};
        for (int i = 0; i < 2; i++) h[n++] = (hit){button_row(c, group_foot(c, 0) + 24, 2, i), A_HOUR, i ? 1 : -1, hour[i], KIT_FREE};
        for (int i = 0; i < 4; i++) h[n++] = (hit){button_row(c, group_foot(c, 1) + 24, 4, i), A_MINUTE, step[i], minute[i], KIT_FREE};
        for (int i = 0; i < REPEATS; i++) h[n++] = (hit){button_row(c, group_foot(c, 2) + 24, REPEATS, i), A_REPEAT, i, rules_repeat_text(i), al->repeat == i ? KIT_ON : KIT_FREE};
    } else {
        if (c->s.timer == TIMER_IDLE) {
            part_of_page t = timer_part(c);
            int w = step_w(c);
            h[n++] = (hit){{t.x, SET_Y, w, SET_H}, A_LESS, 0, "-1 min", KIT_FREE};
            h[n++] = (hit){{t.x + t.w - w, SET_Y, w, SET_H}, A_MORE, 0, "+1 min", KIT_FREE};
            for (int i = 0; i < 3; i++) h[n++] = (hit){quick(c, i), A_QUICK, i, i == 0 ? "5 min" : i == 1 ? "10 min" : "25 min", c->s.minutes == QUICK[i] ? KIT_ON : KIT_FREE};
            h[n++] = (hit){quick(c, 3), A_GO, 0, "Start", KIT_FREE};
        } else {
            h[n++] = (hit){button_row(c, GO_Y, 2, 0), A_GO, 0, c->s.timer == TIMER_RUNNING ? "Pause" : "Continue", KIT_FREE};
            h[n++] = (hit){button_row(c, GO_Y, 2, 1), A_STOP, 0, "Stop", KIT_FREE};
        }
        for (int i = 0; i < c->s.n; i++) {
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
    char t[16], date[40], left[16], name[16];
    const part_of_page at = alarm_part(c);
    const box number = timer_number(c);
    now_text(t, date), snprintf(c->shown_time, sizeof c->shown_time, "%s", t);
    const kit_head head = head_of(c);
    const part_of_page now = timer_part(c);
    kit_header(p, &head);
    by_hand(p, t, now.x + now.w / 2, TIME_FOOT, TIME), kit_title(p, date, now.x + now.w / 2, DAY_FOOT, 44, now.w, KIT_MIDDLE);
    kit_title(p, "Timer", now.x, TIMER_FOOT, KIT.heading, 500, KIT_LEFT);
    rules_left_text(c->s.timer == TIMER_IDLE ? c->s.minutes * 60L : timer_left(c), left), snprintf(c->shown_left, sizeof c->shown_left, "%s", left);
    if (c->s.timer == TIMER_IDLE) kit_title(p, left, number.x + number.w / 2, SET_Y + SET_H / 2 + 40, 72, number.w, KIT_MIDDLE); else by_hand(p, left, number.x + number.w / 2, SET_Y + SET_H, 110);
    hit h[HITS];
    for (int i = 0, n = places(c, h); i < n; i++) if (h[i].label) kit_button(p, h[i].at, h[i].label, h[i].state);
    if (c->s.n) kit_title(p, "Alarms", at.x, row_y(c, 0) - 16, KIT.heading, 500, KIT_LEFT);
    for (int i = 0; i < c->s.n; i++) {
        const alarm_def *al = &c->s.alarm[i];
        const box row = row_of(c, i);
        rules_time_text(al->hour, al->minute, name);
        kit_row_draw(p, row.y, 0, &(kit_row){.name = name, .right = rules_repeat_text(al->repeat), .toggle = 1 + (al->on ? KIT_ON : KIT_FREE), .x = row.x, .w = row.w, .marked = i == c->menu});
    }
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
enum { PARTY_FOOT = 676, PARTY_DOT = 8, PARTY_WAITS = 6000 };
static box party_box(const face *c) { return act_box(ACT_PARTY, page_w(c) / 2, PARTY_FOOT, PARTY_DOT); }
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
        if (!r->late) act_draw(p, ACT_PARTY, c->party.picture, p->w / 2, PARTY_FOOT, PARTY_DOT);
        if (c->party.act) ink_look(c->a, INK_FILM, party_box(c));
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
static void tick(ink_app *a) {
    face *c = a->me;
    char t[16], date[40], left[16];
    now_text(t, date);
    if (c->page == P_MAIN && strcmp(t, c->shown_time)) ink_change(a, time_block(c));
    long l = timer_left(c);
    if (c->s.timer == TIMER_RUNNING && l <= 0) c->s.timer = TIMER_IDLE, keep(c), ink_change(a, ink_all(a)); /* it rang while we were not here, or Ink gave up on it */
    if (c->page == P_MAIN && c->s.timer != TIMER_IDLE) { rules_left_text(l, left); if (strcmp(left, c->shown_left)) ink_change(a, timer_number(c)); }
    if (!a->visible) { ink_timer(a, -1); return; }
    if (c->page != P_RING) c->party.act = 0;
    if (c->party.act && act_goes(&c->party, now_ms())) ink_change(a, party_box(c));
    if (c->party.act) { const double left_ms = c->party.at - now_ms(); ink_timer(a, left_ms > 0 ? (int)left_ms + 1 : 0); return; }
    long to_minute = 60 - wall() % 60, wait = to_minute;
    if (c->page == P_MAIN && c->s.timer == TIMER_RUNNING) wait = l <= 60 ? 1 : l - (l - 1) / 60 * 60 < to_minute ? l - (l - 1) / 60 * 60 : to_minute;
    ink_timer(a, (int)wait * 1000 + 20);
}
static void show(ink_app *a, const char *place, int kind) {
    face *c = a->me;
    (void)place, (void)kind;
    ink_can_turn(a, 1);
    if (c->turned != a->turned) c->turned = a->turned, c->menu = -1;
    ink_change(a, ink_all(a));
    tick(a);
}
/* A wrong time is worse than a moment of waiting. */
static int same(ink_app *a) {
    face *c = a->me;
    char t[16], date[40];
    now_text(t, date);
    return c->page == P_EDIT || (c->page == P_MAIN && c->s.timer == TIMER_IDLE && !strcmp(t, c->shown_time));
}
static void hide(ink_app *a, char place[WIRE_TEXT]) {
    face *c = a->me;
    (void)place, ink_timer(a, -1), c->party.act = 0;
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
    if (i == SLOTS && !c->ringing[i].late) act_begin(&c->party, ACT_PARTY, now_ms() + PARTY_WAITS); /* the screen flashes three times first */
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
    if (h.act == A_TOGGLE) return kit_switch_box(page_w(c) - KIT.right - SWITCH_W, row_y(c, h.arg) + KIT.row_one / 2 + 1, 0, "");
    return h.at;
}
static int back(ink_app *a) {
    face *c = a->me;
    if (c->menu >= 0) c->menu = -1, ink_change(a, ink_all(a));
    else if (c->page == P_EDIT) c->page = P_MAIN, ink_change(a, ink_all(a));
    else return 0;
    return 1;
}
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

int main(void) {
    static ink_app app;
    static face c;
    const char *file = getenv("INK_CLOCK_FILE");
    c.a = &app, c.menu = -1;
    snprintf(c.file, sizeof c.file, "%s", file ? file : "/root/chalk/alarms");
    rules_load(&c.s, c.file);
    return ink_run(&app, &(ink_calls){.show = show, .draw = draw, .thing = thing, .tapped = tapped, .held = held, .back = back, .same = same, .hide = hide, .timer = tick, .rang = rang}, &c);
}
