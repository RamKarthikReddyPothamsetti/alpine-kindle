/* Apps that misbehave. What they do is their name in apps.txt: crash, hang, flood, nonsense, slow, home, two, short. */
#include "app.h"
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

enum { LINE = 96, HEAD = 120 };
static int is(const ink_app *a, const char *name) { return !strncmp(a->name, name, strlen(name)); }
static char typist[300];
static void asks(ink_app *, int on);
static void pause_ms(int ms) { nanosleep(&(struct timespec){ms / 1000, ms % 1000 * 1000000L}, 0); }

static void draw(ink_app *a, paper *p, box part) {
    int *n = a->me;
    char text[64];
    (void)part;
    snprintf(text, sizeof text, "%s %d", a->name, *n);
    if (is(a, "typist")) snprintf(text, sizeof text, "%.60s|", typist);
    kit_text(p, 0, 48, 56, 36, text, 0);
    if (is(a, "two")) { /* top and bottom always carry the same grey: a page shown half would have two */
        kit_fill(p, (box){0, 200, 500, 8}, (uint8_t)(*n % 200)), pause_ms(8), kit_fill(p, (box){0, 1400, 500, 8}, (uint8_t)(*n % 200));
    }
    if (is(a, "home")) ink_look(a, INK_PICTURE, (box){0, 256, WIRE_W, 640}), kit_fill(p, (box){100, 256, 872, 640}, 120);
}
static void strip(ink_app *a, paper *p, int from, int to) {
    static int strips;
    if (is(a, "crash") && ++strips > 8) abort();
    if (is(a, "slow")) pause_ms(300);
    for (int i = from / LINE; i * LINE < to; i++) {
        char text[40];
        snprintf(text, sizeof text, "row %d", i);
        kit_text(p, 0, 36, 56, i * LINE - from + 30, text, 0);
        kit_fill(p, (box){56, i * LINE - from + LINE - 2, 900, 2}, 0);
    }
}
static void show(ink_app *a, const char *place, int kind) {
    if (kind == WIRE_NIGHT) *(int *)a->me = 999;
    if (kind == WIRE_NEW && *place) *(int *)a->me = atoi(place);
    if (kind == WIRE_NEW && (is(a, "crash") || is(a, "slow") || is(a, "hang"))) ink_paper(a, (box){0, HEAD, WIRE_W, WIRE_H - HEAD}, 500 * LINE, INK_STAY);
    if (is(a, "badplace") && *place) abort();
    if (is(a, "two")) ink_timer(a, 5);
    if (is(a, "typist") && kind == WIRE_NEW) asks(a, 1);
}
static void hide(ink_app *a, char place[WIRE_TEXT]) { if (is(a, "typist")) snprintf(place, WIRE_TEXT, "%s", typist); else snprintf(place, WIRE_TEXT, "%d", *(int *)a->me); }
static char pasted[300];
static void clip(ink_app *a, int fd) {
    char b[600];
    ssize_t n = read(fd, b, sizeof b - 1);
    (void)a, b[n > 0 ? n : 0] = 0;
    char *text = strstr(b, "\n\n");
    char *many = strstr(b, "\ntext ");
    if (text && many) snprintf(pasted, sizeof pasted, "%.*s", atoi(many + 6), text + 2);
}
static void timer(ink_app *a) { ++*(int *)a->me, ink_change(a, INK_ALL), ink_timer(a, 5); }
static void tapped(ink_app *a, int x, int y, int row) {
    static const char *const icon[] = {"list", "slow", "crash", "hang", "flood", "nonsense", "old", "badplace", "short", "two", "plain1", "plain2", "plain3", "plain4", "plain5", "typist"};
    (void)row;
    if (is(a, "home")) { if (y > 900) ink_open_app(a, icon[(y - 900) / 130 * 5 + x / 215]); return; }
    if (is(a, "typist") && y < HEAD) { /* from left to right: share these words, share a file, open an old app, copy, paste */
        char b[600], path[400];
        int n = snprintf(b, sizeof b, "kind clip\napp Typist\ntitle A: title\nfrom page 3\ntime 1766400000\ntext %d\nbefore 0\nafter 0\n\n%s\n\n\n", (int)strlen(typist), typist);
        if (x < 200) ink_share(a, b, n, 0);
        else if (x < 400) snprintf(path, sizeof path, "%s/a file", getenv("INK_SOCKET")), *strrchr(path, '/') = 0, snprintf(strrchr(path, '/'), 20, "/a file"), ink_share_file(a, path, "Its name.txt", 0);
        else if (x < 600) ink_open_app(a, "old");
        else if (x < 800) ink_copy(a, b, n);
        else snprintf(typist, sizeof typist, "%s", pasted), ink_change(a, INK_ALL);
        return;
    }
    if (is(a, "typist")) { static int off; asks(a, off), off = !off; return; }
    if (is(a, "hang")) for (;;) pause_ms(1000);
    if (is(a, "short")) { int fd = a->memory_file; if (ftruncate(fd, 4096)) {} }
    if (is(a, "flood")) for (;;) if (wire_send(a->sock, &(wire){.what = WIRE_FRAME, .kind = 7, .id = 1}, -1) < 0) exit(1);
    if (is(a, "nonsense")) {
        srand((unsigned)x);
        for (int i = 0; i < 400; i++) { /* the right shape, wild numbers: Ink must bear it */
            wire m = {.what = (uint16_t)(rand() % 17), .id = rand() % 9 - 2, .kind = rand() % 5 - 1, .at = {rand() - rand(), rand() - rand(), rand() - rand(), rand() - rand()}, .value = rand() - rand(), .more = rand() - rand()};
            if (m.what == WIRE_OPEN || m.what == WIRE_LEAVE || m.what == WIRE_SAVED) continue;
            memset(m.text, rand() % 256, sizeof m.text);
            if (wire_send(a->sock, &m, -1) < 0) break;
            if (i % 50 == 49) pause_ms(60);
        }
        if (y > 700) { /* and a message that is no message */
            uint8_t junk[200];
            memset(junk, 1, sizeof junk);
            if (send(a->sock, junk, sizeof junk, 0) < 0) {}
        }
        return;
    }
    ++*(int *)a->me, ink_change(a, (box){0, 0, WIRE_W, HEAD});
}
/* "typist": a text at which the keyboard types; its text is its place, so the test can read it. A tap in the page opens and closes the keyboard. */
static void asks(ink_app *a, int on) { ink_keys(a, on ? INK_PROSE : INK_NO_KEYS, typist, ""); }
static void typed(ink_app *a, int what, int n, int dx, int dy, const char *text) {
    (void)dx, (void)dy;
    if (!is(a, "typist")) { *(int *)a->me += (int)strlen(text), ink_change(a, INK_ALL); return; }
    size_t have = strlen(typist);
    if (what == 2 || what == 3) have = have > (size_t)n ? have - (size_t)n : 0, typist[have] = 0;
    if (!what) snprintf(typist, sizeof typist, "%s", text); /* from the test itself */
    if (what == 1 || what == 3) snprintf(typist + have, sizeof typist - have, "%s", text);
    asks(a, 1), ink_change(a, (box){0, 0, WIRE_W, HEAD});
}

int main(void) {
    static ink_app app;
    static int n;
    const char *name = getenv("INK_APP");
    if (name && !strcmp(name, "mute")) for (;;) pause_ms(1000); /* never even connects */
    static const ink_calls all = {.show = show, .draw = draw, .strip = strip, .tapped = tapped, .hide = hide, .timer = timer, .typed = typed, .clip = clip};
    return ink_run(&app, &all, &n);
}
