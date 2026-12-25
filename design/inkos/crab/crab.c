/* crab.c: our crab, as a body of blocks, and everything it can do. After the one on claude.dev, drawn anew in our hand; on Home the same one stands in its room (design/inkos).
 * A move is a rule and no film: from the number of the picture comes how it stands, so it fits every size and both looks. design/inkos/crab/sheet.sh shows all of them side by side. */
#include "crab.h"
#include <math.h>
enum { CROSS, SMILE, SHUT, OPEN, NONE }; /* eyes */
typedef struct { float x, y, duck, lean, left, right, leg[4], look; int eyes; } pose; /* left, right: how far the arms are up, in radians */
typedef struct { kit_pt left, right, top; } hands;
static const float PI = 3.14159265f;
static float wave_of(float t, float period) { return sinf(2 * PI * t / period); }
static float smooth(float a) { a = a < 0 ? 0 : a > 1 ? 1 : a; return a * a * (3 - 2 * a); }

static hands crab(kit_pen *k, const pose *s) {
    kit_pt q[] = {{-66, -127}, {66, -127}, {66, -95}, {80, -95}, {80, -65}, {66, -65}, {66, 0}, {52, 0}, {52, -32}, {36, -32}, {36, 0}, {22, 0}, {22, -32}, {-22, -32}, {-22, 0}, {-36, 0}, {-36, -32}, {-52, -32}, {-52, 0}, {-66, 0},
                  {-66, -65}, {-80, -65}, {-80, -95}, {-66, -95}};
    enum { N = sizeof q / sizeof *q };
    const float low = 1 - .2f * s->duck;
    hands h;
    for (int side = -1; side <= 1; side += 2) {
        const float up = side < 0 ? s->left : s->right, d = (float)side, l = 14 + 24 * fminf(1, fabsf(up) / .35f), half = 15 - 2 * fminf(1, fabsf(up) / .35f);
        const float x = d * (66 + l * cosf(up)), y = -80 - l * sinf(up), a = half * sinf(up), b = half * cosf(up);
        const kit_pt lower = {x + d * a, y + b}, upper = {x - d * a, y - b};
        if (side < 0) q[21] = lower, q[22] = upper, h.left = (kit_pt){x, y}; else q[3] = upper, q[4] = lower, h.right = (kit_pt){x, y};
    }
    static const int foot[4][2] = {{18, 19}, {14, 15}, {10, 11}, {6, 7}};
    for (int i = 0; i < 4; i++) q[foot[i][0]].y -= s->leg[i], q[foot[i][1]].y -= s->leg[i];
#define AT(px, py) ((kit_pt){(px) + s->x + s->lean * -(py) / 127, (py) * low + s->y})
    for (int i = 0; i < N; i++) q[i] = AT(q[i].x, q[i].y);
    h.left = AT(h.left.x, h.left.y), h.right = AT(h.right.x, h.right.y), h.top = AT(0, -127);
    kit_solid(k, q, N, 14, 3.8f, 0);
    for (int d = -1; d <= 1; d += 2) {
        const float x = (float)d, l = s->look;
#define P(px, py) AT((px) + l, (py))
        const int eyes = s->eyes;
        if (eyes == SMILE) kit_lines(k, (kit_pt[]){P(x * 43 - 10, -82), P(x * 43, -98), P(x * 43 + 10, -82)}, 3, 5, .5f, 1);
        else if (eyes == SHUT) kit_lines(k, (kit_pt[]){P(x * 43 - 11, -86), P(x * 43 + 11, -86)}, 2, 5, .5f, 1);
        else if (eyes == OPEN) kit_shape(k, (kit_pt[]){P(x * 43 - 6, -100), P(x * 43 + 6, -100), P(x * 43 + 6, -80), P(x * 43 - 6, -80)}, 4, 2, 1);
        else if (eyes == CROSS) kit_lines(k, (kit_pt[]){P(x * 53, -102), P(x * 34, -90), P(x * 53, -78)}, 3, 5, .5f, 1);
        for (int e = 0; e <= 12; e += 12) kit_lines(k, (kit_pt[]){P(x * (float)(34 + e) + 4, -66), P(x * (float)(34 + e) - 4, -56)}, 2, 2.4f, .3f, 1);
    }
    return h;
}
static void cube(kit_pen *k, float x, float y, float r, int in) { kit_solid(k, KIT_P({x - r, y - r}, {x + r, y - r}, {x + r, y + r}, {x - r, y + r}), r * .55f, 3, in); }
static void steps(pose *s, float t, float period, float high) { for (int i = 0; i < 4; i++) { const float a = wave_of(t + (i % 2 ? period / 2 : 0), period); s->leg[i] = a > 0 ? a * high : 0; } }

static void waves(kit_pen *k, float t) {
    static const float arm[] = {0, 0, 0, .35f, .9f, 1.05f, .45f, 1.05f, .45f, 1.05f, .45f, 1.05f, .9f, .35f, 0, 0}, duck[] = {.5f, 1, .7f, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, .6f, .3f};
    const int i = (int)t % 16;
    pose s = {.left = arm[i], .duck = duck[i], .eyes = i > 2 && i < 15 ? SMILE : CROSS};
    crab(k, &s);
}
static void walks(kit_pen *k, float t) { /* there and back, and it looks where it goes */
    const float a = fmodf(t, 48) / 24, go = a < 1 ? smooth(a * 1.15f) : 1 - smooth((a - 1) * 1.15f), moving = fmodf(a, 1) < .87f;
    pose s = {.x = -80 + 160 * go, .look = moving ? (a < 1 ? 12 : -12) : 0, .y = moving ? -fabsf(wave_of(t, 4)) * 5 : 0, .eyes = OPEN};
    if (moving) steps(&s, t, 4, 14); else s.eyes = SMILE;
    crab(k, &s);
}
static void dances(kit_pen *k, float t) {
    const float a = wave_of(t, 8);
    pose s = {.lean = 26 * a, .x = 10 * a, .duck = .5f - .5f * cosf(4 * PI * t / 8), .left = a < 0 ? 1.1f : -.5f, .right = a < 0 ? -.5f : 1.1f, .eyes = SMILE};
    s.leg[a < 0 ? 3 : 0] = 14 * fabsf(a);
    crab(k, &s);
}
static void hops(kit_pen *k, float t) {
    const float a = fmodf(t, 8) / 8, up = a > .25f ? (a - .25f) / .75f : -1, y = up < 0 ? 0 : 4 * up * (1 - up);
    pose s = {.y = -62 * y, .duck = up < 0 ? 1 : 0, .left = up < 0 ? -.4f : .3f + .9f * y, .right = up < 0 ? -.4f : .3f + .9f * y, .eyes = SMILE};
    crab(k, &s);
    if (up < 0) for (int d = -1; d <= 1; d += 2) { const float x = (float)d; kit_lines(k, KIT_P({x * 92, -8}, {x * 112, -22}), 3.4f, .6f, 1), kit_lines(k, KIT_P({x * 98, 0}, {x * 124, -4}), 3.4f, .6f, 1); }
}
static void sleeps(kit_pen *k, float t) {
    const float down = fminf(1, fminf(t, 47 - t) / 4); /* it lies down, and at the end it gets up */
    pose s = {.duck = (1.15f + .35f * wave_of(t, 16)) * down, .eyes = SHUT};
    crab(k, &s);
    if (down == 1) for (int i = 0; i < 3; i++) { /* each z rises and grows */
        const float a = fmodf(t / 24 + i / 3.f, 1);
        kit_write(k, "z", 74 + 26 * a + 8 * sinf(a * 7), -112 - 96 * a, 16 + 18 * a, KIT_LEFT, 0, 1);
    }
}
static void discos(kit_pen *k, float t) {
    const int up = (int)(t / 4) % 2;
    const float a = fmodf(t, 4) / 4, bend = .5f - .5f * cosf(2 * PI * a);
    pose s = {.lean = up ? 16 : -10, .x = up ? 4 : -4, .right = up ? 1.05f : -.7f, .left = up ? -.6f : .2f, .duck = .5f * bend, .eyes = NONE};
    s.leg[0] = up ? 10 * bend : 0;
    kit_lines(k, KIT_P({-112, -262}, {-112, -214}), 3, .3f, 1); /* the ball of the disco room */
    kit_disc(k, -112, -186, 30, 1), kit_disc(k, -114, -188, 26, 0);
    for (int r = -2; r <= 2; r++) for (int c = -3; c <= 3; c++) {
        const float y = r * 10.f, w = sqrtf(fmaxf(0, 25 * 25 - y * y)), turn = (c + fmodf(t / 3, 1)) / 3.2f;
        if (fabsf(turn) < 1 && ((r + c + (int)(t / 3)) & 1)) { const float x = w * sinf(turn * PI / 2), h = fmaxf(1.5f, 4.4f * cosf(turn * PI / 2)); kit_shape(k, KIT_P({-114 + x - h, -192 + y}, {-114 + x + h, -192 + y}, {-114 + x + h, -184 + y}, {-114 + x - h, -184 + y}), 0, 1); }
    }
    for (int i = 0; i < 4; i++) { const float b = i * PI / 2 + .4f + t * .13f; kit_lines(k, KIT_P({-114 + 40 * cosf(b), -188 + 40 * sinf(b)}, {-114 + 52 * cosf(b), -188 + 52 * sinf(b)}), 3, .5f, 1); }
    const hands h = crab(k, &s);
    const float x = h.top.x - s.lean * .25f, y = h.top.y + 36; /* the glasses */
    for (int d = -1; d <= 1; d += 2) { const float c = x + d * 34; kit_shape(k, KIT_P({c - 28, y - 13}, {c + 28, y - 13}, {c + 22, y + 15}, {c - 22, y + 15}), 2, 1), kit_lines(k, KIT_P({c - 14, y + 5}, {c - 2, y - 7}), 4, .3f, 0); }
    kit_lines(k, KIT_P({x - 66, y - 10}, {x + 66, y - 10}), 5, .3f, 1);
}
static void juggles(kit_pen *k, float t) {
    pose s = {.left = .25f + .35f * wave_of(t, 6), .right = .25f - .35f * wave_of(t, 6), .eyes = OPEN, .duck = .15f + .15f * wave_of(t, 3)};
    const hands h = crab(k, &s);
    for (int i = 0; i < 3; i++) { /* from the left hand to the right one in a bow, and back in another */
        const float a = fmodf(t / 12 + i / 3.f, 1), b = fmodf(a * 2, 1), from = a < .5f ? h.left.x - 6 : h.right.x + 6, to = a < .5f ? h.right.x + 6 : h.left.x - 6;
        cube(k, from + (to - from) * b, h.left.y - 34 - 4 * 112 * b * (1 - b), 15, i == 1);
    }
}
static void lifts(kit_pen *k, float t) { /* down, up, it holds it, down again */
    const float a = fmodf(t, 24) / 24, up = a < .25f ? 0 : a < .42f ? smooth((a - .25f) / .17f) : a < .8f ? 1 : 1 - smooth((a - .8f) / .14f), shakes = up == 1 ? 2.5f * wave_of(t, 2.3f) : 0;
    pose s = {.duck = up == 1 ? .1f : 1.2f * (1 - up), .left = -.5f + 1.55f * up, .right = -.5f + 1.55f * up, .x = shakes, .eyes = a > .6f && a < .8f ? SMILE : a < .14f ? OPEN : CROSS};
    const float bar = -46 - 118 * up;
    const hands h = up > .5f ? (hands){{0, 0}, {0, 0}, {0, 0}} : crab(k, &s);
    (void)h;
    for (int d = -1; d <= 1; d += 2) kit_solid(k, KIT_P({s.x + d * 128 - 13, bar - 40}, {s.x + d * 128 + 13, bar - 40}, {s.x + d * 128 + 13, bar + 40}, {s.x + d * 128 - 13, bar + 40}), 12, 3.4f, 0);
    kit_lines(k, KIT_P({s.x - 114, bar}, {s.x + 114, bar}), 9, .3f, 1), kit_lines(k, KIT_P({s.x - 112, bar}, {s.x + 112, bar}), 3.4f, 0, 0);
    if (up > .5f) crab(k, &s);
}
static void parties(kit_pen *k, float t) {
    const float a = fmodf(t, 24), since = a - 6;
    pose s = {.left = since < 0 ? .1f : 1.1f, .right = since < 0 ? .5f : 1.05f, .duck = since < 0 ? a / 6 : 0, .y = since > 0 && since < 6 ? -30 * sinf(since / 6 * PI) : 0, .eyes = since < 0 ? CROSS : SMILE};
    const hands h = crab(k, &s);
    kit_solid(k, KIT_P({h.right.x - 4, h.right.y + 6}, {h.right.x + 8, h.right.y - 48}, {h.right.x + 40, h.right.y - 28}, {h.right.x + 8, h.right.y + 10}), 6, 3, 0);
    if (since < 0) return;
    for (int i = 0; i < 15; i++) { /* it flies up and out and comes down again */
        const float b = -2.45f + i * .135f, v = 18 + (i * 7 % 5) * 3.2f, x = h.right.x + 20 + v * cosf(b) * since * .95f, y = -166 + v * sinf(b) * since + 1.75f * since * since, r = 5 + i % 3;
        if (y > -4 || x > 168 || x < -168) continue;
        if (i % 3) kit_shape(k, KIT_P({x - r, y - r}, {x + r, y - r}, {x + r, y + r}, {x - r, y + r}), 2.6f, i % 3 == 1); else kit_line(k, KIT_P({x - 9, y}, {x - 3, y - 7}, {x + 3, y + 5}, {x + 9, y - 3}), 3, 0, 1);
    }
}
static void hides(kit_pen *k, float t, paper *p, float floor) { /* behind the line: only its eyes, then all of it */
    const float a = fmodf(t, 48), y = a < 10 ? 52 : a < 13 ? 52 + 90 * smooth((a - 10) / 3) : a < 18 ? 142 : a < 20 ? 142 - 152 * smooth((a - 18) / 2) : a < 21 ? -10 : a < 40 ? 0 : a < 44 ? 52 * smooth((a - 40) / 4) : 52;
    pose s = {.y = y, .look = a < 4 ? -16 : a < 8 ? 16 : 0, .eyes = a >= 18 && a < 40 ? SMILE : OPEN, .left = a >= 19 && a < 34 ? .8f + .3f * wave_of(t, 4) : 0, .right = a >= 19 && a < 34 ? .8f - .3f * wave_of(t, 4) : 0};
    const box was = p->clip;
    p->clip = box_cut(was, (box){0, 0, p->w, (int)floor}), crab(k, &s), p->clip = was;
}
static void searches(kit_pen *k, float t) {
    const float a = fmodf(t, 48) / 24, go = a < 1 ? smooth(a) : 1 - smooth(a - 1);
    pose s = {.x = -56 + 90 * go, .look = 14, .right = .35f + .12f * wave_of(t, 12), .y = -fabsf(wave_of(t, 6)) * 3, .eyes = OPEN};
    if (fmodf(a, 1) > .12f && fmodf(a, 1) < .88f) steps(&s, t, 6, 11);
    const hands h = crab(k, &s);
    const float x = h.right.x + 34, y = h.right.y - 40;
    kit_lines(k, KIT_P({h.right.x + 2, h.right.y + 2}, {x - 18, y + 22}), 9, .3f, 1);
    kit_disc(k, x + 5, y - 3, 33, 1), kit_disc(k, x, y, 33, 1), kit_disc(k, x, y, 27, 0);
    kit_shape(k, KIT_P({x - 8, y - 13}, {x + 8, y - 13}, {x + 8, y + 13}, {x - 8, y + 13}), 2, 1), kit_lines(k, KIT_P({x - 18, y - 8}, {x - 9, y - 19}), 3, .3f, 1); /* through it an eye is large */
}
static void types(kit_pen *k, float t) {
    const int thinks = fmodf(t, 48) > 32;
    pose s = {.left = thinks ? -.2f : -.55f + .22f * wave_of(t, 3), .right = thinks ? .75f + .06f * wave_of(t, 8) : -.55f - .22f * wave_of(t, 3), .eyes = thinks ? OPEN : CROSS, .look = thinks ? 10 : 0, .duck = thinks ? 0 : .2f, .x = 0};
    crab(k, &s);
    kit_solid(k, KIT_P({-58, -58}, {58, -58}, {58, 0}, {-58, 0}), 9, 3.4f, 0);  /* the computer from behind */
    kit_shape(k, KIT_P({-9, -38}, {9, -38}, {9, -20}, {-9, -20}), 3, 1);
    if (thinks) for (int i = 0; i < 1 + (int)(t / 3) % 3; i++) cube(k, 92 + 26 * i, -152, 6, 1);
}

/* n: its pictures; from: the one it begins with, so that it begins and ends where it stands; half, high: how far it reaches, in the crab's own dots (it is 160 wide and 127 high) */
static const struct { int n, from, half, high; } MOVE[CRAB_MOVES] = {{16, 0, 108, 146}, {48, 10, 182, 150}, {32, 0, 146, 150}, {24, 0, 132, 212}, {48, 0, 146, 236}, {40, 0, 172, 264}, {36, 0, 134, 262}, {48, 0, 164, 222}, {24, 0, 182, 268}, {48, 36, 112, 160}, {48, 14, 186, 176}, {48, 0, 184, 176}};

int crab_pictures(int move) { return MOVE[move].n; }
box crab_covers(int move, int middle, int foot, float big) {
    const int half = (int)ceilf((float)MOVE[move].half * big), high = (int)ceilf((float)MOVE[move].high * big);
    return (box){middle - half, foot - high, 2 * half, high + 4};
}
void crab_draw(paper *p, int move, int picture, int middle, int foot, float big) {
    static void (*const how[CRAB_MOVES])(kit_pen *, float) = {waves, walks, dances, hops, sleeps, discos, juggles, lifts, parties, 0, searches, types};
    kit_pen k = kit_take(p, 1105);
    k.k = big, k.x = (float)middle, k.y = (float)foot;
    if (move < 0) { const pose s = {.eyes = CROSS}; crab(&k, &s); return; }
    const float t = (float)((picture + MOVE[move].from) % MOVE[move].n);
    if (move == CRAB_HIDES) hides(&k, t, p, (float)foot); else how[move](&k, t);
}
void crab_begin(crab_play *a, int move, int times, double now) { *a = (crab_play){move + 1, 0, times, now + CRAB_MS}; }
int crab_goes(crab_play *a, double now) {
    if (!a->move || now < a->at) return 0;
    a->at = now + CRAB_MS;
    if (++a->picture == MOVE[a->move - 1].n) { a->picture = 0; if (!--a->left) a->move = 0, a->at = 0; }
    return 1;
}
