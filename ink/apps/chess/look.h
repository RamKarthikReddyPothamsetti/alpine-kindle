/* look.h: how the board and its pieces are drawn, in the kit's ink. */
#ifndef CHESS_LOOK_H
#define CHESS_LOOK_H
#include "kit.h"
#include "rules.h"
typedef struct { int x, y, s, turned; } place;      /* the board's upper left corner, how large a square is; turned: black sits below */
enum { MARK_PICKED = 1, MARK_GOES = 2, MARK_TAKES = 4, MARK_LAST = 8 }; /* the piece he has chosen; it may go here, take here; the last move began or ended here */
box  look_square(const place *, int square);
int  look_at(const place *, int x, int y);          /* the square there, -1: beside the board */
box  look_board(const place *);                     /* with its edge */
void look_draw(paper *, const place *, const board *, const uint8_t marks[64]); /* only what lies in the paper's clip */
void look_piece(paper *, int piece, float x, float y, float s); /* one piece, as large as on a square of s, its corner at x, y */
#endif
