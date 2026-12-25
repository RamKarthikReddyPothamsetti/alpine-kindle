/* What it costs, for the Kindle: only computes and prints. The display is not touched (glass_show() is replaced by a counter). */
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <fcntl.h>
#include <time.h>
#include <unistd.h>
#include "../ink.h"

static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
void glass_anew(glass *g, box b) { (void)g, (void)b; }
void glass_show_parts(glass *g, const uint8_t *page, int stride, const glass_part *part, int n, int moving) { (void)g, (void)page, (void)stride, (void)part, (void)n, (void)moving; }
int line_say(line *l, int c, int t, const void *d, int n) { (void)l, (void)c, (void)t, (void)d, (void)n; return 1; }
void apps_say(ink *k, int i, wire m) { (void)k, (void)i, (void)m; }
void apps_give(ink *k, int i, wire m, int fd) { (void)k, (void)i, (void)m, (void)fd; }
int typing_there(const ink *k) { (void)k; return 0; }
void typing_lies(ink *k) { (void)k; }
void share_draw(const ink *k, paper *p) { (void)k, (void)p; } /* no keyboard here */
double ink_now(ink *k) { (void)k; return now(); }
void ink_log(ink *k, const char *what, const char *who, long n) { (void)k, (void)what, (void)who, (void)n; }
void ink_finger(ink *k, const touch_raw *r, double t) { (void)k, (void)r, (void)t; }
void ink_gesture(ink *k, const gesture *g) { (void)k, (void)g; }
int ink_rolls(const app *a, int x, int y) { (void)a, (void)x, (void)y; return 1; }
void apps_settle(ink *k, int i) { (void)k, (void)i; }
double glass_stands(const glass *g, box b) { (void)g, (void)b; return 0; }
void apps_ask(ink *k, int i, wire m) { (void)k, (void)i, (void)m; }
static int up(const void *a, const void *b) { double d = *(const double *)a - *(const double *)b; return (d > 0) - (d < 0); }
#define TIME(what, times, does) do { double t[1000]; for (int i = 0; i < times; i++) { double t0 = now(); does; t[i] = now() - t0; } \
    qsort(t, times, sizeof *t, up); printf("%-42s %7.3f ms, slowest of %d: %.3f\n", what, t[times / 2], times, t[times - 1]); } while (0)

int main(int argc, char **argv) {
    static ink k;
    app *a = &k.apps[0];
    const char *dir = argc > 1 ? argv[1] : "/dev/shm";
    char path[200];
    snprintf(path, sizeof path, "%s/ink-bench-%d", dir, (int)getpid());
    a->memory = open(path, O_RDWR | O_CREAT | O_EXCL, 0600), unlink(path);
    uint8_t *row = calloc(1, WIRE_PAGE);
    for (int i = 0; i < WIRE_MEMORY / WIRE_PAGE; i++) if (write(a->memory, row, WIRE_PAGE) != WIRE_PAGE) return 1;
    a->state = OPEN, k.many = 1, a->pid = 1;
    roll_paper(&a->paper, (box){0, 120, WIRE_W, 1328}, 48000, 0, 1);
    int from, to, id, s = 0;
    TIME("a whole page put together", 50, view_show(&k, (box){0, 0, WIRE_W, WIRE_H}, 0));
    while ((id = roll_ask(&a->paper, &from, &to))) roll_filled(&a->paper, id);
    roll_step(&a->paper, 0, &from, &to);
    TIME("header and paper put together", 50, view_show(&k, (box){0, 0, WIRE_W, WIRE_H}, 0));
    TIME("the paper one step further", 50, a->paper.top = s += 20; view_show(&k, a->paper.window, 1));
    TIME("one row of a list", 100, view_show(&k, (box){0, 400, WIRE_W, 96}, 0));
    static const uint8_t step[MOUSE_BYTES] = {0, 0, 0, 0, MOUSE_UP, 9, 0, 7, 0, 0, 0}, still[MOUSE_BYTES] = {0}, turn[MOUSE_BYTES] = {[9] = 20};
    TIME("the mouse moves: message and arrow", 100, mouse_hears(&k, step, MOUSE_BYTES); mouse_turn(&k, now()));
    TIME("the mouse stands", 100, mouse_hears(&k, still, MOUSE_BYTES); mouse_turn(&k, now()));
    TIME("the wheel: message and page", 50, mouse_hears(&k, turn, MOUSE_BYTES); roll_step(&a->paper, 1e9 * (i + 1), &from, &to); view_show(&k, a->paper.window, 1));
    mouse_gone(&k), mouse_turn(&k, now());
    box dark = {0, 600, 1072, 120};
    TIME("a row turns dark", 50, k.press.at = dark; view_show(&k, dark, 2));
    k.press.at = (box){0, 0, 0, 0};
    TIME("a page turned", 50, turn_page(k.work, k.on_glass, (box){0, 0, WIRE_H, WIRE_W}));
    TIME("a row of a turned page", 100, turn_page(k.work, k.on_glass, (box){0, 400, WIRE_H, 96}));
    a->turned = 1;
    TIME("a turned page put together and turned", 50, view_show(&k, WHOLE, 0));
    const roll before = a->paper;
    memset(&a->paper, 0, sizeof a->paper), roll_paper(&a->paper, (box){0, 0, WIRE_H, WIRE_W}, 48000, 0, 1);
    while ((id = roll_ask(&a->paper, &from, &to))) roll_filled(&a->paper, id);
    roll_step(&a->paper, 0, &from, &to), s = 0;
    TIME("a turned paper one step further, all of the page", 50, a->paper.top = s += 20; view_show(&k, a->paper.window, 1));
    a->paper = before;
    a->turned = 0, k.turned = 0, k.zoom.at = (box){0, 0, WIRE_W, WIRE_H}, k.zoom.x0 = k.zoom.x = 500, k.zoom.y0 = k.zoom.y = 700, k.zoom.is = ZOOM_MOVES;
    k.zoom.scale = .5; TIME("a pinched page, half as large", 50, view_show(&k, WHOLE, 1));
    k.zoom.scale = 1.1; TIME("a pinched page, a little larger", 50, view_show(&k, WHOLE, 1));
    k.zoom.scale = 2.5; TIME("a pinched page, 2.5 times as large", 50, view_show(&k, WHOLE, 1));
    a->turned = 1, k.zoom.is = ZOOM_NO, view_show(&k, WHOLE, 0), k.zoom.at = (box){0, 0, WIRE_H, WIRE_W}, k.zoom.is = ZOOM_MOVES, k.zoom.scale = 1.1;
    TIME("a pinched page that lies sideways", 50, view_show(&k, WHOLE, 1));
    k.zoom.is = ZOOM_NO, a->turned = 0, view_show(&k, WHOLE, 0);
    TIME("two fingers up: the copy that holds the page", 30, pid_t c = fork(); if (!c) _exit(0); waitpid(c, 0, 0));
    uint32_t dot = 1; /* a page full of text costs more than an empty one: a third of the rows are noise */
    for (int y = 0; y < WIRE_H; y += 3) for (int x = 0; x < WIRE_W; x++) dot = dot * 1664525 + 1013904223, k.screen[y * WIRE_STRIDE + x] = (uint8_t)(dot >> 24);
    snprintf(path, sizeof path, "/tmp/ink-bench-%d.png", (int)getpid());
    TIME("its picture", 5, view_write(&k, path));
    unlink(path);
    k.cards = 1;
    for (k.many = 1; k.many < 4; k.many++) {}
    TIME("the open apps, four of them", 20, view_show(&k, (box){0, 0, WIRE_W, WIRE_H}, 0));

    int pair[2], fd;
    char at[200];
    snprintf(at, sizeof at, "/tmp/ink-bench-%d", (int)getpid());
    int door = wire_socket(at, 1);
    pid_t p = fork();
    wire m = {0};
    static wire_in in;
    if (!p) { for (pair[0] = wire_socket(at, 0); wire_take(pair[0], &in, &m, &fd, 1) == 1;) wire_send(pair[0], &m, -1); _exit(0); }
    pair[1] = accept(door, 0, 0), unlink(at);
    m.what = WIRE_PING;
    TIME("a message there and back", 1000, wire_send(pair[1], &m, -1); wire_take(pair[1], &in, &m, &fd, 1));
    memset(m.text, 'x', sizeof m.text);
    TIME("the longest message there and back", 1000, wire_send(pair[1], &m, -1); wire_take(pair[1], &in, &m, &fd, 1));
    close(pair[1]), waitpid(p, 0, 0);
    return 0;
}
