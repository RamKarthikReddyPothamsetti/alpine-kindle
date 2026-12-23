/* keep.c: the keeper, a process of its own that may wait for the disk. It holds everything that must not get lost.
 * Things that go:   STATE/outbox/ID-CHANNEL.thing (a head, then the data; a file of his is not copied, the head says where it is). Deleted when the other side said DONE.
 * Things that come: hidden .line-ID.part in the folder where they will live, then: written through, renamed, folder written through, noted in STATE/done, DONE.
 * STATE/done: "I id name" before a file gets its name, "D id" when it is there. So whatever moment the power goes, a thing is there once. */
#define _GNU_SOURCE
#define _DARWIN_C_SOURCE
#include "line.h"
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <time.h>
#include <unistd.h>
#ifndef MSG_NOSIGNAL
#define MSG_NOSIGNAL 0
#endif
#ifdef __APPLE__
#define fdatasync fsync
#define st_mtim st_mtimespec
#endif
#ifdef LINE_TEST            /* the tests end us at the n-th step that touches the disk or the line */
static int step_n; static void step(void) { static int at = -2; if (at == -2) { const char *e = getenv("LINE_DIE_AT"); at = e ? atoi(e) : -1; } if (++step_n == at) _exit(9); }
#else
static void step(void) {}
#endif

enum { OFFER = 1, HAVE, START, DATA, END, DONE, GONE };          /* PROTOCOL.md */
enum { SAFE, NOBODY, FULL, AGAIN };
enum { IDLE, OFFERED, CHECKING, SENDING, ENDED };
enum { SYNC_EVERY = 4 << 20, REMEMBER = 512, LAST = 3 };
typedef struct {
    int state, fd, src, room, tries; uint32_t crc, want, inl, head; uint64_t id, size, at, upto; double again, told;
    struct stat st; char name[LINE_NAME], path[LINE_PATH];
} leaving;
typedef struct { int state, fd; uint32_t crc; uint64_t id, size, have, synced; double told; char name[LINE_NAME]; } coming;
typedef struct {
    int fd, alone, up, epoch, log, lines, fresh, look; char state[LINE_PATH], files[LINE_PATH];
    uint64_t done[REMEMBER]; int done_at;
    struct { uint64_t id; char name[LINE_NAME]; } half[8]; int half_at;
    leaving out[LAST]; coming in[LAST]; uint32_t table[256];
    line_span got; uint8_t inb[2 * LINE_SMALL], buf[65536];
} keeper;
static const int CH[LAST] = { LINE_CLIP, LINE_ASK, LINE_FILE };
static int slot(int ch) { return ch == LINE_CLIP ? 0 : ch == LINE_ASK ? 1 : 2; }
static double ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (double)t.tv_sec * 1e3 + (double)t.tv_nsec / 1e6; }
static uint32_t crc(const keeper *k, uint32_t c, const uint8_t *p, size_t n) { c = ~c; while (n--) c = k->table[(c ^ *p++) & 255] ^ c >> 8; return ~c; }

static void out(keeper *k, int op, int ch, int type, int last, const void *a, int an, const void *b, int bn) { /* waits: Ink always reads us */
    uint8_t m[8 + 4096 + 1024]; int n = 8 + an + bn, at = 0;
    put32(m, (uint32_t)(an + bn)); m[4] = (uint8_t)op; m[5] = (uint8_t)ch; m[6] = (uint8_t)type; m[7] = (uint8_t)last;
    memcpy(m + 8, a, (size_t)an); if (bn) memcpy(m + 8 + an, b, (size_t)bn);
    while (at < n && !k->alone) {
        ssize_t w = send(k->fd, m + at, (size_t)(n - at), MSG_NOSIGNAL);
        if (w > 0) at += (int)w;
        else if (errno != EINTR) k->alone = 1;                   /* Ink is gone. What it gave us before still has to be read and kept; then keeper_run() ends */
    }
}
static void frame(keeper *k, int i, int type, const void *a, int an, const void *b, int bn) { step(); k->out[i].room -= 4 + an + bn; out(k, KEEP_FRAME, CH[i], type, k->epoch, a, an, b, bn); }
static void event(keeper *k, int what, int i, int in, uint64_t id, uint64_t done, uint64_t size, const char *name, const char *path) {
    uint8_t h[24]; char t[LINE_NAME + 2 * LINE_PATH + 2];
    put64(h, id); put64(h + 8, done); put64(h + 16, size);
    int a = snprintf(t, LINE_NAME, "%s", name) + 1; if (a > LINE_NAME) a = LINE_NAME;
    int b = snprintf(t + a, sizeof t - (size_t)a - 1, "%s", path) + 1;
    if (a + b > 1000) b = 1000 - a, t[a + b - 1] = 0;
    out(k, KEEP_EVENT, CH[i], what, in, h, 24, t, a + b);
}
static int whole(int fd, const void *p, size_t n) { const char *c = p; while (n) { ssize_t w = write(fd, c, n); if (w > 0) c += w, n -= (size_t)w; else if (errno != EINTR) return -1; } return 0; }
static void folder_sync(const char *path) { int fd = open(path, O_RDONLY | O_CLOEXEC); if (fd >= 0) { fsync(fd); close(fd); } }

/* ---- the note of what is done ---- */
static int is_done(const keeper *k, uint64_t id) { for (int i = 0; i < REMEMBER; i++) if (k->done[i] == id) return 1; return 0; }
static void note(keeper *k, char what, uint64_t id, const char *name) {
    char s[LINE_NAME + 32]; int n = snprintf(s, sizeof s, what == 'I' ? "I %016llx %s\n" : "D %016llx\n", (unsigned long long)id, name);
    step(); if (whole(k->log, s, (size_t)n) || fsync(k->log)) _exit(1);   /* a disk that takes no note may not say DONE */
    step(); k->lines++;
    if (what == 'D') k->done[k->done_at++ % REMEMBER] = id;
}
static void notes_open(keeper *k) { /* reads them, and writes them anew when they got long */
    char p[LINE_PATH + 32], q[LINE_PATH + 32], line[LINE_NAME + 64];
    snprintf(p, sizeof p, "%s/done", k->state); snprintf(q, sizeof q, "%s/done.new", k->state);
    if (k->log >= 0) close(k->log);
    memset(k->done, 0, sizeof k->done); k->done_at = k->half_at = k->lines = 0; memset(k->half, 0, sizeof k->half);
    FILE *f = fopen(p, "r");
    while (f && fgets(line, sizeof line, f)) {
        unsigned long long id; char w; int at = 0;
        k->lines++;
        if (!strchr(line, '\n') || sscanf(line, "%c %16llx%n", &w, &id, &at) != 2) continue;     /* the power went while it was written: it did not count yet */
        if (w == 'D') k->done[k->done_at++ % REMEMBER] = id;
        else if (w == 'I' && line[at] == ' ') { int h = k->half_at++ % 8; k->half[h].id = id; line[strcspn(line, "\n")] = 0; snprintf(k->half[h].name, LINE_NAME, "%s", line + at + 1); }
    }
    if (f) fclose(f);
    int torn = 0; struct stat s; int fd = open(p, O_RDONLY | O_CLOEXEC); char c = '\n';
    if (fd >= 0) { if (!fstat(fd, &s) && s.st_size && pread(fd, &c, 1, s.st_size - 1) == 1) torn = c != '\n'; close(fd); }
    if (k->lines > 4 * REMEMBER || torn) {
        f = fopen(q, "w"); if (!f) _exit(1);
        for (int i = 0; i < REMEMBER; i++) { uint64_t id = k->done[(k->done_at + i) % REMEMBER]; if (id) fprintf(f, "D %016llx\n", (unsigned long long)id); }
        for (int i = 0; i < 8; i++) { int h = (k->half_at + i) % 8; if (k->half[h].id && !is_done(k, k->half[h].id)) fprintf(f, "I %016llx %s\n", (unsigned long long)k->half[h].id, k->half[h].name); }
        if (fflush(f) || fsync(fileno(f))) _exit(1);
        fclose(f); step();
        if (rename(q, p)) _exit(1);
        folder_sync(k->state); k->lines = REMEMBER;
    }
    k->log = open(p, O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0600);
    if (k->log < 0) _exit(1);
}

/* ---- things that go ---- */
static void entry(const keeper *k, char *p, size_t n, uint64_t id, int i, const char *end) { snprintf(p, n, "%s/outbox/%016llx-%d%s", k->state, (unsigned long long)id, CH[i], end); }
static void put(keeper *k, int i, const uint8_t *d, int n) {
    uint64_t id = get64(d); const char *name = (const char *)d + 8, *path = name + strlen(name) + 1; const uint8_t *data = (const uint8_t *)path + strlen(path) + 1;
    char p[LINE_PATH + 64], q[LINE_PATH + 64], head[LINE_NAME + LINE_PATH + 64];
    entry(k, p, sizeof p, id, i, ".thing"); entry(k, q, sizeof q, id, i, ".new");
    int h = snprintf(head, sizeof head, "made %lld\nname %s\npath %s\n\n", (long long)time(0), name, path);
    step();
    int fd = open(q, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
    if (fd < 0 || whole(fd, head, (size_t)h) || whole(fd, data, (size_t)(d + n - data)) || fsync(fd) || (step(), rename(q, p))) { if (fd >= 0) close(fd); unlink(q); event(k, LINE_FAILED, i, 0, id, 0, 0, name, path); return; }
    close(fd); step();
    char o[LINE_PATH + 16]; snprintf(o, sizeof o, "%s/outbox", k->state); folder_sync(o);
    event(k, LINE_KEPT, i, 0, id, 0, 0, name, path); k->fresh = 1;
}
static void shut(leaving *o) { if (o->fd >= 0) close(o->fd); if (o->src >= 0) close(o->src); o->fd = o->src = -1; o->state = IDLE; }
static void gone(keeper *k, int i, int what) { /* out of the outbox */
    leaving *o = &k->out[i]; char p[LINE_PATH + 64], d[LINE_PATH + 16];
    entry(k, p, sizeof p, o->id, i, ".thing"); snprintf(d, sizeof d, "%s/outbox", k->state);
    step(); unlink(p); folder_sync(d); step();
    event(k, what, i, 0, o->id, o->size, o->size, o->name, o->path);
    shut(o); o->tries = 0; k->fresh = 1;
}
static void next(keeper *k, int i) { /* the oldest one of this channel */
    leaving *o = &k->out[i]; char p[LINE_PATH + 64], end[32]; uint64_t best = 0;
    snprintf(p, sizeof p, "%s/outbox", k->state); snprintf(end, sizeof end, "-%d.thing", CH[i]);
    DIR *d = opendir(p);
    for (struct dirent *e; d && (e = readdir(d));) {
        char *rest; if (strlen(e->d_name) < 17) continue;
        uint64_t id = strtoull(e->d_name, &rest, 16);
        if (rest == e->d_name + 16 && !strcmp(rest, end) && id && (!best || id < best)) best = id;
    }
    if (d) closedir(d);
    if (!best) return;
    if (best != o->id) o->tries = 0;
    o->id = best; o->path[0] = o->name[0] = 0; o->size = 0;
    entry(k, p, sizeof p, best, i, ".thing");
    if ((o->fd = open(p, O_RDONLY | O_CLOEXEC)) < 0) return;
    char head[LINE_NAME + LINE_PATH + 64]; ssize_t n = pread(o->fd, head, sizeof head - 1, 0); struct stat s;
    head[n > 0 ? n : 0] = 0;
    char *stop = strstr(head, "\n\n"), *nm = strstr(head, "\nname "), *pa = strstr(head, "\npath "); long long made = 0;
    if (!stop || !nm || !pa || sscanf(head, "made %lld", &made) != 1 || fstat(o->fd, &s)) { gone(k, i, LINE_FAILED); return; }
    o->head = (uint32_t)(stop + 2 - head); o->inl = (uint32_t)s.st_size - o->head;
    nm += 6; pa += 6; *stop = 0; *strchr(nm, '\n') = 0;
    snprintf(o->name, sizeof o->name, "%s", nm); snprintf(o->path, sizeof o->path, "%s", pa);
    o->size = o->inl; memset(&o->st, 0, sizeof o->st);
    if (*o->path) {
        o->src = open(o->path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
        if (o->src < 0 || fstat(o->src, &o->st) || !S_ISREG(o->st.st_mode)) {   /* he deleted it before the computer came */
            uint8_t g[8]; put64(g, o->id); frame(k, i, GONE, g, 8, 0, 0); gone(k, i, LINE_FAILED); return;
        }
        o->size += (uint64_t)o->st.st_size;
    }
    uint8_t f[20]; long long age = (long long)time(0) - made;
    put64(f, o->id); put64(f + 8, o->size); put32(f + 16, age < 0 ? 0 : (uint32_t)age);
    o->state = OFFERED;
    frame(k, i, OFFER, f, 20, o->name, (int)strlen(o->name));
}
static int payload(leaving *o, uint8_t *b, uint64_t at, int n) {
    if (at < o->inl) { if ((uint64_t)n > o->inl - at) n = (int)(o->inl - at); return (int)pread(o->fd, b, (size_t)n, (off_t)(at + o->head)); }
    return o->src < 0 ? 0 : (int)pread(o->src, b, (size_t)n, (off_t)(at - o->inl));
}
static int changed(const leaving *o) {
    struct stat s; if (o->src < 0) return 0;
    return fstat(o->src, &s) || s.st_size != o->st.st_size || s.st_mtim.tv_sec != o->st.st_mtim.tv_sec || s.st_mtim.tv_nsec != o->st.st_mtim.tv_nsec;
}
static void later(leaving *o) { shut(o); o->tries++; o->again = ms() + (o->tries > 5 ? 30000 : 200 << o->tries); }
static int go(keeper *k, int i) { /* one piece of work; 0: nothing to do */
    leaving *o = &k->out[i]; uint8_t h[16];
    if (o->state == IDLE) {
        if (o->again ? ms() < o->again : !k->look) return 0;
        o->again = 0; next(k, i); return 0;
    }
    if (o->state == CHECKING) { /* the other side has a beginning: is it ours? */
        int n = o->at < o->upto ? payload(o, k->buf, o->at, o->upto - o->at < sizeof k->buf ? (int)(o->upto - o->at) : (int)sizeof k->buf) : 0;
        if (n > 0) { o->crc = crc(k, o->crc, k->buf, (size_t)n); o->at += (uint64_t)n; return 1; }
        if (o->at != o->upto || o->crc != o->want) o->at = 0, o->crc = 0;
        put64(h, o->id); put64(h + 8, o->at); o->told = 0; o->state = SENDING;
        frame(k, i, START, h, 16, 0, 0); return 1;
    }
    if (o->state != SENDING || o->room < LINE_CHUNK + 64) return 0;
    put64(h, o->id); put64(h + 8, o->at);
    if (o->at < o->size) {
        int want = LINE_CHUNK - 16; if (o->size - o->at < (uint64_t)want) want = (int)(o->size - o->at);
        int n = payload(o, k->buf, o->at, want);
        if (n <= 0) { later(o); return 1; }                      /* it got shorter under our hands: offer it anew */
        o->crc = crc(k, o->crc, k->buf, (size_t)n); o->at += (uint64_t)n;
        frame(k, i, DATA, h, 16, k->buf, n);
        if (ms() - o->told > 150) o->told = ms(), event(k, LINE_PROGRESS, i, 0, o->id, o->at, o->size, o->name, o->path);
        return 1;
    }
    if (changed(o)) { later(o); return 1; }                      /* half old, half new is no file */
    put32(h + 8, o->crc); o->state = ENDED; frame(k, i, END, h, 12, 0, 0);
    return 1;
}

/* ---- things that come ---- */
static const char *home(const keeper *k, int i, char *b, size_t n) { snprintf(b, n, "%s%s", i == 2 ? k->files : k->state, i == 1 ? "/answers" : ""); return b; }
static void part(const keeper *k, int i, uint64_t id, char *b, size_t n) { char d[LINE_PATH + 16]; snprintf(b, n, "%s/.line-%016llx.part", home(k, i, d, sizeof d), (unsigned long long)id); }
static void reply(keeper *k, int i, uint64_t id, int code) { uint8_t h[10]; put64(h, id); put16(h + 8, (unsigned)code); frame(k, i, DONE, h, 10, 0, 0); }
static void clean(char *to, const uint8_t *d, int n) { /* a name that is safe on every disk, the Kindle's FAT too */
    int j = 0;
    for (int i = 0, m; i < n && j < 116; i += m) {
        uint8_t c = d[i]; m = c < 0x80 ? 1 : c >= 0xC2 && c < 0xE0 ? 2 : c >= 0xE0 && c < 0xF0 ? 3 : c >= 0xF0 && c < 0xF5 ? 4 : 1;
        for (int q = 1; q < m; q++) if (i + q >= n || (d[i + q] & 0xC0) != 0x80) m = 0;   /* no letter: the disk of the Kindle would refuse it */
        if (!m) m = 1, c = 0;
        if (m == 1) to[j++] = c < 32 || c > 126 || strchr("/\\:*?\"<>|", c) ? '_' : (char)c;
        else memcpy(to + j, d + i, (size_t)m), j += m;
    }
    while (j && (to[j - 1] == ' ' || to[j - 1] == '.')) j--;
    to[j] = 0;
    if (to[0] == '.') to[0] = '_';
    if (!j) strcpy(to, "unnamed");
}
static void drop(coming *c) { if (c->fd >= 0) close(c->fd); c->fd = -1; c->state = IDLE; }
static void landed(keeper *k, int i, const char *path) {
    coming *c = &k->in[i]; const char *n = strrchr(path, '/');
    note(k, 'D', c->id, ""); reply(k, i, c->id, SAFE);
    event(k, LINE_GOT, i, 1, c->id, c->size, c->size, n ? n + 1 : path, path);
    if (c->fd >= 0) close(c->fd);
    c->fd = -1; c->state = IDLE;
    if (k->lines > 8 * REMEMBER) notes_open(k);
}
static void land(keeper *k, int i) { /* it is complete and its sum is right */
    coming *c = &k->in[i]; char d[LINE_PATH + 16], p[LINE_PATH + 64], t[LINE_PATH + LINE_NAME + 48], name[LINE_NAME + 16]; struct stat s;
    home(k, i, d, sizeof d); part(k, i, c->id, p, sizeof p);
    step(); if (fsync(c->fd)) { reply(k, i, c->id, FULL); drop(c); return; }
    snprintf(name, sizeof name, "%s", i == 0 ? "clip" : c->name);
    snprintf(t, sizeof t, "%s/%s", d, name);
    if (i == 2) {                                                /* never over a file that is there */
        const char *dot = strrchr(c->name, '.'); int stem = dot && dot > c->name ? (int)(dot - c->name) : (int)strlen(c->name);
        for (int n = 2; !lstat(t, &s); n++) { snprintf(name, sizeof name, "%.*s %d%s", stem, c->name, n, c->name + stem); snprintf(t, sizeof t, "%s/%s", d, name); }
        note(k, 'I', c->id, name);
    }
    step(); if (rename(p, t)) { reply(k, i, c->id, FULL); drop(c); return; }
    step(); folder_sync(d); landed(k, i, t);
}
static void offered(keeper *k, int i, const uint8_t *d, int n) {
    coming *c = &k->in[i]; char p[LINE_PATH + 64], dir[LINE_PATH + 16], t[LINE_PATH + LINE_NAME + 48]; struct stat s; struct statvfs v;
    drop(c);
    if (n < 20) return;
    c->id = get64(d); c->size = get64(d + 8); c->crc = 0; c->have = c->synced = 0; c->told = ms(); clean(c->name, d + 20, n - 20);
    if (!c->id) return;
    if (is_done(k, c->id)) { reply(k, i, c->id, SAFE); return; } /* it is here, only our DONE got lost */
    part(k, i, c->id, p, sizeof p); home(k, i, dir, sizeof dir);
    for (int h = 0; h < 8; h++) if (k->half[h].id == c->id && lstat(p, &s)) { /* we fell between the new name and the note */
        snprintf(t, sizeof t, "%s/%s", dir, k->half[h].name);
        if (!lstat(t, &s) && (uint64_t)s.st_size == c->size) { folder_sync(dir); landed(k, i, t); return; }
    }
    step(); c->fd = open(p, O_RDWR | O_CREAT | O_CLOEXEC, 0644);
    if (c->fd < 0 || fstat(c->fd, &s)) { reply(k, i, c->id, FULL); drop(c); return; }
    if ((uint64_t)s.st_size > c->size) { if (ftruncate(c->fd, 0)) { reply(k, i, c->id, FULL); drop(c); return; } s.st_size = 0; }
    if (!fstatvfs(c->fd, &v) && (uint64_t)v.f_bavail * v.f_frsize < c->size - (uint64_t)s.st_size + (16u << 20)) { reply(k, i, c->id, FULL); drop(c); return; }
    c->size = get64(d + 8); c->state = CHECKING;
}
static int come(keeper *k, int i) { /* reading again what we had before the break */
    coming *c = &k->in[i]; uint8_t h[20];
    if (c->state != CHECKING) return 0;
    ssize_t n = pread(c->fd, k->buf, sizeof k->buf, (off_t)c->have);
    if (n > 0) { c->crc = crc(k, c->crc, k->buf, (size_t)n); c->have += (uint64_t)n; return 1; }
    c->synced = c->have; c->state = OFFERED;
    put64(h, c->id); put64(h + 8, c->have); put32(h + 16, c->crc); frame(k, i, HAVE, h, 20, 0, 0);
    return 1;
}
static void hear(keeper *k, int i, int type, const uint8_t *d, int n) {
    leaving *o = &k->out[i]; coming *c = &k->in[i];
    if (n < 8) return;
    uint64_t id = get64(d);
    if (type == OFFER) offered(k, i, d, n);
    else if (type == HAVE && n >= 20 && o->state == OFFERED && id == o->id) {
        o->upto = get64(d + 8); o->at = 0; o->crc = 0; o->want = get32(d + 16); o->state = CHECKING;
        if (o->upto > o->size) o->upto = 0, o->want = 0;
    } else if (type == DONE && n >= 10 && o->state != IDLE && id == o->id) {
        int code = (int)get16(d + 8);
        if (code == SAFE) gone(k, i, LINE_SENT);
        else if (code == NOBODY) gone(k, i, LINE_FAILED);
        else if (code == FULL) { event(k, LINE_WAITS, i, 0, o->id, 0, o->size, o->name, o->path); shut(o); o->again = ms() + 60000; }
        else later(o);
    } else if (id != c->id || c->state == IDLE) return;
    else if (type == START && n >= 16) {
        if (get64(d + 8) != c->have) { c->have = c->synced = 0; c->crc = 0; if (ftruncate(c->fd, 0)) { reply(k, i, id, FULL); drop(c); return; } }
        c->state = SENDING;
    } else if (type == DATA && n > 16 && c->state == SENDING && get64(d + 8) == c->have) {
        if (c->have + (uint64_t)(n - 16) > c->size) { drop(c); return; }
        step();
        if (pwrite(c->fd, d + 16, (size_t)(n - 16), (off_t)c->have) != n - 16) { reply(k, i, id, FULL); drop(c); return; }
        c->crc = crc(k, c->crc, d + 16, (size_t)(n - 16)); c->have += (uint64_t)(n - 16);
        if (c->have - c->synced >= SYNC_EVERY) fdatasync(c->fd), c->synced = c->have;   /* a little at a time: one long write at the end would hold up the others */
        if (ms() - c->told > 150) c->told = ms(), event(k, LINE_PROGRESS, i, 1, id, c->have, c->size, c->name, "");
    } else if (type == END && n >= 12 && c->state == SENDING) {
        if (c->have == c->size && get32(d + 8) == c->crc) land(k, i);
        else { if (ftruncate(c->fd, 0)) {} reply(k, i, id, AGAIN); drop(c); }
    } else if (type == GONE) { char p[LINE_PATH + 64]; part(k, i, id, p, sizeof p); drop(c); unlink(p); }
}

static void fresh_line(keeper *k, int epoch) {
    k->up = 1; k->epoch = epoch; k->fresh = 1;
    for (int i = 0; i < LAST; i++) { shut(&k->out[i]); drop(&k->in[i]); k->out[i].room = KEEP_ROOM_FULL; k->out[i].again = 0; k->out[i].tries = 0; }
}
static void message(keeper *k, const uint8_t *m, int n) {
    int op = m[4], i = slot(m[5]); uint8_t b[4];
    if (op == KEEP_PUT) put(k, i, m + 8, n);
    else if (op == KEEP_DOWN) { if (k->epoch == m[7]) k->up = 0; for (int j = 0; j < LAST; j++) shut(&k->out[j]), drop(&k->in[j]); }
    else {
        if (!k->up || k->epoch != m[7]) fresh_line(k, m[7]);
        if (op == KEEP_ROOM) k->out[i].room += (int)get32(m + 8);
        else if (op == KEEP_FRAME) { hear(k, i, m[6], m + 8, n); put32(b, (uint32_t)n + 4); out(k, KEEP_TOOK, m[5], 0, k->epoch, b, 4, 0, 0); }
    }
}
static void old_parts(const char *dir) { /* a thing that was given up while we were not there */
    DIR *d = opendir(dir); struct stat s; char p[LINE_PATH + 300];
    for (struct dirent *e; d && (e = readdir(d));) {
        size_t n = strlen(e->d_name);
        if (n != 27 || strncmp(e->d_name, ".line-", 6) || strcmp(e->d_name + 22, ".part")) continue;
        snprintf(p, sizeof p, "%s/%s", dir, e->d_name);
        if (!lstat(p, &s) && time(0) - s.st_mtime > 14 * 86400) unlink(p);
    }
    if (d) closedir(d);
}
void keeper_run(int fd, const char *state, const char *files) {
    static keeper kept; keeper *k = &kept; char p[LINE_PATH + 32];    /* the one static: this process has no other place, and Ink does not pay for pages never touched */
    k->fd = fd; k->log = -1;
    snprintf(k->state, sizeof k->state, "%s", state); snprintf(k->files, sizeof k->files, "%s", files);
    for (int i = 0; i < LAST; i++) k->out[i].fd = k->out[i].src = k->in[i].fd = -1;
    for (uint32_t i = 0, j; i < 256; i++) { uint32_t c = i; for (j = 0; j < 8; j++) c = c & 1 ? 0xEDB88320u ^ c >> 1 : c >> 1; k->table[i] = c; }
    fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) & ~O_NONBLOCK);
    snprintf(p, sizeof p, "%s/outbox", state); mkdir(p, 0700);
    snprintf(p, sizeof p, "%s/answers", state); mkdir(p, 0700); old_parts(p); old_parts(files); old_parts(state);
    snprintf(p, sizeof p, "%s/lock", state);
    int lock = open(p, O_RDWR | O_CREAT | O_CLOEXEC, 0600);      /* the keeper of an Ink that just died may still be giving a file its name */
    if (lock < 0) _exit(1);
    while (flock(lock, LOCK_EX)) if (errno != EINTR) _exit(1);
    notes_open(k);
    for (int busy = 0;;) {
        struct pollfd q = { fd, POLLIN, 0 }; double wait = 1e9, now = ms();
        for (int i = 0; i < LAST; i++) if (k->up && k->out[i].state == IDLE && k->out[i].again && k->out[i].again - now < wait) wait = k->out[i].again - now;
        int got = poll(&q, 1, busy ? 0 : wait > 1e8 ? -1 : wait < 0 ? 0 : (int)wait + 1);
        if (got > 0) {
            if (k->got.a == k->got.b) k->got.a = k->got.b = 0;
            else if (k->got.a > LINE_SMALL / 2) memmove(k->inb, k->inb + k->got.a, (size_t)(k->got.b - k->got.a)), k->got.b -= k->got.a, k->got.a = 0;
            ssize_t n = recv(fd, k->inb + k->got.b, sizeof k->inb - (size_t)k->got.b, 0);
            if (n == 0 || (n < 0 && errno != EINTR)) _exit(0);
            if (n > 0) k->got.b += (int)n;
            while (k->got.b - k->got.a >= 8) {
                uint8_t *m = k->inb + k->got.a; int len = (int)get32(m);
                if (k->got.b - k->got.a < 8 + len) break;
                message(k, m, len); k->got.a += 8 + len;
            }
        }
        busy = 0;
        if (k->up) { k->look = k->fresh; k->fresh = 0; for (int i = 0; i < LAST; i++) busy |= come(k, i) | go(k, i); busy |= k->fresh; }
    }
}
