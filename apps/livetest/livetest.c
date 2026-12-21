/* livetest: an app around live.h, for its tests: what web.c will do, without the web. Its page is a pattern that goes up and down with the finger; what Web's own
 * line says (`live X Y W H`) comes over a line of its own (port INK_WEB_PORT), and taps go back over it. In the stand-in with SIM_REALTIME=1 and SIM_SOCK_MS=0. */
#include "ui.h"
#include "gest.h"
#include "live.h"
#include <signal.h>

static int line_fd = -1, off, down_off, down_y, dragging, aside;
static struct { int x, y, w, h; } box;
static double busy; /* the display needs until then for the last field */
static int redraw;  /* the box has to be drawn as page again */

static unsigned char page_dot(int x, int y) { y += off; return (x / 24 + y / 24) % 5 == 0 || y % 48 < 2 ? BLACK : WHITE; }
static void page_draw(int x, int y, int w, int h) { for (int j = y; j < y + h; j++) for (int i = x; i < x + w; i++) fb[j * PITCH + i] = page_dot(i, j); }
static void page_all(int wf) { page_draw(0, 0, W, H), refresh(0, 0, W, H, wf, 0, 0); }
static void box_stop(void) { if (box.w) busy = live_now() + live_rest(), redraw = 1; }

static void line_take(char *s) {
    int x, y, w, h;
    if (sscanf(s, "live %d %d %d %d", &x, &y, &w, &h) != 4) return;
    if (box.w && (x != box.x || y != box.y || w != box.w || h != box.h)) { if (!redraw) box_stop(); if (!w) return; }
    if (redraw) page_draw(box.x, box.y, box.w, box.h), refresh(box.x, box.y, box.w, box.h, WF_DU, 0, 0), redraw = 0;
    box.x = x, box.y = y, box.w = w, box.h = h, live_box(x, y, w, h);
}
static void line_read(void) {
    static char b[1000]; static int n;
    ssize_t r = read(line_fd, b + n, sizeof b - 1 - n);
    if (r == 0) exit(0);
    if (r < 0) return;
    b[n += r] = 0;
    for (char *e; (e = strchr(b, '\n')); n -= e + 1 - b, memmove(b, e + 1, n + 1)) *e = 0, line_take(b);
}
static void on_event(const event *e) {
    if (e->type == EV_POWER) { live_close(), sleep_now(), page_all(WF_GC16), live_open(); return; }
    if (e->type == EV_DOWN) down_off = off, down_y = e->y;
    else if (e->type == EV_MOVE && (dragging || abs(e->uy - down_y) >= GEST_DEAD)) { /* the page goes with the finger: the video stops at once */
        if (!dragging) dragging = 1, box_stop();
        off = down_off - (e->uy - down_y), page_all(WF_A2), redraw = 0;
    } else if (e->type == EV_TAP) {
        char b[60]; int n = snprintf(b, sizeof b, dragging ? "moved\n" : "tap %d %d\n", e->x, e->y);
        if (write(line_fd, b, n) != n) exit(0);
        if (dragging) { dragging = 0; if (box.w) live_box(box.x, box.y, box.w, box.h); } /* the video may stand where it stood */
    }
}

int main(void) {
    if (fb_open() || fonts_load()) return 1;
    input_open(), want_moves = 1, signal(SIGPIPE, SIG_IGN);
    const char *port = getenv("INK_WEB_PORT");
    struct sockaddr_in a = {.sin_family = AF_INET, .sin_port = htons(port ? atoi(port) : 18080), .sin_addr.s_addr = htonl(INADDR_LOOPBACK)};
    if ((line_fd = socket(AF_INET, SOCK_STREAM, 0)) < 0 || connect(line_fd, (struct sockaddr *)&a, sizeof a)) return 1;
    fcntl(line_fd, F_SETFL, O_NONBLOCK);
    page_all(WF_GC16), live_open();
    for (;;) {
        struct pollfd p[4] = {{touchfd, POLLIN, 0}, {keyfd, POLLIN, 0}, {line_fd, POLLIN, 0}};
        int wait = live_wait(60000), n = 3 + live_fds(p + 3);
        if (redraw) wait = busy <= live_now() ? 0 : wait < busy - live_now() ? wait : (int)ceil(busy - live_now());
        if (evq_head != evq_tail) wait = 0;
        poll(p, n, wait);
        event e;
        while ((e = input_wait(0)).type != EV_NONE) on_event(&e);
        if (ink_on && sh_sheet_up() != aside) live_aside(aside = !aside);
        line_read();
        int was = live_shown; double t = live_now();
        live_turn();
        if (live_shown != was) { int i = (live_head + live_cap - 1) % live_cap; fprintf(stderr, "show %d %.0f %.1f %.1f %.1f\n", live_slot[i].field, live_slot[i].ms, live_clock(t), t, live_now() - t); } /* field, its time, the clock, when, how long it took */
        if (redraw && !sh_sheet_up() && live_now() >= busy) page_draw(box.x, box.y, box.w, box.h), refresh(box.x, box.y, box.w, box.h, WF_DU, 0, 0), redraw = 0, box.w = dragging ? box.w : 0;
    }
}
