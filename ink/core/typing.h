/* typing.h: the keyboard (keys/) under the app in front. It is there while that app asks for one, and always at the same place: from row WIRE_KEYS_TOP down.
 * The app never sees a finger on it, only what it means (TYPED), and says after every change what stands around the cursor (KEYS). */
#ifndef INK_TYPING_H
#define INK_TYPING_H
#include "../app/wire.h"
#include "../keys/keys.h"
struct ink;
typedef struct {
    keys k;
    int owner, kind, listens;       /* whose it is, -1: nobody's; which one; its keys mean something now (not beside an open sheet) */
    uint8_t page[WIRE_PAGE];        /* its picture, as a page of its own; only the rows from WIRE_KEYS_TOP on are used */
} typing;
void   typing_open(struct ink *, const char *words);     /* words: the folder with words.txt, 0: none */
void   typing_close(struct ink *);
int    typing_there(const struct ink *);                 /* it is on the screen now */
void   typing_says(struct ink *, int app);               /* the app has said KEYS */
void   typing_finger(struct ink *, const touch_raw *, int n);
void   typing_time(struct ink *);
void   typing_turn(struct ink *);                        /* before the screen is put together: is it still the right one? */
double typing_next(const struct ink *);
box    typing_box(const struct ink *);                   /* for touch_rules.keys */
#endif
