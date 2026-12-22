/* view.c: the screen, from the bottom up: the page of the app in front, its paper, where he is in it, a sheet, the answer to a press. */
#include <string.h>
#include <unistd.h>
#include "ink.h"

/* Ink never maps an app's memory, it reads it like a file: an app that cuts its memory short can then hurt nobody but itself. */
static void rows_from(int memory, long at, uint8_t *out, int rows) {
    size_t want = (size_t)rows * WIRE_STRIDE;
    ssize_t got = memory < 0 ? 0 : pread(memory, out, want, at);
    if (got < (ssize_t)want) memset(out + (got > 0 ? got : 0), kit_now()->board, want - (size_t)(got > 0 ? got : 0));
}
/* Rows y0 .. y1 of an app as he should see them. Rows the app is painting over keep what `screen` holds. */
static void app_rows(const app *a, int y0, int y1, uint8_t *screen) {
    const roll *r = &a->paper;
    uint8_t *out = screen + (long)y0 * WIRE_STRIDE;
    int top = r->window.y, end = top + r->window.h;
    if (a->page < 0) { memset(out, kit_now()->board, (size_t)(y1 - y0) * WIRE_STRIDE); return; }
    for (int y = y0, n; y < y1; y += n, out += (long)n * WIRE_STRIDE) {
        if (y < top || y >= end) {
            n = (y < top && top < y1 ? top : y1) - y;
            rows_from(a->memory, (long)a->page * WIRE_PAGE + (long)y * WIRE_STRIDE, out, n);
            continue;
        }
        int row = r->top + y - top, in_ring = row % WIRE_RING, last = (y1 < end ? y1 : end) - y, has = roll_has(r, row);
        for (n = 1; n < last && in_ring + n < WIRE_RING && roll_has(r, row + n) == has; n++) {}
        if (has) rows_from(a->memory, 2L * WIRE_PAGE + (long)in_ring * WIRE_STRIDE, out, n);
        else if (row < r->lo || row >= r->hi) memset(out, kit_now()->board, (size_t)n * WIRE_STRIDE);
        else n = 1;
    }
    paper p = {screen, WIRE_W, WIRE_H, WIRE_STRIDE, {0, y0, WIRE_W, y1 - y0}};
    p.clip = box_cut(p.clip, r->window);
    look_where(&p, r->window, r->top, r->rows);
}

/* ---- the open apps ---- */

/* Two fifths of the size: each dot is the mean of 2 or 3 by 2 or 3 dots. */
static void small(const app *a, uint8_t *work, uint8_t *out, int stride) {
    memset(work, 255, WIRE_PAGE);
    app_rows(a, 0, WIRE_H, work);
    for (int j = 0; j < CARD_H; j++) {
        int y = j * 5 / 2, n = (j + 1) * 5 / 2 - y;
        for (int i = 0; i < CARD_W; i += 2) {
            const uint8_t *p = work + (long)y * WIRE_STRIDE + i / 2 * 5;
            unsigned l = 0, r = 0;
            for (int k = 0; k < n; k++, p += WIRE_STRIDE) l += p[0] + p[1], r += p[2] + p[3] + p[4];
            out[i] = (uint8_t)(l / (unsigned)(2 * n)), out[i + 1] = (uint8_t)(r / (unsigned)(3 * n));
        }
        out += stride;
    }
}
void view_keep(ink *k, int i) { small(&k->apps[i], k->work, k->card[i], CARD_W); }
static void cards(ink *k, paper *p) {
    look_cards(p, !k->many, k->cards_page, (k->many + CARDS - 1) / CARDS);
    for (int n = 0; n < CARDS && k->cards_page * CARDS + n < k->many; n++) {
        int i = k->order[k->cards_page * CARDS + n];
        box b = look_card(n);
        uint8_t *to = p->px + (long)b.y * p->stride + b.x;
        look_frame(p, n, k->apps[i].name);
        if (k->apps[i].state != KEPT) small(&k->apps[i], k->work, to, p->stride);
        else for (int y = 0; y < b.h; y++) memcpy(to + (long)y * p->stride, k->card[i] + (long)y * CARD_W, CARD_W);
    }
}

/* ---- all together ---- */

static int look_at(const ink *k, int y) {
    if (k->cards) return LOOK_PICTURE;
    if (k->front < 0 || (k->sheet && (k->soft == SOFT_THERE || (y >= k->sheet_at.y && y < k->sheet_at.y + k->sheet_at.h)))) return LOOK_TEXT;
    if (y >= WIRE_KEYS_TOP && typing_there(k)) return LOOK_TEXT;
    const app *a = &k->apps[k->front];
    const roll *r = &a->paper;
    if (y < r->window.y || y >= r->window.y + r->window.h) return a->look[y / BAND];
    return a->paper_look[(r->top + y - r->window.y) % WIRE_RING / BAND];
}
/* Rows y0 .. y1 of the screen, whole. */
static void together(ink *k, int y0, int y1) {
    paper p = {k->screen, WIRE_W, WIRE_H, WIRE_STRIDE, {0, y0, WIRE_W, y1 - y0}};
    if (k->cards) { cards(k, &p); return; }
    if (k->sheet && k->soft == SOFT_THERE) memcpy(k->screen + (long)y0 * WIRE_STRIDE, k->soft_page + (long)y0 * WIRE_STRIDE, (size_t)(y1 - y0) * WIRE_STRIDE);
    else if (k->front >= 0) app_rows(&k->apps[k->front], y0, y1, k->screen);
    else kit_ground(&p, p.clip, 0);
    if (k->soft != SOFT_THERE && k->front >= 0 && k->apps[k->front].page < 0) look_starts(&p, k->apps[k->front].name);
    if (typing_there(k) && y1 > WIRE_KEYS_TOP) {
        int from = y0 > WIRE_KEYS_TOP ? y0 : WIRE_KEYS_TOP;
        if (!k->sheet || k->soft != SOFT_THERE) memcpy(k->screen + (long)from * WIRE_STRIDE, k->typing.page + (long)from * WIRE_STRIDE, (size_t)(y1 - from) * WIRE_STRIDE);
    }
    if (!k->sheet) { share_draw(k, &p); return; }
    p.clip = box_cut(p.clip, k->sheet_at);
    k->sheet->draw(k->sheet->me, &p, p.clip);
}
void view_soften(ink *k) {
    sheet *s = k->sheet;
    k->sheet = 0, together(k, 0, WIRE_H), k->sheet = s;
    memcpy(k->soft_page, k->screen, sizeof k->soft_page);
    kit_soften(&(paper){k->soft_page, WIRE_W, WIRE_H, WIRE_STRIDE, {0, 0, WIRE_W, WIRE_H}});
    k->soft = SOFT_THERE;
}
void view_show(ink *k, box b, int how) {
    if (k->cards) b = (box){0, 0, WIRE_W, WIRE_H};
    b = box_cut(b, (box){0, 0, WIRE_W, WIRE_H});
    if (box_empty(b)) return;
    together(k, b.y, b.y + b.h);
    paper p = {k->screen, WIRE_W, WIRE_H, WIRE_STRIDE, b};
    if (!box_empty(k->press.at) && !k->sheet && !k->cards) look_pressed(&p, k->press.at);
    for (int y = b.y, end; y < b.y + b.h; y = end) { /* each part in the way that is best for what it is */
        int look = look_at(k, y);
        for (end = y + 1; end < b.y + b.h && look_at(k, end) == look; end++) {}
        glass_show(&k->glass, k->screen, WIRE_STRIDE, (box){b.x, y, b.w, end - y}, how == VIEW_PRESS ? LOOK_PRESS : (enum look)look, how != VIEW_RESTS);
    }
}
