/* More: the rest of the apps, as drawn scenes, and Inkwell's own home screen (SPEC.md section 0, no. 3).
 * Desk starts it for its "More". An app's exit code 10..13 (stock UI, Restart, Power off, Go Home) goes on to Desk;
 * 14 asks Desk for Inkwell's own home screen. Only what is on the Kindle is listed: our build, else Inkwell's app. */
#include "ui.h"
#include "hand.h"
#include "handui.h"
#include <errno.h>
#include <signal.h>
#include <sys/wait.h>

#define EXIT_INKWELL 14
#define SCENE_H 380
#define TOP_Y 170

typedef struct { const char *label, *ours, *old, *with; int scene; } entry; /* with: the app's one argument */
static const entry all[] = {
    {"Sketch", "/root/apps/sketch", "/usr/local/bin/sketch", 0, 1},
    {"Wi-Fi", "/root/apps/wifi", "/usr/local/bin/wifi", 0, 2},
    {"Video", "/root/apps/video", 0, 0, 3},
    {"Illusions", "/root/apps/illusions", 0, 0, 4},
    {"Chalk OS", "/root/apps/chalk", 0, 0, 0}, /* the new system, started as a trial (ink/): it goes when its file goes */
    {"Inkwell's home", 0, 0, 0, 0},
    {"Waveforms", "/root/apps/waves", 0, 0, 0}, /* apps/waves: a test, it goes when its file goes */
    {"Rub test", "/root/apps/ghosting-rub", 0, 0, 0}, /* a test of the film (design/film): it goes when its file goes */
    {"Film test", "/root/apps/ghosting-film", 0, 0, 0}, /* the same */
};
enum { MOST = sizeof all / sizeof *all };
static const entry *shown[MOST];
static int n, nscene, scene_h = SCENE_H; /* the first nscene rows are drawn scenes, the others share one line of text at the bottom */

static int there(const char *path) { return path && access(path, X_OK) == 0; }
static rect row(int i) {
    if (i < nscene) return (rect){0, TOP_Y + i * scene_h, W, scene_h};
    int y = TOP_Y + nscene * scene_h, w = W / (n - nscene);
    return (rect){(i - nscene) * w, y, w, H - y < 98 ? H - y : 98};
}

static void ground(int y) {
    pen_lines(PEN_P({90, (float)y}, {365, y + 2.f}, {640, y - 1.f}), 5, 1.3f, 1);
}

static void scene_sketch(int f) {
    int x = 300;
    pen_seed(122);
    ground(f);
    pen_lines(PEN_P({x - 60, f - 176}, {x - 96, f}), 5.5f, 1.3f, 1);
    pen_lines(PEN_P({x + 56, f - 178}, {x + 94, f}), 5.5f, 1.3f, 1);
    pen_shape(PEN_P({x - 92, f - 214}, {x + 88, f - 218}, {x + 92, f - 84}, {x - 90, f - 80}), 5.5f, 0);
    pen_line(PEN_P({x - 60, f - 112}, {x - 24, f - 176}, {x + 10, f - 120}, {x + 34, f - 152}, {x + 62, f - 112}), 5, 1.3f, 1);
    hand_write("Sketch", 720, f - 40, 4, 0, 1);
}

static void scene_wifi(int f) {
    pen_seed(162);
    ground(f);
    hand_put(&who_WiFi, 300, f - 5);
    hand_write("Wi-Fi", 720, f - 40, 4, 0, 1);
}

static void scene_video(int f) {
    int x = 300;
    pen_seed(142);
    ground(f);
    pen_shape(PEN_P({x - 110, f - 214}, {x + 106, f - 218}, {x + 110, f - 70}, {x - 108, f - 66}), 5.5f, 0);
    pen_lines(PEN_P({x - 70, f - 66}, {x - 82, f}), 5.5f, 1.3f, 1);
    pen_lines(PEN_P({x + 72, f - 68}, {x + 84, f}), 5.5f, 1.3f, 1);
    hand_put(&thing_film, x, f - 142);
    hand_write("Video", 720, f - 40, 4, 0, 1);
}

static void scene_illusions(int f) { /* a wheel that seems to turn: seven bent blades, on a stand */
    float x = 300, y = f - 142;
    pen_seed(152);
    ground(f);
    pen_lines(PEN_P({x - 8, y}, {x - 62, f}), 5.5f, 1.3f, 1);
    pen_lines(PEN_P({x + 8, y}, {x + 62, f}), 5.5f, 1.3f, 1);
    pen_oval(x, y, 86, 86, 5.5f, 0);
    for (int k = 0; k < 7; k++) {
        pen_pt b[12];
        float a = k * 6.2832f / 7, half = 6.2832f / 14;
        for (int i = 0; i < 6; i++) { /* out along one bent edge, back along the other */
            float r = 24 + i * 12.4f, t = a + i * .13f;
            b[i] = (pen_pt){x + r * cosf(t), y + r * sinf(t)};
            b[11 - i] = (pen_pt){x + r * cosf(t + half), y + r * sinf(t + half)};
        }
        pen_shape(b, 12, 1.5f, 1);
    }
    pen_oval(x, y, 13, 13, 5, 0);
    hand_write("Illusions", 720, f - 40, 4, 0, 1);
}

static void paper_text(font *f, int px, int x, int y, const char *t, unsigned char ink) {
    if (hand_paper) {
        int w = text_width(f, px, t), q = hand_quiet;
        hand_quiet = 1;
        fill(x - 7, y + px / 8 - 7, w + 14, px + 14, WHITE);
        hand_quiet = q;
    }
    int hp = hand_paper;
    hand_paper = 0;
    text(f, px, x, y, t, ink);
    hand_paper = hp;
}

static void draw(void) {
    n = nscene = 0;
    for (int i = 0; i < MOST; i++) if (!all[i].ours || there(all[i].ours) || there(all[i].old)) shown[n++] = &all[i], nscene += all[i].scene != 0;
    scene_h = nscene > 3 ? (H - TOP_Y - 98) / nscene : SCENE_H;
    header("More");
    for (int i = 0; i < n; i++) {
        rect r = row(i);
        if (i < nscene) {
            int f = r.y + (r.h >= SCENE_H ? 284 : r.h - 25);
            hand_on();
            if (shown[i]->scene == 1) scene_sketch(f);
            else if (shown[i]->scene == 2) scene_wifi(f);
            else if (shown[i]->scene == 3) scene_video(f);
            else if (shown[i]->scene == 4) scene_illusions(f);
        } else {
            paper_text(&f_ui, 28, r.x + 60, r.y + 32, shown[i]->label, BLACK);
        }
    }
}

/* Runs the app and waits for its end. Returns its exit code, -1 if it crashed. */
static int run(const entry *a) {
    const char *path = there(a->ours) ? a->ours : a->old;
    if (!path) return -1; /* the app went away since the row was drawn */
    int st = 0;
    pid_t pid = fork();
    if (pid == 0) { execl(path, path, a->with, (char *)0); _exit(127); }
    if (pid < 0) return -1;
    while (waitpid(pid, &st, 0) < 0 && errno == EINTR) {}
    sh_dark_reload();
    input_drain();
    touch_load(); /* the place where the finger last was: the app saw it, not we */
    idle_touch();
    return WIFEXITED(st) ? WEXITSTATUS(st) : -1;
}

int main(void) {
    signal(SIGCHLD, SIG_DFL); /* else the exit codes are lost */
    if (fb_open() || fonts_load()) return 1;
    input_open();
    draw();
    flip();
    for (;;) {
        event e = input_wait(-1);
        if (e.type == EV_POWER) { sleep_now(); continue; }
        if (e.type != EV_DOWN && e.type != EV_TAP) continue;
        int at = -1;
        for (int i = 0; i < n; i++) if (hit(row(i), e.x, e.y)) at = i;
        if (e.type == EV_DOWN) {
            if (hit(back_btn, e.x, e.y)) press_on(back_btn);
            else if (at >= 0) press_on(row(at));
            continue;
        }
        int nav = gest_nav(&e); /* swipe right = back */
        if (nav != 1 && (gest_moved(&e) || (at < 0 && !hit(back_btn, e.x, e.y)))) { press_off(); continue; }
        press_forget();
        if (nav == 1 || at < 0) return 0;
        if (!shown[at]->ours) return EXIT_INKWELL;
        int code = run(shown[at]);
        if (code >= 10 && code <= 13) return code;
        if (ink_on) { ink_bar(); ink_send(0, INK_BAR - 1, WF_GC16, 0, 0); } /* an unpatched child overwrites the bar */
        draw();
        flip_flash(); /* the app drew its own pages; one of Inkwell's also over the bar */
    }
}
