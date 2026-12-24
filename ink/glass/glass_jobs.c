/* glass_jobs.c: what waits, what is not finished yet, and what is worn out.
 *
 * A job is a part of the screen whose newest picture could not be sent at once, or a page that needs more than one
 * refresh. What the fast mode has drawn is finished later, cell by cell: each when it has been still for a moment, whatever
 * goes on beside it. A round looks at every dot anew, so it does not matter what came in between. */
#include <string.h>
#include "glass_inside.h"

glass_job glass_take_job(glass *g, int i) {
    glass_job job = g->job[i];
    g->job[i] = g->job[--g->jobs];
    return job;
}
/* Would the two together lie over a film that neither of them lies over? */
static int covers_film(const glass *g, box a, box b) { return has_film(g, box_join(a, b)) && !has_film(g, a) && !has_film(g, b); }
/* Jobs that touch become one: it goes when the last of them may, and the larger one says how. A small thing that changes beside a page that moves under his
 * finger goes fast with it and is finished later: clean, it would hold the whole page up for the time of a clean refresh. */
void glass_add_job(glass *g, glass_job new) {
    for (int i = 0; i < g->jobs; i++) {
        /* without a free place: the one that grows least */
        int other = touching(new.b, g->job[i].b) && !covers_film(g, new.b, g->job[i].b) ? i : -1;
        if (other < 0 && g->jobs == GLASS_JOBS && i == g->jobs - 1) {
            other = 0;
            for (int k = 1; k < g->jobs; k++)
                if (growth(new.b, g->job[k].b) < growth(new.b, g->job[other].b)) other = k;
        }
        if (other < 0) continue;
        const glass_job j = glass_take_job(g, other);
        const box both = box_join(new.b, j.b);
        const int fast = area(new.b) >= area(j.b) ? new.fast : j.fast;
        new = (glass_job){both, new.due > j.due ? new.due : j.due, fast && !overlap(both, g->unknown), new.page};
        i = -1;                                               /* it is larger now: begin again */
    }
    g->job[g->jobs++] = new;
}
double glass_waits(const glass *g, box b) {
    double t = 0;
    for (int i = 0; i < g->jobs; i++)
        if (overlap(b, g->job[i].b) && g->job[i].due > t) t = g->job[i].due;
    return t;
}
void glass_lost(glass *g, box b) {
    for (int y = b.y; y < b.y + b.h; y++) memset(g->state[y] + b.x, UNKNOWN, b.w);
    g->unknown = box_join(g->unknown, b);
    glass_add_job(g, (glass_job){.b = b, .due = glass_now(g) + 500});
}

/* ---- wear: every change without a flash leaves a little of the old picture ---- */
/* So many changed dots make one change of a place. */
static int one_change(int r, int c) { return (area(place_box(r, c)) + 15) / 16; }
static int limit(const glass *g, int r, int c) {
    return (g->dark ? GLASS_CHANGES_DARK : GLASS_CHANGES) * one_change(r, c);
}
/* A page of letters counts as one change, a single letter as much as it has dots. Pictures do not count: GL16 cleans
 * up after itself. */
static int new_dots(const glass *g, box b) {
    int n = 0;
    FOR_CELLS(b, r, c)
        n += g->cell[DU4][r][c].n + g->cell[SETTLE][r][c].n + g->cell[TELL][r][c].n;
    return n;
}
static void count_wear(glass *g, box b) {
    int full = 0;                                             /* more than one change at once is none */
    FOR_PLACES(b, r, c) {
        const int n = new_dots(g, box_cut(b, place_box(r, c)));
        g->worn[r][c] += n < one_change(r, c) ? n : one_change(r, c);
        full |= g->worn[r][c] >= limit(g, r, c);
    }
    if (full) FOR_PLACES(SCREEN, r, c)                        /* those that are half worn go with it */
        if (g->worn[r][c] * 2 >= limit(g, r, c)) g->old = box_join(g->old, place_box(r, c));
}
/* Another program was there, and how often it changed something nobody has counted. */
void glass_half_worn(glass *g) { FOR_PLACES(SCREEN, r, c) g->worn[r][c] = limit(g, r, c) / 2; }
/* Another page: something new in most places of the screen. */
static int another_page(const glass *g, box b) {
    int all = 0, new = 0;
    FOR_PLACES(SCREEN, r, c) all++;
    FOR_PLACES(b, r, c) {
        int n = 0;
        const box part = box_cut(b, place_box(r, c));
        FOR_CELLS(part, y, x) for (int p = 0; p < GLASS_PASSES; p++) n += g->cell[p][y][x].n;
        new += n * 4 >= one_change(r, c);
    }
    return new * 2 >= all;
}
static void forget_marks(glass *g, int pass) { FOR_CELLS(SCREEN, r, c) g->cell[pass][r][c].n = 0; }
/* The flash that is due comes as this new page: he sees something else anyway. Never by itself, while he reads. */
static int page_flashes(glass *g, box b, int turned) {
    count_wear(g, b);
    if (turned * 2 >= area(SCREEN)) g->old = SCREEN;          /* light and dark changed places */
    return !box_empty(g->old) && another_page(g, b);
}
/* For the rules it is then as if nobody knew what is there: GC16 drives every dot to both walls, whatever it lacked. */
static void forget_all(glass *g, box b) {
    for (int p = 0; p < GLASS_PASSES; p++) forget_marks(g, p);
    for (int y = b.y; y < b.y + b.h; y++) memset(g->state[y] + b.x, UNKNOWN, b.w);
    g->unknown = box_join(g->unknown, b);
    /* All that the page touches begins anew. If a strip that it leaves out counted on, every page of this shape would flash from now on. */
    g->old = (box){0, 0, 0, 0};
    FOR_PLACES(b, r, c) g->worn[r][c] = 0;
}
/* Rule 6: a flash that was asked for goes when nothing is unfinished and all stands still. */
double glass_flash_time(const glass *g) {
    if (g->jobs || box_empty(g->flash) || glass_unfinished(g, SCREEN)) return 1e18;
    if (overlap(g->flash, g->unknown)) return 1e18;           /* the first page there brings a flash with it */
    double t = g->moved + GLASS_QUIET;
    for (int i = 0; i < g->runs; i++)
        if (touching(g->flash, g->run[i].b) && g->run[i].end > t) t = g->run[i].end;
    return t;
}

/* ---- one round ---- */
/* In b a page follows what the driver still holds back or has not read, for instance what he pressed. Perhaps the driver skips that step and goes from the
 * shade before it right to the new one. A clean dot does not mind. One that lacked pushes does: it was to get all of them by that step. So
 * those that turn now count as dots that the driver believes to be grey, for the way on from there is right in both cases (comes: this
 * refresh is about to go). Those that only become softer are finished first. page: as for glass_scan(). */
static void skipped(glass *g, glass_page page, box b, int comes) {
    for (int i = 0; i < g->runs; i++) {
        const glass_run *r = &g->run[i];
        const box both = box_cut(b, r->b);
        if (r->round == g->round || (glass_read_by(r) <= glass_now(g) && glass_held_until(g, r) <= glass_now(g))) continue;
        FOR_CELLS(both, row, col) {
            const box part = box_cut(both, cell_box(row, col));
            if (!g->open[row][col]) continue;                 /* here no dot lacks pushes */
            if (page.dots) glass_keep(g, page, part);
            for (int y = part.y; y < part.y + part.h; y++)
                for (int x = part.x; x < part.x + part.w; x++) {
                    uint8_t *s = &g->state[y][x], w = g->want[y][x];
                    if (*s == UNKNOWN || *s == FAST_BLACK || *s == FAST_WHITE) continue;
                    if (comes && is_light(*s) != is_light(w)) *s = is_light(*s) ? TOLD_WHITE : TOLD_BLACK;
                    if (!comes && *s == WHITE && w != WHITE && is_light(w)) *s = PALE_WHITE;
                    if (!comes && *s == BLACK && w != BLACK && !is_light(w)) *s = PALE_BLACK;
                }
        }
    }
}
int glass_send_pass(glass *g, box b, int why, int pass, int full) {
    if (!glass_send(g, b, glass_wave_of(g, pass), full)) {
        glass_lost(g, b);
        return 0;
    }
    /* What lacked pushes there has them when this one is done, not before: until then its cells may not count as finished. */
    const double begins = g->run[g->runs - 1].start;
    if (why == AT_REST) FOR_CELLS(b, r, c) if (g->touched[r][c] < begins) g->touched[r][c] = begins;
    return 1;
}
int glass_paint(glass *g, box b, int why, int pass, int full) {
    if (pass == DU4) skipped(g, (glass_page){0}, b, 1);
    glass_pass_rows(g, b, why, pass);
    return glass_send_pass(g, b, why, pass, full);
}
/* Each box takes one of the display's places, or two. When those run short, all become one. */
static int few(const glass *g, box part[8], int n) {
    if (glass_held(g) + 2 * n > GLASS_PLACES) while (n > 1) part[0] = box_join(part[0], part[--n]);
    return n;
}
/* The passes that glass_scan() found, each in a few boxes. took: its dots are written already, and nothing is in its way. around: in boxes that go around what moves.
 * Returns until when the next round has to wait, 0: there is nothing more to do. */
typedef struct { double until; int sent; } round_done;            /* sent: all of it, and nothing failed */
static round_done passes(glass *g, box b, int why, const glass_tally *found, int took, int around) {
    const double now = glass_now(g);
    /* First know what is there. And one step of finishing after the other: first all black and white, in as large boxes as there are,
     * because beside films the display's places are few, and the greys after it. */
    const int written = took != NONE && found->count[took];
    const int first = around && written ? took : found->count[INIT] ? INIT : around && found->count[TELL] ? TELL : around && found->count[FINISH] ? FINISH : NONE;
    int kinds = 0, more = found->more, failed = 0;
    round_done done = {0, 1};
    for (int p = 0; p < GLASS_PASSES; p++) kinds += found->count[p] > 0;
    if (written) {                                            /* before the others: they would take it along */
        box part[8];
        int n = few(g, part, glass_boxes(g, took, b, part));
        while (n > 0) failed |= !glass_send_pass(g, part[--n], why, took, took == GL16 && kinds == 1);
    }
    for (int p = 0; p < GLASS_PASSES; p++) {
        if (!found->count[p] || p == took) continue;
        /* Settling leaves black and white where a soft grey is wanted, and DU4 would take that on. A page goes first. */
        const int other = p == SETTLE && why == AT_REST ? DU4 : p == DU4 && why == AFTER_MOVING ? SETTLE : p;
        if ((first != NONE && p != first) || (p == TELL && found->pale) || (other != p && found->count[other])) {
            forget_marks(g, p);
            more = 1;
            continue;
        }
        box part[8];
        int left = 0;
        const int n = around ? glass_boxes_around(g, p, part, &left) : few(g, part, glass_boxes(g, p, b, part));
        more |= left;
        const glass_wave wave = glass_wave_of(g, p);
        /* it moves all dots of its box, so they must all stand still */
        const int full = p == INIT || (p == GL16 && kinds == 1 && !around);
        for (int i = 0; i < n; i++) {
            /* before the question, because it may show that something is late */
            glass_driver_ready(g, wave);
            const double t = glass_blocked(g, part[i], wave, p == DU4 || p == FAST);
            if (t > 0) {
                if (done.sent || t < done.until) done.until = t;      /* what can go first, goes first */
                done.sent = 0;
                continue;
            }
            if (!glass_paint(g, part[i], why, p, full)) failed = 1;
        }
    }
    if (!done.sent || !more) return (round_done){done.until, done.sent && !failed};
    done.sent = !failed;
    for (int i = 0; i < g->runs; i++)                         /* the next round goes on when this one is done */
        if (g->run[i].round == g->round && g->run[i].end > done.until) done.until = g->run[i].end;
    if (done.until <= now) done.until = now + 50;
    return done;
}
/* What is left of the part that nobody knows. A page may come in several pieces, and none of them covers all of it. */
static void look_for_unknown(glass *g) {
    const box b = g->unknown;
    g->unknown = (box){0, 0, 0, 0};
    for (int y = b.y; y < b.y + b.h; y++)
        if (memchr(g->state[y] + b.x, UNKNOWN, b.w)) g->unknown = box_join(g->unknown, (box){b.x, y, b.w, 1});
}
double glass_settle(glass *g, glass_page page, glass_job *job) {
    const box b = job->b;
    const glass_wave flash = glass_wave_of(g, INIT);
    const int kind = page.look == LOOK_PICTURE ? GL16 : DU4;
    int took = NONE, may_flash = 1;
    g->round++;
    if (page.dots) {
        /* Its dots are written before it is known whether a flash is due, so the driver must be ready for that, too. Over something that the
         * driver still holds back the flash would have to wait: then he gets his page now, and the flash comes with the next one. */
        glass_driver_ready(g, flash);
        if (!overlap(b, g->unknown) && !(glass_blocked(g, b, glass_wave_of(g, kind), kind == DU4) > 0)) took = kind;
        else glass_keep(g, page, b), page.dots = 0;
        may_flash = took == NONE || !(glass_blocked(g, b, flash, 1) > 0);
    }
    skipped(g, page, b, 0);
    if (took == DU4) skipped(g, page, b, 1);
    glass_tally found = glass_scan(g, page, b, AT_REST, took);
    if (!box_empty(job->page) && !found.count[INIT] && page_flashes(g, job->page, found.turned) && may_flash) {
        forget_all(g, b);
        took = NONE;
        found = glass_scan(g, (glass_page){0}, b, AT_REST, NONE);
    }
    job->page = (box){0, 0, 0, 0};
    const round_done done = passes(g, b, AT_REST, &found, took, 0);
    if (found.count[INIT] && done.sent) {      /* that was a flash, and now all is known */
        look_for_unknown(g);
        if (inside(g->flash, b)) g->flash = (box){0, 0, 0, 0};
        if (inside(g->old, b)) g->old = (box){0, 0, 0, 0};
    }
    return done.until;
}

/* ---- finishing what the fast mode has drawn (rule 7) ---- */
double glass_rest_time(const glass *g) { return g->own ? GLASS_REST_OWN : GLASS_REST_A2; }
void glass_touch(glass *g, box b, int drawn) {
    const double now = glass_now(g);
    FOR_CELLS(b, r, c) {
        if (drawn) g->open[r][c] = OPEN;
        g->touched[r][c] = now;
    }
}
int glass_unfinished(const glass *g, box b) {
    FOR_CELLS(b, r, c) if (g->open[r][c]) return 1;
    return 0;
}
/* A cell whose newest picture still waits is not finished: it will move. Nor is one beside it: what waits goes first. */
static int waits(const glass *g, box b) {
    int beside = 0;
    for (int i = 0; i < g->jobs; i++) {
        if (overlap(b, g->job[i].b)) return 2;
        beside |= touching(b, g->job[i].b);
    }
    return beside;
}
double glass_finish_time(const glass *g) {
    const double rest = glass_rest_time(g), pauses = g->film.heard + FILM_PAUSES;
    double t = 1e18;
    FOR_CELLS(SCREEN, r, c) {
        if (!g->open[r][c] || g->touched[r][c] + rest >= t || waits(g, cell_box(r, c))) continue;
        const double due = g->touched[r][c] + rest;
        if (due >= pauses || !beside_film(g, cell_box(r, c))) t = due;
        else if (pauses < t) t = pauses;
    }
    if (t >= 1e18) return t;
    return t > g->finish_at ? t : g->finish_at;
}
/* A cell that has to stay as it is for now counts as one that moves: no box may cover it. */
void glass_finish_round(glass *g) {
    const double now = glass_now(g);
    const double still = now - glass_rest_time(g);
    glass_tally all = {{0}, 0, 0, 0};
    uint8_t rests[GLASS_ROWS][GLASS_COLS];
    int fresh = 0, moves = g->jobs > 0 || !box_empty(g->unknown);
    g->round++;
    FOR_CELLS(SCREEN, r, c) {
        const int next = waits(g, cell_box(r, c));
        if (g->open[r][c] && next == 2) g->touched[r][c] = now;
        const int later = next || beside_film(g, cell_box(r, c)); /* what is beside a film is finished when it pauses */
        rests[r][c] = g->open[r][c] && !later && g->touched[r][c] <= still ? g->open[r][c] : 0;
        g->avoid[r][c] = later || (g->open[r][c] && !rests[r][c]);
        fresh |= rests[r][c] == OPEN, moves |= g->avoid[r][c];
    }
    /* When all stands still, the dots of the next step are written while they are counted. Which step that is, is a guess; a wrong one goes
     * first, too. */
    int took = NONE;
    glass_forget(g);
    if (!moves && !g->runs) took = g->own ? SETTLE : fresh ? TELL : g->last_mode == MODE_A2 ? FINISH : DU4;
    if (took != NONE) glass_driver_ready(g, glass_wave_of(g, took));
    for (int kind = OPEN; kind <= COUNTED; kind++) {
        FOR_CELLS(SCREEN, r, c) {
            box row = {0, 0, 0, 0};                           /* cells side by side are looked at together */
            for (; c < GLASS_COLS && rests[r][c] == kind; c++) row = box_join(row, cell_box(r, c)), g->open[r][c] = COUNTED;
            if (box_empty(row)) continue;
            const glass_tally found = glass_scan(g, (glass_page){0}, row, AFTER_MOVING, took);
            for (int p = 0; p < GLASS_PASSES; p++) all.count[p] += found.count[p];
            all.more |= found.more;
        }
        if (kind == OPEN) count_wear(g, SCREEN);
    }
    g->finish_at = passes(g, SCREEN, AFTER_MOVING, &all, took, 1).until;
    if (g->finish_at > 0) return;
    FOR_CELLS(SCREEN, r, c) if (rests[r][c]) g->open[r][c] = FINISHED;
}
