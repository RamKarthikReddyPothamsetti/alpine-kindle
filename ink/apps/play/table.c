/* table.c: see table.h */
#include "table.h"
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
enum { GAME, NEW };
const char *const TABLE_NAME[4] = {"White", "Black", "Stripes", "Dots"};
double table_dice(void) { return drand48(); }

/* ---- the game ---- */
static int asked(const table *t, const int *opt, int g) { return t->is->group[g].n && (!t->is->asks || t->is->asks(opt, g)); }
int table_last(const table *t) { return t->n ? t->did[t->n - 1] : -2; }
int table_may(const table *t) { return t->page == GAME && t->busy != 1 && !t->is->over() && t->is->turn() == TURN_HIS; }
static void keep(const table *t) {
    char fresh[220];
    snprintf(fresh, sizeof fresh, "%s.new", t->file);
    FILE *f = fopen(fresh, "we");
    if (!f) return;
    fprintf(f, "%s 1 options %d %d %d moves", t->is->file, t->opt[0], t->opt[1], t->opt[2]);
    for (int i = 0; i < t->n; i++) fprintf(f, " %d", t->did[i]);
    const int good = fprintf(f, "\n") > 0 && !fflush(f) && !fsync(fileno(f));
    if (!fclose(f) && good && !rename(fresh, t->file)) return;
    unlink(fresh);
}
static void usual(table *t) { for (int g = 0; g < T_GROUPS; g++) t->opt[g] = t->is->group[g].usual; }
static int finds(table *t) { /* the game he was in. What cannot be read is left out from there on */
    int o[T_GROUPS], good = 0, m;
    char name[24], want[24];
    usual(t), t->n = 0;
    FILE *f = fopen(t->file, "re");
    if (f && fscanf(f, "%23s 1 options %d %d %d %23s", name, o, o + 1, o + 2, want) == 5 && !strcmp(name, t->is->file)) {
        good = 1;
        for (int g = 0; g < T_GROUPS; g++) if (o[g] < 0 || o[g] >= (t->is->group[g].n ? t->is->group[g].n : 1)) good = 0;
        if (good) memcpy(t->opt, o, sizeof o);
    }
    t->is->start(t->opt);
    while (good && t->n < T_MOVES && fscanf(f, "%d", &m) == 1 && t->is->does(m)) t->did[t->n++] = m;
    if (f) fclose(f);
    return good;
}
static int makes(table *t, int move) {
    if (t->n >= T_MOVES || !t->is->does(move)) return 0;
    t->did[t->n++] = move;
    if (t->is->rests) t->is->rests();
    return 1;
}
static void soon(table *t) {
    t->waits = t->page == GAME && !t->is->over() && t->is->turn() == TURN_OURS && t->n < T_MOVES;
    ink_timer(t->a, t->waits ? t->is->soon : -1);
}
static void goes(table *t, int first) { /* what moves on the page; when it rests, it is the computer's turn, if it is */
    const int ms = t->is->moves && t->page == GAME ? t->is->moves(t, first) : 0;
    t->busy = ms > 0 ? 1 : ms < 0 ? 2 : 0;
    if (ms) t->waits = 0, ink_timer(t->a, abs(ms)); else soon(t);
}
void table_all(table *t) { ink_change(t->a, ink_all(t->a)); }
int table_does(table *t, int move) {
    if (!makes(t, move)) return 0;
    keep(t), table_all(t), goes(t, 1);
    return 1;
}
static void timer(ink_app *a) {
    table *t = a->me;
    if (t->busy) { goes(t, 0); return; }
    if (!t->waits || t->page != GAME || t->is->over() || t->is->turn() != TURN_OURS) return;
    if (makes(t, t->is->thinks(ink_saver(a) != 0))) keep(t), table_all(t), goes(t, 1);
    else t->waits = 0, fprintf(stderr, "%s: the computer's move is not allowed\n", t->is->file);
}
static void begins(table *t) {
    memcpy(t->opt, t->new_opt, sizeof t->opt), t->n = 0, t->page = GAME, t->is->start(t->opt);
    if (t->is->rests) t->is->rests();
    if (!t->is->over() && t->is->turn() == TURN_OURS) makes(t, t->is->thinks(1)); /* a secret number: he need not wait for it */
    keep(t), table_all(t), goes(t, 2);
}
void table_again(table *t, int other) { memcpy(t->new_opt, t->opt, sizeof t->opt); if (other >= 0) t->new_opt[other] ^= 1; begins(t); }
static void takes_back(table *t) { /* to his own last move: what came after it goes, too */
    int all[T_MOVES], n = t->n, to = -1;
    memcpy(all, t->did, sizeof all);
    t->is->start(t->opt);
    for (int i = 0; i < n; i++) { if (t->is->turn() == TURN_HIS) to = i; if (!t->is->does(all[i])) break; }
    if (to < 0) to = n;
    t->is->start(t->opt), t->n = 0;
    while (t->n < to && t->is->does(all[t->n])) t->n++;
    if (t->is->rests) t->is->rests();
    keep(t), table_all(t), goes(t, 2);
}

/* ---- the page New: a row of buttons for each thing he can choose ---- */
static kit_head head(const table *t) {
    kit_head h = {.title = t->page == NEW ? "New game" : t->is->title, .w = ink_all(t->a).w};
    if (t->page == GAME) h.tool[2] = "New";
    if (t->page == GAME && t->is->back) h.end = kit_header_box(&h, 3).x - 126;
    return h;
}
static box back_box(const table *t) { const kit_head h = head(t); const box b = kit_header_box(&h, 3); return (box){b.x - 24 - 96, b.y, 96, b.h}; }
static int can_back(const table *t) { return t->page == GAME && t->is->back && t->n; }
static void back_draw(const table *t, paper *p) { /* the arrow of Notes and Sketch */
    const box b = back_box(t), f = kit_front(b, kit_deep(b.h));
    kit_pen k = kit_take(p, 8);
    const float x = (float)f.x + (float)f.w / 2, y = (float)f.y + (float)f.h / 2 + 2;
    kit_button(p, b, "", can_back(t) ? KIT_FREE : KIT_NOT), k.pale = !can_back(t);
    kit_line(&k, KIT_P({x - 20, y - 6}, {x + 4, y - 15}, {x + 21, y + 1}, {x + 13, y + 17}), 5, .3f, 1), kit_lines(&k, KIT_P({x - 8, y - 20}, {x - 22, y - 6}, {x - 5, y + 4}), 5, .3f, 1);
}
static box option_box(const table *t, int g, int i) {
    const int s = t->a->turned, x = (ink_all(t->a).w - (s ? 1100 : 960)) / 2, wide = s ? 1100 : 960, w = (wide - 48) / 3, step = s ? 92 : 124, high = s ? 78 : 100;
    int y = s ? 286 : 340;
    for (int k = 0; k < g; k++) if (asked(t, t->new_opt, k)) y += (t->is->group[k].n + 2) / 3 * step + (s ? 62 : 96);
    const int alone = t->is->group[g].n % 3 == 1 && i == t->is->group[g].n - 1; /* the last one by itself takes the whole row */
    return alone ? (box){x, y + i / 3 * step, wide, high} : (box){x + i % 3 * (w + 24), y + i / 3 * step, w, high};
}
static int below(const table *t) { int y = 0; for (int g = 0; g < T_GROUPS; g++) if (asked(t, t->new_opt, g)) { const box b = option_box(t, g, t->is->group[g].n - 1); y = b.y + b.h; } return y; }
static box start_box(const table *t) { const box b = option_box(t, 0, 1); return (box){b.x, below(t) + (t->a->turned ? 76 : 130), b.w, t->a->turned ? 84 : 120}; }
static void new_draw(table *t, paper *p) {
    char line[96] = "";
    for (int g = 0; g < T_GROUPS; g++) if (asked(t, t->new_opt, g)) {
        const box b = option_box(t, g, 0);
        kit_hand(p, t->is->group[g].name, (float)b.x, (float)b.y - (t->a->turned ? 16 : 24), t->a->turned ? 30 : 34, KIT_LEFT);
        for (int i = 0; i < t->is->group[g].n; i++) kit_button(p, option_box(t, g, i), t->is->group[g].option[i], t->new_opt[g] == i ? KIT_ON : KIT_FREE);
    }
    if (t->is->says) t->is->says(t->new_opt, line);
    const int px = t->a->turned ? 28 : 32;
    kit_type(p, KIT_PLAIN, px, ink_all(t->a).w / 2 - kit_width(KIT_PLAIN, px, line) / 2, below(t) + (t->a->turned ? 48 : 72), line, kit_now()->text);
    kit_button(p, start_box(t), "Start", KIT_FREE);
}

/* ---- for the games' pages ---- */
box table_room(const table *t) { const box all = ink_all(t->a); return (box){0, KIT.header, all.w, all.h - KIT.header}; }
void table_says(table *t, paper *p, const char *line, const char *right) {
    char fit[96];
    if (t->a->turned) {
        kit_hand_fit(line, 38, 470, fit, sizeof fit), kit_hand(p, fit, 940, 310, 38, KIT_LEFT);
        if (right) kit_hand(p, right, 940, 376, 32, KIT_LEFT);
    } else kit_hand(p, line, 56, 296, 40, KIT_LEFT), right ? kit_hand(p, right, 1016, 296, 34, KIT_RIGHT) : (void)0;
}
void table_block(paper *p, box b, int deep, int who, unsigned seed) {
    const int dark = kit_now()->board < 128, black = (who == BLACK) ^ (dark && who < STRIPES);
    kit_pen k = kit_take(p, seed);
    k.calm = 1;
    kit_block(&k, b, deep, b.w > 60 ? 3.4f : 2.6f, black);
    const box f = kit_front(b, deep);
    if (who == STRIPES) for (float s = (float)f.w * .28f, d = s; d < (float)(f.w + f.h) - s * .4f; d += s) { /* lines from corner to corner */
        const float x0 = d < (float)f.h ? 0 : d - (float)f.h, y0 = d < (float)f.h ? d : (float)f.h, x1 = d < (float)f.w ? d : (float)f.w, y1 = d < (float)f.w ? 0 : d - (float)f.w;
        kit_lines(&k, KIT_P({(float)f.x + x0, (float)f.y + y0}, {(float)f.x + x1, (float)f.y + y1}), f.w > 50 ? 3.4f : 2.8f, .2f, 1);
    }
    if (who == DOTS) for (int i = 0; i < 9; i++) kit_disc(&k, (float)f.x + (float)f.w * (.2f + .3f * (float)(i % 3)), (float)f.y + (float)f.h * (.2f + .3f * (float)(i / 3)), (float)f.w * .07f, 1);
}

/* ---- what he does ---- */
static void draw(ink_app *a, paper *p, box part) {
    table *t = a->me;
    const kit_head h = head(t);
    (void)part;
    kit_header(p, &h);
    if (t->page == GAME && t->is->back) back_draw(t, p);
    if (t->page == NEW) new_draw(t, p); else t->is->draw(t, p);
}
static box thing(ink_app *a, int x, int y, int row) {
    table *t = a->me;
    box dark = {0, 0, 0, 0};
    const kit_head h = head(t);
    (void)row;
    if (can_back(t) && !kit_hit(back_box(t), x, y)) return back_box(t);
    if (kit_header_hit(&h, x, y, &dark) >= 0) return dark;
    if (t->page == GAME) return t->is->thing(t, x, y);
    for (int g = 0; g < T_GROUPS; g++) if (asked(t, t->new_opt, g)) for (int i = 0; i < t->is->group[g].n; i++) if (!kit_hit(option_box(t, g, i), x, y)) return option_box(t, g, i);
    return kit_hit(start_box(t), x, y) ? dark : start_box(t);
}
static int back(ink_app *a) {
    table *t = a->me;
    if (t->page != NEW || access(t->file, F_OK)) return 0;
    t->page = GAME, table_all(t), goes(t, 2);
    return 1;
}
static void tapped(ink_app *a, int x, int y, int row) {
    table *t = a->me;
    const kit_head h = head(t);
    const int tool = kit_header_hit(&h, x, y, 0);
    (void)row;
    if (can_back(t) && !kit_hit(back_box(t), x, y)) { takes_back(t); return; }
    if (tool == 0) { if (!back(a)) ink_leave(a); return; }
    if (t->page == GAME) {
        if (tool == 3) memcpy(t->new_opt, t->opt, sizeof t->opt), t->page = NEW, t->waits = t->busy = 0, ink_timer(a, -1), t->is->rests ? t->is->rests() : (void)0, table_all(t);
        else if (tool < 0 && t->busy == 1) t->is->rests(), table_all(t), goes(t, 2); /* he does not want to wait for the end of a movement */
        else if (tool < 0) t->is->tapped(t, x, y);
        return;
    }
    for (int g = 0; g < T_GROUPS; g++) if (asked(t, t->new_opt, g)) for (int i = 0; i < t->is->group[g].n; i++) if (!kit_hit(option_box(t, g, i), x, y)) {
        if (t->new_opt[g] != i) t->new_opt[g] = i, table_all(t);
        return;
    }
    if (!kit_hit(start_box(t), x, y)) begins(t);
}
static void show(ink_app *a, const char *where, int kind) {
    table *t = a->me;
    ink_can_turn(a, 1);
    if (kind == WIRE_NEW) t->page = !finds(t) || *where == 'n' ? NEW : GAME, memcpy(t->new_opt, t->opt, sizeof t->opt);
    if (t->is->rests) t->is->rests();
    table_all(t), goes(t, 2);
}
static void hide(ink_app *a, char where[WIRE_TEXT]) { table *t = a->me; t->waits = t->busy = 0, ink_timer(a, -1), where[0] = t->page == NEW ? 'n' : 0, where[1] = 0; }
int table_run(const play *is) {
    static ink_app app;
    static table t;
    const char *dir = getenv("INK_PLAY"), *seed = getenv("INK_PLAY_DICE");
    struct timespec now;
    clock_gettime(CLOCK_REALTIME, &now), srand48(seed ? atol(seed) : now.tv_sec ^ now.tv_nsec ^ getpid());
    t.a = &app, t.is = is, snprintf(t.file, sizeof t.file, "%s/%s.game", dir ? dir : "/root/chalk", is->file);
    usual(&t), is->start(t.opt);
    return ink_run(&app, &(ink_calls){.show = show, .draw = draw, .thing = thing, .tapped = tapped, .back = back, .hide = hide, .timer = timer}, &t);
}
