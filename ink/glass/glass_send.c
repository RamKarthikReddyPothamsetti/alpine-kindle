/* glass_send.c: what the driver holds, and what may be sent to it when.
 *
 * The driver takes a refresh at once, but reads its dots some time later, and joins refreshes that touch and wait. So
 * sending has rules (number 1 is kept by glass_dots.c and glass_boxes(), number 6 by glass_flash_time()):
 *   1. Dots that are right already are not sent. Boxes fit tightly around what changed; two become one when that is
 *      cheaper.
 *   2. Before dots are written for another mode, the driver must have read the last ones.
 *   3. A refresh with a dot that still moves waits in the driver, and what waits may be joined with the next one,
 *      whatever mode that has. So over a refresh that waits only the same mode may follow, and only the fast modes and DU4,
 *      because there a skipped step does no harm (`may_follow`; skipped() in glass_jobs.c). These may also go over any
 *      refresh that does not wait, or no longer: a page follows a tap at once.
 *   4. All others wait until everything in their box stands still. That is asked, not only reckoned.
 *   5. The display holds 16 refreshes at once. When it is full, a page waits here and not in the driver, and only the
 *      newest is sent.
 *   6. A flash comes when nothing is unfinished and nothing moved for a while. */
#include <math.h>
#include <string.h>
#include "glass_inside.h"
#define FRAME 11.77             /* ms */

static int is_wave(const glass_run *r, glass_wave wave) { return r->mode == wave.mode && r->told == wave.told; }

static box extent(const glass_cell *cell) { return (box){cell->x0, cell->y0, cell->x1 - cell->x0, cell->y1 - cell->y0}; }

int glass_boxes(glass *g, int pass, box b, box out[8]) {
    int n = 0;
    FOR_CELLS(b, r, c) {
        glass_cell *cell = &g->cell[pass][r][c];
        if (!cell->n) continue;
        cell->n = 0;
        const box q = extent(cell);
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
/* The rectangle of cells with the most to do, among those that hold no cell that is shut. In cells; w is 0 if there is none. */
static box fullest(const glass *g, int pass, uint8_t shut[GLASS_ROWS][GLASS_COLS]) {
    box best = {0, 0, 0, 0};
    for (int top = 0, most = 0; top < GLASS_ROWS; top++) {
        int sum[GLASS_COLS] = {0}, closed[GLASS_COLS] = {0};
        for (int low = top; low < GLASS_ROWS; low++)
            for (int c = 0, from = 0, all = 0; c < GLASS_COLS; c++) {
                sum[c] += g->cell[pass][low][c].n > 0;
                closed[c] |= shut[low][c];
                if (closed[c]) from = c + 1, all = 0;
                else if ((all += sum[c]) > most) most = all, best = (box){from, top, c + 1 - from, low + 1 - top};
            }
    }
    return best;
}
/* One cell lies between two of them: the driver would make one box of two that touch, and that could cover what moves. */
int glass_boxes_around(glass *g, int pass, box out[8], int *left) {
    uint8_t shut[GLASS_ROWS][GLASS_COLS];
    memcpy(shut, g->avoid, sizeof shut);
    int n = 0;
    while (n < 8) {
        const box in = fullest(g, pass, shut);
        if (box_empty(in)) break;
        box b = {0, 0, 0, 0};
        for (int r = in.y; r < in.y + in.h; r++)
            for (int c = in.x; c < in.x + in.w; c++) {
                if (g->cell[pass][r][c].n) b = box_join(b, extent(&g->cell[pass][r][c]));
                g->cell[pass][r][c].n = 0;
            }
        out[n++] = b;
        const box near = box_cut((box){b.x - GLASS_CELL_W, b.y - GLASS_CELL_H, b.w + 2 * GLASS_CELL_W, b.h + 2 * GLASS_CELL_H}, SCREEN);
        FOR_CELLS(near, r, c) shut[r][c] = 1;
    }
    FOR_CELLS(SCREEN, r, c) if (g->cell[pass][r][c].n) *left = 1, g->cell[pass][r][c].n = 0;
    return n;
}

/* ---- rule 2 ---- */
double glass_read_by(const glass_run *r) { return r->unread ? r->sent + glass_reading(r->b) + 20 : 0; }
/* Asks whether the driver has read this one, and waits for that. start: since when is being asked. */
static void ask_read(glass *g, glass_run *r, double start) {
    g->out.taken(g->out.me, r->marker);
    r->unread = 0;
    const double now = glass_now(g), end = now + r->length;
    /* it is read only now, so it is done later than reckoned. One that waits for others is read once more after them: that is in its end already */
    if (now > start + 2 && r->end < end) r->end = end;
}
/* All of them, not only the last: the last may have been joined with an early one and be read before those between. */
static void wait_until_read(glass *g, int all) {
    const double start = glass_now(g);
    for (int i = 0; i < g->runs; i++) {
        glass_run *r = &g->run[i];
        /* not all: those that must have been read by now. Else they would count for ever as some that may wait */
        if (r->unread && (all || start >= glass_read_by(r))) ask_read(g, r, start);
    }
}
void glass_driver_ready(glass *g, glass_wave wave) {
    wait_until_read(g, g->last_mode != wave.mode || g->last_told != wave.told);
}

/* ---- rules 3 to 5 ---- */
/* A picture of a film is marked as one that waits, for its dots stand still only by reckoning. But it is sent to begin at once. */
static int begins_later(const glass_run *r) { return r->start > r->sent; }
/* This one should be done by now: asks for that. One that waited for it cannot have begun before; how much later than reckoned it was done,
 * only an answer that took its time tells. */
static void wait_and_forget(glass *g, int i) {
    const box b = g->run[i].b;
    const double asked = glass_now(g);
    g->out.done(g->out.me, g->run[i].marker);
    g->run[i] = g->run[--g->runs];
    const double now = glass_now(g);
    for (int k = 0; k < g->runs; k++) {
        glass_run *r = &g->run[k];
        if (!r->waits || !begins_later(r) || !touching(b, r->b) || r->start >= now || r->end <= now) continue;
        r->start = now;
        if (now > asked + 2) r->end = now + glass_reading(r->b) + r->length;
    }
}
void glass_forget(glass *g) {
    for (int i = 0; i < g->runs; i++)
        if (g->run[i].end <= glass_now(g)) wait_and_forget(g, i), i = -1;     /* asking takes time: another one may be done by now */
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
double glass_still_at(const glass *g, box b) {
    double t = 0;
    for (int i = 0; i < g->runs; i++)
        if (overlap(b, g->run[i].b) && g->run[i].end > glass_now(g) && g->run[i].end > t) t = g->run[i].end;
    return t;
}
/* One that waits for some of its dots can take two places. */
int glass_held(const glass *g) {
    int n = 0;
    for (int i = 0; i < g->runs; i++) n += 1 + g->run[i].waits;
    return n;
}
/* Until when the driver holds this one back, at the latest: then its dots move, and nothing is joined with it any more. 0: it never did. */
double glass_held_until(const glass *g, const glass_run *r) {
    double start = r->start;
    if (!r->waits) return 0;
    for (int i = 0; begins_later(r) && i < g->runs; i++) {    /* it cannot have begun while an older one is not known to be done */
        const glass_run *old = &g->run[i];
        if (old->marker < r->marker && old->round != r->round && old->end > start && touching(old->b, r->b)) start = old->end;
    }
    return start + glass_reading(r->b) + 15;
}
/* How long a refresh is in the way of one in b: until its dots stand still. One that only touches b is in the way as long as it waits
 * itself, for the driver would make one of the two, whatever their kinds. 0: it is not. */
static double in_the_way(const glass *g, const glass_run *r, box b) {
    if (overlap(b, r->b)) return r->end;
    return touching(b, r->b) && glass_now(g) < glass_held_until(g, r) ? r->end : 0;
}
/* Would the driver's one box lie over something that moves, and this one alone would not? The parts of a page around a film: joined, they would wait
 * for the film, and the film for them. So the others are read first; what is read is not joined any more. Returns until when one of them is held back, for
 * that one is not read before; else 0. */
static double part_from_others(glass *g, box b, glass_wave wave) {
    const box all = as_joined(g, b, wave);
    const double now = glass_now(g);
    int between = 0;
    double held = 0;
    if (inside(all, b)) return 0;
    for (int i = 0; i < g->runs; i++) {
        const glass_run *r = &g->run[i];
        if (r->unread && is_wave(r, wave) && inside(r->b, all)) held = fmax(held, glass_held_until(g, r));
        else between |= r->end > now && in_the_way(g, r, all) && !in_the_way(g, r, b);
    }
    if (!between) return 0;
    if (held > now) return held;
    for (int i = 0; i < g->runs; i++)
        if (g->run[i].unread && is_wave(&g->run[i], wave) && inside(g->run[i].b, all)) ask_read(g, &g->run[i], now);
    return 0;
}
double glass_blocked(glass *g, box b, glass_wave wave, int may_follow) {
    glass_forget(g);
    double until = part_from_others(g, b, wave), now = glass_now(g);
    if (until > 0) return until;
    b = as_joined(g, b, wave);
    for (int i = 0; i < g->runs; i++) {
        glass_run *r = &g->run[i];
        double free = in_the_way(g, r, b);
        if (!free) continue;
        if (r->round == g->round && !r->waits) continue;      /* one round never sends the same dot twice */
        if (may_follow && (now >= glass_held_until(g, r) || (is_wave(r, wave) && !r->full))) continue;
        if (may_follow) free = now < r->start ? r->start : glass_held_until(g, r);      /* at its start it is asked what it waited for */
        if (free > until) until = free;
    }
    while (glass_held(g) > GLASS_PLACES - 3 || g->runs > GLASS_RUNS - 3) {
        int first = 0;
        for (int i = 1; i < g->runs; i++)
            if (g->run[i].end < g->run[first].end) first = i;
        double end = g->run[first].end;
        if (now < end) return until > end ? until : end;
        wait_and_forget(g, first);
    }
    return until;
}

int glass_send(glass *g, box b, glass_wave wave, int full) {
    /* What should be done by now is asked, so that this one certainly does not wait for it. (Since the reckoning is right no chance
     * sequence needs it any more; the real driver is up to 30 ms late when the processor has much to do.) */
    const double before = glass_now(g);
    for (int i = 0; i < g->runs; i++)
        if (g->run[i].end <= before && touching(b, g->run[i].b)) wait_and_forget(g, i--);
    unsigned marker = g->out.send(g->out.me, b, wave.mode, full, wave.told);
    if (!marker) return 0;
    const double now = glass_now(g);
    const double reading = glass_reading(b), length = glass_frames(g, wave) * FRAME;
    double start = now;
    int waits = 0;
    /* It begins when the dots under it stand still: under all of the box that the driver makes of it and others. */
    const box own = b;
    b = as_joined(g, b, wave);
    for (int i = 0; i < g->runs; i++) {
        glass_run *r = &g->run[i];
        if (!in_the_way(g, r, b) || r->round == g->round || r->end <= before) continue;
        if (r->unread && is_wave(r, wave) && !overlap(own, r->b)) continue;             /* the two go together, or side by side */
        waits = 1;
        double end = r->end;
        /* Of one kind there is one that moves and one that waits; all further ones are joined with that. */
        if (is_wave(r, wave) && end > now + reading + length) end = now + reading + length;
        if (end > start) start = end;
    }
    /* What the driver joins has one box and one end, and all of it waits if a part of it does. Twice, because a later
     * one can move the start. */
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
    /* One that still waits takes the newest dots, so it may have to wait for these, too. */
    for (int i = 0; i < g->runs; i++) {
        glass_run *r = &g->run[i];
        if (now < glass_held_until(g, r) && is_wave(r, wave) && touching(b, r->b) && r->end < end) r->start = start, r->end = end;
    }
    g->run[g->runs++] = (glass_run){
        .b = b, .mode = wave.mode, .full = full, .told = wave.told, .round = g->round,
        .waits = waits, .unread = 1, .marker = marker, .end = end, .length = length,
        .sent = now, .start = start,
    };
    g->last = marker;
    g->last_mode = wave.mode;
    g->last_told = wave.told;
    /* joined with another, it would flash what lies between, too */
    if (full) wait_until_read(g, 1);
    return 1;
}
