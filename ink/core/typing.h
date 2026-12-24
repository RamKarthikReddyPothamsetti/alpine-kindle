/* typing.h: the keyboard (keys/) under the app in front. It is there while that app asks for one, and always at the same place: from row wire_keys_top() down.
 * The keyboard of his computer types into the same app over the line, whether ours is open or not. An app cannot tell the two apart.
 * A sheet that wants to be typed in (plug.h) gets it instead of the app.
 * The app never sees a finger on it, only what it means (TYPED), and says after every change what stands around the cursor (KEYS). */
#ifndef INK_TYPING_H
#define INK_TYPING_H
#include "../app/wire.h"
#include "../keys/keys.h"
struct ink;
enum { COMPUTER_TEXT = 1, COMPUTER_KEY, COMPUTER_PASTE, COMPUTER_ASKS, COMPUTER_HERE, COMPUTER_MOUSE, PASTE_MOST = 60000 }; /* on the line's channel LINE_KEYS; line/PROTOCOL.md */
typedef struct {
    keys k;
    int owner, kind, listens;       /* whose it is, -1: nobody's, APPS: the open sheet's; which one; its keys mean something now (not beside an open sheet) */
    char paste[PASTE_MOST]; int pasted; /* words from the computer, which come in pieces */
    double typed;                   /* when that keyboard was used last */
    int takes;                      /* what the computer knows: 1, its keys are for us; 0, an old app has the screen and reads them its own way; -1, nothing */
    uint8_t page[WIRE_PAGE];        /* its picture, as a page of its own; only the rows from wire_keys_top() on are used, and it lies as `screen` does */
} typing;
void   typing_open(struct ink *, const char *words);     /* words: the folder with words.txt, 0: none */
void   typing_close(struct ink *);
int    typing_there(const struct ink *);                 /* it is on the screen now */
void   typing_says(struct ink *, int app);               /* the app has said KEYS */
void   typing_finger(struct ink *, const touch_raw *, int n);
void   typing_time(struct ink *);
void   typing_turn(struct ink *);                        /* before the screen is put together: is it still the right one? */
void   typing_computer(struct ink *, int type, const uint8_t *, int n, int more); /* a message on LINE_KEYS */
void   typing_told(struct ink *);                        /* says to the computer who takes its keys, when that has changed */
double typing_next(const struct ink *);
void   typing_lies(struct ink *);                        /* `screen` lies the other way now: so do the keys */
box    typing_box(const struct ink *);                   /* for touch_rules.keys */
#endif
