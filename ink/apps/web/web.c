/* web.c: what he does in Web, and the clock. */
#include "web.h"
#include "../../line/line.h"
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

double now_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }

/* ---- the computer ---- */

static const char NO_COMPUTER[] = "Your computer isn't connected.", WAITING[] = "Waiting for your computer ...", LOADS[] = "Loading ...";
void tell(web *w, int what, const char *fmt, ...) {
    char s[WIRE_TEXT];
    va_list ap;
    if (!w->there) return;
    va_start(ap, fmt), vsnprintf(s, sizeof s, fmt, ap), va_end(ap);
    ink_talk(w->a, LINE_PAGE, what, s);
}
static void waits_for_it(web *w) { if (!w->silent) w->silent = now_ms(), w->next_ask = w->silent + RETRY; }
int deed(web *w) {
    if (w->there) { waits_for_it(w), w->load.finger = now_ms(), w->load.answer = w->load.rows = 0; return 1; }
    note(w, NO_COMPUTER, NOTE);
    return 0;
}
static void go_to(web *w, const char *address) { if (deed(w)) snprintf(w->goes, sizeof w->goes, "%s", address), tell(w, SAY_GO, "%s", address); }
static int other_shape(const web *w) { const box all = page_glass(w); return (w->a->dark != 0) != w->shape.dark || w->size != w->shape.size || all.w != w->shape.w || all.h != w->shape.h; }
static const char COMES[] = "Loading ...";
void loads(web *w, int share) {
    const int other = (share < 100) != (w->loading < 100);
    if (share == w->loading) return;
    w->loading = share, ink_change(w->a, loading_box(w));
    if (other) page_lay(w, 0);                      /* the line needs its place, or gives it back */
    if (other && share < 100 && w->alone) note(w, COMES, NOTE); /* the browser on the Kindle needs 3 to 20 s */
    if (share == 100 && !strcmp(w->note, COMES)) note(w, "", 0);
}
/* A page in another shape is laid out anew there. Until it is here, he sees the one of before. */
void here(web *w) {
    char s[WIRE_TEXT];
    const box all = page_glass(w);                  /* a film in full screen changes nothing of the page */
    const int dark = w->a->dark != 0;
    loads(w, 100);                                  /* who hears this says what is on its way */
    if (dark != w->shape.dark) w->inside_out ^= 1;
    if (other_shape(w) || w->shows == OFFLINE) w->s.edition = w->s.coming = 0;
    w->shape.dark = dark, w->shape.size = w->size, w->shape.w = all.w, w->shape.h = all.h;
    snprintf(s, sizeof s, "1 %d %d %d %d %u %d", dark, w->size, all.w, all.h, w->s.edition, w->y), ink_talk(w->a, LINE_PAGE, SAY_HERE, s);
    if (w->goes[0]) ink_talk(w->a, LINE_PAGE, SAY_GO, w->goes);
    waits_for_it(w), w->next_ask = now_ms() + RETRY, w->told.edition = 0, w->want.at = 0;
}
static const char *waits_for(const web *w) { return w->alone ? LOADS : WAITING; }
void line_new(web *w) { fingers_new(w); if (w->there && !strcmp(w->note, NO_COMPUTER)) note(w, "", 0); if (w->bar) ink_change(w->a, (box){0, 0, WIRE_H, BAR_H}); }
static void nobody(web *w) { if (!w->there && (w->shows != PAGE || !w->have)) offline(w); } /* and there is nothing here that he could read on */
static void gone(web *w) { /* what he reads stays, as far as its rows are here */
    if (w->there) w->there = 0, line_new(w);
    loads(w, 100);
    if (w->sends) sends(w, 0);
    w->silent = w->tap.edge = w->pinched = 0, w->next_ask = now_ms() + RETRY;
    if (w->sel.is == SEL_HOLDS) sel_off(w);
    if (w->keys == KEYS_FIELD) keys_away(w);
    if (w->goes[0]) note(w, NO_COMPUTER, NOTE); /* he goes there when it is back */
    if (w->a->visible && w->keys != KEYS_ADDRESS) nobody(w);
}
void line_says(web *w, int type) { /* from Ink: 0 nobody is there, 1 somebody is (what was said last may be lost), 2 our half has just come */
    if (w->alone) field_gone(w);
    w->alone = 0;                                   /* if it is, it says so when it hears us */
    if (w->near != (type != 0)) w->near = type != 0, white_off(w);
    w->film.wished = -1e9;                          /* what we said last may never have arrived: what the computer says from now on is so */
    if (!type) gone(w); else if (w->a->visible && type <= 2) here(w);
}

/* ---- what lies over the page ---- */

void over_new(web *w) {
    box b = {0, 0, 0, 0}, all = ink_all(w->a);
    if (w->sel.is == SEL_MENU) b = menu_covers(w);
    if (w->note[0]) b = box_join(b, note_box(w));
    b = box_cut(b, all);
    if (w->laid.h) ink_over(w->a, b);
    else ink_over(w->a, box_empty(box_cut(b, film_picture(w))) ? film_covers(w) : b), ink_change(w->a, w->over), ink_change(w->a, b); /* there it need not be told what lies over the page, only what lies over a film: one thing */
    w->over = b;
}
void note(web *w, const char *text, int ms) { snprintf(w->note, sizeof w->note, "%s", text), w->note_until = text[0] ? now_ms() + ms : 0, over_new(w); }
static void note_off(web *w) { if (w->note[0]) note(w, "", 0); }

/* ---- white, where rows of the page should be ---- */

void white_off(web *w) { const box b = white_box(w); w->white.why[0] = 0, w->white.since = 0, page_change(w, (spot){0, b}); }
int white_says(web *w, const char *why) {
    box hole;
    if (!w->a->visible || !page_hole(w, &hole) || strlen(why) >= sizeof w->white.why) return 0;
    white_off(w), w->white.since = now_ms(), w->white.row = w->y + hole.y + hole.h / 2, snprintf(w->white.why, sizeof w->white.why, "%s", why), page_change(w, (spot){0, white_box(w)});
    return 1;
}
/* From when on is he told? Whatever the reason is, but not while his finger is there or the page moves. 0: not now. */
static double white_due(const web *w) { return !w->white.since || w->white.why[0] || w->moving || w->tap.on ? 0 : fmax(w->white.since, fmax(w->white.touched, w->moved_at)) + WHY; }
/* He wants something, the computer was asked twice, and says nothing. */
static double mute_due(const web *w) { return !w->silent || w->note[0] || w->white.why[0] ? 0 : fmax(w->silent + RETRY, w->white.touched) + WHY; }
static void white_new(web *w) {
    box hole = {0, 0, 0, 0}, b = white_box(w);
    const int is = w->a->visible && page_hole(w, &hole);
    int from, to;
    if (b.h) { /* they go when rows have come there, and when he sees another piece of white */
        const int free = page_missing(w, b.y, b.y + b.h, 1, &from, &to) && from <= b.y && to >= b.y + b.h, y = b.y - w->y;
        if (!is || !free || (!w->moving && (y < hole.y || y + b.h > hole.y + hole.h))) white_off(w);
    }
    if (!is) w->white.since = 0; else if (!w->white.since) w->white.since = now_ms();
}

/* ---- words, and a link he holds ---- */

void sel_off(web *w) {
    for (int i = 0; i < w->sel.n; i++) page_change(w, w->sel.box[i]);
    const int was = w->sel.is;
    w->sel.is = SEL_NONE, w->sel.n = w->sel.goes = 0;
    if (was) tell(w, SAY_HOLD_OFF, "%s", "");
    if (was == SEL_MENU) over_new(w);
}
static void finger_says(web *w, int what, spot at) { tell(w, what, "%u %d %d %d", w->s.edition, at.b.x, at.b.y, at.where); }
/* Where his finger is now. The computer answers only when the marks change; what it says to WORDS comes after all of them, so then the menu may open. */
static void sel_goes(web *w) {
    if (w->sel.goes) finger_says(w, SAY_HOLD_TO, spot_at(w, w->sel.x, w->sel.y)), w->sel.goes = 0, w->sel.told = now_ms();
}
static void sel_lifts(web *w) { sel_goes(w), w->sel.lifted = 1, w->quoted = 0, tell(w, SAY_WORDS, "%s", ""); }
static void menu_make(web *w, box thing, const int *doing, int n) {
    static const char *const name[DOINGS] = {[DO_COPY] = "Copy", [DO_ASK] = "Ask", [DO_SHARE] = "Share", [DO_OPEN] = "Open", [DO_COPY_LINK] = "Copy address", [DO_PASTE] = "Paste"};
    for (int i = 0; i < n; i++) w->doing[i] = doing[i], w->tool[i] = name[doing[i]];
    w->menu = (kit_menu){.thing = thing, .tool = w->tool, .n = n, .line = 1}, w->sel.is = SEL_MENU, over_new(w);
}
void menu_open(web *w) {
    static const int words[] = {DO_COPY, DO_ASK, DO_SHARE}, a_link[] = {DO_OPEN, DO_COPY_LINK}, paste[] = {DO_PASTE};
    if (w->sel.is == SEL_NONE || !w->sel.lifted || !w->quoted) return;
    const box all = ink_all(w->a), shown = {0, w->bar ? BAR_H : 0, all.w, w->keys ? wire_keys_top(w->a->turned) : all.h};
    box thing = {0, 0, 0, 0};
    for (int i = 0; i < w->sel.n; i++) thing = box_join(thing, box_cut(glass_of(w, w->sel.box[i]), shown));
    if (box_empty(thing)) {
        if (w->keys == KEYS_FIELD && w->clip.n) menu_make(w, (box){w->sel.x - 2, w->sel.y - 30, 4, 60}, paste, 1); else sel_off(w);
        return;
    }
    int need = 3 * KIT.menu_row + 2 * KIT.menu_pad + KIT.menu_away + 24;
    if (thing.y < need && thing.y + thing.h + need > all.h) thing = glass_of(w, w->sel.box[w->sel.n - 1]); /* no room beside all of it: beside its last line */
    if (w->sel.link[0]) { menu_make(w, thing, a_link, 2); return; }
    if (w->quoted > 0) menu_make(w, thing, words, 3); else sel_off(w);
}
static void give(web *w, int what) {
    int k = clip_write(&w->out, w->work, w->work_room);
    if (k > w->work_room) return;
    if (what == DO_ASK) ink_ask(w->a, w->work, k);
    else if (what == DO_SHARE) ink_share(w->a, w->work, k, 0);
    else if (ink_copy(w->a, w->work, k)) note(w, "Copied", SHORT_NOTE);
}
static void act(web *w, int what) {
    if (what <= DO_SHARE) { sel_off(w), give(w, what); return; } /* with the words that have come */
    spot middle = w->sel.box[0];
    middle.b.x += middle.b.w / 2, middle.b.y += middle.b.h / 2, sel_off(w);
    if (what == DO_OPEN && deed(w)) finger_says(w, SAY_TAP, middle);
    if (what == DO_COPY_LINK && clip_set(&w->out, "Web", w->title, w->url, time(0), w->sel.link, (int)strlen(w->sel.link), "", 0, "", 0)) give(w, DO_COPY);
    if (what == DO_PASTE) field_paste(w);
}

/* ---- the keyboard, and an address ---- */

static void bar_new(web *w) { ink_change(w->a, (box){0, 0, WIRE_H, w->shows == FAVS ? KIT.header : BAR_H}); } /* with the title of the favourites, which goes and comes */
void fingers_new(web *w) { ink_can_turn(w->a, 1), ink_can_pinch(w->a, w->shows == PAGE && !w->keys && w->there && !w->film.full ? ink_all(w->a) : (box){0, 0, 0, 0}); }
void keys_tell(web *w) {
    char before[WIRE_TEXT] = "", after[WIRE_TEXT] = "";
    if (w->kind != INK_PASSWORD) text_near(w->keys == KEYS_ADDRESS ? &w->address : &w->line, before, after, 200);
    ink_keys(w->a, w->kind, before, after);
}
static void lies_anew(web *w) { fingers_new(w), page_lay(w, 0), over_new(w), page_reveal(w), echo_new(w), ink_change(w->a, ink_all(w->a)); }
void keys_open(web *w, int which) {
    film_full(w, 0), sel_off(w), w->keys = which;
    if (which == KEYS_ADDRESS) w->bar = 1, w->kind = INK_ADDRESS, text_set(&w->address, "", 0), w->typed[0] = 0;
    keys_tell(w), lies_anew(w);
}
void keys_away(web *w) {
    if (!w->keys) return;
    w->keys = KEYS_NONE, w->lift = w->paste_n = 0, ink_keys(w->a, INK_NO_KEYS, "", "");
    lies_anew(w);
}
static void keys_leave(web *w) { if (w->keys == KEYS_FIELD) tell(w, SAY_DO, "%d", TO_BLUR); keys_away(w), nobody(w); } /* he closed them: the field loses the cursor */
/* What he types there stays until he has done with it, whatever the page does, also when nobody can go there now. */
static void go(web *w) {
    char s[sizeof w->typed];
    int n = text_read(&w->address, 0, w->address.len, s, sizeof s), a = 0;
    while (n && s[n - 1] == ' ') s[--n] = 0;
    while (s[a] == ' ') a++;
    if (n - a >= WIRE_TEXT) { note(w, "That address is too long.", NOTE); return; }
    if (s[a] && !w->there) { note(w, NO_COMPUTER, NOTE); return; }
    keys_leave(w);
    if (s[a]) go_to(w, s + a);
}
static void address_typed(web *w, int what, int n, int dx, const char *s) {
    const double t = now_ms();
    if (what == TYPED_ENTER) { go(w); return; }
    if (what == TYPED_NONE || what == TYPED_TEXT) text_put(&w->address, t, s, (int)strlen(s));
    else if (what == TYPED_DELETE) text_back(&w->address, t, n > 0 ? n : 1);
    else if (what == TYPED_REPLACE) text_swap(&w->address, t, n, s, (int)strlen(s));
    else if (what == TYPED_MOVE) text_step(&w->address, dx, 0);
    else if (!strcmp(s, "Esc")) { keys_leave(w); return; }
    else if (!strcmp(s, "Cmd+v")) { char one[WIRE_TEXT]; int k = text_clean(one, sizeof one, w->clip.text, w->clip.n, 0); if (k > 0) text_put(&w->address, t, one, k); }
    else text_key(&w->address, t, s);
    text_read(&w->address, 0, w->address.len, w->typed, sizeof w->typed), keys_tell(w), bar_new(w);
}

/* ---- moving through pages ---- */

static void does(web *w, int what) { if (deed(w)) tell(w, SAY_DO, "%d", what); }
static void load_again(web *w) { if (w->shows == PAGE && w->url[0] && deed(w)) tell(w, SAY_DO, "%d", TO_AGAIN), note(w, "Loading again", SHORT_NOTE); }
static int go_back(web *w) { /* one thing at a time, the last one first. 0: Ink goes to the page before this app */
    if (w->sel.is) sel_off(w);
    else if (w->film.full) film_leaves(w);
    else if (w->keys) keys_leave(w);
    else if (w->shows == OFFLINE || w->shows == SAYS) return 0;
    else if (!w->there) offline(w);
    else does(w, TO_BACK); /* with nothing left to go back to the computer says LEAVE */
    return 1;
}
static void page_go(web *w, int y) {
    y = within(y, 0, page_last(w));
    if (y == w->y || w->shows != PAGE || w->waits || w->moving || w->film.full) return;
    w->y = y, page_lay(w, !w->laid.h), page_rests(w);
}
static int page_by(const web *w, int by) { return w->screens.step >= 1 && by ? screen_from(w, w->y, by < 0 ? -1 : 1) : w->y + by; } /* so many rows on, or a screen */
static void page_key(web *w, int what, int dy, const char *s) { /* no field has the cursor: the keys of his computer move the page */
    int all = page_window(w).h, by = dy * 120;
    if (what == TYPED_TEXT && !strcmp(s, " ")) by = all * 85 / 100;
    else if (what == TYPED_KEY) {
        if (!strcmp(s, "PageDown") || !strcmp(s, "PageUp")) by = (s[4] == 'D' ? 1 : -1) * all * 85 / 100;
        else if (!strcmp(s, "Home") || !strcmp(s, "Cmd+Up")) by = -w->y;
        else if (!strcmp(s, "End") || !strcmp(s, "Cmd+Down")) by = w->rows;
        else if (!strcmp(s, "Cmd+l")) keys_open(w, KEYS_ADDRESS);
        else if (!strcmp(s, "Cmd+r")) load_again(w);
        else if (!strcmp(s, "Esc") || !strcmp(s, "Cmd+Left")) { if (!go_back(w)) ink_leave(w->a); }
        else if (!strcmp(s, "Cmd+Right")) does(w, TO_FORWARD);
    }
    if (by) page_go(w, abs(by) < all / 2 || by == -w->y || by == w->rows ? w->y + by : page_by(w, by));
}

/* ---- fingers ---- */

static void tool(web *w, int hit) {
    switch (hit) {
    case HIT_FOLD: w->bar = !w->bar, lies_anew(w); break;
    case HIT_BACK: if (!go_back(w)) ink_leave(w->a); break;
    case HIT_FORWARD: does(w, TO_FORWARD); break;
    case HIT_ADDRESS: if (w->keys != KEYS_ADDRESS) keys_open(w, KEYS_ADDRESS); break;
    case HIT_RELOAD: load_again(w); break;
    case HIT_SAVE: does(w, TO_SAVE); break;
    case HIT_ZOOM: w->size = w->size == 200 ? 250 : 200, bar_new(w), here(w); break;
    case HIT_COMPUTER: does(w, TO_FOLDER); break;
    default: break;
    }
}
void page_tapped(web *w) { w->tap.on = w->tap.edge = 0; if (deed(w)) finger_says(w, SAY_TAP, w->tap.at); }
static void page_turned(web *w) { int way = w->tap.edge; w->tap.on = w->tap.edge = 0, page_go(w, page_by(w, way * (page_window(w).h - OVERLAP))); }
/* Near the upper or lower edge a tap is a page up or down, unless something lies there that he can press: that is known when PRESSED has come, or has not come for a moment. */
static void tapped_page(web *w, int x, int y) {
    const int all = ink_all(w->a).h, way = w->keys || w->tap.at.where ? 0 : y >= all - EDGE && w->y < page_last(w) ? 1 : y < page_window(w).y + EDGE && w->y > 0 ? -1 : 0;
    if (w->hand.caught || w->waits) { w->hand.caught = 0; return; }
    if (!w->tap.on) w->tap.at = spot_at(w, x, y), w->tap.is = 0, w->tap.landed = now_ms();
    if (!way || w->tap.is) { if (w->keys && !w->there) keys_away(w); page_tapped(w); return; }
    w->tap.edge = way;
    if (!w->there || now_ms() >= w->tap.landed + PRESSED) page_turned(w);
}
static void tapped(web *w, int x, int y, int row) {
    box dark;
    int which, hit = web_hit(w, x, y, row, &dark, &which);
    const char *url;
    if (w->sel.is) { if (hit == HIT_MENU) act(w, w->doing[which]); else sel_off(w); return; }
    if (w->keys == KEYS_ADDRESS && hit == HIT_ADDRESS) { kit_field f = address_field(w); int at = kit_field_hit(&f, x, y); if (at >= 0) text_place(&w->address, at), keys_tell(w), bar_new(w); return; }
    if (w->keys == KEYS_ADDRESS) { keys_leave(w); if (hit != HIT_FOLD) return; }
    switch (hit) {
    case HIT_PAGE: tapped_page(w, x, y); break;
    case HIT_FILM: film_tapped(w, x, y); break;
    case HIT_FAV: if ((url = favs_at(ink_all(w->a).w, x, y, &dark))) go_to(w, url); break;
    case HIT_TRY: here(w); break;
    case HIT_ROW: shelf_open(w, which); break;
    case HIT_LEAVE: if (!go_back(w)) ink_leave(w->a); break;
    default: tool(w, hit);
    }
}
static void held(web *w, int x, int y, int row) {
    box dark;
    int which, hit = web_hit(w, x, y, row, &dark, &which);
    if (w->sel.is || w->keys == KEYS_ADDRESS || w->waits || !w->there) return;
    if (hit == HIT_FILM) film_held(w, x, y);
    if (hit != HIT_PAGE || w->film.full) return;
    sel_off(w), w->sel.is = SEL_HOLDS, w->sel.x = x, w->sel.y = y, w->sel.lifted = 0, w->sel.link[0] = 0, w->sel.told = now_ms(), finger_says(w, SAY_HOLD, spot_at(w, x, y));
}
static void other(web *w, const wire *m) {
    const int ends = m->kind == WIRE_DRAG_END || m->kind == WIRE_CANCEL, drags = m->kind >= WIRE_DRAG_BEGIN && m->kind <= WIRE_DRAG_END;
    box dark;
    int which;
    if (w->sel.is == SEL_HOLDS && m->kind >= WIRE_DRAG_BEGIN) {
        if (m->kind != WIRE_CANCEL && (m->at.x != w->sel.x || m->at.y != w->sel.y)) w->sel.x = m->at.x, w->sel.y = m->at.y, w->sel.goes = 1;
        if (now_ms() >= w->sel.told + SEL_STEP) sel_goes(w);
        if (ends) sel_lifts(w);
    } else if (m->kind == WIRE_FORWARD) does(w, TO_FORWARD);
    else if (m->kind == WIRE_DOUBLE && !w->sel.is && web_hit(w, m->at.x, m->at.y, m->value, &dark, &which) == HIT_FILM) film_twice(w, m->at.x);
    else if (m->kind == WIRE_DOUBLE) tapped(w, m->at.x, m->at.y, m->value); /* two quick ones are two */
    else if (drags || m->kind == WIRE_CANCEL) { if (!film_drag(w, m)) hand_drag(w, m); }
    else if (m->kind == WIRE_PINCH_END) hand_pinch(w, m);
    else if (m->kind == WIRE_PULL && m->at.h * 2 >= WIRE_H) load_again(w);
}

/* ---- the clock ---- */

static void alarm_set(web *w) {
    white_new(w);
    const double now = now_ms(), due[] = {w->note_until, white_due(w), mute_due(w), w->waits, w->comes, hand_next(w), w->tap.edge ? w->tap.landed + PRESSED : 0, w->sel.goes ? w->sel.told + SEL_STEP : 0, w->want.at && !w->moving && !w->waits ? w->want.at + AGAIN : 0, w->a->visible ? w->next_ask : 0, film_next(w), w->sends ? w->sends_until : 0};
    double t = 0;
    for (size_t i = 0; i < sizeof due / sizeof *due; i++) if (due[i] && (!t || due[i] < t)) t = due[i];
    ink_timer(w->a, !t ? -1 : t > now ? (int)(t - now) + 1 : 0);
}
static void clock_turn(web *w) {
    const double now = now_ms();
    if (w->note_until && now >= w->note_until) note_off(w);
    if (white_due(w) && now >= white_due(w)) white_says(w, !w->near ? NO_COMPUTER : waits_for(w));
    if (mute_due(w) && now >= mute_due(w)) note(w, waits_for(w), NOTE);
    if (w->waits && now >= w->waits) w->pinched = 0, page_comes(w);
    if (w->comes && now >= w->comes) field_lands(w);
    if (w->tap.edge && now >= w->tap.landed + PRESSED) page_turned(w);
    if (w->sel.goes && now >= w->sel.told + SEL_STEP) sel_goes(w);
    if (w->want.at && now >= w->want.at + AGAIN) page_wants(w);
    if (w->sends && now >= w->sends_until) sends(w, 0);
    film_turn(w, now);
    hand_step(w, now);
    if (!w->a->visible || !w->next_ask || now < w->next_ask) return;
    if (w->silent && now >= w->silent + SILENT) gone(w);
    if (w->silent || !w->there) here(w); else w->next_ask = 0;
}

/* ---- what Ink calls ---- */

void shows(web *w, int what) {
    if (what != PAGE) film_full(w, 0);
    if (w->laid.h) w->laid = (box){0, 0, 0, 0}, ink_paper(w->a, w->laid, 0, 0);
    w->shows = what, w->lift = w->moving = 0, w->waits = w->pinched = 0, w->hand.is = w->hand.runs = 0;
    sel_off(w), fingers_new(w), over_new(w), film_lies(w), page_lay(w, 1), ink_change(w->a, ink_all(w->a));
}
static void shelf_lay(web *w, int go) { /* the articles are a paper of Ink's, below what stands above them */
    const box all = ink_all(w->a);
    const int rows = w->saved * KIT.row_one, h = all.h - SHELF_TOP;
    w->laid = (box){0, SHELF_TOP, all.w, h}, ink_paper(w->a, w->laid, rows > h ? rows : h, go);
}
void offline(web *w) {
    if (w->shows == OFFLINE) return;
    keys_away(w), shelf_read(w), w->bar = 0, shows(w, OFFLINE), shelf_lay(w, 0);
}
static int begin(web *w) { /* once. 0: no memory */
    w->size = 200, w->loading = 100, w->work_room = 200000, store_open(&w->s, WIRE_W);
    if (!text_open(&w->line, 2000, 0) || !text_open(&w->address, 2000, 0) || !clip_open(&w->clip, WORDS_MOST) || !clip_open(&w->out, WORDS_MOST) || !(w->work = malloc((size_t)w->work_room))) return 0;
    ink_own_edge(w->a, 1), ink_own_esc(w->a, 1);
    return 1;
}
static void on_show(ink_app *a, const char *place, int kind) {
    web *w = a->me;
    if (!w->work) {
        if (!begin(w)) exit(1);
        if (atoi(place) == 250) w->size = 250;
        w->away = 1, w->shape.dark = a->dark != 0, last_load(w), shows(w, PAGE);
    }
    if (kind == WIRE_NIGHT) return;                 /* only the picture for the sleep */
    if (w->shows == OFFLINE) shelf_read(w), shelf_lay(w, INK_STAY), ink_change(a, ink_all(a));
    if (a->turned && w->shape.w == WIRE_W && !w->film.full && film_here(w)) film_full(w, 2); /* Rotate turns the film that he watches, not the page */
    if (!a->turned && w->film.full == 2) film_full(w, 0);
    if (w->away || other_shape(w)) here(w);         /* else he has only turned a film */
    w->away = 0, page_lay(w, 0), film_lies(w), alarm_set(w);
}
static void on_hide(ink_app *a, char out[WIRE_TEXT]) {
    web *w = a->me;
    sel_off(w), note_off(w), white_off(w), keys_away(w), hand_stops(w), film_away(w), last_save(w);
    tell(w, SAY_AWAY, "%s", ""), w->away = 1, w->silent = w->next_ask = w->tap.on = w->tap.edge = 0;
    snprintf(out, WIRE_TEXT, "%d", w->size), alarm_set(w);
}
static box on_thing(ink_app *a, int x, int y, int row) {
    web *w = a->me;
    box dark = {0, 0, 0, 0};
    int which, hit = web_hit(w, x, y, row, &dark, &which);
    note_off(w), w->white.touched = now_ms(), w->tap.on = w->tap.is = w->tap.edge = 0;
    if (!hand_stops(w) && hit == HIT_PAGE && !w->sel.is && !w->waits && w->keys != KEYS_ADDRESS)
        w->tap.on = 1, w->tap.landed = now_ms(), w->tap.at = spot_at(w, x, y), finger_says(w, SAY_TOUCH, w->tap.at); /* what lies there comes with PRESSED */
    alarm_set(w);
    return dark;
}
static void on_tapped(ink_app *a, int x, int y, int row) { web *w = a->me; tapped(w, x, y, row), alarm_set(w); }
static void on_held(ink_app *a, int x, int y, int row) { web *w = a->me; w->tap.on = 0, held(w, x, y, row), alarm_set(w); }
static void on_other(ink_app *a, const wire *m) { web *w = a->me; w->tap.on = m->kind == WIRE_DOUBLE && w->tap.on, other(w, m), alarm_set(w); }
static int on_back(ink_app *a) { web *w = a->me; int did = go_back(w); alarm_set(w); return did; }
static void on_typed(ink_app *a, int what, int n, int dx, int dy, const char *s) {
    web *w = a->me;
    if (w->keys == KEYS_ADDRESS) address_typed(w, what, n, dx, s);
    else if (w->keys == KEYS_FIELD || w->seen.kind) field_typed(w, what, n, dx, dy, s);
    else page_key(w, what, dy, s);
    alarm_set(w);
}
static void on_moved(ink_app *a, int place) { web *w = a->me; if (w->shows == PAGE && w->laid.h && !w->waits) w->y = place + w->shift, page_rests(w), alarm_set(w); }
static void on_moves(ink_app *a, int place, int end) { web *w = a->me; if (w->shows == PAGE && w->laid.h) w->tap.on = 0, page_moves(w, place + w->shift, end + w->shift), alarm_set(w); }
static void on_clip(ink_app *a, int fd) {
    web *w = a->me;
    int k = 0;
    for (ssize_t n; k < w->work_room && (n = read(fd, w->work + k, (size_t)(w->work_room - k))) > 0;) k += (int)n;
    if (k < w->work_room) w->paste_n = 0, clip_read(&w->clip, w->work, k);
}
static void on_talked(ink_app *a, int type, const char *text, int n) { web *w = a->me; web_hears(w, type, (const uint8_t *)text, n), alarm_set(w); }
static void on_timer(ink_app *a) { web *w = a->me; clock_turn(w), alarm_set(w); }
void sends(web *w, int whole) {
    ink_send(w->a, w->sends, &(ink_seen){.title = w->title, .from = w->url, .text = w->reads, .text_n = w->read, .missing = whole ? 0 : w->read ? "Only the beginning of the page is here. The address leads to all of it." : "The text of the page is not here. The address leads to it."});
    w->sends = w->read = 0;
}
static void on_send(ink_app *a, int id) { /* the computer draws the page, so only it has the words */
    web *w = a->me;
    if (w->shows != PAGE || !w->have) { ink_send(a, id, &(ink_seen){0}); return; }
    if (w->sends) sends(w, 0);
    w->sends = id, w->read = 0, w->sends_until = now_ms() + READING, tell(w, SAY_DO, "%d", TO_READ);
    if (!w->there) sends(w, 0);
    alarm_set(w);
}
static void on_clock(ink_app *a, int runs, int ms, int speed, box at) { web *w = a->me; (void)speed, film_clock(w, runs, ms, at), alarm_set(w); }
const ink_calls web_calls = {.show = on_show, .draw = web_draw, .strip = web_strip, .thing = on_thing, .tapped = on_tapped, .held = on_held, .back = on_back, .typed = on_typed, .other = on_other, .moved = on_moved, .moves = on_moves,
                             .hide = on_hide, .clip = on_clip, .timer = on_timer, .talked = on_talked, .send = on_send, .clock = on_clock};
int main(void) {
    static ink_app a;
    static web w;
    w.a = &a;
    return ink_run(&a, &web_calls, &w);
}
