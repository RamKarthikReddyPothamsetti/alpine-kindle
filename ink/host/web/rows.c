/* Rows of dots for the line: one bit a dot (1 is black), then packed. The Kindle's half of it is in apps/web/link.c. */
#include "dots.h"
#include <string.h>

int rows_bits(const uint8_t *dots, int w, int h, uint8_t *out) {
    int bytes = (w + 7) / 8;
    memset(out, 0, (size_t)bytes * (size_t)h);
    for (int y = 0; y < h; y++, dots += w, out += bytes)
        for (int x = 0; x < w; x++) out[x >> 3] |= (uint8_t)((dots[x] != 0) << (7 - (x & 7)));
    return bytes * h;
}
/* PackBits: a byte k below 128 means k + 1 bytes as they are, above 128 the next byte 257 - k times. At most n + n / 128 + 1 bytes come out. */
int rows_pack(const uint8_t *in, int n, uint8_t *out) {
    uint8_t *to = out;
    for (int i = 0; i < n;) {
        int same = 1;
        while (i + same < n && same < 128 && in[i + same] == in[i]) same++;
        if (same > 2) { *to++ = (uint8_t)(257 - same), *to++ = in[i], i += same; continue; }
        int from = i;
        while (i < n && i - from < 128 && !(i + 2 < n && in[i] == in[i + 1] && in[i] == in[i + 2])) i++;
        *to++ = (uint8_t)(i - from - 1), memcpy(to, in + from, (size_t)(i - from)), to += i - from;
    }
    return (int)(to - out);
}
