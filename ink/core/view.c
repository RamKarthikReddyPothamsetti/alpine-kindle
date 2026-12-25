/* view.c: the screen, from the bottom up: the page of the app in front, its paper, where he is in it, a sheet, the answer to a press. */
#include <math.h>
#include <string.h>
#include <unistd.h>
#include "../png/png.h"
#include "ink.h"

/* Ink never maps an app's memory, it reads it like a file: an app that cuts its memory short can then hurt nobody but itself. */
static void dots_from(int memory, long at, uint8_t *out, size_t want) {
    ssize_t got = memory < 0 ? 0 : pread(memory, out, want, at);
    if (got < (ssize_t)want) memset(out + (got > 0 ? got : 0), kit_now()->board, want - (size_t)(got > 0 ? got : 0));
}
/* Rows y0 .. y1 of an app as he should see them. Rows the app is painting over keep what the screen holds. */
static void app_rows(const ink *k, const app *a, int y0, int y1, paper *screen) {
    const roll *r = &a->paper;
    long stride = screen->stride, page = (long)a->page * WIRE_PAGE;
    uint8_t *out = screen->px + y0 * stride;
    int top = apps_scrolls(a) ? r->window.y : y1, end = top + r->window.h, ring = wire_ring(a->turned);
    if (a->page < 0) { memset(out, kit_now()->board, (size_t)((y1 - y0) * stride)); return; }
    for (int y = y0, n; y < y1; y += n, out += n * stride) {
        if (y < top || y >= end) {
            n = (y < top && top < y1 ? top : y1) - y;
            dots_from(a->memory, page + y * stride, out, (size_t)(n * stride));
            continue;
        }
        int row = r->top + y - top, in_ring = row % ring, last = (y1 < end ? y1 : end) - y, has = roll_has(r, row);
        for (n = 1; n < last && in_ring + n < ring && roll_has(r, row + n) == has; n++) {}
        if (has) dots_from(a->memory, 2L * WIRE_PAGE + in_ring * stride, out, (size_t)(n * stride));
        else if (row < r->lo || row >= r->hi) memset(out, kit_now()->board, (size_t)(n * stride));
        else n = 1;
    }
    paper p = *screen;
    p.clip = (box){0, y0, p.w, y1 - y0};
    film_draw(k, (int)(a - k->apps), &p);
    box over = box_cut(a->cover, p.clip);
    for (int y = over.y; y < over.y + over.h; y++) dots_from(a->memory, page + y * stride + over.x, p.px + y * stride + over.x, (size_t)over.w);
    if (!apps_scrolls(a)) return;
    p.clip = box_cut(p.clip, r->window);
    look_where(&p, r->window, r->top, r->rows); /* last: the page knows nothing of it */
}

/* ---- the open apps ---- */

/* A card has the shape of its page. That of a turned page is as wide as the others, and lies in the middle of its place. */
static box card_of(const app *a, box place) {
    int h = CARD_W * WIRE_W / WIRE_H;
    return a->turned ? (box){place.x, place.y + (CARD_H - h) / 2, CARD_W, h} : place;
}
box view_card(const ink *k, int n) { return card_of(&k->apps[k->order[k->cards_page * look_cards_on(k->turned) + n]], look_card(n, k->turned)); }
/* The page of an app, w x h dots large (w at most CARD_W): each dot is the mean of those that come together in it. First whole rows are added up, which the compiler
 * does 8 dots at a time; and nothing is divided on the way, because this processor cannot. */
static void small(const ink *k, const app *a, uint8_t *work, uint8_t *out, int w, int h, int stride) {
    box all = wire_page(a->turned);
    paper p = {work, all.w, all.h, wire_stride(a->turned), all};
    int column[CARD_W + 1], most = (all.w / w + 1) * (all.h / h + 1);
    unsigned part[32]; /* 1 / n, in 65536ths */
    for (int i = 0; i <= w; i++) column[i] = i * all.w / w;
    for (int n = 1; n <= most; n++) part[n] = 65536u / (unsigned)n + 1;
    memset(work, 255, WIRE_PAGE);
    app_rows(k, a, 0, all.h, &p);
    for (int j = 0; j < h; j++, out += stride) {
        uint16_t sum[WIRE_H] = {0};
        int y0 = j * all.h / h, rows = (j + 1) * all.h / h - y0;
        for (int y = y0; y < y0 + rows; y++) { const uint8_t *row = work + (long)y * p.stride; for (int x = 0; x < all.w; x++) sum[x] = (uint16_t)(sum[x] + row[x]); }
        for (int i = 0; i < w; i++) {
            unsigned all_of_it = 0;
            for (int x = column[i]; x < column[i + 1]; x++) all_of_it += sum[x];
            out[i] = (uint8_t)(all_of_it * part[(column[i + 1] - column[i]) * rows] >> 16);
        }
    }
}
void view_keep(ink *k, int i) {
    box b = card_of(&k->apps[i], (box){0, 0, CARD_W, CARD_H});
    small(k, &k->apps[i], k->work, k->card[i], b.w, b.h, CARD_W);
}
static void cards(ink *k, paper *p) {
    int on = look_cards_on(k->turned), first = k->cards_page * on;
    look_cards(p, !k->many, k->cards_page, (k->many + on - 1) / on);
    for (int n = 0; n < on && first + n < k->many; n++) {
        int i = k->order[first + n];
        box b = view_card(k, n);
        uint8_t *to = p->px + (long)b.y * p->stride + b.x;
        look_frame(p, b, k->apps[i].name);
        if (k->apps[i].state != KEPT) small(k, &k->apps[i], k->work, to, b.w, b.h, p->stride);
        else for (int y = 0; y < b.h; y++) memcpy(to + (long)y * p->stride, k->card[i] + (long)y * CARD_W, CARD_W);
    }
}

/* ---- all together ---- */

static int look_at(const ink *k, int y) {
    if (k->cards) return LOOK_PICTURE;
    if (k->zoom.is && (y = zoom_row(k, y)) < 0) return LOOK_TEXT;
    if (k->front < 0 || (k->sheet && y >= k->sheet_at.y && y < k->sheet_at.y + k->sheet_at.h)) return LOOK_TEXT;
    if (y >= wire_keys_top(k->turned) && typing_there(k)) return LOOK_TEXT;
    const app *a = &k->apps[k->front];
    const roll *r = &a->paper;
    if (!apps_scrolls(a) || y < r->window.y || y >= r->window.y + r->window.h) return a->look[y / BAND];
    return a->paper_look[(r->top + y - r->window.y) % wire_ring(a->turned) / BAND];
}
/* Rows y0 .. y1 of the screen, whole. */
static void together(ink *k, int y0, int y1) {
    paper p = ink_paper(k, k->screen);
    p.clip = (box){0, y0, p.w, y1 - y0};
    if (k->cards) { cards(k, &p); return; }
    if (k->zoom.is) zoom_rows(k, y0, y1, k->screen);
    else if (k->front >= 0) app_rows(k, &k->apps[k->front], y0, y1, &p);
    else kit_ground(&p, p.clip, 0);
    if (k->front >= 0 && k->apps[k->front].page < 0) look_starts(&p, k->apps[k->front].name);
    const int keys = wire_keys_top(k->turned), from = y0 > keys ? y0 : keys;
    if (typing_there(k) && y1 > from) memcpy(k->screen + (long)from * p.stride, k->typing.page + (long)from * p.stride, (size_t)(y1 - from) * (size_t)p.stride);
    if (k->sheet) {
        paper s = p;
        s.px += view_aside(k), s.w = WIRE_W, s.clip = box_cut(p.clip, k->sheet_at); /* the sheet counts from its own left edge */
        k->sheet->draw(k->sheet->me, &s, s.clip);
    }
    share_draw(k, &p);
}
void view_bare(ink *k) { k->sheet = 0, k->share.word.says[0] = 0, together(k, 0, wire_page(k->turned).h); }
int view_write(const ink *k, const char *path) { box all = wire_page(k->turned); return png_write(path, k->screen, all.w, all.h, wire_stride(k->turned)); }
int view_aside(const ink *k) { return k->turned ? (WIRE_H - WIRE_W) / 2 : 0; }
/* The page in front decides which way everything lies. */
static int lies(const ink *k) { return k->front >= 0 && (k->apps[k->front].page < 0 ? apps_lies(k, &k->apps[k->front]) : k->apps[k->front].turned); }
/* Each part to the glass in the way that is best for what it is, all of them as one page. */
static void to_glass(ink *k, box b, int how) {
    glass_part part[WIRE_H / BAND + 12]; /* the bands of the page and of the paper on it, the sheet, the keys: at most 10 more edges */
    int n = 0;
    for (int y = b.y, end; y < b.y + b.h; y = end) {
        int look = look_at(k, y);
        for (end = y + 1; end < b.y + b.h && look_at(k, end) == look; end++) {}
        box one = {b.x, y, b.w, end - y};
        if (k->turned) one = turn_page(k->screen, k->on_glass, one);
        if (how == VIEW_COMES && look == LOOK_FILM) look = LOOK_TEXT;
        part[n++] = (glass_part){one, how == VIEW_PRESS ? LOOK_PRESS : how == VIEW_ARROW ? LOOK_ARROW : (enum look)look};
    }
    glass_show_parts(&k->glass, k->turned ? k->on_glass : k->screen, WIRE_STRIDE, part, n, how >= VIEW_MOVES);
}
/* A film that plays shows itself, and what lies over it; one that begins, too: a refresh of the page there would only keep it waiting. So of this part of the page there remain at most four others. */
enum { BEGINS_MS = 50 }; /* so often it looks whether a film has begun */
static int around_film(const ink *k, box b, box part[4]) {
    box f = box_cut(film_live(k), b);
    int n = 0;
    if (box_empty(f) && k->film.hopes) f = box_cut(film_begins(k), b);
    if (box_empty(f)) { part[0] = b; return !box_empty(b); }
    const box all[] = {{b.x, b.y, b.w, f.y - b.y}, {b.x, f.y + f.h, b.w, b.y + b.h - f.y - f.h}, {b.x, f.y, f.x - b.x, f.h}, {f.x + f.w, f.y, b.x + b.w - f.x - f.w, f.h}};
    for (int i = 0; i < 4; i++) if (!box_empty(all[i])) part[n++] = all[i];
    return n;
}
static void out(ink *k, box b, int how) {
    box part[4];
    mouse_lay(k, b);
    for (int i = 0, n = around_film(k, b, part); i < n; i++) to_glass(k, part[i], how);
    mouse_take(k);
}
/* Strip i of n of a page that comes from the top down: each with a flash of its own, while the one above it is still at it. */
void view_strip(ink *k, int i, int n) {
    if (k->turned != lies(k)) k->turned = !k->turned, k->cards_page = 0, typing_lies(k);
    const box all = wire_page(k->turned), b = {0, all.h * i / n, all.w, all.h * (i + 1) / n - all.h * i / n};
    glass_anew(&k->glass, k->turned ? (box){WIRE_W - b.y - b.h, b.x, b.h, b.w} : b);
    view_show(k, b, VIEW_COMES);
}
void view_again(ink *k, box b) {
    out(k, b, k->mouse.on ? VIEW_ARROW : VIEW_PRESS); /* gone: the page may be finished soon */
    if (!box_empty(box_cut(film_live(k), b))) film_later(k);
}
double view_stands(const ink *k, box b) {
    box part[4];
    double t = 0;
    if (!box_empty(box_cut(film_begins(k), b))) return k->h.now(k->h.me) + BEGINS_MS;
    for (int i = 0, n = around_film(k, b, part); i < n; i++) {
        box p = part[i];
        t = fmax(t, glass_stands(&k->glass, k->turned ? (box){WIRE_W - p.y - p.h, p.x, p.h, p.w} : p));
    }
    return t;
}
void view_show(ink *k, box b, int how) {
    if (k->cards || k->turned != lies(k)) b = WHOLE;
    if (k->turned != lies(k)) k->turned = !k->turned, k->cards_page = 0, typing_lies(k); /* the pages of cards were those of the other shape */
    b = box_cut(b, wire_page(k->turned));
    if (box_empty(b)) return;
    const box begins = film_begins(k), in = box_cut(b, begins);
    if (!box_empty(begins) && !memcmp(&in, &b, sizeof b)) return; /* its first pictures bring what lies over them; shown alone, that would begin the wait of the place for its rest again, and a film with words never comes */
    together(k, b.y, b.y + b.h);
    paper p = ink_paper(k, k->screen);
    p.clip = b;
    if (!box_empty(k->press.at) && !k->sheet && !k->cards) {
        if (!memcmp(&b, &k->press.at, sizeof b)) k->press.block = kit_is_block(&p, b) ? 1 : kit_is_block(&p, kit_row_face(b)) ? 2 : 0; /* now all of it is as the app painted it */
        look_pressed(&p, k->press.at, k->press.block);
    }
    out(k, b, how);
    if (!box_empty(box_cut(film_live(k), b))) film_again(k);
}
