/* draw.c: what the Terminal looks like. White without squares: letters stand close here. */
#include "terminal.h"
#include "lines.h"
#include <stdio.h>
#include <string.h>

/* ---- one place, one line ---- */

char *letter_put(char *o, uint32_t c) {
    if (c < 0x80) *o++ = (char)c;
    else if (c < 0x800) *o++ = (char)(0xC0 | c >> 6), *o++ = (char)(0x80 | (c & 63));
    else if (c < 0x10000) *o++ = (char)(0xE0 | c >> 12), *o++ = (char)(0x80 | (c >> 6 & 63)), *o++ = (char)(0x80 | (c & 63));
    else *o++ = (char)(0xF0 | c >> 18), *o++ = (char)(0x80 | (c >> 12 & 63)), *o++ = (char)(0x80 | (c >> 6 & 63)), *o++ = (char)(0x80 | (c & 63));
    *o = 0;
    return o;
}
/* Frames and blocks have to meet the next line, and the font's own are as high as the letters. */
static int drawn(paper *p, uint32_t c, box b, uint8_t ink) {
    static const uint8_t quarter[10] = {4, 8, 1, 13, 9, 7, 11, 2, 6, 14}; /* U+2596 on: 1 top left, 2 top right, 4 bottom left, 8 bottom right */
    int a = c >= 0x2500 && c < 0x2580 ? line_arms[c - 0x2500] : 0, mx = b.x + b.w / 2, my = b.y + b.h / 2, w = b.w / 2, h = b.h / 2;
    if (a) {
        for (int i = 0; i < 4; i++) {
            int t = (a >> 2 * i & 3) * 2, o = t / 2; /* how thick */
            if (!t) continue;
            if (i % 2) kit_fill(p, (box){i == 1 ? mx - 1 : b.x, my - o, i == 1 ? b.x + b.w - mx + 1 : mx - b.x + 1, t}, ink);
            else kit_fill(p, (box){mx - o, i ? my - 1 : b.y, t, i ? b.y + b.h - my + 1 : my - b.y + 1}, ink);
        }
        return 1;
    }
    if (c == 0x2580) kit_fill(p, (box){b.x, b.y, b.w, h}, ink);
    else if (c >= 0x2581 && c <= 0x2588) { int n = b.h * (int)(c - 0x2580) / 8; kit_fill(p, (box){b.x, b.y + b.h - n, b.w, n}, ink); }
    else if (c >= 0x2589 && c <= 0x258F) kit_fill(p, (box){b.x, b.y, b.w * (int)(0x2590 - c) / 8, b.h}, ink);
    else if (c == 0x2590) kit_fill(p, (box){mx, b.y, b.x + b.w - mx, b.h}, ink);
    else if (c >= 0x2591 && c <= 0x2593) kit_fill(p, b, c == 0x2591 ? kit_now()->mark : kit_now()->hint);
    else if (c >= 0x2596 && c <= 0x259F) { for (int i = 0; i < 4; i++) if (quarter[c - 0x2596] >> i & 1) kit_fill(p, (box){i & 1 ? mx : b.x, i & 2 ? my : b.y, i & 1 ? b.w - w : w, i & 2 ? b.h - h : h}, ink); }
    else return 0;
    return 1;
}
enum { STYLE = CELL_BOLD | CELL_UNDER | CELL_STRIKE | CELL_INVERSE | CELL_PALE | CELL_FILL };
/* A line, with everything between mark_a and mark_b marked. Plain letters that look alike are drawn together. */
static void line_draw(paper *p, int y, const cell *l, int cols, int mark_a, int mark_b) {
    const kit_look *k = kit_now();
    char s[4 * COLS + 1];
    for (int i = 0, n; i < cols; i += n) {
        uint32_t style = l[i].c & STYLE, c = l[i].c & CELL_LETTER;
        int marked = i >= mark_a && i < mark_b, alone = c > 126 || l[i].more, wide = 1 + !!(l[i].c & CELL_WIDE);
        for (n = 1; i + n < cols; n++) {
            const cell *q = &l[i + n];
            uint32_t d = q->c & CELL_LETTER;
            if ((q->c & STYLE) != style || (i + n >= mark_a && i + n < mark_b) != marked || (alone ? !(q->c & CELL_TAIL) : d > 126 || q->more || (q->c & CELL_TAIL))) break;
        }
        box b = {LEFT + i * CELL_W, y, n * CELL_W, LINE_H};
        uint8_t ink = style & CELL_PALE ? k->hint : k->text, ground = style & CELL_FILL ? k->mark : k->board;
        if (style & CELL_INVERSE) { uint8_t t = ink; ink = style & CELL_FILL ? k->text : ground, ground = style & CELL_FILL ? k->mark : t; } /* on grey both ways round look the same: black on grey can be read, grey on black hardly */
        if (marked) ink = k->text, ground = k->mark;
        if (marked) kit_mark(p, b); /* one dot in four: the words on it can be read */
        else if (ground != k->board) kit_fill(p, b, ground);
        if (alone) {
            box one = {b.x, y, wide * CELL_W, LINE_H};
            if (!drawn(p, c, one, ink)) {
                paper q = *p;
                char *e = letter_put(s, c);
                if (l[i].more) letter_put(e, l[i].more);
                q.clip = box_cut(p->clip, one);
                int w = kit_width(KIT_MONO, PX, s);
                kit_text(&q, KIT_MONO, PX, one.x + (one.w - w) / 2, y + 3, s, ink);
                if (style & CELL_BOLD) kit_text(&q, KIT_MONO, PX, one.x + (one.w - w) / 2 + 1, y + 3, s, ink);
            }
        } else {
            int any = 0;
            for (int j = 0; j < n; j++) { uint32_t d = l[i + j].c & CELL_LETTER; s[j] = (char)(d ? d : ' '), any |= d != 0; }
            s[n] = 0;
            if (any) kit_text(p, KIT_MONO, PX, b.x, y + 3, s, ink);
            if (any && style & CELL_BOLD) kit_text(p, KIT_MONO, PX, b.x + 1, y + 3, s, ink); /* there is no bold one of this type */
        }
        if (style & CELL_UNDER) kit_fill(p, (box){b.x, y + LINE_H - 4, b.w, 2}, ink);
        if (style & CELL_STRIKE) kit_fill(p, (box){b.x, y + LINE_H / 2, b.w, 2}, ink);
    }
}

/* ---- the header, and what lies over the page ---- */

box window_box(const terminal *t) { return (box){0, TOP, ink_all(t->a).w, t->rows * LINE_H}; }
static const box back_box = {16, 6, 120, 96};
/* The Terminal is a monitor, seen from the same corner as everything else: the page is its glass, and the name and the plus stand on it as blocks. It costs no letter: 80 still fit in a line. */
enum { TAB_X = 150, TAB_ENDS = 132, TAB_Y = 14, TAB_H = 90, SIDE = 8, CUBE = 44 }; /* TAB_ENDS: so far from the right edge */
static box new_box(const terminal *t) { return (box){ink_all(t->a).w - 112, TAB_Y, 90, TAB_H}; }
box name_box(const terminal *t) { return (box){TAB_X, TAB_Y, ink_all(t->a).w - TAB_ENDS - TAB_X, TAB_H}; }
static kit_field field_of(const terminal *t) { return (kit_field){.at = {TAB_X, TAB_Y, ink_all(t->a).w - TAB_ENDS - TAB_X, TAB_H - 4}, .text = t->field.b ? t->work : "", .hint = "Name", .cursor = t->field.cur}; }
static void sides(paper *p, int y, int h) { /* the two edges of the monitor beside the lines: straight, so that nothing shows where one strip ends */
    const uint8_t ink = kit_now()->line;
    kit_fill(p, (box){3, y, 4, h}, ink), kit_fill(p, (box){p->w - 2 - SIDE, y, SIDE, h}, ink);
}
static void header(terminal *t, paper *p) {
    kit_pen k = kit_take(p, 90);
    const float r = p->w - 2.f - SIDE, end = p->w - 2.f;
    kit_bare(p, (box){0, 0, p->w, TOP}), kit_back(p, 40, 60);
    k = kit_take(p, 95);
    kit_shape(&k, KIT_P({12, 113}, {26, 104}, {end - 9, 104}, {end - 9, 110}, {end - 1, 110}, {end - 1, TOP + 4}, {r + 1, TOP + 4}, {r + 1, 118}, {r - 6, 118}, {r - 6, 113}), 1.5f, 1); /* its top */
    kit_lines(&k, KIT_P({r - 6, 113}, {12, 113}, {12, 118}, {5, 118}, {5, TOP + 4}), 4, .5f, 1);
    if (t->naming) { text_read(&t->field, 0, t->field.len, t->work, t->work_room); kit_field f = field_of(t); kit_field_draw(p, &f); return; }
    const box tab = name_box(t), f = kit_front(tab, kit_deep(tab.h));
    const int cubes = t->many > 1 ? t->many * CUBE : 0;
    k = kit_take(p, 96), kit_block(&k, tab, kit_deep(tab.h), KIT.pen_button * .9f, 0);
    kit_title(p, t->name[0] ? t->name : "Terminal", f.x + 26, f.y + f.h / 2 + 17, 42, f.w - 60 - cubes, KIT_LEFT);
    kit_dots(p, f.x + f.w - 22 - cubes / 2, f.y + f.h / 2, t->many, t->at);
    if (t->many < SHELLS) kit_symbol(p, new_box(t), SIGN_PLUS, KIT_FREE);
}
static void foot(paper *p, int y, int end) { /* below the last line */
    kit_pen k = kit_take(p, 97);
    const float r = p->w - 2.f - SIDE, out = p->w - 3.f, a = y - 2.f, b = end - y >= 30 ? end - 7.f : y + 9.f;
    kit_shape(&k, KIT_P({r + 1, a}, {out, a}, {out, b - 15}, {out - 8, b - 15}, {out - 8, b - 8}, {r - 6, b}, {r - 6, b - 7}, {r + 1, b - 7}), 1.5f, 1);
    kit_lines(&k, KIT_P({5, a}, {5, b - 7}, {12, b - 7}, {12, b}, {r - 6, b}, {r - 6, b - 7}, {r + 1, b - 7}), 4, .5f, 1);
    if (end - y < 30) return;
    kit_lines(&k, KIT_P({7, y + 4.f}, {r, y + 4.f}), 3, .5f, 1), kit_fill(p, (box){p->w - 70, y + 13, 24, 8}, kit_now()->line); /* its chin, and the button in it */
}
static const char *const says[DOS] = {"Copy", "Ask", "Share", "Paste", "Rename", "Close"};
static kit_menu menu_of(const terminal *t, const char *tool[DOS]) {
    for (int i = 0; i < t->menu_n; i++) tool[i] = says[t->menu[i]];
    return (kit_menu){.thing = t->thing, .tool = tool, .n = t->menu_n, .w = 330, .where = t->thing.y < TOP ? TAB_X + 60 : 0};
}
static kit_ask ask_of(const terminal *t) { return (kit_ask){.thing = t->thing, .question = "End what is running?", .yes = "Close"}; }
static paper glass(const terminal *t) { paper p = page_paper(t->a, ink_free(t->a).h); return p.clip = ink_all(t->a), p; }
box over_box(const terminal *t) {
    const char *tool[DOS];
    paper g = glass(t);
    kit_menu m = menu_of(t, tool);
    kit_ask q = ask_of(t);
    return t->asks ? kit_ask_changed(&g, &q) : t->menu_n ? kit_menu_changed(&g, &m) : (box){0, 0, 0, 0};
}
static void over(terminal *t, paper *p) {
    const char *tool[DOS];
    paper q = glass(t);
    q.px = p->px, q.clip = p->clip;
    if (t->asks) { kit_ask a = ask_of(t); kit_ask_draw(&q, &a); }
    else if (t->menu_n) {
        kit_menu m = menu_of(t, tool);
        box all = q.clip, b = kit_menu_box(&q, &m), thing = t->thing;
        if (thing.y >= TOP) q.clip = box_cut(all, b.y > thing.y ? (box){0, thing.y + thing.h, q.w, q.h} : (box){0, 0, q.w, thing.y}); /* no ring around marked words: the grey shows what is meant */
        kit_menu_draw(&q, &m), q.clip = all;
    }
}

/* ---- both ---- */

const cell *line_at(const terminal *t, int64_t n) {
    const shell_view *v = shell_now(t);
    static const cell none[COLS];
    if (n >= t->hist) return n < t->hist + t->rows ? t->line[n - t->hist] : none;
    return v && n >= 0 ? v->line[n % LINES] : none;
}
void terminal_strip(ink_app *a, paper *p, int from, int to) {
    terminal *t = a->me;
    kit_bare(p, p->clip), sides(p, 0, to - from);
    for (int r = from / LINE_H; r * LINE_H < to; r++) {
        int64_t n = t->base + r, start = n * t->cols;
        if (n >= line_end(t)) break;
        line_draw(p, r * LINE_H - from, line_at(t, n), t->cols, t->mark_a > start ? (int)(t->mark_a - start < t->cols ? t->mark_a - start : t->cols) : 0, t->mark_b > start ? (int)(t->mark_b - start < t->cols ? t->mark_b - start : t->cols) : 0);
    }
    if (t->word_until) kit_words(p, "Copied", t->thing.x + t->thing.w / 2, t->thing.y + t->thing.h / 2 - TOP + a->place - from);
    if (!t->film) return;
    int64_t f = t->base + from / LINE_H, e = t->base + (to + LINE_H - 1) / LINE_H;
    ink_look(a, INK_FILM, p->clip);
    if (t->film_from >= t->film_to) t->film_from = f, t->film_to = e;
    if (f < t->film_from) t->film_from = f;
    if (e > t->film_to) t->film_to = e;
}
void terminal_draw(ink_app *a, paper *p, box part) {
    terminal *t = a->me;
    box w = window_box(t);
    int end = w.y + w.h;
    kit_bare(p, box_cut(part, (box){0, end, p->w, p->h - end})); /* in between is the paper */
    if (part.y < TOP) header(t, p);
    if (t->rows) foot(p, end, ink_free(a).h);
    if (!t->share || t->sock < 0) kit_empty(p, (box){0, 260, p->w, 600}, "Nothing is running here. Tap to start a new terminal.", 0);
    over(t, p);
}
int terminal_hit(terminal *t, int x, int y, box *dark, int *which) {
    const char *tool[DOS];
    paper g = glass(t);
    int n;
    *which = 0, *dark = (box){0, 0, 0, 0};
    if (t->asks) { kit_ask q = ask_of(t); n = kit_ask_hit(&g, &q, x, y, dark); return n == 1 ? HIT_YES : HIT_NO; }
    if (t->menu_n) { kit_menu m = menu_of(t, tool); return (*which = kit_menu_hit(&g, &m, x, y, dark)) < 0 ? HIT_NONE : HIT_MENU; }
    if (box_has(back_box, x, y)) { *dark = back_box; return HIT_BACK; }
    if (t->many < SHELLS && !t->naming && box_has(new_box(t), x, y)) { *dark = new_box(t); return HIT_NEW; }
    if (y < TOP) return x < new_box(t).x ? HIT_NAME : HIT_NONE;
    return HIT_PAGE;
}
