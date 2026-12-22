/* bench FONTS: how long things take. Only computes and prints; draws into its own memory. */
#include <stdio.h>
#include <string.h>
#include <time.h>
#include "scene.h"
enum { STRIDE = 1088, H = 1448, TIMES = 15 };
static uint8_t px[STRIDE * H], page[STRIDE * H];
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static void list(paper *p) {
    kit_ground(p, p->clip, 0), kit_header(p, &scene_head);
    for (int i = 0; i < 7; i++) { kit_row r = scene_rows[i % 2]; r.marked = 0, kit_row_draw(p, 220 + 184 * i, 0, &r); }
}
static void text(paper *p) {
    static const char *const l[] = {"Electronic paper does not glow. It is made of tiny capsules, and in", "each of them black and white grains change places when a voltage", "asks them to. Once they have moved they stay, without any power."};
    kit_fill(p, p->clip, 255);
    for (int i = 0; i < 24; i++) kit_text(p, KIT_PLAIN, 34, 56, 40 + 58 * i, l[i % 3], 0);
}
static void ground(paper *p) { kit_ground(p, p->clip, 0); }
static void header(paper *p) { kit_header(p, &scene_head); }
static void panel(paper *p) { kit_panel_draw(p, &scene_panel); }
static void menu(paper *p) { kit_menu m = scene_menu; m.thing.y = 400; kit_menu_draw(p, &m); }
static void blur(paper *p) { memcpy(px, page, sizeof px), kit_soften(p); }
static void copy(paper *p) { (void)p, memcpy(px, page, sizeof px); }
static void take(const char *what, void (*draw)(paper *)) {
    paper p = {px, 1072, H, STRIDE, {0, 0, 1072, H}};
    double t[TIMES], first = 0;
    for (int i = 0; i < TIMES; i++) {
        double a = now();
        draw(&p), t[i] = now() - a;
        if (!i) first = t[0];
        for (int j = i; j && t[j - 1] > t[j]; j--) { double x = t[j]; t[j] = t[j - 1], t[j - 1] = x; }
    }
    printf("%-22s %6.1f ms (first time %.1f)\n", what, t[TIMES / 2], first);
}
int main(int argc, char **argv) {
    double a = now();
    if (argc < 2 || kit_open(argv[1])) return 1;
    printf("open                   %6.1f ms\n", now() - a);
    for (int look = 0; look < 2; look++) {
        kit_use(look), printf("--- %s\n", kit_now()->name);
        take("a page of text", text), take("a full list page", list), memcpy(page, px, sizeof px), take("ground alone", ground), take("header alone", header), take("panel", panel), take("menu", menu), take("copy a page", copy), take("copy and blur", blur);
    }
    int n;
    printf("store: %zu bytes, ", kit_kept(&n)), printf("%d letters\n", n);
    return 0;
}
