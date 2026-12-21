// dith: tone-adjust an 8-bit grey raw image, dither it to 1 bit, write a PGM (0/255).
// usage: dith in.gray W H out.pgm [options]
//   -m atk|fs|jjn|bayer|blue|riem|line|thr   method (default atk)
//   -up K        upscale output K x K (nearest) e.g. 2 for 2x2 dots
//   -bp B -wp W  levels: black and white points (0..255) before gamma
//   -g G         gamma on 0..1 (out = in^G; G>1 darkens mid-tones)
//   -lc A -lr R  local contrast: unsharp with box-blur radius R (3 passes), amount A
//   -sh A        fine sharpen (radius 1), amount A
//   -lin         dither in linear light (sRGB decode)
//   -bias X      add X (0..1 scale) before threshold
//   -lp P -la D  line screen period P px, angle D degrees
//   -bn file     blue noise rank file (128x128 u16)
//   -serp        serpentine scan for error diffusion
//   -tone file   also write the toned grey picture (8 bit raw) before the dither
//   -speck N -wspeck N   remove lone black (white) blobs of at most N dots that have no other black (white) dot within -sr R (default 6)
// If out ends in .pbm the result is a P4 bitmap (1 = black, most significant bit left): its body is the Kindle's .bit format.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>

static int W, H;
static float *img;

static void boxblur(float *src, float *dst, int r) {
    float *tmp = malloc(sizeof(float) * W * H);
    for (int y = 0; y < H; y++) { // horizontal
        double s = 0; int n = 0;
        for (int x = -r; x <= r; x++) { int xx = x < 0 ? 0 : (x >= W ? W - 1 : x); s += src[y * W + xx]; n++; }
        for (int x = 0; x < W; x++) {
            tmp[y * W + x] = s / n;
            int xo = x - r, xi = x + r + 1; xo = xo < 0 ? 0 : xo; xi = xi >= W ? W - 1 : xi;
            s += src[y * W + xi] - src[y * W + xo];
        }
    }
    for (int x = 0; x < W; x++) {
        double s = 0; int n = 0;
        for (int y = -r; y <= r; y++) { int yy = y < 0 ? 0 : (y >= H ? H - 1 : y); s += tmp[yy * W + x]; n++; }
        for (int y = 0; y < H; y++) {
            dst[y * W + x] = s / n;
            int yo = y - r, yi = y + r + 1; yo = yo < 0 ? 0 : yo; yi = yi >= H ? H - 1 : yi;
            s += tmp[yi * W + x] - tmp[yo * W + x];
        }
    }
    free(tmp);
}
static void blur3(float *src, float *dst, int r) { float *a = malloc(sizeof(float)*W*H); boxblur(src, dst, r); boxblur(dst, a, r); boxblur(a, dst, r); free(a); }

static float clamp01(float v) { return v < 0 ? 0 : v > 1 ? 1 : v; }

// Hilbert curve d -> (x,y) for n x n
static void d2xy(int n, int d, int *x, int *y) {
    int rx, ry, t = d; *x = *y = 0;
    for (int s = 1; s < n; s *= 2) {
        rx = 1 & (t / 2); ry = 1 & (t ^ rx);
        if (ry == 0) { if (rx == 1) { *x = s - 1 - *x; *y = s - 1 - *y; } int k = *x; *x = *y; *y = k; }
        *x += s * rx; *y += s * ry; t /= 4;
    }
}

// Removes lone blobs of value c (1 white, 0 black) of at most n dots with no other dot of value c within r of any of its dots.
static void despeck(unsigned char *o, int c, int n, int r) {
    int *id = calloc(W * H, sizeof(int)), *st = malloc(sizeof(int) * W * H), k = 0;
    int cap = 1024, *sz = malloc(sizeof(int) * cap), *beg = malloc(sizeof(int) * cap), *list = malloc(sizeof(int) * W * H), ln = 0;
    for (int s = 0; s < W * H; s++) if (o[s] == c && !id[s]) {
        if (++k >= cap) { cap *= 2; sz = realloc(sz, sizeof(int) * cap); beg = realloc(beg, sizeof(int) * cap); }
        int t = 0; st[t++] = s; id[s] = k; beg[k] = ln; sz[k] = 0;
        while (t) { int q = st[--t], x = q % W, y = q / W; list[ln++] = q; sz[k]++;
            for (int b = -1; b <= 1; b++) for (int a = -1; a <= 1; a++) { int X = x + a, Y = y + b; if (X < 0 || Y < 0 || X >= W || Y >= H) continue;
                int z = Y * W + X; if (o[z] == c && !id[z]) { id[z] = k; st[t++] = z; } } }
    }
    for (int i = 1; i <= k; i++) { if (sz[i] > n) continue; int lone = 1;
        for (int j = beg[i]; j < beg[i] + sz[i] && lone; j++) { int x = list[j] % W, y = list[j] / W;
            for (int b = -r; b <= r && lone; b++) for (int a = -r; a <= r; a++) { int X = x + a, Y = y + b; if (X < 0 || Y < 0 || X >= W || Y >= H) continue;
                int z = id[Y * W + X]; if (z && z != i) { lone = 0; break; } } }
        if (lone) for (int j = beg[i]; j < beg[i] + sz[i]; j++) o[list[j]] = !c; }
    free(id); free(st); free(sz); free(beg); free(list);
}

int main(int argc, char **argv) {
    if (argc < 5) { fprintf(stderr, "usage\n"); return 1; }
    W = atoi(argv[2]); H = atoi(argv[3]);
    const char *m = "atk", *bnf = NULL, *tf = NULL; int up = 1, lin = 0, serp = 0, spk = 0, wspk = 0, sr = 6;
    float alo = -1, ahi = -1, bp = 0, wp = 255, g = 1, lc = 0, lr = 20, sh = 0, bias = 0, lp = 4, la = 0;
    for (int i = 5; i < argc; i++) {
        if (!strcmp(argv[i], "-m")) m = argv[++i];
        else if (!strcmp(argv[i], "-up")) up = atoi(argv[++i]);
        else if (!strcmp(argv[i], "-bp")) bp = atof(argv[++i]);
        else if (!strcmp(argv[i], "-wp")) wp = atof(argv[++i]);
        else if (!strcmp(argv[i], "-g")) g = atof(argv[++i]);
        else if (!strcmp(argv[i], "-lc")) lc = atof(argv[++i]);
        else if (!strcmp(argv[i], "-lr")) lr = atof(argv[++i]);
        else if (!strcmp(argv[i], "-sh")) sh = atof(argv[++i]);
        else if (!strcmp(argv[i], "-speck")) spk = atoi(argv[++i]);
        else if (!strcmp(argv[i], "-wspeck")) wspk = atoi(argv[++i]);
        else if (!strcmp(argv[i], "-sr")) sr = atoi(argv[++i]);
        else if (!strcmp(argv[i], "-tone")) tf = argv[++i];
        else if (!strcmp(argv[i], "-lin")) lin = 1;
        else if (!strcmp(argv[i], "-serp")) serp = 1;
        else if (!strcmp(argv[i], "-bias")) bias = atof(argv[++i]);
        else if (!strcmp(argv[i], "-lp")) lp = atof(argv[++i]);
        else if (!strcmp(argv[i], "-la")) la = atof(argv[++i]);
        else if (!strcmp(argv[i], "-bn")) bnf = argv[++i];
        else if (!strcmp(argv[i], "-alo")) alo = atof(argv[++i]); // auto black point: percentile
        else if (!strcmp(argv[i], "-ahi")) ahi = atof(argv[++i]); // auto white point: percentile from top
    }
    int n = W * H; img = malloc(sizeof(float) * n);
    unsigned char *raw = malloc(n);
    FILE *f = fopen(argv[1], "rb"); if (!f || fread(raw, 1, n, f) != (size_t)n) { fprintf(stderr, "short read\n"); return 1; } fclose(f);
    if (alo >= 0 || ahi >= 0) {
        long hist[256] = {0}; for (int i = 0; i < n; i++) hist[raw[i]]++;
        long acc = 0; if (alo >= 0) for (int v = 0; v < 256; v++) { acc += hist[v]; if (acc >= n * alo / 100) { bp = v; break; } }
        acc = 0; if (ahi >= 0) for (int v = 255; v >= 0; v--) { acc += hist[v]; if (acc >= n * ahi / 100) { wp = v; break; } }
        fprintf(stderr, "auto levels: bp %g wp %g\n", bp, wp);
    }
    for (int i = 0; i < n; i++) img[i] = clamp01((raw[i] - bp) / (wp - bp));
    if (lc != 0) { float *b = malloc(sizeof(float) * n); blur3(img, b, (int)lr); for (int i = 0; i < n; i++) img[i] = clamp01(img[i] + lc * (img[i] - b[i])); free(b); }
    if (sh != 0) { float *b = malloc(sizeof(float) * n); blur3(img, b, 1); for (int i = 0; i < n; i++) img[i] = clamp01(img[i] + sh * (img[i] - b[i])); free(b); }
    for (int i = 0; i < n; i++) {
        float v = powf(img[i], g);
        if (lin) v = v <= 0.04045f ? v / 12.92f : powf((v + 0.055f) / 1.055f, 2.4f);
        img[i] = v + bias;
    }
    if (tf) { FILE *t = fopen(tf, "wb"); for (int i = 0; i < n; i++) fputc((int)(clamp01(img[i]) * 255 + 0.5f), t); fclose(t); }
    unsigned char *out = calloc(n, 1); // 1 = white
    if (!strcmp(m, "thr")) { for (int i = 0; i < n; i++) out[i] = img[i] >= 0.5f; }
    else if (!strcmp(m, "bayer")) {
        int M[8][8]; M[0][0] = 0; int sz = 1;
        while (sz < 8) { for (int y = 0; y < sz; y++) for (int x = 0; x < sz; x++) { int v = 4 * M[y][x]; M[y][x] = v; M[y][x + sz] = v + 2; M[y + sz][x] = v + 3; M[y + sz][x + sz] = v + 1; } sz *= 2; }
        for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) out[y * W + x] = img[y * W + x] > (M[y & 7][x & 7] + 0.5f) / 64.f;
    } else if (!strcmp(m, "blue")) {
        unsigned short bn[128 * 128]; FILE *b = fopen(bnf, "rb"); fread(bn, 2, 128 * 128, b); fclose(b);
        for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) out[y * W + x] = img[y * W + x] > (bn[(y & 127) * 128 + (x & 127)] + 0.5f) / 16384.f;
    } else if (!strcmp(m, "line")) {
        float a = la * M_PI / 180, ca = cosf(a), sa = sinf(a);
        for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) {
            float p = (x * sa + y * ca) / lp; p -= floorf(p);
            float t = fabsf(p - 0.5f) * 2; // 0 at line centre, 1 at gap centre
            out[y * W + x] = img[y * W + x] > 1 - t; // darker -> thicker lines
        }
    } else if (!strcmp(m, "riem")) {
        int N = 1; while (N < W || N < H) N *= 2;
        enum { Q = 32 }; float wts[Q], hist[Q] = {0}; float r = 1.f / 8;
        for (int i = 0; i < Q; i++) wts[i] = powf(r, (float)i / (Q - 1)); // wts[0]=1 most recent
        int hp = 0;
        for (int d = 0; d < N * N; d++) {
            int x, y; d2xy(N, d, &x, &y); if (x >= W || y >= H) continue;
            float acc = 0; for (int i = 0; i < Q; i++) acc += hist[(hp - 1 - i + 2 * Q) % Q] * wts[i];
            float v = img[y * W + x] + acc; int o = v >= 0.5f; out[y * W + x] = o;
            hist[hp] = img[y * W + x] - o; hp = (hp + 1) % Q; // Riemersma: store pixel - output
        }
    } else { // error diffusion
        int fs = !strcmp(m, "fs"), jj = !strcmp(m, "jjn");
        for (int y = 0; y < H; y++) {
            int rev = serp && (y & 1);
            for (int k = 0; k < W; k++) {
                int x = rev ? W - 1 - k : k, d = rev ? -1 : 1;
                float v = img[y * W + x]; int o = v >= 0.5f; out[y * W + x] = o; float e = v - o;
#define ADD(dx, dy, w) do { int xx = x + (dx) * d, yy = y + (dy); if (xx >= 0 && xx < W && yy < H) img[yy * W + xx] += e * (w); } while (0)
                if (fs) { ADD(1,0,7/16.f); ADD(-1,1,3/16.f); ADD(0,1,5/16.f); ADD(1,1,1/16.f); }
                else if (jj) { ADD(1,0,7/48.f); ADD(2,0,5/48.f); ADD(-2,1,3/48.f); ADD(-1,1,5/48.f); ADD(0,1,7/48.f); ADD(1,1,5/48.f); ADD(2,1,3/48.f);
                    ADD(-2,2,1/48.f); ADD(-1,2,3/48.f); ADD(0,2,5/48.f); ADD(1,2,3/48.f); ADD(2,2,1/48.f); }
                else { ADD(1,0,1/8.f); ADD(2,0,1/8.f); ADD(-1,1,1/8.f); ADD(0,1,1/8.f); ADD(1,1,1/8.f); ADD(0,2,1/8.f); }
            }
        }
    }
    if (spk) despeck(out, 0, spk, sr);
    if (wspk) despeck(out, 1, wspk, sr);
    if (strstr(argv[4], ".pbm")) {
        int rb = (W * up + 7) / 8; unsigned char *r = malloc(rb); FILE *o = fopen(argv[4], "wb"); fprintf(o, "P4\n%d %d\n", W * up, H * up);
        for (int y = 0; y < H; y++) { memset(r, 0, rb); for (int x = 0; x < W * up; x++) if (!out[y * W + x / up]) r[x >> 3] |= 128 >> (x & 7); for (int k = 0; k < up; k++) fwrite(r, 1, rb, o); }
        fclose(o); return 0;
    }
    FILE *o = fopen(argv[4], "wb"); fprintf(o, "P5\n%d %d\n255\n", W * up, H * up);
    unsigned char *row = malloc(W * up);
    for (int y = 0; y < H; y++) { for (int x = 0; x < W * up; x++) row[x] = out[y * W + x / up] ? 255 : 0; for (int k = 0; k < up; k++) fwrite(row, 1, W * up, o); }
    fclose(o); return 0;
}
