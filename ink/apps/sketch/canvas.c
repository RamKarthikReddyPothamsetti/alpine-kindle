/* canvas.c: see canvas.h. A step he can take back is the dots of every little square (a tile) that the line touched, as they were and as they became, packed. Taking a step
 * back or forward only puts those squares in. So a line costs as much memory as it is long, and a full page of scribbles still fits. */
#include "canvas.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

enum { TS = 32, TX = (CANVAS_W + TS - 1) / TS, TY = CANVAS_H / TS, TILES = TX * TY,
       WORST = 2 * TS * TS,                          /* a tile of noise, packed */
       ARENA = 12 << 20, RECS = 600,                 /* the steps: bytes, and how many at most (the oldest go first) */
       PEND = TILES * (4 + WORST),                   /* what the line that is drawn now has covered: every tile as it was */
       STAGE = TILES * (6 + 2 * WORST) };            /* the step that is made of it */
_Static_assert(CANVAS_H % TS == 0, "tiles fit");

struct canvas {
    uint8_t *px, *arena, *pend, *stage;
    uint32_t used, pend_n;                            /* bytes of the arena used; bytes of pend used */
    struct { uint32_t at, len; } rec[RECS];
    int recs, cur;                                    /* steps made; the first `cur` of them are done, the others can be done again */
    uint8_t touched[TILES];
    int tool, drawing;
    float r, step, x, y, mx, my;                      /* the pen's radius; dots from one round dot to the next; the last place; the middle between the last two */
    box dirty, span;                                  /* what this call drew on; what the whole line has drawn on */
};

static const float radius[TOOLS] = {1.5f, 3.5f, 8, 24};
static int light(void) { int was = kit_now()->board ? KIT_DAY : KIT_DARK; kit_use(KIT_DAY); return was; }
static void put16(uint8_t *p, unsigned v) { p[0] = (uint8_t)v, p[1] = (uint8_t)(v >> 8); }
static unsigned get16(const uint8_t *p) { return p[0] | (unsigned)p[1] << 8; }

/* ---- packing: runs of the same dot, as (dot, how many) ---- */
static int pack(const uint8_t *src, int w, int h, int stride, uint8_t *out, int room) {
    int n = 0, run = 0, v = -1;
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++) {
            int b = src[(long)y * stride + x];
            if (b == v && run < 255) { run++; continue; }
            if (run) { if (n + 2 > room) return -1; out[n++] = (uint8_t)v, out[n++] = (uint8_t)run; }
            v = b, run = 1;
        }
    if (run) { if (n + 2 > room) return -1; out[n++] = (uint8_t)v, out[n++] = (uint8_t)run; }
    return n;
}
static int unpack(const uint8_t *in, int n, uint8_t *dst, int w, int h, int stride) { /* 1: exactly w x h dots */
    int x = 0, y = 0;
    for (int i = 0; i + 1 < n; i += 2) {
        for (int left = in[i + 1]; left > 0;) {
            int part = w - x < left ? w - x : left;
            if (y >= h) return 0;
            memset(dst + (long)y * stride + x, in[i], (size_t)part);
            left -= part, x += part;
            if (x == w) x = 0, y++;
        }
        if (!in[i + 1]) return 0;
    }
    return y == h && x == 0;
}

/* ---- tiles ---- */
static box tile_box(int t) { int x = t % TX * TS, y = t / TX * TS; return (box){x, y, CANVAS_W - x < TS ? CANVAS_W - x : TS, TS}; }
static uint8_t *tile_at(const canvas *c, int t) { box b = tile_box(t); return c->px + (long)b.y * CANVAS_W + b.x; }
static int tile_pack(const canvas *c, int t, uint8_t *out) { box b = tile_box(t); return pack(tile_at(c, t), b.w, b.h, CANVAS_W, out, WORST); }

/* The first time a line covers a tile, it is kept as it was. */
static void touch(canvas *c, box b) {
    int x0 = b.x / TS, x1 = (b.x + b.w - 1) / TS, y0 = b.y / TS, y1 = (b.y + b.h - 1) / TS;
    for (int ty = y0; ty <= y1; ty++)
        for (int tx = x0; tx <= x1; tx++) {
            int t = ty * TX + tx;
            if (c->touched[t]) continue;
            int n = tile_pack(c, t, c->pend + c->pend_n + 4);
            put16(c->pend + c->pend_n, (unsigned)t), put16(c->pend + c->pend_n + 2, (unsigned)n);
            c->pend_n += 4 + (uint32_t)n, c->touched[t] = 1;
        }
}
static box inside(box b) { return box_cut(b, (box){0, 0, CANVAS_W, CANVAS_H}); }

/* ---- the steps ---- */
/* Room for a step of `len` bytes at the end. What could have been done again is gone, and so are the oldest steps if they must go. */
static uint8_t *make_room(canvas *c, uint32_t len) {
    c->recs = c->cur;
    c->used = c->recs ? c->rec[c->recs - 1].at + c->rec[c->recs - 1].len : 0;
    int d = 0;
    uint32_t shift = 0;
    for (;; d++) {
        shift = d < c->recs ? c->rec[d].at : c->used;
        if (c->used - shift + len <= ARENA && c->recs - d < RECS) break;
    }
    if (d) {
        memmove(c->arena, c->arena + shift, c->used - shift);
        memmove(c->rec, c->rec + d, (size_t)(c->recs - d) * sizeof *c->rec);
        c->recs -= d, c->used -= shift;
        for (int i = 0; i < c->recs; i++) c->rec[i].at -= shift;
    }
    return c->arena + c->used;
}
/* The tiles of the line that is finished become a step, when they changed at all. */
static int finish(canvas *c) { /* 1: there is a new step */
    uint8_t now[WORST], *out = c->stage + 2;
    int count = 0;
    for (uint32_t at = 0; at < c->pend_n;) {
        int t = (int)get16(c->pend + at), old = (int)get16(c->pend + at + 2), n = tile_pack(c, t, now);
        const uint8_t *was = c->pend + at + 4;
        at += 4 + (uint32_t)old, c->touched[t] = 0;
        if (n == old && !memcmp(was, now, (size_t)n)) continue;
        put16(out, (unsigned)t), put16(out + 2, (unsigned)old), put16(out + 4, (unsigned)n);
        memcpy(out + 6, was, (size_t)old), memcpy(out + 6 + old, now, (size_t)n);
        out += 6 + old + n, count++;
    }
    c->pend_n = 0;
    if (!count) return 0;
    put16(c->stage, (unsigned)count);
    uint32_t len = (uint32_t)(out - c->stage);
    uint8_t *to = make_room(c, len);
    memcpy(to, c->stage, len);
    c->rec[c->recs].at = c->used, c->rec[c->recs].len = len, c->cur = ++c->recs, c->used += len;
    return 1;
}
static box apply(canvas *c, const uint8_t *rec, int newer) {
    box all = {0, 0, 0, 0};
    const uint8_t *p = rec + 2;
    for (unsigned i = 0, count = get16(rec); i < count; i++) {
        int t = (int)get16(p), old = (int)get16(p + 2), n = (int)get16(p + 4);
        box b = tile_box(t);
        unpack(p + 6 + (newer ? old : 0), newer ? n : old, tile_at(c, t), b.w, b.h, CANVAS_W);
        all = box_join(all, b), p += 6 + old + n;
    }
    return all;
}
int canvas_can(const canvas *c) { return (c->cur > 0 ? CAN_UNDO : 0) | (c->cur < c->recs ? CAN_REDO : 0); }
int canvas_steps(const canvas *c) { return c->cur; }
int canvas_undo(canvas *c, box *changed) {
    *changed = (box){0, 0, 0, 0};
    if (c->drawing || !c->cur) return 0;
    *changed = apply(c, c->arena + c->rec[c->cur - 1].at, 0), c->cur--;
    return 1;
}
int canvas_redo(canvas *c, box *changed) {
    *changed = (box){0, 0, 0, 0};
    if (c->drawing || c->cur == c->recs) return 0;
    *changed = apply(c, c->arena + c->rec[c->cur].at, 1), c->cur++;
    return 1;
}
void canvas_wipe(canvas *c, box *changed) {
    *changed = (box){0, 0, 0, 0};
    if (c->drawing) return;
    touch(c, (box){0, 0, CANVAS_W, CANVAS_H});
    memset(c->px, 255, (size_t)CANVAS_W * CANVAS_H);
    if (finish(c)) *changed = (box){0, 0, CANVAS_W, CANVAS_H};
}

/* ---- the pen: round dots from place to place, so the edge is as even as a dot of the kit ---- */
static void dot(canvas *c, float x, float y) {
    box b = inside((box){(int)floorf(x - c->r - 2), (int)floorf(y - c->r - 2), (int)ceilf(2 * c->r + 5), (int)ceilf(2 * c->r + 5)});
    if (box_empty(b)) return;
    touch(c, b);
    paper p = {c->px, CANVAS_W, CANVAS_H, CANVAS_W, {0, 0, CANVAS_W, CANVAS_H}};
    kit_pen k = kit_take(&p, 1);
    kit_disc(&k, x, y, c->r, c->tool != TOOL_ERASER);
    c->dirty = box_join(c->dirty, b), c->span = box_join(c->span, b);
}
/* From a, bending towards b, to c: a smooth way through the middles of the places that the finger gave. */
static void bend(canvas *c, float ax, float ay, float bx, float by, float cx, float cy) {
    int n = (int)ceilf((hypotf(bx - ax, by - ay) + hypotf(cx - bx, cy - by)) / c->step);
    for (int i = 1; i <= n; i++) {
        float t = (float)i / (float)n, u = 1 - t;
        dot(c, u * u * ax + 2 * u * t * bx + t * t * cx, u * u * ay + 2 * u * t * by + t * t * cy);
    }
}
static void leg(canvas *c, float x, float y) {
    if (hypotf(x - c->x, y - c->y) < 1) return; /* the panel's own trembling */
    float mx = (c->x + x) / 2, my = (c->y + y) / 2;
    bend(c, c->mx, c->my, c->x, c->y, mx, my);
    c->mx = mx, c->my = my, c->x = x, c->y = y;
}
void canvas_begin(canvas *c, int tool, float x, float y, box *changed) {
    *changed = (box){0, 0, 0, 0};
    if (c->drawing || tool < 0 || tool >= TOOLS) return;
    int was = light();
    c->tool = tool, c->r = radius[tool], c->step = fminf(fmaxf(c->r * .3f, .8f), 4), c->drawing = 1;
    c->dirty = c->span = (box){0, 0, 0, 0};
    c->x = c->mx = x, c->y = c->my = y;
    dot(c, x, y);
    kit_use(was), *changed = c->dirty;
}
void canvas_to(canvas *c, float x, float y, box *changed) {
    *changed = (box){0, 0, 0, 0};
    if (!c->drawing) return;
    int was = light();
    c->dirty = (box){0, 0, 0, 0};
    leg(c, x, y);
    kit_use(was), *changed = c->dirty;
}
void canvas_end(canvas *c, float x, float y, box *changed) {
    *changed = (box){0, 0, 0, 0};
    if (!c->drawing) return;
    int was = light();
    c->dirty = (box){0, 0, 0, 0};
    leg(c, x, y), bend(c, c->mx, c->my, c->x, c->y, c->x, c->y);
    c->drawing = 0, finish(c);
    kit_use(was), *changed = c->dirty;
}
void canvas_cancel(canvas *c, box *changed) {
    *changed = (box){0, 0, 0, 0};
    if (!c->drawing) return;
    for (uint32_t at = 0; at < c->pend_n;) {
        int t = (int)get16(c->pend + at), old = (int)get16(c->pend + at + 2);
        box b = tile_box(t);
        unpack(c->pend + at + 4, old, tile_at(c, t), b.w, b.h, CANVAS_W);
        at += 4 + (uint32_t)old, c->touched[t] = 0;
    }
    c->pend_n = 0, c->drawing = 0, *changed = c->span;
}
int canvas_drawing(const canvas *c) { return c->drawing; }

/* ---- on a page ---- */
void canvas_show(const canvas *c, paper *p, int top, int dark) {
    box all = box_cut(p->clip, (box){0, 0, p->w, p->h}), part = box_cut(all, (box){0, top, CANVAS_W, CANVAS_H});
    for (int y = part.y; y < part.y + part.h; y++) {
        const uint8_t *from = c->px + (long)(y - top) * CANVAS_W + part.x;
        uint8_t *to = p->px + (long)y * p->stride + part.x;
        if (dark) for (int x = 0; x < part.w; x++) { uint8_t ink = (uint8_t)(255 - from[x]); if (ink > to[x]) to[x] = ink; }
        else for (int x = 0; x < part.w; x++) if (from[x] < to[x]) to[x] = from[x];
    }
}

/* ---- life ---- */
canvas *canvas_open(void) {
    canvas *c = calloc(1, sizeof *c);
    if (!c) return 0;
    c->px = malloc((size_t)CANVAS_W * CANVAS_H), c->arena = malloc(ARENA), c->pend = malloc(PEND), c->stage = malloc(STAGE);
    if (!c->px || !c->arena || !c->pend || !c->stage) { canvas_close(c); return 0; }
    memset(c->px, 255, (size_t)CANVAS_W * CANVAS_H);
    return c;
}
void canvas_close(canvas *c) {
    if (!c) return;
    free(c->px), free(c->arena), free(c->pend), free(c->stage), free(c);
}
uint8_t *canvas_dots(canvas *c) { return c->px; }
void canvas_fresh(canvas *c) { c->recs = c->cur = 0, c->used = c->pend_n = 0, c->drawing = 0, memset(c->touched, 0, sizeof c->touched); }
