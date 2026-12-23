/* half.h: an app and its half on the computer: see half.c. */
#ifndef INK_HALF_H
#define INK_HALF_H
#include "../app/wire.h"
struct ink;
enum { HALF_OWN = 16 };                                      /* messages from this type on are between an app and its half; below, between Ink and that half */
void half_open(struct ink *);
void half_close(struct ink *);
void half_talk(struct ink *, int app, const wire *);         /* TALK */
void half_hears(struct ink *, int channel, int type, const void *, int n, int more); /* from the computer, for the app that speaks on this channel */
void half_tell(struct ink *, int channel, wire, int fd);     /* to the app that speaks on this channel */
void half_line(struct ink *, int what);                      /* LINE_JOIN, LINE_HERE, LINE_AWAY */
void half_turn(struct ink *);                                /* after each look at the line */
#endif
