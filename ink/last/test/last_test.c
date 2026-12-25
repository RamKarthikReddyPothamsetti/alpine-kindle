/* The page comes onto the glass as it was drawn, both ways to hold the Kindle. */
#include "../../glass/glass_inside.h"
#include <stdio.h>
#include <string.h>
enum { W = GLASS_W, H = GLASS_H };
void last_picture(const glass_out *, const uint8_t *, int);
static uint8_t on[H][W], file[W / 8 * H];
static void row(void *me, int x, int y, int w, const uint8_t *codes) { (void)me; memcpy(on[y] + x, codes, (size_t)w); }
static int bad;
static void ok(int good, const char *what) { printf("%s %s\n", good ? "ok  " : "FAIL", what), bad += !good; }
int main(int argc, char **argv) {
    glass_out o = {.row = row};
    file[0] = 0x80; /* only the first dot of the page is black */
    last_picture(&o, file, 0), ok(on[0][0] == 0 && on[0][1] == 255 && on[H - 1][W - 1] == 255, "upright: the first dot is the glass's top left corner");
    last_picture(&o, file, 1), ok(on[0][W - 1] == 0 && on[0][0] == 255 && on[1][W - 1] == 255, "on its side: it is the top right corner");
    file[0] = 0x40, last_picture(&o, file, 1), ok(on[1][W - 1] == 0, "on its side: the next dot lies below it");
    if (argc > 1) { FILE *f = fopen(argv[1], "r"); if (f && fread(file, 1, sizeof file, f) == sizeof file) last_picture(&o, file, !!strstr(argv[1], "wide")); if (f) fclose(f); f = fopen(argv[2], "w"); fprintf(f, "P5 %d %d 255\n", W, H), fwrite(on, 1, sizeof on, f), fclose(f); }
    printf("%d failed\n", bad);
    return !!bad;
}
