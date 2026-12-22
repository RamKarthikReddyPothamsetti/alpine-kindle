/* blur.c: the page beside an open sheet, slightly blurred and brought to the four greys the display can hold at rest. His pick is 2 dots of blur, which is the mean
 * of 5 x 5 dots, twice; then an even pattern of 4 x 4 dots. Plain loops over whole rows of 16 bits: the compiler makes NEON of them.
 * The squares of the paper are left out: blurred they become bands of loose dots (looked at, 22 Dec 2026). They are the only dots that stand alone.
 * The sums keep as many bits as fit into 16: white ends as WHITE, and with the pattern on top it is still below 65536. */
#include <string.h>
#ifdef __ARM_NEON
#include <arm_neon.h>
#endif
#include "inside.h"
/* Row y with every dot gone that has nothing but ground around it. */
static void without_squares(const paper *p, box c, int y, uint8_t *to) {
    const uint8_t *me = kit_at(p, y), *up = y > c.y ? me - p->stride : 0, *down = y + 1 < c.y + c.h ? me + p->stride : 0, ground = kit_now()->board;
    int w = p->w;
    memcpy(to, me, (size_t)w);
    int x = 1;
#ifdef __ARM_NEON /* the compiler does not find this one by itself; the same sum as below, 16 dots at once */
    if (up && down) for (uint8x16_t g = vdupq_n_u8(ground); x + 17 <= w; x += 16) {
#define OFF(q) veorq_u8(vld1q_u8(q), g)
        uint8x16_t near = vorrq_u8(vorrq_u8(vorrq_u8(OFF(up + x - 1), OFF(up + x)), vorrq_u8(OFF(up + x + 1), OFF(me + x - 1))), vorrq_u8(vorrq_u8(OFF(me + x + 1), OFF(down + x - 1)), vorrq_u8(OFF(down + x), OFF(down + x + 1))));
        vst1q_u8(to + x, vbslq_u8(vtstq_u8(near, near), vld1q_u8(me + x), g));
#undef OFF
    }
#endif
    if (up && down) for (; x < w - 1; x++) {
        int near = 0;
        for (int i = -1; i < 2; i++) near |= (up[x + i] ^ ground) | (down[x + i] ^ ground);
        if (!(near | (me[x - 1] ^ ground) | (me[x + 1] ^ ground))) to[x] = ground;
    }
    for (int at = 0; at < w; at += up && down && w > 1 ? w - 1 : 1) { /* at the edges: what is not there counts as ground */
        int near = 0;
        for (int x = at ? at - 1 : 0; x <= at + 1 && x < w; x++) near |= (up && up[x] != ground) | (x != at && me[x] != ground) | (down && down[x] != ground);
        if (!near) to[at] = ground;
    }
}
void kit_soften(paper *p) {
    enum { WIDE = 1448, N = 5, PAD = 4, WHITE = 25 * (255 * 25 >> 2), GREY = WHITE / 3 };
    static const uint8_t pattern[4][4] = {{0, 8, 2, 10}, {12, 4, 14, 6}, {3, 11, 1, 9}, {15, 7, 13, 5}};
    box c = kit_clip(p);
    int w = p->w;
    if (w > WIDE || w < 1 || c.h < 1) return;
    uint16_t once[N][WIDE + PAD], twice[N][WIDE], sum1[WIDE + PAD], sum2[WIDE], add[4][WIDE], mean[WIDE + PAD];
    uint8_t row[WIDE + 2 * PAD];
    for (int y = 0; y < 4; y++) for (int x = 0; x < w; x++) add[y][x] = (uint16_t)((2 * pattern[y][x & 3] + 1) * GREY / 32);
    memset(once, 0, sizeof once), memset(twice, 0, sizeof twice), memset(sum1, 0, sizeof sum1), memset(sum2, 0, sizeof sum2);
    for (int y = -PAD; y < c.h + PAD; y++) { /* beyond an edge its own row goes on */
        uint16_t *o = once[(y + PAD) % N], *t = twice[(y + PAD) % N];
        without_squares(p, c, c.y + (y < 0 ? 0 : y < c.h ? y : c.h - 1), row + PAD);
        memset(row, row[PAD], PAD), memset(row + PAD + w, row[PAD + w - 1], PAD);
        for (int x = 0; x < w + PAD; x++) {
            uint16_t now = (uint16_t)(row[x] + row[x + 1] + row[x + 2] + row[x + 3] + row[x + 4]);
            sum1[x] = (uint16_t)(sum1[x] + now - o[x]), o[x] = now, mean[x] = sum1[x] >> 2;
        }
        for (int x = 0; x < w; x++) {
            uint16_t now = (uint16_t)(mean[x] + mean[x + 1] + mean[x + 2] + mean[x + 3] + mean[x + 4]);
            sum2[x] = (uint16_t)(sum2[x] + now - t[x]), t[x] = now;
        }
        if (y < PAD) continue;
        int Y = c.y + y - PAD;
        uint8_t *to = kit_at(p, Y);
        const uint16_t *more = add[Y & 3];
        for (int x = 0; x < w; x++) {
            uint16_t v = (uint16_t)(sum2[x] + more[x]);
            to[x] = (uint8_t)((v >= GREY ? 85 : 0) + (v >= 2 * GREY ? 85 : 0) + (v >= 3 * GREY ? 85 : 0));
        }
    }
}
