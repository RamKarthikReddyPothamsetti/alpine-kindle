/* shell.h: the top bar, the two sheets and the shared gestures, for Desk and for every other app on the Kindle.
 * Contracts: desk/SPEC-1A.md, SPEC-v3.md and SPEC-v2.md.
 *
 * - The bar: it draws the right part (date, time, battery, Wi-Fi and the Mac link) from live values and keeps it up
 *   to date. A tap on "Alpine" goes Home; a double tap right of it cleans the screen.
 * - A swipe down from the top's right third opens the Control Panel (brightness, Wi-Fi, Screenshot, Clean screen,
 *   Sleep, Restart, Power off), from its left two-thirds the Glance sheet (a picture the Mac draws).
 * - A swipe up from the bottom edge goes Home. Two fingers down take a screenshot, up send to the Mac, to the right or left clear the screen.
 * The panel's pictures (panel.bit) and the bar's letters (font.json) are made on the Mac by desk/build.sh. The look
 * is design/retro's, dot for dot.
 *
 * Words used here: "px" = screen dots. "grid" = the design's dots, 2 x 2 px each. The screen has 8 bits a dot,
 * 0x00 black and 0xFF white (Desk and Inkwell both use it so). The bar is px rows 0..39. A "sheet" is what lies over
 * the host's page: the Control Panel (fixed art, px rows 64..503) or Glance (px rows 40 and down). Only one is up at
 * a time. The "followed" finger is the one finger the host hands to the functions below.
 *
 * Every name here starts with sh_ or SH_, so that this file can follow Inkwell's ui.h, which takes many short
 * names (fill, text, line, font, ...). The exceptions are the pure rules that Desk's tests use by name:
 * bar_date, bar_time, shot_name, ctl_level_for_x, ctl_light_for_level, ctl_level_for_light, ctl_action_at and CTL_*.
 *
 * ---- What the host (the app that includes this file) must define ----------------------------------------
 *   void sh_host_refresh_rows(int top, int bottom, const char *what)
 *       Refresh px rows top..bottom in the fast black-and-white mode (A2), and wait until it is done (the
 *       slider uses the newest finger place after each refresh, so refreshes must not queue up).
 *       what names the part for logs and tests: "bar", "panel", "glance", "slider", "switch" or "buttons".
 *   void sh_host_flash(void)
 *       One full flash (GC16) of the whole screen as it is now ("Clean screen").
 *   void sh_host_repaint(int top, int bottom)
 *       Put your own picture back into px rows top..bottom, without a refresh. The bar is drawn over it next.
 *   void sh_host_covers(int top, int bottom)
 *       A sheet is about to be drawn over px rows top..bottom: keep your page's dots there, if you need them.
 *   void sh_host_uncover(void)
 *       The sheet is gone and a screenshot comes next: put your newest page, with its bar, back into the screen's
 *       memory, without a refresh. sh_host_closed follows.
 *   void sh_host_closed(double when, int top, int bottom)
 *       The sheet over px rows top..bottom has closed: show your page again (at least those rows) and refresh it.
 *       when = the wall-clock time (ms) of the landing that closed it.
 *   void sh_host_sleep(int going)
 *       going = 1: show your sleeping screen (no bar: call sh_bar_off) with a full flash; the Kindle sleeps next.
 *       going = 0: the Kindle woke up and no sheet is open: show your page again with a full flash, and drop
 *       whatever was touched while it slept.
 *   void sh_host_leave(int code)
 *       The user confirmed Restart (code 11) or Power off (code 12). Inkwell's home screen does these when an
 *       app ends with that exit code, so end with it. If this returns, the panel simply stays open.
 *
 * ---- What the host calls, in this order -------------------------------------------------------------------
 *   1. sh_load(dir): once, at the start. Reads dir/panel.bit and dir/font.json, and remembers dir for glance.bit.
 *      Returns 0, or -1 (after a message on stderr).
 *   2. sh_screen(dots, pitch, w, h): once the screen is open. dots = the first byte of row 0, pitch = bytes
 *      from one row to the next. Returns -1 if the screen is too small for the panel.
 *      Optional: sh_log = a FILE * for the log lines (stderr when unset).
 *   3. For every screen the host draws: draw it, then sh_bar_draw() (the bar's live part goes on top), then
 *      refresh. For a screen without the bar (a sleeping screen), call sh_bar_off() instead.
 *   4. The input loop. Wait for input at most sh_wait_ms() ms. Then:
 *      a. For every record of every finger: sh_hand_id(), sh_hand_y() and sh_hand_x() on sh_fingers, and sh_report() at the end
 *         of each touch report. SH_MANY: the followed finger is frozen, and no longer a swipe or a tap of the
 *         shell's. SH_SHOT, SH_SEND or SH_WIPED: the gesture has fired, ignore the fingers until they lift.
 *      b. For the finger you follow:
 *         - It lands: sh_landing(x, y, when, home), after your own guard against too-early taps, if any (while a
 *           sheet is up, count from SH_OPENED). SH_YOURS: your page's. SH_TAKEN: the shell's. SH_HELD: the shell
 *           holds it back; sh_place and sh_lift tell what becomes of it.
 *         - Every report of it: sh_place(x, y, when). SH_HOME: go Home now. SH_GIVEN_UP: no swipe after all; the finger
 *           is yours, from its landing on (call sh_drop() if your page follows it from here).
 *         - After all waiting reports: sh_follow(), with the newest place only. SH_OPENED: a sheet has just come up.
 *         - It lifts: sh_lift(x, y, when). As sh_place and sh_follow; SH_TAP: the held landing was a tap after all;
 *           SH_SHORT: it was a swipe from the bottom edge that did not get far enough.
 *         sh_at holds the followed finger's landing (x0, y0, when) and its newest place.
 *      c. sh_drop(): when you stop following the finger without a lift.
 *      d. While sh_sheet_up() is not 0, your page must not react to anything, nor change by itself.
 *      e. At the end of every turn: sh_tick() (the bar's check about once a second, the end of "Sure?", a
 *         screenshot that is due, the end of its note).
 *
 * ---- The device --------------------------------------------------------------------------------------------
 * The sh_dev_ functions talk to the Kindle: clocks, battery, links, light, Wi-Fi, sleep and the picture file. On the
 * Mac, define SH_STANDIN before including this file and define them yourself (Desk's sim.h does). Define
 * SH_RULES_ONLY to get only the pure rules (Desk's tests). */
#ifndef SHELL_H
#define SHELL_H
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ---- the rules (pure; also built on the Mac for tests) ---------------------------------------------------- */

#define SH_TZ_MIN 330 /* the Kindle's clock is UTC; the owner is on IST (+5:30). DESK_TZ_MIN overrides. */
enum { SH_ART_W = 1072, SH_ART_ROW = SH_ART_W / 8 }; /* the panel art's width in px, and in bytes a row */

/* Minutes since local midnight. */
static int sh_local_minute(long long utc_seconds, int tz_min) {
    long long m = utc_seconds / 60 + tz_min;
    return (int)(((m % 1440) + 1440) % 1440);
}

/* The local date. Returns the whole days since 1 Jan 1970. */
static long long sh_local_date(long long utc_seconds, int tz_min, int *year, int *month, int *day) {
    long long s = utc_seconds + tz_min * 60LL, days = (s >= 0 ? s : s - 86399) / 86400; /* whole days, rounded down */
    /* Days to a calendar date, by Howard Hinnant's method (years counted from March, so leap days come last). */
    long long z = days + 719468, era = (z >= 0 ? z : z - 146096) / 146097;
    long long doe = z - era * 146097, yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    *day = (int)(doy - (153 * mp + 2) / 5 + 1), *month = (int)(mp < 10 ? mp + 3 : mp - 9), *year = (int)(yoe + era * 400) + (*month <= 2);
    return days;
}

/* "Fri 18 Dec": the local date, as the design's top bar writes it. */
static void bar_date(long long utc_seconds, int tz_min, char out[16]) {
    static const char *const day[7] = {"Thu", "Fri", "Sat", "Sun", "Mon", "Tue", "Wed"}; /* 1 Jan 1970 was a Thursday */
    static const char *const month[12] = {"Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"};
    int y, m, d;
    long long days = sh_local_date(utc_seconds, tz_min, &y, &m, &d);
    snprintf(out, 16, "%s %d %s", day[((days % 7) + 7) % 7], d, month[m - 1]);
}

/* "3:42 PM": the local time on a 12-hour clock, no leading zero. */
static void bar_time(long long utc_seconds, int tz_min, char out[16]) {
    int minute = sh_local_minute(utc_seconds, tz_min), h = minute / 60;
    snprintf(out, 16, "%d:%02d %s", h % 12 ? h % 12 : 12, minute % 60, h < 12 ? "AM" : "PM");
}

/* "2026-12-18_154200": a screenshot's file name without its ending, from the local time. */
static void shot_name(long long utc_seconds, int tz_min, char out[32]) {
    int y, m, d, minute = sh_local_minute(utc_seconds, tz_min);
    sh_local_date(utc_seconds, tz_min, &y, &m, &d);
    snprintf(out, 32, "%04d-%02d-%02d_%02d%02d%02d", y, m, d, minute / 60, minute % 60, (int)(((utc_seconds % 60) + 60) % 60));
}

/* px. The panel window is grid x 14..521, y 32..249 (controls.js, CTL), with a 2-dot shadow. The bands are the
 * rows that change with the state. */
enum { CTL_CLOSE, CTL_SLIDER, CTL_WIFI, CTL_NONE, CTL_CLEAN, CTL_SLEEP, CTL_RESTART, CTL_POWEROFF, CTL_SHOT, CTL_DARK, CTL_ROTATE };
enum { SH_PANEL_TOP = 64, SH_PANEL_BOTTOM = 503, SH_SLIDER_TOP = 102, SH_SLIDER_BOTTOM = 247, SH_SWITCH_TOP = 250, SH_SWITCH_BOTTOM = 363, SH_BUTTONS_TOP = 366, SH_BUTTONS_BOTTOM = 495 };
#define SH_LIGHT_MAX 4095
/* The Dark mode box sits right of Wi-Fi in the switch band, where the art has the word "on" or "off": that is blanked, the X in
 * the Wi-Fi box says it. */
#define SH_DARK_X0 288
#define SH_DARK_X1 527
#define SH_DARK_Y0 272
#define SH_DARK_Y1 332
/* Dark mode: every update carries the panel's inversion bit; sh_dark_off keeps a picture as it is. */
static int sh_dark, sh_dark_off;
static int sh_flash_every(int n) { return sh_dark ? (n + 1) / 2 : n; }
static unsigned sh_dark_flags(void) { return sh_dark && !sh_dark_off ? 1u : 0u; } /* EPDC_FLAG_ENABLE_INVERSION */

/* The slider's stop under x: the stops sit at grid x 82 + 34 * level. */
static int ctl_level_for_x(int x_px) {
    int l = x_px < 130 ? 0 : (x_px - 130) / 68; /* = round((x / 2 - 82) / 34), halves rounded up */
    return l > 10 ? 10 : l;
}
/* The slider is quadratic, as Inkwell's own: it spreads out the dim end, where eyes are fussy. */
static int ctl_light_for_level(int level) {
    level = level < 0 ? 0 : level > 10 ? 10 : level;
    return (level * level * SH_LIGHT_MAX + 50) / 100;
}
static int ctl_level_for_light(int light) {
#pragma STDC FP_CONTRACT OFF /* round exactly as the spec's formula: no fused multiply-add */
    light = light < 0 ? 0 : light > SH_LIGHT_MAX ? SH_LIGHT_MAX : light;
    return (int)floor(10 * sqrt(light / (double)SH_LIGHT_MAX) + 0.5);
}
/* What a finger landing at x, y does while the panel is open. */
static int ctl_action_at(int x_px, int y_px) {
    if (y_px < SH_SLIDER_TOP || y_px > SH_PANEL_BOTTOM) return CTL_CLOSE; /* above the panel, its title bar, or below it */
    if (y_px <= SH_SLIDER_BOTTOM) return CTL_SLIDER;
    if (y_px >= SH_SWITCH_TOP && y_px <= SH_SWITCH_BOTTOM) {
        if (x_px >= SH_DARK_X0 && x_px <= SH_DARK_X1 && y_px >= SH_DARK_Y0 && y_px <= SH_DARK_Y1) return CTL_DARK;
        if (x_px >= 540 && x_px < 780 && y_px >= 268 && y_px < 344) return CTL_ROTATE;
        return x_px < SH_ART_W / 2 ? CTL_WIFI : CTL_SHOT;
    }
    if (y_px >= SH_BUTTONS_TOP && y_px <= SH_BUTTONS_BOTTOM)
        for (int i = 0; i < 4; i++) /* four buttons, 220 dots wide, 244 apart */
            if (x_px >= 60 + 244 * i && x_px <= 279 + 244 * i) return CTL_CLEAN + i;
    return CTL_NONE;
}

/* The gestures' sizes, in px and ms: one set for Desk and every app (desk/SPEC-1A.md section 1). */
enum {
    SH_DEAD = 24,       /* a finger that moved less is a tap */
    SH_TOP = 120,       /* a landing above this may become the swipe that opens a sheet... */
    SH_SPLIT = 715,     /* ...Glance left of this, the Control Panel from here on */
    SH_PULL = 100,      /* ...once it is this far below its landing */
    SH_BAR_ROWS = 40,   /* the bar: grid rows 0..19 */
    SH_ALPINE_W = 160,  /* the bar's "Alpine" button */
    SH_BOTTOM = 1380,   /* a landing from here down may become the swipe that goes Home... */
    SH_HOME_UP = 120,   /* ...once it is this far above its landing */
    SH_FLICK = 1350,    /* while the app's keys are open, a landing from here down goes Home only as a flick: */
    SH_FLICK_MS = 250,  /* SH_HOME_UP within this time (his swipes: 20 to 159 ms; a slide on the space bar is slower). An edge swipe that begins on the keys too */
    SH_TOGETHER = 150,  /* two fingers that go up from the keys are a gesture only if they landed within this time (the second one came up to 75 ms later) */
    SH_BELOW_KEYS = 1418, /* from here down there is no key: the usual swipe */
    SH_DOUBLE_MS = 400, /* a double tap: from the first lift to the second landing, at most */
    SH_DOUBLE_PX = 48,  /* ...and between the two landings, at most */
    SH_SETTLE = 100,    /* ms after a screenshot's last finger has lifted: a landing is still one of its fingers */
    SH_SHOT_DOWN = 60,  /* a screenshot: each finger is this far below its landing (of his three real swipes one finger came only 94 px) */
    SH_WIPE_FAR = 100,  /* clearing the screen: each finger is this far to the right or left of its landing, and at least twice as far as up or down */
    SH_WIPE_WAIT = 60,  /* the flash waits, for the same reason as the picture */
    SH_SHOT_WAIT = 300, /* the picture waits, so that the app can undo a pressed look first */
    SH_NOTE_MS = 2000,  /* how long "Screenshot saved" shows */
    SH_HIDDEN_PULL = 120, /* with the bar hidden, a longer pull than this opens Glance or the panel */
};
/* The screenshot is a swipe down with three fingers. The PW3's touch panel reports only two of them (20 Dec 2026: four of
 * the user's three-finger presses, two touches each), so two are enough. */
#define SH_SHOT_FINGERS 2

/* One finger's way over the glass, in px. */
typedef struct {
    double when;      /* the landing's time (wall clock, ms) */
    int x0, y0, x, y; /* where it landed, and where it is now */
    int reach;        /* the largest y since the landing */
    int moved;        /* the farthest it got from the landing, sideways or up and down, whichever is more */
} sh_path;
static void sh_path_start(sh_path *p, int x, int y, double when) { *p = (sh_path){when, x, y, x, y, y, 0}; }
static void sh_path_add(sh_path *p, int x, int y) {
    int dx = abs(x - p->x0), dy = abs(y - p->y0), far = dx > dy ? dx : dy;
    p->x = x, p->y = y;
    if (y > p->reach) p->reach = y;
    if (far > p->moved) p->moved = far;
}

/* Who gets a landing while no sheet is up. glance: there is a usable Glance picture; home: the host has the bottom
 * edge's swipe now. SH_ZONE_BAR: the bar's left part without a picture: taps only. SH_ZONE_LATE: see sh_place. */
enum { SH_ZONE_HOST, SH_ZONE_BAR, SH_ZONE_GLANCE, SH_ZONE_PANEL, SH_ZONE_HOME, SH_ZONE_LATE, SH_ZONE_FLICK, SH_ZONE_HIDDEN };
enum { SH_HOME_OFF, SH_HOME_ON, SH_HOME_KEYS }; /* the host's swipe from the bottom edge: none, yes, yes but its keys are open */
static int sh_zone_at(int x, int y, int glance, int home) {
    if (y < SH_TOP && x >= SH_SPLIT) return SH_ZONE_PANEL;
    if (y < SH_TOP && glance) return SH_ZONE_GLANCE;
    if (y < SH_BAR_ROWS) return SH_ZONE_BAR;
    if (home == SH_HOME_KEYS && y < SH_BELOW_KEYS) return y >= SH_FLICK ? SH_ZONE_FLICK : SH_ZONE_HOST;
    return y >= SH_BOTTOM && home ? SH_ZONE_HOME : SH_ZONE_HOST;
}

/* The swipe up from the bottom edge, at the finger's newest place: 1 = go Home, -1 = it is no such swipe any more,
 * 0 = not decided yet. "Straight" = up, and at least twice as far up as sideways. */
static int sh_home_rule(const sh_path *p) {
    int up = p->y0 - p->y, dx = abs(p->x - p->x0), straight = up > 0 && up >= 2 * dx;
    if (straight && up >= SH_HOME_UP) return 1;
    return (abs(up) >= SH_DEAD || dx >= SH_DEAD) && !straight ? -1 : 0;
}

/* Two bar taps make a double tap: landings at x1, y1 and x2, y2, the first lift and the second landing in ms. (A
 * second landing "before" the first lift: the wall clock was set back in between.) */
static int sh_is_double(int x1, int y1, double lift1, int x2, int y2, double land2) {
    return land2 >= lift1 && land2 - lift1 <= SH_DOUBLE_MS && abs(x2 - x1) <= SH_DOUBLE_PX && abs(y2 - y1) <= SH_DOUBLE_PX;
}

/* Every finger on the glass, for the screenshot. The touch panel reports each finger in its own slot, and leaves out a
 * y that did not change since that slot's last report, so the last one is kept. */
#define SH_SLOTS 16
typedef struct {
    struct { int down, counts, fresh, known, y, y0, x_known, x, x0; double when; } f[SH_SLOTS]; /* counts: it landed on no sheet; fresh: its first report is not over; when: its landing */
    int done;    /* the screenshot was taken: nothing more from these fingers until all have lifted */
    double over; /* ...and when they had; 0: never */
} sh_hand;
/* The finger in this slot lands (down = 1) or lifts. */
static void sh_hand_id(sh_hand *h, int slot, int down, int counts, double when) {
    if (slot < 0 || slot >= SH_SLOTS) return;
    h->f[slot].down = h->f[slot].fresh = down, h->f[slot].counts = counts, h->f[slot].y0 = h->f[slot].y, h->f[slot].x0 = h->f[slot].x, h->f[slot].when = when;
    for (int i = 0; i < SH_SLOTS; i++) if (h->f[i].down) return;
    if (h->done) h->done = 0, h->over = when;
}
static void sh_hand_y(sh_hand *h, int slot, int y) {
    if (slot < 0 || slot >= SH_SLOTS) return;
    if (h->f[slot].fresh || !h->f[slot].known) h->f[slot].y0 = y;
    h->f[slot].y = y, h->f[slot].known = 1;
}
/* The same across the screen, as he holds it. */
static void sh_hand_x(sh_hand *h, int slot, int x) {
    if (slot < 0 || slot >= SH_SLOTS) return;
    if (h->f[slot].fresh || !h->f[slot].x_known) h->f[slot].x0 = x;
    h->f[slot].x = x, h->f[slot].x_known = 1;
}
/* The first row of the host's open keys, 0: none. Fingers that land there are two thumbs that type: they are no pair, and two that
 * roll down are no screenshot. Only two that landed together and both go up are a gesture there. */
static int sh_keys_top;
/* Claim a second finger at landing, before either finger can drag the page. */
enum { SH_SINGLE, SH_PAIR, SH_DOWNWARD, SH_UPWARD, SH_SIDEWAYS };
static int sh_hand_state(sh_hand *h) {
    int low = 0, high = 0, off = 0, off_low = 0, keys_high = 0, right = 0, left = 0; /* off: not on the keys */
    double first = 0, last = 0;
    for (int i = 0; i < SH_SLOTS; i++) {
        h->f[i].fresh = 0;
        if (!h->f[i].down || !h->f[i].counts || !h->f[i].known) continue;
        int dy = h->f[i].y - h->f[i].y0;
        int keys = sh_keys_top && h->f[i].y0 >= sh_keys_top;
        int dx = h->f[i].x_known ? h->f[i].x - h->f[i].x0 : 0;
        if (!keys && abs(dx) >= SH_WIPE_FAR && abs(dx) >= 2 * abs(dy)) right += dx > 0, left += dx < 0;
        off += !keys, low += dy >= SH_SHOT_DOWN, off_low += !keys && dy >= SH_SHOT_DOWN;
        if (dy > -SH_SHOT_DOWN) continue;
        if (!high || h->f[i].when < first) first = h->f[i].when;
        if (!high || h->f[i].when > last) last = h->f[i].when;
        high++, keys_high += keys;
    }
    if (right >= 2 || left >= 2) return SH_SIDEWAYS; /* both the same way (apart or together is a pinch); first, because a wipe may droop */
    if (low >= SH_SHOT_FINGERS && (off_low || low > 2)) return SH_DOWNWARD;
    if (high >= 2 && (!keys_high || last - first <= SH_TOGETHER)) return SH_UPWARD;
    return off >= 2 ? SH_PAIR : SH_SINGLE;
}

/* The rows of a Glance picture whose file has size bytes; 0 if it cannot be one. */
enum { SH_GLANCE_MIN = 200, SH_GLANCE_MAX = 1280 };
static int sh_glance_rows(long long size) {
    long long n = size / SH_ART_ROW;
    return size % SH_ART_ROW == 0 && n >= SH_GLANCE_MIN && n <= SH_GLANCE_MAX ? (int)n : 0;
}

/* The strength for the bar's icon out of dBm. was: the one shown now (0: none yet); it changes only 3 dB beyond a limit, so that the icon does not flip. */
static __attribute__((unused)) int sh_wifi_level(int was, int dbm) {
    int n = 1 + (dbm >= -75) + (dbm >= -63);
    if (was && n > was && dbm < (was == 1 ? -75 : -63) + 3) return was;
    if (was && n < was && dbm >= (was == 3 ? -63 : -75) - 3) return was;
    return n;
}
#ifndef SH_RULES_ONLY
#include <sys/stat.h>
#include <unistd.h>
#include "../apps/share.h" /* share_file: a screenshot also goes to the Mac (queue, quick) */
#include "pen.h"  /* the bar and the panel are drawn by hand, as everything */
#include "own_panel.h"
static const own_panel *sh_own; /* a Control Panel that the app brings; 0: the shell's */
#include "shot.h" /* shot_png: writes the screen as a PNG file, under a hidden name first */

/* ---- what the host defines (see the top of this file) ------------------------------------------------------ */

static void sh_host_refresh_rows(int top, int bottom, const char *what);
static void sh_host_flash(void);
static void sh_host_repaint(int top, int bottom);
static void sh_host_covers(int top, int bottom);
static void sh_host_uncover(void);
static void sh_host_closed(double when, int top, int bottom);
static void sh_host_sleep(int going);
static void sh_host_leave(int code);
static int sh_host_send(void); /* 0: use the usual screenshot queue */

static FILE *sh_log; /* where the log lines go; stderr when the host sets none */
static FILE *sh_logf(void) { return sh_log ? sh_log : stderr; }

/* ---- the device: on the Kindle these, on the Mac a stand-in's (SH_STANDIN) ---------------------------------- */

/* What the top bar shows. */
typedef struct { char date[16], time[16], ssid[33]; int batt, charging, wifi, mac; } sh_status; /* wifi: 0 no link, else its strength, 1 weak to 3 strong */

/* Two clocks, in ms. The wall clock stamps touch events, but it jumps when the network sets the time. The steady
 * clock never jumps. sh_dev_seconds is the wall clock in whole seconds. */
static double sh_dev_wall_ms(void);
static double sh_dev_steady_ms(void);
static long long sh_dev_seconds(void);
static void sh_dev_status(sh_status *s); /* fills batt (-1 if unknown), charging, wifi and mac */
static int sh_dev_light_get(void);       /* the brightness, 0..4095; -1 if unknown */
static void sh_dev_light_set(int v);
static void sh_dev_light_save(int v); /* for the next boot */
static int sh_dev_wifi_off_marked(void);
static void sh_dev_wifi_switch(int on);
static void sh_dev_sleep(void); /* returns when the power button has woken the Kindle */
static int sh_dev_shot(const uint8_t *dots, int pitch, int w, int h, const char *path); /* writes the screen to a PNG file; 0 = fine */

/* A small file written whole or not at all: temp, fsync, rename; the old file stays on any failure. */
static int sh_put_file(const char *path, const char *data) {
    char tmp[540];
    int n = snprintf(tmp, sizeof tmp, "%s.new", path);
    if (n < 0 || n >= (int)sizeof tmp) return 0;
    FILE *f = fopen(tmp, "w");
    if (!f) return 0;
    int ok = fputs(data, f) >= 0 && fflush(f) == 0 && fsync(fileno(f)) == 0;
    if (fclose(f) != 0) ok = 0;
    if (!ok || rename(tmp, path) != 0) { unlink(tmp); return 0; }
    return 1;
}
/* The existing ssh loop touches this on each beat, over any transport. */
static int sh_mac_link(const char *path) {
    struct stat st;
    long long now = sh_dev_seconds();
    return !stat(path, &st) && now >= st.st_mtime && now - st.st_mtime < 15;
}
#ifndef SH_STANDIN
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/time.h>
#include <fcntl.h>
#include <time.h>

#define SH_BATTERY "/sys/class/power_supply/max77696-battery/"
#define SH_LIGHT "/sys/class/backlight/max77696-bl/brightness"
#define SH_LIGHT_SAVED "/mnt/us/linux/light" /* own-init sets the light from this at boot (as Inkwell's home saves it) */
#define SH_WIFI_OFF "/mnt/us/linux/wifi.off"
#define SH_WPA "PATH=/sbin:/usr/sbin:/bin:/usr/bin wpa_cli -p /run/wpa_supplicant -i wlan0 "

static double sh_clock_ms(int which) {
    struct timespec t;
    clock_gettime(which, &t);
    return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}
static double sh_dev_wall_ms(void) { return sh_clock_ms(CLOCK_REALTIME); }
static double sh_dev_steady_ms(void) { return sh_clock_ms(CLOCK_MONOTONIC); }
static long long sh_dev_seconds(void) { return time(0); }

/* The first line of a small file, without its line end; "" if it cannot be read
 * (a network link that is down, for example, refuses to tell its carrier). */
static void sh_file_line(const char *path, char *out, int n) {
    FILE *f = fopen(path, "r");
    out[0] = 0;
    if (f && !fgets(out, n, f)) out[0] = 0;
    if (f) fclose(f);
    out[strcspn(out, "\n")] = 0;
}
static int sh_file_int(const char *path) { char s[32]; sh_file_line(path, s, sizeof s); return s[0] ? atoi(s) : -1; }
static void sh_file_put_int(const char *path, int v) {
    char s[32];
    snprintf(s, sizeof s, "%d\n", v); /* the format Inkwell's home uses */
    sh_put_file(path, s);
}
/* Direct write for sysfs, which takes no rename. */
static void sh_file_put_int_direct(const char *path, int v) {
    FILE *f = fopen(path, "w");
    if (f) { fprintf(f, "%d\n", v); fclose(f); } /* the format Inkwell's home uses */
}
/* The link's strength and the network's name, from wpa_supplicant (this driver, ath6kl, answers neither /proc/net/wireless nor SIOCGIWESSID). It is asked
 * every 10 s and the answers (1 to 4 ms, measured 21 Dec 2026) are read at a later call; only while nothing is known yet a call waits, 30 ms at most for each.
 * No poll() here: the apps' poll is the shell's. Without an answer the link counts as strong and has no name. */
static void sh_wifi_ask(sh_status *s) {
    static int fd = -1, level;
    static double asked;
    static char name[sizeof s->ssid];
    struct sockaddr_un to = {.sun_family = AF_UNIX, .sun_path = "/run/wpa_supplicant/wlan0"};
    struct timespec t;
    if (!s->wifi) { level = 0, asked = 0, name[0] = 0; if (fd >= 0) close(fd), fd = -1; }
    s->ssid[0] = 0;
    if (!s->wifi) return;
    for (int turn = 0; turn < 2; turn++) {
        char a[1024];
        ssize_t n;
        while (fd >= 0 && (n = recv(fd, a, sizeof a - 1, turn ? 0 : MSG_DONTWAIT)) >= 0) {
            a[n] = 0;
            char *at = strncmp(a, "ssid=", 5) ? strstr(a, "\nssid=") : a;
            int dbm = strncmp(a, "RSSI=", 5) ? 0 : atoi(a + 5);
            if (dbm < 0 && dbm > -127) level = sh_wifi_level(level, dbm);
            if (at) at += *at == '\n' ? 6 : 5, snprintf(name, sizeof name, "%.*s", (int)strcspn(at, "\n"), at);
            if (turn && level && name[0]) break;
        }
        clock_gettime(CLOCK_MONOTONIC, &t);
        if (turn || (asked && t.tv_sec - asked < 10)) break;
        asked = t.tv_sec;
        if (fd >= 0) close(fd); /* a new one each time: wpa_supplicant may have been started again */
        fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC, 0);
        struct timeval most = {0, 30000};
        if (fd < 0) break;
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &most, sizeof most);
        if (bind(fd, (struct sockaddr *)&to, sizeof(sa_family_t)) || sendto(fd, "STATUS", 6, MSG_DONTWAIT, (struct sockaddr *)&to, sizeof to) < 0 ||
            sendto(fd, "SIGNAL_POLL", 11, MSG_DONTWAIT, (struct sockaddr *)&to, sizeof to) < 0) close(fd), fd = -1;
        if (level && name[0]) break;
    }
    s->wifi = level ? level : 3;
    memcpy(s->ssid, name, sizeof name);
}
static void sh_dev_status(sh_status *s) {
    char word[32];
    s->batt = sh_file_int(SH_BATTERY "capacity");
    sh_file_line(SH_BATTERY "status", word, sizeof word), s->charging = !strcmp(word, "Charging");
    sh_file_line("/sys/class/net/wlan0/carrier", word, sizeof word), s->wifi = !strcmp(word, "1");
    s->mac = sh_mac_link("/run/own/mac-link");
    sh_wifi_ask(s);
}
static int sh_dev_light_get(void) { return sh_file_int(SH_LIGHT); }
static void sh_dev_light_set(int v) { sh_file_put_int_direct(SH_LIGHT, v); }
static void sh_dev_light_save(int v) { sh_file_put_int(SH_LIGHT_SAVED, v); }
static int sh_dev_wifi_off_marked(void) { return access(SH_WIFI_OFF, F_OK) == 0; }
static void sh_dev_wifi_switch(int on) {
    if (on) remove(SH_WIFI_OFF);
    else { FILE *f = fopen(SH_WIFI_OFF, "w"); if (f) fclose(f); }
    int code = system(on ? SH_WPA "reconnect >/dev/null 2>&1" : SH_WPA "disconnect >/dev/null 2>&1");
    fprintf(sh_logf(), "wpa_cli %s: %d\n", on ? "reconnect" : "disconnect", code);
}
static void sh_dev_sleep(void) {
    sync(); /* nothing half-written may wait in memory while the Kindle sleeps */
    int fd = open("/sys/power/state", O_WRONLY | O_CLOEXEC);
    if (fd < 0 || write(fd, "mem", 3) != 3) perror("desk: suspend");
    if (fd >= 0) close(fd);
}
static int sh_dev_shot(const uint8_t *dots, int pitch, int w, int h, const char *path) { return shot_png(dots, pitch, w, h, path); }
#endif /* the Kindle */

/* ---- the shell's folder, and dark mode ------------------------------------------------------------------------ */

static char sh_dir[256]; /* the shell's folder: the Mac replaces glance.bit there while we run */

/* Dark mode's state: /run/own/dark exists while on; /root/desk/dark keeps it for after a restart. */
#define SH_DARK_LIVE "/run/own/dark"
#define SH_DARK_SAVED "/root/desk/dark"
static void sh_state_path(const char *path, char *out, int n) {
#if defined(SH_STANDIN) && defined(DESK_SIM)
    const char *root = getenv("SIM_ROOT");
    if (root && *root) snprintf(out, n, "%s%s", root, path);
    else if (!strcmp(path, SH_DARK_SAVED) && sh_dir[0]) snprintf(out, n, "%s/dark", sh_dir);
    else if (!strcmp(path, SH_DARK_LIVE) && sh_dir[0]) snprintf(out, n, "%s/dark.run", sh_dir);
    else snprintf(out, n, "%s", path);
#elif defined(SH_STANDIN)
    const char *root = getenv("SIM_ROOT");
    if (root && *root) snprintf(out, n, "%s%s", root, path);
    else snprintf(out, n, "%s", path);
#else
    snprintf(out, n, "%s", path);
#endif
}
static int sh_state_there(const char *path) {
    char p[512];
    sh_state_path(path, p, sizeof p);
    return access(p, F_OK) == 0;
}
static void sh_state_dirs(const char *path) {
    char p[512];
    snprintf(p, sizeof p, "%s", path);
    for (char *s = p + 1; *s; s++)
        if (*s == '/') { *s = 0; mkdir(p, 0755); *s = '/'; }
}
static int sh_state_put_file(const char *path, int on) {
    char p[512];
    sh_state_path(path, p, sizeof p);
    if (!on) { if (unlink(p) == 0) return 1; return access(p, F_OK) != 0; }
    sh_state_dirs(p);
    return sh_put_file(p, "1\n");
}
#define SH_TURN_FILE "/run/own/turned"
static int sh_can_turn, sh_turned;
/* The host's page lies sideways: it gives every place as he holds the Kindle (his, 21 Dec 2026: all gestures shift by 90 degrees), and lays the sheets that way too. */
static int sh_side;
static void sh_dark_read(void) { sh_dark = sh_state_there(SH_DARK_LIVE); }
static void sh_dark_reload(void) { sh_dark = sh_state_there(SH_DARK_LIVE); }
/* At a shell's or Desk's start: the saved state, if there is one, comes to /run. */
static void sh_dark_restore(void) {
    if (sh_state_there(SH_DARK_SAVED)) sh_state_put_file(SH_DARK_LIVE, 1);
    sh_dark_read();
}
static void sh_dark_put(int on) {
    sh_state_put_file(SH_DARK_LIVE, on);
    sh_state_put_file(SH_DARK_SAVED, on);
    sh_dark = on;
}

static int sh_tz(void); /* minutes east of world time */
static int sh_load(const char *dir) {
    snprintf(sh_dir, sizeof sh_dir, "%s", dir);
    char tz[32]; /* the Kindle's clock runs on world time: localtime() in every app, and in what it starts, means ours */
    int m = sh_tz();
    snprintf(tz, sizeof tz, "KDL%s%d:%02d", m > 0 ? "-" : "", abs(m) / 60, abs(m) % 60);
    setenv("TZ", tz, 0), tzset();
    sh_dark_restore();
    return 0;
}

/* ---- the screen, and drawing in the design's grid as kit.js does ---------------------------------------------- */

static uint8_t *sh_fb; /* row 0 of the screen */
static int sh_pitch, sh_w, sh_h;
static uint8_t *sh_inv; /* which dots the panel last showed inverted, one bit a dot */
static size_t sh_inv_size;

static int sh_screen(uint8_t *dots, int pitch, int w, int h) {
    if (!dots || w < SH_ART_W || h <= SH_PANEL_BOTTOM || pitch < w) return -1; /* the panel art must fit */
    sh_fb = dots, sh_pitch = pitch, sh_w = w, sh_h = h;
    size_t need = ((size_t)w * h + 7) / 8;
    if (need != sh_inv_size) {
        free(sh_inv);
        sh_inv = malloc(need);
        sh_inv_size = sh_inv ? need : 0;
    }
    if (sh_inv) memset(sh_inv, 0, sh_inv_size);
    return 0;
}
static void sh_inv_note(int x, int y, int w, int h, int on) {
    if (!sh_inv) return;
    if (x < 0) { w += x; x = 0; }
    if (y < 0) { h += y; y = 0; }
    if (x + w > sh_w) w = sh_w - x;
    if (y + h > sh_h) h = sh_h - y;
    if (w <= 0 || h <= 0) return;
    for (int j = y; j < y + h; j++) {
        size_t base = (size_t)j * sh_w;
        for (int i = x; i < x + w; i++) {
            size_t k = base + i;
            if (on) sh_inv[k >> 3] |= (uint8_t)(1u << (k & 7));
            else sh_inv[k >> 3] &= (uint8_t)~(1u << (k & 7));
        }
    }
}
static int sh_inv_get(int x, int y) {
    if (!sh_inv || x < 0 || y < 0 || x >= sh_w || y >= sh_h) return 0;
    size_t k = (size_t)y * sh_w + x;
    return (sh_inv[k >> 3] >> (k & 7)) & 1;
}
static int sh_inv_any(void) {
    for (size_t i = 0; i < sh_inv_size; i++) if (sh_inv[i]) return 1;
    return 0;
}

/* Copies dots x0 .. x1 - 1 of one packed row of art to screen row y. */
static void sh_put_row(const uint8_t *row, int y, int x0, int x1) {
    for (int x = x0; x < x1; x++) sh_fb[y * sh_pitch + x] = row[x >> 3] & (0x80 >> (x & 7)) ? 0x00 : 0xFF;
}

/* The pen of the bar and the panel (pen.h), on the screen. Each thing has its own seed, so it always looks the same. */
static void sh_pen(unsigned seed) { pen_on(sh_fb, sh_pitch, sh_w, sh_h), pen_zoom(1, 0, 0), pen_seed(seed); }
static void sh_white(int x0, int y0, int x1, int y1) { for (int y = y0; y < y1; y++) memset(sh_fb + (size_t)y * sh_pitch + x0, 0xFF, (size_t)(x1 - x0)); }

/* ---- the top bar: its right part, as statusBar() in ui.js draws it -------------------------------------------- */

#define SH_WORD "InkOS"
static const char *sh_note;   /* "Screenshot saved", beside the word; 0 = none */
static double sh_note_until;  /* steady clock */

/* The bar by hand (design: bar() in design/inkos/house/src/parts.js): InkOS, the time in the middle, the links and the battery. Home leaves the time out
 * (sh_bar_no_time): it stands there big enough. The line under the bar is the host's. */
static int sh_bar_no_time;
static void sh_battery_icon(float x, float y, int pct, int charging) {
    pen_box(x, y + 11, 32, 16, 3, 0), pen_lines(PEN_P({x + 36, y + 16}, {x + 36, y + 22}), 4, 1.3f, 1);
    if (!charging) { for (int i = 0, n = (24 * pct + 50) / 100; i < n; i++) pen_dot(x + 4.5f + i, y + 19, .6f, 1), pen_dot(x + 4.5f + i, y + 16, 1.6f, 1), pen_dot(x + 4.5f + i, y + 22, 1.6f, 1), pen_dot(x + 4.5f + i, y + 19, 2, 1); return; }
    for (int ink = 0; ink < 2; ink++) pen_lines(PEN_P({x + 20, y + 6}, {x + 12, y + 20}, {x + 21, y + 18}, {x + 13, y + 33}), ink ? 3.6f : 9, .4f, ink); /* a bolt with a white edge */
}
static void sh_wifi_icon(float u, float y, int on) { /* on: the strength; one arc less for each step */
    pen_disc(u, y + 26, 3, 1);
    for (float r = 9; r <= (on == 1 ? 0 : on == 2 ? 9 : 16); r += 7) pen_line(PEN_P({u - r * .75f, y + 26 - r * .62f}, {u, y + 26 - r}, {u + r * .75f, y + 26 - r * .62f}), 3, 1.3f, 1);
    if (!on) for (int ink = 0; ink < 2; ink++) pen_lines(PEN_P({u - 13, y + 8}, {u + 13, y + 30}), ink ? 3.4f : 9, .4f, ink); /* no link: struck out */
}
static void sh_mac_icon(float u) { pen_box(u - 11, 10, 22, 14, 3, 0), pen_lines(PEN_P({u - 17, 28}, {u + 17, 28}), 3.4f, .6f, 1); }

/* The bar without its status: white, and the line under it. */
static void sh_bar_back(void) { sh_white(0, 0, sh_w, SH_BAR_ROWS), sh_pen(5), pen_lines(PEN_P({-6, 37}, {380, 36}, {sh_w + 6.f, 37}), 3, .9f, 1); }
/* Draws the whole bar. */
static void sh_bar_put(const sh_status *s) {
    sh_bar_back(), sh_pen(8);
    float x = pen_write(SH_WORD, 24, 28, 1.3f, 0, 2.8f, 1), right = sh_w - 62;
    if (sh_note) pen_write(sh_note, x + 22, 28, 1.3f, 0, 2.6f, 1);
    if (!sh_bar_no_time) {
        char t[16];
        snprintf(t, sizeof t, "%s", s->time);
        t[strcspn(t, " ")] = 0; /* without AM or PM */
        pen_seed(30), pen_write(t, sh_w / 2, 29, 1.5f, 1, 0, 1);
    }
    pen_seed(50), sh_battery_icon(right, 0, s->batt, s->charging);
    if (s->batt >= 0) { /* the percent beside it (his, 21 Dec 2026) */
        char pct[8];
        snprintf(pct, sizeof pct, "%d%%", s->batt > 100 ? 100 : s->batt);
        pen_seed(55), pen_write(pct, right - 10, 28, 1.3f, 2, 2.6f, 1), right -= pen_width(pct, 1.3f) + 14;
    }
    pen_seed(60), sh_wifi_icon(right - 26, 0, s->wifi);
    if (s->mac) pen_seed(70), sh_mac_icon(right - 74);
}

static int sh_tz(void) { const char *e = getenv("DESK_TZ_MIN"); return e ? atoi(e) : SH_TZ_MIN; }
static __attribute__((unused)) void sh_long_date(long long utc_seconds, int tz_min, char out[40]) { /* "Monday 21 December" */
    static const char *const day[7] = {"Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"};
    static const char *const month[12] = {"January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"};
    long long local = utc_seconds + tz_min * 60LL, days = local / 86400 - (local % 86400 < 0);
    int y, m, d;
    sh_local_date(utc_seconds, tz_min, &y, &m, &d);
    snprintf(out, 40, "%s %d %s", day[((days + 4) % 7 + 7) % 7], d, month[m - 1]);
}
static void sh_status_now(sh_status *s) {
    memset(s, 0, sizeof *s);
    bar_date(sh_dev_seconds(), sh_tz(), s->date), bar_time(sh_dev_seconds(), sh_tz(), s->time);
    sh_dev_status(s);
    s->batt = s->batt < 0 ? 0 : s->batt > 100 ? 100 : s->batt;
}
static int sh_same_status(const sh_status *a, const sh_status *b) {
    return (sh_bar_no_time || !strcmp(a->time, b->time)) && a->batt == b->batt && a->charging == b->charging && a->wifi == b->wifi && a->mac == b->mac;
}

static sh_status sh_drawn; /* what the bar shows now */
static int sh_bar_up;      /* 1 while the host's screen has the bar */
static double sh_next_bar; /* steady clock: when to look at the status again */
static int sh_bar_hidden;  /* the host's page owns rows 0..39: the bar is hidden */
enum { sh_peek_until = 0 }; /* Web checks this before drawing video over the top rows. */
static int sh_bar_shown(void) { return sh_bar_up; }

/* Draws the bar's live part onto the host's new screen; the host refreshes. A note belonged to the old screen. */
static void sh_bar_draw(void) { sh_note = 0, sh_status_now(&sh_drawn), sh_bar_put(&sh_drawn), sh_bar_up = 1; }
/* The host's new screen has no bar (the sleeping screen shows no status: it would go stale). */
static void sh_bar_off(void) { sh_bar_up = 0; }

/* Redraws only the bar, with what sh_drawn and sh_note say now. */
static void sh_bar_redraw(void) {
    if (!sh_bar_shown()) return;
    sh_host_repaint(0, SH_BAR_ROWS - 1);
    sh_bar_put(&sh_drawn);
    sh_host_refresh_rows(0, SH_BAR_ROWS - 1, "bar");
}
/* ---- screenshots ------------------------------------------------------------------------------------------------ */

#define SH_SHOT_DIR "/mnt/us/screenshots" /* INK_SHOT_DIR overrides */
static sh_hand sh_fingers;  /* every finger on the glass (the host reports them) */
static int sh_share_due;    /* a screenshot waits in the queue for `go` */
static double sh_wipe_due;  /* steady clock: when the screen is cleared; 0 = not wanted */
static double sh_shot_due;  /* steady clock: when the picture is taken; 0 = none is wanted */

/* Writes the screen as it is now to a new file, named after the time. Returns 1 if that went well. */
static int sh_shot_save(void) {
    const char *dir = getenv("INK_SHOT_DIR");
    char name[32], path[1024];
    if (!dir || !*dir) dir = SH_SHOT_DIR;
    if (sh_note && sh_bar_shown()) sh_note = 0, sh_host_repaint(0, SH_BAR_ROWS - 1), sh_bar_put(&sh_drawn); /* the last one's note does not belong in this picture */
    mkdir(dir, 0755); /* usually there already; if it cannot be made, the picture fails below */
    shot_name(sh_dev_seconds(), sh_tz(), name);
    snprintf(path, sizeof path, "%s/%s.png", dir, name);
    for (int i = 2; access(path, F_OK) == 0; i++) snprintf(path, sizeof path, "%s/%s_%d.png", dir, name, i);
    int ok;
    uint8_t *shown = 0;
    if (sh_side && (shown = malloc((size_t)sh_w * sh_h))) { /* upright, as he saw it */
        for (int y = 0; y < sh_h; y++) for (int x = 0; x < sh_w; x++) shown[(size_t)(sh_w - 1 - x) * sh_h + y] = sh_fb[(size_t)y * sh_pitch + x] ^ (sh_inv_get(x, y) ? 255 : 0);
        ok = sh_dev_shot(shown, sh_h, sh_h, sh_w, path) == 0;
        free(shown);
    } else if (sh_inv && sh_inv_any() && (shown = malloc((size_t)sh_w * sh_h))) {
        for (int y = 0; y < sh_h; y++) {
            uint8_t *row = shown + (size_t)y * sh_w;
            memcpy(row, sh_fb + (size_t)y * sh_pitch, sh_w);
            for (int x = 0; x < sh_w; x++) if (sh_inv_get(x, y)) row[x] ^= 255;
        }
        ok = sh_dev_shot(shown, sh_w, sh_w, sh_h, path) == 0;
        free(shown);
    } else ok = sh_dev_shot(sh_fb, sh_pitch, sh_w, sh_h, path) == 0;
    fprintf(sh_logf(), ok ? "picture written: %s\n" : "picture not written: %s\n", path);
    if (ok && share_file_queued("Screenshot", path, name, "") == 0) sh_share_due = 1; /* the file is safe: it waits in the queue; the Mac is told after the picture is drawn */
    return ok;
}
static void sh_shot_note_draw(int ok);
static void sh_shot_note(int ok) {
    int tell = sh_share_due;
    sh_share_due = 0;
    sh_shot_note_draw(ok);
    if (tell) share_go(); /* after the note: at most 300 ms, and only when the Mac's link is up */
}
static void sh_shot_note_draw(int ok) {
    if (!sh_bar_shown()) { sh_note = 0; return; } /* no bar to show it on while hidden */
    sh_note = ok ? "Screenshot saved" : "Screenshot failed";
    sh_bar_redraw();
    sh_note_until = sh_dev_steady_ms() + SH_NOTE_MS;
}
/* The three fingers' picture, if one is still to be taken. */
static void sh_shot_now(void) {
    if (!sh_shot_due) return;
    sh_shot_due = 0;
    sh_shot_note(sh_shot_save());
}

/* ---- the sheets: the Control Panel and Glance -------------------------------------------------------------------- */

#define SH_ARM_MS 5000 /* Restart and Power off ask "Sure?" this long */
enum { SH_PANEL = 1, SH_GLANCE };
static int sh_up, sh_top, sh_bottom;     /* the open sheet (0 = none) and the px rows it lies on */
static int sh_level, sh_wifi, sh_armed;  /* the panel's state; armed: 0 nothing, 1 Restart, 2 Power off */
static double sh_armed_when;
static uint8_t sh_glance_art[SH_GLANCE_MAX * SH_ART_ROW]; /* read again at every opening */

static int sh_sheet_up(void) { return sh_up; }

/* The Control Panel, drawn by hand. Its places are those of ctl_action_at() and ctl_level_for_x(). */
enum { SH_IN0 = 40, SH_IN1 = 1032 }; /* inside the panel's line */
static sh_status sh_line;
#define SH_PANEL_ICONS 82 /* the bar's rows to the panel's first line */
static void sh_panel_status(void) {
    const sh_status *s = &sh_line;
    char battery[16];
    snprintf(battery, sizeof battery, "%d%%", s->batt);
    const char *wifi = !s->wifi ? "No Wi-Fi" : *s->ssid ? s->ssid : "Wi-Fi";
    sh_white(SH_IN0, 78, SH_IN1, 124), sh_pen(91);
    pen_write(s->time, 55, 111, 1.3f, 0, 0, 1);
    pen_write(s->date, 196, 111, 1.3f, 0, 0, 1);
    float x = 374;
    if (s->batt >= 0) { /* the bar's own pictures before the words (his, 21 Dec 2026) */
        sh_battery_icon(x, SH_PANEL_ICONS, s->batt, s->charging);
        x = pen_write(battery, x + 46, 111, 1.3f, 0, 0, 1);
    }
    sh_wifi_icon(x + 40, SH_PANEL_ICONS, s->wifi);
    pen_write(wifi, x + 64, 111, fminf(1.3f, (850 - x - 64) / pen_width(wifi, 1)), 0, 0, 1);
    pen_write(s->mac ? "Mac linked" : "No Mac", 1014, 111, 1.3f, 2, 0, 1);
}
/* One sample per second for both displays. The panel always shows the time. */
static void sh_bar_check(void) {
    if (sh_dev_steady_ms() < sh_next_bar) return;
    sh_next_bar = sh_dev_steady_ms() + 1000;
    if (!sh_bar_up && (sh_up != SH_PANEL || sh_own)) return;
    sh_status s;
    sh_status_now(&s);
    if (sh_up == SH_PANEL && !sh_own && (!sh_same_status(&s, &sh_line) || strcmp(s.time, sh_line.time) ||
                              strcmp(s.date, sh_line.date) || strcmp(s.ssid, sh_line.ssid))) {
        sh_line = s;
        sh_panel_status();
        sh_host_refresh_rows(78, 123, "status");
    }
    if (sh_bar_up && !sh_same_status(&s, &sh_drawn)) sh_drawn = s, sh_bar_redraw();
}
static void sh_sun(float x, float y, float r, float w) {
    pen_oval(x, y, r, r, w, 0);
    for (int i = 0; i < 8; i++) { float a = i * .7854f, c = cosf(a), d = sinf(a); pen_line(PEN_P({x + c * r * 1.55f, y + d * r * 1.55f}, {x + c * r * 1.85f, y + d * r * 1.85f}, {x + c * r * 2.1f, y + d * r * 2.1f}), w, .5f, 1); }
}
static void sh_slider_draw(void) {
    sh_white(SH_IN0, 124, SH_IN1, SH_SLIDER_BOTTOM + 1), sh_pen(100);
    float x = 164 + 68 * sh_level, y = 172;
    sh_sun(94, y, 12, 4), sh_sun(966, y, 17, 5), pen_seed(120);
    if (sh_level) pen_shape(PEN_P({158, y - 9}, {x, y - 10}, {x, y + 10}, {157, y + 8}), 4, 1);
    pen_line(PEN_P({x, y}, {(x + 850) / 2, y + 2}, {852, y}), 5, 1.3f, 1);
    pen_oval(x, y, 30, 31, 6, 0);
}
static void sh_toggle(int x, int y, int on, const char *name) { /* as hand_toggle() of the apps, a little smaller */
    pen_shape(PEN_P({(float)x, y - 21.f}, {x + 80.f, y - 23.f}, {x + 81.f, y + 21.f}, {x + 1.f, y + 23.f}), 5, on);
    if (on) pen_disc(x + 58, y, 14, 0); else pen_disc(x + 23, y, 13, 1);
    pen_write(name, x + 98, y + 14, 1.75f, 0, 0, 1);
}
static void sh_button(int i, int y, int w, int h, int x, const char *name, int on) {
    pen_seed(200 + i), pen_shape(PEN_P({(float)x, y + 2.f}, {x + w - 2.f, (float)y}, {(float)x + w, y + h - 2.f}, {x + 2.f, (float)y + h}), 5, on);
    float k = 190 / pen_width(name, 1);
    pen_write(name, x + w / 2, y + h / 2 + 14, k > 1.7f ? 1.7f : k, 1, 0, !on);
}
static void sh_switch_draw(void) {
    sh_white(SH_IN0, SH_SWITCH_TOP, SH_IN1, SH_SWITCH_BOTTOM + 1), sh_pen(150);
    sh_toggle(60, 306, sh_wifi, "Wi-Fi"), sh_toggle(304, 306, sh_dark, "Dark");
    sh_toggle(548, 306, sh_can_turn && sh_turned, "Rotate");
    if (!sh_can_turn) /* Grey in A2: knock out alternate dots without reading the screen. */
        for (int y = 268; y < 344; y++)
            for (int x = 538 + (y & 1); x < 780; x += 2) sh_fb[y * sh_pitch + x] = 255;
    sh_button(9, 264, 220, 86, 792, "Screenshot", 0);
}
static void sh_buttons_draw(void) {
    static const char *const name[4] = {"Clean screen", "Sleep", "Restart", "Power off"};
    sh_white(SH_IN0, SH_BUTTONS_TOP, SH_IN1, SH_BUTTONS_BOTTOM), sh_pen(160);
    for (int i = 0; i < 4; i++) { int sure = i >= 2 && sh_armed == i - 1; sh_button(i, 388, 220, 88, 60 + 244 * i, sure ? "Sure?" : name[i], sure); }
}
static void sh_panel_draw(void) {
    sh_white(24, SH_PANEL_TOP, 1048, SH_PANEL_BOTTOM + 1), sh_pen(90);
    pen_shape(PEN_P({31, 72}, {1040, 70}, {1042, 496}, {30, 498}), 6, 0);
    sh_status_now(&sh_line), sh_panel_status(), sh_slider_draw(), sh_switch_draw(), sh_buttons_draw();
}

/* An app may bring a Control Panel of its own (own_panel.h). Then the shell only opens it, gives it the finger, and does what it says. */
static int sh_own_finger, sh_own_x0, sh_own_x1; /* a finger of it is down; the columns it lies in */
static void sh_host_under(unsigned char *to, int x, int y, int w); /* the page below the sheet, w dots of row y from x on */
static int sh_own_up(void) { return sh_own && sh_up == SH_PANEL; }
static void sh_own_show(void) {
    int b[4];
    if (sh_own_up() && sh_own->draw(sh_host_under, sh_fb, sh_pitch, b)) sh_host_refresh_rows(b[1], b[1] + b[3] - 1, "own panel");
}
static void sh_own_does(int what, double when);

static void sh_panel_open(void) {
    if (sh_own) {
        int b[4];
        sh_own->open(sh_dev_steady_ms(), sh_can_turn ? sh_turned : -1, sh_dark, b), sh_own_finger = 0;
        sh_up = SH_PANEL, sh_top = b[1], sh_bottom = b[1] + b[3] - 1, sh_own_x0 = b[0], sh_own_x1 = b[0] + b[2];
        sh_host_covers(sh_top, sh_bottom), sh_own_show();
        fprintf(sh_logf(), "panel opens\n");
        return;
    }
    int light = sh_dev_light_get();
    sh_level = ctl_level_for_light(light), sh_wifi = !sh_dev_wifi_off_marked(), sh_armed = 0;
    sh_up = SH_PANEL, sh_top = SH_PANEL_TOP, sh_bottom = SH_PANEL_BOTTOM;
    sh_host_covers(sh_top, sh_bottom);
    sh_panel_draw();
    sh_host_refresh_rows(sh_top, sh_bottom, "panel");
    fprintf(sh_logf(), "panel opens: level %d (light %d), Wi-Fi %s\n", sh_level, light, sh_wifi ? "on" : "off");
}

/* Whether a Glance picture that fits this screen is there now. Only its size is looked at: this runs at landings. */
static int sh_glance_fits(int rows) { return rows && SH_BAR_ROWS + rows <= (sh_side ? sh_w : sh_h); }
static int sh_glance_ready(void) {
    char path[300];
    struct stat st;
    snprintf(path, sizeof path, "%s/glance.bit", sh_dir);
    return stat(path, &st) == 0 && S_ISREG(st.st_mode) && sh_glance_fits(sh_glance_rows(st.st_size));
}
static void sh_glance_missing(void) { fprintf(sh_logf(), "glance: no picture\n"); }
/* Reads the picture and lays it under the bar. Returns 0 if it has become unusable since the landing. */
static int sh_glance_open(void) {
    char path[300];
    snprintf(path, sizeof path, "%s/glance.bit", sh_dir);
    FILE *f = fopen(path, "rb");
    size_t n = f ? fread(sh_glance_art, 1, sizeof sh_glance_art, f) : 0;
    int rows = f && fgetc(f) == EOF && !ferror(f) ? sh_glance_rows((long long)n) : 0;
    if (f) fclose(f);
    if (!sh_glance_fits(rows)) { sh_glance_missing(); return 0; }
    sh_up = SH_GLANCE, sh_top = SH_BAR_ROWS, sh_bottom = SH_BAR_ROWS + rows - 1;
    sh_host_covers(sh_top, sh_bottom);
    for (int i = 0; i < rows; i++) sh_put_row(sh_glance_art + i * SH_ART_ROW, sh_top + i, 0, SH_ART_W);
    int was_off = sh_dark_off;
    sh_dark_off = 1;
    sh_host_refresh_rows(sh_top, sh_bottom, "glance");
    sh_dark_off = was_off;
    fprintf(sh_logf(), "glance opens: %d rows\n", rows);
    return 1;
}
static void sh_close(double when) {
    sh_up = 0;
    sh_host_closed(when, sh_top, sh_bottom);
}
/* The panel's Screenshot button: the panel goes first, so that the picture shows the page. */
static void sh_shot_button(double when) {
    sh_up = 0;
    sh_host_uncover();
    int ok = sh_shot_save();
    sh_host_closed(when, sh_top, sh_bottom);
    sh_shot_note(ok);
}
static void sh_slider_to(int x) {
    int level = ctl_level_for_x(x);
    if (level == sh_level) return;
    int light = ctl_light_for_level(level);
    sh_level = level;
    sh_dev_light_set(light);
    sh_dev_light_save(light);
    sh_slider_draw();
    sh_host_refresh_rows(SH_SLIDER_TOP, SH_SLIDER_BOTTOM, "slider");
}
static void sh_wifi_toggle(void) {
    sh_wifi = !sh_wifi;
    sh_dev_wifi_switch(sh_wifi);
    sh_switch_draw();
    sh_host_refresh_rows(SH_SWITCH_TOP, SH_SWITCH_BOTTOM, "switch");
}
/* The switch: the state changes, the box is redrawn, and the whole screen is shown once with the new bit. */
static void sh_dark_toggle(void) {
    sh_dark_put(!sh_dark);
    sh_switch_draw();
    sh_host_flash();
}
static void sh_arm(int which, double when) {
    (void)when;
    sh_armed = which, sh_armed_when = sh_dev_steady_ms(); /* steady: a wall-clock jump cannot change the 5 s */
    sh_buttons_draw();
    sh_host_refresh_rows(SH_BUTTONS_TOP, SH_BUTTONS_BOTTOM, "buttons");
}
/* ---- the gestures ------------------------------------------------------------------------------------------------ */

enum { SH_YOURS, SH_TAKEN, SH_HELD };                                                    /* sh_landing */
enum { SH_NOTHING, SH_OPENED, SH_TAP, SH_HOME, SH_GIVEN_UP, SH_SHORT, SH_MANY, SH_SHOT, SH_SEND, SH_WIPED }; /* the others */
static sh_path sh_at;       /* the followed finger */
static int sh_zone;         /* what that finger may still become (SH_ZONE_HOST: nothing of the shell's) */
static int sh_sliding;      /* it landed on the slider: the knob follows it */
static int sh_second;       /* it may be the second tap of a double tap on the bar */
static int sh_pictureless;  /* it landed where Glance would open, but there is no picture: worth a log line if it pulls */
static int sh_hidden_left, sh_hidden_glance; /* a hidden bar's top-band landing: Glance's side, and whether it has a picture */
static struct { int on, x, y; double lift; } sh_first; /* the last tap on the bar right of "Alpine" */

/* The shell lets go of the followed finger, and forgets the bar's first tap. */
static void sh_drop(void) { if (sh_own_finger) sh_own_finger = 0, sh_own->finger(sh_dev_steady_ms(), OWN_GONE, sh_at.x, sh_at.y); sh_zone = SH_ZONE_HOST, sh_sliding = sh_second = sh_pictureless = sh_first.on = 0; }

/* Sleeps until the power button. The host shows its sleeping screen before, and its page after. Nothing that was
 * open, held, armed or waited for is left after the wake, and no finger counts as down: a lift may have been lost. */
static void sh_sleep(void) {
    sh_host_sleep(1);
    int light = sh_dev_light_get();
    sh_dev_light_set(0);
    sh_dev_sleep();
    if (light >= 0) sh_dev_light_set(light);
    sh_dark_reload();
    sh_drop();
    sh_up = 0, sh_armed = 0, sh_shot_due = sh_wipe_due = 0, sh_note = 0;
    memset(&sh_fingers, 0, sizeof sh_fingers);
    sh_host_sleep(0);
}

static void sh_own_does(int what, double when) {
    static const char *const says[] = {"", "close", "sleep", "dark mode", "screenshot", "clean screen", "rotate", "networks", "restart", "power off"};
    if (what != OWN_STAYS) fprintf(sh_logf(), "panel: %s\n", says[what]);
    switch (what) {
    case OWN_CLOSES: sh_close(when); break;
    case OWN_SLEEP: sh_sleep(); break;
    case OWN_DARK: sh_dark_put(!sh_dark), sh_own_show(), sh_host_flash(); break;
    case OWN_SHOT: sh_shot_button(when); break;
    case OWN_CLEAN: sh_close(when), sh_host_flash(); break;
    case OWN_TURN: if (sh_state_put_file(SH_TURN_FILE, !sh_turned)) sh_turned = !sh_turned; sh_close(when); break;
    case OWN_NETWORKS: sh_close(when); if (getenv("INKOS")) sh_host_leave(15); break; /* InkOS opens its page of networks then (ink/core/apps.c); nobody else has one */
    case OWN_RESTART: sh_host_leave(11); break;
    case OWN_OFF: sh_host_leave(12); break;
    default: break;
    }
}
/* When it happened, on the steady clock: a change waits to be read while the screen is drawn. */
static double sh_steady(double when) { double ago = sh_dev_wall_ms() - when; return sh_dev_steady_ms() - (ago > 0 && ago < 2000 ? ago : 0); }

/* A landing while a sheet is up: the page under it never reacts. */
static void sh_sheet_landing(int x, int y, double when) {
    static const char *const what[] = {"close", "brightness", "Wi-Fi switch", "nothing", "clean screen", "Sleep button", "restart", "power off", "Screenshot button", "Dark mode", "Rotate"};
    if (sh_up == SH_GLANCE) { /* nothing on it to tap yet */
        fprintf(sh_logf(), "tap %d,%d on Glance: close\n", x, y);
        sh_close(when);
        return;
    }
    if (sh_own) { sh_own_finger = 1, sh_own_does(sh_own->finger(sh_steady(when), OWN_LANDS, x, y), when); return; }
    int a = ctl_action_at(x, y);
    if (a == CTL_ROTATE && !sh_can_turn) return;
    fprintf(sh_logf(), "tap %d,%d on the panel: %s\n", x, y, what[a]);
    if (sh_armed && sh_dev_steady_ms() - sh_armed_when >= SH_ARM_MS) sh_arm(0, 0); /* its time ran out before this landing */
    if (sh_armed) {
        if (a == (sh_armed == 1 ? CTL_RESTART : CTL_POWEROFF)) sh_host_leave(sh_armed == 1 ? 11 : 12); /* as Inkwell's Settings asks */
        else sh_arm(0, 0); /* any other landing only takes the question back */
        return;
    }
    if (a == CTL_CLOSE) sh_close(when);
    else if (a == CTL_SLIDER) sh_sliding = 1, sh_slider_to(x);
    else if (a == CTL_WIFI) sh_wifi_toggle();
    else if (a == CTL_DARK) sh_dark_toggle();
    else if (a == CTL_ROTATE) {
        if (sh_state_put_file(SH_TURN_FILE, !sh_turned)) sh_turned = !sh_turned;
        sh_switch_draw();
        sh_host_refresh_rows(SH_SWITCH_TOP, SH_SWITCH_BOTTOM, "switch");
    }
    else if (a == CTL_SHOT) sh_shot_button(when);
    else if (a == CTL_CLEAN) sh_host_flash(); /* one full flash, to clear what earlier pages left behind */
    else if (a == CTL_SLEEP) sh_sleep();
    else if (a == CTL_RESTART || a == CTL_POWEROFF) sh_arm(a == CTL_RESTART ? 1 : 2, when);
}

/* The followed finger landed at x, y (px; when = wall clock, ms). home: the host has the swipe up from the bottom
 * edge now. Returns whose it is: SH_YOURS, SH_TAKEN or SH_HELD. */
static int sh_landing(int x, int y, double when, int home) {
    sh_shot_now(); /* a picture still to be taken must show the page its fingers were on */
    int hidden = sh_bar_hidden;
    int second = sh_bar_up && sh_first.on && y < SH_BAR_ROWS && x >= SH_ALPINE_W && sh_is_double(sh_first.x, sh_first.y, sh_first.lift, x, y, when);
    sh_drop(); /* any landing uses up or forgets the first tap */
    sh_path_start(&sh_at, x, y, when);
    if (sh_fingers.done) return SH_TAKEN; /* the screenshot's fingers have not all lifted */
    /* The panel shows two of his three fingers; the third one lands only when one of them has gone. */
    /* By the touches' own times, not by when we get to them: after a slow picture a late finger would go through. A landing "before"
     * the last lift: the clock was set back, and it must not swallow taps until the clock has caught up. */
    if (sh_fingers.over && when >= sh_fingers.over && when - sh_fingers.over <= SH_SETTLE) return SH_TAKEN;
    if (sh_up) {
        int down = 0;
        for (int i = 0; i < SH_SLOTS; i++) down += sh_fingers.f[i].down != 0;
        if (down > 1) return SH_TAKEN; /* one finger owns the sheet: a second does nothing */
        sh_sheet_landing(x, y, when);
        return SH_TAKEN;
    }
    if (hidden && y < SH_TOP) {
        /* The app owns rows 0..39 too: a tap is its; a long pull opens a sheet. */
        sh_hidden_left = x < SH_SPLIT, sh_hidden_glance = sh_hidden_left && sh_glance_ready();
        sh_zone = SH_ZONE_HIDDEN, sh_second = 0, sh_pictureless = sh_hidden_left && !sh_hidden_glance;
        return SH_HELD;
    }
    int left = y < SH_TOP && x < SH_SPLIT, glance = left && sh_glance_ready();
    sh_zone = sh_zone_at(x, y, glance, home), sh_second = second, sh_pictureless = left && !glance;
    return sh_zone == SH_ZONE_HOST ? SH_YOURS : SH_HELD;
}

/* The followed finger is at x, y: for every report, so that what a finger does never depends on how many reports
 * waited together. Returns SH_HOME, SH_GIVEN_UP or SH_NOTHING. */
static int sh_place(int x, int y, double when) {
    sh_path_add(&sh_at, x, y);
    if (sh_own_finger) { sh_own_does(sh_own->finger(sh_steady(when), OWN_MOVES, x, y), when); return SH_NOTHING; }
    int hidden = sh_zone == SH_ZONE_HIDDEN;
    int pull = hidden ? SH_HIDDEN_PULL : SH_PULL;
    if (sh_pictureless && sh_at.reach - sh_at.y0 >= pull) sh_pictureless = 0, sh_glance_missing();
    if (hidden && sh_at.moved >= SH_DEAD && sh_at.reach - sh_at.y0 < SH_DEAD) return SH_GIVEN_UP;
    int r = sh_zone == SH_ZONE_HOME || sh_zone == SH_ZONE_FLICK ? sh_home_rule(&sh_at) : 0;
    if (sh_zone == SH_ZONE_FLICK && when - sh_at.when > SH_FLICK_MS) r = -1; /* too slow: it works the keys */
    if (r) sh_zone = r > 0 ? SH_ZONE_HOST : SH_ZONE_LATE; /* late: it cannot go Home any more */
    return r > 0 ? SH_HOME : r < 0 ? SH_GIVEN_UP : SH_NOTHING;
}

/* What the followed finger does on the screen, with its newest place only, so that refreshes never queue up: the
 * swipe that opens a sheet, and the slider's knob. Returns SH_OPENED or SH_NOTHING. */
static int sh_follow(void) {
    if (sh_zone == SH_ZONE_HIDDEN && sh_at.reach - sh_at.y0 >= SH_HIDDEN_PULL) {
        int left = sh_hidden_left, ok = sh_hidden_glance;
        sh_zone = SH_ZONE_HOST; /* also when the picture fails: then the finger is swallowed */
        if (left) return ok && sh_glance_open() ? SH_OPENED : SH_NOTHING;
        sh_panel_open();
        return SH_OPENED;
    }
    if ((sh_zone == SH_ZONE_GLANCE || sh_zone == SH_ZONE_PANEL) && sh_at.reach - sh_at.y0 >= SH_PULL) {
        int glance = sh_zone == SH_ZONE_GLANCE;
        sh_zone = SH_ZONE_HOST; /* also when the picture fails: then the finger is swallowed */
        if (glance) return sh_glance_open() ? SH_OPENED : SH_NOTHING;
        sh_panel_open();
        return SH_OPENED;
    }
    if (sh_sliding) sh_slider_to(sh_at.x);
    if (sh_own_finger) sh_own_show();
    return SH_NOTHING;
}

/* A finger that landed on the bar lifted, and opened no sheet. Each gets a log line, to tune the bar's 40 px with. */
static int sh_mouse; /* the host sets it: the finger on the bar is the Mac's mouse, which cannot pull a sheet down: a click opens it */
static int sh_bar_lift(double when) {
    int x = sh_at.x0, y = sh_at.y0;
    if (sh_mouse && sh_at.moved < SH_DEAD && x >= SH_ALPINE_W) {
        if (x >= SH_SPLIT) { sh_panel_open(); return SH_OPENED; }
        return sh_glance_ready() && sh_glance_open() ? SH_OPENED : SH_NOTHING;
    }
    const char *did = sh_at.moved >= SH_DEAD ? "moved too far for a tap" : x < SH_ALPINE_W ? "Go Home" : sh_second ? "second tap, Clean screen" : "first tap";
    fprintf(sh_logf(), "bar %d,%d (moved %d px): %s\n", x, y, sh_at.moved, did);
    if (sh_at.moved >= SH_DEAD) return SH_NOTHING;
    if (x < SH_ALPINE_W) return SH_HOME;
    if (sh_second) sh_host_flash();
    else sh_first.on = 1, sh_first.x = x, sh_first.y = y, sh_first.lift = when;
    return SH_NOTHING;
}

/* The followed finger lifted at x, y (the place may be new; when = wall clock, ms). Returns SH_HOME, SH_GIVEN_UP,
 * SH_OPENED, SH_TAP, SH_SHORT or SH_NOTHING. */
static int sh_lift(int x, int y, double when) {
    if (sh_own_finger) { sh_path_add(&sh_at, x, y), sh_own_finger = 0, sh_zone = SH_ZONE_HOST, sh_own_does(sh_own->finger(sh_steady(when), OWN_LIFTS, x, y), when), sh_own_show(); return SH_NOTHING; }
    int flick = sh_zone == SH_ZONE_FLICK, r = sh_place(x, y, when);
    if (!r) r = sh_follow();
    int zone = sh_zone;
    sh_zone = SH_ZONE_HOST, sh_sliding = 0;
    if (r || zone == SH_ZONE_HOST) return r;
    if (flick && sh_at.moved >= SH_DEAD) return SH_GIVEN_UP; /* a short quick slide on a key: never swallowed */
    if (zone == SH_ZONE_LATE || (zone == SH_ZONE_HOME && sh_at.moved >= SH_DEAD)) return SH_SHORT;
    if (zone == SH_ZONE_HIDDEN) return sh_at.moved < SH_DEAD ? SH_TAP : SH_NOTHING;
    if (!sh_bar_up && !sh_mouse && sh_at.y0 < SH_BAR_ROWS) return SH_NOTHING;
    return sh_at.y0 < SH_BAR_ROWS ? sh_bar_lift(when) : SH_TAP;
}

/* Decide once per group of fingers. Sideways clears the screen. Down takes a screenshot. Up offers Send to
 * the app first, then uses the same delayed capture if it was not handled. */
static int sh_report(void) {
    int state = sh_hand_state(&sh_fingers);
    if (!state || sh_up) return SH_NOTHING;
    if (sh_zone != SH_ZONE_HOST) sh_drop();
    if (sh_fingers.done || state == SH_PAIR) return SH_MANY;
    sh_fingers.done = 1;
    if (state == SH_SIDEWAYS) {
        sh_wipe_due = sh_dev_steady_ms() + SH_WIPE_WAIT;
        fprintf(sh_logf(), "2 fingers sideways: clear the screen\n");
        return SH_WIPED;
    }
    int send = state == SH_UPWARD;
    if (!send || !sh_host_send()) sh_shot_due = sh_dev_steady_ms() + SH_SHOT_WAIT;
    fprintf(sh_logf(), "%s\n", send ? "2 fingers up: Send to Mac" : "2 fingers down: screenshot");
    return send ? SH_SEND : SH_SHOT;
}

/* At the end of every turn of the host's loop. */
static void sh_tick(void) {
    if (sh_armed && sh_dev_steady_ms() - sh_armed_when >= SH_ARM_MS) sh_arm(0, 0); /* "Sure?" was not answered in time */
    if (sh_own_up()) sh_own_does(sh_own->tick(sh_dev_steady_ms()), sh_dev_wall_ms()), sh_own_show();
    if (sh_wipe_due && sh_dev_steady_ms() >= sh_wipe_due) sh_wipe_due = 0, sh_host_flash();
    if (sh_shot_due && sh_dev_steady_ms() >= sh_shot_due) sh_shot_now();
    if (sh_note && sh_dev_steady_ms() >= sh_note_until) {
        sh_note = 0, sh_status_now(&sh_drawn);
        if (sh_bar_shown()) sh_bar_redraw();
    }
    sh_bar_check();
}

/* How long the host may wait for input: until the next thing sh_tick has to do; 1 s at most. */
static int sh_wait_ms(void) {
    double now = sh_dev_steady_ms(), ms = 1000;
    if (sh_next_bar - now < ms) ms = sh_next_bar - now;
    if (sh_armed && sh_armed_when + SH_ARM_MS - now < ms) ms = sh_armed_when + SH_ARM_MS - now;
    if (sh_own_up() && sh_own->next() - now < ms) ms = sh_own->next() - now;
    if (sh_shot_due && sh_shot_due - now < ms) ms = sh_shot_due - now;
    if (sh_wipe_due && sh_wipe_due - now < ms) ms = sh_wipe_due - now;
    if (sh_note && sh_note_until - now < ms) ms = sh_note_until - now;
    return ms < 1 ? 1 : (int)ceil(ms);
}

#endif /* SH_RULES_ONLY */
#endif /* SHELL_H */
