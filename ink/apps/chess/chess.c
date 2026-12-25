/* chess.c: Chess (his, 25 Dec 2026: "a good chess engine on the kindle that can compete against me with different difficulties"). All of it works on the Kindle alone.
 * Nine opponents: six play as people of a rating do (people.c: a net that has learned from their games), three are Stockfish (fish.c); or two people play each other.
 * A tap on a piece shows where it may go, a tap there moves it. The game is kept after every move. New: who plays whom. */
#include "app.h"
#include "fish.h"
#include "look.h"
#include "people.h"
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
enum { GAME, NEW };                                     /* the two pages */
enum { HE_WHITE, HE_BLACK, HE_EITHER, SIDES };
enum { TWO = 9, LEVELS = 10, SOON_MS = 350 }; /* so long his own move is seen before the answer; TWO: nobody but people */
static const struct { const char *name, *who, *says; short net, fish, ms; float heat, least; } LEVEL[LEVELS] = {
    {"Beginner", "The beginner", "New to chess, and misses a lot.", 1100, 0, 0, 1.5f, .004f},
    {"1100", "1100", 0, 1100, 0, 0, 1.05f, .04f}, {"1300", "1300", 0, 1300, 0, 0, .75f, .08f}, {"1500", "1500", 0, 1500, 0, 0, .7f, .09f},
    {"1700", "1700", 0, 1700, 0, 0, .5f, .15f}, {"1900", "1900", 0, 1900, 0, 0, .15f, .5f},
    /* Stockfish counts in another way: set to 1800 it made 10.5 of 16 against our 1900, set to 2000 14.5 of 16 (test/match.c, 25 Dec 2026). So 2200 here is 1950 there */
    {"2200", "2200", "A strong engine, held back to about 2200.", 0, 1950, 1200, 0, 0}, {"2500", "2500", "A strong engine, held back to about 2500.", 0, 2250, 2000, 0, 0},
    {"Full", "The engine", "A strong engine that holds nothing back.", 0, 0, 5000, 0, 0},
    {"Two players", "", "You play each other on this Kindle.", 0, 0, 0, 0, 0}};
static const char *const SIDE[SIDES] = {"White", "Black", "Either"};
typedef struct {
    ink_app *a;
    int page, level, side;                              /* of this game: side: HE_WHITE or HE_BLACK */
    int new_level, new_side;                            /* what is chosen on the page New */
    int picked, last;                                   /* the square of the piece he has chosen, -1: none */
    int thinks, becomes;                                /* the other side is thinking; the square where his pawn becomes something else, -1 */
    char trouble[80];
    fish fish;
    person man; int man_is;                             /* the net that is open: its rating */
    char dir[160], file[160];                           /* where the nets and the engine lie, where the game is kept */
    game g;
} room;

/* ---- the game ---- */
static const board *now(const room *r) { return &r->g.at[r->g.n]; }
static int alone(const room *r) { return r->level != TWO; }
static int his_turn(const room *r) { return !alone(r) || now(r)->black == (r->side == HE_BLACK); }
static void keep(const room *r) {
    char fresh[180], t[6];
    snprintf(fresh, sizeof fresh, "%s.new", r->file);
    FILE *f = fopen(fresh, "we");
    if (!f) return;
    fprintf(f, "chess 1 level %d side %d moves", r->level, r->side);
    for (int i = 0; i < r->g.n; i++) chess_text(r->g.did[i], t), fprintf(f, " %s", t);
    int good = fprintf(f, "\n") > 0 && !fflush(f) && !fsync(fileno(f));
    if (!fclose(f) && good && !rename(fresh, r->file)) return;
    unlink(fresh);
}
static void finds(room *r) { /* the game he was in; what cannot be read is left out from there on */
    char w[8];
    int level, side;
    game_start(&r->g), r->level = 1, r->side = HE_WHITE;
    FILE *f = fopen(r->file, "re");
    if (!f) { r->page = NEW, r->new_level = 1; return; }
    if (fscanf(f, "chess 1 level %d side %d moves", &level, &side) == 2 && level >= 0 && level < LEVELS && (side == HE_WHITE || side == HE_BLACK)) {
        r->level = level, r->side = side;
        for (move m; fscanf(f, "%7s", w) == 1 && chess_read(now(r), w, &m) && game_do(&r->g, m);) {}
    }
    fclose(f);
}

/* ---- places ---- */
static place board_at(const room *r) { const box all = ink_all(r->a); const int s = r->a->turned ? 98 : 120; return (place){r->a->turned ? 56 : 50, r->a->turned ? 252 : 336, s, alone(r) && r->side == HE_BLACK && all.w}; }
static box words_at(const room *r) { return r->a->turned ? (box){870, 236, 578, 836} : (box){0, 224, 1072, 96}; }
static const kit_head HEAD_NEW = {.title = "New game"};
static kit_head head(const room *r) { kit_head h = HEAD_NEW; if (r->page == GAME) h = (kit_head){.title = "Chess", .tool = {"Take back", "New"}, .state = {r->g.n && (r->g.n > 1 || r->side == HE_WHITE || !alone(r)) ? KIT_FREE : KIT_NOT}}; h.w = ink_all(r->a).w; return h; }
static int left(const room *r) { return (ink_all(r->a).w - (r->a->turned ? 1100 : 960)) / 2; }
static box level_box(const room *r, int i) {
    const int t = r->a->turned, x = left(r), wide = ink_all(r->a).w - 2 * x, w = (wide - 48) / 3, y = t ? 296 : 340, step = t ? 98 : 124, h = t ? 82 : 100;
    return i == TWO ? (box){x, y + 3 * step, wide, h} : (box){x + i % 3 * (w + 24), y + i / 3 * step, w, h};
}
static box side_box(const room *r, int i) { const box b = level_box(r, i), l = level_box(r, TWO); return (box){b.x, l.y + l.h + (r->a->turned ? 142 : 220), b.w, b.h}; }
static box start_box(const room *r) { const box b = side_box(r, 1); return (box){b.x, b.y + b.h + (r->a->turned ? 24 : 90), b.w, b.h + (r->a->turned ? 0 : 20)}; }
static const char *const BECOMES[4] = {"Queen", "Rook", "Bishop", "Knight"};
static kit_menu choice(const room *r) { const place b = board_at(r); return (kit_menu){.thing = look_square(&b, r->becomes), .tool = BECOMES, .n = 4, .w = 300}; }

/* ---- drawing ---- */
static void says(const room *r, char out[96], char last[24]) {
    const int over = game_over(&r->g), black = now(r)->black;
    const char *who = LEVEL[r->level].who;
    *last = 0;
    if (r->g.n && !*r->trouble) { char name[12]; chess_name(&r->g.at[r->g.n - 1], r->g.did[r->g.n - 1], name), snprintf(last, 24, "%d%s %s", (r->g.n + 1) / 2, r->g.n & 1 ? "." : "...", name); }
    if (*r->trouble) snprintf(out, 96, "%s", r->trouble);
    else if (over == CHECKMATE) { if (!alone(r)) snprintf(out, 96, "Checkmate. %s wins!", black ? "White" : "Black"); else if (his_turn(r)) snprintf(out, 96, "Checkmate. %s wins.", who); else snprintf(out, 96, "Checkmate. You win!"); }
    else if (over == STALEMATE) snprintf(out, 96, "Stalemate: a draw.");
    else if (over == THREE_TIMES) snprintf(out, 96, "The same position three times: a draw.");
    else if (over == FIFTY_MOVES) snprintf(out, 96, "Fifty moves without a capture: a draw.");
    else if (over == TOO_FEW) snprintf(out, 96, "Too few pieces to win: a draw.");
    else if (over) snprintf(out, 96, "The game is too long: a draw.");
    else if (!alone(r)) snprintf(out, 96, "%s to move%s", black ? "Black" : "White", chess_check(now(r)) ? ": check!" : "");
    else if (!his_turn(r)) snprintf(out, 96, "%s is thinking", who);
    else snprintf(out, 96, "%s", chess_check(now(r)) ? "Check! Your move" : "Your move");
}
static void game_draw(room *r, paper *p) {
    uint8_t marks[64] = {0};
    const place b = board_at(r);
    char line[96], last[24], against[64];
    if (r->g.n) marks[(int)r->g.did[r->g.n - 1].from] |= MARK_LAST, marks[(int)r->g.did[r->g.n - 1].to] |= MARK_LAST;
    if (r->picked >= 0) {
        move all[CHESS_MOVES];
        marks[r->picked] = MARK_PICKED;
        for (int i = 0, n = chess_moves(now(r), all); i < n; i++) if (all[i].from == r->picked) marks[(int)all[i].to] |= now(r)->at[(int)all[i].to] || (all[i].to == now(r)->passed && abs(now(r)->at[r->picked]) == PAWN) ? MARK_TAKES : MARK_GOES;
    }
    look_draw(p, &b, now(r), marks), ink_look(r->a, INK_TEXT, look_board(&b));
    says(r, line, last), snprintf(against, sizeof against, alone(r) ? "You play %s against %s" : "Two players", r->side == HE_BLACK ? "black" : "white", r->level == 0 ? "the beginner" : r->level == 8 ? "the engine" : LEVEL[r->level].who);
    if (r->a->turned) {
        char fit[96];
        kit_hand_fit(line, 40, 500, fit, sizeof fit);
        kit_hand(p, fit, 896, 330, 40, KIT_LEFT), kit_hand(p, last, 896, 400, 32, KIT_LEFT), kit_hand(p, against, 896, 1010, 28, KIT_LEFT);
    } else kit_hand(p, line, 56, 300, 40, KIT_LEFT), kit_hand(p, last, 1016, 300, 32, KIT_RIGHT), kit_hand(p, against, 536, 1384, 30, KIT_MIDDLE);
    if (r->becomes >= 0) { kit_menu m = choice(r); kit_menu_draw(p, &m); }
}
static void new_draw(room *r, paper *p) {
    char line[96];
    const float x = (float)left(r), wide = (float)ink_all(r->a).w;
    const box l = level_box(r, TWO), s = side_box(r, 0);
    kit_hand(p, "Against", x, (float)level_box(r, 0).y - 24, 34, KIT_LEFT);
    for (int i = 0; i < LEVELS; i++) kit_button(p, level_box(r, i), LEVEL[i].name, r->new_level == i ? KIT_ON : KIT_FREE);
    if (LEVEL[r->new_level].says) snprintf(line, sizeof line, "%s", LEVEL[r->new_level].says); else snprintf(line, sizeof line, "Plays like people rated %s online, mistakes included.", LEVEL[r->new_level].name);
    const int px = r->a->turned ? 28 : 32;
    kit_type(p, KIT_PLAIN, px, (int)(wide / 2) - kit_width(KIT_PLAIN, px, line) / 2, l.y + l.h + (r->a->turned ? 48 : 62), line, kit_now()->text);
    if (r->new_level != TWO) {
        kit_hand(p, "You play", x, (float)s.y - 24, 34, KIT_LEFT);
        for (int i = 0; i < SIDES; i++) kit_button(p, side_box(r, i), SIDE[i], r->new_side == i ? KIT_ON : KIT_FREE);
    }
    kit_button(p, start_box(r), "Start", KIT_FREE);
}
static void draw(ink_app *a, paper *p, box part) {
    room *r = a->me;
    const kit_head h = head(r);
    (void)part;
    kit_header(p, &h);
    if (r->page == NEW) new_draw(r, p); else game_draw(r, p);
}

/* ---- the other side thinks ---- */
static void all(room *r) { ink_change(r->a, ink_all(r->a)); }
static void stops(room *r) { /* it does not think any more */
    if (r->fish.pid) ink_watch(r->a, r->fish.from, 0), fish_ends(&r->fish);
    r->thinks = 0, ink_timer(r->a, -1);
}
static void thinks_soon(room *r) { if (!his_turn(r) && !game_over(&r->g) && r->page == GAME) r->thinks = 1, ink_timer(r->a, SOON_MS); }
static void square(room *r, int q) { const place b = board_at(r); if (q >= 0) ink_change(r->a, look_square(&b, q)); }
static void lets_go(room *r) { /* no piece is chosen any more: only its squares change */
    move m[CHESS_MOVES];
    if (r->picked < 0) return;
    for (int i = 0, n = chess_moves(now(r), m); i < n; i++) if (m[i].from == r->picked) square(r, m[i].to);
    square(r, r->picked), r->picked = -1;
}
static void moves(room *r, move m) {
    lets_go(r);
    if (r->g.n) square(r, r->g.did[r->g.n - 1].from), square(r, r->g.did[r->g.n - 1].to);
    const board was = *now(r);
    if (!game_do(&r->g, m)) return;
    for (int q = 0; q < 64; q++) if (was.at[q] != now(r)->at[q]) square(r, q);
    *r->trouble = 0, r->thinks = 0;
    ink_change(r->a, words_at(r));
    if (r->g.n < 3) ink_change(r->a, kit_header_box(&(kit_head){.title = "Chess", .tool = {"Take back", "New"}, .w = ink_all(r->a).w}, 1));
    keep(r), thinks_soon(r);
}
static double dice(void) { return drand48(); }
static int person_moves(room *r, int rating, float heat, float least) {
    static move m[CHESS_MOVES];
    static float likely[CHESS_MOVES];
    if (r->man_is != rating) {
        char path[200];
        person_close(&r->man), snprintf(path, sizeof path, "%s/%d.net", r->dir, rating), r->man_is = person_open(&r->man, path) ? rating : 0;
    }
    if (!r->man_is) return 0;
    const int n = person_thinks(&r->man, &r->g, m, likely);
    if (!n) return 0;
    moves(r, m[person_picks(likely, n, heat, least, dice())]);
    return 1;
}
static void troubled(room *r) { r->thinks = 0, snprintf(r->trouble, sizeof r->trouble, "%s can't play now. Tap New.", LEVEL[r->level].who), ink_change(r->a, words_at(r)); }
static void timer(ink_app *a) { /* now it thinks */
    room *r = a->me;
    if (!r->thinks || his_turn(r) || r->page != GAME) return;
    if (LEVEL[r->level].net) { if (!person_moves(r, LEVEL[r->level].net, LEVEL[r->level].heat, LEVEL[r->level].least)) troubled(r); return; }
    char program[200];
    snprintf(program, sizeof program, "%s/stockfish", r->dir);
    const int runs = r->fish.pid != 0;
    if (!fish_ask(&r->fish, program, &r->g, LEVEL[r->level].fish, ink_saver(a) ? 800 : LEVEL[r->level].ms)) { troubled(r); return; }
    if (!runs) ink_watch(a, r->fish.from, 1);
}
static void readable(ink_app *a, int fd) {
    room *r = a->me;
    move m;
    if (!r->fish.pid || fd != r->fish.from) return;
    const int does = fish_hears(&r->fish, now(r), &m);
    if (does < 0) { const int wanted = r->thinks; stops(r); if (wanted) troubled(r); return; }
    if (does && r->thinks && !his_turn(r)) moves(r, m);
}

/* ---- what he does ---- */
static void begins(room *r) {
    stops(r), r->level = r->new_level, r->side = r->level == TWO ? HE_WHITE : r->new_side == HE_EITHER ? dice() < .5 ? HE_WHITE : HE_BLACK : r->new_side;
    game_start(&r->g), r->page = GAME, r->picked = r->becomes = -1, *r->trouble = 0, keep(r), all(r), thinks_soon(r);
}
static void takes_back(room *r) { /* to his own last move: the answer to it goes, too */
    if (!r->g.n) return;
    stops(r), r->g.n--;
    if (alone(r) && !his_turn(r) && r->g.n) r->g.n--;
    r->picked = r->becomes = -1, *r->trouble = 0, keep(r), all(r), thinks_soon(r);
}
static int may(const room *r) { return r->page == GAME && his_turn(r) && !game_over(&r->g); }
static int own(const room *r, int q) { return q >= 0 && now(r)->at[q] * (now(r)->black ? -1 : 1) > 0; }
static int goes(const room *r, int from, int to) { /* how many of the allowed moves are this one: 4 when a pawn becomes something */
    move m[CHESS_MOVES];
    int c = 0;
    if (from < 0 || to < 0) return 0;
    for (int i = 0, n = chess_moves(now(r), m); i < n; i++) c += m[i].from == from && m[i].to == to;
    return c;
}
static box thing(ink_app *a, int x, int y, int row) {
    room *r = a->me;
    box dark = {0, 0, 0, 0};
    const kit_head h = head(r);
    const place b = board_at(r);
    (void)row;
    if (r->becomes >= 0) { paper p = {0, ink_all(a).w, ink_all(a).h, 0, ink_all(a)}; kit_menu m = choice(r); kit_menu_hit(&p, &m, x, y, &dark); return dark; }
    if (kit_header_hit(&h, x, y, &dark) >= 0) return dark;
    if (r->page == NEW) {
        for (int i = 0; i < LEVELS; i++) if (!kit_hit(level_box(r, i), x, y)) return level_box(r, i);
        for (int i = 0; i < SIDES && r->new_level != TWO; i++) if (!kit_hit(side_box(r, i), x, y)) return side_box(r, i);
        return kit_hit(start_box(r), x, y) ? dark : start_box(r);
    }
    const int q = look_at(&b, x, y);
    return may(r) && (own(r, q) || goes(r, r->picked, q)) ? look_square(&b, q) : dark;
}
static int back(ink_app *a) {
    room *r = a->me;
    if (r->becomes >= 0) { r->becomes = -1, all(r); return 1; }
    if (r->page == NEW && !access(r->file, F_OK)) { r->page = GAME, all(r), thinks_soon(r); return 1; }
    return 0;
}
static void tapped(ink_app *a, int x, int y, int row) {
    room *r = a->me;
    const kit_head h = head(r);
    const place b = board_at(r);
    (void)row;
    if (r->becomes >= 0) {
        paper p = {0, ink_all(a).w, ink_all(a).h, 0, ink_all(a)};
        kit_menu m = choice(r);
        const int i = kit_menu_hit(&p, &m, x, y, 0), to = r->becomes, from = r->picked;
        r->becomes = -1, all(r);
        if (i >= 0 && i < 4) moves(r, (move){(signed char)from, (signed char)to, (signed char)(QUEEN - i)});
        return;
    }
    const int tool = kit_header_hit(&h, x, y, 0);
    if (tool == 0) { if (!back(a)) ink_leave(a); return; }
    if (tool == 1 && r->page == GAME) { takes_back(r); return; }
    if (tool == 2 && r->page == GAME) { stops(r), r->page = NEW, r->picked = -1, r->new_level = r->level, all(r); return; }
    if (r->page == NEW) {
        for (int i = 0; i < LEVELS; i++) if (!kit_hit(level_box(r, i), x, y)) { if (r->new_level != i) r->new_level = i, all(r); return; }
        for (int i = 0; i < SIDES && r->new_level != TWO; i++) if (!kit_hit(side_box(r, i), x, y)) { if (r->new_side != i) r->new_side = i, all(r); return; }
        if (!kit_hit(start_box(r), x, y)) begins(r);
        return;
    }
    const int q = look_at(&b, x, y), was = r->picked;
    if (!may(r)) return;
    const int ways = goes(r, was, q);
    if (ways > 1) { r->becomes = q; kit_menu m = choice(r); paper p = {0, ink_all(a).w, ink_all(a).h, 0, ink_all(a)}; ink_change(a, kit_menu_changed(&p, &m)); return; }
    if (ways) { moves(r, (move){(signed char)was, (signed char)q, 0}); return; }
    lets_go(r);
    if (!own(r, q) || q == was) return;
    move m[CHESS_MOVES];
    r->picked = q, square(r, q);
    for (int i = 0, n = chess_moves(now(r), m); i < n; i++) if (m[i].from == q) square(r, m[i].to);
}
static void show(ink_app *a, const char *where, int kind) {
    room *r = a->me;
    ink_can_turn(a, 1);
    if (kind == WIRE_NEW) finds(r), r->picked = r->becomes = -1, r->page = *where == 'n' || r->page == NEW ? NEW : GAME, r->new_level = r->level;
    all(r), thinks_soon(r);
}
static void hide(ink_app *a, char where[WIRE_TEXT]) { room *r = a->me; stops(r), where[0] = r->page == NEW ? 'n' : 0, where[1] = 0; }
static void quit(ink_app *a) { stops(a->me); }
int main(void) {
    static ink_app app;
    static room r;
    const char *dir = getenv("INK_CHESS"), *file = getenv("INK_CHESS_FILE"), *seed = getenv("INK_CHESS_DICE");
    struct timespec t;
    clock_gettime(CLOCK_REALTIME, &t), srand48(seed ? atol(seed) : t.tv_sec ^ t.tv_nsec ^ getpid());
    snprintf(r.dir, sizeof r.dir, "%s", dir ? dir : "/root/chalk/chess.d"), snprintf(r.file, sizeof r.file, "%s", file ? file : "/root/chalk/chess.game");
    r.a = &app, r.picked = r.becomes = -1, r.new_side = HE_WHITE;
    return ink_run(&app, &(ink_calls){.show = show, .draw = draw, .thing = thing, .tapped = tapped, .back = back, .hide = hide, .timer = timer, .readable = readable, .quit = quit}, &r);
}
