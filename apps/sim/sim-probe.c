/* sim-probe: a small test app on the patched ui.h, run on the fake Kindle (apps/SPEC.md section 9).
 *   sim-probe [moves] [ticker] < script
 * Its page: every app dot (x, y) has the grey ((x / 8 + y / 8) % 16) * 17. It prints what input_wait() gives
 * (app px), marks each tap with a black 20 x 20 square, sleeps on the power button, and with "ticker" blinks app
 * rows 200..239 every time input_wait() returns nothing. With "bar", a tap in the corner (x < 60, y > H - 60) hides or shows the top margin and
 * draws the page again. "turn" enables Rotate. "events" reports gestures and declines Send, "handle" accepts it too.
 * With "wheel", the Mac's wheel prints "app wheel DY X Y" (the tests of the Mac's pointer). */
#include "fake.h"
#include "ui.h"
#include "fake.c"

static void probe_wheel(int dy, int x, int y) { sim_out("app wheel %d %d %d", dy, x, y); }

static int probe_handles;
static int probe_gesture(const event *e) {
    sim_out("app %s", e->type == EV_BACK ? "back" : e->type == EV_NEXT ? "next" : "send");
    return probe_handles || e->type != EV_SEND;
}

static int probe_main(int argc, char **argv) {
    int ticker = 0, n = 0, bar = 0, hidden = 0;
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "moves")) want_moves = 1;
        else if (!strcmp(argv[i], "ticker")) ticker = 1;
        else if (!strcmp(argv[i], "events") || !strcmp(argv[i], "handle")) {
            probe_handles = !strcmp(argv[i], "handle");
            ink_set_gesture_handler(probe_gesture);
        } else if (!strcmp(argv[i], "turn")) ink_can_turn(1);
        else if (!strcmp(argv[i], "bar")) bar = 1;
        else if (!strcmp(argv[i], "wheel")) ink_wheel = probe_wheel;
        else { fprintf(stderr, "usage: sim-probe [moves] [ticker] [bar] [wheel] [turn] [events|handle] < script\n"); return 2; }
    }
    sim_start();
    sim_glide = 0;
    if (fb_open() || fonts_load()) return 1;
    input_open();
    for (int y = 0; y < H; y++)
        for (int x = 0; x < W; x++) fb[y * PITCH + x] = (unsigned char)(((x / 8 + y / 8) % 16) * 17);
    flip_flash();
    for (;;) {
        event e = input_wait(1000);
        if (e.type == EV_NEXT) sim_out("app next");
        else if (e.type == EV_DOWN) sim_out("app down %d %d", e.x, e.y);
        else if (e.type == EV_MOVE) sim_out("app move %d %d", e.x, e.y);
        else if (e.type == EV_TAP && bar && e.x < 60 && e.y > H - 60) {
            sim_out("app tap %d %d %d %d", e.x, e.y, e.ux, e.uy);
            if (hidden) ink_bar_show(); else ink_bar_hide();
            hidden = !hidden;
            for (int y = 0; y < H; y++)
                for (int x = 0; x < W; x++) fb[y * PITCH + x] = (unsigned char)(((x / 8 + y / 8) % 16) * 17);
            flip_flash();
        } else if (e.type == EV_TAP) {
            if (sh_can_turn) sim_out("turned %d", ink_turned());
            sim_out("app tap %d %d %d %d", e.x, e.y, e.ux, e.uy);
            fill(e.x - 10, e.y - 10, 20, 20, BLACK);
            refresh(e.x - 10, e.y - 10, 20, 20, WF_A2, 0, 0);
        } else if (e.type == EV_POWER) {
            sim_out("app power");
            sleep_now();
        } else if (e.type == EV_NONE && ticker) {
            n++;
            fill(0, 200, W, 40, n % 2 ? BLACK : WHITE);
            refresh(0, 200, W, 40, WF_A2, 0, 0);
        }
    }
}

int main(int argc, char **argv) { sim_exit(probe_main(argc, argv)); }
