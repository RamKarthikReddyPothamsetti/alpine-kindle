/* draw.c: what he sees, and where things are. */
#include "web.h"
#include "who.h"
#include <math.h>
#include <stdio.h>
#include <string.h>

static const box all_of_it = {0, 0, WIRE_W, WIRE_H};
static const kit_head heads[] = {[FAVS] = {.title = "Favourites", .who = &who, .who_x = 900}, [OFFLINE] = {.title = "Web", .who = &who, .who_x = 900}};
static const box try_button = {WIRE_W - MARGIN - 250, 262, 250, 84};
/* The bar: where each tool begins, and what it looks like. */
static const struct { int hit, x, end, sign; } tools[] = {{HIT_BACK, 0, 92, SIGN_BACK}, {HIT_FORWARD, 92, 184, SIGN_FORWARD}, {HIT_ADDRESS, 184, 700, SIGN_NONE}, {HIT_RELOAD, 700, 792, SIGN_RELOAD}, {HIT_SAVE, 792, 884, SIGN_SAVE},
    {HIT_ZOOM, 884, 976, SIGN_NONE}, {HIT_COMPUTER, 976, WIRE_W, SIGN_SEND}};
enum { TOOLS = sizeof tools / sizeof *tools, ADDRESS_X = 190, ADDRESS_END = 788, WIDE_X = 104, WIDE_END = 1048 };

static int can(const web *w, int hit) {
    if (hit == HIT_BACK) return 1; /* with nothing left to go back to it leaves the app */
    if (w->l.state != LINK_ON || w->shows == OFFLINE) return 0;
    if (hit == HIT_RELOAD || hit == HIT_ZOOM || hit == HIT_COMPUTER) return w->shows == PAGE;
    return hit == HIT_FORWARD ? w->forward : hit == HIT_SAVE ? w->canread || w->video : 1;
}

/* ---- the rows of the page ---- */

typedef struct { uint8_t eight[256][8], ground, mark; } inks;
static void inks_of(inks *k) {
    const kit_look *l = kit_now();
    k->ground = l->board, k->mark = l->mark;
    for (int b = 0; b < 256; b++) for (int i = 0; i < 8; i++) k->eight[b][i] = b & 0x80 >> i ? l->text : l->board;
}
static void dots(const inks *k, uint8_t *to, const uint8_t *row, int aside) { /* aside: so many bytes to the right */
    for (int i = 0; i < ROW_BYTES; i++, to += 8) if (row && i >= aside && i - aside < ROW_BYTES) memcpy(to, k->eight[row[i - aside]], 8); else memset(to, k->ground, 8);
}
static const uint8_t *row_of(const web *w, int row, int *aside) {
    if (scrolls(w)) return page_row(w, row);
    int down = w->drag.d - w->drag.base_d;
    if (!w->drag.on || page_stands(w, row)) return row < VIEW_H ? w->view + row * ROW_BYTES : 0;
    row -= down, *aside = (int)lroundf((w->drag.a - w->drag.base_a) / 8.f);
    return row < 0 || row >= VIEW_H || page_stands(w, row) ? 0 : w->view + row * ROW_BYTES;
}
static int echo_text(const web *w, char *s, int room) { /* what he has typed and the picture does not show yet */
    int n = 0;
    for (int i = 0; i < w->dues && w->due[i].s[0] && n + 8 < room; i++) n += snprintf(s + n, (size_t)(room - n), "%s", w->due[i].s);
    return s[n] = 0, n;
}
static int echo_fit(const web *w, char *s, int room, int *px, int *x) { /* the part of it that has room in the field; its size, and where it begins */
    int n = echo_text(w, s, room);
    if (!n || !w->spot.ok || w->keys != KEYS_FIELD || w->kind == INK_PASSWORD) return 0;
    *px = w->spot.px * 6 / 5, *x = w->spot.x; /* kit counts from the highest to the lowest letter, a page by the size of its type */
    int over = 0, most = w->spot.r - w->spot.l - 4;
    while (s[over] && kit_width(KIT_PLAIN, *px, s + over) > most) do over++; while ((s[over] & 0xC0) == 0x80);
    memmove(s, s + over, (size_t)(n - over + 1));
    int wide = kit_width(KIT_PLAIN, *px, s);
    if (*x + wide + 4 > w->spot.r) *x = w->spot.r - wide - 4;
    if (*x < 0) *x = 0;
    return wide;
}
box echo_box(web *w) {
    char s[sizeof w->due];
    int px, x, wide = echo_fit(w, s, sizeof s, &px, &x);
    if (!wide) return (box){0, 0, 0, 0};
    int high = w->spot.h > px ? w->spot.h : px;
    return (box){x > 0 ? x - 1 : 0, w->spot.y + (w->spot.h - high) / 2 + page_place(w), wide + 7, high};
}
static void echo_draw(const web *w, paper *p, int first) {
    char s[sizeof w->due];
    int px, x, wide = echo_fit(w, s, sizeof s, &px, &x), black = 0;
    if (!wide || box_empty(w->echo)) return;
    for (int y = w->spot.y; y < w->spot.y + w->spot.h; y++) for (int i = w->spot.x / 8; i < w->spot.x / 8 + 6 && i < ROW_BYTES; i++) if (y >= 0 && y < VIEW_H) black += __builtin_popcount(w->view[y * ROW_BYTES + i]);
    const kit_look *l = kit_now();
    int turned = black * 2 > w->spot.h * 48; /* white letters on a dark field */
    uint8_t ink = turned ? l->board : l->text, ground = turned ? l->text : l->board;
    box b = w->echo;
    b.y -= first;
    kit_fill(p, b, ground), kit_text(p, KIT_PLAIN, px, x, b.y + (b.h - px) / 2, s, ink);
    kit_fill(p, (box){x + wide + 1, w->spot.y + page_place(w) - first, 3, w->spot.h}, ink);
}
/* The rows of the paper that lie in its clip; its row 0 is this row of the page. */
static void rows_draw(web *w, paper *p, int first) {
    inks k;
    box c = box_cut(p->clip, (box){0, 0, p->w, p->h});
    inks_of(&k);
    for (int y = c.y; y < c.y + c.h; y++) {
        uint8_t line[VIEW_W];
        int aside = 0;
        dots(&k, line, row_of(w, first + y, &aside), aside);
        memcpy(p->px + (long)y * p->stride + c.x, line + c.x, (size_t)c.w);
    }
    for (int i = 0; i < w->sel.boxes; i++) { /* the marker lies under the words */
        box b = w->sel.box[i];
        b.y -= first, b = box_cut(b, c);
        for (int y = b.y; y < b.y + b.h; y++) { uint8_t *to = p->px + (long)y * p->stride; for (int x = b.x; x < b.x + b.w; x++) if (to[x] == k.ground) to[x] = k.mark; }
    }
    echo_draw(w, p, first);
}
static void shelf_rows(const web *w, paper *p, int from, int to) {
    if (!w->saved) kit_empty(p, (box){0, -from, WIRE_W, 600}, "Articles you save appear here.", 0);
    for (int i = from / KIT.row_one; i < w->saved && i * KIT.row_one < to; i++) {
        char title[NAME];
        shelf_title(w->shelf[i], title, sizeof title), kit_row_draw(p, i * KIT.row_one - from, from, &(kit_row){.name = title, .last = i == w->saved - 1});
    }
}
void web_strip(ink_app *a, paper *p, int from, int to) {
    web *w = a->me;
    if (w->shows == OFFLINE) { shelf_rows(w, p, from, to); return; }
    int top = w->laid.y;
    rows_draw(w, p, from + top);
    if (a->under) return;
    if (page_has(w, from + top, to + top)) return;
    int first = from, end;                          /* the first rows of it that are here; the others are white until the computer has sent them */
    while (first < to && !page_row(w, first + top)) first++;
    for (end = first; end < to && page_row(w, end + top); end++) {}
    ink_part(a, first, end);
}

/* ---- the bar ---- */

static void host_of(const web *w, char *out, int room) { /* the site's name; without one the page's title */
    const char *s = strstr(w->url, "://");
    s = s ? s + 3 : "";
    if (!strncmp(s, "www.", 4)) s += 4;
    int n = (int)strcspn(s, "/?#");
    snprintf(out, (size_t)room, "%.*s", n < room - 1 ? n : room - 1, s);
    if (!*out) snprintf(out, (size_t)room, "%.*s", room - 1, w->shows == FAVS ? "" : w->title);
}
kit_field address_field(const web *w) {
    int types = w->keys == KEYS_ADDRESS;
    return (kit_field){.at = types ? (box){WIDE_X, STRIP + 4, WIDE_END - WIDE_X, 56} : (box){ADDRESS_X, STRIP + 4, ADDRESS_END - ADDRESS_X, 56}, .text = types ? w->typed : "", .hint = types ? w->shows == PAGE && w->url[0] ? w->url : "Address or search" : 0,
                       .cursor = types ? w->line.cur : -1, .state = can(w, HIT_ADDRESS) || types ? KIT_FREE : KIT_NOT};
}
static void bar_draw(web *w, paper *whole) {
    paper q = *whole, *p = &q;
    float cy = STRIP + 32;
    q.clip = box_cut(whole->clip, (box){0, 0, WIRE_W, BAR_H});
    if (box_empty(q.clip)) return;
    kit_bare(p, (box){0, 0, WIRE_W, BAR_H});
    kit_pen k = kit_take(p, 20);
    kit_line(&k, KIT_P({508, 27}, {536, 13}, {536, 13}, {564, 26}), 5, 1, 1); /* a tap up here folds it away */
    kit_field f = address_field(w);
    kit_field_draw(p, &f);
    for (int i = 0; i < TOOLS; i++) {
        int x = (tools[i].x + tools[i].end) / 2;
        if (w->keys == KEYS_ADDRESS && tools[i].hit != HIT_BACK) continue;
        k.seed = 21 + (unsigned)i, k.pale = !can(w, tools[i].hit);
        if (tools[i].sign) kit_sign(&k, tools[i].sign, tools[i].hit == HIT_RELOAD ? 748 : (float)x, cy);
        else if (tools[i].hit == HIT_ZOOM) {
            int on = w->zoom25 && !k.pale;
            if (on) kit_shape(&k, KIT_P({x - 38.f, STRIP + 6}, {x + 38.f, STRIP + 5}, {x + 39.f, BAR_H - 8}, {x - 39.f, BAR_H - 8}), 4, 1);
            k.turned = on, kit_write(&k, "Aa", (float)x, STRIP + 47, 32, KIT_MIDDLE, 0, 1), k.turned = 0;
        }
    }
    if (w->keys != KEYS_ADDRESS) {
        char host[200], fit[200];
        host_of(w, host, sizeof host), kit_fit(KIT_PLAIN, 28, host[0] ? host : "Address or search", 500, fit, sizeof fit);
        kit_text(p, KIT_PLAIN, 28, ADDRESS_X + 22, STRIP + 17, fit, host[0] && can(w, HIT_ADDRESS) ? kit_now()->text : kit_now()->hint);
    }
    kit_rule(p, 0, WIRE_W, BAR_H - 3, 4.5f, 31);
    if (w->loading && w->l.state == LINK_ON) kit_rule(p, 0, WIRE_W / 3, BAR_H - 5, 9, 32); /* the page is still coming */
}

/* ---- what lies over the page ---- */

box menu_covers(const web *w) { return kit_menu_changed(&(paper){.w = WIRE_W, .h = WIRE_H}, &w->menu); }
static void menu_draw(const web *w, paper *p) { /* without the ring: the marker shows already what it is about */
    paper q = *p;
    box b = kit_menu_box(p, &w->menu), t = w->menu.thing;
    if (b.y >= t.y + t.h) q.clip = box_cut(p->clip, (box){0, t.y + t.h, p->w, p->h});
    else if (b.y + b.h <= t.y) q.clip = box_cut(p->clip, (box){0, 0, p->w, t.y});
    kit_menu_draw(&q, &w->menu);
}
/* A short word is a small dark box, as everywhere; a sentence that has no room in it gets a sheet of its own, in plain type. */
enum { NOTE_LINES = 4, NOTE_W = 900, NOTE_PX = 31, NOTE_H = 44 };
static int note_lines(const char *s, int from[NOTE_LINES + 1]) {
    int n = 0, at = 0;
    while (s[at] && n < NOTE_LINES) {
        int k = kit_count(KIT_PLAIN, NOTE_PX, s + at, NOTE_W - 72), end = at + k;
        if (s[end]) { while (end > at && s[end] != ' ') end--; if (end == at) end = at + k; }
        if (end == at) break;
        from[n++] = at, at = end;
        while (s[at] == ' ') at++;
    }
    from[n] = at;
    return n;
}
static int short_note(const web *w) { return kit_hand_width(w->note, KIT.label) < WIRE_W - 200; }
box note_box(const web *w) {
    int low = (w->keys ? WIRE_KEYS_TOP : WIRE_H) - 20, from[NOTE_LINES + 1];
    if (short_note(w)) { int n = (int)kit_hand_width(w->note, KIT.label) + 90; return (box){(WIRE_W - n) / 2, low - 84, n, 88}; }
    int h = note_lines(w->note, from) * NOTE_H + 56;
    return (box){(WIRE_W - NOTE_W) / 2, low - h, NOTE_W, h};
}
static void note_draw(const web *w, paper *p) {
    box b = note_box(w);
    int from[NOTE_LINES + 1];
    if (short_note(w)) { kit_words(p, w->note, WIRE_W / 2, b.y + 44); return; }
    kit_sheet(p, b);
    for (int i = 0, n = note_lines(w->note, from); i < n; i++) {
        char s[sizeof w->note];
        snprintf(s, sizeof s, "%.*s", from[i + 1] - from[i], w->note + from[i]), kit_text(p, KIT_PLAIN, NOTE_PX, b.x + 36, b.y + 28 + i * NOTE_H, s, kit_now()->text);
    }
}

/* ---- all of it ---- */

static void middle(paper *p, const char *s, int y) { kit_text(p, KIT_PLAIN, 34, (p->w - kit_width(KIT_PLAIN, 34, s)) / 2, y, s, kit_now()->hint); }
static void offline_draw(const web *w, paper *p) {
    char s[300], fit[300];
    kit_header(p, &heads[OFFLINE]);
    kit_text(p, KIT_BOLD, 40, MARGIN, 256, "Your computer isn't connected.", kit_now()->text);
    snprintf(s, sizeof s, "It says: %s", w->reason);
    kit_fit(KIT_PLAIN, 31, w->reason[0] ? s : "Web tries again every few seconds.", try_button.x - MARGIN - 24, fit, sizeof fit), kit_text(p, KIT_PLAIN, 31, MARGIN, 312, fit, kit_now()->hint);
    kit_button(p, try_button, "Try again", KIT_FREE), kit_rule(p, 0, WIRE_W, SHELF_TOP - 6, KIT.pen_carry, 95);
}
void web_draw(ink_app *a, paper *p, box part) {
    web *w = a->me;
    if (w->shows == OFFLINE) offline_draw(w, p);
    else if (w->shows == FAVS) kit_header(p, &heads[FAVS]), favs_draw(p);
    else if (!w->have) kit_fill(p, part, kit_now()->board), middle(p, "Waiting for your computer", 640);
    else {
        paper q = *p;
        box above = {0, 0, WIRE_W, w->laid.y}, below = {0, w->laid.y + w->laid.h, WIRE_W, WIRE_H};
        if (!scrolls(w)) rows_draw(w, p, w->lift);
        else { /* bars that stay: always from the newest picture */
            inks k;
            inks_of(&k);
            for (int i = 0; i < 2; i++) {
                q.clip = box_cut(p->clip, box_cut(i ? below : above, all_of_it));
                for (int y = q.clip.y; y < q.clip.y + q.clip.h; y++) { uint8_t line[VIEW_W]; dots(&k, line, w->view + y * ROW_BYTES, 0), memcpy(p->px + (long)y * p->stride + q.clip.x, line + q.clip.x, (size_t)q.clip.w); }
            }
        }
    }
    if (w->bar) bar_draw(w, p);
    if (w->sel.is == SEL_MENU) menu_draw(w, p);
    if (w->note[0]) note_draw(w, p);
}

/* ---- where his finger is ---- */

int web_hit(web *w, int x, int y, int row, box *dark, int *which) {
    *dark = (box){0, 0, 0, 0}, *which = 0;
    if (w->sel.is == SEL_MENU) return (*which = kit_menu_hit(&(paper){.w = WIRE_W, .h = WIRE_H, .clip = all_of_it}, &w->menu, x, y, dark)) >= 0 ? HIT_MENU : HIT_NONE;
    if (w->bar ? y < STRIP : y < FOLD && x >= WIRE_W / 3 && x < WIRE_W * 2 / 3) return HIT_FOLD;
    if (w->bar && y < BAR_H + 16) {
        int i = 0;
        while (i < TOOLS - 1 && x >= tools[i].end) i++;
        if (w->keys == KEYS_ADDRESS && i) return HIT_ADDRESS;
        if (!can(w, tools[i].hit)) return HIT_NONE;
        *dark = (box){tools[i].x + 4, STRIP + 4, tools[i].end - tools[i].x - 8, BAR_H - STRIP - 10};
        return tools[i].hit;
    }
    if (w->shows == PAGE) return w->have ? HIT_PAGE : HIT_NONE;
    if (row < 0 && !kit_header_hit(&heads[w->shows], x, y, dark)) return HIT_LEAVE;
    if (w->shows == FAVS) return favs_at(x, y, dark) ? HIT_FAV : HIT_NONE;
    if (row < 0) { if (kit_hit(try_button, x, y)) return HIT_NONE; *dark = try_button; return HIT_TRY; }
    if ((*which = row / KIT.row_one) >= w->saved) return HIT_NONE;
    *dark = (box){0, *which * KIT.row_one, WIRE_W, KIT.row_one - 2};
    return HIT_ROW;
}
