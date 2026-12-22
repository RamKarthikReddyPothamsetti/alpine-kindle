/* app.h: all an app has to know about Ink. The smallest useful app is example/list.c.
 *
 * An app is an ordinary program. It hands ink_run() a list of functions and is called when something happened. It only ever draws: the
 * screen, the fingers, scrolling, the keyboard and the answer to a press belong to Ink. Answer within 10 seconds: longer work goes
 * into a process of its own (ink_watch() tells when it has something to say). An app that Ink has to end comes back to its place. */
#ifndef INK_APP_H
#define INK_APP_H
#include "kit.h" /* paper, box, kit_text() ... */
#include "wire.h"

enum { INK_TEXT, INK_PICTURE, INK_FILM };                       /* what a part of the page is */
enum { INK_NO_KEYS, INK_PROSE, INK_TERMINAL, INK_ADDRESS, INK_PASSWORD }; /* which keyboard */
#define INK_ALL ((box){0, 0, WIRE_W, WIRE_H})
#define INK_STAY (-1)

typedef struct ink_app ink_app;
typedef struct { /* leave out what you do not need */
    void (*show)(ink_app *, const char *place, int kind);    /* the first call: set up the page. Later: he is back. place: what `hide` said last time; "" when there is none */
    void (*draw)(ink_app *, paper *, box part);              /* paint this part of the page that stands still. The squared paper is there already; a page without squares fills it (kit_fill). Nothing outside it can be hit */
    void (*strip)(ink_app *, paper *, int from, int to);     /* paint rows from .. to of the paper that scrolls; row `from` is y 0 here */
    box  (*thing)(ink_app *, int x, int y, int row);         /* his finger rests here: the button or row under it, which Ink then turns dark. As `draw` counts it, or, when row >= 0, with y in rows of the paper. Nothing there: an empty box */
    void (*tapped)(ink_app *, int x, int y, int row);        /* row: of the paper that scrolls, -1 when he tapped beside it */
    void (*held)(ink_app *, int x, int y, int row);
    int  (*back)(ink_app *);                                 /* 0: there is nothing to go back to, so Ink goes to the page before this app */
    void (*typed)(ink_app *, int what, int n, int dx, int dy, const char *text); /* as key_out in CONTRACT.md */
    void (*other)(ink_app *, const wire *touch);             /* drags beside the paper, pinches, forward, double taps */
    void (*moved)(ink_app *, int place);                     /* the paper came to rest: this row is the first one he sees */
    void (*hide)(ink_app *, char place[WIRE_TEXT]);          /* he left. Save what must not be lost; write into `place` how to find back here */
    void (*clip)(ink_app *, int fd);                         /* there is something else to paste: a clip, as clip_read() of text/ takes it, from its beginning. fd is closed for you */
    void (*quit)(ink_app *);
    void (*timer)(ink_app *);
    void (*readable)(ink_app *, int fd);
} ink_calls;

struct ink_app { /* yours: `me`. To read: visible, place. The rest is app.c's */
    void *me;
    int visible, place;            /* place: the first row he sees of the paper */
    const ink_calls *on;
    char name[32], socket[108];
    int sock, over, watch[4];
    wire_in in;
    int memory_file; uint8_t *memory;
    int shown, frame, waiting, fresh; /* the page Ink has; its number; the number Ink has not taken yet; SHOW has no answer yet */
    box dirty, behind;             /* to be painted; what the hidden page lacks */
    box window; int rows;          /* the paper that scrolls */
    int dark;                      /* the look it was painted in */
    int strip_from, other_look;    /* while `strip` paints: its first row, else -1; ink_look() was used once */
    double alarm, seen;            /* 0: none; when he saw the app last */
};
int  ink_run(ink_app *, const ink_calls *, void *me);        /* the whole life of the app; give the result to exit */
void ink_change(ink_app *, box part);                        /* this part looks different now: `draw` is called for it soon */
void ink_paper(ink_app *, box window, int rows, int place);  /* a paper of so many rows scrolls in this window (as wide as the screen). All of it is new. place: INK_STAY, or go there */
void ink_grow(ink_app *, int rows);                          /* it is longer or shorter at its end; the rest is as it was */
void ink_rows(ink_app *, int from, int to);                  /* these rows of it look different now */
void ink_look(ink_app *, int look, box part);                /* in `draw` or `strip`, in their own coordinates: this part is no text */
void ink_keys(ink_app *, int kind, const char *before, const char *after); /* the keyboard, and the text around the cursor; again after every change. It covers the page from row WIRE_KEYS_TOP on: a paper that scrolls ends there meanwhile (ink_paper) */
int  ink_copy(ink_app *, const void *clip, int n);           /* a clip, as clip_write() of text/ writes it: every app and the computer may paste it now. 0: it did not work */
int  ink_share(ink_app *, const void *clip, int n, int more);/* the same, as a note into the folder on the computer. more: so many follow at once. Ink itself says beside his finger what became of it */
void ink_share_file(ink_app *, const char *path, const char *name, int more); /* a file as it is, under this name */
void ink_open_app(ink_app *, const char *name);
void ink_leave(ink_app *);                                   /* go to the page before this app */
void ink_timer(ink_app *, int ms);                           /* `timer` once, after so long; -1: not */
void ink_watch(ink_app *, int fd, int on);                   /* `readable` whenever there is something to read; 4 at most */
#endif
