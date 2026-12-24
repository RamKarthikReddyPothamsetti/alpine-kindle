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
        if (ground != k->board) kit_fill(p, b, ground);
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
enum { NAME_X = 152, NAME_ENDS = 372, DOTS = 242 }; /* the last two: so far from the right edge */
static box new_box(const terminal *t) { return (box){ink_all(t->a).w - 112, 6, 100, 96}; }
box name_box(const terminal *t) { return (box){NAME_X - 14, 12, ink_all(t->a).w - DOTS + 118 - NAME_X, 84}; }
static kit_field field_of(const terminal *t) { return (kit_field){.at = {NAME_X - 14, 12, ink_all(t->a).w - 292, 82}, .text = t->field.b ? t->work : "", .hint = "Name", .cursor = t->field.cur}; }
static void header(terminal *t, paper *p) {
    char name[SHELL_NAME + 8];
    kit_pen k = kit_take(p, 90);
    float x = 50, y = 54;
    kit_bare(p, (box){0, 0, p->w, TOP});
    kit_lines(&k, KIT_P({x + 38, y - 33}, {x, y}, {x + 40, y + 32}), 7, 1.3f, 1), kit_line(&k, KIT_P({x + 2, y}, {x + 74, y - 3}), 7, 1.3f, 1);
    k = kit_take(p, 95), kit_lines(&k, KIT_P({0, HEAD_LINE}, {400, HEAD_LINE - 2}, {(float)p->w, HEAD_LINE}), KIT.pen_carry, 1.3f, 1);
    if (t->naming) { text_read(&t->field, 0, t->field.len, t->work, t->work_room); kit_field f = field_of(t); kit_field_draw(p, &f); return; }
    kit_hand_fit(t->name[0] ? t->name : "Terminal", 42, p->w - NAME_ENDS - NAME_X, name, sizeof name), kit_hand(p, name, NAME_X, 75, 42, KIT_LEFT);
    kit_dots(p, p->w - DOTS, 54, t->many, t->at);
    if (t->many < SHELLS) k = kit_take(p, 97), kit_sign(&k, SIGN_PLUS, new_box(t).x + 50, 54);
}
static const char *const says[DOS] = {"Copy", "Ask", "Share", "Paste", "Rename", "Close"};
static kit_menu menu_of(const terminal *t, const char *tool[DOS]) {
    for (int i = 0; i < t->menu_n; i++) tool[i] = says[t->menu[i]];
    return (kit_menu){.thing = t->thing, .tool = tool, .n = t->menu_n, .w = 330, .where = t->thing.y < TOP ? NAME_X + 40 : 0};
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
    kit_bare(p, p->clip);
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
