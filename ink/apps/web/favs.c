/* favs.c: the favourites: icons by hand, each after its site's own sign. The computer's start page is only an address: what shows there is drawn here. All about a favourite is
 * one row of `all`, and their order there is the order on the page. */
#include "web.h"
#include <math.h>
#include <stdio.h>
#include <string.h>

/* Each icon fills about 150 x 150 dots around x, y. Drawn by hand, after the site's own sign. */
static void fav_google(kit_pen *k, float x, float y) { /* the G */
    kit_pt p[15];
    for (int i = 0; i < 15; i++) { float a = -.72f - i * 5.3f / 14; p[i] = (kit_pt){x + 56 * cosf(a), y + 56 * sinf(a)}; }
    kit_line(k, p, 15, 21, 1.6f, 1);
    kit_lines(k, KIT_P({x + 4, y + 4}, {x + 60, y + 3}, {x + 57, y + 22}), 20, 1.3f, 1);
}
static void fav_x(kit_pen *k, float x, float y) { /* a broad stroke, hollow, over a thin one */
    kit_line(k, KIT_P({x + 58, y - 66}, {x - 58, y + 66}), 11, 1.6f, 1);
    kit_shape(k, KIT_P({x - 66, y - 66}, {x - 28, y - 66}, {x + 66, y + 66}, {x + 28, y + 66}), 9, 0);
}
static void fav_nalanda(kit_pen *k, float x, float y) { /* Moodle's m with the scholar's cap */
    kit_line(k, KIT_P({x - 56, y + 64}, {x - 56, y - 4}), 19, 1.5f, 1);
    kit_line(k, KIT_P({x - 56, y + 14}, {x - 40, y - 10}, {x - 14, y - 10}, {x, y + 14}, {x, y + 64}), 19, 1.5f, 1);
    kit_line(k, KIT_P({x, y + 14}, {x + 16, y - 10}, {x + 42, y - 10}, {x + 56, y + 14}, {x + 56, y + 64}), 19, 1.5f, 1);
    kit_shape(k, KIT_P({x - 74, y - 40}, {x - 14, y - 66}, {x + 46, y - 44}, {x - 14, y - 20}), 6, 1);
    kit_line(k, KIT_P({x - 68, y - 38}, {x - 72, y - 16}, {x - 70, y + 2}), 5, 1.3f, 1);
}
static void fav_academic(kit_pen *k, float x, float y) { /* the clock tower of the campus */
    kit_shape(k, KIT_P({x - 26, y - 34}, {x + 26, y - 35}, {x + 27, y + 66}, {x - 27, y + 66}), 7, 0);
    kit_shape(k, KIT_P({x - 34, y - 34}, {x, y - 74}, {x + 34, y - 35}), 7, 1);
    kit_oval(k, x, y - 8, 16, 16, 5, 0);
    kit_line(k, KIT_P({x, y - 18}, {x, y - 8}, {x, y - 8}, {x + 8, y - 4}), 4, .6f, 1);
    kit_shape(k, KIT_P({x - 10, y + 66}, {x - 10, y + 38}, {x + 10, y + 38}, {x + 10, y + 66}), 5, 1);
    kit_lines(k, KIT_P({x - 27, y + 24}, {x - 72, y + 24}, {x - 72, y + 66}), 7, 1.3f, 1);
    kit_lines(k, KIT_P({x + 27, y + 24}, {x + 72, y + 24}, {x + 72, y + 66}), 7, 1.3f, 1);
    for (int i = -1; i < 2; i += 2) kit_line(k, KIT_P({x + i * 50.f, y + 40}, {x + i * 50.f, y + 54}), 7, .8f, 1);
    kit_line(k, KIT_P({x - 76, y + 67}, {x + 76, y + 66}), 7, 1.3f, 1);
}
static void fav_ssms(kit_pen *k, float x, float y) { /* the mess: a plate, a fork, a spoon */
    kit_oval(k, x, y, 40, 40, 7, 0);
    kit_oval(k, x, y, 22, 22, 4, 0);
    kit_line(k, KIT_P({x - 64, y - 14}, {x - 64, y + 64}), 8, 1.3f, 1);
    kit_line(k, KIT_P({x - 78, y - 62}, {x - 77, y - 28}, {x - 64, y - 14}, {x - 51, y - 28}, {x - 50, y - 62}), 6, 1.2f, 1);
    kit_line(k, KIT_P({x - 64, y - 62}, {x - 64, y - 16}), 6, 1.0f, 1);
    kit_oval(k, x + 64, y - 38, 14, 25, 6, 0);
    kit_line(k, KIT_P({x + 64, y - 12}, {x + 64, y + 64}), 8, 1.3f, 1);
}
static void fav_studydeck(kit_pen *k, float x, float y) { /* its sign: the clock tower, white on a black disc */
    kit_oval(k, x, y, 73, 73, 5, 1);
    kit_shape(k, KIT_P({x - 38, y + 56}, {x - 38, y + 16}, {x - 22, y + 14}, {x - 22, y - 2}, {x - 16, y - 4}, {x - 15, y - 26}, {x, y - 46}, {x + 15, y - 26}, {x + 16, y - 4}, {x + 22, y - 2},
                    {x + 22, y + 14}, {x + 38, y + 16}, {x + 38, y + 56}), 3, 0);
    kit_line(k, KIT_P({x, y - 60}, {x, y - 44}), 7, .5f, 0);
    for (int i = -1; i < 2; i += 2) kit_line(k, KIT_P({x + i * 5.5f, y - 22}, {x + i * 5.5f, y - 6}), 5, .4f, 1);
    kit_oval(k, x, y + 30, 16, 16, 5, 0);
    kit_line(k, KIT_P({x, y + 20}, {x, y + 30}, {x, y + 30}, {x + 8, y + 31}), 4, .5f, 1);
}
static void fav_claude(kit_pen *k, float x, float y) { /* the spark: twelve uneven rays */
    static const unsigned char far[12] = {72, 62, 70, 64, 74, 60, 70, 66, 72, 62, 68, 64};
    for (int i = 0; i < 12; i++) {
        float a = i * (float)M_PI / 6 + (i % 3 - 1) * .06f, c = cosf(a), s = sinf(a);
        kit_line(k, KIT_P({x + 6 * c, y + 6 * s}, {x + far[i] * c, y + far[i] * s}), 12, 1.6f, 1);
    }
}
static void fav_code(kit_pen *k, float x, float y) { /* Claude Code's little creature */
    kit_shape(k, KIT_P({x - 52, y - 46}, {x + 52, y - 47}, {x + 52, y - 14}, {x + 74, y - 14}, {x + 74, y + 10}, {x + 52, y + 10}, {x + 52, y + 32},
                    {x - 52, y + 32}, {x - 52, y + 10}, {x - 74, y + 10}, {x - 74, y - 14}, {x - 52, y - 14}), 5, 1);
    for (int i = 0; i < 4; i++) { static const signed char at[4] = {-42, -20, 20, 42}; kit_line(k, KIT_P({x + at[i], y + 32}, {x + at[i], y + 58}), 13, .8f, 1); }
    for (int i = -1; i < 2; i += 2) kit_line(k, KIT_P({x + i * 27.f, y - 24}, {x + i * 27.f, y - 6}), 10, .5f, 0);
}
static void fav_wikipedia(kit_pen *k, float x, float y) { /* the W of two crossed Vs, with its serifs */
    kit_line(k, KIT_P({x - 58, y - 48}, {x - 26, y + 52}), 13, 1.4f, 1);
    kit_line(k, KIT_P({x - 26, y + 52}, {x + 16, y - 48}), 6, 1.2f, 1);
    kit_line(k, KIT_P({x - 14, y - 48}, {x + 26, y + 52}), 13, 1.4f, 1);
    kit_line(k, KIT_P({x + 26, y + 52}, {x + 60, y - 48}), 6, 1.2f, 1);
    static const signed char at[4][2] = {{-76, -40}, {-28, 2}, {4, 30}, {44, 76}};
    for (int i = 0; i < 4; i++) if (i != 2) kit_line(k, KIT_P({x + at[i][0], y - 50}, {x + at[i][1], y - 51}), 6, .8f, 1);
}
static void fav_youtube(kit_pen *k, float x, float y) { /* the black box with the play sign */
    kit_shape(k, KIT_P({x - 60, y - 52}, {x + 60, y - 53}, {x + 73, y - 40}, {x + 74, y + 39}, {x + 61, y + 52}, {x - 60, y + 53}, {x - 74, y + 40}, {x - 74, y - 39}), 6, 1);
    kit_shape(k, KIT_P({x - 20, y - 28}, {x + 32, y}, {x - 20, y + 28}), 3, 0);
}

static const struct { const char *name, *url; void (*icon)(kit_pen *, float x, float y); } all[] = {
    {"Google", "https://www.google.com", fav_google},
    {"X", "https://x.com", fav_x},
    {"Nalanda", "https://nalanda.bits-pilani.ac.in/my", fav_nalanda},
    {"AUGSD", "https://academic.bits-pilani.ac.in", fav_academic},
    {"SSMS", "https://www.ssms-pilani.in", fav_ssms},
    {"StudyDeck", "https://studydeck.bits-sutechteam.org", fav_studydeck},
    {"claude.dev", "https://claude.dev", fav_claude},
    {"Claude Code docs", "https://code.claude.com/docs/en/overview", fav_code},
    {"YouTube", "https://www.youtube.com", fav_youtube},
    {"Wikipedia", "https://www.wikipedia.org", fav_wikipedia},
};
enum { MANY = sizeof all / sizeof *all, LEFT = 56, TOP = 238, CELL_H = 296, GAP = 48, TILE_H = 188 };
static box cell(int page, int i) { /* on a page so wide: three beside each other, or five when he has turned it */
    const int cols = page > WIRE_W ? 5 : 3, w = (page - 2 * LEFT + GAP) / cols;
    return (box){LEFT + i % cols * w, TOP + i / cols * CELL_H, w - GAP, CELL_H - 6}; /* the first begins and the last ends at the edges of the page */
}
const char *favs_at(int page, int x, int y, box *dark) {
    for (int i = 0; i < MANY; i++) if (box_has(cell(page, i), x, y)) return *dark = cell(page, i), all[i].url;
    return 0;
}
static void name(paper *p, const char *t, int x, int y, int room) { /* in two lines where one is too narrow */
    char a[64];
    const char *cut = strrchr(t, ' ');
    if (!cut || kit_hand_width(t, 35) <= room) { kit_hand(p, t, (float)x, (float)y, 35, KIT_MIDDLE); return; }
    snprintf(a, sizeof a, "%.*s", (int)(cut - t), t);
    kit_hand(p, a, (float)x, (float)y, 35, KIT_MIDDLE), kit_hand(p, cut + 1, (float)x, (float)y + 44, 35, KIT_MIDDLE);
}
void favs_draw(paper *p) {
    for (int i = 0; i < MANY; i++) {
        box b = cell(p->w, i);
        if (box_empty(box_cut(b, p->clip))) continue;
        kit_pen k = kit_take(p, 700 + (unsigned)i * 40);
        kit_block(&k, (box){b.x, b.y, b.w, TILE_H}, kit_deep(TILE_H), KIT.pen_button * .9f, 0); /* each one stands on a block of its own */
        all[i].icon(&k, b.x + b.w / 2.f - 4, b.y + 96.f);
        name(p, all[i].name, b.x + b.w / 2, b.y + 234, b.w);
    }
    const char *more = "For another page, tap the middle of the top edge.";
    kit_text(p, KIT_PLAIN, 28, (p->w - kit_width(KIT_PLAIN, 28, more)) / 2, p->h - 50, more, kit_now()->hint);
}
