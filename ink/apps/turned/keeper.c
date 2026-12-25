/* keeper.c: for the Terminal's check only: the keeper of its shells (terminal/shells.c) without a shell. The screens are the real ones (terminal/vt.c); what stands on them comes
 * from the file `text`, and what he types only comes back. The size a program would be told goes into the file `size`. It is reached without an address: the app's wire_socket()
 * is this one, and gives one end of a pair. */
#define wire_socket wire_socket_real
#include "../../app/wire.c"
#undef wire_socket
#include "../terminal/vt.h"
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>

static void answer(const char *b, size_t n, void *me) { (void)b, (void)n, (void)me; }
static void size_note(int rows, int cols) { FILE *f = fopen("size", "w"); if (f) fprintf(f, "%d %d", rows, cols), fclose(f); }
static void keeps(int app) {
    char name[] = "keeper-XXXXXX", *text = calloc(1, 1 << 20);
    int memory = mkstemp(name), looked = 0, news = 0, rows = 0, cols = 80, fd;
    static vt_shell vt;
    static wire_in in;
    unlink(name);
    if (memory < 0 || ftruncate(memory, sizeof(shell_share))) _exit(1);
    shell_share *all = mmap(0, sizeof *all, PROT_READ | PROT_WRITE, MAP_SHARED, memory, 0);
    for (wire m; wire_take(app, &in, &m, &fd, 1) > 0;) {
        if (fd >= 0) close(fd);
        if (m.what == SAY_HELLO || m.what == SAY_ROWS) {
            long long line = -1;
            int col = 0;
            sscanf(m.text, "%lld %d", &line, &col);
            rows = m.value, cols = m.more, news = 1, size_note(rows, cols);
            if (vt.vt) vt_size(&vt, rows, cols, line, col);
        }
        if (m.what == SAY_HELLO) looked = 1, wire_send(app, &(wire){.what = SAY_HERE}, memory);
        if (m.what == SAY_NEW && !vt.vt) {
            FILE *f = fopen("text", "r");
            size_t n = f ? fread(text, 1, 1 << 20, f) : 0;
            if (f) fclose(f);
            vt_open(&vt, &all->s[0], rows, cols, answer, 0), vt_feed(&vt, text, n), all->s[0].id = 1, all->many = 1, news = 1;
            snprintf(all->s[0].name, sizeof all->s[0].name, "garden");
        }
        else if (m.what == SAY_NEW) all->s[1] = all->s[0], all->s[1].id = 2, all->order[1] = 1, all->many = 2, news = 1; /* a second one, that looks the same */
        if (m.what == SAY_TEXT && !strcmp(m.text, "exit")) usleep(300000), all->many = 1, all->s[1].id = 0, news = 1; /* it ends a moment later */
        else if (m.what == SAY_TEXT && vt.vt) vt_feed(&vt, m.text, strlen(m.text)), news = 1;
        if (m.what == SAY_KEY && vt.vt) vt_feed(&vt, "\r\n$ ", 4), news = 1;
        if (m.what == SAY_CLOSE || m.what == SAY_NAME) { FILE *f = fopen("done", "a"); if (f) fprintf(f, "%s %d\n", m.what == SAY_CLOSE ? "close" : "name", m.id), fclose(f); }
        if (m.what == SAY_LOOKED) looked = 1;
        if (!news || !looked) continue;
        if (vt.vt) vt_publish(&vt);
        news = looked = 0, wire_send(app, &(wire){.what = SAY_CHANGED}, -1);
    }
    _exit(0);
}
int wire_socket(const char *path, int listening) {
    int two[2];
    (void)path, (void)listening;
    if (socketpair(AF_UNIX, SOCK_STREAM, 0, two)) return -1;
    if (!fork()) close(two[0]), keeps(two[1]);
    return close(two[1]), two[0];
}
