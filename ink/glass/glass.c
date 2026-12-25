/* glass.c: what the other programs call. It ties the parts together (glass_inside.h lists them) and has what belongs
 * to moving pages. */
#include <math.h>
#include <string.h>
#include "glass_inside.h"

/* The greys that the fast mode moves nothing out of. Our own waveform knows the soft ones. */
static int stuck_greys(const glass *g) { return g->own ? PICTURE_GREYS | TOLD_DOTS : SOFT_GREYS | PICTURE_GREYS | TOLD_DOTS; }
static int has_greys(const glass *g, box b) {
    FOR_CELLS(b, r, c) if (g->greys[r][c] & stuck_greys(g)) return 1;
    return 0;
}
/* When a page begins to move, DU4 takes those dots to black or white (0.28 s, once for each movement) while the fast mode takes the
 * others, and the greys come back when all is finished. Everything under them has to stand still: then none of them waits, and pictures
 * in the fast mode may follow at once. Returns whether all are on their way, or there are none. */
static int free_greys(glass *g, box b) {
    int left = 0;
    if (glass_scan(g, (glass_page){0}, b, BEFORE_MOVING, NONE).count[DU4]) {
        box part[8];
        const int n = glass_boxes(g, DU4, b, part);
        const glass_wave wave = glass_wave_of(g, DU4);
        for (int i = 0; i < n; i++) {
            glass_driver_ready(g, wave);
            if (glass_blocked(g, part[i], wave, 1) > 0) left = 1;
            else glass_paint(g, part[i], BEFORE_MOVING, DU4, 0);
        }
    }
    FOR_CELLS(b, r, c) if (g->greys[r][c]) g->greys[r][c] = glass_greys_in(g, cell_box(r, c));
    return !left;
}
/* The soft edges of letters under an arrow, or on a key that he presses, stay as they are until it rests: they are few, and to free them takes
 * longer than two of its pictures, or than his finger is there. Only where it would be lost in the grey they are freed. Letters have about 60 such dots under it, a
 * grey ground has all of its 700. */
static int greys_may_stay(const glass *g, box b) {
    int stuck = 0;
    FOR_CELLS(b, r, c) if (g->greys[r][c] & PICTURE_GREYS) return 0;
    for (int y = b.y; y < b.y + b.h; y++)
        for (int x = b.x; x < b.x + b.w; x++) stuck += (is_soft(g->state[y][x]) || is_told(g->state[y][x])) && !is_soft(g->want[y][x]);
    return stuck * 8 <= area(b);
}
/* Is all of it on the glass already? */
static int is_there(const glass *g, box b) {
    for (int y = b.y; y < b.y + b.h; y++)
        if (memcmp(g->state[y] + b.x, g->want[y] + b.x, b.w)) return 0;
    return 1;
}
/* A letter that he types, a cursor, a mark, a line that runs along: the next one comes soon, perhaps at the same place, so it goes in the fast
 * mode, which is over in half the time. A page, a sheet or a list stays, so it is made clean at once. What tells them apart: what comes for
 * the third time in 0.45 s at the same place does not stay. And of the rest, whether light and dark change in more than an eighth of the
 * screen: a line of text is a twentieth of it, the smallest sheet a quarter. What changes more than half of it is a page, however quickly he
 * goes from one to the next. */
static int comes_and_goes(glass *g, glass_page page, box b) {
    const double now = glass_now(g);
    int stays = 0, all = 0;
    FOR_CELLS(b, r, c) {
        const box part = box_cut(b, cell_box(r, c));
        unsigned turns = 0;
        if (stays * 8 > GLASS_ROWS * GLASS_COLS) turns = 16;  /* that is certain by now, and looking takes time */
        else for (int y = part.y; y < part.y + part.h; y++) { /* light: 128 and more in a page, 16 and more in `want` and `state` */
            const uint8_t *new = page.dots ? page.dots + (long)y * page.stride : g->want[y];
            for (int x = part.x; x < part.x + part.w; x++) turns |= new[x] >> (page.dots ? 3 : 0) ^ g->state[y][x];
        }
        if (!(turns & 16)) continue;
        double *at = g->paged[r][c];
        stays += now > at[1] + GLASS_AGAIN, all++;
        at[1] = at[0], at[0] = now;
    }
    return stays * 8 <= GLASS_ROWS * GLASS_COLS && all * 2 <= GLASS_ROWS * GLASS_COLS;
}
/* One picture in the fast mode. Returns until when it has to wait, or greys of the old one have to; 0: all is sent. */
static double fast(glass *g, glass_page page, box b, int moving) {
    int greys_wait = 0;
    int greys = has_greys(g, b);
    g->round++;
    if (greys && page.look >= LOOK_PRESS) {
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
        if (!glass_send(g, part[i], wave, 0)) glass_lost(g, part[i]);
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
/* Every dot counts as one that the fast mode has moved, so all get the rest of their pushes: the ones that change with the next page, the others when it rests. */
int glass_found(glass *g) {
    uint8_t row[GLASS_W];
    int known = g->out.lies != 0;
    for (int y = 0; y < GLASS_H && known; y++) {
        memcpy(row, g->out.lies(g->out.me, y), sizeof row);   /* the frame buffer is slow to read, dot by dot most of all */
        for (int x = 0; x < GLASS_W; x++) {
            const int shade = row[x] >> 4 << 1;
            known &= shade == BLACK || shade == WHITE;
            g->state[y][x] = shade == BLACK ? PALE_BLACK : PALE_WHITE;
        }
    }
    if (!known) {
        memset(g->state, UNKNOWN, sizeof g->state);
        return 0;
    }
    g->unknown = (box){0, 0, 0, 0};
    g->dark_new = 0;                                          /* it lies there in the look of now */
    glass_set_rules(g);                                       /* before the first dot counts as unfinished: under those the temperature stays */
    glass_touch(g, SCREEN, 1);
    glass_half_worn(g);
    return 1;
}
/* Until when something slower than the fast mode moves there; 0: nothing does. */
static double slower_until(const glass *g, box b) {
    double t = 0;
    for (int i = 0; i < g->runs; i++)
        if (overlap(b, g->run[i].b) && g->run[i].end > glass_now(g) && g->run[i].mode != glass_wave_of(g, FAST).mode && g->run[i].end > t) t = g->run[i].end;
    return t;
}
static int slower_moves(const glass *g, box b) { return slower_until(g, b) > 0; }
static void go(glass *g, glass_page page, glass_job job, int moving) {
    job.due = job.fast ? fast(g, page, job.b, moving) : glass_settle(g, page, &job);
    if (job.due > 0) glass_add_job(g, job);
}
/* page.dots 0: they are in `want` already. */
static void show(glass *g, glass_page page, box b, int moving) {
    const enum look look = page.look;
    if (overlap(b, g->film.b)) g->film.on = 0;
    glass_set_rules(g);
    if (g->dark_new) {
        g->old = SCREEN;
        g->dark_new = 0;
    }
    const int thing = look == LOOK_PRESS || look == LOOK_ARROW;                  /* what he presses, and the arrow: the page itself stands */
    if (!thing && (moving || look == LOOK_FILM)) g->moved = glass_now(g);
    glass_job job = {.b = b, .fast = (moving || look >= LOOK_FILM) && !overlap(b, g->unknown)};
    int waits = 0;
    for (int i = 0; i < g->jobs; i++) waits |= overlap(b, g->job[i].b);
    if (look == LOOK_TEXT && !job.fast && !g->dark && !overlap(b, g->unknown) && comes_and_goes(g, page, b)) job.fast = 1;
    if (page.dots && (waits || look == LOOK_PRESS)) {
        glass_keep(g, page, b);
        page.dots = 0;
    }
    /* What he presses begins at once: to free many greys first would take longer than his finger is there. Then it is one refresh of the kind of a page, and the
     * page that comes may follow it at once. */
    if (look == LOOK_PRESS && !greys_may_stay(g, b)) job.fast = 0;
    /* But where the page itself is still coming it waits here, and goes in the fast mode when that is done. Given to the driver it would wait there, and then hold the next page
     * up for as long as a page takes: who taps quickly saw the dark thing stand on the new page (24 Dec 2026, on film). Here the new page takes its place. */
    if (look == LOOK_PRESS && (waits || slower_moves(g, b))) {
        job.fast = 1, job.due = fmax(slower_until(g, b), glass_now(g) + 1);
        glass_add_job(g, job);
        return;
    }
    if (!moving && look < LOOK_FILM && !job.fast) job.page = b;
    if (!waits) go(g, page, job, moving);
    else {                                                    /* it goes with what waits there */
        glass_add_job(g, job);
        /* a page and what he presses at once; a picture that moves, when all of it may */
        if (!job.fast) go(g, (glass_page){0}, glass_take_job(g, g->jobs - 1), 0);
    }
}
/* Parts that lie side by side are one refresh, whatever is on them: he sees one page come, not pieces. Only pictures that rest go in another
 * mode. */
static int one_kind(enum look look, int moving) { return moving || look != LOOK_PICTURE; }
void glass_show_parts(glass *g, const uint8_t *dots, int stride, const glass_part *part, int n, int moving) {
    for (int i = 0, end; i < n; i = end) {
        glass_page page = {dots, stride, part[i].look};
        box b = box_cut(part[i].b, SCREEN);
        for (end = i + 1; end < n && one_kind(page.look, moving); end++) {
            const glass_page next = {dots, stride, part[end].look};
            const box more = box_cut(part[end].b, SCREEN);
            if (box_empty(more)) continue;
            if (growth(b, more) || !one_kind(next.look, moving)) break;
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
    if (!glass_send(g, b, wave, 1)) glass_lost(g, b);
}
void glass_turn(glass *g) {
    const double now = glass_now(g);
    for (int left = g->jobs; left > 0 && g->jobs; left--) {   /* each job once, the most urgent first */
        int first = 0;
        for (int i = 1; i < g->jobs; i++)
            if (g->job[i].due < g->job[first].due) first = i;
        if (g->job[first].due > now) break;
        go(g, (glass_page){0}, glass_take_job(g, first), 0);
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
void glass_anew(glass *g, box b) {
    b = box_cut(b, SCREEN);
    if (box_empty(b)) return;
    for (int y = b.y; y < b.y + b.h; y++) memset(g->state[y] + b.x, UNKNOWN, b.w);
    g->unknown = box_join(g->unknown, b);
    if (overlap(b, g->film.b)) g->film.on = 0;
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
