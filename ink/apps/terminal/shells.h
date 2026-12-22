/* shells.h: what the keeper (program `shells`) and the app (program `terminal`) share. The keeper holds the shells and their screens and lives on when
 * the app goes. The app only looks: the screens lie in memory that both see, and a line between them carries what is typed.
 *   shells.c  the keeper: processes, the line       vt.c  one screen: libvterm in, cells out       world.c  what runs in a shell
 *
 * The line is a socket with the messages of ink/app/wire.h, but with numbers of its own (below). It has one user at a time: a new one takes the place of the old one.
 * The keeper touches what the app may be reading only between LOOKED and CHANGED. So a program that writes without end costs the app nothing. */
#ifndef TERMINAL_SHELLS_H
#define TERMINAL_SHELLS_H
#include <stdint.h>

enum { SHELLS = 6,
       COLS = 80, ROWS_MOST = 40,             /* letters in a line: what fits on the glass. It never changes, so no line is ever broken anew */
       BACK = 2000,                           /* lines he can scroll back */
       SPARE = 400,                           /* older ones stay readable for so long; the app cuts its paper only then (terminal.c) */
       LINES = BACK + SPARE + 5 * ROWS_MOST,
       SHELL_NAME = 64 };

/* A place for a letter. c: the letter, 0 none, and the CELL_ signs above it. more: an accent on it. */
typedef struct { uint32_t c, more; } cell;
enum { CELL_LETTER = 0x1FFFFF, CELL_BOLD = 1 << 21, CELL_UNDER = 1 << 22, CELL_STRIKE = 1 << 23, CELL_INVERSE = 1 << 24,
       CELL_PALE = 1 << 25,                   /* a colour that is neither near the ground nor near the ink */
       CELL_FILL = 1 << 26,                   /* a coloured ground */
       CELL_WIDE = 1 << 27, CELL_TAIL = 1 << 28 }; /* takes two places; is the second one of them */

/* Lines are counted from the first one the shell ever wrote; line n lies in line[n % LINES]. The screen is the lines hist .. hist + rows - 1, before it lies what he can
 * scroll back to, from `first` on. A program of the whole screen (alt) has the screen for itself; what lies before it stays. */
typedef struct {
    int id;                                   /* 0: free */
    int rows, cur_row, cur_col, cur_on, alt, mouse;
    int cleared;                              /* so often the lines before the screen were thrown away */
    int runs;                                 /* a program runs in it, not only the shell */
    int64_t first, hist;
    char name[SHELL_NAME];                    /* what he called it, else the program, else the folder; "" at home */
    cell line[LINES][COLS];
} shell_view;
typedef struct { int many, order[SHELLS]; shell_view s[SHELLS]; } shell_share; /* order: places in s, the oldest first */

/* id: the shell. */
enum { SAY_HELLO = 1,   /* value: rows */
       SAY_NEW, SAY_CLOSE,
       SAY_ROWS,        /* value: all of them have so many rows from now on */
       SAY_TEXT,        /* text: typed */
       SAY_KEY,         /* text: "Esc", "Ctrl+c", "Shift+Tab", "Up" ...; value: so often */
       SAY_PASTE,       /* with it: a file with the text */
       SAY_WHEEL,       /* value: so many lines, above 0 to what is further down; x, y: column and row */
       SAY_NAME,        /* text: "" its own again */
       SAY_LOOKED,      /* I have read everything: go on */
       SAY_HERE = 64,   /* with it: the memory */
       SAY_CHANGED };   /* look at it */
#endif
