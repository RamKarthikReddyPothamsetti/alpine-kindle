/* parts.c: the things a page is made of. Places and sizes are those of v1.0 on the Kindle (apps/handui.h, apps/hand.h, the lists of the apps) and of the Control
 * Panel he said yes to (design/kit/round4/panel.c); only the pen and the ground come from the look. */
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "inside.h"

const kit_measures KIT = {
    .edge = 56, .top = 40, .header = 220, .row_one = 112, .row_hand = 150, .row_two = 184,
    .name_px = 40, .second_px = 31, .time_px = 28, .title = 59, .label = 34,
    .picture_x = 104, .words_x = 180, .right = 60,
    .button = 78, .gap = 24, .miss = 12,
    .menu_w = 480, .menu_row = 92, .menu_pad = 10, .menu_away = 34,
    .symbol = 100, .symbol_step = 122,
    .pen_part = 2.6f, .pen_hold = 4, .pen_button = 5, .pen_carry = 5.5f, .pen_sheet = 6,
};
static unsigned seed_of(const char *t) { unsigned s = 7; while (t && *t) s = s * 31 + (unsigned char)*t++; return s % 4999 + 1; }
static box grown(box b, int by) { return (box){b.x - by, b.y - by, b.w + 2 * by, b.h + 2 * by}; }
static void tell(box *dark, box b) { if (dark) *dark = b; }
/* Type on the ground of a page: the squares keep away from it. base: its baseline. */
static void words(paper *p, int font, int px, int x, int base, const char *t, uint8_t ink) {
    int top = base - kit_above(font, px);
    kit_bare(p, (box){x - 7, top + px / 8 - 7, kit_width(font, px, t) + 14, px + 14});
    kit_text(p, font, px, x, top, t, ink);
}
static void hand_box(kit_pen *k, box b, float w, int in) {
    float x = b.x, y = b.y;
    kit_shape(k, KIT_P({x, y + 3}, {x + b.w, y}, {x + b.w - 2, y + b.h}, {x + 3, y + b.h - 2}), w, in);
}

/* ---- buttons ---- */
int kit_hit(box b, int x, int y) { return box_has(grown(b, KIT.miss), x, y) ? 0 : -1; }
int kit_nearest(const box *b, int n, int x, int y) {
    int best = -1;
    long near = 0;
    for (int i = 0; i < n; i++) {
        if (kit_hit(b[i], x, y)) continue;
        long dx = x < b[i].x ? b[i].x - x : x >= b[i].x + b[i].w ? x - b[i].x - b[i].w + 1 : 0, dy = y < b[i].y ? b[i].y - y : y >= b[i].y + b[i].h ? y - b[i].y - b[i].h + 1 : 0, d = dx * dx + dy * dy;
        if (best < 0 || d < near) best = i, near = d;
    }
    return best;
}
void kit_button(paper *p, box b, const char *label, int state) {
    char fit[96];
    float size = b.h > 90 ? 38.4f : b.h >= 60 ? KIT.label : 27.2f;
    while (size > 25.6f && kit_hand_width(label, size) > b.w - 26) size -= 1.6f;
    kit_hand_fit(label, size, b.w - 20, fit, sizeof fit);
    kit_pen k = kit_take(p, seed_of(label));
    k.pale = state == KIT_NOT;
    hand_box(&k, (box){b.x + 4, b.y + 4, b.w - 8, b.h - 8}, KIT.pen_button, state == KIT_ON), k.turned = state == KIT_ON;
    kit_write(&k, fit, b.x + b.w / 2.f, b.y + b.h / 2.f + size * .4125f, size, KIT_MIDDLE, 0, 1);
}
void kit_symbol(paper *p, box b, int sign, int state) {
    float x = b.x, y = b.y, w = b.w, h = b.h;
    kit_pen k = kit_take(p, 200 + (unsigned)sign);
    k.pale = state == KIT_NOT;
    kit_shape(&k, KIT_P({x, y + 1}, {x + w - 1, y}, {x + w, y + h - 1}, {x + 1, y + h}), KIT.pen_button, state == KIT_ON), k.turned = state == KIT_ON;
    kit_sign(&k, sign, x + w / 2, y + h / 2);
}
box kit_switch_box(int x, int y, const char *name) { return (box){x - 5, y - 32, 108 + (name && *name ? 20 + (int)ceilf(kit_hand_width(name, KIT.label)) : 0), 64}; }
void kit_switch(paper *p, int x, int y, const char *name, int state) {
    float X = x, Y = y;
    kit_pen k = kit_take(p, seed_of(name));
    k.pale = state == KIT_NOT;
    kit_shape(&k, KIT_P({X, Y - 25}, {X + 96, Y - 27}, {X + 97, Y + 25}, {X + 1, Y + 27}), KIT.pen_button, state == KIT_ON);
    if (state == KIT_ON) kit_disc(&k, X + 70, Y, 17, 0); else kit_disc(&k, X + 27, Y, 16, 1);
    if (name && *name) kit_write(&k, name, X + 118, Y + 16, KIT.label, KIT_LEFT, 0, 1);
}

/* ---- header ---- */
enum { UPRIGHT = 1072 }; /* a page that never turns need not say how wide it is */
box kit_header_box(const kit_head *h, int part) {
    if (!part) return (box){16, KIT.top + 28, 130, 110};
    int right = (h->w ? h->w : UPRIGHT) - 56;
    for (int i = 2; i >= 0; i--) {
        if (!h->tool[i]) continue;
        int w = (int)ceilf(kit_hand_width(h->tool[i], KIT.label)) + 56;
        if (i == part - 1) return (box){right - w, KIT.top + 40, w, KIT.button};
        right -= w + KIT.gap;
    }
    return (box){0, 0, 0, 0};
}
void kit_header(paper *whole, const kit_head *told) {
    kit_head on = *told, *h = &on; /* what is painted is as wide as its paper */
    on.w = whole->w;
    char fit[200];
    paper q = *whole, *p = &q;
    int t = KIT.top, room = p->w - 60;
    q.clip = box_cut(kit_clip(whole), (box){0, 0, p->w, KIT.header}), kit_ground(p, q.clip, 0);
    for (int i = 0; i < 3; i++) if (h->tool[i]) { int x = kit_header_box(h, i + 1).x; if (x < room) room = x; }
    if (h->who && h->who_x + h->who->x < room) room = h->who_x + h->who->x;
    kit_pen k = kit_take(p, 90);
    float x = 50, y = t + 84;
    kit_line(&k, KIT_P({x + 38, y - 33}, {x, y}, {x, y}, {x + 40, y + 32}), 7, 1.3f, 1), kit_line(&k, KIT_P({x + 2, y}, {x + 74, y - 3}), 7, 1.3f, 1);
    k.seed = seed_of(h->title), kit_hand_fit(h->title, KIT.title, room - 24 - 152, fit, sizeof fit), kit_write(&k, fit, 152, t + 110, KIT.title, KIT_LEFT, 0, 1);
    k = kit_take(p, 95);
    kit_lines(&k, KIT_P({0, t + 149.f}, {400, t + 147.f}, {(float)p->w, t + 149.f}), KIT.pen_carry, 1.3f, 1);
    for (int i = 0; i < 3; i++) if (h->tool[i]) kit_button(p, kit_header_box(h, i + 1), h->tool[i], h->state[i]);
    if (h->who) kit_put(p, h->who, h->who_x, t + 145);
}
int kit_header_hit(const kit_head *h, int x, int y, box *dark) {
    box b[4];
    for (int i = 0; i < 4; i++) b[i] = i && !h->tool[i - 1] ? (box){-9999, -9999, 1, 1} : kit_header_box(h, i);
    int n = kit_nearest(b, 4, x, y);
    if (n < 0 || (n && h->state[n - 1] == KIT_NOT)) return -1;
    tell(dark, b[n]);
    return n;
}

/* ---- rows ---- */
int kit_row_height(const kit_row *r) { return r->second ? KIT.row_two : r->by_hand ? KIT.row_hand : KIT.row_one; }
static int right_end(const paper *p, const kit_row *r) { return p->w - KIT.right - (r->more ? 42 : 0); }
static int right_wide(const kit_row *r) { return r->right && *r->right ? kit_width(KIT_PLAIN, KIT.time_px, r->right) : 0; }
void kit_row_draw(paper *whole, int y, long from, const kit_row *r) {
    const kit_look *look = kit_now();
    paper q = *whole, *p = &q;
    int h = kit_row_height(r);
    box all = {0, y, whole->w, h};
    q.clip = box_cut(kit_clip(whole), all);
    if (box_empty(q.clip)) return;
    char fit[300];
    int x = r->sign || r->pic ? KIT.words_x : KIT.edge + 4, rw = right_wide(r), end = right_end(p, r), room = end - x - (rw ? rw + 30 : 0), not = r->state == KIT_NOT;
    uint8_t ink = not ? look->hint : look->text;
    kit_ground(p, all, from);
    kit_pen k = kit_take(p, seed_of(r->name));
    k.pale = not;
    if (r->pic) kit_put(p, r->pic, KIT.picture_x, y + h / 2 - 3);
    else if (r->sign) { kit_bare(p, (box){KIT.picture_x - 42, y + h / 2 - 42, 84, 78}), kit_sign(&k, r->sign, KIT.picture_x, y + h / 2 - 3); }
    if (r->by_hand) kit_hand_fit(r->name, 43, room, fit, sizeof fit), kit_write(&k, fit, x, y + 93, 43, KIT_LEFT, 0, 1);
    else kit_fit(KIT_BOLD, KIT.name_px, r->name, room, fit, sizeof fit), words(p, KIT_BOLD, KIT.name_px, x, y + (r->second ? 68 : 69), fit, ink);
    if (rw) words(p, KIT_PLAIN, KIT.time_px, end - rw, y + (r->second ? 66 : r->by_hand ? 87 : 67), r->right, ink);
    if (r->second) kit_fit(KIT_PLAIN, KIT.second_px, r->second, end - x, fit, sizeof fit), words(p, KIT_PLAIN, KIT.second_px, x, y + 124, fit, ink);
    if (r->more) k.seed = 40, kit_sign(&k, SIGN_MORE, p->w - KIT.right - 12, y + h / 2.f);
    if (!r->last) k = kit_take(p, seed_of(r->name) + 77), kit_line(&k, KIT_P({(float)KIT.edge, y + h - 6.f}, {p->w / 2.f, y + h - 4.f}, {(float)p->w - KIT.edge, y + h - 7.f}), KIT.pen_part, 1.3f, 1);
    if (r->marked) {
        float X = 34, Y = y + 5, W = p->w - 68, H = h - 18;
        k = kit_take(p, 630), kit_shape(&k, KIT_P({X, Y + 2}, {X + W, Y}, {X + W - 2, Y + H}, {X + 2, Y + H + 1}), KIT.pen_button, -1);
    }
}
int kit_row_hit(const paper *p, int y, const kit_row *r, int x, int at_y, box *dark) {
    box all = {0, y, p->w, kit_row_height(r)};
    if (!box_has(all, x, at_y) || r->state == KIT_NOT) return -1;
    tell(dark, all);
    if ((r->sign || r->pic) && x < KIT.words_x - 20) return 1;
    int rw = right_wide(r);
    return (rw || r->more) && x >= right_end(p, r) - rw - 24 ? 2 : 0;
}

/* ---- slider ---- */
static void track(const kit_slide *s, float *x0, float *x1, float *y) { *x0 = s->at.x + (s->suns ? 104 : 26), *x1 = s->at.x + s->at.w - (s->suns ? 168 : 26), *y = s->at.y + s->at.h / 2.f; }
void kit_slider(paper *p, const kit_slide *s) {
    float a, b, y;
    track(s, &a, &b, &y);
    int n = s->levels > 0 ? s->levels : 1, l = s->level < 0 ? 0 : s->level > n ? n : s->level;
    float x = a + (b - a) * l / n;
    kit_pen k = kit_take(p, 100), big = kit_take(p, 110);
    if (!s->suns) {
        kit_line(&k, KIT_P({a, y}, {(a + b) / 2, y + 2}, {b, y - 1}), KIT.pen_hold, 1.3f, 1);
        if (l) kit_line(&k, KIT_P({a, y}, {(a + x) / 2, y + 1}, {x, y}), 11, 1.3f, 1);
        kit_oval(&k, x, y - 1, 22, 22, 5.5f, 0);
        return;
    }
    kit_sign(&k, SIGN_SUN, s->at.x + 34, y);
    big.k = 1.417f, big.x = s->at.x + s->at.w - 46, big.y = y, kit_sign(&big, SIGN_SUN, 0, 0), k.seed = 120;
    if (l) kit_shape(&k, KIT_P({a - 6, y - 9}, {x, y - 10}, {x, y + 10}, {a - 7, y + 8}), 4, 1);
    kit_line(&k, KIT_P({x, y}, {(x + b + 6) / 2, y + 2}, {b + 8, y}), 5, 1.3f, 1), kit_oval(&k, x, y, 30, 31, 6, 0);
}
int kit_slider_level(const kit_slide *s, int x) {
    float a, b, y;
    track(s, &a, &b, &y);
    int l = b > a ? (int)lroundf((x - a) / (b - a) * s->levels) : 0;
    return l < 0 ? 0 : l > s->levels ? s->levels : l;
}
int kit_slider_hit(const kit_slide *s, int x, int y) { return kit_hit(s->at, x, y) ? -1 : kit_slider_level(s, x); }

/* ---- sheet, menu, question ---- */
void kit_sheet(paper *p, box b) {
    float x = b.x, y = b.y, r = b.x + b.w, d = b.y + b.h;
    kit_pen k = kit_take(p, 90);
    kit_shape(&k, KIT_P({x + 7, y + 8}, {r - 8, y + 6}, {r - 6, d - 8}, {x + 6, d - 6}), KIT.pen_sheet, 0);
}
enum { SHADOW = 16, NEAR = 6 }; /* so far the shadow reaches below the sheet, and so far it is dark */
box kit_shadow_box(box b) { b.h += SHADOW - 6; return b; } /* its lower line lies 6 above the end of its box */
void kit_shadow(paper *p, box b) { /* so that he sees where the sheet ends. What lies in it stays readable */
    box c = kit_clip(p);
    int dark = kit_now()->board ? 2 : 1; /* on black it can only be a glow, and that a weak one */
    for (int i = -NEAR; i < SHADOW; i++) {
        int y = b.y + b.h - 6 + i, in = 14 + (i > NEAR ? (i - NEAR) * (i - NEAR) / 6 : 0);
        if (y < c.y || y >= c.y + c.h) continue;
        for (int x = b.x + in > c.x ? b.x + in : c.x; x < b.x + b.w - in && x < c.x + c.w; x++) kit_nearer(kit_at(p, y) + x, i < NEAR ? dark : 1, 1);
    }
}
/* His rule: the tools for one thing open right beside that thing: below it, above it without room. Only where neither has room (many tools on a turned page) they lie at the end of the page. */
static box beside(const paper *p, box thing, int rows, int w, int where, int top) {
    int h = rows * KIT.menu_row + 2 * KIT.menu_pad, below = thing.y + thing.h + KIT.menu_away + h + 12 <= p->h, x = where - w / 2;
    if (x + w > p->w - 24) x = p->w - 24 - w;
    if (x < 24) x = 24;
    int above = thing.y - KIT.menu_away - h, y = below ? thing.y + thing.h + KIT.menu_away : above >= top + 8 ? above : p->h - h - 12;
    return (box){x, y < top + 8 ? top + 8 : y, w, h};
}
/* The thing gets a ring, the box a tip that points at it. */
static void bubble(paper *p, box b, box thing, int where) {
    float x = b.x, y = b.y, w = b.w, h = b.h, e = 22, t = where < b.x + 50 ? b.x + 50 : where > b.x + b.w - 50 ? b.x + b.w - 50 : where, X = thing.x, Y = thing.y, W = thing.w, H = thing.h;
    kit_pen k = kit_take(p, 630);
    kit_shape(&k, KIT_P({X + 4, Y + 6}, {X + W - 4, Y + 4}, {X + W - 6, Y + H - 6}, {X + 6, Y + H - 5}), KIT.pen_button, -1);
    kit_bare(p, grown(b, 12)), k.seed = 640;
    if (!box_empty(box_cut(b, thing))) kit_shape(&k, KIT_P({x, y + 2}, {x + w, y}, {x + w - 2, y + h}, {x + 2, y + h - 1}), KIT.pen_sheet, 0); /* it lies on the thing: the ring alone says whose it is */
    else if (b.y >= thing.y + thing.h) kit_shape(&k, KIT_P({x, y + 2}, {t - e, y}, {(float)where, Y + H + 2}, {t + e, y + 1}, {x + w, y}, {x + w - 2, y + h}, {x + 2, y + h - 1}), KIT.pen_sheet, 0);
    else kit_shape(&k, KIT_P({x, y + 2}, {x + w, y}, {x + w - 2, y + h}, {t + e, y + h}, {(float)where, Y - 2}, {t - e, y + h - 1}, {x + 2, y + h - 1}), KIT.pen_sheet, 0);
}
static int points_at(int where, box thing) { return where ? where : thing.x + thing.w / 2; }
box kit_menu_box(const paper *p, const kit_menu *m) { return beside(p, m->thing, m->n, m->w ? m->w : KIT.menu_w, points_at(m->where, m->thing), m->top); }
static box changed(const paper *p, box b, box thing) { return box_cut(grown(box_join(b, thing), 14), (box){0, 0, p->w, p->h}); }
box kit_menu_changed(const paper *p, const kit_menu *m) { return changed(p, kit_menu_box(p, m), m->thing); }
void kit_menu_draw(paper *p, const kit_menu *m) {
    box b = kit_menu_box(p, m);
    bubble(p, b, m->thing, points_at(m->where, m->thing));
    for (int i = 0; i < m->n; i++) {
        char fit[96];
        int y = b.y + KIT.menu_pad + i * KIT.menu_row;
        if (i) kit_rule(p, b.x + 28, b.x + b.w - 28, y, KIT.pen_part, seed_of(m->tool[i]));
        kit_hand_fit(m->tool[i], 41.6f, b.w - 70, fit, sizeof fit), kit_hand(p, fit, b.x + 40, y + 62, 41.6f, KIT_LEFT);
    }
}
int kit_menu_hit(const paper *p, const kit_menu *m, int x, int y, box *dark) {
    box b = kit_menu_box(p, m);
    if (!box_has(b, x, y) || m->n < 1) return -1;
    int i = y < b.y + KIT.menu_pad ? 0 : (y - b.y - KIT.menu_pad) / KIT.menu_row;
    if (i >= m->n) i = m->n - 1;
    tell(dark, (box){b.x + 8, b.y + KIT.menu_pad + i * KIT.menu_row + 5, b.w - 16, KIT.menu_row - 7});
    return i;
}
static box ask_box(const paper *p, const kit_ask *a) { return beside(p, a->thing, 2, KIT.menu_w, points_at(0, a->thing), a->top); }
static void ask_buttons(box b, box two[2]) { int w = (b.w - 68) / 2; two[0] = (box){b.x + 26, b.y + 96, w, 82}, two[1] = (box){b.x + 42 + w, b.y + 96, w, 82}; }
box kit_ask_changed(const paper *p, const kit_ask *a) { return changed(p, ask_box(p, a), a->thing); }
void kit_ask_draw(paper *p, const kit_ask *a) {
    box b = ask_box(p, a), two[2];
    char fit[200];
    ask_buttons(b, two), bubble(p, b, a->thing, points_at(0, a->thing));
    kit_fit(KIT_BOLD, 34, a->question ? a->question : "Are you sure?", b.w - 52, fit, sizeof fit);
    kit_text(p, KIT_BOLD, 34, b.x + (b.w - kit_width(KIT_BOLD, 34, fit)) / 2, b.y + 28, fit, kit_now()->text);
    kit_button(p, two[0], a->yes ? a->yes : "Remove", KIT_FREE), kit_button(p, two[1], a->no ? a->no : "Cancel", KIT_FREE);
}
int kit_ask_hit(const paper *p, const kit_ask *a, int x, int y, box *dark) {
    box two[2];
    ask_buttons(ask_box(p, a), two);
    int n = kit_nearest(two, 2, x, y);
    if (n < 0) return -1;
    tell(dark, two[n]);
    return !n;
}

/* ---- text field ---- */
enum { SHOWN = 512 };
typedef struct { char t[SHOWN]; int px, x, top, from, cursor; } shown; /* from: the first byte of the text that shows; cursor: its place in dots, or -1 */
static int letters(const char *t, int bytes) { int n = 0; for (const char *c = t; *c && c - t < bytes; n++) kit_letter(&c); return n; }
static int back_one(const char *t, int i) { do i--; while (i > 0 && ((unsigned char)t[i] & 0xC0) == 0x80); return i; } /* i > 0 */
static int wide(int px, const char *t, int n) { char keep[SHOWN]; memcpy(keep, t, (size_t)n), keep[n] = 0; return kit_width(KIT_PLAIN, px, keep); } /* of its first n bytes, n < SHOWN */
static void field_show(const kit_field *f, shown *s) {
    const char *t = f->text ? f->text : "";
    char stars[SHOWN]; /* what is secret shows as so many dots */
    int len = (int)strlen(t), cursor = f->cursor > len ? len : f->cursor;
    s->px = f->at.h >= 100 ? 52 : f->at.h >= 64 ? 36 : 28, s->x = f->at.x + (f->at.h >= 100 ? 30 : 20), s->top = f->at.y + (f->at.h - s->px) / 2 - 1;
    int room = f->at.w - 2 * (s->x - f->at.x) - 8;
    if (f->secret) {
        int m = letters(t, len), c = cursor < 0 ? -1 : letters(t, cursor);
        if (m > (SHOWN - 1) / 3) m = (SHOWN - 1) / 3;
        for (int n = 0; n < m; n++) memcpy(stars + 3 * n, "\xE2\x80\xA2", 3);
        stars[3 * m] = 0, t = stars, len = 3 * m, cursor = c < 0 ? -1 : c > m ? len : 3 * c;
    }
    s->from = 0;
    if (cursor > 0) { /* so much before the cursor as fits: that is where typing happens */
        int at = cursor, sum = 0;
        while (at > 0) {
            int one = back_one(t, at);
            sum += wide(s->px, t + one, at - one > 7 ? 7 : at - one);
            if (sum > room || cursor - one >= SHOWN) break;
            at = one;
        }
        s->from = at;
    }
    int n = kit_count(KIT_PLAIN, s->px, t + s->from, room);
    if (n >= SHOWN) for (n = SHOWN - 1; n > 0 && ((unsigned char)t[s->from + n] & 0xC0) == 0x80; n--);
    memcpy(s->t, t + s->from, (size_t)n), s->t[n] = 0;
    s->cursor = cursor < s->from ? -1 : s->x + wide(s->px, s->t, cursor - s->from > n ? n : cursor - s->from);
}
void kit_field_draw(paper *p, const kit_field *f) {
    const kit_look *look = kit_now();
    shown s;
    char fit[200];
    kit_pen k = kit_take(p, 62);
    k.pale = f->state == KIT_NOT;
    field_show(f, &s), hand_box(&k, (box){f->at.x + 4, f->at.y + 4, f->at.w - 8, f->at.h - 8}, KIT.pen_hold, 0);
    if (s.t[0]) kit_text(p, KIT_PLAIN, s.px, s.x, s.top, s.t, f->state == KIT_NOT ? look->hint : look->text);
    else if (f->hint) kit_fit(KIT_PLAIN, s.px, f->hint, f->at.w - 2 * (s.x - f->at.x), fit, sizeof fit), kit_text(p, KIT_PLAIN, s.px, s.x + 6, s.top, fit, look->hint);
    if (s.cursor >= 0) kit_fill(p, (box){s.cursor + 1, s.top - 2, 4, s.px + 6}, look->text);
}
int kit_field_hit(const kit_field *f, int x, int y) {
    if (kit_hit(f->at, x, y) || f->state == KIT_NOT) return -1;
    shown s;
    field_show(f, &s);
    int at = 0;
    for (const char *c = s.t; *c; at = (int)(c - s.t)) { /* the nearer side of the letter under the finger */
        kit_letter(&c);
        if (2 * (x - s.x) < wide(s.px, s.t, at) + wide(s.px, s.t, (int)(c - s.t))) break;
    }
    if (!f->secret) return s.from + at;
    int i = 0; /* so many letters, not bytes */
    const char *c = f->text;
    for (int n = (s.from + at) / 3; c && *c && n > 0; n--) kit_letter(&c), i = (int)(c - f->text);
    return i;
}

/* ---- small things ---- */
void kit_mark(paper *p, box b) { kit_fill(p, b, kit_now()->mark), kit_marked(b); }
box kit_words(paper *p, const char *t, int x, int y) {
    char fit[96];
    kit_hand_fit(t, KIT.label, p->w - 120, fit, sizeof fit);
    int w = (int)ceilf(kit_hand_width(fit, KIT.label)) + 72;
    box b = {x - w / 2, y - 40, w, 80};
    if (b.x + b.w > p->w - 8) b.x = p->w - 8 - b.w;
    if (b.x < 8) b.x = 8;
    if (b.y + b.h > p->h - 8) b.y = p->h - 8 - b.h;
    if (b.y < 8) b.y = 8;
    kit_pen k = kit_take(p, seed_of(t));
    hand_box(&k, (box){b.x + 5, b.y + 5, b.w - 10, b.h - 10}, KIT.pen_hold, 1), k.turned = 1;
    kit_write(&k, fit, b.x + b.w / 2.f, b.y + 40 + KIT.label * .4125f, KIT.label, KIT_MIDDLE, 0, 1);
    return b;
}
void kit_dots(paper *p, int x, int y, int pages, int page) {
    for (int i = 0; pages > 1 && i < pages; i++) {
        kit_pen k = kit_take(p, 300 + (unsigned)i);
        float X = x + (i - (pages - 1) / 2.f) * 40;
        if (i == page) kit_disc(&k, X, y, 10, 1); else kit_oval(&k, X, y, 8, 8, 3, 0);
    }
}
void kit_waits(paper *p, box b, const char *line) {
    char fit[200];
    kit_fit(KIT_PLAIN, KIT.name_px, line, b.w - 2 * KIT.edge, fit, sizeof fit);
    words(p, KIT_PLAIN, KIT.name_px, b.x + (b.w - kit_width(KIT_PLAIN, KIT.name_px, fit)) / 2, b.y + 100, fit, kit_now()->hint);
}
/* d dots along the outline of a box with round corners, from the left end of its upper side on, with the clock. */
static kit_pt round_at(box b, float r, float d) {
    static const float along[4][2] = {{1, 0}, {0, 1}, {-1, 0}, {0, -1}}; /* so runs each side */
    const float quarter = (float)M_PI / 2 * r;
    for (int side = 0;; side = (side + 1) % 4) {
        const float *go = along[side], out[2] = {go[1], -go[0]}, length = (side % 2 ? b.h : b.w) - 2 * r;
        const int right = side == 1 || side == 2, low = side >= 2;
        float x = right ? b.x + b.w - r : b.x + r, y = low ? b.y + b.h - r : b.y + r; /* the middle of the corner where it begins */
        if (d < length) return (kit_pt){x + r * out[0] + d * go[0], y + r * out[1] + d * go[1]};
        d -= length, x += length * go[0], y += length * go[1];
        if (d < quarter) return (kit_pt){x + r * (out[0] * cosf(d / r) + go[0] * sinf(d / r)), y + r * (out[1] * cosf(d / r) + go[1] * sinf(d / r))};
        d -= quarter;
    }
}
/* What somebody says: a box with very round corners, drawn once round from one side of its tip to the other. */
static void speech(paper *p, box b, float tip_x, float tip_y) {
    enum { N = 28, ROUND = 74, GAP = 26 };
    const float r = fminf(ROUND, b.h / 2.f), w = b.w - 2 * r, h = b.h - 2 * r, quarter = (float)M_PI / 2 * r, all = 2 * (w + h) + 4 * quarter;
    const float at = fminf(fmaxf(tip_x - b.x - r, GAP + 14), w - GAP - 14), from = tip_y < b.y ? at : w + quarter + h + quarter + w - at; /* where the tip leaves it */
    kit_pt c[N];
    for (int i = 0; i < N; i++) c[i] = round_at(b, r, from + GAP + (all - 2 * GAP) * i / (N - 1));
    kit_bare(p, grown(b, 12));
    const kit_pt tip = {tip_x, tip_y}, one = c[N - 1], two = c[0];
    kit_pen k = kit_take(p, 641);
    kit_shape(&k, KIT_P(one, tip, two), 0, 0), kit_line(&k, c, N, KIT.pen_sheet, 1.3f, 1);
    kit_line(&k, KIT_P(one, {tip.x + (one.x - tip.x) * .45f, tip.y + (one.y - tip.y) * .3f}, tip, tip, {tip.x + (two.x - tip.x) * .55f, tip.y + (two.y - tip.y) * .4f}, two), KIT.pen_sheet, .6f, 1);
}
/* The line as large as it fits; what follows its first full stop stands below, smaller. */
void kit_empty(paper *p, box b, const char *line, int speaker_x) {
    enum { BIG = 44, SMALL = 31, LEAST = 26, PAD = 62, UP = 92, DOWN = 214, MAN = 196 };
    char first[120], fit[2][160];
    const char *stop = strstr(line, ". "), *second = stop ? stop + 2 : "";
    float size[2] = {BIG, SMALL}, wide = 0;
    snprintf(first, sizeof first, "%.*s", stop ? (int)(stop + 1 - line) : (int)strlen(line), line);
    const char *t[2] = {first, second};
    for (int i = 0; i < 2; i++) {
        const int room = b.w - 2 * KIT.edge - 2 * PAD;
        while (size[i] > LEAST && kit_hand_width(t[i], size[i]) > room) size[i]--;
        kit_hand_fit(t[i], size[i], room, fit[i], sizeof fit[i]), wide = fmaxf(wide, kit_hand_width(fit[i], size[i]));
    }
    const int w = (int)fmaxf(wide + 2 * PAD, 420), h = second[0] ? 220 : 164, y = b.y + (speaker_x ? UP : 60), last = b.x + b.w - KIT.edge - w;
    int x = b.x + (b.w - w) / 2 + (speaker_x ? 0 : 84), man = b.x + b.w / 2 - MAN;
    x = x > last ? last : x;
    if (speaker_x) speech(p, (box){x, y, w, h}, speaker_x, b.y + 14);
    else {
        kit_rule(p, man - 150, man + 186, y + h + DOWN - 4, KIT.pen_hold, 11), kit_put(p, kit_man(), man, y + h + DOWN - 8);
        speech(p, (box){x, y, w, h}, man + 58, y + h + 84);
    }
    kit_hand(p, fit[0], x + w / 2.f, y + (second[0] ? 100 : 82 + size[0] * .4125f), size[0], KIT_MIDDLE);
    if (second[0]) kit_hand(p, fit[1], x + w / 2.f, y + 164, size[1], KIT_MIDDLE);
}
void kit_bar(paper *p, box w, long top, long all) {
    if (all <= w.h || w.h < 1) return;
    long bar = (long)((long long)w.h * w.h / all), last = all - w.h;
    if (bar < 60) bar = w.h < 60 ? w.h : 60;
    top = top < 0 ? 0 : top > last ? last : top;
    kit_fill(p, (box){w.x + w.w - 18, w.y + (int)((long long)(w.h - bar) * top / last), 6, (int)bar}, kit_now()->line);
}

/* ---- the Control Panel ---- */
static const uint8_t panel_sign[8] = {SIGN_WIFI, SIGN_DARK, SIGN_ROTATE, SIGN_SHOT, SIGN_CLEAN, SIGN_SLEEP, SIGN_RESTART, SIGN_POWER};
static const box panel_at = {24, 64, 1024, 308};
box kit_panel_box(void) { return kit_shadow_box(panel_at); }
kit_slide kit_panel_light(const kit_panel *s) { return (kit_slide){{60, 132, 952, 88}, s->level, 10, 1}; }
static box symbol_box(int i) { return (box){60 + KIT.symbol_step * i, 240, KIT.symbol, KIT.symbol}; }
static void linked(paper *p, float x, float y) { /* the computer is there: a laptop, as in Home's bar */
    kit_pen k = kit_take(p, 52);
    kit_shape(&k, KIT_P({x + 5, y}, {x + 30, y}, {x + 30, y + 16}, {x + 5, y + 16}), 3, 0), kit_lines(&k, KIT_P({x - 1, y + 22}, {x + 35, y + 22}), 3.6f, .6f, 1);
}
static void battery(paper *p, float x, float y, int percent, int charging) {
    kit_pen k = kit_take(p, 50);
    float w = 24 * (percent < 0 ? 0 : percent > 100 ? 100 : percent) / 100.f;
    kit_shape(&k, KIT_P({x, y}, {x + 34, y}, {x + 34, y + 18}, {x, y + 18}), 3, 0), kit_lines(&k, KIT_P({x + 38, y + 6}, {x + 38, y + 12}), 4, 1, 1);
    if (w >= 1) kit_shape(&k, KIT_P({x + 4, y + 4}, {x + 4 + w, y + 4}, {x + 4 + w, y + 14}, {x + 4, y + 14}), 3, 1);
    for (int v = 0; v < 2 && charging; v++) kit_lines(&k, KIT_P({x + 21, y - 6}, {x + 13, y + 9}, {x + 22, y + 7}, {x + 14, y + 23}), v ? 3.6f : 9, .4f, v); /* a bolt with a free edge */
}
void kit_panel_draw(paper *p, const kit_panel *s) {
    char fit[64];
    kit_shadow(p, panel_at), kit_sheet(p, panel_at);
    kit_pen k = kit_take(p, 91);
    float x = s->time ? kit_write(&k, s->time, 60, 116, 24, KIT_LEFT, 0, 1) + 14 : 60;
    if (x < 160) x = 160;
    if (s->date) x = kit_write(&k, s->date, x, 116, 20.8f, KIT_LEFT, 0, 1);
    battery(p, 974, 92, s->battery, s->charging);
    char percent[8];
    snprintf(percent, sizeof percent, "%d%%", s->battery < 0 ? 0 : s->battery > 100 ? 100 : s->battery);
    kit_hand(p, percent, 962, 116, 20.8f, KIT_RIGHT);
    int end = 962 - (int)ceilf(kit_hand_width(percent, 20.8f)) - 24;
    if (s->computer) linked(p, (float)end - 34, 94), end -= 34 + 24;
    if (s->net) kit_hand_fit(s->net, 20.8f, end - (int)x - 40, fit, sizeof fit), kit_hand(p, fit, (float)end, 116, 20.8f, KIT_RIGHT);
    kit_slide l = kit_panel_light(s);
    kit_slider(p, &l);
    int wifi = s->state[0] != KIT_ON ? SIGN_NO_WIFI : s->wifi == 1 ? SIGN_WIFI_1 : s->wifi == 2 ? SIGN_WIFI_2 : SIGN_WIFI;
    for (int i = 0; i < 8; i++) kit_symbol(p, symbol_box(i), i ? panel_sign[i] : wifi, s->state[i]);
}
int kit_panel_hit(const kit_panel *s, int x, int y, box *dark) {
    box b[8];
    if (!box_has(panel_at, x, y)) return -1;
    for (int i = 0; i < 8; i++) b[i] = symbol_box(i);
    int n = kit_nearest(b, 8, x, y);
    if (n < 0 || s->state[n] == KIT_NOT) return n < 0 && box_has(kit_panel_light(s).at, x, y) ? PANEL_LIGHT : PANEL_SHEET;
    tell(dark, b[n]);
    return n;
}
