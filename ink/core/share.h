/* share.h: what leaves the Kindle and what comes: the one clipboard, "Share", and the line to the computer (line/).
 *
 * The clipboard is one file (settings.clip) in memory, written as clip_write() of text/ does it. An app that copies hands Ink such a file (COPY); every other
 * app gets the newest one as soon as he sees it (CLIP), so "Paste" is the same everywhere. The words go to the computer's clipboard as well, and what the
 * computer puts into ours comes the same way.
 * "Share" (SHARE) puts words or a file into ~/Kindle/From the Kindle on the computer. The line keeps them on our disk until they are safe there; the word beside
 * his finger says "Sent" only then. */
#ifndef INK_SHARE_H
#define INK_SHARE_H
#include "../app/wire.h"
#include "../line/line.h"
#include "../text/text.h"
struct ink;
typedef struct {
    line line; int up;                      /* up: there is a line at all */
    text_clip clip; int copies;             /* copies: how often the clipboard changed, 0: it is empty */
    long long file[2];                      /* which file it is: the old Web puts another one there */
    struct { uint64_t id; int app, x, y; double since, until; char says[48]; } word; /* id: what was shared last. says: the word beside his finger, until then */
    char note[LINE_SMALL];
} share;
void   share_open(struct ink *);            /* before the screen is taken: it starts a small process of its own */
void   share_close(struct ink *);
int    share_fds(const struct ink *, struct pollfd p[4]);
void   share_turn(struct ink *, double now);
double share_next(const struct ink *);
void   share_hears(struct ink *, int app, const wire *, int fd); /* COPY, SHARE. fd: what came along, or -1; it stays the caller's */
void   share_line(char *out, size_t room, const char *); /* as much of it as there is room for: one line, whole letters */
char  *share_whole(int fd, int most, int *n); /* a file from its beginning, yours to free. 0: longer than that, or not to be read */
int    share_reads(text_clip *, int fd);    /* a clip that an app has handed over. 0: it is none, or too long */
void   share_again(struct ink *);         /* an old app has ended: did he copy something there? */
void   share_copy(struct ink *, const char *app, const char *title, const char *from, const char *text, int n); /* Ink itself copies this, and says so */
void   share_note(struct ink *, const char *app, const char *title, const char *from, const char *text, int n); /* the same as "Share" */
void   share_goes(struct ink *, int app, uint64_t id, int x, int y); /* it is on its way: the word at this place. id 0: it is not */
void   share_went(struct ink *, uint64_t was, uint64_t id); /* what the word knows as `was` has the number `id` on the line. 0: it cannot go */
void   share_word(struct ink *, const char *says); /* a short word beside his finger */
int    share_pasted(struct ink *, const char *text, int n); /* words from the computer become the clipboard. 1: they are */
void   share_shows(struct ink *, int app);  /* he sees this app now: does it know the clipboard? */
void   share_draw(const struct ink *, paper *); /* the word */
#endif
