/* store.h: the rows of the page that are here, and what stands on the glass above them (host/web/PROTOCOL.md calls that layers). Numbers and dots only: no drawing, no clock, no line.
 * Nothing that comes from the line is trusted: what makes no sense is thrown away whole, and changes nothing.
 *
 * A row is its dots, 1 is black, wide / 8 bytes. Row r is found at r % STORE, so a page of any length has its place here. Where its dots lie is another matter: in one of `slots` places of one pool. So
 * when something comes in above (MOVED) only the numbers change and no dots are copied; and on a wide paper there are fewer slots, but the memory is the same. */
#ifndef WEB_STORE_H
#define WEB_STORE_H
#include <stdint.h>

enum { STORE = 16384, STORE_BYTES = STORE * 134,   /* that many rows of the usual width: eleven glasses */
       ROW_MOST = 1 << 28, WIDEST = 8192,          /* dots of a paper */
       PIECES = 1024,                              /* of one MOVED */
       LAYERS = 16, LAYER_BYTES = 1448 * 134 * 5 / 4 };
typedef struct { uint16_t lap[STORE], slot[STORE]; } finder;                    /* lap: row / STORE; slot: NOWHERE, it is not here */
typedef struct { int number, kind, x, y, w, h, at, from, to; } layer;           /* x of the paper, y of the glass; at: its dots in `bars`, -1: no room; from .. to: the rows of it that have come */
typedef struct {
    uint32_t edition, coming;                      /* of the rows that are here, 0: they are only kept to look at; of `next`, 0: there is none */
    int wide, bytes, slots, near;                  /* near: he looks here. When there is no room, the rows far from it go first */
    finder find[3], *now, *next, *spare;
    uint16_t free[STORE]; int frees;
    layer layer[LAYERS]; int layers;
    uint8_t dots[STORE_BYTES], bars[LAYER_BYTES];
} store;

void store_open(store *, int wide);
void store_new(store *, uint32_t edition, int wide);                            /* another page: no row of before is right */
int  store_moved(store *, uint32_t old, uint32_t edition, const uint8_t *pieces, int n); /* n times (from, how many, to). 1: noted, until store_turns */
int  store_turns(store *, uint32_t edition, int wide);                          /* the page has this edition now. 1: its rows were moved, and are here; else store_new() is due */
const uint8_t *store_row(const store *, int row);                               /* 0: it is not here */
int  store_put(store *, int row, int many, const uint8_t *packed, int n, int *from, int *to); /* 1: rows from .. to look different now */

void layers_set(store *, const layer *, int n);                                 /* all of them. One with the same number and size keeps its rows */
int  layer_put(store *, int number, int row, int many, const uint8_t *packed, int n, int *from, int *to); /* gives which layer, counted from 0, when rows from .. to of it look different; else -1 */
static inline int layer_here(const layer *l) { return l->at >= 0 && !l->from && l->to == l->h; }
static inline int layer_bytes(const layer *l) { return (l->w + 7) / 8; }
static inline const uint8_t *layer_row(const store *s, const layer *l, int row) { return layer_here(l) && row >= 0 && row < l->h ? s->bars + l->at + row * layer_bytes(l) : 0; }
#endif
