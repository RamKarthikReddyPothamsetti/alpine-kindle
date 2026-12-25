/* wire.h: what Ink and an app say to each other. PROTOCOL.md explains it; Ink and app.c both use this file and share nothing else. */
#ifndef INK_WIRE_H
#define INK_WIRE_H
#include <stdint.h>
#include "../box.h"
#ifdef __APPLE__
#define SHM "/tmp"     /* where files without a name are made that go from one program to another */
#else
#define SHM "/dev/shm"
#endif

#define WIRE_VERSION 1
#define WIRE_SOCKET "/run/ink/socket"
enum { WIRE_W = 1072, WIRE_H = 1448, WIRE_STRIDE = 1088 };
enum { WIRE_TURNED_STRIDE = 1456 }; /* a turned page is WIRE_H wide and WIRE_W high */
/* The app's memory: page 0, page 1, then the ring of three screens for paper that scrolls. Its rows are as long as those of the page, so a turned one has fewer: wire_ring(). */
enum { WIRE_PAGE = WIRE_STRIDE * WIRE_H, WIRE_RING = 3 * WIRE_H, WIRE_MEMORY = 2 * WIRE_PAGE + WIRE_STRIDE * WIRE_RING };

/* Numbers are never used again for something else, and new ones go at the end. */
enum { WIRE_HELLO = 1, WIRE_FRAME, WIRE_READY, WIRE_PAPER, WIRE_STALE, WIRE_FILLED, WIRE_LOOK, WIRE_SAVED, WIRE_OPEN, WIRE_LEAVE, WIRE_KEYS, WIRE_PONG, WIRE_PRESSED, WIRE_COPY, WIRE_SHARE,
       WIRE_ASK, WIRE_CAN, WIRE_OVER, WIRE_SYSTEM, WIRE_LATER, WIRE_DUE, WIRE_SET, WIRE_TALK, WIRE_FILM, WIRE_SENDS }; /* the app says */
enum { WIRE_SHOW = 64, WIRE_HIDE, WIRE_SHOWN, WIRE_WANT, WIRE_MOVED, WIRE_TOUCH, WIRE_TYPED, WIRE_QUIT, WIRE_PING, WIRE_CLIP, WIRE_ARRIVED, WIRE_CANNOT, WIRE_RANG, WIRE_ASKED, WIRE_TALKED, WIRE_CLOCK, WIRE_SEND }; /* Ink says */

enum { WIRE_AGAIN, WIRE_NEW, WIRE_NIGHT }; /* SHOW: (more 1: the dark look) here you are again; you were just started; you are the picture for the sleep */
enum { WIRE_TAP = 1, WIRE_DOUBLE, WIRE_HOLD, WIRE_BACK, WIRE_FORWARD, WIRE_TOP, WIRE_DRAG_BEGIN, WIRE_DRAG, WIRE_DRAG_END, WIRE_PINCH_BEGIN, WIRE_PINCH, WIRE_PINCH_END, WIRE_CANCEL, WIRE_DOWN, WIRE_PULL, WIRE_KEYS_ASK }; /* TOUCH */

enum { WIRE_TURN = 1, WIRE_ZOOM = 2, WIRE_EDGE = 4, WIRE_PEN = 8, WIRE_TWICE = 16, WIRE_KEYS_TAP = 32, WIRE_FAR = 64 }; /* CAN */
enum { WIRE_KEYS_ZONE = 160, WIRE_KEYS_NEAR = 24 };    /* a tap in the lowest rows opens the keyboard; one less than this far above it never closes it */
enum { WIRE_RESTART = 1, WIRE_OFF, WIRE_STOCK, WIRE_INKWELL }; /* SYSTEM */
enum { WIRE_POWER = 1 }; /* CANNOT */
enum { WIRE_SAVER = 1, WIRE_LIMIT, WIRE_SAVER_AT, WIRE_ULTRA_AT }; /* SET: which setting. The saver: 0 off, 1 normal, 2 ultra. ..._AT: it starts by itself at so many percent, 0: never */

enum { WIRE_ASK_WORDS, WIRE_ASK_THIS };                                      /* ASK */
enum { WIRE_ASK_NUMBER = 1, WIRE_ASK_PIECE, WIRE_ASK_SENT, WIRE_ASK_DONE };  /* ASKED */

/* Every message has this one shape. On the socket it ends after its text, and `len` counts all of it. What a shorter message leaves out is 0. */
enum { WIRE_TEXT = 440, WIRE_LEAST = 36, WIRE_MOST = 1024 };
typedef struct { uint16_t len, what; int32_t id, kind; box at; int32_t value, more; char text[WIRE_TEXT]; } wire;
_Static_assert(WIRE_TURNED_STRIDE * WIRE_W <= WIRE_PAGE, "a turned page fits into the same memory");
static inline box wire_page(int turned) { return (box){0, 0, turned ? WIRE_H : WIRE_W, turned ? WIRE_W : WIRE_H}; }
static inline int wire_stride(int turned) { return turned ? WIRE_TURNED_STRIDE : WIRE_STRIDE; }
static inline int wire_lies(box b) { return b.w > WIRE_W; }                          /* a box as wide as the page: is it one of a turned page? */
static inline int wire_ring(int turned) { return 3 * wire_page(turned).h; }          /* so many rows the ring has: paper row r lies in ring row r % wire_ring(turned) */
enum { WIRE_KEYS_TOP = 846, WIRE_TURNED_KEYS_TOP = 528 };
static inline int wire_keys_top(int turned) { return turned ? WIRE_TURNED_KEYS_TOP : WIRE_KEYS_TOP; } /* an open keyboard covers the page from this row on. WIRE_KEYS_TOP alone is right only for a page that never turns */
_Static_assert(WIRE_TURNED_STRIDE * 3 * WIRE_W <= WIRE_STRIDE * WIRE_RING, "a turned ring fits into the same memory");
_Static_assert(sizeof(box) == 16 && sizeof(wire) == WIRE_LEAST + WIRE_TEXT, "the same numbers on both sides");

typedef struct { int n; uint8_t bytes[WIRE_MOST]; } wire_in; /* what came of the next message so far */
int wire_socket(const char *path, int listening);                /* listens there, or connects to it; -1: it cannot */
int wire_send(int sock, const wire *m, int fd);                  /* fd: goes along, or -1. 0 sent, 1 the other side takes no more now, -1 it has gone */
int wire_take(int sock, wire_in *in, wire *m, int *fd, int wait);/* 1 a message, 0 none now, -1 it has gone or talks nonsense. *fd: what came along (yours to close), or -1 */
#endif
