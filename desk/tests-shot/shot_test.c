/* shot_test.c: generates test PNGs and expected pixel levels into ./shot_out/ for shot_test.py. */
#include "shot.h"
#include <time.h>

static uint32_t rng_state = 0x12345678u;
static uint32_t rng_next(void) {
    uint32_t x = rng_state;
    x ^= x << 13, x ^= x >> 17, x ^= x << 5;
    return rng_state = x;
}

static double now_ms(void) {
    struct timespec ts;
    timespec_get(&ts, TIME_UTC);
    return ts.tv_sec * 1e3 + ts.tv_nsec * 1e-6;
}

enum { PAT_WHITE, PAT_BLACK, PAT_RAND_BW, PAT_RAMP, PAT_RAND_GREY, PAT_TEXT, PAT_TEXT_AA };

static void fill_pattern(uint8_t *buf, int pitch, int w, int h, int pat) {
    memset(buf, 0x5A, (size_t)pitch * (size_t)h); /* non-BW sentinel in pitch padding to catch over-reads */
    for (int y = 0; y < h; y++) {
        uint8_t *row = buf + (size_t)y * (size_t)pitch;
        for (int x = 0; x < w; x++) {
            uint8_t v = 0xFF;
            if (pat == PAT_WHITE) {
                v = 0xFF;
            } else if (pat == PAT_BLACK) {
                v = 0x00;
            } else if (pat == PAT_RAND_BW) {
                v = (rng_next() & 1u) ? 0xFF : 0x00;
            } else if (pat == PAT_RAMP) {
                if (w == 1 && h == 1) {
                    v = 0x80;
                } else if (w == 3 && h == 2) {
                    static const uint8_t edge[6] = {0, 8, 9, 127, 246, 255};
                    v = edge[y * 3 + x];
                } else {
                    int gx = w > 1 ? (x * 255) / (w - 1) : 128;
                    int gy = h > 1 ? (y * 255) / (h - 1) : 128;
                    v = (uint8_t)((gx + gy) / 2);
                    if (y == 0 && x < 256) v = (uint8_t)x; /* hits every 0..255 rounding point */
                }
            } else if (pat == PAT_RAND_GREY) {
                v = (uint8_t)(rng_next() & 0xFFu);
                if (w == 1 && h == 1 && (v == 0x00 || v == 0xFF)) v = 0x73;
            } else if (pat == PAT_TEXT || pat == PAT_TEXT_AA) {
                /* Mostly white page with margins, paragraphs and deterministic pseudo-glyph strokes. */
                v = 0xFF;
                int margin_x = w >= 200 ? 72 : 0;
                int margin_y = h >= 200 ? 80 : 0;
                if (x >= margin_x && x < w - margin_x && y >= margin_y && y < h - margin_y) {
                    int lx = x - margin_x, ly = y - margin_y;
                    int line = ly / 36, ry = ly % 36;
                    int cell = lx / 16, rx = lx % 16;
                    int para_gap = (line % 9 == 8);
                    uint32_t word_hash = (uint32_t)(line * 2654435761u ^ (cell / 6) * 2246822519u);
                    int space = (cell % 6 == 5) || ((word_hash >> 24) < 35);
                    if (!para_gap && !space && ry >= 6 && ry < 26 && rx >= 2 && rx < 13) {
                        uint32_t g = (uint32_t)((cell * 73856093u) ^ (line * 19349663u));
                        int stem_l = (rx >= 2 && rx <= 4) && (ry >= 8 && ry < 24);
                        int stem_r = (rx >= 10 && rx <= 12) && (ry >= 10 && ry < 24) && (g & 1u);
                        int bar_t = (ry >= 10 && ry <= 12) && (g & 2u);
                        int bar_m = (ry >= 16 && ry <= 18) && (g & 4u);
                        int bar_b = (ry >= 22 && ry <= 24) && (g & 8u);
                        int asc = (rx >= 2 && rx <= 4) && (ry >= 6 && ry < 10) && (g & 16u);
                        int ink = stem_l || stem_r || bar_t || bar_m || bar_b || asc;
                        if (ink) v = 0x00;
                        else if (pat == PAT_TEXT_AA && (rx == 5 || rx == 9 || ry == 9 || ry == 19)) v = 0xAA;
                    }
                }
                if (w < 32) v = ((x + y) & 1) ? 0xFF : 0x00;
            }
            row[x] = v;
        }
    }
}

static int run_case(FILE *mf, const char *pat_name, int pat, int w, int h, int pitch) {
    uint8_t *dots = (uint8_t *)malloc((size_t)pitch * (size_t)h);
    uint8_t *expected = (uint8_t *)malloc((size_t)w * (size_t)h);
    if (!dots || !expected) { free(dots), free(expected); return -1; }

    fill_pattern(dots, pitch, w, h, pat);

    int is_bw = 1;
    for (int y = 0; y < h && is_bw; y++)
        for (int x = 0; x < w; x++) {
            uint8_t v = dots[(size_t)y * (size_t)pitch + (size_t)x];
            if (v != 0x00 && v != 0xFF) { is_bw = 0; break; }
        }
    int depth = is_bw ? 1 : 4;
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++) {
            uint8_t v = dots[(size_t)y * (size_t)pitch + (size_t)x];
            expected[(size_t)y * (size_t)w + (size_t)x] = depth == 1 ? (v ? 1u : 0u) : (uint8_t)(((unsigned)v + 8u) / 17u);
        }

    char name[64], png_path[128], raw_path[128];
    snprintf(name, sizeof name, "%s_%dx%d", pat_name, w, h);
    snprintf(png_path, sizeof png_path, "shot_out/%s.png", name);
    snprintf(raw_path, sizeof raw_path, "shot_out/%s.raw", name);

    double t0 = now_ms();
    int rc = shot_png(dots, pitch, w, h, png_path);
    double dt = now_ms() - t0;
    if (rc != 0) {
        fprintf(stderr, "FAIL: shot_png returned %d for %s\n", rc, name);
        free(dots), free(expected);
        return -1;
    }

    FILE *rf = fopen(raw_path, "wb");
    if (!rf || fwrite(expected, 1, (size_t)w * (size_t)h, rf) != (size_t)w * (size_t)h) {
        if (rf) fclose(rf);
        free(dots), free(expected);
        return -1;
    }
    fclose(rf);

    fprintf(mf, "%s %d %d %d %.3f\n", name, w, h, depth, dt);
    free(dots), free(expected);
    return 0;
}

static int test_bad_args(void) {
    uint8_t px[4] = {0x00, 0xFF, 0x80, 0x40};
    if (shot_png(NULL, 1, 1, 1, "shot_out/bad.png") != -1) return -1;
    if (shot_png(px, 1, 1, 1, NULL) != -1) return -1;
    if (shot_png(px, 1, 1, 1, "") != -1) return -1;
    if (shot_png(px, 1, 0, 1, "shot_out/bad.png") != -1) return -1;
    if (shot_png(px, 1, 1, 0, "shot_out/bad.png") != -1) return -1;
    if (shot_png(px, 1, -2, 1, "shot_out/bad.png") != -1) return -1;
    if (shot_png(px, 1, 1, -2, "shot_out/bad.png") != -1) return -1;
    if (shot_png(px, 2, 3, 1, "shot_out/bad.png") != -1) return -1;
    if (shot_png(px, 1, 1, 1, "shot_out/") != -1) return -1;
    if (shot_png(px, 1, 1, 1, "shot_out") != -1) return -1;
    if (shot_png(px, 1, 1, 1, "shot_out/no_such_dir/bad.png") != -1) return -1;
    return 0;
}

int main(int argc, char **argv) {
    if (argc == 3 && strcmp(argv[1], "--fail") == 0) {
        uint8_t px[4] = {0xFF, 0x00, 0x80, 0xFF};
        int rc = shot_png(px, 2, 2, 2, argv[2]);
        printf("%d\n", rc);
        return rc == -1 ? 0 : 1;
    }

    if (mkdir("shot_out", 0755) < 0 && errno != EEXIST) {
        perror("mkdir shot_out");
        return 1;
    }
    if (test_bad_args() != 0) {
        fprintf(stderr, "FAIL: bad argument check failed\n");
        return 1;
    }

    FILE *mf = fopen("shot_out/manifest.txt", "w");
    if (!mf) { perror("shot_out/manifest.txt"); return 1; }

    static const struct { const char *name; int pat; } pats[] = {
        {"white", PAT_WHITE},
        {"black", PAT_BLACK},
        {"rand_bw", PAT_RAND_BW},
        {"ramp", PAT_RAMP},
        {"rand_grey", PAT_RAND_GREY},
        {"text", PAT_TEXT},
    };
    static const struct { int w, h, pitch; } sizes[] = {
        {1, 1, 1},
        {3, 2, 3},
        {17, 5, 17},
        {1072, 1448, 1088},
    };

    for (size_t s = 0; s < sizeof sizes / sizeof sizes[0]; s++) {
        for (size_t p = 0; p < sizeof pats / sizeof pats[0]; p++) {
            if (run_case(mf, pats[p].name, pats[p].pat, sizes[s].w, sizes[s].h, sizes[s].pitch) != 0) {
                fclose(mf);
                return 1;
            }
        }
    }
    /* Extra 4-bit anti-aliased text page at full Kindle size. */
    if (run_case(mf, "text_aa", PAT_TEXT_AA, 1072, 1448, 1088) != 0) {
        fclose(mf);
        return 1;
    }

    fclose(mf);
    return 0;
}
