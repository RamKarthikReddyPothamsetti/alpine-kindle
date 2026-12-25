/* rules.h: the rules of chess, without a screen. A square is rank * 8 + file: a1 = 0, h1 = 7, a8 = 56. */
#ifndef CHESS_RULES_H
#define CHESS_RULES_H
enum { NONE, PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING };                    /* white ones; black ones are negative */
enum { WHITE_SHORT = 1, WHITE_LONG = 2, BLACK_SHORT = 4, BLACK_LONG = 8 }; /* castling that is still allowed */
enum { CHESS_MOVES = 256, CHESS_LONG = 1000 };                             /* most moves of one position; half moves of one game */
typedef struct { signed char at[64], castle, passed, black; short quiet; } board; /* passed: the square behind a pawn that has just gone two steps, if it can be taken there, or -1; black: black's turn; quiet: half moves without a pawn or a capture */
typedef struct { signed char from, to, becomes; } move;                    /* becomes: QUEEN ... when a pawn arrives, else 0 */
typedef struct { board at[CHESS_LONG + 1]; move did[CHESS_LONG]; int n; } game; /* at[0] is the beginning, at[n] is now */
enum { GOES_ON, CHECKMATE, STALEMATE, THREE_TIMES, FIFTY_MOVES, TOO_FEW, TOO_LONG };

void chess_start(board *);
int  chess_fen(board *, const char *);             /* 0: that is no position */
int  chess_moves(const board *, move out[CHESS_MOVES]); /* all that are allowed */
void chess_do(board *, move);
int  chess_check(const board *);                   /* the one whose turn it is stands in check */
int  chess_king(const board *, int black);         /* where that king is */
int  chess_text(move, char out[6]);                /* "e2e4", "e7e8q", as engines say it */
int  chess_read(const board *, const char *, move *); /* the same back, only if it is allowed here */
void chess_name(const board *, move, char out[12]); /* "Nf3", "exd5", "O-O", "e8=Q+", as people write it */
void game_start(game *);
int  game_do(game *, move);                        /* 0: the game is too long */
int  game_seen(const game *, int n);               /* how often the position after n half moves was there before */
int  game_over(const game *);                      /* GOES_ON ... */
#endif
