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

/* What he sees of the page now, as a page of just that height. Each row is packed as store_put() takes it, in two pieces that stand as they are. */
enum { PLAIN = 128, REST = WIRE_W / 8 - PLAIN, ROW = 1 + PLAIN + 1 + REST };
void last_save(web *w) {
    char hidden[1024];
    if (w->shows != PAGE || !w->have || w->waits || w->a->turned) return;
    snprintf(hidden, sizeof hidden, "%s.new", last());
    mode_t mask = umask(077);
    FILE *f = fopen(hidden, "w");
    umask(mask);
    if (!f) return;
    fprintf(f, "web3 %d\n%s\n%s\n", w->a->dark != 0, w->url, w->title);
    for (int y = 0; y < WIRE_H; y++) {
        uint8_t dots[WIRE_W], row[ROW] = {PLAIN - 1};
        paper p = {dots, WIRE_W, 1, WIRE_W, {0, 0, WIRE_W, 1}};
        row[1 + PLAIN] = REST - 1, page_paint(w, &p, y);
        for (int x = 0; x < WIRE_W; x++) if (dots[x] < 128) row[x / 8 + 1 + (x / 8 >= PLAIN)] |= (uint8_t)(0x80 >> x % 8);
        fwrite(row, 1, ROW, f);
    }
    int bad = ferror(f);
    if (fclose(f) || bad || rename(hidden, last())) unlink(hidden);
}
void last_load(web *w) {
    char s[URL + 2];
    int from, to;
    FILE *f = fopen(last(), "r");
    if (!f) return;
    int good = fgets(s, sizeof s, f) && !strncmp(s, "web3 ", 5), dark = good && s[5] == '1';
    good = good && fgets(w->url, URL, f) && fgets(w->title, URL, f);
    w->url[strcspn(w->url, "\n")] = w->title[strcspn(w->title, "\n")] = 0;
    w->have = good && fread(w->work, ROW, WIRE_H, f) == WIRE_H && store_put(&w->s, 0, WIRE_H, (uint8_t *)w->work, ROW * WIRE_H, &from, &to);
    if (w->have) w->rows = WIRE_H, w->inside_out = dark != (w->a->dark != 0);
    else w->url[0] = w->title[0] = 0;
    fclose(f);
}
