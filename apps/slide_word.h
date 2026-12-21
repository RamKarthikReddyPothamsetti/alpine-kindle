/* slide_word.h - SHARK2-style slide typing recognition, C11 + libc only (no libm) */
#ifndef SLIDE_WORD_H
#define SLIDE_WORD_H

#include "words.h"
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <float.h>

#define SW_N 40
#define SW_MAX_IN 512
#define SW_END_MAX 10
#define SW_POOL_CAP 180000u  /* ~176 KB: holds all 82k delta-varint offsets; total static < 190 KB */

/* First look at every word (location, shape, length, weak speed hint, log-frequency). */
#define SW_W_LOC    1.00f
#define SW_W_SHP    0.55f
#define SW_W_LEN    0.45f
#define SW_W_SPEED  0.04f
#define SW_W_FREQ   0.08f
#define SW_W_END    1.50f
#define SW_W_CORNER 2.00f
#define SW_BY       0.20f  /* the whole path may lie this much off, in key widths: up or down ... */
#define SW_BX       0.10f  /* ... and sideways */

/* Where his finger lands beside the middle of a key, measured on his own slides (tests/real-slides.json, 20 Dec 2026): right and
 * low, and sideways it goes only about nine tenths of the way. Measured: 0.21, 0.28, 0.108. Seven tenths of that stand here: it is
 * as good for him, and a finger that lands straighter is still read better than without it. */
#define SW_HAND_X   0.15f
#define SW_HAND_Y   0.20f
#define SW_HAND_IN  0.075f

/* Second look at the best SW_TOP words: how closely the finger passes the letters in order (sw_pass). Key widths.
 * The numbers were chosen on simulated words with his pattern, not on his own slides. */
#define SW_TOP      40
#define SW_2SX      0.40f  /* how far beside a letter he passes */
#define SW_2SY      0.28f
#define SW_2WAY     0.30f  /* how far off the straight way between two letters */
#define SW_2WWAY    2.00f
#define SW_2END     1.50f  /* the ends say more than what is between */
#define SW_2FREQ    0.45f  /* how often a word is used */
#define SW_2PASS    4.00f  /* the first look's score */

/* ---- small libm-free math ---- */

static inline float sw_fabsf(float x) {
    return x < 0.0f ? -x : x;
}

/* IEEE-754 initial guess + 3 Newton steps: exact to float32 precision, no libm, no aliasing UB. */
static inline float sw_sqrtf(float x) {
    if (x <= 0.0f) return 0.0f;
    uint32_t u;
    memcpy(&u, &x, sizeof u);
    u = (u >> 1) + 0x1fc00000u;
    float y;
    memcpy(&y, &u, sizeof y);
    y = 0.5f * (y + x / y);
    y = 0.5f * (y + x / y);
    y = 0.5f * (y + x / y);
    return y;
}

/* ---- static index (< 190 KB total, rebuilt when list or keys change) ---- */

static uint8_t sw_pool[SW_POOL_CAP];
static uint32_t sw_bstart[26 * 26 + 1];
static float sw_kx[26], sw_ky[26];
static float sw_kdist[26][26];
static float sw_pitch_x, sw_pitch_y, sw_pitch;

static const words *sw_idx_w;
static const unsigned char *sw_idx_map;
static size_t sw_idx_size;
static int sw_idx_keyx[26], sw_idx_keyy[26];
static unsigned char sw_idx_keyok[26];
static int sw_idx_has_keys;

static inline void sw_default_key(int c, float *x, float *y) {
    static const char *rows[3] = { "qwertyuiop", "asdfghjkl", "zxcvbnm" };
    static const int rowy[3] = { 100, 200, 300 };
    static const int rowoff[3] = { 50, 100, 200 };
    for (int r = 0; r < 3; r++) {
        for (int j = 0; rows[r][j]; j++) {
            if (rows[r][j] == c) {
                *x = (float)(rowoff[r] + 100 * j);
                *y = (float)rowy[r];
                return;
            }
        }
    }
    *x = *y = 0.0f;
}

static inline void sw_keys_build(const words *w) {
    for (int c = 0; c < 26; c++) {
        int ch = 'a' + c;
        if (w && w->keyok[ch]) {
            sw_kx[c] = (float)w->keyx[ch];
            sw_ky[c] = (float)w->keyy[ch];
            sw_idx_keyx[c] = w->keyx[ch];
            sw_idx_keyy[c] = w->keyy[ch];
            sw_idx_keyok[c] = 1;
        } else {
            sw_default_key(ch, &sw_kx[c], &sw_ky[c]);
            sw_idx_keyx[c] = (int)sw_kx[c];
            sw_idx_keyy[c] = (int)sw_ky[c];
            sw_idx_keyok[c] = 0;
        }
    }
    float px = sw_fabsf(sw_kx['p' - 'a'] - sw_kx['q' - 'a']) / 9.0f;
    float py = 0.5f * (sw_fabsf(sw_ky['a' - 'a'] - sw_ky['q' - 'a']) +
                       sw_fabsf(sw_ky['z' - 'a'] - sw_ky['a' - 'a']));
    sw_pitch_x = (px > 20.0f && px < 400.0f) ? px : 103.0f;
    sw_pitch_y = (py > 20.0f && py < 400.0f) ? py : 104.0f;
    sw_pitch = 0.5f * (sw_pitch_x + sw_pitch_y);
    float mid = 0.5f * (sw_kx['q' - 'a'] + sw_kx['p' - 'a']);
    for (int c = 0; c < 26; c++) {
        sw_kx[c] += SW_HAND_X * sw_pitch_x + SW_HAND_IN * (mid - sw_kx[c]);
        sw_ky[c] += SW_HAND_Y * sw_pitch_y;
    }
    for (int a = 0; a < 26; a++) {
        sw_kdist[a][a] = 0.0f;
        for (int b = a + 1; b < 26; b++) {
            float dx = sw_kx[a] - sw_kx[b], dy = sw_ky[a] - sw_ky[b];
            float d = sw_sqrtf(dx * dx + dy * dy);
            sw_kdist[a][b] = sw_kdist[b][a] = d;
        }
    }
    sw_idx_has_keys = 1;
}

static inline int sw_keys_changed(const words *w) {
    if (!sw_idx_has_keys) return 1;
    for (int c = 0; c < 26; c++) {
        int ch = 'a' + c;
        unsigned char ok = (w && w->keyok[ch]) ? 1u : 0u;
        if (ok != sw_idx_keyok[c]) return 1;
        if (ok && (w->keyx[ch] != sw_idx_keyx[c] || w->keyy[ch] != sw_idx_keyy[c])) return 1;
    }
    return 0;
}

static inline int sw_varint_len(uint32_t v) {
    int n = 1;
    while (v >= 0x80u) { v >>= 7; n++; }
    return n;
}

static inline uint32_t sw_varint_put(uint8_t *dst, uint32_t v) {
    uint32_t n = 0;
    while (v >= 0x80u) {
        dst[n++] = (uint8_t)((v & 0x7fu) | 0x80u);
        v >>= 7;
    }
    dst[n++] = (uint8_t)v;
    return n;
}

static inline uint32_t sw_varint_get(const uint8_t *src, uint32_t *pos, uint32_t end) {
    uint32_t v = 0, sh = 0;
    while (*pos < end) {
        uint8_t b = src[(*pos)++];
        v |= (uint32_t)(b & 0x7fu) << sh;
        if (!(b & 0x80u)) break;
        sh += 7;
        if (sh >= 32) break;
    }
    return v;
}

/* Checks that line is a pure ASCII a-z word (1..31 chars), returning first & last indices (0..25). */
static inline int sw_line_ends(const unsigned char *m, size_t line, size_t next, int *f, int *l) {
    size_t end = next;
    if (end > line && m[end - 1] == '\n') end--;
    if (end > line && m[end - 1] == '\r') end--;
    size_t we = line;
    while (we < end && m[we] != '\t') we++;
    size_t wl = we - line;
    if (wl == 0 || wl > 31) return 0;
    if (we < end) {
        size_t p = we + 1;
        if (p < end && m[p] == '0' && (p + 1 == end || m[p + 1] == '\n' || m[p + 1] == '\r')) return 0;
    }
    for (size_t i = line; i < we; i++) {
        int c = w_lower((int)m[i]);
        if (c < 'a' || c > 'z') return 0;
    }
    *f = w_lower((int)m[line]) - 'a';
    *l = w_lower((int)m[we - 1]) - 'a';
    return 1;
}

/* Two-pass delta-varint bucket index by (first, last): fits all 82k words in ~166 KB. */
static inline void sw_index_build(const words *w) {
    sw_idx_w = w;
    sw_idx_map = w ? w->map : NULL;
    sw_idx_size = w ? w->size : 0;
    memset(sw_bstart, 0, sizeof sw_bstart);
    sw_keys_build(w);
    if (!w || !w->map || w->size == 0) return;

    const unsigned char *m = w->map;
    size_t sz = w->size, pos = 0, stop_off = sz;
    uint32_t bsize[26 * 26], last_off[26 * 26];
    memset(bsize, 0, sizeof bsize);
    memset(last_off, 0, sizeof last_off);
    uint32_t total = 0;

    while (pos < sz) {
        size_t line = pos;
        const unsigned char *nl = (const unsigned char *)memchr(m + pos, '\n', sz - pos);
        pos = nl ? (size_t)(nl - m) + 1 : sz;
        if (pos == line && !nl) break;
        int f = 0, l = 0;
        if (!sw_line_ends(m, line, pos, &f, &l)) continue;
        int b = f * 26 + l;
        uint32_t delta = (uint32_t)line - last_off[b];
        uint32_t vl = (uint32_t)sw_varint_len(delta);
        if (total + vl > SW_POOL_CAP) {
            stop_off = line;
            break;
        }
        bsize[b] += vl;
        last_off[b] = (uint32_t)line;
        total += vl;
    }

    uint32_t acc = 0;
    for (int b = 0; b < 26 * 26; b++) {
        sw_bstart[b] = acc;
        acc += bsize[b];
    }
    sw_bstart[26 * 26] = acc;
    if (acc == 0) return;

    uint32_t wpos[26 * 26];
    memcpy(wpos, sw_bstart, sizeof wpos);
    memset(last_off, 0, sizeof last_off);
    pos = 0;
    while (pos < stop_off) {
        size_t line = pos;
        const unsigned char *nl = (const unsigned char *)memchr(m + pos, '\n', sz - pos);
        pos = nl ? (size_t)(nl - m) + 1 : sz;
        if (pos == line && !nl) break;
        int f = 0, l = 0;
        if (!sw_line_ends(m, line, pos, &f, &l)) continue;
        int b = f * 26 + l;
        uint32_t delta = (uint32_t)line - last_off[b];
        wpos[b] += sw_varint_put(sw_pool + wpos[b], delta);
        last_off[b] = (uint32_t)line;
    }
}

static inline void sw_index_ready(const words *w) {
    if (!w) return;
    if (sw_idx_w != w || sw_idx_map != w->map || sw_idx_size != w->size) {
        sw_index_build(w);
    } else if (sw_keys_changed(w)) {
        sw_keys_build(w);
    }
}

/* ---- path preprocessing & resampling ---- */

static inline void sw_sorted_add(int cand[SW_END_MAX], float cd[SW_END_MAX],
                                 int *nc, int c, float d2) {
    if (*nc == SW_END_MAX && d2 >= cd[*nc - 1]) return;
    int i = *nc;
    if (i == SW_END_MAX) i = SW_END_MAX - 1;
    else (*nc)++;
    while (i > 0 && d2 < cd[i - 1]) {
        cand[i] = cand[i - 1];
        cd[i] = cd[i - 1];
        i--;
    }
    cand[i] = c;
    cd[i] = d2;
}

static inline void sw_put_cand(char best[3][32], float bsc[3], int *nb,
                               const char *s, int len, float sc) {
    if (!s || len <= 0 || len > 31) return;
    for (int i = 0; i < *nb; i++) {
        if ((int)strlen(best[i]) == len && memcmp(best[i], s, (size_t)len) == 0) {
            if (sc < bsc[i]) bsc[i] = sc;
            return;
        }
    }
    if (*nb < 3) {
        int i = (*nb)++;
        memcpy(best[i], s, (size_t)len);
        best[i][len] = 0;
        bsc[i] = sc;
    } else {
        if (sc >= bsc[2]) return;
        memcpy(best[2], s, (size_t)len);
        best[2][len] = 0;
        bsc[2] = sc;
    }
    for (int i = *nb - 1; i > 0; i--) {
        if (bsc[i - 1] <= bsc[i]) break;
        float ts = bsc[i]; bsc[i] = bsc[i - 1]; bsc[i - 1] = ts;
        char cs[32];
        memcpy(cs, best[i], 32);
        memcpy(best[i], best[i - 1], 32);
        memcpy(best[i - 1], cs, 32);
    }
}

/* Resamples a polyline of M>=2 vertices with cumulative lengths into SW_N equidistant points. */
static inline void sw_resample_poly(const float *vx, const float *vy, const float *cum, int m,
                                    float outx[SW_N], float outy[SW_N]) {
    float total = cum[m - 1];
    outx[0] = vx[0];
    outy[0] = vy[0];
    outx[SW_N - 1] = vx[m - 1];
    outy[SW_N - 1] = vy[m - 1];
    if (total <= 1e-5f) {
        for (int i = 1; i < SW_N - 1; i++) { outx[i] = vx[0]; outy[i] = vy[0]; }
        return;
    }
    float step = total / (float)(SW_N - 1);
    int j = 0;
    for (int i = 1; i < SW_N - 1; i++) {
        float target = step * (float)i;
        while (j + 1 < m - 1 && cum[j + 1] < target) j++;
        float seg = cum[j + 1] - cum[j];
        float f = seg > 1e-6f ? (target - cum[j]) / seg : 0.0f;
        if (f < 0.0f) f = 0.0f;
        else if (f > 1.0f) f = 1.0f;
        outx[i] = vx[j] + (vx[j + 1] - vx[j]) * f;
        outy[i] = vy[j] + (vy[j + 1] - vy[j]) * f;
    }
}

/* Extracts weak per-key slow-spot hints (only active when finger clearly slows below cruise speed). */
static inline int sw_speed_hints(const int (*path)[2], const int *ms, int n, float raw_len,
                                 float key_slow[26], float key_slow_t[26]) {
    for (int c = 0; c < 26; c++) { key_slow[c] = 0.0f; key_slow_t[c] = 0.0f; }
    if (n < 6 || raw_len < 1.0f) return 0;

    float avg_dt = 16.0f;
    {
        float sum = 0.0f;
        int cnt = 0;
        for (int i = 1; i < n; i++) {
            float d = (float)(ms[i] - ms[i - 1]);
            if (d > 0.0f && d < 500.0f) { sum += d; cnt++; }
        }
        if (cnt > 0) avg_dt = sum / (float)cnt;
    }
    float tot_dt = (float)(ms[n - 1] - ms[0]);
    if (tot_dt <= 1.0f || tot_dt > 10000.0f) tot_dt = avg_dt * (float)(n - 1);
    float mean_v = raw_len / tot_dt;
    if (mean_v <= 1e-4f) return 0;

    /* Find local speed at interior samples; compare against mean cruising speed. */
    float slow_thr = 0.60f * mean_v;
    float arc = 0.0f;
    float r2_lim = (0.75f * sw_pitch) * (0.75f * sw_pitch);
    float inv_2s2 = 1.0f / (2.0f * (0.45f * sw_pitch) * (0.45f * sw_pitch));
    int any = 0;

    for (int i = 1; i < n - 1; i++) {
        float sdx = (float)(path[i][0] - path[i - 1][0]);
        float sdy = (float)(path[i][1] - path[i - 1][1]);
        arc += sw_sqrtf(sdx * sdx + sdy * sdy);
        float t = arc / raw_len;
        if (t < 0.08f || t > 0.92f) continue;

        int a = i - 2 < 0 ? 0 : i - 2;
        int b = i + 2 >= n ? n - 1 : i + 2;
        float dt = (float)(ms[b] - ms[a]);
        if (dt <= 0.0f || dt > 1000.0f) dt = (float)(b - a) * avg_dt;
        float dx = (float)(path[b][0] - path[a][0]);
        float dy = (float)(path[b][1] - path[a][1]);
        float v = sw_sqrtf(dx * dx + dy * dy) / dt;
        if (v >= slow_thr) continue;

        float sl = (slow_thr - v) / slow_thr;
        float px = (float)path[i][0];
        float py = (float)path[i][1];
        for (int c = 0; c < 26; c++) {
            float kx = px - sw_kx[c], ky = py - sw_ky[c];
            float d2 = kx * kx + ky * ky;
            if (d2 >= r2_lim) continue;
            /* Rational bell (no exp): 1 / (1 + d2/(2*s^2)). */
            float w = sl / (1.0f + d2 * inv_2s2);
            if (w > key_slow[c]) {
                key_slow[c] = w;
                key_slow_t[c] = t;
                any = 1;
            }
        }
    }
    return any;
}

/* The finger passes the letters rl[0..M-1] in order: the cheapest way to say which of the SW_N places of the path belongs to which
 * letter. Cost: the squared distance at each letter, and how far the places between two letters are from the straight line. */
static inline float sw_pass(const float px[SW_N], const float py[SW_N], const int *rl, int M) {
    float cost[SW_N], next[SW_N];
    float ix = 1.0f / (SW_2SX * sw_pitch_x), iy = 1.0f / (SW_2SY * sw_pitch_y), iw = 1.0f / (SW_2WAY * sw_pitch);
    for (int i = 0; i < SW_N; i++) cost[i] = FLT_MAX;
    {
        float dx = (px[0] - sw_kx[rl[0]]) * ix, dy = (py[0] - sw_ky[rl[0]]) * iy;
        cost[0] = 0.5f * SW_2END * (dx * dx + dy * dy);
    }
    for (int j = 1; j < M; j++) {
        float ax = sw_kx[rl[j - 1]], ay = sw_ky[rl[j - 1]], bx = sw_kx[rl[j]], by = sw_ky[rl[j]];
        float ux = bx - ax, uy = by - ay, l2 = ux * ux + uy * uy;
        float way[SW_N];            /* each place: squared distance to the line of these two letters */
        for (int i = 0; i < SW_N; i++) {
            float qx = px[i] - ax, qy = py[i] - ay, t = l2 > 0 ? (qx * ux + qy * uy) / l2 : 0;
            t = t < 0 ? 0 : t > 1 ? 1 : t;
            qx -= t * ux, qy -= t * uy;
            way[i] = 0.5f * SW_2WWAY * (qx * qx + qy * qy) * iw * iw * (8.0f / SW_N);
        }
        float open = FLT_MAX;       /* the cheapest start of this leg, with the way since */
        for (int i = 0; i < SW_N; i++) {
            next[i] = FLT_MAX;
            if (i > 0) {
                if (cost[i - 1] < open) open = cost[i - 1];
                if (open < FLT_MAX) {
                    if (j < M - 1 || i == SW_N - 1) {
                        float dx = (px[i] - bx) * ix, dy = (py[i] - by) * iy;
                        next[i] = open + 0.5f * (j == M - 1 ? SW_2END : 1.0f) * (dx * dx + dy * dy);
                    }
                    open += way[i];
                }
            }
        }
        memcpy(cost, next, sizeof cost);
    }
    return cost[SW_N - 1];
}

/* ---- word recognition ---- */

static inline int slide_word(words *w, const int (*path)[2], const int *ms,
                             int n, char out[3][32]) {
    if (out) memset(out, 0, 3 * 32);
    if (!w || !w->map || !path || !ms || !out || n <= 0) return 0;

    sw_index_ready(w);
    if (n > SW_MAX_IN) n = SW_MAX_IN;

    /* 1. Build deduplicated geometric polyline and check if finger stayed on one key. */
    float gx[SW_MAX_IN], gy[SW_MAX_IN], gcum[SW_MAX_IN];
    int gm = 0;
    float x0 = (float)path[0][0], y0 = (float)path[0][1];
    float max_d2_start = 0.0f, raw_len = 0.0f;
    float sum_rx = 0.0f, sum_ry = 0.0f;

    for (int i = 0; i < n; i++) {
        float x = (float)path[i][0], y = (float)path[i][1];
        sum_rx += x;
        sum_ry += y;
        float d0x = x - x0, d0y = y - y0;
        float d02 = d0x * d0x + d0y * d0y;
        if (d02 > max_d2_start) max_d2_start = d02;
        if (i > 0) {
            float dx = x - (float)path[i - 1][0], dy = y - (float)path[i - 1][1];
            raw_len += sw_sqrtf(dx * dx + dy * dy);
        }
        if (gm == 0) {
            gx[gm] = x; gy[gm] = y; gm++;
        } else {
            float dx = x - gx[gm - 1], dy = y - gy[gm - 1];
            if (dx * dx + dy * dy >= 1.0f) {
                gx[gm] = x; gy[gm] = y; gm++;
            }
        }
    }

    /* One-letter (and single-key repeated-letter) words: only when path does not leave the key. */
    float stay_r = 0.52f * sw_pitch;
    if (max_d2_start < stay_r * stay_r && raw_len < 0.70f * sw_pitch) {
        float cx = sum_rx / (float)n;
        float cy = sum_ry / (float)n;
        float r2 = (1.55f * sw_pitch) * (1.55f * sw_pitch);
        int cands[SW_END_MAX];
        float cd[SW_END_MAX];
        int nc = 0;
        for (int c = 0; c < 26; c++) {
            float dx = cx - sw_kx[c], dy = cy - sw_ky[c];
            float d2 = dx * dx + dy * dy;
            if (d2 <= r2) sw_sorted_add(cands, cd, &nc, c, d2);
        }
        char best[3][32];
        float bsc[3];
        int nb = 0;
        memset(best, 0, sizeof best);
        const unsigned char *m = w->map;
        size_t sz = w->size;
        for (int ci = 0; ci < nc; ci++) {
            int c = cands[ci];
            int b = c * 26 + c;
            uint32_t p = sw_bstart[b], pend = sw_bstart[b + 1];
            uint32_t off = 0;
            float d = sw_sqrtf(cd[ci]) / sw_pitch;
            while (p < pend) {
                off += sw_varint_get(sw_pool, &p, pend);
                size_t we = off;
                while (we < sz && m[we] != '\t' && m[we] != '\n' && m[we] != '\r') we++;
                int wl = (int)(we - off);
                if (wl <= 0 || wl > 31) continue;
                int same = 1;
                char low[32];
                for (int i = 0; i < wl; i++) {
                    int ch = w_lower((int)m[off + (size_t)i]);
                    low[i] = (char)ch;
                    if (ch - 'a' != c) { same = 0; break; }
                }
                if (!same) continue;
                low[wl] = 0;
                float sc = d - 0.08f * (float)w_logfreq(w, off);
                sw_put_cand(best, bsc, &nb, low, wl, sc);
            }
        }
        for (int i = 0; i < nb; i++) memcpy(out[i], best[i], 32);
        return nb;
    }

    if (gm < 2) return 0;

    /* 2. Light wobble smoothing on interior points without erasing sharp turns across gaps. */
    if (gm >= 4) {
        float sx[SW_MAX_IN], sy[SW_MAX_IN];
        sx[0] = gx[0]; sy[0] = gy[0];
        sx[gm - 1] = gx[gm - 1]; sy[gm - 1] = gy[gm - 1];
        for (int i = 1; i < gm - 1; i++) {
            sx[i] = 0.2f * gx[i - 1] + 0.6f * gx[i] + 0.2f * gx[i + 1];
            sy[i] = 0.2f * gy[i - 1] + 0.6f * gy[i] + 0.2f * gy[i + 1];
        }
        memcpy(gx, sx, (size_t)gm * sizeof(float));
        memcpy(gy, sy, (size_t)gm * sizeof(float));
    }

    gcum[0] = 0.0f;
    for (int i = 1; i < gm; i++) {
        float dx = gx[i] - gx[i - 1], dy = gy[i] - gy[i - 1];
        gcum[i] = gcum[i - 1] + sw_sqrtf(dx * dx + dy * dy);
    }
    float p_len = gcum[gm - 1];
    if (p_len < 1.0f) return 0;

    /* 3. Resample input path into SW_N equidistant places. */
    float px[SW_N], py[SW_N];
    sw_resample_poly(gx, gy, gcum, gm, px, py);

    /* Centroid, scale, normalized shape, and bounding box of the input path. */
    float p_cx = 0.0f, p_cy = 0.0f;
    float p_minx = px[0], p_maxx = px[0], p_miny = py[0], p_maxy = py[0];
    for (int i = 0; i < SW_N; i++) {
        p_cx += px[i];
        p_cy += py[i];
        if (px[i] < p_minx) p_minx = px[i];
        if (px[i] > p_maxx) p_maxx = px[i];
        if (py[i] < p_miny) p_miny = py[i];
        if (py[i] > p_maxy) p_maxy = py[i];
    }
    p_cx /= (float)SW_N;
    p_cy /= (float)SW_N;

    float p_var = 0.0f;
    for (int i = 0; i < SW_N; i++) {
        float dx = px[i] - p_cx, dy = py[i] - p_cy;
        p_var += dx * dx + dy * dy;
    }
    float p_scale = sw_sqrtf(p_var / (float)SW_N);
    if (p_scale < 0.20f * sw_pitch) p_scale = 0.20f * sw_pitch;
    float inv_ps = 1.0f / p_scale;
    float psx[SW_N], psy[SW_N];
    for (int i = 0; i < SW_N; i++) {
        psx[i] = (px[i] - p_cx) * inv_ps;
        psy[i] = (py[i] - p_cy) * inv_ps;
    }

    /* 4. Per-place weights alpha[i]: ends and input-path corners weigh more. */
    float alpha[SW_N];
    float asum = 0.0f;
    for (int i = 0; i < SW_N; i++) {
        float u = (2.0f * (float)i / (float)(SW_N - 1)) - 1.0f; /* -1 .. +1 */
        float end_w = u * u;
        if (i == 0 || i == SW_N - 1) end_w = 1.5f;
        float turn = 0.0f;
        if (i > 0 && i < SW_N - 1) {
            for (int k = 1; k <= 2; k++) {
                int a = i - k < 0 ? 0 : i - k;
                int b = i + k >= SW_N ? SW_N - 1 : i + k;
                float vx1 = px[i] - px[a], vy1 = py[i] - py[a];
                float vx2 = px[b] - px[i], vy2 = py[b] - py[i];
                float d1 = sw_sqrtf(vx1 * vx1 + vy1 * vy1);
                float d2 = sw_sqrtf(vx2 * vx2 + vy2 * vy2);
                if (d1 > 1e-3f && d2 > 1e-3f) {
                    float c = (vx1 * vx2 + vy1 * vy2) / (d1 * d2);
                    if (c > 1.0f) c = 1.0f;
                    if (c < -1.0f) c = -1.0f;
                    float t = 0.5f * (1.0f - c);
                    if (t > turn) turn = t;
                }
            }
        }
        alpha[i] = 1.0f + SW_W_END * end_w + SW_W_CORNER * turn;
        asum += alpha[i];
    }
    float inv_asum = 1.0f / asum;
    for (int i = 0; i < SW_N; i++) alpha[i] *= inv_asum;

    /* Weak speed hints (0 on even-pace paths). */
    float key_slow[26], key_slow_t[26];
    int has_slow = sw_speed_hints(path, ms, n, raw_len, key_slow, key_slow_t);

    /* 5. Candidate first & last letters within ~1.6 keys of path ends. */
    int firsts[SW_END_MAX], lasts[SW_END_MAX];
    float fdist[SW_END_MAX], ldist[SW_END_MAX];
    int nf = 0, nl = 0;
    float r_end = 1.65f * sw_pitch;
    float r2_end = r_end * r_end;
    float sx_e = px[0], sy_e = py[0];
    float ex_e = px[SW_N - 1], ey_e = py[SW_N - 1];
    int near_f = 0, near_l = 0;
    float min_fd = FLT_MAX, min_ld = FLT_MAX;
    for (int c = 0; c < 26; c++) {
        float dx = sx_e - sw_kx[c], dy = sy_e - sw_ky[c];
        float d2 = dx * dx + dy * dy;
        if (d2 < min_fd) { min_fd = d2; near_f = c; }
        if (d2 <= r2_end) sw_sorted_add(firsts, fdist, &nf, c, d2);
        dx = ex_e - sw_kx[c]; dy = ey_e - sw_ky[c];
        d2 = dx * dx + dy * dy;
        if (d2 < min_ld) { min_ld = d2; near_l = c; }
        if (d2 <= r2_end) sw_sorted_add(lasts, ldist, &nl, c, d2);
    }
    float r2_fb = (2.6f * sw_pitch) * (2.6f * sw_pitch);
    if (nf == 0 && min_fd <= r2_fb) { firsts[0] = near_f; fdist[0] = min_fd; nf = 1; }
    if (nl == 0 && min_ld <= r2_fb) { lasts[0] = near_l; ldist[0] = min_ld; nl = 1; }
    if (nf == 0 || nl == 0) return 0;

    /* 6. Length & bounding-box prefilters (generous enough for noisy + cut corners). */
    float len_min = p_len * 0.45f - 0.90f * sw_pitch;
    float len_max = p_len * 1.95f + 1.60f * sw_pitch;
    float bb_pad = 2.10f * sw_pitch;
    float bb_minx = p_minx - bb_pad, bb_maxx = p_maxx + bb_pad;
    float bb_miny = p_miny - bb_pad - 0.25f * sw_pitch_y, bb_maxy = p_maxy + bb_pad;
    float min_by = -SW_BY * sw_pitch_y, max_by = SW_BY * sw_pitch_y, max_bx = SW_BX * sw_pitch_x;
    float inv_pitch = 1.0f / sw_pitch;
    float inv_N = 1.0f / (float)SW_N;

    char best[3][32];
    float bsc[3];
    int nb = 0;
    memset(best, 0, sizeof best);
    uint32_t toff[SW_TOP];
    float tsc[SW_TOP];
    int nt = 0;

    const unsigned char *m = w->map;
    size_t sz = w->size;

    for (int fi = 0; fi < nf; fi++) {
        int f = firsts[fi];
        for (int li = 0; li < nl; li++) {
            int l = lasts[li];
            int b = f * 26 + l;
            uint32_t p = sw_bstart[b], pend = sw_bstart[b + 1];
            uint32_t off = 0;

            while (p < pend) {
                off += sw_varint_get(sw_pool, &p, pend);
                size_t we = off;
                while (we < sz && m[we] != '\t' && m[we] != '\n' && m[we] != '\r') we++;
                int wl = (int)(we - off);
                if (wl < 2 || wl > 31) continue;

                char low[32];
                int rl[32];
                int M = 0;
                float w_len = 0.0f;
                int bbox_ok = 1;
                for (int i = 0; i < wl; i++) {
                    int ch = w_lower((int)m[off + (size_t)i]);
                    low[i] = (char)ch;
                    int ci = ch - 'a';
                    if (M == 0 || ci != rl[M - 1]) {
                        if (M > 0) w_len += sw_kdist[rl[M - 1]][ci];
                        float kx = sw_kx[ci], ky = sw_ky[ci];
                        if (kx < bb_minx || kx > bb_maxx || ky < bb_miny || ky > bb_maxy) {
                            bbox_ok = 0;
                            break;
                        }
                        rl[M++] = ci;
                    }
                }
                if (!bbox_ok || M < 2) continue;
                if (w_len < len_min || w_len > len_max) continue;
                low[wl] = 0;

                /* Build ideal vertex polyline and resample into SW_N points. */
                float vx[32], vy[32], vcum[32];
                vx[0] = sw_kx[rl[0]];
                vy[0] = sw_ky[rl[0]];
                vcum[0] = 0.0f;
                for (int j = 1; j < M; j++) {
                    vx[j] = sw_kx[rl[j]];
                    vy[j] = sw_ky[rl[j]];
                    vcum[j] = vcum[j - 1] + sw_kdist[rl[j - 1]][rl[j]];
                }
                float wx[SW_N], wy[SW_N];
                sw_resample_poly(vx, vy, vcum, M, wx, wy);

                float w_cx = 0.0f, w_cy = 0.0f;
                for (int i = 0; i < SW_N; i++) { w_cx += wx[i]; w_cy += wy[i]; }
                w_cx *= inv_N;
                w_cy *= inv_N;

                /* The whole path may lie a little off. */
                float by = p_cy - w_cy;
                if (by < min_by) by = min_by;
                else if (by > max_by) by = max_by;
                float bx = p_cx - w_cx;
                if (bx < -max_bx) bx = -max_bx;
                else if (bx > max_bx) bx = max_bx;

                /* Single pass for weighted location MSE, word variance, and shape dot product. */
                float loc_mse = 0.0f, w_var = 0.0f, sdot = 0.0f;
                for (int i = 0; i < SW_N; i++) {
                    float dx = (px[i] - bx) - wx[i];
                    float dy = (py[i] - by) - wy[i];
                    loc_mse += alpha[i] * (dx * dx + dy * dy);
                    float uwx = wx[i] - w_cx;
                    float uwy = wy[i] - w_cy;
                    w_var += uwx * uwx + uwy * uwy;
                    sdot += psx[i] * uwx + psy[i] * uwy;
                }

                float loc = sw_sqrtf(loc_mse) * inv_pitch;
                float w_scale = sw_sqrtf(w_var * inv_N);
                float shp_sq = 2.0f;
                if (w_scale > 1e-3f) {
                    shp_sq = 2.0f - (2.0f * sdot * inv_N) / w_scale;
                    if (shp_sq < 0.0f) shp_sq = 0.0f;
                }
                float shp = sw_sqrtf(shp_sq);
                float len_err = sw_fabsf(p_len - w_len) / (p_len + w_len + sw_pitch);

                float geom = SW_W_LOC * loc + SW_W_SHP * shp + SW_W_LEN * len_err;

                /* Early skip before parsing frequency if even max frequency + speed cannot enter top 3. */
                if (nt == SW_TOP && geom - SW_W_FREQ * 24.5f - SW_W_SPEED * 1.5f >= tsc[SW_TOP - 1]) continue;

                float speed_bonus = 0.0f;
                if (has_slow && M > 2 && w_len > 1.0f) {
                    float inv_wl = 1.0f / w_len;
                    for (int j = 1; j < M - 1; j++) {
                        int ci = rl[j];
                        float sl = key_slow[ci];
                        if (sl > 0.0f) {
                            float dt_t = sw_fabsf(vcum[j] * inv_wl - key_slow_t[ci]);
                            if (dt_t < 0.25f) speed_bonus += sl * (1.0f - dt_t * 4.0f);
                        }
                    }
                    if (speed_bonus > 1.5f) speed_bonus = 1.5f;
                }

                float sc = geom - SW_W_SPEED * speed_bonus - SW_W_FREQ * (float)w_logfreq(w, off);
                if (nt == SW_TOP && sc >= tsc[SW_TOP - 1]) continue;
                int at = nt < SW_TOP ? nt++ : SW_TOP - 1;
                while (at > 0 && tsc[at - 1] > sc) tsc[at] = tsc[at - 1], toff[at] = toff[at - 1], at--;
                tsc[at] = sc, toff[at] = off;
            }
        }
    }

    for (int i = 0; i < nt; i++) {
        char low[32];
        int wl = 0, rl[32], M = 0;
        for (size_t j = toff[i]; j < sz && wl < 31 && m[j] != '\t' && m[j] != '\n' && m[j] != '\r'; j++) {
            int c = w_lower((int)m[j]) - 'a';
            low[wl++] = (char)(c + 'a');
            if (!M || rl[M - 1] != c) rl[M++] = c;
        }
        low[wl] = 0;
        sw_put_cand(best, bsc, &nb, low, wl, sw_pass(px, py, rl, M) - SW_2FREQ * (float)w_logfreq(w, toff[i]) + SW_2PASS * tsc[i]);
    }
    for (int i = 0; i < nb; i++) memcpy(out[i], best[i], 32);
    return nb;
}

/* ---- slide vs tap / quick-tap jump detector ---- */

static inline int slide_is(words *w, const int (*path)[2], const int *ms, int n) {
    if (!w || !path || !ms || n < 4) return 0;

    float minx = FLT_MAX, maxx = -FLT_MAX, miny = FLT_MAX, maxy = -FLT_MAX;
    float raw_len = 0.0f, max_step = 0.0f, sec_step = 0.0f;

    for (int i = 0; i < n; i++) {
        /* 5-point box smooth matches original extent behaviour against edge jitter. */
        int a = i - 2 < 0 ? 0 : i - 2;
        int b = i + 2 >= n ? n - 1 : i + 2;
        float sx = 0.0f, sy = 0.0f;
        for (int j = a; j <= b; j++) {
            sx += (float)path[j][0];
            sy += (float)path[j][1];
        }
        float inv = 1.0f / (float)(b - a + 1);
        sx *= inv;
        sy *= inv;
        if (sx < minx) minx = sx;
        if (sx > maxx) maxx = sx;
        if (sy < miny) miny = sy;
        if (sy > maxy) maxy = sy;

        if (i > 0) {
            float dx = (float)(path[i][0] - path[i - 1][0]);
            float dy = (float)(path[i][1] - path[i - 1][1]);
            float d = sw_sqrtf(dx * dx + dy * dy);
            raw_len += d;
            if (d > max_step) { sec_step = max_step; max_step = d; }
            else if (d > sec_step) { sec_step = d; }
        }
    }

    /* Reject taps / smears under 60 px extent. */
    float dx = maxx - minx, dy = maxy - miny;
    if (dx * dx + dy * dy <= 60.0f * 60.0f) return 0;

    /* Reject panel-joined quick taps: a single large jump without real sliding steps. */
    if (max_step > 280.0f || (max_step > 160.0f && max_step > 0.45f * raw_len)) return 0; /* a fast finger makes big steps too, but many */
    if (max_step > 55.0f && max_step > 0.60f * raw_len && sec_step < 15.0f) return 0;

    return 1;
}

#endif
