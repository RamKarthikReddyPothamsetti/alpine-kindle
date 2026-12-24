/* keep.c: see keep.h */
#define _DARWIN_C_SOURCE
#include "keep.h"
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

enum { LINE_ROOM = 1 << 16, FILE_PATH = KEEP_PATH + 64 };
static uint64_t mixed(uint64_t h, const void *b, size_t n) { for (const uint8_t *c = b; n--; c++) h = (h ^ *c) * 1099511628211u; return h; }
void kept_name(const char *path, char out[32]) { snprintf(out, 32, "%016llx.txt", (unsigned long long)mixed(14695981039346656037u, path, strlen(path))); }
static void before_name(const char *path, char out[32]) { /* as v1.0 made it: 32 bits */
    uint32_t h = 2166136261u;
    for (; *path; path++) h = (h ^ (uint8_t)*path) * 16777619u;
    snprintf(out, 32, "%08x", (unsigned)h);
}
uint64_t kept_print(const char *path) { /* its first 64 KB and its length */
    uint8_t b[4096];
    struct stat s;
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return 0;
    uint64_t h = 14695981039346656037u;
    if (!fstat(fd, &s)) h = mixed(h, &s.st_size, sizeof s.st_size);
    ssize_t n = 0;
    for (int i = 0; i < 16 && (n = read(fd, b, sizeof b)) > 0; i++) h = mixed(h, b, (size_t)n);
    close(fd);
    return n < 0 ? 0 : h | 1;
}

const int kept_sizes[SIZES] = {20, 24, 27, 30, 34, 38, 44, 52}; /* as in v1.0 */

/* ---- places ---- */
static double inside(double v) { return v >= 0 ? v <= 1 ? v : 1 : 0; } /* what is no number becomes 0 */
void kept_share(kept_head *h, int page, double part, int pages) { h->page = page, h->pages = pages, h->share = pages > 0 ? (page + part) / pages : 0; }
int kept_page(const kept_head *h, double at) { int p = (int)floor(at * h->pages + 1e-6); return p >= h->pages ? h->pages - 1 : p < 0 ? 0 : p; }
void kept_fit(kept_head *h, int pages) {
    int same = h->pages == pages;
    h->pages = pages;
    if (!same) h->page = kept_page(h, h->share); /* the share stays as it was, so other letters and back again lead to the same place */
    if (h->page >= pages) h->page = pages - 1;
    if (h->page < 0) h->page = 0;
}

/* ---- marks ---- */
static int put_text(kept *k, const char *s) { /* -1: no room. A tab or a line end would break the line in the file */
    int n = (int)strlen(s), at = k->used;
    if (n + 1 > MARKS_ROOM - at) return -1;
    for (int i = 0; i <= n; i++) k->room[at + i] = s[i] == '\t' || s[i] == '\n' || s[i] == '\r' ? ' ' : s[i];
    return k->used += n + 1, at;
}
static void take_text(kept *k, int at) { /* what lies behind it moves up */
    int n = (int)strlen(k->room + at) + 1;
    memmove(k->room + at, k->room + at + n, (size_t)(k->used - at - n)), k->used -= n;
    for (int i = 0; i < k->marks; i++) k->mark[i].text -= k->mark[i].text > at ? n : 0, k->mark[i].note -= k->mark[i].note > at ? n : 0;
}
int kept_add(kept *k, int kind, double at, long long when, const char *text, const char *note) {
    int was = k->used, t, n, i = k->marks;
    if (i >= MARKS_MOST) return -1;
    if ((t = put_text(k, text)) < 0 || (n = put_text(k, note)) < 0) return k->used = was, -1;
    for (; i > 0 && k->mark[i - 1].at > at; i--) k->mark[i] = k->mark[i - 1];
    k->mark[i] = (kept_mark){at, when, kind, t, n}, k->marks++;
    return i;
}
void kept_drop(kept *k, int i) {
    kept_mark m = k->mark[i];
    memmove(k->mark + i, k->mark + i + 1, (size_t)(--k->marks - i) * sizeof *k->mark);
    take_text(k, m.note), take_text(k, m.text); /* the note lies behind its text */
}
int kept_note(kept *k, int i, const char *note) {
    kept_mark m = k->mark[i];
    char *text = strdup(k->room + m.text);
    if (!text || k->used + (int)strlen(note) + (int)strlen(text) + 2 > MARKS_ROOM) { free(text); return -1; }
    kept_drop(k, i), i = kept_add(k, m.kind, m.at, m.when, text, note), free(text);
    return i;
}

/* ---- the file: "name value" in each line, and a mark as "h <tab> place <tab> time <tab> text <tab> note", as v1.0 wrote it ---- */
static int mark_line(char *line, double *at, long long *when, char **text, char **note) {
    char *f[5] = {0}, *e1, *e2;
    int n = 0;
    for (char *p = line; p && n < 5; n++) { f[n] = p, p = strchr(p, '\t'); if (p) *p++ = 0; }
    if (n < 3 || strlen(f[0]) != 1) return 0;
    *at = strtod(f[1], &e1), *when = strtoll(f[2], &e2, 10), *text = n > 3 ? f[3] : "", *note = n > 4 ? f[4] : "";
    if (e1 == f[1] || *e1 || e2 == f[2] || *e2 || !(*at >= 0 && *at <= 1)) return 0;
    return f[0][0] == MARK_RIBBON || (f[0][0] == MARK_PASSAGE && **text) ? f[0][0] : 0;
}
static int look_read(const char *v, kept_look *l) { /* an older file has two of them, a damaged one anything */
    static const int least[] = {0, 0, 0, 0, -SIZE_USUAL, 0, 0, 0}, most[] = {1, 2, 1, 1, SIZES - 1 - SIZE_USUAL, 4, 2, 2};
    int a[8] = {0}, many = sscanf(v, "%d %d %d %d %d %d %d %d", a, a + 1, a + 2, a + 3, a + 4, a + 5, a + 6, a + 7);
    for (int i = 0; i < 8; i++) a[i] = a[i] < least[i] ? least[i] : a[i] > most[i] ? most[i] : a[i];
    if (many >= 2) *l = (kept_look){a[0], a[1], a[2], a[3], a[4], a[5], a[6], a[7]};
    return many >= 2;
}
static void look_write(FILE *f, const kept_look *l) { fprintf(f, "look %d %d %d %d %d %d %d %d\n", l->turned, l->darker, l->scroll, l->columns, l->size, l->spacing, l->margins, l->font); }
static void head_line(kept_head *h, char *line) {
    char *v = strchr(line, ' ');
    if (!v) return;
    *v++ = 0;
    kept_cut c;
    if (!strcmp(line, "path")) snprintf(h->path, sizeof h->path, "%s", v);
    else if (!strcmp(line, "title")) snprintf(h->title, sizeof h->title, "%s", v);
    else if (!strcmp(line, "author")) snprintf(h->author, sizeof h->author, "%s", v);
    else if (!strcmp(line, "size")) h->size = atoll(v);
    else if (!strcmp(line, "print")) h->print = strtoull(v, 0, 16);
    else if (!strcmp(line, "opened")) h->opened = atoll(v);
    else if (!strcmp(line, "seen")) h->seen = atoll(v);
    else if (!strcmp(line, "page")) h->page = atoi(v) > 0 ? atoi(v) : 0;
    else if (!strcmp(line, "pages")) h->pages = atoi(v) > 0 ? atoi(v) : 0;
    else if (!strcmp(line, "share") || !strcmp(line, "ppos")) h->share = inside(atof(v));
    else if (!strcmp(line, "look")) h->looked = look_read(v, &h->look);
    else if (!strcmp(line, "em")) { for (int i = 0; i < SIZES; i++) if (kept_sizes[i] == atoi(v) && i != SIZE_USUAL) h->look.size = i - SIZE_USUAL, h->looked = 1; } /* only v1.0 wrote it */
    else if (!strcmp(line, "pace")) { if (sscanf(v, "%d %d", &h->pace, &h->paced) != 2) h->pace = h->paced = 0; }
    else if (!strcmp(line, "cut") && sscanf(v, "%f %f %f %f %f %f %f %f %f %f", &c.w, &c.h, &c.side[0].x0, &c.side[0].y0, &c.side[0].x1, &c.side[0].y1, &c.side[1].x0, &c.side[1].y0, &c.side[1].x1, &c.side[1].y1) == 10) h->cut = c;
}
/* 1: all of it is read; 0: there is none; -1: there is one, but not all of it can be read. marks: also those; 0: only the head. since: only marks that are newer. */
static int read_file(const char *path, kept_head *h, kept *marks, long long since, long long *newest) {
    FILE *f = fopen(path, "re");
    const int none = !f && (errno == ENOENT || errno == ENOTDIR);
    char *line = f ? malloc(LINE_ROOM) : 0;
    while (line && fgets(line, LINE_ROOM, f)) {
        double at;
        long long when;
        char *text, *note;
        int kind;
        line[strcspn(line, "\r\n")] = 0;
        if (!line[0] || line[1] != '\t') { if (h) head_line(h, line); continue; }
        if (!marks) { if (h) break; continue; } /* the head comes first */
        if (!(kind = mark_line(line, &at, &when, &text, &note)) || when <= since) continue;
        kept_add(marks, kind, at, when, text, note);
        if (newest && when > *newest) *newest = when;
    }
    int good = none ? 0 : !line || ferror(f) ? -1 : 1;
    free(line);
    if (f) fclose(f);
    return good;
}
int kept_read(const char *own, const char *name, kept_head *h) {
    char at[FILE_PATH];
    memset(h, 0, sizeof *h), snprintf(at, sizeof at, "%s/%s", own, name);
    return read_file(at, h, 0, 0, 0) > 0 && h->path[0];
}
static void before_path(const char *before, const char *path, const char *end, char out[FILE_PATH]) { char name[32]; before_name(path, name), snprintf(out, FILE_PATH, "%s/%s%s", before, name, end); }
int kept_before(const char *before, const char *path, kept_head *h) {
    char at[FILE_PATH];
    memset(h, 0, sizeof *h), before_path(before, path, ".txt", at);
    int got = read_file(at, h, 0, 0, 0);
    if (got <= 0 || strcmp(h->path, path)) return got < 0 ? -1 : 0;
    if (h->pages && fabs(h->share * h->pages - h->page) > 1) h->share = (double)h->page / h->pages; /* its share is missing or old: then the page counts */
    return 1;
}
static void ribbons_before(kept *k, const char *before, const char *path) { /* "mark PAGE", and mostly "mpos SHARE" behind it */
    char at[FILE_PATH], line[700];
    before_path(before, path, ".txt", at);
    FILE *f = fopen(at, "re");
    for (int page = -1; f && fgets(line, sizeof line, f);) {
        double share;
        if (sscanf(line, "mpos %lf", &share) == 1 && page >= 0) { k->mark[k->marks - 1].at = inside(share), page = -1; continue; } /* v1.0 kept them in no order; sorted below */
        if (sscanf(line, "mark %d", &page) != 1 || page < 0 || k->h.pages < 1) continue;
        if (k->marks < MARKS_MOST) { int t = put_text(k, ""), n = put_text(k, ""); if (n >= 0) k->mark[k->marks++] = (kept_mark){inside((double)page / k->h.pages), k->h.opened, MARK_RIBBON, t, n}; }
    }
    if (!f || ferror(f)) k->unread = 1;
    if (f) fclose(f);
    for (int i = 1; i < k->marks; i++) for (int j = i; j > 0 && k->mark[j - 1].at > k->mark[j].at; j--) { kept_mark m = k->mark[j]; k->mark[j] = k->mark[j - 1], k->mark[j - 1] = m; }
}
int kept_load(kept *k, const char *own, const char *before, const char *path) {
    char at[FILE_PATH], name[32];
    kept_head old;
    memset(k, 0, sizeof *k), kept_name(path, name), snprintf(at, sizeof at, "%s/%s", own, name);
    int known = read_file(at, &k->h, k, 0, 0), lost = known < 0, was;
    if (known && strcmp(k->h.path, path)) memset(k, 0, sizeof *k), known = 0; /* two paths with one name: once in 10^19 */
    snprintf(k->h.path, sizeof k->h.path, "%s", path);
    was = kept_before(before, path, &old), k->unread = lost || was < 0;
    if (was <= 0) return known;
    long long seen = k->h.seen ? k->h.seen : -1; /* v1.0 may have written 0 as a time */
    if (old.opened > seen && old.opened > k->h.opened) k->h.page = old.page, k->h.pages = old.pages, k->h.share = old.share, k->h.opened = old.opened; /* he read there last */
    if (!known) k->h.look = old.look, k->h.looked = old.looked;
    if (!known) snprintf(k->h.title, sizeof k->h.title, "%s", old.title), ribbons_before(k, before, path);
    if (old.opened > k->h.seen) k->h.seen = old.opened;
    before_path(before, path, ".notes", at);
    if (read_file(at, 0, k, seen, &k->h.seen) < 0) k->unread = 1;
    return 1;
}

static int through(const char *dir) { int fd = open(dir, O_RDONLY | O_CLOEXEC), bad = fd < 0 || (fsync(fd) && errno != EINVAL); if (fd >= 0) close(fd); return bad ? errno : 0; }
static int whole(FILE *f, const char *hidden, const char *at, const char *own) { /* ends the writing: 0, or errno and the old file is as it was */
    int bad = fflush(f) || ferror(f) || fsync(fileno(f)), why = errno;
    if (fclose(f) && !bad) bad = 1, why = errno;
    if (!bad && rename(hidden, at)) bad = 1, why = errno;
    if (bad) { unlink(hidden); return why ? why : EIO; }
    return through(own);
}
static FILE *begin(const char *own, const char *name, char hidden[FILE_PATH], char at[FILE_PATH]) {
    snprintf(at, FILE_PATH, "%s/%s", own, name), snprintf(hidden, FILE_PATH, "%s/.%s.new", own, name), mkdir(own, 0755);
    return fopen(hidden, "we");
}
int kept_save(const kept *k, const char *own) {
    char at[FILE_PATH], hidden[FILE_PATH], name[32];
    const kept_head *h = &k->h;
    const kept_cut *c = &h->cut;
    if (k->unread) return EIO;
    kept_name(h->path, name);
    FILE *f = begin(own, name, hidden, at);
    if (!f) return errno;
    fprintf(f, "path %s\ntitle %s\nauthor %s\nsize %lld\nprint %llx\nopened %lld\nseen %lld\npage %d\npages %d\nshare %.17g\n", h->path, h->title, h->author, h->size, (unsigned long long)h->print, h->opened, h->seen, h->page, h->pages, h->share);
    if (h->paced) fprintf(f, "pace %d %d\n", h->pace, h->paced);
    if (h->looked) look_write(f, &h->look);
    if (c->w > 0) fprintf(f, "cut %.9g %.9g %.9g %.9g %.9g %.9g %.9g %.9g %.9g %.9g\n", c->w, c->h, c->side[0].x0, c->side[0].y0, c->side[0].x1, c->side[0].y1, c->side[1].x0, c->side[1].y0, c->side[1].x1, c->side[1].y1);
    for (int i = 0; i < k->marks; i++) fprintf(f, "%c\t%.17g\t%lld\t%s\t%s\n", k->mark[i].kind, k->mark[i].at, k->mark[i].when, k->room + k->mark[i].text, k->room + k->mark[i].note);
    return whole(f, hidden, at, own);
}
int kept_moved(const char *own, const char *name, const char *path) { /* the new file first, then the old one goes: a power cut leaves both, never none */
    kept *k = calloc(1, sizeof *k);
    char at[FILE_PATH], now[32];
    snprintf(at, sizeof at, "%s/%s", own, name), kept_name(path, now);
    int good = k && read_file(at, &k->h, k, 0, 0) > 0;
    if (good) snprintf(k->h.path, sizeof k->h.path, "%s", path), good = !kept_save(k, own);
    if (good && strcmp(name, now)) unlink(at);
    free(k);
    return good;
}

void kept_kind_load(const char *own, const char *kind, kept_look *l) {
    char at[FILE_PATH];
    snprintf(at, sizeof at, "%s/last-%s", own, kind);
    FILE *f = fopen(at, "re");
    char line[200];
    memset(l, 0, sizeof *l);
    if (f && fgets(line, sizeof line, f) && (strncmp(line, "look ", 5) || !look_read(line + 5, l))) memset(l, 0, sizeof *l);
    l->columns = 0; /* that is a matter of the one file */
    if (f) fclose(f);
}
void kept_kind_save(const char *own, const char *kind, const kept_look *l) {
    char at[FILE_PATH], hidden[FILE_PATH], name[40];
    snprintf(name, sizeof name, "last-%s", kind);
    FILE *f = begin(own, name, hidden, at);
    if (f) look_write(f, l), whole(f, hidden, at, own);
}
