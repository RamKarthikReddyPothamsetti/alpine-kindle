/* glass.c: what the other programs call. It ties the parts together (glass_inside.h lists them) and has what belongs
 * to moving pages. */
#include <string.h>
#include "glass_inside.h"

static double rest_time(const glass *g) { return g->own ? GLASS_REST_OWN : GLASS_REST_A2; }

/* A page that rested has soft greys, or a picture has its own, and the fast mode moves nothing out of them. So the
 * first moving picture takes those dots to black or white by DU4 (0.28 s, once for each movement) while the fast mode
 * takes the others, and the greys come back when all is finished. Our own waveform knows the soft ones. */
static void free_greys(glass *g, box b) {
    const int greys = g->own ? PICTURE_GREYS : SOFT_GREYS | PICTURE_GREYS;
    const glass_tally found = glass_scan(g, b, BEFORE_MOVING);
    int blocked = 0;
    for (int p = DU4; p <= DU; p++) {
        if (!found.count[p]) continue;
        box part[8];
        const int n = glass_boxes(g, p, b, part);
        const glass_wave wave = glass_wave_of(g, p);
        for (int i = 0; i < n; i++) {
            glass_driver_ready(g, wave);
            if (glass_blocked(g, part[i], wave, p == DU4) > 0) blocked = 1;   /* the next picture takes them along */
            else glass_paint(g, part[i], BEFORE_MOVING, p, 0);
        }
    }
    if (blocked) return;
    FOR_CELLS(b, r, c)
        if (inside(cell_box(r, c), b)) g->greys[r][c] &= ~greys;
}
/* One picture of a part that moves. Returns until when it has to wait, 0: it is sent. */
static double move(glass *g, glass_page page, box b) {
    const int greys = g->own ? PICTURE_GREYS : SOFT_GREYS | PICTURE_GREYS;
    int found = 0;
    g->round++;
    FOR_CELLS(b, r, c) found |= g->greys[r][c] & greys;
    if (found) {
        if (page.dots) glass_keep(g, page, b);
        page.dots = 0;
        free_greys(g, b);
    }
    const glass_wave wave = glass_wave_of(g, FAST);
    glass_driver_ready(g, wave);
    double until = glass_blocked(g, b, wave, 1);
    if (until > 0) {
        if (page.dots) glass_keep(g, page, b);
        return until;
    }
    glass_fast_rows(g, page, b);
    box part[8];
    int n = glass_boxes(g, FAST, b, part);
    if (glass_held(g) + 2 * n > GLASS_RUNS)                   /* no place for so many */
        while (n > 1) part[0] = box_join(part[0], part[--n]);
    for (int i = 0; i < n; i++)
        if (!glass_send(g, part[i], wave, 0, 0)) glass_lost(g, part[i]);
    return 0;
}

int glass_open(glass *g, const glass_out *out, int own) {
    int unknown_kind = own && (own < 10 || own > 17);
    memset(g, 0, sizeof *g);
    g->out = *out;
    g->pushes = unknown_kind ? 0 : own;
    g->told = -1;
    g->warm = g->degrees = 18;
    g->moved = -1e18;
    g->unknown = SCREEN;
    memset(g->state, UNKNOWN, sizeof g->state);
    memset(g->want, WHITE, sizeof g->want);
    glass_set_rules(g);
    return unknown_kind ? -1 : 0;
}
void glass_show(glass *g, const uint8_t *dots, int stride, box b, enum look look, int moving) {
    const glass_page page = {dots, stride, look};
    b = box_cut(b, SCREEN);
    if (box_empty(b)) return;
    if (overlap(b, g->film.b)) g->film.on = 0;
    const double now = glass_now(g);
    const int fast = moving || look == LOOK_FILM || look == LOOK_PRESS;
    glass_set_rules(g);
    if (g->dark_new) {
        g->flash = SCREEN;
        g->dark_new = 0;
    }
    if (fast && !overlap(b, g->unknown)) {
        if (look != LOOK_PRESS) g->moved = now;
        double until = move(g, page, b);
        glass_add_job(g, b, 1, until > 0 ? until : now + rest_time(g));
        glass_job *job = &g->job[g->jobs - 1];
        if (job->fast && until <= 0) job->due = now;          /* another part of it still waits for its picture */
        job->fast |= until > 0;
        return;
    }
    glass_keep(g, page, b);
    glass_add_job(g, b, 0, now);
    glass_job job = glass_take_job(g, g->jobs - 1);
    job.due = glass_settle(g, &job);
    if (job.due > 0) glass_put_back(g, job);
}
double glass_next(const glass *g) {
    double t = glass_flash_time(g);
    for (int i = 0; i < g->jobs; i++)
        if (g->job[i].due < t) t = g->job[i].due;
    return t;
}

static void flash(glass *g) {
    const box b = g->flash;
    glass_set_rules(g);
    g->round++;
    const glass_wave wave = glass_wave_of(g, INIT);
    glass_driver_ready(g, wave);
    if (glass_blocked(g, b, wave, 0) > 0) return;
    g->flash = (box){0, 0, 0, 0};
    if (overlap(b, g->film.b)) g->film.on = 0;
    FOR_PLACES(b, r, c)
        if (inside(place_box(r, c), b)) g->worn[r][c] = 0;
    if (!glass_send(g, b, wave, 1, 0)) glass_lost(g, b);
}
void glass_turn(glass *g) {
    const double now = glass_now(g);
    for (int left = g->jobs; left > 0 && g->jobs; left--) {   /* each job once, the most urgent first */
        int first = 0;
        for (int i = 1; i < g->jobs; i++)
            if (g->job[i].due < g->job[first].due) first = i;
        if (g->job[first].due > now) break;
        glass_job job = glass_take_job(g, first);
        if (job.fast) {
            double until = move(g, (glass_page){0}, job.b);
            job.fast = until > 0;
            job.due = until > 0 ? until : now + rest_time(g);
        } else {
            job.due = glass_settle(g, &job);
            if (job.due <= 0) continue;
        }
        glass_put_back(g, job);
    }
    if (glass_flash_time(g) <= now) flash(g);
}
void glass_flash(glass *g) {
    g->flash = SCREEN;
    g->moved = -1e18;
    glass_turn(g);
}
/* The driver is told two degrees less than the sensor says, so the ink rather gets a little more than it needs; above
 * 26 nothing gets faster. Without a sensor, or with one that cannot be right: 18, which the driver takes by itself. */
void glass_warm(glass *g, int degrees) {
    g->degrees = degrees >= 60 || degrees < -30 ? 18 : degrees > 0 ? degrees : 0;
    if (degrees >= 60 || degrees < -30) g->warm = 18;
    else if (degrees >= 28) g->warm = 26;
    else g->warm = degrees > 2 ? degrees - 2 : 0;
}
void glass_dark(glass *g, int on) {
    if (g->dark == !!on) return;
    g->dark = !!on;
    g->dark_new = 1;
}
