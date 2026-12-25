/* moves.c: the twelve moves that were drawn for him on 25 Dec 2026 (crab.c here; the five he picked are ink/crab/crab.c), side by side, picture after picture (PGM on stdout), to choose from. Built by sheet.sh. */
#include "crab.h"
#include <stdio.h>
enum { COLS = 4, ROWS = 3, CELL_W = 480, CELL_H = 440, W = COLS * CELL_W, H = ROWS * CELL_H, FLOOR = 330, PICTURES = 48 };

int main(int argc, char **argv) {
    static const char *const name[COLS * ROWS] = {"1  Waves", "2  Walks", "3  Dances", "4  Hops", "5  Sleeps", "6  Disco", "7  Juggles", "8  Lifts", "9  Party", "10  Hides", "11  Searches", "12  Types"};
    static uint8_t px[W * H];
    if (argc < 2 || kit_open(argv[1])) return 1;
    kit_use(argc > 2 ? KIT_DARK : KIT_DAY);
    for (int f = 0; f < PICTURES; f++) {
        paper p = {px, W, H, W, {0, 0, W, H}};
        kit_ground(&p, p.clip, 0);
        for (int i = 0; i < COLS * ROWS; i++) {
            const float x = (i % COLS + .5f) * CELL_W, y = (float)(i / COLS * CELL_H + FLOOR);
            p.clip = (box){i % COLS * CELL_W, i / COLS * CELL_H, CELL_W, CELL_H};
            kit_pen k = kit_take(&p, 1105);
            kit_lines(&k, KIT_P({x - 200, y + 3}, {x + 200, y + 3}), 4, .6f, 1);
            crab_draw(&p, i, f % crab_pictures(i), (int)x, (int)y, 1.12f);
            kit_title(&p, name[i], x, y + 62, 34, CELL_W - 40, KIT_MIDDLE);
        }
        printf("P5 %d %d 255\n", W, H), fwrite(px, 1, sizeof px, stdout);
    }
    return 0;
}
