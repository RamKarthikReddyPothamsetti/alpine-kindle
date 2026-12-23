/* A window as dots against the same window drawn as plain black letters on white: for chance.py. All pictures are w x h, three bytes a dot; ink: one byte a dot, 1 = black (white in the dark). */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

typedef struct { int x, y, w, h; uint8_t r, g, b, signs; } line;
typedef struct { float shown, calm, far, lack, more; int ink; } answer;

static int off(const uint8_t *a, const uint8_t *b) { int m = 0; for (int c = 0; c < 3; c++) { const int d = abs(a[c] - b[c]); if (d > m) m = d; } return m; }
static int near(const uint8_t *a, int w, int h, int x, int y, int far) {      /* is one of them set within so many dots? */
    for (int v = y - far < 0 ? 0 : y - far; v <= y + far && v < h; v++) for (int u = x - far < 0 ? 0 : x - far; u <= x + far && u < w; u++) if (a[v * w + u]) return 1;
    return 0;
}
static int order(const void *a, const void *b) { return *(const int *)a - *(const int *)b; }

/* real: as it is. plain: black letters on white. bare: as it is, without letters. photo: 1 where a photo lies.
 * For each line: how much of its letters can be seen at all, how much of its ground is without an edge, how far it is painted from its ground, and of its ink: what is missing, what is too much. */
int truth_lines(const uint8_t *real, const uint8_t *plain, const uint8_t *bare, const uint8_t *photo, const uint8_t *ink, int w, int h, const line *l, int n, answer *to) {
    uint8_t *letter = (uint8_t *)malloc((size_t)w * h), *edge = (uint8_t *)calloc((size_t)w * h, 1);
    int *all = (int *)malloc(sizeof(int) * w * 400);
    if (!letter || !edge || !all) return -1;
    for (int i = 0; i < w * h; i++) letter[i] = plain[i * 3 + 1] < 128;
    for (int y = 1; y < h; y++) for (int x = 1; x < w; x++) { const uint8_t *q = bare + (y * w + x) * 3; edge[y * w + x] = off(q, q - 3) > 3 || off(q, q - w * 3) > 3; }
    for (int i = 0; i < n; i++) {
        const line p = l[i]; answer a = {0, 0, 0, 0, 0, 0}; int dots = 0, calm = 0, lack = 0, more = 0, shown = 0, k = 0;
        if (p.x < 0 || p.y < 0 || p.x + p.w > w || p.y + p.h > h || p.h > 400) { to[i] = a; continue; }
        for (int y = p.y; y < p.y + p.h; y++) for (int x = p.x; x < p.x + p.w; x++) {
            const int j = y * w + x, still = !near(edge, w, h, x, y, 3); if (photo[j]) goto next;
            dots++, calm += still;
            if (letter[j]) { const uint8_t *g = bare + j * 3, *q = real + j * 3; const int light = abs((q[0] - g[0]) * 54 + (q[1] - g[1]) * 183 + (q[2] - g[2]) * 19) / 256, colour = off(q, g) * 3 / 5; a.ink++, shown += off(q, g) > 3, lack += !near(ink, w, h, x, y, 1); if (k < w * 400) all[k++] = light > colour ? light : colour; }
            else if (ink[j] && still && !near(letter, w, h, x, y, 2)) more++;
        }
        if (a.ink) { qsort(all, k, sizeof *all, order); a.far = all[k / 2], a.shown = (float)shown / a.ink, a.calm = (float)calm / dots, a.lack = (float)lack / a.ink, a.more = (float)more / a.ink; }
next:   to[i] = a;
    }
    free(letter), free(edge), free(all);
    return 0;
}
