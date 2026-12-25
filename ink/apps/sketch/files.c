/* files.c: what happens to drawings beside saving them: the trash is the one of the whole Kindle (written by ink/apps/notes/files.c, so Files can put a drawing back), a
 * picture to share is made here, and a drawing that found no room on the drive goes to the system's own disk until the drive has room again. */
#define _DARWIN_C_SOURCE
#include "sketch.h"
#include "../../png/png.h"
#include <dirent.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

/* ---- the trash: "id <tab> when <tab> folder <tab> name" for each thing, with %XX for signs that would break a line ---- */
static void unescape(const char *s, size_t n, char *out, size_t room) {
    size_t k = 0;
    for (size_t i = 0; i < n && k + 1 < room; i++, k++) {
        unsigned v;
        char hex[3] = {i + 2 < n ? s[i + 1] : 0, i + 2 < n ? s[i + 2] : 0, 0};
        if (s[i] == '%' && sscanf(hex, "%2x", &v) == 1) out[k] = (char)v, i += 2;
        else out[k] = s[i];
    }
    out[k] = 0;
}
/* A drawing that went to the trash a moment ago: the newest line of the list that names it. `work` holds the end of the list, as much as fits. */
int trash_back(const sketch *n, const char *file, uint8_t *work, size_t room) {
    char at[320], dir[200], name[STORE_NAME], id[80] = "", from[400], to[400];
    snprintf(at, sizeof at, "%s/.index", n->trash);
    int fd = open(at, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return 0;
    off_t size = lseek(fd, 0, SEEK_END), begin = size > (off_t)room - 1 ? size - (off_t)room + 1 : 0;
    ssize_t got = pread(fd, work, room - 1, begin);
    close(fd);
    if (got < 1) return 0;
    char *text = (char *)work, *end = text + got;
    *end = 0;
    for (char *line = begin ? strchr(text, '\n') : text - 1; line && ++line < end;) { /* a line that is cut at the beginning is left out */
        char *next = strchr(line, '\n'), *tab[3] = {0, 0, 0}, *c = line;
        if (!next) next = end;
        for (int t = 0; t < 3 && c < next; c++) if (*c == '\t') tab[t++] = c;
        if (tab[2]) {
            unescape(tab[1] + 1, (size_t)(tab[2] - tab[1] - 1), dir, sizeof dir), unescape(tab[2] + 1, (size_t)(next - tab[2] - 1), name, sizeof name);
            if (!strcmp(dir, n->dir) && !strcmp(name, file)) snprintf(id, sizeof id, "%.*s", (int)(tab[0] - line), line);
        }
        line = next;
    }
    struct stat st;
    snprintf(from, sizeof from, "%s/%s", n->trash, id), snprintf(to, sizeof to, "%s/%s", n->dir, file);
    return id[0] && !strchr(id, '/') && lstat(to, &st) && !rename(from, to); /* never over a file that is there */
}

/* ---- a picture to share: the drawing as it is, black on white, whatever the look is now ---- */
int share_picture(sketch *n, const uint8_t *dots, long long when) {
    char folder[320], name[80], path[400], stamp[40];
    struct tm t;
    time_t at = (time_t)when, now = time(0);
    snprintf(folder, sizeof folder, "%s/share", n->own);
    mkdir(n->own, 0755), mkdir(folder, 0755);
    DIR *d = opendir(folder); /* what was shared a month ago is no longer needed. Not sooner: Ink reads the picture only when the computer is there to take it */
    for (struct dirent *e; d && (e = readdir(d));) {
        struct stat st;
        snprintf(path, sizeof path, "%s/%.80s", folder, e->d_name);
        if (e->d_name[0] != '.' && !stat(path, &st) && st.st_mtime < now - 30 * 86400) unlink(path);
    }
    if (d) closedir(d);
    localtime_r(&at, &t), strftime(stamp, sizeof stamp, "%-d %b %H.%M", &t);
    snprintf(name, sizeof name, "Drawing %s.png", stamp);
    int k = 0;
    do snprintf(path, sizeof path, "%s/%d %s", folder, k++, name); while (!access(path, F_OK)); /* an earlier one of this name may still wait */
    if (png_write(path, dots, CANVAS_W, CANVAS_H, CANVAS_W)) return 0;
    ink_share_file(n->a, path, name, 0);
    return 1;
}

/* ---- a drawing that found no room: it goes to the system's own disk, with the same name ---- */
static void spare_dir(const sketch *n, char out[320]) { snprintf(out, 320, "%s/spare", n->own); }
int spare_copy(sketch *n) {
    char dir[320];
    spare_dir(n, dir);
    mkdir(n->own, 0755), mkdir(dir, 0755);
    if (store_save(&n->st, dir, n->file, canvas_dots(n->c), n->time, n->flags)) return 0;
    n->kept = 1;
    return 1;
}
void spare_drop(sketch *n) {
    char at[400], dir[320];
    if (!n->kept) return;
    spare_dir(n, dir), snprintf(at, sizeof at, "%s/%s", dir, n->file);
    unlink(at), n->kept = 0;
}
int spare_load(sketch *n, const char *file, store_item *it) {
    char dir[320];
    spare_dir(n, dir);
    return !store_load(&n->st, dir, file, canvas_dots(n->c), it);
}
/* A copy is newer than the file of the same name on the drive, if there is one: it was made when that could not be written. One that is not whole stays where it is. How many
 * copies still wait. */
int spare_back(sketch *n) {
    char dir[320], at[400];
    int wait = 0;
    spare_dir(n, dir);
    DIR *d = opendir(dir);
    for (struct dirent *e; d && (e = readdir(d));) {
        size_t len = strlen(e->d_name);
        if (e->d_name[0] == '.' || len < 5 || strcmp(e->d_name + len - 4, ".ink")) continue;
        if (n->kept && !strcmp(e->d_name, n->file)) { wait++; continue; } /* the open one is looked after by saving */
        snprintf(at, sizeof at, "%s/%s", dir, e->d_name);
        store_item it;
        if (store_load(&n->st, dir, e->d_name, n->scratch, &it)) continue;
        if (store_save(&n->st, n->dir, e->d_name, n->scratch, it.time, it.flags)) wait++;
        else unlink(at);
    }
    if (d) closedir(d);
    return wait;
}
