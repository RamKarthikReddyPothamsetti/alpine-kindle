/* png.c: grey picture to PNG with a deflate of our own (fixed codes; matches only to the byte before and to the row above).
 * That is enough for pages of text and costs one pass. Everything is in one struct on the stack: a 64 KB output buffer and two rows. */
#include "png.h"
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#define MAXSIDE 8192
#define OUTSIZE 65536
#define FLUSHAT 60000 /* a chunk is cut here; one symbol adds 3 bytes at most, a chunk header 8 and its crc 4 */
typedef struct {
    FILE *f;
    int err, keep; /* keep: errno at the first failure */
    unsigned crc_table[256];
    unsigned char out[OUTSIZE]; /* 8 bytes kept free before the data for the chunk's length and name */
    int n;
    unsigned long acc; int bits; /* deflate bits waiting, least significant first */
    unsigned a, b; /* adler-32 of what the deflate stream holds */
    unsigned char win[2 * (MAXSIDE + 1)]; /* the row above, then this row, each with its filter byte */
} png;

static const unsigned short LBASE[29] = {3,4,5,6,7,8,9,10,11,13,15,17,19,23,27,31,35,43,51,59,67,83,99,115,131,163,195,227,258};
static const unsigned char LEXT[29] = {0,0,0,0,0,0,0,0,1,1,1,1,2,2,2,2,3,3,3,3,4,4,4,4,5,5,5,5,0};
static const unsigned short DBASE[30] = {1,2,3,4,5,7,9,13,17,25,33,49,65,97,129,193,257,385,513,769,1025,1537,2049,3073,4097,6145,8193,12289,16385,24577};
static const unsigned char DEXT[30] = {0,0,0,0,1,1,2,2,3,3,4,4,5,5,6,6,7,7,8,8,9,9,10,10,11,11,12,12,13,13};

static unsigned crc32_of(const png *p, const unsigned char *s, int n) {
    unsigned c = 0xFFFFFFFFu;
    while (n-- > 0) c = p->crc_table[(c ^ *s++) & 255] ^ (c >> 8);
    return ~c;
}
static void be32(unsigned char *d, unsigned v) { d[0] = v >> 24; d[1] = v >> 16; d[2] = v >> 8; d[3] = v; }
static void put(png *p, const void *s, int n) { if (!p->err && fwrite(s, 1, n, p->f) != (size_t)n) p->err = 1, p->keep = errno; }

static void chunk(png *p, const char *name, const unsigned char *data, int n) { /* a small chunk, outside the buffer */
    unsigned char h[8], t[4 + 13];
    be32(h, n); memcpy(h + 4, name, 4);
    memcpy(t, name, 4); if (n) memcpy(t + 4, data, n);
    unsigned char c[4]; be32(c, crc32_of(p, t, 4 + n));
    put(p, h, 8); if (n) put(p, data, n); put(p, c, 4);
}
static void cut(png *p) { /* the data in the buffer becomes one IDAT chunk */
    int len = p->n - 8;
    if (len <= 0) return;
    be32(p->out, len); memcpy(p->out + 4, "IDAT", 4);
    be32(p->out + p->n, crc32_of(p, p->out + 4, 4 + len));
    put(p, p->out, p->n + 4);
    p->n = 8;
}
static void bits(png *p, unsigned v, int n) { /* n bits, least significant first */
    p->acc |= (unsigned long)v << p->bits; p->bits += n;
    while (p->bits >= 8) { p->out[p->n++] = p->acc & 255; p->acc >>= 8; p->bits -= 8; if (p->n >= FLUSHAT) cut(p); }
}
static void code(png *p, unsigned v, int n) { /* a Huffman code goes out most significant bit first */
    unsigned r = 0;
    for (int i = 0; i < n; i++) r |= ((v >> i) & 1u) << (n - 1 - i);
    bits(p, r, n);
}
static void literal(png *p, int v) {
    if (v < 144) code(p, 0x30 + v, 8); else code(p, 0x190 + v - 144, 9);
}
static void match(png *p, int len, int dist) {
    int l = 28, d = 29;
    while (LBASE[l] > len) l--;
    if (l + 257 < 280) code(p, l + 257 - 256, 7); else code(p, 0xC0 + l + 257 - 280, 8);
    bits(p, len - LBASE[l], LEXT[l]);
    while (DBASE[d] > dist) d--;
    code(p, d, 5);
    bits(p, dist - DBASE[d], DEXT[d]);
}
static void adler(png *p, const unsigned char *s, int n) {
    while (n-- > 0) { p->a = (p->a + *s++) % 65521; p->b = (p->b + p->a) % 65521; }
}

static int depth_of(const uint8_t *px, int w, int h, int stride) { /* 1, 2 or 8 bits a dot, by the greys that occur */
    int d = 1;
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
        uint8_t v = px[(long)y * stride + x];
        if (v != 0 && v != 255) { if (v % 85) return 8; d = 2; }
    }
    return d;
}
static void row_bytes(unsigned char *dst, const uint8_t *src, int w, int depth) {
    *dst++ = 0; /* filter: none */
    if (depth == 8) { memcpy(dst, src, w); return; }
    int per = 8 / depth, div = depth == 1 ? 255 : 85;
    for (int x = 0; x < w; x += per) {
        unsigned v = 0;
        for (int i = 0; i < per; i++) v = v << depth | (x + i < w ? src[x + i] / div : 0);
        *dst++ = v;
    }
}

static void deflate_row(png *p, const unsigned char *prev, const unsigned char *cur, int len) {
    for (int i = 0; i < len;) {
        int max = len - i < 258 ? len - i : 258, run = 0, up = 0;
        if (i > 0 || prev) { /* the byte before the row is the last of the row above */
            unsigned char before = i ? cur[i - 1] : prev[len - 1];
            while (run < max && cur[i + run] == before) run++;
        }
        if (prev) while (up < max && cur[i + up] == prev[i + up]) up++;
        if (run >= 3 && run >= up) { match(p, run, 1); i += run; }
        else if (up >= 3) { match(p, up, len); i += up; }
        else { literal(p, cur[i]); i++; }
    }
}

int png_write(const char *path, const uint8_t *px, int w, int h, int stride) {
    if (!path || !px || w < 1 || h < 1 || w > MAXSIDE || h > MAXSIDE || stride < w || strlen(path) > 1000) { errno = EINVAL; return -1; }
    char part[1008];
    snprintf(part, sizeof part, "%s.part", path);
    png p;
    p.err = p.keep = p.n = p.bits = 0; p.acc = 0; /* the big arrays need no clearing */
    p.f = fopen(part, "wb");
    if (!p.f) return -1;
    for (unsigned i = 0; i < 256; i++) {
        unsigned c = i;
        for (int k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320u ^ (c >> 1) : c >> 1;
        p.crc_table[i] = c;
    }
    int depth = depth_of(px, w, h, stride), len = 1 + (w * depth + 7) / 8;
    unsigned char head[13];
    be32(head, w); be32(head + 4, h); head[8] = depth; head[9] = head[10] = head[11] = head[12] = 0;
    put(&p, "\x89PNG\r\n\x1a\n", 8);
    chunk(&p, "IHDR", head, 13);
    p.n = 8; p.a = 1; p.b = 0;
    p.out[p.n++] = 0x78; p.out[p.n++] = 0x01;
    bits(&p, 1, 1); bits(&p, 1, 2); /* last block, fixed codes */
    for (int y = 0; y < h; y++) {
        unsigned char *prev = p.win, *cur = p.win + len;
        if (y) memcpy(prev, cur, len);
        row_bytes(cur, px + (long)y * stride, w, depth);
        adler(&p, cur, len);
        deflate_row(&p, y ? prev : NULL, cur, len);
    }
    code(&p, 0, 7); /* end of block */
    bits(&p, 0, (8 - p.bits) % 8);
    unsigned char ad[4]; be32(ad, p.b << 16 | p.a);
    for (int i = 0; i < 4; i++) p.out[p.n++] = ad[i];
    cut(&p);
    chunk(&p, "IEND", NULL, 0);
    int bad = p.err, e = p.keep;
    if (!bad && (fflush(p.f) || fsync(fileno(p.f)))) bad = 1, e = errno;
    if (fclose(p.f) && !bad) bad = 1, e = errno;
    if (!bad && rename(part, path)) bad = 1, e = errno;
    if (bad) { remove(part); errno = e; return -1; }
    return 0;
}
