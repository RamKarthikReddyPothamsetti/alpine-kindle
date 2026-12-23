/* sonnet.h: "Ask" from anywhere, and everything that goes to Sonnet and comes from it.
 *
 * An app says ASK with the words he chose. A sheet comes over the page: the words, three ready questions, a line for his own. With the question go what stands around the words,
 * where they are from and a picture of the page he sees. The answer is shown while it is written. The computer keeps the talk (host/ask/talks.py), so the app Sonnet can go on with it.
 * The question is a thing of the line: without a computer it waits on our disk, also when the sheet is gone.
 * The app Sonnet has no line of its own: its questions and messages pass through here (ASK, ASKED in app/PROTOCOL.md). */
#ifndef INK_SONNET_H
#define INK_SONNET_H
#include <sys/types.h>
#include "../app/wire.h"
#include "../line/line.h"
#include "../text/talk.h"
#include "plug.h"
#include "roll.h"
struct ink;
enum { SONNET_WORDS = 40000, SONNET_LINE = 2000, SONNET_ANSWER = 1 << 16 }; /* bytes: of what he chose, of his own question, of an answer */
typedef struct {
    sheet sheet;
    enum { SONNET_ASKS, SONNET_WAITS, SONNET_WRITES, SONNET_DONE, SONNET_FAILED } is; int shown; /* as he sees it */
    text_clip clip; text line; int keys;       /* what he chose; his own question; the keyboard is open for it */
    char id[12], question[SONNET_LINE + 1]; int own; /* of the talk; what was asked; in his own words */
    uint64_t ask;                              /* its number, 0: not on its way yet */
    pid_t painter;                             /* a process of its own makes the picture of the page: to write it to the disk can take a second */
    char *raw; int raw_n; talk said; roll roll; int rolls; /* the answer as it came; as it is shown; a finger moves it */
    double due;                                /* what has come is shown then; 0: nothing has */
    char app[32];                              /* the app that hears of everything: Sonnet */
    int file, file_type;                       /* a message from the computer for it, which comes in pieces */
    uint8_t parts[LINE_SMALL];
} sonnet;
void sonnet_open(struct ink *);
void sonnet_close(struct ink *);
void sonnet_hears(struct ink *, int app, const wire *, int fd);              /* ASK */
void sonnet_got(struct ink *, int type, const uint8_t *, int n, int more);   /* a live message on LINE_ASK */
void sonnet_event(struct ink *, const line_event *);                         /* of LINE_ASK, and that the computer came or went */
void sonnet_reaped(struct ink *, pid_t);                                     /* a process has ended */
#endif
