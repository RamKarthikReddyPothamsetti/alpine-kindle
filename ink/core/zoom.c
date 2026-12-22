/* zoom.c: a pinch that he sees. The app needs a second or more for a sharp page in another size. Until then Ink shows what is on the screen, larger or smaller: what
 * lay under the middle of his two fingers stays under it. Nearest dot, in the fast mode, a step every ROLL_MS as when a paper scrolls. When the fingers have gone
 * the last picture stays until the app's next page.
 * What he saw at the beginning lies in soft_page: with a sheet open nobody can pinch. */
#include <math.h>
#include <string.h>
#include "ink.h"
enum { WAITS_MS = 3000 }; /* so long the app may take for its page; then he gets the one it has */

void zoom_off(ink *k) { k->zoom.is = ZOOM_NO; }
static void ends(ink *k) { zoom_off(k), k->came = ink_now(k); if (!k->due) view_show(k, WHOLE, VIEW_RESTS); }

void zoom_finger(ink *k, const gesture *g) {
    const app *a = &k->apps[k->front];
    if (g->what == PINCH_BEGIN) {
        if (a->state != OPEN || k->due || !box_has(a->zooms, g->x0, g->y0)) return;
        memcpy(k->soft_page, k->screen, sizeof k->soft_page);
        k->zoom.is = ZOOM_MOVES, k->zoom.at = box_cut(a->zooms, wire_page(k->turned)), k->zoom.next = 0;
    }
    if (k->zoom.is != ZOOM_MOVES) return;
    if (g->what == CANCEL) { ends(k); return; }
    k->zoom.x0 = g->x0, k->zoom.y0 = g->y0, k->zoom.x = g->x, k->zoom.y = g->y, k->zoom.scale = g->scale, k->zoom.fresh = 1;
    if (g->what != PINCH_END) return;
    /* A page he painted before he knew the end is not the one we wait for. So: a question before the end, and only what comes after the answer counts. */
    k->zoom.is = ZOOM_ENDS, k->zoom.until = ink_now(k) + WAITS_MS;
    apps_ask(k, k->front, (wire){.what = WIRE_PING, .id = ++k->zoom.id});
}
void zoom_hears(ink *k, int id) { if (k->zoom.is == ZOOM_ENDS && id == k->zoom.id) k->zoom.is = ZOOM_WAITS; }
int zoom_page(ink *k) { /* the app in front has a new page: does he see it? */
    if (k->zoom.is == ZOOM_WAITS) ends(k);
    return k->zoom.is == ZOOM_NO;
}
void zoom_turn(ink *k, double now) {
    if (k->zoom.is == ZOOM_NO || k->due) return;
    if (k->zoom.fresh && now >= k->zoom.next) k->zoom.fresh = 0, k->zoom.next = now + ROLL_MS, view_show(k, k->zoom.at, VIEW_MOVES);
    if (k->zoom.is != ZOOM_MOVES && now >= k->zoom.until) ends(k);
}
double zoom_next(const ink *k) {
    double t = k->zoom.is == ZOOM_NO || k->zoom.is == ZOOM_MOVES ? 1e18 : k->zoom.until;
    return k->zoom.is != ZOOM_NO && k->zoom.fresh ? fmin(t, k->zoom.next) : t;
}

/* Which row of the page before lies here now; -1: none. */
int zoom_row(const ink *k, int y) {
    box b = k->zoom.at;
    if (y < b.y || y >= b.y + b.h) return y;
    double from = floor(k->zoom.y0 + (y + .5 - k->zoom.y) / k->zoom.scale);
    return from < b.y || from >= b.y + b.h ? -1 : (int)from;
}
void zoom_rows(const ink *k, int y0, int y1, uint8_t *screen) {
    const box b = k->zoom.at;
    const long stride = wire_stride(k->turned);
    uint16_t from[WIRE_H];
    int lo = b.w, hi = 0, last = -2; /* the dots lo .. hi of a row have something; which row was made last */
    for (int x = 0; x < b.w; x++) {
        double at = floor(k->zoom.x0 + (b.x + x + .5 - k->zoom.x) / k->zoom.scale);
        if (at < b.x || at >= b.x + b.w) continue;
        from[x] = (uint16_t)at, lo = x < lo ? x : lo, hi = x + 1;
    }
    for (int y = y0; y < y1; y++) {
        const int row = zoom_row(k, y);
        uint8_t *out = screen + y * stride + b.x;
        if (y < b.y || y >= b.y + b.h) { memcpy(out - b.x, k->soft_page + y * stride, (size_t)stride); continue; }
        memcpy(out - b.x, k->soft_page + y * stride, (size_t)b.x), memcpy(out + b.w, k->soft_page + y * stride + b.x + b.w, (size_t)(stride - b.x - b.w));
        if (row >= 0 && row == last) { memcpy(out, out - stride, (size_t)b.w); continue; } /* larger: many rows are the same */
        last = row;
        if (row < 0 || lo >= hi) { memset(out, kit_now()->board, (size_t)b.w); continue; }
        memset(out, kit_now()->board, (size_t)lo), memset(out + hi, kit_now()->board, (size_t)(b.w - hi));
        const uint8_t *in = k->soft_page + row * stride;
        for (int x = lo; x < hi; x++) out[x] = in[from[x]];
    }
}
