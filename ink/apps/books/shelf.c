/* shelf.c: his files. What he read last stands on top, then the newest ones: by when they came or were last read. */
#define _DARWIN_C_SOURCE
#include "books.h"
#include <dirent.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>

const char *file_end(const char *path) {
    static const char *const can[] = {"pdf", "epub", "txt", "mobi", "fb2", "cbz", "xps"};
    const char *dot = strrchr(path, '.');
    for (size_t i = 0; dot && i < sizeof can / sizeof *can; i++) if (!strcasecmp(dot + 1, can[i])) return can[i];
    return "";
}
void file_title(const char *path, char *out, int room) {
    const char *name = strrchr(path, '/');
    snprintf(out, (size_t)room, "%s", name ? name + 1 : path);
    char *dot = strrchr(out, '.');
    if (dot && dot != out) *dot = 0;
    for (char *c = out; *c; c++) if (*c == '_') *c = ' ';
}
static void look(books *n, const char *folder, int depth) {
    DIR *d = opendir(folder);
    struct stat s;
    char at[KEEP_PATH];
    for (struct dirent *e; d && n->files < FILES_MOST && (e = readdir(d));) {
        size_t len = strlen(e->d_name);
        if (e->d_name[0] == '.' || snprintf(at, sizeof at, "%s/%s", folder, e->d_name) >= (int)sizeof at || stat(at, &s)) continue;
        if (S_ISDIR(s.st_mode)) { if (depth < 2 && !(len > 4 && !strcmp(e->d_name + len - 4, ".sdr"))) look(n, at, depth + 1); continue; } /* .sdr: what Amazon's reader kept */
        if (!S_ISREG(s.st_mode) || !*file_end(at)) continue;
        shelf_file *f = &n->file[n->files++];
        *f = (shelf_file){.time = s.st_mtime, .size = s.st_size}, memcpy(f->path, at, sizeof at);
        file_title(at, f->title, sizeof f->title);
    }
    if (d) closedir(d);
}
static void known(shelf_file *f, const kept_head *h) { /* a PDF is called as its file, see opened() in page.c */
    f->page = h->page, f->pages = h->pages, f->opened = h->opened;
    if (h->title[0] && strcmp(file_end(f->path), "pdf")) memcpy(f->title, h->title, sizeof f->title);
}
/* What is kept of a book whose path is empty now belongs to a file that lies somewhere else and has the same content: he moved it, or gave it another name. */
static void moved(books *n) {
    DIR *d = opendir(n->own);
    struct stat s;
    kept_head h;
    for (struct dirent *e; d && (e = readdir(d));) {
        if (e->d_name[0] == '.' || strlen(e->d_name) != 20 || !kept_read(n->own, e->d_name, &h) || !stat(h.path, &s) || !h.print) continue;
        for (int i = 0; i < n->files; i++) {
            shelf_file *f = &n->file[i];
            if (f->opened || f->size != h.size || kept_print(f->path) != h.print) continue;
            if (kept_moved(n->own, e->d_name, f->path)) known(f, &h);
            break;
        }
    }
    if (d) closedir(d);
}
static int order(const void *a, const void *b) {
    const shelf_file *x = a, *y = b;
    long long s = x->time > x->opened ? x->time : x->opened, t = y->time > y->opened ? y->time : y->opened;
    return s != t ? s < t ? 1 : -1 : strcasecmp(x->title, y->title);
}
void shelf_read(books *n) {
    int fresh = 0, last = 0;
    n->files = 0, look(n, n->docs, 0);
    for (int i = 0; i < n->files; i++) {
        char name[32];
        kept_head h, old;
        shelf_file *f = &n->file[i];
        kept_name(f->path, name);
        int own = kept_read(n->own, name, &h), before = kept_before(n->before, f->path, &old);
        if (own) known(f, &h);
        if (before > 0 && old.opened > f->opened) known(f, &old);
        fresh += !f->opened;
    }
    if (fresh) moved(n);
    qsort(n->file, (size_t)n->files, sizeof *n->file, order);
    for (int i = 1; i < n->files; i++) if (n->file[i].opened > n->file[last].opened) last = i;
    if (last) { shelf_file f = n->file[last]; memmove(n->file + 1, n->file, (size_t)last * sizeof f), n->file[0] = f; }
}
