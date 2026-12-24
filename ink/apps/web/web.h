/* web.h: the Web app. Chrome on his computer draws the pages (host/web; what the two say to each other: host/web/PROTOCOL.md). Here they are shown, and his fingers and his typing go back.
 *   web.c    what he does, coming and going, the clock      says.c   what the computer says
 *   page.c   how the page lies on the glass, and moves      hand.c   fingers on what Ink does not move for us
 *   field.c  typing                                         draw.c   what he sees, and where things are
 *   film.c   a film in the page      store.c  the rows of the page    favs.c  the favourites    shelf.c  what is there without a computer
 *
 * The page is a paper of rows, as wide as the glass or wider. `y` is its row at the top of the glass and `x` its dot at the left, always; what stands in front of it does not count.
 * Most pages are Ink's paper, so they move as everywhere else: then `laid` is the part of the glass where it scrolls, and row r of the page is row r - laid.y - shift there (shift: what came in above
 * while he was on the way, and Ink does not know yet). What Ink cannot do we do ourselves (hand.c): a page that lies sideways or is wider than the glass, something small that stands in front of it, a list in it, a film. */
#ifndef WEB_H
#define WEB_H
#include "app.h"
#include "../../text/text.h"
#include "../../core/coast.h"
#include "store.h"

enum { BAR_H = 104, STRIP = 40, FOLD = 60,          /* our bar, over the page; a tap in its first rows puts it away; hidden, a tap in the first 60 rows, in the middle third, brings it */
       LINE_H = 20,                                 /* without the bar: so much at the top of the glass belongs to the line that says how much of a page is here, while one is on its way */
       EDGE = 120, OVERLAP = 80,                    /* a tap so near to the upper or lower edge is a page up or down; so much of the page stays in sight */
       STEP = 143,                                  /* ms from one picture to the next while the page moves: as Ink's own paper */
       BOXES = 80, URL = 4096, NAME = 256, SHELF = 200, WORDS_MOST = 60000, READS_MOST = 100000, OVERS = 32, SAID_MOST = 400, NOTE_LINES = 4,
       MARGIN = 56 };
enum { RETRY = 5000, SILENT = 10000,                /* ms: he is told nothing for so long: we ask again; there is nobody */
       AGAIN = 1000,                                /* rows that he sees and that do not come are asked for again */
       LOST = 3,                                    /* after so many times it is something else */
       READY = 200, PINCH = 2600,                   /* a new page comes at once with all that he sees of it, or with what is there after so long; the same after his two fingers (Ink waits 3 s) */
       PRESSED = 120,                               /* a tap near the edge: so long we wait to hear whether something lies there */
       ECHO = 250,                                  /* what he typed is in the page now, but its rows are not here yet: so long our own letters stay */
       NOTE = 5000, SHORT_NOTE = 1500,
       WHY = 1000,                                  /* he looks at white for so long: he is told why */
       READING = 10000,                             /* so long the words of the page may take; Ink waits 15 s for what we send */
       SEL_STEP = 40 };                             /* ms: so often the computer hears where a finger is that marks words */
enum { PAGE, FAVS, OFFLINE, SAYS };                 /* what he sees. SAYS: a sentence of the computer, where the page would be */
enum { KEYS_NONE, KEYS_ADDRESS, KEYS_FIELD };       /* what he types: an address, or into a field of the page */
enum { SEL_NONE, SEL_HOLDS, SEL_MENU };             /* words or a link he chose: his finger still holds; the menu is open */
enum { DO_COPY, DO_ASK, DO_SHARE, DO_OPEN, DO_COPY_LINK, DO_PASTE, DOINGS };
enum { SAY_HERE = 16, SAY_AWAY, SAY_AT, SAY_WANT, SAY_TOUCH, SAY_TAP, SAY_HOLD, SAY_HOLD_TO, SAY_HOLD_OFF, SAY_WORDS, SAY_GO, SAY_DO, SAY_TYPE, SAY_KEY, SAY_REPLACE, SAY_MOVE, SAY_GRAB, SAY_LARGER, SAY_GOT, SAY_PART, SAY_PLAYER };
enum { TO_BACK = 1, TO_FORWARD, TO_AGAIN, TO_STOP, TO_SAVE, TO_BLUR, TO_FOLDER, TO_READ }; /* SAY_DO */
enum { CAN_BACK = 1, CAN_FORWARD = 2, IS_LOADING = 4, CAN_SAVE = 8, IS_FLAT = 16, IS_ALONG = 32 }; /* of PAGE */

typedef struct { int where; box b; } spot;          /* where: 0 the page, else the number of a layer; x and y count from its corner */
typedef struct { spot at; int ways; } grab;         /* here his finger moves something other than the page: 1 up and down, 2 to the side */
typedef struct { int kind; spot cursor, box; char before[804], after[804]; } field; /* kind as in PROTOCOL.md, 0: none has the cursor. cursor.b.h 0: not in sight */

typedef struct { spot wipe, cursor; int x, px, black; char s[256]; } echo; /* our own letters: wipe: their ground; x: where they begin; black: on a dark field */

typedef struct { uint32_t number; spot at; int flags, speed, length, last, overs; box over[OVERS]; } film_news; /* FILM. last: the last thing he did that the computer had heard of; over: what of the page lies over it, from its corner */
typedef struct { int from, to; char words[SAID_MOST]; } caption;
typedef struct {
    film_news is;                                   /* as the computer says; but whether it plays, is silent, its words are written, and how fast it is, as he wants it */
    int count, told;                                /* his last message; the computer knows where it lies */
    int full;                                       /* as large as the glass. 2: since he turned the Kindle */
    double wished, sought;                          /* when he did something last; when he jumped */
    box said, picture;                              /* its place on the glass, as Ink was told; the picture in it, as Ink says */
    int runs, ms; double ms_at;                     /* the clock */
    caption said_there[2]; const char *painted;     /* what is said now, and next; what of it he sees */
    int controls, slides, slide_ms, painted_s; double hide_at;
    char word[40]; int side, jumped, paces, pace_from; double word_until; /* over the film: "+10 s" at its left (-1) or right (1), a speed in the middle while he holds it */
} film;

typedef struct {
    ink_app *a;
    store s;

    int there, away;                                /* the computer answers; it knows that he is not here */
    double silent, next_ask;                        /* since then something waits for an answer (0: nothing); then we ask whether it is there */
    struct { int dark, size, w, h; } shape;         /* what it was told last */
    int size;                                       /* of the letters, %: 200, or 250 with "Aa" */

    int shows, have;                                /* have: there is a page */
    char url[URL], title[URL], says[400];
    int rows, flags, loading, x, y;                 /* loading: % of it, 100: it is here */
    int inside_out;                                 /* its rows are still those of the other look */
    grab grabs[255]; int many_grabs;
    struct { double first, step; } screens;         /* it goes from screen to screen; step 0: it runs freely */
    double waits; int pinched;                      /* a new page: until then he sees what he saw before; after his two fingers */

    box laid; int laid_rows, shift, lay_later;      /* Ink's paper (h 0: there is none); it has to change when his finger has gone */
    int moving;                                     /* it is on its way */
    double moved_at;
    struct { uint32_t edition; int y, how; } told;  /* the computer knows that we are there */
    struct { int from, to, times; double at; } want;
    int lift;                                       /* so much higher stands the layer with the field, above the keyboard */

    struct { int is, axis, x, y, x0, y0, n, runs, caught; double at, landed; spot from; struct { double t; int x, y; } way[24]; coast cx, cy; } hand; /* hand.c */
    struct { int on, is, edge; double landed; spot at; } tap; /* on: his finger lies on the page, there; is: something under it has turned dark; edge: he has lifted, and we wait to hear that. 1: else it is a page down, -1: up */
    film film;

    int bar;
    int keys, kind;                                 /* what he types into; which keyboard */
    text address; char typed[2048];                 /* his own, whatever the page does meanwhile */
    struct { double finger, answer, rows; } load;   /* for the log: when he wanted another page, when it answered, when its first rows were here */
    char goes[WIRE_TEXT];                           /* he wants to go there, and the computer has not answered yet: it may never have heard it. Only an answer, or another address, ends that */
    text line;                                      /* what stands in the field when all he has typed has arrived there */
    field seen, coming; double comes;               /* the field as the rows here show it; as it will look when its rows have come, or at that time */
    int paste_at, paste_n;                          /* what is left of what he pastes */
    int sent, had, blind;                           /* the numbers of what he typed: sent; in the page already; the last one of which only the page can tell what it does */
    struct { int n, back, step; char s[16]; } op[64]; int ops; /* typed, not in the page yet: so many letters go, these come; or the cursor steps */
    echo echo;                                      /* what we draw into the field ourselves */
    text_clip clip, out; char *work; int work_room; /* what he can paste; what he copies, asks or shares; room for either as it is written, and for a picture of the page */

    struct { int is, x, y, lifted, goes, n; double told; spot box[BOXES]; char link[URL]; } sel; /* goes: his finger is at x, y now, and the computer has not heard of it; told: when it last heard */
    int quoted;                                     /* the words that are marked are in `out`; -1: there are none; 0: the computer has not said it yet */
    int doing[3]; const char *tool[3]; kit_menu menu;
    char note[400]; double note_until;
    struct { double since, touched; int row; char why[100]; } white; /* since then rows are missing that he should see; his finger came last; what we wait for, in the middle of them, around this row of the page */
    int near;                                       /* Ink says that a computer is there, though perhaps not our half */
    int alone;                                      /* the browser on the Kindle itself answers, for no computer is there (native/) */
    box over;                                       /* what lies over the page: the menu, a note */

    char shelf[SHELF][NAME]; int saved;             /* the articles he kept as books, the newest first */
    int sends; double sends_until; int read; char reads[READS_MOST + 1]; /* Ink waits for what he looks at: its number for that, 0: not; the words of the page that are here */
} web;

/* web.c */
double now_ms(void);
void   tell(web *, int what, const char *fmt, ...) __attribute__((format(printf, 3, 4)));
void   line_says(web *, int type);
void   line_new(web *);                             /* it is there now, or not any more */
int    deed(web *);                                 /* he wants something that only the computer can do. 0: it is not there, and he has been told */
void   here(web *);                                 /* the app is open, and so it is */
void   loads(web *, int share);                     /* so much of the page on its way is here, in %. 100: none is on its way */
void   note(web *, const char *text, int ms);       /* a line that goes by itself, or with his next touch */
void   over_new(web *);
void   white_off(web *);
int    white_says(web *, const char *why);          /* there is white, and this is why. 0: there is none, or it is too long */
void   keys_open(web *, int which);
void   keys_away(web *);
void   keys_tell(web *);
void   fingers_new(web *);                          /* what two fingers and Rotate can do to what he sees now */
void   page_tapped(web *);                          /* his tap means what lies there */
void   menu_open(web *);                            /* the menu, when his finger has gone and the words are here */
void   sel_off(web *);                              /* nothing is chosen any more */
void   offline(web *);
void   shows(web *, int what);
void   sends(web *, int whole);                     /* what he looks at goes to his computer, with the words that are here */
extern const ink_calls web_calls;

/* page.c */
int    within(int v, int lo, int hi);
box    page_glass(const web *);                     /* the glass as the page has it, also while a film takes all of it */
box    page_window(const web *);                    /* the part of the glass in which the page scrolls, between bars */
int    page_last(const web *);                      /* the largest y */
box    glass_of(const web *, spot);                 /* where that lies on the glass */
spot   spot_at(const web *, int x, int y);          /* what lies there: a layer, or the page */
int    layer_y(const web *, const layer *);
int    page_missing(const web *, int from, int to, int down, int *a, int *b); /* the first rows of these that are not here */
void   page_lay(web *, int all);                    /* tells Ink how the page lies now, at x, y. all: every row looks different */
void   page_waits(web *, int ms);                   /* a new page: first something of it has to come */
void   page_comes(web *);                           /* is it here now, or has he waited long enough? Then he sees it */
void   page_change(web *, spot);                    /* this part looks different */
void   page_reveal(web *);                          /* he shall see the cursor, also above the keyboard */
void   page_moves(web *, int y, int end);           /* it is on its way */
void   page_rests(web *);
void   page_wants(web *);                           /* rows that he sees and that are not here */

/* film.c */
int    film_here(const web *);                      /* he can see enough of it, where the page lies now */
void   film_is(web *, const film_news *);
void   film_said(web *, int from, int to, const char *words);
void   film_clock(web *, int runs, int ms, box picture);
void   film_lies(web *);                            /* the page has moved, or something lies elsewhere */
void   film_full(web *, int on);
void   film_leaves(web *);                          /* out of the full screen */
void   film_away(web *);
double film_next(const web *);
void   film_turn(web *, double now);
int    film_has(const web *, int x, int y, box *dark);
void   film_tapped(web *, int x, int y), film_twice(web *, int x), film_held(web *, int x, int y);
int    film_drag(web *, const wire *);
box    film_covers(const web *), film_picture(const web *); /* what we lay over it; the picture */
void   film_draw(const web *, paper *);
char  *film_time(const film *, char out[40], int longest);

/* hand.c */
void   hand_drag(web *, const wire *);
void   hand_pinch(web *, const wire *);
int    hand_stops(web *);                           /* a finger lands. 1: it stopped the page, so it means nothing else */
void   hand_step(web *, double now);
double hand_next(const web *);
int    screen_from(const web *, int y, int by);    /* on a page that goes from screen to screen: where the one lies that is nearest to y, or `by` further */
int    grab_at(const web *, spot, int ways);

/* field.c */
int    whole_text(const char *, int n, int most);   /* so many of its n bytes make whole letters and are no more than `most` */
void   field_typed(web *, int what, int n, int dx, int dy, const char *);
void   field_paste(web *);
void   field_new(web *, const field *, int tapped, int upto);
void   field_gone(web *);                           /* it was in a page of a browser that does not answer him any more */
void   field_lands(web *);                          /* its rows are here */
void   echo_new(web *);
void   echo_draw(const web *, paper *, int where, int gx, int gy);

/* says.c */
void   web_hears(web *, int type, const uint8_t *, int n);

/* draw.c */
void   web_draw(ink_app *, paper *, box part);
void   web_strip(ink_app *, paper *, int from, int to);
void   page_paint(const web *, paper *, int row);   /* what he sees of the page itself, and nothing of ours. row: of the glass, that is row 0 of this paper */
enum { HIT_NONE, HIT_PAGE, HIT_FOLD, HIT_BACK, HIT_FORWARD, HIT_ADDRESS, HIT_RELOAD, HIT_SAVE, HIT_ZOOM, HIT_COMPUTER, HIT_MENU, HIT_FAV, HIT_TRY, HIT_ROW, HIT_LEAVE, HIT_FILM };
int    web_hit(web *, int x, int y, int row, box *dark, int *which);
int    page_hole(const web *, box *hole);           /* the largest piece of white, on the glass, where rows are missing that he should see. 0: none that is worth a word */
box    white_box(const web *);                       /* where the words in the white stand, in the page. Empty: there are none */
box    note_box(const web *);
int    lines_of(const char *, int px, int room, int from[NOTE_LINES + 1], int most); /* where each line begins; from[their number]: the end */
void   line_draw(paper *, const char *, const int *from, int px, int x, int align, int y, uint8_t ink); /* one of them. align: as in kit.h */
kit_field address_field(const web *);
box    menu_covers(const web *);
box    loading_box(const web *);

/* favs.c */
const char *favs_at(int page, int x, int y, box *dark);     /* page: how wide it is */
void   favs_draw(paper *);

/* shelf.c */
enum { SHELF_TOP = 420 };
void   shelf_read(web *);
void   shelf_add(web *, const char *name);
void   shelf_open(web *, int i);
void   shelf_title(const char *name, char *out, int room);
void   last_save(web *), last_load(web *);
#endif
