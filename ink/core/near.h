/* near.h: Web's half on the Kindle itself: see near.c. */
#ifndef INK_NEAR_H
#define INK_NEAR_H
#include <poll.h>
#include <stdint.h>
#include <sys/types.h>
struct ink;
typedef struct { int fd, n, told; pid_t pid; double again, asked; uint8_t b[1 << 17]; } near;   /* fd: the connection to it, -1: it does not run; told: what it knows of the computer; again: it has ended, so not before then; asked: since then it owes the app an answer, 0: it does not */
void near_open(struct ink *);
void near_close(struct ink *);
int  near_can(struct ink *, int channel);                       /* 1: it is there for this channel, and could start now */
int  near_takes(struct ink *, int channel);                     /* 1: what is said on this channel goes to it, for no computer is there, or it has not given the app back yet */
int  near_holds(const struct ink *, int channel);               /* 1: it does so now; what the computer says there is not for the app */
void near_says(struct ink *, int type, const char *text);
void near_line(struct ink *);                                   /* the computer is there now, or not any more */
int  near_fds(const struct ink *, struct pollfd p[1]);
void near_turn(struct ink *);
#endif
