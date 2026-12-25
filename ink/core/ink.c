/* ink.c: the loop, and what a finger means. First his finger, then the apps, then what is due by the clock; then it waits. */
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "ink.h"

double ink_now(ink *k) { return k->h.now(k->h.me); }
void ink_log(ink *k, const char *what, const char *name, long number) { if (k->set.log) fprintf(k->set.log, "%.0f %s %s %ld\n", ink_now(k), name, what, number); }

static void shot(ink *k) { paper p = ink_paper(k, k->screen); k->h.shot(k->h.me, &p); }
static app *front(ink *k) { return k->front >= 0 ? &k->apps[k->front] : 0; }
static void nothing(int sig) { (void)sig; } /* an ended child only has to interrupt poll() */

static void sideways_path(const ink *k, char out[300]) { snprintf(out, 300, "%s/.sideways", k->set.places); }
int ink_open(ink *k, const host *h, const settings *s) {
    memset(k, 0, sizeof *k);
    k->h = *h, k->set = *s, k->front = k->back_to = k->code = k->wants = -1;
    k->old_from = -1;
    for (int i = 0; i < APPS; i++) k->apps[i].sock = k->apps[i].memory = k->apps[i].before = -1;
    for (int i = 0; i < GUESTS; i++) k->guests[i].sock = -1;
    memset(k->screen, 255, sizeof k->screen);
    signal(SIGPIPE, SIG_IGN);
    struct sigaction a = {.sa_handler = nothing};
    sigaction(SIGCHLD, &a, 0);
    film_open(k), half_open(k), near_open(k);
    sight_open(k), share_open(k); /* first: the process it starts inherits what is open */
    power_open(k), ring_open(k);
    if ((k->door = wire_socket(s->socket, 1)) < 0) return -1;
    if (h->take(h->me, &k->out)) return -1;
    glass_open(&k->glass, &k->out, s->pulses);
    char path[300];
    sideways_path(k, path), ink_sideways(k, !access(path, F_OK));
    k->dark = s->dark, kit_use(k->dark ? KIT_DARK : KIT_DAY), glass_dark(&k->glass, k->dark);
    k->rules = touch_usual(), touch_open(&k->touch, &k->rules);
    typing_open(k, s->words), sonnet_open(k);
    k->active = ink_now(k), k->woke = -1e9;
    if (s->again) k->due = k->active + 500; /* the apps of before knock now; then Home, if none of them was in front */
    else apps_home(k);
    return 0;
}
/* It ends on purpose: the app he sees, and one he has just left, may still save; then all go. After a crash nobody says this, and they wait for the next Ink. */
static void goodbye(ink *k) {
    double most = ink_now(k) + BYE_MS;
    struct pollfd p[1 + GUESTS + APPS];
    if (k->front >= 0) apps_behind(k, k->front);
    k->front = k->wants = -1;
    while (apps_unsaved(k) && ink_now(k) < most) { int n = apps_wait(k, p, 1 + GUESTS + APPS); poll(p, (nfds_t)n, 20), apps_hear(k, p, n); }
    for (int i = 0; i < APPS; i++) if (k->apps[i].sock >= 0) apps_say(k, i, (wire){.what = WIRE_QUIT});
}
void ink_close(ink *k) {
    typing_close(k), goodbye(k), power_close(k), sonnet_close(k), sight_close(k), half_close(k), near_close(k), share_close(k);
    for (int i = 0; i < APPS; i++) if (k->apps[i].sock >= 0) close(k->apps[i].sock), close(k->apps[i].memory);
    for (int i = 0; i < GUESTS; i++) if (k->guests[i].sock >= 0) close(k->guests[i].sock);
    close(k->door), unlink(k->set.socket);
    k->h.let_go(k->h.me);
}

/* ---- what waits to be shown, and the paper ---- */

static void again(ink *k) { if (!k->due) k->due = ink_now(k) + SHOW_MS; } /* the whole screen, as soon as it is complete */

/* The night comes from the top down, in strips that are flashed one after the other: clean at once, and no blink of the whole page. */
enum { STRIPS = 12, STRIP_MS = 45 };
static void night_falls(ink *k, double now) {
    if (k->night != 1 || k->falls >= STRIPS || k->due || now < k->falls_at) return;
    view_strip(k, k->falls, STRIPS), k->falls++, k->falls_at = now + STRIP_MS, k->fell = 1;
}
static void present(ink *k, double now) {
    app *a = front(k);
    int from, to, whole = a && a->page >= 0 && !a->fresh && (!a->paper.window.h || (apps_scrolls(a) && roll_ready(&a->paper))); /* a paper that does not fit the page: he has turned it, and the page for it comes */
    if (!k->due && k->went && !k->cards && whole && (!apps_scrolls(a) || a->paper.seen)) { /* it was slower than he should wait, and is there now */
        ink_log(k, "is whole after ms:", a->name, (long)(now - k->went));
        a->whole = 1, k->went = 0;
    }
    if (!k->due || (!k->cards && !whole && now < k->due)) return;
    if (!a && !k->cards) { k->due = 0, apps_home(k); return; }
    if (a) roll_step(&a->paper, now, &from, &to), a->whole |= whole;
    zoom_off(k), k->due = 0, k->press.at = (box){0, 0, 0, 0}, k->press.id = 0, k->press.until = 0, k->finger.asks = 0, k->came = now;
    double went = a && !k->cards ? k->went : 0, ready = ink_now(k);
    if (k->night == 1 && whole && k->power.saver != POWER_ULTRA) k->falls = 0, k->falls_at = now, night_falls(k, now);
    else view_show(k, WHOLE, VIEW_COMES);
    if (!went) return;
    ink_log(k, whole ? "is ready after ms:" : "is not ready after ms:", a->name, (long)(ready - went)); /* the app's part, and then ours and glass/'s */
    ink_log(k, "is with the display after ms:", a->name, (long)(ink_now(k) - went));
    if (whole) k->went = 0;
}
static void rolls(ink *k, double now) {
    app *a = front(k);
    if (!a || a->state != OPEN || !apps_scrolls(a)) return;
    roll *r = &a->paper;
    /* The display still has the picture of before in work, and the last step waits: the next one goes in its place at that moment, with where the finger is then. Else
     * two go out close together, then a gap, and so on through the whole stroke, for a picture takes nearly as long as a step. */
    if (r->seen) r->next = fmax(r->next, glass_waits(&k->glass, r->window));
    /* And never while the dots of the last step still move. Those that turned black then have to end first, and go white only a whole step later: he would see the
     * old lines and the new ones, both dark. The display reads a picture READS_MS after it was asked to. */
    if (r->seen) r->next = fmax(r->next, view_stands(k, r->window) - READS_MS);
    int from, to, id, step = k->due || k->cards || k->zoom.is ? ROLL_STILL : roll_step(r, now, &from, &to), top = r->window.y;
    /* While he moves it, and until it has been still for a moment, all goes in the fast mode, also the last step and the rows that come late: a clean refresh would
     * hold up his next swipe. The display finishes it by itself. */
    const int how = r->hand || now - k->glass.moved < GLASS_REST_A2 ? VIEW_MOVES : VIEW_RESTS;
    if (step == ROLL_MOVED) view_show(k, r->window, how);
    if (step == ROLL_ROWS) {
        box b = {0, top + from - r->top, r->window.w, to - from};
        b = ink_answered(k, b);
        view_show(k, b, how);
    }
    if ((id = roll_ask(r, &from, &to))) apps_ask(k, k->front, (wire){.what = WIRE_WANT, .id = id, .at = {0, from, r->window.w, to - from}});
    if (!roll_rests(r)) {
        const int end = roll_end(r);
        if (a->can & WIRE_FAR && r->seen && end != a->goal && (step == ROLL_MOVED || r->run.on)) a->goal = end, apps_say(k, k->front, (wire){.what = WIRE_MOVED, .kind = 1, .at = r->window, .value = r->top, .more = end});
        return;
    }
    r->hand = 0;
    apps_moved(k, k->front);
}

/* ---- a press, a sheet ---- */

box ink_answered(ink *k, box b) {
    if (box_empty(k->press.at) || !k->press.until) return b; /* he still presses: it stays dark */
    b = box_join(b, k->press.at), k->press.at = (box){0, 0, 0, 0}, k->press.until = 0, k->press.id = 0;
    return b;
}
/* The app has said what lies under his finger: that turns dark. */
void ink_pressed(ink *k, const app *a, const wire *m) {
    box b = m->at;
    if (a != front(k) || m->id != k->press.id || !k->press.id || k->due || k->sheet || k->cards) return;
    if (m->value) b.y += a->paper.window.y - a->paper.top, b = box_cut(b, a->paper.window);
    k->press.at = k->press.last = box_cut(b, WHOLE), k->press.since = ink_now(k);
    view_show(k, k->press.at, VIEW_PRESS);
}
static void press_off(ink *k) {
    box b = k->press.at;
    k->press.id = 0, k->press.until = 0, k->press.at = (box){0, 0, 0, 0};
    if (!k->due) view_show(k, b, VIEW_RESTS);
}
/* The finger has gone: after a tap the thing stays dark for a moment, so that he sees it. A new page takes it away anyway. */
static void press_ends(ink *k, double now, int tapped) {
    if (!tapped) { press_off(k); return; }
    k->press.until = fmax(now, (box_empty(k->press.at) ? now : k->press.since) + LOOK_PRESS_MS);
}

static void sheet_away(ink *k) {
    if (!k->sheet) return;
    if (k->sheet->closed) k->sheet->closed(k->sheet->me);
    k->sheet = 0, again(k);
}
/* The look of everything. The app he sees paints itself anew now, the others when he comes to them. */
void ink_dark(ink *k, int on) {
    k->dark = on, kit_use(on ? KIT_DARK : KIT_DAY), glass_dark(&k->glass, on);
    if (k->set.darken) k->set.darken(k->h.me, on);
    if (k->front >= 0 && k->apps[k->front].state == OPEN) k->apps[k->front].fresh = 1, apps_show(k, k->front);
    k->due = ink_now(k) + FIRST_MS;
}
static void sleep_begins(ink *k, double now);
static int there(const char *path, int on) { /* a file that says only that it is there */
    if (!on) return !unlink(path) || errno == ENOENT;
    int fd = open(path, O_WRONLY | O_CREAT | O_CLOEXEC, 0644);
    if (fd >= 0) close(fd);
    return fd >= 0;
}
void ink_sideways(ink *k, int on) {
    char path[300];
    sideways_path(k, path), k->sideways = on;
    if (!there(path, on)) ink_log(k, "the switch cannot be kept", "rotate", errno);
    if (k->set.old_turned) there(k->set.old_turned, on);
}
/* Rotate: one switch for all apps, and it outlives Ink. The app in front hears of it with SHOW and paints itself anew; until then he sees the page as it was. The others
 * hear of it when he comes to them. What cannot turn (Home) stays upright, and the switch stays as he set it. */
int ink_rotates(ink *k) { /* does the page he sees turn? */
    app *a = front(k);
    ink_sideways(k, !k->sideways);
    if (!a || a->state != OPEN || a->turned == apps_lies(k, a)) return 0;
    a->fresh = 1, apps_show(k, k->front), k->due = ink_now(k) + FIRST_MS;
    return 1;
}
static void sheet_says(ink *k, int what, box changed) {
    if (what == SHEET_STAYS || what == SHEET_MOVES) {
        if (k->sheet && k->sheet->at) k->sheet_at = box_cut(k->sheet->at(k->sheet->me), (box){0, 0, WIRE_W, wire_page(k->turned).h});
        changed = box_cut(changed, k->sheet_at), changed.x += view_aside(k);
        if (!k->due) view_show(k, changed, what == SHEET_MOVES ? VIEW_MOVES : VIEW_RESTS);
        return;
    }
    if (what == SHEET_DARK) { ink_dark(k, !k->dark); return; }
    if (what == SHEET_TURN) { if (ink_rotates(k)) sheet_away(k); else if (!k->due) view_show(k, k->sheet_at, VIEW_RESTS); return; } /* on a page that cannot turn he sees the switch change */
    if (what == SHEET_SHOT) { sheet_away(k), k->shot_waits = 1; return; } /* the page without the sheet */
    sheet_away(k);
    if (what == SHEET_NETWORKS) apps_open(k, "wifi");
    if (what == SHEET_NORMAL) power_set(k, WIRE_SAVER, POWER_NORMAL), apps_open(k, k->barred);
    if (what == SHEET_CLEAN) glass_flash(&k->glass);
    if (what == SHEET_SLEEP) sleep_begins(k, ink_now(k));
    if (what >= SHEET_STOCK) k->code = what;
}
static void sheet_comes(ink *k, sheet *s, double now) {
    ink_finger_ends(k);
    sheet_away(k);
    if (k->cards) k->cards = 0, again(k);
    if (k->zoom.is) zoom_off(k), again(k);
    k->sheet_at = box_cut(s->open(s->me, now, k->old ? KIT_NOT : k->sideways ? KIT_ON : KIT_FREE), (box){0, 0, WIRE_W, wire_page(k->turned).h});
    if (box_empty(k->sheet_at)) return;
    k->sheet = s;
    if (front(k)) roll_landed(&front(k)->paper, now); /* what lies under it stands still */
    if (!k->due) sheet_says(k, SHEET_STAYS, k->sheet_at), ink_log(k, "is with the display after ms:", "a sheet", (long)(ink_now(k) - now)); /* only its own place changes on the glass, and not as something that moves: finishing that afterwards flickers */
}
static int sheet_opens(ink *k, int what, double now) {
    for (int i = 0; i < SHEETS; i++) {
        sheet *s = &k->set.sheets[i];
        if (!s->open || s->opens != what) continue;
        if (k->sheet != s) sheet_comes(k, s, now);
        return 1;
    }
    return 0;
}
void ink_sheet(ink *k, sheet *s) { if (!k->night && !k->old) sheet_comes(k, s, ink_now(k)); }
void ink_sheet_typed(ink *k, const wire *m) { box b = {0, 0, 0, 0}; int says = k->sheet->typed(k->sheet->me, m, &b); sheet_says(k, says, b); }
static void asks_beside(ink *k, int what) { /* what he has tapped */
    const int x = k->finger.tapped_x - view_aside(k), y = k->finger.tapped_y;
    const box last = k->press.last, thing = box_has((box){last.x - 14, last.y - 14, last.w + 28, last.h + 28}, x, y) ? last : (box){x - 60, y - 40, 120, 80};
    k->question = ask_sheet(&k->ask, what, thing, wire_page(k->turned));
    sheet_comes(k, &k->question, ink_now(k));
}
void ink_bars(ink *k, const char *app) {
    if (k->night || k->old) return;
    snprintf(k->barred, sizeof k->barred, "%s", app), ink_log(k, "is off in ultra", app, 0), asks_beside(k, SHEET_NORMAL);
}
void ink_asks(ink *k, int system) {
    static const int code[] = {[WIRE_RESTART] = SHEET_RESTART, [WIRE_OFF] = SHEET_OFF, [WIRE_STOCK] = SHEET_STOCK, [WIRE_INKWELL] = SHEET_INKWELL};
    if (k->set.no_power || k->sheet || k->cards || k->night || k->old || system < WIRE_RESTART || system > WIRE_INKWELL) return;
    asks_beside(k, code[system]);
}

/* ---- the open apps ---- */

static void cards_open(ink *k) {
    sheet_away(k);
    k->cards = 1, k->cards_page = 0, k->due = ink_now(k);
}
static int card_at(const ink *k, int x, int y) {
    int on = look_cards_on(k->turned), first = k->cards_page * on;
    for (int c = 0; c < on && first + c < k->many; c++) if (box_has(view_card(k, c), x, y)) return k->order[first + c];
    return -1;
}
static void cards_touch(ink *k, const gesture *g) {
    int dx = g->x - g->x0, dy = g->y - g->y0, i = card_at(k, g->x0, g->y0), on = look_cards_on(k->turned), pages = (k->many + on - 1) / on;
    if (g->what == TAP) { if (i >= 0) apps_go(k, i, 1); else if (k->front >= 0) k->cards = 0, k->due = ink_now(k); }
    else if (g->what == DRAG_END && -dy >= 120 && -dy > abs(dx) && i >= 0) {
        if (k->front == i) apps_home(k), k->cards = 1; /* the app he came from: Home is behind the cards now */
        apps_quit(k, i, 0), k->due = ink_now(k);
    } else if (g->what == DRAG_END && abs(dx) >= 150 && abs(dx) > abs(dy)) {
        int page = k->cards_page + (dx < 0 ? 1 : -1);
        if (page >= 0 && page < pages) k->cards_page = page, k->due = ink_now(k);
    } else if (g->what == BACK) k->cards = 0, k->due = ink_now(k);
}
/* Along the bottom edge: 1 = the app used before this one, -1 = back again. The order stays as it is until he does something in the app. */
static void neighbour(ink *k, int way) {
    int at = -1;
    for (int j = 0; j < k->many; j++) if (k->order[j] == k->front) at = j;
    at = at < 0 && way < 0 ? -1 : at + way;
    if (at >= 0 && at < k->many) apps_go(k, k->order[at], 0);
}

/* ---- sleep ---- */

/* Home paints the picture for the night; when it is on the glass (or Home is too slow) the Kindle sleeps. */
static void sleep_begins(ink *k, double now) {
    if (k->night || k->old || now - k->woke < WOKE_MS) return;
    int was = k->front, home = -1;
    mouse_gone(k), ink_finger_ends(k);
    k->night = 1, k->night_at = now + WOKE_MS, k->falls = STRIPS, k->fell = 0;
    apps_home(k);
    home = k->front, k->back_to = was == home ? -1 : was;
    if (was == home && home >= 0 && k->apps[home].state == OPEN) k->apps[home].fresh = 1, apps_show(k, home);
    if (home >= 0 && k->apps[home].page >= 0) k->due = k->night_at;
}
static void sleeps(ink *k, double now) {
    gesture unused[8];
    night_falls(k, now);
    if (k->night == 1 && k->falls >= STRIPS && (!k->due || now >= k->night_at)) { k->night = 2, k->night_at = now + 2 * WOKE_MS; if (!k->fell) glass_flash(&k->glass); }
    if (k->night != 2 || ((apps_unsaved(k) || glass_next(&k->glass) < 1e17) && now < k->night_at)) return;
    ink_log(k, "sleeps", "", 0);
    sync(); /* nothing half-written may wait in memory: the battery may run out */
    power_sleeps(k);
    k->h.sleep(k->h.me);
    power_woke(k);
    now = ink_now(k);
    ink_log(k, "is awake", "", 0);
    k->warm_at = k->night = 0, k->woke = k->active = now;
    touch_drop(&k->touch, 1, now, unused), k->finger.rolls = 0;
    int to = k->back_to;
    k->back_to = -1;
    if (to >= 0 && k->apps[to].state != FREE) apps_go(k, to, 1);
    else if (k->front >= 0) k->apps[k->front].fresh = 1, apps_show(k, k->front), again(k);
    glass_flash(&k->glass); /* what comes up now comes after the dark */
}

/* ---- fingers ---- */

/* Ultra: the page is at once where it would have rolled to. The same way, in one picture instead of six. */
static void leaps(ink *k, roll *r) { if (k->power.saver == POWER_ULTRA && r->run.on) roll_to(r, (int)r->run.end); }
enum { STEPS = 150 }; /* half of what the line to an app holds */
static void tell(ink *k, int kind, const gesture *g) { /* id: only PRESSED needs it, so it is that of the last DOWN */
    app *a = front(k);
    if (!a || a->state != OPEN) return;
    if (kind == WIRE_DRAG || kind == WIRE_PINCH) { /* it is busy, and has not read them: the line stays free for the end of the stroke. Each step names the whole way, so the next one it gets is right again */
        if (a->steps == STEPS) return;
        if (++a->steps == STEPS / 2) apps_ask(k, k->front, (wire){.what = WIRE_PING}); /* one that reads them all, and has nothing to say, answers this */
    }
    const roll *r = &a->paper;
    int row = g->y0 - r->window.y + r->top;
    if (!apps_scrolls(a) || g->y0 < r->window.y || g->y0 >= r->window.y + r->window.h || row >= r->rows || box_has(a->cover, g->x0, g->y0)) row = -1;
    apps_say(k, k->front, (wire){.what = WIRE_TOUCH, .id = k->press.id, .kind = kind, .at = {g->x, g->y, g->x - g->x0, g->y - g->y0}, .value = row, .more = (int)(g->scale * 1000)});
    if (kind != WIRE_DRAG && kind != WIRE_PINCH && kind != WIRE_DOWN) apps_ask(k, k->front, (wire){.what = WIRE_PING}); /* so an app that hangs is noticed */
}
/* A tap that cannot be meant for what is on the glass now. */
static int too_early(const ink *k) {
    double after = k->finger.landed - k->came;
    if (k->finger.swiped) return k->due > 0; /* he swiped to this page: then his next tap is meant for it, however quick he is. An impatient repeat is a tap after a tap */
    int same = abs(k->finger.x - k->finger.tapped_x) <= REPEAT_DOTS && abs(k->finger.y - k->finger.tapped_y) <= REPEAT_DOTS;
    return k->due || after < (same ? REPEAT_MS : GUARD_MS);
}
/* What a tap does to the keyboard (CAN WIRE_KEYS_TAP): -1 nothing, it is the app's own tap; 1 open it; 0 close it. Never when it lands on a thing (the app answered PRESSED),
 * beside a sheet, or less than 24 dots above the keys (a missed key). */
static int keys_wish(const ink *k, const app *a, const gesture *g) {
    if (!(a->can & WIRE_KEYS_TAP) || k->sheet || k->cards || !box_empty(k->press.at)) return -1;
    if (!a->typed.kind) return a->keys_opens && g->y0 >= wire_page(a->turned).h - WIRE_KEYS_ZONE ? 1 : -1;
    return g->y0 < wire_keys_top(a->turned) - WIRE_KEYS_NEAR && box_has(a->keys_free, g->x0, g->y0) ? 0 : -1;
}
static int stands_free(const app *a) { return apps_scrolls(a) && box_empty(a->cover); } /* its paper may move: nothing lies over it */
int ink_rolls(const app *a, int x, int y) { return stands_free(a) && a->paper.rows > a->paper.window.h && box_has(a->paper.window, x, y); }
/* A finger that lands at a side may begin a swipe that is Ink's: Back, Home, the panel. What lies there turns dark only when it has stayed for a moment, or was a tap. */
enum { SIDE = 120, SIDE_WAITS = 90 };
static int near_side(const ink *k, const gesture *g) {
    box all = wire_page(k->turned);
    return g->x < SIDE || g->x >= all.w - SIDE || g->y < SIDE / 2 || g->y >= all.h - SIDE / 2;
}
static void lands(ink *k) {
    if (!k->finger.asks) return;
    k->finger.asks = 0, k->press.id = ++k->presses, tell(k, WIRE_DOWN, &k->finger.down);
}
void ink_gesture(ink *k, const gesture *g) {
    static const uint8_t passed[] = {[DOUBLE] = WIRE_DOUBLE, [BACK] = WIRE_BACK, [FORWARD] = WIRE_FORWARD, [PINCH_BEGIN] = WIRE_PINCH_BEGIN, [PINCH] = WIRE_PINCH, [PINCH_END] = WIRE_PINCH_END, [CANCEL] = WIRE_CANCEL};
    double now = ink_now(k);
    app *a = front(k);
    roll *r = a ? &a->paper : 0;
    if (k->night) return;
    if (g->what == HOME || g->what == BACK || g->what == FORWARD || g->what == APP_BEFORE || g->what == APP_AFTER || g->what == SWITCHER) k->finger.swiped = 1, k->finger.asks = 0;
    switch (g->what) { /* what belongs to Ink wherever he is */
    case DOWN:
        k->finger.landed = g->ms, k->finger.x = g->x, k->finger.y = g->y, k->finger.rolls = k->finger.waits = k->finger.holds = 0;
        k->finger.stops = r && !k->sheet && !k->cards && roll_landed(r, now); /* a finger that stops the paper presses nothing */
        press_off(k);
        k->finger.asks = a && !k->sheet && !k->cards && !k->finger.stops && !too_early(k) ? 1 : 0, k->finger.down = *g;
        if (!near_side(k, g)) lands(k);
        return;
    case HOME: if (k->sheet) sheet_away(k); else apps_home(k); return;
    case SWITCHER: cards_open(k); return;
    case APP_BEFORE: neighbour(k, 1); return;
    case APP_AFTER: neighbour(k, -1); return;
    case CLEAN: glass_flash(&k->glass); return;
    case SHOT: shot(k); return;
    case PANEL: case GLANCE: if (sheet_opens(k, g->what, now)) return; break;
    default: break;
    }
    if (k->cards) { cards_touch(k, g); return; }
    if (k->sheet) {
        box changed = {0, 0, 0, 0};
        gesture there = *g; /* as the sheet counts */
        there.x -= view_aside(k), there.x0 -= view_aside(k);
        if (g->what == TAP) k->finger.tapped_x = g->x, k->finger.tapped_y = g->y; /* where a short word stands */
        if ((g->what == TAP && !box_has(k->sheet_at, there.x, there.y)) || g->what == BACK) sheet_away(k);
        else { int says = k->sheet->touch(k->sheet->me, &there, &changed); sheet_says(k, says, changed); }
        return;
    }
    if (!a) return;
    if (g->what == BACK && a->state == STARTING) { apps_leave(k, k->front); return; } /* it cannot hear him yet */
    switch (g->what) {
    case TAP:
        if (k->finger.stops || too_early(k)) return;
        lands(k), k->finger.swiped = 0;
        k->finger.tapped_x = g->x, k->finger.tapped_y = g->y;
        apps_settle(k, k->front);
        int wish = keys_wish(k, a, g);
        if (wish < 0) tell(k, WIRE_TAP, g);
        else apps_say(k, k->front, (wire){.what = WIRE_TOUCH, .kind = WIRE_KEYS_ASK, .value = wish, .at = {g->x, g->y, 0, 0}});
        press_ends(k, now, 1);
        return;
    case TOP: if (stands_free(a) && r->top) roll_to(r, 0); else tell(k, WIRE_TOP, g); return;
    case DRAG_BEGIN:
        lands(k), apps_settle(k, k->front);
        k->finger.rolls = !k->finger.holds && ink_rolls(a, g->x0, g->y0) && abs(g->y - g->y0) > abs(g->x - g->x0);
        press_ends(k, now, 0);
        k->finger.at_top = !r->top;
        k->finger.waits = !k->finger.rolls && !k->finger.holds && !box_empty(a->cover) && apps_scrolls(a) && box_has(r->window, g->x0, g->y0) && !box_has(a->cover, g->x0, g->y0) && abs(g->y - g->y0) > abs(g->x - g->x0);
        if (k->finger.rolls) roll_drag(r, g->y, 1);
        else tell(k, WIRE_DRAG_BEGIN, g);
        return;
    case DRAG:
        if (k->finger.waits && ink_rolls(a, g->x0, g->y0)) { /* from here on, without a jump */
            k->finger.waits = 0, k->finger.rolls = 1, k->finger.at_top = !r->top, tell(k, WIRE_CANCEL, g), roll_drag(r, g->y, 1);
            return;
        }
        if (k->finger.rolls) roll_drag(r, g->y, 0); else if (!mouse_waits(k, g)) tell(k, WIRE_DRAG, g); return;
    case DRAG_END: if (k->finger.rolls) { roll_drag(r, g->y, 0), roll_lift(r, now, -g->vy), leaps(k, r); if (k->finger.at_top && !r->at) tell(k, WIRE_PULL, g); } else tell(k, WIRE_DRAG_END, g); return;
    case HOLD: lands(k); if (!k->finger.stops && !too_early(k)) k->finger.holds = 1, apps_settle(k, k->front), tell(k, WIRE_HOLD, g); return;
    case CANCEL: press_ends(k, now, 0), zoom_finger(k, g); if (k->finger.rolls) roll_lift(r, now, 0); else tell(k, WIRE_CANCEL, g); return;
    case SEND: sight_begins(k, g->x, g->y); return;
    case PINCH_BEGIN: case PINCH: case PINCH_END: zoom_finger(k, g), tell(k, passed[g->what], g); return;
    default: if (g->what < (int)sizeof passed && passed[g->what]) tell(k, passed[g->what], g);
    }
}
void ink_finger_ends(ink *k) {
    gesture g[8];
    for (int i = 0, n = touch_drop(&k->touch, 0, ink_now(k), g); i < n; i++) ink_gesture(k, &g[i]);
}
/* What a finger can mean depends on what is on the glass. What is off here is left to the app. */
static void rules(ink *k) {
    const app *a = front(k);
    touch_rules r = touch_usual();
    int glance = 0;
    for (int i = 0; i < SHEETS; i++) glance |= k->set.sheets[i].open && k->set.sheets[i].opens == GLANCE;
    if (!glance) r.on &= ~TOUCH_ON(GLANCE);
    if (k->cards || k->sheet) r.drags = DRAG_UP_DOWN | DRAG_SIDEWAYS;
    else if (a) {
        memcpy(r.twice, a->twice, sizeof r.twice);
        if (a->paper.top > 0 && stands_free(a) && !(a->can & WIRE_EDGE)) r.on |= TOUCH_ON(TOP);
        if (a->more) r.on |= TOUCH_ON(FORWARD) | TOUCH_ON(PINCH), r.drags = apps_scrolls(a) ? DRAG_UP_DOWN | DRAG_SIDEWAYS : DRAG_FREE;
        if (a->can & WIRE_PEN) r.dead = PEN_DEAD, r.together = PEN_TOGETHER, r.on &= ~TOUCH_ON(PINCH); /* without PINCH a finger that lands later does not join the one that draws */
    }
    r.keys = typing_box(k), r.side = k->turned;
    if (r.side != k->rules.side) ink_finger_ends(k), k->finger.rolls = 0; /* a finger that is down still means the page as it lay before */
    if (r.side != k->rules.side || r.on != k->rules.on || r.drags != k->rules.drags || r.dead != k->rules.dead || r.together != k->rules.together || memcmp(&r.keys, &k->rules.keys, sizeof r.keys)
        || memcmp(r.twice, k->rules.twice, sizeof r.twice)) k->rules = r, touch_set(&k->touch, &r);
}
void ink_finger(ink *k, const touch_raw *r, double now) {
    gesture g[8];
    touch_raw raw[8];
    rules(k);
    int n = r ? touch_feed(&k->touch, *r, g) : touch_time(&k->touch, now, g), keys = touch_keys(&k->touch, raw);
    if (!k->old) typing_finger(k, raw, keys);
    for (int i = 0; i < n && !k->old; i++) ink_gesture(k, &g[i]);
}
static void fingers(ink *k) {
    event e;
    while (k->code < 0 && k->h.next(k->h.me, &e)) {
        double now = ink_now(k);
        k->active = now, power_touched(k, now);
        if (e.what == EVENT_OVER) k->code = 0;
        else if (e.what == EVENT_FINGER) {
            if (e.finger.down) mouse_yields(k), glass_hold(&k->glass, WHOLE); /* nothing is cleaned up on the glass while he is at it: that would keep his next move waiting */
            ink_finger(k, &e.finger, 0);
        } else if (e.what == EVENT_LOST) {
            gesture g[8];
            touch_raw raw[8];
            mouse_yields(k);
            int n = touch_drop(&k->touch, 1, now, g), keys = touch_keys(&k->touch, raw);
            if (!k->old) typing_finger(k, raw, keys);
            for (int i = 0; i < n && !k->old; i++) ink_gesture(k, &g[i]);
        } else if (k->old) continue; /* the old app reads the power button, too */
        else if (e.what == EVENT_POWER) sleep_begins(k, now);
        else if (e.what == EVENT_TEXT && k->front >= 0) { wire m = {.what = WIRE_TYPED}; memcpy(m.text, e.text, sizeof e.text); if (k->sheet && k->sheet->typed) ink_sheet_typed(k, &m); else apps_say(k, k->front, m); }
    }
    ink_finger(k, 0, mouse_clock(k, ink_now(k))); /* only now: a lift that waits unread would become a hold */
    if (!k->old) typing_time(k);
}

/* ---- the loop ---- */

static double soonest(ink *k) {
    double t = fmin(fmin(apps_next(k), fmin(sight_next(k), share_next(k))), fmin(ring_next(k), power_next(k)));
    app *a = front(k);
    if (k->old) return fmin(t, ink_now(k) + 1000); /* its end interrupts poll(), except in the moment before poll() begins */
    if (k->due) t = fmin(t, k->due);
    if (k->press.until) t = fmin(t, k->press.until);
    if (k->finger.asks) t = fmin(t, k->finger.landed + SIDE_WAITS);
    if (k->sheet && k->sheet->next) t = fmin(t, k->sheet->next(k->sheet->me));
    if (a && !k->due && !k->cards) t = fmin(t, fmin(roll_next(&a->paper), zoom_next(k)));
    if (k->night) t = fmin(t, k->night == 1 && !k->due && k->falls < STRIPS ? k->falls_at : k->night_at);
    t = fmin(fmin(t, typing_next(k)), film_next(k, ink_now(k)));
    t = fmin(fmin(t, mouse_next(k)), mouse_holds(k) ? 1e18 : touch_next(&k->touch));
    return fmin(fmin(t, k->active + power_idle(k)), glass_next(&k->glass));
}
int ink_turn(ink *k) {
    struct pollfd p[8 + 4 + 1 + 1 + GUESTS + APPS];
    int mine = k->h.wait(k->h.me, p, 8);
    mine += share_fds(k, p + mine), mine += near_fds(k, p + mine);
    int all = mine + apps_wait(k, p + mine, 1 + GUESTS + APPS);
    double left = soonest(k) - ink_now(k);
    if (poll(p, (nfds_t)all, left > 1e8 ? -1 : left > 0 ? (int)left + 1 : 0) < 0) for (int i = 0; i < all; i++) p[i].revents = 0;
    k->turns++;
    if (ink_now(k) >= k->warm_at) k->warm_at = ink_now(k) + 60000, glass_warm(&k->glass, k->h.degrees(k->h.me)); /* once a minute, but nothing wakes up for it */
    fingers(k);
    if (!k->old) rolls(k, ink_now(k)); /* before the apps have their say: his finger comes first */
    apps_hear(k, p + mine, all - mine);
    apps_reap(k);
    double now = ink_now(k);
    apps_look(k, now), sight_turn(k, now), share_turn(k, now), near_turn(k), ring_turn(k, now), power_turn(k, now);
    if (k->old || k->code >= 0) return k->code;
    if (k->sheet && k->sheet->turn && now >= k->sheet->next(k->sheet->me)) { box b = {0, 0, 0, 0}; int says = k->sheet->turn(k->sheet->me, now, &b); sheet_says(k, says, b); }
    if (k->finger.asks && now >= k->finger.landed + SIDE_WAITS) lands(k);
    if (k->press.until && now >= k->press.until) press_off(k);
    typing_turn(k), rolls(k, now), zoom_turn(k, now), present(k, now), mouse_turn(k, now), film_turn(k, now), sleeps(k, now);
    if (k->shot_waits && !k->due) k->shot_waits = 0, shot(k);
    if (now - k->active > power_idle(k)) { if (k->h.awake(k->h.me)) k->active = now; else sleep_begins(k, now); }
    for (int i = 0; i < TOUCH_SLOTS; i++) if (k->touch.f[i].down) { glass_hold(&k->glass, WHOLE); break; } /* a finger that rests on the page says nothing, and will move again */
    glass_turn(&k->glass);
    return k->code;
}
