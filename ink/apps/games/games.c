/* games.c: Games, what there is to play (his, 25 Dec 2026: "the box at the bottom needs to be games, and chess needs to be an option inside that"). Each game is a picture with its name;
 * Chess shows the game he is in. A tap opens it, and Back from there leads here again. */
#include "app.h"
#include "kept.h"
#include "look.h"
#include "animal.h"
#include <stdio.h>
#include <stdlib.h>
enum { SQUARE = 34, SIDE = 8 * SQUARE, GAMES = 5 };
enum { CHESS, COWS, DOTS_BOXES, BARRIER, LUDO };
static const struct { const char *app, *name, *says; } GAME[GAMES] = {{"chess", "Chess", "Nine opponents"}, {"cows", "Cows and Buffalos", "Find the number"}, {"boxes", "Dots and Boxes", "Close the most boxes"}, {"barrier", "Barrier", "Get across first"}, {"ludo", "Ludo", "Bring all four home"}};
typedef struct { ink_app *a; char file[160]; game g; int level, side, there; } room;

static box picture(const room *r, int i) { /* three beside each other */
    const int step = (ink_all(r->a).w - 60) / 3, x = 30 + i % 3 * step + (step - SIDE) / 2, y = KIT.header + (r->a->turned ? 44 : 80) + i / 3 * (SIDE + (r->a->turned ? 134 : 210));
    return (box){x, y, SIDE, SIDE};
}
static box all_of(const room *r, int i) { const box b = picture(r, i); return (box){b.x - 20, b.y - 20, b.w + 40, b.h + 130}; }
static void block(kit_pen *k, int x, int y, int w, int h, int deep, int in) { kit_block(k, (box){x, y, w, h}, deep, w > 40 ? 3.2f : 2.4f, in); }
static void sheet(paper *p, box b) { kit_pen k = kit_take(p, 3); k.calm = 1; block(&k, b.x - 5, b.y - 14, b.w + 25, b.h + 19, 14, 0); } /* what every picture lies on: as large as the board of Chess */
static void chess_draw(const room *r, paper *p, box b, char line[64]) {
    static const char *const AGAINST[LEVELS] = {"the beginner", "1100", "1300", "1500", "1700", "1900", "2200", "2500", "the engine", ""};
    static const uint8_t none[64];
    const board *now = &r->g.at[r->g.n];
    const int over = game_over(&r->g), alone = r->level != TWO;
    look_draw(p, &(place){b.x, b.y, SQUARE, alone && r->side == HE_BLACK}, now, none);
    if (r->there && over) snprintf(line, 64, "This game is over");
    else if (r->there && r->g.n) snprintf(line, 64, alone ? "Against %s" : "A game for two", AGAINST[r->level]);
}
static void cows_draw(paper *p, box b) { /* a guess, and what it is worth */
    static const char *const D[4] = {"4", "7", "1", "9"};
    sheet(p, b);
    kit_pen k = kit_take(p, 12);
    k.calm = 1;
    for (int i = 0; i < 4; i++) { const int x = b.x + 18 + i * 60; block(&k, x, b.y + 40, 54, 62, 7, 0), kit_write(&k, D[i], (float)x + 23, (float)b.y + 87, 30, KIT_MIDDLE, 0, 1); }
    animal_draw(p, (float)b.x + 78, (float)b.y + 184, 50, 1), animal_draw(p, (float)b.x + 194, (float)b.y + 184, 50, 0);
}
static void boxes_draw(paper *p, box b) {
    sheet(p, b);
    kit_pen k = kit_take(p, 13);
    const int s = 72, x = b.x + 28, y = b.y + 28;
#define DOT(i, j) {(float)(x + (i) * s), (float)(y + (j) * s)}
    block(&k, x + 9, y + 7, s - 14, s - 14, 9, 0), block(&k, x + s + 9, y + 7, s - 14, s - 14, 9, 1), block(&k, x + s + 9, y + s + 7, s - 14, s - 14, 9, 1);
    kit_lines(&k, KIT_P(DOT(0, 0), DOT(2, 0), DOT(2, 2), DOT(1, 2), DOT(1, 0)), 5, .6f, 1), kit_lines(&k, KIT_P(DOT(0, 0), DOT(0, 1), DOT(2, 1)), 5, .6f, 1), kit_lines(&k, KIT_P(DOT(0, 3), DOT(1, 3)), 5, .6f, 1), kit_lines(&k, KIT_P(DOT(3, 1), DOT(3, 2)), 5, .6f, 1);
    for (int j = 0; j < 4; j++) for (int i = 0; i < 4; i++) kit_disc(&k, (float)(x + i * s), (float)(y + j * s), 7, 1);
#undef DOT
}
static void barrier_draw(paper *p, box b) {
    sheet(p, b);
    kit_pen k = kit_take(p, 14);
    k.calm = 1;
    const int s = 50, x = b.x + 15, y = b.y + 15;
    for (int j = 0; j < 5; j++) for (int i = 0; i < 5; i++) { const float u = (float)(x + i * s), v = (float)(y + j * s); kit_shape(&k, KIT_P({u, v}, {u + 40, v}, {u + 40, v + 40}, {u, v + 40}), 1.6f, 0); }
    block(&k, x + s - 1, y + 2 * s - 13, 95, 17, 6, 1), block(&k, x + 3 * s - 13, y + 3 * s - 1, 17, 95, 6, 1);
    for (int who = 0; who < 2; who++) { const int u = x + (who ? 3 : 1) * s, v = y + (who ? 1 : 3) * s; block(&k, u + 5, v + 20, 32, 16, 5, who), block(&k, u + 11, v + 1, 20, 21, 5, who); }
}
static void ludo_draw(paper *p, box b) { /* the die, and a piece of each kind */
    static const signed char EYE[5][2] = {{0, 0}, {2, 0}, {1, 1}, {0, 2}, {2, 2}};
    sheet(p, b);
    kit_pen k = kit_take(p, 15);
    k.calm = 1;
    block(&k, b.x + 74, b.y + 66, 142, 142, 20, 0);
    for (int i = 0; i < 5; i++) kit_disc(&k, (float)b.x + 101 + 34 * (float)EYE[i][0], (float)b.y + 107 + 34 * (float)EYE[i][1], 9.5f, 1);
    block(&k, b.x + 20, b.y + 210, 44, 44, 9, 0), block(&k, b.x + 218, b.y + 18, 44, 44, 9, 1);
}
static void picture_draw(const room *r, paper *p, int i) {
    const box b = picture(r, i);
    char line[64];
    snprintf(line, sizeof line, "%s", GAME[i].says);
    if (i == CHESS) chess_draw(r, p, b, line);
    if (i == COWS) cows_draw(p, b);
    if (i == DOTS_BOXES) boxes_draw(p, b);
    if (i == BARRIER) barrier_draw(p, b);
    if (i == LUDO) ludo_draw(p, b);
    kit_hand(p, GAME[i].name, (float)b.x + (float)b.w / 2, (float)(b.y + b.h) + 54, 29, KIT_MIDDLE);
    kit_type(p, KIT_PLAIN, 26, b.x + b.w / 2 - kit_width(KIT_PLAIN, 26, line) / 2, b.y + b.h + 94, line, kit_now()->text);
}
static void draw(ink_app *a, paper *p, box part) {
    room *r = a->me;
    (void)part;
    kit_header(p, &(kit_head){.title = "Games", .w = ink_all(a).w});
    for (int i = 0; i < GAMES; i++) {
        if (!box_empty(box_cut(all_of(r, i), p->clip))) picture_draw(r, p, i);
    }
}
static box thing(ink_app *a, int x, int y, int row) {
    room *r = a->me;
    box dark = {0, 0, 0, 0};
    (void)row;
    if (kit_header_hit(&(kit_head){.title = "Games", .w = ink_all(a).w}, x, y, &dark) >= 0) return dark;
    for (int i = 0; i < GAMES; i++) if (box_has(all_of(r, i), x, y)) return picture(r, i);
    return dark;
}
static void tapped(ink_app *a, int x, int y, int row) {
    room *r = a->me;
    (void)row;
    if (kit_header_hit(&(kit_head){.title = "Games", .w = ink_all(a).w}, x, y, 0) == 0) { ink_leave(a); return; }
    for (int i = 0; i < GAMES; i++) if (box_has(all_of(r, i), x, y)) { ink_open_app(a, GAME[i].app); return; }
}
static void show(ink_app *a, const char *where, int kind) {
    room *r = a->me;
    (void)where, (void)kind;
    ink_can_turn(a, 1), r->there = kept_read(r->file, &r->g, &r->level, &r->side), ink_change(a, ink_all(a));
}
int main(void) {
    static ink_app app;
    static room r;
    const char *file = getenv("INK_CHESS_FILE");
    snprintf(r.file, sizeof r.file, "%s", file ? file : "/root/chalk/chess.game"), r.a = &app, game_start(&r.g);
    return ink_run(&app, &(ink_calls){.show = show, .draw = draw, .thing = thing, .tapped = tapped}, &r);
}
