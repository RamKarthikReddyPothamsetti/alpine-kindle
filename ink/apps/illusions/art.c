/* art.c: see art.h. */
#include "art.h"
#include <math.h>
#include <string.h>
#define TAU 6.2831853f
enum { BLACK = 0, DARK = 0x55, LIGHT = 0xAA, WHITE = 255 };
static uint8_t *px;
static int N;
static void dots(float x0, float y0, float x1, float y1, int v) { /* a rectangle */
    int a = (int)lrintf(x0), b = (int)lrintf(y0), c = (int)lrintf(x1), d = (int)lrintf(y1);
    a = a < 0 ? 0 : a, b = b < 0 ? 0 : b, c = c > N ? N : c, d = d > N ? N : d;
    for (int y = b; y < d && a < c; y++) memset(px + y * N + a, v, (size_t)(c - a));
}
static void disc(float x, float y, float r, int v) {
    for (int j = (int)ceilf(y - r); j <= y + r; j++) {
        float w = sqrtf(fmaxf(0, r * r - (j - y) * (j - y)));
        if (j >= 0 && j < N) dots(x - w, j, x + w + 1, j + 1, v);
    }
}
static void line(float x0, float y0, float x1, float y1, float w, int v) {
    float l = hypotf(x1 - x0, y1 - y0);
    int a = (int)fmaxf(0, fminf(x0, x1) - w), b = (int)fmaxf(0, fminf(y0, y1) - w), c = (int)fminf(N - 1, fmaxf(x0, x1) + w), d = (int)fminf(N - 1, fmaxf(y0, y1) + w);
    if (l < .01f) return;
    float ux = (x1 - x0) / l, uy = (y1 - y0) / l;
    for (int y = b; y <= d; y++) for (int x = a; x <= c; x++) {
        float t = (x - x0) * ux + (y - y0) * uy, e = (y - y0) * ux - (x - x0) * uy;
        if (t >= -w / 2 && t <= l + w / 2 && fabsf(e) <= w / 2) px[y * N + x] = (uint8_t)v;
    }
}
static void ring(float x, float y, float r, float w, int v) {
    for (int j = (int)fmaxf(0, y - r - w); j <= fminf(N - 1, y + r + w); j++) for (int i = (int)fmaxf(0, x - r - w); i <= fminf(N - 1, x + r + w); i++)
{ float d = (i - x) * (i - x) + (j - y) * (j - y); if (d >= (r - w / 2) * (r - w / 2) && d <= (r + w / 2) * (r + w / 2)) px[j * N + i] = (uint8_t)v; }
}

/* A flat board. Small squares in two corners of each field pull its sides out of true, outward from the middle. */
static void bulge(int truth) {
    enum { F = 14 };
    float c = N / (float)F, q = c * .27f, m = c * .07f;
    for (int j = 0; j < F; j++) for (int i = 0; i < F; i++) {
        float x = i * c, y = j * c, dx = i + .5f - F / 2, dy = j + .5f - F / 2;
        int v = (i + j) & 1 ? BLACK : WHITE, w = WHITE - v;
        dots(x, y, x + c, y + c, v);
        if (truth || dx * dx + dy * dy > 31) continue;
        int left = dx * dy > 0;
        dots(left ? x + m : x + c - m - q, y + m, left ? x + m + q : x + c - m, y + m + q, w);
        dots(left ? x + c - m - q : x + m, y + c - m - q, left ? x + c - m : x + m + q, y + c - m, w);
    }
}
/* Four greys, one after the other round and round: at the edge of the eye they seem to run from black over dark to white. In the truth they lie the same way in both directions. */
static void wheels(int truth) {
    static const uint8_t runs[] = {BLACK, DARK, WHITE, LIGHT}, rests[] = {BLACK, DARK, WHITE, DARK};
    enum { RINGS_N = 7, UNITS = 20 };
    int at[13][2];
    memset(px, 0x99, (size_t)N * (size_t)N);
    for (int d = 0; d < 13; d++) { /* 3 x 3 and four between them */
        float R = N * (d < 9 ? .163f : .066f), X = N * (d < 9 ? (1 + 2 * (d % 3)) / 6.f : (d - 9) % 2 ? .6667f : .3333f), Y = N * (d < 9 ? (1 + 2 * (d / 3)) / 6.f : (d - 9) / 2 ? .6667f : .3333f);
        int turns = (d + (d >= 9)) & 1, first = d < 9 ? turns : 9 + (turns ? 0 : 1); /* two of each size are drawn, the others are copies */
        X = roundf(X), Y = roundf(Y), at[d][0] = (int)X, at[d][1] = (int)Y;
        if (d > first) {
            int half = (int)R;
            for (int y = -half; y <= half; y++) {
                int w = (int)sqrtf(R * R - (float)(y * y));
                memcpy(px + ((int)Y + y) * N + (int)X - w, px + (at[first][1] + y) * N + at[first][0] - w, (size_t)(2 * w + 1));
            }
            continue;
        }
        for (int y = (int)fmaxf(0, Y - R); y <= Y + R && y < N; y++) for (int x = (int)fmaxf(0, X - R); x <= X + R && x < N; x++) {
            float r = hypotf(x - X, y - Y) / R;
            if (r > 1) continue;
            if (r < .13f) { px[y * N + x] = BLACK; continue; }
            int k = (int)(-logf(r) / .3f);
            float u = (atan2f(y - Y, x - X) / TAU + 1) * UNITS + k * .5f;
            if (turns) u = 100 - u;
            u -= floorf(u);
            int part = u < .18f ? 0 : u < .5f ? 1 : u < .68f ? 2 : 3;
            px[y * N + x] = truth ? rests[part] : runs[part];
        }
    }
}
/* Four circles of small tilted squares: they seem to wind into each other. */
static void rings(int truth) {
    static const float at[] = {.43f, .335f, .24f, .145f};
    static const int many[] = {56, 44, 32, 20};
    memset(px, 0x88, (size_t)N * (size_t)N);
    disc(N * .5f, N * .5f, N * .012f, BLACK);
    for (int k = 0; k < 4; k++) {
        float h = N * .0165f, w = fmaxf(1.4f, N * .0062f);
        if (truth) ring(N * .5f, N * .5f, at[k] * N, w * 1.6f, WHITE);
        for (int i = 0; i < many[k]; i++) {
            float t = TAU * i / many[k], x = N * (.5f + at[k] * cosf(t)), y = N * (.5f + at[k] * sinf(t)), s = t + (k & 1 ? .3f : -.3f), c = cosf(s) * h, e = sinf(s) * h;
            float p[5][2] = {{x + c - e, y + e + c}, {x - c - e, y - e + c}, {x - c + e, y - e - c}, {x + c + e, y + e - c}, {x + c - e, y + e + c}};
            for (int j = 0; j < 4; j++) line(p[j][0], p[j][1], p[j + 1][0], p[j + 1][1], w, (i & 1) ? WHITE : BLACK);
        }
    }
}
/* Rows of black and white tiles with a grey joint between them. He can pull every second row. */
static void slant(int truth, int at) {
    enum { ROWS = 10 };
    float h = N / (float)ROWS, w = N * .125f, joint = fmaxf(1, N * .006f), shift = fmodf(at * N / 1000.f, 2 * w);
    memset(px, WHITE, (size_t)N * (size_t)N);
    for (int r = 0; r < ROWS; r++) {
        float off = r & 1 ? shift : 0;
        if (!truth) for (float x = off - 4 * w; x < N; x += 2 * w) dots(x, r * h, x + w, (r + 1) * h, BLACK);
    }
    for (int r = 0; r <= ROWS; r++) dots(0, r * h - joint / 2, N, r * h + joint / 2, truth ? BLACK : 0x88);
}
/* Nobody can see the figure while it stands still, for its dots are as wild as the others. It is only there while it moves. */
static unsigned wild(int x, int y) { unsigned h = (unsigned)x * 0x9E3779B1u ^ (unsigned)y * 0x85EBCA77u; h ^= h >> 15, h *= 0x2C1B3C6Du, h ^= h >> 12, h *= 0x297A2D39u; return h >> 15 & 1; }
static int inside(int what, float x, float y) { /* x, y: -1 to 1 */
    switch (what) {
    case 0: { float a = hypotf(x, (y + .02f) * 1.05f); return (a < .52f && y < .55f) || (y < 0 && y > -.85f && fabsf(fabsf(x) - .33f) < .17f * (y + .85f) / .5f && y < -.2f); } /* a cat's head */
    case 1: return (hypotf((x + .12f) * .85f, y * 1.55f) < .6f) || (x > .42f && x < .86f && fabsf(y) < (x - .36f) * .95f); /* a fish */
    case 2: return (y > -.1f && y < .75f && fabsf(x) < .55f && !(y > .28f && fabsf(x) < .15f)) || (y <= -.1f && y > -.75f && fabsf(x) < (y + .75f) * 1.22f); /* a house */
    case 3: { float a = hypotf(x + .48f, y); return (a < .36f && a > .15f) || (x > -.18f && x < .85f && fabsf(y) < .1f) || (y > 0 && y < .36f && ((x > .42f && x < .56f) || (x > .7f && x < .84f))); } /* a key */
    default: { float u = fabsf(x) * 1.15f, v = -y * 1.15f + .18f; float a = u * u + v * v - .42f; return a * a * a - u * u * v * v * v < 0; } /* a heart */
    }
}
static void hidden(int truth, int at, int what) {
    int g = N >= 600 ? 5 : 3, m = N / g + 1, go = at * N / 1000 / g;
    for (int j = 0; j < m; j++) for (int i = 0; i < m; i++) {
        int in = inside(what, (i + .5f - m * .5f) / (m * .5f), (j + .5f - m * .5f) / (m * .5f));
        dots(i * g, j * g, i * g + g, j * g + g, truth ? (in ? BLACK : WHITE) : wild(in ? i - go + 5000 : i, in ? j : j) ? BLACK : WHITE);
    }
}
/* White dots on the crossings of grey streets: dark ones flash up wherever he does not look. */
static void scintillate(int truth) {
    enum { F = 9 };
    float c = N / (float)F, w = c * .2f;
    memset(px, truth ? LIGHT : BLACK, (size_t)N * (size_t)N);
    if (!truth) for (int i = 0; i < F; i++) dots((i + .5f) * c - w / 2, 0, (i + .5f) * c + w / 2, N, 0x88), dots(0, (i + .5f) * c - w / 2, N, (i + .5f) * c + w / 2, 0x88);
    for (int j = 0; j < F; j++) for (int i = 0; i < F; i++) disc((i + .5f) * c, (j + .5f) * c, w * .72f, WHITE);
}
/* A board, a post and its shadow: a dark field in the light and a light field in the shadow have one and the same grey. */
static float step(float a, float b, float x) { x = (x - a) / (b - a), x = x < 0 ? 0 : x > 1 ? 1 : x; return x * x * (3 - 2 * x); }
static const float AX = .098f, AY = .056f, OX = .5f, OY = .33f; /* one field to the right goes AX right and AY down; one to the front AX left and AY down */
static float board_x(float u, float v) { return N * (OX + AX * (u - v)); }
static float board_y(float u, float v) { return N * (OY + AY * (u + v)); }
static void letter(int b, float u, float v) { /* A, B */
    float x = board_x(u, v), y = board_y(u, v), w = N * .013f, h = N * .021f, t = N * .005f;
    const float a[][4] = {{-w, h, 0, -h}, {0, -h, w, h}, {-w / 2, h * .3f, w / 2, h * .3f}}, c[][4] = {{-w, -h, -w, h}, {-w, -h, w * .5f, -h}, {w * .5f, -h, w * .7f, -h / 2}, {w * .7f, -h / 2, w * .4f, 0}, {-w, 0, w * .4f, 0}, {w * .4f, 0, w, h / 2}, {w, h / 2, w * .6f, h}, {w * .6f, h, -w, h}};
    for (int i = 0; i < (b ? 8 : 3); i++) { const float *l = b ? c[i] : a[i]; line(x + l[0], y + l[1], x + l[2], y + l[3], t, BLACK); }
}
static void grey(int truth) {
    memset(px, WHITE, (size_t)N * (size_t)N);
    for (int y = 0; y < N; y++) for (int x = 0; x < N; x++) {
        float X = ((float)x / N - OX) / AX, Y = ((float)y / N - OY) / AY, u = (X + Y) / 2, v = (Y - X) / 2, below = Y - (10 - fabsf(X));
        int i = (int)floorf(u), j = (int)floorf(v);
        if (i >= 0 && j >= 0 && i < 5 && j < 5) {
            float deep = step(1.75f, 1.05f, fabsf(u + v - 5)) * step(4.9f, 4.4f, u); /* the shadow falls from the post straight to the left, over the light fields of one row */
            px[y * N + x] = (uint8_t)((i + j) & 1 ? 0x77 - 0x44 * deep : 0xCC - 0x55 * deep);
        } else if (fabsf(X) <= 5 && below > 0 && below < 1) px[y * N + x] = X < 0 ? 0x66 : 0x44; /* the board is thick */
    }
    float X = board_x(4.5f, .5f), Y = board_y(4.5f, .5f), r = N * .075f, top = Y - N * .29f; /* the post */
    for (int y = (int)(top - r); y < Y + r; y++) for (int x = (int)(X - r); x <= X + r; x++) {
        float e = (x - X) / r, b = sqrtf(fmaxf(0, 1 - e * e)) * r * .55f;
        if (x >= 0 && x < N && y >= 0 && y < N && fabsf(e) <= 1 && y <= Y + b && y >= top - b) px[y * N + x] = (uint8_t)(y < top + b ? 0xDD : 0x99 - 0x55 * step(-.9f, .9f, -e) + 0x22 * step(.2f, 1, e));
    }
    if (truth) line(board_x(3.5f, 4.5f), board_y(3.5f, 4.5f), board_x(2.5f, 2.5f), board_y(2.5f, 2.5f), N * .05f, 0x77);
    letter(0, 3.5f, 4.5f), letter(1, 2.5f, 2.5f);
}
static void fins(float x, float y, float d, float s, float w) { line(x, y, x + d * s, y - s * .75f, w, BLACK), line(x, y, x + d * s, y + s * .75f, w, BLACK); }
/* The upper line has its fins inside, the lower one outside. He makes the lower one as long as the upper one. */
static void longer(int truth, int at) {
    float half = N * .25f, w = fmaxf(2, N * .011f), s = N * .09f, a = N * .34f, b = N * .66f, l = half * at / 1000;
    memset(px, WHITE, (size_t)N * (size_t)N);
    line(N * .5f - half, a, N * .5f + half, a, w, BLACK), line(N * .5f - l, b, N * .5f + l, b, w, BLACK);
    if (!truth) { fins(N * .5f - half, a, 1, s, w), fins(N * .5f + half, a, -1, s, w), fins(N * .5f - l, b, -1, s, w), fins(N * .5f + l, b, 1, s, w); return; }
    for (int k = 0; k < 2; k++) for (float y = a - s; y < b + s; y += N * .03f) dots(N * .5f + (k ? half : -half) - w / 4, y, N * .5f + (k ? half : -half) + w / 4 + 1, y + N * .015f, DARK);
}
/* He looks at the dot in the middle for twenty seconds, then the page goes white, and the lamp shines. */
static void stare(int truth, int at) {
    memset(px, WHITE, (size_t)N * (size_t)N);
    if (truth) { disc(N * .5f, N * .5f, N * .006f, BLACK); return; }
    float x = N * .5f, y = N * .44f, r = N * .26f;
    disc(x, y, r, BLACK);
    for (int j = (int)(N * .6f); j < N * .74f; j++) { float t = (j - N * .6f) / (N * .14f), h = N * (.19f - .08f * step(0, 1, t)); dots(x - h, j, x + h, j + 1, BLACK); }
    for (int k = 0; k < 3; k++) dots(x - N * .1f, N * (.755f + .035f * k), x + N * .1f, N * (.778f + .035f * k), BLACK);
    for (int k = 0; k < 9; k++) { float t = TAU * (.5f + k / 16.f); line(x + cosf(t) * N * .31f, y + sinf(t) * N * .31f, x + cosf(t) * N * .38f, y + sinf(t) * N * .38f, N * .022f, BLACK); }
    disc(x, N * .5f, N * .012f, WHITE), disc(x, N * .5f, N * .005f, BLACK);
    if (at > 0) for (int k = 0; k < at && k < 20; k++) { float t = TAU * (k / 20.f - .25f); disc(N * .5f + cosf(t) * N * .47f, N * .5f + sinf(t) * N * .47f, N * .008f, BLACK); } /* one goes out every second */
}
void art_draw(int which, uint8_t *to, int n, int truth, int at, int what) {
    px = to, N = n;
    switch (which) {
    case BULGE: bulge(truth); break;
    case WHEELS: wheels(truth); break;
    case RINGS: rings(truth); break;
    case SLANT: slant(truth, at); break;
    case HIDDEN: hidden(truth, at, what); break;
    case DOTS: scintillate(truth); break;
    case GREY: grey(truth); break;
    case LONGER: longer(truth, at); break;
    case STARE: stare(truth, at); break;
    }
}
