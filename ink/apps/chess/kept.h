/* kept.h: the game he is in, one line in a file: "chess 1 level 3 side 0 moves e2e4 e7e5". Chess writes it after every move; Games shows it. */
#ifndef CHESS_KEPT_H
#define CHESS_KEPT_H
#include "rules.h"
enum { HE_WHITE, HE_BLACK, HE_EITHER, SIDES };
enum { TWO = 9, LEVELS = 10 }; /* TWO: nobody but people */
int  kept_read(const char *path, game *, int *level, int *side); /* what cannot be read is left out from there on. 0: there is no such file; then it is a new game */
void kept_write(const char *path, const game *, int level, int side);
#endif
