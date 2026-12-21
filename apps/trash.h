/* trash.h: the Trash of Files (/mnt/us/.trash), shared with Books so that a book
 * removed in the library goes there with its index and Files can put it back.
 * Delete renames into /mnt/us/.trash with an atomic index; Empty trash is the only
 * code path that calls unlink()/rmdir(), strictly inside .trash. Symlinks are never
 * followed. Needs standard C/POSIX. */
#ifndef TRASH_H
#define TRASH_H

#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>

#ifndef FPATH_MAX
#define FPATH_MAX 4096
#endif
#ifndef FNAME_MAX
#define FNAME_MAX 255
#endif
#ifndef MAX_WALK_DEPTH
#define MAX_WALK_DEPTH 64
#endif
#ifndef DIR_US
#define DIR_US          "/mnt/us"
#endif
#ifndef DIR_TRASH
#define DIR_TRASH       "/mnt/us/.trash"
#endif
#ifndef TRASH_INDEX
#define TRASH_INDEX     "/mnt/us/.trash/.index"
#endif
#ifndef TRASH_INDEX_TMP
#define TRASH_INDEX_TMP "/mnt/us/.trash/.index.tmp"
#endif

static int path_is_eq_or_under(const char *path, const char *prefix) {
    size_t n = strlen(prefix);
    if (n == 1 && prefix[0] == '/') return path[0] == '/';
    return strncmp(path, prefix, n) == 0 && (path[n] == '\0' || path[n] == '/');
}

static int path_is_us_special(const char *path, const char *sub) {
    size_t ulen = strlen(DIR_US);
    if (strncmp(path, DIR_US, ulen) != 0 || path[ulen] != '/') return 0;
    const char *rest = path + ulen + 1;
    size_t slen = strlen(sub);
    return strncasecmp(rest, sub, slen) == 0 && (rest[slen] == '\0' || rest[slen] == '/');
}

static int is_under_mnt_us(const char *path) { return path_is_eq_or_under(path, DIR_US); }
static int is_in_trash(const char *path) { return path_is_eq_or_under(path, DIR_TRASH); }
static int is_strictly_inside_trash(const char *path) {
    size_t n = strlen(DIR_TRASH);
    if (strncmp(path, DIR_TRASH, n) != 0 || path[n] != '/' || path[n + 1] == '\0') return 0;
    const char *p = path + n + 1;
    while (*p) {
        const char *s = p;
        while (*p && *p != '/') p++;
        size_t len = (size_t)(p - s);
        if ((len == 1 && s[0] == '.') || (len == 2 && s[0] == '.' && s[1] == '.')) return 0;
        if (*p == '/') p++;
    }
    return 1;
}

static int is_protected_file_name(const char *name) {
    return strcasecmp(name, "wifi.conf") == 0 || strcasecmp(name, "authorized_keys") == 0;
}

static int is_reserved_name(const char *dir, const char *name) {
    if (is_protected_file_name(name)) return 1;
    return !strcmp(dir, DIR_US) && (!strcasecmp(name, "linux") || !strcasecmp(name, "system") || !strcasecmp(name, ".trash"));
}

static int goes_through_link(const char *dir) {
    char cur[FPATH_MAX];
    struct stat st;
    for (size_t i = strlen(DIR_US) + 1, n = strlen(dir); i <= n && n < sizeof cur; i++)
        if (i == n || dir[i] == '/') {
            memcpy(cur, dir, i), cur[i] = 0;
            if (lstat(cur, &st) == 0 && S_ISLNK(st.st_mode)) return 1;
        }
    return 0;
}

static int is_protected_dir_path(const char *path) {
    return path_is_us_special(path, "linux") || path_is_us_special(path, "system") ||
           path_is_us_special(path, ".trash");
}

static int is_dir_look_only(const char *dir) {
    if (!is_under_mnt_us(dir)) return 1;
    return path_is_us_special(dir, "linux") || path_is_us_special(dir, "system") || goes_through_link(dir);
}

static int is_valid_component(const char *name) {
    if (!name || !name[0]) return 0;
    if (!strcmp(name, ".") || !strcmp(name, "..")) return 0;
    size_t len = 0;
    for (const char *p = name; *p; p++, len++)
        if (*p == '/') return 0;
    return len <= FNAME_MAX;
}

static int join_path(char *out, size_t outsz, const char *dir, const char *name) {
    if (!is_valid_component(name)) return -1;
    int n;
    if (!strcmp(dir, "/")) n = snprintf(out, outsz, "/%s", name);
    else n = snprintf(out, outsz, "%s/%s", dir, name);
    return (n > 0 && (size_t)n < outsz) ? 0 : -1;
}

static const char *base_name(const char *path) {
    const char *s = strrchr(path, '/');
    return s ? s + 1 : path;
}

static int normalize_abs_path(const char *in, char *out, size_t outsz) {
    if (!in || in[0] != '/') return -1;
    size_t pos = 0;
    const char *p = in;
    while (*p) {
        while (*p == '/') p++;
        if (!*p) break;
        const char *s = p;
        while (*p && *p != '/') p++;
        size_t len = (size_t)(p - s);
        if (len == 1 && s[0] == '.') continue;
        if (len == 2 && s[0] == '.' && s[1] == '.') return -1;
        if (pos + 1 + len >= outsz) return -1;
        out[pos++] = '/';
        memcpy(out + pos, s, len);
        pos += len;
    }
    if (pos == 0) {
        if (outsz < 2) return -1;
        out[0] = '/';
        out[1] = 0;
    } else {
        out[pos] = 0;
    }
    return 0;
}

static int is_protected_tree(const char *path, int depth) {
    if (!path || !path[0]) return 1;
    if (!strcmp(path, "/") || !strcmp(path, DIR_US)) return 1;
    if (is_protected_dir_path(path)) return 1;
    if (is_protected_file_name(base_name(path))) return 1;
    struct stat st;
    if (lstat(path, &st) != 0) return 0;
    if (!S_ISDIR(st.st_mode)) return 0; /* symlinks are not directories: never follow */
    if (depth >= MAX_WALK_DEPTH) return 1;
    DIR *d = opendir(path);
    if (!d) return 1; /* cannot verify safety of unread subtree: refuse mutation */
    struct dirent *de;
    int prot = 0;
    while ((de = readdir(d)) != 0) {
        if (!strcmp(de->d_name, ".") || !strcmp(de->d_name, "..")) continue;
        char child[FPATH_MAX];
        if (join_path(child, sizeof child, path, de->d_name) != 0) { prot = 1; break; }
        if (is_protected_tree(child, depth + 1)) { prot = 1; break; }
    }
    closedir(d);
    return prot;
}

static int unique_dest(const char *dst_dir, const char *name, int is_dir,
                       char *out_name, size_t onsz, char *out_path, size_t opsz) {
    if (!is_valid_component(name)) return -1;
    if (join_path(out_path, opsz, dst_dir, name) != 0) return -1;
    struct stat st;
    if (lstat(out_path, &st) != 0) {
        if (errno != ENOENT) return -1;
        snprintf(out_name, onsz, "%s", name);
        return 0;
    }

    const char *ext = "";
    size_t stem_len = strlen(name);
    if (!is_dir) {
        const char *dot = strrchr(name, '.');
        if (dot && dot > name && dot[1] != '\0' && strlen(dot) <= 16) {
            /* Keep at least one non-dot byte before dot so "..foo" is not split into "." + ".foo". */
            int has_non_dot = 0;
            for (const char *p = name; p < dot; p++) if (*p != '.') { has_non_dot = 1; break; }
            if (has_non_dot) { stem_len = (size_t)(dot - name); ext = dot; }
        }
    }
    size_t ext_len = strlen(ext);

    for (unsigned n = 2; n < 100000; n++) {
        char suf[24];
        int sl = snprintf(suf, sizeof suf, " %u", n);
        if (sl <= 0) return -1;
        size_t max_stem = (FNAME_MAX > (size_t)sl + ext_len) ? (FNAME_MAX - (size_t)sl - ext_len) : 0;
        size_t take = stem_len < max_stem ? stem_len : max_stem;
        /* Back up to a UTF-8 codepoint boundary so trimming never splits a multibyte character. */
        while (take > 0 && take < stem_len && ((unsigned char)name[take] & 0xC0) == 0x80) take--;
        char cand[FNAME_MAX + 4];
        int cn = snprintf(cand, sizeof cand, "%.*s%s%s", (int)take, name, suf, ext);
        if (cn <= 0 || cn > FNAME_MAX || (size_t)cn >= onsz) return -1;
        if (!is_valid_component(cand)) continue;
        if (join_path(out_path, opsz, dst_dir, cand) != 0) return -1;
        if (lstat(out_path, &st) != 0) {
            if (errno != ENOENT) return -1;
            snprintf(out_name, onsz, "%s", cand);
            return 0;
        }
    }
    return -1;
}

/* ---- trash index (binary-safe %XX encoding, atomic temp+rename writes) ---------------------- */

typedef struct {
    char id[260];
    char orig_dir[FPATH_MAX];
    char orig_name[260];
    long long deleted_at;
    int is_dir;
    unsigned long long size;
    time_t mtime;
} trash_item;

static trash_item *titems;
static int ntitems, tcap;
static int trash_dirty;

static int hex_val(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

static void pct_encode(FILE *f, const char *s) {
    for (; *s; s++) {
        unsigned char c = (unsigned char)*s;
        if (c == '%' || c == '\t' || c == '\n' || c == '\r' || c < 0x20)
            fprintf(f, "%%%02X", (unsigned)c);
        else
            fputc(c, f);
    }
}

static int pct_decode(const char *in, size_t len, char *out, size_t outsz) {
    size_t j = 0;
    for (size_t i = 0; i < len; i++) {
        if (j + 1 >= outsz) return -1;
        if (in[i] == '%') {
            if (i + 2 >= len) return -1;
            int a = hex_val(in[i + 1]), b = hex_val(in[i + 2]);
            if (a < 0 || b < 0) return -1;
            unsigned char v = (unsigned char)((a << 4) | b);
            if (v == 0) return -1;
            out[j++] = (char)v;
            i += 2;
        } else {
            out[j++] = in[i];
        }
    }
    out[j] = 0;
    return 0;
}

static int is_trash_meta_name(const char *name) {
    return !strcmp(name, ".") || !strcmp(name, "..") ||
           !strcmp(name, ".index") || strncmp(name, ".index.tmp", 10) == 0;
}

static int trash_ensure_dir(void) {
    struct stat st;
    if (lstat(DIR_TRASH, &st) == 0) return S_ISDIR(st.st_mode) ? 0 : -1;
    if (mkdir(DIR_TRASH, 0755) != 0 && errno != EEXIST) return -1;
    return (lstat(DIR_TRASH, &st) == 0 && S_ISDIR(st.st_mode)) ? 0 : -1;
}

/* Makes renames in dir safe against a power cut. */
static void sync_dir(const char *dir) {
    int fd = open(dir, O_RDONLY | O_DIRECTORY);
    if (fd >= 0) fsync(fd), close(fd);
}

static int trash_unread; /* the list exists but could not be read: it must not be written over */

static int trash_save_index(void) {
    if (trash_unread || trash_ensure_dir() != 0) return -1;
    int fd = open(TRASH_INDEX_TMP, O_WRONLY | O_CREAT | O_TRUNC | O_NOFOLLOW, 0644);
    if (fd < 0) return -1;
    FILE *f = fdopen(fd, "w");
    if (!f) { close(fd); return -1; }
    for (int i = 0; i < ntitems; i++) {
        pct_encode(f, titems[i].id);
        fputc('\t', f);
        fprintf(f, "%lld\t", titems[i].deleted_at);
        pct_encode(f, titems[i].orig_dir);
        fputc('\t', f);
        pct_encode(f, titems[i].orig_name);
        fputc('\n', f);
    }
    int ferr = ferror(f) || fflush(f) != 0;
    if (!ferr) {
        while (fsync(fileno(f)) < 0) {
            if (errno == EINTR) continue;
            ferr = 1;
            break;
        }
    }
    if (fclose(f) != 0) ferr = 1;
    if (ferr) return -1;
    if (rename(TRASH_INDEX_TMP, TRASH_INDEX) != 0) return -1;
    sync_dir(DIR_TRASH);
    trash_dirty = 0;
    return 0;
}

static void on_exit_save(void) {
    if (trash_dirty) trash_save_index();
}

static void trash_push(const trash_item *it) {
    if (ntitems >= tcap) {
        int ncap = tcap ? tcap * 2 : 32;
        trash_item *p = realloc(titems, (size_t)ncap * sizeof *titems);
        if (!p) return;
        titems = p;
        tcap = ncap;
    }
    titems[ntitems++] = *it;
}

static int trash_has_id(const char *id) {
    for (int i = 0; i < ntitems; i++) if (!strcmp(titems[i].id, id)) return 1;
    return 0;
}

static int trash_cmp(const void *a, const void *b) {
    const trash_item *x = a, *y = b;
    if (x->deleted_at != y->deleted_at) return x->deleted_at < y->deleted_at ? 1 : -1;
    return strcasecmp(x->orig_name, y->orig_name);
}

static void trash_load(void) {
    ntitems = trash_unread = 0;
    struct stat tst;
    if (lstat(DIR_TRASH, &tst) != 0 || !S_ISDIR(tst.st_mode)) return;

    FILE *f = fopen(TRASH_INDEX, "r");
    if (!f && errno != ENOENT) trash_unread = 1;
    if (f) {
        char line[16384];
        while (fgets(line, sizeof line, f)) {
            size_t ll = strlen(line);
            while (ll > 0 && (line[ll - 1] == '\n' || line[ll - 1] == '\r')) line[--ll] = 0;
            char *t1 = strchr(line, '\t');
            char *t2 = t1 ? strchr(t1 + 1, '\t') : 0;
            char *t3 = t2 ? strchr(t2 + 1, '\t') : 0;
            if (!t3) continue;
            trash_item it;
            memset(&it, 0, sizeof it);
            if (pct_decode(line, (size_t)(t1 - line), it.id, sizeof it.id) != 0) continue;
            if (!is_valid_component(it.id) || is_trash_meta_name(it.id)) continue;
            it.deleted_at = strtoll(t1 + 1, 0, 10);
            if (pct_decode(t2 + 1, (size_t)(t3 - (t2 + 1)), it.orig_dir, sizeof it.orig_dir) != 0) continue;
            if (pct_decode(t3 + 1, ll - (size_t)(t3 + 1 - line), it.orig_name, sizeof it.orig_name) != 0) continue;
            char tp[FPATH_MAX];
            struct stat st;
            if (join_path(tp, sizeof tp, DIR_TRASH, it.id) != 0 || lstat(tp, &st) != 0) continue;
            if (trash_has_id(it.id)) continue;
            it.is_dir = S_ISDIR(st.st_mode);
            it.size = S_ISREG(st.st_mode) ? (unsigned long long)st.st_size : 0;
            it.mtime = st.st_mtime;
            trash_push(&it);
        }
        if (ferror(f)) trash_unread = 1;
        fclose(f);
    }

    /* Also pick up any orphaned items inside .trash that are missing from .index. */
    DIR *d = opendir(DIR_TRASH);
    if (d) {
        struct dirent *de;
        while ((de = readdir(d)) != 0) {
            if (is_trash_meta_name(de->d_name) || trash_has_id(de->d_name)) continue;
            char tp[FPATH_MAX];
            struct stat st;
            if (join_path(tp, sizeof tp, DIR_TRASH, de->d_name) != 0 || lstat(tp, &st) != 0) continue;
            trash_item it;
            memset(&it, 0, sizeof it);
            snprintf(it.id, sizeof it.id, "%s", de->d_name);
            snprintf(it.orig_dir, sizeof it.orig_dir, "%s", DIR_US);
            snprintf(it.orig_name, sizeof it.orig_name, "%s", de->d_name);
            it.deleted_at = (long long)st.st_mtime;
            it.is_dir = S_ISDIR(st.st_mode);
            it.size = S_ISREG(st.st_mode) ? (unsigned long long)st.st_size : 0;
            it.mtime = st.st_mtime;
            trash_push(&it);
        }
        closedir(d);
    }
    if (ntitems > 1) qsort(titems, (size_t)ntitems, sizeof *titems, trash_cmp);
}

static int trash_count(void) {
    struct stat tst;
    if (lstat(DIR_TRASH, &tst) != 0 || !S_ISDIR(tst.st_mode)) return 0;
    DIR *d = opendir(DIR_TRASH);
    if (!d) return 0;
    int n = 0;
    struct dirent *de;
    while ((de = readdir(d)) != 0)
        if (!is_trash_meta_name(de->d_name)) n++;
    closedir(d);
    return n;
}

static int trash_delete_item(const char *dir, const char *name, char *errbuf, size_t errsz) {
    if (is_dir_look_only(dir) || is_in_trash(dir)) {
        snprintf(errbuf, errsz, "This folder is read-only");
        return -1;
    }
    char src[FPATH_MAX];
    if (join_path(src, sizeof src, dir, name) != 0) {
        snprintf(errbuf, errsz, "Path is too long");
        return -1;
    }
    if (is_protected_tree(src, 0)) {
        snprintf(errbuf, errsz, "Protected item cannot be deleted");
        return -1;
    }
    struct stat st;
    if (lstat(src, &st) != 0) {
        snprintf(errbuf, errsz, "Item no longer exists");
        return -1;
    }
    if (trash_ensure_dir() != 0) {
        snprintf(errbuf, errsz, "Could not prepare Trash");
        return -1;
    }
    trash_load();

    long long ts = (long long)time(0);
    char id[64], dst[FPATH_MAX];
    int found = 0;
    for (unsigned seq = 1; seq < 100000; seq++) {
        snprintf(id, sizeof id, "t-%lld-%u", ts, seq);
        if (join_path(dst, sizeof dst, DIR_TRASH, id) != 0) break;
        struct stat dst_st;
        if (lstat(dst, &dst_st) != 0 && errno == ENOENT) { found = 1; break; }
    }
    if (!found) { snprintf(errbuf, errsz, "Could not allocate Trash name"); return -1; }

    /* The list first, then the file: a power cut in between leaves a line without an item, which trash_load drops.
     * The other way round, the item would lose its name and its folder. */
    trash_item it;
    memset(&it, 0, sizeof it);
    snprintf(it.id, sizeof it.id, "%s", id);
    snprintf(it.orig_dir, sizeof it.orig_dir, "%s", dir);
    snprintf(it.orig_name, sizeof it.orig_name, "%s", name);
    it.deleted_at = ts;
    it.is_dir = S_ISDIR(st.st_mode);
    it.size = S_ISREG(st.st_mode) ? (unsigned long long)st.st_size : 0;
    it.mtime = st.st_mtime;
    int before = ntitems;
    trash_push(&it);
    if (ntitems == before || trash_save_index() != 0) {
        ntitems = before;
        snprintf(errbuf, errsz, trash_unread ? "The Trash list cannot be read" : "Could not save Trash index");
        return -1;
    }
    if (rename(src, dst) != 0) {
        snprintf(errbuf, errsz, "Could not move to Trash (%s)", strerror(errno));
        ntitems = before;
        trash_save_index();
        return -1;
    }
    sync_dir(DIR_TRASH), sync_dir(dir);
    return 0;
}

/* Recreates missing parent directories strictly under /mnt/us without following symlinks. */
static int ensure_dir_under_us(const char *dir) {
    if (!is_under_mnt_us(dir) || is_dir_look_only(dir) || is_in_trash(dir)) return -1;
    struct stat st;
    if (lstat(dir, &st) == 0) return S_ISDIR(st.st_mode) ? 0 : -1;
    char cur[FPATH_MAX];
    snprintf(cur, sizeof cur, "%s", DIR_US);
    if (lstat(cur, &st) != 0 || !S_ISDIR(st.st_mode)) return -1;
    const char *p = dir + strlen(DIR_US);
    while (*p == '/') p++;
    while (*p) {
        const char *s = p;
        while (*p && *p != '/') p++;
        size_t len = (size_t)(p - s);
        if (len == 0 || len > FNAME_MAX) return -1;
        char comp[FNAME_MAX + 1];
        memcpy(comp, s, len);
        comp[len] = 0;
        if (!is_valid_component(comp)) return -1;
        char next[FPATH_MAX];
        if (join_path(next, sizeof next, cur, comp) != 0) return -1;
        if (is_protected_dir_path(next)) return -1;
        if (lstat(next, &st) == 0) {
            if (!S_ISDIR(st.st_mode)) return -1;
        } else if (errno == ENOENT) {
            if (mkdir(next, 0755) != 0) return -1;
        } else {
            return -1;
        }
        snprintf(cur, sizeof cur, "%s", next);
        while (*p == '/') p++;
    }
    return 0;
}

static int trash_put_back(int idx, char *errbuf, size_t errsz) {
    if (idx < 0 || idx >= ntitems) return -1;
    if (trash_unread) { snprintf(errbuf, errsz, "The Trash list cannot be read"); return -1; }
    trash_item it = titems[idx];
    char src[FPATH_MAX];
    if (join_path(src, sizeof src, DIR_TRASH, it.id) != 0 || !is_strictly_inside_trash(src)) {
        snprintf(errbuf, errsz, "Invalid Trash entry");
        return -1;
    }
    struct stat st;
    if (lstat(src, &st) != 0) {
        snprintf(errbuf, errsz, "Trash item is missing");
        return -1;
    }
    char target_dir[FPATH_MAX];
    if (normalize_abs_path(it.orig_dir, target_dir, sizeof target_dir) != 0 ||
        !is_under_mnt_us(target_dir) || is_dir_look_only(target_dir) || is_in_trash(target_dir)) {
        snprintf(target_dir, sizeof target_dir, "%s", DIR_US);
    }
    if (ensure_dir_under_us(target_dir) != 0) snprintf(target_dir, sizeof target_dir, "%s", DIR_US);

    const char *want_name = is_valid_component(it.orig_name) ? it.orig_name : it.id;
    if (is_reserved_name(target_dir, want_name)) {
        snprintf(errbuf, errsz, "Cannot restore onto a protected name");
        return -1;
    }

    char final_name[260], dst[FPATH_MAX];
    if (unique_dest(target_dir, want_name, S_ISDIR(st.st_mode), final_name, sizeof final_name, dst, sizeof dst) != 0) {
        snprintf(errbuf, errsz, "Could not pick destination name");
        return -1;
    }
    if (rename(src, dst) != 0) {
        snprintf(errbuf, errsz, "Could not put back (%s)", strerror(errno));
        return -1;
    }
    if (idx + 1 < ntitems) memmove(&titems[idx], &titems[idx + 1], (size_t)(ntitems - idx - 1) * sizeof *titems);
    ntitems--;
    trash_dirty = 1;
    trash_save_index();
    return 0;
}

/* The ONLY place in this program that calls unlink() or rmdir(): strictly inside /mnt/us/.trash,
 * never following symlinks, called only after the 5-second "Sure?" confirmation. */
static int rm_tree_in_trash(const char *path, int depth) {
    if (!is_strictly_inside_trash(path) || depth >= MAX_WALK_DEPTH) return -1;
    struct stat st;
    if (lstat(path, &st) != 0) return errno == ENOENT ? 0 : -1;
    if (S_ISDIR(st.st_mode)) {
        DIR *d = opendir(path);
        if (!d) return -1;
        struct dirent *de;
        int rc = 0;
        while ((de = readdir(d)) != 0) {
            if (!strcmp(de->d_name, ".") || !strcmp(de->d_name, "..")) continue;
            char child[FPATH_MAX];
            if (join_path(child, sizeof child, path, de->d_name) != 0) { rc = -1; continue; }
            if (rm_tree_in_trash(child, depth + 1) != 0) rc = -1;
        }
        closedir(d);
        if (rmdir(path) != 0) rc = -1;
        return rc;
    }
    return unlink(path) == 0 ? 0 : -1;
}

static int empty_trash(void) {
    struct stat tst;
    if (lstat(DIR_TRASH, &tst) != 0) return errno == ENOENT ? 0 : -1;
    if (!S_ISDIR(tst.st_mode)) return -1;
    DIR *d = opendir(DIR_TRASH);
    if (!d) return -1;
    struct dirent *de;
    int rc = 0;
    while ((de = readdir(d)) != 0) {
        if (is_trash_meta_name(de->d_name)) continue; /* the list goes last: until then the items left keep their names */
        char child[FPATH_MAX];
        if (join_path(child, sizeof child, DIR_TRASH, de->d_name) != 0) { rc = -1; continue; }
        if (rm_tree_in_trash(child, 0) != 0) rc = -1;
    }
    closedir(d);
    trash_dirty = 0;
    if (rc == 0) rc = rm_tree_in_trash(TRASH_INDEX, 0) | rm_tree_in_trash(TRASH_INDEX_TMP, 0);
    trash_load();
    return rc;
}


#endif
