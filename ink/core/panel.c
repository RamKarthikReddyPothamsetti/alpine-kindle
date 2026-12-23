#include <stdlib.h>
#include <string.h>
#include "panel.h"

enum { WIFI, DARK, ROTATE, SHOT_, CLEAN_, SLEEP, RESTART, OFF, LOOK_MS = 2000 }; /* so often the facts are read while it is open */
static ask asks(int what) { return (ask){what, 60, 198, {500, 146, ASK_YES_W, ASK_YES_H}}; }

/* dBm to 1 .. 3, from what was measured with this driver: the limits lie between a good place and a weak one. A step changes only 3 dB beyond its limit, so that the sign does not flip. */
static int strength(int was, int dbm) {
    int n = 1 + (dbm >= -75) + (dbm >= -63);
    if (was && n > was && dbm < (was == 1 ? -75 : -63) + 3) return was;
    if (was && n < was && dbm >= (was == 3 ? -63 : -75) - 3) return was;
    return n;
}
static void refresh(panel *p, double now) {
    kit_panel *s = &p->shown;
    p->w.facts(p->w.me, &p->f);
    p->level = !p->f.net[0] ? 0 : p->f.dbm ? strength(p->level, p->f.dbm) : p->level;
    *s = (kit_panel){p->f.time, p->f.date, p->f.net[0] ? p->f.net : 0, p->f.battery, p->f.charging, p->w.light(p->w.me, -1), {0}, p->level, p->f.computer};
    s->state[WIFI] = p->f.wifi_on ? KIT_ON : KIT_FREE;
    s->state[DARK] = kit_now()->board < 128 ? KIT_ON : KIT_FREE;
    s->state[ROTATE] = p->turn;
    if (p->w.no_power) s->state[SLEEP] = s->state[RESTART] = s->state[OFF] = KIT_NOT;
    p->again = now + LOOK_MS;
}
static box opens(void *me, double now, int turn) {
    panel *p = me;
    p->ask.what = p->holds = 0, p->turn = turn, refresh(p, now);
    return kit_panel_box();
}
static void draws(void *me, paper *on, box part) {
    panel *p = me;
    (void)part;
    kit_panel_draw(on, &p->shown);
    if (!p->ask.what) return;
    kit_inside(on, kit_panel_light(&p->shown).at); /* the question takes the place of the light: nothing grows, nothing lies over anything */
    ask_draw(on, &p->ask);
}
static int touches(void *me, const gesture *g, box *changed) {
    panel *p = me;
    kit_panel *s = &p->shown;
    kit_slide light = kit_panel_light(s);
    if (p->holds || (g->what == TAP && !p->ask.what && kit_panel_hit(s, g->x, g->y, 0) == PANEL_LIGHT) ||
        (g->what == DRAG_BEGIN && !p->ask.what && kit_panel_hit(s, g->x0, g->y0, 0) == PANEL_LIGHT)) {
        int level = g->what == CANCEL ? s->level : kit_slider_level(&light, g->x);
        p->holds = g->what == DRAG_BEGIN || g->what == DRAG;
        if (level != s->level) s->level = p->w.light(p->w.me, level), *changed = light.at;
        return SHEET_STAYS;
    }
    if (g->what == DRAG_END && g->y0 - g->y > 80) return SHEET_CLOSES; /* pushed up again */
    if (g->what == HOLD && !p->ask.what && kit_panel_hit(s, g->x, g->y, 0) == WIFI) return SHEET_NETWORKS; /* a tap switches it, holding it shows the networks */
    if (g->what != TAP) return SHEET_STAYS;
    if (p->ask.what && ask_yes(&p->ask, g->x, g->y)) return p->ask.what;
    if (p->ask.what) { p->ask.what = 0, *changed = light.at; return SHEET_STAYS; } /* anywhere else means no */
    switch (kit_panel_hit(s, g->x, g->y, 0)) {
    case WIFI:
        p->w.wifi(p->w.me, p->f.wifi_on = !p->f.wifi_on), s->state[WIFI] = p->f.wifi_on ? KIT_ON : KIT_FREE, *changed = kit_panel_box();
        if (!p->f.wifi_on) s->net = 0;
        break;
    case DARK: s->state[DARK] = s->state[DARK] == KIT_ON ? KIT_FREE : KIT_ON; return SHEET_DARK;
    case ROTATE: return SHEET_TURN;
    case SHOT_: return SHEET_SHOT;
    case CLEAN_: return SHEET_CLEAN;
    case SLEEP: return SHEET_SLEEP;
    case RESTART: p->ask = asks(SHEET_RESTART), *changed = light.at; break;
    case OFF: p->ask = asks(SHEET_OFF), *changed = light.at; break;
    default: break;
    }
    return SHEET_STAYS;
}
static int turns(void *me, double now, box *changed) {
    panel *p = me;
    panel_facts was = p->f;
    int level = p->level;
    if (now < p->again || p->holds) return SHEET_STAYS;
    refresh(p, now);
    was.dbm = p->f.dbm; /* a few dB more or less shows nothing */
    if (memcmp(&was, &p->f, sizeof was) || level != p->level) *changed = kit_panel_box();
    return SHEET_STAYS;
}
static double next(void *me) { return ((panel *)me)->again; }
sheet panel_sheet(panel *p) { return (sheet){.me = p, .opens = PANEL, .open = opens, .draw = draws, .touch = touches, .turn = turns, .next = next}; }
