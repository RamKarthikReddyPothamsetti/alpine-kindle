/* shelf.c: what is there without a computer: the articles he saved as books, and the last page he saw. */
#include "web.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static const char *from_env(const char *name, const char *usual) { const char *v = getenv(name); return v && *v ? v : usual; }
static const char *docs(void) { return from_env("INK_WEB_DOCS", "/mnt/us/documents"); }
static const char *list(void) { return from_env("INK_WEB_SAVED", "/mnt/us/linux/web.saved"); } /* a name in each line, the oldest first, as today's Web keeps them */
static const char *last(void) { return from_env("INK_WEB_LAST", "/tmp/ink-web.last"); }        /* in memory only: it is what a page of his looks like */

static void put_first(web *w, const char *name) {
    for (int i = 0; i < w->saved; i++) if (!strcmp(w->shelf[i], name)) memmove(w->shelf[i], w->shelf[i + 1], (size_t)(--w->saved - i) * NAME), i--;
    if (w->saved == SHELF) w->saved--;
    memmove(w->shelf[1], w->shelf[0], (size_t)w->saved++ * NAME), snprintf(w->shelf[0], NAME, "%s", name);
}
static void read_list(web *w, int there) { /* there: only files that still exist */
    char s[1024], path[1300];
    struct stat st;
    FILE *f = fopen(list(), "r");
    w->saved = 0;
    while (f && fgets(s, sizeof s, f)) {
        s[strcspn(s, "\r\n")] = 0;
        if (!*s || *s == '.' || strchr(s, '/') || strlen(s) >= NAME) continue;
        snprintf(path, sizeof path, "%s/%s", docs(), s);
        if (!there || (!stat(path, &st) && S_ISREG(st.st_mode))) put_first(w, s);
    }
    if (f) fclose(f);
}
void shelf_read(web *w) { read_list(w, 1); }
void shelf_add(web *w, const char *name) {
    char hidden[1024], folder[1024];
    read_list(w, 0), put_first(w, name);
    snprintf(hidden, sizeof hidden, "%s.new", list());
    FILE *f = fopen(hidden, "w");
    if (!f) return;
    for (int i = w->saved - 1; i >= 0; i--) fprintf(f, "%s\n", w->shelf[i]);
    int bad = fflush(f) || fsync(fileno(f));
    if (fclose(f) || bad || rename(hidden, list())) { unlink(hidden); return; }
    snprintf(folder, sizeof folder, "%.*s", (int)(strrchr(list(), '/') - list()), list());
    if ((f = fopen(folder, "r"))) fsync(fileno(f)), fclose(f);
}
void shelf_open(web *w, int i) {
    char path[1300];
    if (i < 0 || i >= w->saved) return;
    snprintf(path, sizeof path, "%s/%s", docs(), w->shelf[i]);
    if (!ink_open_file(w->a, "books", path)) note(w, "That can't be opened right now.", NOTE);
}
void shelf_title(const char *name, char *out, int room) {
    int n = (int)strlen(name);
    if (n > 5 && !strcmp(name + n - 5, ".epub")) n -= 5;
    snprintf(out, (size_t)room, "%.*s", n, name);
}

void last_save(web *w) {
    char hidden[1024];
    if (!w->fresh) return;
    snprintf(hidden, sizeof hidden, "%s.new", last());
    mode_t mask = umask(077);
    FILE *f = fopen(hidden, "w");
    umask(mask);
    if (!f) return;
    fprintf(f, "web2 %d %d\n%s\n%s\n", VIEW_W, VIEW_H, w->url, w->title);
    int bad = fwrite(w->view, ROW_BYTES, VIEW_H, f) != VIEW_H;
    if (fclose(f) || bad || rename(hidden, last())) unlink(hidden); else w->fresh = 0;
}
void last_load(web *w) {
    char s[LINK_LINE + 2];
    FILE *f = fopen(last(), "r");
    if (!f) return;
    int good = fgets(s, sizeof s, f) && !strcmp(s, "web2 1072 1448\n") && fgets(w->url, sizeof w->url, f) && fgets(w->title, sizeof w->title, f);
    w->url[strcspn(w->url, "\n")] = w->title[strcspn(w->title, "\n")] = 0;
    w->have = good && fread(w->view, ROW_BYTES, VIEW_H, f) == VIEW_H;
    if (!w->have) memset(w->view, 0, sizeof w->view), w->url[0] = w->title[0] = 0;
    fclose(f);
}
