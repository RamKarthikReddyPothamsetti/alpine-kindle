/* web.c on the pretend screen, without a Mac and without a port: what stands on the glass while the page is dragged, and which keys are counted. From apps/, after ./build.sh simapp web:
 *   B=build/simapp-web; cc -std=gnu11 -g -O1 -fsanitize=address,undefined -Wall -Wextra -Wno-unused-function -D_GNU_SOURCE= -DINK_SIM_FONT_DIR='"../third_party/inkwell-1.2.0/fonts"' -Isim -Isim/shim -I. -I../desk -Ibooks -I$B/src/ui -I$B/third_party/stb \
 *      -I../ink/kit -o out/web_apart_test tests/web_apart_test.c web/inkkeys.c web/inkpanel.c ../ink/core/turn.c ../ink/core/panel.c ../ink/core/ask.c ../ink/touch/touch.c ../ink/keys/?*.c ../ink/kit/?*.c -lm && out/web_apart_test < /dev/null */
#include "fake.h"
#include "ui.h"
#define main app_main
#include "web.c"
#undef main
#include "fake.c"

static int failed;
static void test(int good, const char *what) { if (!good) failed++, fprintf(stderr, "FAILED: %s\n", what); }
static int black(int p) { return p / 8 % 2; } /* the page: eight rows black, eight white */
static int stands_at(int from, int to, int d) { /* the glass shows the page, dragged by d */
    for (int y = from; y < to; y++) if ((fb[(y + VIEW_Y) * PITCH + 500] == BLACK) != black(y - d + 800)) return 0;
    return 1;
}
static void dragged(int lifted) { /* his finger has moved the page 100 rows up; the Mac's picture of it is not here yet */
    screen_new(), keys = KEYS_OFF, say[0] = 0;
    view_draw(0, 0, link_w, link_h);
    drag.on = 1, drag.d = -100, drag_draw();
    drag.on = !lifted, drag.left = lifted;
}

int main(void) {
    int two[2];
    sim_start();
    if (fb_open() || fonts_load() || pipe(two) || link_view(W / 8 * 8, H)) return 2;
    view = calloc(link_w / 8, link_h), tall.rows = malloc(TALL * (link_w / 8)), tall_wipe();
    link_fd = two[1], link_st = LINK_ON, have = 1, offline = 0, page.scale = 100, tall.off = 800;
    for (int y = 0; y < link_h; y++) memset(view + y * (link_w / 8), black(y + 800) ? 255 : 0, link_w / 8);
    for (int p = 0; p < TALL; p++) tall.is[p] = p, memset(tall.rows + p * (link_w / 8), black(p) ? 255 : 0, link_w / 8);

    for (int lifted = 0; lifted < 2; lifted++) {
        dragged(lifted), test(stands_at(0, H, -100), "the page goes with his finger");
        say_show("Copied"), say_show("");
        if (drag_moved()) drag_draw(); /* the next turn of the loop */
        test(stands_at(0, H, -100), lifted ? "a message goes after a swipe: no strip of another place" : "a message goes while he holds the page: no strip of another place");
    }
    dragged(1), keys_open(KEYS_ADDRESS);
    test(stands_at(0, keys_top() - VIEW_Y, 0), "a swipe, then the address line: the page above the keys is the one that new pictures are drawn into");

    keys_gone(), focus = 1, keys_sent = 0;
    web_key(&(rk_event){.type = RK_TEXT, .text = "a"}), web_key(&(rk_event){.type = RK_KEY, .key = RK_K_BACK}), web_key(&(rk_event){.type = RK_KEY, .key = RK_K_A, .mods = RK_MOD_CMD});
    test(keys_sent == 3, "the computer's keys count, as the Mac counts them");
    fprintf(stderr, "web apart: 6 checks, %d failed\n", failed);
    return failed > 0;
}
