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
    f->on = 0;                                                 /* until it plays, its place is one like any other */
    if (overlap(b, g->unknown)) return now + 50;               /* the page has to be there first */
    for (int i = 0; i < g->jobs; i++)
        if (overlap(b, g->job[i].b) && !inside(g->job[i].b, b)) return g->job[i].due > now ? g->job[i].due : now + 5;
    glass_driver_ready(g, wave);
    g->round++;
    const double until = glass_blocked(g, b, wave, 0);
    /* What still waits inside its place would be gone at once, and take half a second of the film: it steps back, and the film takes its place. If the
     * film does not come after all, it goes. */
    for (int i = g->jobs - 1; i >= 0; i--) {
        if (!inside(g->job[i].b, b)) continue;
        if (until > 0) g->job[i].due = fmax(g->job[i].due, until + 30);
        else glass_take_job(g, i);
    }
    if (until > 0) return until;
    if (!box_empty(f->b) && !inside(f->b, b)) glass_film_end(g);
    f->b = b, f->fields = fields, f->wave = wave, f->on = 1, f->known = 0;
    memset(f->end, 0, sizeof f->end);
    return 0;
}
/* A field as it is on the glass, one row: which dots the driver believes to be black, and which grey. A dot that the fast mode left pale counts as
 * what it looks like: when it turns, the film gives it enough, and one that stays is finished in a pause, or by the flash at the end. */
static void read_row(const glass *g, const uint8_t *state, uint8_t *black, uint8_t *grey, int n, int step) {
    for (int i = 0; i < n; i++, state += 8 * step) {
        unsigned b = 0, y = 0;
        for (int j = 0; j < 8; j++) {
            const int shine = g->shine[state[j * step]];
            b = b << 1 | (shine != 255), y = y << 1 | (shine > 0 && shine < 255);
        }
        black[i] = (uint8_t)b, grey[i] = (uint8_t)y;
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

static int is_film(const glass_film_state *f, const glass_run *r) {
    for (int j = 0; j < 4; j++) if (r->marker == f->marker[j]) return 1;
    return 0;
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
    f->heard = now;
    glass_forget(g);
    for (int i = 0; i < g->runs; i++)                         /* one that was read late stands still later */
        for (int j = 0; j < 4; j++)
            if (g->run[i].marker == f->marker[j]) f->end[j] = g->run[i].end;
    if (fields == 4 && f->end[k] > now) return f->end[k];      /* its own dots still move; those of the others do not matter */
    /* Something beside it is just being finished, in two steps: the second one waits in the driver, and this picture would be joined with it. */
    for (int i = 0; i < g->runs; i++) {
        const glass_run *r = &g->run[i];
        const double held = glass_held_until(g, r);
        if (held > now && touching(b, r->b) && !is_film(f, r)) return held;
    }
    /* A whole picture may wait in the driver, and there it would be joined with what comes beside it: so that goes first. */
    for (int i = 0; fields == 1 && i < g->jobs; i++)
        if (touching(b, g->job[i].b)) return fmax(g->job[i].due, now) + 5;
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
            uint8_t grey[GLASS_W / 8];
            read_row(g, g->state[y] + fx, have, grey, wide, step);
            for (int i = 0; i < wide; i++) any |= turn[i] = (uint8_t)((have[i] ^ bits[i]) | grey[i]);    /* a grey is written in any case */
            for (int i = 0; i < wide * 8; i++) g->want[y][fx + i * step] = bits[i / 8] >> (7 - i % 8) & 1 ? BLACK : WHITE;  /* also where nothing turns */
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
    /* One that was not read before these dots were written takes some of them along, and ends with them. Nobody waits: these dots stood
     * still, and what moves below them are other dots. Only with whole pictures that is not certain, because it is reckoned. */
    for (int i = 0; i < g->runs; i++) {
        glass_run *r = &g->run[i];
        if (!r->unread || !overlap(part, r->b)) continue;
        r->end = fmax(r->end, end);
        if (fields == 1) r->waits = 1;
    }
    g->run[g->runs++] = (glass_run){.b = part, .waits = fields == 1, .mode = wave.mode, .told = wave.told, .round = ++g->round, .unread = 1, .marker = marker, .end = end, .sent = now, .start = now, .length = length};
    g->last = marker, g->last_mode = wave.mode, g->last_told = wave.told;
    f->end[fields == 4 ? k : slot] = end, f->marker[fields == 4 ? k : slot] = marker;
    if (fields == 1) f->slot = (slot + 1) % 4;
    return 0;
}
int glass_film_owes(const glass *g) { return g->film.on && g->film.owed; }
void glass_film_end(glass *g) {
    if (!box_empty(g->film.b)) g->flash = box_join(g->flash, g->film.b);
    g->film.b = (box){0, 0, 0, 0}, g->film.on = 0;
}
