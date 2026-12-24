/* glass_rules.c: from what a dot is to what it should be: which refresh, and what the dot is then.
 *
 * Every shade is a number of pushes away from black (white: 21 at 24 degrees). The maker's table holds to that in
 * every mode and temperature: a change pushes exactly the difference (glass_test.c adds it up). So a dot may take any
 * way through the modes, as long as each of them starts from what is REALLY there.
 *
 * How to read that table, if you do it yourself: [to][from], and 1 means towards black. */
#include <string.h>
#include "glass_inside.h"

/* For each temperature that the table knows: how many frames a mode takes, and how pale dots are finished. That was found by trying
 * all greys: fewest frames, among those where DU has no push the wrong way, where its pushes and those of a pale dot are at least the way
 * from wall to wall, and where a page may come in between (DU4 leaves a pale dot, whichever way it goes from that grey). glass_test.c
 * follows every one of these ways. A few pushes more than that do no harm: they press the ink against the wall, and that cleans it. From
 * 27 degrees on there are none, because we never tell that the ink is so warm; those lines are only told for the finishing itself. */
static const struct { int told, a2, du, gc16, du4; glass_finish finish; } range[] = {
    { 0, 35, 73, 131, 84, {18, 2, 10, 1}},
    { 3, 31, 65, 116, 75, {21, 2, 10, 1}},
    { 6, 28, 57, 102, 65, {24, 4,  8, 1}},
    { 9, 24, 51,  90, 58, {15, 2,  8, 0}},
    {12, 21, 43,  77, 49, {18, 2, 10, 0}},
    {15, 17, 37,  66, 42, {15, 2,  8, 0}},
    {18, 15, 31,  55, 35, {18, 2, 10, 0}},
    {21, 12, 26,  46, 29, {24, 4,  8, 0}},
    {24, 10, 22,  38, 24, {24, 4,  8, 0}},
    {27, 10, 19,  38, 24, {0}},
    {30, 10, 17,  38, 24, {0}},
    {33, 10, 15,  38, 24, {0}},
    {38, 10, 13,  38, 24, {0}},
    {43, 10, 12,  38, 24, {0}},
};
/* told for these: our own waveform has two parts; the way to a grey is shortest at 26 */
enum { TO_SETTLE = 3, TO_GREY = 26 };

static int range_of(int told) {
    int i = sizeof range / sizeof *range - 1;
    while (range[i].told > told) i--;
    return i;
}
glass_wave glass_wave_of(const glass *g, int pass) {
    switch (pass) {
    case INIT:    return (glass_wave){MODE_GC16, g->told};
    case GL16:    return (glass_wave){MODE_GL16, g->told};
    case DU4:     return (glass_wave){MODE_DU4, g->told};
    case SETTLE:  return (glass_wave){MODE_OWN, TO_SETTLE};
    case FAST:    return g->own ? (glass_wave){MODE_OWN, 0} : (glass_wave){MODE_A2, g->told};
    case FINISH:  return (glass_wave){MODE_DU, range[range_of(g->told)].finish.told};
    default:      return (glass_wave){MODE_A2, TO_GREY};      /* TELL */
    }
}
int glass_frames(const glass *g, glass_wave wave) {
    int i = range_of(wave.told);
    switch (wave.mode) {
    case MODE_OWN: return wave.told == TO_SETTLE ? 12 : g->pushes + 1;
    case MODE_A2:  return range[i].a2;
    case MODE_DU:  return range[i].du;
    case MODE_DU4: return range[i].du4;
    default:       return range[i].gc16;                      /* GL16 is as long */
    }
}

typedef struct { int pass, next; } way;

/* A dark page moves with our own waveform and is settled with its second part. Both know the soft greys, so nothing
 * has to be done before a movement, and settling brings the greys back. Returns 0 where a dark page is like a light
 * one. */
static int dark_rule(const glass *g, int why, int s, int w, way *to) {
    int solid = is_light(w) ? WHITE : BLACK, same_side = is_light(w) == is_light(s);
    if (why == BEFORE_MOVING && is_soft(s)) {
        *to = (way){NONE, s};
        return 1;
    }
    if (why != BEFORE_MOVING && same_side && (s == FAST_WHITE || s == FAST_BLACK)) {
        *to = (way){SETTLE, solid};
        return 1;
    }
    if (why != BEFORE_MOVING && (s == FAST_WHITE || s == FAST_BLACK)) {
        *to = (way){FAST, (is_light(w) ? g->to_white : g->to_black)[s]};
        return 1;
    }
    if (why == AFTER_MOVING && same_side && (s == BLACK || s == WHITE) && is_text(w)) {
        *to = (way){SETTLE, w};
        return 1;
    }
    return 0;
}
/* s: the state. w: the shade wanted. A light page that rests goes in one refresh, DU4: it has the same pushes as A2 and simply goes on to
 * the end, it knows the soft greys, and it may start from any dot, for from black to white it has all the pushes there are. */
static way rule(const glass *g, int why, int s, int w) {
    const int solid = is_light(w) ? WHITE : BLACK, other_side = is_light(w) != is_light(s);
    way to;
    if (s == w) return (way){NONE, s};
    /* The soft greys come with DU4 right after. */
    if (s == UNKNOWN) return why == BEFORE_MOVING ? (way){NONE, s} : (way){INIT, is_soft(w) ? solid : w};
    if (g->own && dark_rule(g, why, s, w, &to)) return to;
    if (is_unfinished(s) && other_side) {
        if (why == BEFORE_MOVING && !is_told(s)) return (way){NONE, s};
        return (way){DU4, !is_told(s) ? solid : is_light(w) ? PALE_WHITE : PALE_BLACK};
    }
    /* A2 moves black and white only, so greys become one of them first. */
    /* A2 moves nothing that the driver takes for a grey. Those that stay go with those that turn, or each picture would find some more of them and hold the page up for as long as DU4 takes. */
    if (why == BEFORE_MOVING && is_told(s)) return (way){DU4, is_light(w) ? PALE_WHITE : PALE_BLACK};
    if (why == BEFORE_MOVING) return is_unfinished(s) || s == BLACK || s == WHITE ? (way){NONE, s} : (way){DU4, solid};
    switch (s) {
    case PALE_BLACK: return (way){TELL, TOLD_BLACK};
    case PALE_WHITE: return (way){TELL, TOLD_WHITE};
    case HALF_BLACK: return (way){TELL, LAST_BLACK};
    case HALF_WHITE: return (way){TELL, LAST_WHITE};
    case TOLD_BLACK: return (way){FINISH, range[range_of(g->told)].finish.twice ? HALF_BLACK : BLACK};
    case TOLD_WHITE: return (way){FINISH, range[range_of(g->told)].finish.twice ? HALF_WHITE : WHITE};
    case LAST_BLACK: return (way){FINISH, BLACK};
    case LAST_WHITE: return (way){FINISH, WHITE};
    }
    if (is_text(w)) return (way){DU4, w};
    /* GL16 would push too much: it counts from its own 10 and 20 */
    if (is_soft(s)) return (way){DU4, solid};
    return (way){GL16, w};
}

static void set_fast_states(glass *g) {
    for (int s = 0; s < 32; s++) g->to_white[s] = g->to_black[s] = s;
    if (!g->own) {
        /* There and back is not clean: ink does not return the way it went. */
        g->to_white[BLACK] = g->to_white[PALE_BLACK] = g->to_white[HALF_BLACK] = PALE_WHITE;
        g->to_black[WHITE] = g->to_black[PALE_WHITE] = g->to_black[HALF_WHITE] = PALE_BLACK;
        return;
    }
    /* 10 to 17 pushes of 21, and settling adds the others. There and back is not clean here either: the driver believes it is home, the ink
     * is pale. */
    g->to_white[BLACK] = g->to_white[PALE_BLACK] = FAST_WHITE;
    g->to_black[WHITE] = g->to_black[PALE_WHITE] = FAST_BLACK;
    g->to_white[FAST_BLACK] = PALE_WHITE;
    g->to_black[FAST_WHITE] = PALE_BLACK;
    /* From a clean grey the pushes to the wall are counted right. Dark grey is 11 pushes from black. */
    g->to_white[DARK] = g->to_white[LIGHT] = WHITE;
    g->to_black[LIGHT] = FAST_BLACK;
    g->to_black[DARK] = g->pushes >= 11 ? BLACK : FAST_BLACK;
}
static void set_shine(glass *g) {
    const glass_finish *f = &range[range_of(g->told)].finish;
    for (int s = 0; s < 32; s++) g->shine[s] = s / 2 * 17;
    g->shine[PALE_BLACK] = g->shine[HALF_BLACK] = g->shine[UNKNOWN] = 0;
    g->shine[PALE_WHITE] = g->shine[HALF_WHITE] = 255;
    g->shine[TOLD_BLACK] = g->shine[LAST_BLACK] = f->black / 2 * 17;
    g->shine[TOLD_WHITE] = g->shine[LAST_WHITE] = f->white / 2 * 17;
}
/* Light pages move in A2, dark ones with our own waveform, if it is loaded and the ink is warm enough for it. Another
 * temperature or way to move changes how many pushes an unfinished dot lacks, so it has to wait until there is none. */
void glass_set_rules(glass *g) {
    int own = g->pushes && g->warm >= 24 && g->dark;
    if ((g->told == g->warm && g->own == own) || g->jobs || glass_unfinished(g, SCREEN)) return;
    for (int i = 0; i < g->runs; i++)
        if (g->run[i].end > glass_now(g)) return;
    g->told = g->warm;
    g->own = own;
    set_fast_states(g);
    set_shine(g);
    memset(g->pass, NONE, sizeof g->pass);
    for (int why = AT_REST; why <= BEFORE_MOVING; why++)
        for (int s = 0; s < 32; s++)
            for (int w = 0; w <= 30; w += 2) {
                way to = rule(g, why, s, w);
                g->pass[why][s][w] = to.pass;
                g->next[why][s][w] = to.next;
            }
}
