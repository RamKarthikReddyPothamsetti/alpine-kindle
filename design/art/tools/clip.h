// Shared by the clip programs: 1072 x 756 pictures of one byte a dot (1 = black), .bit files, blue-noise ranks, small random numbers.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#define W 1072
#define H 756
#define RB 134
typedef unsigned char u8;
static unsigned short bnr[128 * 128];
static float bn(int x, int y) { return (bnr[(y & 127) * 128 + (x & 127)] + 0.5f) / 16384.f; } // 0..1
static void load_bn(const char *f) { FILE *b = fopen(f, "rb"); if (!b || fread(bnr, 2, 16384, b) != 16384) { fprintf(stderr, "no %s\n", f); exit(1); } fclose(b); }
static void load_bit(const char *f, u8 *p) { static u8 r[RB]; FILE *b = fopen(f, "rb"); if (!b) { fprintf(stderr, "no %s\n", f); exit(1); }
    for (int y = 0; y < H; y++) { if (fread(r, 1, RB, b) != RB) exit(1); for (int x = 0; x < W; x++) p[y * W + x] = r[x >> 3] >> (7 - (x & 7)) & 1; } fclose(b); }
static void save_bit(const char *f, const u8 *p) { u8 r[RB]; FILE *b = fopen(f, "wb"); if (!b) { fprintf(stderr, "cannot write %s\n", f); exit(1); }
    for (int y = 0; y < H; y++) { memset(r, 0, RB); for (int x = 0; x < W; x++) if (p[y * W + x]) r[x >> 3] |= 128 >> (x & 7); fwrite(r, 1, RB, b); } fclose(b); }
static void save_frame(const char *dir, int k, const u8 *p) { char n[1024]; snprintf(n, sizeof n, "%s/%03d.bit", dir, k); save_bit(n, p); }
static float h2(int a, int b) { unsigned n = a * 374761393u + b * 668265263u; n = (n ^ (n >> 13)) * 1274126177u; return ((n ^ (n >> 16)) & 65535) / 65535.f; }
static float clampf(float v, float a, float b) { return v < a ? a : v > b ? b : v; }
static float smooth(float a, float b, float v) { v = clampf((v - a) / (b - a), 0, 1); return v * v * (3 - 2 * v); }
