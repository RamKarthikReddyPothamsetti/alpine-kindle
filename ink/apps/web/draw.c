/* draw.c: what he sees, and where things are. */
#include "web.h"
#include "who.h"
#include <math.h>
#include <stdio.h>
#include <string.h>

static kit_head head(const web *w) { return (kit_head){.title = w->shows == FAVS ? "Favourites" : "Web", .who = &who, .who_x = ink_all(w->a).w - 172}; }
/* Who makes the page (his, 24 Dec 2026): a laptop, his computer, which is fast; a snail, this Kindle alone. x, y: its corner, 42 wide and 26 high. */
static void way_sign(paper *p, float x, float y, int computer) {
    kit_pen k = kit_take(p, 52);
    kit_pt house[20];
    if (computer) { kit_shape(&k, KIT_P({x + 6, y}, {x + 34, y}, {x + 34, y + 18}, {x + 6, y + 18}), 3, 0), kit_lines(&k, KIT_P({x, y + 25}, {x + 40, y + 25}), 3.6f, .6f, 1); return; }
    for (int i = 0; i < 20; i++) { float a = 2.2f - i * .62f, r = 14.f - i * .62f; house[i] = (kit_pt){x + 17 + r * cosf(a), y + 11 + r * sinf(a)}; }
    kit_lines(&k, house, 20, 3, .2f, 1);
    kit_lines(&k, KIT_P({x - 3, y + 26}, {x + 34, y + 26}, {x + 40, y + 21}, {x + 41, y + 9}), 3.6f, .4f, 1);
    kit_lines(&k, KIT_P({x + 41, y + 9}, {x + 36, y}), 2.6f, .2f, 1), kit_lines(&k, KIT_P({x + 41, y + 9}, {x + 47, y + 1}), 2.6f, .2f, 1);
}
static box try_button(const web *w) { return (box){ink_all(w->a).w - MARGIN - 250, 262, 250, 84}; }
/* The bar: where a finger finds each tool, its middle, and what it looks like. The first begins 56 from the left edge, the last ends 56 from the right one, and 32 lie between any two. */
static const struct { int hit, x, end, at, sign; } tools[] = {{HIT_BACK, 0, 120, 80, SIGN_BACK}, {HIT_FORWARD, 120, 200, 160, SIGN_FORWARD}, {HIT_ADDRESS, 200, 676, 0, SIGN_NONE}, {HIT_RELOAD, 676, 776, 722, SIGN_RELOAD},
    {HIT_SAVE, 776, 862, 819, SIGN_SAVE}, {HIT_ZOOM, 862, 946, 904, SIGN_NONE}, {HIT_COMPUTER, 946, WIRE_W, 989, SIGN_SEND}};
enum { TOOLS = sizeof tools / sizeof *tools, ADDRESS_X = 216, ADDRESS_END = 760, WIDE_X = 136, WIDE_END = 1016 };

static int can(const web *w, int hit) {
    if (hit == HIT_BACK) return 1; /* with nothing left to go back to it leaves the app */
    if (!w->there || w->shows == OFFLINE) return 0;
    if (hit == HIT_RELOAD || hit == HIT_ZOOM || hit == HIT_COMPUTER) return w->shows == PAGE;
    return hit == HIT_FORWARD ? w->flags & CAN_FORWARD : hit == HIT_SAVE ? w->shows == PAGE && w->flags & CAN_SAVE : 1;
}

/* ---- the page ---- */

/* The rows of the page (l 0) or of a layer, its corner at gx, gy. A dot of the computer's is one bit, 1 is black, in either look. Rows that are not here have the colour of the board. */
static void surface(const web *w, paper *p, const layer *l, int gx, int gy) {
    const uint8_t board = kit_now()->board, mark = kit_now()->mark, turn = w->inside_out ? 0xFF : 0;
    const int wide = l ? l->w : w->s.wide, where = l ? l->number : 0;
    uint8_t eight[256][8], line[WIRE_H + 16];
    box c = box_cut(p->clip, (box){0, 0, p->w, p->h});
    if (!l && (gx > c.x || gx + wide < c.x + c.w)) kit_fill(p, c, board);
    c = box_cut(c, l ? (box){gx, gy, wide, l->h} : (box){gx, c.y, wide, c.h});
    if (box_empty(c)) return;
    for (int b = 0; b < 256; b++) for (int i = 0; i < 8; i++) eight[b ^ turn][i] = b & 0x80 >> i ? 0 : 255;
    const int first = (c.x - gx) / 8, skip = (c.x - gx) % 8;
    for (int y = c.y; y < c.y + c.h; y++) {
        uint8_t *to = p->px + (long)y * p->stride + c.x;
        const uint8_t *row = l ? layer_row(&w->s, l, y - gy) : store_row(&w->s, y - gy);
        if (!row) { memset(to, board, (size_t)c.w); continue; }
        row += first;
        for (int i = 0; i < c.w + skip; i += 8) memcpy(line + i, eight[*row++], 8);
        memcpy(to, line + skip, (size_t)c.w);
    }
    for (int i = 0; i < w->sel.n; i++) { /* the marker lies under the words */
        box b = w->sel.box[i].b;
        if (w->sel.box[i].where != where) continue;
        b.x += gx, b.y += gy, b = box_cut(b, c);
        kit_marked(b);
        for (int y = b.y; y < b.y + b.h; y++) { uint8_t *to = p->px + (long)y * p->stride; for (int x = b.x; x < b.x + b.w; x++) if (to[x] == board) to[x] = mark; }
    }
    echo_draw(w, p, where, gx, gy);
}
/* Why there is white: in the page itself, not over it. Nothing scrolls under what lies over it. */
box white_box(const web *w) {
    if (!w->white.why[0]) return (box){0, 0, 0, 0};
    const int n = (int)kit_hand_width(w->white.why, KIT.label) + 90;
    return (box){w->x + (ink_all(w->a).w - n) / 2, w->white.row - 44, n, 88};
}
static void white_draw(const web *w, paper *p, int down) { /* down: from a row of the page to one of this paper */
    const box b = white_box(w);
    if (b.h && !box_empty(box_cut((box){b.x - w->x, b.y + down, b.w, b.h}, p->clip))) kit_words(p, w->white.why, b.x - w->x + b.w / 2, w->white.row + down);
}
void page_paint(const web *w, paper *p, int row) {
    surface(w, p, 0, -w->x, -w->y - row), white_draw(w, p, -w->y - row);
    for (int i = 0; i < w->s.layers; i++) if (layer_here(&w->s.layer[i])) surface(w, p, &w->s.layer[i], w->s.layer[i].x - w->x, layer_y(w, &w->s.layer[i]) - row);
}
static void shelf_rows(const web *w, paper *p, int from, int to) {
    if (!w->saved) kit_empty(p, (box){0, -from, p->w, 600}, "Articles you save appear here.", 0);
    for (int i = from / KIT.row_one; i < w->saved && i * KIT.row_one < to; i++) {
        char title[NAME];
        shelf_title(w->shelf[i], title, sizeof title), kit_row_draw(p, i * KIT.row_one - from, from, &(kit_row){.name = title, .last = i == w->saved - 1});
    }
}
void web_strip(ink_app *a, paper *p, int from, int to) {
    web *w = a->me;
    if (w->shows == OFFLINE) { shelf_rows(w, p, from, to); return; }
    const int top = w->laid.y + w->shift;           /* this row of the page is row 0 there */
    int here = from, end = to, a1, b1;
    if (w->waits) { ink_part(a, from, from); return; } /* the page of before is gone, and nobody shall see half of the new one */
    surface(w, p, 0, 0, -from - top), white_draw(w, p, -from - top);
    if (!page_missing(w, from + top, to + top, 1, &a1, &b1)) return;
    const box why = white_box(w);
    if (why.h && a1 == from + top && b1 == to + top) { here = within(why.y - top, from, to), ink_part(a, here, within(why.y + why.h - top, here, to)); return; }
    if (a1 > from + top) end = a1 - top;            /* the first rows of it that are here; the others are white until the computer has sent them */
    else { here = b1 - top; if (page_missing(w, b1, to + top, 1, &a1, &b1)) end = a1 - top; }
    ink_part(a, here, end);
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
    return (kit_field){.at = types ? (box){WIDE_X, STRIP, WIDE_END - WIDE_X, 56} : (box){ADDRESS_X, STRIP, ADDRESS_END - ADDRESS_X, 56}, .text = types ? w->typed : "", .hint = types ? w->shows == PAGE && w->url[0] ? w->url : "Address or search" : 0,
                       .cursor = types ? w->address.cur : -1, .state = can(w, HIT_ADDRESS) || types ? KIT_FREE : KIT_NOT};
}
/* The line under the bar, under the title of the favourites, or at the top of the glass gets thick from the left while a page comes. */
static int loading_y(const web *w) { return w->bar ? BAR_H - 5 : w->shows == FAVS ? KIT.top + 147 : LINE_H / 2; }
box loading_box(const web *w) { return (box){0, loading_y(w) - LINE_H / 2, WIRE_H, LINE_H}; }
static void loading_draw(const web *w, paper *p) {
    if (w->loading < 100) kit_rule(p, 0, p->w * (w->loading < 5 ? 5 : w->loading) / 100, loading_y(w), 9, 32);
}
static void bar_draw(web *w, paper *whole) {
    paper q = *whole, *p = &q;
    float cy = STRIP + 28;
    q.clip = box_cut(whole->clip, (box){0, 0, p->w, BAR_H});
    if (box_empty(q.clip)) return;
    kit_bare(p, (box){0, 0, p->w, BAR_H});
    kit_pen k = kit_take(p, 20);
    kit_line(&k, KIT_P({508, 22}, {536, 8}, {536, 8}, {564, 21}), 4, 1, 1); /* a tap up here folds it away */
    kit_field f = address_field(w);
    kit_field_draw(p, &f);
    for (int i = 0; i < TOOLS; i++) {
        int x = tools[i].at;
        if (w->keys == KEYS_ADDRESS && tools[i].hit != HIT_BACK) continue;
        k.seed = 21 + (unsigned)i, k.pale = !can(w, tools[i].hit);
        if (tools[i].sign) kit_sign(&k, tools[i].sign, (float)x, cy);
        else if (tools[i].hit == HIT_ZOOM) {
            int on = w->size > 200 && !k.pale;
            if (on) kit_shape(&k, KIT_P({x - 38.f, STRIP + 2}, {x + 38.f, STRIP + 2}, {x + 38.f, STRIP + 54}, {x - 38.f, STRIP + 54}), 4, 1);
            k.turned = on, kit_write(&k, "Aa", (float)x, STRIP + 44, 32, KIT_MIDDLE, 0, 1), k.turned = 0;
        }
    }
    if (w->keys != KEYS_ADDRESS) {
        char host[200], fit[200];
        host_of(w, host, sizeof host), kit_fit(KIT_PLAIN, 28, host[0] ? host : "Address or search", 400, fit, sizeof fit);
        way_sign(p, ADDRESS_X + 20, STRIP + 15, w->there && !w->alone);
        kit_text(p, KIT_PLAIN, 28, ADDRESS_X + 80, STRIP + 13, fit, host[0] && can(w, HIT_ADDRESS) ? kit_now()->text : kit_now()->hint);
    }
    kit_rule(p, 0, p->w, BAR_H - 3, 4.5f, 31), loading_draw(w, p);
}

/* ---- what lies over the page ---- */

static paper sheet(const web *w) { const box all = ink_all(w->a); return (paper){.w = all.w, .h = all.h, .clip = all}; } /* only to reckon with */
box menu_covers(const web *w) { paper p = sheet(w); return kit_menu_changed(&p, &w->menu); }
static void menu_draw(const web *w, paper *p) { /* without the ring: the marker shows already what it is about */
    paper q = *p;
    box b = kit_menu_box(p, &w->menu), t = w->menu.thing;
    if (b.y >= t.y + t.h) q.clip = box_cut(p->clip, (box){0, t.y + t.h, p->w, p->h});
    else if (b.y + b.h <= t.y) q.clip = box_cut(p->clip, (box){0, 0, p->w, t.y});
    kit_menu_draw(&q, &w->menu);
}
/* A short word is a small dark box, as everywhere; a sentence that has no room in it gets a sheet of its own, in plain type. */
enum { NOTE_W = 900, NOTE_PX = 31, NOTE_H = 44 };
int lines_of(const char *s, int px, int room, int from[NOTE_LINES + 1], int most) {
    int n = 0, at = 0;
    while (s[at] && n < most) {
        int k = kit_count(KIT_PLAIN, px, s + at, room), end = at + k;
        if (s[end]) { while (end > at && s[end] != ' ') end--; if (end == at) end = at + k; }
        if (end == at) break;
        from[n++] = at, at = end;
        while (s[at] == ' ') at++;
    }
    from[n] = at;
    return n;
}
void line_draw(paper *p, const char *s, const int *from, int px, int x, int align, int y, uint8_t ink) {
    char one[400];
    snprintf(one, sizeof one, "%.*s", from[1] - from[0], s + from[0]);
    kit_text(p, KIT_PLAIN, px, align == KIT_MIDDLE ? x - kit_width(KIT_PLAIN, px, one) / 2 : x, y, one, ink);
}
static int short_note(const web *w) { return kit_hand_width(w->note, KIT.label) < WIRE_W - 200; }
box note_box(const web *w) {
    const box all = ink_all(w->a);
    int low = (w->keys ? wire_keys_top(w->a->turned) : all.h) - 20, from[NOTE_LINES + 1];
    if (short_note(w)) { int n = (int)kit_hand_width(w->note, KIT.label) + 90; return (box){(all.w - n) / 2, low - 84, n, 88}; }
    int h = lines_of(w->note, NOTE_PX, NOTE_W - 72, from, NOTE_LINES) * NOTE_H + 56;
    return (box){(all.w - NOTE_W) / 2, low - h, NOTE_W, h};
}
static void note_draw(const web *w, paper *p) {
    box b = note_box(w);
    int from[NOTE_LINES + 1];
    if (short_note(w)) { kit_words(p, w->note, p->w / 2, b.y + 44); return; }
    kit_sheet(p, b);
    for (int i = 0, n = lines_of(w->note, NOTE_PX, NOTE_W - 72, from, NOTE_LINES); i < n; i++) line_draw(p, w->note, from + i, NOTE_PX, b.x + 36, KIT_LEFT, b.y + 28 + i * NOTE_H, kit_now()->text);
}

/* ---- all of it ---- */

static void middle(paper *p, const char *s) { /* where the page would be */
    int from[NOTE_LINES + 1];
    for (int i = 0, n = lines_of(s, 34, NOTE_W, from, NOTE_LINES); i < n; i++) line_draw(p, s, from + i, 34, p->w / 2, KIT_MIDDLE, p->h * 44 / 100 + i * 48, kit_now()->hint);
}
static void offline_draw(const web *w, paper *p) {
    kit_text(p, KIT_BOLD, 40, MARGIN, 256, "Your computer isn't connected.", kit_now()->text);
    kit_text(p, KIT_PLAIN, 31, MARGIN, 312, "Web tries again every few seconds.", kit_now()->hint);
    kit_button(p, try_button(w), "Try again", KIT_FREE), kit_rule(p, 0, p->w, SHELF_TOP - 6, KIT.pen_carry, 95);
}
void web_draw(ink_app *a, paper *p, box part) {
    web *w = a->me;
    const kit_head h = head(w);
    if (w->shows == OFFLINE) kit_header(p, &h), offline_draw(w, p);
    else if (w->film.full) kit_fill(p, part, kit_now()->board), film_draw(w, p);
    else if (w->shows == FAVS) {
        if (!w->bar) kit_header(p, &h), way_sign(p, 560, 100, w->there && !w->alone), loading_draw(w, p); /* the open bar has the arrow, the sign and the line */
        favs_draw(p);
    }
    else if (w->shows == SAYS || !w->have) kit_fill(p, part, kit_now()->board), middle(p, w->shows == SAYS ? w->says : "Waiting for your computer");
    else if (w->laid.h) for (int i = 0; i < 2; i++) { /* bars that stay above and below Ink's paper */
        paper q = *p;
        q.clip = box_cut(p->clip, i ? (box){0, w->laid.y + w->laid.h, p->w, p->h} : (box){0, 0, p->w, w->laid.y});
        if (!box_empty(q.clip)) page_paint(w, &q, 0);
    } else {
        const box free = page_window(w);
        page_paint(w, p, 0), kit_bar(p, free, w->y, page_last(w) + free.h);
        if (w->moving) ink_look(a, INK_FILM, part); /* the display moves it fast and settles it when it rests */
        film_draw(w, p);
    }
    if (w->bar && !w->film.full) bar_draw(w, p);
    else if (w->loading < 100 && (w->shows == PAGE || w->shows == SAYS) && !w->film.full) kit_bare(p, loading_box(w)), kit_rule(p, 0, p->w, LINE_H / 2, 4.5f, 31), loading_draw(w, p); /* on a ground of its own: the page may be black there */
    if (w->sel.is == SEL_MENU) menu_draw(w, p);
    if (w->note[0]) note_draw(w, p);
}

/* ---- where his finger is ---- */

int web_hit(web *w, int x, int y, int row, box *dark, int *which) {
    const paper all = sheet(w);
    *dark = (box){0, 0, 0, 0}, *which = 0;
    if (w->sel.is == SEL_MENU) return (*which = kit_menu_hit(&all, &w->menu, x, y, dark)) >= 0 ? HIT_MENU : HIT_NONE;
    if (w->film.full && film_has(w, x, y, dark)) return HIT_FILM;
    if (w->film.full) return HIT_PAGE;              /* it can't be steered: the finger is the page's */
    if (w->bar ? y < STRIP : y < FOLD && x >= all.w / 3 && x < all.w * 2 / 3) return HIT_FOLD;
    if (w->bar && y < BAR_H + 16) {
        int i = 0;
        while (i < TOOLS - 1 && x >= tools[i].end) i++;
        if (w->keys == KEYS_ADDRESS && i) return HIT_ADDRESS;
        if (!can(w, tools[i].hit)) return HIT_NONE;
        *dark = (box){tools[i].x + 4, STRIP + 4, tools[i].end - tools[i].x - 8, BAR_H - STRIP - 10};
        return tools[i].hit;
    }
    if (film_has(w, x, y, dark)) return HIT_FILM;
    if (w->shows == PAGE || w->shows == SAYS) return w->shows == PAGE && w->have ? HIT_PAGE : HIT_NONE;
    const kit_head h = head(w);
    if (row < 0 && !w->bar && !kit_header_hit(&h, x, y, dark)) return HIT_LEAVE;
    if (w->shows == FAVS) return favs_at(all.w, x, y, dark) ? HIT_FAV : HIT_NONE;
    if (row < 0) { if (kit_hit(try_button(w), x, y)) return HIT_NONE; *dark = try_button(w); return HIT_TRY; }
    if ((*which = row / KIT.row_one) >= w->saved) return HIT_NONE;
    *dark = (box){0, *which * KIT.row_one, all.w, KIT.row_one - 2};
    return HIT_ROW;
}
