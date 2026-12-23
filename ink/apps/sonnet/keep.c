/* keep.c: see keep.h */
#include "keep.h"
#include <dirent.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

/* ---- files ---- */

int keep_read(const keep *k, const char *name, char *to, int room) {
    char path[400];
    snprintf(path, sizeof path, "%s/%s", k->dir, name);
    int fd = open(path, O_RDONLY | O_CLOEXEC), n = 0;
    if (fd < 0) return 0;
    for (ssize_t r; n < room && (r = read(fd, to + n, (size_t)(room - n))) > 0;) n += (int)r;
    return close(fd), n < room ? n : 0; /* what is too long would be half a thing */
}
int keep_write(const keep *k, const char *name, const char *bytes, int n) {
    char path[400], part[400];
    snprintf(path, sizeof path, "%s/%s", k->dir, name), snprintf(part, sizeof part, "%s/.new", k->dir);
    if (!n) return !unlink(path) || access(path, F_OK);
    int fd = open(part, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600), good = fd >= 0, at = 0;
    for (ssize_t w; good && at < n; at += (int)w) if ((w = write(fd, bytes + at, (size_t)(n - at))) <= 0) good = 0;
    if (good) good = !fsync(fd);
    if (fd >= 0 && close(fd)) good = 0;
    if (good && !rename(part, path)) return 1;
    return unlink(part), 0;
}
int keep_id(const char *id) {
    size_t n = strlen(id);
    return n > 0 && n < ID && strspn(id, "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-") == n;
}
int keep_part(const char *b, int n, int *at, char name[16], const char **data, int *length) {
    int i = *at, k = 0, len = 0;
    while (i < n && b[i] != ' ' && k < 15) name[k++] = b[i++];
    if (!k || i >= n || b[i++] != ' ' || i >= n || b[i] < '0' || b[i] > '9') return 0;
    name[k] = 0;
    while (i < n && b[i] >= '0' && b[i] <= '9' && len < DOC) len = len * 10 + b[i++] - '0';
    if (i >= n || b[i++] != '\n' || len > n - i) return 0;
    *data = b + i, *length = len, *at = i + len;
    return 1;
}
/* Copies one line (up to `end`), whole letters only and without control letters. */
static void line_copy(char *to, size_t room, const char *s, const char *end) {
    size_t n = 0;
    for (; s < end && n < room - 1; s++) if ((unsigned char)*s >= 32) to[n++] = *s;
    if (s < end) while (n && ((unsigned char)*s & 0xC0) == 0x80) s--, n--; /* s is the first byte that is left out: it has to begin a letter */
    to[n] = 0;
}

/* ---- the list: what the computer said, then what he wishes, then what waits ---- */

int keep_find(const keep *k, const char *id) { for (int i = 0; i < k->many; i++) if (!strcmp(k->item[i].id, id)) return i; return -1; }
static int newer(const void *a, const void *b) {
    const talk_item *x = a, *y = b;
    return x->when != y->when ? (x->when < y->when) - (x->when > y->when) : strcmp(y->id, x->id);
}
static void list_make(keep *k) {
    k->many = 0;
    for (const char *s = k->raw, *end = s + k->raw_n, *next; s < end && k->many < TALKS_MOST; s = next) {
        talk_item *t = &k->item[k->many];
        const char *stop = memchr(s, '\n', (size_t)(end - s)), *a, *b;
        next = stop ? stop + 1 : end;
        if (!stop || !(a = memchr(s, '\t', (size_t)(stop - s))) || !(b = memchr(a + 1, '\t', (size_t)(stop - a - 1)))) continue;
        line_copy(t->id, sizeof t->id, s, a), line_copy(t->title, sizeof t->title, b + 1, stop), t->when = atol(a + 1), t->waits = 0;
        if (keep_id(t->id)) k->many++;
    }
    for (int i = 0; i < k->wishes; i++) {
        const wish *w = &k->wish[i];
        int at = keep_find(k, w->id);
        if (at < 0) continue; /* BACK: the computer's next list has it */
        if (w->what == GONE) memmove(k->item + at, k->item + at + 1, sizeof *k->item * (size_t)(--k->many - at));
        if (w->what == NAMED) memcpy(k->item[at].title, w->title, TITLE);
    }
    for (int i = 0; i < k->asks; i++) {
        const asked *q = &k->ask[i];
        int at = keep_find(k, q->talk), gone = 0;
        for (int j = 0; j < k->wishes; j++) gone |= k->wish[j].what == GONE && !strcmp(k->wish[j].id, q->talk);
        if (gone || (at < 0 && k->many == TALKS_MOST)) continue;
        if (at < 0) at = k->many++, memcpy(k->item[at].id, q->talk, ID), line_copy(k->item[at].title, 61, q->text, q->text + strlen(q->text)), k->item[at].when = 0; /* as the computer will call it */
        if (q->when > k->item[at].when) k->item[at].when = q->when;
        k->item[at].waits = 1;
    }
    qsort(k->item, (size_t)k->many, sizeof *k->item, newer);
}
static int listed(const keep *k, const char *id) { int at = keep_find(k, id); return at >= 0 && at < KEPT; }
static void tidy(keep *k) { /* talks that are no longer among the newest: the computer has them */
    char id[ID], path[400];
    DIR *d = opendir(k->dir);
    for (struct dirent *e; d && (e = readdir(d));) {
        size_t n = strlen(e->d_name);
        if (n < 6 || n - 5 >= ID || strcmp(e->d_name + n - 5, ".talk")) continue;
        memcpy(id, e->d_name, n - 5), id[n - 5] = 0;
        if (!listed(k, id)) snprintf(path, sizeof path, "%s/%s", k->dir, e->d_name), unlink(path);
    }
    if (d) closedir(d);
}
void keep_list(keep *k, const char *bytes, int n) {
    if (n > DOC) return;
    int same = n == k->raw_n && !memcmp(bytes, k->raw, (size_t)n);
    if (!same) memcpy(k->raw, bytes, (size_t)n), k->raw_n = n, keep_write(k, "list", bytes, n);
    list_make(k);
    if (!same) tidy(k);
}

/* ---- what waits, and what he wishes: a line each ---- */

static int asks_save(keep *k) { /* NUMBER WHEN TALK LENGTH, and the question behind it */
    static char b[ASKED_MOST * (ASK_MOST + 160)];
    int n = 0;
    for (int i = 0; i < k->asks; i++) n += snprintf(b + n, sizeof b - (size_t)n, "%016llx %ld %s %d\n%s\n", (unsigned long long)k->ask[i].number, k->ask[i].when, k->ask[i].talk, (int)strlen(k->ask[i].text), k->ask[i].text);
    return keep_write(k, "asked", b, n);
}
static void asks_load(keep *k) {
    static char b[ASKED_MOST * (ASK_MOST + 160)];
    int n = keep_read(k, "asked", b, sizeof b - 1), at = 0;
    for (b[n] = 0; k->asks < ASKED_MOST && at < n;) {
        asked *q = &k->ask[k->asks];
        unsigned long long number;
        int length, head = 0;
        if (sscanf(b + at, "%16llx %ld %64s %d%n", &number, &q->when, q->talk, &length, &head) != 4 || !head || b[at + head] != '\n' || length < 1 || length > ASK_MOST || length > n - at - head - 1 || !keep_id(q->talk)) return;
        q->number = number, memcpy(q->text, b + at + head + 1, (size_t)length), q->text[length] = 0, k->asks++, at += head + length + 2;
    }
}
int keep_asked(keep *k, uint64_t number, const char *talk, const char *text, long when) {
    if (k->asks == ASKED_MOST) return 0;
    asked *q = &k->ask[k->asks++];
    *q = (asked){.number = number, .when = when}, snprintf(q->talk, sizeof q->talk, "%s", talk), snprintf(q->text, sizeof q->text, "%s", text);
    int good = asks_save(k);
    return list_make(k), good;
}
void keep_arrived(keep *k, uint64_t number) {
    for (int i = 0; i < k->asks; i++) if (k->ask[i].number == number) { memmove(k->ask + i, k->ask + i + 1, sizeof *k->ask * (size_t)(--k->asks - i)), asks_save(k), list_make(k); return; }
}
static void wishes_save(keep *k) {
    static char b[WISHES * (ID + TITLE + 8)];
    int n = 0;
    for (int i = 0; i < k->wishes; i++) n += snprintf(b + n, sizeof b - (size_t)n, "%d %s %s\n", k->wish[i].what, k->wish[i].id, k->wish[i].title);
    keep_write(k, "wishes", b, n);
}
static void wishes_load(keep *k) {
    static char b[WISHES * (ID + TITLE + 8)];
    int n = keep_read(k, "wishes", b, sizeof b - 1);
    b[n] = 0;
    for (char *s = b, *end; k->wishes < WISHES && (end = strchr(s, '\n')); s = end + 1) {
        wish *w = &k->wish[k->wishes];
        int head = 0;
        *end = 0;
        if (sscanf(s, "%d %64s%n", &w->what, w->id, &head) != 2 || w->what < GONE || w->what > NAMED || !keep_id(w->id) || !s[head]) continue;
        line_copy(w->title, sizeof w->title, s + head + 1, end), k->wishes++;
    }
}
int keep_wish(keep *k, int what, const char *id, const char *title) {
    int at = 0;
    while (at < k->wishes && (strcmp(k->wish[at].id, id) || (k->wish[at].what == NAMED) != (what == NAMED))) at++; /* GONE and BACK take each other's place */
    if (at == WISHES) return 0;
    wish *w = &k->wish[at];
    *w = (wish){.what = what}, snprintf(w->id, sizeof w->id, "%s", id), line_copy(w->title, sizeof w->title, title, title + strlen(title));
    if (at == k->wishes) k->wishes++;
    return wishes_save(k), list_make(k), 1;
}
static int waits(const keep *k, const char *id) { for (int i = 0; i < k->asks; i++) if (!strcmp(k->ask[i].talk, id)) return 1; return 0; }
void keep_granted(keep *k) {
    int n = 0;
    for (int i = 0; i < k->wishes; i++) if (k->wish[i].what == GONE && waits(k, k->wish[i].id)) k->wish[n++] = k->wish[i];
    if (n != k->wishes) k->wishes = n, wishes_save(k), list_make(k);
}

/* ---- a talk ---- */

int keep_load(const keep *k, const char *id, char *to, int room) { char name[ID + 8]; snprintf(name, sizeof name, "%s.talk", id); return keep_id(id) ? keep_read(k, name, to, room) : 0; }
void keep_talk(keep *k, const char *id, const char *bytes, int n) { char name[ID + 8]; snprintf(name, sizeof name, "%s.talk", id); if (keep_id(id) && (!n || listed(k, id))) keep_write(k, name, bytes, n); }

int keep_open(keep *k, const char *dir) {
    snprintf(k->dir, sizeof k->dir, "%s", dir), mkdir(dir, 0700);
    if (!(k->item = calloc(TALKS_MOST, sizeof *k->item)) || !(k->raw = malloc(DOC))) return 0;
    k->raw_n = keep_read(k, "list", k->raw, DOC), asks_load(k), wishes_load(k), list_make(k);
    return 1;
}
