/* line.h: the Kindle's end of the one line to the helper computer (PROTOCOL.md). It listens on 127.0.0.1 only; the computer comes in through ssh.
 * One thread, never waits, no malloc. What must touch the disk (files, the outbox) is done by the keeper, a small second process that line_open
 * starts (keep.c), because this disk can take a second to answer and Ink may not stand still that long. */
#ifndef INK_LINE_H
#define INK_LINE_H
#include <poll.h>
#include <stddef.h>
#include <stdint.h>

enum { LINE_VERSION = 1, LINE_OLDEST = 1, LINE_PORT = 18099 };
/* Channels, the most urgent first. Clip, ask and file carry "things": kept on disk until the other side has them safe. The others are live: gone when the line breaks. */
enum { LINE_CONTROL, LINE_KEYS, LINE_STATE, LINE_CLIP, LINE_ASK, LINE_PAGE, LINE_FILM, LINE_FILE, LINE_CHANNELS = 16 };
enum { LINE_PIECE = 16, LINE_STOP };  /* on LINE_ASK: a piece of an answer that is still being written: id of the ask (8), where it goes (4), text; he wants no more of it: the id in 16 hex digits. The other ones are for the app Sonnet only */
enum { LINE_CHUNK = 4096, LINE_SMALL = 65536, LINE_RING = 32768, LINE_CREDIT = 65536, LINE_FILM_CREDIT = 524288, LINE_NAME = 200, LINE_PATH = 600 };

enum { LINE_JOIN,       /* a new connection: live channels begin anew, ask again for what you were waiting for */
       LINE_HERE, LINE_AWAY,   /* what to show: a computer, no computer */
       LINE_KEPT,       /* line_put: safe on our disk, will go when it can */
       LINE_PROGRESS,   /* done of size bytes; coming: 1 towards us */
       LINE_SENT,       /* safe on the other side: only now say "Sent" or "Copied" */
       LINE_FAILED,     /* will never go: the file is gone, or nobody takes it */
       LINE_WAITS,      /* no room on the other side: it is tried again every minute */
       LINE_GOT,        /* safe on our disk, at path */
       LINE_OTHER };    /* the computer speaks a version we do not */
typedef struct { int what, channel, coming; uint64_t id; double done, size; const char *name, *path; } line_event;

typedef struct {
    void *me;
    int (*got)(void *me, int channel, int type, const uint8_t *data, int n, int more); /* more: the message goes on. Return 1: done with it; 0: line_took() comes later */
    void (*event)(void *me, const line_event *);
    int port;                          /* 0: LINE_PORT */
    const char *state, *files;         /* folders that exist: our own notes (outbox, clip, answers/), and where files go */
    const char *link;                  /* a file in the memory-only /run that is touched every 2 s while a computer is there, so that programs which only look know it; 0: "/run/own/mac-link" (nothing happens where /run/own is missing) */
} line_rules;

typedef struct { int a, b; } line_span;
typedef struct {
    int fd, rest_told, hello, clean_n, mark_a, mark_n, limited, calm, probe, mid[LINE_CHANNELS], skip, skip_ch, ping;
    double heard, asked, beat, base, last[3], grew, cut, probed;
    uint64_t in_all, in_told, in_other, out_all, seen, sent[LINE_CHANNELS], limit[LINE_CHANNELS], taken[LINE_CHANNELS], told[LINE_CHANNELS], window;
    struct { uint64_t all; double at; int clean; } mark[64];
    line_span in, out;
    uint8_t inb[32768], outb[24576];
} line_conn;
typedef struct {
    line_rules r;
    int listen, keeper, epoch, here, wait_fd, up_due, rest;
    double wait_since, heard, keeper_again, linked;
    uint64_t computer, vt[LINE_CHANNELS], vt_now;
    char state[LINE_PATH], files[LINE_PATH];
    line_conn c;
    line_span ring[8], to, from;
    uint8_t ringb[8][LINE_RING], tob[3 * 2 * LINE_CREDIT + LINE_SMALL + 4096], fromb[32768];
} line;

int    line_open(line *, const line_rules *, double now);  /* 0: ready. Call it early, before much memory is in use: it forks once */
void   line_close(line *);
int    line_fds(const line *, struct pollfd p[4]);         /* how many it filled in */
void   line_turn(line *, double now);                      /* after poll, and when line_next() has come */
double line_next(const line *);                            /* 1e18: only when a descriptor is ready */
void   line_rest(line *, int on);                              /* 1: we save power: the computer looks in on us seldom (CALM, PROTOCOL.md). It is told again after every new connection */
int    line_say(line *, int channel, int type, const void *data, int n);  /* live message: 1 queued whole, 0 no line or no room now */
void   line_took(line *, int channel, int n);              /* n: the bytes of got() that returned 0 */
uint64_t line_put(line *, int channel, const char *name, const void *data, int n, const char *path); /* a thing: data (up to LINE_SMALL), then the file at path (may be 0). Its id, or 0 when we are too busy */
void   line_ping(line *, double now);                               /* he opens something that needs the computer: ask at once whether it is there */
int    line_part(uint8_t *to, int room, const char *name, const void *data, int n); /* one part of an ask; data 0: the file that follows is this part. Its length, or -1 */

/* between line.c and keep.c */
enum { KEEP_FRAME, KEEP_UP, KEEP_DOWN, KEEP_ROOM, KEEP_PUT, KEEP_TOOK, KEEP_EVENT, KEEP_ROOM_FULL = 24576 };
void keeper_run(int fd, const char *state, const char *files);   /* never returns */
static inline void put16(uint8_t *p, unsigned v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); }
static inline void put32(uint8_t *p, uint32_t v) { put16(p, v & 65535); put16(p + 2, v >> 16); }
static inline void put64(uint8_t *p, uint64_t v) { put32(p, (uint32_t)v); put32(p + 4, (uint32_t)(v >> 32)); }
static inline unsigned get16(const uint8_t *p) { return p[0] | (unsigned)p[1] << 8; }
static inline uint32_t get32(const uint8_t *p) { return get16(p) | (uint32_t)get16(p + 2) << 16; }
static inline uint64_t get64(const uint8_t *p) { return get32(p) | (uint64_t)get32(p + 4) << 32; }
#endif
