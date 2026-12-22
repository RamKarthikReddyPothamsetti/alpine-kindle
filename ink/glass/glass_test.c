/* glass_test: the rules of glass.c on the pretend display.   glass_test MAKER OWN_DIR SEQUENCES [quiet]
 * Built with a small display (test.sh), so that thousands of sequences fit into seconds. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "glass_sim.h"
enum { W = GLASS_W, H = GLASS_H };
static int checks, failed, quiet;
static void ok_(int good, const char *what, int line, long a, long b) {
    checks++;
    if (!good && failed++ < 12 && !quiet) printf("FAIL line %d: %s (%ld, %ld)\n", line, what, a, b);
}
#define OK(good, what, a, b) ok_(good, what, __LINE__, a, b)
static glass g; static glass_sim s; static glass_out out;
static uint8_t page[H][W], look[H][W];
static unsigned seed = 1;
static int rnd(int n) { seed ^= seed << 13, seed ^= seed >> 17, seed ^= seed << 5; return seed % n; }
static const char *maker, *own_dir;
static const box ALL = {0, 0, W, H};
static void start(int own, int degrees, unsigned sd) {
    static int loaded = -1;
    if (loaded != own) {
        char name[512]; snprintf(name, sizeof name, "%s/own-%d.bin", own_dir, own);
        if (sim_open(&s, maker, own ? name : 0, sd, &out)) { printf("cannot read the tables\n"); exit(2); }
        loaded = own;
    }
    sim_reset(&s, sd), seed = sd * 7919 + 1;
    memset(page, 255, sizeof page), memset(look, 0, sizeof look);
    OK(glass_open(&g, &out, own) == 0, "opens", own, 0);
    glass_warm(&g, degrees), s.told = &g.told;
    if (own) glass_dark(&g, 1);                                                 /* our own pulses are for dark pages */
}
static void show(box b, enum look l, int moving) {
    for (int y = b.y; y < b.y + b.h; y++) memset(look[y] + b.x, l, b.w);
    glass_show(&g, page[0], W, b, l, moving);
}
static void wait_ms(double ms) {
    double end = s.clock + ms;
    for (int i = 0; glass_next(&g) <= end; i++) { if (i > 3000) { OK(0, "it wants its turn without end", i, 0); break; } sim_until(&s, glass_next(&g) + (rnd(4) ? 0 : rnd(40))), glass_turn(&g); }
    sim_until(&s, end);
}
static void rest(void) { for (int i = 0; i < 60 && (glass_next(&g) < 1e17 || !sim_idle(&s)); i++) wait_ms(500); OK(glass_next(&g) > 1e17, "comes to rest", g.jobs, 0); }
/* Everything stands still: is every dot what the page wants, with all its pushes and none too many? */
static long most_extra;
static int right(int x, int y) {
    int v = page[y][x], n = s.name[y][x], l = look[y][x];
    if (s.fb[y][x] >> 4 != s.belief[y][x] / 2 || s.pos[y][x] != sim_number(&s, n)) return 0;
    if (l == LOOK_FILM) return n == (v >= 128 ? 30 : 0);
    if (l == LOOK_PICTURE) return n <= 30 && n != 10 && n != 20 && (v / 16 == 5 || v / 16 == 10 ? abs(n - v / 16 * 2) == 2 : n == v / 16 * 2);
    return n <= 30 && n % 10 == 0 && abs(n / 2 * 17 - v) <= 48;
}
static void at_rest(int nr) {
    int wrong = 0, wx = 0, wy = 0;
    for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) {
        if (!right(x, y) && !wrong++) wx = x, wy = y;
        if (labs(s.extra[y][x]) > most_extra) most_extra = labs(s.extra[y][x]);
    }
    if (wrong && failed < 12 && !quiet) printf("  sequence %d, told %d, own %d: dot %d %d wants %d (look %d), is %d, pushes %d, state %d; %d dots\n", nr, g.told, g.own, wx, wy, page[wy][wx], look[wy][wx], s.name[wy][wx], s.pos[wy][wx], g.state[wy][wx], wrong);
    OK(!wrong, "the right shade, all pushes in balance", nr, wrong);
    for (int i = 0; i < SIM_BAD; i++) { if (s.bad[i] && failed < 12 && !quiet) printf("  sequence %d: %s, %d times\n", nr, s.what[i], s.bad[i]); OK(!s.bad[i], "the driver got only what it may get", nr, i); }
}
/* ---- pages ---- */
static void letters(box b, int dark) {
    for (int y = b.y; y < b.y + b.h; y++) for (int x = b.x, run = 0, v = 255; x < b.x + b.w; x++) {
        if (run-- <= 0) run = 1 + rnd(5), v = rnd(3) ? 255 : rnd(4) ? 0 : rnd(256);
        page[y][x] = dark ? 255 - v : v;
    }
}
static void picture(box b) { int a = rnd(5), c = 1 + rnd(5), d = rnd(256); for (int y = b.y; y < b.y + b.h; y++) for (int x = b.x; x < b.x + b.w; x++) page[y][x] = d + a * x + c * y + rnd(20); }
static void dots(box b) { for (int y = b.y; y < b.y + b.h; y++) for (int x = b.x; x < b.x + b.w; x++) page[y][x] = rnd(2) * 255; }
static void turn_over(box b) { for (int y = b.y; y < b.y + b.h; y++) for (int x = b.x; x < b.x + b.w; x++) page[y][x] ^= 255; }
static void slide(box b, int by) {
    for (int y = 0; y < b.h - by; y++) memcpy(page[b.y + y] + b.x, page[b.y + y + by] + b.x, b.w);
    letters((box){b.x, b.y + b.h - by, b.w, by}, 0);
}
static box somewhere(void) { int w = 1 + rnd(rnd(2) ? W : 12), h = 1 + rnd(rnd(2) ? H : 8); return (box){rnd(W - w + 1), rnd(H - h + 1), w, h}; }

/* ---- the tables ---- */
static int code(int st) { return st == 1 || st == 5 ? 0 : st == 3 ? 2 : st == 29 ? 28 : st == 25 || st == 31 ? 30 : st; }
/* The maker's table adds up in every mode and range, read as glass.c reads it. */
static void table_adds_up(void) {
    start(0, 28, 1);
    for (int r = 0; r < 14; r++) {
        s.range = r;
        for (int a = 0; a < 32; a += 2) for (int b = 0; b < 32; b += 2) if (a != b) {
            int ga = sim_number(&s, a == 10 ? SIM_G10 : a == 20 ? SIM_G20 : a), gb = sim_number(&s, b == 10 ? SIM_G10 : b == 20 ? SIM_G20 : b), bw = a % 30 == 0 && b % 30 == 0;
            for (int m = 2; m <= 3; m++) OK(s.maker[m][r].net[a][b] == gb - ga, "GC16 and GL16 push the difference", a, b);
            if (b % 30 == 0) OK(s.maker[1][r].net[a][b] == gb - ga, "DU too, from every grey", a, b); else OK(!s.maker[1][r].any[a][b], "DU leaves dots for a grey alone", a, b);
            if (b % 10 == 0) OK(s.maker[7][r].net[a][b] == sim_number(&s, b) - (a % 10 ? ga : sim_number(&s, a)), "DU4 too, with its own 10 and 20", a, b); else OK(!s.maker[7][r].any[a][b], "DU4 leaves dots for other greys alone", a, b);
            if (!bw) OK(!s.maker[6][r].any[a][b], "A2 moves only black and white", a, b);
        }
    }
}
/* From every state, for every wish, for every reason: the refresh that the table names pushes exactly what lies between the two states, and the way ends at the wish. */
static int lies(int st, int p, int half_w, int half_b) {
    int white = sim_number(&s, 30);
    if (st == 31 || st == 29) return p;
    if (st == 1 || st == 3) return white - p;
    return st == 25 ? half_w : st == 5 ? half_b : sim_number(&s, st);
}
static void every_way(void) {
    static const int fin[9][2][3] = {{{12, 2, 10}, {21, 2, 4}}, {{21, 2, 4}, {21, 2, 22}}, {{18, 2, 8}, {43, 2, 16}}, {{15, 2, 6}}, {{27, 2, 4}, {30, 2, 4}}, {{21, 2, 4}, {43, 4, 24}}, {{24, 4, 2}, {38, 28, 4}}, {{30, 4, 4}, {38, 2, 2}}, {{27, 2, 4}}};
    for (int own = 0; own <= 17; own += own ? 1 : 10) for (int told = own ? 24 : 0; told <= 26; told++) {
        start(own, told ? told + 2 : -5, 3); OK(g.told == 18, "before the first page: the driver's own", g.told, 18);
        g.jobs = 0, glass_show(&g, page[0], W, (box){0, 0, 0, 0}, LOOK_TEXT, 0), glass_show(&g, page[0], W, ALL, LOOK_TEXT, 0);
        int r = s.range = sim_range(told), p = own ? own : s.maker[6][r].net[0][30], hw = p + s.maker[1][sim_range(fin[r][0][0])].net[fin[r][0][1]][30], hb = sim_number(&s, 30) - p + s.maker[1][sim_range(fin[r][0][0])].net[fin[r][0][2]][0];
        OK(g.told == told && g.own == !!own, "told", g.told, told);
        static const int states[2][20] = {{0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30, 1, 31, 5, 25}, {0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30, 3, 29}};
        for (int i = 0; i < (own ? 18 : 20); i++) for (int w = 0; w <= 30; w += 2) for (int why = 0; why < 4; why++) {
            int st = states[!!own][i], steps = 0;
            if (!own && i >= 18 && !fin[r][1][0]) continue;                          /* half finished: only where there are two steps */
            for (; st != w && steps < 6; steps++) {
                int pass = why < 3 ? g.pass[why][st][w] : 5, nx = why < 3 ? g.next[why][st][w] : (w >= 16 ? g.to_white : g.to_black)[st], a = code(st), b = code(nx), net = 0;
                if (pass == 8) { OK(why == 2 && nx == st, "a way on at rest", st, w); break; }
                const sim_table *t = pass == 2 ? &s.maker[7][r] : pass == 3 ? &s.maker[1][r] : pass == 1 ? &s.maker[3][r] : pass == 4 ? &s.own[1] : own ? &s.own[0] : &s.maker[6][r];
                if (pass >= 6) {
                    const int *f = fin[r][pass == 6]; a = f[st > 16 ? 1 : 2];
                    OK(!s.maker[6][8].any[code(st)][a], "no push on the way to the grey", st, a), t = &s.maker[1][sim_range(f[0])];
                }
                net = a == b ? 0 : t->net[a][b];
                OK(net == lies(nx, p, hw, hb) - lies(st, p, hw, hb), "pushes just what is missing", st * 100 + w, nx * 100 + why);
                OK(a == b || t->any[a][b] || nx == st || lies(nx, p, hw, hb) == lies(st, p, hw, hb), "really moves", st, w);
                st = nx;
                if (why == 3 || why == 2) break;
            }
            if (why < 2) OK(st == w && steps <= 4, "gets there", st, w);
            if (why == 3 && st != w && (own || (st % 30 == 0 || st & 1)) && st != 5 && st != 25 && (st < 2 || st > 28 || st & 1 || st % 10 == 0)) OK((st > 16) == (w >= 16), "looks right while it moves", st, w);
        }
    }
}
/* ---- single rules ---- */
static void single(int own, int degrees) {
    const box here = {8, 8, 40, 24};
    start(own, degrees, 11), s.hiccups = 0;
    glass_flash(&g), wait_ms(100), OK(!s.sends, "nothing to flash before the first page", s.sends, 0);
    letters(ALL, 0), show(ALL, LOOK_TEXT, 0), rest(), at_rest(-1);
    OK(s.by_mode[2] == 1, "the first page comes with one flash", s.by_mode[2], 1);
    long n = s.sends;
    show(ALL, LOOK_TEXT, 0), rest(); OK(s.sends == n, "the same page again: nothing is sent", s.sends, n);
    show(ALL, LOOK_TEXT, 1), rest(); OK(s.sends == n, "the same page as a moving one: nothing is sent", s.sends, n);
    letters(here, 0), show(ALL, LOOK_TEXT, 0); OK(s.sends > n && s.area <= 3L * W * H + here.w * here.h, "only what changed is sent", s.area, 0);
    rest(), at_rest(-2);
    /* two far corners: two boxes; side by side: one */
    n = s.sends, page[2][2] ^= 255, page[60][90] ^= 255, show(ALL, LOOK_TEXT, 0), rest(); OK(s.sends == n + 2, "far apart: two boxes", s.sends - n, 2);
    n = s.sends, page[2][2] ^= 255, page[4][10] ^= 255, show(ALL, LOOK_TEXT, 0), rest(); OK(s.sends == n + 1, "close together: one box", s.sends - n, 1);
    /* while it moves every dot looks light or dark as it should */
    dots(ALL);
    for (int i = 0; i < 4; i++) slide(ALL, 5), show(ALL, LOOK_TEXT, 1), sim_until(&s, s.clock + 50);
    long f = s.flashes; int p = own && degrees >= 26 ? own : s.maker[6][s.range].net[0][30], wrong = 0;
    while (!sim_idle(&s)) sim_until(&s, s.clock + 20);
    for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) {
        int v = page[y][x], q = s.pos[y][x], white = sim_number(&s, 30);
        if (v % 255 == 0) wrong += v ? q < (p < white - p ? p : white - p) : q > (p > white - p ? p : white - p); /* fast white, or white */
        if (v % 255 == 0) wrong += (v > 128) != (s.belief[y][x] > 15);
    }
    OK(!wrong, "a moving page shows the last picture", wrong, own);
    rest(), at_rest(-3);
    for (int i = 0; i < g.runs; i++) if (g.run[i].mode == 8) OK((int)(g.run[i].length / 11.77 + 0.5) == s.own[g.run[i].told == 3].frames, "knows how long our pulses take", g.run[i].told, s.own[1].frames);
    /* the flash */
    f = s.flashes, glass_flash(&g), rest(); OK(s.flashes == f + 1, "a flash when asked", s.flashes - f, 1);
    f = s.flashes; double t = s.clock;
    for (int i = 0; i < (g.dark ? GLASS_CHANGES_DARK : GLASS_CHANGES) - 1; i++) letters(ALL, 0), show(ALL, LOOK_TEXT, 0), wait_ms(1500);
    OK(s.flashes == f, "no flash before its number of changes", s.flashes - f, 0);
    letters(ALL, 0), show(ALL, LOOK_TEXT, 0), rest(); OK(s.flashes == f + 1, "and then one", s.flashes - f, 1); (void)t;
    f = s.flashes, turn_over(ALL), show(ALL, LOOK_TEXT, 0), rest(); OK(s.flashes == f + 1, "light and dark change places: a flash", s.flashes - f, 1);
    f = s.flashes, glass_dark(&g, !g.dark), wait_ms(2000); OK(s.flashes == f, "dark mode: not before its first page", s.flashes - f, 0);
    page[5][5] ^= 255, show(ALL, LOOK_TEXT, 0), rest(); OK(s.flashes == f + 1, "then one", s.flashes - f, 1);
    f = s.flashes, dots(here);
    for (int i = 0; i < 40; i++) { if (i == 10) glass_dark(&g, !g.dark); slide(here, 3), show(here, LOOK_TEXT, 1), wait_ms(60); }
    wait_ms(GLASS_QUIET - 200); OK(s.flashes == f, "never in the middle of a movement, nor right after it", s.flashes - f, 0);
    rest(); OK(s.flashes == f + 1, "but after it", s.flashes - f, 1); at_rest(-4);
    /* many small places at once */
    for (int i = 0; i < 300; i++) { box b = {rnd(W - 2), rnd(H - 2), 2, 2}; turn_over(b), show(b, rnd(2) ? LOOK_PRESS : LOOK_TEXT, 0); if (rnd(3) == 0) wait_ms(rnd(20)); }
    rest(), at_rest(-5);
    /* a picture that rests: full, and nothing around it */
    picture(here), show(ALL, LOOK_TEXT, 0), rest(), n = s.by_mode[5], picture(here), show(here, LOOK_PICTURE, 0), rest(); OK(s.by_mode[5] > n, "pictures come by GL16", s.by_mode[5], n), at_rest(-6);
    /* a refresh that fails */
    letters(here, 0), s.fail_next = 1, show(here, LOOK_TEXT, 0); n = s.by_mode[2], wait_ms(3000);
    OK(s.by_mode[2] > n, "a refresh that failed is made good with a clean one", s.by_mode[2] - n, 1);
    for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) if (s.fb[y][x] >> 4 != s.belief[y][x] / 2 || s.belief[y][x] != g.want[y][x]) { OK(0, "and all is shown", x, y); return; }
}
static void one_sequence(int nr) {
    seed = nr * 6007 + 5;
    int own = nr % 3 == 0 ? 0 : 10 + nr % 8, degrees = own && rnd(4) ? 26 + rnd(10) : nr % 7 == 0 ? 99 : rnd(34) - 3;
    start(own, degrees, nr + 100), letters(ALL, 0), show(ALL, rnd(4) ? LOOK_TEXT : LOOK_PICTURE, rnd(2));
    if (rnd(3)) rest();
    for (int i = 0, n = 6 + rnd(24); i < n; i++) {
        box b = somewhere();
        switch (rnd(13)) {
        case 0: case 1: letters(b, rnd(4) == 0), show(b, LOOK_TEXT, 0); break;
        case 2: for (int k = rnd(6); k >= 0; k--) letters(b, 0), show(b, LOOK_TEXT, 0), wait_ms(rnd(200)); break;               /* quick page turns */
        case 3: case 4: case 5: for (int k = rnd(12); k >= 0; k--) { if (b.h > 4) slide(b, 1 + rnd(3)); else dots(b); show(b, rnd(9) ? LOOK_TEXT : LOOK_PICTURE, 1), wait_ms(rnd(rnd(6) ? 60 : 500)); } if (rnd(2)) show(b, LOOK_TEXT, 0); break;
        case 6: picture(b), show(b, LOOK_PICTURE, 0); break;
        case 7: turn_over(b), show(b, LOOK_PRESS, 0), wait_ms(rnd(150)), turn_over(b), show(b, LOOK_PRESS, 0), wait_ms(rnd(60)), letters(ALL, 0), show(ALL, LOOK_TEXT, 0); break; /* a tap, and the page it brings */
        case 8: glass_dark(&g, rnd(2)), turn_over(ALL), show(ALL, LOOK_TEXT, 0); break;
        case 9: { box c = somewhere(); dots(b), show(b, LOOK_FILM, 1), letters(c, 0), show(c, LOOK_TEXT, 0), dots(b), show(b, LOOK_FILM, 1); } break;    /* one over the other */
        case 10: if (rnd(3) == 0) glass_flash(&g); else if (rnd(6) == 0 && nr % 5 == 0) glass_warm(&g, rnd(34) - 3); break;
        case 11: rest(); break;
        case 12: { int h = 2 + rnd(6); for (int k = 0; k * h + h <= H; k++) { box c = {0, k * h, W, h}; dots(c), show((box){0, 0, W, k * h + h}, LOOK_TEXT, 1), wait_ms(20 + rnd(40)); } } break;         /* a sheet that is drawn down */
        }
        if (rnd(3)) wait_ms(rnd(rnd(4) ? 120 : 1500));
    }
    rest(), at_rest(nr);
}
int main(int c, char **v) {
    if (c < 4) return 2;
    maker = v[1], own_dir = v[2], quiet = c > 4 && *v[4] == 'q';
    int many = atoi(v[3]); long sends = 0, mode[16] = {0}; double longest = 0;
    int first = c > 5 ? atoi(v[5]) : 0;                                         /* to look at one sequence alone */
    if (!first) table_adds_up(), every_way();
    if (!first) single(0, 28), single(0, 5), single(0, 22), single(13, 28), single(10, 40), single(17, 27);
    for (int i = first; i < first + many && failed < 40; i++) {
        one_sequence(i), sends += s.sends;
        for (int k = 0; k < 16; k++) mode[k] += s.by_mode[k];
        if (s.longest > longest) longest = s.longest;
    }
    if (!quiet) printf("%d sequences, about %ld refreshes (A2 %ld, ours %ld, DU4 %ld, DU %ld, GL16 %ld, GC16 %ld). Longest wait inside a call: %.0f ms. Black that stays under full refreshes: up to %ld pushes too many (the maker's table)\n", many, sends, mode[4], mode[8], mode[7], mode[1], mode[5], mode[2], longest, most_extra);
    printf("%d checks, %d failed\n", checks, failed);
    return failed > 0;
}
