/* ring.h: what is due at a time of day: a timer, an alarm. Ink keeps it (apps come and go, the Kindle may be off); the app only says what and when (ink_ring).
 * When it is due Ink flashes the screen three times, lights the light for a moment, tells the computer, brings the app to the front and tells it (RANG).
 * What he was doing stays as it is: the app has `before`, so ink_leave() brings him back. */
#ifndef INK_RING_H
#define INK_RING_H
#include <sys/types.h>
struct ink;
enum { RING_MOST = 16, RING_FLASHES = 3, RING_FLASH_MS = 1800, RING_SHINE_MS = 4000, RING_GIVE_UP_MS = 10 * 60 * 1000, RING_TEXT = 96, RING_AGAIN_MS = 300, LINE_RINGS = 3 }; /* LINE_RINGS: the type of the message to the computer on channel 2 */
typedef struct { char app[32]; int id; long when; char text[RING_TEXT]; pid_t told; double began; } ring_one; /* told: the app (process) that knows; began: when it began to ring, 0 not yet */
typedef struct { ring_one one[RING_MOST]; int n, flashes; double flash_at, shine_until; } ring;
void   ring_open(struct ink *);
void   ring_hears(struct ink *, int app, int kind, int id, long when, const char *text); /* DUE from app number `app` */
long   ring_first(const struct ink *);               /* the first time that is not yet due, 0: none: for the alarm that wakes the Kindle */
double ring_next(const struct ink *);
void   ring_turn(struct ink *, double now);
#endif
