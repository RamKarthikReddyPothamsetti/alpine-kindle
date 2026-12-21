/* bookhand.h: the small drawn things Books needs besides hand.h: plain text on a baseline,
 * the dictionary book and ribbon of the reading menu, the shelf's books and its line of progress.
 * Included by books.c after ui.h, so hand.h and pen.h are there. */
#ifndef BOOKHAND_H
#define BOOKHAND_H

/* Plain letters with their baseline at base. */
static void bh_plain(font *f, int px, int x, int base, const char *t, unsigned char ink) {
    text(f, px, x, base - font_ascent(f, px), t, ink);
}
static void bh_plain_c(font *f, int px, int cx, int base, const char *t, unsigned char ink) {
    bh_plain(f, px, cx - text_width(f, px, t) / 2, base, t, ink);
}
static void bh_plain_r(font *f, int px, int rx, int base, const char *t, unsigned char ink) {
    bh_plain(f, px, rx - text_width(f, px, t), base, t, ink);
}
static void bh_plain_fit(font *f, int px, int x, int base, int room, const char *t, unsigned char ink) {
    char fit[320];
    text_fit(f, px, t, room, fit, sizeof fit);
    bh_plain(f, px, x, base, fit, ink);
}

/* The dictionary's sign: a small thick book by hand (it was a magnifier). */
static PEN_U void bh_search(int cx, int cy) {
    hand_on(), pen_seed(701);
    /* the back cover and its thickness, the front cover, the spine and two lines of title */
    pen_shape(PEN_P({cx - 20.f, cy - 26.f}, {cx + 20.f, cy - 30.f}, {cx + 27.f, cy - 24.f}, {cx + 27.f, cy + 30.f},
                    {cx + 17.f, cy + 35.f}, {cx - 19.f, cy + 31.f}), 5.5f, 0);
    pen_line(PEN_P({cx - 10.f, cy - 25.f}, {cx - 10.f, cy + 30.f}), 7, 1.3f, 1);
    pen_line(PEN_P({cx + 17.f, cy - 24.f}, {cx + 18.f, cy + 29.f}), 3.6f, 1.3f, 1);
    pen_line(PEN_P({cx - 2.f, cy - 11.f}, {cx + 10.f, cy - 13.f}), 4.5f, 1.3f, 1);
    pen_line(PEN_P({cx - 1.f, cy + 1.f}, {cx + 10.f, cy - 1.f}), 4.5f, 1.3f, 1);
    pen_line(PEN_P({cx, cy + 13.f}, {cx + 11.f, cy + 11.f}), 4.5f, 1.3f, 1);
}
/* The ribbon on the title line of the reading menu; filled when this page is marked. */
static void bh_bookmark(int x, int y, int filled) {
    hand_on(), pen_seed(702);
    pen_shape(PEN_P({(float)x, (float)y + 1}, {(float)x + 36, (float)y}, {(float)x + 37, (float)y + 67},
                    {(float)x + 18, (float)y + 51}, {(float)x + 1, (float)y + 68}), 5, filled ? 1 : 0);
}
static void bh_minus(int cx, int cy) {
    hand_on(), pen_seed(703);
    pen_line(PEN_P({cx - 20.f, (float)cy}, {cx + 20.f, (float)cy - 1.f}), 7, 1.3f, 1);
}
static void bh_plus(int cx, int cy) {
    hand_on(), pen_seed(704);
    pen_line(PEN_P({cx - 22.f, (float)cy}, {cx + 22.f, (float)cy - 1.f}), 7, 1.3f, 1);
    pen_line(PEN_P({(float)cx, cy - 22.f}, {(float)cx, cy + 22.f}), 7, 1.3f, 1);
}
/* A little book standing on the shelf, cover by turns: lines, hatched, a circle. */
static void bh_book(int row, int y) {
    int b = 18 + row % 3 * 8;
    hand_on(), pen_seed((unsigned)(40 + row * 20));
    pen_shape(PEN_P({64.f, y + 22.f}, {134.f, y + 18.f}, {136.f, y + 128.f}, {66.f, y + 132.f}), 5, 0);
    pen_shape(PEN_P({64.f, y + 22.f}, {64.f + b * .6f, y + 21.f}, {64.f + b * .6f + 1.f, y + 131.f}, {66.f, y + 132.f}), 3.6f, row % 2 ? 1 : 0);
    if (row % 3 == 0) {
        pen_seed((unsigned)(41 + row * 20));
        pen_line(PEN_P({92.f, y + 48.f}, {118.f, y + 47.f}), 4, 1.3f, 1);
    } else if (row % 3 == 1) {
        pen_seed((unsigned)(42 + row * 20));
        pen_line(PEN_P({86.f, y + 70.f}, {103.f, y + 41.f}), 3.2f, 1.0f, 1);
        pen_line(PEN_P({96.f, y + 71.f}, {116.f, y + 40.f}), 3.2f, 1.0f, 1);
        pen_line(PEN_P({107.f, y + 70.f}, {124.f, y + 43.f}), 3.2f, 1.0f, 1);
    } else {
        hand_on(), pen_seed((unsigned)(43 + row * 20));
        pen_oval(106, y + 60, 12, 12, 3.4f, -1);
    }
}
/* The shelf's line of progress: a thin hand line with a thick part, and no dot at its end. */
static void bh_progress(int x0, int x1, int y, int pct) {
    hand_on(), pen_seed((unsigned)(900 + y));
    float m = (x0 + x1) / 2.f;
    pen_line(PEN_P({(float)x0, (float)y}, {m, y + 1.f}, {(float)x1, y - 1.f}), 2.6f, 1.3f, 1);
    if (pct > 0) {
        float kx = x0 + (x1 - x0) * pct / 100.f;
        if (kx < x0 + 2) kx = x0 + 2;
        if (kx > x1) kx = x1;
        m = (x0 + kx) / 2.f;
        pen_line(PEN_P({(float)x0, (float)y}, {m, y + 1.5f}, {kx, (float)y}), 9, 1.3f, 1);
    }
}

#endif
