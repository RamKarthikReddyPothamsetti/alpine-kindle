/* handui.h: title line, buttons, switches and menus by hand. Included by ui.h, after rect and hit(). Pages and sizes: design/inkos/round2/src/insides.js. */
#ifndef HANDUI_H
#define HANDUI_H
#include "who.h"

/* Who stands on the title line of which page, and where. */
static const struct { const char *title; const hand_pic *who; int x; } hand_who[] = {
    {"Books", &who_Books, 944}, {"Notes", &who_Notes, 610}, {"Files", &who_Files, 900}, {"Settings", &who_Settings, 890}, {"Sonnet", &who_AI, 640}, {"Wi-Fi", &who_WiFi, 900},
    {"Video", &who_Video, 900}, {"Battery", &who_Battery, 900}, {"This Kindle", &who_Kindle, 930}, {"Web", &who_Web, 900},
};
/* A figure put on the page: remember it and its moving pictures, and save the background under its common box before it is drawn. */
static void hand_put_who(const hand_pic *p, int x, int y) {
    const unsigned char *const *moves = 0;
    int n = 0;
    for (int i = 0; i < (int)(sizeof hand_who_moves / sizeof *hand_who_moves); i++)
        if (hand_who_moves[i].still == p) { moves = hand_who_moves[i].moves, n = hand_who_moves[i].n; break; }
    if (moves) who_buttons_reset(), who_begin_put(p->bits, p->x, p->y, p->w, p->h, x, y, moves, n);
    hand_put(p, x, y);
    if (moves) who_end_put();
}
#undef hand_put
#define hand_put(p, x, y) hand_put_who((p), (x), (y))

static void hand_back(int x, int cy) { /* the arrow that leads back, its tip at x */
    hand_on(), pen_seed(90);
    pen_line(PEN_P({x + 38.f, cy - 33.f}, {(float)x, (float)cy}, {(float)x, (float)cy}, {x + 40.f, cy + 32.f}), 6, 1.3f, 1);
    pen_line(PEN_P({x + 2.f, (float)cy}, {x + 74.f, cy - 3.f}), 6, 1.3f, 1);
}
/* The title line at the top of a page: back, the name, the line; with person 1 the one who lives there. Draws on what is there. */
static PEN_U void hand_head(const char *title, int person) {
    char fit[96];
    who_page_forget();
    hand_back(59, 84);
    hand_fit(title, 3.7f, W - 170 - 60, fit, sizeof fit);
    hand_write(fit, 160, 110, 3.7f, 0, 1);
    hand_on(), pen_seed(95);
    pen_lines(PEN_P({0, HEADER_H - 1.f}, {400, HEADER_H - 3.f}, {(float)W, HEADER_H - 1.f}), 4, 1.3f, 1);
    for (int i = 0; person && i < (int)(sizeof hand_who / sizeof *hand_who); i++)
        if (!strcmp(title, hand_who[i].title)) hand_put(hand_who[i].who, hand_who[i].x, HEADER_H - 5);
}
static PEN_U void hand_page(const char *title) {
    who_page_forget();
    fill(0, 0, W, H, WHITE);
    hand_paper = 1, hand_grid(0, 0, W, H);
    hand_head(title, 1);
}
static PEN_U void hand_button(rect r, const char *label, int filled) {
    char fit[96];
    who_button_add(r.x, r.y, r.w, r.h);
    float k = r.h > 90 ? 2.4f : r.h >= 60 ? 2.1f : 1.7f;
    while (k > 1.6f && hand_width(label, k) > r.w - 26) k -= .1f;
    hand_fit(label, k, r.w - 20, fit, sizeof fit);
    hand_box(r.x + 3, r.y + 3, r.w - 6, r.h - 6, 5, filled ? 1 : 0);
    hand_write(fit, r.x + r.w / 2, r.y + r.h / 2 + (int)(6.6f * k), k, 1, !filled);
}
/* On or off, the same switch everywhere; its name to the right. y: its middle. Wide: 96, high: 54. */
static PEN_U void hand_toggle(int x, int y, int on, const char *name, float k) {
    hand_on(), pen_seed(x + y);
    pen_shape(PEN_P({(float)x, y - 25.f}, {x + 96.f, y - 27.f}, {x + 97.f, y + 25.f}, {x + 1.f, y + 27.f}), 5, on ? 1 : 0);
    if (on) pen_disc(x + 70, y, 17, 0); else pen_disc(x + 27, y, 16, 1);
    if (name) hand_write(name, x + 118, y + 16, k, 0, 1);
}
static PEN_U void hand_arrow(int x, int y) { /* this row leads to a page of its own */
    hand_on(), pen_seed(x + y);
    pen_line(PEN_P({x - 8.f, y - 15.f}, {x + 8.f, (float)y}, {x + 8.f, (float)y}, {x - 8.f, y + 15.f}), 5, 1.3f, 1);
}

/* His rule (21 Dec 2026): the tools for one thing open right beside that thing: below it, above it without room, never over it. */
enum { HAND_MENU_ROW = 92, HAND_MENU_PAD = 10 };
/* The box of a menu with n tools, w wide, for this thing; where: the x the tip points at. */
static PEN_U rect hand_menu_box(rect thing, int n, int w, int where) {
    int h = n * HAND_MENU_ROW + 2 * HAND_MENU_PAD, below = thing.y + thing.h + 34 + h + 12 <= H, x = where - w / 2;
    if (x + w > W - 56) x = W - 56 - w;
    if (x < 56) x = w > W - 112 ? (W - w) / 2 : 56; /* the edge of the page */
    int y = below ? thing.y + thing.h + 34 : thing.y - 34 - h;
    return (rect){x, y < 8 ? 8 : y, w, h};
}
/* A speech bubble around box whose tip points at the thing. Everything within 12 dots of it is drawn anew: refresh box grown by 40. */
static PEN_U void hand_bubble(rect b, rect thing, int where) {
    float x = b.x, y = b.y, w = b.w, h = b.h, e = 22, t = where < b.x + 50 ? b.x + 50 : where > b.x + b.w - 50 ? b.x + b.w - 50 : where;
    int under = b.y >= thing.y + thing.h;
    hand_quiet++, fill(b.x - 12, b.y - 12, b.w + 24, b.h + 24, WHITE), hand_quiet--;
    hand_on(), pen_seed(640);
    if (under) pen_shape(PEN_P({x, y + 2}, {t - e, y}, {(float)where, thing.y + thing.h + 2.f}, {t + e, y + 1}, {x + w, y}, {x + w - 2, y + h}, {x + 2, y + h - 1}), 6, 0);
    else pen_shape(PEN_P({x, y + 2}, {x + w, y}, {x + w - 2, y + h}, {t + e, y + h}, {(float)where, thing.y - 2.f}, {t - e, y + h - 1}, {x + 2, y + h - 1}), 6, 0);
}
/* The whole menu: a ring around the thing, the bubble, the tools by hand. Returns its box; hand_menu_at() says which tool a tap means (-1: none). */
static PEN_U rect hand_menu(rect thing, const char *const *tools, int n, int w, int where) {
    rect b = hand_menu_box(thing, n, w, where);
    hand_on(), pen_seed(630);
    pen_shape(PEN_P({thing.x + 4.f, thing.y + 6.f}, {thing.x + thing.w - 4.f, thing.y + 4.f}, {thing.x + thing.w - 6.f, thing.y + thing.h - 6.f}, {thing.x + 6.f, thing.y + thing.h - 5.f}), 5, -1);
    hand_bubble(b, thing, where);
    for (int i = 0; i < n; i++) {
        int y = b.y + HAND_MENU_PAD + i * HAND_MENU_ROW;
        char fit[96];
        if (i) hand_rule(b.x + 28, b.x + b.w - 28, y, 2.6f);
        hand_fit(tools[i], 2.6f, b.w - 70, fit, sizeof fit);
        hand_write(fit, b.x + 40, y + 62, 2.6f, 0, 1);
    }
    return b;
}
static PEN_U int hand_menu_at(rect b, int n, int x, int y) {
    int i = y < b.y + HAND_MENU_PAD ? 0 : (y - b.y - HAND_MENU_PAD) / HAND_MENU_ROW;
    return hit(b, x, y) ? i < n ? i : n - 1 : -1;
}
#endif
