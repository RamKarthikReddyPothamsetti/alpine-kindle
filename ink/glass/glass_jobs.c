/* glass_jobs.c: what is not finished yet, and what is worn out.
 *
 * A job is a part of the screen that some later round has to go on with: a page that needs more than one refresh, or
 * a part that moved in the fast mode and has to be finished when it rests. A round looks at every dot of the part
 * anew, so it does not matter what came in between. */
#include <string.h>
#include "glass_inside.h"

glass_job glass_take_job(glass *g, int i) {
    glass_job job = g->job[i];
    g->job[i] = g->job[--g->jobs];
    return job;
}
/* What moves in one place is one job. A page that rests takes over what is unfinished inside it, and other resting
 * parts that it touches. */
void glass_add_job(glass *g, box b, int moved, double due) {
    const box part = b;
    int fast = 0;
    for (int i = 0; i < g->jobs; i++) {
        const glass_job *j = &g->job[i];
        int same = moved ? j->moved && touching(b, j->b) : inside(j->b, b) || (!j->moved && touching(b, j->b));
        if (!same) continue;
        /* the picture that waits is not covered by the new one */
        fast |= moved && j->fast && !inside(j->b, part);
        b = box_join(b, j->b);
        glass_take_job(g, i);
        i = -1;                                               /* it is larger now: begin again */
    }
    if (g->jobs == GLASS_JOBS) {                              /* no place: join it with the one that grows least */
        int best = 0;
        for (int i = 1; i < g->jobs; i++)
            if (growth(b, g->job[i].b) < growth(b, g->job[best].b)) best = i;
        glass_job other = glass_take_job(g, best);
        b = box_join(b, other.b);
        moved = moved && other.moved;
    }
    g->job[g->jobs++] = (glass_job){.b = b, .due = due, .fast = fast && moved, .moved = moved};
}
void glass_put_back(glass *g, glass_job job) {
    if (g->jobs < GLASS_JOBS) g->job[g->jobs++] = job;
    else glass_add_job(g, job.b, job.moved, job.due);
}
void glass_lost(glass *g, box b) {
    for (int y = b.y; y < b.y + b.h; y++) memset(g->state[y] + b.x, UNKNOWN, b.w);
    g->unknown = box_join(g->unknown, b);
    glass_add_job(g, b, 0, glass_now(g) + 500);
}

/* ---- wear: every change without a flash leaves a little of the old picture ---- */
/* So many changed dots make one change of a place. */
static int one_change(int r, int c) { return (area(place_box(r, c)) + 15) / 16; }
static int limit(const glass *g, int r, int c) {
    return (g->dark ? GLASS_CHANGES_DARK : GLASS_CHANGES) * one_change(r, c);
}
/* A page of letters counts as one change, a single letter as much as it has dots. Pictures do not count: GL16 cleans
 * up after itself. Call it after glass_scan(), which has marked the cells. */
static void count_wear(glass *g, box b, int turned) {
    int full = 0;
    FOR_PLACES(b, pr, pc) {
        int n = 0;
        box part = box_cut(b, place_box(pr, pc));
        FOR_CELLS(part, r, c) n += g->cell[DU4][r][c].n + g->cell[SETTLE][r][c].n + g->cell[FINISH][r][c].n;
        g->worn[pr][pc] += n < one_change(pr, pc) ? n : one_change(pr, pc);
        full |= g->worn[pr][pc] >= limit(g, pr, pc);
    }
    if (full) FOR_PLACES(SCREEN, r, c)                        /* those that are half worn are flashed with it */
        if (g->worn[r][c] * 2 >= limit(g, r, c)) g->flash = box_join(g->flash, place_box(r, c));
    if (turned * 2 >= area(SCREEN)) g->flash = SCREEN;        /* light and dark changed places */
}
/* Rule 6: a flash goes when nothing is unfinished and all stands still. */
double glass_flash_time(const glass *g) {
    if (g->jobs || box_empty(g->flash)) return 1e18;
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
double glass_settle(glass *g, glass_job *job) {
    const int why = job->moved ? AFTER_MOVING : AT_REST;
    const box b = job->b;
    const double now = glass_now(g);
    g->round++;
    const glass_tally found = glass_scan(g, b, why);
    int kinds = 0, more = found.more, blocked = 0, failed = 0, second_step = 0;
    double until = 0;
    if (!job->counted && !found.count[INIT]) {
        job->counted = 1;
        count_wear(g, b, found.turned);
    }
    for (int p = 0; p < GLASS_PASSES; p++) kinds += found.count[p] > 0;
    for (int p = 0; p < GLASS_PASSES; p++) {
        if (!found.count[p]) continue;
        box part[8];
        int n = glass_boxes(g, p, b, part);
        /* First know what is there. And a first step of finishing must not run into a second one of other dots. */
        if ((found.count[INIT] && p != INIT) || (p == FINISH && second_step)) {
            more = 1;
            continue;
        }
        const glass_wave wave = glass_wave_of(g, p);
        /* it moves all dots of its box, so they must all stand still */
        const int full = p == INIT || (p == GL16 && kinds == 1);
        for (int i = 0; i < n; i++) {
            /* before the question, because it may show that something is late */
            glass_driver_ready(g, wave);
            double t = glass_blocked(g, part[i], wave, p == DU4 || p == FAST);
            if (t > 0) {
                blocked = 1;
                if (t > until) until = t;
                continue;
            }
            failed |= !glass_paint(g, part[i], why, p, full);
            second_step |= p == FINISH2;
        }
    }
    if (blocked) return until;
    if (found.count[INIT] && !failed) {                                  /* that was a flash, and now all is known */
        if (inside(g->unknown, b)) g->unknown = (box){0, 0, 0, 0};
        if (inside(g->flash, b)) g->flash = (box){0, 0, 0, 0};
    }
    if (!more) return 0;
    for (int i = 0; i < g->runs; i++)                         /* the next round goes on when this one is done */
        if (g->run[i].round == g->round && g->run[i].end > until) until = g->run[i].end;
    return until > now ? until : now + 50;
}
