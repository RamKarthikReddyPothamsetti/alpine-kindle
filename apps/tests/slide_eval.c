/* slide_eval.c - simulated-finger benchmark for apps/slide_word.h, C11 + libc only */
#ifndef _POSIX_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#endif

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "words.h"
#include "slide_word.h"

#define EV_MAX_WORDS 3400
#define EV_MAX_PTS 512

typedef struct {
    char word[32];
    int len;
} ev_word;

/* ---- deterministic PRNG & math without libm ---- */

static uint64_t ev_rng;

static uint64_t ev_next_u64(void) {
    uint64_t x = ev_rng;
    x ^= x >> 12;
    x ^= x << 25;
    x ^= x >> 27;
    ev_rng = x;
    return x * 2685821657736338717ULL;
}

static double ev_uni(void) {
    return (double)(ev_next_u64() >> 11) * (1.0 / 9007199254740992.0);
}

static double ev_range(double lo, double hi) {
    return lo + (hi - lo) * ev_uni();
}

/* Sum of 12 uniforms - 6: mean 0, variance 1, no libm. */
static double ev_gauss(void) {
    double s = -6.0;
    for (int i = 0; i < 12; i++) s += ev_uni();
    return s;
}

static double ev_sqrt(double x) {
    if (x <= 0.0) return 0.0;
    double r = x > 1.0 ? x : 1.0;
    for (int i = 0; i < 32; i++) {
        double nr = 0.5 * (r + x / r);
        if (nr == r) break;
        r = nr;
    }
    return r;
}

static double ev_now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec * 1000.0 + (double)ts.tv_nsec * 1e-6;
}

/* ---- keyboard setup (matches try.c / Kindle KEY_H=96) ---- */

static int ev_kx[26], ev_ky[26];

static void ev_setup_keys(words *w, int dx, int dy) {
    static const char *rows[3] = { "qwertyuiop", "asdfghjkl", "zxcvbnm" };
    static const int y0[3] = { 1053, 1157, 1261 };
    static const int x0[3] = { 71, 123, 219 };
    int at[26][2];
    char L[27];
    int n = 0;
    for (int a = 0; a < 3; a++) {
        for (int i = 0; rows[a][i]; i++) {
            int x = x0[a] + 103 * i + dx;
            int y = y0[a] + dy;
            int c = rows[a][i] - 'a';
            ev_kx[c] = x;
            ev_ky[c] = y;
            at[n][0] = x;
            at[n][1] = y;
            L[n++] = rows[a][i];
        }
    }
    L[n] = 0;
    words_keys(w, (const int (*)[2])at, L, n);
}

/* ---- load top 3000 (len >= 3) + top 300 (len == 2) ---- */

static int ev_load_words(const char *path, ev_word *out, int cap, int limit) {
    FILE *f = fopen(path, "r");
    if (!f) return -1;
    int want2 = 300, want3 = 3000;
    if (limit > 0 && limit < 3300) {
        want2 = limit / 10;
        if (want2 < 10) want2 = 10;
        if (want2 > 38) want2 = 38;
        want3 = limit - want2;
        if (want3 < 0) want3 = 0;
    }
    static ev_word w2[320], w3[3020];
    int n2 = 0, n3 = 0;
    char line[128];
    while (fgets(line, sizeof line, f)) {
        int l = 0;
        while (line[l] && line[l] != '\t' && line[l] != '\n' && line[l] != '\r') l++;
        if (l < 2 || l > 31) continue;
        int ok = 1;
        for (int i = 0; i < l; i++) {
            if (line[i] < 'a' || line[i] > 'z') { ok = 0; break; }
        }
        if (!ok) continue;
        if (l == 2 && n2 < want2) {
            memcpy(w2[n2].word, line, (size_t)l);
            w2[n2].word[l] = 0;
            w2[n2].len = l;
            n2++;
        } else if (l >= 3 && n3 < want3) {
            memcpy(w3[n3].word, line, (size_t)l);
            w3[n3].word[l] = 0;
            w3[n3].len = l;
            n3++;
        }
        if (n2 >= want2 && n3 >= want3) break;
    }
    fclose(f);
    /* If fewer 2-letter words existed than want2 and limit was set, top up from 3+ words. */
    if (limit > 0 && n2 + n3 < limit) {
        f = fopen(path, "r");
        if (f) {
            int seen3 = 0;
            while (fgets(line, sizeof line, f) && n2 + n3 < limit && n3 < 3000) {
                int l = 0;
                while (line[l] && line[l] != '\t' && line[l] != '\n' && line[l] != '\r') l++;
                if (l < 3 || l > 31) continue;
                int ok = 1;
                for (int i = 0; i < l; i++)
                    if (line[i] < 'a' || line[i] > 'z') { ok = 0; break; }
                if (!ok) continue;
                seen3++;
                if (seen3 <= n3) continue;
                memcpy(w3[n3].word, line, (size_t)l);
                w3[n3].word[l] = 0;
                w3[n3].len = l;
                n3++;
            }
            fclose(f);
        }
    }
    int tot = 0;
    for (int i = 0; i < n3 && tot < cap; i++) out[tot++] = w3[i];
    for (int i = 0; i < n2 && tot < cap; i++) out[tot++] = w2[i];
    return tot;
}

/* ---- simulated finger generator ---- */

/* Builds a fine polyline (straight or quadratic-Bezier corner-cut) then samples in time. */
static int ev_sim_path(const char *word, int noisy, int human_pace,
                       int pts[EV_MAX_PTS][2], int ms[EV_MAX_PTS]) {
    double vx[32], vy[32];
    int m = 0;
    double low_bias = noisy ? ev_range(5.0, 25.0) : 0.0;
    for (int i = 0; word[i] && m < 32; i++) {
        if (i > 0 && word[i] == word[i - 1]) continue;
        int c = word[i] - 'a';
        double x = (double)ev_kx[c];
        double y = (double)ev_ky[c] + low_bias;
        if (noisy) {
#ifdef EV_HIS   /* where his finger lands (tests/real-slides.json): right and low, and sideways not the whole way */
            x += EV_HIS * (22.0 - 0.108 * (x - 536.0)), y += EV_HIS * 28.0 - low_bias;
            x += ev_gauss() * 30.0;
            y += ev_gauss() * 22.0;
#else
            x += ev_gauss() * 18.0;
            y += ev_gauss() * 18.0;
#endif
        }
        vx[m] = x;
        vy[m] = y;
        m++;
    }
    if (m == 0) return 0;

    /* Single unique key (e.g. ii, iii, xxx, a, i): stay near that key. */
    if (m == 1) {
        int np = 8, t = 0;
        for (int i = 0; i < np; i++) {
            double wx = noisy ? ev_gauss() * 2.5 : 0.0;
            double wy = noisy ? ev_gauss() * 2.5 : 0.0;
            pts[i][0] = (int)(vx[0] + wx + 0.5);
            pts[i][1] = (int)(vy[0] + wy + 0.5);
            ms[i] = t;
            t += noisy ? (int)ev_range(12.0, 20.5) : 16;
        }
        return np;
    }

    /* Slight start/end overshoot along initial/final travel direction on noisy paths. */
    if (noisy) {
        double dx0 = vx[1] - vx[0], dy0 = vy[1] - vy[0];
        double d0 = ev_sqrt(dx0 * dx0 + dy0 * dy0);
        if (d0 > 20.0) {
            double ov = ev_range(0.0, 12.0);
            vx[0] -= (dx0 / d0) * ov;
            vy[0] -= (dy0 / d0) * ov;
        }
        double dx1 = vx[m - 1] - vx[m - 2], dy1 = vy[m - 1] - vy[m - 2];
        double d1 = ev_sqrt(dx1 * dx1 + dy1 * dy1);
        if (d1 > 20.0) {
            double ov = ev_range(0.0, 12.0);
            vx[m - 1] += (dx1 / d1) * ov;
            vy[m - 1] += (dy1 / d1) * ov;
        }
    }

    /* Build dense curve with corner cutting (10..40 px) and local corner-slowness factor. */
    double cx[1024], cy[1024], cslow[1024];
    int nc = 0;
    double seg_len[32];
    for (int i = 0; i < m - 1; i++) {
        double dx = vx[i + 1] - vx[i], dy = vy[i + 1] - vy[i];
        seg_len[i] = ev_sqrt(dx * dx + dy * dy);
    }

    /* Trim distances at each interior vertex for quadratic Bezier corner cutting. */
    double trim[32];
    trim[0] = 0.0;
    trim[m - 1] = 0.0;
    for (int i = 1; i < m - 1; i++) {
        if (!noisy) {
            trim[i] = 0.0;
        } else {
            double cut = ev_range(10.0, 40.0);
            /* On a 180-deg turn Bezier apex is trim/2 from vertex; cap at 45% of adjacent segs. */
            double d = 2.0 * cut;
            double cap = 0.45 * (seg_len[i - 1] < seg_len[i] ? seg_len[i - 1] : seg_len[i]);
            if (d > cap) d = cap;
            trim[i] = d;
        }
    }

    /* Corner sharpness (0 = straight, 1 = 180-deg reversal) for human-pace slowing. */
    double sharp[32];
    sharp[0] = 0.8;
    sharp[m - 1] = 0.8;
    for (int i = 1; i < m - 1; i++) {
        if (seg_len[i - 1] < 1.0 || seg_len[i] < 1.0) {
            sharp[i] = 0.5;
        } else {
            double ux1 = (vx[i] - vx[i - 1]) / seg_len[i - 1];
            double uy1 = (vy[i] - vy[i - 1]) / seg_len[i - 1];
            double ux2 = (vx[i + 1] - vx[i]) / seg_len[i];
            double uy2 = (vy[i + 1] - vy[i]) / seg_len[i];
            double dot = ux1 * ux2 + uy1 * uy2;
            if (dot > 1.0) dot = 1.0;
            if (dot < -1.0) dot = -1.0;
            sharp[i] = 0.5 * (1.0 - dot);
        }
    }

    cx[nc] = vx[0];
    cy[nc] = vy[0];
    cslow[nc] = sharp[0];
    nc++;

    for (int i = 0; i < m - 1 && nc < 1000; i++) {
        double l = seg_len[i];
        double t0 = (l > 1e-6) ? trim[i] / l : 0.0;
        double t1 = (l > 1e-6) ? 1.0 - trim[i + 1] / l : 1.0;
        if (t1 < t0) { double mid = 0.5 * (t0 + t1); t0 = t1 = mid; }
        double sx = vx[i] + (vx[i + 1] - vx[i]) * t0;
        double sy = vy[i] + (vy[i + 1] - vy[i]) * t0;
        double ex = vx[i] + (vx[i + 1] - vx[i]) * t1;
        double ey = vy[i] + (vy[i + 1] - vy[i]) * t1;

        /* Straight portion of segment i */
        int steps = 12;
        for (int k = 1; k <= steps && nc < 1000; k++) {
            double u = (double)k / (double)steps;
            cx[nc] = sx + (ex - sx) * u;
            cy[nc] = sy + (ey - sy) * u;
            /* Slow down near endpoints of the segment when those endpoints are corners/ends. */
            double sl = 0.0;
            double d_a = u * (t1 - t0) * l + trim[i];
            double d_b = (1.0 - u) * (t1 - t0) * l + trim[i + 1];
            if (d_a < 70.0) {
                double f = (1.0 - d_a / 70.0) * sharp[i];
                if (f > sl) sl = f;
            }
            if (d_b < 70.0) {
                double f = (1.0 - d_b / 70.0) * sharp[i + 1];
                if (f > sl) sl = f;
            }
            cslow[nc] = sl;
            nc++;
        }

        /* Quadratic Bezier corner around vertex i+1 */
        if (i + 1 < m - 1 && trim[i + 1] > 0.5) {
            double lnext = seg_len[i + 1];
            double u2 = (lnext > 1e-6) ? trim[i + 1] / lnext : 0.0;
            double bx = vx[i + 1] + (vx[i + 2] - vx[i + 1]) * u2;
            double by = vy[i + 1] + (vy[i + 2] - vy[i + 1]) * u2;
            int bsteps = 8;
            for (int k = 1; k <= bsteps && nc < 1000; k++) {
                double u = (double)k / (double)bsteps;
                double om = 1.0 - u;
                cx[nc] = om * om * ex + 2.0 * om * u * vx[i + 1] + u * u * bx;
                cy[nc] = om * om * ey + 2.0 * om * u * vy[i + 1] + u * u * by;
                cslow[nc] = sharp[i + 1];
                nc++;
            }
        }
    }

    /* Cumulative arc length along dense curve. */
    double cum[1024];
    cum[0] = 0.0;
    for (int i = 1; i < nc; i++) {
        double dx = cx[i] - cx[i - 1], dy = cy[i] - cy[i - 1];
        cum[i] = cum[i - 1] + ev_sqrt(dx * dx + dy * dy);
    }
    double total_len = cum[nc - 1];
    if (total_len < 1.0) total_len = 1.0;

    /* Walk along the curve in time (dt 12..20 ms). */
    double base_v = human_pace ? 1.85 : 1.35; /* px/ms */
    /* Keep short paths from having too few samples. */
    if (total_len / base_v < 110.0) base_v = total_len / 110.0;
    if (base_v < 0.25) base_v = 0.25;

    int np = 0, ci = 0;
    double s = 0.0, t_ms = 0.0;
    while (np < EV_MAX_PTS - 1) {
        while (ci + 1 < nc && cum[ci + 1] < s) ci++;
        double px, py, sl;
        if (ci + 1 >= nc) {
            px = cx[nc - 1]; py = cy[nc - 1]; sl = cslow[nc - 1];
        } else {
            double seg = cum[ci + 1] - cum[ci];
            double f = seg > 1e-9 ? (s - cum[ci]) / seg : 0.0;
            px = cx[ci] + (cx[ci + 1] - cx[ci]) * f;
            py = cy[ci] + (cy[ci + 1] - cy[ci]) * f;
            sl = cslow[ci] + (cslow[ci + 1] - cslow[ci]) * f;
        }
        int is_end = (s >= total_len - 1e-6);
        int keep = 1;
        if (noisy && np > 0 && !is_end && ev_uni() < 0.08) keep = 0; /* missing places */
        if (keep) {
            double wx = (noisy && np > 0 && !is_end) ? ev_gauss() * 2.5 : 0.0;
            double wy = (noisy && np > 0 && !is_end) ? ev_gauss() * 2.5 : 0.0;
            pts[np][0] = (int)(px + wx + 0.5);
            pts[np][1] = (int)(py + wy + 0.5);
            ms[np] = (int)(t_ms + 0.5);
            np++;
        }
        if (is_end) break;
        double dt = noisy ? ev_range(12.0, 20.0) : 16.0;
        double v = base_v;
        if (human_pace) {
            /* Slower at corners and ends: down to ~30% of cruising speed. */
            v = base_v * (1.0 - 0.70 * sl);
            if (v < 0.25) v = 0.25;
        }
        s += v * dt;
        t_ms += dt;
        if (s > total_len) s = total_len;
    }
    return np;
}

/* ---- mode runner ---- */

typedef struct {
    const char *word;
    char g[3][32];
    int ng;
} ev_fail;

static void ev_run_mode(words *w, const ev_word *list, int nw,
                        const char *name, int noisy, int human_pace, int show_fails) {
    ev_rng = 0x20261220ULL ^ ((uint64_t)(noisy * 131 + human_pace * 17 + 1) * 0x9e3779b97f4a7c15ULL);

    /* Bins: 0->len2, 1->len3, 2->len4, 3->len5, 4->len6, 5->len7, 6->len8+ */
    int cnt[7] = {0}, ok1[7] = {0}, ok3[7] = {0};
    double tot_ms = 0.0, max_ms = 0.0;
    ev_fail fails[10];
    int nfails = 0;

    for (int i = 0; i < nw; i++) {
        int pts[EV_MAX_PTS][2], ms[EV_MAX_PTS];
        int np = ev_sim_path(list[i].word, noisy, human_pace, pts, ms);
        char out[3][32];
        double t0 = ev_now_ms();
        int g = slide_word(w, (const int (*)[2])pts, ms, np, out);
        double dt = ev_now_ms() - t0;
        tot_ms += dt;
        if (dt > max_ms) max_ms = dt;

        int b = list[i].len - 2;
        if (b < 0) b = 0;
        if (b > 6) b = 6;
        cnt[b]++;
        int h1 = (g > 0 && strcmp(out[0], list[i].word) == 0);
        int h3 = 0;
        for (int k = 0; k < g; k++)
            if (strcmp(out[k], list[i].word) == 0) h3 = 1;
        ok1[b] += h1;
        ok3[b] += h3;

        if (!h1 && nfails < 10) {
            fails[nfails].word = list[i].word;
            fails[nfails].ng = g;
            for (int k = 0; k < 3; k++) {
                if (k < g) memcpy(fails[nfails].g[k], out[k], 32);
                else fails[nfails].g[k][0] = 0;
            }
            nfails++;
        }
    }

    static const char *labels[7] = { "2", "3", "4", "5", "6", "7", "8+" };
    int sc = 0, s1 = 0, s3 = 0;
    printf("\n=== %s (%d words) ===\n", name, nw);
    printf("len    n   first%%    in3%%\n");
    for (int b = 0; b < 7; b++) {
        sc += cnt[b]; s1 += ok1[b]; s3 += ok3[b];
        if (cnt[b] == 0) continue;
        printf("%-3s %4d  %6.2f%%  %6.2f%%\n",
               labels[b], cnt[b], 100.0 * ok1[b] / cnt[b], 100.0 * ok3[b] / cnt[b]);
    }
    printf("ALL %4d  %6.2f%%  %6.2f%%   avg %.3f ms/word (max %.3f ms)\n",
           sc, sc ? 100.0 * s1 / sc : 0.0, sc ? 100.0 * s3 / sc : 0.0,
           sc ? tot_ms / sc : 0.0, max_ms);

    if (show_fails && nfails > 0) {
        printf("Top %d commonest misses (not first):\n", nfails);
        for (int i = 0; i < nfails; i++) {
            printf("  %-12s -> %s, %s, %s\n", fails[i].word,
                   fails[i].ng > 0 ? fails[i].g[0] : "-",
                   fails[i].ng > 1 ? fails[i].g[1] : "-",
                   fails[i].ng > 2 ? fails[i].g[2] : "-");
        }
    }
}

/* ---- edge-case checks: shared paths, 1-letter words, slide_is, key move ---- */

static int ev_edge_checks(words *w) {
    int bad = 0;
    printf("\n=== edge checks ===\n");

    /* 1. Shared paths: commoner first, other in top 3. */
    static const char *pairs[3][2] = { { "to", "too" }, { "of", "off" }, { "good", "god" } };
    for (int i = 0; i < 3; i++) {
        int pts[EV_MAX_PTS][2], ms[EV_MAX_PTS];
        int np = ev_sim_path(pairs[i][0], 0, 0, pts, ms);
        char out[3][32];
        int g = slide_word(w, (const int (*)[2])pts, ms, np, out);
        int ok_first = (g > 0 && strcmp(out[0], pairs[i][0]) == 0);
        int ok_other = 0;
        for (int k = 1; k < g; k++)
            if (strcmp(out[k], pairs[i][1]) == 0) ok_other = 1;
        printf("shared %-4s/%-4s -> %s, %s, %s [%s]\n", pairs[i][0], pairs[i][1],
               g > 0 ? out[0] : "-", g > 1 ? out[1] : "-", g > 2 ? out[2] : "-",
               (ok_first && ok_other) ? "PASS" : "FAIL");
        if (!ok_first || !ok_other) bad++;
    }

    /* 2. One-letter words: only when path does not leave key. */
    {
        static const char *ones[2] = { "a", "i" };
        for (int i = 0; i < 2; i++) {
            int c = ones[i][0] - 'a';
            int pts[8][2], ms[8];
            for (int k = 0; k < 8; k++) {
                pts[k][0] = ev_kx[c] + (k % 3) - 1;
                pts[k][1] = ev_ky[c] + (k % 2);
                ms[k] = k * 16;
            }
            char out[3][32];
            int g = slide_word(w, (const int (*)[2])pts, ms, 8, out);
            int ok = (g > 0 && strcmp(out[0], ones[i]) == 0);
            printf("stay on '%s'      -> %s [%s]\n", ones[i], g > 0 ? out[0] : "-", ok ? "PASS" : "FAIL");
            if (!ok) bad++;
        }
        /* Slide leaving 'a' (to 's') must not return 'a' at all. */
        int pts[EV_MAX_PTS][2], ms[EV_MAX_PTS];
        int np = ev_sim_path("as", 0, 0, pts, ms);
        char out[3][32];
        int g = slide_word(w, (const int (*)[2])pts, ms, np, out);
        int has_a = 0;
        for (int k = 0; k < g; k++) if (strcmp(out[k], "a") == 0) has_a = 1;
        printf("leave 'a' ('as') -> %s, %s, %s [%s]\n",
               g > 0 ? out[0] : "-", g > 1 ? out[1] : "-", g > 2 ? out[2] : "-",
               !has_a ? "PASS" : "FAIL");
        if (has_a) bad++;
    }

    /* 3. slide_is(): taps, smears, rolls, panel quick-tap jumps must return 0; slides return 1. */
    {
        /* Plain tap */
        int p1[6][2], m1[6];
        for (int k = 0; k < 6; k++) { p1[k][0] = ev_kx['e' - 'a']; p1[k][1] = ev_ky['e' - 'a']; m1[k] = k * 15; }
        int r1 = slide_is(w, (const int (*)[2])p1, m1, 6);
        /* Smeared tap (20 x 15 px) */
        int p2[6][2] = {
            {ev_kx['e' - 'a'], ev_ky['e' - 'a']},
            {ev_kx['e' - 'a'] + 4, ev_ky['e' - 'a'] + 3},
            {ev_kx['e' - 'a'] + 8, ev_ky['e' - 'a'] + 6},
            {ev_kx['e' - 'a'] + 12, ev_ky['e' - 'a'] + 9},
            {ev_kx['e' - 'a'] + 16, ev_ky['e' - 'a'] + 12},
            {ev_kx['e' - 'a'] + 20, ev_ky['e' - 'a'] + 15}
        };
        int r2 = slide_is(w, (const int (*)[2])p2, m1, 6);
        /* Panel two-tap jump across keyboard (t -> o) */
        int p3[12][2], m3[12];
        for (int k = 0; k < 6; k++) { p3[k][0] = ev_kx['t' - 'a']; p3[k][1] = ev_ky['t' - 'a']; m3[k] = k * 15; }
        for (int k = 6; k < 12; k++) { p3[k][0] = ev_kx['o' - 'a']; p3[k][1] = ev_ky['o' - 'a']; m3[k] = k * 15; }
        int r3 = slide_is(w, (const int (*)[2])p3, m3, 12);
        /* Panel two-tap jump on adjacent keys (e -> r, 103 px) */
        int p4[12][2], m4[12];
        for (int k = 0; k < 6; k++) { p4[k][0] = ev_kx['e' - 'a']; p4[k][1] = ev_ky['e' - 'a']; m4[k] = k * 15; }
        for (int k = 6; k < 12; k++) { p4[k][0] = ev_kx['r' - 'a']; p4[k][1] = ev_ky['r' - 'a']; m4[k] = k * 15; }
        int r4 = slide_is(w, (const int (*)[2])p4, m4, 12);
        /* Real slides: hello and short adjacent word 'as' */
        int ph[EV_MAX_PTS][2], mh[EV_MAX_PTS], nph = ev_sim_path("hello", 0, 0, ph, mh);
        int pa[EV_MAX_PTS][2], ma[EV_MAX_PTS], npa = ev_sim_path("as", 0, 0, pa, ma);
        int r5 = slide_is(w, (const int (*)[2])ph, mh, nph);
        int r6 = slide_is(w, (const int (*)[2])pa, ma, npa);
        int ok = (r1 == 0 && r2 == 0 && r3 == 0 && r4 == 0 && r5 == 1 && r6 == 1);
        printf("slide_is taps/jumps/slides -> %d,%d,%d,%d,%d,%d [%s]\n",
               r1, r2, r3, r4, r5, r6, ok ? "PASS" : "FAIL");
        if (!ok) bad++;
    }

    /* 4. Key-move rebuild check: move keyboard by (+100, -150), recognize "hello", restore. */
    {
        ev_setup_keys(w, 100, -150);
        int pts[EV_MAX_PTS][2], ms[EV_MAX_PTS];
        int np = ev_sim_path("hello", 0, 0, pts, ms);
        char out[3][32];
        int g = slide_word(w, (const int (*)[2])pts, ms, np, out);
        int ok = (g > 0 && strcmp(out[0], "hello") == 0);
        printf("moved keys 'hello' -> %s [%s]\n", g > 0 ? out[0] : "-", ok ? "PASS" : "FAIL");
        if (!ok) bad++;
        ev_setup_keys(w, 0, 0);
    }

    return bad;
}

int main(int argc, char **argv) {
    int limit = 0;
    const char *path = NULL;
    if (argc > 1) limit = atoi(argv[1]);
    if (argc > 2) path = argv[2];

    static const char *defaults[] = {
        "apps/words/words.txt", "apps/words/words.txt", "../words/words.txt", "../../words.txt"
    };
    words *w = NULL;
    if (path) {
        w = words_open(path);
    } else {
        for (int i = 0; i < 4; i++) {
            w = words_open(defaults[i]);
            if (w) { path = defaults[i]; break; }
        }
    }
    if (!w) {
        fprintf(stderr, "could not open words.txt\n");
        return 1;
    }
    ev_setup_keys(w, 0, 0);

    static ev_word list[EV_MAX_WORDS];
    int nw = ev_load_words(path, list, EV_MAX_WORDS, limit);
    if (nw <= 0) {
        fprintf(stderr, "no words loaded from %s\n", path);
        return 1;
    }

    /* Warm index before timing word queries. */
    double t0 = ev_now_ms();
    sw_index_ready(w);
    printf("index build: %.2f ms (words=%u, eval=%d)\n", ev_now_ms() - t0, w->nwords, nw);

    ev_run_mode(w, list, nw, "perfect-even",  0, 0, 1);
    ev_run_mode(w, list, nw, "perfect-human", 0, 1, 0);
    ev_run_mode(w, list, nw, "noisy-even",    1, 0, 0);
    ev_run_mode(w, list, nw, "noisy-human",   1, 1, 1);

    int bad = ev_edge_checks(w);
    return bad ? 1 : 0;
}
