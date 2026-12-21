/* Undo and redo for every text we edit ourselves (Notes, text_entry, Web's address line): Cmd+Z, Cmd+Shift+Z. Plain C11, no allocation.
 *
 * The editors do not report their changes. After each turn of its loop an editor calls undo_see() with its text; the difference to the last text seen is the
 * change, whoever made it (a key, autocorrect, a suggestion, a slide, a paste, a finger). So no path of editing can be forgotten.
 *   undo_reset(u, s, len, cur)            a text was opened: nothing to undo
 *   undo_see(u, s, len, cur, now_ms)      1 when the text changed since the last call. Same text: only the cursor is noted
 *   undo_step(u, s, &len, &cur, cap, dir) dir -1 undo, 1 redo. 1 when the text changed (s stays NUL-ended, len < cap)
 * A secret (a password) gets no history at all: its letters must not lie in a second place.
 * One step: a word as typed (with the space before the next one), a run of single deletes, or one larger change as a whole. A pause of UNDO_PAUSE ms, or a
 * cursor that was moved, begins a new step. undo_join(u) makes the next changes part of one step (a paste that comes in pieces) until undo_split(u). */
#ifndef UNDO_H
#define UNDO_H

#include <string.h>

#ifndef UNDO_TEXT
#define UNDO_TEXT 16384 /* the longest text */
#endif
#define UNDO_POOL (4 * UNDO_TEXT) /* bytes taken out and put in, of all steps together; the oldest steps go first */
enum { UNDO_STEPS = 400, UNDO_PAUSE = 1500 };

typedef struct {
    int at, out, in;       /* at byte `at`, `out` bytes were replaced by `in` bytes */
    int off;               /* both in the pool: first what went, then what came */
    int cur0, cur1;        /* the cursor before and after */
    char kind;             /* 'i' typed, 'b' Backspace, 'f' Del, 'x' anything else */
} undo_rec;

typedef struct {
    undo_rec r[UNDO_STEPS];
    char pool[UNDO_POOL], last[UNDO_TEXT];
    int n, pos, used;      /* steps 0..pos-1 are done, pos..n-1 are undone */
    int len, cur;
    int joined, fresh;     /* fresh: the next change begins a step */
    long long at_ms;
} undo_hist;

static void undo_reset(undo_hist *u, const char *s, int len, int cur) {
    if (len < 0) len = 0;
    if (len > UNDO_TEXT) len = UNDO_TEXT;
    if (cur < 0) cur = 0;
    if (cur > len) cur = len;
    memcpy(u->last, s, (size_t)len);
    u->len = len, u->cur = cur, u->n = u->pos = u->used = 0, u->joined = 0, u->fresh = 1, u->at_ms = 0;
}
static void undo_join(undo_hist *u) { if (!u->joined) u->joined = 1, u->fresh = 1; }
static void undo_split(undo_hist *u) { if (u->joined) u->joined = 0, u->fresh = 1; }

/* Room for `need` bytes and one more step: the oldest steps go. 0: the change is larger than the pool. */
static int undo_room(undo_hist *u, int need) {
    if (need > UNDO_POOL) return 0;
    int k = 0, drop = 0;
    while (k < u->n && (u->used - drop + need > UNDO_POOL || u->n - k >= UNDO_STEPS)) drop += u->r[k].out + u->r[k].in, k++;
    if (k) {
        memmove(u->pool, u->pool + drop, (size_t)(u->used - drop));
        memmove(u->r, u->r + k, (size_t)(u->n - k) * sizeof *u->r);
        u->n -= k, u->pos -= k, u->used -= drop;
        for (int i = 0; i < u->n; i++) u->r[i].off -= drop;
    }
    return 1;
}
static int undo_blank(char c) { return c == ' ' || c == '\n' || c == '\t'; }

static int undo_see(undo_hist *u, const char *s, int len, int cur, long long now) {
    if (len < 0 || len > UNDO_TEXT) return 0;
    if (cur < 0) cur = 0;
    if (cur > len) cur = len;
    if (len == u->len && !memcmp(s, u->last, (size_t)len)) {
        if (cur != u->cur) u->cur = cur, u->fresh = 1; /* he went elsewhere: what he types there is a step of its own */
        return 0;
    }
    int a = 0, most = len < u->len ? len : u->len;
    while (a < most && s[a] == u->last[a]) a++;
    int z = 0;
    while (z < most - a && s[len - 1 - z] == u->last[u->len - 1 - z]) z++;
    /* "aa" and one more "a": which one is new is open, the cursor says it. A typed letter ends at the cursor. */
    int grown = len - u->len;
    if (grown > 0 && u->len - a - z == 0 && cur >= grown && a > cur - grown && !memcmp(s + cur, u->last + cur - grown, (size_t)(len - cur))) {
        a = cur - grown, z = len - cur;
    } else if (grown < 0 && len - a - z == 0 && a > cur && cur >= 0 && !memcmp(s + cur, u->last + cur - grown, (size_t)(len - cur))) {
        a = cur, z = len - cur;
    }
    /* whole letters only: never a cut inside a UTF-8 letter */
    while (a > 0 && ((a < len && ((unsigned char)s[a] & 0xC0) == 0x80) || (a < u->len && ((unsigned char)u->last[a] & 0xC0) == 0x80))) a--;
    while (z > 0 && (((unsigned char)s[len - z] & 0xC0) == 0x80 || ((unsigned char)u->last[u->len - z] & 0xC0) == 0x80)) z--;
    int out = u->len - a - z, in = len - a - z;

    if (u->pos < u->n) { /* a new change after an undo: what was undone is gone for good */
        u->n = u->pos;
        u->used = u->n ? u->r[u->n - 1].off + u->r[u->n - 1].out + u->r[u->n - 1].in : 0;
        u->fresh = 1;
    }
    char kind = !out && a + in == cur ? 'i' : !in && a == cur && u->cur == a + out ? 'b' : !in && a == cur && u->cur == cur ? 'f' : 'x';
    undo_rec *p = u->n ? &u->r[u->n - 1] : 0;
    int go_on = 0;
    if (p && !u->fresh && (u->joined || now - u->at_ms < UNDO_PAUSE) && u->used + out + in <= UNDO_POOL) {
        if (u->joined) go_on = kind == 'i' && p->at + p->in == a;
        else if (kind == 'i' && p->kind == 'i') go_on = p->at + p->in == a && in <= 4 && !(p->in && undo_blank(u->pool[p->off + p->out + p->in - 1]) && !undo_blank(s[a]));
        else if (kind == 'b' && p->kind == 'b') go_on = a + out == p->at && out <= 4;
        else if (kind == 'f' && p->kind == 'f') go_on = a == p->at && out <= 4;
    }
    if (go_on) {
        char *b = u->pool + p->off;
        if (kind == 'b') {
            memmove(b + out, b, (size_t)p->out);
            memcpy(b, u->last + a, (size_t)out);
            p->at = a, p->out += out;
        } else if (kind == 'f') {
            memcpy(b + p->out, u->last + a, (size_t)out);
            p->out += out;
        } else {
            memcpy(b + p->out + p->in, s + a, (size_t)in);
            p->in += in;
        }
        p->cur1 = cur, u->used += out + in;
    } else if (undo_room(u, out + in)) {
        p = &u->r[u->n++];
        *p = (undo_rec){a, out, in, u->used, u->cur, cur, kind};
        memcpy(u->pool + u->used, u->last + a, (size_t)out);
        memcpy(u->pool + u->used + out, s + a, (size_t)in);
        u->used += out + in;
    } else u->n = u->used = 0; /* too large to keep: nothing before it can be undone either */
    u->pos = u->n, u->fresh = 0, u->at_ms = now;
    memcpy(u->last, s, (size_t)len);
    u->len = len, u->cur = cur;
    return 1;
}

static int undo_step(undo_hist *u, char *s, int *len, int *cur, int cap, int dir) {
    if (*cur < 0) *cur = 0;
    if (*cur > *len) *cur = *len;
    if (dir < 0 ? !u->pos : u->pos >= u->n) return 0;
    if (*len != u->len || memcmp(s, u->last, (size_t)u->len)) return 0; /* a change that was not seen: rather nothing than a wrong text */
    const undo_rec *p = &u->r[dir < 0 ? u->pos - 1 : u->pos];
    int gone = dir < 0 ? p->in : p->out, come = dir < 0 ? p->out : p->in;
    const char *b = u->pool + p->off + (dir < 0 ? 0 : p->out);
    if (*len - gone + come >= cap || p->at + gone > *len) return 0;
    memmove(s + p->at + come, s + p->at + gone, (size_t)(*len - p->at - gone));
    memcpy(s + p->at, b, (size_t)come);
    *len += come - gone;
    s[*len] = 0;
    *cur = dir < 0 ? p->cur0 : p->cur1;
    if (*cur > *len) *cur = *len;
    u->pos += dir < 0 ? -1 : 1;
    memcpy(u->last, s, (size_t)*len);
    u->len = *len, u->cur = *cur, u->fresh = 1;
    return 1;
}

#endif
