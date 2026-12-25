/* sonnet.h: the app Sonnet. A list of talks, one talk that is open, and a line to type in. Everything it knows is in `struct sonnet`.
 *   sonnet.c  what he does, and what is said to the computer and heard from it      draw.c  what he sees, and where it is
 *   keep.c    what is kept on the Kindle, for the time without the computer
 * How a talk looks is text/talk.c, as in the sheet "Ask". The computer answers: Ink passes on what we say (ASK and ASKED, app/PROTOCOL.md). */
#ifndef SONNET_H
#define SONNET_H
#include "../../crab/crab.h"
#include "shape.h"
#include "../../line/line.h"
#include "../../line/choice.h"
#include "../../text/talk.h"
#include "keep.h"

enum { TOP = 216, LINE_H = 58,                 /* the paper begins under the feet of the person on the header's line; a line that tells him something, or the old name while he types a new one */
       TALK_LESS = 8,                          /* a talk is so much narrower than the line he types in (v1.0) */
       PAD = 24,                               /* PAD: over the first row of a talk, for the bubble that reaches out of it */
       TYPE_H = 84, TYPE_ROOM = 104,           /* the line to type in, and the room it takes with what is around it */
       ANSWER = 1 << 18,                       /* bytes of an answer that is being written */
       QUOTE = 240,                            /* bytes of a passage that are shown; the computer has all of it */
       NAP_MS = 60000,                          /* so long nobody touches the page, and the crab falls asleep */
       USE_H = 144,                            /* over the list: how much of his account is used. Three squares of the paper, so that it goes on under the talks */
       SHOWS_MS = 300, SAVER_MS = 1500, WORD_MS = 1500, LINE_MS = 8000 };
enum { LIST, TALK, RENAME };
enum { DO_COPY, DO_ASK, DO_SHARE, DO_RENAME, DO_SHARE_ALL, DO_REMOVE, DOS };
enum { HIT_NONE, HIT_BACK, HIT_NEW, HIT_STOP, HIT_CANCEL, HIT_SAVE, HIT_ROW, HIT_TYPE, HIT_PAPER, HIT_MENU, HIT_UNDO, HIT_YES, HIT_NO, HIT_CRAB, HIT_CHOICE, HIT_PICK };

typedef struct { int five, week; long five_at, week_at, at; } account; /* percent, -1: not known; when each begins anew; when it was so, 0: nothing is known */
typedef struct {
    ink_app *a;
    keep k;
    account used;
    int page, computer, expects;               /* expects: lists the computer still owes us; with the last one it has done all he wished */
    int list_place, from_outside;              /* another app opened this talk: back leads there */

    char id[ID]; int fresh;                    /* the talk that is open; it was begun here and the computer has never heard of it */
    char *doc; int doc_n;                      /* as the computer said it */
    talk said; int rows, stale;                /* the same with what waits and what is being written, as a text; its paper; it has to be made again, but he is choosing words in it */
    uint64_t live; char *now; int now_n, tail; /* the answer that is being written; tail: it is the last thing in `said` */
    uint64_t answering;                        /* the first question without an answer */
    top_words top;                             /* what he reads, for a turn */
    int follow, went;                          /* the page goes along until this place, its last question, is at the top; -1: he has scrolled himself. went: where we put it */
    double due;                                /* what has come is shown then */

    text line; char typed[ASK_MOST + 1]; int keys, drafted; /* his question; while he renames: the name. drafted: what he typed and left lies in the file `draft` */
    char sent_id[ID], sent[ASK_MOST + 1];      /* a question Ink has not given a number yet */

    int menu[DOS], menu_n, holds; box thing; int row; /* the open menu and what it belongs to (row: of the list, -1: words); a finger is choosing words */
    int here; crab_play crab, hunt; int next_move, asleep; double nap; /* the crab in the header, and the one that looks for the computer; what the next tap on it sets off */
              /* he sees Sonnet; the crab on the header greets him: which picture, from 1; 0: it stands. When the next one comes */
    choice which; int picks;                   /* which Claude, and how long it thinks; the buttons for it are open */
    int asks;                                  /* instead of the menu: whether to remove it */
    char says[160], undo[ID]; double says_until; /* the line under the header, for a while; with "Undo" for this talk */
    box word_at; double word_until;            /* "Copied" */
    char share[ID];                            /* this talk is to be shared as soon as it is here */
    text_clip clip, out; char *work, *spare; int room;
} sonnet;

/* draw.c */
box  window_box(const sonnet *);
box  type_box(const sonnet *);
box  says_box(const sonnet *);
box  choice_box(const sonnet *);               /* at the end of the line he types in */
box  over_box(const sonnet *);                 /* the menu, the question or the word, with all it covers; empty: none */
int  use_rows(const sonnet *);                 /* what stands over the list: so many rows of its paper, or none */
box  row_box(const sonnet *, int i);                           /* in rows of the paper */
int  paper_rows(const sonnet *);
kit_field type_field(const sonnet *);
int  sonnet_hit(sonnet *, int x, int y, int row, box *dark, int *which); /* HIT_...; which: the row, or the line of the menu */
void sonnet_draw(ink_app *, paper *, box part);
void sonnet_strip(ink_app *, paper *, int from, int to);
enum { CRAB_X = 600, CRAB_FOOT = 183, HUNT_FOOT = 850 };
#define CRAB_BIG .7f
#define HUNT_BIG 1.5f
box  crab_box(int move); box hunt_box(const sonnet *);
int  hunts(const sonnet *); /* nothing is here, and the computer is not: he looks for it */
#endif
