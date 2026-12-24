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
/* Jobs that touch become one: it goes when the last of them may, and clean if one of them wants that. */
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
        new = (glass_job){box_join(new.b, j.b), new.due > j.due ? new.due : j.due, new.fast && j.fast, new.counted || j.counted, new.flash || j.flash};
        i = -1;                                               /* it is larger now: begin again */
    }
    g->job[g->jobs++] = new;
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
        n += g->cell[DU4][r][c].n + g->cell[SETTLE][r][c].n + g->cell[FINISH][r][c].n;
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
void glass_forget_marks(glass *g, box b) {
    FOR_CELLS(b, r, c) for (int p = 0; p < GLASS_PASSES; p++) g->cell[p][r][c].n = 0;
}
/* The flash that is due comes as this new page: he sees something else anyway. Never by itself, while he reads. */
int glass_page_flashes(glass *g, box b, int turned, int count) {
    if (count) count_wear(g, b);
    if (turned * 2 >= area(SCREEN)) g->old = SCREEN;          /* light and dark changed places */
    return !box_empty(g->old) && another_page(g, b);
}
/* For the rules it is then as if nobody knew what is there. But GC16 counts wrong from the soft greys, and from dots that still lack
 * pushes. Those blink with the others, stay what they are, and go their usual way right after. For the soft ones, the edges of old
 * letters, that is soon enough. What lacks pushes looks right already: glass_settle() has seen to that. */
static void forget_all(glass *g, box b) {
    glass_forget_marks(g, b);
    for (int y = b.y; y < b.y + b.h; y++)
        for (int x = b.x; x < b.x + b.w; x++)
            if (!is_unfinished(g->state[y][x]) && !is_soft(g->state[y][x])) g->state[y][x] = UNKNOWN;
    g->unknown = box_join(g->unknown, b);
    if (inside(g->old, b)) g->old = (box){0, 0, 0, 0};
    FOR_PLACES(b, r, c)
        if (inside(place_box(r, c), b)) g->worn[r][c] = 0;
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

/* ---- finishing ---- */
/* One pass over a box: its dots, then the refresh. Finishing takes two refreshes, one over the other: A2 to a grey,
 * which pushes nothing and only changes what the driver believes, and DU from there. */
int glass_paint(glass *g, box b, int why, int pass, int full) {
    glass_wave wave = glass_wave_of(g, pass);
    unsigned behind = 0;
    int ok = 1;
    if (pass == FINISH || pass == FINISH2) {
        glass_detour_rows(g, b, why, pass);
        ok = glass_send(g, b, wave, 0, 0);
        behind = g->last;
        wave = (glass_wave){MODE_DU, glass_finish_of(g, pass)->told};
        glass_driver_ready(g, wave);
    }
    glass_pass_rows(g, b, why, pass);
    if (ok && glass_send(g, b, wave, full, behind)) return 1;
    glass_lost(g, b);
    return 0;
}
/* The passes that glass_scan() found, each in a few boxes. around: in boxes that go around what moves. only: bits of the passes that may go
 * now, 0: all. Returns until when the next round has to wait, 0: there is nothing more to do. */
typedef struct { double until; int sent; } round_done;            /* sent: all of it, and nothing failed */
static round_done passes(glass *g, box b, int why, const glass_tally *found, int around, int only) {
    const double now = glass_now(g);
    int kinds = 0, more = found->more, failed = 0, second_step = 0;
    round_done done = {0, 1};
    for (int p = 0; p < GLASS_PASSES; p++) kinds += found->count[p] > 0;
    /* Beside films the display's places are few: first black and white, in as large boxes as there are, and the greys after it. */
    if (around) only = found->count[FINISH2] ? 1 << FINISH2 : found->count[FINISH] ? 1 << FINISH : 0;
    for (int p = 0; p < GLASS_PASSES; p++) {
        if (!found->count[p]) continue;
        if (only && !(only >> p & 1)) {
            FOR_CELLS(SCREEN, r, c) g->cell[p][r][c].n = 0;
            more = 1;
            continue;
        }
        box part[8];
        int left = 0;
        const int n = around ? glass_boxes_around(g, p, part, &left) : glass_boxes(g, p, b, part);
        /* First know what is there. And a first step of finishing must not run into a second one of other dots. */
        if ((found->count[INIT] && p != INIT) || (p == FINISH && second_step) || left) more = 1;
        if ((found->count[INIT] && p != INIT) || (p == FINISH && second_step)) continue;
        const glass_wave wave = glass_wave_of(g, p);
        /* it moves all dots of its box, so they must all stand still */
        const int full = p == INIT || (p == GL16 && kinds == 1 && !around);
        for (int i = 0; i < n; i++) {
            /* before the question, because it may show that something is late */
            glass_driver_ready(g, wave);
            const double t = glass_blocked(g, part[i], wave, p == DU4 || p == FAST);
            if (t > 0) {
                done.sent = 0;
                if (t > done.until) done.until = t;
                continue;
            }
            if (!glass_paint(g, part[i], why, p, full)) failed = 1;
            second_step |= p == FINISH2;
        }
    }
    if (!done.sent || !more) return (round_done){done.until, done.sent && !failed};
    done.sent = !failed;
    for (int i = 0; i < g->runs; i++)                         /* the next round goes on when this one is done */
        if (g->run[i].round == g->round && g->run[i].end > done.until) done.until = g->run[i].end;
    if (done.until <= now) done.until = now + 50;
    return done;
}
double glass_settle(glass *g, glass_job *job) {
    const box b = job->b;
    g->round++;
    glass_tally found = glass_scan(g, b, AT_REST);
    if (!job->counted && !found.count[INIT]) job->counted = 1, job->flash = glass_page_flashes(g, b, found.turned, 1);
    /* A flash leaves dots that lack pushes as they are. Those of the last page (all of it, if he was quick; the thing he has pressed)
     * would stand black on the new one. So they go first, and then they lack nothing. That takes 0.12 s and begins when all stands still,
     * so that the flash follows at once and he does not see pieces of the new page in the old one. */
    if (job->flash && (found.count[FAST] || found.count[FINISH2])) {
        const double still = glass_still_at(g, b);
        if (!still) return passes(g, b, AT_REST, &found, 0, 1 << FAST | 1 << FINISH2).until;
        glass_forget_marks(g, b);
        return still;
    }
    if (job->flash) forget_all(g, b), job->flash = 0, found = glass_scan(g, b, AT_REST);
    const round_done done = passes(g, b, AT_REST, &found, 0, 0);
    if (found.count[INIT] && done.sent) {      /* that was a flash, and now all is known */
        if (inside(g->unknown, b)) g->unknown = (box){0, 0, 0, 0};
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
    glass_tally all = {{0}, 0, 0};
    uint8_t rests[GLASS_ROWS][GLASS_COLS];
    g->round++;
    FOR_CELLS(SCREEN, r, c) {
        const int next = waits(g, cell_box(r, c));
        if (g->open[r][c] && next == 2) g->touched[r][c] = now;
        const int later = next || beside_film(g, cell_box(r, c)); /* what is beside a film is finished when it pauses */
        rests[r][c] = g->open[r][c] && !later && g->touched[r][c] <= still ? g->open[r][c] : 0;
        g->avoid[r][c] = later || (g->open[r][c] && !rests[r][c]);
    }
    for (int kind = OPEN; kind <= COUNTED; kind++) {
        FOR_CELLS(SCREEN, r, c) {
            if (rests[r][c] != kind) continue;
            const glass_tally found = glass_scan(g, cell_box(r, c), AFTER_MOVING);
            for (int p = 0; p < GLASS_PASSES; p++) all.count[p] += found.count[p];
            all.more |= found.more;
            g->open[r][c] = COUNTED;
        }
        if (kind == OPEN) count_wear(g, SCREEN);
    }
    g->finish_at = passes(g, SCREEN, AFTER_MOVING, &all, 1, 0).until;
    if (g->finish_at > 0) return;
    FOR_CELLS(SCREEN, r, c) if (rests[r][c]) g->open[r][c] = FINISHED;
}
