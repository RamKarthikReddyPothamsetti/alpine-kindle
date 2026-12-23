/* dots.c with the compiler's memory checker: films of all sizes, opened and closed, with pictures by chance, among them the worst for the packing. Ends with "N checks, M failed"; a fault
 * in the memory ends it at once. */
#include <stdio.h>
#include "../dots.c"
static int noise_of(int n) { return rand() / 7 % n; }
int main(void) {
    int checks = 0, failed = 0;
    srand(5);
    for (int film = 0; film < 240; film++) {
        const int fields = film % 2 ? 4 : 1, w = 16 * (1 + noise_of(66)), h = 16 + 2 * noise_of(film % 9 ? 240 : 700); dots *d = dots_new(w, h, fields);
        if (!d) { failed++; continue; }
        const int room = dots_size(d) * 129 / 128 + 2; uint8_t *in = malloc((size_t)(w * h)), *out = malloc((size_t)room), *seen = calloc((size_t)(d->size * fields), 1); /* as large as dots.c says, not one byte more */
        for (int k = 0; k < 10; k++) {
            const int kind = noise_of(6), a = noise_of(256), b = noise_of(256), each = 1 + noise_of(40);
            for (int y = 0; y < h; y++) for (int x = 0; x < w; x++)
                in[y * w + x] = (uint8_t)(kind == 0 ? a : kind == 1 ? noise_of(256) : kind == 2 ? (x / each + y / each) % 2 ? a : b : kind == 3 ? (x / (8 * fields / 2 + 4) + k) % 2 ? 0 : 255 : kind == 4 ? (x + y * k) * 255 / (w + h * 10) : x / 8 % 2 ? a : noise_of(256));
            dots_take(d, in, 1 + noise_of(200), noise_of(4) > 0);
            const int f = k % fields, n = dots_field(d, f, out); int at = 0;
            uint8_t *to = seen + f * d->size;
            for (int i = 0; i < n;) { int c = out[i++]; if (c > 127) at += c - 127; else for (c++; c--;) to[at++] ^= out[i++]; }
            checks++;
            if (n > room || at != d->size || memcmp(to, d->last + f * d->size, (size_t)d->size)) failed++, printf("FAILED: %d x %d, picture %d: the packed dots are wrong\n", w, h, k);
        }
        dots_free(d), free(in), free(out), free(seen);
    }
    printf("%d checks, %d failed\n", checks, failed);
    return failed > 0;
}
