/* Runs png_write for the Python test.  test_png write PATH W H STRIDE RAWFILE   prints "ret errno"
 *                                      test_png time PATH                       writes a text-like page of 1072 x 1448 and prints bytes and ms */
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "../png.h"

int main(int argc, char **argv) {
    if (argc == 7 && !strcmp(argv[1], "write")) {
        int w = atoi(argv[3]), h = atoi(argv[4]), stride = atoi(argv[5]);
        long n = (long)stride * (h > 0 ? h : 1);
        uint8_t *px = calloc(n ? n : 1, 1);
        FILE *f = fopen(argv[6], "rb");
        if (!px || !f) return 2;
        if (fread(px, 1, n, f) < 0) return 2;
        fclose(f);
        errno = 0;
        int r = png_write(argv[2], px, w, h, stride);
        printf("%d %d\n", r, r ? errno : 0);
        return 0;
    }
    if (argc == 3 && !strcmp(argv[1], "time")) {
        enum { W = 1072, H = 1448, S = 1088 };
        static uint8_t px[S * H];
        memset(px, 255, sizeof px);
        for (int y = 100; y < H - 100; y++) if (y % 40 < 22) for (int x = 80; x < W - 80; x++) if ((x * 7 + y / 40 * 13) % 29 < 11 && (x / 9 + y / 40) % 5) px[y * S + x] = 0;
        struct timespec a, b;
        clock_gettime(CLOCK_MONOTONIC, &a);
        int r = png_write(argv[2], px, W, H, S);
        clock_gettime(CLOCK_MONOTONIC, &b);
        FILE *f = fopen(argv[2], "rb");
        long size = 0;
        if (f) { fseek(f, 0, SEEK_END); size = ftell(f); fclose(f); }
        printf("%d %ld %.2f\n", r, size, (b.tv_sec - a.tv_sec) * 1e3 + (b.tv_nsec - a.tv_nsec) / 1e6);
        return 0;
    }
    return 2;
}
