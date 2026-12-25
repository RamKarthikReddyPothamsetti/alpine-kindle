/* people.h: players who move as people of a certain rating do. The nets are those of Maia (github.com/CSSLab/maia-chess, GPL-3.0), learned from millions of games between
 * people on Lichess; they look at the position once and say how likely a person plays each move. people.py makes our files out of theirs. No search, no other program. */
#ifndef CHESS_PEOPLE_H
#define CHESS_PEOPLE_H
#include "rules.h"
#include <stddef.h>
typedef struct { const float *start, *input; int size; void *file; size_t bytes; } person;
int  person_open(person *, const char *path);      /* 0: there is no such net, or it is broken */
void person_close(person *);
int  person_thinks(const person *, const game *, move out[CHESS_MOVES], float likely[CHESS_MOVES]); /* all allowed moves, the likeliest first; together they make 1 */
/* One of them, by chance: heat 1 as likely as people play it, less: more often the likeliest, more: anything. dice: 0 to 1. What is less than `least` as likely as the best is never played */
int  person_picks(const float *likely, int n, float heat, float least, double dice);
#endif
