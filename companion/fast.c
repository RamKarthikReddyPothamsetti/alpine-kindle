/* Small C helpers for picture.py: PNG rows, greys, dots, Atkinson and PackBits. */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

int unfilter(const unsigned char *raw, unsigned char *out, int rows, int n)
{
    for (int y = 0; y < rows; y++) {
        const unsigned char *src = raw + (size_t)y * (n + 1) + 1;
        unsigned char *dst = out + (size_t)y * n;
        unsigned char filter = raw[(size_t)y * (n + 1)];
        if (filter == 0) {
            memcpy(dst, src, n);
        } else if (filter == 2) {
            const unsigned char *up = y ? out + (size_t)(y - 1) * n : NULL;
            if (up) {
                const unsigned char * restrict s = src;
                const unsigned char * restrict u = up;
                unsigned char * restrict d = dst;
                for (int i = 0; i < n; i++) d[i] = (unsigned char)(s[i] + u[i]);
            } else memcpy(dst, src, n);
        } else {
            return -1;
        }
    }
    return 0;
}

int greys_png(const unsigned char *raw, unsigned char *out, int pw, int w, int h, int bpp, const unsigned char *share)
{
    const unsigned char *s0 = share, *s1 = share + 256, *s2 = share + 512;
    int n = w * bpp;
    size_t stride = (size_t)pw * bpp + 1;
    unsigned char *prev = calloc((size_t)n + 1, 1), *cur = malloc((size_t)n + 1);
    if (!prev || !cur) { free(prev); free(cur); return -1; }
    for (int y = 0; y < h; y++) {
        size_t base = (size_t)y * stride;
        const unsigned char *src = raw + base + 1;
        unsigned char filter = raw[base];
        if (filter == 0) {
            memcpy(cur, src, n);
        } else if (filter == 2) {
            const unsigned char * restrict s = src;
            const unsigned char * restrict pv = prev;
            unsigned char * restrict c = cur;
            for (int i = 0; i < n; i++) c[i] = (unsigned char)(s[i] + pv[i]);
        } else {
            free(prev); free(cur); return -1;
        }
        unsigned char *dst = out + (size_t)y * w;
        for (int x = 0; x < w; x++) {
            const unsigned char *p = cur + (size_t)x * bpp;
            dst[x] = (unsigned char)(s0[p[0]] + s1[p[1]] + s2[p[2]]);
        }
        unsigned char *t = prev; prev = cur; cur = t;
    }
    free(prev); free(cur);
    return 0;
}

int grey(const unsigned char *px, unsigned char *out, int pw, int w, int h, int bpp, const unsigned char *share)
{
    const unsigned char *s0 = share, *s1 = share + 256, *s2 = share + 512;
    for (int y = 0; y < h; y++) {
        const unsigned char *src = px + (size_t)y * pw * bpp;
        unsigned char *dst = out + (size_t)y * w;
        for (int x = 0; x < w; x++) {
            const unsigned char *p = src + (size_t)x * bpp;
            dst[x] = (unsigned char)(s0[p[0]] + s1[p[1]] + s2[p[2]]);
        }
    }
    return 0;
}

int black_bits(const unsigned char *grey, unsigned char *out, int n)
{
    int i = 0, o = 0, full = n & ~7;
    for (; i < full; i += 8, o++) {
        const unsigned char *p = grey + i;
        out[o] = (unsigned char)(((p[0] < 160) << 7) | ((p[1] < 160) << 6) | ((p[2] < 160) << 5) | ((p[3] < 160) << 4) |
                                 ((p[4] < 160) << 3) | ((p[5] < 160) << 2) | ((p[6] < 160) << 1) | (p[7] < 160));
    }
    if (i < n) {
        unsigned char b = 0;
        for (int k = 0; i < n; i++, k++) if (grey[i] < 160) b |= (unsigned char)(0x80 >> k);
        out[o] = b;
    }
    return 0;
}

static inline unsigned char add_clamped(unsigned char a, int q)
{
    int v = a + q;
    return (unsigned char)(v < 0 ? 0 : v > 255 ? 255 : v);
}

/* FFmpeg 9 paletteuse atkinson on grey: OKLab threshold 100, error / 8 (toward zero), six neighbours, clamped. */
int atkinson(const unsigned char *band, unsigned char *out, int w, int h)
{
    size_t pitch = (size_t)w + 4, rows = (size_t)h + 4;
    int rowbytes = (w + 7) / 8;
    if (!w || !h) { memset(out, 0, (size_t)rowbytes * (h > 0 ? h : 0)); return 0; }
    unsigned char *g = calloc(rows * pitch, 1);
    if (!g) return -1;
    memset(out, 0, (size_t)rowbytes * h);
    for (int y = 0; y < h; y++) memcpy(g + (size_t)(y + 2) * pitch + 2, band + (size_t)y * w, w);
    for (int y = 0; y < h; y++) {
        unsigned char *r0 = g + (size_t)(y + 2) * pitch;
        unsigned char *r1 = r0 + pitch;
        unsigned char *r2 = r1 + pitch;
        unsigned char *o = out + (size_t)y * rowbytes;
        int x = 2;
        if (!(w & 7)) {
            for (int bx = 0; bx < w; bx += 8) {
                unsigned int acc = 0;
                for (int k = 0; k < 8; k++, x++) {
                    int c = r0[x];
                    int black = c < 100;
                    int q = black ? (c >> 3) : -((255 - c) >> 3);
                    acc = (acc << 1) | (unsigned)black;
                    if (!q) continue;
                    r0[x + 1] = add_clamped(r0[x + 1], q);
                    r0[x + 2] = add_clamped(r0[x + 2], q);
                    r1[x - 1] = add_clamped(r1[x - 1], q);
                    r1[x] = add_clamped(r1[x], q);
                    r1[x + 1] = add_clamped(r1[x + 1], q);
                    r2[x] = add_clamped(r2[x], q);
                }
                o[bx >> 3] = (unsigned char)acc;
            }
        } else {
            unsigned int acc = 0;
            for (int px = 0; px < w; px++, x++) {
                int c = r0[x];
                int black = c < 100;
                int q = black ? (c >> 3) : -((255 - c) >> 3);
                acc = (acc << 1) | (unsigned)black;
                if (!q) continue;
                r0[x + 1] = add_clamped(r0[x + 1], q);
                r0[x + 2] = add_clamped(r0[x + 2], q);
                r1[x - 1] = add_clamped(r1[x - 1], q);
                r1[x] = add_clamped(r1[x], q);
                r1[x + 1] = add_clamped(r1[x + 1], q);
                r2[x] = add_clamped(r2[x], q);
            }
            o[w >> 3] = (unsigned char)(acc << (8 - (w & 7)));
        }
    }
    free(g);
    return 0;
}

int changed(const unsigned char *old, const unsigned char *new, int w, int n, int *box)
{
    int row = w / 8;
    if (!row || n % row) return -1;
    int rows = n / row, top = -1, end = -1;
    for (int y = 0; y < rows; y++) {
        const unsigned char *a = old + (size_t)y * row, *b = new + (size_t)y * row;
        for (int i = 0; i < row; i++) if (a[i] != b[i]) { top = y; break; }
        if (top >= 0) break;
    }
    if (top < 0) return 0;
    for (int y = rows - 1; y >= top; y--) {
        const unsigned char *a = old + (size_t)y * row, *b = new + (size_t)y * row;
        int hit = 0;
        for (int i = 0; i < row; i++) if (a[i] != b[i]) { hit = 1; break; }
        if (hit) { end = y + 1; break; }
    }
    int left = row, right = 0;
    for (int y = top; y < end; y++) {
        const unsigned char *a = old + (size_t)y * row, *b = new + (size_t)y * row;
        for (int i = 0; i < left; i++) if (a[i] != b[i]) { left = i; break; }
        for (int i = row - 1; i >= right; i--) if (a[i] != b[i]) { right = i + 1; break; }
    }
    box[0] = left * 8; box[1] = top; box[2] = (right - left) * 8; box[3] = end - top;
    return 1;
}

int mix(const unsigned char *bits, const unsigned char *dots, unsigned char *out, int w, int h, int top, int n, const int *rect)
{
    int row = w / 8;
    size_t nbytes = (size_t)row * h;
    memcpy(out, bits, nbytes);
    for (int k = 0; k < n; k++) {
        int x0 = rect[4 * k], y0 = rect[4 * k + 1], x1 = rect[4 * k + 2], y1 = rect[4 * k + 3];
        int b0 = x0 >> 3, b1 = (x1 - 1) >> 3;
        unsigned char m0 = (unsigned char)(0xff >> (x0 & 7));
        unsigned char m1 = (unsigned char)(0xff << (7 - ((x1 - 1) & 7)));
        for (int y = y0; y < y1; y++) {
            unsigned char *d = out + (size_t)y * row;
            const unsigned char *s = dots + (size_t)(y - top) * row;
            if (b0 == b1) {
                unsigned char m = (unsigned char)(m0 & m1);
                d[b0] = (unsigned char)((d[b0] & ~m) | (s[b0] & m));
            } else {
                d[b0] = (unsigned char)((d[b0] & ~m0) | (s[b0] & m0));
                if (b1 > b0 + 1) memcpy(d + b0 + 1, s + b0 + 1, (size_t)(b1 - b0 - 1));
                d[b1] = (unsigned char)((d[b1] & ~m1) | (s[b1] & m1));
            }
        }
    }
    return 0;
}

int histogram(const unsigned char *data, int n, unsigned int *counts)
{
    memset(counts, 0, 256 * sizeof(*counts));
    for (int i = 0; i < n; i++) counts[data[i]]++;
    return 0;
}

int packbits(const unsigned char *in, int n, unsigned char *out)
{
    int i = 0, o = 0;
    while (i < n) {
        if (i + 2 < n && in[i] == in[i + 1] && in[i] == in[i + 2]) {
            int len = 3;
            unsigned char c = in[i];
            while (len < 128 && i + len < n && in[i + len] == c) len++;
            out[o++] = (unsigned char)(257 - len);
            out[o++] = c;
            i += len;
        } else {
            int start = i;
            while (i < n && i - start < 128) {
                if (i + 2 < n && in[i] == in[i + 1] && in[i] == in[i + 2]) break;
                i++;
            }
            int len = i - start;
            out[o++] = (unsigned char)(len - 1);
            memcpy(out + o, in + start, len);
            o += len;
        }
    }
    return o;
}

/* A film that stands still in the page gets the same light ground as when it plays (film.c): greys w wide, the film's place in them. The ground's new shade less 1000 x its share of
 * white paper in %, or -1. must: 1 + the dark shade that it had when it played, 0: not known. */
#include "ground.h"
void *ground_new(int must) { ground_t *g = calloc(1, sizeof(ground_t)); if (g) g->must = must; return g; }
void ground_end(void *g) { if (g) ground_free(g), free(g); }
int ground_at(void *g, unsigned char *grey, int w, int h, int x, int y, int bw, int bh) {
    if (!g || x < 0 || y < 0 || x + bw > w || y + bh > h) return -1;
    int shade = ground_light(g, grey + (size_t)y * w + x, bw, bh, w);
    return shade < 0 ? -1 : shade + 1000 * ((ground_t *)g)->white;
}
