/* illusions.c: Illusions, a small gallery (art.c draws the pictures). A tap on a picture there opens it; a tap on it then shows what is really there, and the next one the picture again.
 * Two are pulled with a finger (the tiles, the hidden figure), one is a test of his own eye, one takes twenty seconds. The right edge leads to the next one. */
#include "app.h"
#include "art.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
enum { MOST = 1000, SMALL = 300, SECONDS = 20, GALLERY = -1 };
static const struct { const char *name, *says, *truth; int greys; } ART[ARTS] = {
    [BULGE] = {"Bulge", "The board bulges.", "It's flat. The small squares did it.", 0},
    [WHEELS] = {"Wheels", "Let your eyes wander: the wheels turn.", "Nothing has moved.", 1},
    [RINGS] = {"Rings", "Do these circles cross?", "No. Each one is a circle of its own.", 1},
    [SLANT] = {"Slant", "Are the lines slanted? Pull the tiles.", "They are all level.", 1},
    [HIDDEN] = {"Hidden", "Something hides here. Pull sideways.", "You only saw it while it moved.", 0},
    [DOTS] = {"Dots", "Count the black dots.", "There are none.", 1},
    [GREY] = {"Grey", "Which field is darker, A or B?", "Both are the same grey.", 1},
    [LONGER] = {"Longer", "Pull the lower line: make both equal.", "", 0},
    [STARE] = {"Stare", "Look at the dot in the lamp. Tap to start.", "Keep looking at the dot. The lamp shines!", 0},
};
typedef struct {
    ink_app *a;
    int open, truth, at, from, what, left, pulls, turned; /* open: which one, or GALLERY; at: art.h; from: `at` when this pull began, its sign the side of the line he holds; left: seconds, 0: not started */
    int made, made_n;                                     /* what lies in `big` */
    uint8_t big[MOST * MOST], small[ARTS][SMALL * SMALL];
    int small_n;
} room;

/* ---- places ---- */
static int columns(const room *r) { return r->turned ? 5 : 3; }
static int small_side(const room *r) { return r->turned ? 224 : 264; }
static box frame(const room *r, int i) { /* the picture itself; its name stands below */
    box p = wire_page(r->turned);
    int c = columns(r), s = small_side(r), step = (p.w - 40) / c, high = (p.h - KIT.header - 20) / ((ARTS + c - 1) / c);
    return (box){20 + i % c * step + (step - s) / 2, KIT.header + 20 + i / c * high + 62, s, s};
}
static int side(const room *r) { box p = wire_page(r->turned); int s = r->turned ? p.h - KIT.header - 150 : 960; return s > MOST ? MOST : s; }
static box picture(const room *r) { box p = wire_page(r->turned); int s = side(r); return (box){(p.w - s) / 2, KIT.header + (r->turned ? 20 : 60), s, s}; }
static box says(const room *r) { box p = wire_page(r->turned), b = picture(r); return (box){0, b.y + b.h + 8, p.w, p.h - b.y - b.h - 8}; }

/* ---- drawing ---- */
static void copy(paper *p, box to, const uint8_t *from, int n) {
    box c = box_cut(to, p->clip);
    for (int y = c.y; y < c.y + c.h; y++) memcpy(p->px + (long)y * p->stride + c.x, from + (long)(y - to.y) * n + (c.x - to.x), (size_t)c.w);
}
static void border(paper *p, box b, unsigned seed) {
    kit_pen k = kit_take(p, seed);
    kit_shape(&k, KIT_P({b.x - 5, b.y - 5}, {b.x + b.w + 5, b.y - 5}, {b.x + b.w + 5, b.y + b.h + 5}, {b.x - 5, b.y + b.h + 5}), 6, -1);
}
static void draw(ink_app *a, paper *p, box part) {
    room *r = a->me;
    (void)part;
    kit_header(p, &(kit_head){.title = r->open == GALLERY ? "Illusions" : ART[r->open].name, .w = p->w});
    if (r->open == GALLERY) {
        int s = small_side(r);
        if (r->small_n != s) { for (int i = 0; i < ARTS; i++) art_draw(i, r->small[i], s, 0, i == SLANT ? 62 : i == LONGER ? 1000 : 0, 0); r->small_n = s; }
        for (int i = 0; i < ARTS; i++) {
            box b = frame(r, i);
            if (box_empty(box_cut((box){b.x - 12, b.y - 60, b.w + 24, b.h + 130}, p->clip))) continue;
            kit_pen k = kit_take(p, 40 + (unsigned)i); /* it hangs on a nail */
            kit_lines(&k, KIT_P({b.x + b.w * .2f, b.y - 6}, {b.x + b.w * .5f, b.y - 44}, {b.x + b.w * .8f, b.y - 6}), 3.4f, .6f, 1), kit_disc(&k, b.x + b.w * .5f, b.y - 45, 6, 1);
            copy(p, b, r->small[i], s), border(p, b, 60 + (unsigned)i);
            kit_hand(p, ART[i].name, b.x + b.w / 2.f, b.y + b.h + 52, 30, KIT_MIDDLE);
            ink_look(a, INK_PICTURE, b);
        }
        return;
    }
    box b = picture(r), t = says(r);
    int key = r->open * 100000 + r->truth * 50000 + (r->open == STARE ? r->left : r->at) + r->what * 10000000;
    if (r->made != key || r->made_n != b.w) art_draw(r->open, r->big, b.w, r->truth, r->open == STARE ? r->left : r->at, r->what), r->made = key, r->made_n = b.w;
    copy(p, b, r->big, b.w), border(p, b, 80);
    ink_look(a, r->pulls ? INK_FILM : ART[r->open].greys ? INK_PICTURE : INK_TEXT, b);
    char line[96];
    snprintf(line, sizeof line, "%s", r->truth ? ART[r->open].truth : ART[r->open].says);
    if (r->open == LONGER && r->truth) { int off = (abs(r->at - 1000) + 5) / 10; if (off) snprintf(line, sizeof line, "Yours is %d %% too %s.", off, r->at < 1000 ? "short" : "long"); else snprintf(line, sizeof line, "Exactly equal. Good eye!"); }
    if (r->open == STARE && r->left && !r->truth) snprintf(line, sizeof line, "Don't look away.");
    kit_hand(p, line, p->w / 2.f, t.y + (r->turned ? 58 : 90), 40, KIT_MIDDLE);
    const char *hint = r->open == STARE ? (r->truth ? "Tap to go back" : "") : r->truth ? "Tap to go back" : r->open == LONGER ? "Tap to check" : "Tap for the truth";
    kit_hand(p, hint, p->w / 2.f, t.y + (r->turned ? 112 : 160), 27, KIT_MIDDLE);
}

/* ---- what he does ---- */
static void all(room *r) { ink_change(r->a, ink_all(r->a)); }
static void opens(room *r, int i) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    r->open = i, r->truth = r->left = r->pulls = 0, r->at = i == SLANT ? 62 : i == LONGER ? (t.tv_nsec / 1000 & 1 ? 620 : 1420) : 0, r->what = i == HIDDEN ? (r->what + 1) % ART_FIGURES : 0; /* another one each time */
    ink_timer(r->a, -1), all(r);
}
static int hit(const room *r, int x, int y) {
    for (int i = 0; r->open == GALLERY && i < ARTS; i++) { box b = frame(r, i); if (box_has((box){b.x - 14, b.y - 50, b.w + 28, b.h + 120}, x, y)) return i; }
    return -1;
}
static box thing(ink_app *a, int x, int y, int row) {
    room *r = a->me;
    box dark = {0, 0, 0, 0};
    int i = hit(r, x, y);
    (void)row;
    if (kit_header_hit(&(kit_head){.title = "", .w = ink_all(a).w}, x, y, &dark) >= 0) return dark;
    return i >= 0 ? frame(r, i) : (box){0, 0, 0, 0};
}
static int back(ink_app *a) { room *r = a->me; if (r->open == GALLERY) return 0; opens(r, GALLERY); return 1; }
static void tapped(ink_app *a, int x, int y, int row) {
    room *r = a->me;
    box dark;
    (void)row;
    if (kit_header_hit(&(kit_head){.title = "", .w = ink_all(a).w}, x, y, &dark) == 0) { if (!back(a)) ink_leave(a); return; }
    if (r->open == GALLERY) { int i = hit(r, x, y); if (i >= 0) opens(r, i); return; }
    if (r->open == STARE && !r->truth) { if (!r->left) r->left = SECONDS, ink_timer(a, 1000), all(r); return; }
    r->truth = !r->truth, r->left = 0;
    if (r->open == HIDDEN && !r->truth) r->what = (r->what + 1) % ART_FIGURES; /* the next riddle */
    all(r);
}
static void timer(ink_app *a) {
    room *r = a->me;
    if (r->open != STARE || !r->left) return;
    if (--r->left) ink_timer(a, 1000); else r->truth = 1;
    if (r->truth) all(r); else ink_change(a, picture(r));
}
static void other(ink_app *a, const wire *w) {
    room *r = a->me;
    if (w->kind == WIRE_FORWARD) { opens(r, r->open == GALLERY || r->open == ARTS - 1 ? 0 : r->open + 1); return; }
    if (r->truth || (r->open != SLANT && r->open != HIDDEN && r->open != LONGER)) return;
    box b = picture(r);
    if (w->kind == WIRE_DRAG_BEGIN) r->from = r->at, r->pulls = w->at.x - w->at.w < b.x + b.w / 2 ? -1 : 1;
    if (!r->pulls || (w->kind != WIRE_DRAG_BEGIN && w->kind != WIRE_DRAG && w->kind != WIRE_DRAG_END && w->kind != WIRE_CANCEL)) return;
    int far = w->at.w * 1000 / b.w;
    if (w->kind == WIRE_CANCEL) r->at = r->from; else r->at = r->open == LONGER ? r->from + far * 4 * r->pulls : r->from + far;
    if (r->open == LONGER) r->at = r->at < 300 ? 300 : r->at > 1500 ? 1500 : r->at;
    if (r->open == SLANT) r->at = (r->at % 250 + 250) % 250;
    if (w->kind == WIRE_DRAG_END || w->kind == WIRE_CANCEL) r->pulls = 0;
    ink_change(a, picture(r));
}
static void show(ink_app *a, const char *place, int kind) {
    room *r = a->me;
    ink_can_turn(a, 1);
    if (kind == WIRE_NEW) r->open = *place >= '0' && *place < '0' + ARTS ? *place - '0' : GALLERY, r->at = r->open == SLANT ? 62 : r->open == LONGER ? 620 : 0;
    r->turned = a->turned, r->pulls = r->left = 0;
    all(r);
}
static void hide(ink_app *a, char place[WIRE_TEXT]) {
    room *r = a->me;
    if (r->left) r->left = 0, ink_leaves(a);
    ink_timer(a, -1), place[0] = r->open == GALLERY ? 0 : (char)('0' + r->open), place[1] = 0;
}
int main(void) {
    static ink_app app;
    static room r;
    r.a = &app, r.open = GALLERY, r.made = -1;
    return ink_run(&app, &(ink_calls){.show = show, .draw = draw, .thing = thing, .tapped = tapped, .back = back, .other = other, .hide = hide, .timer = timer}, &r);
}
