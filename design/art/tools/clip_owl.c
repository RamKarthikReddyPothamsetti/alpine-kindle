// clip_owl REST.bit BN OUTDIR TONE.gray : a moth flutters in over the moon, the owl's eyes and head follow it, it comes too close, the owl shuts its
// eyes and swallows, looks straight ahead, blinks once and rests. Only the head's box and the moth's box change. The head has four tilts; each
// one is dithered once, in its own patch, so its dots stand still while the tilt does not change. 32 frames.
#include "clip.h"
#define N 32
static u8 rest[W * H], f[W * H], tone[W * H];
static const float PX = 530, PY = 176;                       // the neck: the head turns about it
static const float HX = 529.5f, HY = 117, HA = 108, HB = 72;   // the head's outline
typedef struct { float x, y, a, b, s; } Eye;                  // centre, half axes, slant
static const Eye EYE[2] = { { 499, 126.3f, 14.8f, 11.8f, 0.10f }, { 558, 125.2f, 15.6f, 10.8f, -0.16f } };
static const float PU[2][2] = { { 497.4f, 126.8f }, { 556.4f, 126 } };
static float T(float x, float y) { x = clampf(x, 0, W - 2); y = clampf(y, 0, H - 2); int i = x, j = y; float a = x - i, b = y - j; u8 *p = tone + j * W + i;
    return ((p[0] * (1 - a) + p[1] * a) * (1 - b) + (p[W] * (1 - a) + p[W + 1] * a) * b) / 255.f; }
static int inhead(float x, float y) { float u = (x - HX) / HA, v = (y - HY) / HB; return powf(fabsf(u), 2.6f) + powf(fabsf(v), 2.6f) < 1; }
static void dot(int x, int y, int v) { if (x >= 0 && y >= 0 && x < W && y < H) f[y * W + x] = v; }
static void head(float deg) { // tilts the head: samples the toned picture, Atkinson inside the patch
    if (deg == 0) return;
    enum { X0 = 384, Y0 = 24, PW = 288, PH = 168 }; static float g[PH + 4][PW + 8]; static u8 m[PH][PW]; float c = cosf(deg * M_PI / 180), s = sinf(deg * M_PI / 180);
    for (int j = 0; j < PH; j++) for (int i = 0; i < PW; i++) { float x = X0 + i, y = Y0 + j, dx = x - PX, dy = y - PY, sx = PX + dx * c + dy * s, sy = PY - dx * s + dy * c;
        int now = inhead(sx, sy), was = inhead(x, y); m[j][i] = now || (was && y < 168); g[j][i + 4] = now ? T(sx, sy) : was ? 1 : T(x, y); }
    for (int j = 0; j < PH; j++) for (int i = 0; i < PW; i++) { float v = g[j][i + 4]; int o = v >= 0.5f; float e = (v - o) / 8; if (m[j][i]) dot(X0 + i, Y0 + j, !o);
        float *r = g[j] + i + 4; r[1] += e; r[2] += e; if (j + 1 < PH) { float *q = g[j + 1] + i + 4; q[-1] += e; q[0] += e; q[1] += e; } if (j + 2 < PH) g[j + 2][i + 4] += e; } }
static void eyes(float deg, float mx, float my, int look, float lid, float pr) { // lid: 0 open .. 1 shut; pr: pupil radius
    float c = cosf(deg * M_PI / 180), s = sinf(deg * M_PI / 180);
    for (int e = 0; e < 2; e++) { const Eye *E = &EYE[e]; float dx = E->x - PX, dy = E->y - PY, ex = PX + dx * c - dy * s, ey = PY + dx * s + dy * c, sl = E->s + deg * M_PI / 180, cs = cosf(sl), ss = sinf(sl);
        dx = PU[e][0] - PX; dy = PU[e][1] - PY; float px = PX + dx * c - dy * s, py = PY + dx * s + dy * c;
        if (look) { float a = mx - ex, b = my - ey, d = hypotf(a, b) + 1e-3f, k = clampf(d / 60, 0, 1); px = ex + a / d * k * 6.5f; py = ey + b / d * k * 4.2f; }
        for (int y = ey - 20; y <= ey + 20; y++) for (int x = ex - 22; x <= ex + 22; x++) { float u = (x - ex) * cs + (y - ey) * ss, v = -(x - ex) * ss + (y - ey) * cs, q = hypotf(u / E->a, v / E->b);
            if (q > 1.12f) continue;
            if (lid <= 0 || lid < 1) { if (q < 0.90f) dot(x, y, hypotf(x - px, y - py) < pr); }
            if (lid > 0) { // the lid comes down: feathers above, a heavy curved edge
                float edge = -E->b + lid * 2 * E->b * 0.86f - 0.28f * u * u / E->a * lid; if (q < 1.02f && v < edge - 2.2f) dot(x, y, v < -E->b * 0.62f ? bn(x, y) < 0.45f : bn(x, y) < 0.10f);
                else if (q < 1.10f && v < edge + 1.6f) dot(x, y, 1); else if (lid >= 1) dot(x, y, bn(x, y) < 0.2f && q < 1.0f); } } } }
// the moth from above: heading a (radians), w: wing spread 0.25..1, z: size
static int inpoly(const float p[][2], int n, float x, float y) { int in = 0; for (int i = 0, j = n - 1; i < n; j = i++) if ((p[i][1] > y) != (p[j][1] > y) && x < (p[j][0] - p[i][0]) * (y - p[i][1]) / (p[j][1] - p[i][1]) + p[i][0]) in = !in; return in; }
static int moth_at(float u, float v, float w) { // u forward, v sideways; returns 1 black, 2 white, 0 nothing
    static const float FW[][2] = { {7,2}, {11,14}, {15,30}, {15,41}, {10,44}, {4,40}, {-2,37}, {-6,30}, {-7,20}, {-5,8}, {-4,2} };
    static const float BW[][2] = { {-3,2}, {-5,14}, {-9,25}, {-16,29}, {-22,26}, {-26,19}, {-27,11}, {-22,5}, {-12,2} };
    float V = fabsf(v), wv = V / w;
    if (hypotf((u + 5) / 17, V / 4.6f) < 1) return fabsf(fmodf(u + 40, 6) - 3) < 1 && u < -6 && V > 1.5f ? 2 : 1;             // a ringed body
    if (u > 10 && u < 25 && fabsf(V - powf((u - 10) / 15, 1.6f) * 11 * (0.5f + w / 2)) < 1.3f) return 1;                      // antennae
    if (inpoly(FW, 11, u, wv)) { float r = hypotf(u - 4, wv - 25); if (r > 2.2f && r < 5.4f) return 2;                         // fore wing with an eye spot
        if (fabsf(wv - 36 - 1.5f * sinf(u * 0.9f)) < 1.2f) return 2; if (fabsf(wv - 13 - 1.2f * sinf(u * 0.8f)) < 0.9f) return 2; return 1; }
    if (inpoly(BW, 9, u, wv)) { float r = hypotf(u + 6, wv - 4); if (fabsf(r - 17) < 1.2f) return 2; return 1; }             // hind wing with a pale band
    return 0; }
static void moth(float x, float y, float a, float w, float z) { float c = cosf(a), s = sinf(a); int R = 54 * z;
    for (int pass = 0; pass < 2; pass++) for (int j = -R; j <= R; j++) for (int i = -R; i <= R; i++) { float u = (i * c + j * s) / z, v = (-i * s + j * c) / z; int q = moth_at(u, v, w);
        if (pass) { if (q) dot(x + i, y + j, q == 1); } else if (q) for (int m = -2; m <= 2; m++) for (int n = -2; n <= 2; n++) dot(x + i + m, y + j + n, 0); } } // a white rim keeps it readable on the dark ring
int main(int c, char **v) {
    load_bit(v[1], rest); load_bn(v[2]); FILE *t = fopen(v[4], "rb"); if (!t || fread(tone, 1, W * H, t) != W * H) return 1; fclose(t);
    static const float P[][2] = { {1104,566}, {1046,520}, {990,548}, {938,484}, {884,506}, {838,438}, {780,470}, {736,540}, {756,618}, {818,622}, {846,556}, {812,478}, {766,410}, {786,330}, {738,262}, {676,222}, {622,206}, {560,186} };
    static const float WING[4] = { 1, 0.62f, 0.3f, 0.72f };
    static const int TILT[N] = { 0,0,0,6,6,6,6,12,12,12,12,6,6,6,0,0,-6,-6,-6 };
    for (int k = 0; k < N; k++) {
        memcpy(f, rest, sizeof f); int np = sizeof P / sizeof *P; float deg = TILT[k];
        if (k > 0 && k <= np) { int i = k - 1; float x = P[i][0], y = P[i][1], nx = i + 1 < np ? P[i + 1][0] : 530, ny = i + 1 < np ? P[i + 1][1] : 170, bx = i ? P[i - 1][0] : x + 50, by = i ? P[i - 1][1] : y + 40;
            float a = atan2f(ny - by, nx - bx); head(deg); eyes(deg, x, y, k > 1, 0, k >= 14 ? 8.2f : 6.6f); moth(x, y, a, WING[k & 3], k >= 16 ? 0.9f : 1.15f); }
        else if (k == np + 1 || k == np + 2) { head(deg = -6); if (k == np + 1) moth(556, 178, M_PI, 0.62f, 0.62f); eyes(deg, 0, 0, 0, 1, 6.6f); }   // snap
        else if (k == np + 3) eyes(0, 0, 0, 0, 1, 6.6f);                                                                                      // gulp
        else if (k == np + 4 || k == np + 5) eyes(0, 0, 0, 0, 0, 8.6f);                                                                        // wide eyed, innocent
        else if (k == np + 8) eyes(0, 0, 0, 0, 0.55f, 6.6f);
        else if (k == np + 9) eyes(0, 0, 0, 0, 1, 6.6f);
        else if (k == np + 10) eyes(0, 0, 0, 0, 0.55f, 6.6f);
        if (k == N - 1) memcpy(f, rest, sizeof f);
        save_frame(v[3], k, f); }
    return 0; }
