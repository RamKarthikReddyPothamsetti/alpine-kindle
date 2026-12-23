/* shot LOOK OUT.pgm [screen]: the scene, or a whole screen (a list, the panel over it) as he would see it. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "scene.h"
static uint8_t px[SCENE_W * SCENE_H];
int main(int argc, char **argv) {
    if (argc < 3 || kit_open(FONTS)) return 1;
    int what = argc > 3 ? atoi(argv[3]) : 0, h = what ? 1448 : SCENE_H;
    paper p = {px, SCENE_W, h, SCENE_W, {0, 0, SCENE_W, h}};
    kit_use(atoi(argv[1]));
    if (!what) scene(&p);
    else {
        static const kit_row r[] = {{.name = "Kindle ideas", .second = "Pages should open in one tap, not in three. Ask the Mac for the big pictures, draw the small ones here", .right = "22 Dec"},
            {.name = "Groceries", .second = "Milk, bread, coffee, apples", .right = "22 Dec"}, {.name = "Back to campus", .second = "Pack the charger and the spare cable.", .right = "21 Dec"},
            {.name = "Reading list", .second = "Three Easy Pieces, chapter 5 to 9", .right = "16 Dec"}, {.name = "Untitled", .second = "fork() returns twice. Once in each.", .right = "14 Dec", .last = 1}};
        kit_ground(&p, p.clip, 0), kit_header(&p, &(kit_head){.title = "Notes", .tool = {"+ New note"}});
        for (int i = 0; i < 5; i++) kit_row_draw(&p, 220 + 184 * i, 0, &r[i]);
        if (what == 2) kit_panel_draw(&p, &scene_panel);
        if (what == 3) kit_ground(&p, (box){0, 220, SCENE_W, h}, 0), kit_empty(&p, (box){0, KIT.header, SCENE_W, 500}, "No books yet. Send a PDF or an EPUB from your computer.", 944), kit_waits(&p, (box){0, 1140, SCENE_W, 200}, "Searching ...");
    }
    FILE *f = fopen(argv[2], "wb");
    if (!f) return 1;
    fprintf(f, "P5\n%d %d\n255\n", SCENE_W, h), fwrite(px, SCENE_W, (size_t)h, f);
    return fclose(f);
}
