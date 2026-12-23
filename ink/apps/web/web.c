/* web.c: what he does in Web, and the clock. */
#include "web.h"
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

double now_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
void tell(web *w, const char *fmt, ...) {
    char s[LINK_LINE];
    va_list ap;
    if (w->l.state != LINK_ON) return;
    va_start(ap, fmt), vsnprintf(s, sizeof s, fmt, ap), va_end(ap);
    link_send(&w->l, "%s\n", s);
    if (!w->asked) w->asked = now_ms();
}

/* ---- what lies over the page ---- */

static void over_new(web *w) {
    box b = {0, 0, 0, 0}, all = ink_all(w->a);
    if (w->sel.is == SEL_MENU) b = menu_covers(w);
    if (w->note[0]) b = box_join(b, note_box(w));
    b = box_cut(b, all);
    if (scrolls(w)) ink_over(w->a, b); else ink_over(w->a, (box){0, 0, 0, 0}), ink_change(w->a, w->over), ink_change(w->a, b);
    w->over = b;
}
void note(web *w, const char *text, int ms) {
    snprintf(w->note, sizeof w->note, "%s", text), w->note_until = text[0] ? now_ms() + ms : 0, over_new(w);
}
static void note_off(web *w) { if (w->note[0]) note(w, "", 0); }

/* ---- words, and a link he holds ---- */

void sel_off(web *w) {
    if (!w->sel.is) return;
    for (int i = 0; i < w->sel.boxes; i++) page_change(w, w->sel.box[i]);
    int menu = w->sel.is == SEL_MENU;
    w->sel.is = SEL_NONE, w->sel.boxes = w->sel.asks = w->sel.again = 0, w->act = -1, link_send(&w->l, "mark off\n");
    if (menu) over_new(w);
}
static void sel_ask(web *w, int first) {
    if (w->sel.asks) { w->sel.again = 1; return; }
    w->sel.asks = 1, w->sel.again = 0;
    tell(w, first ? "mark %d %d" : "mark to %d %d", w->sel.x, page_y(w, w->sel.y));
}
static void menu_make(web *w, box thing, const int *doing, int n) {
    static const char *const name[DOINGS] = {[DO_COPY] = "Copy", [DO_ASK] = "Ask", [DO_SHARE] = "Share", [DO_OPEN] = "Open", [DO_COPY_LINK] = "Copy address", [DO_PASTE] = "Paste"};
    for (int i = 0; i < n; i++) w->doing[i] = doing[i], w->tool[i] = name[doing[i]];
    w->menu = (kit_menu){.thing = thing, .tool = w->tool, .n = n, .w = 400}, w->doings = n, w->act = -1, w->sel.is = SEL_MENU, over_new(w);
}
void menu_open(web *w) {
    static const int words[] = {DO_COPY, DO_ASK, DO_SHARE}, a_link[] = {DO_OPEN, DO_COPY_LINK}, paste[] = {DO_PASTE};
    if (w->sel.is != SEL_HOLDS || w->sel.asks) return;
    if (w->sel.again) { sel_ask(w, 0); return; }
    if (!w->sel.lifted) return;
    box shown = {0, page_top(w), WIRE_W, page_low(w) - page_top(w)}, thing = {0, 0, 0, 0};
    for (int i = 0; i < w->sel.boxes; i++) { box b = w->sel.box[i]; b.y -= page_first(w), thing = box_join(thing, box_cut(b, shown)); }
    if (box_empty(thing)) {
        if (w->keys == KEYS_FIELD && w->clip.n) menu_make(w, (box){w->sel.x - 2, w->sel.y - 30, 4, 60}, paste, 1); else sel_off(w);
        return;
    }
    int need = 3 * KIT.menu_row + 2 * KIT.menu_pad + KIT.menu_away + 24;
    if (thing.y < need && thing.y + thing.h + need > WIRE_H) thing = w->sel.box[w->sel.boxes - 1], thing.y -= page_first(w); /* no room beside all of it: beside its last line */
    if (w->sel.link[0]) { menu_make(w, thing, a_link, 2); return; }
    w->quote.here = w->quote.n[0] = w->quote.n[1] = w->quote.n[2] = 0;
    tell(w, "mark text"), menu_make(w, thing, words, 3);
}
static int plain(const char *s, char *out) { /* \\n is a new line, and \\\\ a backslash */
    int n = 0;
    for (; *s; s++) out[n++] = *s != '\\' || !s[1] ? *s : *++s == 'n' ? '\n' : *s;
    out[n] = 0;
    return n;
}
static void give(web *w, int what) {
    int k = clip_write(&w->out, w->work, w->work_room);
    if (k > w->work_room) return;
    if (what == DO_ASK) ink_ask(w->a, w->work, k);
    else if (what == DO_SHARE) ink_share(w->a, w->work, k, 0);
    else if (ink_copy(w->a, w->work, k)) note(w, "Copied", SHORT_NOTE);
}
static void paste(web *w);
void act(web *w) {
    int what = w->act;
    if (what < 0 || (what <= DO_SHARE && !w->quote.here)) return;
    w->act = -1;
    if (what <= DO_SHARE) { /* with words of the page */
        char *t = w->quote.text[0], *b = w->quote.text[1], *a = w->quote.text[2];
        int n = plain(t, t), bn = plain(b, b), an = plain(a, a), good = clip_set(&w->out, "Web", w->title, w->url, time(0), t, n, b, bn, a, an);
        sel_off(w);
        if (good) give(w, what);
        return;
    }
    int x = w->sel.box[0].x + w->sel.box[0].w / 2, y = w->sel.box[0].y + w->sel.box[0].h / 2 - page_place(w);
    sel_off(w);
    if (what == DO_OPEN) tell(w, "tap %d %d", x, y);
    if (what == DO_COPY_LINK && clip_set(&w->out, "Web", w->title, w->url, time(0), w->sel.link, (int)strlen(w->sel.link), "", 0, "", 0)) give(w, DO_COPY);
    if (what == DO_PASTE) paste(w);
}

/* ---- typing ---- */

static void bar_new(web *w) { ink_change(w->a, (box){0, 0, WIRE_W, BAR_H}); }
static void pinch_new(web *w) { ink_can_pinch(w->a, w->shows == PAGE && !w->keys && w->l.state == LINK_ON ? ink_all(w->a) : (box){0, 0, 0, 0}); }
static void keys_tell(web *w) {
    char before[WIRE_TEXT] = "", after[WIRE_TEXT] = "";
    if (w->kind != INK_PASSWORD) text_near(&w->line, before, after, 200);
    ink_keys(w->a, w->kind, before, after);
}
static void line_clear(web *w) { text_set(&w->line, "", 0), w->typed[0] = 0; }
void keys_open(web *w, int which) {
    int was = w->keys;
    sel_off(w), w->keys = which, w->kind = which == KEYS_ADDRESS ? INK_ADDRESS : w->focus_kind, w->dues = 0, line_clear(w);
    if (which == KEYS_ADDRESS) w->bar = 1;
    keys_tell(w), pinch_new(w);
    if (!was) w->lift = 0, page_lay(w, INK_STAY, 0), over_new(w);
    if (which == KEYS_FIELD && w->spot.ok) page_reveal(w, w->spot.y + page_place(w), w->spot.h);
    echo_new(w), ink_change(w->a, ink_all(w->a));
}
void keys_away(web *w) {
    if (!w->keys) return;
    w->keys = KEYS_NONE, w->dues = w->lift = 0, line_clear(w), ink_keys(w->a, INK_NO_KEYS, "", "");
    page_lay(w, INK_STAY, 0), pinch_new(w), echo_new(w), over_new(w), ink_change(w->a, ink_all(w->a));
}
static void keys_leave(web *w) { /* he closed them: the field loses the focus */
    if (w->focus) tell(w, "blur"), w->focus = 0;
    keys_away(w);
}
void echo_new(web *w) {
    box b = echo_box(w);
    if (memcmp(&b, &w->echo, sizeof b) || !box_empty(b)) page_change(w, w->echo), page_change(w, w->echo = b);
}
/* A key has gone to the field: until a picture has it, its letters are written here (echo_box). s "": what it does only the computer can show. */
static void owed(web *w, const char *s, int lines) {
    w->keys_sent += lines;
    if (w->dues == (int)(sizeof w->due / sizeof *w->due)) memmove(w->due, w->due + 1, (size_t)--w->dues * sizeof *w->due);
    w->due[w->dues].n = w->keys_sent, snprintf(w->due[w->dues++].s, sizeof w->due[0].s, "%s", s);
}
static void field_put(web *w, const char *s, int n) { /* a line break is a key of its own */
    while (n > 0) {
        const char *end = memchr(s, '\n', (size_t)n);
        int k = end ? (int)(end - s) : n;
        if (k > 1000) for (k = 1000; k && (s[k] & 0xC0) == 0x80;) k--;
        if (k) {
            tell(w, "type %.*s", k, s), w->keys_sent++;
            for (int i = 0; i < k;) { char one[8]; int m = 1; while (i + m < k && (s[i + m] & 0xC0) == 0x80 && m < 7) m++; memcpy(one, s + i, (size_t)m), one[m] = 0, owed(w, one, 0), i += m; }
        }
        if (end && k == end - s) tell(w, "key enter"), owed(w, "", 1), k++;
        s += k, n -= k;
    }
}
static void field_back(web *w, int n) { /* takes the last letters of ours that no picture has, too */
    while (n-- > 0) {
        tell(w, "key delete"), w->keys_sent++;
        if (w->dues && w->due[w->dues - 1].s[0]) w->dues--; else owed(w, "", 0);
    }
}
static void field_move(web *w, const char *key, int n) { for (int i = 0; i < n; i++) tell(w, "key %s", key), owed(w, "", 1); }
static void paste(web *w) { if (w->keys == KEYS_FIELD || w->focus) field_put(w, w->clip.text, w->clip.n), line_clear(w), echo_new(w); }
/* A key of his computer: as Chrome on a Mac understands it. a: by words, m: to the end of the line or the text. */
static void field_key(web *w, const char *name) {
    static const char *const as[][2] = {{"Delete", "del"}, {"Home", "left m"}, {"End", "right m"}, {"Alt+Left", "left a"}, {"Alt+Right", "right a"}, {"Alt+b", "left a"}, {"Alt+f", "right a"}, {"Cmd+Left", "left m"}, {"Cmd+Right", "right m"},
        {"Cmd+Up", "up m"}, {"Cmd+Down", "down m"}, {"Alt+Backspace", "delete a"}, {"Alt+Delete", "del a"}, {"Cmd+Backspace", "delete m"}, {"Cmd+a", "all"}, {"Cmd+z", "undo"}, {"Cmd+Shift+z", "redo"},
        {"Ctrl+a", "left m"}, {"Ctrl+e", "right m"}, {"Ctrl+k", "del m"}, {"Ctrl+u", "delete m"}, {"Ctrl+w", "delete a"}};
    if (!strcmp(name, "Cmd+v")) { paste(w); return; }
    if (!strcmp(name, "Esc")) { keys_leave(w); return; }
    for (size_t i = 0; i < sizeof as / sizeof *as; i++) if (!strcmp(name, as[i][0])) tell(w, "key %s", as[i][1]), owed(w, "", 1), line_clear(w);
}
static void field_typed(web *w, int what, int n, int dx, int dy, const char *s) {
    int k = (int)strlen(s);
    if (what == TYPED_NONE || what == TYPED_TEXT) field_put(w, s, k), text_put(&w->line, now_ms(), s, k);
    else if (what == TYPED_DELETE) field_back(w, n > 0 ? n : 1), text_back(&w->line, now_ms(), n > 0 ? n : 1);
    else if (what == TYPED_REPLACE) field_back(w, n), field_put(w, s, k), text_swap(&w->line, now_ms(), n, s, k);
    else if (what == TYPED_ENTER) tell(w, "key enter"), owed(w, "", 1), line_clear(w);
    else if (what == TYPED_KEY) field_key(w, s);
    else if (what == TYPED_MOVE) {
        if (dx) field_move(w, dx > 0 ? "right" : "left", abs(dx)), text_step(&w->line, dx, 0);
        if (dy) field_move(w, dy > 0 ? "down" : "up", abs(dy)), line_clear(w); /* what stands in that line is not known here */
    }
    if (w->kind == INK_PASSWORD) line_clear(w);
    if (w->keys == KEYS_FIELD) keys_tell(w);
    echo_new(w);
}
static void go(web *w) {
    char s[LINK_LINE - 8];
    int n = text_read(&w->line, 0, w->line.len, s, sizeof s), a = 0;
    while (n && s[n - 1] == ' ') s[--n] = 0;
    while (s[a] == ' ') a++;
    keys_leave(w);
    if (s[a]) tell(w, "go %s", s + a);
}
static void address_typed(web *w, int what, int n, int dx, const char *s) {
    int k = (int)strlen(s);
    double t = now_ms();
    if (what == TYPED_ENTER) { go(w); return; }
    if (what == TYPED_NONE || what == TYPED_TEXT) text_put(&w->line, t, s, k);
    else if (what == TYPED_DELETE) text_back(&w->line, t, n > 0 ? n : 1);
    else if (what == TYPED_REPLACE) text_swap(&w->line, t, n, s, k);
    else if (what == TYPED_MOVE) text_step(&w->line, dx, 0);
    else if (!strcmp(s, "Esc")) { keys_leave(w); return; }
    else if (!strcmp(s, "Cmd+v")) text_put(&w->line, t, w->clip.text, w->clip.n);
    else text_key(&w->line, t, s);
    text_read(&w->line, 0, w->line.len, w->typed, sizeof w->typed), keys_tell(w), bar_new(w);
}

/* ---- moving through pages ---- */

static void load_again(web *w) { if (w->url[0] && w->l.state == LINK_ON && w->shows == PAGE) tell(w, "go %s", w->url), note(w, "Loading again", SHORT_NOTE); }
static int go_back(web *w) { /* one thing at a time, the last one first. 0: Ink goes to the page before this app */
    if (w->sel.is) sel_off(w);
    else if (w->keys) keys_leave(w);
    else if (w->shows == OFFLINE || w->l.state != LINK_ON) return 0;
    else tell(w, "back"); /* with nothing left to go back to the computer says `leave` */
    return 1;
}
static void bar_turn(web *w) { w->bar = !w->bar, page_lay(w, INK_STAY, 0), over_new(w), ink_change(w->a, ink_all(w->a)); }
static void page_key(web *w, int what, int dy, const char *s) { /* no field has the focus: the keys of his computer move the page */
    int all = page_low(w) - page_top(w), by = dy * 120, first = page_first(w);
    if (what == TYPED_TEXT && !strcmp(s, " ")) by = all * 85 / 100;
    else if (what == TYPED_KEY) {
        if (!strcmp(s, "PageDown") || !strcmp(s, "PageUp")) by = (s[4] == 'D' ? 1 : -1) * all * 85 / 100;
        else if (!strcmp(s, "Home") || !strcmp(s, "Cmd+Up")) by = -first;
        else if (!strcmp(s, "End") || !strcmp(s, "Cmd+Down")) by = w->at.l;
        else if (!strcmp(s, "Cmd+l")) keys_open(w, KEYS_ADDRESS);
        else if (!strcmp(s, "Cmd+r")) load_again(w);
        else if (!strcmp(s, "Esc") || !strcmp(s, "Cmd+Left")) { if (!go_back(w)) ink_leave(w->a); }
        else if (!strcmp(s, "Cmd+Right")) tell(w, "forward");
    }
    if (by && scrolls(w)) page_lay(w, first + by > 0 ? first + by : 0, 0), page_settle(w);
}

/* ---- a page that is no paper: a map, a list that will not, a page he has zoomed into. It goes with his finger as a picture, and the computer sends the rest ---- */

static void drag_tell(web *w) {
    if (w->drag.waits || (abs(w->drag.d - w->drag.sent_d) < 16 && abs(w->drag.a - w->drag.sent_a) < 16)) return;
    w->drag.sent_d = w->drag.d, w->drag.sent_a = w->drag.a, w->drag.waits = 1;
    if (w->scale > 100) tell(w, "drag %d %d %d %d", w->drag.x, w->drag.y, w->drag.d, w->drag.a); else tell(w, "drag %d %d %d", w->drag.x, w->drag.y, w->drag.d);
}
static void dragged(web *w, const wire *m) {
    int begins = m->kind == WIRE_DRAG_BEGIN, ends = m->kind == WIRE_DRAG_END, aside = abs(m->at.w) > abs(m->at.h);
    if (begins) w->drag.since = w->down_at ? w->down_at : now_ms(), w->drag.x = m->at.x - m->at.w, w->drag.y = page_y(w, m->at.y - m->at.h);
    if (w->shows != PAGE || w->keys == KEYS_ADDRESS || w->l.state != LINK_ON) return;
    int own = !scrolls(w) && !w->keys && (w->scale > 100 || !aside || w->drag.on), ms = (int)(now_ms() - w->drag.since);
    if (begins && own) w->drag.on = 1, w->drag.sent_d = w->drag.sent_a = w->drag.base_d = w->drag.base_a = w->drag.waits = 0;
    if (w->drag.on) {
        w->drag.d = m->at.h, w->drag.a = w->scale > 100 ? m->at.w : 0;
        if (!ends) drag_tell(w), ink_change(w->a, ink_all(w->a));
    }
    if (ends && (w->drag.on || (aside && abs(m->at.w) >= 80))) /* a swipe to the side: the row of pictures or buttons under his finger */
        page_settle(w), tell(w, "swipe %d %d %d %d %d", w->drag.x, w->drag.y, w->drag.x + (w->drag.on ? w->drag.a : m->at.w), w->drag.y + (w->drag.on ? w->drag.d : 0), ms > 99999 ? 99999 : ms);
}
static void pinched(web *w, const wire *m) {
    if (w->shows == PAGE && w->l.state == LINK_ON && !w->keys) {
        page_settle(w), w->pinch = now_ms() + PINCH, w->drag.ends = 0;
        tell(w, "pinch %d %d %d %d %d", m->at.x - m->at.w, page_y(w, m->at.y - m->at.h), m->more < 1 ? 1 : m->more > 99999 ? 99999 : m->more, m->at.w, m->at.h);
    } else ink_change(w->a, ink_all(w->a));
}

/* ---- fingers ---- */

static void tool(web *w, int hit) {
    switch (hit) {
    case HIT_FOLD: bar_turn(w); break;
    case HIT_BACK: if (!go_back(w)) ink_leave(w->a); break;
    case HIT_FORWARD: tell(w, "forward"); break;
    case HIT_ADDRESS: if (w->keys != KEYS_ADDRESS) keys_open(w, KEYS_ADDRESS); break;
    case HIT_RELOAD: load_again(w); break;
    case HIT_SAVE: tell(w, "save"); break;
    case HIT_ZOOM: tell(w, "zoom %s", w->zoom25 ? "2.0" : "2.5"); break;
    case HIT_COMPUTER: tell(w, "share"); break;
    default: break;
    }
}
static void page_tapped(web *w, int x, int y) {
    int there = page_y(w, y);
    page_settle(w);
    if (w->keys) tell(w, "%stap %d %d", w->focus ? "blur\n" : "", x, there), w->focus = 0, keys_away(w); /* first the blur: the other way round the field he taps would lose the focus again */
    else if (y >= VIEW_H - EDGE) tell(w, "page down %d %d", x, there);
    else if (y < page_top(w) + EDGE) tell(w, "page up %d %d", x, there);
    else tell(w, "tap %d %d", x, there);
}
static void tapped(web *w, int x, int y, int row) {
    box dark;
    int which, hit = web_hit(w, x, y, row, &dark, &which);
    const char *url;
    if (w->sel.is) { if (hit == HIT_MENU) w->act = w->doing[which], act(w); else sel_off(w); return; }
    if (w->keys == KEYS_ADDRESS && hit == HIT_ADDRESS) { kit_field f = address_field(w); int at = kit_field_hit(&f, x, y); if (at >= 0) text_place(&w->line, at), keys_tell(w), bar_new(w); return; }
    if (w->keys == KEYS_ADDRESS && hit != HIT_FOLD) { keys_leave(w); return; }
    switch (hit) {
    case HIT_PAGE: page_tapped(w, x, y); break;
    case HIT_FAV: if ((url = favs_at(x, y, &dark))) tell(w, "go %s", url); break;
    case HIT_TRY: web_try(w); if (!w->l.state) offline(w); break;
    case HIT_ROW: shelf_open(w, which); break;
    case HIT_LEAVE: if (!go_back(w)) ink_leave(w->a); break;
    default: tool(w, hit);
    }
}
static void held(web *w, int x, int y, int row) {
    box dark;
    int which;
    if (w->sel.is || w->keys == KEYS_ADDRESS || web_hit(w, x, y, row, &dark, &which) != HIT_PAGE || w->l.state != LINK_ON) return;
    page_settle(w), w->sel.is = SEL_HOLDS, w->sel.x = x, w->sel.y = y, w->sel.lifted = w->sel.boxes = 0, w->sel.link[0] = 0, sel_ask(w, 1);
}
static void other(web *w, const wire *m) {
    int ends = m->kind == WIRE_DRAG_END || m->kind == WIRE_CANCEL;
    if (w->sel.is == SEL_HOLDS && m->kind >= WIRE_DRAG_BEGIN) {
        if (m->kind != WIRE_CANCEL) w->sel.x = m->at.x, w->sel.y = m->at.y, sel_ask(w, 0);
        if (ends) w->sel.lifted = 1, menu_open(w);
    } else if (m->kind == WIRE_FORWARD) tell(w, "forward");
    else if (m->kind == WIRE_DOUBLE) tapped(w, m->at.x, m->at.y, m->value); /* two quick ones are two */
    else if (m->kind >= WIRE_DRAG_BEGIN && m->kind <= WIRE_DRAG_END) dragged(w, m);
    else if (m->kind == WIRE_PINCH_END) pinched(w, m);
    else if (m->kind == WIRE_PULL && m->at.h * 2 >= VIEW_H) load_again(w);
    else if (m->kind == WIRE_CANCEL && w->drag.on) tell(w, "swipe %d %d %d %d 300", w->drag.x, w->drag.y, w->drag.x, w->drag.y); /* the page goes back */
}

/* ---- the clock ---- */

static double sooner(double a, double b) { return b && (!a || b < a) ? b : a; }
static void alarm_set(web *w) {
    double t = sooner(w->note_until, w->pinch), now = now_ms();
    if (w->a->visible) {
        t = sooner(t, !w->l.state ? w->next_try : w->looked ? w->looked + SILENT : w->asked ? w->asked + DOUBT : 0);
        if (link_half(&w->l)) t = sooner(t, w->heard + SILENT);
        if (w->l.state == LINK_CONNECTING || (w->l.state && w->l.out_n)) t = sooner(t, now + 20);
        if (w->owes) t = sooner(t, w->shown_at + SHOWN);
        if (w->waits >= 0) t = sooner(t, w->waits_since + FETCH);
        if (w->down_at && !w->moving) t = sooner(t, w->down_at + MOVES);
        else if (w->moving && !w->want_to) t = sooner(t, w->down_at + MOVES_MOST);
        if (w->enough) t = sooner(t, now);
    }
    ink_timer(w->a, !t ? -1 : t > now ? (int)(t - now) + 1 : 0);
}
static void clock_turn(web *w) {
    double now = now_ms();
    if (w->note_until && now >= w->note_until) note_off(w);
    if (w->pinch && now >= w->pinch) w->pinch = 0, ink_change(w->a, ink_all(w->a));
    if (!w->a->visible) return;
    if (w->l.state == LINK_CONNECTING || (w->l.state && w->l.out_n)) web_hears(w);
    if (!w->l.state && now >= w->next_try) { web_try(w); if (!w->l.state) offline(w); }
    else if (w->l.state && ((w->looked && now >= w->looked + SILENT) || (link_half(&w->l) && now >= w->heard + SILENT))) web_lost(w, 0), w->next_try = now + RETRY;
    else if (w->l.state == LINK_ON && w->asked && !w->looked && now >= w->asked + DOUBT) link_send(&w->l, "look\n"), w->looked = now;
    if (w->owes && now >= w->shown_at + SHOWN) link_send(&w->l, "shown %d\n", w->owes), w->owes = 0, w->shown_at = now;
    if (w->waits >= 0 && now >= w->waits_since + FETCH) w->waits = -1, w->told = w->at.p, page_settle(w), page_fetch(w);
    if (w->down_at && !w->moving && now >= w->down_at + MOVES) w->moving = scrolls(w), w->down_at = w->moving ? w->down_at : 0, page_fetch(w);
    else if (w->moving && !w->want_to && now >= w->down_at + MOVES_MOST) w->moving = 0, page_lay(w, INK_STAY, 0), page_settle(w);
}

/* ---- what Ink calls ---- */

static void finger_gone(web *w) { w->down_at = w->moving = 0; }
void shows(web *w, int what) {
    if (w->laid.h) w->laid = (box){0, 0, 0, 0}, ink_paper(w->a, w->laid, 0, 0);
    w->shows = what, w->lift = w->want_to = 0, sel_off(w), pinch_new(w), over_new(w), page_new(w);
}
void offline(web *w) {
    if (w->shows == OFFLINE) { ink_change(w->a, (box){0, 0, WIRE_W, SHELF_TOP}); return; }
    keys_away(w), shelf_read(w), w->bar = 0, shows(w, OFFLINE);
    int rows = w->saved * KIT.row_one, h = WIRE_H - SHELF_TOP;
    w->laid = (box){0, SHELF_TOP, WIRE_W, h}, ink_paper(w->a, w->laid, rows > h ? rows : h, 0);
}
static int begin(web *w) { /* once. 0: no memory */
    page_forget(w), w->waits = w->act = -1, w->scale = 100, w->work_room = 1 << 18;
    for (int i = 0; i < 3; i++) if (!(w->quote.text[i] = calloc(1, WORDS_MOST))) return 0;
    if (!text_open(&w->line, 2000, TEXT_ONE_LINE) || !clip_open(&w->clip, WORDS_MOST) || !clip_open(&w->out, WORDS_MOST) || !(w->work = malloc((size_t)w->work_room))) return 0;
    ink_own_edge(w->a, 1), last_load(w), shows(w, w->have && !strcmp(w->url, START) ? FAVS : PAGE);
    return 1;
}
static void on_show(ink_app *a, const char *place, int kind) {
    web *w = a->me;
    (void)place, (void)kind;
    if (!w->work && !begin(w)) exit(1);
    if (w->shows == OFFLINE) shelf_read(w), ink_change(a, ink_all(a));
    if (!w->l.state) { web_try(w); if (!w->l.state) offline(w); }
    alarm_set(w);
}
static void on_hide(ink_app *a, char out[WIRE_TEXT]) { /* no line while he does not see it: Chrome rests, and the Kindle may sleep */
    web *w = a->me;
    (void)out;
    last_save(w), sel_off(w), note_off(w), keys_away(w), finger_gone(w);
    if (w->l.state) ink_watch(a, w->l.fd, 0);
    link_close(&w->l), w->next_try = w->looked = w->asked = w->owes = w->focus = w->drag.on = w->pinch = 0;
    alarm_set(w);
}
static box on_thing(ink_app *a, int x, int y, int row) {
    web *w = a->me;
    box dark = {0, 0, 0, 0};
    int which, hit = web_hit(w, x, y, row, &dark, &which);
    if (hit == HIT_PAGE && !w->sel.is) {
        w->down_at = now_ms(), w->moving = 0;
        if (w->l.state == LINK_ON && !w->keys && page_place(w) == w->told && w->waits < 0) link_send(&w->l, "touch %d %d\n", x, page_y(w, y)); /* what lies there comes with `mark` */
    }
    note_off(w), alarm_set(w);
    return dark;
}
static void on_tapped(ink_app *a, int x, int y, int row) { web *w = a->me; finger_gone(w), tapped(w, x, y, row), alarm_set(w); }
static void on_held(ink_app *a, int x, int y, int row) { web *w = a->me; finger_gone(w), held(w, x, y, row), alarm_set(w); }
static void on_other(ink_app *a, const wire *m) { web *w = a->me; other(w, m), finger_gone(w), alarm_set(w); }
static int on_back(ink_app *a) { web *w = a->me; finger_gone(w); int did = go_back(w); alarm_set(w); return did; }
static void on_typed(ink_app *a, int what, int n, int dx, int dy, const char *s) {
    web *w = a->me;
    if (w->keys == KEYS_ADDRESS) address_typed(w, what, n, dx, s);
    else if (w->keys == KEYS_FIELD || w->focus) field_typed(w, what, n, dx, dy, s);
    else page_key(w, what, dy, s);
    alarm_set(w);
}
static void on_moved(ink_app *a, int place) {
    web *w = a->me;
    (void)place, finger_gone(w);
    if (w->lay_later) page_lay(w, INK_STAY, 0);
    page_settle(w), alarm_set(w);
}
static void on_clip(ink_app *a, int fd) {
    web *w = a->me;
    int k = 0;
    for (ssize_t n; k < w->work_room && (n = read(fd, w->work + k, (size_t)(w->work_room - k))) > 0;) k += (int)n;
    if (k < w->work_room) clip_read(&w->clip, w->work, k);
}
static void on_readable(ink_app *a, int fd) {
    web *w = a->me;
    int was = w->l.state;
    (void)fd, web_hears(w);
    if ((was == LINK_ON) != (w->l.state == LINK_ON)) { pinch_new(w); if (w->bar) bar_new(w); }
    alarm_set(w);
}
static void on_timer(ink_app *a) { web *w = a->me; clock_turn(w), alarm_set(w); }
static void on_strip(ink_app *a, paper *p, int from, int to) { web_strip(a, p, from, to), alarm_set(a->me); }

static void on_send(ink_app *a, int id) { /* The computer draws the page, so only it has the words. When it can tell them (the new half), ask it here, keep `id`, and call ink_send() with `text` when they come */
    const web *w = a->me;
    if (w->shows != PAGE || !w->have) { ink_send(a, id, &(ink_seen){0}); return; }
    ink_send(a, id, &(ink_seen){.title = w->title, .from = w->url, .missing = "The text of the page is not here. The address leads to it."});
}
const ink_calls web_calls = {.show = on_show, .draw = web_draw, .strip = on_strip, .thing = on_thing, .tapped = on_tapped, .held = on_held, .back = on_back, .typed = on_typed, .other = on_other, .moved = on_moved,
                             .hide = on_hide, .clip = on_clip, .timer = on_timer, .readable = on_readable, .send = on_send};
int main(void) {
    static ink_app a;
    static web w;
    w.a = &a;
    return ink_run(&a, &web_calls, &w);
}
