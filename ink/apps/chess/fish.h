/* fish.h: the strong engine: Stockfish 11 (github.com/official-stockfish/Stockfish, GPL-3.0), a program of its own that is asked over two pipes (UCI). Nothing here waits. */
#ifndef CHESS_FISH_H
#define CHESS_FISH_H
#include "rules.h"
typedef struct { int pid, to, from; char in[4096]; int n; } fish; /* pid 0: it does not run */
int  fish_ask(fish *, const char *program, const game *, int rating, int ms); /* rating 0: as strong as it can. Starts it if need be. 0: that did not work */
int  fish_hears(fish *, const board *, move *);    /* `from` can be read: 1 here is its move, 0 not yet, -1 it is gone, or what it said is no move */
void fish_ends(fish *);
#endif
