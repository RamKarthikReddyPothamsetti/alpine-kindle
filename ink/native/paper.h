/* paper.h: the page as one long paper of rows: which are painted, which of them the app has, what it needs next, and where the window has to stand to paint what is missing.
 * Knows neither WebKit nor the line. The same rules as host/web/paper.py: 16384 rows, 64 in a message, two windows ahead, one behind, at most 96 KB that are not confirmed. */
#ifndef PAPER_H
#define PAPER_H
#include <stdint.h>

enum { STORE = 16384, PIECE = 64, FLIES = 256, WIDEST = 1448, ROW = (WIDEST + 7) / 8,
       AHEAD = 2, BEHIND = 1,
       EDGE = 48,                /* rows: so near to the edge of the window a thing can be cut so that it looks like something else (dots.c) */
       UNDER_WAY = 96 << 10 };
enum { GAP = 8,                   /* rows: so few unchanged ones between two changed ones go along */
       LATE = 1000 };            /* ms: what he still waits for after that got lost */

typedef struct { int row; uint8_t clean, has, flies; } slot;     /* row: which one lies here, -1: none; clean: need not be looked at again; has: the app holds it as it is */
typedef struct {
    uint32_t edition, number;    /* number: of the last message with rows */
    int rows, bytes, view;       /* so long is the page; bytes of a row; rows that he sees */
    int place, down;             /* where he is; the way he goes */
    int want, want_to;           /* rows that he waits for */
    slot s[STORE];
    uint8_t px[STORE][ROW];
    struct { uint32_t number; int first, many, size; double at; } fly[FLIES]; int flies, flying;   /* under way: how many messages, how many bytes */
} paper;

void paper_new(paper *, int w, int view, int rows, int place);   /* another page: no row of before is right */
void paper_length(paper *, int rows);
void paper_paint(paper *, int row, const uint8_t *bits, int clean);
void paper_dirty(paper *, int from, int to);                     /* these look different now: they are painted again */
void paper_moved(paper *, int from, int by);                     /* the rows from here on lie elsewhere now: a new edition */
int  paper_due(const paper *);                                   /* the first row that he may soon need and that is not clean, -1: none */
int  paper_next(paper *, double now, uint8_t *raw, int *first, int *many); /* the next message: its rows into raw (PIECE x bytes). 0: nothing is due, or enough is under way */
void paper_sent(paper *, double now, int first, int many, int size);       /* it went, as message `number`, that is one more now */
void paper_got(paper *, uint32_t number);
void paper_wants(paper *, double now, int from, int to);
void paper_here(paper *, uint32_t edition);                      /* the app is there again: what does it still have? */
#endif
