/* smooth.c: drawings that exist only in black and white (the small ones, the house) have steps along every line that is not quite upright. The dots at a step become
 * grey, and so does a single dot that sticks out of a line or is missing in it. Straight edges stay sharp, thin lines and single dots (the squared paper) stay as they are. */
#include <string.h>
#include "inside.h"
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

/* A page that scrolls is black and white, and so is what stands round it, as a website is: then what moves under his finger is what stays, dot for dot. A grey would have
 * to go before the first step (he waits for that refresh), would be missing on the way, and would come back at the end. At the edge of a letter or a line a grey becomes
 * ink or ground, whichever is nearer: that keeps their weight. A plain grey, as a pale name has it, becomes every second dot; so do the squares of the dark paper, dots
 * of their own that lie four apart. The pattern hangs on the row of the page, so it goes along. Only those dots may ask whether they stand alone: at the first and the
 * last row of a strip the rows beside it are not known, and a pale dot of a letter would be black or white by where the strip happens to begin. */
static int faint(int v) { return v >= 0x2B && v < 0x80; }
/* The ground under chosen words is one dot in four: it is seen, and the words on it are read. Who paints one says where, and only for the painting that goes on. */
enum { MARKS = 64 };
static struct { box at[MARKS]; int n; } marks;
void kit_marked(box b) { if (marks.n < MARKS && !box_empty(b)) marks.at[marks.n++] = b; }
void kit_marks_none(void) { marks.n = 0; }
void kit_marks_down(int by) { for (int i = 0; i < marks.n; i++) marks.at[i].y += by; }
static int on_mark(const int *here, int n, int x) { for (int i = 0; i < n; i++) if (x >= marks.at[here[i]].x && x < marks.at[here[i]].x + marks.at[here[i]].w) return 1; return 0; }
void kit_pure(paper *p, box b, long from, box keep) {
    enum { LONGEST = 1472 };
    static uint8_t rows[2][LONGEST]; /* the row above and this one, as they were painted. Here 0 is the ground and 255 the ink */
    const uint8_t turned = kit_now()->board < 128 ? 0 : 255;
    b = box_cut(b, kit_clip(p));
    if (b.w > LONGEST) return;
    for (int y = b.y; y < b.y + b.h; y++) {
        uint8_t *at = kit_at(p, y) + b.x, *was = rows[y & 1];
        const uint8_t *up = rows[~y & 1], *down = y + 1 < b.y + b.h ? at + p->stride : 0;
        const long row = y + from;
        int here[MARKS], n = 0;
        for (int i = 0; i < marks.n; i++) if (y >= marks.at[i].y && y < marks.at[i].y + marks.at[i].h) here[n++] = i;
        for (int x = 0; x < b.w; x++) was[x] = at[x] ^ turned;
        for (int x = 0; x < b.w; x++) {
            uint64_t eight;
            if (x + 8 <= b.w) { /* nearly everywhere eight dots are black or white already */
                memcpy(&eight, was + x, 8);
                const uint64_t ink = eight >> 7 & 0x0101010101010101u;
                if ((ink << 8) - ink == eight) { x += 7; continue; }
            }
            if (!was[x] || was[x] == 255 || (y >= keep.y && y < keep.y + keep.h && b.x + x >= keep.x && b.x + x < keep.x + keep.w)) continue;
            int ink = was[x] >= 0x80;
            if (faint(was[x]) && n && on_mark(here, n, b.x + x)) ink = !(b.x + x & 1) && !(row & 1);
            else if (faint(was[x])) {
                const int l = x ? was[x - 1] : 0, r = x + 1 < b.w ? was[x + 1] : 0, u = y > b.y ? up[x] : 0, d = down ? down[x] ^ turned : 0;
                if ((faint(l) || faint(r)) && (faint(u) || faint(d))) ink = (b.x + x + row) & 1;
                else if (!turned && !(b.x + x & 3) && (l | r | u | d) < 0x2B) ink = ((b.x + x) / 4 + row / 4) & 1;
            }
            at[x] = (uint8_t)(ink ? ~turned : turned);
        }
    }
    marks.n = 0;
}
