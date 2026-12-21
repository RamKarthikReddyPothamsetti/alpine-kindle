// Void-and-cluster blue noise (Ulichney 1993), toroidal Gaussian, sigma 1.5.
// Writes N*N 16-bit little-endian ranks (0..N*N-1) to the output file.
// cc -O2 -o bluenoise bluenoise.c -lm ; ./bluenoise 128 out.bin
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <string.h>

static int N; static double *lut; static double *E; static unsigned char *B;

static void splat(int idx, double s) { // add s * gaussian centred at idx to energy
    int cx = idx % N, cy = idx / N;
    for (int y = 0; y < N; y++) {
        int dy = (y - cy + N) % N; double *row = E + y * N; const double *l = lut + dy * N;
        for (int x = 0; x < N; x++) row[x] += s * l[(x - cx + N) % N];
    }
}
static int tightest(void){ double m=-1e30; int k=-1; for(int i=0;i<N*N;i++) if(B[i]&&E[i]>m){m=E[i];k=i;} return k; }
static int largest_void(void){ double m=1e30; int k=-1; for(int i=0;i<N*N;i++) if(!B[i]&&E[i]<m){m=E[i];k=i;} return k; }

int main(int argc, char **argv) {
    N = argc > 1 ? atoi(argv[1]) : 64; int n = N * N; double sg = 1.5;
    lut = malloc(sizeof(double) * n); E = calloc(n, sizeof(double)); B = calloc(n, 1);
    for (int y = 0; y < N; y++) for (int x = 0; x < N; x++) {
        int dx = x < N / 2 ? x : N - x, dy = y < N / 2 ? y : N - y;
        lut[y * N + x] = exp(-(dx * dx + dy * dy) / (2 * sg * sg));
    }
    srand(12345); int ones = n / 10;
    for (int k = 0; k < ones;) { int i = rand() % n; if (!B[i]) { B[i] = 1; splat(i, 1); k++; } }
    for (;;) { // phase 0: make initial pattern even
        int c = tightest(); B[c] = 0; splat(c, -1);
        int v = largest_void(); if (v == c) { B[c] = 1; splat(c, 1); break; }
        B[v] = 1; splat(v, 1);
    }
    int *rank = malloc(sizeof(int) * n); unsigned char *B0 = malloc(n); memcpy(B0, B, n);
    double *E0 = malloc(sizeof(double) * n); memcpy(E0, E, sizeof(double) * n);
    for (int r = ones - 1; r >= 0; r--) { int c = tightest(); B[c] = 0; splat(c, -1); rank[c] = r; }
    memcpy(B, B0, n); memcpy(E, E0, sizeof(double) * n);
    for (int r = ones; r < n; r++) { int v = largest_void(); B[v] = 1; splat(v, 1); rank[v] = r; }
    FILE *f = fopen(argv[2], "wb");
    for (int i = 0; i < n; i++) { unsigned short u = rank[i]; fwrite(&u, 2, 1, f); }
    fclose(f); return 0;
}
