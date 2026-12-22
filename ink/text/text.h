/* text.h: a text somebody edits or selects in. Pure logic: no drawing, no fonts, no clock, no files (those are in note.h).
 *
 * A place is a byte in the text, always at the edge of a letter. A letter is what the reader sees as one: "e" with its accent, "\r\n". Broken
 * UTF-8 stays in the text byte for byte (a file must not change because it was opened); each such byte counts as one letter, U+FFFD.
 * x and y are dots from the text's own top left corner: row 0 is at y 0, every row is row_h high. Scrolling is the caller's.
 *
 * After anything he did: text_news() says which rows look different; draw those with text_row() and text_read(). The cursor itself is not in
 * the news: remember where you drew it and compare with text_spot(). `now` is a steady clock in ms and only decides where an undo step ends.
 * What gives an int gives 1 when something happened and 0 when not. */
#ifndef INK_TEXT_H
#define INK_TEXT_H
#include <stdint.h>

enum { TEXT_MOST = 1 << 20, TEXT_STEPS = 1024 };
enum { TEXT_ONE_LINE = 1,  /* a typing line: what is put in loses its line ends */
       TEXT_SECRET = 2 };  /* a password: no undo and no copy, its letters must not lie in a second place */
enum { TEXT_LEFT, TEXT_RIGHT, TEXT_UP, TEXT_DOWN, TEXT_WORD_LEFT, TEXT_WORD_RIGHT, TEXT_ROW_START, TEXT_ROW_END, TEXT_START, TEXT_END };
typedef int text_width(void *me, uint32_t letter);

typedef struct { uint32_t off; int at, out, in, cur0, cur1; char kind, chain; } text_step_kept;
typedef struct { /* to read: len, cur, mark_a, mark_b, edits. To set: reach, frozen. The rest is text.c's */
    int len, cur;                       /* the cursor */
    int mark_a, mark_b;                 /* what is marked; the same: nothing */
    unsigned edits;                     /* grows with every change */
    int reach;                          /* so far beside a word a finger still means it; 40 dots, from Books */
    int frozen;                         /* 1: only for reading and selecting */
    int kind, most, room, gap;          /* the buffer: `gap` bytes, the free part, the rest */
    char *b;
    int *row, row_room, head, tail;     /* where rows begin: `head` ones from the start, `tail` ones counted from the text's end, so an edit moves none of them */
    int width, row_h, goal;             /* goal: the x that up and down keep, -1 none */
    text_width *wide; void *me;
    struct { uint32_t c; int w; } seen[256]; int plain[128];
    int from, to, shift;                /* the news */
    int hold, word_a, word_b;           /* a finger is marking, and this was its first word */
    char *pool; uint32_t pool_size, pool_a, pool_b;
    text_step_kept step[TEXT_STEPS]; uint32_t first, at, last; /* first..at can be undone, at..last redone */
    int fresh, joined, begun, lost; double when;
} text;

int  text_open(text *, int most, int kind);                       /* `most`: bytes, TEXT_MOST at most. 0: no memory. The only place that takes memory */
void text_close(text *);
void text_shape(text *, int width, int row_h, text_width *, void *me); /* width 0: rows end only at line ends. Give 0 as the width of an accent. All rows are news */
int  text_set(text *, const char *, int n);                       /* another text; the cursor stands at its end, nothing to undo. 0: too long */
char *text_buffer(text *, int *room);                             /* to read a file straight into it; the text is gone. room is most + 1024 */
void text_filled(text *, int from, int n);                        /* then: bytes from..from+n of the buffer are the text */

int  text_put(text *, double now, const char *, int n);           /* typed or pasted at the cursor, instead of what is marked. 0: no room, nothing changed */
int  text_back(text *, double now, int letters);                  /* Backspace; what is marked goes as a whole */
int  text_swap(text *, double now, int letters, const char *, int n); /* the letters before the cursor become this (a correction) */
int  text_wipe(text *, double now, int what);                     /* from the cursor to where TEXT_... leads. At a row's end or start: the letter beside it */
int  text_change(text *, double now, int a, int b, const char *, int n); /* any part */
int  text_undo(text *);
int  text_redo(text *);
void text_join(text *, int on);                                   /* all between 1 and 0 is one step (a paste that comes in pieces) */

void text_go(text *, int what);                                   /* one of TEXT_..., the mark goes */
void text_place(text *, int at);
int  text_key(text *, double now, const char *name);              /* a key of a real keyboard, by its name (app.h): moves, deletes, undoes and marks all as on a Mac. 0: it means nothing here (Tab, Cmd+c ...), so it is the caller's */
void text_step(text *, int dx, int dy);                           /* the space bar: letters and rows */
int  text_hold(text *, int x, int y);                             /* the finger rests: the word there is marked. 0: no word */
int  text_slide(text *, int x, int y);                            /* it slides on: from the first word to the one under it, whole words */
int  text_lift(text *);                                           /* final; the cursor stands behind it */
void text_all(text *);
void text_unmark(text *);

int  text_rows(const text *);
void text_row(const text *, int row, int *a, int *b);             /* its bytes, without the line end */
int  text_row_of(const text *, int at);
int  text_row_mark(text *, int row, int *x0, int *x1);            /* the marked part of a row. 0: none */
int  text_at(text *, int x, int y);                               /* the place nearest to it */
void text_spot(text *, int at, int *x, int *y);
int  text_prev(const text *, int at);
int  text_next(const text *, int at);
int  text_read(const text *, int a, int b, char *out, int room);  /* whole letters, with a 0 behind. Gives the bytes */
void text_near(const text *, char *before, char *after, int room);/* what the keyboard wants to know */
/* Rows from..to-1 look different, all rows from `to` on are as before but stand `shift` rows lower. Asking makes it old. */
int  text_news(text *, int *from, int *to, int *shift);
void text_parts(const text *, const char *part[2], int n[2]);     /* the whole text in two pieces, to save it */

/* What was copied: plain text, where it is from, and up to 2000 letters around it. */
enum { CLIP_AROUND = 2000, CLIP_SIDE = CLIP_AROUND * 4 };
typedef struct { char *text, *before, *after; int n, before_n, after_n, room; long long time; char app[64], title[256], from[1024]; } text_clip;
int  clip_open(text_clip *, int most);
void clip_close(text_clip *);
/* For pages whose words are not in a `text` (Books, Web). before and after may be longer: what lies nearest is kept. from: an address, "page 3". 0: empty or too long, the clip is as it was */
int  clip_set(text_clip *, const char *app, const char *title, const char *from, long long time, const char *s, int n, const char *before, int before_n, const char *after, int after_n);
int  clip_mark(text_clip *, text *, const char *app, const char *title, const char *from, long long time); /* what is marked */
/* The format, for files and for the line to the helper. UTF-8. Header lines "name value" as in the queue to the computer, an empty line, then the three texts, each with a line end
 * behind it. The numbers are bytes. Unknown header lines are skipped:
 *     kind clip / app Books / title ... / from page 3 / time 1766400000 / text 120 / before 900 / after 1100 */
int  clip_write(const text_clip *, char *out, int room);          /* gives the bytes; more than room: nothing was written */
int  clip_read(text_clip *, const char *, int n);                 /* 0: not a whole clip; the clip is as it was */
int  text_clean(char *out, int room, const char *s, int n, int lines); /* valid UTF-8, only \n as line end, no control letters; lines 0: one line. -1: no room */
#endif
