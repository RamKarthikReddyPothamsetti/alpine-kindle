/* link.h: Web's line to the computer (companion/SPEC.md, 2): TCP to 127.0.0.1:18080, which the computer's ssh carries to it. Nothing here waits, draws or knows what a line means.
 *
 * This is the one place where something from outside comes in. Every length is looked at before it is used, and whatever breaks the contract ends the line: more than 4096
 * bytes in a line, bytes that are no UTF-8, a picture outside the view or of a wrong size.
 *
 * link_open(); when the socket has something: link_opened() while LINK_CONNECTING, else link_read() and then link_next() until it says LINK_NOTHING. link_flush() when it can write. */
#ifndef WEB_LINK_H
#define WEB_LINK_H
#include <stdint.h>
enum { LINK_OFF, LINK_CONNECTING, LINK_HELLO, LINK_ON };   /* HELLO: our first line is out, "ok" has not come yet */
enum { LINK_NOTHING, LINK_A_LINE, LINK_A_FRAME };          /* NOTHING: all that was read is used up, or `broken` is set */
enum { LINK_LINE = 4096, VIEW_W = 1072, VIEW_H = 1448, ROW_BYTES = VIEW_W / 8 };
typedef struct {
    int fd, state, broken;                                 /* broken: it ended, or broke the contract; the caller closes it */
    int rows_come;                                         /* `ahead V P` has come: the next thing must be its frame 0, and a frame 0 must follow such a line */
    uint8_t in[32768]; int at, n;                          /* what the last read brought; at..n is not used yet */
    char line[LINK_LINE]; int line_n;                      /* the line so far; after LINK_A_LINE all of it, with a 0 for its end */
    char out[16384]; int out_n;                            /* written, but not taken by the socket yet */
    uint8_t dots[VIEW_H * ROW_BYTES];                      /* the picture that comes in: one bit a dot, w / 8 bytes a row. Whole after LINK_A_FRAME */
    struct { int n, x, y, w, h, pb, left, size, got, copy, repeat; } pic; /* left: bytes still to come; size, got: of dots; copy, repeat: what is left of this PackBits run */
} web_link;
void link_open(web_link *);                                    /* LINK_OFF afterwards: refused at once */
void link_opened(web_link *);                                  /* says hello; or it was refused: broken */
void link_close(web_link *);
void link_flush(web_link *);
void link_send(web_link *, const char *fmt, ...) __attribute__((format(printf, 2, 3))); /* a line, with its \n */
int  link_read(web_link *);                                    /* 1: something came */
int  link_next(web_link *);
int  link_half(const web_link *);                              /* in the middle of a line or a picture */
int  link_number(const char **s);                          /* up to the next space or the end; -1: something else stands there */
#endif
