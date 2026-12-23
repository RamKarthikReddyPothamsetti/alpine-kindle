/* rules.c: see rules.h. */
#include "rules.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void wipe(void *p, size_t n) { volatile unsigned char *v = p; while (n--) *v++ = 0; }

int ssid_parse(const char *in, ssid *out) {
    int n = 0, zero = 1;
    memset(out, 0, sizeof *out);
    while (*in) {
        unsigned char c = (unsigned char)*in++;
        if (c == '\\') {
            c = (unsigned char)*in++;
            if (c == 'x') {
                if (strspn(in, "0123456789abcdefABCDEF") < 2) return -1;
                char h[3] = {in[0], in[1], 0};
                c = (unsigned char)strtol(h, 0, 16), in += 2;
            } else if (c && strchr("ntre\\\"", c)) c = c == 'n' ? '\n' : c == 't' ? '\t' : c == 'r' ? '\r' : c == 'e' ? 27 : c;
            else return -1;
        }
        if (n == 32) return -1;
        out->b[n++] = c, zero &= c == 0;
    }
    out->n = n;
    return zero ? 0 : n;
}
int ssid_same(const ssid *a, const ssid *b) { return a->n == b->n && !memcmp(a->b, b->b, (size_t)a->n); }
void ssid_hex(const ssid *s, char out[65]) { for (int i = 0; i < s->n; i++) snprintf(out + 2 * i, 3, "%02x", s->b[i]); out[2 * s->n] = 0; }
void ssid_escape(const ssid *s, char out[140]) {
    int o = 0;
    for (int i = 0; i < s->n; i++) {
        unsigned char c = s->b[i];
        if (c == '"' || c == '\\') o += snprintf(out + o, 3, "\\%c", c);
        else if (c == 27) o += snprintf(out + o, 3, "\\e");
        else if (c == '\n' || c == '\r' || c == '\t') o += snprintf(out + o, 3, "\\%c", c == '\n' ? 'n' : c == '\r' ? 'r' : 't');
        else if (c < 32 || c >= 127) o += snprintf(out + o, 5, "\\x%02x", c);
        else out[o++] = (char)c;
    }
    out[o] = 0;
}
void ssid_show(const ssid *s, char out[100]) {
    int o = 0;
    for (int i = 0; i < s->n && o < 96; i++) {
        unsigned char c = s->b[i];
        int len = c < 0x80 ? 1 : (c & 0xe0) == 0xc0 ? 2 : (c & 0xf0) == 0xe0 ? 3 : (c & 0xf8) == 0xf0 ? 4 : 0, ok = len > 0 && i + len <= s->n && (len > 1 || c >= 32) && c != 127;
        for (int k = 1; ok && k < len; k++) ok = (s->b[i + k] & 0xc0) == 0x80;
        if (!ok) { out[o++] = '?'; continue; }
        memcpy(out + o, s->b + i, (size_t)len), o += len, i += len - 1;
    }
    out[o] = 0;
}

/* Lines of a reply, without a last line that was cut off. */
static char *next_line(char **p) {
    char *end = *p ? strchr(*p, '\n') : 0, *line = *p;
    if (!end) { *p = 0; return 0; }
    *end = 0, *p = end + 1;
    return line;
}
int seen_parse(const char *text, seen *out, int most) {
    char copy[16384], *p = copy;
    int n = 0;
    snprintf(copy, sizeof copy, "%s", text);
    if (!next_line(&p)) return 0; /* the header */
    for (char *line; (line = next_line(&p));) {
        char *f[5] = {line};
        int k = 1;
        for (char *q = line; *q && k < 5; q++) if (*q == '\t') *q = 0, f[k++] = q + 1;
        seen s = {0};
        if (k < 5 || ssid_parse(f[4], &s.name) <= 0) continue;
        s.level = atoi(f[2]), s.secure = strstr(f[3], "WPA") || strstr(f[3], "WEP") || strstr(f[3], "RSN");
        s.eap = strstr(f[3], "EAP") && !strstr(f[3], "PSK") && !strstr(f[3], "SAE"); /* a network that takes a password or a login is joined with the password */
        int at = -1;
        for (int i = 0; i < n; i++) if (ssid_same(&out[i].name, &s.name)) at = i;
        if (at >= 0) { if (s.level > out[at].level) out[at].level = s.level; }
        else if (n < most) out[n++] = s;
    }
    for (int i = 1; i < n; i++) for (int j = i; j > 0 && out[j].level > out[j - 1].level; j--) { seen t = out[j]; out[j] = out[j - 1], out[j - 1] = t; }
    return n;
}
int known_parse(const char *text, known *out, int most) {
    char copy[8192], *p = copy;
    int n = 0;
    snprintf(copy, sizeof copy, "%s", text);
    char *head = next_line(&p);
    if (!head || strncmp(head, "network id /", 12)) return -1;
    for (char *line; (line = next_line(&p));) {
        char *id = strsep(&line, "\t"), *name = strsep(&line, "\t"), *bssid = strsep(&line, "\t"), *flags = strsep(&line, "\t");
        if (!id || !name || !bssid || strspn(id, "0123456789") != strlen(id) || !*id || strlen(id) > 6 || n == most) return -1;
        known k = {.id = atoi(id)};
        if (ssid_parse(name, &k.name) < 0) k.name.n = 0; /* its name is unreadable: it stays in the list, and matches nothing */
        k.off = flags && strstr(flags, "[DISABLED]"), k.temp = flags && strstr(flags, "[TEMP-DISABLED]"), k.current = flags && strstr(flags, "[CURRENT]");
        for (int i = 0; i < n; i++) if (out[i].id == k.id) return -1;
        out[n++] = k;
    }
    return n;
}
int value_of(const char *text, const char *key, char *out, size_t room) {
    size_t k = strlen(key);
    for (const char *l = text; l && *l; l = strchr(l, '\n') ? strchr(l, '\n') + 1 : 0) {
        if (strncmp(l, key, k) || l[k] != '=') continue;
        size_t n = strcspn(l + k + 1, "\n");
        if (n >= room) return 0;
        memcpy(out, l + k + 1, n), out[n] = 0;
        return 1;
    }
    return 0;
}
int status_parse(const char *text, link_status *s) {
    char v[64];
    memset(s, 0, sizeof *s), s->id = -1;
    if (!value_of(text, "wpa_state", s->state, sizeof s->state)) return 0;
    value_of(text, "ip_address", s->ip, sizeof s->ip);
    char raw[140];
    if (value_of(text, "ssid", raw, sizeof raw) && ssid_parse(raw, &s->name) < 0) s->name.n = 0;
    if (value_of(text, "id", v, sizeof v) && *v && strspn(v, "0123456789") == strlen(v) && strlen(v) <= 6) s->id = atoi(v);
    return 1;
}

int strength(int level) { return level >= -60 ? STRONG : level >= -72 ? FAIR : level >= -82 ? WEAK : TOO_WEAK; }
const char *strength_words(int level) { return (const char *const[]){"Strong", "Fair", "Weak", "Weak"}[strength(level)]; }

int password_check(const char *pw) {
    size_t n = strlen(pw);
    for (size_t i = 0; i < n; i++) if ((unsigned char)pw[i] < 32 || pw[i] == 127) return PASSWORD_BAD;
    if (n == 64 && strspn(pw, "0123456789abcdefABCDEF") == 64) return PASSWORD_OK;
    return n < 8 ? PASSWORD_SHORT : n > 63 ? PASSWORD_LONG : PASSWORD_OK;
}

/* The NT hash of a login: MD4 of the password as UTF-16 little endian. MD4 (RFC 1320) is written here from its definition: three rounds of 16 steps over blocks of 64 bytes. */
static unsigned rol(unsigned x, int k) { return x << k | x >> (32 - k); }
static void md4(const unsigned char *in, size_t n, unsigned char out[16]) {
    static const int turn[3][4] = {{3, 7, 11, 19}, {3, 5, 9, 13}, {3, 9, 11, 15}};
    static const int third[16] = {0, 8, 4, 12, 2, 10, 6, 14, 1, 9, 5, 13, 3, 11, 7, 15};
    unsigned char block[128] = {0};                               /* the message, one bit, zeros, and its length in bits: at most two blocks */
    unsigned h[4] = {0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476};
    size_t total = n + 9 <= 64 ? 64 : 128;
    memcpy(block, in, n), block[n] = 0x80;
    for (int i = 0; i < 8; i++) block[total - 8 + (size_t)i] = (unsigned char)((n * 8) >> (8 * i));
    for (size_t at = 0; at < total; at += 64) {
        unsigned x[16], v[4] = {h[0], h[1], h[2], h[3]};
        for (int i = 0; i < 16; i++) x[i] = block[at + 4 * (size_t)i] | block[at + 4 * (size_t)i + 1] << 8 | block[at + 4 * (size_t)i + 2] << 16 | (unsigned)block[at + 4 * (size_t)i + 3] << 24;
        for (int step = 0; step < 48; step++) {
            int round = step / 16, i = step % 16, w = round == 0 ? i : round == 1 ? i % 4 * 4 + i / 4 : third[i];
            unsigned b = v[1], c = v[2], d = v[3];
            unsigned f = round == 0 ? (b & c) | (~b & d) : round == 1 ? (b & c) | (b & d) | (c & d) : b ^ c ^ d;
            unsigned t = rol(v[0] + f + x[w] + (round == 1 ? 0x5a827999u : round == 2 ? 0x6ed9eba1u : 0u), turn[round][i % 4]);
            v[0] = d, v[3] = c, v[2] = b, v[1] = t;
        }
        for (int i = 0; i < 4; i++) h[i] += v[i];
    }
    for (int i = 0; i < 16; i++) out[i] = (unsigned char)(h[i / 4] >> (8 * (i % 4)));
}
/* The password as UTF-16 into out; 0 if it is not UTF-8 or does not fit (md4 above takes 119 bytes of it). */
static size_t utf16(const char *s, unsigned char *out, size_t room) {
    size_t n = 0;
    while (*s) {
        unsigned char c = (unsigned char)*s;
        int len = c < 0x80 ? 1 : c >> 5 == 6 ? 2 : c >> 4 == 14 ? 3 : c >> 3 == 30 ? 4 : 0;
        unsigned cp = len == 1 ? c : c & (0x7fu >> len);
        if (!len) return 0;
        for (int i = 1; i < len; i++) { if ((s[i] & 0xc0) != 0x80) return 0; cp = cp << 6 | ((unsigned)s[i] & 0x3f); }
        s += len;
        if (cp > 0x10ffff || (cp >= 0xd800 && cp < 0xe000) || n + 4 > room) return 0;
        if (cp >= 0x10000) cp -= 0x10000, out[n] = (unsigned char)(0xd800 + (cp >> 10)), out[n + 1] = (unsigned char)((0xd800 + (cp >> 10)) >> 8), out[n + 2] = (unsigned char)(0xdc00 + (cp & 0x3ff)), out[n + 3] = (unsigned char)((0xdc00 + (cp & 0x3ff)) >> 8), n += 4;
        else out[n++] = (unsigned char)cp, out[n++] = (unsigned char)(cp >> 8);
    }
    return n;
}
int nt_hash(const char *pw, char hex[33]) {
    unsigned char u[119], h[16];
    size_t n = utf16(pw, u, sizeof u);
    if (!n && *pw) return 0;
    md4(u, n, h), wipe(u, sizeof u);
    for (int i = 0; i < 16; i++) snprintf(hex + 2 * i, 3, "%02x", h[i]);
    return 1;
}
