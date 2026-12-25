/* sketch.h: the Sketch app. A list of drawings, and one drawing that is open. Everything it knows is in `struct sketch`.
 *   sketch.c  what he does: fingers, saving, coming back      draw.c  what he sees, and where it is      files.c  the trash, shared pictures, copies that found no room
 *   canvas.c  the dots, the pen, the steps back      store.c  the files */
#ifndef SKETCH_H
#define SKETCH_H
#include "app.h"
#include "canvas.h"
#include "store.h"

enum { MOST = 500,                                   /* drawings in the list; of more the oldest are missing */
       BAR = 104,                                    /* the tools of an open drawing; the canvas lies under them */
       ASIDE = 4 * 48, LOWER = 8 * 48,               /* on a turned page: so far from the left the drawing begins, and so far it goes up to show its end. Whole squares: they stay where they are on it */
       TOP = 216, LINE_H = 58,                       /* the list lies under the header as in Notes; a line that tells him something */
       PIC_W = 272, PIC_H = 341, HUNG_TOP = 72, HUNG_H = 468, HUNG = 18, /* the drawings hang on the wall: how large, how far from the nail, from one row to the next; so many are kept in memory */
       EDGE = 28,                                    /* a finger that lands so near to the side draws nothing: it is a thumb that holds the Kindle */
       TAP_DOTS = 30,                                /* a finger that moves less than this on a button is a tap, however long it was down */
       SAVE_MS = 2000, AGAIN_MS = 10000, LINE_MS = 8000, UNDO_MS = 10000, FILM_MS = 300,
#ifndef SKETCH_PACE
#define SKETCH_PACE 50
#endif
       PACE_MS = SKETCH_PACE };                      /* while a line is drawn, the display is given news at most this often: it can hold 8 refreshes under way, and a refresh of a moving line takes 120 to 410 ms */
enum { LIST, DRAW };
enum { BAR_BACK, BAR_FINE, BAR_PEN, BAR_MARKER, BAR_ERASER, BAR_UNDO, BAR_REDO, BAR_MORE, BAR_END, BAR_PARTS }; /* BAR_END: to the other end of the drawing, only on a turned page */
enum { HIT_NONE, HIT_BACK, HIT_NEW, HIT_BAR, HIT_ROW, HIT_MENU, HIT_UNDO_REMOVE, HIT_CANVAS, HIT_YES, HIT_NO };
enum { ITEM_CLEAR, ITEM_SHARE, ITEM_SQUARES, ITEM_REMOVE };

typedef struct {
    ink_app *a;
    char dir[200], own[200], own_settings[220], trash[200];             /* the drawings; what is only ours: settings, shared pictures, copies that found no room; the trash of the whole Kindle */
    int page, turned;                                /* LIST or DRAW; the page lay sideways when it was shown last */
    canvas *c; store st; uint8_t *scratch;           /* scratch: the dots of another drawing, for a copy, a picture to share, the old Sketch's pictures */
    store_item item[MOST]; int many;                 /* -1: the folder cannot be read */
    char line[120]; double line_until;               /* what he should know; 0: until it is no longer true */
    char gone[STORE_NAME]; double gone_until;        /* the drawing that went to the trash just now, and until when he can get it back */
    struct { char file[STORE_NAME]; long long time, used; uint8_t *dots; } hung[HUNG]; long long uses; /* their pictures, the oldest one makes room */
    int importing;                                   /* pictures of the old Sketch are still to be copied */

    char file[STORE_NAME]; long long time; unsigned flags; /* the open drawing */
    int there, unsaved, kept, list_place; double unsaved_since;                               /* its file is on the drive; a change is not in it; a copy lies in our own folder */
    int tool, squares, could;                        /* the pen; the squared paper; what the arrows showed: CAN_UNDO | CAN_REDO */
    int low;                                         /* on a turned page he sees the lower end of the drawing */
    int pen, ignore, last_x, last_y, down_x, down_y;                 /* a line is drawn (a finger rests on the canvas); the finger that is down draws nothing; where it is on the canvas; where it landed on the page */
    double film_until, save_at, flushed, pace_at;     /* the fast look ends; saving; the display was told last; when it may be told again */
    box pending;                                     /* what was drawn since, as the page counts it */

    int menu_n, menu_row; const char *menu_name[3]; kit_menu menu; /* the menu beside one thing: menu_row of the list, or -1 for the bar's More */
    int asks;                                        /* instead of the menu, and menu_n stays: whether to remove it */
} sketch;

/* draw.c */
void  sketch_draw(ink_app *, paper *, box part);
void  sketch_strip(ink_app *, paper *, int from, int to);
int   sketch_hit(sketch *, int x, int y, int row, box *dark, int *which); /* HIT_...; which: the row, the part of the bar, or the item of the menu */
box   sketch_window(const sketch *);                 /* where the list lies */
int   sketch_rows(const sketch *);                   /* how long it is */
box   row_box(const sketch *, int i);                /* of the list, on the paper */
box   bar_box(const sketch *, int part);
box   canvas_lies(const sketch *);                   /* the whole drawing, as the page counts it: a turned page is too low for all of it */
box   canvas_seen(const sketch *);                   /* what he sees of it */
box   words_box(const sketch *);                     /* what he should know, on a drawing */
box   menu_covers(const sketch *);                    /* the page around the menu, the thing it is for included */

/* files.c */
int   trash_put(const char *trash, const char *dir, const char *const *file, int n); /* the trash of the whole Kindle, from ink/apps/notes/files.c: how many are no longer in dir */
int   trash_back(const sketch *, const char *file, uint8_t *work, size_t room);      /* 1: it is in its folder again */
int   share_picture(sketch *, const uint8_t *dots, long long when);                  /* 1: Ink has the picture */
int   spare_copy(sketch *);                           /* the drive is full: the open drawing as a copy in our own folder. 1: it is safe there */
void  spare_drop(sketch *);
int   spare_load(sketch *, const char *file, store_item *); /* onto the canvas, if a whole copy of this drawing still waits */
int   spare_back(sketch *);                           /* copies of before become drawings again. Gives how many still wait */

extern const ink_calls sketch_calls;
int   sketch_start(sketch *, ink_app *);
#endif
