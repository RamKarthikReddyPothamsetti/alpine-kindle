/* film: grey pictures (one byte a dot, stdin) become black-and-white ones for the Kindle (stdout), cut into fields.
 *   film W H FIELDS RATE*100 X Y DOT [bayer|blue] [LIGHT*100: 100, more is lighter] [HOLD: 8] [PAPER: 0] [DARK: 0]
 * Field f of picture f: only every FIELDS-th dot, so that the display can work on several pictures at once. */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "ground.h"
enum { N = 64, MOVES = 11 }; /* MOVES: so many of 255 steps are a movement, not grain */
static int blue[N * N];
static void make_blue(void) { /* void and cluster (Ulichney 1993) */
    static double e[N * N], g[N * N]; static unsigned char on[N * N], first[N * N]; static double e0[N * N];
    for (int y = 0; y < N; y++) for (int x = 0; x < N; x++) { int dx = x < N / 2 ? x : N - x, dy = y < N / 2 ? y : N - y; g[y * N + x] = exp(-(dx * dx + dy * dy) / (2 * 1.5 * 1.5)); }
#define ADD(E, p, s) do { int py = (p) / N, px = (p) % N; for (int y = 0; y < N; y++) for (int x = 0; x < N; x++) E[y * N + x] += (s) * g[((y - py + N) % N) * N + (x - px + N) % N]; } while (0)
    srand(1); int ones = N * N / 10;
    for (int k = 0; k < ones;) { int p = rand() % (N * N); if (!on[p]) { on[p] = 1, k++; ADD(e, p, 1); } }
    for (;;) { int c = -1, v = -1; for (int p = 0; p < N * N; p++) if (on[p] && (c < 0 || e[p] > e[c])) c = p; on[c] = 0; ADD(e, c, -1);
        for (int p = 0; p < N * N; p++) if (!on[p] && (v < 0 || e[p] < e[v])) v = p; on[v] = 1; ADD(e, v, 1); if (v == c) break; }
    memcpy(first, on, sizeof on), memcpy(e0, e, sizeof e);
    for (int r = ones - 1; r >= 0; r--) { int c = -1; for (int p = 0; p < N * N; p++) if (on[p] && (c < 0 || e[p] > e[c])) c = p; on[c] = 0; ADD(e, c, -1); blue[c] = r; }
    memcpy(on, first, sizeof on), memcpy(e, e0, sizeof e);
    for (int r = ones; r < N * N; r++) { int v = -1; for (int p = 0; p < N * N; p++) if (!on[p] && (v < 0 || e[p] < e[v])) v = p; on[v] = 1; ADD(e, v, 1); blue[v] = r; }
}
static int bayer(int x, int y) { int v = 0; for (int b = 0; b < 3; b++) v = v * 4 + (((x >> b & 1) ^ (y >> b & 1)) * 2 + (y >> b & 1)); return v; }
/* box blur with radius r, the same cost for every radius */
static int blur(const float *in, float *out, int w, int h, int r) {
    static float *t, *col; static int size; if (size != w * h) free(t), free(col), t = malloc(sizeof *t * w * h), col = malloc(sizeof *col * w), size = w * h;
    if (!t || !col) { free(t), free(col), t = col = NULL, size = 0; return -1; }
    for (int y = 0; y < h; y++) {
        const float *a = in + y * w; float *b = t + y * w, s = 0; int n = 0;
        for (int x = 0; x < r && x < w; x++) s += a[x], n++;
        for (int x = 0; x < w; x++) { if (x + r < w) s += a[x + r], n++; if (x - r - 1 >= 0) s -= a[x - r - 1], n--; b[x] = s / n; }
    }
    memset(col, 0, sizeof *col * w); int n = 0;
    for (int y = 0; y < r && y < h; y++) { n++; for (int x = 0; x < w; x++) col[x] += t[y * w + x]; }
    for (int y = 0; y < h; y++) {
        if (y + r < h) { n++; for (int x = 0; x < w; x++) col[x] += t[(y + r) * w + x]; }
        if (y - r - 1 >= 0) { n--; for (int x = 0; x < w; x++) col[x] -= t[(y - r - 1) * w + x]; }
        for (int x = 0; x < w; x++) out[y * w + x] = col[x] / n;
    }
    return 0;
}

int main(int c, char **v) {
    if (c < 8) return 2;
    int paper = c > 11 ? atoi(v[11]) : 0, night = c > 12 && atoi(v[12]), light_now = 0, other_way = 0, told_dark = -1; /* night: the page around it is dark: that drawing is white ink on black. paper: 1 = what is drawn on black becomes black ink on white (ground.h), 2 = every dark scene does */ ground_t G = {0};
    int w = atoi(v[1]), h = atoi(v[2]), K = atoi(v[3]), rate = atoi(v[4]), x0 = atoi(v[5]), y0 = atoi(v[6]), dot = atoi(v[7]), bay = c > 8 && !strcmp(v[8], "bayer");
    double light = c > 9 ? atoi(v[9]) / 100.0 : 1; long long hold = c > 10 ? atoi(v[10]) : 8;
    static const int FX[4] = {0, 1, 1, 0}, FY[4] = {0, 1, 0, 1};
    int wide, step = K == 1 ? 1 : 2; unsigned char out[512];
    if (w < 16 || h < 2 || w % 16 || (K != 1 && K != 2 && K != 4) || w / step / 8 > (int)sizeof out || rate <= 0 || (long long)w * h > 4 * 1024 * 1024) return 2;
    int size = w * h; wide = (w < h ? w : h) / 10;
    unsigned char *in = malloc(size), *was = calloc(size, 1), *T = malloc(size);
    float *calm = malloc(sizeof *calm * size), *tone = malloc(sizeof *tone * size), *near = malloc(sizeof *near * size), *far = malloc(sizeof *far * size), curve[257];
    float *last = malloc(sizeof *last * size), *from = malloc(sizeof *from * size);
    double lo = 0, hi = 255, bend = 1, mean = 0; int old[64] = {0}, fade = 0, fades = rate * 28 / 10000 < 2 ? 2 : rate * 28 / 10000; /* .28 s */
    if (!in || !was || !T || !calm || !tone || !near || !far || !last || !from) return 1;
    if (!bay) make_blue();
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) T[y * w + x] = bay ? (bayer(x & 7, y & 7) * 4 + 2) : (blue[(y % N) * N + x % N] * 255 + 127) / (N * N);
    uint16_t head[8] = {(uint16_t)x0, (uint16_t)y0, (uint16_t)w, (uint16_t)h, (uint16_t)dot, (uint16_t)K, (uint16_t)rate, 0};
    fwrite("VID1", 1, 4, stdout), fwrite(head, 2, 8, stdout);
    for (int f = 0; fread(in, 1, size, stdin) == (size_t)size; f++) {
        int n[256] = {0}, now[64] = {0}, a = 0, b = 255, s = 0, other = 0;
        for (int i = 0; i < size; i++) n[in[i]]++;
        int ground = -1, moved = 0;
        if (paper) {
            int before = light_now; ground = ground_light(&G, in, w, h, w);
            if (ground >= 0) light_now = 1, other_way = 0;
            else if (paper != 2) light_now = 0;
            else {
                int half = 0, mid = 0; while (mid < 255 && (half += n[mid]) < size / 2) mid++;
                other_way = (mid < 100) == light_now ? 0 : other_way + 1;
                for (int i = 0; i < 256; i++) now[(light_now ? 255 - i : i) / 4] += n[i];
                for (int i = 0; i < 64; i++) other += abs(now[i] - old[i]);
                if (other_way && (!f || other > size * 7 / 10 || other_way * 100 > rate)) light_now = mid < 100, other_way = 0; /* at a cut at once, else after a second */
                if (light_now) for (int i = 0; i < size; i++) in[i] = 255 - in[i];
                other = 0, memset(now, 0, sizeof now);
            }
            moved = before != light_now;
            int dark = ground >= 0 ? 255 - ground : -1; /* the page shows it the same way when it stands (picture.py) */
            if (!f || dark != told_dark) fprintf(stderr, "light %d\n", dark), told_dark = dark;
            if (light_now) { memset(n, 0, sizeof n); for (int i = 0; i < size; i++) n[in[i]]++; }
        }
        for (int i = 0; i < 256; i++) now[i / 4] += n[i];
        for (int i = 0; i < 64; i++) other += abs(now[i] - old[i]), old[i] = now[i];
        int cut = !f || moved || other > size * 7 / 10; /* other: 0 to 2 x size */
        /* Grain: where a small neighbourhood changes together, something moves and the dot follows at once; single dots that dance follow slowly. */
        if (cut) for (int i = 0; i < size; i++) calm[i] = in[i];
        else {
            for (int i = 0; i < size; i++) far[i] = in[i] - calm[i];
            if (blur(far, near, w, h, wide > 50 ? 2 : 1)) return 1;
            for (int i = 0; i < size; i++) { float m = near[i] * near[i] / (MOVES * MOVES); calm[i] += far[i] * (m > .94f ? 1 : .06f + m); }
        }
        /* Brightness: the film's range over all of ours, then bent so that the mean is light enough for paper; a dark scene stays darker than a light one. */
        for (s = 0; a < 255 && (s += n[a]) < size / 100; a++);
        for (s = 0; b > 0 && (s += n[b]) < size / 200; b--);
        if (b - a < 90) { if (b < 90) b = a + 90; else a = b - 90; } /* a pale or black scene must not become a noisy one */
        double m0 = 0, want, g1 = .5, g2 = 1.8;
        for (int i = 0; i < 256; i++) { double u = (i - a) / (double)(b - a); m0 += n[i] * (u < 0 ? 0 : u > 1 ? 1 : u) / size; }
        want = light * (.17 + .6 * m0); if (m0 < .03) want = m0;
        for (int z = 0; z < 12; z++) {
            double g = (g1 + g2) / 2, sum = 0;
            for (int i = 0; i < 256; i++) if (n[i]) { double u = (i - a) / (double)(b - a); sum += n[i] * (u <= 0 ? 0 : u >= 1 ? 1 : pow(u, g)); }
            if (sum / size > want) g1 = g; else g2 = g;
        }
        if (ground >= 0) a = ground - 115 - G.white, a = a < 0 ? 0 : a, b = ground - 5, g1 = g2 = 1.3 - .007 * G.white; /* the ground is paper, pure white; coloured ink gets dark enough to read */
        double k = cut ? 1 : .06; /* a cut: at once; else slowly, so that the picture does not pump */
        lo += (a - lo) * k, hi += (b - hi) * k, bend += ((g1 + g2) / 2 - bend) * k;
        for (int i = 0; i <= 256; i++) { double u = (i - lo) / (hi - lo); curve[i] = (float)(255 * pow(u < 0 ? 0 : u > 1 ? 1 : u, bend)); }
        for (int i = 0; i < size; i++) { int j = (int)calm[i]; tone[i] = curve[j] + (curve[j + 1] - curve[j]) * (calm[i] - j); }
        if (night && ground >= 0) for (int i = 0; i < size; i++) tone[i] = 255 - tone[i];
        /* From a light scene to a dark one or back: a quick fade, no hard switch (his, 21 Dec 2026). */
        double now_mean = 0; for (int i = 0; i < size; i++) now_mean += tone[i] / size;
        if (paper && f && cut && fabs(now_mean - mean) > 80) memcpy(from, last, sizeof *from * size), fade = fades;
        if (fade) { float u = (float)fade-- / (fades + 1); for (int i = 0; i < size; i++) tone[i] += (from[i] - tone[i]) * u; }
        mean = now_mean, memcpy(last, tone, sizeof *last * size);
        /* Edges and faces: what differs from its surroundings is made to differ more. */
        if (blur(tone, near, w, h, 1) || blur(tone, far, w, h, wide)) return 1;
        for (int i = 0; i < size; i++) tone[i] += 1.8f * (tone[i] - near[i]) + .9f * (tone[i] - far[i]);
        for (int k2 = f ? f % K : 0; k2 < (f ? f % K + 1 : K); k2++) if (!f || f >= K) /* the first picture fills all fields, so that a still is whole at once */
        for (int y = 0; y < h; y++) {
            if (K == 4 && (y & 1) != FY[k2]) continue;
            int off = K == 1 ? 0 : K == 2 ? (y + k2) & 1 : FX[k2]; memset(out, 0, sizeof out);
            for (int i = 0; i < w / step; i++) {
                int p = y * w + i * step + off; float t = tone[p];
                int black = t < 10 ? 1 : t > 244 ? 0 : t + (was[p] ? -hold : hold) <= T[p]; /* a dot turns only when it is clear; no lone dots in black and in white */
                was[p] = (unsigned char)black; if (black) out[i >> 3] |= 0x80 >> (i & 7);
            }
            if (fwrite(out, 1, w / step / 8, stdout) != (size_t)(w / step / 8)) return 0;
        }
        if (fflush(stdout)) return 0;
    }
    return 0;
}
