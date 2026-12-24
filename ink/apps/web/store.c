#include "store.h"
#include <stdlib.h>
#include <string.h>

enum { NOWHERE = 65535 };

/* ---- where a row is ---- */

static void empty(finder *f) { memset(f->slot, 0xFF, sizeof f->slot); }
static int held(const finder *f, int i) { return f->slot[i] == NOWHERE ? -1 : f->lap[i] * STORE + i; } /* the row that is found at i */
static uint8_t *dots_of(store *s, int slot) { return s->dots + (long)slot * s->bytes; }
const uint8_t *store_row(const store *s, int row) {
    if (row < 0 || row >= ROW_MOST || held(s->now, row % STORE) != row) return 0;
    return s->dots + (long)s->now->slot[row % STORE] * s->bytes;
}
static void all_free(store *s) { s->frees = s->slots; for (int i = 0; i < s->slots; i++) s->free[i] = (uint16_t)(s->slots - 1 - i); }
void store_open(store *s, int wide) { s->now = s->find, s->next = s->find + 1, s->spare = s->find + 2, store_new(s, 0, wide); }
void store_new(store *s, uint32_t edition, int wide) {
    s->edition = edition, s->coming = 0, s->wide = wide, s->bytes = (wide + 7) / 8, s->slots = STORE_BYTES / s->bytes;
    if (s->slots > STORE) s->slots = STORE;
    empty(s->now), all_free(s);
}

/* ---- rows that have another place now ---- */

static uint32_t number(const uint8_t *p) { return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24; }
int store_moved(store *s, uint32_t old, uint32_t edition, const uint8_t *pieces, int n) { /* several can come before the PAGE, one after the other */
    const finder *was = !old ? 0 : old == s->coming ? s->next : old == s->edition ? s->now : 0;
    if (!was || !edition || n > PIECES) return 0;
    empty(s->spare);
    for (; n > 0; n--, pieces += 12) {
        uint32_t from = number(pieces), many = number(pieces + 4), to = number(pieces + 8);
        for (uint32_t k = 0, all = many < STORE ? many : STORE; k < all; k++) {
            int i = (int)((from + k) % STORE), row = held(was, i);
            if (row < 0 || (uint32_t)row - from >= many || (uint32_t)row - from + to >= ROW_MOST) continue;
            uint32_t now = (uint32_t)row - from + to;
            s->spare->slot[now % STORE] = was->slot[i], s->spare->lap[now % STORE] = (uint16_t)(now / STORE); /* two rows for one place: the later one stays, here and there */
        }
    }
    finder *f = s->next;
    s->next = s->spare, s->spare = f, s->coming = edition;
    return 1;
}
int store_turns(store *s, uint32_t edition, int wide) {
    if (!s->coming || edition != s->coming || wide != s->wide) return 0;
    finder *f = s->now;
    uint8_t used[STORE] = {0};
    s->now = s->next, s->next = f, s->edition = edition, s->coming = 0, s->frees = 0;
    for (int i = 0; i < STORE; i++) {
        uint16_t *slot = &s->now->slot[i];
        if (*slot != NOWHERE && used[*slot]++) *slot = NOWHERE; /* pieces that overlap: a row cannot be in two places */
    }
    for (int i = s->slots; i-- > 0;) if (!used[i]) s->free[s->frees++] = (uint16_t)i;
    return 1;
}

/* ---- rows that come ---- */

/* PackBits: below 128 so many bytes and one more follow as they are; above it the next byte 257 less so many times; 128 is nothing. Does it give just `want` bytes? */
static int gives(const uint8_t *p, int n, long want) {
    while (n > 0) {
        int c = *p, takes = c < 128 ? c + 2 : c > 128 ? 2 : 1;
        if (takes > n || (want -= c < 128 ? c + 1 : c > 128 ? 257 - c : 0) < 0) return 0;
        p += takes, n -= takes;
    }
    return !want;
}
typedef struct { const uint8_t *p; int plain, same; } packed;
static void unpack(packed *u, uint8_t *to, int n) { /* the next n bytes. A run may go on into the next row */
    while (n > 0) {
        if (!u->plain && !u->same) { int c = *u->p++; if (c < 128) u->plain = c + 1; else if (c > 128) u->same = 257 - c; continue; }
        int k = u->plain ? u->plain : u->same;
        if (k > n) k = n;
        if (u->plain) memcpy(to, u->p, (size_t)k), u->p += k, u->plain -= k;
        else { memset(to, *u->p, (size_t)k); if (!(u->same -= k)) u->p++; }
        to += k, n -= k;
    }
}
/* Where the dots of a new row go; -1: nowhere, he is far away from it. */
static int slot_for(store *s, int row) {
    int i = row % STORE;
    if (abs(row - s->near) > s->slots / 2) return -1;
    if (s->now->slot[i] != NOWHERE) return s->now->slot[i];
    if (!s->frees) for (int k = 0; k < STORE; k++) {
        int r = held(s->now, k);
        if (r >= 0 && abs(r - s->near) > s->slots * 3 / 8) s->free[s->frees++] = s->now->slot[k], s->now->slot[k] = NOWHERE;
    }
    return s->frees ? s->free[--s->frees] : -1;
}
int store_put(store *s, int row, int many, const uint8_t *p, int n, int *from, int *to) {
    packed u = {p, 0, 0};
    *from = *to = 0;
    if (row < 0 || many < 1 || row > ROW_MOST - many || !gives(p, n, (long)many * s->bytes)) return 0;
    s->coming = 0; /* rows for the page as it was: what was said of its next edition is not true any more */
    for (int r = row; r < row + many; r++) {
        uint8_t line[WIDEST / 8];
        const uint8_t *was = store_row(s, r);
        unpack(&u, line, s->bytes);
        if (was && !memcmp(was, line, (size_t)s->bytes)) continue;
        int slot = slot_for(s, r);
        if (slot < 0 && !was) continue;
        if (slot < 0) s->free[s->frees++] = s->now->slot[r % STORE], s->now->slot[r % STORE] = NOWHERE; /* no room for it, but as it was it is not right any more */
        else memcpy(dots_of(s, slot), line, (size_t)s->bytes), s->now->slot[r % STORE] = (uint16_t)slot, s->now->lap[r % STORE] = (uint16_t)(r / STORE);
        if (!*to) *from = r;
        *to = r + 1;
    }
    return *to > 0;
}

/* ---- what stands on the glass ---- */

void layers_set(store *s, const layer *all, int n) {
    layer new[LAYERS];
    int end = 0;
    if (n > LAYERS) n = LAYERS;
    for (int i = 0; i < n; i++) {
        new[i] = all[i], new[i].at = -1, new[i].from = new[i].to = 0;
        for (int k = 0; k < s->layers; k++) {
            layer *l = &s->layer[k];
            if (l->number == all[i].number && l->w == all[i].w && l->h == all[i].h) { new[i].at = l->at, new[i].from = l->from, new[i].to = l->to, l->number = -1; break; }
        }
    }
    for (int done = -1;;) { /* those that stay move up to the front, in the order in which they lie, so none lands on another */
        int next = -1;
        for (int i = 0; i < n; i++) if (new[i].at > done && (next < 0 || new[i].at < new[next].at)) next = i;
        if (next < 0) break;
        int size = new[next].h * layer_bytes(&new[next]);
        done = new[next].at, memmove(s->bars + end, s->bars + done, (size_t)size), new[next].at = end, end += size;
    }
    for (int i = 0; i < n; i++) {
        int size = new[i].h * layer_bytes(&new[i]);
        if (new[i].at < 0 && size <= LAYER_BYTES - end) new[i].at = end, end += size;
    }
    memcpy(s->layer, new, (size_t)n * sizeof *new), s->layers = n;
}
int layer_put(store *s, int number, int row, int many, const uint8_t *p, int n, int *from, int *to) {
    packed u = {p, 0, 0};
    int i = 0;
    while (i < s->layers && s->layer[i].number != number) i++;
    layer *l = &s->layer[i];
    *from = *to = 0;
    if (i == s->layers || l->at < 0 || row < 0 || many < 1 || row > l->h - many || !gives(p, n, (long)many * layer_bytes(l))) return -1;
    if (l->to && (row > l->to || row + many < l->from)) return -1; /* a hole between: they come again */
    int was = layer_here(l);
    for (int r = row; r < row + many; r++) {
        uint8_t line[WIDEST / 8], *here = s->bars + l->at + r * layer_bytes(l);
        unpack(&u, line, layer_bytes(l));
        if (was && !memcmp(here, line, (size_t)layer_bytes(l))) continue;
        memcpy(here, line, (size_t)layer_bytes(l));
        if (!*to) *from = r;
        *to = r + 1;
    }
    if (!l->to || row < l->from) l->from = row;
    if (row + many > l->to) l->to = row + many;
    if (!was && layer_here(l)) *from = 0, *to = l->h; /* now it can be seen, all of it */
    return *to && layer_here(l) ? i : -1;
}
