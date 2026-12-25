/* books.h: the Books app. The shelf, one book that is open, and what lies over its page.
 *   books.c  what he does: fingers, coming back, leaving, saving     draw.c  what he sees, and where it is
 *   page.c   the open book: which page is asked of MuPDF next, how it lies on the screen      words.c  the words of a page: choosing, finding a passage again
 *   sends.c  two fingers up: the page and its chapter for his computer
 *   shelf.c  the files      keep.c  what is remembered of each      dict.c  the dictionaries      engine.c + render.js  MuPDF, a program of its own */
#ifndef BOOKS_H
#define BOOKS_H
#include "app.h"
#include "shape.h"
#include "../../text/text.h"
#include "dict.h"
#include "engine.h"
#include "keep.h"

enum { SHELF, READ, MARKS, CHAPTERS, FOUND, TYPE };   /* where he is */
enum { FILES_MOST = 3000, WORDS_MOST = 4000, LETTERS_MOST = 1 << 16, PICTURES_MOST = 24, LINKS_MOST = 200, SHEETS_KEPT = 8,
       TOP = 216,                                   /* under the header, on a line of the squares */
       LINE_H = 58,                                 /* a line that tells him something, between the header and the rows */
       GAP = 44,                                    /* between two pages of a PDF that lie below each other */
       AGAIN_WORDS = 6,                             /* so many words find a place again */
       PIECES = 64,                                 /* lines of a passage that are marked one by one */
       PASSAGE_MOST = 16384, NOTE_MOST = 1000,
       SAVE_MS = 2000, AGAIN_MS = 10000, WORD_MS = 1500, SLOW_MS = 400, LINE_MS = 8000, LOST_MS = 30000, TURN_MS = 1500 };

/* ---- the shelf ---- */
typedef struct { char path[KEEP_PATH], title[200]; long long time, size, opened; int page, pages; } shelf_file;

/* ---- the open book ---- */
typedef struct { int at, line; area a; } page_word; /* at: where its letters begin */
typedef struct {                                    /* one page, ready to be shown */
    int page, part, shape, view;                    /* page -1: free. shape, view: as in the open book when it was made */
    float s; int x, y;                              /* dots a point; where the corner of the page lies: on the screen, or on the paper when it scrolls */
    box at; uint8_t *dots;                          /* what is shown of it, at.w bytes a row: 0 ink, 255 paper */
    box rich;                                       /* the part with greys in it: a photo, a tinted ground */
    int drawn, bad, read;                           /* read: its words are here */
    int words, pictures; page_word *word; char *letters; area picture[PICTURES_MOST];
    int links; area link[LINKS_MOST];
} sheet;
typedef struct { int known; float w, h; area a, gap; float foot; } printed; /* of each page: its size, and what is printed on it. a empty: nothing. gap: the white between two columns; empty: there are none. foot: where reading ends below them */
enum { JOB_NONE, JOB_OPEN, JOB_BOX, JOB_DRAW, JOB_WORDS, JOB_SIZES, JOB_LINK, JOB_FIND, JOB_CHAPTERS, JOB_TEXT, JOB_PLACE };
enum { ASK_SIZES = 1, ASK_CHAPTERS = 2, ASK_FIND = 4, ASK_LINK = 8, ASK_TEXT = 16 }; /* what is still to be asked, when nothing is missing that he sees */
/* A page is shown whole, or in parts: the screens of its columns, or, when it scrolls, its pieces of one screen each. */
enum { LAST_PART = -1, KEPT_PART = -2 };            /* KEPT_PART: where he was, as `share` says. Both become a number when the page is known */
typedef struct {
    int open, flows, pages, w, h;                   /* open: 1 being opened, 2 it is. w, h: the screen as he holds it; a page that scrolls comes in pieces of this height */
    int page, part, way;                            /* what he wants to see; where he goes: 1 on, -1 back */
    int shape, view;                                /* one more when a better cut is known; one more when he looks at pages in another way */
    area zoom;                                      /* he looks at just this of the page; empty: no */
    int *slot, laid, top, from, to, want_lo, want_hi;/* scrolling: the row where each page begins, and the end; laid: just made, he has not seen it yet; top: the first row he sees; from, to: the rows Ink wanted last; want: rows it got without their dots */
    int kept_top, placing, again_off; double deep; char again[160]; /* he turned the paper, see place_keep(). kept_top: the row since which he has not moved; deep: how far down its page that is; again: the first words he sees, again_off dots below the top. placing: 1 MuPDF looks for them, 2 their page is known */
    int edge;                                       /* white above and below a page that flows; the paper leaves it out */
    int todo, link, link_note;                      /* ASK_...; which link of the shown page */
    printed *box; int sample;                       /* sample: how many pages were looked at for the common cut */
    sheet sheet[SHEETS_KEPT], *shown;               /* shown: what he sees; it stays until the next one is ready */
    int job, job_page, job_shape; sheet *job_sheet;
    int fails, fail_page;
} open_book;
typedef struct { int a, b; } run;                   /* words a to b of a page, b too; b < a: none */

/* ---- lists that MuPDF makes ---- */
enum { CHAPTERS_MOST = 1000, HITS_MOST = 300 };
typedef struct { int level, page, title; } chapter; /* title, words, around: where they begin in `room` */
typedef struct { int page, words, around; double at; } hit;
typedef struct { chapter chapter[CHAPTERS_MOST]; int chapters, used; char room[1 << 16]; } contents;
typedef struct { hit hit[HITS_MOST]; int hits, used, next, letters; char text[WORD_LETTERS], room[1 << 17]; } search; /* next: the page it goes on with; -1: it is through. letters: there were some */

/* ---- what lies over the page ---- */
enum { OVER_NONE, OVER_TOP, OVER_LETTERS, OVER_WORDS, OVER_MARK, OVER_CARD, OVER_NOTE }; /* the menu at the top; Aa; beside chosen words; beside a highlight; the dictionary; what a link leads to */
enum { DO_COPY, DO_ASK, DO_SHARE, DO_DICTIONARY, DO_HIGHLIGHT, DO_NOTE, DO_REMOVE, DO_OPEN, DO_DELETE, DOINGS };
enum { ASK_NONE, ASK_REMOVE, ASK_DELETE };
#define DEHIGHLIGHT "Dehighlight" /* his word (25 Dec 2026): on the button and in the question */
enum { FOR_WORD, FOR_NOTE, FOR_FIND };                       /* what he types */
enum { HIT_NONE, HIT_BACK, HIT_ROW, HIT_MENU, HIT_YES, HIT_NO, HIT_SHARE_ALL, HIT_SAVE, HIT_FIELD, HIT_DICTIONARY, HIT_LETTERS, HIT_RIBBON, HIT_SLIDER, HIT_MARKS, HIT_FIND, HIT_SCROLL, HIT_CHAPTERS, HIT_GO, HIT_LESS, HIT_MORE, HIT_TYPE, HIT_CARD, HIT_INSIDE };

typedef struct {
    ink_app *a;
    char docs[200], own[200], before[200], trash[200];
    int where, over;
    int rows_turned;                                /* how the page lay when the rows of a list were last said */
    char line[120]; double line_until;              /* on the shelf: what went wrong */

    shelf_file file[FILES_MOST]; int files;
    int row, row_menu;                              /* of the shelf or of the marks: the one the menu or the question is about */
    box thing; int asks;                            /* on the page */

    engine e; int watched; open_book b; kept k; const char *kind;/* slides, pages or text */
    contents contents; search find; const char *sought; double sought_at; /* sought: these words of the page he comes to turn grey, once they are here */
    int list, list_place;                           /* he came from this list, so Back leads there again; else 0 */
    double home; struct { int page; double part; } was[8]; int wases; /* home: where he was before he opened a list, 0 to 1 of the book. was: before he followed links */
    double since; int since_page;                   /* he looks at this page since then; 0: he does not */
    int stale;                                      /* the marks on the paper look different now */
    int unsaved;                                    /* 1: his place; 2: marks, too */
    long long disk_time, disk_size;                 /* of the file, when it was opened */
    run chosen; int first, holds; int hold_x, hold_y, waits; /* waits: he holds, and the words are not here yet */
    int mark;                                       /* the highlight the menu is about */
    int doing[DOINGS], doings; kit_menu menu; const char *tool[DOINGS];
    int slides_to;                                  /* a finger holds the slider: this page; else -1 */

    dict d; char asked[WORD_LETTERS]; dict_entry entry[DICT_MOST]; int entries, entry_now, entry_from, card_low, note_page, note_out; double note_at; /* from: where the piece of the text begins that shows; card_low: it stands in the lower half */
    int typing; text typed; char passage[PASSAGE_MOST];

    struct { int id, page, pages, next, to, n, seen_n; char *seen, *text; double until; } sends; /* what goes to his computer; id 0: nothing. next, to: pages still to be read */
    char word[80]; int word_x, word_y; double word_until;       /* "Copied" */
    double save_at, slow_at;
    text_clip clip; char *work; int work_room;
} books;

/* of `letters` in the menu: the rows there are for this file */
enum { ROW_PAGE, ROW_SIZE, ROW_SPACING, ROW_MARGINS, ROW_FONT, ROW_DARKER, ROWS };

/* books.c */
double now_ms(void);
void   say(books *, const char *word, int x, int y, double ms);
void   look_new(books *);                           /* the whole page is painted anew */
void   book_there(books *);                         /* the page he wants can be shown now */
void   book_fails(books *, const char *why);        /* it cannot be opened */
void   rows_there(books *, int from, int to);       /* these rows of the paper have their dots now */
void   list_there(books *, int job);                /* chapters, hits or a link have come */
extern const ink_calls books_calls;

/* page.c */
int    book_memory(books *);                        /* 0: none */
void   book_open(books *, const char *path);        /* begins; book_answers() goes on */
void   book_close(books *);
void   book_answers(books *);                       /* the engine has said something */
void   book_waits(books *, double ms);              /* until the page he wants is there, but not longer: before Ink paints */
void   book_go(books *, int page, int part);
int    book_next(const books *, int way, int *page, int *part); /* what comes after what he sees; 0: nothing */
void   book_view(books *);                          /* the look of the file has changed: whole or in columns, turned, scrolling, letters */
void   book_pinch(books *, int x, int y, int w, int h, float times); /* he pinched, as WIRE_PINCH_END tells it */
void   book_drag(books *, int dx, int dy);          /* he moved what is zoomed */
void   book_ask(books *, int what);                 /* ASK_... */
void   book_rows(books *, int from, int to);        /* the paper: Ink wants these rows. Waits a moment for them */
void   book_top(books *, int row);                  /* the paper rests there */
sheet *book_sheet(books *, int page, int part);     /* ready to be shown, or 0 */
sheet *book_at(books *, int row);                   /* the one at this row of the paper, or 0 */
int    book_parts(const books *, int page);
double book_part(const books *);                    /* how far down its page he is, 0 to 1 */
static inline int book_scrolls(const books *n) { return n->k.h.look.scroll; }
static inline int book_zoomed(const books *n) { return n->b.zoom.x1 > n->b.zoom.x0; }
int    page_of_row(const books *, int row);
box    book_box(const sheet *, area);               /* where a part of the page lies on the screen */

/* sends.c */
void   sends_begin(ink_app *, int id);
void   sends_come(books *, const char *line);        /* MuPDF has read some of it */
void   sends_range(books *);                       /* which pages go along: when the chapters are known */
void   sends_end(books *);                         /* it goes now, with what is there */

/* words.c */
enum { REACH = 40 };                                  /* so far beside a word or a highlight his finger still means it */
long finger_off(box, int x, int y);                 /* how far from it he is, squared; 0: on it */
int    word_near(const sheet *, int x, int y);      /* -1: none */
int    link_near(const sheet *, int x, int y, char *says, int room); /* its number; -1: none. says: its words */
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
box    over_box(const books *);                     /* everything that lies over the page now */
int    rows_many(const books *);                    /* of the list he is in */
int    chapter_now(const books *);                  /* the one he reads; -1: none */
int    rows_all(const books *);                     /* how high the whole list is */
int    letters_rows(const books *, int row[ROWS]);  /* how many there are */
int    letters_most(const books *, int row, int *least);
kit_slide slider(const books *);
int    card_next(books *);                          /* where the next piece of the entry begins; 0: this was the last */
#endif
