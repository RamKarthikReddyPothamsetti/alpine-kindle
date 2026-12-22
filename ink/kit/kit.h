/* kit.h: drawing for Ink and for every app. What a thing looks like is decided here and nowhere else.
 * All places are dots of the paper. Nothing is ever drawn outside paper.clip, and the grain of the chalk lies still on the paper: a thing drawn in two parts, or
 * again under another clip, gives the same dots. Only one thread may draw: fonts, letters already made and the look chosen are the one state kept (kit_open). */
#ifndef INK_KIT_H
#define INK_KIT_H
#include <stddef.h>
#include <stdint.h>
#include "../box.h"

typedef struct { uint8_t *px; int w, h, stride; box clip; } paper;
int  kit_open(const char *font_dir);     /* 0, or -1 when the plain type is not there. Again: no harm, nothing is read twice */
void kit_close(void);

/* ---- the look: one entry of a table (board.c). Chalk on white is every day (his choice, 22 Dec 2026), the blackboard is dark mode, the plain pen is v1.0 ---- */
enum { KIT_DAY, KIT_DARK, KIT_PEN, KIT_LOOKS };
typedef struct {
    const char *name;
    uint8_t board, line, inside;         /* the ground of a page; what the pen leaves, and a filled thing; the inside of buttons and sheets */
    uint8_t text, hint, mark;            /* type somebody reads; weak words; the marker under chosen words */
    uint8_t square;                      /* the dots of the squared paper */
    int dust;                            /* of 256 dots of the ground so many are one grey lighter or darker: the trace of a sponge. Off (0) */
    int chalk;                           /* 0: this look has only the clean pen. 1: the numbers below count, where a part asks for chalk */
    float wider, more;                   /* chalk crumbles at the edge, so the line is a little wider: r * wider + more */
    int rim, slope, full, fill;          /* of 256: chalk at the edge of a line, more with every dot further in, the most, and in a filled thing */
} kit_look;
const kit_look *kit_use(int look);       /* from now on */
const kit_look *kit_now(void);

/* ---- grounds. from: which row of a long page row 0 of this paper is (the `from` of a strip; else 0), so the squares move with the page ---- */
void kit_fill(paper *, box, uint8_t grey);           /* flat, as told: a book, a web page */
void kit_ground(paper *, box, long from);            /* the ground of every page: with today's dotted squares */
void kit_bare(paper *, box, long from);              /* the same without squares: around text */
void kit_inside(paper *, box);                       /* the ground of a sheet */
void kit_soften(paper *);                            /* everything on it slightly blurred, in the four greys: before a sheet is put on it. Works on whole rows */

/* ---- the pen: black and white only, or what the look has for it ---- */
typedef struct { float x, y; } kit_pt;
#define KIT_P(...) (const kit_pt[]){__VA_ARGS__}, (int)(sizeof((kit_pt[]){__VA_ARGS__}) / sizeof(kit_pt))
typedef struct { paper *on; unsigned seed; int chalk, calm, pale, turned; float k, x, y; long from; } kit_pen;
/* seed: how the hand shakes, one more after each line. chalk: with grain, if the look has any; else clean. calm: it hardly shakes. pale: every second dot shows the inside (not available). turned: 1 and 0 change places (on a filled button).
 * k times as big, with 0,0 at x,y. from: as for the grounds */
kit_pen kit_take(paper *, unsigned seed); /* clean, k 1, the rest 0 */
/* v: 1 what the pen leaves, 0 the inside of a thing, -1 (only for the inside of a shape) as it was. width in dots, shake: how far the hand strays */
void kit_disc(kit_pen *, float x, float y, float r, int v);
void kit_line(kit_pen *, const kit_pt *, int n, float width, float shake, int v);   /* soft through all places; a place given twice is a corner. At most 32 places */
void kit_lines(kit_pen *, const kit_pt *, int n, float width, float shake, int v);  /* straight from place to place */
void kit_shape(kit_pen *, const kit_pt *, int n, float width, int inside);          /* closed, straight sides */
void kit_oval(kit_pen *, float x, float y, float rx, float ry, float width, int inside);
void kit_stroke(paper *, const float *xy, int points, float width, unsigned seed);  /* a drawing: any number of places; KIT.chalk.drawing says whether in chalk */
void kit_rule(paper *, int x0, int x1, int y, float width, unsigned seed);          /* the line between two rows */

/* ---- letters written by hand: what the system says. size: how high a capital is ---- */
enum { KIT_LEFT, KIT_MIDDLE, KIT_RIGHT };
void  kit_hand(paper *, const char *utf8, float x, float baseline, float size, int align);
float kit_hand_width(const char *utf8, float size);
float kit_write(kit_pen *, const char *utf8, float x, float baseline, float size, int align, float width, int v); /* width 0: what fits the size. Returns where it ends */
int   kit_can(const char *utf8);                                                    /* whether the hand knows every letter; if not, kit_hand and kit_write take the bold type */
void  kit_hand_fit(const char *utf8, float size, int room, char *out, size_t cap);  /* as much as fits, with "..." */

/* ---- type: what somebody wrote or reads. Clean letters in the four greys, never with grain ---- */
enum { KIT_PLAIN, KIT_BOLD, KIT_MONO, KIT_SERIF, KIT_FONTS };
int  kit_text(paper *, int font, int px, int x, int top, const char *utf8, uint8_t ink);  /* returns where it ends */
int  kit_width(int font, int px, const char *utf8);
int  kit_above(int font, int px);                                                   /* from the top to the baseline */
int  kit_count(int font, int px, const char *utf8, int room);                       /* how many bytes fit into room */
void kit_fit(int font, int px, const char *utf8, int room, char *out, size_t cap);  /* as much as fits, with "..." */
size_t kit_kept(int *letters);                                                      /* bytes and letters in the store now; never more than KIT_STORE */
enum { KIT_STORE = 1 << 20 };

/* ---- small drawings ---- */
typedef struct { short x, y, w, h; const uint8_t *bits; } kit_pic;                  /* from its middle; w in bytes; h rows of ink, then h rows of what it covers. Same shape as hand_pic */
void kit_put(paper *, const kit_pic *, int x, int y);                               /* on the board; it keeps the squares away from itself */
enum { SIGN_NONE, SIGN_WIFI, SIGN_NO_WIFI, SIGN_DARK, SIGN_ROTATE, SIGN_SHOT, SIGN_CLEAN, SIGN_SLEEP, SIGN_RESTART, SIGN_POWER, SIGN_SUN, SIGN_LOCK, SIGN_MORE, SIGN_RELOAD, SIGN_PLUS, SIGN_CLOSE,
       SIGN_FOLDER, SIGN_PAGE, SIGN_BOOK, SIGN_FILM, SIGN_PICTURE, SIGN_BIN, SIGN_BACK, SIGN_FORWARD, SIGN_ADDRESS, SIGN_SAVE, SIGN_ZOOM, SIGN_SEND, SIGNS };
void kit_sign(kit_pen *, int sign, float x, float y);                               /* x, y: its middle */

/* ---- parts: each has its measures (KIT, below), one function that draws, and one that says what was hit (-1: nothing) and, in *dark if that is not 0, which box
 * Ink turns over while the finger is on it. No part draws itself pressed. ---- */
enum { KIT_FREE, KIT_ON, KIT_NOT };                            /* state; not: not available now, and never hit */
typedef struct {
    int edge, top, header, row_one, row_hand, row_two;         /* left and right edge; rows left free at the top; heights. header: with top, so the page begins there */
    int name_px, second_px, time_px, title, label;             /* sizes of type; heights of capitals by hand */
    int picture_x, words_x, right_x;                           /* in a row: middle of its picture, words beside one, where the right side ends */
    int button, gap, miss;                                     /* height of a button in the header, room between two, by how much a finger may miss */
    int menu_w, menu_row, menu_pad, menu_away;
    int symbol, symbol_step;                                   /* the squares of the control panel */
    float pen_part, pen_hold, pen_button, pen_carry, pen_sheet;/* between rows; field; button; line of the header; sheet and menu */
    struct { uint8_t title, line, sheet, drawing, picture, button, label, symbol, row, slider, menu, field, small; } chalk; /* 1: this part is drawn in chalk; 0: clean, as in v1.0. The border between the two is moved here */
} kit_measures;
extern const kit_measures KIT;

typedef struct { const char *title; const kit_pic *who; int who_x; const char *tool[3]; int state[3]; } kit_head;
void kit_header(paper *, const kit_head *);
int  kit_header_hit(const kit_head *, int x, int y, box *dark); /* 0 back, 1 to 3 a tool */
box  kit_header_box(const kit_head *, int part);

typedef struct {
    const char *name, *second, *right;                         /* second: another line below; right: a time or a value */
    int sign; const kit_pic *pic;                              /* at the left */
    int by_hand, more, last;                                   /* the name is the system's own word; an arrow at the right; no line below */
    int marked, state;                                         /* marked: a ring around it, a menu belongs to it */
} kit_row;
int  kit_row_height(const kit_row *);
void kit_row_draw(paper *, int y, long from, const kit_row *); /* over the whole width, with its ground; never beyond its height */
int  kit_row_hit(const paper *, int y, const kit_row *, int at_x, int at_y, box *dark); /* 0 the row, 1 its picture, 2 its right side; the whole row turns dark */

void kit_button(paper *, box, const char *label, int state);
void kit_symbol(paper *, box, int sign, int state);
int  kit_hit(box, int x, int y);                               /* 0 if it was hit, up to KIT.miss beside it; the box itself turns dark */
int  kit_nearest(const box *, int n, int x, int y);            /* the same for buttons side by side: the one that is nearest */
void kit_switch(paper *, int x, int y, const char *name, int state);  box kit_switch_box(int x, int y, const char *name); /* y: its middle */

typedef struct { box at; int level, levels; int suns; } kit_slide;    /* level 0 to levels; suns: the thick one for the light, with a small and a big sun */
void kit_slider(paper *, const kit_slide *);                   /* on the ground that is there: put that first when the level changes */
int  kit_slider_hit(const kit_slide *, int x, int y);          /* -1, or the level for this place. Nothing turns dark: the knob goes along */
int  kit_slider_level(const kit_slide *, int x);               /* the same for a finger that already holds it, wherever it is */

void kit_sheet(paper *, box);                                  /* frame and ground; all of it lies inside the box */

typedef struct { box thing; const char *const *tool; int n, w, where; } kit_menu; /* for this thing; w 0: the usual width; where: the x its tip points at, 0: the middle */
box  kit_menu_box(const paper *, const kit_menu *);
void kit_menu_draw(paper *, const kit_menu *);
int  kit_menu_hit(const paper *, const kit_menu *, int x, int y, box *dark);
box  kit_menu_changed(const paper *, const kit_menu *);        /* everything it drew on, thing and tip included */

typedef struct { box thing; const char *question, *yes, *no; } kit_ask; /* 0: "Are you sure?", "Remove", "Cancel" */
void kit_ask_draw(paper *, const kit_ask *);
int  kit_ask_hit(const paper *, const kit_ask *, int x, int y, box *dark); /* 1 yes, 0 no */
box  kit_ask_changed(const paper *, const kit_ask *);

typedef struct { box at; const char *text, *hint; int cursor, secret, state; } kit_field; /* cursor: a byte of text, -1 none. The part around the cursor is shown */
void kit_field_draw(paper *, const kit_field *);
int  kit_field_hit(const kit_field *, int x, int y);           /* the byte of the text the finger means. Nothing turns dark */

void kit_mark(paper *, box);                                   /* the marker: draw it first, the words after it */
box  kit_words(paper *, const char *utf8, int x, int y);       /* the small box "Copied" with its middle at x, y. Returns what it covers */
void kit_dots(paper *, int x, int y, int pages, int page);     /* x: the middle */
void kit_empty(paper *, box, const char *line, const kit_pic *who); /* on the ground that is there */
void kit_bar(paper *, box window, long top, long all);         /* where he is in something longer than the window; nothing if all of it shows */

typedef struct { const char *time, *date, *net; int battery, charging, level; int state[8]; } kit_panel; /* net 0: no network. state: Wi-Fi, dark, rotate, picture, clean, sleep, restart, off */
enum { PANEL_LIGHT = 8, PANEL_SHEET = 9 };
void kit_panel_draw(paper *, const kit_panel *);
int  kit_panel_hit(const kit_panel *, int x, int y, box *dark);/* 0 to 7 the symbols, PANEL_LIGHT, PANEL_SHEET on it but on nothing; -1 outside: close */
box  kit_panel_box(void);
kit_slide kit_panel_light(const kit_panel *);
#endif
