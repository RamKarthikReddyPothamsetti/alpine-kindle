/* glass_sim.c: see glass_sim.h. What the driver does is taken from measurements and from the
 * public driver of the same chip: it reads the dots some time after the call; a dot that still moves makes its
 * refresh wait; what waits is joined and takes the newest dots. */
#include <stdio.h>
#include <string.h>
#include "glass_sim.h"
static const int from[14] = {0, 3, 6, 9, 12, 15, 18, 21, 24, 27, 30, 33, 38, 43};
int sim_range(int told) {
    int i = 13;
    while (i && from[i] > told) i--;
    return i;
}

static unsigned rnd(glass_sim *s) {
    s->seed ^= s->seed << 13;
    s->seed ^= s->seed >> 17;
    s->seed ^= s->seed << 5;
    return s->seed;
}

static void bad(glass_sim *s, int what, const char *say, int x, int y, int more) {
    if (!s->bad[what]++)
        snprintf(s->what[what], sizeof s->what[what], "%s at %d %d (%d), %.0f ms", say, x, y, more, s->clock);
}

/* The file has [to][from], 1 = towards black, 2 = towards white (glass_rules.c). */
static int read_table(FILE *f, long at, sim_table *t) {
    unsigned char head[8], b[1024];
    if (fseek(f, at, SEEK_SET) || fread(head, 1, 8, f) != 8) return -1;
    memset(t, 0, sizeof *t);
    t->frames = head[0] | head[1] << 8;
    for (int i = 0; i < t->frames; i++) {
        if (fread(b, 1, 1024, f) != 1024) return -1;
        for (int k = 0; k < 1024; k++)
            if (b[k]) {
                t->any[k & 31][k >> 5] = 1;
                t->net[k & 31][k >> 5] += b[k] == 2 ? 1 : -1;
            }
    }
    return 0;
}

static long number(FILE *f, long at) {
    unsigned char b[8];
    return fseek(f, at, SEEK_SET) || fread(b, 1, 8, f) != 8 ? -1 : b[0] | b[1] << 8 | b[2] << 16 | (long)b[3] << 24;
}

int sim_number(const glass_sim *s, int name) {
    const sim_table *d = &s->maker[7][s->range], *g = &s->maker[3][s->range];       /* DU4, GL16 */
    if (name >= SIM_LOOSE) return -999;
    if (name == SIM_G10) return g->net[0][10];
    if (name == SIM_G20) return g->net[0][20];
    if (name == 10 || name == 20) return d->net[0][name];
    return name ? g->net[0][name] : 0;
}

static double sim_now(void *me) {
    glass_sim *s = me;
    return s->clock += 0.001;
}

static void sim_row(void *me, int x, int y, int w, const uint8_t *c) {
    glass_sim *s = me;
    for (int i = 0; i < w; i++)
        if (s->fb[y][x + i] >> 4 != c[i] >> 4) {
            s->fb[y][x + i] = c[i];
            s->written[y][x + i] = 1;
        }
}

static const sim_table *table(const glass_sim *s, int mode, int told) {
    static const int place[9] = {0, 1, 2, 2, 6, 3, 3, 7, 4};
    return mode == 8 && s->own_in ? &s->own[told >= 3] : &s->maker[place[mode & 15]][sim_range(told)];
}

static void push(glass_sim *s, int x, int y, int mode, int told, int a, int b) {
    const sim_table *t = table(s, mode, told);
    int was = s->name[y][x], real = was == SIM_G10 ? 10 : was == SIM_G20 ? 20 : was, white = sim_number(s, 30),
        *extra = &s->extra[y][x], to;
    if (s->walls && mode == 2 && was >= SIM_LOOSE) {
        s->pos[y][x] = sim_number(s, s->name[y][x] = b == 10 ? SIM_G10 : b == 20 ? SIM_G20 : b);
        return;
    }
    if (!t->any[a][b]) {
        /* the ink stays as it is, whatever the driver believes */
        if (mode == 8 && b % 10 == 0 && s->pos[y][x] == sim_number(s, b))
            s->name[y][x] = b; /* 10 or 17 pushes: fast black is as dark as dark grey */
        return;
    }
    if (a == b) {
        if (real == a) *extra += t->net[a][b];
        else s->name[y][x] = SIM_WRONG;
        return;
    }
    int pos = s->pos[y][x] += t->net[a][b];
    if (s->walls && b % 30 == 0 && (pos < 0 || pos > white)) pos = s->pos[y][x] = pos < 0 ? 0 : white;
    if (b == 0 || b == 30) to = pos == (b ? white : 0) ? b : pos > 0 && pos < white ? SIM_LOOSE : SIM_WRONG;
    else if (mode == 8) to = b == 2 || b == 28 ? SIM_LOOSE : pos == sim_number(s, b) ? b : SIM_WRONG;
    else {
        /* a grey comes out right only if the ink was where the driver believed */
        to = mode == 7 ? b : b == 10 ? SIM_G10 : b == 20 ? SIM_G20 : b;
        if (real != a || pos != sim_number(s, to) || sim_range(told) != s->range) to = SIM_WRONG;
    }
    s->name[y][x] = to;
}

/* The driver reads the dots of a refresh. */
static void begin(glass_sim *s, int i) {
    sim_refresh *u = &s->q[i];
    double wait = 0, now = u->t;
    int moves = 0, k = u->mode * 1000 + u->told * 2 + u->full, others = 0;
    const sim_table *t = table(s, u->mode, u->told);
    for (int j = 0; j < s->n; j++) others += s->q[j].at == 1 && s->q[j].t > now;
    for (int y = u->b.y; y < u->b.y + u->b.h; y++)
        for (int x = u->b.x; x < u->b.x + u->b.w; x++) {
            int to = (s->fb[y][x] >> 4) * 2, a = s->belief[y][x];
            if (to == a && !u->full) continue;
            if (s->until[y][x] > now) {
                if (u->full) bad(s, SIM_FULL, "a full refresh over dots that move", x, y, u->mode);
                if (s->until[y][x] > wait) wait = s->until[y][x];
                continue;
            }
            if (to != a && s->written[y][x])
                s->key[y][x] = -k; /* written, not sent yet: right only if it is then sent for this mode */
            else if (to != a && s->key[y][x] != k)
                bad(s, SIM_MERGED, "a dot meant for another mode was taken along", x, y, s->key[y][x] * 10000 + k);
            if (s->ink) push(s, x, y, u->mode, u->told, a, to);
            s->belief[y][x] = to;
            s->until[y][x] = now + t->frames * 11.76;
            moves = 1;
        }
    if (moves && others >= 16) bad(s, SIM_MANY, "more at once than the display holds", u->b.x, u->b.y, others);
    if (moves && wait > 0 && s->n < 64) {
        s->q[s->n] = *u;
        s->q[s->n].at = 1;
        s->q[s->n++].t = now + t->frames * 11.76;
        u = &s->q[i];
    }
    if (wait > 0) {
        u->at = 2;
        s->held++;
        u->t = wait + 1 + rnd(s) % 12;
    } else {
        u->at = 1;
        u->t = moves ? now + t->frames * 11.76 : now;
    }
}

static int soonest(const glass_sim *s) {
    int k = -1;
    for (int i = 0; i < s->n; i++)
        if (k < 0 || s->q[i].t < s->q[k].t) k = i;
    return k;
}

static void event(glass_sim *s, int i) {
    if (s->q[i].t > s->clock) s->clock = s->q[i].t;
    if (s->q[i].at == 1) {
        s->q[i] = s->q[--s->n];
        return;
    }
    begin(s, i);
}

void sim_until(glass_sim *s, double t) {
    for (int i; (i = soonest(s)) >= 0 && s->q[i].t <= t;) event(s, i);
    if (t > s->clock) s->clock = t;
}

int sim_idle(const glass_sim *s) {
    return !s->n;
}

static int touch(box a, box b) {
    return a.x <= b.x + b.w && b.x <= a.x + a.w && a.y <= b.y + b.h && b.y <= a.y + a.h;
}

static unsigned sim_send(void *me, box b, int mode, int full, int told) {
    glass_sim *s = me;
    int k = mode * 1000 + told * 2 + full, x0 = GLASS_W, x1 = 0, y0 = GLASS_H, y1 = 0, n = 0;
    if (s->fail_next) {
        s->fail_next--;
        return 0;
    }
    if (s->told && s->ink && sim_range(*s->told) != s->range) {
        /* warmer or colder: every shade has another number now */
        s->range = sim_range(*s->told);
        for (int y = 0; y < GLASS_H; y++)
            for (int x = 0; x < GLASS_W; x++) {
                if (s->name[y][x] >= SIM_LOOSE && s->walls) continue;
                else if (s->name[y][x] >= SIM_LOOSE)
                    bad(s, SIM_LEFT, "the temperature changed under an unfinished dot", x, y, s->name[y][x]);
                else s->pos[y][x] = sim_number(s, s->name[y][x]);
            }
    }
    sim_until(s, s->clock + 0.2);
    for (int y = b.y; y < b.y + b.h; y++)
        for (int x = b.x; x < b.x + b.w; x++)
            if (s->written[y][x]) {
                if (s->key[y][x] < 0 && s->key[y][x] != -k)
                    bad(s, SIM_MERGED, "a dot was read before it was sent, for another mode", x, y, s->key[y][x]);
                s->written[y][x] = 0;
                s->key[y][x] = k;
                n++;
                if (x < x0) x0 = x;
                if (x >= x1) x1 = x + 1;
                if (y < y0) y0 = y;
                if (y >= y1) y1 = y + 1;
            }
    int flash = mode == 2 && full;
    if (!n && !flash) bad(s, SIM_UNCHANGED, "sent what is there already", b.x, b.y, mode);
    if (!flash && n && (x0 != b.x || y0 != b.y || x1 != b.x + b.w || y1 != b.y + b.h))
        bad(s, SIM_LOOSE_BOX, "a box larger than what changed", b.x, b.y, mode);
    s->sends++;
    s->by_mode[mode & 15]++;
    s->flashes += flash;
    s->dots += n;
    s->area += b.w * b.h;
    s->marker++;
    for (int i = 0; i < s->n; i++) {
        sim_refresh *u = &s->q[i];
        if (u->at == 1 || !touch(u->b, b)) continue;
        if (u->mode != mode || u->told != told || u->full != full) {
            bad(s, SIM_MERGED, "joined with a refresh of another mode", b.x, b.y,
                (u->mode * 100 + u->told) * 10000 + mode * 100 + told);
            continue;
        }
        if (u->at == 0 && rnd(s) % 3) {
            u->b = box_join(u->b, b);
            u->marker = s->marker;
            return s->marker;
        }
    }
    double t = s->clock + 1 + rnd(s) % 20;
    if (s->hiccups && rnd(s) % 30 == 0)
        t += rnd(s) % 180; /* the processor had something else to do */
    for (int i = 0; i < s->n; i++)
        if (s->q[i].at == 0 && s->q[i].t >= t)
            t = s->q[i].t + 0.01; /* one after the other */
    if (s->n < 60) s->q[s->n++] = (sim_refresh){b, mode, full, told, 0, s->marker, s->marker, t};
    else bad(s, SIM_MANY, "the driver is flooded", b.x, b.y, s->n);
    return s->marker;
}

static void wait_for(glass_sim *s, unsigned m, int read_only) {
    double t = s->clock;
    for (;;) {
        int open = 0;
        for (int i = 0; i < s->n; i++)
            open |= s->q[i].first <= m && m <= s->q[i].marker && (!read_only || s->q[i].at == 0);
        if (!open) break;
        event(s, soonest(s));
    }
    t = s->clock - t;
    s->waited += t;
    if (t > s->longest) s->longest = t;
}

static void sim_taken(void *me, unsigned m) {
    wait_for(me, m, 1);
}

static void sim_done(void *me, unsigned m) {
    wait_for(me, m, 0);
}

void sim_reset(glass_sim *s, unsigned seed) {
    s->seed = seed * 2654435761u | 1;
    s->n = 0;
    s->clock = 1000;
    s->marker = 100;
    s->hiccups = 1;
    s->fail_next = 0;
    s->range = 6;
    s->sends = s->flashes = s->dots = s->area = 0;
    s->waited = s->longest = 0;
    memset(s->key, 0, sizeof s->key);
    memset(s->by_mode, 0, sizeof s->by_mode);
    memset(s->bad, 0, sizeof s->bad);
    memset(s->written, 0, sizeof s->written);
    memset(s->extra, 0, sizeof s->extra);
    memset(s->until, 0, sizeof s->until);
    for (int y = 0; y < GLASS_H; y++)
        for (int x = 0; x < GLASS_W; x++) {
            /* another program left a picture of 16 greys */
            int c = rnd(s) % 16 * 2;
            s->belief[y][x] = c;
            s->fb[y][x] = c / 2 * 17;
            s->name[y][x] = c == 10 ? SIM_G10 : c == 20 ? SIM_G20 : c;
            s->pos[y][x] = sim_number(s, s->name[y][x]);
        }
}

int sim_open(glass_sim *s, const char *maker, const char *own, unsigned seed, glass_out *out) {
    memset(s, 0, sizeof *s);
    *out = (glass_out){s, sim_row, sim_send, sim_taken, sim_now, sim_done};
    if (maker) {
        FILE *f = fopen(maker, "rb");
        if (!f) return -1;
        for (int m = 0; m < 8; m++)
            for (int r = 0; r < 14; r++) {
                long a = number(f, 63 + m * 8), b = a < 0 ? -1 : number(f, 63 + a + r * 8);
                if (b < 0 || read_table(f, 63 + b, &s->maker[m][r])) {
                    fclose(f);
                    return -1;
                }
            }
        fclose(f);
        s->ink = 1;
    } else
        for (int m = 0; m < 8; m++)
            for (int r = 0; r < 14; r++) s->maker[m][r].frames = m == 6 ? 10 : m == 7 ? 24 : 38;
    if (own) {
        FILE *f = fopen(own, "rb");
        if (!f || read_table(f, 0, &s->own[0]) || read_table(f, 8 + 1024L * s->own[0].frames, &s->own[1])) {
            if (f) fclose(f);
            return -1;
        }
        fclose(f);
        s->own_in = 1;
    }
    sim_reset(s, seed);
    return 0;
}
