/* glass.c: what the other programs call. It ties the parts together (glass_inside.h lists them) and has what belongs
 * to moving pages. */
#include <math.h>
#include <string.h>
#include "glass_inside.h"

/* A page that rested has soft greys, or a picture has its own, and the fast mode moves nothing out of them. So DU4 takes
 * those dots to black or white (0.28 s, once for each movement) while the fast mode takes the others, and the greys come back
 * when all is finished. Our own waveform knows the soft ones. */
static int has_greys(const glass *g, box b) {
    const int greys = g->own ? PICTURE_GREYS : SOFT_GREYS | PICTURE_GREYS | HALF_DOTS;
    FOR_CELLS(b, r, c) if (g->greys[r][c] & greys) return 1;
    return 0;
}
/* Everything under them has to stand still: then none of them waits, and pictures in the fast mode may follow at once.
 * Returns whether all are on their way, or there are none. */
static int free_greys(glass *g, box b) {
    const glass_tally found = glass_scan(g, b, BEFORE_MOVING);
    int left = 0;
    static const int kinds[3] = {DU4, DU, FINISH2};
    for (int k = 0; k < 3; k++) {
        const int p = kinds[k];
        if (!found.count[p]) continue;
        box part[8];
        const int n = glass_boxes(g, p, b, part);
        const glass_wave wave = glass_wave_of(g, p);
        for (int i = 0; i < n; i++) {
            glass_driver_ready(g, wave);
            if (glass_blocked(g, part[i], wave, p == DU4) > 0) left = 1;
            else glass_paint(g, part[i], BEFORE_MOVING, p, 0);
        }
    }
    FOR_CELLS(b, r, c) if (g->greys[r][c]) g->greys[r][c] = glass_greys_in(g, cell_box(r, c));
    return !left;
}
/* The soft edges of letters under an arrow stay as they are until it rests: they are few, and to free them takes longer than
 * two of its pictures. Only where it would be lost in the grey they are freed. Letters have about 60 such dots under it, a
 * grey ground has all of its 700. */
static int greys_may_stay(const glass *g, box b) {
    int stuck = 0;
    FOR_CELLS(b, r, c) if (g->greys[r][c] & PICTURE_GREYS) return 0;
    for (int y = b.y; y < b.y + b.h; y++)
        for (int x = b.x; x < b.x + b.w; x++) stuck += (is_soft(g->state[y][x]) || is_half(g->state[y][x])) && !is_soft(g->want[y][x]);
    return stuck * 8 <= area(b);
}
/* Is all of it on the glass already? */
static int is_there(const glass *g, box b) {
    for (int y = b.y; y < b.y + b.h; y++)
        if (memcmp(g->state[y] + b.x, g->want[y] + b.x, b.w)) return 0;
    return 1;
}
/* Do light and dark change places on more than half of the screen? Every eighth row tells it. */
static int turns_over(const glass *g, glass_page page, box b) {
    int n = 0;
    for (int y = b.y; y < b.y + b.h; y += 8) {
        const uint8_t *dots = page.dots ? page.dots + (long)y * page.stride + b.x : 0, *want = g->want[y] + b.x, *state = g->state[y] + b.x;
        for (int x = 0; x < b.w; x++) n += (dots ? dots[x] >> 7 : want[x] >> 4) != (state[x] >> 4);
    }
    return n * 16 >= area(SCREEN);
}
/* One picture in the fast mode. Returns until when it has to wait, or greys of the old one have to; 0: all is sent. */
static double fast(glass *g, glass_page page, box b, int moving) {
    int greys_wait = 0;
    int greys = has_greys(g, b);
    g->round++;
    if (greys && page.look == LOOK_ARROW) {
        if (page.dots) glass_keep(g, page, b);
        page.dots = 0;
        greys = !greys_may_stay(g, b);
    }
    if (greys && glass_still_at(g, b) > 0) greys_wait = 1;
    else if (greys) {
        if (page.dots) glass_keep(g, page, b);
        const int all = moving && page.dots && !g->own && !is_there(g, b);
        if (all) glass_loosen(g, b);
        greys_wait = !free_greys(g, b);
        if (all) glass_keep(g, page, b);
        page.dots = 0;
    }
    const glass_wave wave = glass_wave_of(g, FAST);
    glass_driver_ready(g, wave);
    const double until = glass_blocked(g, b, wave, 1);
    if (until > 0) {
        if (page.dots) glass_keep(g, page, b);
        return until;
    }
    glass_fast_rows(g, page, b);
    glass_touch(g, b, 1);
    if (page.look == LOOK_ARROW) FOR_CELLS(b, r, c) g->touched[r][c] += GLASS_REST_ARROW - glass_rest_time(g);
    box part[8];
    int n = glass_boxes(g, FAST, b, part);
    /* A page that scrolls is one box: each box takes one of the display's places, and when those are full the next
     * picture has to wait. Small things far apart stay apart, so that nothing between them is read. */
    int sum = 0;
    for (int i = 0; i < n; i++) sum += area(part[i]);
    if (sum * 4 >= area(b) || glass_held(g) + 2 * n > GLASS_PLACES)
        while (n > 1) part[0] = box_join(part[0], part[--n]);
    for (int i = 0; i < n; i++)
        if (!glass_send(g, part[i], wave, 0, 0)) glass_lost(g, part[i]);
    /* The picture does not wait for them. But what comes next does: they would never find their time under a film. */
    return greys_wait ? fmax(glass_still_at(g, b), glass_now(g) + 1) : 0;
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
static int goes_fast(const glass *g, enum look look, int moving) {
    return moving || look >= LOOK_FILM || (look == LOOK_TEXT && !g->dark);
}
/* page.dots 0: they are in `want` already. */
static void show(glass *g, glass_page page, box b, int moving) {
    const enum look look = page.look;
    if (overlap(b, g->film.b)) g->film.on = 0;
    const double now = glass_now(g);
    glass_set_rules(g);
    if (g->dark_new) {
        g->old = SCREEN;
        g->dark_new = 0;
    }
    const int small = look == LOOK_PRESS || look == LOOK_ARROW;                  /* what he presses, and the arrow: the page itself stands */
    int flashes = 0, quick = !overlap(b, g->unknown) && goes_fast(g, look, moving);
    if (!small && (moving || look == LOOK_FILM)) g->moved = now;
    for (int i = 0; i < g->jobs; i++)
        if (overlap(b, g->job[i].b)) {                        /* it goes with the one that waits there */
            if (page.dots) glass_keep(g, page, b);
            glass_add_job(g, (glass_job){.b = b, .due = g->job[i].due, .fast = quick, .counted = moving || look == LOOK_FILM || small});
            return;
        }
    if (quick && !moving && look == LOOK_TEXT && (!box_empty(g->old) || turns_over(g, page, b))) {    /* a flash is due with this page */
        if (page.dots) glass_keep(g, page, b);
        page.dots = 0;
        const glass_tally found = glass_scan(g, b, AT_REST);
        flashes = glass_page_flashes(g, b, found.turned, 0), quick = !flashes;
        glass_forget_marks(g, b);
    }
    if (quick) {
        const double until = fast(g, page, b, moving);
        if (until > 0) glass_add_job(g, (glass_job){.b = b, .due = until, .fast = 1, .counted = 1});
        return;
    }
    if (page.dots) glass_keep(g, page, b);
    glass_job job = {.b = b, .counted = flashes, .flash = flashes};
    job.due = glass_settle(g, &job);
    if (job.due > 0) glass_add_job(g, job);
}
/* Parts that lie side by side and can all go fast are one refresh, whatever is on them: he sees one page come, not pieces. */
void glass_show_parts(glass *g, const uint8_t *dots, int stride, const glass_part *part, int n, int moving) {
    for (int i = 0, end; i < n; i = end) {
        glass_page page = {dots, stride, part[i].look};
        box b = box_cut(part[i].b, SCREEN);
        for (end = i + 1; end < n && goes_fast(g, page.look, moving); end++) {
            const glass_page next = {dots, stride, part[end].look};
            const box more = box_cut(part[end].b, SCREEN);
            if (box_empty(more)) continue;
            if (growth(b, more) || !goes_fast(g, next.look, moving)) break;
            if (page.dots) glass_keep(g, page, b);
            glass_keep(g, next, more);
            b = box_join(b, more);
            page.dots = 0;
            if (next.look < page.look) page.look = next.look; /* a page of text with a drawing in it is a page of text */
        }
        if (!box_empty(b)) show(g, page, b, moving);
    }
}
void glass_show(glass *g, const uint8_t *dots, int stride, box b, enum look look, int moving) {
    glass_show_parts(g, dots, stride, &(glass_part){b, look}, 1, moving);
}
/* Finishing takes 0.35 s, and nothing else can move there meanwhile. So it does not begin under a finger. */
void glass_hold(glass *g, box b) {
    b = box_cut(b, SCREEN);
    if (!box_empty(b)) glass_touch(g, b, 0);
}
double glass_stands(const glass *g, box b) {
    double t = 0;
    for (int i = 0; i < g->runs; i++)
        if (touching(b, g->run[i].b) && g->run[i].end > glass_now(g) && g->run[i].end > t) t = g->run[i].end;
    return t;
}
double glass_next(const glass *g) {
    double t = glass_flash_time(g);
    const double finish = glass_finish_time(g);
    if (finish < t) t = finish;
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
    if (inside(g->old, b)) g->old = (box){0, 0, 0, 0};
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
        job.due = job.fast ? fast(g, (glass_page){0}, job.b, 0) : glass_settle(g, &job);
        if (job.due > 0) glass_add_job(g, job);
    }
    if (glass_finish_time(g) <= now) glass_finish_round(g);
    if (glass_flash_time(g) <= now) flash(g);
}
/* What is unfinished is finished first, and that at once: somebody wants it clean now. */
void glass_flash(glass *g) {
    g->flash = SCREEN;
    g->moved = -1e18;
    FOR_CELLS(SCREEN, r, c) g->touched[r][c] = -1e18;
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
