/* table.h: what every game for two needs (his, 25 Dec 2026: "I think we need to have computer mode for these too, I mostly will be playing alone"): the page New, where he chooses who plays,
 * whose turn it is, the computer's move after a short wait, taking back, and the game on the disk after every move. A game (cows.c, boxes.c, barrier.c, ludo.c, tictac.c) is its rules, its picture and
 * where he may tap. All that ever happened in a game is a list of numbers, the moves: the same list from the start gives the same game. Dice and secret numbers are moves, too. */
#ifndef PLAY_TABLE_H
#define PLAY_TABLE_H
#include "app.h"
enum { T_MOVES = 2000, T_GROUPS = 3, T_OPTIONS = 6 };
enum { TURN_HIS, TURN_OURS };                           /* somebody at the Kindle; the computer, or what goes by itself */
enum { GIVES_UP = -1 };
typedef struct table table;
typedef struct {
    const char *title, *file;
    struct { const char *name, *option[T_OPTIONS]; int n, usual; } group[T_GROUPS];
    int  (*asks)(const int *opt, int group);            /* is that asked, with what is chosen above it? 0: always */
    void (*says)(const int *opt, char out[96]);         /* one line about what is chosen */
    int  back;                                          /* he may take his moves back: an arrow in the header */
    int  soon;                                          /* so many ms before the computer's move: his own is seen first */
    /* the rules: they know nothing of the page */
    void (*start)(const int *opt);
    int  (*does)(int move);                             /* 1: allowed, and done */
    int  (*over)(void);
    int  (*turn)(void);
    int  (*thinks)(int quick);                          /* the computer's move. quick: the battery saver is on */
    /* the page */
    void (*draw)(table *, paper *);
    box  (*thing)(table *, int x, int y);
    void (*tapped)(table *, int x, int y);
    void (*rests)(void);                                /* nothing is chosen any more: another game, or a move was made */
    int  (*moves)(table *, int first);                  /* 0: nothing moves on the page. first: a move was just made (1), or the page came up (2); else the next picture. Gives so many ms until the
                                                         * next one, 0: it rests. Less than 0: the same, but he may go on meanwhile */
} play;
struct table {
    ink_app *a;
    const play *is;
    int page, opt[T_GROUPS], new_opt[T_GROUPS], n, waits, busy; /* busy: something moves, 1: and he has to wait for it */
    int did[T_MOVES];
    char file[200];
};
int  table_run(const play *);                           /* main() of every game */
int  table_does(table *, int move);                     /* he has made this move */
void table_again(table *, int other);                   /* another game with the same choices; other: a group of two options, of which the other one is taken now, or -1 */
int  table_may(const table *);                          /* it is for him to do something */
int  table_last(const table *);                         /* the last move, or -2 */
box  table_room(const table *);                         /* the page below the header */
void table_says(table *, paper *, const char *line, const char *right); /* the line above the board, or beside it when the page lies sideways */
void table_all(table *);                                /* paint anew */
double table_dice(void);                                /* 0 to 1 */
/* Who somebody is on the board: white (he, or the first one), black, stripes, dots. In the dark look white stays white. */
enum { WHITE, BLACK, STRIPES, DOTS };
extern const char *const TABLE_NAME[4];
void table_block(paper *, box, int deep, int who, unsigned seed);
#endif
