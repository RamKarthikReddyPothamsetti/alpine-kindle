/* draw.c: what he sees of Sketch, and where each thing is. The look of every part comes from kit/; the places of the list are those of Notes. */
#include "sketch.h"
#include "shape.h"
#include <stdio.h>
#include <string.h>
#include <time.h>

/* ---- where things are ---- */
static int page_w(const sketch *n) { return ink_all(n->a).w; }
box row_box(const sketch *n, int i) { return (box){0, LIST_PAD + i * KIT.row_two, page_w(n), KIT.row_two}; }
box sketch_window(const sketch *n) { int y = TOP + (n->line[0] ? LINE_H : 0); return (box){0, y, page_w(n), ink_all(n->a).h - y}; }
int  sketch_rows(const sketch *n) { int rows = LIST_PAD + n->many * KIT.row_two, h = sketch_window(n).h; return rows > h ? rows : h; }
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
        int i = (row - LIST_PAD) / KIT.row_two;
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
    float x = b.x, y = b.y, w = b.w, h = b.h, mx = x + w / 2, my = y + h / 2;
    kit_pen k = kit_take(p, 200 + (unsigned)part);
    k.pale = pale;
    kit_shape(&k, KIT_P({x, y + 1}, {x + w - 1, y}, {x + w, y + h - 1}, {x + 1, y + h}), KIT.pen_button, on), k.turned = on;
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
    kit_lines(&k, KIT_P({0, BAR - 6.f}, {400, BAR - 8.f}, {(float)p->w, BAR - 6.f}), KIT.pen_part, 1.3f, 1);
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
static void thumb_put(const sketch *n, paper *p, int x, int y, const char *file) { /* its picture, framed */
    uint8_t t[THUMB_W * THUMB_H];
    int have = !store_thumb(n->dir, file, t), dark = kit_now()->board == 0;
    box c = box_cut(p->clip, (box){0, 0, p->w, p->h});
    for (int j = 0; j < THUMB_H; j++) {
        if (y + j < c.y || y + j >= c.y + c.h) continue;
        uint8_t *row = p->px + (long)(y + j) * p->stride + x;
        for (int i = 0; i < THUMB_W; i++) if (x + i >= c.x && x + i < c.x + c.w) row[i] = (uint8_t)(have ? (dark ? 255 - t[j * THUMB_W + i] : t[j * THUMB_W + i]) : kit_now()->board);
    }
    float X = x, Y = y, W = THUMB_W, H = THUMB_H;
    kit_pen k = kit_take(p, 31);
    kit_shape(&k, KIT_P({X - 4, Y - 3}, {X + W + 3, Y - 4}, {X + W + 4, Y + H + 3}, {X - 3, Y + H + 4}), KIT.pen_part, -1);
}
void sketch_strip(ink_app *a, paper *p, int from, int to) {
    sketch *n = a->me;
    static const uint8_t nothing[2];
    static const kit_pic no_pic = {0, 0, 0, 0, nothing}; /* moves the words aside: the place is for the picture of the drawing */
    time_t now = time(0);
    if (!n->many) kit_empty(p, (box){0, -from, p->w, 600}, "No drawings yet. Tap + New drawing to start one.", 0);
    for (int i = (from - LIST_PAD) / KIT.row_two; i < n->many && row_box(n, i).y < to; i++) {
        const store_item *it = &n->item[i];
        char when[40];
        int y = row_box(n, i).y - from;
        when_words(when, sizeof when, (time_t)it->time, now);
        kit_row r = {.name = "Drawing", .second = it->flags & STORE_OLD ? "Copied from your earlier Sketch" : "", .right = when, .last = i == n->many - 1, .pic = &no_pic};
        kit_row_draw(p, y, from, &r);
        thumb_put(n, p, KIT.picture_x - THUMB_W / 2, y + (KIT.row_two - THUMB_H) / 2 - 3, it->file);
    }
}

/* ---- both ---- */
void sketch_draw(ink_app *a, paper *p, box part) {
    sketch *n = a->me;
    if (n->page == LIST) {
        box w = sketch_window(n);
        if (part.y < TOP) { kit_head h = head(n); kit_header(p, &h); }
        if (n->line[0] && part.y < w.y && part.y + part.h > TOP) {
            kit_bare(p, (box){0, TOP, p->w, LINE_H}), kit_text(p, KIT_BOLD, 30, 56, TOP + 10, n->line, kit_now()->text);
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
