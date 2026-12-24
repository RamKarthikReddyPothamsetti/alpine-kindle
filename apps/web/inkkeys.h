/* inkkeys.h: InkOS's own keyboard (ink/keys, drawn by ink/kit) for Web, an app of Inkwell's. There is no second set of keys here: places, look, words and
 * fingers are InkOS's. Compiled apart from web.c, because Inkwell's ui.h has other things under the same names. Places are dots of the glass, or of a page that lies sideways, times
 * ms of one steady clock.
 *
 * In the app's loop: inkkeys_finger() for each event of a finger, then inkkeys_time() once no event waits. Do what both give, in order. Then
 * inkkeys_show() with the text as it is now, and inkkeys_draw(). */
#ifndef INKKEYS_H
#define INKKEYS_H
enum { INKKEYS_PROSE, INKKEYS_FIELD, INKKEYS_PASSWORD, INKKEYS_ADDRESS }; /* words; an address or a number in a field of the page; a password; Web's own address line */
enum { INKKEYS_PUT, INKKEYS_ENTER, INKKEYS_MOVE };
enum { INKKEYS_MOST = 9 };
typedef struct { int what, n, dx, dy; char text[96]; } inkkeys_out; /* PUT: take n letters away before the cursor and put text in; MOVE: the cursor, by dx letters or dy lines */
enum { INKKEYS_GONE = -1, INKKEYS_LIFTS, INKKEYS_MOVES, INKKEYS_LANDS };

void   inkkeys_open(const char *word_dir);                    /* once: words.txt is read from there, learned.txt written there */
int    inkkeys_top(void);                                     /* its first row; it reaches down to the end of the glass */
void   inkkeys_show(int kind, const char *before, const char *after); /* the text around the cursor */
int    inkkeys_finger(double ms, int how, int x, int y, inkkeys_out out[INKKEYS_MOST]);
int    inkkeys_time(double now, inkkeys_out out[INKKEYS_MOST]);
double inkkeys_next(void);                                    /* when inkkeys_time() wants to be called; 1e18: never */
void   inkkeys_drop(void);                                    /* the finger that is down means nothing any more */
void   inkkeys_hide(void);                                    /* the keyboard goes: what it has learned is kept */
int    inkkeys_draw(int box[4]);                              /* brings its picture up to date. box: x, y, w, h of what changed; 0: nothing */
void   inkkeys_copy(unsigned char *to, int pitch, const int box[4]); /* that part of its picture, in the display's four greys; to: where the box's first dot goes */
void   inkkeys_lie(int sideways);                             /* the keys of a page that lies sideways: all places are that page's then */
enum { INKKEYS_PITCH = 1456 };                                /* the rows of such a page are so far apart, */
void   inkkeys_turn(const unsigned char *page, unsigned char *glass, const int box[4]); /* and this brings a part of it onto the glass (ink/core/turn.c) */
const char *inkkeys_spot(int i, int box[4]);                  /* key number i and its box, for the tests; 0: there are no more */
#endif
