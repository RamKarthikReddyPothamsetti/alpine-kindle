/* hand.h: the drawn look of InkOS in every app (design/inkos/round2, SPEC.md section 0, nos. 79 and 80). Included at the end of eink.h.
 *   header(title)      squared paper, the title by hand, the person of that room on the line (ui.h, handui.h)
 *   fill(.., WHITE)    on such a page puts the squares back; a thin dark fill (1 to 3 rows, long) becomes a line by hand
 *   text()             keeps the squares away from the letters
 *   fill(0, 0, W, H)   ends it: a plain white page (a book, a web page). hand_plain(y0, y1): no squares between these rows (a note, a talk) */
#ifndef HAND_H
#define HAND_H
#include "pen.h"
#include "hand_pics.h"

enum { HAND_GAP = 48, HAND_LEFT = 36, HAND_STEP = 4 }; /* the squares: lines every 48 dots, a dot every 4 */
static int hand_paper;              /* the page has squares */
static int hand_y0, hand_y1;        /* no squares between these rows */
static int hand_quiet;              /* > 0: fill() draws what it is told, nothing else */

static void hand_on(void) { pen_on(fb, PITCH, W, H); }
/* No squares in dark mode: white lines on black leave the most traces (Neon's critique, 21 Dec 2026). */
static int hand_squares_at(int y) { return hand_paper && !sh_dark && !(y >= hand_y0 && y < hand_y1); }
static void hand_grid(int x, int y, int w, int h) {
    for (int j = y; j < y + h; j++) {
        if (!hand_squares_at(j)) continue;
        unsigned char *row = fb + (size_t)j * PITCH;
        if (j % HAND_GAP == 0 && j) for (int i = (x + HAND_STEP - 1) / HAND_STEP * HAND_STEP; i < x + w; i++) { if (i % HAND_STEP == 0) row[i] = BLACK; }
        if (j % HAND_STEP == 0) for (int i = HAND_LEFT + ((x - HAND_LEFT + HAND_GAP * 4 - 1) / HAND_GAP - 3) * HAND_GAP; i < x + w; i += HAND_GAP) if (i >= x) row[i] = BLACK;
    }
}
/* No squares between these rows from now on; what is there stays until the page is drawn. y1 <= y0: everywhere again. */
static PEN_U void hand_plain(int y0, int y1) { hand_y0 = y0, hand_y1 = y1; }

/* A line by hand from x0 to x1. The place decides how the hand shakes, so that it comes out the same when it is drawn again. */
static PEN_U void hand_rule(int x0, int x1, int y, float w) {
    hand_on(), pen_seed(y * 7 + x0);
    float m = (x0 + x1) / 2.f;
    pen_line(PEN_P({(float)x0, (float)y}, {m, y + 2.f}, {(float)x1, y - 1.f}), w, 1.3f, 1);
}
static PEN_U void hand_box(int x, int y, int w, int h, float thick, int inside) {
    hand_on(), pen_seed(x * 3 + y * 5 + w);
    pen_shape(PEN_P({(float)x, y + 3.f}, {(float)(x + w), (float)y}, {x + w - 2.f, (float)(y + h)}, {x + 3.f, y + h - 2.f}), thick, inside);
}
/* Words by hand, baseline at y. align 0 from x, 1 around x, 2 up to x. Words with letters the hand cannot write come in the normal type. */
static font *use(font *f);
static int text(font *f, int px, int x, int y, const char *t, unsigned char ink);
static int text_width(font *f, int px, const char *t);
static PEN_U int hand_width(const char *t, float k) { return pen_can(t) ? (int)(pen_width(t, k) + .5f) : text_width(&f_ui_bold, (int)(k * 14), t); }
static PEN_U void hand_write(const char *t, int x, int y, float k, int align, int ink) {
    if (!pen_can(t)) {
        int px = (int)(k * 14), w = text_width(&f_ui_bold, px, t);
        text(&f_ui_bold, px, align == 1 ? x - w / 2 : align == 2 ? x - w : x, y - px, t, ink ? BLACK : WHITE);
        return;
    }
    hand_on(), pen_seed((unsigned)(x * 11 + y * 13) % 5000 + 1);
    pen_write(t, x, y, k, align, 0, ink);
}
/* As much of t as fits into room, with three dots. */
static PEN_U void hand_fit(const char *t, float k, int room, char *out, int n) {
    snprintf(out, n, "%s", t);
    int l = (int)strlen(out);
    while (l > 0 && hand_width(out, k) > room) {
        l--;
        while (l > 0 && ((unsigned char)out[l] & 0xC0) == 0x80) l--;
        while (l > 0 && out[l - 1] == ' ') l--;
        if (l + 4 > n) continue;
        strcpy(out + l, "...");
        if (hand_width(out, k) <= room) return;
        out[l] = 0;
    }
}
/* The letters on the keys (his, 21 Dec 2026: "the rigid look of the keys with handwritten letters", and not "random and irregular"): straight even keys, every
 * letter always the same, all of a row on one line, hardly any shaking. cx, cy: the middle of the key; small 1: the low row above the keys. */
static PEN_U void hand_key(const char *label, int cx, int cy, int small, int ink) {
    const char *t = label;
    unsigned seed = 1;
    int one = (pen_next(&t), !*t);
    float k = one ? small ? 1.9f : 2.5f : small ? 1.55f : 1.75f;
    if (!pen_can(label)) { int px = one ? 40 : 32; text(&f_ui_bold, px, cx - text_width(&f_ui_bold, px, label) / 2, cy - px / 2 - 6, label, ink ? BLACK : WHITE); return; }
    for (t = label; *t; t++) seed = seed * 31 + (unsigned char)*t;
    float w = (one ? strchr(".,:;'\"", *label) ? 2.5f : 1.5f : 1.8f) * k, x = cx + (one ? .5f * k : 0), y = cy + (int)(5.8f * k); /* a full stop must be seen */
    hand_on(), pen_is.calm = 1;
    if (!one && ink) pen_seed(seed % 4000), pen_write(label, x, y, k, 1, w + 8, 0); /* the grey of the key keeps away from the word */
    pen_seed(seed % 4000), pen_write(label, x, y, k, 1, w, ink);
    pen_is.calm = 0;
}
static PEN_U void hand_put(const hand_pic *p, int x, int y) {
    const unsigned char *ink = p->bits, *mask = ink + p->w * p->h;
    for (int j = 0; j < p->h; j++) {
        int Y = y + p->y + j;
        if (Y < 0 || Y >= H) continue;
        for (int i = 0; i < p->w * 8; i++) {
            int X = x + p->x + i, b = 128 >> (i & 7);
            if (X >= 0 && X < W && mask[j * p->w + (i >> 3)] & b) fb[(size_t)Y * PITCH + X] = ink[j * p->w + (i >> 3)] & b ? BLACK : WHITE;
        }
    }
}
/* On a page with squares there are two kinds of letters: by hand (titles, buttons, places) and the plain type (names, texts, numbers). Inkwell's serif titles
 * come in the plain bold type, a bit smaller, so that a name has the same width it was given. */
static void hand_face(font **f, int *px) { if (hand_paper && (*f == &f_serif_bold || *f == &f_serif)) *f = &f_ui_bold, *px = *px * 84 / 100; }
/* fill() has drawn this box; on a page with squares they come back. */
static void hand_filled(int x, int y, int w, int h, unsigned char g) {
    if (hand_quiet) return;
    if (x <= 0 && y <= 0 && w >= W && h >= H) { hand_paper = 0, hand_y0 = hand_y1 = 0; return; }
    if (hand_paper && g == WHITE) hand_grid(x, y, w, h);
}
/* A long thin line that an app wants as a separator: by hand. */
static int hand_thin(int x, int y, int w, int h, unsigned char g) {
    if (hand_quiet || !hand_paper || h > 3 || h < 1 || w < 300 || g > 0xE0 || y < 0 || y >= H) return 0;
    hand_rule(x, x + w, y + 1, h == 1 || g > 0x40 ? 2.6f : 3.2f);
    return 1;
}
/* Pale words are hard to read on squares: no word lighter than this. */
static unsigned char hand_dark_enough(unsigned char ink) { return hand_paper && ink > 0x40 && ink < 0xC0 ? 0x40 : ink; }
/* The squares keep away from letters: every dot of a square that stands alone in this box goes. */
static void hand_words(int x, int y, int w, int h) {
    if (!hand_paper) return;
    if (x < 1) w += x - 1, x = 1;
    if (y < 1) h += y - 1, y = 1;
    if (x + w > W - 1) w = W - 1 - x;
    if (y + h > H - 1) h = H - 1 - y;
    for (int j = y; j < y + h; j++) {
        unsigned char *r = fb + (size_t)j * PITCH;
        int line = j % HAND_GAP == 0;
        if (!line && j % HAND_STEP) continue;
        for (int i = line ? (x + HAND_STEP - 1) / HAND_STEP * HAND_STEP : HAND_LEFT + (x - HAND_LEFT + HAND_GAP - 1) / HAND_GAP * HAND_GAP; i < x + w; i += line ? HAND_STEP : HAND_GAP)
            if (i >= x && r[i] == BLACK && r[i - 1] == WHITE && r[i + 1] == WHITE && r[i - PITCH] == WHITE && r[i + PITCH] == WHITE) r[i] = WHITE;
        if (line) for (int i = HAND_LEFT; i < x + w; i += HAND_GAP) if (i >= x && r[i] == BLACK && r[i - 1] == WHITE && r[i + 1] == WHITE) r[i] = WHITE;
    }
}
#endif
