/* ink.h: Ink itself. One program, one thread, one loop (ink.c), and all it knows is in `struct ink`.
 *   ink.c   the loop: fingers, sheets, press, old apps, sleep     apps.c  starting, listening to and ending apps
 *   view.c  puts the screen together                              roll.c  a paper that scrolls
 *   turn.c  a page that lies sideways                         typing.c  the keyboard
 *   ask.c   "Restart now?"                             panel.c  the Control Panel
 *   zoom.c   a pinch that he sees                  ring.c  alarms and timers   power.c  battery saver, charging limit
 *   share.c   the clipboard, "Share" and the line to the computer           sonnet.c  "Ask"
 *   sight.c  two fingers up: what he looks at goes to the computer
 *   mouse.c  the mouse of his computer: a finger with an arrow
 *   near.c  Web without a computer
 *   half.c  an app and its half on the computer       film.c  a film that plays in a page
 *   look.c  what Ink draws itself                  plug.h  how the sheets are plugged in
 *   host    the world outside: kindle.c, or sim.c on the Mac      starter.c  starts Ink again when it crashed */
#ifndef INK_INK_H
#define INK_INK_H
#include <poll.h>
#include <stdio.h>
#include <sys/types.h>
#include "../app/wire.h"
#include "look.h"
#include "ask.h"
#include "plug.h"
#include "roll.h"
#include "typing.h"
#include "mouse.h"
#include "share.h"
#include "sonnet.h"
#include "power.h"
#include "ring.h"
#include "film.h"
#include "half.h"
#include "near.h"
#include "sight.h"

enum { APPS = 12, GUESTS = 4, SHEETS = 4, BAND = 64 };
enum {
    PATIENCE = 10000,    /* ms: an app that has not answered for so long is ended */
    BYE_MS = 3000,       /* when Ink ends: so long the apps may take to save. It goes on as soon as all have */
    QUIT_MS = 2000,      /* so long it has for its last words */
    SHOW_MS = 80,        /* an app he comes back to may paint what is new, so that the glass changes only once */
    READS_MS = 14,       /* so long after it was asked to the display reads a picture */
    FIRST_MS = 150,      /* the same for the rows of a new page */
    NAME_MS = 600,       /* an app that starts slower than this shows its name meanwhile */
    GUARD_MS = 200,      /* a finger that lands so soon after a new page meant the old one: nobody reacts that fast */
    REPEAT_MS = 400, REPEAT_DOTS = 60, /* on the same spot (5 mm) longer: it is an impatient repeat */
    WOKE_MS = 1500,      /* the press that woke the Kindle may arrive so late: it is no new press */
    MEMORY_MS = 30000, LOW_KB = 60 << 10, /* a guess, to be measured with real apps */
    FLOOD = 1000,        /* messages a second; a film needs 21 */
    PEN_DEAD = 12, PEN_TOGETHER = 30, /* an app that draws (CAN pen): a finger that moves this far (dots) draws, and it may draw after this long (ms). Guesses: his hand decides */
};

/* What Ink needs from the outside. */
enum { EVENT_NONE, EVENT_FINGER, EVENT_LOST, EVENT_POWER, EVENT_TEXT, EVENT_OVER };
typedef struct { int what; touch_raw finger; char text[64]; } event;
typedef struct {
    void *me;
    int    (*take)(void *me, glass_out *);        /* takes the screen; 0: fine */
    void   (*let_go)(void *me);                   /* gives it away, for an old app. The fingers are read by both: nobody owns them, and Ink then ignores them */
    int    (*wait)(void *me, struct pollfd *, int most); /* what to wait for */
    int    (*next)(void *me, event *);            /* the next thing that happened, EVENT_NONE at the end */
    double (*now)(void *me);
    long   (*room)(void *me);                     /* KB of memory that are free */
    int    (*degrees)(void *me);                  /* how warm the display is */
    int    (*awake)(void *me);                    /* 1: it hangs on the cable, so it does not fall asleep by itself */
    void   (*sleep)(void *me);                    /* comes back when the power button has woken it */
    void   (*shot)(void *me, const paper *page);
} host;
typedef struct {
    const char *socket, *apps, *places, *home;    /* the socket; the list of apps (apps.txt explains it); the folder for their places; which app is Home */
    int again;                                    /* Ink crashed: the apps of before will be here in a moment */
    const char *old_turned, *old_dark;            /* files that are there while Rotate and dark mode are on: the old apps read them and may change them. 0: there are none */
    const char *old_shown;                        /* a file that an old app leaves on a dark page when it has written into the frame buffer what is on the glass (the display turns its dots). 0: none does */
    int dark; void (*darken)(void *me, int on);   /* the look at the start; tells the world outside that it changed (may be 0) */
    const char *clip, *line, *files; int port;    /* share.c: the clipboard, a file in memory; the folder for the line's notes; where files from the computer go; 0 for any: without. port: 0 the usual one */
    const char *near[3];                          /* Web without a computer (near.c): its program, its image, its own folder. The first 0: there is none */
    const char *words;                            /* the folder with words.txt; 0: a keyboard without words */
    int pulses;                                   /* our own waveforms, for glass_open(): 0 none */
    sheet sheets[SHEETS];
    const char *ring_file, *power_file;           /* what is due, and the battery settings: small files that survive a restart. ring.h, power.h */
    power_world hw;                               /* the clock of the world, the battery, the charger and the light: power.h */
    int no_power;                                 /* 1: sleep, restart and what else ends Ink belong to somebody else (a trial) */
    FILE *log;
} settings;

enum { FREE, STARTING, OPEN, LEAVING, KEPT };     /* KEPT: ended because memory was short. Its card is still there, and a tap starts it at its place */
typedef struct {
    int state;
    char name[32];
    pid_t pid;
    int sock, memory;                             /* its line; its pages and its ring */
    wire_in in;
    int page, turned, fresh, is_new, leaves;              /* the page to show, -1 none yet; that page lies sideways; it has not answered SHOW; it was never shown; he will find another page than the one that is kept */
    uint8_t look[WIRE_H / BAND + 1], paper_look[WIRE_RING / BAND + 1];
    box calms;                                    /* it was shown in black and white while it moved, and rests now: its greys come with the next page */
    roll paper;
    box twice[2];                                 /* here a second tap counts as one double tap (CAN) */
    box keys_free; int keys_opens;                /* CAN: a tap here closes the keyboard; a tap in the lowest rows opens it (more: that) */
    box zooms;                                    /* the part of its page that two fingers make larger or smaller (CAN) */
    int can;                                      /* CAN */
    box cover, cover_next;                        /* the box of the page that lies over the paper; the one that comes with the next FRAME */
    int goal, told, saved, keep, placed, whole, before; /* where it was told that its paper is going, -1: it rests; the place it knows; HIDE is answered; becomes KEPT; it started with a place; its page was once on the glass; the app that opened it */
    struct { int kind, at; char text[WIRE_TEXT]; } typed; /* the keyboard it wants, 0 none; what stands around the cursor, which is after `at` bytes */
    int half, unsaid;                             /* the channel on which it speaks with its half on the computer, 0: none; a message was lost (half.c) */
    int unheard;                                  /* so many MOVED it may not have read yet: where it goes meanwhile it could not know of them */
    int steps;                                    /* so many steps of his finger were sent since it last said anything */
    int more, clip;                               /* it wants every gesture (HELLO); the clipboard it knows (share.copies) */
    double since, asked, used, second; int heard; /* started or told to quit; the oldest question without an answer (0: none); last seen by him; messages in this second */
} app;

typedef struct ink {
    host h;
    settings set;
    glass_out out; glass glass;
    int sideways;                                 /* Rotate is on, for all apps */
    int turned;                                   /* what he sees lies sideways: `screen`, all places and all fingers are counted as he holds the Kindle. Only view_show() changes it */
    touch touch; touch_rules rules;
    app apps[APPS];
    int order[APPS], many;                        /* the open apps, the one used last first, without Home */
    int wants;                                    /* he wants this app again, but it is still saving: then it starts anew. -1: none */
    int front, code;                              /* -1: none; what Ink ends with, -1: it goes on */
    int door;
    struct { int sock; wire_in in; double since; } guests[GUESTS]; /* connected, but they have not said who they are */
    double due, came, went; long turns;           /* the front's page waits to be shown, until then at most (0: it is on the glass); when a page came up; when he went there, 0: long ago */
    int cards, cards_page;
    ask ask; sheet question; char barred[32];     /* an app wants the Kindle to restart; or ultra bars this app */
    sheet *sheet; box sheet_at;                   /* its place as it counts it itself: sheet_box() */
    struct { box at, last; int id; double since, until; int block; } press; /* what is dark under his finger (empty: nothing); what was dark last; the number of the last DOWN, 0: that finger has gone; dark since; until, 0: as long as he presses; 1: a button lies there, 2: the block of a row; it keeps its shape */
    int presses, dark, shot_waits;                /* shot_waits: a picture as soon as the page is whole again */
    struct { double landed; int x, y, tapped_x, tapped_y, stops, rolls, waits, holds, at_top, swiped, asks; gesture down; } finger; /* swiped: a swipe brought this page, no tap since; asks: it landed as `down`, at a side, and the app does not know yet. */ /* waits: he drags a paper on which something lies: it moves as soon as the app has taken that away; at_top: the paper stood at its top when he began; stops: it stopped the paper; rolls: it moves the paper; holds: it rested first, so what it does now is for the app */
    struct { enum { ZOOM_NO, ZOOM_MOVES, ZOOM_ENDS, ZOOM_WAITS } is; box at; int x, y, x0, y0, fresh, id; double scale, next, until; } zoom; /* zoom.c. ENDS: the app does not know yet that the fingers have gone; WAITS: its next page is the sharp one. x0, y0: what lay here lies at x, y now */
    pid_t old;                                    /* an old app has the screen */
    int old_from;                                 /* the app that opened it, -1: none */
    typing typing;
    mouse mouse;
    share share;
    sonnet sonnet;
    sight sight;
    power power; ring ring;
    film film;
    struct { int fd, lost; } half[LINE_CHANNELS]; /* a long message for an app, of which more is to come */
    near near;
    int night, falls, fell, back_to, home_falls; double night_at, falls_at, woke, /* falls: so many strips of the picture for the night are on the glass */ active, memory_at, home_at, warm_at;
    uint8_t screen[WIRE_PAGE];                    /* what he should see */
    uint8_t on_glass[WIRE_PAGE];                  /* the same as dots of the glass, if it is turned */
    uint8_t held[WIRE_PAGE];                      /* what he saw when he began to pinch */
    uint8_t work[WIRE_PAGE];                      /* a page before it is made small */
    uint8_t card[APPS][CARD_W * CARD_H];          /* only of apps that are KEPT */
} ink;

int  ink_open(ink *, const host *, const settings *);
int  ink_turn(ink *);                             /* waits for something and answers it. -1, or the code to end with */
void ink_close(ink *);
double ink_now(ink *);
void ink_log(ink *, const char *what, const char *name, long number);
void ink_dark(ink *, int on);
void ink_sideways(ink *, int on);              /* Rotate is on or off from now, and stays so when Ink ends */
int    ink_rotates(ink *);                      /* the switch Rotate. 1: the page he sees turns */
void ink_pressed(ink *, const app *, const wire *);
void ink_sheet(ink *, sheet *);                   /* this sheet comes over the page */
void ink_sheet_typed(ink *, const wire *);        /* what he typed is for the open sheet */
void ink_finger(ink *, const touch_raw *, double now); /* a finger did this; 0: only time went on, until now */
void ink_gesture(ink *, const gesture *);
void ink_finger_ends(ink *);                      /* a finger that is still down belonged to the page before: that page hears its end, and the next one nothing of it */
int  ink_rolls(const app *, int x, int y);        /* a finger here would move its paper */
void ink_asks(ink *, int system);                 /* one of WIRE_RESTART ...: he has to say yes */
static inline paper ink_paper(const ink *k, uint8_t *px) { box all = wire_page(k->turned); return (paper){px, all.w, all.h, wire_stride(k->turned), all}; } /* these dots as a page of the shape he sees now */
box  ink_answered(ink *, box changed);            /* after a tap this change is the answer: the dark thing becomes light together with it. The box to show */

/* apps.c */
void ink_bars(ink *, const char *app);            /* ultra bars it: he is asked whether the normal saver will do */
void apps_open(ink *, const char *name);          /* from the list, whatever state it is in */
void apps_go(ink *, int i, int settle);           /* to the front. settle: it is now the one used last */
void apps_home(ink *);
void apps_settle(ink *, int i);
void apps_say(ink *, int i, wire m);
void apps_give(ink *, int i, wire m, int fd);     /* the same, with a file */
void apps_ask(ink *, int i, wire m);              /* the same, and it has to answer */
void apps_show(ink *, int i);                     /* he sees it now, in this look */
void apps_quit(ink *, int i, int keep);
void apps_from(ink *, int i);                     /* app i has opened the one in front: Back leads to it */
void apps_moved(ink *, int i);                    /* it hears where its paper rests, if it does not know */
void apps_behind(ink *, int i);                   /* he no longer sees it: it hears where its paper stopped, and HIDE */
int  apps_unsaved(const ink *);                   /* does one that he has left still write down what he did? */
void apps_leave(ink *, int i);                    /* back from it: to the app that opened it, or Home */
int  apps_wait(ink *, struct pollfd *, int most);
void apps_hear(ink *, const struct pollfd *, int n);
void apps_reap(ink *);
void apps_look(ink *, double now);                /* patience, memory */
double apps_next(ink *);

static inline int apps_scrolls(const app *a) { return a->paper.window.h && wire_lies(a->paper.window) == a->turned; } /* a paper scrolls in its page. After a turn the new paper comes before the page it belongs to */
static inline int apps_lies(const ink *k, const app *a) { return k->sideways && a->can & WIRE_TURN; } /* would its page lie sideways now? Rotate is one switch for all apps; what cannot turn stays upright */

/* zoom.c */
void   zoom_finger(ink *, const gesture *);       /* a pinch in the app in front, before the app hears of it */
void   zoom_hears(ink *, int id);                 /* PONG */
int    zoom_page(ink *);                          /* the app in front has a new page. 0: he does not see it yet */
void   zoom_off(ink *);                           /* the page is shown anew anyway */
void   zoom_turn(ink *, double now);
double zoom_next(const ink *);
int    zoom_row(const ink *, int y);              /* for view.c */
void   zoom_rows(const ink *, int y0, int y1, uint8_t *screen);

/* view.c */
#define WHOLE ((box){0, 0, WIRE_H, WIRE_H})       /* all of it, whichever way it lies */
enum { VIEW_RESTS, VIEW_COMES, VIEW_MOVES, VIEW_PRESS, VIEW_ARROW }; /* COMES: the whole screen, new. What will move on it moves after that */
void view_show(ink *, box, int how);              /* puts these rows together and hands the box to the glass */
void view_strip(ink *, int i, int n);             /* strip i of n of a page that comes from the top down */
void view_again(ink *, box);                      /* the same once more, because the arrow of the mouse has come or gone */
double view_stands(const ink *, box);             /* when everything the display does here may be done; 0: it is */
void view_bare(ink *);                            /* `screen` becomes the page without a sheet over it: only for a copy of Ink that ends soon */
int  view_write(const ink *, const char *path);   /* `screen` as a PNG file. 0: done */
void view_keep(ink *, int i);                     /* its card, before it ends */
box  view_card(const ink *, int n);               /* where the n-th card on this page lies */
int  view_aside(const ink *);                     /* so far to the right a sheet lies on a turned page */
box  turn_page(const uint8_t *page, uint8_t *glass, box); /* turn.c: this part, and where it lies on the glass */
#endif
