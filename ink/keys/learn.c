/* learn.c: the words he uses, how his finger lands, and the one small file they live in. He can read it and take a line out.
 * Only words he typed and kept in prose come here (keys.c). A word seen once is not written down: it may be anything. */
#include "words.h"
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static const float USED_OFTEN = .5f;            /* each time a word is used e times as often it gets this bonus (nat) */
enum { USED_MOST = 4 * 32, OWN_COMMON = 140, WRITTEN = 2, COUNT_MOST = 9999 }; /* a word of his own counts as this common */

int words_mine_prior(const word_mine *m) {
    if (!m->listed && m->n < WORD_KNOWN) return -1;
    int bonus = (int)(USED_OFTEN * 32 * logf(1.f + (float)m->n));
    return words_prior(m->listed ? m->listed : OWN_COMMON) + (bonus < USED_MOST ? bonus : USED_MOST);
}
static word_mine *find(word_store *s, const char *t) {
    for (int i = 0; i < s->mines; i++) if (!strcmp(s->mine[i].s, t)) return &s->mine[i];
    return 0;
}
static word_mine *add(word_store *s, const char *t) {
    int len = 0, sign = 0, have;
    for (; t[len]; len++) { if (len == WORD_LONG || words_code(t[len]) < 0 || (t[len] >= 'A' && t[len] <= 'Z')) return 0; sign += t[len] == '\''; }
    if (len < 2 || sign > 1 || !(have = words_have(s, t))) return 0;
    word_mine *m = find(s, t);
    if (m) return m;
    if (s->mines < MINE_MOST) m = &s->mine[s->mines++];
    else for (int i = 0; i < MINE_MOST; i++) if (!m || s->mine[i].n < m->n || (s->mine[i].n == m->n && s->mine[i].seq < m->seq)) m = &s->mine[i]; /* the one he needs least goes */
    *m = (word_mine){.len = (uint8_t)len, .listed = (uint8_t)(have > 0 ? have : 0), .pair = pairs_number(s, t), .seq = ++s->seq};
    memcpy(m->s, t, (size_t)len + 1);
    return m;
}
void words_used(word_store *s, const char *t, int by) {
    word_mine *m = add(s, t);
    if (!m) return;
    m->n = m->n + by < COUNT_MOST ? m->n + by : COUNT_MOST, m->seq = ++s->seq;
    if (m->n >= WRITTEN) s->dirty = 1;
}
void words_forget(word_store *s, const char *t) {
    word_mine *m = find(s, t);
    if (m) *m = s->mine[--s->mines], s->dirty = 1;
}

/* ---- the file ---- */
typedef struct { int fd, n, at, end; char b[4096]; } lines;
/* The next line without its end, cut to room. 0: the end. */
static int line(lines *l, char *t, int room) {
    int n = 0, any = 0;
    for (;; any = 1) {
        if (l->at == l->n) {
            do l->n = l->end ? 0 : (int)read(l->fd, l->b, sizeof l->b); while (l->n < 0 && errno == EINTR);
            l->at = 0;
            if (l->n <= 0) { l->n = 0, l->end = 1, t[n] = 0; return any; }
        }
        char c = l->b[l->at++];
        if (c == '\n') { t[n] = 0; return 1; }
        if (c && n < room - 1) t[n++] = c;
    }
}
static void stamp_of(const struct stat *st, long at[4]) { at[0] = 1 + (long)st->st_size, at[1] = (long)st->st_mtime, at[2] = (long)st->st_ino, at[3] = (long)st->st_ctime; }
/* Reads the file into what we have: a line that is gone is a word he took out, a number he changed counts, what came since we wrote is added. */
static int merge(word_store *s, word_hand hand[2], const char *file) {
    static const char *const space = " \t\r";
    lines l = {.fd = open(file, O_RDONLY | O_CLOEXEC)};
    struct stat st;
    char t[128];
    if (l.fd < 0) return 0;
    if (fstat(l.fd, &st) || !S_ISREG(st.st_mode)) { close(l.fd); return 0; }
    int again = s->stamp[0] != 0;
    for (int i = 0; i < s->mines; i++) s->mine[i].saved = -s->mine[i].saved; /* below 0: not seen in the file yet */
    for (int many = 0; many < 20000 && line(&l, t, sizeof t); many++) {
        char *rest = 0, *w = strtok_r(t, space, &rest), *v = w ? strtok_r(0, space, &rest) : 0;
        if (!w || *w == '#') continue;
        if (*w == '@') {
            word_hand *h = &hand[w[1] == '@']; /* "@@a": on a turned page. A keyboard from before this passes over it */
            int c = h == hand ? words_code(w[1]) : words_code(w[2]);
            char *a = strtok_r(0, space, &rest), *b = strtok_r(0, space, &rest);
            if (c < 0 || c > 25 || !v || !a || !b || again) continue; /* only at the start: afterwards ours is the newer one */
            float x = strtof(v, 0), y = strtof(a, 0);
            int seen = atoi(b);
            if (fabsf(x) <= 45 && fabsf(y) <= 60 && seen > 0) h->dx[c] = x, h->dy[c] = y, h->seen[c] = seen < COUNT_MOST ? seen : COUNT_MOST;
            continue;
        }
        int n = v ? atoi(v) : WORD_KNOWN; /* a word he wrote in without a number is one he wants */
        word_mine *m = n > 0 ? add(s, w) : 0;
        if (!m) continue;
        int since = m->n - (m->saved < 0 ? -m->saved : m->saved);
        m->n = n > COUNT_MOST ? COUNT_MOST : n, m->saved = m->n;
        if (since > 0) m->n += since;
    }
    close(l.fd);
    for (int i = 0; i < s->mines; i++) if (s->mine[i].saved < 0) s->mine[i--] = s->mine[--s->mines];
    stamp_of(&st, s->stamp);
    return 1;
}
int words_load(word_store *s, word_hand hand[2], const char *file) { memset(s->stamp, 0, sizeof s->stamp); return merge(s, hand, file); }

typedef struct { int fd, n, bad; char b[4096]; } sink;
static void flush(sink *o) {
    for (int at = 0; at < o->n && !o->bad;) {
        int r = (int)write(o->fd, o->b + at, (size_t)(o->n - at));
        if (r > 0) at += r;
        else if (errno != EINTR) o->bad = 1;
    }
    o->n = 0;
}
static void put(sink *o, const char *t) { int n = (int)strlen(t); if (o->n + n > (int)sizeof o->b) flush(o); memcpy(o->b + o->n, t, (size_t)n), o->n += n; }
static void put_words(const word_store *s, sink *o, int listed) {
    char t[64];
    for (int below = COUNT_MOST + 1; below > WRITTEN;) { /* the most used first */
        int top = 0;
        for (int i = 0; i < s->mines; i++) if (!s->mine[i].listed == !listed && s->mine[i].n < below && s->mine[i].n > top) top = s->mine[i].n;
        if (top < WRITTEN) return;
        for (int i = 0; i < s->mines; i++) if (!s->mine[i].listed == !listed && s->mine[i].n == top) snprintf(t, sizeof t, "%s %d\n", s->mine[i].s, top), put(o, t);
        below = top;
    }
}
int words_save(word_store *s, word_hand hand[2], const char *file) {
    struct stat st;
    long now[4];
    char tmp[512], dir[512], t[64];
    if (snprintf(tmp, sizeof tmp, "%s.new", file) >= (int)sizeof tmp) return 0;
    if (!stat(file, &st)) { stamp_of(&st, now); if (memcmp(now, s->stamp, sizeof now)) merge(s, hand, file); }
    else if (errno == ENOENT && s->stamp[0]) { for (int i = 0; i < s->mines; i++) if (s->mine[i].saved) s->mine[i--] = s->mine[--s->mines]; } /* he threw the file away: forget it all */
    sink o = {.fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600)};
    if (o.fd < 0) return 0;
    put(&o, "# Learned by the keyboard: a word and how often you used it. Take a line out and the word is forgotten;\n# write a word in and it is known. First your own words, then those of the word list you use most.\n");
    put_words(s, &o, 0), put(&o, "#\n"), put_words(s, &o, 1);
    put(&o, "# Where your finger lands beside the middle of a key: dots to the right, dots down, how often seen. @@ is a turned page.\n");
    for (const word_hand *h = hand; h < hand + 2; h++) for (int c = 0; c < 26; c++) if (h->seen[c]) snprintf(t, sizeof t, "%s%c %.1f %.1f %d\n", h == hand ? "@" : "@@", 'a' + c, (double)h->dx[c], (double)h->dy[c], h->seen[c]), put(&o, t);
    flush(&o);
    if (fsync(o.fd)) o.bad = 1;
    if (close(o.fd)) o.bad = 1;
    if (o.bad || rename(tmp, file)) { unlink(tmp); return 0; }
    snprintf(dir, sizeof dir, "%s", file);
    char *cut = strrchr(dir, '/');
    if (cut) cut[cut == dir] = 0;
    int fd = open(cut ? dir : ".", O_RDONLY | O_CLOEXEC); /* so that the new name survives a power cut */
    if (fd >= 0) fsync(fd), close(fd);
    if (!stat(file, &st)) stamp_of(&st, s->stamp);
    for (int i = 0; i < s->mines; i++) s->mine[i].saved = s->mine[i].n >= WRITTEN ? s->mine[i].n : 0;
    s->dirty = 0;
    return 1;
}
