/* glass_film.c: a rectangle that never rests.
 *
 * The ink needs a fifth of a second, a film wants twenty pictures in a second. The display holds many refreshes at once, as
 * long as they move different dots. So the dots of the rectangle are dealt to four fields, one of each 2 x 2, and every
 * picture is one field: four refreshes are under way, each dot moves five times a second, and the eye sees twenty. With one
 * field a picture is whole, and dots that still move are owed to the next one.
 *
 * The pushes are those of DU, told a warmer display than it is: about a sixth of them are missing, and black and white are a
 * little paler. That is even out and back, so nothing adds up while it plays; when the film ends, its place is flashed. */
#include <math.h>
#include <string.h>
#include "glass_inside.h"
#define FRAME 11.77             /* ms */
static const int FX[4] = {0, 1, 1, 0}, FY[4] = {0, 1, 0, 1};    /* the order of the fields: ink/host/film/dots.c */

static glass_wave film_wave(const glass *g) {
    static const int told[] = {33, 30, 27, 24, 21};
    const int real = glass_frames(g, (glass_wave){MODE_DU, g->degrees});
    int i = 0;
    while (i < 4 && glass_frames(g, (glass_wave){MODE_DU, told[i]}) - 1 < .84 * (real - 1)) i++;
    return (glass_wave){MODE_DU, told[i]};
}
double glass_film_ms(const glass *g, box b) { return glass_frames(g, film_wave(g)) * FRAME + glass_reading(b); }

/* 0: the film may begin here now. Else when to ask again. */
static double begin(glass *g, box b, int fields, glass_wave wave) {
    glass_film_state *f = &g->film;
    const double now = glass_now(g);
    if (overlap(b, g->unknown)) return now + 50;               /* the page has to be there first */
    for (int i = 0; i < g->jobs; i++)
        if (overlap(b, g->job[i].b)) return g->job[i].due > now ? g->job[i].due : now + 5;
    if (glass_unfinished(g, b)) {
        if (!f->hurry) {                                       /* no need to wait until it rests: finish it */
            f->hurry = 1;
            FOR_CELLS(b, r, c) g->touched[r][c] = -1e18;
        }
        const double t = glass_finish_time(g);
        return t > now ? t : now + 5;
    }
    glass_driver_ready(g, wave);
    g->round++;
    const double until = glass_blocked(g, b, wave, 0);
    if (until > 0) return until;
    if (!box_empty(f->b) && !inside(f->b, b)) glass_film_end(g);
    f->b = b, f->fields = fields, f->wave = wave, f->on = 1, f->known = f->hurry = 0;
    memset(f->end, 0, sizeof f->end);
    return 0;
}
/* The bits of a field as they are on the glass: of one row. */
static void read_row(const uint8_t *state, uint8_t *bits, int n, int step) {
    for (int i = 0; i < n; i++, state += 8 * step) {
        unsigned v = 0;
        for (int j = 0; j < 8; j++) v = v << 1 | (state[j * step] != WHITE);
        bits[i] = (uint8_t)v;
    }
}
/* Turns the marked dots of one row; from and to: what lies between the first and the last of them. */
static void turn_row(uint8_t *state, uint8_t *want, const uint8_t *turn, const uint8_t *bits, int n, int step, int *from, int *to) {
    int first = -1, last = -1;
    for (int i = 0; i < n; i++)
        for (unsigned t = turn[i]; t; t &= t - 1) {
            const int bit = __builtin_ctz(t), x = (i * 8 + 7 - bit) * step;
            state[x] = want[x] = bits[i] >> bit & 1 ? BLACK : WHITE;
            if (first < 0 || x < first) first = x;
            if (x > last) last = x;
        }
    *from = first, *to = last + 1;
}

double glass_film(glass *g, box b, int fields, int k, const uint8_t *bits) {
    glass_film_state *f = &g->film;
    const double now = glass_now(g);
    if (!inside(b, SCREEN) || box_empty(b) || b.w % 16 || b.h % 2 || (fields != 1 && fields != 4) || k < 0 || k >= fields) return -1;
    const glass_wave wave = f->on ? f->wave : film_wave(g);
    if (!f->on || memcmp(&f->b, &b, sizeof b) || f->fields != fields) {
        const double wait = begin(g, b, fields, wave);
        if (wait > 0) return wait;
    }
    if (fields == 4 && f->end[k] > now) return f->end[k];      /* its own dots still move; those of the others do not matter */
    glass_forget(g);
    if (glass_held(g) > GLASS_PLACES - 3 || g->runs > GLASS_RUNS - 3) return now + 10;
    if (fields == 1 && f->end[f->slot] > now) return f->end[f->slot];      /* the oldest of four whole pictures */
    glass_driver_ready(g, wave);

    const int step = fields == 4 ? 2 : 1, rows = b.h / step, wide = b.w / 8 / step, size = rows * wide, known = f->known >> k & 1;
    const int fx = b.x + (step == 2 ? FX[k] : 0), fy = b.y + (step == 2 ? FY[k] : 0), slot = f->slot;
    uint8_t *have = f->have + k * size, turn[GLASS_W / 8], *mark = f->moves[slot];
    int x0 = GLASS_W, x1 = 0, y0 = GLASS_H, y1 = 0;
    f->owed = 0;
    for (int r = 0; r < rows; r++, have += wide, bits += wide, mark += wide) {
        const int y = fy + r * step;
        unsigned any = 0, left = 0;
        if (!known) {
            read_row(g->state[y] + fx, have, wide, step);
            /* a grey counts as black here, and is one of those that must be written */
            for (int i = 0; i < wide; i++) turn[i] = have[i];
            for (int i = 0; i < wide; i++) {
                unsigned grey = 0;
                for (int j = 0; j < 8; j++) grey = grey << 1 | (g->state[y][fx + (i * 8 + j) * step] != WHITE && g->state[y][fx + (i * 8 + j) * step] != BLACK);
                turn[i] = (uint8_t)((have[i] ^ bits[i]) | grey);
                any |= turn[i];
            }
        } else
            for (int i = 0; i < wide; i++) any |= turn[i] = have[i] ^ bits[i];
        if (fields == 1) {
            if (any)
                for (int s = 0; s < 4; s++) {
                    if (f->end[s] <= now) continue;
                    const uint8_t *m = f->moves[s] + r * wide;
                    for (int i = 0; i < wide; i++) left |= turn[i] & m[i], turn[i] &= (uint8_t)~m[i];
                }
            memcpy(mark, turn, (size_t)wide);
            f->owed |= left != 0;
        }
        if (!any) continue;
        for (int i = 0; i < wide; i++) have[i] = (uint8_t)((have[i] & ~turn[i]) | (bits[i] & turn[i]));
        int from, to;
        turn_row(g->state[y] + fx, g->want[y] + fx, turn, bits, wide, step, &from, &to);
        if (from < 0) continue;
        const uint8_t *state = g->state[y] + fx;
        for (int x = from; x < to; x++) g->line[x] = g->shine[state[x]];
        g->out.row(g->out.me, fx + from, y, to - from, g->line + from);
        if (fx + from < x0) x0 = fx + from;
        if (fx + to > x1) x1 = fx + to;
        if (y < y0) y0 = y;
        y1 = y + 1;
    }
    f->known |= 1 << k;
    g->moved = now;
    if (!y1) return 0;
    const box part = {x0, y0, x1 - x0, y1 - y0};
    const unsigned marker = g->out.send(g->out.me, part, wave.mode, 0, wave.told);
    if (!marker) {
        glass_lost(g, b);
        f->on = 0;
        return 0;
    }
    const double length = glass_frames(g, wave) * FRAME, end = glass_now(g) + glass_reading(part) + length;
    /* One that was not read before these dots were written may take some along that still move, and wait for them. This one does
     * not wait: what moves below it are other dots. Only with whole pictures that is not certain, because it is reckoned. */
    for (int i = 0; i < g->runs; i++)
        if (g->run[i].unread && overlap(part, g->run[i].b)) g->run[i].waits = 1, g->run[i].places = 2, g->run[i].end = fmax(g->run[i].end, end);
    g->run[g->runs++] = (glass_run){.b = part, .waits = fields == 1, .places = 1 + (fields == 1), .mode = wave.mode, .told = wave.told, .round = ++g->round, .unread = 1, .marker = marker, .end = end, .sent = now, .start = now, .length = length};
    g->last = marker, g->last_mode = wave.mode, g->last_told = wave.told;
    if (fields == 4) f->end[k] = end;
    else f->end[slot] = end, f->slot = (slot + 1) % 4;
    return 0;
}
int glass_film_owes(const glass *g) { return g->film.on && g->film.owed; }
void glass_film_end(glass *g) {
    if (!box_empty(g->film.b)) g->flash = box_join(g->flash, g->film.b);
    g->film.b = (box){0, 0, 0, 0}, g->film.on = 0;
}
