/* outside.c: see outside.h */
#include "outside.h"
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
enum { SHARE_MOST = 60000 };      /* a longer note goes as the file it is */

static int fill(int fd, char *to, int room) { int n = 0; for (ssize_t r; n < room && (r = read(fd, to + n, (size_t)(room - n))) > 0;) n += (int)r; return n; }

void clip_out(notes *n) { int k = clip_write(&n->clip, n->work, n->work_room); if (k <= n->work_room) ink_copy(n->a, n->work, k); }
void clip_in(ink_app *a, int fd) {
    notes *n = a->me;
    int k = fill(fd, n->work, n->work_room);
    if (k < n->work_room) clip_read(&n->clip, n->work, k); /* a clip that is not whole changes nothing */
}
static void send(notes *n, text_clip *c, int more) { int k = clip_write(c, n->work, n->work_room); if (k <= n->work_room) ink_share(n->a, n->work, k, more); }
void give_marked(notes *n, const char *title, int asks) {
    text_clip c;
    if (!clip_open(&c, TEXT_MOST)) return;
    if (clip_mark(&c, n->on, "Notes", title[0] ? title : "A note", "", time(0))) {
        int k = asks ? clip_write(&c, n->work, n->work_room) : 0;
        if (!asks) send(n, &c, 0); else if (k <= n->work_room) ink_ask(n->a, n->work, k);
    }
    clip_close(&c);
}
void share_note(notes *n, const char *file, const char *title, int more) {
    char path[NOTE_PATH * 2], name[NOTE_TITLE * 4 + 8];
    text_clip c;
    struct stat st;
    snprintf(path, sizeof path, "%s/%s", n->dir, file), snprintf(name, sizeof name, "%s.txt", *title ? title : "Note");
    int fd = open(path, O_RDONLY | O_CLOEXEC), good = fd >= 0 && !fstat(fd, &st) && clip_open(&c, TEXT_MOST);
    if (!good || st.st_size > SHARE_MOST) ink_share_file(n->a, path, name, more); /* also when it cannot be read: then Ink says so */
    else {
        int k = fill(fd, n->work, SHARE_MOST), from = 0, t = (int)strlen(title);
        if (t && k > t && !memcmp(n->work, title, (size_t)t) && n->work[t] == '\n') for (from = t; from < k && n->work[from] == '\n'; from++) {} /* the title stands above it there */
        if (from == k) from = 0;
        if (clip_set(&c, "Notes", title, "", st.st_mtime, n->work + from, k - from, "", 0, "", 0)) send(n, &c, more);
    }
    if (good) clip_close(&c);
    if (fd >= 0) close(fd);
}
