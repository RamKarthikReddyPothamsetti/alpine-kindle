/* keys.h: the one keyboard of the system. Fingers in (touch_keys() of touch.h), changes of the text out. It opens no screen and draws only when asked.
 *
 * How Ink uses it:
 *   keys_open(&k, dir)              once. dir holds words.txt (the word list), pairs.bin (which word follows which; it works without) and gets
 *                                   learned.txt (his words). Returns 0 without a list: it types, without words.
 *   keys_show(&k, kind, b, a)       a field gets the keyboard, and again after EVERY change of its text or cursor: what stands before and after the cursor
 *                                   (the last 200 bytes before are enough; "" in a terminal or a password).
 *   keys_touch(), keys_time()       each returns how many key_out it has. Do them in order. Read all waiting fingers first, then the time.
 *   keys_draw(&k, paper)            after any of these: draws what changed since the last time (an empty box: nothing).
 *   keys_hide(&k)                   the keyboard goes away, the page is left, the Kindle sleeps: fingers mean nothing, what was learned is saved.
 * touch_rules.keys is the box keys_box() gives; below it lies the free strip, which is not the keyboard's. A tap above it that closes the keys, and one in the lowest rows
 * that opens them, are Ink's rule (core/ink.c keys_wish; app/PROTOCOL.md, "Taps and the keyboard"): K_CLOSE is in the contract and nothing here sends it.
 *
 * PROSE     corrects a finished word (space . , ? ! : ;), suggests, slides, learns, and looks at the word before for all of it.
 * ADDRESS   signs in the quick row, slides; corrects nothing.
 * TERMINAL  letters as typed, and slides: a slid word is put in as it is, and learned: it is one the keyboard knows already. Typed letters are never kept, nor which words stood
 *           together: a password may be typed there. Esc, Tab, Ctrl+x are K_KEY; the arrows are K_MOVE.      PASSWORD  letters as typed; nothing of it is kept. */
#ifndef INK_KEYS_H
#define INK_KEYS_H
#include "../touch/touch.h"
#include "../kit/kit.h"
#include "layout.h"
#include "words.h"

enum { KEYS_PROSE, KEYS_TERMINAL, KEYS_ADDRESS, KEYS_PASSWORD };
enum { K_NONE, K_TEXT, K_DELETE, K_REPLACE, K_ENTER, K_MOVE, K_KEY, K_CLOSE };
typedef struct { int what; int n, dx, dy; char text[96]; } key_out; /* K_TEXT put in; K_DELETE n letters; K_REPLACE n letters by text; K_ENTER; K_MOVE dx dy; K_KEY (Esc, Tab, Ctrl+x); K_CLOSE */

enum { SLIDE_MOST = 512, BEFORE_MOST = 200 };
typedef struct {                       /* fingers.c */
    unsigned down;                     /* slots with a finger */
    int slot, mode, x0, y0, x, y, far, code, slides, slid; /* code and pressed: of the key it landed on. The map may change under it */
    double land, still, one, end;      /* when it landed, since when it rests; how long the press before took, when it ended */
    struct { int n, jump, x[4], y[4]; double t[4]; } hop;   /* a jump that is held back: tap or slide? */
    int path[SLIDE_MOST][2], ms[SLIDE_MOST], n;
    double due; int times;             /* a held key acts again */
    int ax, ay, axis, wait, wx, wy; double wt;     /* the space bar: from where, which way, the place that waits */
} key_finger;
typedef struct keys {
    word_store words;
    word_hand hands[2], hand;           /* where he lands on an upright page and on a turned one; hand: the one in use. Its own place in `hands` is old until it is saved or turned */
    char file[256];
    key_finger f;
    key_map map, drawn;
    int kind, page, shift, ctrl, drawn_line, whole; /* whole: draw all of it */
    box pressed, drawn_pressed;         /* the key under the finger; empty: none */
    /* the text before the cursor, as it will be when everything we said is done */
    char before[BEFORE_MOST + 1], late[BEFORE_MOST + 1];
    int have, more, inside, lost, is_late, late_inside; /* more: there is text before that; inside: a letter follows; lost: the cursor went where we cannot follow */
    unsigned said[16]; int says; double said_at; /* how the text looked after each change; an app that is slow shows us an older one */
    word_tap tap[WORD_LONG]; int taps;
    /* the quick row and the last word */
    int row, cells, sure, space, last;  /* space: the last letter is a space we put in ourselves, as behind every slid word; last: the letter he typed just now, 0: he did something else */
    char cell[3][2 * WORD_ROOM];
    struct { int on, n; char lead[2], sep[2], typed[2 * WORD_ROOM]; } done; /* the word just put in: one delete takes all n letters. typed: what he had typed, if we corrected it */
    struct { int by, n, slid, chose; char s[2 * WORD_ROOM], from[2 * WORD_ROOM], prev[WORD_ROOM]; word_tap tap[WORD_LONG]; } use; /* what will be learned if he goes on. from: what he typed, or what
                                           his slide (slid) was read as; chose: he wanted s in the place of another word; prev: the word before, "": not known */
    int gone;                           /* where that word was just taken out, as place_of(): what he writes there now is what he wanted. 0: nowhere */
    double now, save;
    int shut;                      /* it was put away: before it shows again it looks into its file */
    key_out *out, spill; int outs, missed; /* missed: changes that did not fit into out: must stay 0 */
} keys;

int    keys_open(keys *, const char *word_dir);
void   keys_close(keys *);
void   keys_show(keys *, int kind, const char *before, const char *after);
int    keys_touch(keys *, touch_raw, key_out out[8]);
int    keys_time(keys *, double now, key_out out[8]);
double keys_next(const keys *);                  /* when keys_time wants to be called; 1e18: never */
int    keys_top(const keys *);
void   keys_turn(keys *, int turned);            /* the page lies this way now: the same keys in their other places. All places, also those of the fingers, are counted as he holds the Kindle */
box    keys_box(const keys *);                   /* for touch_rules.keys */
void   keys_hide(keys *);
int    keys_save(keys *);                        /* writes what was learned now; 0: it could not */
void   keys_forget(keys *, const char *word);    /* takes a learned word out, as if its line were deleted in the file */
box    keys_draw(keys *, paper *);               /* look.c, in the colours of kit_now(). Returns what changed */
void   keys_again(keys *);                       /* the picture is gone: the next keys_draw draws everything */

/* ---- between the files of this folder ---- */
void   fingers_feed(keys *, touch_raw);          /* fingers.c: what the fingers do ... */
double fingers_next(const keys *);
void   fingers_turn(keys *, double now);
void   fingers_drop(keys *);
void   keys_press(keys *, int code, int x, int y, int slow, int twin); /* ... and keys.c: what that means. code: the key as it was at the landing, x, y: the place */
int    keys_slid(keys *);                        /* 1: it was a word */
void   keys_held(keys *, int code);
void   keys_delete(keys *, int times);           /* times: 0 a tap, else how often it was repeated */
void   keys_moved(keys *, int dx, int dy);
#endif
