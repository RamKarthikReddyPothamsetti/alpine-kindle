/* learn.c: the words he uses, which belong together, what he wanted instead of what he got, how his finger lands, and the one small file they live in.
 * He can read it and take a line out. Only words he kept in prose come here, and slid ones of a terminal (keys.c). What was seen once is not written down: it may be anything.
 * Two programs may have the file open: each adds what it learned since it last read it to what the file says then. */
#include "words.h"
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>

static const float USED_OFTEN = .5f;            /* each time a word is used e times as often it gets this bonus (nat) */
enum { USED_MOST = 4 * 32, OWN_COMMON = 140, WRITTEN = 2, COUNT_MOST = 9999, WANTED_MOST = 3 }; /* a word of his own counts as this common; what he wanted instead is unlearned as fast as it was learned */

int words_mine_prior(const word_mine *m) {
    if (!m->listed && m->n < WORD_KNOWN) return -1;
    int bonus = (int)(USED_OFTEN * 32 * logf(1.f + (float)m->n));
    return words_prior(m->listed ? m->listed : OWN_COMMON) + (bonus < USED_MOST ? bonus : USED_MOST);
}
static int find(const word_store *s, const char *t) { for (int i = 0; i < s->mines; i++) if (!strcmp(s->mine[i].s, t)) return i; return -1; }
const word_mine *words_own(const word_store *s, const char *t) { int i = find(s, t); return i < 0 ? 0 : &s->mine[i]; }
int words_worth(const word_store *s, const char *t) {
    const word_mine *m = words_own(s, t);
    int own = m ? words_mine_prior(m) : -1, have = words_have(s, t);
    return own >= 0 ? own : have > 0 ? words_prior(have) : -1;
}
/* The length of a word that may be learned, else 0. */
static int fit(const word_store *s, const char *t) {
    int len = 0, sign = 0;
    for (; t[len]; len++) { if (len == WORD_LONG || words_code(t[len]) < 0 || (t[len] >= 'A' && t[len] <= 'Z')) return 0; sign += t[len] == '\''; }
    return len < 2 || sign > 1 || !words_have(s, t) ? 0 : len;
}
static word_mine *add(word_store *s, const char *t) {
    int len = fit(s, t), at = find(s, t), have = words_have(s, t);
    word_mine *m = 0;
    if (!len) return 0;
    if (at >= 0) return &s->mine[at];
    if (s->mines < MINE_MOST) m = &s->mine[s->mines++];
    else for (word_mine *o = s->mine; o < s->mine + MINE_MOST; o++) if (!o->keep && s->seq - o->seq >= MINE_MOST / 2 && (!m || o->n < m->n || (o->n == m->n && o->seq < m->seq))) m = o; /* the one he needs least goes, but none of the newest: they had no time yet */
    if (!m) return 0;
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
void words_keep(word_store *s, const char *t) {
    word_mine *m = add(s, t);
    if (!m || m->keep) return;
    m->keep = 1, m->n = m->n < WORD_KNOWN ? WORD_KNOWN : m->n, s->dirty = 1;
}

/* ---- two words ---- */
static unsigned chain_of(const char *a) { unsigned h = 5381; while (*a) h = h * 33 ^ (unsigned char)*a++; return (h ^ h >> 6) & 63; }
static void chain(word_twos *t) { /* after any change of the places */
    memset(t->first, 0, sizeof t->first);
    for (int i = 0; i < t->many; i++) { unsigned c = chain_of(t->at[i].a); t->at[i].next = t->first[c], t->first[c] = i + 1; }
}
const word_two *words_two(const word_store *s, int kind, const char *a, const word_two *last) {
    const word_twos *t = &s->two[kind];
    if (!a || !*a) return 0;
    int i = last ? last->next : t->first[chain_of(a)];
    while (i && strcmp(t->at[i - 1].a, a)) i = t->at[i - 1].next;
    return i ? &t->at[i - 1] : 0;
}
const word_two *words_meant(const word_store *s, int kind, const char *a) {
    const word_two *best = 0;
    for (const word_two *o = 0; (o = words_two(s, kind, a, o));) if (o->n > 1 && (!best || o->n > best->n)) best = o;
    return best;
}
static word_two *add_two(word_store *s, int kind, const char *a, const char *b) {
    word_twos *t = &s->two[kind];
    word_two *m = 0;
    for (const word_two *o = 0; (o = words_two(s, kind, a, o));) if (!strcmp(o->b, b)) return &t->at[o - t->at];
    if (!fit(s, a) || !fit(s, b)) return 0;
    if (t->many < TWO_MOST) m = &t->at[t->many++];
    else for (word_two *o = t->at; o < t->at + TWO_MOST; o++) if (s->seq - o->seq >= TWO_MOST / 2 && (!m || o->n < m->n || (o->n == m->n && o->seq < m->seq))) m = o; /* as in add() */
    if (!m) return 0;
    *m = (word_two){.seq = ++s->seq};
    strcpy(m->a, a), strcpy(m->b, b), chain(t);
    return m;
}
static int two_most(int kind) { return kind == TWO_PAIR ? COUNT_MOST : WANTED_MOST; }
void words_two_used(word_store *s, int kind, const char *a, const char *b) {
    word_two *m = add_two(s, kind, a, b);
    if (!m) return;
    m->n += m->n < two_most(kind), m->seq = ++s->seq;
    if (m->n >= WRITTEN) s->dirty = 1;
}
void words_two_not(word_store *s, int kind, const char *a) {
    for (const word_two *o = 0; (o = words_two(s, kind, a, o));) if (o->n > 0) s->two[kind].at[o - s->two[kind].at].n--, s->dirty |= o->saved > 0;
}
/* Takes out those with this word, or (word 0) those whose line is gone from the file. */
static void drop_twos(word_store *s, const char *word) {
    for (word_twos *t = s->two; t < s->two + TWO_KINDS; t++) {
        for (int i = 0; i < t->many; i++) if (word ? !strcmp(t->at[i].a, word) || !strcmp(t->at[i].b, word) : t->at[i].saved < 0) t->at[i--] = t->at[--t->many];
        chain(t);
    }
}
void words_forget(word_store *s, const char *t) {
    int i = find(s, t);
    drop_twos(s, t);
    if (i >= 0) s->mine[i] = s->mine[--s->mines];
    s->dirty = 1;
}

/* ---- the file ---- */
/* How a keyboard from before the lines "@+", "@>" and "@~" begins its file. It passes over them and writes the file without them: then he has not taken them out. */
static const char OLD[] = "# Learned by the keyboard:";
static const char SIGNS[TWO_KINDS + 1] = "+>~";
static const char *const about[TWO_KINDS] = {"# @+ Two words that you write one after the other, how often.\n", "# @> What you typed, what you wanted instead, how often.\n", "# @~ What a slide was read as, what you wanted instead, how often.\n"};
typedef struct { int fd, n, at, end, bad; char b[4096]; } lines;
/* The next line without its end, cut to room. 0: the end, or (bad) it cannot be read any further. */
static int line(lines *l, char *t, int room) {
    int n = 0, any = 0;
    for (;; any = 1) {
        if (l->at == l->n) {
            do l->n = l->end ? 0 : (int)read(l->fd, l->b, sizeof l->b); while (l->n < 0 && errno == EINTR);
            l->at = 0;
            if (l->n <= 0) { l->bad = l->n < 0, l->n = 0, l->end = 1, t[n] = 0; return any && !l->bad; } /* half a line is no word */
        }
        char c = l->b[l->at++];
        if (c == '\n') { t[n] = 0; return 1; }
        if (c && n < room - 1) t[n++] = c;
    }
}
static void stamp_of(const struct stat *st, long at[4]) { at[0] = 1 + (long)st->st_size, at[1] = (long)st->st_mtime, at[2] = (long)st->st_ino, at[3] = (long)st->st_ctime; }
static float within(float x, float most) { return fmaxf(-most, fminf(most, x)); }
/* Reads the file into what we have: a line that is gone is a word he took out, a number he changed counts, what came since we wrote is added.
 * If it can be read only in part, nothing is gone: the file stays unknown (stamp), and is read again the next time. */
static int merge(word_store *s, word_hand hand[2], const char *file) {
    static const char *const space = " \t\r";
    lines l = {.fd = open(file, O_RDONLY | O_CLOEXEC)};
    struct stat st;
    char t[128];
    if (l.fd < 0) return 0;
    if (fstat(l.fd, &st) || !S_ISREG(st.st_mode)) { close(l.fd); return 0; }
    int old = 0;
    for (int i = 0; i < s->mines; i++) s->mine[i].saved = -s->mine[i].saved; /* below 0: not seen in the file yet */
    for (word_twos *o = s->two; o < s->two + TWO_KINDS; o++) for (int i = 0; i < o->many; i++) o->at[i].saved = -o->at[i].saved;
    for (int many = 0; many < 20000 && line(&l, t, sizeof t); many++) {
        old |= !strncmp(t, OLD, sizeof OLD - 1);
        char *rest = 0, *w = strtok_r(t, space, &rest), *v = w ? strtok_r(0, space, &rest) : 0;
        if (!w || *w == '#') continue;
        const char *sign = *w == '@' && w[1] ? strchr(SIGNS, w[1]) : 0;
        if (sign) {
            char *b = strtok_r(0, space, &rest), *many = strtok_r(0, space, &rest);
            int n = many ? atoi(many) : WORD_KNOWN, kind = (int)(sign - SIGNS);
            word_two *m = v && b && n > 0 ? add_two(s, kind, v, b) : 0;
            if (!m) continue;
            int since = m->n - abs(m->saved);
            m->saved = n < two_most(kind) ? n : two_most(kind), m->n = m->saved + since;
            m->n = m->n < 0 ? 0 : m->n < two_most(kind) ? m->n : two_most(kind);
            continue;
        }
        if (*w == '@') {
            word_hand *h = &hand[w[1] == '@'], *base = &s->base[w[1] == '@']; /* "@@a": on a turned page. A keyboard from before this passes over it */
            int c = h == hand ? words_code(w[1]) : words_code(w[2]);
            char *a = strtok_r(0, space, &rest), *b = strtok_r(0, space, &rest);
            if (c < 0 || c > 25 || !v || !a || !b) continue;
            float x = strtof(v, 0), y = strtof(a, 0);
            int seen = atoi(b);
            if (!(fabsf(x) <= 45 && fabsf(y) <= 60 && seen > 0)) continue;
            seen = seen < COUNT_MOST ? seen : COUNT_MOST;
            int all = seen + h->seen[c] - base->seen[c];
            h->dx[c] = within(x + h->dx[c] - base->dx[c], 45), h->dy[c] = within(y + h->dy[c] - base->dy[c], 60), h->seen[c] = all < 1 ? 1 : all < COUNT_MOST ? all : COUNT_MOST;
            base->dx[c] = x, base->dy[c] = y, base->seen[c] = seen;
            continue;
        }
        char *last = v ? strtok_r(0, space, &rest) : 0;
        int n = v && *v != '!' ? atoi(v) : WORD_KNOWN, kept = (v && *v == '!') || (last && *last == '!'); /* a word he wrote in without a number is one he wants */
        word_mine *m = n > 0 ? add(s, w) : 0;
        if (!m) continue;
        int since = m->n - (m->saved < 0 ? -m->saved : m->saved);
        m->n = n > COUNT_MOST ? COUNT_MOST : n, m->saved = m->n;
        if (since > 0) m->n += since;
        m->keep = kept ? 2 : m->keep == 2 && !old ? 0 : m->keep;
    }
    close(l.fd);
    if (l.bad) {
        for (int i = 0; i < s->mines; i++) s->mine[i].saved = abs(s->mine[i].saved);
        for (word_twos *o = s->two; o < s->two + TWO_KINDS; o++) for (int i = 0; i < o->many; i++) o->at[i].saved = abs(o->at[i].saved);
        return 0;
    }
    for (int i = 0; i < s->mines; i++) if (s->mine[i].saved < 0) s->mine[i--] = s->mine[--s->mines];
    for (word_twos *o = s->two; old && o < s->two + TWO_KINDS; o++) for (int i = 0; i < o->many; i++) if (o->at[i].saved < 0) o->at[i].saved = 0;
    drop_twos(s, 0), stamp_of(&st, s->stamp);
    return 1;
}
int words_fresh(word_store *s, word_hand hand[2], const char *file) {
    struct stat st;
    long now[4];
    if (stat(file, &st)) return 0;
    stamp_of(&st, now);
    return memcmp(now, s->stamp, sizeof now) ? merge(s, hand, file) : 0;
}
int words_load(word_store *s, word_hand hand[2], const char *file) { memset(s->stamp, 0, sizeof s->stamp), memcpy(s->base, hand, sizeof s->base); return merge(s, hand, file); }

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
        for (int i = 0; i < s->mines; i++) if (!s->mine[i].listed == !listed && s->mine[i].n == top) snprintf(t, sizeof t, "%s %d%s\n", s->mine[i].s, top, s->mine[i].keep ? " !" : ""), put(o, t);
        below = top;
    }
}
static int most_used(const void *a, const void *b) { return ((const word_two *)b)->n - ((const word_two *)a)->n; }
static int save(word_store *s, word_hand hand[2], const char *file) {
    struct stat st;
    char tmp[512], t[128];
    long now[4];
    if (snprintf(tmp, sizeof tmp, "%s.new", file) >= (int)sizeof tmp) return 0;
    if (!stat(file, &st)) {
        words_fresh(s, hand, file), stamp_of(&st, now);
        if (memcmp(now, s->stamp, sizeof now)) return 0; /* it could not be read: writing over it would lose what only the file knows */
    } else if (errno == ENOENT && s->stamp[0]) { /* he threw the file away: forget it all */
        for (int i = 0; i < s->mines; i++) if (s->mine[i].saved) s->mine[i--] = s->mine[--s->mines];
        for (word_twos *o = s->two; o < s->two + TWO_KINDS; o++) for (int i = 0; i < o->many; i++) o->at[i].saved = -o->at[i].saved;
        drop_twos(s, 0);
    }
    sink o = {.fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600)};
    if (o.fd < 0) return 0;
    put(&o, "# What the keyboard has learned. Take a line out and it is forgotten.\n# A word and how often you used it; write one in and it is known. With a ! it is never corrected. First your own words, then those of the word list.\n");
    put_words(s, &o, 0), put(&o, "#\n"), put_words(s, &o, 1);
    for (int kind = 0; kind < TWO_KINDS; kind++) {
        word_twos *w = &s->two[kind];
        qsort(w->at, (size_t)w->many, sizeof *w->at, most_used), chain(w), put(&o, about[kind]);
        for (const word_two *m = w->at; m < w->at + w->many && m->n >= WRITTEN; m++) snprintf(t, sizeof t, "@%c %s %s %d\n", SIGNS[kind], m->a, m->b, m->n), put(&o, t);
    }
    put(&o, "# Where your finger lands beside the middle of a key: dots to the right, dots down, how often seen. @@ is a turned page.\n");
    for (const word_hand *h = hand; h < hand + 2; h++) for (int c = 0; c < 26; c++) if (h->seen[c]) snprintf(t, sizeof t, "%s%c %.1f %.1f %d\n", h == hand ? "@" : "@@", 'a' + c, (double)h->dx[c], (double)h->dy[c], h->seen[c]), put(&o, t);
    flush(&o);
    if (fsync(o.fd)) o.bad = 1;
    if (close(o.fd)) o.bad = 1;
    if (o.bad || rename(tmp, file)) { unlink(tmp); return 0; }
    if (!stat(file, &st)) stamp_of(&st, s->stamp);
    for (int i = 0; i < s->mines; i++) s->mine[i].saved = s->mine[i].n >= WRITTEN ? s->mine[i].n : 0;
    for (word_twos *w = s->two; w < s->two + TWO_KINDS; w++) for (int i = 0; i < w->many; i++) w->at[i].saved = w->at[i].n >= WRITTEN ? w->at[i].n : 0;
    for (int i = 0; i < s->mines; i++) if (s->mine[i].keep) s->mine[i].keep = 2;
    memcpy(s->base, hand, sizeof s->base), s->dirty = 0;
    return 1;
}
/* One at a time: whoever read the file before the other one wrote it would write it without what that one had learned. The folder is what they lock, as the file is a new one each time. */
int words_save(word_store *s, word_hand hand[2], const char *file) {
    enum { TRIES = 30, WAIT_US = 10000 };       /* a program that stands still with the lock must not stop this one: we save later */
    char dir[512];
    snprintf(dir, sizeof dir, "%s", file);
    char *cut = strrchr(dir, '/');
    if (cut) cut[cut == dir] = 0;
    int fd = open(cut ? dir : ".", O_RDONLY | O_CLOEXEC), busy = 0, good = 0;
    if (fd < 0) return 0; /* the folder is away: that is not he who threw the file away */
    for (int i = 0; i < TRIES && (busy = flock(fd, LOCK_EX | LOCK_NB) && errno == EWOULDBLOCK); i++) usleep(WAIT_US);
    if (!busy) good = save(s, hand, file);
    if (good) fsync(fd); /* so that the new name survives a power cut */
    close(fd);
    return good;
}
