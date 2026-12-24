/* fsys.c: see fsys.h */
#define _DARWIN_C_SOURCE
#include "fsys.h"
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

enum { LINE = 8192, DEEP = 32, COUNT_MOST = 99999 };

/* ---- names ---- */

static int ends(const char *name, const char *end) { size_t n = strlen(name), e = strlen(end); return n > e && !strcasecmp(name + n - e, end); }
static int one_of(const char *name, const char *const *list) { for (; *list; list++) if (ends(name, *list)) return 1; return 0; }
int fs_kind(const char *name) {
    static const char *const text[] = {".txt", ".md", ".markdown", ".log", ".json", ".csv", ".tsv", ".xml", ".css", ".js", ".c", ".h", ".cpp", ".py", ".sh", ".conf", ".cfg", ".ini", ".yml", ".yaml", ".toml", ".rst", ".tex", ".patch", ".diff", ".list", ".url", ".nfo", 0};
    static const char *const book[] = {".pdf", ".epub", ".mobi", ".azw", ".azw3", ".fb2", ".cbz", ".xps", ".html", ".htm", ".xhtml", ".mhtml", 0};
    static const char *const picture[] = {".png", ".bmp", 0};
    static const char *const film[] = {".mp4", ".mkv", ".webm", ".avi", ".mov", ".m4v", ".3gp", 0};
    return one_of(name, text) ? KIND_TEXT : one_of(name, book) ? KIND_BOOK : one_of(name, picture) ? KIND_PICTURE : one_of(name, film) ? KIND_FILM : KIND_OTHER;
}
int fs_secret(const char *name) { return !strcasecmp(name, "wifi.conf") || !strcasecmp(name, "authorized_keys"); }
static int system_name(const char *name) { return !strcasecmp(name, "system") || !strcasecmp(name, "linux") || !strcasecmp(name, ".active-content-sandbox") || !strcasecmp(name, ".trash"); }
int fs_valid_name(const char *name) {
    size_t n = strlen(name);
    if (!n || n > 255 || name[0] == '.' || fs_secret(name) || system_name(name) || name[n - 1] == ' ') return 0;
    for (const unsigned char *c = (const unsigned char *)name; *c; c++) if (*c < ' ' || *c == 0x7F || strchr("/\\:*?\"<>|", *c)) return 0;
    return 1;
}

/* ---- paths ---- */

static int under(const char *path, const char *top) { size_t n = strlen(top); return !strncmp(path, top, n) && (!path[n] || path[n] == '/'); }
static void join(char *out, size_t room, const char *dir, const char *name) { snprintf(out, room, "%s/%s", dir, name); }
void fs_open(fsys *f, const char *root, const char *trash) {
    snprintf(f->root, sizeof f->root, "%s", root), snprintf(f->trash, sizeof f->trash, "%s", trash);
    for (size_t n = strlen(f->root); n > 1 && f->root[n - 1] == '/'; ) f->root[--n] = 0;
}
int fs_inside(const fsys *f, const char *path) {
    char at[FS_PATH];
    struct stat st;
    size_t n = strlen(f->root);
    if (!under(path, f->root) || strlen(path) >= sizeof at) return 0;
    for (const char *c = path + n; *c;) { /* every part below the root */
        const char *e = strchr(c + 1, '/');
        size_t len = e ? (size_t)(e - c) : strlen(c);
        if ((len == 2 && c[1] == '.') || (len == 3 && c[1] == '.' && c[2] == '.') || len == 1) return 0; /* ".", ".." or an empty part */
        memcpy(at, path, (size_t)(c + len - path)), at[c + len - path] = 0;
        if (lstat(at, &st) || S_ISLNK(st.st_mode)) return 0;
        c += len;
    }
    return 1;
}
static int locked_dir(const fsys *f, const char *dir) {
    size_t n = strlen(f->root);
    if (under(dir, f->trash)) return 1;
    if (!under(dir, f->root) || !dir[n]) return 0;
    char top[FS_NAME];
    const char *e = strchr(dir + n + 1, '/');
    snprintf(top, sizeof top, "%.*s", (int)(e ? e - (dir + n + 1) : (int)strlen(dir + n + 1)), dir + n + 1);
    return system_name(top);
}
int fs_locked(const fsys *f, const char *dir, const char *name) {
    char at[FS_PATH];
    join(at, sizeof at, dir, name);
    return fs_secret(name) || locked_dir(f, dir) || !strcmp(at, f->trash) || (!strcmp(dir, f->root) && system_name(name));
}
static int tree_locked(const fsys *f, const char *path, int depth) { /* anything in it that is the system's; what cannot be read counts as locked */
    struct stat st;
    if (lstat(path, &st)) return 1;
    if (!S_ISDIR(st.st_mode)) return 0;
    DIR *d = depth < DEEP ? opendir(path) : 0;
    if (!d) return 1;
    int locked = 0;
    for (struct dirent *e; !locked && (e = readdir(d));) {
        char at[FS_PATH];
        if (!strcmp(e->d_name, ".") || !strcmp(e->d_name, "..")) continue;
        join(at, sizeof at, path, e->d_name);
        locked = fs_secret(e->d_name) || !strcmp(at, f->trash) || tree_locked(f, at, depth + 1);
    }
    closedir(d);
    return locked;
}
/* A thing he may change: it is not the system's, nothing in it is, and the way to it has no link. 0: FS_OK, else why not. */
static int changeable(const fsys *f, const char *dir, const char *name, struct stat *st) {
    char at[FS_PATH];
    join(at, sizeof at, dir, name);
    if (!fs_inside(f, dir)) return FS_ELSEWHERE;
    if (lstat(at, st)) return FS_MISSING;
    return fs_locked(f, dir, name) || tree_locked(f, at, 0) ? FS_LOCKED : FS_OK;
}
int fs_stays(const fsys *f, const char *dir, const char *name) { struct stat st; return changeable(f, dir, name, &st) != FS_OK; }
static void sync_dir(const char *dir) { int fd = open(dir, O_RDONLY | O_CLOEXEC); if (fd >= 0) fsync(fd), close(fd); }

/* ---- a folder ---- */

static int by_name(const void *a, const void *b) {
    const fs_item *x = a, *y = b;
    if ((x->kind == KIND_FOLDER) != (y->kind == KIND_FOLDER)) return x->kind == KIND_FOLDER ? -1 : 1;
    int c = strcasecmp(x->name, y->name);
    return c ? c : strcmp(x->name, y->name);
}
static int hidden(const char *name) { return name[0] == '.'; }
int fs_list(const fsys *f, const char *dir, fs_item *out, int most, int *total) {
    DIR *d = fs_inside(f, dir) ? opendir(dir) : 0;
    if (!d) return -1;
    int n = 0, all = 0, lock = locked_dir(f, dir);
    for (struct dirent *e; (e = readdir(d));) {
        const char *name = e->d_name;
        if (!strcmp(name, ".") || !strcmp(name, "..") || hidden(name) || strlen(name) >= FS_NAME) continue;
        int kind = e->d_type == DT_DIR ? KIND_FOLDER : e->d_type == DT_LNK ? KIND_LINK : e->d_type == DT_REG ? fs_kind(name) : KIND_OTHER;
        if (e->d_type == DT_UNKNOWN) { /* some drives do not say */
            struct stat st;
            char at[FS_PATH];
            join(at, sizeof at, dir, name);
            if (lstat(at, &st)) continue;
            kind = S_ISDIR(st.st_mode) ? KIND_FOLDER : S_ISLNK(st.st_mode) ? KIND_LINK : S_ISREG(st.st_mode) ? fs_kind(name) : KIND_OTHER;
        }
        if (kind == KIND_FOLDER && ends(name, ".sdr")) continue; /* what the old reader keeps beside a book */
        if (all++ >= most) continue;
        out[n] = (fs_item){.kind = kind, .locked = lock || fs_locked(f, dir, name), .count = -1};
        memcpy(out[n++].name, name, strlen(name) + 1);
    }
    closedir(d);
    qsort(out, (size_t)n, sizeof *out, by_name);
    if (total) *total = all;
    return n;
}
void fs_info(const fsys *f, const char *dir, fs_item *it) {
    char at[FS_PATH];
    struct stat st;
    (void)f;
    join(at, sizeof at, dir, it->name);
    it->known = 1, it->size = it->time = 0, it->count = -1;
    if (lstat(at, &st)) return;
    it->time = st.st_mtime;
    if (S_ISREG(st.st_mode)) it->size = st.st_size;
    if (it->kind != KIND_FOLDER) return;
    DIR *d = opendir(at);
    if (!d) return;
    it->count = 0;
    for (struct dirent *e; it->count < COUNT_MOST && (e = readdir(d));) it->count += strcmp(e->d_name, ".") && strcmp(e->d_name, "..") && !hidden(e->d_name) && !(e->d_type == DT_DIR && ends(e->d_name, ".sdr"));
    closedir(d);
}
long long fs_stamp(const char *dir) { /* its time and its size say little on a drive with two seconds: a file that comes in the same two seconds changes neither. So the number of things counts, too */
    struct stat st;
    DIR *d = stat(dir, &st) ? 0 : opendir(dir);
    uint64_t count = 0;
    if (!d) return -1;
    while (readdir(d)) count++;
    closedir(d);
    return (long long)(((((uint64_t)st.st_mtime * 1000003) ^ (uint64_t)st.st_size) * 1000003 ^ count) >> 1);
}

/* ---- a free name ---- */

static int taken(const char *dir, const char *name, const char *own, const struct stat *self) {
    char at[FS_PATH];
    struct stat st;
    join(at, sizeof at, dir, name);
    if (!lstat(at, &st) && !(self && st.st_ino == self->st_ino && st.st_dev == self->st_dev)) return 1; /* the drive's own idea of "the same name" */
    DIR *d = opendir(dir);
    int is = 0;
    for (struct dirent *e; d && !is && (e = readdir(d));) is = !strcasecmp(e->d_name, name) && !(own && !strcmp(e->d_name, own)); /* and ours, for a drive that tells upper from lower case */
    if (d) closedir(d);
    return is;
}
/* The name as wanted, or with " 2", " 3" ... before the ending. 0: none was free. */
static int free_name(const char *dir, const char *wanted, int folder, const char *own, const struct stat *self, char out[FS_NAME]) {
    if (!taken(dir, wanted, own, self)) return snprintf(out, FS_NAME, "%s", wanted), 1;
    const char *dot = folder ? 0 : strrchr(wanted, '.');
    size_t stem = dot && dot > wanted && strlen(dot) <= 16 ? (size_t)(dot - wanted) : strlen(wanted);
    const char *end = wanted + stem;
    for (int k = 2; k < 100000; k++) {
        char tail[32];
        int t = snprintf(tail, sizeof tail, " %d", k), room = FS_NAME - 1 - t - (int)strlen(end), keep = (int)stem < room ? (int)stem : room;
        while (keep > 0 && ((unsigned char)wanted[keep] & 0xC0) == 0x80) keep--; /* not in the middle of a letter */
        snprintf(out, FS_NAME, "%.*s%s%s", keep, wanted, tail, end);
        if (keep > 0 && !taken(dir, out, own, self)) return 1;
    }
    return 0;
}

int fs_rename(const fsys *f, const char *dir, const char *from, const char *to, char out[FS_NAME]) {
    char a[FS_PATH], b[FS_PATH];
    struct stat st;
    if (!fs_valid_name(to)) return FS_BAD_NAME;
    int why = changeable(f, dir, from, &st);
    if (why) return why;
    snprintf(out, FS_NAME, "%s", from);
    if (!strcmp(from, to)) return FS_OK;
    if (!free_name(dir, to, S_ISDIR(st.st_mode), from, &st, out)) return FS_FAILED;
    join(a, sizeof a, dir, from), join(b, sizeof b, dir, out);
    if (rename(a, b)) return FS_FAILED;
    sync_dir(dir);
    return FS_OK;
}
int fs_move(const fsys *f, const char *from_dir, const char *name, const char *to_dir, char out[FS_NAME]) {
    char a[FS_PATH], b[FS_PATH];
    struct stat st;
    int why = changeable(f, from_dir, name, &st);
    if (why) return why;
    if (!fs_inside(f, to_dir)) return FS_ELSEWHERE;
    if (locked_dir(f, to_dir)) return FS_LOCKED;
    join(a, sizeof a, from_dir, name);
    snprintf(out, FS_NAME, "%s", name);
    if (!strcmp(from_dir, to_dir)) return FS_OK;
    if (under(to_dir, a)) return FS_ELSEWHERE; /* a folder into itself */
    if (!free_name(to_dir, name, S_ISDIR(st.st_mode), 0, 0, out)) return FS_FAILED;
    join(b, sizeof b, to_dir, out);
    if (rename(a, b)) return FS_FAILED;
    sync_dir(to_dir), sync_dir(from_dir);
    return FS_OK;
}

/* ---- the trash: the thing is renamed into it, and a line in .index says where it came from: "id <tab> when <tab> folder <tab> name", with %XX for
 * signs that would break a line. The same list is kept by Notes. A line without a thing is left out, a thing without a line is found all the same. ---- */

static const char *const META[] = {".", "..", ".index", ".index.tmp"};
static int meta(const char *name) { for (size_t i = 0; i < sizeof META / sizeof *META; i++) if (!strcmp(name, META[i])) return 1; return 0; }
static void word(FILE *o, const char *s) { for (; *s; s++) if (*s == '%' || (unsigned char)*s < ' ' || *s == 0x7F) fprintf(o, "%%%02X", (unsigned char)*s); else fputc(*s, o); }
static int unhex(char c) { return c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1; }
static int decode(const char *s, size_t n, char *out, size_t room) { /* 0: not a good word */
    size_t k = 0;
    for (size_t i = 0; i < n; i++) {
        int hi, lo;
        if (k + 1 >= room) return 0;
        if (s[i] != '%') { out[k++] = s[i]; continue; }
        if (i + 2 >= n || (hi = unhex(s[i + 1])) < 0 || (lo = unhex(s[i + 2])) < 0 || !(hi << 4 | lo)) return 0;
        out[k++] = (char)(hi << 4 | lo), i += 2;
    }
    out[k] = 0;
    return 1;
}
typedef struct { char id[FS_ID], dir[FS_PATH], name[FS_NAME]; long long when; } entry;
static int parse(char *line, entry *e) {
    char *t1 = strchr(line, '\t'), *t2 = t1 ? strchr(t1 + 1, '\t') : 0, *t3 = t2 ? strchr(t2 + 1, '\t') : 0;
    size_t n = strlen(line);
    while (n && (line[n - 1] == '\n' || line[n - 1] == '\r')) line[--n] = 0;
    if (!t3) return 0;
    e->when = atoll(t1 + 1);
    return decode(line, (size_t)(t1 - line), e->id, sizeof e->id) && decode(t2 + 1, (size_t)(t3 - t2 - 1), e->dir, sizeof e->dir) && decode(t3 + 1, strlen(t3 + 1), e->name, sizeof e->name) && e->id[0] && !strchr(e->id, '/') && !meta(e->id);
}
static void path_of(const fsys *f, const char *name, char out[FS_PATH]) { join(out, FS_PATH, f->trash, name); }
static int open_trash(const fsys *f) { struct stat st; return (!mkdir(f->trash, 0755) || errno == EEXIST) && !lstat(f->trash, &st) && S_ISDIR(st.st_mode); }

/* The list as it was, except the lines of `drop`, and then these lines more. 0: the old list is still there, untouched. */
static int index_edit(const fsys *f, const char *const *drop, int nd, const char *dir, const char *const *name, char (*id)[FS_ID], int na, long long when) {
    char at[FS_PATH], tmp[FS_PATH], line[LINE];
    path_of(f, ".index", at), path_of(f, ".index.tmp", tmp);
    FILE *old = fopen(at, "r"), *o;
    if (!old && errno != ENOENT) return 0;
    int fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_NOFOLLOW | O_CLOEXEC, 0644), last = '\n', dropping = 0, bad = 0, middle = 0;
    if (fd < 0 || !(o = fdopen(fd, "w"))) { if (fd >= 0) close(fd); if (old) fclose(old); return 0; }
    while (old && fgets(line, sizeof line, old)) {
        size_t n = strlen(line);
        if (!middle) { /* the id of this line decides about all of it */
            entry e;
            char copy[LINE];
            memcpy(copy, line, n + 1), dropping = 0;
            if (parse(copy, &e)) for (int i = 0; i < nd && !dropping; i++) dropping = !strcmp(e.id, drop[i]);
        }
        middle = n && line[n - 1] != '\n';
        if (!dropping) fputs(line, o), last = line[n - 1];
    }
    bad = old && ferror(old);
    if (old) fclose(old);
    if (last != '\n') fputc('\n', o);
    for (int i = 0; i < na; i++) if (id[i][0]) word(o, id[i]), fprintf(o, "\t%lld\t", when), word(o, dir), fputc('\t', o), word(o, name[i]), fputc('\n', o);
    bad |= fflush(o) || ferror(o) || fsync(fd);
    bad |= fclose(o) != 0;
    if (bad || rename(tmp, at)) { unlink(tmp); return 0; }
    sync_dir(f->trash);
    return 1;
}
int fs_trash_put(const fsys *f, const char *dir, const char *const *names, int n, char (*ids)[FS_ID]) {
    char from[FS_PATH], to[FS_PATH], own[FS_NAME];
    struct stat st;
    long long when = time(0);
    int moved = 0, next = 1;
    for (int i = 0; i < n; i++) ids[i][0] = 0;
    if (!fs_inside(f, dir) || locked_dir(f, dir) || !open_trash(f)) return 0;
    for (int i = 0; i < n; i++) {
        if (changeable(f, dir, names[i], &st)) continue;
        do snprintf(ids[i], FS_ID, "t-%lld-%d", when, next++), path_of(f, ids[i], to); while (!lstat(to, &st));
    }
    /* The line first, then the thing: a power cut in between leaves a line without a thing. If the list cannot grow (a full drive) the thing goes there
     * all the same, under its own name, and is found as a thing without a line: of all times he needs the room when it is full. */
    int listed = index_edit(f, 0, 0, dir, names, ids, n, when);
    for (int i = 0; i < n; i++) {
        if (!ids[i][0]) continue;
        join(from, sizeof from, dir, names[i]);
        if (listed) path_of(f, ids[i], to);
        else if (strlen(names[i]) < FS_ID && free_name(f->trash, names[i], 0, 0, 0, own) && strlen(own) < FS_ID) path_of(f, own, to), snprintf(ids[i], FS_ID, "%s", own); /* a longer name could not be found again */
        else { ids[i][0] = 0; continue; }
        if (rename(from, to)) ids[i][0] = 0; else moved++;
    }
    sync_dir(f->trash), sync_dir(dir);
    return moved;
}

static int newest_first(const void *a, const void *b) {
    const fs_trashed *x = a, *y = b;
    return x->when != y->when ? (x->when < y->when ? 1 : -1) : strcasecmp(x->name, y->name);
}
static int by_id(const void *a, const void *b) { return strcmp(((const fs_trashed *)a)->id, ((const fs_trashed *)b)->id); }
static const char *base(const char *dir) { const char *s = strrchr(dir, '/'); return s ? s + 1 : dir; }
int fs_trash_list(const fsys *f, fs_trashed *out, int most) {
    char at[FS_PATH], line[LINE];
    struct stat st;
    int n = 0;
    FILE *in = fopen((path_of(f, ".index", at), at), "r");
    if (!in && errno != ENOENT) return -1;
    while (in && n < most && fgets(line, sizeof line, in)) {
        entry e;
        if (strlen(line) == sizeof line - 1 && line[sizeof line - 2] != '\n') { for (int c; (c = getc(in)) != EOF && c != '\n';) {} continue; } /* nobody wrote this */
        if (!parse(line, &e)) continue;
        out[n] = (fs_trashed){.when = e.when};
        snprintf(out[n].id, FS_ID, "%s", e.id), snprintf(out[n].name, FS_NAME, "%s", e.name);
        if (strcmp(e.dir, f->root)) snprintf(out[n].from, FS_NAME, "%s", base(e.dir));
        n++;
    }
    if (in) fclose(in);
    qsort(out, (size_t)n, sizeof *out, by_id);
    int kept = 0;
    for (int i = 0; i < n; i++) { /* the same id twice, or a line without a thing */
        if (kept && !strcmp(out[kept - 1].id, out[i].id)) continue;
        path_of(f, out[i].id, at);
        if (lstat(at, &st)) continue;
        out[i].kind = S_ISDIR(st.st_mode) ? KIND_FOLDER : S_ISLNK(st.st_mode) ? KIND_LINK : fs_kind(out[i].name);
        out[kept++] = out[i];
    }
    n = kept;
    DIR *d = opendir(f->trash);
    if (!d) return -1;
    for (struct dirent *e; n < most && (e = readdir(d));) { /* things without a line */
        if (meta(e->d_name) || strlen(e->d_name) >= FS_ID) continue;
        fs_trashed key;
        snprintf(key.id, FS_ID, "%s", e->d_name);
        if (bsearch(&key, out, (size_t)kept, sizeof *out, by_id)) continue;
        path_of(f, e->d_name, at);
        if (lstat(at, &st)) continue;
        out[n] = (fs_trashed){.when = st.st_mtime, .kind = S_ISDIR(st.st_mode) ? KIND_FOLDER : S_ISLNK(st.st_mode) ? KIND_LINK : fs_kind(e->d_name)};
        snprintf(out[n].id, FS_ID, "%s", e->d_name), snprintf(out[n].name, FS_NAME, "%s", e->d_name);
        n++;
    }
    closedir(d);
    qsort(out, (size_t)n, sizeof *out, newest_first);
    return n;
}
int fs_trash_count(const fsys *f) {
    DIR *d = opendir(f->trash);
    int n = 0;
    for (struct dirent *e; d && (e = readdir(d));) n += !meta(e->d_name);
    if (d) closedir(d);
    return n;
}

static int put_one(const fsys *f, const char *id, const char *dir, const char *name, int *elsewhere) {
    char from[FS_PATH], to[FS_PATH], out[FS_NAME], where[FS_PATH];
    struct stat st;
    path_of(f, id, from);
    if (lstat(from, &st)) return 0;
    int home = fs_inside(f, dir) && !locked_dir(f, dir) && !stat(dir, &st) && S_ISDIR(st.st_mode);
    snprintf(where, sizeof where, "%s", home ? dir : f->root), *elsewhere += !home;
    lstat(from, &st);
    if (!free_name(where, name, S_ISDIR(st.st_mode), 0, 0, out)) return 0;
    join(to, sizeof to, where, out);
    if (rename(from, to)) return 0;
    sync_dir(where);
    return 1;
}
static int by_text(const void *a, const void *b) { return strcmp(*(const char *const *)a, *(const char *const *)b); }
int fs_trash_back(const fsys *f, const char *const *ids, int n, int *elsewhere) {
    char at[FS_PATH], line[LINE];
    const char *sorted[FS_MOST];
    char got[FS_MOST] = {0};
    int back = 0, none = 0;
    if (n > FS_MOST) n = FS_MOST;
    if (!elsewhere) elsewhere = &none;
    *elsewhere = 0;
    memcpy(sorted, ids, sizeof *sorted * (size_t)n), qsort(sorted, (size_t)n, sizeof *sorted, by_text);
    FILE *in = fopen((path_of(f, ".index", at), at), "r");
    while (in && fgets(line, sizeof line, in)) {
        entry e;
        const char **at_id;
        if (!parse(line, &e) || !(at_id = bsearch(&(const char *){e.id}, sorted, (size_t)n, sizeof *sorted, by_text)) || got[at_id - sorted]) continue;
        if (put_one(f, e.id, e.dir, e.name, elsewhere)) got[at_id - sorted] = 1, back++;
    }
    if (in) fclose(in);
    for (int i = 0; i < n; i++) if (!got[i] && put_one(f, sorted[i], f->root, sorted[i], elsewhere)) got[i] = 1, back++; /* no line: it was without one */
    const char *drop[FS_MOST];
    int nd = 0;
    for (int i = 0; i < n; i++) if (got[i]) drop[nd++] = sorted[i];
    if (nd) index_edit(f, drop, nd, "", 0, 0, 0, 0); /* if this fails the lines stay, without things: harmless */
    return back;
}

/* The only place where anything is deleted. It never follows a link, and never leaves the trash. */
static int remove_all(const char *path, int depth) {
    struct stat st;
    if (lstat(path, &st)) return errno == ENOENT ? 0 : -1;
    if (!S_ISDIR(st.st_mode)) return unlink(path);
    DIR *d = depth < DEEP ? opendir(path) : 0;
    if (!d) return -1;
    int bad = 0;
    for (struct dirent *e; (e = readdir(d));) {
        char at[FS_PATH];
        if (!strcmp(e->d_name, ".") || !strcmp(e->d_name, "..")) continue;
        join(at, sizeof at, path, e->d_name);
        bad |= remove_all(at, depth + 1);
    }
    closedir(d);
    return bad || rmdir(path) ? -1 : 0;
}
int fs_trash_empty(const fsys *f) {
    struct stat st;
    char at[FS_PATH];
    if (lstat(f->trash, &st) || !S_ISDIR(st.st_mode)) return lstat(f->trash, &st) && errno == ENOENT ? 0 : -1;
    DIR *d = opendir(f->trash);
    int bad = !d;
    for (struct dirent *e; d && (e = readdir(d));) if (!meta(e->d_name)) path_of(f, e->d_name, at), bad |= remove_all(at, 0);
    if (d) closedir(d);
    if (bad) return -1; /* the list stays, so that what is left can be found */
    for (size_t i = 2; i < sizeof META / sizeof *META; i++) unlink((path_of(f, META[i], at), at));
    return 0;
}
