// clip_wave REST.bit BN OUTDIR : the print develops from white paper the way the wave moves: from the right trough, under the boats, up the
// back of the big wave, over its top and down into the claws; then the sky darkens and Fuji appears; last, spray flies off the claws.
// Every dot of the picture turns black once and stays. 28 frames.
#include "clip.h"
#define N 28
static const float SKY[][2] = { {372,380}, {378,415}, {398,452}, {418,488}, {444,514}, {472,530}, {505,560}, {538,582}, {600,596}, {690,602}, {760,598}, {800,586}, {850,548}, {880,512}, {915,478}, {940,440}, {952,410}, {952,380} };
static int inpoly(const float p[][2], int n, float x, float y) { int in = 0; for (int i = 0, j = n - 1; i < n; j = i++) if ((p[i][1] > y) != (p[j][1] > y) && x < (p[j][0] - p[i][0]) * (y - p[i][1]) / (p[j][1] - p[i][1]) + p[i][0]) in = !in; return in; }
int main(int c, char **v) {
    static u8 rest[W * H], f[W * H]; static float T[W * H]; load_bit(v[1], rest); load_bn(v[2]);
    const float CX = 640, CY = 345; // the middle of the barrel
    for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) {
        float dx = x - CX, dy = y - CY, a = atan2f(dy, dx), r = hypotf(dx, dy * 1.15f);   // a: 0 right, pi/2 down, pi left, -pi/2 up
        if (a < -0.35f) a += 2 * M_PI;                                                  // runs on from left (pi) over the top (3 pi / 2)
        float p = (a + 0.35f) / (2 * M_PI) * 1.12f;                                     // 0 at the right, about 0.95 in the claws
        p += 0.05f * sinf(r / 70 + a * 3);                                              // an uneven, tongue-like front
        if (x > 390 && y < 340) p = fmaxf(p, 0.63f + 0.38f * (x - 390) / 225);          // the claws come last, from the crest to their tips
        int sky = y > 380 && inpoly(SKY, sizeof SKY / sizeof *SKY, x, y);               // the grey sky with Fuji, between the waves
        float t;
        if (sky) t = 0.70f + 0.24f * (1 - (float)(y - 405) / 200) * 0.6f + 0.16f * bn(x, y);  // grows up from the horizon
        else t = clampf(p, 0, 1) * 0.66f + 0.12f * bn(x, y);
        T[y * W + x] = t; }
    for (int k = 0; k < N; k++) {
        float now = (k + 0.0f) / (N - 5); if (k == 0) now = -1;
        for (int i = 0; i < W * H; i++) f[i] = rest[i] && T[i] <= now;
        if (now >= 1) memcpy(f, rest, sizeof f);
        // spray: thrown off the claws from frame 15, gone three frames before the end
        for (int s = 0; s < 64; s++) { int b = 15 + (int)(h2(s, 1) * 5), life = 4 + (int)(h2(s, 2) * 3), q = k - b; if (q < 0 || q >= life || k >= N - 2) continue;
            float x0 = 500 + h2(s, 3) * 110, y0 = 205 + (x0 - 500) * 0.45f + h2(s, 4) * 90, vx = 16 + h2(s, 5) * 24, vy = -20 + h2(s, 6) * 18, t = q + 0.4f;
            float x = x0 + vx * t, y = y0 + vy * t + 4.2f * t * t; int R = h2(s, 7) < 0.35f ? 3 : 2;
            if (q == life - 1) R = 1;
            for (int j = -R; j <= R; j++) for (int i = -R; i <= R; i++) if (i * i + j * j <= R * R + 1) { int X = x + i, Y = y + j; if (X >= 0 && X < W && Y >= 0 && Y < H) f[Y * W + X] = 1; } }
        if (k == N - 1) memcpy(f, rest, sizeof f);
        save_frame(v[3], k, f); }
    return 0; }
