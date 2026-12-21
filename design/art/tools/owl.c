// owl: puts the scroll's own moon behind its owl, so that both fit the wide slot. Owl, branch and pine are from the painting "Owl on a Pine Branch";
// the moon is ours: the painted one's size and its dark ring, moved from above the owl to behind it.
// usage: owl scroll.gray W H out.gray   (scroll.gray: 8-bit grey of the painting; out: 1072 x 756)
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
static int W, H; static unsigned char *s;
static float px(float x, float y) { // bilinear, coordinates in half-size units
    x *= 2; y *= 2; if (x < 8) x = 8; if (y < 2) y = 2; if (x > W - 14) x = W - 14; if (y > H - 3) y = H - 3;
    int i = x, j = y; float a = x - i, b = y - j; unsigned char *p = s + j * W + i;
    return (p[0] * (1 - a) + p[1] * a) * (1 - b) + (p[W] * (1 - a) + p[W + 1] * a) * b;
}
static float avg(float x, float y, float st) { float v = 0; for (int j = 0; j < 3; j++) for (int i = 0; i < 3; i++) v += px(x + (i - 1) * st / 3, y + (j - 1) * st / 3); return v / 9; }
static float h2(int a, int b) { unsigned n = a * 374761393u + b * 668265263u; n = (n ^ (n >> 13)) * 1274126177u; return ((n ^ (n >> 16)) & 65535) / 65535.f; }
static float noise(float x, float y) { int i = floorf(x), j = floorf(y); float a = x - i, b = y - j; a = a * a * (3 - 2 * a); b = b * b * (3 - 2 * b);
    return (h2(i, j) * (1 - a) + h2(i + 1, j) * a) * (1 - b) + (h2(i, j + 1) * (1 - a) + h2(i + 1, j + 1) * a) * b; }
int main(int c, char **v) {
    W = atoi(v[2]); H = atoi(v[3]); s = malloc(W * H); FILE *f = fopen(v[1], "rb"); if (!f || fread(s, 1, W * H, f) != (size_t)W * H) return 1; fclose(f);
    const float Z = 1.2f, OX = 6, OY = 772;             // zoom, and the low part's corner in half-size units
    const float MR = 297;                               // the painted moon's radius
    const float TX = 452, TY = 330;                     // where it goes, relative to the low part's corner
    unsigned char *o = malloc(1072 * 756);
    for (int y = 0; y < 756; y++) for (int x = 0; x < 1072; x++) {
        float u = x / Z, w = y / Z, low = 1, moon;
        if (u < 796) { low = avg(u + OX, w + OY, 1 / Z) / 186.f; if (u > 740) low += (1 - low) * (u - 740) / 56; }
        float dx = u - TX, dy = w - TY, r = hypotf(dx, dy);
        // the moon's wash: the scroll's ring painted again as brush strokes that follow the circle (noise stretched along the angle)
        float d = r - MR, th = atan2f(dy, dx), n = 0, am = 0;
        for (int k = 0; k < 4; k++) { float fr = 0.05f * (1 << k), am1 = 1.f / (1 + k); float q = noise(r * fr * 2.2f, (th + 7) * (3 + 2 * k));
            if (th > M_PI - 0.8f) { float m = (th - (M_PI - 0.8f)) / 0.8f; q = q * (1 - m) + noise(r * fr * 2.2f, (th - 2 * M_PI + 7) * (3 + 2 * k)) * m; } // no seam where the angle wraps
            n += am1 * q; am += am1; }
        n /= am;
        moon = d < 0 ? 1 : 1 - (0.62f * expf(-d / 95) + 0.06f) * (0.62f + 0.76f * n);
        low = powf(low > 1 ? 1 : low, 1.45f);
        float t = low * moon * 255; o[y * 1072 + x] = t < 0 ? 0 : t > 255 ? 255 : t;
    }
    f = fopen(v[4], "wb"); fwrite(o, 1, 1072 * 756, f); fclose(f); return 0;
}
