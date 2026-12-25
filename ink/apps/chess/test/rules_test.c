/* rules_test.c: the rules of chess. The move counts are the well-known ones (perft); the last line says "N checks, M failed". */
#include "../rules.h"
#include <stdio.h>
#include <string.h>
static int checks, failed;
static void check(int ok, const char *what) { checks++; if (!ok) failed++, printf("FAILED: %s\n", what); }
static long count(const board *b, int deep) {
    move m[CHESS_MOVES];
    int n = chess_moves(b, m);
    long all = 0;
    if (deep == 1) return n;
    for (int i = 0; i < n; i++) { board c = *b; chess_do(&c, m[i]), all += count(&c, deep - 1); }
    return all;
}
static int plays(game *g, const char *moves) { char t[8]; int n; while (sscanf(moves, "%7s%n", t, &n) == 1) { move m; if (!chess_read(&g->at[g->n], t, &m)) return 0; game_do(g, m), moves += n; } return 1; }
static const char *named(const char *fen, const char *mv) { static char out[12]; board b; move m; chess_fen(&b, fen); if (!chess_read(&b, mv, &m)) return "?"; chess_name(&b, m, out); return out; }
int main(void) {
    static const struct { const char *fen; int deep; long n; } KNOWN[] = {
        {"rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", 4, 197281},
        {"r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1", 3, 97862},
        {"8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1", 5, 674624},
        {"r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1", 4, 422333},
        {"rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8", 4, 2103487},
        {"r4rk1/1pp1qppp/p1np1n2/2b1p1B1/2B1P1b1/P1NP1N2/1PP1QPPP/R4RK1 w - - 0 10", 3, 89890}};
    for (unsigned i = 0; i < sizeof KNOWN / sizeof *KNOWN; i++) { board b; char t[80]; int ok = chess_fen(&b, KNOWN[i].fen); long n = count(&b, KNOWN[i].deep); snprintf(t, sizeof t, "position %u: %ld moves, not %ld", i, KNOWN[i].n, n), check(ok && n == KNOWN[i].n, t); }
    static game g;
    game_start(&g), check(plays(&g, "f2f3 e7e5 g2g4 d8h4") && game_over(&g) == CHECKMATE, "the fool's mate");
    game_start(&g), check(plays(&g, "g1f3 g8f6 f3g1 f6g8 g1f3 g8f6 f3g1") && game_over(&g) == GOES_ON, "twice is not enough"), check(plays(&g, "f6g8") && game_over(&g) == THREE_TIMES, "three times the same");
    board b;
    chess_fen(&b, "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1"), g.at[0] = b, g.n = 0, check(game_over(&g) == STALEMATE, "stalemate");
    chess_fen(&b, "7k/8/6K1/8/8/8/8/4R3 w - - 99 80"), g.at[0] = b, g.n = 0, check(game_over(&g) == GOES_ON && plays(&g, "e1e2") && game_over(&g) == FIFTY_MOVES, "fifty moves");
    static const struct { const char *fen; int few; } FEW[] = {{"8/8/4k3/8/8/3K4/8/8 w - - 0 1", 1}, {"8/8/4k3/8/8/3KN3/8/8 w - - 0 1", 1}, {"8/8/4kb2/8/8/3KB3/8/8 w - - 0 1", 1}, {"8/8/4kb2/8/8/3K1B2/8/8 w - - 0 1", 0}, {"8/8/4k3/8/8/2NKN3/8/8 w - - 0 1", 0}, {"8/4p3/4k3/8/8/3K4/8/8 w - - 0 1", 0}};
    for (int i = 0; i < 6; i++) { char t[40]; chess_fen(&b, FEW[i].fen), g.at[0] = b, g.n = 0, snprintf(t, sizeof t, "too few pieces, %d", i), check((game_over(&g) == TOO_FEW) == FEW[i].few, t); }
    check(!strcmp(named("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "g1f3"), "Nf3"), "Nf3"), check(!strcmp(named("4k3/P7/8/8/8/8/8/4K3 w - - 0 1", "a7a8q"), "a8=Q+"), "a8=Q+");
    check(!strcmp(named("4k3/8/8/8/8/8/8/R3K2R w KQ - 0 1", "e1c1"), "O-O-O"), "O-O-O"), check(!strcmp(named("4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1", "e4d5"), "exd5"), "exd5");
    check(!strcmp(named("4k3/8/8/8/8/8/4K3/R6R w - - 0 1", "a1d1"), "Rad1"), "Rad1"), check(!strcmp(named("R7/6k1/8/8/8/8/4K3/R7 w - - 0 1", "a1a5"), "R1a5"), "R1a5");
    move m;
    chess_start(&b), check(!chess_read(&b, "e2e5", &m) && !chess_read(&b, "", &m) && !chess_read(&b, "e2e4x", &m) && chess_read(&b, "e2e4 e7e5", &m), "only what is allowed is read");
    check(!chess_fen(&b, "8/8") && !chess_fen(&b, "9/8/8/8/8/8/8/8 w") && !chess_fen(&b, "8/8/8/8/8/8/8/8 w - - 0 1"), "nonsense is no position");
    printf("%d checks, %d failed\n", checks, failed);
    return failed != 0;
}
