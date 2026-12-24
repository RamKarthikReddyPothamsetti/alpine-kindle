/* dots: a grey picture of a film becomes black and white dots, a quarter of them for each picture (DESIGN.md: "From colours to dots"). A library for dots.py.
 *   dots_new()     for a film of w x h dots. fields: 4, they take turns, or 1, all dots every time
 *   dots_take()    the next picture, one byte a dot, `ms` after the last one
 *   dots_field()   the dots of one field of it, packed against the last ones of that field
 * A film has one rule. Nothing here knows which film it is. */
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

enum { N = 64, Q = 6, C = 8, PARTS = 32 };                                /* Q: `calm` has so many bits behind the point; C: a cell is so many dots wide and high; PARTS: at most so many in a picture */
static const double FADE_MS = 280, PROOF_MS = 250;
/* Sections of a filmed picture. Tried on ten scenes of two films and five moving clips: how much of the film is still to be seen, how near it stays to the film, how many dots turn.
 * EDGE: a step of so many shades is an edge, and ends a section. NEARER: the sections move so much towards each other. FAINT, MOST: what differs by s shades is made FAINT / s
 * times stronger, but 1 to MOST times. GRAIN: below it is noise. BARE, FULL: a section with less than BARE in it stays as it is (black stays black), from FULL on it moves all the way. */
static const float EDGE = 60, NEARER = .15f, FAINT = 22, MOST = 3, GRAIN = 5, BARE = 5, FULL = 20, DRAWN = .9f, WIDE = 1.5f; /* DRAWN: the same for what is drawn. WIDE: so many times its spread lies what differs on both sides, and must have room up to white and down to black */
enum { AS_FILMED, AUTO };                                                /* way */
static const int FX[4] = {0, 1, 1, 0}, FY[4] = {0, 1, 0, 1};             /* where in a square of 2 x 2 dots a field lies: opposite corners first */

typedef struct { double lo, hi, bend; } curve;                           /* from the film's shades to ours */
typedef struct { int ground, cells, dark; curve how; } part;             /* a part of the picture. ground: it is drawn on an even ground, else filmed; dark: that ground is */
typedef struct {
    int w, h, fields, bw, bh, gw, gh, cells, size;                       /* bw, bh: in squares of 4; gw, gh: in cells; size: bytes of a field */
    uint16_t *calm;                                                      /* the film without its grain */
    uint8_t *tone, *from, *last;                                         /* as bright as it will be; the picture it fades from; the dots of each field as sent */
    float *moves, *weight, *near;
    uint8_t *mean, *range, *looks;                                       /* each cell: how light, from its darkest to its lightest dot; FLAT, SHARP or SOFT */
    uint8_t *waiting;                                                    /* it is in the queue */
    uint8_t *piece;                                                      /* a ground may lie there in pieces: which one */
    uint8_t *of, *was, *shade, *mark;                                    /* the part it belongs to, and did; the shade of its ground there */
    float *waits;                                                        /* ms that a dark ground has been seen there and is not turned yet */
    int *queue;
    float *base, *gain, *shift, *t1, *t2, *rows[3];                      /* each cell: how light it is around it; what differs from that is made so much stronger; the surroundings move by so much */
    part parts[PARTS], old[PARTS]; int many;                             /* 0: all that is in no other part, filmed */
    double fade;
    int hist[64], begun, grounds;                                        /* grounds: how many parts have one */
} dots;

/* ---- the pattern: blue noise by "void and cluster" (Ulichney 1993). Any part of it, at any shade, is spread evenly ---- */
static uint8_t noise[N * N];
static void put(double *e, const double *g, int p, double sign) {
    for (int y = 0; y < N; y++) for (int x = 0; x < N; x++) e[y * N + x] += sign * g[(y - p / N + N) % N * N + (x - p % N + N) % N];
}
static int most(const double *e, const uint8_t *on, int of, double sign) {
    int best = -1;
    for (int p = 0; p < N * N; p++) if (on[p] == of && (best < 0 || sign * e[p] > sign * e[best])) best = p;
    return best;
}
static void noise_make(void) {
    static double e[N * N], e0[N * N], g[N * N];
    static uint8_t on[N * N], on0[N * N];
    const int first = N * N / 10;
    if (noise[0] | noise[1] | noise[2]) return;
    for (int y = 0; y < N; y++) for (int x = 0; x < N; x++) {
        int dx = x < N / 2 ? x : N - x, dy = y < N / 2 ? y : N - y;
        g[y * N + x] = exp(-(dx * dx + dy * dy) / 4.5);
    }
    unsigned seed = 1;
    for (int k = 0; k < first;) { seed = seed * 1103515245u + 12345u; int p = (int)(seed >> 8) % (N * N); if (!on[p]) on[p] = 1, k++, put(e, g, p, 1); }
    for (int cluster, gap;; ) {
        cluster = most(e, on, 1, 1), on[cluster] = 0, put(e, g, cluster, -1);
        gap = most(e, on, 0, -1), on[gap] = 1, put(e, g, gap, 1);
        if (gap == cluster) break;
    }
    memcpy(e0, e, sizeof e), memcpy(on0, on, sizeof on);
    for (int r = first - 1; r >= 0; r--) { int p = most(e, on, 1, 1); on[p] = 0, put(e, g, p, -1), noise[p] = (uint8_t)((r * 255 + 127) / (N * N)); }
    memcpy(e, e0, sizeof e), memcpy(on, on0, sizeof on);
    for (int r = first; r < N * N; r++) { int p = most(e, on, 0, -1); on[p] = 1, put(e, g, p, 1), noise[p] = (uint8_t)((r * 255 + 127) / (N * N)); }
}

void dots_free(dots *d) {
    if (!d) return;
    void *all[] = {d->calm, d->tone, d->from, d->last, d->moves, d->weight, d->near, d->mean, d->range, d->looks, d->of, d->was, d->shade, d->mark, d->piece, d->waiting, d->waits, d->queue, d->base, d->gain, d->shift, d->t1, d->t2, d->rows[0], d->rows[1], d->rows[2], d};
    for (unsigned i = 0; i < sizeof all / sizeof *all; i++) free(all[i]);
}
int dots_size(const dots *d) { return d->size; }
dots *dots_new(int w, int h, int fields) {
    if (w < 16 || h < 16 || w % 16 || h % 2 || w > 4096 || h > 4096 || (fields != 1 && fields != 4)) return 0;
    dots *d = calloc(1, sizeof *d);
    if (!d) return 0;
    size_t n = (size_t)w * (size_t)h;
    d->w = w, d->h = h, d->fields = fields, d->bw = w / 4, d->bh = (h + 3) / 4, d->gw = w / C, d->gh = (h + C - 1) / C, d->cells = d->gw * d->gh, d->size = w / 8 * h / fields;
    size_t b = (size_t)(d->bw * d->bh), c = (size_t)d->cells;
    int ok = (d->calm = calloc(n, 2)) && (d->tone = calloc(n, 1)) && (d->from = calloc(n, 1)) && (d->last = calloc((size_t)d->size, (size_t)fields)) && (d->moves = calloc(b, 4)) && (d->weight = calloc(b, 4))
        && (d->near = calloc((size_t)w, 4)) && (d->mean = calloc(c, 1)) && (d->range = calloc(c, 1)) && (d->looks = calloc(c, 1)) && (d->of = calloc(c, 1)) && (d->was = calloc(c, 1)) && (d->shade = calloc(c, 1)) && (d->mark = calloc(c, 1)) && (d->piece = calloc(c, 1)) && (d->waiting = calloc(c, 1)) && (d->waits = calloc(c, 4)) && (d->queue = calloc(c, sizeof(int)))
        && (d->base = calloc(c, 4)) && (d->gain = calloc(c, 4)) && (d->shift = calloc(c, 4)) && (d->t1 = calloc(c, 4)) && (d->t2 = calloc(c, 4));
    for (int i = 0; i < 3; i++) ok = ok && (d->rows[i] = calloc((size_t)w, 4));
    if (!ok) { dots_free(d); return 0; }
    d->many = 1, d->parts[0].how = (curve){0, 255, 1};
    noise_make();
    return d;
}

/* ---- 1: calm. A square follows the film as fast as its dots move together; dots that dance alone are grain ---- */
static void calm(dots *d, const uint8_t *in, double ms, int at_once) {
    const int w = d->w, h = d->h;
    if (at_once) { for (int i = 0; i < w * h; i++) d->calm[i] = (uint16_t)(in[i] << Q); return; }
    for (int by = 0; by < d->bh; by++) {
        int sum[1024] = {0}, rows = h - by * 4 < 4 ? h - by * 4 : 4;
        for (int y = by * 4; y < by * 4 + rows; y++) {
            const uint8_t *a = in + y * w;
            const uint16_t *c = d->calm + y * w;
            for (int bx = 0; bx < d->bw; bx++) for (int k = 0; k < 4; k++) sum[bx] += (a[bx * 4 + k] << Q) - c[bx * 4 + k];
        }
        for (int bx = 0; bx < d->bw; bx++) { float m = (float)sum[bx] / (float)(rows * 4 << Q); d->moves[by * d->bw + bx] = m * m; }
    }
    const float slow = (float)fmin(1, .06 * ms / 47.6);                  /* 11 steps of 255 are surely a movement */
    for (int by = 0; by < d->bh; by++) for (int bx = 0; bx < d->bw; bx++) {
        float own = d->moves[by * d->bw + bx], beside = 0;               /* what moves pulls its neighbours along: no hard squares */
        for (int j = by ? by - 1 : 0; j <= by + 1 && j < d->bh; j++) for (int i = bx ? bx - 1 : 0; i <= bx + 1 && i < d->bw; i++) if (d->moves[j * d->bw + i] > beside) beside = d->moves[j * d->bw + i];
        float m = (own > .5f * beside ? own : .5f * beside) / 121 + slow;
        d->weight[by * d->bw + bx] = m > .94f ? 1 : m;
    }
    for (int y = 0; y < h; y++) {
        const uint8_t *a = in + y * w;
        const float *m = d->weight + y / 4 * d->bw;
        uint16_t *c = d->calm + y * w;
        for (int bx = 0; bx < d->bw; bx++) {
            const int k = (int)(m[bx] * 256);
            for (int i = bx * 4; i < bx * 4 + 4; i++) c[i] = (uint16_t)(c[i] + ((((a[i] << Q) - c[i]) * k) >> 8));
        }
    }
}

/* ---- 2: parts. One rule for all of them, whatever their shade: an EVEN GROUND is a large place without a step in it, on which something is drawn. What is drawn on it is shown by
 * how much it differs from its ground: the ground is white paper, and white on black, black on white and white on blue all become dark on white. All else is filmed. ---- */
enum { OPEN, EVEN, NONE, THIS, DRAWN_ON, PIECE, SEEN };                         /* mark: only while parts are looked for. EVEN: of a ground, `of` says which */
enum { FLAT, SHARP, SOFT };                                              /* SHARP: a line or an edge, most of the step within 3 dots. A pen makes those; light and lenses make soft ones */
static void look(dots *d) {
    const int w = d->w;
    for (int y = 0; y < d->gh; y++) for (int x = 0; x < d->gw; x++) {
        int lo = 65535, hi = 0, sum = 0, step = 0;
        const int rows = d->h - y * C < C ? d->h - y * C : C, p = y * d->gw + x;
        for (int j = 0; j < rows; j++) {
            const uint16_t *c = d->calm + (y * C + j) * w + x * C;
            const int right = x < d->gw - 1, below = y * C + j + 3 < d->h;
            for (int i = 0; i < C; i++) {
                if (c[i] < lo) lo = c[i];
                if (c[i] > hi) hi = c[i];
                sum += c[i];
                if (right || i < C - 3) { int s = abs(c[i + 3] - c[i]); if (s > step) step = s; }
                if (below) { int s = abs(c[i + 3 * w] - c[i]); if (s > step) step = s; }
            }
        }
        const int range = (hi - lo) >> Q; int shade = sum / (rows * C) >> Q;
        if (range <= 10) {                                               /* the shade that most of it has: a faint line in it does not count */
            int n[12] = {0}, half = 0, k = 0;
            for (int j = 0; j < rows; j++) for (int i = 0; i < C; i++) n[(d->calm[(y * C + j) * w + x * C + i] - lo) >> Q]++;
            while ((half += n[k]) * 2 < rows * C) k++;
            shade = (lo >> Q) + k;
        }
        d->mean[p] = (uint8_t)shade, d->range[p] = (uint8_t)range, d->looks[p] = range <= 10 ? FLAT : range >= 16 && step >= (hi - lo) / 2 ? SHARP : SOFT;
    }
}
/* From cell p on all even cells to which the shade goes over softly, also across a gap of two cells (a line, a row of letters): into the queue, marked `to`. */
static int grow(dots *d, int p, uint8_t to) {
    const int w = d->gw, n = d->cells;
    int m = 0;
    d->queue[m++] = p, d->mark[p] = to;
    for (int k = 0; k < m; k++) {
        const int q = d->queue[k], x = q % w;
        for (int s = 1; s <= 3; s++) {
            const int go[4] = {x >= s ? q - s : -1, x + s < w ? q + s : -1, q - s * w, q + s * w < n ? q + s * w : -1};
            for (int i = 0; i < 4; i++) if (go[i] >= 0 && d->mark[go[i]] == OPEN && d->looks[go[i]] == FLAT && abs(d->mean[go[i]] - d->mean[q]) <= 3) d->mark[go[i]] = to, d->queue[m++] = go[i];
        }
    }
    return m;
}
/* From cell p on all cells marked `kind` that touch. */
static int touching(dots *d, int p, uint8_t kind, uint8_t to) {
    const int w = d->gw;
    int m = 0;
    d->queue[m++] = p, d->mark[p] = to;
    for (int k = 0; k < m; k++) {
        const int x = d->queue[k] % w, y = d->queue[k] / w;
        for (int j = y ? y - 1 : 0; j <= y + 1 && j < d->gh; j++) for (int i = x ? x - 1 : 0; i <= x + 1 && i < w; i++) if (d->mark[j * w + i] == kind) d->mark[j * w + i] = to, d->queue[m++] = j * w + i;
    }
    return m;
}
typedef struct { int x0, y0, x1, y1; } cellbox;
static cellbox box_of(const dots *d, int m) {
    cellbox b = {d->gw, d->gh, 0, 0};
    for (int k = 0; k < m; k++) { int x = d->queue[k] % d->gw, y = d->queue[k] / d->gw; b.x0 = x < b.x0 ? x : b.x0, b.y0 = y < b.y0 ? y : b.y0, b.x1 = x > b.x1 ? x : b.x1, b.y1 = y > b.y1 ? y : b.y1; }
    return b;
}
static int size_of(cellbox b) { return (b.x1 - b.x0 + 1) * (b.y1 - b.y0 + 1); }
/* Does the picture stop at this side of e, at one straight line within the two rows of cells beside it? In per cent of its length; -1: it is the edge of the film.
 * Measured: at the middle side of 3,700 photographs on slides at least 50, where a film goes on at most 25. */
static int stops(const dots *d, int side, const int e[4]) {
    const int down = !(side & 1), from = down ? e[1] : e[0], n = (down ? e[3] : e[2]) - from + 1, at = e[side] + (side > 1); int best = 0;
    if (at <= 0 || at >= (down ? d->gw : d->gh)) return -1;
    for (int k = at * C - C; k < at * C + C - 3; k++) {
        int have = 0;
        for (int i = from; i < from + n; i++) {
            const int o = i * C + C / 2, x = down ? k : o, y = down ? o : k, to = down ? 3 : 3 * d->w;
            if (y + (down ? 0 : 3) < d->h) have += abs(d->calm[y * d->w + x + to] - d->calm[y * d->w + x]) >= 16 << Q;
        }
        if (have > best) best = have;
    }
    return best * 100 / n;
}
/* A filmed part inside a drawn picture is a rectangle and has an edge of its own. The m cells in the queue are THIS. Rows and columns at the edge of which less than half is THIS are
 * writing that touches it. Is the rest full, along its edge too? Then all of it becomes the filmed part `is`, and what sticks out is OPEN again. If not, nothing changes. */
static int frame(dots *d, int m, uint8_t is) {
    const int w = d->gw;
    const cellbox b = box_of(d, m);
    int e[4] = {b.x0, b.y0, b.x1, b.y1}, full = 0, edge = 0;
    for (int side = 0, good = 0; good < 4 && e[0] < e[2] && e[1] < e[3]; side = (side + 1) % 4) {
        const int down = !(side & 1), n = down ? e[3] - e[1] + 1 : e[2] - e[0] + 1; int have = 0;
        for (int i = 0; i < n; i++) have += d->mark[down ? (e[1] + i) * w + e[side] : e[side] * w + e[0] + i] == THIS;
        if (have * 2 < n) e[side] += side < 2 ? 1 : -1, good = 0; else good++;
    }
    const int wide = e[2] - e[0] + 1, high = e[3] - e[1] + 1;
    for (int y = e[1]; y <= e[3]; y++) for (int x = e[0]; x <= e[2]; x++) if (d->mark[y * w + x] == THIS) full++;
    for (int y = e[1]; y <= e[3]; y++) for (int x = e[0]; x <= e[2]; x++) edge += (x == e[0] || x == e[2] || y == e[1] || y == e[3]) && d->mark[y * w + x] != EVEN; /* a dark edge on a dark ground */
    if (wide < 4 || high < 4 || full * 10 < wide * high * 7 || edge * 10 < 2 * (wide + high - 2) * 8 || full * 100 < d->cells * 2) return 0;
    int inner = 0, clear = 0;                                            /* a film that goes on across it is no photograph on a page */
    for (int side = 0; side < 4; side++) { const int k = stops(d, side, e); inner += k >= 0, clear += k >= 37; }
    if (clear * 2 < inner) return 0;
    for (int k = 0; k < m; k++) d->mark[d->queue[k]] = OPEN;
    for (int y = e[1]; y <= e[3]; y++) for (int x = e[0]; x <= e[2]; x++) d->mark[y * w + x] = NONE, d->of[y * w + x] = is;
    return 1;
}
/* How many of a cell's dots have the shade of a ground there, more or less. */
static int alike(const dots *d, int p, int shade) {
    const int y0 = p / d->gw * C, x0 = p % d->gw * C, y1 = y0 + C > d->h ? d->h : y0 + C; int n = 0;
    for (int y = y0; y < y1; y++) for (int x = x0; x < x0 + C; x++) n += abs((d->calm[y * d->w + x] >> Q) - shade) <= 8;
    return n;
}
/* Does the shade change a little from here to the next cell? A plain shape has one shade up to its edge; this is a glow. */
static int flows(const dots *d, int p) {
    const int x = p % d->gw, to[4] = {x ? p - 1 : -1, x < d->gw - 1 ? p + 1 : -1, p - d->gw, p + d->gw < d->cells ? p + d->gw : -1}; int n = 0;
    if (d->looks[p] == FLAT) for (int i = 0; i < 4; i++) if (to[i] >= 0 && d->looks[to[i]] == FLAT && d->mark[to[i]] != EVEN) { const int e = abs(d->mean[to[i]] - d->mean[p]); n += e >= 2 && e <= 10; }
    return n > 0;
}
/* Is there even ground of the same part on both sides of it, beside it or above and below? Then it stands ON it. What only borders on it does not: a man against the light. */
static int shows(const dots *d, int p, int is) { return d->of[p] == is && (d->mark[p] == EVEN || (d->mark[p] == SEEN && alike(d, p, d->shade[p]) * 2 >= C * C)); } /* the ground, clearly */
static int stands_on(const dots *d, int p) {
    const int w = d->gw, x = p % w, y = p / w, is = d->of[p];
    int side[4] = {0};
    for (int k = 1; k <= 6; k++) {
        if (x >= k && !side[0] && shows(d, p - k, is)) side[0] = 1;
        if (x + k < w && !side[1] && shows(d, p + k, is)) side[1] = 1;
        if (y >= k && !side[2] && shows(d, p - k * w, is)) side[2] = 1;
        if (y + k < d->gh && !side[3] && shows(d, p + k * w, is)) side[3] = 1;
    }
    return (side[0] && side[1]) || (side[2] && side[3]);
}
/* A drawn ground has one shade, or one that changes evenly from side to side; a filmed one wanders. This is the plane that fits the m cells in the queue best, and how far, in shades,
 * they are from it. Pictures of nine films: slides and drawings 0.0 to 1.0, filmed places 1.1 to 20. A shade that changes evenly may run out at black or white: there it stays. */
typedef struct { double a, b, c, off; } plane;
static double plane_at(plane f, double x, double y) { const double v = f.a * x + f.b * y + f.c; return v < 0 ? 0 : v > 255 ? 255 : v; }
static plane fit(const dots *d, int m, int all) {                         /* all: black and white cells count for the slope too */
    double x = 0, y = 0, z = 0, xx = 0, xy = 0, yy = 0, xz = 0, yz = 0, off = 0; int n = 0;
    for (int k = 0; k < m; k++) {
        const double a = d->queue[k] % d->gw, b = d->queue[k] / d->gw, c = d->mean[d->queue[k]];
        if (all || (c > 2 && c < 253)) n++, x += a, y += b, z += c, xx += a * a, xy += a * b, yy += b * b, xz += a * c, yz += b * c;
    }
    if (!n) return (plane){0, 0, 0, 255};
    x /= n, y /= n, z /= n, xx = xx / n - x * x, xy = xy / n - x * y, yy = yy / n - y * y, xz = xz / n - x * z, yz = yz / n - y * z;
    const double det = xx * yy - xy * xy; plane f = {det > 1e-6 ? (xz * yy - yz * xy) / det : 0, det > 1e-6 ? (yz * xx - xz * xy) / det : 0, 0, 0};
    f.c = z - f.a * x - f.b * y;
    for (int k = 0; k < m; k++) { const int c = d->mean[d->queue[k]]; double e = c - plane_at(f, d->queue[k] % d->gw, d->queue[k] / d->gw); if ((c <= 2 && e > 0) || (c >= 253 && e < 0)) e = 0; off += e * e; }
    f.off = sqrt(off / m);
    return f;
}
static plane plane_of(const dots *d, int m) { const plane a = fit(d, m, 1), b = fit(d, m, 0); return a.off <= b.off ? a : b; }
/* Two even places of nearly the same shade run into each other where they touch. The m cells in the queue: only those stay that lie in one plane, if they are most of them. */
static int majority(dots *d, int m) {
    plane f = plane_of(d, m);
    if (f.off <= 1) return m;
    int keep = m;
    for (int round = 0; round < 4 && f.off > .5; round++) {
        const double far = fmax(1.5, 1.5 * f.off); int k = 0;
        for (int i = 0; i < keep; i++) { const int q = d->queue[i]; if (fabs(d->mean[q] - plane_at(f, q % d->gw, q / d->gw)) <= far) d->queue[i] = d->queue[k], d->queue[k++] = q; }
        if (k * 10 < m * 6) return m;
        keep = k, f = plane_of(d, keep);
    }
    return f.off <= .6 ? keep : m;                                       /* a filmed place never fits so well */
}
static double wanders(const dots *d, int m) { return plane_of(d, m).off; }
/* Whose is a cell in which two grounds can be seen? The less the better; 0: not its. The smaller place wins, because it lies in the other one; what only lies between the pieces of a ground
 * is its own if nobody else has it. */
static int has(cellbox b, int x, int y) { return x >= b.x0 && x <= b.x1 && y >= b.y0 && y <= b.y1; }
static int claims(cellbox place, cellbox reach, int x, int y) { return has(place, x, y) ? size_of(place) : has(reach, x, y) ? 1 << 20 : 0; }
static int later(dots *d, int p, int m) { if (!d->waiting[p]) d->queue[m] = p, d->waiting[p] = 1, m = (m + 1) % d->cells; return m; } /* the queue goes round */
static void sort_out(dots *d) {
    const int n = d->cells, w = d->gw;
    plane planes[PARTS] = {{0, 0, 0, 0}}, lies;
    int m, known, shades[PARTS] = {0}, no[PARTS] = {0}; cellbox place[PARTS] = {{0, 0, 0, 0}};
    memset(d->mark, OPEN, (size_t)n), memset(d->of, 0, (size_t)n), d->many = 1;
    /* Large even places */
    for (int p = 0; p < n; p++) if (d->mark[p] == OPEN && d->looks[p] == FLAT) {
        m = majority(d, grow(d, p, SEEN)), known = 0; long sum = 0;
        for (int k = 0; k < m; k++) known += d->old[d->was[d->queue[k]]].ground, sum += d->mean[d->queue[k]];
        if (m * 1000 < n * (known * 2 > m ? 8 : 12) || d->many == PARTS || (lies = plane_of(d, m)).off > (known * 2 > m ? 1.5 : 1)) continue;
        planes[d->many] = lies;
        for (int k = 0; k < m; k++) d->mark[d->queue[k]] = EVEN, d->of[d->queue[k]] = d->piece[d->queue[k]] = (uint8_t)d->many;
        shades[d->many] = (int)(sum / m), d->parts[d->many++] = (part){1, m, sum / m < 128, {0, 255, 1}};
    }
    const int grounds = d->many;
    /* A ground that boxes cut in two is still one: does the smaller piece lie where the larger one would go on? Then it is of that ground, but it keeps its own place */
    int ground[PARTS], own[PARTS] = {0};
    for (int i = 0; i < grounds; i++) ground[i] = i, own[i] = d->parts[i].cells;
    for (int i = 1; i < grounds; i++) {
        int to = 0, x = 0, y = 0;
        m = 0;
        for (int p = 0; p < n; p++) if (d->mark[p] == EVEN && d->piece[p] == i) x += p % w, y += p / w, d->queue[m++] = p;
        place[i] = box_of(d, m);
        for (int k = 1; k < grounds; k++) if (k != i && (own[k] > own[i] || (own[k] == own[i] && k < i))
            && fabs(plane_at(planes[k], (double)x / m, (double)y / m) - shades[i]) <= 4 && (!to || own[k] > own[to])) to = k;
        if (to) ground[i] = to;
    }
    for (int i = 1; i < grounds; i++) { while (ground[i] != ground[ground[i]]) ground[i] = ground[ground[i]]; if (ground[i] != i) d->parts[ground[i]].cells += own[i], d->parts[i].cells = 0; }
    for (int p = 0; p < n; p++) if (d->mark[p] == EVEN) d->of[p] = (uint8_t)ground[d->piece[p]];
    /* Thick letters are even inside. They lie in the place of a ground, and there is more of it there than of them */
    for (int i = 1; i < grounds; i++) {
        int have[PARTS] = {0}; const cellbox b = place[i];
        for (int y = b.y0; y <= b.y1; y++) for (int x = b.x0; x <= b.x1; x++) if (d->mark[y * w + x] == EVEN) have[d->piece[y * w + x]]++;
        for (int k = 1; k < grounds; k++) if (ground[k] != ground[i] && have[k] > have[i] && own[k] > own[i] && size_of(place[k]) > size_of(b)) no[i] = 1;
    }
    /* The place of a ground goes on as long as more of its shade is to be seen in the next row than of any other ground: there is writing up to its edge */
    for (int i = 1; i < grounds; i++) if (!no[i]) for (int side = 0, still = 0; still < 4; side = (side + 1) % 4) {
        cellbox b = place[i]; int see[PARTS] = {0}, best = 1;
        if (side == 0) b.x1 = --b.x0; else if (side == 1) b.y1 = --b.y0; else if (side == 2) b.x0 = ++b.x1; else b.y0 = ++b.y1;
        still++;
        if (b.x0 < 0 || b.y0 < 0 || b.x1 >= w || b.y1 >= d->gh) continue;
        for (int k = 1; k < grounds; k++) if (!no[k]) {
            for (int y = b.y0; y <= b.y1; y++) for (int x = b.x0; x <= b.x1; x++) see[k] += alike(d, y * w + x, (int)(plane_at(planes[k], x, y) + .5));
            if (see[k] > see[best]) best = k;
        }
        if (ground[best] != ground[i] || see[i] * 3 < size_of(b) * C * C) continue;
        if (side == 0) place[i].x0--; else if (side == 1) place[i].y0--; else if (side == 2) place[i].x1++; else place[i].y1++;
        still = 0;
    }
    cellbox reach[PARTS];                                                /* from the first to the last piece of a ground */
    for (int i = 0; i < grounds; i++) reach[i] = place[i];
    for (int i = 1; i < grounds; i++) if (!no[i]) { cellbox *b = reach + ground[i]; const cellbox a = place[i]; if (a.x0 < b->x0) b->x0 = a.x0; if (a.y0 < b->y0) b->y0 = a.y0; if (a.x1 > b->x1) b->x1 = a.x1; if (a.y1 > b->y1) b->y1 = a.y1; }
    int again = grounds > 1;
    for (int round = 0; again && round < 6; round++) {
        again = 0, d->many = grounds;
        for (int p = 0; p < n; p++) if (d->mark[p] != EVEN || no[d->piece[p]]) d->mark[p] = OPEN, d->of[p] = 0;
        /* What stands on a ground? From the ground outwards all in which its shade is to be seen between the strokes; close by, writing on a page and a box of the colour of the ink
         * look the same, so it also has to lie where that ground lies */
        m = 0, memset(d->waiting, 0, (size_t)n);
        for (int p = 0; p < n; p++) if (d->mark[p] == EVEN) d->shade[p] = d->mean[p], m = later(d, p, m);
        for (int k = 0; k != m; k = (k + 1) % n) {
            const int p = d->queue[k], x = p % w, is = d->piece[p], to[4] = {x ? p - 1 : -1, x < w - 1 ? p + 1 : -1, p - w, p + w < n ? p + w : -1};
            d->waiting[p] = 0;
            for (int i = 0; i < 4; i++) {
                const int q = to[i];
                if (q < 0 || d->looks[q] == SOFT || (d->mark[q] != OPEN && d->mark[q] != SEEN)) continue;
                const int claim = claims(place[is], reach[ground[is]], q % w, q / w);
                if (!claim || (d->mark[q] == SEEN && claim >= claims(place[d->piece[q]], reach[d->of[q]], q % w, q / w))) continue;
                const int shade = (int)(plane_at(planes[is], q % w, q / w) + .5); /* as the ground goes on there: not as the neighbour is, else a glow would creep in */
                if (alike(d, q, shade) < C * C / 7) continue;
                d->mark[q] = SEEN, d->piece[q] = (uint8_t)is, d->of[q] = (uint8_t)ground[is], d->shade[q] = (uint8_t)shade, m = later(d, q, m);
            }
        }
        /* What is left hangs together and is judged as one: a filmed part; or drawn on the ground that it touches most; or larger than that ground, then it is no drawing on it */
        for (int p = 0; p < n; p++) if (d->mark[p] == OPEN) {
            m = touching(d, p, OPEN, THIS); int near[PARTS] = {0}, light[PARTS] = {0}, best = 0;
            for (int k = 0; k < m; k++) {
                const int q = d->queue[k], x = q % w, to[4] = {x ? q - 1 : -1, x < w - 1 ? q + 1 : -1, q - w, q + w < n ? q + w : -1};
                for (int i = 0; i < 4; i++) if (to[i] >= 0 && (d->mark[to[i]] == EVEN || d->mark[to[i]] == SEEN)) near[d->of[to[i]]]++, light[d->of[to[i]]] += d->shade[to[i]];
            }
            for (int i = 1; i < grounds; i++) if (near[i] > near[best]) best = i;
            int through = 0;                                             /* does the ground show through everywhere? Then these are lines, however close */
            if (best) for (int k = 0; k < m; k++) through += d->looks[d->queue[k]] == SHARP && alike(d, d->queue[k], light[best] / near[best]) > 0;
            /* A plain shape, however large, is of one shade; a photograph wanders */
            if (best && through * 10 < m * 6 && d->many < PARTS && wanders(d, m) > 3 && frame(d, m, (uint8_t)d->many)) { d->parts[d->many++] = (part){0, 0, 0, {0, 255, 1}}; if (d->mark[p] == OPEN) p--; continue; }
            const int is = best && m < d->parts[best].cells ? best : 0;
            for (int k = 0; k < m; k++) d->mark[d->queue[k]] = is ? DRAWN_ON : NONE, d->of[d->queue[k]] = (uint8_t)is, d->shade[d->queue[k]] = is ? (uint8_t)(light[is] / near[is]) : 0;
        }
        /* Is it one? Something is drawn on it, and more is drawn than flows; a dark one, which will be turned, has to prove more. An empty rectangle beside a ground is one too */
        int drawn[PARTS] = {0}, soft[PARTS] = {0}, filled[PARTS] = {0}, on[PARTS] = {0}, all[PARTS] = {0}, was[PARTS] = {0}, real = 0, good[PARTS] = {0};
        for (int p = 0; p < n; p++) if (d->parts[d->of[p]].ground) {
            const int i = d->of[p]; all[i]++, was[i] += d->old[d->was[p]].ground;
            if (d->mark[p] == EVEN) continue;
            if (d->looks[p] == SHARP) drawn[i]++, on[i] += stands_on(d, p); else if (d->looks[p] == SOFT || flows(d, p)) soft[i]++;
            filled[i] += alike(d, p, d->shade[p]) < C * C / 7;
        }
        for (int i = 1; i < grounds; i++) if (all[i]) {
            const int is = was[i] * 2 > all[i], even = d->parts[i].cells;
            good[i] = on[i] * 1000 >= even * (is ? 5 : 10) && soft[i] * 10 <= (d->parts[i].dark ? drawn[i] * (is ? 13 : 10) : drawn[i] * 10 + even * 4)
                && !(d->parts[i].dark && filled[i] * 4 > all[i]); /* writing and lines may be turned, a scene full of shapes would be a negative */
            if (is && on[i] + soft[i] == 0) good[i] = 1;                 /* it is empty now, but there was something */
            real += good[i];
        }
        for (int i = 1; i < grounds; i++) if (all[i] && !good[i]) {
            int even = 0, boxes = 0;                                     /* piece by piece: the bars at the left and at the right are one ground */
            for (int p = 0; p < n; p++) if (d->mark[p] == EVEN && d->of[p] == i) d->mark[p] = PIECE;
            for (int p = 0; p < n; p++) if (d->mark[p] == PIECE) even += m = touching(d, p, PIECE, EVEN), boxes += size_of(box_of(d, m));
            if (real && even * 100 >= n * 8 && even * 100 >= boxes * 92 && drawn[i] + soft[i] <= even / 5) continue;
            again = 1;
            for (int k = 1; k < grounds; k++) if (ground[k] == i) no[k] = 1;
            d->parts[i].ground = 0;
        }
    }
    int rest = 0;                                                        /* grounds, what is drawn on them, and filmed parts with an edge: that is all of a drawn picture. In a film */
    for (int p = 0; p < n; p++) rest += d->of[p] == 0;                   /* a place here and there may look even, but most of it is explained by none */
    if (grounds == 1 || rest * 4 > n) { d->many = 1, memset(d->of, 0, (size_t)n); return; }
    for (int p = 0; p < n; p++) if (!d->parts[d->of[p]].ground && d->of[p] < grounds) d->of[p] = 0;
}

/* ---- 3: brightness, one curve for each kind of part ---- */
static double share(const int n[256], double size, curve c) {            /* how light it is as a whole, 0 to 1 */
    double sum = 0;
    for (int i = 0; i < 256; i++) if (n[i]) { double u = (i - c.lo) / (c.hi - c.lo); sum += n[i] * (u <= 0 ? 0 : u >= 1 ? 1 : pow(u, c.bend)); }
    return sum / size;
}
static curve filmed(const int n[256], double size) {
    int a = 0, b = 255;
    for (double s = 0; a < 255 && (s += n[a]) < size / 100; a++) {}
    for (double s = 0; b > 0 && (s += n[b]) < size / 200; b--) {}
    if (b - a < 90) { if (b < 90) b = a + 90; else a = b - 90; }         /* a pale or a black scene must not become a noisy one */
    curve c = {a, b, 1};
    double light = share(n, size, c), want = light < .03 ? light : .17 + .6 * light, g1 = .5, g2 = 1.8;
    for (int i = 0; i < 12; i++) { c.bend = (g1 + g2) / 2; if (share(n, size, c) > want) g1 = c.bend; else g2 = c.bend; }
    c.bend = (g1 + g2) / 2;
    return c;
}
static curve drawn(const int n[256], double size, double light) {        /* n: 255 is the ground, less is what differs from it. It gets dark enough to read */
    int a = 0; const double most = 255 - fmin(64, fmax(24, light / 2)), least = 255 - fmin(6, fmax(2.5, light * .03)); /* on a dimmed slide all differs less: what counts is how much of its light */
    for (double s = 0; a < 255 && (s += n[a]) < size / 100; a++) {}
    return (curve){a < most ? a : most, least, 1.25};
}

/* ---- 4: how light it is around a place ---- */
static void smooth(float *a, float *t, int w, int h, int r) {            /* the mean of (2r + 1) x (2r + 1) cells; at the edge of those that are there */
    for (int y = 0; y < h; y++) {
        float s = 0; int n = 0;
        for (int x = 0; x < r && x < w; x++) s += a[y * w + x], n++;
        for (int x = 0; x < w; x++) { if (x + r < w) s += a[y * w + x + r], n++; if (x - r > 0) s -= a[y * w + x - r - 1], n--; t[y * w + x] = s / (float)n; }
    }
    for (int x = 0; x < w; x++) {
        float s = 0; int n = 0;
        for (int y = 0; y < r && y < h; y++) s += t[y * w + x], n++;
        for (int y = 0; y < h; y++) { if (y + r < h) s += t[(y + r) * w + x], n++; if (y - r > 0) s -= t[(y - r - 1) * w + x], n--; a[y * w + x] = s / (float)n; }
    }
}
/* A section is what is about equally light (a "guided filter", He 2010: the mean of the surroundings, but it stops at a strong edge). In each section the picture may use more
 * of the shades than in the film: the sections come nearer to each other, and what differs inside one is made stronger, the fainter the more. */
static void sections(dots *d) {
    const int w = d->w, n = d->cells, gw = d->gw, gh = d->gh;
    double all = 0; int photos = 0;
    for (int y = 0; y < gh; y++) for (int x = 0; x < gw; x++) {
        const int rows = d->h - y * C < C ? d->h - y * C : C; int sum = 0, sq = 0, p = y * gw + x;
        for (int j = 0; j < rows; j++) { const uint8_t *t = d->tone + (y * C + j) * w + x * C; for (int i = 0; i < C; i++) sum += t[i], sq += t[i] * t[i]; }
        float m = (float)sum / (float)(rows * C);
        d->t1[p] = m, d->base[p] = m, d->gain[p] = m * m, d->shift[p] = (float)sq / (float)(rows * C) - m * m;
        if (!d->parts[d->of[p]].ground) all += m, photos++;
    }
    int r = (d->w < d->h ? d->w : d->h) / (10 * C); r = r < 1 ? 1 : r;
    float *own = d->t1, *mean = d->base, *sq = d->gain, *in = d->shift, *t = d->t2;
    smooth(mean, t, gw, gh, r), smooth(sq, t, gw, gh, r), smooth(in, t, gw, gh, r > 2 ? 2 : r);
    const float mid = photos ? (float)(all / photos) : 128;
    /* sq: how much it goes with the edge; mean: the rest */
    for (int p = 0; p < n; p++) { float v = sq[p] - mean[p] * mean[p]; v = v < 0 ? 0 : v; float a = v / (v + EDGE * EDGE), s = sqrtf(v * (1 - a) * (1 - a) + (in[p] < 0 ? 0 : in[p])); sq[p] = a, mean[p] *= 1 - a, in[p] = s; }
    smooth(sq, t, gw, gh, 1), smooth(mean, t, gw, gh, 1);
    for (int p = 0; p < n; p++) {
        float base = sq[p] * own[p] + mean[p], s = in[p];
        float k = FAINT / (s + .5f), sure = s / GRAIN, moves = (s - BARE) / (FULL - BARE);
        k = k < 1 ? 1 : k > MOST ? MOST : k, sure = sure > 1 ? 1 : sure * sure, moves = moves < 0 ? 0 : moves > 1 ? 1 : moves;
        if (d->parts[d->of[p]].ground) { d->base[p] = base, d->gain[p] = k * sure > DRAWN ? k * sure : DRAWN, d->shift[p] = 0; continue; }
        const float to = d->range[p] < 4 ? 0 : (mid - base) * NEARER * moves, up = 255 - base - to, down = base + to, most = (up < down ? up : down) / (WIDE * s + .5f) - 1;
        k *= sure; if (k > most) k = most < 0 ? 0 : most;                /* only as far as there is room: a bright cloud must not run into plain white */
        d->base[p] = base, d->gain[p] = k, d->shift[p] = to; /* where nothing is to be seen, black stays black */
    }
    smooth(d->gain, t, gw, gh, 1), smooth(d->shift, t, gw, gh, 2);
}
static void soft_row(const dots *d, const float *g, int y, float *out) { /* a row of dots out of cells, soft from cell to cell */
    float v = ((float)y + .5f) / (float)C - .5f;
    int j = v < 0 ? 0 : (int)v; j = j > d->gh - 1 ? d->gh - 1 : j;
    int k = j + 1 < d->gh ? j + 1 : j;
    float fy = v < 0 ? 0 : v - (float)j;
    const float *a = g + j * d->gw, *b = g + k * d->gw;
    for (int i = -1; i < d->gw; i++) {
        int l = i < 0 ? 0 : i, m = i + 1 < d->gw ? i + 1 : l;
        float p = a[l] + (b[l] - a[l]) * fy, q = a[m] + (b[m] - a[m]) * fy, step = (q - p) / (float)C, from = p + step * .5f;
        int x0 = i * C + C / 2, x1 = x0 + C > d->w ? d->w : x0 + C;
        for (int x = x0 < 0 ? 0 : x0; x < x1; x++) out[x] = from + step * (float)(x - x0);
    }
}

static int as_it_is(const dots *d, int p, int v) { const int s = d->shade[p] << Q; return d->parts[d->of[p]].ground ? (255 << Q) - (v > s ? v - s : s - v) : v; }
/* Does the other ground begin two dots from here? It is wide; the soft edge of a letter has its shade too, but only for a dot. */
static int goes_on(const uint16_t *c, int step, int ink, int half) { for (int k = 2; k < 5; k++) if (c[k * step] >= half || c[k * step] <= ink) return 0; return 1; }
/* Dot by dot: how light it will be. Where two grounds of different shades meet there is a thin line. */
static void tones(dots *d) {
    const int w = d->w, h = d->h, gw = d->gw;
    static uint8_t curves[PARTS][256 << Q];                              /* one thread uses this library */
    for (int k = 0; k < d->many; k++) if (d->parts[k].cells) for (int i = 0; i < 256 << Q; i += 4) {
        const curve c = d->parts[k].how;
        double u = ((double)i / (1 << Q) - c.lo) / (c.hi - c.lo);
        curves[k][i] = curves[k][i + 1] = curves[k][i + 2] = curves[k][i + 3] = (uint8_t)(255 * pow(u < 0 ? 0 : u > 1 ? 1 : u, c.bend) + .5);
    }
    for (int gy = 0; gy < d->gh; gy++) for (int gx = 0; gx < gw; gx++) {
        const int p = gy * gw + gx, ground = d->parts[d->of[p]].ground, y1 = (gy + 1) * C > h ? h : (gy + 1) * C;
        const uint8_t *curve_of = curves[d->of[p]];
        int other = -1;
        for (int j = gy ? gy - 1 : 0; ground && j <= gy + 1 && j < d->gh; j++) for (int i = gx ? gx - 1 : 0; i <= gx + 1 && i < gw; i++) {
            const int q = j * gw + i;
            if (d->of[q] != d->of[p] && d->parts[d->of[q]].ground && abs(d->shade[q] - d->shade[p]) > 12) other = q;
        }
        if (other < 0) for (int y = gy * C; y < y1; y++) for (int x = gx * C; x < (gx + 1) * C; x++) d->tone[y * w + x] = curve_of[as_it_is(d, p, d->calm[y * w + x])];
        else {
            const int half = (d->shade[p] + d->shade[other]) << (Q - 1), mine = d->shade[p] > d->shade[other] ? p : other, dark = mine == p ? other : p, ink = (d->shade[dark] << (Q + 1)) - half; /* darker than that is writing, not the other ground */
            for (int y = gy * C; y < y1; y++) for (int x = gx * C; x < (gx + 1) * C; x++) {
                const uint16_t *c = d->calm + y * w + x; const int from = *c >= half ? mine : dark;
                const int line = *c >= half && ((x > 3 && goes_on(c, -1, ink, half)) || (x < w - 4 && goes_on(c, 1, ink, half)) || (y > 3 && goes_on(c, -w, ink, half)) || (y < h - 4 && goes_on(c, w, ink, half)));
                d->tone[y * w + x] = line ? 0 : curves[d->of[from]][as_it_is(d, from, *c)];
            }
        }
    }
}

/* The next picture. way: AS_FILMED, or AUTO: what is drawn on a dark ground becomes dark on white. Returns 1 when some of it is shown so. */
int dots_take(dots *d, const uint8_t *in, double ms, int way) {
    const int size = d->w * d->h, n = d->cells;
    static int count[PARTS][256];
    int coarse[64] = {0}, other = 0, changed = 0, turned = 0;
    for (int i = 0; i < size; i++) coarse[in[i] / 4]++;
    for (int i = 0; i < 64; i++) other += abs(coarse[i] - d->hist[i]);
    memcpy(d->hist, coarse, sizeof coarse);
    int cut = !d->begun || other > size * 7 / 10;                        /* other: 0 to 2 x size */
    calm(d, in, ms, cut);

    memcpy(d->was, d->of, (size_t)n), memcpy(d->old, d->parts, sizeof d->old);
    look(d), sort_out(d);
    /* A dark ground is turned at a cut, where one was, or when it has been there for a while: nothing flashes in the middle of a scene */
    double waited[PARTS] = {0}; int all[PARTS] = {0}, had[PARTS] = {0};
    for (int p = 0; p < n; p++) {
        const int i = d->of[p], dark = d->parts[i].ground && d->parts[i].dark;
        d->waits[p] = dark ? d->waits[p] + (float)ms : 0, waited[i] += d->waits[p], all[i]++, had[i] += d->old[d->was[p]].ground;
    }
    for (int i = 1; i < d->many; i++) if (d->parts[i].dark && (way != AUTO || !(cut || had[i] * 2 > all[i] || waited[i] > PROOF_MS * all[i]))) d->parts[i].ground = 0;
    for (int i = 0; i < d->many; i++) d->parts[i].cells = 0;
    memset(count, 0, sizeof count);
    int is_from[PARTS][PARTS] = {{0}};
    for (int p = 0; p < n; p++) d->parts[d->of[p]].cells++, is_from[d->of[p]][d->was[p]]++, changed += d->begun && d->parts[d->of[p]].ground != d->old[d->was[p]].ground;
    if (d->begun && changed * 100 > n * 40) d->fade = FADE_MS, memcpy(d->from, d->tone, (size_t)size), cut = 1;

    for (int p = 0; p < n; p++) {
        int *k = count[d->of[p]]; const int y0 = p / d->gw * C, x0 = p % d->gw * C, y1 = y0 + C > d->h ? d->h : y0 + C;
        for (int y = y0; y < y1; y++) for (int x = x0; x < x0 + C; x++) k[as_it_is(d, p, d->calm[y * d->w + x]) >> Q]++;
    }
    for (int i = 0; i < d->many; i++) if (d->parts[i].cells) {
        part *me = &d->parts[i]; double all = 0, light = 0; int from = 0;
        for (int p = 0; p < n; p++) if (d->of[p] == i) light += d->shade[p];
        for (int v = 0; v < 256; v++) all += count[i][v];
        for (int k = 1; k < PARTS; k++) if (is_from[i][k] > is_from[i][from]) from = k;
        const curve want = me->ground ? drawn(count[i], all, light / me->cells) : filmed(count[i], all), had = d->old[from].how;
        const int same = !cut && d->old[from].ground == me->ground && d->old[from].cells;
        double k = same ? fmin(1, .06 * ms / 47.6) : 1;                  /* slowly, so that nothing pumps; what is new at once */
        me->how = (curve){had.lo + (want.lo - had.lo) * k, had.hi + (want.hi - had.hi) * k, had.bend + (want.bend - had.bend) * k};
        turned |= me->ground && me->dark;
    }
    tones(d);
    if (d->fade > 0) {                                                   /* from light to dark and back: no hard change */
        int u = (int)(256 * d->fade / FADE_MS);
        for (int i = 0; i < size; i++) d->tone[i] = (uint8_t)(d->tone[i] + ((d->from[i] - d->tone[i]) * u >> 8));
        d->fade -= ms;
    }
    sections(d), d->begun = 1;
    return turned;
}

/* The dots of one field: 1 is black. They are packed against the last ones of this field: n < 128: n + 1 bytes of what differs follow; n > 127: n - 127 bytes are as they were.
 * Returns how many bytes; `out` needs dots_size() * 129 / 128 + 2. */
int dots_field(dots *d, int field, uint8_t *out) {
    const int w = d->w, h = d->h, step = d->fields == 4 ? 2 : 1, x0 = step == 2 ? FX[field] : 0, bytes = w / step / 8, hold = step == 2 ? 8 : 16;
    uint8_t *last = d->last + field * d->size;
    int n = 0, run = -1, alone = 0;                                      /* run: where the present one began */
    for (int y = step == 2 ? FY[field] : 0; y < h; y += step) {
        const uint8_t *t = d->tone + y * w, *up = y ? t - w : t, *low = y + 1 < h ? t + w : t, *pattern = noise + y % N * N;
        const float *base = d->rows[0], *gain = d->rows[1], *shift = d->rows[2];
        soft_row(d, d->base, y, d->rows[0]), soft_row(d, d->gain, y, d->rows[1]), soft_row(d, d->shift, y, d->rows[2]);
        for (int x = 1; x < w - 1; x++) d->near[x] = (float)(up[x - 1] + up[x] + up[x + 1] + t[x - 1] + t[x] + t[x + 1] + low[x - 1] + low[x] + low[x + 1]) / 9;
        d->near[0] = t[0], d->near[w - 1] = t[w - 1];
        for (int b = 0; b < bytes; b++) {
            unsigned bits = 0, was = last[b];
            for (int i = 0; i < 8; i++) {
                int x = (b * 8 + i) * step + x0;
                float v = t[x] + 1.8f * (t[x] - d->near[x]) + gain[x] * (t[x] - base[x]) + shift[x];
                int black = v < 10 ? 1 : v > 244 ? 0 : v + (was >> (7 - i) & 1 ? -hold : hold) <= pattern[x % N]; /* a dot turns only when it is clear; none stands alone in black or white */
                bits = bits << 1 | (unsigned)black;
            }
            uint8_t change = (uint8_t)(bits ^ was);
            last[b] = (uint8_t)bits;
            const int in = run < 0 ? 255 : out[run];                     /* 0 to 126: in a run of changes that can grow, 128 to 254: of none */
            if (change) {
                if (in < 127) out[run]++; else run = n, out[n++] = 0;
                out[n++] = change, alone = 0;
            } else if (in > 127 && in < 255) out[run]++;
            else if (alone) n--, out[run]--, run = n, out[n++] = 129, alone = 0; /* a second one: now a run of its own is shorter */
            else if (in < 127) out[run]++, out[n++] = 0, alone = 1;      /* one between changes goes along with them */
            else run = n, out[n++] = 128;
        }
        last += bytes;
    }
    return n;
}
