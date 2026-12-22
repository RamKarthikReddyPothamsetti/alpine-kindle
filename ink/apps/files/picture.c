/* picture.c: see picture.h */
#include "picture.h"
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
enum { MAGNIFY = 4 };
int puff(unsigned char *dest, unsigned long *destlen, const unsigned char *source, unsigned long *sourcelen); /* third_party/puff/puff.h */

int picture_open(picture *p) {
    *p = (picture){.file = calloc(PIC_FILE, 1), .raw = calloc(PIC_RAW, 1), .grey = calloc(PIC_DOTS, 1)};
    return p->file && p->raw && p->grey;
}
static uint32_t be32(const uint8_t *b) { return (uint32_t)b[0] << 24 | b[1] << 16 | b[2] << 8 | b[3]; }
static uint32_t le32(const uint8_t *b) { return (uint32_t)b[0] | b[1] << 8 | b[2] << 16 | (uint32_t)b[3] << 24; }
static uint8_t luma(const uint8_t *rgb, int step) { return (uint8_t)((77u * rgb[0] + 150u * rgb[step] + 29u * rgb[2 * step]) >> 8); }

static int bmp(picture *p, long n) {
    const uint8_t *d = p->file;
    if (n < 54) return PIC_BAD;
    uint32_t at = le32(d + 10), head = le32(d + 14);
    int64_t w = (int32_t)le32(d + 18), h = (int32_t)le32(d + 22);
    int up = h > 0, bits = d[28] | d[29] << 8;
    if (h < 0) h = -h;
    if (head < 40 || w <= 0 || h <= 0 || w * h > PIC_DOTS || d[26] != 1 || le32(d + 30) || (bits != 8 && bits != 24 && bits != 32)) return PIC_BAD;
    uint8_t palette[256];
    for (int i = 0; i < 256; i++) palette[i] = (uint8_t)i;
    for (int i = 0; bits == 8 && i < 256 && 14 + head + 4 * (i + 1) <= at && at <= (uint32_t)n; i++) palette[i] = luma(d + 14 + head + 4 * i + 2, -1); /* stored blue, green, red */
    size_t step = (size_t)bits / 8, stride = ((size_t)w * step + 3) & ~(size_t)3;
    if (at > (uint32_t)n || (uint64_t)h > (n - at) / stride) return PIC_BAD;
    for (int y = 0; y < h; y++) {
        const uint8_t *s = d + at + (size_t)y * stride;
        uint8_t *to = p->grey + (size_t)(up ? h - 1 - y : y) * (size_t)w;
        for (int x = 0; x < w; x++, s += step) to[x] = bits == 8 ? palette[*s] : luma(s + 2, -1);
    }
    p->w = (int)w, p->h = (int)h;
    return PIC_OK;
}

static int paeth(int a, int b, int c) { int pa = abs(b - c), pb = abs(a - c), pc = abs(a + b - 2 * c); return pa <= pb && pa <= pc ? a : pb <= pc ? b : c; }
static void unfilter(uint8_t *row, const uint8_t *above, size_t bytes, size_t left) { /* the row's own filter byte stands before it */
    int how = row[-1];
    for (size_t i = 0; i < bytes; i++) {
        int a = i >= left ? row[i - left] : 0, b = above ? above[i] : 0, c = i >= left && above ? above[i - left] : 0;
        row[i] = (uint8_t)(row[i] + (how == 1 ? a : how == 2 ? b : how == 3 ? (a + b) / 2 : how == 4 ? paeth(a, b, c) : 0));
    }
}
static int png(picture *p, long n) {
    static const uint8_t sign[8] = {0x89, 'P', 'N', 'G', 13, 10, 26, 10};
    uint8_t *d = p->file, colour[256], alpha[256];
    uint32_t w = 0, h = 0;
    int depth = 0, type = 0, interlaced = 0;
    long at = 8, packed = 0;
    if (n < 33 || memcmp(d, sign, 8)) return PIC_BAD;
    memset(alpha, 255, sizeof alpha), memset(colour, 0, sizeof colour);
    while (at + 12 <= n) { /* the pieces of the file; the compressed data is gathered at the beginning of the buffer, which the reading has left behind */
        uint32_t len = be32(d + at);
        const uint8_t *tag = d + at + 4, *data = d + at + 8;
        if (len > (uint32_t)(n - at - 12)) return PIC_BAD;
        if (!memcmp(tag, "IHDR", 4) && len == 13) w = be32(data), h = be32(data + 4), depth = data[8], type = data[9], interlaced = data[12];
        else if (!memcmp(tag, "PLTE", 4)) for (uint32_t i = 0; i < 256 && 3 * i + 2 < len; i++) colour[i] = luma(data + 3 * i, 1);
        else if (!memcmp(tag, "tRNS", 4) && type == 3) memcpy(alpha, data, len < 256 ? len : 256);
        else if (!memcmp(tag, "IDAT", 4)) memmove(d + packed, data, len), packed += len;
        else if (!memcmp(tag, "IEND", 4)) break;
        at += 12 + len;
    }
    int chans = type == 2 ? 3 : type == 4 ? 2 : type == 6 ? 4 : 1, small = depth == 1 || depth == 2 || depth == 4, big = depth == 8 || depth == 16;
    if (!w || !h || interlaced || (uint64_t)w * h > PIC_DOTS || packed < 6 || !(type == 0 ? small || big : type == 3 ? small || depth == 8 : (type == 2 || type == 4 || type == 6) && big)) return PIC_BAD;
    size_t bytes = ((size_t)w * (size_t)(depth * chans) + 7) / 8, left = depth < 8 ? 1 : (size_t)(chans * depth / 8), whole = (bytes + 1) * h;
    if (whole > PIC_RAW) return PIC_BIG;
    unsigned long out = whole, in = (unsigned long)packed - 2; /* the two bytes of the zlib header; what follows its end is not asked for */
    if (puff(p->raw, &out, d + 2, &in) || out != whole) return PIC_BAD;
    for (uint32_t y = 0; y < h; y++) {
        uint8_t *row = p->raw + y * (bytes + 1) + 1;
        if (row[-1] > 4) return PIC_BAD;
        unfilter(row, y ? row - bytes - 1 : 0, bytes, left);
        for (uint32_t x = 0; x < w; x++) {
            unsigned v, a = 255, step = (unsigned)depth / 8; /* a 16 bit value: its first byte is enough */
            if (depth < 8) v = (row[x * depth / 8] >> (8 - depth - x * depth % 8)) & ((1u << depth) - 1), v = type == 0 ? v * 255 / ((1u << depth) - 1) : v;
            else { const uint8_t *s = row + x * left; v = type == 2 || type == 6 ? luma(s, (int)step) : s[0], a = type == 4 || type == 6 ? s[(chans - 1) * step] : 255; }
            if (type == 3) a = alpha[v], v = colour[v];
            p->grey[y * w + x] = (uint8_t)((v * a + 255 * (255 - a) + 127) / 255); /* what is see-through shows the white paper */
        }
    }
    p->w = (int)w, p->h = (int)h;
    return PIC_OK;
}

int picture_load(picture *p, const char *path) {
    struct stat st;
    p->w = p->h = 0;
    int fd = open(path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return PIC_UNREADABLE;
    long n = 0;
    int ok = !fstat(fd, &st) && S_ISREG(st.st_mode);
    if (ok && st.st_size > PIC_FILE) return close(fd), PIC_BIG;
    for (ssize_t r; ok && n < st.st_size && (r = read(fd, p->file + n, (size_t)(st.st_size - n))) > 0;) n += r;
    close(fd);
    if (!ok || n != st.st_size) return PIC_UNREADABLE;
    int why = n > 1 && p->file[0] == 'B' && p->file[1] == 'M' ? bmp(p, n) : png(p, n);
    if (why) p->w = p->h = 0;
    return why;
}

void picture_draw(const picture *p, paper *on, box part) {
    box page = {0, 0, on->w, on->h}, c = box_cut(box_cut(part, page), on->clip);
    kit_bare(on, c);
    if (!p->w || box_empty(c)) return;
    int w = p->w, h = p->h, wide = (long long)w * on->h > (long long)h * on->w; /* wide: the width decides how big it can be */
    int dw = wide ? on->w : (int)((long long)w * on->h / h), dh = wide ? (int)((long long)h * on->w / w) : on->h;
    if (dw > MAGNIFY * w) dw = MAGNIFY * w, dh = MAGNIFY * h; /* a small picture is not blown up beyond that */
    if (dw < 1) dw = 1;
    if (dh < 1) dh = 1;
    int x0 = (on->w - dw) / 2, y0 = (on->h - dh) / 2;
    box at = box_cut(c, (box){x0, y0, dw, dh});
    for (int y = at.y; y < at.y + at.h; y++) { /* each dot is the mean of the part of the picture it covers */
        int a = (int)((long long)(y - y0) * h / dh), b = (int)((long long)(y - y0 + 1) * h / dh);
        uint8_t *to = on->px + (size_t)y * (size_t)on->stride;
        if (b <= a) b = a + 1;
        for (int x = at.x; x < at.x + at.w; x++) {
            int l = (int)((long long)(x - x0) * w / dw), r = (int)((long long)(x - x0 + 1) * w / dw);
            unsigned sum = 0;
            if (r <= l) r = l + 1;
            for (int j = a; j < b; j++) for (int i = l; i < r; i++) sum += p->grey[(size_t)j * (size_t)w + (size_t)i];
            to[x] = (uint8_t)(sum / (unsigned)((b - a) * (r - l)));
        }
    }
}
