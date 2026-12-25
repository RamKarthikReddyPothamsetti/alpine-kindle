/* favs.h: the Favourites page of Web: icons by hand, each after its site's own sign, the names in handwriting. The Mac's start page (start.html) is only
 * its address: what shows there is drawn here. Everything about a favourite is one row of fav_all; the order there is the order on the page. */
#ifndef FAVS_H
#define FAVS_H

/* Each icon fills about 150 x 150 dots around x, y. Pure black and white, for A2. */
static void fav_google(float x, float y) { /* the G */
    pen_pt p[15];
    for (int i = 0; i < 15; i++) { float a = -.72f - i * 5.3f / 14; p[i] = (pen_pt){x + 56 * cosf(a), y + 56 * sinf(a)}; }
    pen_line(p, 15, 21, 1.6f, 1);
    pen_lines(PEN_P({x + 4, y + 4}, {x + 60, y + 3}, {x + 57, y + 22}), 20, 1.3f, 1);
}
static void fav_x(float x, float y) { /* a broad stroke, hollow, over a thin one */
    pen_line(PEN_P({x + 58, y - 66}, {x - 58, y + 66}), 11, 1.6f, 1);
    pen_shape(PEN_P({x - 66, y - 66}, {x - 28, y - 66}, {x + 66, y + 66}, {x + 28, y + 66}), 9, 0);
}
static void fav_nalanda(float x, float y) { /* Moodle's m with the scholar's cap */
    pen_line(PEN_P({x - 56, y + 64}, {x - 56, y - 4}), 19, 1.5f, 1);
    pen_line(PEN_P({x - 56, y + 14}, {x - 40, y - 10}, {x - 14, y - 10}, {x, y + 14}, {x, y + 64}), 19, 1.5f, 1);
    pen_line(PEN_P({x, y + 14}, {x + 16, y - 10}, {x + 42, y - 10}, {x + 56, y + 14}, {x + 56, y + 64}), 19, 1.5f, 1);
    pen_shape(PEN_P({x - 74, y - 40}, {x - 14, y - 66}, {x + 46, y - 44}, {x - 14, y - 20}), 6, 1);
    pen_line(PEN_P({x - 68, y - 38}, {x - 72, y - 16}, {x - 70, y + 2}), 5, 1.3f, 1);
}
static void fav_academic(float x, float y) { /* the clock tower of the campus */
    pen_shape(PEN_P({x - 26, y - 34}, {x + 26, y - 35}, {x + 27, y + 66}, {x - 27, y + 66}), 7, 0);
    pen_shape(PEN_P({x - 34, y - 34}, {x, y - 74}, {x + 34, y - 35}), 7, 1);
    pen_oval(x, y - 8, 16, 16, 5, 0);
    pen_line(PEN_P({x, y - 18}, {x, y - 8}, {x, y - 8}, {x + 8, y - 4}), 4, .6f, 1);
    pen_shape(PEN_P({x - 10, y + 66}, {x - 10, y + 38}, {x + 10, y + 38}, {x + 10, y + 66}), 5, 1);
    pen_lines(PEN_P({x - 27, y + 24}, {x - 72, y + 24}, {x - 72, y + 66}), 7, 1.3f, 1);
    pen_lines(PEN_P({x + 27, y + 24}, {x + 72, y + 24}, {x + 72, y + 66}), 7, 1.3f, 1);
    for (int i = -1; i < 2; i += 2) pen_line(PEN_P({x + i * 50.f, y + 40}, {x + i * 50.f, y + 54}), 7, .8f, 1);
    pen_line(PEN_P({x - 76, y + 67}, {x + 76, y + 66}), 7, 1.3f, 1);
}
static void fav_ssms(float x, float y) { /* the mess: a plate, a fork, a spoon */
    pen_oval(x, y, 40, 40, 7, 0);
    pen_oval(x, y, 22, 22, 4, 0);
    pen_line(PEN_P({x - 64, y - 14}, {x - 64, y + 64}), 8, 1.3f, 1);
    pen_line(PEN_P({x - 78, y - 62}, {x - 77, y - 28}, {x - 64, y - 14}, {x - 51, y - 28}, {x - 50, y - 62}), 6, 1.2f, 1);
    pen_line(PEN_P({x - 64, y - 62}, {x - 64, y - 16}), 6, 1.0f, 1);
    pen_oval(x + 64, y - 38, 14, 25, 6, 0);
    pen_line(PEN_P({x + 64, y - 12}, {x + 64, y + 64}), 8, 1.3f, 1);
}
static void fav_studydeck(float x, float y) { /* its sign: the clock tower, white on a black disc */
    pen_oval(x, y, 73, 73, 5, 1);
    pen_shape(PEN_P({x - 38, y + 56}, {x - 38, y + 16}, {x - 22, y + 14}, {x - 22, y - 2}, {x - 16, y - 4}, {x - 15, y - 26}, {x, y - 46}, {x + 15, y - 26}, {x + 16, y - 4}, {x + 22, y - 2},
                    {x + 22, y + 14}, {x + 38, y + 16}, {x + 38, y + 56}), 3, 0);
    pen_line(PEN_P({x, y - 60}, {x, y - 44}), 7, .5f, 0);
    for (int i = -1; i < 2; i += 2) pen_line(PEN_P({x + i * 5.5f, y - 22}, {x + i * 5.5f, y - 6}), 5, .4f, 1);
    pen_oval(x, y + 30, 16, 16, 5, 0);
    pen_line(PEN_P({x, y + 20}, {x, y + 30}, {x, y + 30}, {x + 8, y + 31}), 4, .5f, 1);
}
static void fav_claude(float x, float y) { /* the spark: twelve uneven rays */
    static const unsigned char far[12] = {72, 62, 70, 64, 74, 60, 70, 66, 72, 62, 68, 64};
    for (int i = 0; i < 12; i++) {
        float a = i * (float)M_PI / 6 + (i % 3 - 1) * .06f, c = cosf(a), s = sinf(a);
        pen_line(PEN_P({x + 6 * c, y + 6 * s}, {x + far[i] * c, y + far[i] * s}), 12, 1.6f, 1);
    }
}
static void fav_code(float x, float y) { /* Claude Code's little creature */
    pen_shape(PEN_P({x - 52, y - 46}, {x + 52, y - 47}, {x + 52, y - 14}, {x + 74, y - 14}, {x + 74, y + 10}, {x + 52, y + 10}, {x + 52, y + 32},
                    {x - 52, y + 32}, {x - 52, y + 10}, {x - 74, y + 10}, {x - 74, y - 14}, {x - 52, y - 14}), 5, 1);
    for (int i = 0; i < 4; i++) { static const signed char at[4] = {-42, -20, 20, 42}; pen_line(PEN_P({x + at[i], y + 32}, {x + at[i], y + 58}), 13, .8f, 1); }
    for (int i = -1; i < 2; i += 2) pen_line(PEN_P({x + i * 27.f, y - 24}, {x + i * 27.f, y - 6}), 10, .5f, 0);
}
static void fav_wikipedia(float x, float y) { /* the W of two crossed Vs, with its serifs */
    pen_line(PEN_P({x - 58, y - 48}, {x - 26, y + 52}), 13, 1.4f, 1);
    pen_line(PEN_P({x - 26, y + 52}, {x + 16, y - 48}), 6, 1.2f, 1);
    pen_line(PEN_P({x - 14, y - 48}, {x + 26, y + 52}), 13, 1.4f, 1);
    pen_line(PEN_P({x + 26, y + 52}, {x + 60, y - 48}), 6, 1.2f, 1);
    static const signed char at[4][2] = {{-76, -40}, {-28, 2}, {4, 30}, {44, 76}};
    for (int i = 0; i < 4; i++) if (i != 2) pen_line(PEN_P({x + at[i][0], y - 50}, {x + at[i][1], y - 51}), 6, .8f, 1);
}
static void fav_youtube(float x, float y) { /* the black box with the play sign */
    pen_shape(PEN_P({x - 60, y - 52}, {x + 60, y - 53}, {x + 73, y - 40}, {x + 74, y + 39}, {x + 61, y + 52}, {x - 60, y + 53}, {x - 74, y + 40}, {x - 74, y - 39}), 6, 1);
    pen_shape(PEN_P({x - 20, y - 28}, {x + 32, y}, {x - 20, y + 28}), 3, 0);
}

static const struct { const char *name, *url; void (*icon)(float x, float y); } fav_all[] = {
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
enum { FAVS = sizeof fav_all / sizeof *fav_all, FAV_X = 56, FAV_Y = 160, FAV_H = 302, FAV_LEAST = 320 };
#define FAV_COLS ((W - 2 * FAV_X) / FAV_LEAST) /* 3 upright, 4 sideways */
#define FAV_GAP 48 /* between two of them; the first begins and the last ends at the edges of the page */
#define FAV_W ((W - 2 * FAV_X + FAV_GAP) / FAV_COLS)
/* The place of the i-th on the page: a tap anywhere in it opens it. */
static rect fav_cell(int i) { return (rect){FAV_X + i % FAV_COLS * FAV_W, FAV_Y + i / FAV_COLS * FAV_H, FAV_W - FAV_GAP, FAV_H}; }
static int fav_at(int x, int y) {
    for (int i = 0; i < FAVS; i++) if (hit(fav_cell(i), x, y)) return i;
    return -1;
}
/* A name in two lines where one is too narrow. */
static void fav_name(const char *name, int cx, int y) {
    char a[64];
    const char *cut = strrchr(name, ' ');
    if (!cut || hand_width(name, 2.5f) <= FAV_W - FAV_GAP) { hand_write(name, cx, y, 2.5f, 1, 1); return; }
    snprintf(a, sizeof a, "%.*s", (int)(cut - name), name);
    hand_write(a, cx, y, 2.5f, 1, 1), hand_write(cut + 1, cx, y + 46, 2.5f, 1, 1);
}
/* His computer makes the pages: a laptop (the offline browser shows a snail there; his, 24 Dec 2026). x, y: its corner. */
static void way_sign(float x, float y) { pen_box(x + 6, y, 28, 18, 3, 0), pen_lines(PEN_P({x, y + 25}, {x + 40, y + 25}), 3.6f, .6f, 1); }
/* A block as InkOS builds them (kit_block in ink/kit/parts.c): a white front, one small square missing at each corner, a black side at the right and above. */
static void fav_block(float x, float y, float w, float h) {
    const float d = 8, u = 4, n = 8, x1 = x + w - d, y0 = y + u, y1 = y + h;
    pen_shape(PEN_P({x + n, y0}, {x + n + d, y0 - u}, {x1 - n + d, y0 - u}, {x1 - n + d, y0 + n - u}, {x1 + d, y0 + n - u}, {x1 + d, y1 - n - u}, {x1 - n + d, y1 - n - u}, {x1 - n + d, y1 - u}, {x1 - n, y1}), 2, 1);
    pen_shape(PEN_P({x + n, y0}, {x1 - n, y0}, {x1 - n, y0 + n}, {x1, y0 + n}, {x1, y1 - n}, {x1 - n, y1 - n}, {x1 - n, y1}, {x + n, y1}, {x + n, y1 - n}, {x, y1 - n}, {x, y0 + n}, {x + n, y0 + n}), 3.6f, 0);
}
/* The page into fb, which is W wide and H high: the caller sees to that. */
static void fav_draw(void) {
    hand_page("Favourites");
    hand_put(&who_Web, W - 172, HEADER_H - 5);
    way_sign(568, 88);
    for (int i = 0; i < FAVS; i++) {
        rect r = fav_cell(i);
        hand_on(), pen_seed(700 + i * 40);
        fav_block(r.x, r.y + 10, r.w, 188); /* each one stands on a block of its own */
        fav_all[i].icon(r.x + r.w / 2.f - 4, r.y + 106.f);
        fav_name(fav_all[i].name, r.x + r.w / 2, r.y + 250);
    }
    hand_paper = 0;
}
#endif
