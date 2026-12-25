/* draw.c: what he sees of Sketch, and where each thing is. The look of every part comes from kit/; the places of the list are those of Notes. */
#include "sketch.h"
#include "shape.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

/* ---- where things are ---- */
static int page_w(const sketch *n) { return ink_all(n->a).w; }
static int across(const sketch *n) { return page_w(n) > 1200 ? 4 : 3; }
box row_box(const sketch *n, int i) { /* the picture of this drawing, in rows of the paper: the first at the left edge, the last at the right one */
    const int m = across(n);
    return (box){KIT.edge + i % m * (page_w(n) - 2 * KIT.edge - PIC_W) / (m - 1), HUNG_TOP + i / m * HUNG_H, PIC_W, PIC_H};
}
box sketch_window(const sketch *n) { int y = TOP + (n->line[0] ? LINE_H : 0); return (box){0, y, page_w(n), ink_all(n->a).h - y}; }
int  sketch_rows(const sketch *n) { int m = across(n), rows = (n->many + m - 1) / m * HUNG_H, h = sketch_window(n).h; return rows > h ? rows : h; }
/* The drawing is never turned nor made smaller: it lies on every page as it is in its file, dot for dot. */
box canvas_lies(const sketch *n) { return n->a->turned ? (box){ASIDE, n->low ? BAR - LOWER : BAR, CANVAS_W, CANVAS_H} : (box){0, BAR, CANVAS_W, CANVAS_H}; }
box canvas_seen(const sketch *n) { return box_cut(canvas_lies(n), (box){0, BAR, page_w(n), ink_all(n->a).h - BAR}); }
box words_box(const sketch *n) { box c = canvas_seen(n); return (box){c.x + 80, c.y + 20, c.w - 160, 120}; }
static int bar_parts(const sketch *n) { return n->a->turned ? BAR_PARTS : BAR_END; }
box bar_box(const sketch *n, int part) {
    static const short x[BAR_MORE] = {12, 134, 222, 310, 398, 560, 648};
    if (part == BAR_END) return (box){page_w(n) - 420, 12, 264, 80};
    return (box){part == BAR_MORE ? page_w(n) - 132 : x[part], 12, 80, 80};
}
static box line_button(const sketch *n) { return (box){page_w(n) - 226, TOP, 170, LINE_H - 2}; }
static kit_ask question(const sketch *n) { return (kit_ask){.thing = n->menu.thing}; }
box menu_covers(const sketch *n) {
    paper pg = page_paper(n->a, ink_all(n->a).h);
    kit_ask q = question(n);
    return n->asks ? kit_ask_changed(&pg, &q) : kit_menu_changed(&pg, &n->menu);
}

static kit_head head(const sketch *n) { return (kit_head){.title = "Sketches", .tool = {0, 0, "+ New drawing"}, .w = page_w(n)}; }

int sketch_hit(sketch *n, int x, int y, int row, box *dark, int *which) {
    paper pg = page_paper(n->a, ink_all(n->a).h);
    *dark = (box){0, 0, 0, 0}, *which = -1;
    if (n->asks) { kit_ask q = question(n); return kit_ask_hit(&pg, &q, x, y, dark) == 1 ? HIT_YES : HIT_NO; } /* beside it is no, too */
    if (n->menu_n) {
        if ((*which = kit_menu_hit(&pg, &n->menu, x, y, dark)) >= 0) return HIT_MENU;
        return HIT_NONE;
    }
    if (n->page == LIST) {
        if (row < 0) {
            kit_head h = head(n);
            if (n->line[0] && n->gone[0] && !kit_hit(line_button(n), x, y)) { *dark = line_button(n); return HIT_UNDO_REMOVE; }
            if (y >= TOP) return HIT_NONE;
            int part = kit_header_hit(&h, x, y, dark);
            return part == 0 ? HIT_BACK : part == 3 ? HIT_NEW : HIT_NONE;
        }
        const int m = across(n), side = x * m / page_w(n), i = row / HUNG_H * m + (side < 0 ? 0 : side >= m ? m - 1 : side);
        if (i < 0 || i >= n->many) return HIT_NONE;
        *which = i, *dark = row_box(n, i);
        return HIT_ROW;
    }
    if (y >= BAR) return box_has(canvas_seen(n), x, y) ? HIT_CANVAS : HIT_NONE;
    box b[BAR_PARTS];
    for (int i = 0; i < bar_parts(n); i++) b[i] = bar_box(n, i);
    int part = kit_nearest(b, bar_parts(n), x, y), can = canvas_can(n->c);
    if (part < 0 || (part == BAR_UNDO && !(can & CAN_UNDO)) || (part == BAR_REDO && !(can & CAN_REDO))) return HIT_NONE;
    *which = part, *dark = b[part];
    return part == BAR_BACK ? HIT_BACK : HIT_BAR;
}

/* ---- the bar of an open drawing ---- */
static void arrow(kit_pen *k, float x, float y, int redo) { /* the signs of Notes' header */
    float s = redo ? -1 : 1;
    kit_line(k, KIT_P({x + s * 4, y + 21}, {x + s * 21, y + 12}, {x + s * 19, y - 5}, {x + s * 2, y - 10}, {x - s * 20, y - 9}), 5, .8f, 1);
    kit_lines(k, KIT_P({x - s * 8, y - 23}, {x - s * 22, y - 9}, {x - s * 7, y + 4}), 5, .8f, 1);
}
static void tool_draw(paper *p, box b, int part, int on, int pale) {
    const box front = kit_front(b, kit_deep(b.h));
    const float mx = front.x + front.w / 2.f, my = front.y + front.h / 2.f;
    kit_pen k = kit_take(p, 200 + (unsigned)part);
    k.pale = pale;
    kit_block(&k, b, kit_deep(b.h), KIT.pen_button * .9f, on), k.turned = on;
    if (part >= BAR_FINE && part <= BAR_MARKER) kit_disc(&k, mx, my, part == BAR_FINE ? 4.f : part == BAR_PEN ? 8.f : 14.f, 1);
    else if (part == BAR_ERASER) kit_shape(&k, KIT_P({mx - 25, my + 2}, {mx - 4, my - 17}, {mx + 25, my - 2}, {mx + 5, my + 18}), 4, -1), kit_lines(&k, KIT_P({mx - 11, my - 10}, {mx + 11, my + 10}), 3.5f, .8f, 1);
    else if (part == BAR_MORE) for (int i = -1; i <= 1; i++) kit_disc(&k, mx + 20 * i, my, 4, 1);
    else arrow(&k, mx, my, part == BAR_REDO);
}
static void bar_draw(const sketch *n, paper *p) {
    int can = canvas_can(n->c);
    for (int i = 0; i < bar_parts(n); i++) {
        if (i == BAR_BACK) kit_symbol(p, bar_box(n, i), SIGN_BACK, KIT_FREE);
        else if (i == BAR_END) kit_button(p, bar_box(n, i), n->low ? "Upper part" : "Lower part", KIT_FREE);
        else tool_draw(p, bar_box(n, i), i, i - BAR_FINE == n->tool, (i == BAR_UNDO && !(can & CAN_UNDO)) || (i == BAR_REDO && !(can & CAN_REDO)));
    }
    kit_pen k = kit_take(p, 95);
    kit_lines(&k, KIT_P({-9, BAR - 6.f}, {p->w + 9.f, BAR - 6.f}), KIT.pen_carry, 1.3f, 1);
}

/* ---- the drawing ---- */
static void canvas_draw(const sketch *n, paper *p, box part) {
    box at = canvas_lies(n);
    paper sheet = *p; /* as wide as the drawing, and it begins where the drawing begins */
    sheet.px += at.x, sheet.w = at.w, sheet.clip = (box){part.x - at.x, part.y, part.w, part.h};
    canvas_show(n->c, &sheet, at.y, n->a->dark);
}
static void edge_draw(const sketch *n, paper *p) { /* beside it and below its end he cannot draw: a line shows where that is */
    box at = canvas_lies(n);
    float x0 = at.x - 5.f, x1 = at.x + at.w + 4.f, end = at.y + at.h + 4.f;
    paper below = *p; /* not over the tools */
    below.clip = box_cut(p->clip, (box){0, BAR, p->w, p->h - BAR});
    kit_pen k = kit_take(&below, 96);
    kit_lines(&k, KIT_P({x0, 0}, {x0, end}, {x1, end}, {x1, 0}), KIT.pen_part, 0, 1);
}

/* ---- the list ---- */
static void when_words(char *out, size_t room, time_t t, time_t now) { /* as in Notes */
    struct tm a, b, c;
    time_t was = now - 86400;
    localtime_r(&t, &a), localtime_r(&now, &b), localtime_r(&was, &c);
    if (a.tm_year == b.tm_year && a.tm_yday == b.tm_yday) strftime(out, room, "today, %H:%M", &a);
    else if (a.tm_year == c.tm_year && a.tm_yday == c.tm_yday) snprintf(out, room, "yesterday");
    else strftime(out, room, "%-d %b", &a);
}
static const uint8_t *hung(sketch *n, const store_item *it) { /* its picture, from memory if it has not changed */
    int old = 0;
    for (int i = 0; i < HUNG; i++) {
        if (n->hung[i].dots && n->hung[i].time == it->time && !strcmp(n->hung[i].file, it->file)) return n->hung[i].used = ++n->uses, n->hung[i].dots;
        if (n->hung[i].used < n->hung[old].used) old = i;
    }
    if (!n->hung[old].dots && !(n->hung[old].dots = malloc(PIC_W * PIC_H))) return 0;
    snprintf(n->hung[old].file, sizeof n->hung[old].file, "%s", it->file), n->hung[old].time = it->time, n->hung[old].used = ++n->uses;
    store_picture(&n->st, n->dir, it->file, n->hung[old].dots, PIC_W, PIC_H); /* one that cannot be read stays white */
    return n->hung[old].dots;
}
void sketch_strip(ink_app *a, paper *p, int from, int to) {
    sketch *n = a->me;
    time_t now = time(0);
    if (!n->many) kit_empty(p, (box){0, -from, p->w, 600}, "No drawings yet. Tap + New drawing to start one.", 0);
    for (int i = 0; i < n->many; i++) {
        const store_item *it = &n->item[i];
        const box all = row_box(n, i), b = {all.x, all.y - from, all.w, all.h}, c = box_cut(p->clip, (box){0, 0, p->w, p->h});
        char when[40];
        if (all.y - HUNG_TOP >= to) break;
        if (all.y - HUNG_TOP + HUNG_H <= from) continue;
        kit_pen k = kit_take(p, 40 + (unsigned)(it->time % 900)); /* it hangs on a nail, as in Illusions */
        kit_lines(&k, KIT_P({b.x + b.w * .2f, b.y - 6}, {b.x + b.w * .5f, b.y - 44}, {b.x + b.w * .8f, b.y - 6}), 3.4f, .6f, 1), kit_disc(&k, b.x + b.w * .5f, b.y - 45, 6, 1);
        const box in = box_cut(b, c);
        const uint8_t *dots = box_empty(in) ? 0 : hung(n, it), turn = kit_now()->board == 0 ? 255 : 0;
        for (int y = in.y; y < in.y + in.h; y++) for (int x = in.x; x < in.x + in.w; x++) p->px[(long)y * p->stride + x] = (uint8_t)((dots ? dots[(y - b.y) * PIC_W + x - b.x] : 255) ^ turn);
        kit_frame(p, b);
        when_words(when, sizeof when, (time_t)it->time, now), kit_hand(p, when, b.x + b.w / 2.f, b.y + b.h + 44, 28, KIT_MIDDLE);
    }
}

/* ---- both ---- */
void sketch_draw(ink_app *a, paper *p, box part) {
    sketch *n = a->me;
    if (n->page == LIST) {
        box w = sketch_window(n);
        if (part.y < TOP) { kit_head h = head(n); kit_header(p, &h); }
        if (n->line[0] && part.y < w.y && part.y + part.h > TOP) {
            kit_says(p, (box){0, TOP, p->w, LINE_H}, n->line, p->w - 2 * KIT.edge - (n->gone[0] ? 190 : 0));
            if (n->gone[0]) kit_button(p, line_button(n), "Undo", KIT_FREE);
        }
    } else {
        box bar = box_cut(part, (box){0, 0, p->w, BAR}), canvas = box_cut(part, canvas_seen(n)), words = words_box(n);
        if (!box_empty(bar)) bar_draw(n, p);
        if (!box_empty(canvas)) {
            if (!n->squares) kit_bare(p, canvas);
            canvas_draw(n, p, canvas);
            if (n->film_until) ink_look(a, INK_FILM, canvas); /* a line is being drawn, or was just now: the display moves it fast and settles it when it rests */
        }
        if (a->turned && part.w > canvas.w) edge_draw(n, p);
        if (n->line[0] && !box_empty(box_cut(part, words))) kit_words(p, n->line, words.x + words.w / 2, words.y + 60);
    }
    if (n->asks) { kit_ask q = question(n); kit_ask_draw(p, &q); }
    else if (n->menu_n) kit_menu_draw(p, &n->menu);
}
