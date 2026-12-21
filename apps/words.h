/* words.h - compact word list and touch-aware correction, C11 + libc only */
#ifndef WORDS_H
#define WORDS_H

#ifndef _POSIX_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#endif

#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/mman.h>
#include <sys/stat.h>

typedef struct words words;

struct words {
    unsigned char *map;
    size_t size;
    uint32_t *slots;
    uint32_t cap;
    uint32_t nwords;
    int keyx[256], keyy[256];
    unsigned char keyok[256];
    char last_typed[64];
    char last_best[32];
    double last_margin;
    double last_touch;
    int last_n;
    int last_sure;
};

/* ---- small helpers ---- */

static inline int w_lower(int c) {
    return (c >= 'A' && c <= 'Z') ? c + 32 : c;
}

static inline uint32_t w_hash(const unsigned char *s, int len) {
    uint32_t h = 2166136261u;
    for (int i = 0; i < len; i++) {
        unsigned char c = s[i];
        if (c >= 'A' && c <= 'Z') c = (unsigned char)(c + 32);
        h = (h ^ c) * 16777619u;
    }
    return h;
}

/* slot value is offset+1, 0 means empty; a marked word (count 0) has W_BLOCKED set in the raw lookup */
#define W_BLOCKED 0x80000000u
static inline uint32_t w_lookup_raw(const words *w, const unsigned char *s, int len) {
    if (!w || len <= 0 || len > 31 || w->cap == 0) return 0;
    uint32_t mask = w->cap - 1;
    uint32_t i = w_hash(s, len) & mask;
    const unsigned char *m = w->map;
    size_t sz = w->size;
    for (uint32_t step = 0; step < w->cap; step++) {
        uint32_t v = w->slots[i];
        if (!v) return 0;
        size_t off = (size_t)(v - 1);
        int ok = 1;
        if (off < sz) {
            for (int j = 0; j < len; j++) {
                if (off + (size_t)j >= sz) { ok = 0; break; }
                unsigned char a = m[off + (size_t)j];
                if (a >= 'A' && a <= 'Z') a = (unsigned char)(a + 32);
                if (a != s[j]) { ok = 0; break; }
            }
            if (ok) {
                if (off + (size_t)len < sz) {
                    unsigned char d = m[off + (size_t)len];
                    if (d != '\t' && d != '\n' && d != '\r') ok = 0;
                }
            }
        } else ok = 0;
        if (ok) {
            size_t p = off + (size_t)len;
            if (p < sz && m[p] == '\t') {
                p++;
                if (p < sz && m[p] == '0' && (p + 1 >= sz || m[p + 1] == '\n' || m[p + 1] == '\r'))
                    v |= W_BLOCKED;
            }
            return v;
        }
        i = (i + 1) & mask;
    }
    return 0;
}
static inline uint32_t w_lookup(const words *w, const unsigned char *s, int len) {
    uint32_t v = w_lookup_raw(w, s, len);
    return (v & W_BLOCKED) ? 0 : v;
}

/* ln(1+x) without libm; counts are clamped while parsing */
static inline double w_log1p_u64(unsigned long long x) {
    if (x >= 1000000000000000ull) x = 1000000000000000ull;
    x++;
    if (x <= 1) return 0.0;
    int e = 63 - __builtin_clzll(x);
    double m = (double)x / (double)(1ull << e);
    double u = (m - 1.0) / (m + 1.0);
    double u2 = u * u;
    double l = 2.0 * u * (1.0 + u2 * (1.0 / 3.0 + u2 * (1.0 / 5.0 +
               u2 * (1.0 / 7.0 + u2 * (1.0 / 9.0)))));
    return e * 0.69314718055994530942 + l;
}

static inline double w_logfreq(const words *w, size_t off) {
    const unsigned char *m = w->map;
    size_t sz = w->size;
    size_t p = off;
    while (p < sz && m[p] != '\t' && m[p] != '\n' && m[p] != '\r') p++;
    unsigned long long c = 1;
    if (p < sz && m[p] == '\t') {
        p++;
        while (p < sz && (m[p] == ' ' || m[p] == '\t')) p++;
        c = 0;
        int any = 0;
        while (p < sz && m[p] >= '0' && m[p] <= '9') {
            if (c < 1000000000000000ull) c = c * 10 + (unsigned)(m[p] - '0');
            any = 1;
            p++;
        }
        if (!any) c = 1;
    }
    return w_log1p_u64(c);
}

/* ---- open / keys ---- */

static inline words *words_open(const char *file) {
    if (!file) return NULL;
    int fd = open(file, O_RDONLY);
    if (fd < 0) return NULL;
    struct stat st;
    if (fstat(fd, &st) != 0 || st.st_size <= 0 ||
        (unsigned long long)st.st_size > 0xFFFFFFFEull) {
        close(fd);
        return NULL;
    }
    size_t sz = (size_t)st.st_size;
    void *m = mmap(NULL, sz, PROT_READ, MAP_PRIVATE, fd, 0);
    close(fd);
    if (m == MAP_FAILED) return NULL;

    const unsigned char *map = (const unsigned char *)m;
    uint32_t count = 0;
    size_t pos = 0;
    while (pos < sz) {
        size_t line = pos;
        while (pos < sz && map[pos] != '\n') pos++;
        size_t end = pos;
        if (pos < sz) pos++;
        if (end > line && map[end - 1] == '\r') end--;
        size_t we = line;
        while (we < end && map[we] != '\t') we++;
        size_t wl = we - line;
        if (wl > 0 && wl <= 31) count++;
    }

    words *w = (words *)calloc(1, sizeof(*w));
    if (!w) { munmap(m, sz); return NULL; }
    w->map = (unsigned char *)m;
    w->size = sz;
    w->nwords = count;

    uint32_t cap = 16;
    unsigned long long want = (unsigned long long)count +
                              (unsigned long long)count / 4ull + 1ull;
    while (cap < want && cap < (1u << 20)) cap <<= 1;
    w->cap = cap;
    w->slots = (uint32_t *)calloc(cap, sizeof(uint32_t));
    if (!w->slots) {
        munmap(m, sz);
        free(w);
        return NULL;
    }

    pos = 0;
    while (pos < sz) {
        size_t line = pos;
        while (pos < sz && map[pos] != '\n') pos++;
        size_t end = pos;
        if (pos < sz) pos++;
        if (end > line && map[end - 1] == '\r') end--;
        size_t we = line;
        while (we < end && map[we] != '\t') we++;
        size_t wl = we - line;
        if (wl == 0 || wl > 31 || line > 0xFFFFFFFEull) continue;
        uint32_t v = (uint32_t)(line + 1);
        uint32_t mask = cap - 1;
        uint32_t i = w_hash(map + line, (int)wl) & mask;
        for (uint32_t step = 0; step < cap; step++) {
            if (!w->slots[i]) {
                w->slots[i] = v;
                break;
            }
            i = (i + 1) & mask;
        }
    }
    return w;
}

static inline void words_keys(words *w, const int (*at)[2], const char *letters, int n) {
    if (!w || !at || !letters || n <= 0) return;
    for (int i = 0; i < n; i++) {
        unsigned char c = (unsigned char)letters[i];
        if (!c) continue;
        w->keyx[c] = at[i][0];
        w->keyy[c] = at[i][1];
        w->keyok[c] = 1;
        unsigned char lc = (unsigned char)w_lower(c);
        if (lc != c) {
            w->keyx[lc] = at[i][0];
            w->keyy[lc] = at[i][1];
            w->keyok[lc] = 1;
        }
    }
}

/* ---- correction ---- */

#define W_SIGX 25.0
#define W_SIGY 20.0
#define W_FREQ 0.40
#define W_SPLIT 2.50
#define W_TOUCHCAP 2.5
#define W_DEL 2.5
#define W_INS 0.0
#define W_SWAP 0.0
#define W_SURE_MARGIN 4.0

typedef struct {
    char s[32];
    int len;
    double score;
    double touch;
} wcand;

static inline int w_have_touch(const int (*touch)[2], int i, int ntouch) {
    if (!touch || i < 0 || i >= ntouch) return 0;
    if (touch[i][0] == INT_MIN && touch[i][1] == INT_MIN) return 0;
    return 1;
}

static inline double w_key_cost(const words *w, unsigned char c, const int *p, int have) {
    if (!have || !w->keyok[c]) return 0.0;
    double dx = (double)p[0] - (double)w->keyx[c];
    double dy = (double)p[1] - (double)w->keyy[c];
    double cst = 0.5 * ((dx * dx) / (W_SIGX * W_SIGX) +
                        (dy * dy) / (W_SIGY * W_SIGY));
    return cst > W_TOUCHCAP ? W_TOUCHCAP : cst;
}

/* best touch cost among direct, swapped, inserted/removed letter alignments */
static inline double w_align_cost(const words *w, const char *t, int n,
                                  const int (*touch)[2], int ntouch,
                                  const char *c, int m) {
    const double big = 1e100;
    double best = big;

    if (n == m) {
        double a = 0.0;
        for (int i = 0; i < n; i++) {
            const int *p = NULL;
            int have = w_have_touch(touch, i, ntouch);
            if (have) p = touch[i];
            a += w_key_cost(w, (unsigned char)c[i], p, have);
        }
        best = a;
        /* swapped letters: try touches paired with the other letter too */
        int diff = 0, d1 = -1, d2 = -1;
        for (int i = 0; i < n; i++) {
            if (t[i] != c[i]) { diff++; if (d1 < 0) d1 = i; else d2 = i; }
        }
        if (diff == 2 && d2 == d1 + 1 && t[d1] == c[d2] && t[d2] == c[d1]) {
            double b = 0.0;
            for (int i = 0; i < n; i++) {
                int j = i;
                if (i == d1) j = d2;
                else if (i == d2) j = d1;
                const int *p = NULL;
                int have = w_have_touch(touch, j, ntouch);
                if (have) p = touch[j];
                b += w_key_cost(w, (unsigned char)c[i], p, have);
            }
            if (b < best) best = b;
        }
    } else if (m == n + 1) {
        for (int k = 0; k < m; k++) {
            int ok = 1;
            for (int j = 0; j < k; j++)
                if (c[j] != t[j]) { ok = 0; break; }
            if (ok)
                for (int j = k + 1; j < m; j++)
                    if (c[j] != t[j - 1]) { ok = 0; break; }
            if (!ok) continue;
            double a = 0.0;
            for (int j = 0; j < m; j++) {
                if (j == k) continue;
                int ti = (j < k) ? j : j - 1;
                const int *p = NULL;
                int have = w_have_touch(touch, ti, ntouch);
                if (have) p = touch[ti];
                a += w_key_cost(w, (unsigned char)c[j], p, have);
            }
            if (a < best) best = a;
        }
    } else if (n == m + 1) {
        for (int k = 0; k < n; k++) {
            int ok = 1;
            for (int j = 0; j < k; j++)
                if (t[j] != c[j]) { ok = 0; break; }
            if (ok)
                for (int j = k + 1; j < n; j++)
                    if (t[j] != c[j - 1]) { ok = 0; break; }
            if (!ok) continue;
            double a = 0.0;
            for (int j = 0; j < m; j++) {
                int ti = (j < k) ? j : j + 1;
                const int *p = NULL;
                int have = w_have_touch(touch, ti, ntouch);
                if (have) p = touch[ti];
                a += w_key_cost(w, (unsigned char)c[j], p, have);
            }
            if (a < best) best = a;
        }
    }
    if (best >= big / 2) {
        /* fallback: direct positional score */
        best = 0.0;
        int lim = n < m ? n : m;
        for (int i = 0; i < lim; i++) {
            const int *p = NULL;
            int have = w_have_touch(touch, i, ntouch);
            if (have) p = touch[i];
            best += w_key_cost(w, (unsigned char)c[i], p, have);
        }
    }
    return best;
}

static inline void w_add_cand(wcand *a, int *n, const char *s, int len,
                              double score, double touch) {
    const int maxn = 6;
    for (int i = 0; i < *n; i++) {
        if (a[i].len == len && memcmp(a[i].s, s, (size_t)len) == 0) {
            if (score < a[i].score) a[i].score = score;
            if (touch < a[i].touch) a[i].touch = touch;
            return;
        }
    }
    if (*n < maxn) {
        int i = (*n)++;
        memcpy(a[i].s, s, (size_t)len);
        a[i].s[len] = 0;
        a[i].len = len;
        a[i].score = score;
        a[i].touch = touch;
    } else {
        int worst = maxn - 1;
        if (score >= a[worst].score) return;
        memcpy(a[worst].s, s, (size_t)len);
        a[worst].s[len] = 0;
        a[worst].len = len;
        a[worst].score = score;
        a[worst].touch = touch;
    }
    /* insertion sort small array by score */
    for (int i = *n - 1; i > 0; i--) {
        if (a[i - 1].score <= a[i].score) break;
        wcand t = a[i]; a[i] = a[i - 1]; a[i - 1] = t;
    }
}

static inline int w_style(const char *s, int len, char *low) {
    int has_up = 0, has_low = 0;
    for (int i = 0; i < len; i++) {
        unsigned char c = (unsigned char)s[i];
        if ((c >= '0' && c <= '9') || c == '/' || c == '@' || c == '_') return -1;
        if (c < 128 && !((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z'))) return -1;
        if (c >= 'A' && c <= 'Z') has_up = 1;
        if (c >= 'a' && c <= 'z') has_low = 1;
        low[i] = (char)w_lower(c);
    }
    low[len] = 0;
    if (!has_up) return 0;
    if (!has_low) return 2;
    if (!(s[0] >= 'A' && s[0] <= 'Z')) return -1;
    for (int i = 1; i < len; i++)
        if (s[i] >= 'A' && s[i] <= 'Z') return -1;
    return 1;
}

static inline void w_put_out(char out[32], const char *s, int len, int style) {
    for (int i = 0; i < len; i++) {
        unsigned char c = (unsigned char)s[i];
        if (c >= 'a' && c <= 'z') {
            if (style == 2 || (style == 1 && i == 0)) c = (unsigned char)(c - 32);
        }
        out[i] = (char)c;
    }
    out[len] = 0;
}

static inline int words_fix(words *w, const char *typed, const int (*touch)[2],
                            int n, char out[3][32]) {
    if (!out) return 0;
    memset(out, 0, 3 * 32);
    if (w) {
        w->last_typed[0] = 0;
        w->last_best[0] = 0;
        w->last_sure = 0;
    }
    if (!w || !typed) return 0;
    int len = 0;
    while (len < 64 && typed[len]) len++;
    if (len <= 0 || len > 32) return 0;
    if (n < 0) return 0;
    int nt = n < len ? n : len;

    char t[40], low[40];
    int style = w_style(typed, len, low);
    if (style < 0) return 0;
    for (int i = 0; i < len; i++) t[i] = low[i];
    t[len] = 0;

    wcand cands[6];
    int nc = 0;
    uint32_t exact = w_lookup_raw(w, (const unsigned char *)t, len);
    if (exact & W_BLOCKED) return 0; /* marked word: never offered, and exact typing stays as typed */

    char buf[40];
    /* deletion from typed */
    for (int i = 0; i < len; i++) {
        int m = len - 1;
        if (m < 1 || m > 31) continue;
        int k = 0;
        for (int j = 0; j < len; j++) if (j != i) buf[k++] = t[j];
        buf[m] = 0;
        uint32_t v = w_lookup(w, (const unsigned char *)buf, m);
        if (v) {
            double tc = w_align_cost(w, t, len, touch, nt, buf, m);
            double sc = tc - W_FREQ * w_logfreq(w, (size_t)(v - 1)) + W_DEL;
            w_add_cand(cands, &nc, buf, m, sc, tc);
        }
    }
    /* substitution */
    if (len <= 31) {
        for (int i = 0; i < len; i++) {
            char old = t[i];
            for (int a = 0; a < 26; a++) {
                char c = (char)('a' + a);
                if (c == old) continue;
                t[i] = c;
                uint32_t v = w_lookup(w, (const unsigned char *)t, len);
                if (v) {
                    double tc = w_align_cost(w, low, len, touch, nt, t, len);
                    double sc = tc - W_FREQ * w_logfreq(w, (size_t)(v - 1));
                    w_add_cand(cands, &nc, t, len, sc, tc);
                }
            }
            t[i] = old;
        }
    }
    /* insertion (also a doubled letter lost) */
    if (len + 1 <= 31) {
        for (int i = 0; i <= len; i++) {
            for (int a = 0; a < 26; a++) {
                char c = (char)('a' + a);
                int k = 0;
                for (int j = 0; j < i; j++) buf[k++] = t[j];
                buf[k++] = c;
                for (int j = i; j < len; j++) buf[k++] = t[j];
                buf[k] = 0;
                uint32_t v = w_lookup(w, (const unsigned char *)buf, len + 1);
                if (v) {
                    double tc = w_align_cost(w, t, len, touch, nt, buf, len + 1);
                    double sc = tc - W_FREQ * w_logfreq(w, (size_t)(v - 1)) + W_INS;
                    w_add_cand(cands, &nc, buf, len + 1, sc, tc);
                }
            }
        }
    }
    /* swapped pair */
    if (len <= 31) {
        for (int i = 0; i + 1 < len; i++) {
            if (t[i] == t[i + 1]) continue;
            char a = t[i], b = t[i + 1];
            t[i] = b; t[i + 1] = a;
            uint32_t v = w_lookup(w, (const unsigned char *)t, len);
            if (v) {
                double tc = w_align_cost(w, low, len, touch, nt, t, len);
                double sc = tc - W_FREQ * w_logfreq(w, (size_t)(v - 1)) + W_SWAP;
                w_add_cand(cands, &nc, t, len, sc, tc);
            }
            t[i] = a; t[i + 1] = b;
        }
    }
    /* missing space between two listed words */
    if (len + 1 <= 31) {
        for (int k = 1; k < len; k++) {
            uint32_t v1 = w_lookup(w, (const unsigned char *)t, k);
            if (!v1) continue;
            uint32_t v2 = w_lookup(w, (const unsigned char *)(t + k), len - k);
            if (!v2) continue;
            int m = len + 1;
            char sp[40];
            for (int j = 0; j < k; j++) sp[j] = t[j];
            sp[k] = ' ';
            for (int j = k; j < len; j++) sp[j + 1] = t[j];
            sp[m] = 0;
            double tc = w_align_cost(w, t, len, touch, nt, sp, m);
            double lf = 0.5 * (w_logfreq(w, (size_t)(v1 - 1)) +
                               w_logfreq(w, (size_t)(v2 - 1))) - W_SPLIT;
            double sc = tc - W_FREQ * lf;
            w_add_cand(cands, &nc, sp, m, sc, tc);
        }
    }

    int count = 0;
    w->last_margin = 0.0;
    w->last_touch = 0.0;
    w->last_n = nc;

    if (exact) {
        w_put_out(out[0], t, len, style);
        count = 1;
        for (int i = 0; i < nc && count < 3; i++)
            w_put_out(out[count++], cands[i].s, cands[i].len, style);
    } else if (nc > 0) {
        for (int i = 0; i < nc && count < 3; i++)
            w_put_out(out[count++], cands[i].s, cands[i].len, style);
    }

    strncpy(w->last_typed, typed, sizeof(w->last_typed) - 1);
    if (count > 0) strncpy(w->last_best, out[0], sizeof(w->last_best) - 1);
    w->last_margin = (nc >= 2) ? (cands[1].score - cands[0].score) : 1e30;
    if (nc >= 1) w->last_touch = cands[0].touch;

    if (!exact && count > 0) {
        if (w->last_margin > W_SURE_MARGIN && nc >= 1) {
            if (strcmp(typed, out[0]) != 0) w->last_sure = 1;
        }
    }
    return count;
}

static inline int words_sure(words *w, const char *typed, const char *best) {
    if (!w || !typed || !best) return 0;
    if (strcmp(typed, best) == 0) return 0;
    if (strcmp(w->last_typed, typed) != 0 ||
        strcmp(w->last_best, best) != 0) {
        int len = 0;
        while (len < 64 && typed[len]) len++;
        if (len <= 0 || len > 32) return 0;
        char tmp[3][32];
        int cnt = words_fix(w, typed, NULL, len, tmp);
        if (cnt <= 0 || strcmp(tmp[0], best) != 0) return 0;
    }
    return w->last_sure;
}

#undef W_SIGX
#undef W_SIGY
#undef W_FREQ
#undef W_SPLIT
#undef W_TOUCHCAP
#undef W_DEL
#undef W_INS
#undef W_SWAP
#undef W_SURE_MARGIN

#endif
