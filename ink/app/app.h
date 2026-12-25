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
enum { INK_RESTART = WIRE_RESTART, INK_OFF, INK_STOCK, INK_INKWELL }; /* what ink_system() asks for: restart, power off, the original Kindle screen once, Inkwell once */
enum { INK_NO_KEYS, INK_PROSE, INK_TERMINAL, INK_ADDRESS, INK_PASSWORD }; /* which keyboard */
enum { TYPED_NONE, TYPED_TEXT, TYPED_DELETE, TYPED_REPLACE, TYPED_ENTER, TYPED_MOVE, TYPED_KEY }; /* what `typed` brings: K_... of ink/keys/keys.h in the same order. TYPED_NONE with a text is a text, too */
#define INK_STAY (-1)

typedef struct ink_app ink_app;
typedef struct { /* leave out what you do not need */
    void (*show)(ink_app *, const char *place, int kind);    /* the first call: set up the page. Later: he is back. place: what `hide` said last time; "" when there is none */
    int  (*same)(ink_app *);                                 /* he is back: may he see the page as he left it at once, before `show` changes it? 0: no, it would tell him something wrong (an old time). Without this function: yes, unless `hide` said ink_leaves() */
    void (*draw)(ink_app *, paper *, box part);              /* paint this part of the page that stands still; how large the page is stands in the paper (w, h). The squared paper is there already; a page without squares fills it (kit_fill). Nothing outside it can be hit */
    void (*strip)(ink_app *, paper *, int from, int to);     /* paint rows from .. to of the paper that scrolls; row `from` is y 0 here, and p->w is the width of the page */
    box  (*thing)(ink_app *, int x, int y, int row);         /* his finger rests here: the button or row under it, which Ink then turns dark. As `draw` counts it, or, when row >= 0, with y in rows of the paper. Nothing there: an empty box. Not known yet: an empty box now, and ink_pressed() when it is */
    void (*tapped)(ink_app *, int x, int y, int row);        /* row: of the paper that scrolls, -1 when he tapped beside it */
    void (*held)(ink_app *, int x, int y, int row);
    int  (*back)(ink_app *);                                 /* 0: there is nothing to go back to, so Ink goes to the page before this app */
    void (*typed)(ink_app *, int what, int n, int dx, int dy, const char *text); /* as key_out in CONTRACT.md. From the keyboard of his computer also names (K_KEY) that ours does not have: Home End PageUp PageDown Delete Insert F1 ... F12, "Shift+Tab", "Alt+b", "Ctrl+c", and Cmd+c, Cmd+x, Cmd+v, Cmd+a, Cmd+z, Cmd+Shift+z, which mean what the app's menu calls Copy, Cut, Paste, All, Undo, Redo. text_key() of text/ knows those that edit */
    void (*other)(ink_app *, const wire *touch);             /* drags beside the paper, pinches, forward, double taps; WIRE_PULL: the paper stood at its top and he pulled it at.h dots further down, and let go */
    void (*moved)(ink_app *, int place);                     /* the paper came to rest: this row is the first one he sees */
    void (*moves)(ink_app *, int place, int end);            /* it is on its way: he sees `place` now, and as far as Ink knows it comes to rest at `end`. For rows that come from far away: fetch those of `end` */
    void (*hide)(ink_app *, char place[WIRE_TEXT]);          /* he left, or the Kindle goes to sleep. Save what must not be lost; write into `place` how to find back here. After it: `show` */
    void (*clip)(ink_app *, int fd);                         /* there is something else to paste: a clip, as clip_read() of text/ takes it, from its beginning. fd is closed for you */
    void (*arrived)(ink_app *, const char *folder);          /* a new file lies in this folder, also while he does not see you */
    void (*talked)(ink_app *, int type, const char *text, int n); /* our half on the computer says something (n bytes, a 0 behind them). type 0: the computer is not there now, 1: it is, 2: our half has just come and knows nothing yet */
    void (*clock)(ink_app *, int runs, int ms, int speed, box at); /* the film: does it play, and where is it (speed 100: as it was made); at: the part of the page its picture takes. Twice a second, and when it changes */
    void (*quit)(ink_app *);
    void (*timer)(ink_app *);
    void (*readable)(ink_app *, int fd);
    void (*asked)(ink_app *, const wire *);                  /* what becomes of a question of ink_ask_this() (ASKED in PROTOCOL.md) */
    int  (*tap_keys)(ink_app *, box *free);                  /* asked after everything that happens: what taps do to the keyboard (ink_keys). *free: the part of the page where nothing acts, so that a tap there closes the keyboard (an empty box: none; a tap on a thing, see `thing`, never counts). Return 1: a tap in the lowest 160 rows opens it. Both only while it is true that the app takes typing */
    void (*keys_asked)(ink_app *, int open);                 /* the tap that tap_keys promised: open or close the keyboard now, with ink_keys() */
    void (*send)(ink_app *, int id);                         /* two fingers up: what he looks at goes to his computer. Say it with ink_send(), at once or within 15 s. Without this function the picture of the page goes alone */
    void (*rang)(ink_app *, int id, long when, const char *text); /* what ink_ring() asked for is due now: Ink has brought this app to the front. `when` is the time it was due, so a late one can be told */
} ink_calls;

struct ink_app { /* yours: `me`. To read: visible, place, turned, no_power, under. The rest is app.c's */
    void *me;
    int visible, place, turned;    /* place: the first row he sees of the paper; turned: the page lies sideways now. ink_all() and ink_free() tell how large it is */
    box pinch;                     /* ink_can_pinch() */
    int no_power;                  /* this Ink cannot do what ink_system() asks for: draw it pale. It is known before the first `show` */
    const ink_calls *on;
    char name[32], socket[108];
    int sock, over, watch[4];
    wire_in in;
    int memory_file; uint8_t *memory;
    int shown, frame, waiting, fresh; /* the page Ink has; its number; the number Ink has not taken yet; SHOW has no answer yet */
    box dirty, behind;             /* to be painted; what the hidden page lacks */
    box window; int rows;          /* the paper that scrolls */
    int pair, pair_goes;           /* it is two pages; it goes when the page has been painted */
    int dark;                      /* the look it was painted in */
    int leaves;                    /* ink_leaves() was said, or the page is the picture for the sleep */
    box twice[2], film; int film_id, fields, half; /* ink_can_double(), ink_film(), and the channel ink_talk() used last */
    int own_edge, own_esc, under, pen;      /* under: `strip` paints below what lies over the paper: nobody waits for these rows, they are shown as they are */
    int can, wish, keys, painted;  /* may be turned; Rotate is on; which keyboard is open; how the page Ink has was painted */
    int part, part_from, part_to;  /* only these rows of the strip are here */
    int down;                      /* the number of his last touch */
    box cover; int cover_new;      /* what lies over the paper; Ink does not know it yet */
    box rich;                      /* what is being painted has a picture there: its greys stay */
    int strip_from, other_look;    /* while `strip` paints: its first row, else -1; ink_look() was used once */
    box keys_free; int keys_opens, keys_told; /* tap_keys() as Ink knows it */
    wire typed;                    /* the last ink_keys() as it was said: a new Ink hears it again */
    double alarm, seen;            /* 0: none; when he saw the app last */
};
int  ink_run(ink_app *, const ink_calls *, void *me);        /* the whole life of the app; give the result to exit */
/* How large the page is NOW: 1072 x 1448, or 1448 x 1072 when he has turned it. Reckon every place from these two; the numbers WIRE_W, WIRE_H and WIRE_KEYS_TOP are those of an upright page only. */
static inline box ink_all(const ink_app *a) { return wire_page(a->turned); }                 /* the whole page */
static inline box ink_free(const ink_app *a) { box b = ink_all(a); if (a->keys) b.h = wire_keys_top(a->turned); return b; } /* what the keyboard leaves free of it: all of it while none is open (ink_keys() comes first), else 846 rows, or 528 of a turned page */
void ink_can_turn(ink_app *, int can);                       /* from now on he may turn this page with Rotate in the Control Panel, also while a paper scrolls or the keyboard is open. When he does, `show` is called (WIRE_AGAIN) and a->turned is the other one. The page is painted anew by itself, but the paper and what lay over it (ink_paper, ink_over) are forgotten: say them again in the new shape, and what else has a place (ink_can_pinch, ink_can_double, ink_film). The keyboard stays open. Say this first in `show`, before anything is reckoned: it may change a->turned at once, and `show` is not called for that */
void ink_can_pinch(ink_app *, box part);                     /* two fingers here (an empty box: nowhere) make this part of the page larger or smaller, and he sees it at once: Ink shows the dots it has. `other` gets the numbers: what lay at x - w, y - h lies at x, y now, `more` / 1000 times as large. Paint after WIRE_PINCH_END only, and then always, also when nothing came of it: the next page takes the place of the blocky one. It must be there within 3 s. Say it again when the page has another shape */
void ink_leaves(ink_app *);                                  /* in `hide`: when he comes back he will find another page than the one he sees now. Otherwise Ink shows him the page as he left it at once, and then what `show` changes */
void ink_change(ink_app *, box part);                        /* this part looks different now: `draw` is called for it soon */
void ink_paper(ink_app *, box window, int rows, int place);  /* a paper of so many rows scrolls in this window (always as wide as the page). All of it is new. place: INK_STAY, or go there. After a turn INK_STAY is the same row: right for a list; where lines break anew, name the row at which the same words stand now */
/* Two pages of the same size, one below the other, and he may pull from one to the other. They are there only while something moves: at rest it is a page as any other.
 * ink_pair(): rows y .. below bar are one paper now, twice as long; `strip` paints it. place: the row he sees now, 0 or ink_pair_far(). It may be said while his finger already pulls (WIRE_DRAG_BEGIN): then Ink
 * takes the finger over, and says so with WIRE_CANCEL, `more` -1. ink_pair_go(): it goes there before his eyes. When it rests, `moved` is called: then ink_pair_ends(), and the page is painted as `draw` has it. */
void ink_pair(ink_app *, int bar, int place);
static inline int ink_pair_far(const ink_app *a, int bar) { return wire_page(a->turned).h - bar; }
void ink_pair_go(ink_app *, int place);
void ink_pair_ends(ink_app *);
void ink_go(ink_app *, int place);                           /* scroll there. The rows are as they were */
void ink_over(ink_app *, box);                               /* `draw` paints a small thing in this box of the page (a question, a menu, a footnote) and it lies over the paper; around it, inside the box, the paper shows. The paper stands still meanwhile; a tap in the box has row -1. An empty box: it is gone */
void ink_grow(ink_app *, int rows);                          /* it is longer or shorter at its end; the rest is as it was */
void ink_rows(ink_app *, int from, int to);                  /* these rows of it look different now */
void ink_part(ink_app *, int from, int to);                 /* in `strip`: only these rows of it are here (none: 0, 0), the others come later. Say ink_rows() for them then; Ink asks again. Until then the paper goes on without them */
void ink_pressed(ink_app *, box part, int in_rows);          /* the answer that `thing` could not give at once. in_rows: y counts in rows of the paper. Too late is no harm */
void ink_pen(ink_app *, int on);                             /* the page is drawn on with a finger: a line begins as soon as the finger moves (1 mm, not 2 mm, and after 30 ms, not 80), and a finger that comes later while one draws does not end the line (a thumb that rests). Two fingers that land together still say CANCEL; the app takes the line back */
void ink_own_edge(ink_app *, int own);                       /* a tap at the top edge is an ordinary tap for this app, and does not go to the top of the paper */
void ink_own_esc(ink_app *, int own);                        /* `typed` hears Esc of the computer's keyboard, too (the right button of its mouse says that as well). Else it is Back, as the swipe */
void ink_look(ink_app *, int look, box part);                /* in `draw` or `strip`, in their own coordinates: this part is no text */
void ink_keys(ink_app *, int kind, const char *before, const char *after); /* the keyboard, and the text around the cursor; again after every change. It covers the page below ink_free(): a paper that scrolls ends there meanwhile (ink_paper) */
int  ink_copy(ink_app *, const void *clip, int n);           /* a clip, as clip_write() of text/ writes it: every app and the computer may paste it now. 0: it did not work */
int  ink_share(ink_app *, const void *clip, int n, int more);/* the same, as a note into the folder on the computer. more: so many follow at once. Ink itself says beside his finger what became of it */
void ink_share_file(ink_app *, const char *path, const char *name, int more); /* a file as it is, under this name */
typedef struct {                 /* what he looks at, for ink_send(). Leave out what there is not. All text is UTF-8 */
    const char *title, *from;    /* from: an address, or a path and the place in it */
    const char *seen; int seen_n;/* the text on the screen now; bytes */
    const char *text; int text_n;/* all of it: the chapter, the note, the web page. However long it is */
    const char *missing;         /* a sentence for whoever reads it, when `text` is not all */
    box secret;                  /* this part of the page shows a password in plain letters: it is blackened in the picture. Never put one into the texts */
} ink_seen;
void ink_send(ink_app *, int id, const ink_seen *);          /* the answer to `send`, with its id. Ink makes the picture itself, and says beside his fingers what became of it */
int  ink_ask(ink_app *, const void *clip, int n);            /* "Ask": the sheet for a question to Sonnet comes over the page, about the words of this clip. What stands around them, where they are from and a picture of the page go along */
void ink_ring(ink_app *, int id, long when, const char *text); /* Ink keeps it, also while this app is gone or the Kindle is off: at `when` (seconds since 1970) the app is brought to the front and `rang` is called. The same id again replaces it; when 0 takes it away. Up to 16 for all apps */
void ink_set(ink_app *, int what, int value);                /* a setting of the power: WIRE_SAVER, WIRE_LIMIT, WIRE_SAVER_AT_TEN. Only from the app in front */
int  ink_saver(const ink_app *);                             /* the battery saver is on: an app that moves by itself keeps still, and looks seldom */
void ink_film(ink_app *, int id, box part, int fields);      /* a film plays in the middle of this part of the page, as soon as our half on the computer has opened one (ink/host/film): Ink shows it, `draw` leaves the part alone. What ink_over() lays over it is seen all the same, in black and white. fields 4: smooth; 1: whole pictures, sharper and fewer. id: another film. An empty box: no more. Again when the page has another shape */
void ink_film_stands(ink_app *);                              /* my film stands still from now on: at once, before the computer has heard of it */
void ink_can_double(ink_app *, box one, box other);          /* in these parts two quick taps are WIRE_DOUBLE, and each quick one after them, too (`other`). A single tap waits a moment for the second, so only where that does no harm */
void ink_open_app(ink_app *, const char *name);
int  ink_open_file(ink_app *, const char *name, const char *path); /* open that app with this file. 0: it did not work */
int  ink_file_given(ink_app *, char *path, int room);        /* in `show`: another app opened this one with a file, here is its path. It says so once; 0: with none */
void ink_system(ink_app *, int what);                        /* from a tap on such a button. Ink asks him first, in its own words, and does it; you hear `hide` before */
int  ink_ask_this(ink_app *, const void *parts, int n);      /* for the app Sonnet: a whole question. It gets a number (`asked`) and arrives, also when the computer comes tomorrow. 0: it did not work */
void ink_talk(ink_app *, int channel, int type, const char *text); /* to our half on the computer, now or never; channel: which half (LINE_ASK, LINE_PAGE, LINE_FILM of line/line.h), type: 16 to 127. The answers come to `talked`. type 0 only asks whether the computer is there */
void ink_leave(ink_app *);                                   /* go to the page before this app */
void ink_timer(ink_app *, int ms);                           /* `timer` once, after so long; -1: not */
void ink_watch(ink_app *, int fd, int on);                   /* `readable` whenever there is something to read; 4 at most */
#endif
