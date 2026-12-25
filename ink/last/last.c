/* last WORDS: the last thing on the glass, when InkOS has ended and the Kindle restarts or shuts down. own-init calls it; it is installed as /root/desk/nightword, the name own-init knows.
 * The pictures are finished ones (design/inkos/home/src/last.js, last.sh): no letters, no house to put together, so that nothing can go wrong here at the end. It ends with 1 when it cannot
 * show one, and own-init shows Inkwell's instead.
 * Shut down: the light has a driver of its own in the power chip and would stay on while all else is off. What he chose is kept in /mnt/us/linux/light, and the next start sets it again. */
#include "../glass/glass_inside.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
enum { W = GLASS_W, H = GLASS_H, BYTES = W / 8 * H, GC16 = 2 };

/* The page, or the page on its side: its top is the glass's right edge. A dot of the file that is 1 is black. */
void last_picture(const glass_out *o, const uint8_t *file, int wide) {
    static uint8_t row[W];
    for (int y = 0; y < H; y++) {
        for (int x = 0; x < W; x++) {
            long at = wide ? (long)(W - 1 - x) * H + y : (long)y * W + x;
            row[x] = file[at >> 3] >> (7 - (at & 7)) & 1 ? 0 : 255;
        }
        o->row(o->me, 0, y, W, row);
    }
}
#ifndef LAST_TEST
static int is_there(const char *name) { return !access(name, F_OK); }
int main(int argc, char **argv) {
    static uint8_t file[BYTES + 1];
    static glass_fb fb;
    glass_out out;
    const char *words = argc > 1 ? argv[1] : "", *from = getenv("LAST_FROM"), *what = strstr(words, "Kindle UI") ? "stock" : strstr(words, "shut") ? "shutdown" : "restarting";
    const int wide = is_there("/root/chalk/places/.sideways");
    char name[300];
    snprintf(name, sizeof name, "%s/%s%s.bin", from ? from : "/root/chalk/last", what, wide ? "-wide" : "");
    FILE *f = fopen(name, "r");
    if (!f) return 1;
    size_t n = fread(file, 1, sizeof file, f);
    fclose(f);
    if (n != BYTES || glass_fb_open(&fb, &out)) return 1;
    last_picture(&out, file, wide);
    static glass g;
    glass_warm(&g, glass_fb_degrees()); /* the same rule as everywhere */
    unsigned sent = out.send(out.me, (box){0, 0, W, H}, GC16, 1, g.warm);
    if (!sent) return 1;
    out.done(out.me, sent);
    if (!strcmp(what, "shutdown") && (f = fopen("/sys/class/backlight/max77696-bl/brightness", "w"))) fputs("0", f), fclose(f);
    return 0;
}
#endif
