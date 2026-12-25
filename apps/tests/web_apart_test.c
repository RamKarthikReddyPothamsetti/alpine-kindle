/* web.c on the pretend screen, without a Mac and without a port: what stands on the glass while the page is dragged, which keys are counted, and films on a dark page. From apps/, after ./build.sh simapp web:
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

/* What he sees at a place of the view: 0 black, 255 white. */
static int seen(int x, int y) { return sim_disp[(y + ink_off) * SIM_PITCH + x] ^ (sim_inv_get(x, y + ink_off) ? 255 : 0); }
static void says(const char *s) { char t[100]; snprintf(t, sizeof t, "%s", s), mac_says(t); }
static const rect at = {0, 400, 640, 360};
/* A picture of the page: all white; the film black: on a dark page that is a light one, turned beforehand by the Mac. */
static void picture(int film) {
    link_pic.n = 1, link_pic.x = link_pic.y = 0, link_pic.w = link_w, link_pic.h = link_h;
    memset(link_dots, 0, link_w / 8 * link_h);
    for (int y = at.y; y < at.y + at.h; y++) memset(link_dots + y * (link_w / 8), film ? 255 : 0, at.w / 8);
    frame_show();
}
/* Dark mode: a film stands at `at` and has just ended there. */
static void film_ended(void) {
    screen_new(), sh_up = 0, vid.w = eye.w = kept.w = 0, keys = KEYS_OFF, focus = 0;
    says("eye 0 400 640 360"), says("live 0 400 640 360"), picture(1);
}
static void films(void) {
    sh_dark = 1;
    film_ended(), says("live 0 0 0 0"), picture(1);
    test(seen(900, 100) == 0 && seen(100, 500) == 255, "a film that has ended keeps its true tones on a dark page");
    says("clean 0 400 640 360"), clean_show(), test(seen(100, 500) == 255, "also after its clean refresh");
    drag.on = 1, drag.d = 0, memset(tall.rows, 0, TALL * (link_w / 8));
    for (int y = at.y; y < at.y + at.h; y++) memset(tall.rows + ((y + tall.off) & (TALL - 1)) * (link_w / 8), 255, at.w / 8);
    for (int y = 0; y < link_h; y++) tall.is[(y + tall.off) & (TALL - 1)] = y + tall.off;
    drag.d = -40, drag_draw(), test(seen(100, at.y - 20) == 255 && seen(100, at.y + at.h - 20) == 0, "and while his finger takes it along"), memset(&drag, 0, sizeof drag);
    picture(0), test(seen(100, 500) == 0, "where the film was the page is dark");

    film_ended(), sh_up = SH_PANEL, sh_top = 40, sh_bottom = 539, sheet_turn();
    for (int y = at.y; y < at.y + at.h; y++) memset(fb + (y + VIEW_Y) * PITCH, WHITE, at.w); /* the film's own last dots, light */
    sh_up = 0, ink_send(ink_base(), ink_real_h - 1, WF_GC16, 1, 0), test(seen(100, 500) == 0, "(the shell turns them)"), sheet_turn();
    test(seen(100, 500) == 255 && seen(900, 100) == 0, "a sheet over a film has gone: the film has its true tones again");

    film_ended(), kept = vid;
    for (int y = at.y; y < at.y + at.h; y++) memset(fb + (y + VIEW_Y) * PITCH, WHITE, at.w);
    ink_dark_off_for_this(1), refresh(at.x, at.y + VIEW_Y, at.w, at.h, WF_A2, 0, 0), ink_dark_off_for_this(0);
    view_refresh(0, 0, W, H, WF_A2, 0), test(seen(100, 500) == 255, "the page leaves a film's own dots alone"), kept.w = 0;
    sh_dark = 0;

    /* The page's end is 100 rows away, and his finger wants 400: the film goes as far as the page. */
    film_ended(), page.scale = 100, drag.on = drag.told = 1, drag.shown = 0, drag.d = -400, vid_moved = moved_n;
    tall.paged = 1, tall.off = 800, ah.ok = 1, ah.f = 0, ah.l = 800 + link_h + 100, tall.is[(ah.l + 8) & (TALL - 1)] = -1;
    int most = tall_ends(-400);
    drag_up(-400, 0), test(most == -200 && vid.y == at.y + most, "at the page's end the film's box goes no further than the page");
    memset(&drag, 0, sizeof drag), coast_stop(&run.c), ah.ok = tall.paged = 0;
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
    films();
    sh_dark = 1, turn_tell(), sh_dark = 0;
    static char told[1 << 16];
    test(read(two[0], told, sizeof told - 1) > 0 && strstr(told, "\ndark 1\n"), "the Mac is told that the page is dark");
    fprintf(stderr, "web apart: 17 checks, %d failed\n", failed);
    return failed > 0;
}
