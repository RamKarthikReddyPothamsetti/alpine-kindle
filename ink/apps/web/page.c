/* page.c: how the page lies on the glass, how it moves, and what the computer hears of that. */
#include "web.h"
#include <stdio.h>
#include <math.h>
#include <string.h>

int within(int v, int lo, int hi) { return v > hi ? (hi < lo ? lo : hi) : v < lo ? lo : v; }
box page_glass(const web *w) { return w->film.full ? (box){0, 0, w->shape.w, w->shape.h} : ink_all(w->a); }

/* ---- what stands in front of the page ---- */

int layer_y(const web *w, const layer *l) { return l->y - (w->keys == KEYS_FIELD && w->seen.cursor.where == l->number ? w->lift : 0); }
/* Between which rows of the glass the page is free of bars. A bar goes from side to side, and lies at the edge or beside another one. 1: nothing else stands in front of it */
static int between(const web *w, box *free) {
    const int high = page_glass(w).h;
    int top = 0, low = high, only = 1;
    for (int again = 0; again < w->s.layers; again++) for (int i = 0; i < w->s.layers; i++) {
        const layer *l = &w->s.layer[i];
        int y = layer_y(w, l), end = y + l->h;
        if (!layer_here(l) || l->x || l->w < w->s.wide) continue;
        if (l->kind == 0 && y <= top && end > top) top = end;
        if (l->kind == 1 && end >= low && y < low) low = y;
    }
    if (w->bar && top < BAR_H) top = BAR_H;
    if (w->keys && low > wire_keys_top(w->a->turned)) low = wire_keys_top(w->a->turned);
    for (int i = 0; i < w->s.layers; i++) { const layer *l = &w->s.layer[i]; int y = layer_y(w, l); only &= !layer_here(l) || y >= low || y + l->h <= top; }
    *free = (box){0, top, page_glass(w).w, low - top > 64 ? low - top : 64};
    return only;
}
box page_window(const web *w) { box b; between(w, &b); return b; }
static int shut(const web *w) { /* so many rows at the end of the page stay behind the bars at the bottom */
    int low = page_glass(w).h;
    for (int i = 0; i < w->s.layers; i++) { const layer *l = &w->s.layer[i]; if (layer_here(l) && l->kind == 1 && !l->x && l->w >= w->s.wide && l->y < low) low = l->y; }
    return within(page_glass(w).h - low, 0, page_glass(w).h / 2);
}
int page_last(const web *w) { box b = page_window(w); return within(w->rows - shut(w) - b.y - b.h, 0, ROW_MOST); }

/* ---- places ---- */

box glass_of(const web *w, spot s) {
    s.b.x -= w->x;
    if (!s.where) { s.b.y -= w->y; return s.b; }
    for (int i = 0; i < w->s.layers; i++) if (w->s.layer[i].number == s.where) { s.b.x += w->s.layer[i].x, s.b.y += layer_y(w, &w->s.layer[i]); return s.b; }
    return (box){0, 0, 0, 0};
}
spot spot_at(const web *w, int x, int y) {
    for (int i = w->s.layers; i-- > 0;) {
        const layer *l = &w->s.layer[i];
        box b = {l->x - w->x, layer_y(w, l), l->w, l->h};
        if (layer_here(l) && box_has(b, x, y)) return (spot){l->number, {x - b.x, y - b.y, 1, 1}};
    }
    return (spot){0, {x + w->x, y + w->y, 1, 1}};
}
void page_change(web *w, spot s) {
    if (w->shows != PAGE || w->waits || w->film.full || box_empty(s.b)) return;
    if (s.where || !w->laid.h) { ink_change(w->a, glass_of(w, s)); return; }
    int from = s.b.y - w->laid.y - w->shift, to = from + s.b.h;
    if (to > 0 && from < w->laid_rows) ink_rows(w->a, within(from, 0, from), within(to, 0, w->laid_rows));
}

/* ---- what Ink knows of it ---- */

/* Ink moves a page that is just as wide as the glass, between bars, runs freely, and has nothing in sight that his finger moves up and down by itself: such a finger would be Ink's. Nor a film: what we write
 * over it would hold the paper fast. */
static int is_inks(const web *w, box *free) {
    int only = between(w, free);
    if (w->shows != PAGE || w->a->turned || w->s.wide != WIRE_W || w->flags & IS_FLAT || !only || free->h < 200 || w->screens.step >= 1 || film_here(w)) return 0;
    for (int i = 0; i < w->many_grabs; i++) if (w->grabs[i].ways & 1 && box_cut(glass_of(w, w->grabs[i].at), *free).h > 24) return 0;
    if (w->loading < 100 && free->y < LINE_H) free->h -= LINE_H - free->y, free->y = LINE_H;
    return 1;
}
void page_lay(web *w, int all) {
    box free, old = w->laid;
    if (w->shows != PAGE || w->waits) return;
    const int x = within(w->x, 0, w->s.wide - page_window(w).w), y = within(w->y, 0, page_last(w)), was_x = w->x, was_y = w->y;
    if (!w->moving) w->x = x, w->y = y;             /* first: what is in sight hangs on it */
    const int inks = is_inks(w, &free), same = inks ? !memcmp(&free, &old, sizeof old) : !old.h;
    if (w->moving && !same) { w->lay_later = 1; return; } /* another paper would tear it from his finger */
    if (!w->moving) {
        if (w->shift || x != was_x || (y != was_y && !inks)) all = 1;
        w->shift = w->lay_later = 0;
    }
    if (!inks) {
        if (old.h) w->laid = (box){0, 0, 0, 0}, ink_paper(w->a, w->laid, 0, 0);
        if (old.h || all) ink_change(w->a, ink_all(w->a));
    } else {
        int rows = within(w->rows - shut(w) - free.y - w->shift, free.h, ROW_MOST), go = w->moving || w->y == w->a->place ? INK_STAY : w->y;
        w->laid = free;
        if (all || !same) ink_paper(w->a, free, rows, go);
        else { if (rows != w->laid_rows) ink_grow(w->a, rows); if (go != INK_STAY) ink_go(w->a, go); }
        w->laid_rows = rows;
        if (!same) ink_change(w->a, ink_all(w->a));
    }
    film_lies(w);
}

/* ---- where he is, and rows that he needs ---- */

int page_missing(const web *w, int from, int to, int down, int *a, int *b) {
    from = within(from, 0, ROW_MOST), to = within(to, 0, w->rows);
    if (down) { while (from < to && store_row(&w->s, from)) from++; *a = *b = from; while (*b < to && !store_row(&w->s, *b)) ++*b; }
    else { while (from < to && store_row(&w->s, to - 1)) to--; *a = *b = to; while (*a > from && !store_row(&w->s, *a - 1)) --*a; }
    return *a < *b;
}
int page_hole(const web *w, box *hole) {
    enum { SMALL = 200 };
    if (w->shows != PAGE || !w->have || w->waits || w->film.full) return 0;
    const box free = page_window(w);
    int a, b, n = 0;
    for (int from = w->y + free.y; page_missing(w, from, w->y + free.y + free.h, 1, &a, &b); from = b) if (b - a > n) n = b - a, *hole = (box){0, a - w->y, free.w, n};
    return n >= SMALL;
}
static void at(web *w, int speed, int how) {
    if (!how && w->told.edition == w->s.edition && w->told.y == w->y && !w->told.how) return;
    if (w->s.edition) tell(w, SAY_AT, "%u %d %d %d", w->s.edition, w->y, speed, how);
    w->told.edition = w->s.edition, w->told.y = w->y, w->told.how = how;
}
static void wants(web *w, int from, int to, int down) {
    int a, b;
    if (!w->there || !w->s.edition || !page_missing(w, from, to, down, &a, &b)) { w->want.at = 0; return; }
    if (w->want.at && a >= w->want.from && b <= w->want.to && now_ms() < w->want.at + AGAIN) return;
    w->want.times = w->want.at && a == w->want.from && b == w->want.to ? w->want.times + 1 : 0;
    if (w->want.times == LOST) { w->want.times = 0, here(w); return; } /* they were lost on the way, and the computer waits for word of them: it hears what he has */
    tell(w, SAY_WANT, "%u %d %d", w->s.edition, a, b), w->want.from = a, w->want.to = b, w->want.at = now_ms();
}
/* `end` is where it comes to rest, as far as that is known: the rows on the way there are asked for before he arrives. */
void page_moves(web *w, int y, int end) {
    if (w->waits) return;
    const double now = now_ms(), since = now - w->moved_at;
    const int runs = end != y, by = y - w->y, down = runs ? end > y : by >= 0;
    const box free = page_window(w);
    w->y = y, w->moving = 1, w->moved_at = now, w->s.near = end;
    const double speed = runs ? 1e3 * (end - y) / COAST_T : w->moving && since >= 1 ? 1e3 * by / since : 0;
    at(w, (int)fmax(-1e6, fmin(speed, 1e6)), runs ? 2 : 1), wants(w, (runs && !down ? end : y) + free.y, (runs && down ? end : y) + free.y + free.h, down), film_lies(w);
}
void page_wants(web *w) {
    const box free = page_window(w);
    if (!w->moving && !w->waits) wants(w, w->y + free.y, w->y + free.y + free.h, 1);
}
void page_rests(web *w) {
    if (w->waits) return;
    w->moving = 0, page_lay(w, 0), w->s.near = w->y, at(w, 0, 0), page_wants(w);
}

/* ---- a new page ---- */

void page_waits(web *w, int ms) { w->waits = now_ms() + ms, w->want.at = 0, film_lies(w); }
void page_comes(web *w) {
    enum { OLD = 30000 };
    const double now = now_ms(), t = w->load.finger;
    int a, b, here = !w->pinched;
    if (!w->waits) return;
    if (now_ms() < w->waits) {
        const box free = page_window(w);
        const int y = within(w->y, 0, page_last(w));
        for (int i = 0; i < w->s.layers; i++) here &= w->s.layer[i].at < 0 || layer_here(&w->s.layer[i]);
        if (!here || page_missing(w, y + free.y, y + free.y + free.h, 1, &a, &b)) return;
    }
    if (t && w->load.answer && now < t + OLD) fprintf(stderr, "web: a page, ms after his finger: answer %.0f, first rows %.0f, shown %.0f%s\n", w->load.answer - t, w->load.rows ? w->load.rows - t : 0, now - t, now < w->waits ? "" : ", not whole");
    w->load.finger = 0, w->waits = w->pinched = w->moving = 0;
    page_lay(w, 1), ink_change(w->a, ink_all(w->a)), page_rests(w);
}
void page_reveal(web *w) {
    enum { ABOVE = 16, BELOW = 24, ROOM = 48, SMALL = 200 };
    const field *f = w->comes ? &w->coming : &w->seen;
    spot c = f->cursor.b.h ? f->cursor : f->box;
    if (w->keys != KEYS_FIELD || w->shows != PAGE || w->moving || w->waits || !c.b.h) return;
    if (c.b.h > 100) c.b.h = 100;
    int was = w->lift, y = w->y;
    w->lift = 0;
    const box b = glass_of(w, c), whole = glass_of(w, f->box), free = page_window(w);
    int low = b.y + b.h, end = whole.h <= SMALL && whole.y + whole.h > low ? whole.y + whole.h : low; /* a small field is seen whole */
    if (c.where) w->lift = within(end + BELOW - wire_keys_top(w->a->turned), 0, WIRE_H);
    else if (b.y - ABOVE < free.y) y += b.y - ABOVE - free.y;
    else if (low + BELOW > free.y + free.h) y += low + ROOM - free.y - free.h;
    if (w->lift == was && y == w->y) return;
    w->y = y, page_lay(w, 0), page_rests(w), ink_change(w->a, ink_all(w->a));
}
