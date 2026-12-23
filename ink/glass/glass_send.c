/* glass_send.c: what the driver holds, and what may be sent to it when.
 *
 * The driver takes a refresh at once, but reads its dots some time later, and joins refreshes that touch and wait. So
 * sending has rules (number 1 is kept by glass_dots.c and glass_boxes(), number 6 by glass_flash_time()):
 *   1. Dots that are right already are not sent. Boxes fit tightly around what changed; two become one when that is
 *      cheaper.
 *   2. Before dots are written for another mode, the driver must have read the last ones.
 *   3. A refresh with a dot that still moves waits in the driver, and what waits may be joined with the next one,
 *      whatever mode that has. So over a refresh that had to wait only the same mode may follow, and only where a
 *      skipped step does no harm: the fast modes and DU4 (`may_follow`). These may also go over any refresh that did
 *      not have to wait: a page follows a tap at once.
 *   4. All others wait until everything in their box stands still. That is asked, not only reckoned.
 *   5. The display holds 16 refreshes at once. When it is full, a page waits here and not in the driver, and only the
 *      newest is sent.
 *   6. A flash comes when nothing is unfinished and nothing moved for a while. */
#include "glass_inside.h"
#define FRAME 11.77             /* ms */

static int is_wave(const glass_run *r, glass_wave wave) { return r->mode == wave.mode && r->told == wave.told; }

int glass_boxes(glass *g, int pass, box b, box out[8]) {
    int n = 0;
    FOR_CELLS(b, r, c) {
        glass_cell *cell = &g->cell[pass][r][c];
        if (!cell->n) continue;
        cell->n = 0;
        box q = {cell->x0, cell->y0, cell->x1 - cell->x0, cell->y1 - cell->y0};
        int best = -1;
        for (int i = 0; i < n; i++)
            if (best < 0 || growth(out[i], q) < growth(out[best], q)) best = i;
        if (best >= 0 && (n == 8 || growth(out[best], q) < GLASS_JOIN)) out[best] = box_join(out[best], q);
        else out[n++] = q;
    }
    /* A box that grew may be near another one now: begin again after each join. */
    for (int i = 0; i < n; i++)
        for (int j = i + 1; j < n; j++) {
            if (growth(out[i], out[j]) >= GLASS_JOIN) continue;
            out[i] = box_join(out[i], out[j]);
            out[j] = out[--n];
            i = -1;
            break;
        }
    return n;
}

/* ---- rule 2 ---- */
/* Asks for all of them, not only the last: the last may have been joined with an early one and be read before those
 * between. */
static void wait_until_read(glass *g) {
    double start = glass_now(g);
    for (int i = 0; i < g->runs; i++) {
        glass_run *r = &g->run[i];
        if (!r->unread) continue;
        g->out.taken(g->out.me, r->marker);
        r->unread = 0;
        double now = glass_now(g);
        if (now <= start + 2) continue;
        /* it is read only now, so it is done later than reckoned */
        double end = now + r->length * (1 + r->waits);
        if (r->end < end) r->end = end;
    }
}
void glass_driver_ready(glass *g, glass_wave wave) {
    if (g->last_mode != wave.mode || g->last_told != wave.told) wait_until_read(g);
}

/* ---- rules 3 to 5 ---- */
static void wait_and_forget(glass *g, int i) {
    g->out.done(g->out.me, g->run[i].marker);
    g->run[i] = g->run[--g->runs];
}
void glass_forget(glass *g) {
    const double now = glass_now(g);
    for (int i = 0; i < g->runs; i++)
        if (g->run[i].end <= now) wait_and_forget(g, i--);
}
/* The driver makes one box of this one and those of the same kind that it has not read yet, if they touch: also of
 * the dots between them. */
static box as_joined(const glass *g, box b, glass_wave wave) {
    for (int i = 0; i < g->runs; i++) {
        const glass_run *r = &g->run[i];
        if (!r->unread || !is_wave(r, wave) || !touching(b, r->b) || inside(r->b, b)) continue;
        b = box_join(b, r->b);
        i = -1;                                               /* it is larger now: begin again */
    }
    return b;
}
int glass_held(const glass *g) {
    int n = g->runs;
    /* one that waits for some of its dots can take two places */
    for (int i = 0; i < g->runs; i++) n += g->run[i].waits;
    return n;
}
double glass_blocked(glass *g, box b, glass_wave wave, int may_follow) {
    double now = glass_now(g), until = 0;
    b = as_joined(g, b, wave);
    for (int i = 0; i < g->runs; i++) {
        glass_run *r = &g->run[i];
        if (!touching(b, r->b)) continue;
        if (r->round == g->round && !r->waits) continue;      /* one round never sends the same dot twice */
        if (now >= r->end) {
            wait_and_forget(g, i--);
            continue;
        }
        if (may_follow && (!r->waits || (is_wave(r, wave) && !r->full))) continue;
        if (r->end > until) until = r->end;
    }
    while (glass_held(g) > GLASS_RUNS - 3) {                  /* finishing needs three places */
        int first = 0;
        for (int i = 1; i < g->runs; i++)
            if (g->run[i].end < g->run[first].end) first = i;
        double end = g->run[first].end;
        if (now < end) return until > end ? until : end;
        wait_and_forget(g, first);
    }
    return until;
}

int glass_send(glass *g, box b, glass_wave wave, int full, unsigned behind) {
    unsigned marker = g->out.send(g->out.me, b, wave.mode, full, wave.told);
    if (!marker) return 0;
    const double now = glass_now(g);
    const double reading = 5 + 27.0 * area(b) / area(SCREEN), length = glass_frames(g, wave) * FRAME;
    double start = now;
    int waits = 0;
    /* It begins when the dots under it stand still. */
    for (int i = 0; i < g->runs; i++) {
        glass_run *r = &g->run[i];
        if (!touching(b, r->b) || (r->round == g->round && r->marker != behind) || r->end <= now) continue;
        waits = 1;
        double end = r->end;
        /* Of one kind there is one that moves and one that waits; all further ones are joined with that. */
        if (is_wave(r, wave) && end > now + reading + length) end = now + reading + length;
        if (end > start) start = end;
    }
    /* What the driver joins has one box and one end, and all of it waits if a part of it does. Twice, because a later
     * one can move the start. */
    b = as_joined(g, b, wave);
    for (int again = 0; again < 2; again++)
        for (int i = 0; i < g->runs; i++) {
            glass_run *r = &g->run[i];
            if (!r->unread || !is_wave(r, wave) || !inside(r->b, b)) continue;
            waits |= r->waits;
            r->waits = waits;
            if (r->end > start + reading + length) start = r->end - reading - length;
            r->end = start + reading + length;
            r->b = b;
        }
    const double end = start + reading + length;
    /* One that waits takes the newest dots, so it may have to wait for these, too. */
    for (int i = 0; i < g->runs; i++) {
        glass_run *r = &g->run[i];
        if (r->waits && is_wave(r, wave) && touching(b, r->b) && r->end < end) r->end = end;
    }
    g->run[g->runs++] = (glass_run){
        .b = b, .mode = wave.mode, .full = full, .told = wave.told, .round = g->round,
        .waits = waits, .unread = 1, .marker = marker, .end = end, .length = length,
    };
    g->last = marker;
    g->last_mode = wave.mode;
    g->last_told = wave.told;
    /* joined with another, it would flash what lies between, too */
    if (full) wait_until_read(g);
    return 1;
}
