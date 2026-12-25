/* plug.h: how a sheet (Control Panel, Glance, Ask) is plugged into Ink. It lies over the page, gets every gesture while it is open, and draws only
 * when it is asked to. Ink opens and closes it, and puts the page back. Closing always works, whatever the sheet does: up, Home, or a tap beside it. */
#ifndef INK_PLUG_H
#define INK_PLUG_H
#include "../glass/glass.h"
#include "../touch/touch.h"
#include "../app/wire.h"
#include "kit.h"

enum { SHEET_MOVES = -1 /* it stays, and what changed is moving */, SHEET_STAYS, SHEET_CLOSES, SHEET_SLEEP, SHEET_DARK /* the other look, the sheet stays */, SHEET_SHOT, SHEET_CLEAN, SHEET_TURN, SHEET_NETWORKS /* the networks: the app wifi; these close it first */, SHEET_NORMAL /* from ultra to the normal saver, and the app he wanted opens */, SHEET_STOCK = 10, SHEET_RESTART = 11, SHEET_OFF = 12, SHEET_INKWELL = 14 }; /* from 10 on: the codes own-init knows */
typedef struct {
    void *me;
    int    opens;                                        /* the gesture that opens it: PANEL, GLANCE ... */
    box    (*open)(void *me, double now, int turn);      /* where it lies, on a page WIRE_W wide: on a turned page Ink puts it in the middle. An empty box: not now. turn: KIT_ON, KIT_FREE or KIT_NOT: is the page turned, can it be */
    void   (*draw)(void *me, paper *screen, box part);   /* only `part` can be hit */
    int    (*touch)(void *me, const gesture *, box *changed);
    int    (*turn)(void *me, double now, box *changed);  /* may be 0, like the two below */
    double (*next)(void *me);                            /* when it wants its turn; 1e18: never */
    void   (*closed)(void *me);
    /* a sheet that grows, and one that he can type in */
    box    (*at)(void *me);                              /* where it lies now; it may only have grown */
    int    (*writes)(void *me, char *before, char *after); /* the keyboard shall be there, and this stands around the cursor (WIRE_TEXT / 2 bytes each; 0: only asked whether). The sheet ends above wire_keys_top() then */
    int    (*typed)(void *me, const wire *, box *changed); /* TYPED, as an app gets it */
    struct roll *(*rolls)(void *me);                     /* the paper in it that scrolls, 0: none. The wheel of a mouse moves it; the sheet shows it as it does under a finger (turn, next) */
} sheet;
#endif
