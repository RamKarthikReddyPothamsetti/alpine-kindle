/* turn.c: a page that lies sideways, turned into the dots of the glass. He turns the Kindle a quarter to the left, so the top of the page is the right edge of the
 * glass: the dot (x, y) of the page is the dot (WIRE_W - 1 - y, x) of the glass, as touch.h (`side`) counts his fingers.
 * 1.5 million dots on a slow core, 7 times a second while a paper moves: eight times eight at once, and by squares of 64, so that both sides stay in the cache. This core does not guess
 * that the next rows are wanted, for they lie 1456 bytes apart: it is told, one step ahead. */
#include "ink.h"
#ifdef __ARM_NEON
#include <arm_neon.h>
#endif
enum { N = 8, TILE = 64 };
_Static_assert(WIRE_W % N == 0 && WIRE_H % N == 0, "whole squares only");

/* N rows of the page become N columns of the glass, the last row first. */
static void square(const uint8_t *from, uint8_t *to) {
#ifdef __ARM_NEON
    uint8x8_t r[N];
    for (int i = 0; i < N; i++) r[i] = vld1_u8(from + (N - 1 - i) * WIRE_TURNED_STRIDE);
    for (int i = 0; i < N; i += 2) { uint8x8x2_t t = vtrn_u8(r[i], r[i + 1]); r[i] = t.val[0], r[i + 1] = t.val[1]; }
    for (int i = 0; i < N; i += i % 4 == 1 ? 3 : 1) {
        uint16x4x2_t t = vtrn_u16(vreinterpret_u16_u8(r[i]), vreinterpret_u16_u8(r[i + 2]));
        r[i] = vreinterpret_u8_u16(t.val[0]), r[i + 2] = vreinterpret_u8_u16(t.val[1]);
    }
    for (int i = 0; i < N / 2; i++) {
        uint32x2x2_t t = vtrn_u32(vreinterpret_u32_u8(r[i]), vreinterpret_u32_u8(r[i + 4]));
        r[i] = vreinterpret_u8_u32(t.val[0]), r[i + 4] = vreinterpret_u8_u32(t.val[1]);
    }
    for (int i = 0; i < N; i++) vst1_u8(to + i * WIRE_STRIDE, r[i]);
#else
    for (int y = 0; y < N; y++) for (int x = 0; x < N; x++) to[y * WIRE_STRIDE + x] = from[(N - 1 - x) * WIRE_TURNED_STRIDE + y];
#endif
}
static int least(int a, int b) { return a < b ? a : b; }
box turn_page(const uint8_t *page, uint8_t *glass, box b) {
    int x0 = b.x / N * N, y0 = b.y / N * N, x1 = b.x + b.w, y1 = b.y + b.h;
    for (int ty = y0; ty < y1; ty += TILE) for (int tx = x0; tx < x1; tx += TILE)
        for (int y = ty; y < least(ty + TILE, y1); y += N) {
            const uint8_t *ahead = page + (long)(y + N < y1 ? y + N : y) * WIRE_TURNED_STRIDE + tx;
            for (int i = 0; i < N; i++, ahead += WIRE_TURNED_STRIDE) __builtin_prefetch(ahead), __builtin_prefetch(ahead + 32); /* 32: a line of its cache */
            for (int x = tx; x < least(tx + TILE, x1); x += N) square(page + (long)y * WIRE_TURNED_STRIDE + x, glass + (long)x * WIRE_STRIDE + WIRE_W - N - y);
        }
    return (box){WIRE_W - b.y - b.h, b.x, b.h, b.w};
}
