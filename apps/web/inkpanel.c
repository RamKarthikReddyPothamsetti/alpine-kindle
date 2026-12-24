/* inkpanel.c: see inkpanel.h. */
#include "inkpanel.h"
#include "inkgrey.h"
#include "../../ink/core/world.h"

enum { HIGH = 400, DARK_STATE = 1 };        /* the rows of the page that it may lie on; kit_panel.state: Wi-Fi, dark, ... */
static panel p;
static sheet s;
static touch t;
static box at, changed;
static int dark;                            /* here the display turns black and white round, the picture itself is always the light one */
static uint8_t page[HIGH * WIRE_W];

#ifndef __linux__
static void (*tells)(char *, char *, char *, int[5]); static int (*lights)(int); static void (*switches)(int);
static void facts(void *me, panel_facts *f) { (void)me; int n[5] = {0}; memset(f, 0, sizeof *f), tells(f->time, f->date, f->net, n), f->battery = n[0], f->charging = n[1], f->wifi_on = n[2], f->dbm = n[3], f->computer = n[4]; }
static int light(void *me, int level) { (void)me; return lights(level); }
static void wifi(void *me, int on) { (void)me; switches(on); }
void inkpanel_pretend(void (*a)(char *, char *, char *, int[5]), int (*b)(int), void (*c)(int)) { tells = a, lights = b, switches = c; }
static panel_world world(void) { return (panel_world){0, facts, light, wifi, 0}; }
#else
static panel_world world(void) { return world_of_kindle(); }
#endif

static int says(int what, box c) {
    p.shown.state[DARK_STATE] = dark ? KIT_ON : KIT_FREE;
    changed = box_join(changed, box_cut(c, at));
    switch (what) {
    case SHEET_CLOSES: return OWN_CLOSES;
    case SHEET_SLEEP: return OWN_SLEEP;
    case SHEET_DARK: dark = !dark, p.shown.state[DARK_STATE] = dark ? KIT_ON : KIT_FREE, changed = at; return OWN_DARK;
    case SHEET_SHOT: return OWN_SHOT;
    case SHEET_CLEAN: return OWN_CLEAN;
    case SHEET_TURN: changed = at; return OWN_TURN;
    case SHEET_NETWORKS: return OWN_NETWORKS;
    case SHEET_RESTART: return OWN_RESTART;
    case SHEET_OFF: return OWN_OFF;
    default: return OWN_STAYS;
    }
}
static int does(const gesture *g, int n) {
    int what = OWN_STAYS;
    for (int i = 0; i < n && what == OWN_STAYS; i++) {
        box c = {0, 0, 0, 0};
        what = g[i].what == BACK || (g[i].what == TAP && !box_has(at, g[i].x, g[i].y)) ? OWN_CLOSES : /* as ink/core/ink.c does it for every sheet */
               says(s.touch(s.me, &g[i], &c), c);
    }
    return what;
}
static void opens(double now, int turned, int is_dark, int b[4]) {
    touch_rules r = touch_usual();
    r.on = TOUCH_ON(HOLD) | TOUCH_ON(BACK), r.drags = DRAG_UP_DOWN | DRAG_SIDEWAYS; /* the shell has the other edges and the second finger */
    touch_open(&t, &r);
    if (!p.w.facts) p.w = world();
    s = panel_sheet(&p), dark = is_dark;
    at = box_cut(s.open(s.me, now, turned < 0 ? KIT_NOT : turned ? KIT_ON : KIT_FREE), (box){0, 0, WIRE_W, HIGH});
    says(SHEET_STAYS, at), changed = at;
    b[0] = at.x, b[1] = at.y, b[2] = at.w, b[3] = at.h;
}
static int finger(double ms, int how, int x, int y) {
    gesture g[8];
    return does(g, touch_feed(&t, (touch_raw){.ms = ms, .down = how == OWN_GONE ? -1 : how != OWN_LIFTS, .x = x, .y = y}, g));
}
static int turns(double now) {
    gesture g[8];
    box c = {0, 0, 0, 0};
    int what = does(g, touch_time(&t, now, g));
    return what != OWN_STAYS ? what : says(s.turn(s.me, now, &c), c);
}
static double next(void) { double a = touch_next(&t), b = s.next(s.me); return a < b ? a : b; }
static int draws(void (*under)(unsigned char *, int, int, int), unsigned char *to, int pitch, int b[4]) {
    const box c = changed;
    paper on = {page, WIRE_W, HIGH, WIRE_W, c};
    if (box_empty(c)) return 0;
    for (int y = c.y; y < c.y + c.h; y++) under(page + y * WIRE_W + c.x, c.x, y, c.w); /* its shadow lies on the page */
    s.draw(s.me, &on, c);
    for (int y = c.y; y < c.y + c.h; y++) inkgrey_row(to + (size_t)y * (size_t)pitch + c.x, page + y * WIRE_W + c.x, c.w);
    b[0] = c.x, b[1] = c.y, b[2] = c.w, b[3] = c.h, changed = (box){0, 0, 0, 0};
    return 1;
}
const own_panel inkpanel = {opens, finger, turns, next, draws};
