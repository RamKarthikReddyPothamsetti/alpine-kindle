/* dots_cli WINDOW.ppm PARTS OUT.pgm [dark]: one window as dots, and the time it took */
#include "../dots.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
int main(int n, char **a) {
    static letters l[20000]; static picture p[5000]; int nl = 0, np = 0, row = 0, w, h; char line[200];
    FILE *f = fopen(a[1], "rb"); if (!f || fscanf(f, "P6 %d %d 255", &w, &h) != 2) return 1;
    fgetc(f); uint8_t *px = malloc(w * h * 3), *out = malloc(w * h); if (fread(px, 3, w * h, f) != (size_t)(w * h)) return 1; fclose(f);
    for (f = fopen(a[2], "r"); f && fgets(line, sizeof line, f);) {
        int x, y, u, v, r, g, b, m;
        if (sscanf(line, "letters %d %d %d %d %d %d %d %d", &x, &y, &u, &v, &r, &g, &b, &m) == 8 && nl < 20000) l[nl++] = (letters){x, y, u, v, r, g, b, m};
        sscanf(line, "at %d", &row);
        if (sscanf(line, "picture %d %d %d %d", &x, &y, &u, &v) == 4 && np < 5000) p[np++] = (picture){x, y, u, v};
    }
    clock_t t = clock();
    if (dots_make(px, w, h, l, nl, p, np, row, n > 4 ? DOTS_DARK : 0, out)) return 2;
    printf("%.1f\n", (clock() - t) * 1e3 / CLOCKS_PER_SEC);
    for (int i = 0; i < w * h; i++) out[i] = out[i] ? 0 : 255;
    f = fopen(a[3], "wb"); fprintf(f, "P5 %d %d 255\n", w, h); fwrite(out, 1, w * h, f); fclose(f); return 0;
}
