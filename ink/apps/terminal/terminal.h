/* terminal.h: the Terminal, the half he sees. The shells and their screens are the keeper's (shells.h); this only shows one of them and tells the keeper what he types.
 *   terminal.c  what he does, and what is new on the screen       draw.c  what he sees, and where it is */
#ifndef TERMINAL_H
#define TERMINAL_H
#include "shape.h"
#include "shells.h"
#include "../../text/text.h"

enum { PX = 28, CELL_W = 13, LINE_H = 34, LEFT = 12, /* the letters of v1.0 */
       TOP = 118,                                    /* the header is lower than that of other apps: every line counts here */
       FRAME_MS = 100, REST_MS = 350,                /* while text runs it is painted 10 times a second at most; so long after that once more, in full */
       TURN_MS = 300,                                /* so long the page may wait for the lines of its new width: else he sees it empty for a moment */
       MANY = 3,                                     /* so many lines changed at once, soon after the last time: text runs */
       WORD_MS = 1500, FINGER_MS = 3000 };
enum { HIT_NONE, HIT_BACK, HIT_NAME, HIT_NEW, HIT_MENU, HIT_YES, HIT_NO, HIT_PAGE };
enum { DO_COPY, DO_ASK, DO_SHARE, DO_PASTE, DO_RENAME, DO_CLOSE, DOS };

typedef struct {
    ink_app *a;
    char socket[108], keeper[256];                   /* where the keeper listens; its program */
    int sock; wire_in in; shell_share *share;        /* sock -1: there is none */
    int id, at, wants, keys;                         /* the shell he sees, and which of them it is; he asked for a new one; the keyboard is open */
    /* the paper: its first row is line `base` */
    int64_t base, hist; int seen, rows, cols, alt, cleared; /* as they were painted. seen: whose, 0: paint all of it */
    cell line[ROWS_MOST][COLS];                      /* the screen as it was painted: what differs from it is new */
    int told; int look_place, look_col;              /* so many cols the keeper knows of. After a turn: the paper stands there, and its first line begins with this letter of the line that stood there before */
    char name[SHELL_NAME]; int many;                 /* the same for the header */
    int follow, went;                                /* he is at the newest line, and stays there; the last place the paper was sent to */
    double finger; int64_t bottom;                   /* until then a finger may be moving the paper, and it must not be moved under it; `hist` when it landed */
    int film; int64_t film_from, film_to;            /* text runs: lines painted fast, to be painted once more */
    double painted, due, rest, word_until;
    int64_t mark_a, mark_b, word_a, word_b; int holds; /* marked: places counted as line x cols + column. word: the one it began with */
    int menu[DOS], menu_n; box thing; int asks;      /* the open menu and what it belongs to; "Close this terminal?" */
    int naming; text field;                          /* he gives it a name */
    int wheel;                                       /* lines of this drag that a program of the whole screen has got */
    text_clip clip; char *work; int work_room;
} terminal;

/* draw.c */
void terminal_draw(ink_app *, paper *, box part);
void terminal_strip(ink_app *, paper *, int from, int to);
int  terminal_hit(terminal *, int x, int y, box *dark, int *which); /* HIT_...; which: the line of the menu */
box  window_box(const terminal *);
box  name_box(const terminal *);
box  over_box(const terminal *);                     /* the menu or the question with all it covers; empty: none is open */
const cell *line_at(const terminal *, int64_t line); /* as it is painted, or from before the screen */

char *letter_put(char *to, uint32_t letter);         /* as UTF-8, with a 0 behind; gives where that 0 is */

/* terminal.c */
shell_view *shell_now(const terminal *);             /* 0: none */
int64_t line_end(const terminal *);                  /* the paper ends before this line */
#endif
