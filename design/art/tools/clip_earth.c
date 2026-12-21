// clip_earth REST.bit BN OUTDIR : the Earth rises from behind the moon's horizon to its place in the photograph. Its dots travel with it in
// even steps, so its pattern does not boil; the moon and the sky never change. 28 frames.
#include "clip.h"
#define N 28
int main(int c, char **v) {
    static u8 rest[W * H], f[W * H], bg[W * H], e[W * H]; load_bit(v[1], rest);
    int hor[W]; memset(e, 1, sizeof e); memcpy(bg, rest, sizeof bg);
    for (int x = 0; x < W; x++) { int y = 300; while (y < H && rest[y * W + x]) y++; hor[x] = y; for (int j = 0; j < 300; j++) { e[j * W + x] = rest[j * W + x]; bg[j * W + x] = 1; } }
    for (int k = 0; k < N; k++) {
        float t = (float)k / (N - 1), u = 1 - powf(1 - t, 1.9f); int dy = (int)((1 - u) * 496 / 2 + 0.5f) * 2;
        memcpy(f, bg, sizeof f);
        for (int x = 0; x < W; x++) for (int y = dy; y < hor[x]; y++) if (!e[(y - dy) * W + x]) f[y * W + x] = 0;
        if (k == N - 1) memcpy(f, rest, sizeof f);
        save_frame(v[3], k, f); }
    return 0; }
