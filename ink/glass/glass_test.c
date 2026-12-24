/* glass_test: the rules of glass on the pretend display, with the pushes of the real table.
 *   glass_test TABLE OWN_DIR SEQUENCES [quiet [FIRST]]     FIRST: begin with this sequence, without the single rules
 *   glass_test TABLE OWN_DIR PAGES pages                  only new pages with little films on them
 *   glass_test TABLE OWN_DIR 0 faults                      faults that there were once
 * Built with a small display (test.sh), so that thousands of sequences fit into seconds. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "glass_inside.h"
#include "glass_sim.h"
enum { W = GLASS_W, H = GLASS_H };
static int checks, failed, quiet;
static void ok_(int good, const char *what, int line, long a, long b) {
    checks++;
    if (!good && failed++ < 12 && !quiet) printf("FAIL line %d: %s (%ld, %ld)\n", line, what, a, b);
}
#define OK(good, what, a, b) ok_(good, what, __LINE__, a, b)
static glass g;
static glass_sim s;
static glass_out out;
static uint8_t page[H][W], look[H][W];
static unsigned seed = 1;
static int rnd(int n) {
    seed ^= seed << 13;
    seed ^= seed >> 17;
    seed ^= seed << 5;
    return seed % n;
}

static const char *maker, *own_dir;
static const box ALL = {0, 0, W, H};
static void start(int own, int degrees, unsigned sd) {
    static int loaded = -1;
    if (loaded != own) {
        char name[512];
        snprintf(name, sizeof name, "%s/own-%d.bin", own_dir, own);
        if (sim_open(&s, maker, own ? name : 0, sd, &out)) {
            printf("cannot read the tables\n");
            exit(2);
        }
        loaded = own;
    }
    sim_reset(&s, sd);
    seed = sd * 7919 + 1;
    memset(page, 255, sizeof page);
    memset(look, 0, sizeof look);
    OK(glass_open(&g, &out, own) == 0, "opens", own, 0);
    glass_warm(&g, degrees);
    s.told = &g.told;
    if (own)
        glass_dark(&g, 1); /* our own pulses are for dark pages */
}

static void show(box b, enum look l, int moving) {
    for (int y = b.y; y < b.y + b.h; y++) memset(look[y] + b.x, l, b.w);
    glass_show(&g, page[0], W, b, l, moving);
}

/* The same box in parts, one under the other: text, and drawings in between. */
static void show_parts(box b, int n, int moving) {
    glass_part part[8];
    for (int i = 0, y = b.y; i < n; i++) {
        const int left = b.y + b.h - y, h = i == n - 1 ? left : rnd(left + 1);
        part[i] = (glass_part){{b.x, y, b.w, h}, rnd(3) ? LOOK_TEXT : LOOK_FILM};
        for (int end = y + h; y < end; y++) memset(look[y] + b.x, part[i].look, b.w);
    }
    glass_show_parts(&g, page[0], W, part, n, moving);
}

static void wait_ms(double ms) {
    double end = s.clock + ms;
    for (int i = 0; glass_next(&g) <= end; i++) {
        if (i > 3000) {
            OK(0, "it wants its turn without end", i, 0);
            break;
        }
        sim_until(&s, glass_next(&g) + (rnd(4) ? 0 : rnd(40)));
        glass_turn(&g);
    }
    sim_until(&s, end);
}

static void rest(void) {
    for (int i = 0; i < 60 && (glass_next(&g) < 1e17 || !sim_idle(&s)); i++) wait_ms(500);
    OK(glass_next(&g) > 1e17, "comes to rest", g.jobs, 0);
}

/* Everything stands still: does every dot show what the page wants, and cleanly? */
static int right(int x, int y) {
    int v = page[y][x], n = s.name[y][x], l = look[y][x];
    if (s.fb[y][x] >> 4 != s.belief[y][x] / 2) return 0;
    if (l == LOOK_FILM) return n == (v >= 128 ? 30 : 0);
    if (l == LOOK_PICTURE)
        return n <= 30 && n != 10 && n != 20
            && (v / 16 == 5 || v / 16 == 10 ? abs(n - v / 16 * 2) == 2 : n == v / 16 * 2);
    return n <= 30 && n % 10 == 0 && abs(n / 2 * 17 - v) <= 48;
}

static void at_rest(int nr) {
    int wrong = 0, wx = 0, wy = 0;
    for (int y = 0; y < H; y++)
        for (int x = 0; x < W; x++) {
            if (!right(x, y) && !wrong++) {
                wx = x;
                wy = y;
            }
        }
    if (wrong && failed < 12 && !quiet)
        printf("  sequence %d, told %d, own %d: dot %d %d wants %d (look %d), is %d, pushes %d, state %d; %d dots\n",
            nr, g.told, g.own, wx, wy, page[wy][wx], look[wy][wx], s.name[wy][wx], s.pos[wy][wx], g.state[wy][wx],
            wrong);
    OK(!wrong, "the right shade, and clean", nr, wrong);
    for (int i = 0; i < SIM_BAD; i++) {
        if (s.bad[i] && failed < 12 && !quiet) printf("  sequence %d: %s, %d times\n", nr, s.what[i], s.bad[i]);
        OK(!s.bad[i], "the driver got only what it may get", nr, i);
    }
}

/* Does this dot look light where the page is dark, or the other way round? A dot that is just being finished has the code of a grey,
 * but looks as it did. */
static int turned_wrong(int x, int y) { return (is_told(g.state[y][x]) ? is_light(g.state[y][x]) : s.fb[y][x] >= 128) != (page[y][x] >= 128); }

/* ---- pages ---- */
static void letters(box b, int dark) {
    for (int y = b.y; y < b.y + b.h; y++)
        for (int x = b.x, run = 0, v = 255; x < b.x + b.w; x++) {
            if (run-- <= 0) {
                run = 1 + rnd(5);
                v = rnd(3) ? 255 : rnd(4) ? 0 : rnd(256);
            }
            page[y][x] = dark ? 255 - v : v;
        }
}

static void picture(box b) {
    int a = rnd(5), c = 1 + rnd(5), d = rnd(256);
    for (int y = b.y; y < b.y + b.h; y++)
        for (int x = b.x; x < b.x + b.w; x++) page[y][x] = d + a * x + c * y + rnd(20);
}

static void dots(box b) {
    for (int y = b.y; y < b.y + b.h; y++)
        for (int x = b.x; x < b.x + b.w; x++) page[y][x] = rnd(2) * 255;
}

static void turn_over(box b) {
    for (int y = b.y; y < b.y + b.h; y++)
        for (int x = b.x; x < b.x + b.w; x++) page[y][x] ^= 255;
}

static void slide(box b, int by) {
    for (int y = 0; y < b.h - by; y++) memcpy(page[b.y + y] + b.x, page[b.y + y + by] + b.x, b.w);
    letters((box){b.x, b.y + b.h - by, b.w, by}, 0);
}

static box somewhere(void) {
    int w = 1 + rnd(rnd(2) ? W : 12), h = 1 + rnd(rnd(2) ? H : 8);
    return (box){rnd(W - w + 1), rnd(H - h + 1), w, h};
}

/* ---- the tables ---- */
/* The maker's table adds up in every mode and range, read as glass.c reads it. */
static void table_adds_up(void) {
    start(0, 28, 1);
    for (int r = 0; r < 14; r++) {
        s.range = r;
        for (int a = 0; a < 32; a += 2)
            for (int b = 0; b < 32; b += 2)
                if (a != b) {
                    int ga = sim_number(&s, a == 10 ? SIM_G10 : a == 20 ? SIM_G20 : a),
                        gb = sim_number(&s, b == 10 ? SIM_G10 : b == 20 ? SIM_G20 : b),
                        bw = a % 30 == 0 && b % 30 == 0;
                    for (int m = 2; m <= 3; m++)
                        OK(s.maker[m][r].net[a][b] == gb - ga, "GC16 and GL16 push the difference", a, b);
                    if (b % 30 == 0) OK(s.maker[1][r].net[a][b] == gb - ga, "DU too, from every grey", a, b);
                    else OK(!s.maker[1][r].pushes[a][b][0], "DU leaves dots for a grey alone", a, b);
                    if (b % 10 == 0)
                        OK(s.maker[7][r].net[a][b] == sim_number(&s, b) - (a % 10 ? ga : sim_number(&s, a)),
                            "DU4 too, with its own 10 and 20", a, b);
                    else OK(!s.maker[7][r].pushes[a][b][0], "DU4 leaves dots for other greys alone", a, b);
                    if (!bw) OK(!s.maker[6][r].pushes[a][b][0], "A2 moves only black and white", a, b);
                }
    }
}

/* From every state, for every wish, for every reason: the refresh that the rules name is sent to one dot. Its ink has to be what the next
 * state says, and the way has to end at the wish, cleanly. The ink of an unfinished state may lie at many places; all are tried. */
static int enough;                                            /* so many pushes the right way a pale dot has at least, and finishing adds the rest */
static int is_fast(int state) { return state == FAST_BLACK || state == FAST_WHITE; }
static int fits(int state) {
    const int n = s.name[0][0], run = s.run[0][0];
    if (s.belief[0][0] != g.shine[state] / 17 * 2) return 0;
    /* on its way from a clean grey, and just as far as our waveform counts */
    if (is_fast(state) && s.true_run[0][0] && s.pos[0][0] == (state == FAST_WHITE ? g.pushes : sim_number(&s, 30) - g.pushes)) return 1;
    return is_unfinished(state) ? (is_light(state) ? run : -run) >= (is_fast(state) ? g.pushes : enough) : n == state;
}
static void put(int state, int at, int run) {
    s.belief[0][0] = g.shine[state] / 17 * 2, s.run[0][0] = is_light(state) ? run : -run, s.true_run[0][0] = 0;
    s.name[0][0] = is_unfinished(state) ? SIM_LOOSE : state, s.pos[0][0] = is_unfinished(state) ? at : sim_number(&s, state);
}
static void refresh(int pass, int next) {
    const glass_wave wave = glass_wave_of(&g, pass);
    sim_push(&s, 0, 0, wave.mode, wave.told, g.shine[next] / 17 * 2);
}
static void every_way(void) {
    enum { MOVING = 3 };                                      /* the fourth reason is the fast mode itself */
    for (int own = 0; own <= 17; own += own ? 1 : 10)
        for (int told = own ? 24 : 0; told <= 26; told++) {
            start(own, told ? told + 2 : -5, 3);
            OK(g.told == 18, "before the first page: the driver's own", g.told, 18);
            glass_show(&g, page[0], W, (box){0, 0, 0, 0}, LOOK_TEXT, 0);
            glass_show(&g, page[0], W, ALL, LOOK_TEXT, 0);
            s.range = sim_range(told);
            const int white = sim_number(&s, 30), fast = own ? own : s.maker[6][s.range].net[0][30];
            OK(g.told == told && g.own == !!own, "told", g.told, told);
            int missing = 0;                                  /* what finishing adds, the lesser of the two sides */
            for (int side = BLACK; side <= WHITE; side += WHITE) {
                const int st = side ? TOLD_WHITE : TOLD_BLACK, once = g.next[AT_REST][st][side] == side;
                put(st, 0, 0), refresh(FINISH, side);
                const int n = abs(s.run[0][0]) * (once ? 1 : 2);
                missing = !missing || n < missing ? n : missing;
            }
            enough = white - missing;
            OK(own || enough <= fast, "finishing and what A2 gives are at least the way from wall to wall", enough, fast);
            static const int odd[2][8] = {{PALE_BLACK, PALE_WHITE, TOLD_BLACK, TOLD_WHITE, HALF_BLACK, HALF_WHITE, LAST_BLACK, LAST_WHITE}, {PALE_BLACK, PALE_WHITE, TOLD_BLACK, TOLD_WHITE, FAST_BLACK, FAST_WHITE}};
            for (int i = 0; i < 16 + (own ? 6 : 8); i++)
                for (int w = 0; w <= 30; w += 2)
                    for (int why = AT_REST; why <= MOVING; why++)
                        for (int at = 0; at <= white; at++) {
                            int st = i < 16 ? i * 2 : odd[!!own][i - 16], steps = 0;
                            if (!is_unfinished(st) && at) break;
                            const int half = st == HALF_BLACK || st == HALF_WHITE || st == LAST_BLACK || st == LAST_WHITE, before = is_fast(st) ? own : enough + (half ? missing / 2 : 0);
                            if (half && g.next[AT_REST][TOLD_WHITE][WHITE] == WHITE) break;        /* only where there are two steps */
                            if (is_unfinished(st) && (is_light(st) ? at : white - at) < before) continue;
                            put(st, at, before);
                            for (; st != w && steps < 8; steps++) {
                                const int pass = why < MOVING ? g.pass[why][st][w] : FAST, next = why < MOVING ? g.next[why][st][w] : (w >= 16 ? g.to_white : g.to_black)[st];
                                if (pass == NONE || (why == MOVING && next == st)) {
                                    OK(why >= BEFORE_MOVING && next == st, "a way on at rest", st, w);
                                    break;
                                }
                                refresh(pass, next);
                                OK(fits(next), "the ink is where the next state says", st * 10000 + w * 100 + why, next * 100 + at);
                                st = next;
                                if (why >= BEFORE_MOVING) break;
                            }
                            if (why < BEFORE_MOVING) OK(st == w && steps <= 6, "gets there", st, w);
                            else if (why == MOVING && (st % 30 == 0 || (is_unfinished(st) && !is_told(st)) || (own && is_soft(st))))
                                OK((st > 16) == (w >= 16), "looks right while it moves", st, w);
                        }
            /* A page follows a press that the driver still holds back and then skips: from the grey right to the page. */
            for (int st = 0; !own && st < 2; st++)
                for (int at = enough; at <= white; at++) {
                    put(odd[0][2 + st], st ? at : white - at, enough), refresh(DU4, st ? PALE_WHITE : PALE_BLACK);
                    OK(fits(st ? PALE_WHITE : PALE_BLACK), "a skipped step does no harm", told, at);
                }
        }
}

/* ---- single rules ---- */
/* The very first page has a picture in the middle, so it comes as three refreshes. */
static void first_page(int own, int degrees) {
    const box part[] = {{0, 0, W, 20}, {0, 20, W, 24}, {0, 44, W, H - 44}}, here = {8, 48, 16, 8};
    start(own, degrees, 11);
    letters(ALL, 0);
    for (int i = 0; i < 3; i++) show(part[i], i == 1 ? LOOK_PICTURE : LOOK_TEXT, 0);
    rest();
    const long n = s.by_mode[MODE_A2];
    letters(here, 0);
    show(here, LOOK_PRESS, 1);
    OK(s.by_mode[MODE_A2] == n + 1, "after a first page in pieces the fast mode is used, too", s.by_mode[MODE_A2] - n, 1);
    rest();
    at_rest(-9);
}
static void single(int own, int degrees) {
    const box here = {8, 8, 40, 24};
    if (!own) first_page(own, degrees);
    start(own, degrees, 11);
    s.hiccups = 0;
    glass_flash(&g);
    wait_ms(100);
    OK(!s.sends, "nothing to flash before the first page", s.sends, 0);
    letters(ALL, 0);
    show(ALL, LOOK_TEXT, 0);
    rest();
    at_rest(-1);
    OK(s.by_mode[MODE_GC16] == 1, "the first page comes with one flash", s.by_mode[MODE_GC16], 1);
    long n = s.sends;
    show(ALL, LOOK_TEXT, 0);
    rest();
    OK(s.sends == n, "the same page again: nothing is sent", s.sends, n);
    show(ALL, LOOK_TEXT, 1);
    rest();
    OK(s.sends == n, "the same page as a moving one: nothing is sent", s.sends, n);
    letters(here, 0);
    show(ALL, LOOK_TEXT, 0);
    OK(s.sends > n && s.area <= 3L * W * H + here.w * here.h, "only what changed is sent", s.area, 0);
    rest();
    at_rest(-2);
    /* two far corners: two boxes; side by side: one */
    n = s.sends;
    page[2][2] ^= 255;
    page[60][90] ^= 255;
    show(ALL, LOOK_TEXT, 0);
    OK(s.sends == n + 2, "far apart: two boxes", s.sends - n, 2);
    rest();
    wait_ms(200);
    n = s.sends;
    page[2][2] ^= 255;
    page[4][10] ^= 255;
    show(ALL, LOOK_TEXT, 0);
    OK(s.sends == n + 1, "close together: one box", s.sends - n, 1);
    rest();
    /* many small things at once: more than the display holds */
    for (int y = 4; y < H; y += 12)
        for (int x = 4; x < W; x += 12) {
            const box b = {x, y, 2, 2};
            turn_over(b);
            show(b, LOOK_PRESS, 0);
        }
    rest();
    at_rest(-9);
    /* while it moves every dot looks light or dark as it should */
    dots(ALL);
    for (int i = 0; i < 4; i++) {
        slide(ALL, 5);
        show(ALL, LOOK_TEXT, 1);
        wait_ms(50);
    }
    long f = s.flashes;
    int p = own && degrees >= 26 ? own : s.maker[6][s.range].net[0][30], wrong = 0;
    for (int i = 0; i < 400 && (g.jobs || !sim_idle(&s)); i++) glass_hold(&g, ALL), wait_ms(20);
    for (int y = 0; y < H; y++)
        for (int x = 0; x < W; x++) {
            int v = page[y][x], q = s.pos[y][x], white = sim_number(&s, 30);
            if (v % 255 == 0)
                /* fast white, or white */
                wrong += v ? q < (p < white - p ? p : white - p) : q > (p > white - p ? p : white - p);
            if (v % 255 == 0) wrong += (v > 128) != (s.belief[y][x] > 15);
        }
    OK(!wrong, "a moving page shows the last picture", wrong, own);
    rest();
    at_rest(-3);
    for (int i = 0; i < g.runs; i++)
        if (g.run[i].mode == MODE_OWN)
            OK((int)(g.run[i].length / 11.77 + 0.5) == s.own[g.run[i].told == 3].frames,
                "knows how long our pulses take", g.run[i].told, s.own[1].frames);
    /* the flash */
    f = s.flashes;
    glass_flash(&g);
    rest();
    OK(s.flashes == f + 1, "a flash when asked", s.flashes - f, 1);
    f = s.flashes;
    for (int i = 0; i < (g.dark ? GLASS_CHANGES_DARK : GLASS_CHANGES) - 1; i++) {
        letters(ALL, 0);
        show(ALL, LOOK_TEXT, 0);
        wait_ms(1500);
    }
    OK(s.flashes == f, "no flash before its number of changes", s.flashes - f, 0);
    for (int i = 0; i < 40; i++) {
        letters(here, 0);
        show(here, LOOK_TEXT, 0);
        wait_ms(700);
        slide(ALL, 1);
        show(ALL, LOOK_TEXT, 1);
        wait_ms(i % 4 ? 200 : 2500);
    }
    rest();
    OK(s.flashes == f, "never by itself, whatever moves or changes on the page", s.flashes - f, 0);
    wait_ms(40);                                              /* the pretend display may be done a little before it is reckoned to be */
    n = s.sends;
    letters(ALL, 0);
    show(ALL, LOOK_TEXT, 0);
    OK(s.flashes == f + 1 && s.sends == n + 1, "but with the next new page, in one refresh", s.flashes - f, 1);
    rest();
    at_rest(-5);
    OK(s.flashes == f + 1, "and then no other", s.flashes - f, 1);
    f = s.flashes;
    const box below = {0, 3, W, H - 3};                       /* pages that leave out a strip at the top, as below a bar */
    const int often = g.dark ? GLASS_CHANGES_DARK : GLASS_CHANGES;
    for (int i = 0; i < 3 * often; i++) {
        letters(below, 0);
        show(below, LOOK_TEXT, 0);
        rest();
    }
    OK(s.flashes >= f + 2 && s.flashes <= f + 3, "a page that is not the whole screen flashes no more often", s.flashes - f, 3);
    f = s.flashes;
    turn_over(ALL);
    show(ALL, LOOK_TEXT, 0);
    rest();
    OK(s.flashes == f + 1, "light and dark change places: a flash", s.flashes - f, 1);
    f = s.flashes;
    glass_dark(&g, !g.dark);
    wait_ms(2000);
    OK(s.flashes == f, "dark mode: not before its first page", s.flashes - f, 0);
    turn_over(ALL);
    show(ALL, LOOK_TEXT, 0);
    rest();
    OK(s.flashes == f + 1, "then one", s.flashes - f, 1);
    f = s.flashes;
    dots(here);
    for (int i = 0; i < 40; i++) {
        if (i == 10) glass_flash(&g);
        slide(here, 3);
        show(here, LOOK_TEXT, 1);
        wait_ms(60);
    }
    wait_ms(GLASS_QUIET - 200);
    OK(s.flashes == f, "never in the middle of a movement, nor right after it", s.flashes - f, 0);
    rest();
    OK(s.flashes == f + 1, "but after it", s.flashes - f, 1);
    at_rest(-4);
    /* his finger is on it: nothing is finished under it, so the next picture can go at once */
    slide(here, 3);
    show(here, LOOK_TEXT, 1);
    for (int i = 0; i < 80; i++) {
        if (i == 40) n = s.sends;                             /* the picture itself takes so long in the cold */
        glass_hold(&g, here);
        wait_ms(50);
    }
    OK(s.sends == n && glass_unfinished(&g, here), "a finger holds the finishing", s.sends - n, 0);
    rest();
    at_rest(-6);
    /* many small places at once */
    for (int i = 0; i < 300; i++) {
        box b = {rnd(W - 2), rnd(H - 2), 2, 2};
        turn_over(b);
        show(b, rnd(2) ? LOOK_PRESS : LOOK_TEXT, 0);
        if (rnd(3) == 0) wait_ms(rnd(20));
    }
    rest();
    at_rest(-5);
    /* a picture that rests: full, and nothing around it */
    picture(here);
    show(ALL, LOOK_TEXT, 0);
    rest();
    n = s.by_mode[MODE_GL16];
    picture(here);
    show(here, LOOK_PICTURE, 0);
    rest();
    OK(s.by_mode[MODE_GL16] > n, "pictures come by GL16", s.by_mode[MODE_GL16], n);
    at_rest(-6);
    /* a refresh that fails */
    letters(here, 0);
    s.fail_next = 1;
    show(here, LOOK_TEXT, 0);
    n = s.by_mode[MODE_GC16];
    wait_ms(3000);
    OK(s.by_mode[MODE_GC16] > n, "a refresh that failed is made good with a clean one", s.by_mode[MODE_GC16] - n, 1);
    for (int y = 0; y < H; y++)
        for (int x = 0; x < W; x++)
            if (s.fb[y][x] >> 4 != s.belief[y][x] / 2 || s.belief[y][x] != g.want[y][x]) {
                OK(0, "and all is shown", x, y);
                return;
            }
}

static void one_sequence(int nr) {
    seed = nr * 6007 + 5;
    int own = nr % 3 == 0 ? 0 : 10 + nr % 8, degrees = own && rnd(4) ? 26 + rnd(10) : nr % 7 == 0 ? 99 : rnd(34) - 3;
    start(own, degrees, nr + 100);
    letters(ALL, 0);
    show(ALL, rnd(4) ? LOOK_TEXT : LOOK_PICTURE, rnd(2));
    if (rnd(3)) rest();
    for (int i = 0, n = 6 + rnd(24); i < n; i++) {
        box b = somewhere();
        switch (rnd(13)) {
        case 0:
        case 1:
            letters(b, rnd(4) == 0);
            show(b, LOOK_TEXT, 0);
            break;
        case 2: /* quick page turns */
            for (int k = rnd(6); k >= 0; k--) {
                letters(b, 0);
                show(b, LOOK_TEXT, 0);
                wait_ms(rnd(200));
            }
            break;
        case 3:
        case 4:
        case 5:
            for (int k = rnd(12); k >= 0; k--) {
                if (b.h > 4) slide(b, 1 + rnd(3));
                else dots(b);
                show(b, rnd(9) ? LOOK_TEXT : LOOK_PICTURE, 1);
                if (rnd(3) == 0) glass_hold(&g, b);
                wait_ms(rnd(rnd(6) ? 60 : 500));
            }
            if (rnd(2)) show(b, LOOK_TEXT, 0);
            break;
        case 6:
            picture(b);
            show(b, LOOK_PICTURE, 0);
            break;
        case 7: /* a tap, and the page it brings */
            turn_over(b);
            show(b, LOOK_PRESS, 0);
            wait_ms(rnd(150));
            turn_over(b);
            show(b, LOOK_PRESS, 0);
            wait_ms(rnd(60));
            letters(ALL, 0);
            show(ALL, LOOK_TEXT, 0);
            break;
        case 8:
            glass_dark(&g, rnd(2));
            turn_over(ALL);
            show(ALL, LOOK_TEXT, 0);
            break;
        case 9: { /* one over the other */
            box c = somewhere();
            dots(b);
            show(b, LOOK_FILM, 1);
            letters(c, 0);
            show(c, LOOK_TEXT, 0);
            dots(b);
            show(b, LOOK_FILM, 1);
            break;
        }
        case 10:
            if (rnd(3) == 0) glass_flash(&g);
            else if (rnd(6) == 0 && nr % 5 == 0) glass_warm(&g, rnd(34) - 3);
            break;
        case 11:
            rest();
            break;
        case 12: { /* a sheet that is drawn down */
            int h = 2 + rnd(6);
            for (int k = 0; k * h + h <= H; k++) {
                box c = {0, k * h, W, h};
                dots(c);
                show((box){0, 0, W, k * h + h}, LOOK_TEXT, 1);
                wait_ms(20 + rnd(40));
            }
            break;
        }
        }
        if (rnd(3)) wait_ms(rnd(rnd(4) ? 120 : 1500));
    }
    rest();
    at_rest(nr);
}

/* ---- a new page, and little films that play on it ----
 * How many ms does it take until the page is whole beside them, black where it is dark and white where it is light? So long an
 * old page can be seen in it. greys: the same for the old grey edges, which go a little later. */
/* The page; its old grey edges; the longest that one little film stood still; and how much
 * of the rest (percent) is not finished 1.3 s after it, in the cells that no film touches. */
typedef struct { double whole, greys, stands, pale; } lateness;
static lateness page_is_whole(int nr) {
    seed = nr * 7001 + 3;
    start(0, nr % 4 ? 28 + rnd(6) : 14 + rnd(14), nr + 100);
    letters(ALL, 0);
    show(ALL, LOOK_TEXT, 0);
    if (rnd(4)) rest(); else wait_ms(rnd(700));
    if (rnd(2)) {                                             /* the tap that opens it */
        box b = somewhere();
        turn_over(b);
        show(b, LOOK_PRESS, 0);
        wait_ms(rnd(120));
    }
    letters(ALL, 0);
    show_parts(ALL, nr % 3 ? 1 : 1 + rnd(5), 0);
    struct { box b; double next, every, drawn; } play[4];
    const int many = 1 + rnd(4), moving = rnd(2);
    const double begin = s.clock;
    long flashes = s.flashes;
    for (int i = 0; i < g.runs; i++) flashes -= g.run[i].full;
    lateness late = {0, 0, 0, 0};
    for (int i = 0; i < many; i++) {
        int w = 6 + rnd(30), h = 6 + rnd(20);
        play[i].b = (box){rnd(W - w + 1), rnd(H - h + 1), w, h};
        play[i].every = 90 + rnd(90);
        play[i].next = begin + rnd(200);
        play[i].drawn = begin;
    }
    int counted = 0;
    while (s.clock < begin + 4000) {
        int pale = 0, rest_of_it = 0;
        for (int i = 0; i < many; i++)
            if (s.clock >= play[i].next) {
                dots(play[i].b);
                show(play[i].b, LOOK_TEXT, moving);
                play[i].next = fmax(play[i].next + play[i].every, s.clock);
            }
        wait_ms(10);
        for (int i = 0; i < many; i++) {
            const box b = play[i].b;
            int waits = 0;
            for (int y = b.y; y < b.y + b.h; y++)
                for (int x = b.x; x < b.x + b.w; x++) waits += turned_wrong(x, y) && !is_soft(g.state[y][x]);
            if (!waits) play[i].drawn = s.clock;
            late.stands = fmax(late.stands, s.clock - play[i].drawn);
        }
        for (int y = 0; y < H; y++)
            for (int x = 0; x < W; x++) {
                int plays = 0;
                for (int i = 0; i < many; i++) plays |= box_has(play[i].b, x, y);
                if (!plays && !counted && s.clock >= begin + 1300) {
                    int beside = 0;
                    const box cell = {x / GLASS_CELL_W * GLASS_CELL_W, y / GLASS_CELL_H * GLASS_CELL_H, GLASS_CELL_W, GLASS_CELL_H};
                    for (int i = 0; i < many; i++) beside |= overlap(cell, play[i].b);
                    if (!beside) rest_of_it++, pale += g.state[y][x] != g.want[y][x];
                }
                if (plays || !turned_wrong(x, y)) continue;
                if (is_soft(g.state[y][x])) late.greys = s.clock - begin;
                else late.whole = s.clock - begin;
            }
        if (rest_of_it) late.pale = 100. * pale / rest_of_it, counted = 1;
    }
    rest();
    at_rest(nr);
    if (s.flashes != flashes) late = (lateness){0, 0, 0, 0};      /* it came as a flash, or during one: that takes its time */
    return late;
}
static void pages_with_films(int many) {
    double sum[2][4] = {{0}}, worst[2][4] = {{0}};
    int which[2][4] = {{0}}, n[2] = {0};
    for (int i = 1; i <= many; i++) {
        const lateness ms = page_is_whole(i);
        const int cold = g.told < 24;
        const double all[4] = {ms.whole, ms.greys, ms.stands, ms.pale};
        n[cold]++;
        for (int k = 0; k < 4; k++) {
            sum[cold][k] += all[k];
            if (all[k] > worst[cold][k]) worst[cold][k] = all[k], which[cold][k] = i;
        }
        OK(ms.whole <= (cold ? 700 : 430), "a new page is whole at once, whatever plays on it", i, (long)ms.whole);
        OK(ms.greys <= (cold ? 900 : 600), "and the old grey edges are gone soon", i, (long)ms.greys);     /* in what he pressed they go when that is done */
    }
    if (n[0]) OK(sum[0][3] / n[0] <= 20, "what no film touches is finished meanwhile", n[0], (long)(sum[0][3] / n[0]));
    if (!quiet)
        for (int c = 0; c < 2; c++)
            printf("%d new pages with little films on them, %s: whole after %.0f ms, at worst %.0f (page %d); old greys gone after %.0f, at worst %.0f (page %d); a film stood %.0f, at worst %.0f (page %d); not finished after 1.3 s: %.0f %%, at worst %.0f (page %d)\n",
                   n[c], c ? "14 to 27 degrees" : "warm", sum[c][0] / n[c], worst[c][0], which[c][0], sum[c][1] / n[c], worst[c][1], which[c][1],
                   sum[c][2] / n[c], worst[c][2], which[c][2], sum[c][3] / n[c], worst[c][3], which[c][3]);
}

/* ---- faults that there were once; each check says what must hold ---- */
static int faults;
static void must(long wrong, const char *what) {
    printf("%s: %s", wrong ? "FAULT" : "good", what);
    if (wrong) printf(": %ld times", wrong);
    printf("\n");
    faults += wrong > 0;
}

static void old_faults(void) {
    /* 1: the very first refresh fails, as a full one that cleans */
    start(0, 28, 3);
    letters(ALL, 0);
    s.fail_next = 1;
    show(ALL, LOOK_TEXT, 0);
    rest();
    long wrong = 0;
    for (int y = 0; y < H; y++)
        for (int x = 0; x < W; x++) wrong += s.belief[y][x] != g.want[y][x];
    must(wrong, "after a cleaning refresh that failed the page is shown all the same (dots)");
    /* 2: a light page of text is scrolled in A2 */
    start(0, 28, 4);
    letters(ALL, 0);
    show(ALL, LOOK_TEXT, 0);
    rest();
    for (int i = 0; i < 6; i++) {
        slide(ALL, 3);
        show(ALL, LOOK_TEXT, 1);
        wait_ms(130);
    }
    wrong = 0;
    for (int y = 0; y < H; y++)
        for (int x = 0; x < W; x++) wrong += is_soft(g.state[y][x]) && g.state[y][x] != g.want[y][x];
    must(wrong, "while a page moves no old grey stays where it does not belong (dots)");
    wrong = 0;
    for (int i = 0; i < 60; i++) { /* two boxes side by side, one right after the other */
        const int y = 8 + rnd(H - 16);
        start(0, 28, i + 1);
        letters(ALL, 0);
        show(ALL, LOOK_TEXT, 0);
        rest();
        letters(ALL, 0);
        show(ALL, LOOK_TEXT, 0);
        wait_ms(550 + rnd(600));                              /* perhaps it is just being finished */
        letters(ALL, 0);
        show((box){0, 0, W, y}, LOOK_TEXT, 0);
        show((box){0, y, W, H - y}, LOOK_TEXT, 0);
        long missing[2] = {0};
        for (int r = 0; r < H; r++)
            for (int x = 0; x < W; x++) missing[r >= y] += turned_wrong(x, r) && !is_soft(g.state[r][x]);
        if (!missing[0]) wrong += missing[1];                 /* the first one is there: then nothing was in the way */
    }
    must(wrong, "a new part does not wait because the one beside it still has old greys to free (dots)");
    /* He goes on just while the page before is being finished, which takes two steps in a cool room. */
    long late = 0;
    for (int i = 0; i < 200; i++) {
        start(0, 12 + i % 20, i + 1);
        letters(ALL, 0);
        show(ALL, LOOK_TEXT, 0);
        rest();
        letters(ALL, 0);
        show(ALL, LOOK_TEXT, 0);
        wait_ms(550 + rnd(800));
        const box b = i % 2 ? ALL : (box){rnd(40), rnd(40), 40, 10};
        letters(b, 0);
        show(b, i % 2 ? LOOK_TEXT : LOOK_PRESS, 0);
        wait_ms(900);
        for (int y = b.y; y < b.y + b.h; y++)
            for (int x = b.x; x < b.x + b.w; x++) late += turned_wrong(x, y) && !is_soft(g.state[y][x]);
    }
    must(late, "what he does while a page is being finished is there within 0.9 s (dots)");
    /* The flash that is due comes with a page he opens at any moment: the last one is not finished, a little film plays on it, he has just
     * pressed something. It must take all of the last page away, and nothing may stay behind for good. */
    long stands = 0, stays = 0, came = 0, pieces = 0;
    for (int i = 0; i < 300; i++) {
        start(0, 6 + i % 28, i + 1);
        s.hiccups = 0;
        letters(ALL, 0);
        show(ALL, LOOK_TEXT, 0);
        rest();
        letters(ALL, 0);
        show(ALL, LOOK_TEXT, 0);
        const box b = somewhere();
        for (int k = rnd(16); k > 0; k--) {
            dots(b);
            show(b, LOOK_FILM, 0);
            wait_ms(100);
        }
        const box pressed = somewhere();
        turn_over(pressed);
        show(pressed, LOOK_PRESS, 1);
        wait_ms(rnd(150));
        g.old = ALL;
        const long f = s.flashes, sends = s.sends;
        double first = 0;                                     /* when something of the new page goes to the display */
        letters(ALL, 0);
        show(ALL, LOOK_TEXT, 0);
        for (int k = 0; k < 400 && s.flashes == f && glass_next(&g) < 1e17; k++) {
            if (!first && s.sends > sends) first = s.clock;
            wait_ms(5);
        }
        pieces += s.flashes > f && first && g.told >= 24 && s.clock - first > 220; /* one refresh in the fast mode takes 0.14 to 0.18 s here */
        wait_ms(40);                                          /* the driver has read it */
        if (s.flashes > f) {
            came++;
            for (int y = 0; y < H; y++)
                for (int x = 0; x < W; x++) stands += turned_wrong(x, y) && !is_soft(g.state[y][x]);
        }
        rest();
        for (int y = 0; y < H; y++)
            for (int x = 0; x < W; x++) stays += !right(x, y);
    }
    must(came < 60, "a flash comes with a page he opens quickly");
    must(pieces, "before the flash he does not see pieces of the new page in the old one for long");
    must(stands, "a page that comes as a flash has nothing black of the last one in it (dots)");
    must(stays, "nothing of the last page stays for good after a flash (dots)");
    /* What the code notes for itself must be true after every call. */
    long unknown = 0, greys = 0, marks = 0;
    for (int i = 0; i < 300; i++) {
        start(i % 2 ? 16 : 0, 28, i + 1);
        for (int k = 0; k < 40; k++) {
            box b = somewhere();
            if (rnd(8) == 0) s.fail_next = 1;
            if (rnd(2)) letters(b, 0);
            else slide(b, 1);
            show(b, LOOK_TEXT, rnd(2));
            wait_ms(rnd(rnd(3) ? 100 : 2000));
            for (int y = 0; y < H; y++)
                for (int x = 0; x < W; x++) {
                    int st = g.state[y][x], cell = g.greys[y / GLASS_CELL_H][x / GLASS_CELL_W];
                    unknown += st == UNKNOWN && !box_has(g.unknown, x, y);
                    if (st != BLACK && st != WHITE && !is_unfinished(st) && !(g.own && is_soft(st)))
                        greys += !(cell & (is_soft(st) ? SOFT_GREYS : PICTURE_GREYS));
                }
            for (int p = 0; p < GLASS_PASSES; p++)
                FOR_CELLS(ALL, r, c) marks += g.cell[p][r][c].n != 0;
        }
    }
    must(unknown, "every unknown dot lies in the box `unknown` (fault 1)");
    must(greys, "every cell with greys that the fast mode cannot move is noted (fault 2)");
    must(marks, "no cell stays marked after a call (fault 3)");
}

/* Most of the screen changes from light to dark or back: then a flash comes with the page anyway. */
static int most_turn(void) {
    int n = 0;
    for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) n += (s.fb[y][x] >= 128) != (page[y][x] >= 128);
    return n * 100 >= W * H * 47;                              /* just under half: the glass counts by what it knows of each dot, not by the page */
}
/* Another program had the display: it moved a page in black and white, ended, and the next page comes without a flash, clean. */
static void after_another(int degrees, unsigned sd) {
    start(0, degrees, sd);
    letters(ALL, 0), show(ALL, LOOK_TEXT, 0), rest();
    dots(ALL);
    for (int i = 0, n = 1 + rnd(6); i < n; i++) {
        const box b = rnd(3) ? ALL : somewhere();
        if (i) turn_over(somewhere());
        for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) page[y][x] = page[y][x] >= 128 ? 255 : 0;
        const box all = i ? b : ALL;
        for (int y = all.y; y < all.y + all.h; y++) out.row(out.me, all.x, y, all.w, page[y] + all.x);
        out.send(out.me, all, i ? MODE_A2 : MODE_GC16, !i, g.told);
        sim_until(&s, s.clock + 3000);                        /* it waits for its last one, too, before it ends */
    }
    const int grey = !rnd(5);
    if (grey) {
        const uint8_t one = 0x77;
        sim_until(&s, s.clock + 3000), out.row(out.me, 5, 5, 1, &one), out.send(out.me, (box){5, 5, 1, 1}, MODE_GL16, 0, g.told), sim_until(&s, s.clock + 3000);
    }
    const long flashes = s.by_mode[MODE_GC16];
    memset(s.bad, 0, sizeof s.bad);                            /* that program is not what is tested here */
    const int dark = rnd(2);                                   /* on a dark page the frame buffer says it, too: the app has seen to it (apps/inkshell.h, ink_stands) */
    glass_open(&g, &out, 0), glass_dark(&g, dark), glass_warm(&g, degrees);
    OK(glass_found(&g) == !grey, "it knows black and white, and no greys", degrees, grey);
    memset(g.worn, 0, sizeof g.worn);                          /* so dense a page on so small a screen would be due for a flash */
    letters(ALL, dark);
    int most = most_turn();
    if (rnd(2)) show(ALL, LOOK_TEXT, 0);
    else show((box){0, 0, W, 20}, LOOK_TEXT, 0), picture((box){0, 20, W, 24}), show((box){0, 20, W, 24}, LOOK_PICTURE, 0), show((box){0, 44, W, H - 44}, LOOK_TEXT, 0);
    if (rnd(2)) wait_ms(rnd(400)), memset(g.worn, 0, sizeof g.worn), letters(ALL, dark), most |= most_turn(), show(ALL, LOOK_TEXT, 0);
    rest();
    if (!most) OK((s.by_mode[MODE_GC16] == flashes) == !grey, dark ? "the dark page after another program comes without a flash" : "the page after another program comes without a flash", degrees, s.by_mode[MODE_GC16] - flashes);
    at_rest(-20);
}
int main(int c, char **v) {
    if (c < 4) return 2;
    maker = v[1];
    own_dir = v[2];
    quiet = c > 4 && *v[4] == 'q';
    if (c > 4 && *v[4] == 'f') {
        old_faults();
        printf("%d checks, %d failed\n", checks, faults);
        return faults > 0;
    }
    int many = atoi(v[3]);
    if (c > 4 && *v[4] == 'p') {
        pages_with_films(many);
        printf("%d checks, %d failed\n", checks, failed);
        return failed > 0;
    }
    long sends = 0, mode[16] = {0};
    double longest = 0;
    int first = c > 5 ? atoi(v[5]) : 0; /* to look at one sequence alone */
    if (!first) {
        table_adds_up();
        every_way();
        single(0, 28);
        single(0, 5);
        single(0, 22);
        single(13, 28);
        single(10, 40);
        single(17, 27);
        for (int i = 0; i < 400; i++) after_another(i % 43 - 3, i + 1);
    }
    for (int i = first; i < first + many && failed < 40; i++) {
        one_sequence(i);
        sends += s.sends;
        for (int k = 0; k < 16; k++) mode[k] += s.by_mode[k];
        if (s.longest > longest) longest = s.longest;
    }
    if (!quiet)
        printf("%d sequences, about %ld refreshes (A2 %ld, ours %ld, DU4 %ld, DU %ld, GL16 %ld, GC16 %ld). "
               "Longest wait inside a call: %.0f ms\n",
               many, sends, mode[MODE_A2], mode[MODE_OWN], mode[MODE_DU4], mode[MODE_DU], mode[MODE_GL16],
               mode[MODE_GC16], longest);
    printf("%d checks, %d failed\n", checks, failed);
    return failed > 0;
}
