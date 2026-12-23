/* smooth.c: drawings that exist only in black and white (the small ones, the house) have steps along every line that is not quite upright. The dots at a step become
 * grey, and so does a single dot that sticks out of a line or is missing in it. Straight edges stay sharp, thin lines and single dots (the squared paper) stay as they are. */
#include <string.h>
#include "kit.h"
enum { UP = 1, DOWN = 2, LEFT = 4, RIGHT = 8, UP_LEFT = 16, UP_RIGHT = 32, DOWN_LEFT = 64, DOWN_RIGHT = 128 };
static uint8_t grey[2][256]; /* of a dot that is white, black; by which of its eight neighbours are black */

static void learn(void) {
    for (int n = 0; n < 256; n++) {
        int sides = 2 * (!!(n & UP) + !!(n & DOWN) + !!(n & LEFT) + !!(n & RIGHT)), all = sides + !!(n & UP_LEFT) + !!(n & UP_RIGHT) + !!(n & DOWN_LEFT) + !!(n & DOWN_RIGHT);
        int v = !(n & UP) != !(n & DOWN), h = !(n & LEFT) != !(n & RIGHT); /* black on one side only */
        grey[0][n] = v && h && all >= 6 ? 0xAA : sides >= 6 ? 0x55 : 255;
        grey[1][n] = (v || h) && all >= 4 && all <= 6 && sides <= 4 ? 0x55 : 0;
    }
    grey[0][255] = 0x55;
}
void kit_smooth(const uint8_t *up, const uint8_t *at, const uint8_t *down, int x0, int x1, int w, uint8_t *to) {
    if (!grey[0][255]) learn();
    for (int x = x0; x < x1; x++) {
        if (x > 0 && x + 9 <= w && x + 8 <= x1) { /* nearly everywhere eight dots and all around them are the same */
            uint64_t a, b, c, l, r;
            memcpy(&a, up + x, 8), memcpy(&b, at + x, 8), memcpy(&c, down + x, 8), memcpy(&l, at + x - 1, 8), memcpy(&r, at + x + 1, 8);
            if (a == b && b == c && l == b && r == b && up[x - 1] == at[x] && down[x - 1] == at[x] && up[x + 8] == at[x] && down[x + 8] == at[x]) { memcpy(to + x, &b, 8), x += 7; continue; }
        }
        int l = x ? x - 1 : x, r = x + 1 < w ? x + 1 : x;
        int n = !up[x] * UP | !down[x] * DOWN | !at[l] * LEFT | !at[r] * RIGHT | !up[l] * UP_LEFT | !up[r] * UP_RIGHT | !down[l] * DOWN_LEFT | !down[r] * DOWN_RIGHT;
        to[x] = grey[!at[x]][n];
    }
}
