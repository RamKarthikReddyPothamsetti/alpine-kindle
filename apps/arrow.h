/* arrow.h: the Mac's mouse pointer as dots (apps/SPEC-mackeys.md 3.3): an old-Mac arrow, 24 x 36 px, black with a white edge, every
 * dot of its 12 x 18 grid 2 x 2 px. ptr_bm[y][x]: 0 nothing, 1 white, 2 black. The tip is at PTR_TIP, PTR_TIP.
 * Shared by apps/inkshell.h and desk/desk.c. */
#ifndef ARROW_H
#define ARROW_H
enum { PTR_W = 24, PTR_H = 36, PTR_TIP = 2 };
static const char *const ptr_body[16] = {"#", "##", "###", "####", "#####", "######", "#######", "########", "#########", "##########",
                                         "######", "###.###", "##..###", "#...###", "....###", ".....##"};
static unsigned char ptr_bm[PTR_H][PTR_W]; /* 0 nothing, 1 white, 2 black */
static void ptr_make(void) {
    static int done;
    int body[18][12] = {{0}};
    if (done) return;
    done = 1;
    for (int j = 0; j < 16; j++)
        for (int i = 0; ptr_body[j][i]; i++) body[j + 1][i + 1] = ptr_body[j][i] == '#';
    for (int j = 0; j < 18; j++)
        for (int i = 0; i < 12; i++) {
            int v = body[j][i] ? 2 : 0;
            for (int dj = -1; dj <= 1 && !v; dj++)
                for (int di = -1; di <= 1; di++)
                    if (j + dj >= 0 && j + dj < 18 && i + di >= 0 && i + di < 12 && body[j + dj][i + di]) v = 1;
            for (int dj = 0; dj < 2; dj++)
                for (int di = 0; di < 2; di++) ptr_bm[2 * j + dj][2 * i + di] = (unsigned char)v;
        }
}
#endif
