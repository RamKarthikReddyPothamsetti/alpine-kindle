/* signs.c: the symbols. Those of the Control Panel are the ones he said yes to (design/kit/round4/panel.c); the small drawings are the ones the apps have today. */
#include <math.h>
#include <string.h>
#include "inside.h"
#include "data_pics.h"

const kit_pic *kit_man(void) { return &pics[SIGNS - SIGN_FOLDER]; } /* the one behind the signs */

static kit_pt round_(float x, float y, float r, float deg) { float a = deg * .0174533f; return (kit_pt){x + r * cosf(a), y + r * sinf(a)}; }
static void arc(kit_pen *k, float x, float y, float r, float from, float to, float w) {
    kit_pt p[13];
    for (int i = 0; i < 13; i++) p[i] = round_(x, y, r, from + (to - from) * i / 12);
    kit_line(k, p, 13, w, .8f, 1);
}
static void tip(kit_pen *k, kit_pt p, float deg, float s) { kit_shape(k, KIT_P(round_(p.x, p.y, s, deg + 140), round_(p.x, p.y, s * .75f, deg), round_(p.x, p.y, s, deg - 140)), 3, 1); }

/* A thing that stands in a row has the black side of the house's things: `covers` is all of it, and it goes to the right and a little up. */
static void side(kit_pen *k, const kit_pic *p, int x, int y) {
    enum { FAR = 8 };
    const box c = kit_clip(k->on);
    const uint8_t ink = k->pale ? kit_shade(1, 1) : kit_shade(3, 1), in = kit_now()->board;
    for (int t = FAR; t >= 0; t--) for (int j = 0; j < p->h; j++) {
        const int Y = y + p->y + j - t / 2;
        const uint8_t *all = p->bits + (p->h + j) * p->w;
        if (Y < c.y || Y >= c.y + c.h) continue;
        for (int i = 0; i < p->w * 8; i++) if (all[i >> 3] & 128 >> (i & 7)) { const int X = x + p->x + i + t; if (X >= c.x && X < c.x + c.w) kit_at(k->on, Y)[X] = t ? ink : in; }
    }
}
static void put(kit_pen *k, const kit_pic *p, int x, int y, int clear) {
    enum { ROOM = 512 };
    static uint8_t row[3][ROOM], grey[ROOM]; /* three rows of the drawing as dots, with one dot more on each side */
    box c = kit_clip(k->on);
    const int w = p->w * 8 + 2;
    if (w > ROOM) return;
    memset(row, 255, sizeof row);
    for (int j = -1; j <= p->h; j++) {
        int Y = y + p->y + j;
        uint8_t *up = row[(j + 1) % 3], *at = row[(j + 2) % 3], *down = row[(j + 3) % 3];
        for (int i = 0; i < p->w * 8; i++) down[i + 1] = j + 1 < p->h && p->bits[(j + 1) * p->w + (i >> 3)] & 128 >> (i & 7) ? 0 : 255;
        if (Y < c.y || Y >= c.y + c.h) continue;
        kit_smooth(up, at, down, 0, w, w, grey);
        const uint8_t *all = p->bits + (p->h + j) * p->w; /* what it covers */
        uint8_t *q = kit_at(k->on, Y);
        for (int i = 0; i < w; i++) {
            int X = x + p->x + i - 1, s = (255 - grey[i]) / 85;
            if (X < c.x || X >= c.x + c.w) continue;
            if (clear && j >= 0 && j < p->h && i > 0 && i <= p->w * 8 && all[(i - 1) >> 3] & 128 >> ((i - 1) & 7)) q[X] = kit_now()->board;
            if (s && k->pale) { if (s > 1) q[X] = kit_shade(1, 1); } else if (s) kit_nearer(q + X, s, !k->turned);
        }
    }
}
void kit_put(paper *p, const kit_pic *pic, int x, int y) { kit_pen k = kit_take(p, 1); put(&k, pic, x, y, 1); }

void kit_sign(kit_pen *pen, int what, float x, float y) {
    kit_pen near = kit_near(pen, &x, &y), *k = &near;
    switch (what) {
    case SIGN_WIFI: case SIGN_WIFI_2: case SIGN_WIFI_1: case SIGN_NO_WIFI:
        kit_disc(k, x, y + 18, 6, 1); /* the dot, and an arc more for each step (kit_signal). Those that are missing are grey (his, 25 Dec 2026) */
        for (int r = 20, was = k->pale; r <= 38; r += 18, k->pale = was) k->pale |= r > (what == SIGN_WIFI_1 ? 0 : what == SIGN_WIFI_2 ? 20 : 38), kit_line(k, KIT_P({x - r * .76f, y + 18 - r * .64f}, {x, y + 18 - r}, {x + r * .76f, y + 18 - r * .64f}), 6, 1, 1);
        for (int v = 0; v < 2 && what == SIGN_NO_WIFI; v++) kit_lines(k, KIT_P({x - 27, y - 27}, {x + 27, y + 27}), v ? 5.5f : 15, .5f, v);
        break;
    case SIGN_DARK: {
        kit_pt p[13];
        for (int i = 0; i < 13; i++) p[i] = round_(x, y, 25, -90.f + 15 * i);
        kit_oval(k, x, y, 26, 26, 5, 0), kit_shape(k, p, 13, 3, 1);
        break; }
    case SIGN_ROTATE:
        kit_shape(k, KIT_P({x - 6, y - 21}, {x + 17, y - 11}, {x + 6, y + 21}, {x - 17, y + 11}), 5, 0);
        arc(k, x, y, 33, -62, -8, 4.5f), tip(k, round_(x, y, 33, -4), 84, 11), arc(k, x, y, 33, 118, 172, 4.5f), tip(k, round_(x, y, 33, 176), 264, 11);
        break;
    case SIGN_SHOT:
        kit_shape(k, KIT_P({x - 30, y - 15}, {x - 13, y - 15}, {x - 8, y - 25}, {x + 9, y - 25}, {x + 14, y - 15}, {x + 30, y - 15}, {x + 30, y + 22}, {x - 30, y + 22}), 5, 0), kit_oval(k, x, y + 3, 11, 11, 5, 0);
        break;
    case SIGN_CLEAN:
        kit_lines(k, KIT_P({x + 25, y - 29}, {x + 3, y - 1}), 6, .8f, 1), kit_shape(k, KIT_P({x - 9, y - 9}, {x + 13, y + 9}, {x + 2, y + 29}, {x - 29, y + 14}), 5, 0);
        kit_line(k, KIT_P({x - 5, y + 4}, {x - 11, y + 13}, {x - 17, y + 19}), 3.5f, .6f, 1), kit_line(k, KIT_P({x + 4, y + 10}, {x - 1, y + 19}, {x - 6, y + 25}), 3.5f, .6f, 1);
        break;
    case SIGN_SLEEP: {
        kit_pt p[22];
        for (int i = 0; i < 12; i++) p[i] = round_(x - 2, y, 27, 20 + 23.6f * i);
        for (int i = 0; i < 10; i++) p[12 + i] = round_(x + 10, y - 9, 21, 262 - 20.5f * i);
        kit_shape(k, p, 22, 5, 0);
        break; }
    case SIGN_RESTART: arc(k, x, y, 25, -40, 262, 5), tip(k, round_(x, y, 25, 268), 0, 13); break;
    case SIGN_POWER: arc(k, x, y + 2, 25, -56, 236, 5), kit_lines(k, KIT_P({x, y - 29}, {x, y - 3}), 5.5f, .6f, 1); break;
    case SIGN_SUN:
        kit_oval(k, x, y, 12, 12, 4, 0);
        for (int i = 0; i < 8; i++) kit_lines(k, KIT_P(round_(x, y, 18.6f, i * 45.f), round_(x, y, 25.2f, i * 45.f)), 4, .5f, 1);
        break;
    case SIGN_LOCK:
        kit_shape(k, KIT_P({x - 16, y - 4}, {x + 16, y - 5}, {x + 15, y + 23}, {x - 15, y + 24}), 5, 0);
        kit_line(k, KIT_P({x - 10, y - 4}, {x - 11, y - 16}, {x, y - 25}, {x + 11, y - 16}, {x + 10, y - 4}), 5, 1.2f, 1), kit_disc(k, x, y + 9, 4, 1);
        break;
    case SIGN_MORE: kit_lines(k, KIT_P({x - 8, y - 15}, {x + 8, y}, {x - 8, y + 15}), 5, 1.3f, 1); break;
    case SIGN_RELOAD: arc(k, x, y, 13, -34, 240, 4.2f), kit_lines(k, KIT_P({x - 15, y - 15}, {x - 6.5f, y - 11}, {x - 9, y - 1}), 4.2f, .6f, 1); break;
    case SIGN_PLUS: kit_lines(k, KIT_P({x - 20, y}, {x + 20, y}), 6, .8f, 1), kit_lines(k, KIT_P({x, y - 20}, {x, y + 20}), 6, .8f, 1); break;
    case SIGN_CLOSE: kit_lines(k, KIT_P({x - 17, y - 17}, {x + 17, y + 17}), 5.5f, .8f, 1), kit_lines(k, KIT_P({x + 17, y - 17}, {x - 17, y + 17}), 5.5f, .8f, 1); break;
    default:
        if (what < SIGN_FOLDER || what >= SIGNS) break;
        if (what <= SIGN_BIN && !k->turned) side(k, &pics[what - SIGN_FOLDER], (int)floorf(k->x + k->k * x), (int)floorf(k->y + k->k * y));
        put(k, &pics[what - SIGN_FOLDER], (int)floorf(k->x + k->k * x), (int)floorf(k->y + k->k * y), 0);
    }
    pen->seed = near.seed;
}
