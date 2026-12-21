/* json.h: the strict reader for the Mac's lines of apps/SPEC-ai.md section 1.
 * One JSON object a line; every string escape and UTF-8 sequence is checked, \u pairs are made into UTF-8,
 * numbers follow JSON's grammar, and keys a message does not know are skipped after being checked. */
#ifndef AI_JSON_H
#define AI_JSON_H
#include <limits.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

typedef struct { char *p; int n; } jstr;

enum { J_MSG_NONE, J_MSG_LIST, J_MSG_TALK, J_MSG_PIECE, J_MSG_DONE, J_MSG_SAY };
enum { J_WHO_ME, J_WHO_AI };

typedef struct { jstr id, title; long long when; } jtalk_item;
typedef struct { int who; jstr text; } jturn_item;

typedef struct {
    int kind;
    jtalk_item *talks;
    int ntalks;
    jstr id, title, text, why;
    jturn_item *turns;
    int nturns;
    int more, ok;
} jmsg;

static void jstr_free(jstr *s) { free(s->p), s->p = 0, s->n = 0; }
static void jmsg_free(jmsg *m) {
    for (int i = 0; i < m->ntalks; i++) jstr_free(&m->talks[i].id), jstr_free(&m->talks[i].title);
    free(m->talks);
    for (int i = 0; i < m->nturns; i++) jstr_free(&m->turns[i].text);
    free(m->turns);
    jstr_free(&m->id), jstr_free(&m->title), jstr_free(&m->text), jstr_free(&m->why);
    memset(m, 0, sizeof *m);
}

typedef struct { const unsigned char *s; int n, i; } jp;
typedef struct { char *p; int n, cap; } jbuf;

static void j_buf_grow(jbuf *b, int more) {
    if (b->n + more + 1 <= b->cap) return;
    int cap = b->cap ? b->cap : 64;
    while (cap < b->n + more + 1) cap *= 2;
    char *p = realloc(b->p, (size_t)cap);
    if (!p) { b->cap = 0; return; }
    b->p = p, b->cap = cap;
}
static int j_buf_put(jbuf *b, const char *s, int n) {
    j_buf_grow(b, n);
    if (b->n + n + 1 > b->cap) return -1;
    if (n) memcpy(b->p + b->n, s, (size_t)n);
    b->n += n, b->p[b->n] = 0;
    return 0;
}
static int j_buf_byte(jbuf *b, int c) { char ch = (char)c; return j_buf_put(b, &ch, 1); }
static int j_buf_utf8(jbuf *b, unsigned cp) {
    char d[4];
    int n;
    if (cp < 0x80) d[0] = (char)cp, n = 1;
    else if (cp < 0x800) d[0] = (char)(0xC0 | cp >> 6), d[1] = (char)(0x80 | (cp & 63)), n = 2;
    else if (cp < 0x10000) d[0] = (char)(0xE0 | cp >> 12), d[1] = (char)(0x80 | (cp >> 6 & 63)), d[2] = (char)(0x80 | (cp & 63)), n = 3;
    else d[0] = (char)(0xF0 | cp >> 18), d[1] = (char)(0x80 | (cp >> 12 & 63)), d[2] = (char)(0x80 | (cp >> 6 & 63)), d[3] = (char)(0x80 | (cp & 63)), n = 4;
    return j_buf_put(b, d, n);
}
static void j_ws(jp *p) {
    while (p->i < p->n && (p->s[p->i] == ' ' || p->s[p->i] == '\t' || p->s[p->i] == '\r' || p->s[p->i] == '\n')) p->i++;
}
static int j_hex4(jp *p) {
    if (p->i + 4 > p->n) return -1;
    int v = 0;
    for (int k = 0; k < 4; k++) {
        int c = p->s[p->i++];
        v <<= 4;
        if (c >= '0' && c <= '9') v |= c - '0';
        else if (c >= 'a' && c <= 'f') v |= c - 'a' + 10;
        else if (c >= 'A' && c <= 'F') v |= c - 'A' + 10;
        else return -1;
    }
    return v;
}
/* A whole JSON string, with every escape and UTF-8 rule checked. */
static int j_string(jp *p, jstr *out) {
    jbuf b = {0};
    if (out) memset(out, 0, sizeof *out);
    if (p->i >= p->n || p->s[p->i] != '"') return -1;
    p->i++;
    int closed = 0;
    while (p->i < p->n) {
        int c = p->s[p->i++];
        if (c == '"') { closed = 1; break; }
        if (c < 0x20) break;
        if (c == '\\') {
            if (p->i >= p->n) break;
            int e = p->s[p->i++];
            const char *rep = e == '"' ? "\"" : e == '\\' ? "\\" : e == '/' ? "/" : e == 'b' ? "\b" : e == 'f' ? "\f"
                              : e == 'n' ? "\n" : e == 'r' ? "\r" : e == 't' ? "\t" : 0;
            if (rep) { if (j_buf_put(&b, rep, 1)) break; continue; }
            if (e != 'u') break;
            int cp = j_hex4(p);
            if (cp < 0) break;
            if (cp >= 0xD800 && cp <= 0xDBFF) {
                if (p->i + 2 > p->n || p->s[p->i] != '\\' || p->s[p->i + 1] != 'u') break;
                p->i += 2;
                int lo = j_hex4(p);
                if (lo < 0xDC00 || lo > 0xDFFF) break;
                cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
            } else if (cp >= 0xDC00 && cp <= 0xDFFF) break;
            if (j_buf_utf8(&b, (unsigned)cp)) break;
            continue;
        }
        if (c < 0x80) { if (j_buf_byte(&b, c)) break; continue; }
        int more, lo = 0x80, hi = 0xBF;
        if (c >= 0xC2 && c <= 0xDF) more = 1;
        else if (c == 0xE0) more = 2, lo = 0xA0;
        else if (c >= 0xE1 && c <= 0xEC) more = 2;
        else if (c == 0xED) more = 2, hi = 0x9F;
        else if (c >= 0xEE && c <= 0xEF) more = 2;
        else if (c == 0xF0) more = 3, lo = 0x90;
        else if (c >= 0xF1 && c <= 0xF3) more = 3;
        else if (c == 0xF4) more = 3, hi = 0x8F;
        else break;
        if (p->i + more > p->n) break;
        if (p->s[p->i] < lo || p->s[p->i] > hi) break;
        int ok = 1;
        for (int k = 1; k < more; k++) if ((p->s[p->i + k] & 0xC0) != 0x80) ok = 0;
        if (!ok) break;
        if (j_buf_put(&b, (const char *)p->s + p->i - 1, more + 1)) break;
        p->i += more;
    }
    if (!closed) { free(b.p); return -1; }
    if (!b.p) { b.p = malloc(1); if (!b.p) return -1; b.p[0] = 0; }
    if (out) *out = (jstr){b.p, b.n}; else free(b.p);
    return 0;
}
static int j_lit(jp *p, const char *s) {
    int n = (int)strlen(s);
    if (p->i + n > p->n || memcmp(p->s + p->i, s, (size_t)n)) return -1;
    p->i += n;
    return 0;
}
static int j_number_grammar(jp *p) {
    if (p->i >= p->n) return -1;
    if (p->s[p->i] == '-') p->i++;
    if (p->i >= p->n) return -1;
    if (p->s[p->i] == '0') p->i++;
    else if (p->s[p->i] >= '1' && p->s[p->i] <= '9') while (p->i < p->n && p->s[p->i] >= '0' && p->s[p->i] <= '9') p->i++;
    else return -1;
    if (p->i < p->n && p->s[p->i] == '.') {
        p->i++;
        if (p->i >= p->n || p->s[p->i] < '0' || p->s[p->i] > '9') return -1;
        while (p->i < p->n && p->s[p->i] >= '0' && p->s[p->i] <= '9') p->i++;
    }
    if (p->i < p->n && (p->s[p->i] == 'e' || p->s[p->i] == 'E')) {
        p->i++;
        if (p->i < p->n && (p->s[p->i] == '+' || p->s[p->i] == '-')) p->i++;
        if (p->i >= p->n || p->s[p->i] < '0' || p->s[p->i] > '9') return -1;
        while (p->i < p->n && p->s[p->i] >= '0' && p->s[p->i] <= '9') p->i++;
    }
    return 0;
}
static int j_skip(jp *p, int depth) {
    if (depth > 48) return -1;
    j_ws(p);
    if (p->i >= p->n) return -1;
    int c = p->s[p->i];
    if (c == '"') return j_string(p, 0);
    if (c == 't') return j_lit(p, "true");
    if (c == 'f') return j_lit(p, "false");
    if (c == 'n') return j_lit(p, "null");
    if (c == '-' || (c >= '0' && c <= '9')) return j_number_grammar(p);
    if (c == '[') {
        p->i++, j_ws(p);
        if (p->i < p->n && p->s[p->i] == ']') { p->i++; return 0; }
        for (;;) {
            if (j_skip(p, depth + 1)) return -1;
            j_ws(p);
            if (p->i >= p->n) return -1;
            if (p->s[p->i] == ',') { p->i++; continue; }
            if (p->s[p->i] == ']') { p->i++; return 0; }
            return -1;
        }
    }
    if (c == '{') {
        p->i++, j_ws(p);
        if (p->i < p->n && p->s[p->i] == '}') { p->i++; return 0; }
        for (;;) {
            j_ws(p);
            if (j_string(p, 0)) return -1;
            j_ws(p);
            if (p->i >= p->n || p->s[p->i] != ':') return -1;
            p->i++;
            if (j_skip(p, depth + 1)) return -1;
            j_ws(p);
            if (p->i >= p->n) return -1;
            if (p->s[p->i] == ',') { p->i++; continue; }
            if (p->s[p->i] == '}') { p->i++; return 0; }
            return -1;
        }
    }
    return -1;
}

/* One object's fields: decoded key and the slice of its checked value. */
#define J_MAX_FIELDS 160
typedef struct { jstr key; const unsigned char *s; int n; } jtop;
static void j_fields_free(jtop *f, int nf) { for (int i = 0; i < nf; i++) jstr_free(&f[i].key); }
static int j_obj(const unsigned char *s, int n, jtop *f, int *nf) {
    jp p = {s, n, 0};
    *nf = 0;
    j_ws(&p);
    if (p.i >= p.n || p.s[p.i] != '{') return -1;
    p.i++, j_ws(&p);
    if (p.i < p.n && p.s[p.i] == '}') { p.i++, j_ws(&p); return p.i == p.n ? 0 : -1; }
    for (;;) {
        j_ws(&p);
        jstr key = {0};
        if (j_string(&p, &key)) { j_fields_free(f, *nf); return -1; }
        j_ws(&p);
        if (p.i >= p.n || p.s[p.i] != ':') { jstr_free(&key), j_fields_free(f, *nf); return -1; }
        p.i++;
        j_ws(&p);
        int a = p.i;
        if (j_skip(&p, 0)) { jstr_free(&key), j_fields_free(f, *nf); return -1; }
        int b = p.i;
        if (*nf >= J_MAX_FIELDS) { jstr_free(&key), j_fields_free(f, *nf); return -1; }
        for (int i = 0; i < *nf; i++)
            if (f[i].key.n == key.n && !memcmp(f[i].key.p, key.p, (size_t)key.n)) { jstr_free(&key), j_fields_free(f, *nf); return -1; }
        f[*nf] = (jtop){key, s + a, b - a}, (*nf)++;
        j_ws(&p);
        if (p.i >= p.n) { j_fields_free(f, *nf); return -1; }
        if (p.s[p.i] == ',') { p.i++; continue; }
        if (p.s[p.i] == '}') {
            p.i++, j_ws(&p);
            if (p.i != p.n) { j_fields_free(f, *nf); return -1; }
            return 0;
        }
        j_fields_free(f, *nf);
        return -1;
    }
}
static const jtop *j_find(const jtop *f, int nf, const char *key) {
    int n = (int)strlen(key);
    for (int i = 0; i < nf; i++) if (f[i].key.n == n && !memcmp(f[i].key.p, key, (size_t)n)) return &f[i];
    return 0;
}
static int j_str_val(const jtop *t, jstr *out) {
    jp p = {t->s, t->n, 0};
    if (out) memset(out, 0, sizeof *out);
    j_ws(&p);
    if (p.i >= p.n || p.s[p.i] != '"') return -1;
    if (j_string(&p, out)) return -1;
    j_ws(&p);
    if (p.i != p.n) { if (out) jstr_free(out); return -1; }
    return 0;
}
static int j_bool_val(const jtop *t, int *out) {
    jp p = {t->s, t->n, 0};
    j_ws(&p);
    int left = p.n - p.i;
    if (left == 4 && !memcmp(p.s + p.i, "true", 4)) { *out = 1; return 0; }
    if (left == 5 && !memcmp(p.s + p.i, "false", 5)) { *out = 0; return 0; }
    return -1;
}
static int j_int_val(const jtop *t, long long *out) {
    jp p = {t->s, t->n, 0};
    j_ws(&p);
    int neg = 0;
    unsigned long long v = 0;
    if (p.i < p.n && p.s[p.i] == '-') neg = 1, p.i++;
    if (p.i >= p.n || p.s[p.i] < '0' || p.s[p.i] > '9') return -1;
    if (p.s[p.i] == '0') p.i++;
    else while (p.i < p.n && p.s[p.i] >= '0' && p.s[p.i] <= '9') {
        int d = p.s[p.i] - '0';
        if (v > (ULLONG_MAX - (unsigned)d) / 10) return -1;
        v = v * 10 + (unsigned)d, p.i++;
    }
    if (p.i != p.n) return -1;
    if (neg) {
        if (v > (unsigned long long)LLONG_MAX + 1) return -1;
        *out = v == (unsigned long long)LLONG_MAX + 1 ? LLONG_MIN : -(long long)v;
    } else {
        if (v > (unsigned long long)LLONG_MAX) return -1;
        *out = (long long)v;
    }
    return 0;
}

static int j_parse_talk_item(const unsigned char *s, int n, jtalk_item *it) {
    jtop f[J_MAX_FIELDS];
    int nf = 0;
    memset(it, 0, sizeof *it);
    if (j_obj(s, n, f, &nf)) return -1;
    int ok = 0;
    const jtop *t;
    if ((t = j_find(f, nf, "id"))) { if (j_str_val(t, &it->id)) goto done; }
    else goto done;
    if ((t = j_find(f, nf, "title"))) { if (j_str_val(t, &it->title)) goto done; }
    else goto done;
    if ((t = j_find(f, nf, "when"))) { if (j_int_val(t, &it->when)) goto done; }
    else goto done;
    ok = 1;
done:
    j_fields_free(f, nf);
    if (!ok) { jstr_free(&it->id), jstr_free(&it->title); }
    return ok ? 0 : -1;
}
static int j_parse_turn_item(const unsigned char *s, int n, jturn_item *it) {
    jtop f[J_MAX_FIELDS];
    int nf = 0;
    memset(it, 0, sizeof *it);
    if (j_obj(s, n, f, &nf)) return -1;
    int ok = 0;
    const jtop *t;
    if (!(t = j_find(f, nf, "who")) || !(t = j_find(f, nf, "text"))) goto done;
    {
        const jtop *tw = j_find(f, nf, "who"), *tt = j_find(f, nf, "text");
        jstr w = {0};
        if (j_str_val(tw, &w)) goto done;
        if (w.n == 2 && !memcmp(w.p, "me", 2)) it->who = J_WHO_ME;
        else if (w.n == 2 && !memcmp(w.p, "ai", 2)) it->who = J_WHO_AI;
        else { jstr_free(&w); goto done; }
        jstr_free(&w);
        if (j_str_val(tt, &it->text)) goto done;
        ok = 1;
    }
done:
    j_fields_free(f, nf);
    if (!ok) jstr_free(&it->text);
    return ok ? 0 : -1;
}
static int j_parse_list(const jtop *talks, jmsg *m) {
    jp p = {talks->s, talks->n, 0};
    j_ws(&p);
    if (p.i >= p.n || p.s[p.i] != '[') return -1;
    p.i++, j_ws(&p);
    if (p.i < p.n && p.s[p.i] == ']') { p.i++; j_ws(&p); return p.i == p.n ? 0 : -1; }
    for (;;) {
        j_ws(&p);
        int a = p.i;
        if (j_skip(&p, 0)) return -1;
        int b = p.i;
        if (m->ntalks >= 200) return -1;
        jtalk_item *v = realloc(m->talks, (size_t)(m->ntalks + 1) * sizeof *v);
        if (!v) return -1;
        m->talks = v;
        if (j_parse_talk_item(p.s + a, b - a, &m->talks[m->ntalks])) return -1;
        m->ntalks++;
        j_ws(&p);
        if (p.i >= p.n) return -1;
        if (p.s[p.i] == ',') { p.i++; continue; }
        if (p.s[p.i] == ']') { p.i++; j_ws(&p); return p.i == p.n ? 0 : -1; }
        return -1;
    }
}
static int j_parse_turns(const jtop *turns, jmsg *m) {
    jp p = {turns->s, turns->n, 0};
    j_ws(&p);
    if (p.i >= p.n || p.s[p.i] != '[') return -1;
    p.i++, j_ws(&p);
    if (p.i < p.n && p.s[p.i] == ']') { p.i++; j_ws(&p); return p.i == p.n ? 0 : -1; }
    for (;;) {
        j_ws(&p);
        int a = p.i;
        if (j_skip(&p, 0)) return -1;
        int b = p.i;
        if (m->nturns >= 1000) return -1;
        jturn_item *v = realloc(m->turns, (size_t)(m->nturns + 1) * sizeof *v);
        if (!v) return -1;
        m->turns = v;
        if (j_parse_turn_item(p.s + a, b - a, &m->turns[m->nturns])) return -1;
        m->nturns++;
        j_ws(&p);
        if (p.i >= p.n) return -1;
        if (p.s[p.i] == ',') { p.i++; continue; }
        if (p.s[p.i] == ']') { p.i++; j_ws(&p); return p.i == p.n ? 0 : -1; }
        return -1;
    }
}

/* Parses one whole line of the protocol. 0: known or unknown good message (kind NONE for unknown); -1: not this contract. */
static int j_parse_msg(const char *line, int len, jmsg *out) {
    memset(out, 0, sizeof *out);
    if (len < 2 || len > 4 * 1024 * 1024) return -1;
    jtop f[J_MAX_FIELDS];
    int nf = 0;
    if (j_obj((const unsigned char *)line, len, f, &nf)) return -1;
    int rc = -1;
    const jtop *t;
    jstr is = {0};
    if (!(t = j_find(f, nf, "is")) || j_str_val(t, &is)) goto done;
    if (is.n == 4 && !memcmp(is.p, "list", 4)) {
        out->kind = J_MSG_LIST;
        if (!(t = j_find(f, nf, "talks")) || j_parse_list(t, out)) goto done;
    } else if (is.n == 4 && !memcmp(is.p, "talk", 4)) {
        out->kind = J_MSG_TALK;
        if (!(t = j_find(f, nf, "id")) || j_str_val(t, &out->id)) goto done;
        if (!(t = j_find(f, nf, "title")) || j_str_val(t, &out->title)) goto done;
        if (!(t = j_find(f, nf, "turns")) || j_parse_turns(t, out)) goto done;
        if ((t = j_find(f, nf, "more")) && j_bool_val(t, &out->more)) goto done;
    } else if (is.n == 5 && !memcmp(is.p, "piece", 5)) {
        out->kind = J_MSG_PIECE;
        if (!(t = j_find(f, nf, "id")) || j_str_val(t, &out->id)) goto done;
        if (!(t = j_find(f, nf, "text")) || j_str_val(t, &out->text)) goto done;
    } else if (is.n == 4 && !memcmp(is.p, "done", 4)) {
        out->kind = J_MSG_DONE;
        if (!(t = j_find(f, nf, "id")) || j_str_val(t, &out->id)) goto done;
        if (!(t = j_find(f, nf, "ok")) || j_bool_val(t, &out->ok)) goto done;
        if (!(t = j_find(f, nf, "why")) || j_str_val(t, &out->why)) goto done;
    } else if (is.n == 3 && !memcmp(is.p, "say", 3)) {
        out->kind = J_MSG_SAY;
        if (!(t = j_find(f, nf, "text")) || j_str_val(t, &out->text)) goto done;
    } else {
        out->kind = J_MSG_NONE;
    }
    rc = 0;
done:
    jstr_free(&is);
    j_fields_free(f, nf);
    if (rc) jmsg_free(out);
    return rc;
}
#endif
