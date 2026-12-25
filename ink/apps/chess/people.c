/* people.c: see people.h. The net: 112 planes of 8 x 8 describe the last eight positions as the one to move sees them; a layer of 64 filters 3 x 3, six blocks of two such
 * layers with a "squeeze and excite" part, and two layers that end in 80 planes: for every square, how good is it to go from here that way, that far. */
#include "people.h"
#include <fcntl.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
enum { F = 64, BLOCKS = 6, SE = 8, IN = 112, OUT = 80, WIDE = 12, PLANE = 120 }; /* a plane has an empty edge of one square all around: 10 rows of 12 */
enum { CONV = F * F * 9 + F, FLOATS = IN * F * 9 + F + BLOCKS * (2 * CONV + F * SE + SE + SE * 2 * F + 2 * F) + CONV + F * OUT * 9 + OUT, HEAD = 16 };

int person_open(person *p, const char *path) {
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    struct stat st;
    memset(p, 0, sizeof *p);
    if (fd < 0) return 0;
    if (!fstat(fd, &st) && st.st_size == HEAD + (long)sizeof(float) * FLOATS) {
        void *at = mmap(0, (size_t)st.st_size, PROT_READ, MAP_PRIVATE, fd, 0);
        if (at != MAP_FAILED && !memcmp(at, "INKMAIA1", 8)) p->file = at, p->bytes = (size_t)st.st_size, p->start = (const float *)((const char *)at + HEAD);
        else if (at != MAP_FAILED) munmap(at, (size_t)st.st_size);
    }
    close(fd);
    return p->file != 0;
}
void person_close(person *p) { if (p->file) munmap(p->file, p->bytes); memset(p, 0, sizeof *p); }

/* ---- the net ---- */
static const float *layer(const float *w, const float (*in)[PLANE], int n, float (*out)[PLANE], int m) { /* w: [m][n][9], then a number for each of m. Gives what follows it */
    const float *more = w + (long)m * n * 9;
    for (int o = 0; o < m; o++) {
        float sum[64];
        for (int i = 0; i < 64; i++) sum[i] = more[o];
        for (int i = 0; i < n; i++, w += 9) {
            const float *restrict from = in[i];
            const float a = w[0], b = w[1], c = w[2], d = w[3], e = w[4], f = w[5], g = w[6], h = w[7], j = w[8];
            for (int r = 0; r < 8; r++, from += WIDE) {
                float *restrict to = sum + r * 8;
                const float *restrict x = from, *restrict y = from + WIDE, *restrict z = from + 2 * WIDE;
                for (int k = 0; k < 8; k++) to[k] += a * x[k] + b * x[k + 1] + c * x[k + 2] + d * y[k] + e * y[k + 1] + f * y[k + 2] + g * z[k] + h * z[k + 1] + j * z[k + 2];
            }
        }
        for (int r = 0; r < 8; r++) memcpy(out[o] + (r + 1) * WIDE + 1, sum + r * 8, 8 * sizeof(float));
    }
    return more + m;
}
static void relu(float (*x)[PLANE]) { for (int f = 0; f < F; f++) for (int i = 0; i < PLANE; i++) x[f][i] = x[f][i] > 0 ? x[f][i] : 0; }
static const float *full(const float *w, const float *in, int n, float *out, int m) {
    for (int o = 0; o < m; o++) { out[o] = w[m * n + o]; for (int i = 0; i < n; i++) out[o] += w[o * n + i] * in[i]; }
    return w + m * n + m;
}
static const float *squeeze(const float *w, float (*x)[PLANE]) {
    float mean[F], small[SE], scale[2 * F];
    for (int i = 0; i < F; i++) { mean[i] = 0; for (int k = 0; k < PLANE; k++) mean[i] += x[i][k]; mean[i] /= 64; }
    w = full(w, mean, F, small, SE);
    for (int i = 0; i < SE; i++) small[i] = small[i] > 0 ? small[i] : 0;
    w = full(w, small, SE, scale, 2 * F);
    for (int i = 0; i < F; i++) {
        const float times = 1 / (1 + expf(-scale[i])), plus = scale[F + i];
        for (int r = 1; r < 9; r++) for (int k = 1; k < 9; k++) x[i][r * WIDE + k] = x[i][r * WIDE + k] * times + plus;
    }
    return w;
}
static void net(const float *w, float (*in)[PLANE], float (*out)[PLANE]) {
    static float x[F][PLANE], y[F][PLANE], z[F][PLANE]; /* their edges stay 0 */
    w = layer(w, in, IN, x, F), relu(x);
    for (int b = 0; b < BLOCKS; b++) {
        w = layer(w, x, F, y, F), relu(y), w = layer(w, y, F, z, F), w = squeeze(w, z);
        for (int f = 0; f < F; f++) for (int i = 0; i < PLANE; i++) x[f][i] += z[f][i];
        relu(x);
    }
    w = layer(w, x, F, y, F), relu(y), layer(w, y, F, out, OUT);
}

/* ---- the position, and the moves ---- */
static void every(float *plane, float v) { for (int r = 1; r < 9; r++) for (int k = 1; k < 9; k++) plane[r * WIDE + k] = v; }
static void describe(const game *g, float (*in)[PLANE]) {
    const board *now = &g->at[g->n];
    const int s = now->black ? -1 : 1, turn = now->black ? 56 : 0; /* he who moves always sees himself below, and his pieces first */
    memset(in, 0, sizeof(float) * IN * PLANE);
    for (int back = 0; back < 8 && back <= g->n; back++) {
        const board *b = &g->at[g->n - back];
        for (int q = 0; q < 64; q++) {
            const int p = b->at[q ^ turn] * s;
            if (p) in[back * 13 + (p > 0 ? p - 1 : 5 - p)][((q >> 3) + 1) * WIDE + (q & 7) + 1] = 1;
        }
        if (game_seen(g, g->n - back)) every(in[back * 13 + 12], 1);
    }
    const int own = now->black ? now->castle >> 2 : now->castle & 3, his = now->black ? now->castle & 3 : now->castle >> 2;
    every(in[104], (float)(own >> 1)), every(in[105], (float)(own & 1)), every(in[106], (float)(his >> 1)), every(in[107], (float)(his & 1));
    every(in[108], (float)(now->black != 0)), every(in[109], now->quiet), every(in[111], 1);
}
static int plane_of(int from, int to, int becomes) { /* 7 ways far in 8 directions, 8 hops of a knight, 9 ways to become a rook, a bishop or a queen (a knight is the plain step) */
    static const signed char WAY[3][3] = {{5, 4, 3}, {6, -1, 2}, {7, 0, 1}}, HOP[8][2] = {{1, 2}, {2, 1}, {2, -1}, {1, -2}, {-1, -2}, {-2, -1}, {-2, 1}, {-1, 2}};
    const int x = (to & 7) - (from & 7), y = (to >> 3) - (from >> 3), far = abs(x) > abs(y) ? abs(x) : abs(y);
    if (becomes && becomes != KNIGHT) return 64 + (x + 1) * 3 + (becomes == ROOK ? 0 : becomes == BISHOP ? 1 : 2);
    for (int i = 0; i < 8; i++) if (HOP[i][0] == x && HOP[i][1] == y) return 56 + i;
    return WAY[(y > 0) - (y < 0) + 1][(x > 0) - (x < 0) + 1] * 7 + far - 1;
}
int person_thinks(const person *p, const game *g, move out[CHESS_MOVES], float likely[CHESS_MOVES]) {
    static float in[IN][PLANE], policy[OUT][PLANE];
    const board *b = &g->at[g->n];
    const int turn = b->black ? 56 : 0, n = chess_moves(b, out);
    float most = -1e9f, sum = 0;
    describe(g, in), net(p->start, in, policy);
    for (int i = 0; i < n; i++) {
        int from = out[i].from ^ turn, to = out[i].to ^ turn;
        if (abs(b->at[(int)out[i].from]) == KING && abs(from - to) == 2) to = to > from ? from + 3 : from - 4; /* castling is said as "the king takes his rook" */
        likely[i] = policy[plane_of(from, to, out[i].becomes)][((from >> 3) + 1) * WIDE + (from & 7) + 1];
        if (likely[i] > most) most = likely[i];
    }
    for (int i = 0; i < n; i++) sum += likely[i] = expf(likely[i] - most);
    for (int i = 0; i < n; i++) likely[i] /= sum;
    for (int i = 1; i < n; i++) for (int k = i; k && likely[k] > likely[k - 1]; k--) { float f = likely[k]; likely[k] = likely[k - 1], likely[k - 1] = f; move m = out[k]; out[k] = out[k - 1], out[k - 1] = m; }
    return n;
}
int person_picks(const float *likely, int n, float heat, float least, double dice) {
    double sum = 0;
    for (int i = 0; i < n; i++) if (likely[i] >= least * likely[0]) sum += pow(likely[i] / likely[0], 1 / heat);
    dice *= sum;
    for (int i = 0; i < n; i++) if (likely[i] >= least * likely[0] && (dice -= pow(likely[i] / likely[0], 1 / heat)) < 0) return i;
    return 0;
}
