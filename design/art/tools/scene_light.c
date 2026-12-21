// scene_light - BN OUTDIR [one] : an original scene, no source picture. A lighthouse on a rock, marched as signed distances and drawn the way
// "Return of the Obra Dinn" does it: one light, ordered dots, and a line wherever the shape, the surface or its direction changes.
// 536 x 378 dots, each 2 x 2 on the screen. The lamp is lit, its beam sweeps round twice, slows and rests to the right. 30 frames.
// Threshold pattern and everything but the beam are the same in all frames. With "one" only the resting frame is drawn.
#include "clip.h"
enum { w = 536, h = 378, N = 30 };
typedef struct { float x, y, z; } V;
static V v3(float x, float y, float z) { V a = { x, y, z }; return a; }
static V add(V a, V b) { return v3(a.x + b.x, a.y + b.y, a.z + b.z); }
static V sub(V a, V b) { return v3(a.x - b.x, a.y - b.y, a.z - b.z); }
static V mul(V a, float k) { return v3(a.x * k, a.y * k, a.z * k); }
static float dt3(V a, V b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
static float len(V a) { return sqrtf(dt3(a, a)); }
static V norm(V a) { return mul(a, 1 / len(a)); }
static float mn(float a, float b) { return a < b ? a : b; }
static float mx(float a, float b) { return a > b ? a : b; }
static float box(V p, V c, V b) { p = sub(p, c); float x = fabsf(p.x) - b.x, y = fabsf(p.y) - b.y, z = fabsf(p.z) - b.z; return len(v3(mx(x, 0), mx(y, 0), mx(z, 0))) + mn(mx(x, mx(y, z)), 0); }
static float cyl(float r, float y, float R, float y0, float y1) { float a = r - R, b = fabsf(y - (y0 + y1) / 2) - (y1 - y0) / 2; return mn(mx(a, b), 0) + hypotf(mx(a, 0), mx(b, 0)); }

// the rock: a low-poly height field on a grid of triangles, flat where the buildings stand
static float rnd(int i, int j) { return h2(i * 3 + 11, j * 5 + 7); }
static float knot(int i, int j) { const float G = 1.35f; float x = i * G + (rnd(i, j) - .5f) * .0f, z = j * G, d = hypotf((x + 0.6f) / 13.2f, (z + 0.4f) / 7.2f);
    float top = 3.0f, e = smooth(0.50f, 1.02f, d), hh = top * (1 - e) - 1.0f * e; float jag = smooth(0.45f, 0.62f, d) * (1 - smooth(1.0f, 1.2f, d));
    hh += (rnd(i, j) - 0.42f) * 2.9f * jag;
    if (fabsf(x - 2.9f) < 2.3f && z > 1.2f) hh = mn(hh, 2.55f - 2.6f * clampf((z - 3.0f) / 4.2f, 0, 1.2f));          // the stair's bed
    if (hypotf(x - 15.4f, z - 1) < 1.6f) hh = mx(hh, 0.9f + rnd(i, j) * 1.3f); return hh; }
static float ground(float x, float z) { const float G = 1.35f; float u = x / G, v = z / G; int i = floorf(u), j = floorf(v); float a = u - i, b = v - j;
    float h00 = knot(i, j), h11 = knot(i + 1, j + 1); if (a > b) { float h10 = knot(i + 1, j); return h00 + (h10 - h00) * a + (h11 - h10) * b; } float h01 = knot(i, j + 1); return h00 + (h01 - h00) * b + (h11 - h01) * a; }

static const V TW = { -5.2f, 3.0f, 0 };           // foot of the tower
static const float LY = 14.35f;                    // lamp height above it
enum { SKY, SEA, ROCK, WALL, BAND, DARK, GLASS, ROOF, COT, CROOF, WIN, STONE, RAIL, WOOD, STEP };
static int id;
#define U(D, I) do { float _d = (D); if (_d < d) { d = _d; m = I; } } while (0)
static float map(V p) {
    float d = 1e9f; int m = SKY; V q = sub(p, TW); float r = hypotf(q.x, q.z), a = atan2f(q.x, q.z);
    U((p.y - ground(p.x, p.z)) * 0.22f, ROCK);
    if (r < 6) {
        float R = 2.25f - 0.066f * mn(mx(q.y, 0), 12.6f); float t = (mx(r - R, fabsf(q.y - 6.1f) - 6.5f)) * 0.95f; int band = ((int)floorf((q.y + 0.35f) / 2.62f)) & 1; U(t, band ? BAND : WALL);
        U(cyl(r, q.y, 2.55f, -0.3f, 0.35f), STONE);
        U(cyl(r, q.y, 2.12f, 12.35f, 12.75f), STONE); U(cyl(r, q.y, 1.75f, 11.9f, 12.4f), STONE);
        { float ang = M_PI / 6, aa = a - ang * roundf(a / ang); V k = v3(r * sinf(aa), q.y - 13.2f, r * cosf(aa) - 2.02f); U(mx(hypotf(k.x, k.z) - 0.045f, fabsf(k.y) - 0.5f), RAIL);
          U(hypotf(r - 2.02f, q.y - 13.68f) - 0.06f, RAIL); U(hypotf(r - 2.02f, q.y - 13.25f) - 0.04f, RAIL); }
        U(cyl(r, q.y, 1.2f, 12.7f, 13.35f), WALL); U(cyl(r, q.y, 1.02f, 13.35f, 15.35f), GLASS);
        { float ang = M_PI / 4, aa = a + 0.3f; aa -= ang * roundf(aa / ang); V k = v3(r * sinf(aa), q.y, r * cosf(aa) - 1.06f); U(mx(hypotf(k.x, k.z) - 0.065f, fabsf(q.y - 14.35f) - 1.02f), DARK); }
        U(cyl(r, q.y, 1.38f, 15.3f, 15.55f), ROOF); { float y = q.y - 15.55f, R2 = 1.3f * sqrtf(mx(1 - y * y / 1.35f, 0)); U(mx(r - R2, mx(-y, y - 1.16f)) * 0.7f, ROOF); }
        U(len(v3(q.x, q.y - 16.85f, q.z)) - 0.26f, ROOF); U(mx(r - 0.05f, fabsf(q.y - 17.4f) - 0.7f), RAIL);
        for (int k = 0; k < 3; k++) { float yy = 3.6f + k * 3.1f, R3 = 2.25f - 0.066f * yy, aw = 0.42f; V e = v3(q.x - sinf(aw) * R3, q.y - yy, q.z - cosf(aw) * R3); float c = cosf(aw), s = sinf(aw); V f = v3(e.x * c - e.z * s, e.y, e.x * s + e.z * c);
            U(box(f, v3(0, 0, 0), v3(0.42f, 0.62f, 0.16f)), STONE); U(box(f, v3(0, 0, 0.1f), v3(0.26f, 0.46f, 0.12f)), k == 1 ? WIN : DARK); }
        { float aw = 0.42f, R3 = 2.25f; V e = v3(q.x - sinf(aw) * R3, q.y, q.z - cosf(aw) * R3); float c = cosf(aw), s = sinf(aw); V f = v3(e.x * c - e.z * s, e.y, e.x * s + e.z * c); U(box(f, v3(0, 1.0f, 0), v3(0.75f, 1.25f, 0.35f)), STONE); U(box(f, v3(0, 0.95f, 0.3f), v3(0.48f, 0.98f, 0.12f)), DARK); }
    }
    { V c = sub(p, v3(2.9f, 3.0f, -0.6f)); // the keeper's house
      if (fabsf(c.x) < 6 && c.y < 8) {
        U(box(c, v3(0, 1.05f, 0), v3(3.0f, 1.35f, 1.9f)), COT);
        { float y = c.y - 2.35f, s = (fabsf(c.z) * 0.80f + y * 1.0f - 1.72f) / 1.28f; U(mx(mx(s, -y - 0.02f), fabsf(c.x) - 3.3f), CROOF); }
        U(box(c, v3(1.9f, 4.0f, -0.35f), v3(0.42f, 0.95f, 0.42f)), STONE); U(box(c, v3(1.9f, 4.95f, -0.35f), v3(0.54f, 0.13f, 0.54f)), STONE);
        for (int k = 0; k < 2; k++) { float x = k ? 1.75f : -1.75f; U(box(c, v3(x, 1.25f, 1.9f), v3(0.62f, 0.62f, 0.09f)), STONE); float f = box(c, v3(x, 1.25f, 1.95f), v3(0.48f, 0.48f, 0.09f)); U(f, WIN);
            U(box(c, v3(x, 1.25f, 2.0f), v3(0.05f, 0.5f, 0.09f)), DARK); U(box(c, v3(x, 1.25f, 2.0f), v3(0.5f, 0.05f, 0.09f)), DARK); }
        U(box(c, v3(0, 0.85f, 1.9f), v3(0.6f, 1.1f, 0.1f)), STONE); U(box(c, v3(0, 0.8f, 1.97f), v3(0.45f, 0.98f, 0.1f)), DARK); } }
    // the stair from the landing up to the yard, and the landing
    if (fabsf(p.x - 2.9f) < 4 && p.z > 0) { for (int k = 0; k < 9; k++) { float t = k / 8.f; U(box(p, v3(2.9f, 2.36f - 2.42f * t, 2.6f + 4.4f * t), v3(0.95f, 0.40f, 0.62f)), STEP); }
        for (int k = -1; k < 2; k += 2) { V e = v3(p.x - 2.9f - k * 1.2f, p.y - 2.75f + (p.z - 2.4f) * 0.55f, p.z - 4.6f); U(mx(fabsf(e.x) - 0.22f, mx(fabsf(e.y + 0.6f) - 0.85f, fabsf(e.z) - 2.55f)) * 0.85f, STONE); } }
    if (p.x > 0 && p.z > 4) { U(box(p, v3(5.6f, 0.30f, 7.9f), v3(3.9f, 0.12f, 0.75f)), WOOD); for (int k = 0; k < 5; k++) { V e = v3(p.x - (2.3f + k * 1.75f), p.y - 0.2f, p.z - 8.6f); U(mx(hypotf(e.x, e.z) - 0.13f, fabsf(e.y) - 0.95f), WOOD); } }
    id = m; return d; }
static V cam = { 1.2f, 4.6f, 34 }, fw, rt, upv;
static V ray(float x, float y) { float k = 12.6f / 34 / (h / 2.f); return norm(add(fw, add(mul(rt, (x - w / 2.f) * k), mul(upv, (h / 2.f - y) * k)))); }
static V normal(V p) { const float e = 0.004f; float a = map(v3(p.x + e, p.y, p.z)) - map(v3(p.x - e, p.y, p.z)), b = map(v3(p.x, p.y + e, p.z)) - map(v3(p.x, p.y - e, p.z)), c = map(v3(p.x, p.y, p.z + e)) - map(v3(p.x, p.y, p.z - e)); return norm(v3(a, b, c)); }
static float march(V o, V d, float far, int *m) { float t = 0; for (int i = 0; i < 1500 && t < far; i++) { V p = add(o, mul(d, t)); float s = map(p); if (s < 0.0012f * (1 + t * .05f)) { *m = id; return t; } t += s * 0.85f; } *m = SKY; return far; }
static float fbm(float x, float y) { float v = 0, a = .5f; for (int k = 0; k < 4; k++) { int i = floorf(x), j = floorf(y); float u = x - i, t = y - j; u = u * u * (3 - 2 * u); t = t * t * (3 - 2 * t);
    v += a * ((h2(i, j) * (1 - u) + h2(i + 1, j) * u) * (1 - t) + (h2(i, j + 1) * (1 - u) + h2(i + 1, j + 1) * u) * t); x = x * 2 + 17; y = y * 2 + 5; a *= .5f; } return v / .9375f; }

static float tone[h][w], dep[h][w]; static int mat[h][w]; static V nor[h][w]; static u8 line[h][w];
static const V SUN = { -0.62f, 0.50f, 0.60f };   // the moon, behind our left shoulder
static float lum(int m, V p, V n) {
    V L = norm(SUN); int s; float df = mx(dt3(n, L), 0), sh = 1; if (df > 0 && m != ROCK + 100) { march(add(p, mul(n, 0.03f)), L, 30, &s); if (s != SKY) sh = 0.12f; }
    float ao = clampf(map(add(p, mul(n, 0.5f))) / 0.45f, 0.25f, 1), l = 0.10f + 0.10f * ao * (n.y * .5f + .5f) + 0.85f * df * sh; V q = sub(p, TW);
    switch (m) { case WALL: return 0.16f + l * 1.05f; case BAND: return l * 0.22f; case DARK: return 0.02f; case GLASS: return 0.10f; case ROOF: return l * 0.45f; case COT: return 0.10f + l * 0.95f;
        case CROOF: { float u = fmodf((p.y - 3) * 2.6f + 100, 1); return l * (u < 0.28f ? 0.12f : 0.42f); } case WIN: return 1; case STONE: return 0.06f + l * 0.95f; case RAIL: return 0.9f; case WOOD: return 0.1f + l * 0.8f; case STEP: return n.y > 0.7f ? 1 : 0.20f; }
    return clampf((l - 0.17f) * 1.22f, 0, 1) * (p.y < 0.35f ? 0.3f : 1); (void)q; }
static float beam(int x, int y, float th, float power) { // light scattered towards us along this dot's line of sight
    if (power <= 0) return 0; V L = add(TW, v3(0, LY, 0)), a = norm(v3(cosf(th), 0.015f, sinf(th))), d = ray(x + .5f, y + .5f); float far = mat[y][x] == GLASS || mat[y][x] == DARK ? dep[y][x] : mn(dep[y][x], 75), sum = 0;
    float st = 0.22f; for (float t = 8; t < far; t += st) { V q = sub(add(cam, mul(d, t)), L); float s = dt3(q, a); if (s < 0.5f || s > 60) continue; V k = sub(q, mul(a, s)); float ra = len(k), wd = 0.42f + s * 0.085f, e = ra / wd; if (e > 1.25f) continue;
        sum += (1 - smooth(0.72f, 1.2f, e)) / wd * st * expf(-s / 34) * smooth(0.5f, 1.4f, s); }
    return sum * 0.62f * power; }
int main(int c, char **v) {
    load_bn(v[2]); V tg = { 1.2f, 9.1f, 0 }; fw = norm(sub(tg, cam)); rt = norm(v3(-fw.z, 0, fw.x)); upv = v3(rt.y * fw.z - rt.z * fw.y, rt.z * fw.x - rt.x * fw.z, rt.x * fw.y - rt.y * fw.x);
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) { // the still scene
        V d = ray(x + .5f, y + .5f); int m; float t = march(cam, d, 90, &m), ts = d.y < 0 ? -cam.y / d.y : 1e9f; V p = add(cam, mul(d, t));
        if (m == SKY || ts < t) { if (d.y < -0.0008f) { m = SEA; t = ts; p = add(cam, mul(d, t)); } else { m = SKY; t = 1e9f; } }
        mat[y][x] = m; dep[y][x] = t; if (m > SEA) { nor[y][x] = normal(p); tone[y][x] = lum(m, p, nor[y][x]); } else nor[y][x] = v3(0, 1, 0); }
    float hor = 0; for (int y = 0; y < h; y++) if (mat[y][w - 1] == SEA) { hor = y; break; }
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
        if (mat[y][x] == SKY) { float u = 1 - y / hor, g = clampf(0.60f * powf(1 - u, 2.4f) - 0.03f, 0, 1); // black above, lighter towards the horizon
            float cl = fbm(x / 120.f + 1.7f, y / 11.f + 41) - 0.47f - 0.55f * fabsf(u - 0.20f); if (u < 0.60f && cl > 0) g = mx(g + 0.10f, cl > 0.07f ? 0.94f : cl > 0.03f ? 0.69f : 0.44f); // long flat clouds in three flat tones
            tone[y][x] = g; }
        else if (mat[y][x] == SEA) { float z = y - hor + 1, cw = 3 + z * 0.16f; int row = z < 10 ? 1 : z < 40 ? ((int)z & 1) == 0 : (int)z % 3 == 0; // white strokes on black, longer and further apart towards us
            float n = h2((int)((x + 4000) / cw + h2(y, 3) * 40), y), gl = expf(-powf((x - 64 - z * .15f) / (30 + z * .40f), 2)); tone[y][x] = row && n > 0.86f - 0.50f * gl - 0.25f * expf(-z / 6) ? 1.5f : -1; } }
    // the tower's reflection, broken by the waves; foam where rock meets sea
    for (int y = hor + 1; y < h; y++) for (int x = 1; x < w - 1; x++) if (mat[y][x] == SEA) { V d = ray(x + .5f, y + .5f); V p = add(cam, mul(d, dep[y][x])); float g = ground(p.x, p.z);
        if (g > -0.55f + 0.25f * h2(x / 3, y)) tone[y][x] = h2(x / 2, y * 3) < 0.75f ? 1.2f : 0; }
    for (int y = 0; y < h - 1; y++) for (int x = 0; x < w - 1; x++) { // lines
        int m = mat[y][x], e = 0; for (int k = 0; k < 2; k++) { int X = x + (k == 0), Y = y + (k == 1), m2 = mat[Y][X]; if (m <= SEA && m2 <= SEA) continue; float a = dep[y][x], b = dep[Y][X], dn = dt3(nor[y][x], nor[Y][X]);
            if (m != m2 && m != RAIL && m2 != RAIL && m != SEA && m2 != SEA) e = 1; if (m > SEA && m2 > SEA) { if (fabsf(a - b) > 0.7f && m != RAIL && m2 != RAIL) e = 1; if (dn < (m == ROCK ? 0.90f : 0.6f) && m == m2 && m != RAIL && m != GLASS) e = 1; } }
        if (e) { float s = 0; int n = 0; for (int j = -2; j <= 2; j++) for (int i = -2; i <= 2; i++) { int X = x + i, Y = y + j; if (X < 0 || Y < 0 || X >= w || Y >= h) continue; s += mn(tone[Y][X], 1); n++; } line[y][x] = s / n < 0.46f ? 2 : 1; } }
    static const int ST[][3] = { {22,30,1}, {70,62,0}, {118,18,0}, {262,24,0}, {318,66,1}, {372,20,0}, {430,44,0}, {430,12,0}, {506,82,0}, {40,104,0}, {224,96,0}, {300,118,0}, {402,104,0}, {462,128,0}, {92,140,0}, {348,150,0} };
    for (int k = 0; k < 16; k++) { int x = ST[k][0], y = ST[k][1]; if (mat[y][x] != SKY) continue; for (int j = -3; j <= 3; j++) for (int i = -3; i <= 3; i++) if (abs(i) + abs(j) < 4) tone[y + j][x + i] = mn(tone[y + j][x + i], 0.0f); tone[y][x] = 2; if (ST[k][2]) tone[y - 1][x] = tone[y + 1][x] = tone[y][x - 1] = tone[y][x + 1] = 2; }
    static u8 f[W * H]; int only = c > 4; const float REST = 0.20f;
    for (int k = only ? N - 1 : 0; k < N; k++) {
        float t = clampf((k - 2) / (float)(N - 1 - 4), 0, 1), u = t < 0.72f ? t * 1.16f : 1 - (1 - t) * (1 - t) * 2.1f, p = k < 1 ? 0 : k == 1 ? 0.25f : k == 2 ? 0.7f : 1, th = REST - 4 * M_PI * (1 - clampf(u, 0, 1));
        for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
            static const int B4[4][4] = { {0,8,2,10}, {12,4,14,6}, {3,11,1,9}, {15,7,13,5} }; int m = mat[y][x]; float g = tone[y][x], q = (B4[y & 3][x & 3] + 0.5f) / 16; if (m == ROCK || m == STONE) q = bn(x, y); 
            if (m == GLASS) g = k < 1 ? 0.1f : k == 1 ? 0.6f : 1; float b = beam(x, y, th, p); if (m == SKY || m == SEA) g += b; else if (m != GLASS) g += b * 0.9f;
            int blk = g <= q; if (m == SEA) blk = tone[y][x] < 1 && b < 0.9f; if (line[y][x]) blk = line[y][x] == 1; if (line[y][x] && m == SKY && b > 0.5f) blk = 1;
            for (int j = 0; j < 2; j++) for (int i = 0; i < 2; i++) f[(2 * y + j) * W + 2 * x + i] = blk; }
        if (only) save_bit(v[3], f); else save_frame(v[3], k, f); }
    return 0; }
