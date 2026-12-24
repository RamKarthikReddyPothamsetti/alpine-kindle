/* Chrome's picture, a PNG, to plain colours. Python's zlib has unpacked it; here the filter of each row is undone, by the rules of the PNG standard. */
#include "dots.h"
#include <math.h>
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

/* One can see a little through the ground of this box (x0, y0, x1, y1): it hides `hides` of what lies behind it. All that could be what shines through becomes the ground itself.
 * hides 1: the box lies above such a ground, and what has its colour is as it was (at its round corners that other ground is seen); ground 0: it is a picture, all of it is as it was. */
void colours_even(const uint8_t *was, int w, const int at[4], const uint8_t *ground, double hides, uint8_t *out) {
    enum { ROUNDED = 3 };       /* Chrome counts in whole shades */
    int low[3] = {0, 0, 0}, high[3] = {255, 255, 255};
    for (int c = 0; ground && c < 3; c++) low[c] = (int)(ground[c] * hides) - ROUNDED, high[c] = (int)(ground[c] * hides + 255 * (1 - hides)) + ROUNDED;
    for (int y = at[1]; y < at[3]; y++) for (int x = at[0]; x < at[2]; x++) {
        const size_t i = ((size_t)y * (size_t)w + (size_t)x) * 3;
        const uint8_t *p = was + i;
        if (p[0] >= low[0] && p[0] <= high[0] && p[1] >= low[1] && p[1] <= high[1] && p[2] >= low[2] && p[2] <= high[2]) memcpy(out + i, hides < 1 ? ground : p, 3);
    }
}

/* The piece x0 y0 .. x1 y1 of a picture as a x b greys. turned: its top becomes the right edge. Where it gets smaller, all of it counts; where it gets larger, what lies between is worked out. */
void colours_piece(const uint8_t *rgb, int w, int h, const double at[4], int a, int b, int turned, uint8_t *out) {
    const int wide = turned ? b : a, high = turned ? a : b;
    const double sx = (at[2] - at[0]) / wide, sy = (at[3] - at[1]) / high;
    const int nx = sx > 1.01 ? (int)ceil(sx) : 1, ny = sy > 1.01 ? (int)ceil(sy) : 1;
    for (int y = 0; y < high; y++) for (int x = 0; x < wide; x++) {
        double sum = 0;
        for (int j = 0; j < ny; j++) for (int i = 0; i < nx; i++) {
            const double u = fmin(w - 1, fmax(0, at[0] + (x + (i + .5) / nx) * sx - .5)), v = fmin(h - 1, fmax(0, at[1] + (y + (j + .5) / ny) * sy - .5));
            const int l = (int)u, t = (int)v, r = l + (l < w - 1), d = t + (t < h - 1);
            const uint8_t *p[4] = {rgb + ((size_t)t * (size_t)w + (size_t)l) * 3, rgb + ((size_t)t * (size_t)w + (size_t)r) * 3, rgb + ((size_t)d * (size_t)w + (size_t)l) * 3, rgb + ((size_t)d * (size_t)w + (size_t)r) * 3};
            const double g[4] = {(1 - (u - l)) * (1 - (v - t)), (u - l) * (1 - (v - t)), (1 - (u - l)) * (v - t), (u - l) * (v - t)};
            for (int k = 0; k < 4; k++) if (g[k] > 0) sum += g[k] * (p[k][0] * 77 + p[k][1] * 150 + p[k][2] * 29) / 256;
        }
        out[turned ? x * a + (a - 1 - y) : y * a + x] = (uint8_t)(sum / (nx * ny) + .5);
    }
}
/* Where do two pictures of the same size differ? One byte for each square of `cell` dots, row after row: does a colour in it differ by more than a shade or two (Chrome shrinks them, and rounds)?
 * What touches the box `but` (x0 y0 x1 y1) does not count. */
void colours_differ(const uint8_t *p, const uint8_t *q, int w, int h, int cell, const double but[4], uint8_t *out) {
    const int across = (w + cell - 1) / cell;
    memset(out, 0, (size_t)across * (size_t)((h + cell - 1) / cell));
    for (int y = 0; y < h; y++, p += w * 3, q += w * 3) {
        if (!memcmp(p, q, (size_t)w * 3)) continue;
        const int from = y + 1 >= but[1] && y <= but[3] ? (int)but[0] - 1 : w, to = (int)but[2] + 1;
        for (int i = 0; i < w * 3; i++) if (abs(p[i] - q[i]) > 3 && (i / 3 < from || i / 3 > to || but[2] <= but[0])) out[y / cell * across + i / 3 / cell] = 1;
    }
}
