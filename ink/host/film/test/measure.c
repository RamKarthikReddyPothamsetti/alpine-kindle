/* measure W H FIELDS RATE [PICTURE.pgm]: grey pictures on stdin go through dots.c as in the player, and are put together again as the Kindle does it. One line of numbers:
 *   ms       for one picture on this computer             kb      a second on the line
 *   turns    % of all dots that turn in a second, after the first second
 *   like     how well the light and dark of the film can be seen, from far away: 1 is perfect (correlation over squares of 16 dots)
 *   range    how far the lightest and the darkest squares lie apart, in % of white to black
 *   dirt     % black dots on paper, when the film is a drawing: where it is flat and light (or dark, when it is shown the other way round)
 *   turned   % of the pictures that are shown the other way round */
#include "../dots.c"
#include <stdio.h>
#include <time.h>
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (double)t.tv_sec * 1e3 + (double)t.tv_nsec / 1e6; }
static int order(const void *a, const void *b) { double x = *(const double *)a - *(const double *)b; return (x > 0) - (x < 0); }
int main(int argc, char **argv) {
    if (argc < 5) return 2;
    int w = atoi(argv[1]), h = atoi(argv[2]), fields = atoi(argv[3]), all = w * h, n = 0, turned = 0;
    double rate = atof(argv[4]), ms = 0, bytes = 0, turns = 0, slowest = 0;
    dots *d = dots_new(w, h, fields);
    if (!d) return 1;
    uint8_t *in = malloc((size_t)all), *kept = malloc((size_t)all), *glass = calloc((size_t)all, 1), *out = malloc((size_t)d->size * 2 + 8), *last = calloc((size_t)d->size, (size_t)fields);
    while (fread(in, 1, (size_t)all, stdin) == (size_t)all) {
        double t = now();
        int over = dots_take(d, in, 1000 / rate, AUTO);
        memcpy(kept, in, (size_t)all), turned += over;
        for (int k = n ? n % fields : 0; k < (n ? n % fields + 1 : fields); k++) {
            int size = dots_field(d, k, out), at = 0, step = fields == 4 ? 2 : 1;
            uint8_t *f = last + k * d->size;
            bytes += size + 12;
            for (int i = 0; i < size;) { int c = out[i++]; if (c > 127) at += c - 127; else for (c++; c--;) f[at++] ^= out[i++]; }
            if (at != d->size || memcmp(f, d->last + k * d->size, (size_t)d->size)) { puts("the packed dots are wrong"); return 1; }
            for (int j = 0; j < d->size * 8; j++) {
                int row = j / (w / step), x = j % (w / step) * step + (step == 2 ? FX[k] : 0), y = row * step + (step == 2 ? FY[k] : 0), black = f[j / 8] >> (7 - j % 8) & 1;
                if (glass[y * w + x] != black) glass[y * w + x] = (uint8_t)black, turns += n >= rate;
            }
        }
        t = now() - t, ms += t, n++;
        if (t > slowest) slowest = t;
    }
    if (!n) { puts("no pictures"); return 1; }
    static double seen[70000]; int over = 0;                                                       /* cells on a dark ground that was turned */
    for (int p = 0; p < d->cells; p++) over += d->parts[d->of[p]].ground && d->parts[d->of[p]].dark;
    double sa = 0, sb = 0, saa = 0, sbb = 0, sab = 0, dirty = 0, paper = 0;
    int m = 0;
    for (int y = 0; y + 16 <= h; y += 16) for (int x = 0; x + 16 <= w; x += 16) {
        double a = 0, b = 0; int lo = 255, hi = 0;
        for (int j = y; j < y + 16; j++) for (int i = x; i < x + 16; i++) { int g = kept[j * w + i]; a += g, b += glass[j * w + i]; lo = g < lo ? g : lo, hi = g > hi ? g : hi; }
        const int p = y / C * d->gw + x / C;
        if (d->parts[d->of[p]].ground && hi - lo <= 6 && abs(lo - d->shade[p]) <= 6 && abs(hi - d->shade[p]) <= 6) dirty += b, paper += 256;
        a /= 256, b = 1 - b / 256, sa += a, sb += b, saa += a * a, sbb += b * b, sab += a * b, seen[m++] = b;
    }
    qsort(seen, (size_t)m, sizeof *seen, order);
    double va = saa / m - sa / m * sa / m, vb = sbb / m - sb / m * sb / m, like = va < 1 || vb < 1e-5 ? 1 : (sab / m - sa / m * sb / m) / sqrt(va * vb), seconds = n / rate;
    printf("ms=%.1f slowest=%.1f kb=%.0f turns=%.1f like=%.2f range=%.0f dirt=%.2f turned=%d n=%d\n", ms / n, slowest, bytes / seconds / 1000, seconds > 1 ? turns / all / (seconds - 1) * 100 : 0,
           over * 2 > d->cells ? -like : like, 100 * (seen[m - 1 - m / 50] - seen[m / 50]), paper > 0 ? 100 * dirty / paper : 0, turned * 100 / n, n);
    if (argc > 5) {
        FILE *f = fopen(argv[5], "wb");
        fprintf(f, "P5 %d %d 255\n", w, h);
        for (int i = 0; i < all; i++) fputc(glass[i] ? 0 : 255, f);
        fclose(f);
    }
    return 0;
}
