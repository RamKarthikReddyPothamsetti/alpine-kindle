#define _DARWIN_C_SOURCE
#define _GNU_SOURCE
#include "note.h"
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>
#include <unistd.h>

typedef struct { const char *p; size_t n; } piece;
enum { NEW_NAME = 1, OVER = 2 };     /* how a file gets its place: beside what is there, or over it */
#define HASH0 0xcbf29ce484222325u

static uint64_t hash(uint64_t h, const char *p, size_t n) { while (n--) h = (h ^ (unsigned char)*p++) * 0x100000001b3u; return h; }

/* ---- the system, with the watch in front -------------------------------------------------------------------------------- */

static int stop(note *n, const char *call, int *most) { /* 1: this call has failed */
    int r = n->watch ? n->watch(n->me, call) : 0;
    if (r < 0) errno = -r;
    if (most) *most = r;
    return r < 0;
}
static int sys_open(note *n, const char *path, int how) { return stop(n, how & O_CREAT ? "create" : "open", 0) ? -1 : open(path, how | O_CLOEXEC, 0644); }
static int sys_sync(note *n, const char *call, int fd) { return stop(n, call, 0) ? -1 : fsync(fd); }
static int sys_rename(note *n, const char *a, const char *b) { return stop(n, "rename", 0) ? -1 : rename(a, b); }
static int sys_unlink(note *n, const char *a) { return stop(n, "unlink", 0) ? -1 : unlink(a); }
static int write_all(note *n, int fd, const char *p, size_t k) {
    while (k) {
        int most;
        if (stop(n, "write", &most)) return -1;
        ssize_t w = write(fd, p, most && (size_t)most < k ? (size_t)most : k);
        if (w < 0 && errno == EINTR) continue;
        if (w <= 0) { if (!w) errno = ENOSPC; return -1; }
        p += w, k -= (size_t)w;
    }
    return 0;
}

/* ---- names ----------------------------------------------------------------------------------------------------------------- */

static int join(char *out, const char *dir, const char *file) { /* 0: too long */
    int n = snprintf(out, NOTE_PATH, "%s/%s", dir, file);
    return n > 0 && n < NOTE_PATH;
}
/* On FAT "Note.txt" and "note.txt" are one file: a name is free when no name is like it in capitals or small letters, whatever this folder is on. */
static int name_free(const char *dir, const char *file) {
    DIR *d = opendir(dir);
    int is = 1;
    if (!d) return errno == ENOENT;
    for (struct dirent *e; is && (e = readdir(d));) is = strcasecmp(e->d_name, file) != 0;
    closedir(d);
    return is;
}
/* NAME.txt, then NAME-2.txt, NAME-3.txt ... as today. 0: none found. */
static int free_name(const char *dir, const char *file, char out[NOTE_NAME], int from) {
    const char *dot = strrchr(file, '.');
    int stem = dot && dot > file ? (int)(dot - file) : (int)strlen(file), room = NOTE_NAME - 8 - (int)strlen(file + stem);
    if (stem > room) for (stem = room; stem > 0 && ((unsigned char)file[stem] & 0xC0) == 0x80;) stem--;
    for (int k = from; k < 1000; k++) {
        if (k < 2) snprintf(out, NOTE_NAME, "%s", file);
        else snprintf(out, NOTE_NAME, "%.*s-%d%s", stem, file, k, dot && dot > file ? dot : "");
        if (name_free(dir, out)) return 1;
    }
    errno = EEXIST;
    return 0;
}

/* ---- saving ------------------------------------------------------------------------------------------------------------------- */

/* The file as it is on the disk. 1: read, 0: there is none, -1: cannot tell. */
static int disk_is(note *n, const char *path, uint64_t *h) {
    char buf[8192];
    int fd = sys_open(n, path, O_RDONLY);
    *h = HASH0;
    if (fd < 0) return errno == ENOENT ? 0 : -1;
    ssize_t k;
    while ((k = read(fd, buf, sizeof buf)) > 0 || (k < 0 && errno == EINTR)) if (k > 0) *h = hash(*h, buf, (size_t)k);
    int e = errno;
    close(fd), errno = e;
    return k < 0 ? -1 : 1;
}
/* Writes the pieces into dir/file, which may be changed to a free name. known: OVER only takes the place of a file with this hash; 0: of any. 0 done, 1 done but perhaps not yet
 * safe on the disk, -1 nothing happened. */
static int put(note *n, const char *dir, char file[NOTE_NAME], const piece *p, int pieces, int how, const uint64_t *known, int *both) {
    char tmp[NOTE_PATH], to[NOTE_PATH], other[NOTE_NAME], hidden[32];
    int fd = -1, dfd;
    if (stop(n, "mkdir", 0) || (mkdir(dir, 0755) && errno != EEXIST)) return -1;
    /* A hidden file that is there already is left alone, never written over or deleted: after a power cut in the middle of a rename on FAT it and the note can be the same place on the
     * disk (Linux 3.0, fs/fat/namei_vfat.c, vffullrename), and to empty the one would destroy the other. */
    for (int k = 1; k < 1000 && fd < 0; k++) {
        snprintf(hidden, sizeof hidden, ".saving-%d.tmp", k);
        if (!join(tmp, dir, hidden)) { errno = ENAMETOOLONG; return -1; }
        fd = sys_open(n, tmp, O_WRONLY | O_CREAT | O_EXCL);
        if (fd < 0 && errno != EEXIST) return -1;
    }
    if (fd < 0) return -1;
    int ok = 1, e;
    for (int i = 0; ok && i < pieces; i++) ok = !write_all(n, fd, p[i].p, p[i].n);
    ok = ok && !sys_sync(n, "fsync", fd) && join(to, dir, file);
    if (ok && how == OVER && known) { /* as late as possible: what somebody else wrote meanwhile stays */
        uint64_t h;
        int is = disk_is(n, to, &h);
        if (is < 0) ok = 0;
        else if (is && h != *known) how = NEW_NAME, *both = 1;
    }
    if (ok && how == NEW_NAME) ok = free_name(dir, file, other, *both ? 2 : 1) && join(to, dir, other);
    if (!ok || sys_rename(n, tmp, to)) {
        e = errno, close(fd), unlink(tmp), errno = e; /* it is ours, from a moment ago */
        return -1;
    }
    if (how == NEW_NAME) memcpy(file, other, NOTE_NAME);
    /* FAT writes the note's new place on the disk with the file, not with the folder (same source): first the file once more, then the folder. */
    int bad = sys_sync(n, "fsync", fd);
    e = errno;
    if (close(fd)) bad = 1, e = errno;
    dfd = sys_open(n, dir, O_RDONLY);
    if (dfd < 0 || (sys_sync(n, "fsync folder", dfd) && errno != EINVAL)) bad = 1, e = errno; /* EINVAL: a disk that knows no such thing */
    if (dfd >= 0) close(dfd);
    if (bad) errno = e;
    return bad ? 1 : 0;
}

/* Where the first `most` letters of p end; stops at a line end. *line: it is one line of at most so many letters. */
static int first_line(const char *p, int n, int most, int *line) {
    int i = 0, k = 0;
    while (i < n && p[i] != '\n' && k <= most) { for (i++; i < n && ((unsigned char)p[i] & 0xC0) == 0x80;) i++; k++; }
    *line = k <= most;
    return i;
}
static uint64_t compose(const note *n, const text *t, piece p[4]) {
    const char *part[2];
    int k[2], line = 1;
    text_parts(t, part, k);
    size_t title = strlen(n->title);
    if (!title && t->len) { /* a short first line would be taken for the title: an empty one stands before it */
        char head[NOTE_TITLE * 4 + 5];
        int m = text_read(t, 0, t->len, head, sizeof head);
        first_line(head, m, NOTE_TITLE, &line);
        if (line && m < t->len && !memchr(head, '\n', (size_t)m)) line = 0;
    }
    p[0] = (piece){n->title, title};
    p[1] = t->len && line ? n->returns ? (piece){"\r\n", 2} : (piece){"\n", 1} : (piece){"", 0};
    p[2] = (piece){part[0], (size_t)k[0]}, p[3] = (piece){part[1], (size_t)k[1]};
    uint64_t h = HASH0;
    for (int i = 0; i < 4; i++) h = hash(h, p[i].p, p[i].n);
    return h;
}
static void saved(note *n, const text *t) { n->edits = t->edits, memcpy(n->title_saved, n->title, sizeof n->title); }
int note_save(note *n, const text *t) {
    piece p[4];
    n->why = 0;
    if (n->state != NOTE_OPEN || (!n->loose && n->edits == t->edits && !strcmp(n->title, n->title_saved))) return NOTE_SAME;
    uint64_t h = compose(n, t, p), old = n->there ? n->disk : HASH0; /* no file, and now one with something in it: somebody else's */
    int empty = !t->len && !n->title[0], both = 0;
    if (!n->loose && (n->there ? h == n->disk : empty)) { saved(n, t); return NOTE_SAME; }
    if (empty) { /* emptied: the empty file is his wish, but it does not push away what somebody else wrote */
        char path[NOTE_PATH];
        uint64_t is;
        if (join(path, n->dir, n->file) && disk_is(n, path, &is) == 1 && is != old) { saved(n, t); return NOTE_SAME; }
    }
    int r = put(n, n->dir, n->file, p, 4, OVER, &old, &both);
    if (r < 0) { n->why = errno; return NOTE_FAILED; }
    n->disk = h, n->there = 1, n->loose = r;
    if (r) { n->why = errno; return NOTE_FAILED; } /* it stands there, but the next save must write it again */
    saved(n, t);
    return both ? NOTE_BOTH : NOTE_SAVED;
}
int note_keep(note *n, const text *t, const char *dir) {
    piece p[4];
    char file[NOTE_NAME];
    int both = 0;
    memcpy(file, n->file, sizeof file);
    n->why = 0;
    if (n->state != NOTE_OPEN || (!t->len && !n->title[0])) return NOTE_SAME;
    compose(n, t, p);
    if (!put(n, dir, file, p, 4, NEW_NAME, 0, &both)) return NOTE_SAVED;
    n->why = errno;
    return NOTE_FAILED;
}

/* ---- opening --------------------------------------------------------------------------------------------------------------------- */

static void begin(note *n, const char *dir, const char *file) {
    note_watch *w = n->watch;
    void *me = n->me;
    memset(n, 0, sizeof *n);
    n->watch = w, n->me = me;
    snprintf(n->dir, sizeof n->dir, "%s", dir), snprintf(n->file, sizeof n->file, "%s", file);
}
void note_new(note *n, const char *dir, text *t, time_t now) {
    char base[64];
    struct tm tm;
    begin(n, dir, "");
    strftime(base, sizeof base, "note-%Y%m%d-%H%M%S.txt", localtime_r(&now, &tm));
    if (!free_name(dir, base, n->file, 1)) snprintf(n->file, sizeof n->file, "%s", base);
    text_set(t, "", 0);
    saved(n, t);
}
void note_title(note *n, const char *s, int k) {
    int line, end = first_line(s, k, NOTE_TITLE, &line), i = 0;
    if (!line) while (end > 0 && ((unsigned char)s[--end] & 0xC0) == 0x80) {} /* first_line looked one letter further */
    for (; i < end && i < NOTE_TITLE * 4; i++) n->title[i] = s[i] && s[i] != '\r' ? s[i] : ' ';
    n->title[i] = 0;
}
int note_load(note *n, const char *dir, const char *file, text *t) {
    char path[NOTE_PATH];
    int room, k = 0, fd;
    begin(n, dir, file);
    text_set(t, "", 0);
    saved(n, t);
    if (strlen(file) >= sizeof n->file || strlen(dir) >= sizeof n->dir || !join(path, dir, file)) errno = ENAMETOOLONG, fd = -1;
    else fd = sys_open(n, path, O_RDONLY | O_NONBLOCK);
    if (fd < 0) {
        if (errno == ENOENT) return NOTE_OPEN;
        n->why = errno, t->frozen = 1;
        return n->state = NOTE_LOCKED;
    }
    char *b = text_buffer(t, &room), more;
    ssize_t r;
    while (k < room && ((r = stop(n, "read", 0) ? -1 : read(fd, b + k, (size_t)(room - k))) > 0 || (r < 0 && errno == EINTR))) k += r > 0 ? (int)r : 0;
    if (k == room) { r = read(fd, &more, 1); if (r > 0) n->state = NOTE_LONG, r = 0; }
    if (r < 0) n->state = NOTE_LOCKED, n->why = errno, k = 0;
    close(fd);
    n->there = 1, n->disk = hash(HASH0, b, (size_t)k);
    int line, end = first_line(b, k, NOTE_TITLE, &line), from = 0;
    if (line && memchr(b, 0, (size_t)end)) line = 0; /* a 0 would end the title too early */
    if (line) {
        from = end < k ? end + 1 : k;
        if (end < k && end && b[end - 1] == '\r') n->returns = 1, end--;
        if (end <= NOTE_TITLE * 4) memcpy(n->title, b, (size_t)end), n->title[end] = 0;
        else from = 0;
    }
    if (k - from > t->most) for (n->state = NOTE_LONG, k = from + t->most; k > from && ((unsigned char)b[k] & 0xC0) == 0x80;) k--;
    text_filled(t, from, k - from);
    t->frozen = n->state != NOTE_OPEN;
    if (t->frozen) text_place(t, 0);
    saved(n, t);
    return n->state;
}
static int is_note(const char *name) {
    size_t n = strlen(name);
    return n > 4 && n < NOTE_NAME && name[0] != '.' && !strcasecmp(name + n - 4, ".txt"); /* macOS leaves "._name.txt" */
}
int note_bring_back(note *n, const char *from, const char *to) {
    DIR *d = opendir(from);
    int many = 0;
    if (!d) return 0;
    for (struct dirent *e; (e = readdir(d));) {
        char path[NOTE_PATH], there[NOTE_PATH], file[NOTE_NAME];
        struct stat st;
        uint64_t h, is;
        int fd, both = 0, ok = 0;
        if (!is_note(e->d_name) || !join(path, from, e->d_name) || !join(there, to, e->d_name) || (fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC)) < 0) continue;
        char *b = !fstat(fd, &st) && S_ISREG(st.st_mode) && st.st_size <= TEXT_MOST + 1024 ? malloc((size_t)st.st_size + 1) : 0; /* at the start of the app, once in a blue moon */
        if (b && read(fd, b, (size_t)st.st_size + 1) == st.st_size) {
            h = hash(HASH0, b, (size_t)st.st_size);
            snprintf(file, sizeof file, "%s", e->d_name);
            ok = disk_is(n, there, &is) == 1 && is == h; /* brought back before, and then the power went */
            if (!ok) ok = !put(n, to, file, &(piece){b, (size_t)st.st_size}, 1, NEW_NAME, 0, &both);
        }
        free(b), close(fd);
        if (ok && !sys_unlink(n, path)) many++;
    }
    closedir(d);
    return many;
}

/* ---- the list ------------------------------------------------------------------------------------------------------------------------ */

static int newer(const void *a, const void *b) {
    const note_item *x = a, *y = b;
    return x->time < y->time ? 1 : x->time > y->time ? -1 : -strcmp(x->file, y->file);
}
static void show(char *out, int room, const char *s, int n) { /* cut at a letter */
    int k;
    if (n > room) for (n = room; n > 0 && ((unsigned char)s[n] & 0xC0) == 0x80;) n--;
    while ((k = text_clean(out, room - 1, s, n, 0)) < 0) for (n--; n > 0 && ((unsigned char)s[n] & 0xC0) == 0x80;) n--;
    while (k && out[k - 1] == ' ') k--;
    out[k] = 0;
}
int note_list(const char *dir, note_item *out, int most) {
    DIR *d = opendir(dir);
    int many = 0, old = -1;
    if (!d) return errno == ENOENT ? 0 : -1;
    for (struct dirent *e; (e = readdir(d));) {
        char buf[1024];
        struct stat st;
        if (!is_note(e->d_name)) continue;
        int fd = openat(dirfd(d), e->d_name, O_RDONLY | O_NONBLOCK | O_CLOEXEC), at = many;
        if (fd < 0) continue;
        if (fstat(fd, &st) || !S_ISREG(st.st_mode)) { close(fd); continue; }
        if (many == most) { /* full: the oldest one makes room */
            for (int i = 0; old < 0 && i < many; i++) if (i == 0 || out[i].time < out[at].time) at = i;
            if (old >= 0) at = old;
            old = at;
            if (!most || st.st_mtime <= out[at].time) { close(fd); continue; }
            old = -1;
        } else many++;
        ssize_t r = read(fd, buf, sizeof buf);
        close(fd);
        int n = r > 0 ? (int)r : 0, line, i = n >= 3 && !memcmp(buf, "\xEF\xBB\xBF", 3) ? 3 : 0; /* what Windows writes before a text */
        int end = i + first_line(buf + i, n - i, NOTE_TITLE, &line);
        note_item *t = &out[at];
        t->time = st.st_mtime, t->title[0] = 0, snprintf(t->file, sizeof t->file, "%s", e->d_name);
        if (line) show(t->title, sizeof t->title, buf + i, end - i), i = end;
        t->lines[0] = 0;
        for (int k = 0, full = 0; k < NOTE_LINES; k++) {
            while (i < n && (unsigned char)buf[i] <= ' ') i++;
            if (i >= n || full > (int)sizeof t->lines - 8) break;
            for (end = i; end < n && buf[end] != '\n';) end++;
            if (k) t->lines[full++] = '\n';
            show(t->lines + full, (int)sizeof t->lines - full, buf + i, end - i), i = end, full += (int)strlen(t->lines + full);
        }
    }
    closedir(d);
    qsort(out, (size_t)many, sizeof *out, newer);
    return many;
}

/* ---- the clipboard -------------------------------------------------------------------------------------------------------------------- */

int clip_save(note *n, const text_clip *c, const char *dir, const char *file, char *work, int room) {
    char name[NOTE_NAME];
    int k = clip_write(c, work, room), both = 0;
    snprintf(name, sizeof name, "%s", file);
    return k <= room && !put(n, dir, name, &(piece){work, (size_t)k}, 1, OVER, 0, &both);
}
int clip_load(text_clip *c, const char *path, char *work, int room) {
    int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC), k = 0;
    ssize_t r = 0;
    if (fd < 0) return 0;
    while (k < room && ((r = read(fd, work + k, (size_t)(room - k))) > 0 || (r < 0 && errno == EINTR))) k += r > 0 ? (int)r : 0;
    close(fd);
    return r >= 0 && k < room && clip_read(c, work, k);
}
