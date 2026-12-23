/* web.h: the Web app. Chrome on his computer draws the pages (companion/SPEC.md); here they are shown, and his fingers and his typing go back.
 *   web.c    what he does: fingers, typing, coming and going; and the clock          says.c   what the computer says, and what it means for the page
 *   page.c   the rows of the page that are here, and how the page lies on the glass   draw.c   what he sees
 *   favs.c   the favourites     shelf.c  the page without a computer                  link.c   the line itself
 *
 * A page that scrolls is Ink's paper, so it moves as everywhere else. Ink wants rows ahead of his finger. Most of them are here already, for the computer sends rows ahead while he
 * reads; when some are missing while he moves, the computer goes there (`scroll`). When the paper rests, it goes to the same place, and its next picture shows how the page really is.
 *
 * Three ways to count rows:   y      of the glass, and of the computer's view (both 1448 high)
 *                             row    of the page as the computer knows it: y + the page's first row he sees (`place` in Ink; `at.p` in the picture that is here)
 *                             paper  of Ink's paper: row - page_top(), because bars that stay cover the first rows and are no part of what scrolls */
#ifndef WEB_H
#define WEB_H
#include "app.h"
#include "../../text/text.h"
#include "link.h"

enum { BAR_H = 104, STRIP = 40, FOLD = 60,          /* our bar, over the page; a tap in its first rows puts it away; hidden, a tap in the first 60 rows, in the middle third, brings it */
       EDGE = 120,                                  /* a tap so near to the upper or lower edge is a page up or down */
       STORE = 16384,                               /* rows of the page that are kept */
       BOXES = 80, WORDS_MOST = 16384, SHELF = 200, NAME = 256,
       MARGIN = 56 };
enum { RETRY = 5000, SILENT = 10000, DOUBT = 5000,  /* ms: a new try to connect; no answer at all: the computer has gone; a touch without an answer: is it still there? */
       MOVES = 120, MOVES_MOST = 4000,              /* a finger that is no tap by then moves the paper; so long at most without a word from Ink */
       FETCH = 2000,                                /* a `scroll` without an answer is said again */
       SHOWN = 145,                                 /* the display takes a picture in so long: no quicker */
       NOTE = 5000, SHORT_NOTE = 1500, PINCH = 2600 };
enum { PAGE, FAVS, OFFLINE };                       /* what he sees */
enum { KEYS_NONE, KEYS_ADDRESS, KEYS_FIELD };       /* what he types: an address, or into a field of the page */
enum { SEL_NONE, SEL_HOLDS, SEL_MENU };             /* words or a link he chose: his finger still holds; the menu is open */
enum { DO_COPY, DO_ASK, DO_SHARE, DO_OPEN, DO_COPY_LINK, DO_PASTE, DOINGS };

typedef struct { int v, p, l, t, b; } place;        /* `place V P L T B`. l 0: nothing scrolls here as a paper */
typedef struct { int ok, n, x, y, h, l, r, px; } caret;/* where the cursor of the page's field stands in a picture, and how many of our keys that picture has */

typedef struct {
    ink_app *a;
    web_link l;
    double last_try, next_try, heard, looked, asked; /* looked: an answer to `look` is due since then; asked: to a touch */
    char reason[200];                               /* the computer said no, and why */

    int shows, have, fresh;                         /* there is a picture; it is newer than the one on the disk */
    uint8_t view[VIEW_H * ROW_BYTES];               /* the newest picture, one bit a dot */
    uint8_t row[STORE][ROW_BYTES]; int row_is[STORE];/* rows of the page, each at its number % STORE; -1: none */
    place at, next; int next_is;                    /* of the picture in `view`; what came for the picture that comes */
    int told, waits; double waits_since;            /* where the computer stands or goes; the row it was sent to and has not reached yet, -1: none */
    int want_from, want_to, enough;                 /* rows Ink waits for (0, 0: none); enough: show it as it is, there is nothing more */
    double down_at; int moving;                     /* a finger is on the page, since; it moves the paper */
    int stand_t, stand_b;                           /* rows that stand still when something in the page moves (`still`) */
    int back, forward, canread, video, zoom25, loading, scale;
    char url[LINK_LINE], title[LINK_LINE];
    box laid; int laid_rows, lay_later;             /* the paper as Ink knows it; it has to change, when his finger has gone */
    int lift;                                       /* where nothing scrolls: so much higher the page stands, for a field that would lie under the keyboard */
    int from_v, from_row;                           /* of the rows for later that come */
    int bar;
    int shown, owes; double shown_at;               /* the picture we have to say `shown` for */

    struct { int on, x, y, d, a, sent_d, sent_a, waits, ends, base_d, base_a, next_d, next_a, came; double since; } drag; /* where nothing is a paper: a map, a page he has zoomed into. d down, a aside, base: what `view` has moved already */
    double pinch;                                   /* his two fingers have gone, and the sharp picture is not here yet: until then */

    int keys, kind, focus, focus_news;              /* news: 1 a field got the focus, -1 none has it */
    int focus_kind;
    text line;                                      /* the address; or what he has typed into the field since it opened, for the word finder only */
    char typed[2048];
    caret spot, spot_new; int spot_came, keys_sent;
    struct { int n; char s[8]; } due[64]; int dues; /* letters he typed that no picture has yet. s "": something only the computer can show */
    box echo;                                       /* where our own letters stand, in rows of the page */
    text_clip clip, out; char *work; int work_room;

    struct { int is, x, y, lifted, asks, again, boxes; box box[BOXES]; char link[LINK_LINE]; } sel; /* boxes in rows of the page. asks: an answer is on its way; again: his finger is at x, y now, ask for that, too */
    struct { char *text[3]; int n[3], here; } quote;/* the words, before and after them */
    int doing[3], doings, act; const char *tool[3]; kit_menu menu; /* act: tapped, but the words are not here yet; -1: nothing */
    char note[400]; double note_until;
    box over;                                       /* what lies over the page: the menu, a note */

    char shelf[SHELF][NAME]; int saved;             /* the articles he kept as books, the newest first */
} web;

/* web.c */
double now_ms(void);
void   tell(web *, const char *fmt, ...) __attribute__((format(printf, 2, 3))); /* something he did: the computer should answer */
void   note(web *, const char *text, int ms);       /* a line that goes by itself, or with his next touch */
void   keys_open(web *, int which);
void   keys_away(web *);
void   echo_new(web *);                            /* he has typed, or a picture has some of it */
void   menu_open(web *);                            /* the words are known: the menu, when his finger has gone */
void   sel_off(web *);                             /* nothing is chosen any more */
void   act(web *);                                  /* what he tapped in the menu, once its words are here */
void   offline(web *);
void   shows(web *, int what);
extern const ink_calls web_calls;

/* page.c */
int    scrolls(const web *);                        /* the page is a paper now */
int    page_top(const web *), page_low(const web *);/* the rows of the glass between which it scrolls */
int    page_first(const web *);                     /* the page's row at the top of the glass */
int    page_place(const web *);                     /* the row the computer has to stand at for what he sees */
int    page_y(const web *, int y);                  /* a place on the glass, as the computer counts */
void   page_lay(web *, int go, int all);            /* tells Ink how the paper is now. go: a row of the page, or INK_STAY; all: every row looks different */
void   page_new(web *);                             /* another page, or it lies in another way: all of it anew */
void   page_change(web *, box);                     /* in rows of the page: this part looks different */
void   page_reveal(web *, int row, int h);          /* he shall see these rows, also above the keyboard */
int    page_stands(const web *, int y);             /* this row of the view goes along with no finger */
void   page_settle(web *);                          /* the paper rests: the computer goes to the same place */
void   page_fetch(web *);                           /* rows are missing while he moves */
void   page_picture(web *);                         /* a picture has come (link.dots) */
void   page_place_came(web *);                      /* a place without a picture */
void   page_rows_came(web *, int v, int row);       /* rows for later */
int    page_has(const web *, int from, int to);
void   page_forget(web *);
const uint8_t *page_row(const web *, int row);      /* 0: it is not here */

/* says.c */
void   web_hears(web *);
void   web_lost(web *, int again);
void   web_try(web *);

/* draw.c */
void   web_draw(ink_app *, paper *, box part);
void   web_strip(ink_app *, paper *, int from, int to);
enum { HIT_NONE, HIT_PAGE, HIT_FOLD, HIT_BACK, HIT_FORWARD, HIT_ADDRESS, HIT_RELOAD, HIT_SAVE, HIT_ZOOM, HIT_COMPUTER, HIT_MENU, HIT_FAV, HIT_TRY, HIT_ROW, HIT_LEAVE };
int    web_hit(web *, int x, int y, int row, box *dark, int *which);
box    note_box(const web *);
kit_field address_field(const web *);
box    menu_covers(const web *);
box    echo_box(web *);                             /* where the letters that are not in the picture yet belong */

/* favs.c */
#define START "start.html"                          /* the address the computer gives to its start page */
const char *favs_at(int x, int y, box *dark);
void   favs_draw(paper *);

/* shelf.c */
enum { SHELF_TOP = 420 };
void   shelf_read(web *);
void   shelf_add(web *, const char *name);
void   shelf_open(web *, int i);
void   shelf_title(const char *name, char *out, int room);
void   last_save(web *), last_load(web *);
#endif
