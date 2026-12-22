/* files.c: what happens to notes beside saving them. The trash is the one of Files and Books in v1.0 (/mnt/us/.trash, apps/trash.h), so Files can put a note back.
 * Its list has a line for each thing: "id <tab> when <tab> folder <tab> name", with %XX for signs that would break a line. */
#define _DARWIN_C_SOURCE
#include "notes.h"
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

enum { SLOTS = 50 };
static int through(const char *dir) { int fd = open(dir, O_RDONLY | O_CLOEXEC), bad = fd < 0 || (fsync(fd) && errno != EINVAL); if (fd >= 0) close(fd); return !bad; }
static void word(FILE *f, const char *s) { for (; *s; s++) if (*s == '%' || (unsigned char)*s < ' ') fprintf(f, "%%%02X", (unsigned char)*s); else fputc(*s, f); }

/* The new list: the old one and n lines more. 0: the old one is still there, untouched. */
static int listed(const char *trash, const char *dir, const char *const *file, int n, long long when, const int *id) {
    char at[NOTE_PATH], hidden[NOTE_PATH];
    snprintf(at, sizeof at, "%s/.index", trash), snprintf(hidden, sizeof hidden, "%s/.index.tmp", trash);
    FILE *old = fopen(at, "r"), *f;
    if (!old && errno != ENOENT) return 0;
    int fd = open(hidden, O_WRONLY | O_CREAT | O_TRUNC | O_NOFOLLOW | O_CLOEXEC, 0644), c, last = '\n';
    if (fd < 0 || !(f = fdopen(fd, "w"))) { if (fd >= 0) close(fd); if (old) fclose(old); return 0; }
    while (old && (c = getc(old)) != EOF) putc(last = c, f);
    int bad = old && ferror(old);
    if (old) fclose(old);
    if (last != '\n') putc('\n', f);
    for (int i = 0; i < n; i++) if (id[i]) fprintf(f, "t-%lld-%d\t%lld\t", when, id[i], when), word(f, dir), putc('\t', f), word(f, file[i]), putc('\n', f);
    bad |= fflush(f) || ferror(f) || fsync(fd);
    bad |= fclose(f) != 0;
    if (bad || rename(hidden, at)) { unlink(hidden); return 0; }
    through(trash);
    return 1;
}
int trash_put(const char *trash, const char *dir, const char *const *file, int n) {
    enum { AT_ONCE = 64 };
    char from[NOTE_PATH * 2], to[NOTE_PATH * 2];
    struct stat st;
    int gone = 0;
    if (n > AT_ONCE) { for (int i = 0; i < n; i += AT_ONCE) gone += trash_put(trash, dir, file + i, n - i < AT_ONCE ? n - i : AT_ONCE); return gone; }
    if ((mkdir(trash, 0755) && errno != EEXIST) || lstat(trash, &st) || !S_ISDIR(st.st_mode)) return 0;
    long long when = time(0);
    int id[AT_ONCE] = {0}, next = 1;
    for (int i = 0; i < n; i++) {
        snprintf(from, sizeof from, "%s/%s", dir, file[i]);
        if (lstat(from, &st)) { gone += errno == ENOENT; continue; } /* somebody else was faster */
        do snprintf(to, sizeof to, "%s/t-%lld-%d", trash, when, id[i] = next++); while (!lstat(to, &st));
    }
    /* The list first, then the notes: a power cut in between leaves a line without a thing, which Files leaves out. If the drive is so full that the list
     * cannot grow, the note goes there all the same and keeps its own name: Files finds it, and he gets rid of a note just when he needs the room. */
    int list = listed(trash, dir, file, n, when, id);
    for (int i = 0; i < n; i++) {
        if (!id[i]) continue;
        snprintf(from, sizeof from, "%s/%s", dir, file[i]);
        if (list) snprintf(to, sizeof to, "%s/t-%lld-%d", trash, when, id[i]);
        else snprintf(to, sizeof to, "%s/%s", trash, file[i]);
        for (int k = 2; !list && !lstat(to, &st) && k < 1000; k++) snprintf(to, sizeof to, "%s/%d %s", trash, k, file[i]);
        gone += !rename(from, to);
    }
    through(trash), through(dir);
    return gone;
}

/* ---- a note that found no room: it goes to the system's own disk, each into a folder of its own, so the name says which copy is ours ---- */

static void slot_path(const notes *n, int slot, char out[NOTE_PATH]) { snprintf(out, NOTE_PATH, "%s/keep-%d", n->state, slot); }
static int slot_drop(const notes *n, int slot) { /* only the copy of the note that is open, and only after a newer one is safe */
    char dir[NOTE_PATH], at[NOTE_PATH * 2];
    slot_path(n, slot, dir), snprintf(at, sizeof at, "%s/%s", dir, n->kept);
    return !unlink(at) && !rmdir(dir);
}
int keep_copy(notes *n) {
    char dir[NOTE_PATH];
    int old = n->slot;
    if (old >= 0 && n->kept_edits == n->body.edits + n->title.edits) return 1;
    mkdir(n->state, 0755);
    for (int i = 0; i < SLOTS; i++) {
        slot_path(n, i, dir);
        if (i == old || (rmdir(dir) && errno != ENOENT)) continue; /* it holds a note */
        if (note_keep(&n->file, &n->body, dir) != NOTE_SAVED) { rmdir(dir); return 0; }
        if (old >= 0) slot_drop(n, old);
        n->slot = i, n->kept_edits = n->body.edits + n->title.edits, memcpy(n->kept, n->file.file, sizeof n->kept);
        return 1;
    }
    return 0;
}
void keep_drop(notes *n) { if (n->slot >= 0) slot_drop(n, n->slot), n->slot = -1; }
int keep_back(notes *n) {
    char dir[NOTE_PATH];
    int wait = 0;
    note watch = {0};
    for (int i = 0; i < SLOTS; i++) {
        slot_path(n, i, dir);
        if (i == n->slot || (rmdir(dir) && errno == ENOENT)) continue;
        note_bring_back(&watch, dir, n->dir);
        wait += rmdir(dir) && errno != ENOENT;
    }
    return wait;
}
