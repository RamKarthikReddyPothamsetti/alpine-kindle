/* Chrome's picture, a PNG, to plain colours. Python's zlib has unpacked it; here the filter of each row is undone, by the rules of the PNG standard. */
#include "dots.h"
#include <stdlib.h>
#include <string.h>

static int nearest(int left, int up, int corner) {
    int guess = left + up - corner, a = abs(guess - left), b = abs(guess - up), c = abs(guess - corner);
    return a <= b && a <= c ? left : b <= c ? up : corner;
}
/* in: h rows, each a filter byte and w x bytes (3 or 4: with a see-through part, which is left out). out: h rows of keep x 3 bytes. Returns 0, or -1: this is no such picture, or there is no memory. */
int colours_from_png(const uint8_t *in, int w, int h, int bytes, int keep, uint8_t *out) {
    size_t row = (size_t)w * (size_t)bytes, step = (size_t)bytes;
    uint8_t *lines = calloc(2, row), *up = lines, *now = lines ? lines + row : 0;
    int good = lines && keep <= w && (bytes == 3 || bytes == 4);
    for (int y = 0; good && y < h; y++, in += row) {
        int filter = *in++;
        if (filter == 2) for (size_t i = 0; i < row; i++) now[i] = (uint8_t)(in[i] + up[i]); /* the only one Chrome uses when it is in a hurry */
        else if (filter == 0) memcpy(now, in, row);
        else if (filter > 4) good = 0;
        else for (size_t i = 0; i < row; i++) {
            int left = i < step ? 0 : now[i - step], corner = i < step ? 0 : up[i - step];
            now[i] = (uint8_t)(in[i] + (filter == 1 ? left : filter == 3 ? (left + up[i]) / 2 : nearest(left, up[i], corner)));
        }
        if (bytes == 3) memcpy(out, now, (size_t)keep * 3), out += keep * 3;
        else for (int x = 0; x < keep; x++, out += 3) memcpy(out, now + x * 4, 3);
        uint8_t *was = up;
        up = now, now = was;
    }
    free(lines);
    return good ? 0 : -1;
}
