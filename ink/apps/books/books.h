/* books.h: the Books app. The shelf, one book that is open, and what lies over its page.
 *   books.c  what he does: fingers, coming back, leaving, saving     draw.c  what he sees, and where it is
 *   page.c   the open book: which page is asked of MuPDF next, how it lies on the screen      words.c  the words of a page: choosing, finding a passage again
 *   shelf.c  the files      keep.c  what is remembered of each      dict.c  the dictionaries      engine.c + render.js  MuPDF, a program of its own */
#ifndef BOOKS_H
#define BOOKS_H
#include "app.h"
#include "../../text/text.h"
#include "dict.h"
#include "engine.h"
#include "keep.h"

enum { SHELF, READ, MARKS, TYPE };                  /* where he is */
enum { FILES_MOST = 3000, WORDS_MOST = 4000, LETTERS_MOST = 1 << 16, PICTURES_MOST = 24, SHEETS_KEPT = 4,
       TOP = 216,                                   /* under the header, on a line of the squares */
       LINE_H = 58,                                 /* a line that tells him something, between the header and the rows */
       PIECES = 64,                                 /* lines of a passage that are marked one by one */
       PASSAGE_MOST = 16384, NOTE_MOST = 1000,
       SAVE_MS = 2000, AGAIN_MS = 10000, WORD_MS = 1500, SLOW_MS = 400, LINE_MS = 8000, LOST_MS = 30000, TURN_MS = 1500 };

/* ---- the shelf ---- */
typedef struct { char path[KEEP_PATH], title[200]; long long time, size, opened; int page, pages; } shelf_file;

/* ---- the open book ---- */
typedef struct { int at, line; area a; } page_word; /* at: where its letters begin */
typedef struct {                                    /* one page, ready to be shown */
    int page, shape;                                /* page -1: free. shape: for which way of laying pages out it was made */
    float s; int x, y;                              /* dots a point; where the corner of the page lies on the screen */
    box at; uint8_t *dots;                          /* what is shown of it, at.w bytes a row: 0 ink, 255 paper */
    box rich;                                       /* the part with greys in it: a photo, a tinted ground */
    int drawn, bad, read;                           /* read: its words are here */
    int words, pictures; page_word *word; char *letters; area picture[PICTURES_MOST];
} sheet;
typedef struct { int known; float w, h; area a; } printed; /* of each page: its size, and what is printed on it. a empty: nothing */
enum { JOB_NONE, JOB_OPEN, JOB_BOX, JOB_DRAW, JOB_WORDS };
typedef struct {
    int open, flows, pages, w, h;                   /* open: 1 being opened, 2 it is. w, h: the screen as he holds it */
    int page, way, shape;                           /* the page he wants; where he goes: 1 on, -1 back */
    printed *box; int sample;                       /* sample: how many pages were looked at for the common cut */
    sheet sheet[SHEETS_KEPT], *shown;               /* shown: what he sees; it stays until the next one is ready */
    int job, job_page, job_shape; sheet *job_sheet;
    int fails, fail_page;
} open_book;
typedef struct { int a, b; } run;                   /* words a to b of a page, b too; b < a: none */

/* ---- what lies over the page ---- */
enum { OVER_NONE, OVER_TOP, OVER_LETTERS, OVER_WORDS, OVER_MARK, OVER_CARD }; /* the menu at the top; Aa; beside chosen words; beside a highlight; the dictionary */
enum { DO_COPY, DO_SHARE, DO_DICTIONARY, DO_HIGHLIGHT, DO_NOTE, DO_REMOVE, DO_OPEN, DO_DELETE, DOINGS };
enum { ASK_NONE, ASK_REMOVE, ASK_DELETE };
enum { FOR_WORD, FOR_NOTE };                        /* what he types */
enum { HIT_NONE, HIT_BACK, HIT_ROW, HIT_MENU, HIT_YES, HIT_NO, HIT_SHARE_ALL, HIT_SAVE, HIT_FIELD, HIT_DICTIONARY, HIT_LETTERS, HIT_RIBBON, HIT_SLIDER, HIT_MARKS, HIT_LESS, HIT_MORE, HIT_TYPE, HIT_CARD, HIT_INSIDE };

typedef struct {
    ink_app *a;
    char docs[200], own[200], before[200], trash[200];
    int where, over;
    char line[120]; double line_until;              /* on the shelf: what went wrong */

    shelf_file file[FILES_MOST]; int files;
    int row, row_menu;                              /* of the shelf or of the marks: the one the menu or the question is about */
    box thing; int asks;                            /* on the page */

    engine e; int watched; open_book b; kept k; const char *kind;/* slides, pages or text */
    int unsaved;                                    /* 1: his place; 2: marks, too */
    long long disk_time, disk_size;                 /* of the file, when it was opened */
    run chosen; int first, holds; int hold_x, hold_y, waits; /* waits: he holds, and the words are not here yet */
    int mark;                                       /* the highlight the menu is about */
    int doing[DOINGS], doings; kit_menu menu; const char *tool[DOINGS];
    int slides_to;                                  /* a finger holds the slider: this page; else -1 */

    dict d; char asked[WORD_LETTERS]; dict_entry entry[DICT_MOST]; int entries, entry_now, entry_from, card_low; /* from: where the piece of the text begins that shows; card_low: it stands in the lower half */
    int typing; text typed; char passage[PASSAGE_MOST];

    char word[80]; int word_x, word_y; double word_until;       /* "Copied" */
    double save_at, slow_at;
    text_clip clip; char *work; int work_room;
} books;

/* books.c */
double now_ms(void);
void   say(books *, const char *word, int x, int y, double ms);
void   look_new(books *);                           /* the whole page is painted anew */
void   book_there(books *);                         /* the page he wants can be shown now */
void   book_fails(books *, const char *why);        /* it cannot be opened */
extern const ink_calls books_calls;

/* page.c */
int    book_memory(books *);                        /* 0: none */
void   book_open(books *, const char *path);        /* begins; book_answers() goes on */
void   book_close(books *);
void   book_answers(books *);                       /* the engine has said something */
void   book_waits(books *, double ms);              /* until the page he wants is there, but not longer: before Ink paints */
void   book_go(books *, int page);
void   book_shape(books *);                         /* the screen lies differently now */
sheet *book_sheet(books *, int page);               /* ready to be shown, or 0 */
box    book_box(const sheet *, area);               /* where a part of the page lies on the screen */

/* words.c */
int    word_near(const sheet *, int x, int y);      /* -1: none */
run    word_whole(const sheet *, int i);            /* with its other half, when a line ends inside it */
void   run_text(const sheet *, run, char *out, int room);
int    run_lines(const sheet *, run, box *out, int most); /* a box for each of its lines, on the screen */
box    run_box(const sheet *, run);
int    passage_find(const sheet *, const char *text, double near, int pages, run *); /* near: where it should be, 0 to 1 of the book */
run    mark_run(const books *, const sheet *, int i);
double run_place(const books *, const sheet *, run);

/* shelf.c */
void   shelf_read(books *);
void   file_title(const char *path, char *out, int room);
const char *file_end(const char *path);             /* "pdf"; "" when Books cannot read it */

/* draw.c */
void   books_draw(ink_app *, paper *, box part);
void   books_strip(ink_app *, paper *, int from, int to);
int    books_hit(books *, int x, int y, int row, box *dark, int *which);
box    rows_window(const books *);                /* where the rows of the shelf or the marks scroll */
box    row_on_page(const books *, int i);
box    ask_box(const books *);
box    menu_box(const books *);
kit_slide slider(const books *);
int    card_next(books *);                          /* where the next piece of the entry begins; 0: this was the last */
#endif
