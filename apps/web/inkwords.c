/* inkwords.c: see inkwords.h. */
#include "inkwords.h"
#include "inkgrey.h"
#include "../../ink/kit/kit.h"
#include "../../ink/text/text.h"
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

enum { WIDE = 1448, HIGH = 1448 };
static uint8_t page[HIGH * WIDE]; /* only the rows of the row of tools are used */
static paper paper_of = {page, 0, 0, WIDE, {0, 0, 0, 0}};
static kit_menu menu;
static const char *tools[INKWORDS_TOOLS];
static box all_of;

void inkwords_row(int w, int h, int top, const int t[4], int where, const char *const *tool, int n, int all[4]) {
    for (int i = 0; i < n && i < INKWORDS_TOOLS; i++) tools[i] = tool[i];
    paper_of.w = w < WIDE ? w : WIDE, paper_of.h = h < HIGH ? h : HIGH, paper_of.clip = (box){0, 0, paper_of.w, paper_of.h};
    menu = (kit_menu){.thing = {t[0], t[1], t[2], t[3]}, .tool = tools, .n = n < INKWORDS_TOOLS ? n : INKWORDS_TOOLS, .line = 1, .where = where, .top = top};
    const box m = kit_menu_box(&paper_of, &menu);
    all_of = box_cut((box){m.x - 40, m.y - 40, m.w + 80, m.h + 80}, (box){0, top, paper_of.w, paper_of.h - top}); /* with its tip and its shadow */
    all[0] = all_of.x, all[1] = all_of.y, all[2] = all_of.w, all[3] = all_of.h;
}
void inkwords_draw(unsigned char *px, int pitch) {
    const box a = all_of;
    for (int y = a.y; y < a.y + a.h; y++) memcpy(page + (size_t)y * WIDE + a.x, px + (size_t)y * (size_t)pitch + a.x, (size_t)a.w);
    paper p = paper_of;
    p.clip = a, kit_menu_draw(&p, &menu);
    for (int y = a.y; y < a.y + a.h; y++) inkgrey_row(px + (size_t)y * (size_t)pitch + a.x, page + (size_t)y * WIDE + a.x, a.w);
}
int inkwords_hit(int x, int y, int dark[4]) {
    box d = {0, 0, 0, 0};
    const int i = kit_menu_hit(&paper_of, &menu, x, y, &d);
    dark[0] = d.x, dark[1] = d.y, dark[2] = d.w, dark[3] = d.h;
    return i;
}

static const char *clip_file(void) { const char *t = getenv("INK_CLIP"); return t ? t : "/run/ink/clip"; } /* INK_CLIP: for the tests on the Mac */
enum { FILE_MOST = INKWORDS_MOST * 4 + 60000 };
char *inkwords_read(int line) {
    struct stat s;
    text_clip c = {0};
    char *b = 0, *out = 0;
    int fd = open(clip_file(), O_RDONLY | O_CLOEXEC), n = 0;
    if (fd >= 0 && !fstat(fd, &s) && S_ISREG(s.st_mode) && s.st_size < 4000000 && (b = malloc((size_t)s.st_size + 1)))
        for (ssize_t r; n < s.st_size && (r = read(fd, b + n, (size_t)(s.st_size - n))) > 0;) n += (int)r;
    if (fd >= 0) close(fd);
    if (b && n && clip_open(&c, TEXT_MOST) && clip_read(&c, b, n) && c.n > 0 && c.n <= INKWORDS_MOST && (out = malloc((size_t)c.n + 1))) {
        int k = 0, i = 0, end = c.n;
        if (line) { while (i < end && (c.text[i] == ' ' || c.text[i] == '\n')) i++; while (end > i && (c.text[end - 1] == ' ' || c.text[end - 1] == '\n')) end--; }
        for (; i < end; i++) {
            if (line && (c.text[i] == '\n' || c.text[i] == '\t')) { if (k && out[k - 1] != ' ') out[k++] = ' '; }
            else out[k++] = c.text[i];
        }
        out[k] = 0;
        if (!k) free(out), out = 0;
    }
    clip_close(&c), free(b);
    return out;
}
int inkwords_keep(const char *title, const char *address, const char *text) {
    text_clip c = {0};
    char new[300], *b = malloc(FILE_MOST);
    int n = 0, good = 0;
    if (b && clip_open(&c, TEXT_MOST) && clip_set(&c, "Web", title, address, time(0), text, (int)strlen(text), "", 0, "", 0) && (n = clip_write(&c, b, FILE_MOST)) <= FILE_MOST) {
        snprintf(new, sizeof new, "%s.web", clip_file()); /* whole or not at all, because another app may be reading the old one */
        int fd = open(new, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
        good = fd >= 0 && write(fd, b, (size_t)n) == n;
        if (fd >= 0) good &= !close(fd);
        good = good && !rename(new, clip_file());
    }
    clip_close(&c), free(b);
    return good;
}
