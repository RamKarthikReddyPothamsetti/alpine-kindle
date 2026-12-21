/* shot.h: save an 8-bit greyscale screen buffer as a greyscale PNG file, with no zlib dependency.
 *
 * The Kindle (32-bit ARM, static musl) and the Mac simulator share this header. It chooses bit depth 1 when
 * every dot is 0x00 or 0xFF and bit depth 4 otherwise (level = (v + 8) / 17), filters each row with None or
 * Up, compresses with a small fixed-Huffman LZ77 deflate encoder (stored blocks when a block would grow),
 * and writes atomically via a hidden temp file in the destination folder (fsync, close, rename).
 *
 * Interface:
 *   static int shot_png(const uint8_t *dots, int pitch, int w, int h, const char *path)
 * Returns 0 on success, or -1 on any failure while leaving no temp or output file behind.
 *
 * No mutable globals; heap usage is ~330 KB plus 3 packed rows (always under 2 MB), freed on every path. */
#ifndef SHOT_H
#define SHOT_H
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

enum {
    SHOT_WIN = 32768,            /* max LZ77 lookback distance (32 KB) */
    SHOT_BLK = 32768,            /* uncompressed bytes per deflate block (<= 65535 for stored fallback) */
    SHOT_HBITS = 14,             /* 16K hash buckets: ~2 entries/bucket on random data */
    SHOT_HSIZE = 1 << SHOT_HBITS,
    SHOT_CHAIN = 32,             /* max hash-chain probes per position */
    SHOT_IDAT = 32768,           /* IDAT chunk payload buffer */
    SHOT_MAX_ROW = 1 << 19       /* caps 3 packed rows at 1.5 MB so total heap stays under 2 MB */
};

/* ---- CRC-32, Adler-32 and PNG chunk framing --------------------------------------------------------------- */

/* Nibble table for IEEE CRC-32 (reflected polynomial 0xEDB88320): compact in a header, fast enough for PNGs. */
static const uint32_t shot_crc_tab[16] = {
    0x00000000u, 0x1DB71064u, 0x3B6E20C8u, 0x26D930ACu,
    0x76DC4190u, 0x6B6B51F4u, 0x4DB26158u, 0x5005713Cu,
    0xEDB88320u, 0xF00F9344u, 0xD6D6A3E8u, 0xCB61B38Cu,
    0x9B64C2B0u, 0x86D3D2D4u, 0xA00AE278u, 0xBDBDF21Cu
};

static uint32_t shot_crc32(uint32_t crc, const uint8_t *buf, size_t len) {
    crc = ~crc;
    for (size_t i = 0; i < len; i++) {
        crc ^= buf[i];
        crc = (crc >> 4) ^ shot_crc_tab[crc & 15u];
        crc = (crc >> 4) ^ shot_crc_tab[crc & 15u];
    }
    return ~crc;
}

static uint32_t shot_adler32(uint32_t adler, const uint8_t *buf, size_t len) {
    uint32_t s1 = adler & 0xFFFFu, s2 = adler >> 16;
    while (len > 0) {
        size_t n = len > 5552u ? 5552u : len; /* 5552 is the largest run that cannot overflow uint32_t s2 */
        len -= n;
        while (n--) s1 += *buf++, s2 += s1;
        s1 %= 65521u, s2 %= 65521u;
    }
    return (s2 << 16) | s1;
}

static void shot_be32(uint8_t p[4], uint32_t v) {
    p[0] = (uint8_t)(v >> 24), p[1] = (uint8_t)(v >> 16), p[2] = (uint8_t)(v >> 8), p[3] = (uint8_t)v;
}

static int shot_write_all(int fd, const uint8_t *buf, size_t len) {
    while (len > 0) {
        ssize_t n = write(fd, buf, len);
        if (n < 0) {
            if (errno == EINTR) continue;
            return -1;
        }
        if (n == 0) return -1;
        buf += (size_t)n, len -= (size_t)n;
    }
    return 0;
}

static int shot_write_chunk(int fd, const char tag[4], const uint8_t *data, size_t len) {
    uint8_t hdr[8], tail[4];
    shot_be32(hdr, (uint32_t)len);
    memcpy(hdr + 4, tag, 4);
    uint32_t crc = shot_crc32(0, hdr + 4, 4);
    if (len) crc = shot_crc32(crc, data, len);
    shot_be32(tail, crc);
    if (shot_write_all(fd, hdr, 8) < 0) return -1;
    if (len && shot_write_all(fd, data, len) < 0) return -1;
    return shot_write_all(fd, tail, 4);
}

/* ---- fixed-Huffman bit packing (RFC 1951) ----------------------------------------------------------------- */

static const uint8_t shot_rev4[16] = {0, 8, 4, 12, 2, 10, 6, 14, 1, 9, 5, 13, 3, 11, 7, 15};

typedef struct {
    uint8_t *buf;
    size_t len;
    uint32_t bitbuf;
    int bitcnt;
} shot_bits;

static void shot_put_bits(shot_bits *b, uint32_t v, int n) {
    b->bitbuf |= v << b->bitcnt;
    b->bitcnt += n;
    while (b->bitcnt >= 8) {
        b->buf[b->len++] = (uint8_t)b->bitbuf;
        b->bitbuf >>= 8;
        b->bitcnt -= 8;
    }
}

/* Highest set bit index for v in 1..65535. */
static int shot_msb(uint32_t v) {
    int r = 0;
    if (v >> 8) v >>= 8, r += 8;
    if (v >> 4) v >>= 4, r += 4;
    if (v >> 2) v >>= 2, r += 2;
    return r + (int)(v >> 1);
}

/* Huffman codes go MSB-first into an LSB-first bitstream, so each code is bit-reversed before emission. */
static void shot_emit_lit(shot_bits *b, uint8_t lit) {
    if (lit < 144u) {
        uint32_t c = (uint32_t)lit + 0x30u;
        shot_put_bits(b, ((uint32_t)shot_rev4[c & 15u] << 4) | shot_rev4[c >> 4], 8);
    } else {
        uint32_t c = (uint32_t)lit + 0x100u; /* 0x190..0x1FF */
        shot_put_bits(b, ((uint32_t)shot_rev4[c & 15u] << 5) | ((uint32_t)shot_rev4[(c >> 4) & 15u] << 1) | (c >> 8), 9);
    }
}

static void shot_emit_sym(shot_bits *b, int sym) {
    if (sym < 280) {
        uint32_t c = (uint32_t)(sym - 256); /* 7-bit code 0x00..0x17 */
        shot_put_bits(b, ((uint32_t)shot_rev4[c & 15u] << 3) | (uint32_t)(shot_rev4[c >> 4] >> 1), 7);
    } else {
        uint32_t c = (uint32_t)(sym - 280 + 0xC0); /* 8-bit code 0xC0..0xC5 */
        shot_put_bits(b, ((uint32_t)shot_rev4[c & 15u] << 4) | shot_rev4[c >> 4], 8);
    }
}

static void shot_emit_match(shot_bits *b, int len, int dist) {
    if (len == 258) {
        shot_emit_sym(b, 285);
    } else if (len <= 10) {
        shot_emit_sym(b, 254 + len);
    } else {
        uint32_t v = (uint32_t)(len - 3);
        int msb = shot_msb(v), ext = msb - 2;
        shot_emit_sym(b, 257 + ((msb - 1) << 2) + (int)((v >> ext) & 3u));
        shot_put_bits(b, v & ((1u << ext) - 1u), ext);
    }
    uint32_t d = (uint32_t)(dist - 1);
    if (d < 4u) {
        shot_put_bits(b, (uint32_t)shot_rev4[d] << 1, 5);
    } else {
        int msb = shot_msb(d), ext = msb - 1;
        uint32_t dc = (uint32_t)((msb << 1) + (int)((d >> ext) & 1u));
        shot_put_bits(b, ((uint32_t)shot_rev4[dc & 15u] << 1) | (dc >> 4), 5);
        shot_put_bits(b, d & ((1u << ext) - 1u), ext);
    }
}

/* ---- streaming LZ77 + deflate encoder --------------------------------------------------------------------- */

typedef struct {
    int fd;
    uint32_t adler;
    uint32_t base;                   /* stream pos of win[0]; starts at SHOT_WIN so 0 always means empty */
    uint32_t blk_start, blk_end;     /* current uncompressed block in win[blk_start .. blk_end - 1] */
    uint32_t bitbuf;                 /* carried partial byte across deflate blocks */
    int bitcnt;
    size_t idat_len;
    uint8_t win[SHOT_WIN + SHOT_BLK];
    uint32_t head[SHOT_HSIZE];
    uint32_t prev[SHOT_WIN];
    uint8_t blk_buf[40960];          /* fixed Huffman worst case for 32 KB is 36880 bytes */
    uint8_t idat_buf[SHOT_IDAT];
} shot_enc;

static int shot_idat_flush(shot_enc *z) {
    if (!z->idat_len) return 0;
    int r = shot_write_chunk(z->fd, "IDAT", z->idat_buf, z->idat_len);
    z->idat_len = 0;
    return r;
}

static int shot_idat_put(shot_enc *z, const uint8_t *data, size_t len) {
    while (len > 0) {
        size_t take = SHOT_IDAT - z->idat_len;
        if (take > len) take = len;
        memcpy(z->idat_buf + z->idat_len, data, take);
        z->idat_len += take;
        data += take, len -= take;
        if (z->idat_len == SHOT_IDAT && shot_idat_flush(z) < 0) return -1;
    }
    return 0;
}

static uint32_t shot_hash3(const uint8_t *p) {
    uint32_t v = ((uint32_t)p[0] << 16) | ((uint32_t)p[1] << 8) | p[2];
    return (v * 2654435761u) >> (32 - SHOT_HBITS);
}

static void shot_insert(shot_enc *z, uint32_t i) {
    uint32_t pos = z->base + i, h = shot_hash3(z->win + i);
    z->prev[pos & (SHOT_WIN - 1u)] = z->head[h];
    z->head[h] = pos;
}

/* Finds a match at win[i] strictly longer than min_len (at most max_len), then inserts i into the hash table. */
static int shot_match(shot_enc *z, uint32_t i, uint32_t max_len, int min_len, int *best_dist) {
    uint32_t pos = z->base + i, h = shot_hash3(z->win + i);
    uint32_t cand = z->head[h];
    int best = min_len, found = 0;
    if (max_len > (uint32_t)best) {
        const uint8_t *cur = z->win + i;
        uint8_t c0 = cur[0], c1 = cur[1], cb = cur[best];
        for (int step = 0; cand && step < SHOT_CHAIN; step++) {
            uint32_t dist = pos - cand;
            if (dist > SHOT_WIN) break;
            const uint8_t *ref = z->win + (i - dist);
            if (ref[best] == cb && ref[0] == c0 && ref[1] == c1) {
                uint32_t m = 2;
                while (m < max_len && ref[m] == cur[m]) m++;
                if ((int)m > best) {
                    best = (int)m, *best_dist = (int)dist, found = 1;
                    if (m == max_len) break;
                    cb = cur[best];
                }
            }
            if (dist == SHOT_WIN) break; /* older chain nodes exceed 32 KB and prev[cand & mask] aliases pos */
            cand = z->prev[cand & (SHOT_WIN - 1u)];
        }
    }
    z->prev[pos & (SHOT_WIN - 1u)] = z->head[h];
    z->head[h] = pos;
    return found ? best : 0;
}

/* Compresses win[blk_start .. blk_end - 1] as fixed Huffman, falling back to a stored block if it would grow. */
static int shot_flush_block(shot_enc *z, int final) {
    uint32_t raw_len = z->blk_end - z->blk_start;
    shot_bits blk = {z->blk_buf, 0, z->bitbuf, z->bitcnt};
    shot_put_bits(&blk, (uint32_t)(final ? 3u : 2u), 3); /* BFINAL + BTYPE=01 (fixed Huffman) */

    int have_prev = 0, prev_len = 0, prev_dist = 0;
    uint32_t i = z->blk_start;
    while (i < z->blk_end) {
        int mlen = 0, mdist = 0;
        uint32_t max_len = z->blk_end - i;
        if (max_len > 258u) max_len = 258u;
        if (max_len >= 3u) mlen = shot_match(z, i, max_len, have_prev ? prev_len : 2, &mdist);
        if (mlen == 3 && mdist > 4096) mlen = 0; /* distant 3-byte match costs as much as 3 literals */

        if (have_prev && mlen <= prev_len) {
            shot_emit_match(&blk, prev_len, prev_dist);
            uint32_t end = (i - 1u) + (uint32_t)prev_len;
            if (prev_len <= 32)
                for (uint32_t j = i + 1u; j < end && j + 2u < z->blk_end; j++) shot_insert(z, j);
            i = end, have_prev = 0;
        } else {
            if (have_prev) shot_emit_lit(&blk, z->win[i - 1u]);
            if (mlen >= 3) {
                if (mlen >= 32 || i + 1u >= z->blk_end) {
                    shot_emit_match(&blk, mlen, mdist);
                    uint32_t end = i + (uint32_t)mlen;
                    if (mlen <= 32)
                        for (uint32_t j = i + 1u; j < end && j + 2u < z->blk_end; j++) shot_insert(z, j);
                    i = end, have_prev = 0;
                } else {
                    have_prev = 1, prev_len = mlen, prev_dist = mdist, i++;
                }
            } else {
                shot_emit_lit(&blk, z->win[i]);
                i++, have_prev = 0;
            }
        }
    }
    if (have_prev) shot_emit_match(&blk, prev_len, prev_dist);
    shot_emit_sym(&blk, 256); /* end of block */

    size_t fixed_bits = blk.len * 8u + (size_t)blk.bitcnt;
    size_t fixed_cmp = final ? ((fixed_bits + 7u) & ~(size_t)7u) : fixed_bits;
    size_t stored_bits = ((size_t)((z->bitcnt + 10) >> 3) + 4u + raw_len) * 8u;
    if (fixed_cmp < stored_bits) {
        if (blk.len && shot_idat_put(z, blk.buf, blk.len) < 0) return -1;
        z->bitbuf = blk.bitbuf, z->bitcnt = blk.bitcnt;
    } else {
        uint8_t shdr[6];
        shot_bits sb = {shdr, 0, z->bitbuf, z->bitcnt};
        shot_put_bits(&sb, (uint32_t)(final ? 1u : 0u), 3); /* BFINAL + BTYPE=00 (stored) */
        if (sb.bitcnt) sb.buf[sb.len++] = (uint8_t)sb.bitbuf, sb.bitbuf = 0, sb.bitcnt = 0;
        uint16_t l16 = (uint16_t)raw_len, n16 = (uint16_t)(~l16);
        sb.buf[sb.len++] = (uint8_t)l16, sb.buf[sb.len++] = (uint8_t)(l16 >> 8);
        sb.buf[sb.len++] = (uint8_t)n16, sb.buf[sb.len++] = (uint8_t)(n16 >> 8);
        if (shot_idat_put(z, shdr, sb.len) < 0) return -1;
        if (shot_idat_put(z, z->win + z->blk_start, raw_len) < 0) return -1;
        z->bitbuf = 0, z->bitcnt = 0;
    }

    if (!final) {
        if (z->blk_start == 0) {
            z->blk_start = SHOT_WIN, z->blk_end = SHOT_WIN;
        } else {
            memcpy(z->win, z->win + SHOT_WIN, SHOT_WIN);
            z->base += SHOT_WIN;
            z->blk_start = SHOT_WIN, z->blk_end = SHOT_WIN;
            if (z->base >= 0xF0000000u) memset(z->head, 0, sizeof z->head), z->base = SHOT_WIN;
        }
    }
    return 0;
}

static int shot_feed(shot_enc *z, const uint8_t *data, size_t len) {
    while (len > 0) {
        uint32_t cap = z->blk_start + SHOT_BLK;
        if (z->blk_end == cap) {
            if (shot_flush_block(z, 0) < 0) return -1;
            cap = z->blk_start + SHOT_BLK;
        }
        uint32_t take = cap - z->blk_end;
        if ((size_t)take > len) take = (uint32_t)len;
        memcpy(z->win + z->blk_end, data, take);
        z->blk_end += take;
        z->adler = shot_adler32(z->adler, data, take);
        data += take, len -= take;
    }
    return 0;
}

/* ---- pixel packing, row filtering and public entry point -------------------------------------------------- */

static int shot_is_1bit(const uint8_t *dots, int pitch, int w, int h) {
    for (int y = 0; y < h; y++) {
        const uint8_t *row = dots + (size_t)y * (size_t)pitch;
        uint32_t non_bw = 0;
        for (int x = 0; x < w; x++) non_bw |= (uint8_t)(row[x] + 1u); /* 0x00 -> 1, 0xFF -> 0; bits 1..7 set iff grey */
        if (non_bw & 0xFEu) return 0;
    }
    return 1;
}

static void shot_pack_1(const uint8_t *src, uint8_t *dst, int w) {
    int x = 0;
    for (; x + 8 <= w; x += 8) {
        const uint8_t *s = src + x;
        *dst++ = (uint8_t)((s[0] & 0x80u) | (s[1] & 0x40u) | (s[2] & 0x20u) | (s[3] & 0x10u) |
                           (s[4] & 0x08u) | (s[5] & 0x04u) | (s[6] & 0x02u) | (s[7] & 0x01u));
    }
    if (x < w) {
        uint8_t b = 0;
        for (int k = 0; x + k < w; k++)
            if (src[x + k]) b |= (uint8_t)(0x80u >> k);
        *dst = b;
    }
}

static void shot_pack_4(const uint8_t *src, uint8_t *dst, int w) {
    int x = 0;
    for (; x + 2 <= w; x += 2) {
        uint32_t a = ((uint32_t)src[x] + 8u) / 17u, b = ((uint32_t)src[x + 1] + 8u) / 17u;
        *dst++ = (uint8_t)((a << 4) | b);
    }
    if (x < w) *dst = (uint8_t)((((uint32_t)src[x] + 8u) / 17u) << 4);
}

/* Opens a hidden temp file ".shot-XXXX.tmp" in the same directory as path. */
static int shot_open_tmp(const char *path, char **out_tmp) {
    const char *slash = strrchr(path, '/');
    size_t dir_len = slash ? (size_t)(slash - path + 1) : 0;
    char *tmp = (char *)malloc(dir_len + 20u);
    if (!tmp) return -1;
    uint32_t seed = 2166136261u ^ (uint32_t)getpid();
    for (const char *p = path; *p; p++) seed = (seed ^ (uint8_t)*p) * 16777619u;
    seed ^= seed >> 16;
    for (uint32_t attempt = 0; attempt < 64u; attempt++) {
        uint16_t tag = (uint16_t)((seed + attempt * 40503u) & 0xFFFFu);
        if (dir_len) memcpy(tmp, path, dir_len);
        snprintf(tmp + dir_len, 20u, ".shot-%04x.tmp", (unsigned)tag);
        int fd = open(tmp, O_WRONLY | O_CREAT | O_EXCL, 0644);
        if (fd >= 0) { *out_tmp = tmp; return fd; }
        if (errno != EEXIST) break;
    }
    free(tmp);
    return -1;
}

static int shot_png(const uint8_t *dots, int pitch, int w, int h, const char *path) {
    if (!dots || !path || !path[0] || w <= 0 || h <= 0 || pitch < w) return -1;
    size_t plen = strlen(path);
    if (path[plen - 1] == '/') return -1;

    int depth = shot_is_1bit(dots, pitch, w, h) ? 1 : 4;
    size_t row_bytes = depth == 1 ? ((size_t)w + 7u) >> 3 : ((size_t)w + 1u) >> 1;
    if (row_bytes > SHOT_MAX_ROW) return -1;

    char *tmp_path = NULL;
    shot_enc *z = NULL;
    uint8_t *rows = NULL;
    int fd = shot_open_tmp(path, &tmp_path);
    int tmp_created = fd >= 0, err = -1;
    if (fd < 0) goto done;

    z = (shot_enc *)malloc(sizeof *z);
    rows = (uint8_t *)malloc(row_bytes * 3u);
    if (!z || !rows) goto done;
    z->fd = fd, z->adler = 1u, z->base = SHOT_WIN, z->blk_start = 0, z->blk_end = 0;
    z->bitbuf = 0, z->bitcnt = 0, z->idat_len = 0;
    memset(z->head, 0, sizeof z->head);

    static const uint8_t shot_sig[8] = {0x89, 'P', 'N', 'G', 0x0D, 0x0A, 0x1A, 0x0A};
    if (shot_write_all(fd, shot_sig, 8) < 0) goto done;

    uint8_t ihdr[13];
    shot_be32(ihdr, (uint32_t)w);
    shot_be32(ihdr + 4, (uint32_t)h);
    ihdr[8] = (uint8_t)depth, ihdr[9] = 0, ihdr[10] = 0, ihdr[11] = 0, ihdr[12] = 0;
    if (shot_write_chunk(fd, "IHDR", ihdr, 13) < 0) goto done;

    static const uint8_t shot_zhdr[2] = {0x78, 0x01}; /* DEFLATE, 32 KB window, FCHECK valid */
    if (shot_idat_put(z, shot_zhdr, 2) < 0) goto done;

    uint8_t *prev = rows, *cur = rows + row_bytes, *up = rows + row_bytes * 2u;
    for (int y = 0; y < h; y++) {
        const uint8_t *src = dots + (size_t)y * (size_t)pitch;
        if (depth == 1) shot_pack_1(src, cur, w);
        else shot_pack_4(src, cur, w);

        uint8_t ftype = 0;
        const uint8_t *payload = cur;
        if (y > 0) {
            /* Standard PNG heuristic: pick Up when its sum of |signed byte| is smaller than None's. */
            uint32_t s0 = 0, s2 = 0;
            for (size_t x = 0; x < row_bytes; x++) {
                uint8_t a = cur[x], d = (uint8_t)(a - prev[x]);
                up[x] = d;
                s0 += a < 128u ? a : 256u - a;
                s2 += d < 128u ? d : 256u - d;
            }
            if (s2 < s0) ftype = 2, payload = up;
        }
        if (shot_feed(z, &ftype, 1) < 0 || shot_feed(z, payload, row_bytes) < 0) goto done;
        uint8_t *sw = prev;
        prev = cur, cur = sw;
    }

    if (shot_flush_block(z, 1) < 0) goto done;
    if (z->bitcnt) {
        uint8_t tail_byte = (uint8_t)z->bitbuf;
        if (shot_idat_put(z, &tail_byte, 1) < 0) goto done;
    }
    uint8_t adler_be[4];
    shot_be32(adler_be, z->adler);
    if (shot_idat_put(z, adler_be, 4) < 0 || shot_idat_flush(z) < 0) goto done;
    if (shot_write_chunk(fd, "IEND", NULL, 0) < 0) goto done;

    while (fsync(fd) < 0) {
        if (errno == EINTR) continue;
        goto done;
    }
    int cr = close(fd);
    fd = -1;
    if (cr < 0) goto done;
    if (rename(tmp_path, path) < 0) goto done;
    tmp_created = 0, err = 0;

done:
    if (fd >= 0) close(fd);
    if (tmp_created) unlink(tmp_path);
    free(rows);
    free(z);
    free(tmp_path);
    return err;
}

#endif /* SHOT_H */
