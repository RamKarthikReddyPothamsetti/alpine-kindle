/* parts.c: the things a page is made of. Places and sizes are those of v1.0 on the Kindle (apps/handui.h, apps/hand.h, the lists of the apps) and of the Control
 * Panel he said yes to (design/kit/round4/panel.c); only the pen and the ground come from the look. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "inside.h"

const kit_measures KIT = {
    .edge = 56, .top = 40, .header = 220, .row_one = 112, .row_hand = 150, .row_two = 184, .row_calm = 132,
    .name_px = 40, .second_px = 31, .time_px = 28, .title = 59, .heading = 46, .label = 34,
    .picture_x = 126, .words_x = 204, .right = 84, /* one edge for everything on a page, 56 at both sides; what lies in a row begins 28 further in (his, 25 Dec 2026: "alignment in the menus is messed up") */
    .button = 78, .gap = 24, .miss = 12,
    .menu_w = 480, .menu_row = 92, .menu_pad = 10, .menu_away = 34,
    
    .pen_part = 2.4f, .pen_hold = 3, .pen_button = 3.8f, .pen_carry = 4, .pen_sheet = 4.6f, /* thinner since 25 Dec 2026: "its too heavy everywhere" */
};
static unsigned seed_of(const char *t) { unsigned s = 7; while (t && *t) s = s * 31 + (unsigned char)*t++; return s % 4999 + 1; }
static box grown(box b, int by) { return (box){b.x - by, b.y - by, b.w + 2 * by, b.h + 2 * by}; }
static void tell(box *dark, box b) { if (dark) *dark = b; }
/* Type on the ground of a page: the squares keep away from it. base: its baseline. */
void kit_type(paper *p, int font, int px, int x, int base, const char *t, uint8_t ink) {
    int top = base - kit_above(font, px);
    kit_bare(p, (box){x - 7, top + px / 8 - 7, kit_width(font, px, t) + 14, px + 14});
    kit_text(p, font, px, x, top, t, ink);
}

/* Where a line stands whose capitals have their middle at y: the type, and the hand. Everything beside each other in a row or a button has one middle. */
static int type_at(float y, int px) { return (int)lroundf(y + .364f * px); }
static float hand_at(float y, float size) { return y + .52f * size; }
void kit_says(paper *p, box b, const char *line, int room) {
    char fit[300];
    kit_ground(p, b, 0), kit_fit(KIT_BOLD, 30, line, room, fit, sizeof fit);
    kit_type(p, KIT_BOLD, 30, b.x + KIT.edge, type_at(b.y + b.h / 2.f, 30), fit, kit_now()->text);
}

/* ---- blocks and hollows: how the house of Home is built (his wish of 25 Dec 2026: everywhere) ----
 * What he can press sticks out: a white front, one small square missing at each corner, a black side at the right. What can be filled is a hollow: its black side is
 * inside, at the left. All of it lies inside the box. */
static int notch(int deep) { return deep >= 8 ? 8 : deep >= 6 ? 6 : 5; }
static int steps(float x0, float y0, float x1, float y1, float n, kit_pt p[12]) { /* a box with a square missing at each corner, from the upper left on, with the clock */
    const kit_pt q[12] = {{x0 + n, y0}, {x1 - n, y0}, {x1 - n, y0 + n}, {x1, y0 + n}, {x1, y1 - n}, {x1 - n, y1 - n}, {x1 - n, y1}, {x0 + n, y1}, {x0 + n, y1 - n}, {x0, y1 - n}, {x0, y0 + n}, {x0 + n, y0 + n}};
    return memcpy(p, q, sizeof q), 12;
}
box kit_front(box b, int deep) { return (box){b.x, b.y + deep / 2, b.w - deep, b.h - deep / 2}; }
void kit_block(kit_pen *k, box b, int deep, float w, int in) { /* in: it is on, or under his finger. Then it is the negative of itself: a black front, and a white side with a line around it (his, 25 Dec 2026: black on black was no block any more) */
    const float d = deep, u = deep / 2, n = notch(deep), e = w / 2 + .5f, x0 = b.x + e, y0 = b.y + u + e, x1 = b.x + b.w - d - e, y1 = b.y + b.h - e;
    const int was = k->turned;
    kit_pt f[12];
    k->turned = 0;
    kit_shape(k, KIT_P({x0 + n, y0}, {x0 + n + d, y0 - u}, {x1 - n + d, y0 - u}, {x1 - n + d, y0 + n - u}, {x1 + d, y0 + n - u}, {x1 + d, y1 - n - u}, {x1 - n + d, y1 - n - u}, {x1 - n + d, y1 - u}, {x1 - n, y1}), w * .8f, !in);
    kit_shape(k, f, steps(x0, y0, x1, y1, n, f), w, in);
    k->turned = was;
}
void kit_solid(kit_pen *k, const kit_pt *p, int n, float deep, float w, int in) { /* any outline as a body, seen from the same corner as the blocks: right and top black, or white with a line when it is `in` */
    const float d = deep, u = deep / 2;
    const int was = k->turned;
    kit_pt far[64];
    if (n > 64) return;
    for (int i = 0; i < n; i++) far[i] = (kit_pt){p[i].x + d, p[i].y - u};
    k->turned = 0;
    for (int pass = in ? 1 : 0; pass >= 0; pass--) { /* in: first all of it as wide as its lines, then without them */
        kit_shape(k, far, n, pass ? w : in ? 0 : w * .6f, !(in && !pass));
        for (int i = 0; i < n; i++) { const int j = (i + 1) % n; kit_shape(k, KIT_P({p[i].x, p[i].y}, {p[j].x, p[j].y}, {far[j].x, far[j].y}, {far[i].x, far[i].y}), pass ? w : in ? 0 : w * .6f, !(in && !pass)); }
    }
    kit_shape(k, p, n, w, in), k->turned = was;
}
int kit_deep(int high) { return high >= 140 ? 8 : high >= 60 ? 6 : 4; }
int kit_block_row(box b, int y, int *from, int *to) { /* the shape of a button in this box: which dots of row y are its own. 0: none */
    const int d = kit_deep(b.h), u = d / 2, n = (int)notch(d), i = y - b.y, low = b.y + b.h - y; /* low: 1 in the last row */
    if (i < 0 || low < 1) return 0;
    *from = b.x + (i < u ? n + d * (u - i) / u : i < u + n || low <= n ? n : 0);
    *to = b.x + b.w - (low <= u ? n + d * (u + 1 - low) / u : i < n || low <= u + n ? n : 0);
    return *to > *from;
}
static int inked(const paper *p, int x0, int x1, int y0, int y1) { /* some dot of the pen in here */
    for (int y = y0; y < y1; y++) for (int x = x0; x < x1; x++) if (abs(p->px[(long)y * p->stride + x] - kit_now()->board) > 120) return 1;
    return 0;
}
static int bare(const paper *p, int x0, int x1, int y0, int y1) { /* nothing of the pen in here; a dot of the squares behind it may be */
    int n = 0;
    for (int y = y0; y < y1; y++) for (int x = x0; x < x1; x++) n += inked(p, x, x + 1, y, y + 1);
    return n * 3 < (x1 - x0) * (y1 - y0);
}
int kit_is_block(const paper *p, box b) { /* does a button lie in just this box? Its outer lines are there, and beside its cut corners there is nothing */
    const int d = kit_deep(b.h), n = (int)notch(d), r = b.x + b.w, end = b.y + b.h;
    if (b.w < 40 || b.h < 40 || b.x < 0 || b.y < 0 || r > p->w || end > p->h) return 0;
    for (int i = 1; i < 8; i++) {
        const int x = b.x + n + d + (b.w - 2 * n - 2 * d) * i / 8, y = b.y + n + d + (b.h - 2 * n - 2 * d) * i / 8;
        if (!inked(p, x, x + 1, b.y, b.y + 7) || !inked(p, x, x + 1, end - 7, end) || !inked(p, b.x, b.x + 7, y, y + 1) || !inked(p, r - 7, r, y, y + 1)) return 0;
    }
    return bare(p, b.x, b.x + n + d / 3, b.y, b.y + 2) && bare(p, r - n - d / 3, r, end - 2, end);
}
void kit_hollow(kit_pen *k, box b, int deep, float w) {
    const float n = notch(deep), e = w / 2 + .5f, x0 = b.x + e, y0 = b.y + e, x1 = b.x + b.w - e, y1 = b.y + b.h - e, d = deep, u = deep / 2;
    kit_pt f[12];
    kit_shape(k, f, steps(x0, y0, x1, y1, n, f), w, 0);
    kit_shape(k, KIT_P({x0, y0 + n}, {x0 + n, y0 + n}, {x0 + n, y0}, {x0 + d, y0}, {x0 + d, y1 - u}, {x0 + n, y1 - 1}, {x0 + n, y1 - n}, {x0, y1 - n}), 1.5f, 1); /* its side */
    kit_lines(k, KIT_P({x0 + d, y1 - u}, {x1 - 1, y1 - u}), w * .5f, .5f, 1); /* and its floor */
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
    while (size > 25.6f && kit_hand_width(label, size) > b.w - 36) size -= 1.6f;
    kit_hand_fit(label, size, b.w - 30, fit, sizeof fit);
    kit_pen k = kit_take(p, seed_of(label));
    k.pale = state == KIT_NOT;
    const int deep = kit_deep(b.h);
    kit_block(&k, (box){b.x + 1, b.y + 1, b.w - 3, b.h - 2}, deep, KIT.pen_button * .9f, state == KIT_ON), k.turned = state == KIT_ON; /* the pen shakes by a dot */
    kit_write(&k, fit, b.x + (b.w - deep) / 2.f + 1, b.y + (b.h + deep / 2) / 2.f + size * .4125f - 1, size, KIT_MIDDLE, 0, 1);
}
void kit_symbol(paper *p, box b, int sign, int state) {
    float x = b.x, y = b.y, w = b.w, h = b.h;
    kit_pen k = kit_take(p, 200 + (unsigned)sign);
    k.pale = state == KIT_NOT;
    const int deep = kit_deep(b.h);
    kit_block(&k, b, deep, KIT.pen_button * .9f, state == KIT_ON), k.turned = state == KIT_ON;
    k.k = h >= 110 ? 1.15f : 1, k.x = x + (w - deep) / 2, k.y = y + (h + deep / 2) / 2, kit_sign(&k, sign, 0, 0);
}
void kit_check(paper *p, int x, int y, int on) { /* x, y: its middle. A small hollow; what is chosen has a tick in it */
    kit_pen k = kit_take(p, 210 + (unsigned)on);
    kit_hollow(&k, (box){x - 26, y - 26, 52, 52}, 5, KIT.pen_hold);
    if (on) kit_lines(&k, KIT_P({x - 10.f, y - 1.f}, {x + 1.f, y + 10.f}, {x + 16.f, y - 13.f}), 6.5f, .8f, 1);
}
void kit_frame(paper *p, box b) { /* around a picture that lies in this box: 5 dots more on each side, and its black side 10 more at the right and above */
    kit_pen k = kit_take(p, 31);
    const float x0 = b.x - 3, y0 = b.y - 3, x1 = b.x + b.w + 2, y1 = b.y + b.h + 2;
    kit_shape(&k, KIT_P({x0, y0}, {x0 + 6, y0 - 3}, {x1 + 6, y0 - 3}, {x1, y0}), 1.5f, 1), kit_shape(&k, KIT_P({x1, y0}, {x1 + 6, y0 - 3}, {x1 + 6, y1 - 3}, {x1, y1}), 1.5f, 1);
    kit_shape(&k, KIT_P({x0, y0}, {x1, y0}, {x1, y1}, {x0, y1}), KIT.pen_hold, -1);
}
enum { SWITCH = 104 };
box kit_switch_box(int x, int y, int w, const char *name) { return (box){x - 8, y - 32, (w ? w : SWITCH + (name && *name ? 24 + (int)ceilf(kit_hand_width(name, KIT.label)) : 0)) + 9, 66}; }
void kit_switch(paper *p, int x, int y, int w, const char *name, int state) {
    const box all = kit_switch_box(x, y, w, name);
    const int at = all.x + all.w - 1 - SWITCH;
    const float X = at, Y = y;
    kit_pen k = kit_take(p, seed_of(name));
    k.pale = state == KIT_NOT;
    kit_hollow(&k, (box){at - 2, y - 20, SWITCH, 44}, 5, KIT.pen_hold);
    if (state == KIT_ON) kit_shape(&k, KIT_P({X + 6, Y - 12}, {X + 48, Y - 12}, {X + 48, Y + 15}, {X + 6, Y + 15}), 2, 1);
    kit_block(&k, (box){at + (state == KIT_ON ? 44 : -5), y - 31, 60, 62}, 6, KIT.pen_button * .9f, 0); /* a block that slides from one end of the hollow to the other */
    if (name && *name) kit_write(&k, name, (float)x, hand_at(Y + 2, KIT.label), KIT.label, KIT_LEFT, 0, 1);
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
/* A heading, in the pen's handwriting ("the blocky style doesn't transfer well to text", 25 Dec 2026), and the arrow back beside it. */
void kit_title(paper *p, const char *t, float x, float foot, float size, int room, int align) {
    char fit[200];
    kit_pen k = kit_take(p, seed_of(t));
    kit_hand_fit(t, size, room, fit, sizeof fit), kit_write(&k, fit, x, foot, size, align, 0, 1);
}
void kit_back(paper *p, float x, float y) {
    kit_pen k = kit_take(p, 90);
    kit_line(&k, KIT_P({x + 38, y - 33}, {x, y}, {x, y}, {x + 40, y + 32}), 6, 1.3f, 1), kit_line(&k, KIT_P({x + 2, y}, {x + 74, y - 3}), 6, 1.3f, 1);
}
void kit_header(paper *whole, const kit_head *told) {
    kit_head on = *told, *h = &on; /* what is painted is as wide as its paper */
    on.w = whole->w;
    paper q = *whole, *p = &q;
    int t = KIT.top, room = p->w - 60;
    q.clip = box_cut(kit_clip(whole), (box){0, 0, p->w, KIT.header}), kit_ground(p, q.clip, 0);
    for (int i = 0; i < 3; i++) if (h->tool[i]) { int x = kit_header_box(h, i + 1).x; if (x < room) room = x; }
    if (h->who && h->who_x + h->who->x < room) room = h->who_x + h->who->x;
    if (h->end && h->end < room) room = h->end;
    kit_back(p, 59, t + 84), kit_title(p, h->title, KIT_TITLE_X, t + 110, KIT.title, room - 24 - KIT_TITLE_X, KIT_LEFT);
    kit_floor(p, t + 148);
    for (int i = 0; i < 3; i++) if (h->tool[i]) kit_button(p, kit_header_box(h, i + 1), h->tool[i], h->state[i]);
    if (h->who) kit_put(p, h->who, h->who_x, t + 145);
}
void kit_floor(paper *p, int y) { /* a beam, as those of the house: whoever lives in the header sits on it */
    kit_pen k = kit_take(p, 95);
    kit_lines(&k, KIT_P({-9, y + 7.f}, {p->w + 9.f, y + 7.f}), 14, 0, 0);
    kit_lines(&k, KIT_P({-9, (float)y}, {p->w + 9.f, (float)y}), KIT.pen_carry, 1.3f, 1), kit_lines(&k, KIT_P({-9, y + 12.f}, {p->w + 9.f, y + 12.f}), 2.4f, 1, 1);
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
box kit_row_face(box row) { return (box){row.x + KIT.edge, row.y + 7, row.w - 2 * KIT.edge, row.h - 14}; }
box kit_row_calm(box row) { return (box){row.x + KIT.edge + 9, row.y + 5, row.w - 2 * KIT.edge - 26, row.h - 9}; }
int kit_row_height(const kit_row *r) { return r->calm ? KIT.row_calm : r->second ? KIT.row_two : r->by_hand ? KIT.row_hand : KIT.row_one; }
static box row_all(const paper *p, int y, const kit_row *r) { return (box){r->x, y, r->w ? r->w : p->w - r->x, kit_row_height(r)}; }
static int right_end(box all, const kit_row *r) { return all.x + all.w - KIT.right - (r->more ? 42 : 0) - (r->toggle ? SWITCH + 32 : 0); }
static int right_wide(const kit_row *r) { return r->right && *r->right ? kit_width(KIT_PLAIN, KIT.time_px, r->right) : 0; }
static void calm_row(paper *whole, int y, long from, const kit_row *r) {
    enum { NAME = 37, SMALL = 27, BEYOND = 90 };
    const kit_look *look = kit_now();
    paper q = *whole, *p = &q;
    const box all = row_all(whole, y, r);
    q.clip = box_cut(kit_clip(whole), all);
    if (box_empty(q.clip)) return;
    char fit[600];
    const float mid = y + all.h / 2.f;
    const int x = all.x + KIT.words_x, end = right_end(all, r), rw = right_wide(r), top = r->first ? 4 : -BEYOND, low = r->last ? -8 : BEYOND;
    const uint8_t ink = r->state == KIT_NOT ? look->hint : look->text;
    kit_ground(p, all, from);
    kit_pen k = kit_take(p, 77);
    kit_block(&k, (box){all.x + KIT.edge, y + top, all.w - 2 * KIT.edge, all.h - top + low}, 10, KIT.pen_hold, 0); /* the sheet, as much of it as lies here */
    const box line = box_cut((box){all.x + KIT.edge + 24, y, all.w - 2 * KIT.edge - 56, 2}, q.clip);
    for (int j = line.y; !r->first && j < line.y + line.h; j++) memset(kit_at(p, j) + line.x, look->line, (size_t)line.w); /* thin and even: no pen */
    k.pale = r->state == KIT_NOT;
    if (r->pic) kit_put(p, r->pic, all.x + KIT.picture_x, (int)mid);
    else if (r->sign) kit_sign(&k, r->sign, all.x + KIT.picture_x, mid);
    const int base = type_at(r->second && *r->second ? mid - 22 : mid, NAME);
    kit_fit(KIT_BOLD, NAME, r->name, end - x - (rw ? rw + 30 : 0), fit, sizeof fit), kit_type(p, KIT_BOLD, NAME, x, base, fit, ink);
    if (rw) kit_type(p, KIT_PLAIN, KIT.time_px, end - rw, base, r->right, ink);
    if (r->second && *r->second) kit_fit(KIT_PLAIN, SMALL, r->second, end - x, fit, sizeof fit), kit_type(p, KIT_PLAIN, SMALL, x, base + 43, fit, ink);
    if (r->more) k.seed = 40, kit_sign(&k, SIGN_MORE, all.x + all.w - KIT.right - 12, mid);
}
void kit_row_draw(paper *whole, int y, long from, const kit_row *r) {
    if (r->calm) { calm_row(whole, y, from, r); return; }
    const kit_look *look = kit_now();
    paper q = *whole, *p = &q;
    const box all = row_all(whole, y, r), face = kit_row_face(all); /* each row is a block, as the rooms of the house */
    q.clip = box_cut(kit_clip(whole), all);
    if (box_empty(q.clip)) return;
    char fit[300];
    const float mid = y + all.h / 2.f + 3; /* of its front: what stands beside each other has its middle there */
    const int picture = r->sign || r->pic, x = all.x + (picture ? KIT.words_x : KIT.edge + 28), rw = right_wide(r), end = right_end(all, r), room = end - x - (rw ? rw + 30 : 0), not = r->state == KIT_NOT;
    const int base = r->by_hand ? (int)(r->second ? mid - 6 : hand_at(mid, 43)) : type_at(r->second ? mid - 30 : mid, KIT.name_px); /* of its name; one line or two, they stand in the middle */
    uint8_t ink = not ? look->hint : look->text;
    kit_ground(p, all, from);
    kit_pen k = kit_take(p, seed_of(r->name));
    kit_block(&k, face, kit_deep(face.h), KIT.pen_hold, 0);
    k.pale = not;
    if (r->pic) kit_put(p, r->pic, all.x + KIT.picture_x, (int)mid);
    else if (r->sign) kit_sign(&k, r->sign, all.x + KIT.picture_x, mid);
    if (r->by_hand) kit_hand_fit(r->name, 43, room, fit, sizeof fit), kit_write(&k, fit, x, base, 43, KIT_LEFT, 0, 1);
    else kit_fit(KIT_BOLD, KIT.name_px, r->name, room, fit, sizeof fit), kit_type(p, KIT_BOLD, KIT.name_px, x, base, fit, ink);
    if (rw) kit_type(p, KIT_PLAIN, KIT.time_px, end - rw, r->second ? base : type_at(mid, KIT.time_px), r->right, ink); /* beside two lines it stands on the first one */
    if (r->second) kit_fit(KIT_PLAIN, KIT.second_px, r->second, end - x, fit, sizeof fit), kit_type(p, KIT_PLAIN, KIT.second_px, x, base + 56, fit, ink);
    if (r->more) k.seed = 40, kit_sign(&k, SIGN_MORE, all.x + all.w - KIT.right - 12, mid);
    if (r->toggle) kit_switch(p, all.x + all.w - KIT.right - SWITCH, (int)mid - 2, 0, "", r->toggle - 1);
    if (r->marked) {
        float X = face.x + 2, Y = face.y + 2, W = face.w - 5, H = face.h - 5;
        kit_pt f[12];
        k = kit_take(p, 630), kit_shape(&k, f, steps(X, Y, X + W, Y + H, 9, f), KIT.pen_button, -1);
    }
}

/* ---- a sheet on the wall ---- */

const char *kit_wrap(int font, int px, const char *t, int room, int last, char *out, size_t size) {
    size_t n = 0, good = 0;
    while (*t == ' ') t++;
    if (last || kit_width(font, px, t) <= room) { kit_fit(font, px, t, room, out, size); return t + strlen(t); }
    for (size_t i = 0;; i++) { /* word by word */
        if (t[i] && t[i] != ' ') continue;
        if (i >= size) break;
        memcpy(out, t, i), out[i] = 0;
        if (kit_width(font, px, out) > room) break;
        good = i;
        if (!t[i]) break;
    }
    if (!good) { /* one word that is wider than the sheet */
        for (n = 1; n < size - 1 && t[n]; n++) { if (((unsigned char)t[n] & 0xC0) == 0x80) continue; memcpy(out, t, n), out[n] = 0; if (kit_width(font, px, out) > room) break; good = n; }
        if (!good) good = n;
    }
    return memcpy(out, t, good), out[good] = 0, t + good;
}
enum { CARD_PAD = 28, CARD_PIN = 10, CARD_TITLE = 36, CARD_TEXT = 28 };
box kit_card_tool(box b, int which) { const int w = (b.w - 2 * CARD_PAD - 16) / 2; return (box){b.x + CARD_PAD + which * (w + 16), b.y + b.h - 112, w, 82}; }
void kit_card_draw(paper *whole, box b, long from, const kit_card *c) {
    const kit_look *look = kit_now();
    paper q = *whole, *p = &q;
    q.clip = box_cut(kit_clip(whole), b);
    if (box_empty(q.clip)) return;
    char line[200];
    const int x = b.x + CARD_PAD, room = b.w - 2 * CARD_PAD, foot = b.y + b.h - (c->tools ? 128 : 34);
    int y = b.y + 72;
    kit_ground(p, b, from);
    kit_pen k = kit_take(p, seed_of(c->title));
    kit_block(&k, b, kit_deep(b.h), KIT.pen_hold, 0);
    kit_disc(&k, b.x + b.w / 2.f, b.y + 24.f, CARD_PIN, 1);
    const char *t = c->title;
    for (int i = 0; i < 2 && *t; i++, y += 44) t = kit_wrap(KIT_BOLD, CARD_TITLE, t, room - (c->check && !i ? 60 : 0), i || c->tools, line, sizeof line), kit_type(p, KIT_BOLD, CARD_TITLE, x, y, line, look->text);
    y += 4;
    const int most = foot - (c->tools ? 0 : 46); /* the last baseline of the text */
    for (const char *next = c->text ? c->text : ""; *next && y <= most;) { /* each line of the text begins on a line of its own */
        char part[300];
        const size_t n = strcspn(next, "\n");
        snprintf(part, sizeof part, "%.*s", (int)n, next), next += n + (next[n] == '\n');
        for (t = part; *t && y <= most; y += 40) t = kit_wrap(KIT_PLAIN, CARD_TEXT, t, room, y + 40 > most, line, sizeof line), kit_type(p, KIT_PLAIN, CARD_TEXT, x, y, line, look->text);
    }
    if (!c->tools && c->foot) kit_type(p, KIT_PLAIN, 24, x, foot, c->foot, look->text);
    if (c->check) kit_check(p, b.x + b.w - 52, b.y + 58, c->check == 2);
}
int kit_row_hit(const paper *p, int y, const kit_row *r, int x, int at_y, box *dark) {
    const box all = row_all(p, y, r);
    if (!box_has(all, x, at_y) || r->state == KIT_NOT) return -1;
    tell(dark, kit_row_face(all));
    if ((r->sign || r->pic) && x < all.x + KIT.words_x - 20) return 1;
    int rw = right_wide(r);
    return (rw || r->more || r->toggle) && x >= right_end(all, r) - (r->toggle ? 0 : rw + 24) ? 2 : 0;
}

/* ---- slider ---- */
/* Where the middle of the knob goes. The knob itself never stands out over the ends of the line. */
enum { KNOB_LEFT = 20, KNOB_RIGHT = 32 };
static void track(const kit_slide *s, float *x0, float *x1, float *y) { *x0 = s->at.x + (s->suns ? 104 : 26 + KNOB_LEFT), *x1 = s->at.x + s->at.w - (s->suns ? 168 : 26 + KNOB_RIGHT), *y = s->at.y + s->at.h / 2.f; }
void kit_slider(paper *p, const kit_slide *s) {
    float a, b, y;
    track(s, &a, &b, &y);
    int n = s->levels > 0 ? s->levels : 1, l = s->level < 0 ? 0 : s->level > n ? n : s->level;
    float x = a + (b - a) * l / n;
    kit_pen k = kit_take(p, 100), big = kit_take(p, 110);
    if (!s->suns) {
        a -= KNOB_LEFT, b += KNOB_RIGHT;
        kit_line(&k, KIT_P({a, y}, {(a + b) / 2, y + 2}, {b, y - 1}), KIT.pen_hold, 1.3f, 1);
        if (l) kit_line(&k, KIT_P({a, y}, {(a + x) / 2, y + 1}, {x, y}), 11, 1.3f, 1);
        kit_block(&k, (box){(int)x - KNOB_LEFT, (int)y - 28, 46, 54}, 6, 3.6f, 0);
        return;
    }
    kit_sign(&k, SIGN_SUN, s->at.x + 34, y);
    big.k = 1.417f, big.x = s->at.x + s->at.w - 46, big.y = y, kit_sign(&big, SIGN_SUN, 0, 0), k.seed = 120;
    kit_hollow(&k, (box){(int)a - 14, (int)y - 13, (int)(b - a) + 28, 28}, 5, 3);
    if (l) kit_shape(&k, KIT_P({a - 8, y - 7}, {x, y - 7}, {x, y + 8}, {a - 8, y + 8}), 2, 1);
    kit_block(&k, (box){(int)x - 27, (int)y - 37, 62, 70}, 7, 3.8f, 0);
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
    (void)x, (void)y, (void)r, (void)d;
    kit_block(&k, (box){b.x + 3, b.y + 2, b.w - 5, b.h - 5}, 9, KIT.pen_sheet * .9f, 0);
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
static int rows_high(int rows) { return rows * KIT.menu_row + 2 * KIT.menu_pad; }
static box beside(const paper *p, box thing, int h, int w, int where, int top) {
    /* What belongs to a button of the header begins below the feet of whoever sits on it, in every app (his, 25 Dec 2026). */
    const int under = thing.y == KIT.top + 40 && thing.h == KIT.button ? KIT.header + 16 : thing.y + thing.h + KIT.menu_away;
    int below = under + h + 12 <= p->h, x = where - w / 2;
    if (x + w > p->w - KIT.edge) x = p->w - KIT.edge - w;
    if (x < KIT.edge) x = w > p->w - 2 * KIT.edge ? (p->w - w) / 2 : KIT.edge;
    int above = thing.y - KIT.menu_away - h, y = below ? under : above >= top + 8 ? above : p->h - h - 12;
    return (box){x, y < top + 8 ? top + 8 : y, w, h};
}
/* The thing gets a ring, the box a tip that points at it. */
enum { DEEP_MENU = 7 };
static void bubble(paper *p, box b, box thing, int where) {
    const float t = where < b.x + 60 ? b.x + 60 : where > b.x + b.w - 70 ? b.x + b.w - 70 : where, e = 22;
    kit_pt f[12];
    kit_pen k = kit_take(p, 630);
    kit_shape(&k, f, steps(thing.x + 5, thing.y + 5, thing.x + thing.w - 5, thing.y + thing.h - 5, 9, f), KIT.pen_button, -1);
    kit_bare(p, grown(b, 12)), k.seed = 640, kit_block(&k, b, DEEP_MENU, KIT.pen_sheet * .9f, 0);
    if (!box_empty(box_cut(b, thing))) return; /* it lies on the thing: the ring alone says whose it is */
    const int below = b.y >= thing.y + thing.h;
    const float y = below ? b.y + DEEP_MENU / 2 + 3 : b.y + b.h - 3, far = below ? thing.y + thing.h + 2 : thing.y - 2, in = below ? 5 : -5;
    kit_shape(&k, KIT_P({t - e, y + in}, {t - e, y}, {(float)where, far}, {t + e, y}, {t + e, y + in}), 0, 0);
    if (below) kit_shape(&k, KIT_P({t + e, y}, {(float)where, far}, {t + e + 10, y - 4}), 2, 1);
    kit_lines(&k, KIT_P({t - e, y}, {(float)where, far}, {t + e, y}), KIT.pen_sheet * .9f, 1, 1);
}
static int points_at(int where, box thing) { return where ? where : thing.x + thing.w / 2; }
enum { LINE_PX = 34, LINE_PAD = 28, LINE_END = 10 };
static int line_pad(const paper *p, const kit_menu *m) { /* on both sides of each word: less if many long ones must fit */
    int words = 2 * LINE_END;
    for (int i = 0; i < m->n; i++) words += (int)kit_hand_width(m->tool[i], LINE_PX);
    int pad = m->n ? (p->w - 2 * KIT.edge - words) / (2 * m->n) : 0;
    return pad > LINE_PAD ? LINE_PAD : pad < 8 ? 8 : pad;
}
static int line_part(const kit_menu *m, int pad, int i) { return (int)kit_hand_width(m->tool[i], LINE_PX) + 2 * pad; }
static int line_wide(const paper *p, const kit_menu *m) { int w = 2 * LINE_END; for (int i = 0, pad = line_pad(p, m); i < m->n; i++) w += line_part(m, pad, i); return w; }
box kit_menu_box(const paper *p, const kit_menu *m) { return beside(p, m->thing, rows_high(m->line ? 1 : m->n), m->line ? line_wide(p, m) : m->w ? m->w : KIT.menu_w, points_at(m->where, m->thing), m->top); }
static box changed(const paper *p, box b, box thing) { return box_cut(grown(box_join(b, thing), 14), (box){0, 0, p->w, p->h}); }
box kit_menu_changed(const paper *p, const kit_menu *m) { return changed(p, kit_menu_box(p, m), m->thing); }
void kit_menu_draw(paper *p, const kit_menu *m) {
    box b = kit_menu_box(p, m), t = m->thing;
    if (m->line) {
        paper q = *p;
        if (b.y >= t.y + t.h) q.clip = box_cut(p->clip, (box){0, t.y + t.h, p->w, p->h - t.y - t.h});
        else if (b.y + b.h <= t.y) q.clip = box_cut(p->clip, (box){0, 0, p->w, t.y});
        bubble(&q, b, t, points_at(m->where, t));
        kit_pen k = kit_take(&q, 650);
        for (int i = 0, x = b.x + LINE_END, pad = line_pad(p, m), w; i < m->n; i++) {
            w = line_part(m, pad, i), kit_write(&k, m->tool[i], x + w / 2.f, b.y + b.h / 2.f + LINE_PX * .4125f, LINE_PX, KIT_MIDDLE, 0, 1), x += w;
            if (i < m->n - 1) kit_lines(&k, KIT_P({(float)x, b.y + 26.f}, {(float)x, b.y + b.h - 26.f}), KIT.pen_part, .8f, 1);
        }
        return;
    }
    bubble(p, b, t, points_at(m->where, t));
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
    if (m->line) for (int i = 0, l = b.x + LINE_END, pad = line_pad(p, m), w;; i++, l += w) {
        w = line_part(m, pad, i);
        if (x >= l + w && i < m->n - 1) continue;
        tell(dark, (box){l + 4, b.y + 12, w - 8, b.h - 24});
        return i;
    }
    int i = y < b.y + KIT.menu_pad ? 0 : (y - b.y - KIT.menu_pad) / KIT.menu_row;
    if (i >= m->n) i = m->n - 1;
    tell(dark, (box){b.x + 8, b.y + KIT.menu_pad + i * KIT.menu_row + 5, b.w - 16, KIT.menu_row - 7});
    return i;
}
static const char *asks(const kit_ask *a) { return a->question ? a->question : "Are you sure?"; }
static const char *yes_of(const kit_ask *a) { return a->yes ? a->yes : "Delete"; }
static const char *no_of(const kit_ask *a) { return a->no ? a->no : "Cancel"; }
static box ask_box(const paper *p, const kit_ask *a) { /* as wide as the question, or as two buttons of the same size with these words */
    const int yes = (int)kit_hand_width(yes_of(a), KIT.label), no = (int)kit_hand_width(no_of(a), KIT.label), two = 2 * (yes > no ? yes : no) + 230, words = kit_width(KIT_BOLD, 34, asks(a)) + 72, need = two > words ? two : words;
    return beside(p, a->thing, rows_high(2), need > KIT.menu_w ? need : KIT.menu_w, points_at(0, a->thing), a->top);
}
static void ask_buttons(box b, box two[2]) { int w = (b.w - 68) / 2; two[0] = (box){b.x + 26, b.y + 96, w, 82}, two[1] = (box){b.x + 42 + w, b.y + 96, w, 82}; }
box kit_ask_changed(const paper *p, const kit_ask *a) { return changed(p, ask_box(p, a), a->thing); }
void kit_ask_draw(paper *p, const kit_ask *a) {
    box b = ask_box(p, a), two[2];
    char fit[200];
    ask_buttons(b, two), bubble(p, b, a->thing, points_at(0, a->thing));
    kit_fit(KIT_BOLD, 34, asks(a), b.w - 52, fit, sizeof fit);
    kit_text(p, KIT_BOLD, 34, b.x + (b.w - kit_width(KIT_BOLD, 34, fit)) / 2, b.y + 28, fit, kit_now()->text);
    kit_button(p, two[0], yes_of(a), KIT_FREE), kit_button(p, two[1], no_of(a), KIT_FREE);
}
int kit_ask_hit(const paper *p, const kit_ask *a, int x, int y, box *dark) {
    box two[2];
    ask_buttons(ask_box(p, a), two);
    int n = kit_nearest(two, 2, x, y);
    if (n < 0) return -1;
    tell(dark, two[n]);
    return !n;
}

enum { GROUP_NAME = 62, GROUP_H = 84, GROUP_ALL = GROUP_NAME + GROUP_H + 14, GROUP_GAP = 14 };
static box pick_box(const paper *p, const kit_pick *k) { const int w = p->w - 2 * KIT.edge; return beside(p, k->thing, k->n * GROUP_ALL + 44, w < 960 ? w : 960, points_at(0, k->thing), k->top); }
static box pick_button(box b, const kit_group *g, int of, int i) { const int all = b.w - 56 - DEEP_MENU, w = (all - (g->n - 1) * GROUP_GAP) / g->n; return (box){b.x + 28 + i * (w + GROUP_GAP), b.y + 18 + of * GROUP_ALL + GROUP_NAME, w, GROUP_H}; }
box kit_pick_changed(const paper *p, const kit_pick *k) { return changed(p, pick_box(p, k), k->thing); }
void kit_pick_draw(paper *p, const kit_pick *k) {
    const box b = pick_box(p, k);
    bubble(p, b, k->thing, points_at(0, k->thing));
    for (int g = 0; g < k->n; g++) {
        kit_hand(p, k->group[g].name, (float)b.x + 30, (float)(b.y + 18 + g * GROUP_ALL + GROUP_NAME - 14), 32, KIT_LEFT);
        for (int i = 0; i < k->group[g].n; i++) kit_button(p, pick_button(b, k->group + g, g, i), k->group[g].label[i], i == k->group[g].on ? KIT_ON : KIT_FREE);
    }
}
int kit_pick_hit(const paper *p, const kit_pick *k, int x, int y, box *dark) {
    const box b = pick_box(p, k);
    if (!box_has(b, x, y)) return -1;
    for (int g = 0; g < k->n; g++) {
        box all[16];
        for (int i = 0; i < k->group[g].n; i++) all[i] = pick_button(b, k->group + g, g, i);
        const int i = kit_nearest(all, k->group[g].n, x, y);
        if (i >= 0) return tell(dark, all[i]), 16 * g + i;
    }
    return -2;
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
    field_show(f, &s), kit_hollow(&k, (box){f->at.x + 2, f->at.y + 2, f->at.w - 4, f->at.h - 4}, f->at.h >= 64 ? 6 : 5, KIT.pen_hold);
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
    kit_pt f[12];
    kit_shape(&k, f, steps(b.x + 5, b.y + 5, b.x + b.w - 5, b.y + b.h - 5, 7, f), KIT.pen_hold, 1), k.turned = 1;
    kit_write(&k, fit, b.x + b.w / 2.f, b.y + 40 + KIT.label * .4125f, KIT.label, KIT_MIDDLE, 0, 1);
    return b;
}
void kit_dots(paper *p, int x, int y, int pages, int page) {
    for (int i = 0; pages > 1 && i < pages; i++) {
        kit_pen k = kit_take(p, 300 + (unsigned)i);
        const float X = x + (i - (pages - 1) / 2.f) * 44 - 4, Y = y + 3;
        kit_solid(&k, KIT_P({X - 10, Y - 10}, {X + 10, Y - 10}, {X + 10, Y + 10}, {X - 10, Y + 10}), 6, 2.6f, i == page); /* small cubes; the one he is in is the negative */
    }
}
void kit_waits(paper *p, box b, const char *line) {
    char fit[200];
    kit_fit(KIT_PLAIN, KIT.name_px, line, b.w - 2 * KIT.edge, fit, sizeof fit);
    kit_type(p, KIT_PLAIN, KIT.name_px, b.x + (b.w - kit_width(KIT_PLAIN, KIT.name_px, fit)) / 2, b.y + 100, fit, kit_now()->hint);
}
/* What somebody says: a block, and its tip. */
static void speech(paper *p, box b, float tip_x, float tip_y) {
    enum { GAP = 24, DEEP = 9 };
    const int above = tip_y < b.y;
    const float at = fminf(fmaxf(tip_x, b.x + GAP + 30), b.x + b.w - DEEP - GAP - 30), y = above ? b.y + DEEP / 2 + 3 : b.y + b.h - 3, in = above ? 6 : -6;
    kit_pen k = kit_take(p, 641);
    kit_bare(p, grown(b, 12)), kit_block(&k, b, DEEP, KIT.pen_sheet * .9f, 0);
    kit_shape(&k, KIT_P({at - GAP, y + in}, {at - GAP, y}, {tip_x, tip_y}, {at + GAP, y}, {at + GAP, y + in}), 0, 0);
    if (above) kit_shape(&k, KIT_P({at + GAP, y}, {tip_x, tip_y}, {at + GAP + 12, y - 5}), 2, 1);
    kit_lines(&k, KIT_P({at - GAP, y}, {tip_x, tip_y}, {at + GAP, y}), KIT.pen_sheet * .9f, 1, 1);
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
    int x = b.x + (b.w - w) / 2, man = b.x + b.w / 2 - MAN;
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
    kit_fill(p, (box){w.x + w.w - 9, w.y + (int)((long long)(w.h - bar) * top / last), 6, (int)bar}, kit_now()->line);
}

/* ---- the Control Panel ---- */
static const uint8_t panel_sign[8] = {SIGN_WIFI, SIGN_DARK, SIGN_ROTATE, SIGN_SHOT, SIGN_CLEAN, SIGN_SLEEP, SIGN_RESTART, SIGN_POWER};
static const box panel_at = {24, 44, 1024, 580}; /* what he uses often is big and says its name, the rest small; what switches the Kindle off stands apart (his, 25 Dec 2026) */
static const box symbol_at[8] = {{72, 296, 436, 152}, {532, 296, 220, 152}, {776, 296, 220, 152}, {72, 494, 124, 92}, {220, 494, 124, 92}, {368, 494, 124, 92}, {724, 494, 124, 92}, {872, 494, 124, 92}};
box kit_panel_box(void) { return kit_shadow_box(panel_at); }
kit_slide kit_panel_light(const kit_panel *s) { return (kit_slide){{64, 158, 936, 88}, s->level, 10, 1}; }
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
static void tile(paper *p, box b, int sign, int state, const char *name, const char *more) { /* more: a second line, and all of it beside the sign instead of below it */
    char fit[64];
    kit_pen k = kit_take(p, 200 + (unsigned)sign);
    const int deep = kit_deep(b.h);
    const box f = kit_front(b, deep);
    const float mx = f.x + f.w / 2.f, my = f.y + f.h / 2.f;
    k.pale = state == KIT_NOT, kit_block(&k, b, deep, KIT.pen_button, state == KIT_ON), k.turned = state == KIT_ON;
    k.k = more ? 1.5f : 1.25f, k.x = more ? f.x + 76.f : mx, k.y = more ? my : my - 20, kit_sign(&k, sign, 0, 0), k.k = 1, k.x = k.y = 0;
    if (!more) { kit_write(&k, name, mx, f.y + f.h - 20.f, 25.6f, KIT_MIDDLE, 0, 1); return; }
    kit_write(&k, name, f.x + 148.f, my - 6, 30.4f, KIT_LEFT, 0, 1), kit_hand_fit(more, 24, f.w - 170, fit, sizeof fit), kit_write(&k, fit, f.x + 148.f, my + 36, 24, KIT_LEFT, 0, 1);
}
void kit_panel_draw(paper *p, const kit_panel *s) {
    kit_sheet(p, panel_at);
    kit_pen k = kit_take(p, 91);
    float x = s->time ? kit_write(&k, s->time, 72, 124, 24, KIT_LEFT, 0, 1) + 14 : 72;
    if (x < 172) x = 172;
    if (s->date) kit_write(&k, s->date, x, 124, 20.8f, KIT_LEFT, 0, 1);
    battery(p, 950, 100, s->battery, s->charging);
    char percent[8];
    snprintf(percent, sizeof percent, "%d%%", s->battery < 0 ? 0 : s->battery > 100 ? 100 : s->battery);
    kit_hand(p, percent, 938, 124, 20.8f, KIT_RIGHT);
    int end = 938 - (int)ceilf(kit_hand_width(percent, 20.8f)) - 24;
    if (s->computer) linked(p, (float)end - 34, 102);
    kit_slide l = kit_panel_light(s);
    kit_slider(p, &l);
    int wifi = s->state[0] != KIT_ON ? SIGN_NO_WIFI : s->wifi == 1 ? SIGN_WIFI_1 : s->wifi == 2 ? SIGN_WIFI_2 : SIGN_WIFI;
    tile(p, symbol_at[0], wifi, s->state[0], "Wi-Fi", s->net ? s->net : s->state[0] == KIT_ON ? "Not connected" : "Off");
    tile(p, symbol_at[1], SIGN_DARK, s->state[1], "Dark", 0), tile(p, symbol_at[2], SIGN_ROTATE, s->state[2], "Rotate", 0);
    for (int i = 3; i < 8; i++) kit_symbol(p, symbol_at[i], panel_sign[i], s->state[i]);
}
int kit_panel_hit(const kit_panel *s, int x, int y, box *dark) {
    if (!box_has(panel_at, x, y)) return -1;
    int n = kit_nearest(symbol_at, 8, x, y);
    if (n < 0 || s->state[n] == KIT_NOT) return n < 0 && box_has(kit_panel_light(s).at, x, y) ? PANEL_LIGHT : PANEL_SHEET;
    tell(dark, symbol_at[n]);
    return n;
}
