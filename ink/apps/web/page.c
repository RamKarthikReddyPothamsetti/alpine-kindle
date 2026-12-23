/* page.c: the rows of the page, and how the page lies on the glass (web.h explains the ways to count). */
#include "web.h"
#include <string.h>

static int within(int v, int lo, int hi) { return v > hi ? (hi < lo ? lo : hi) : v < lo ? lo : v; }
static int last_place(const place *p) { return p->l > VIEW_H ? p->l - VIEW_H : 0; }
int scrolls(const web *w) { return w->shows == PAGE && w->have && w->at.l > 0 && w->scale <= 100; }
int page_top(const web *w) { return scrolls(w) ? w->laid.y : w->bar ? BAR_H : 0; }
int page_low(const web *w) { return scrolls(w) ? w->laid.y + w->laid.h : w->keys ? WIRE_KEYS_TOP : VIEW_H; }
int page_first(const web *w) { return scrolls(w) ? w->a->place : w->lift; }
int page_place(const web *w) { return scrolls(w) ? within(w->a->place, 0, last_place(&w->at)) : 0; }
int page_y(const web *w, int y) { return within(y + page_first(w) - page_place(w), 0, VIEW_H - 1); }
int page_stands(const web *w, int y) { return w->scale <= 100 && (y < w->stand_t || y >= VIEW_H - w->stand_b); }

/* ---- the rows ---- */

const uint8_t *page_row(const web *w, int row) { return row >= 0 && w->row_is[row % STORE] == row ? w->row[row % STORE] : 0; }
int page_has(const web *w, int from, int to) { for (; from < to; from++) if (!page_row(w, from)) return 0; return 1; }
void page_forget(web *w) { memset(w->row_is, -1, sizeof w->row_is); }
/* Keeps so many rows of the page from here on, and tells Ink which of them look different now. */
static void keep(web *w, int row, const uint8_t *dots, int many) {
    int from = 0, to = 0;
    for (int i = 0; i < many; i++, dots += ROW_BYTES) {
        const uint8_t *was = page_row(w, row + i);
        if (was && !memcmp(was, dots, ROW_BYTES)) continue;
        if (!to) from = row + i;
        to = row + i + 1;
        memcpy(w->row[(row + i) % STORE], dots, ROW_BYTES), w->row_is[(row + i) % STORE] = row + i;
    }
    if (to && w->laid.h && to > w->laid.y) ink_rows(w->a, within(from - w->laid.y, 0, from), to - w->laid.y);
}
static void keep_view(web *w) { keep(w, w->at.p + w->at.t, w->view + w->at.t * ROW_BYTES, VIEW_H - w->at.t - w->at.b); } /* what bars cover is not known */

/* ---- the paper ---- */

static box window(const web *w) {
    int top = w->bar && w->at.t < BAR_H ? BAR_H : w->at.t, low = w->keys ? WIRE_KEYS_TOP : VIEW_H - w->at.b;
    return (box){0, top, WIRE_W, low - top > 64 ? low - top : 64};
}
void page_lay(web *w, int go, int all) {
    if (w->shows == OFFLINE) return; /* its paper is that of shelf.c */
    if (!scrolls(w)) {
        if (w->laid.h) ink_paper(w->a, (box){0, 0, 0, 0}, 0, 0), ink_change(w->a, ink_all(w->a));
        w->laid = (box){0, 0, 0, 0}, w->lay_later = 0;
        return;
    }
    box b = window(w), old = w->laid;
    int same = !memcmp(&b, &old, sizeof b), rows = w->at.l - b.y - w->at.b;
    if (!all && !same && w->moving) { w->lay_later = 1; return; } /* a new paper would tear it from his finger */
    if (rows < b.h) rows = b.h;
    if (go != INK_STAY) go = within(go, 0, rows - b.h);
    w->laid = b;
    if (all || !same) ink_paper(w->a, b, rows, go), w->lay_later = 0;
    else {
        if (rows != w->laid_rows) ink_grow(w->a, rows);
        if (go != INK_STAY && go != w->a->place && !w->moving) ink_go(w->a, go);
    }
    w->laid_rows = rows;
    if (!same) ink_change(w->a, ink_all(w->a));
}
void page_new(web *w) { page_lay(w, INK_STAY, 1), ink_change(w->a, ink_all(w->a)); }
void page_change(web *w, box b) {
    if (box_empty(b)) return;
    if (scrolls(w)) { if (b.y + b.h > w->laid.y) ink_rows(w->a, within(b.y - w->laid.y, 0, b.y), b.y + b.h - w->laid.y); }
    else b.y -= w->lift, ink_change(w->a, b);
}
void page_reveal(web *w, int row, int h) {
    enum { ABOVE = 16, BELOW = 24, ROOM = 48 };
    int first = page_first(w), top = page_top(w), low = page_low(w);
    if (row - ABOVE >= first + top && row + h + BELOW <= first + low) return;
    if (w->moving) return;
    int to = row - ABOVE < first + top ? row - ABOVE - top : row + h + ROOM - low;
    if (scrolls(w)) { page_lay(w, within(to, 0, 1 << 28), 0); return; }
    w->lift = within(to, 0, VIEW_H - low), ink_change(w->a, ink_all(w->a));
}

/* ---- where the computer stands ---- */

static void go_to(web *w, int p) { link_send(&w->l, "scroll %d %d\n", w->at.v, p), w->told = w->waits = p, w->waits_since = now_ms(); }
void page_settle(web *w) {
    if (scrolls(w) && !w->moving && w->l.state == LINK_ON && page_place(w) != w->told) go_to(w, page_place(w));
}
/* While the page is on its way the computer goes ahead of him: to the first row that is missing between here and where he will come to rest, and half a screen more. One place
 * at a time, so that a slow line never has pictures under way that he has passed already. */
void page_fetch(web *w) {
    if (!w->moving || w->waits >= 0 || !scrolls(w) || w->l.state != LINK_ON) return;
    const int down = w->way > 0, first = down ? w->sees : w->goal, last = (down ? w->goal : w->sees) + w->laid.y + w->laid.h, more = VIEW_H / 2;
    int from = first + w->laid.y - (down ? 0 : more), to = last + (down ? more : 0);
    from = within(from, w->at.t, w->at.l), to = within(to, 0, w->at.l - w->at.b);
    if (down) while (from < to && page_row(w, from)) from++; else while (from < to && page_row(w, to - 1)) to--;
    if (from >= to) return;
    const int p = within(down ? from - w->at.t : to - VIEW_H + w->at.b, 0, last_place(&w->at));
    if (p != w->told) go_to(w, p); /* it stands there already: they are not in its picture, and stay white until one brings them */
}

/* ---- what comes ---- */

/* The page has a new number (`v`), for its length has changed or something in it. Is it still the page whose rows are here? Empty rows say nothing. */
static int agrees(const web *w, const place *n) {
    static const uint8_t white[ROW_BYTES];
    int all = 0, other = 0;
    for (int y = n->t; y < VIEW_H - n->b; y++) {
        const uint8_t *was = page_row(w, n->p + y), *now = w->view + y * ROW_BYTES;
        if (!was || (!memcmp(was, white, ROW_BYTES) && !memcmp(now, white, ROW_BYTES))) continue;
        all++, other += memcmp(was, now, ROW_BYTES) != 0;
    }
    return all >= 40 && other * 10 <= all;
}
void page_place_came(web *w) {
    place old = w->at, n = w->next;
    int was = scrolls(w), same;
    if (!w->next_is) return;
    w->next_is = 0;
    if (!n.l || w->scale > 100) {
        w->at = (place){.v = n.v}, w->waits = -1, page_forget(w);
        w->moving = 0;
        w->laid.h ? page_lay(w, 0, 1) : (void)0;
        return;
    }
    same = was && w->laid.h && (n.v == old.v || agrees(w, &n));
    if (!same) page_forget(w), w->lift = w->moving = 0;
    w->at = n;
    int late = same && n.v == old.v && n.p == old.p && n.p != w->waits, by_itself = !late && n.p != w->waits; /* late: a picture from before our `scroll` */
    if (!same || (by_itself && n.p != old.p)) sel_off(w); /* what he chose is not there any more */
    if (!late) w->told = n.p, w->waits = -1;
    keep_view(w);
    page_lay(w, !same || (by_itself && n.p != old.p) ? n.p : INK_STAY, !same);
    page_fetch(w), page_settle(w);
}
void page_rows_came(web *w, int v, int row) {
    if (!scrolls(w) || v != w->at.v) return;
    keep(w, row, w->l.dots, w->l.pic.h);
    page_fetch(w);
}
/* The rows of the view that differ, from .. to. */
static void into_view(web *w, int *from, int *to) {
    int x = w->l.pic.x / 8, n = w->l.pic.w / 8;
    *from = *to = 0;
    for (int i = 0; i < w->l.pic.h; i++) {
        uint8_t *row = w->view + (w->l.pic.y + i) * ROW_BYTES + x, *new = w->l.dots + i * n;
        if (!memcmp(row, new, (size_t)n)) continue;
        if (!*to) *from = w->l.pic.y + i;
        *to = w->l.pic.y + i + 1, memcpy(row, new, (size_t)n);
    }
}
void page_picture(web *w) {
    int from, to, first = !w->have, what = strcmp(w->url, START) ? PAGE : FAVS;
    into_view(w, &from, &to);
    w->have = w->fresh = 1, w->owes = w->l.pic.n;
    if (w->pinch && !w->drag.ends) return; /* one from before his two fingers: he sees nothing of it */
    if (w->shows != what) shows(w, what), first = 1;
    if (w->pinch) first = 1, w->pinch = 0;
    if (w->drag.came) w->drag.base_d = w->drag.next_d, w->drag.base_a = w->drag.next_a, w->drag.came = w->drag.waits = 0, first = 1;
    if (w->drag.ends) w->drag.ends = w->drag.on = 0, first = 1;
    int laid = w->laid.h;
    if (w->next_is) page_place_came(w);
    else if (scrolls(w)) keep_view(w);
    if (first || laid != w->laid.h) { ink_change(w->a, ink_all(w->a)); return; }
    box b = {w->l.pic.x, from, w->l.pic.w, to - from};
    if (!scrolls(w)) b.y -= w->lift, ink_change(w->a, b);
    else ink_change(w->a, box_cut(b, (box){0, 0, WIRE_W, w->laid.y})), ink_change(w->a, box_cut(b, (box){0, w->laid.y + w->laid.h, WIRE_W, WIRE_H})); /* the bars; the rest is paper */
}
