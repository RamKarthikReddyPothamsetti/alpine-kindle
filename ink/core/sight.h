/* sight.h: two fingers up: what he looks at goes to his computer, from every app in the same way.
 *
 * A copy of ourselves (a process of its own) keeps the page as it was when the fingers moved, without word and sheet. Ink asks the app what it shows (SEND) and hands the answer
 * (SENDS) to that copy, which makes one file out of all: a note in Markdown and the picture (parts, line/PROTOCOL.md). The file goes over the line as other files do, and waits as
 * they do. An app that does not answer in time, or has gone, still gets sent: its name and the picture. */
#ifndef INK_SIGHT_H
#define INK_SIGHT_H
#include <sys/types.h>
#include "../app/wire.h"
#include "../line/line.h"
struct ink;
enum { SIGHTS = 4, SIGHT_MS = 15000, SIGHT_MOST = 1 << 26 }; /* so many under way at once; so long an app may take; bytes of an answer */
typedef struct {
    struct { pid_t pid; int id, app, sock; double until; } one[SIGHTS]; /* pid 0: free. sock: to the copy, until it has the app's answer; then -1 */
    int last;
} sight;
void   sight_open(struct ink *);
void   sight_begins(struct ink *, int x, int y);                   /* x, y: where his fingers are */
void   sight_hears(struct ink *, int app, const wire *, int fd);   /* SENDS */
void   sight_gone(struct ink *, int app);                          /* it will not answer any more */
void   sight_reaped(struct ink *, pid_t);                          /* a process has ended */
void   sight_event(struct ink *, const line_event *);              /* something of ours has arrived there */
void   sight_turn(struct ink *, double now);
double sight_next(const struct ink *);
void   sight_close(struct ink *);                                  /* what is under way is finished first */
#endif
