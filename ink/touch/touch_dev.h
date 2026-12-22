/* touch_dev.h: the Kindle's touch panel (Linux multi-touch, protocol B) as raw changes for touch_feed().
 *     while ((what = touch_dev_next(&d, &raw)) > 0)
 *         if (what == TOUCH_DEV_RAW) touch_feed(...); else touch_drop(&t, 1, now, out);
 * Keep reading while an old app has the screen and throw the changes away: a queue that runs full costs a landing. */
#ifndef INK_TOUCH_DEV_H
#define INK_TOUCH_DEV_H
#include "touch.h"

enum { TOUCH_DEV_GONE = -1, TOUCH_DEV_NONE, TOUCH_DEV_RAW, TOUCH_DEV_LOST }; /* LOST: the kernel dropped something, no finger counts as down */
enum { TOUCH_DEV_QUEUE = 64 };
typedef struct {
    int fd, w, h, x0, x1, y0, y1;          /* the glass in dots; the panel's own range */
    int slot, skip, steady;                /* skip: until the next whole report; steady: the kernel stamps with the steady clock */
    double last;
    struct { int down, told, fresh, know_x, know_y, x, y; } s[TOUCH_SLOTS];
    struct { int what; touch_raw r; } q[TOUCH_DEV_QUEUE];
    int from, n;
} touch_dev;

int  touch_dev_open(touch_dev *, const char *path, int w, int h); /* path 0: looks for it. Returns the fd to wait on, or -1. Takes nothing away from other readers */
int  touch_dev_next(touch_dev *, touch_raw *);
void touch_dev_close(touch_dev *);
/* For tests, and all that touch_dev_next does with a record: type and code as in linux/input.h, ms of the steady clock. */
void touch_dev_start(touch_dev *, int w, int h, int x0, int x1, int y0, int y1);
void touch_dev_take(touch_dev *, int type, int code, int value, double ms);
#endif
