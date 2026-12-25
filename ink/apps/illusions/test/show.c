/* show.c: every picture and its truth as one sheet, to look at.   show OUT.pgm */
#include "../art.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
int main(int c, char **v) {
    enum { S = 420 };
    static uint8_t big[1000 * 1000], sheet[S * 6 * S * 3];
    static const int at[ARTS] = {[SLANT] = 62, [HIDDEN] = 0, [LONGER] = 820, [STARE] = 14};
    for (int i = 0; i < ARTS; i++) for (int t = 0; t < 2; t++) {
        art_draw(i, big, 1000, t, at[i], 0);
        for (int y = 0; y < S - 20; y++) for (int x = 0; x < S - 20; x++) { int sum = 0; for (int k = 0; k < 5; k++) for (int l = 0; l < 5; l++) sum += big[(y * 5 / 2 + k / 2) * 1000 + x * 5 / 2 + l / 2]; sheet[(i / 3 * S + y + 10) * S * 6 + (i % 3 * 2 + t) * S + x + 10] = (uint8_t)(sum / 25); }
    }
    FILE *f = fopen(v[c - 1], "wb"); if (!f) return 1;
    fprintf(f, "P5 %d %d 255\n", S * 6, S * 3), fwrite(sheet, 1, sizeof sheet, f);
    return fclose(f) != 0;
}
