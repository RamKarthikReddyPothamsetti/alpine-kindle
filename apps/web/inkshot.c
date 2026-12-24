/* inkshot.c: InkOS's keyboard as InkOS's own code puts it on the display: ink/keys, ink/kit, ink/glass. selftest_inkkeys.py compares Web's with it.
 *   inkshot WORD_DIR KIND [x,y ...] [+x,y] > picture.pgm     KIND as in ink/keys/keys.h; taps one after the other; "+": this finger stays down */
#include "../../ink/keys/tests/field.h"
#include "../../ink/glass/glass.h"

static uint8_t shown[GLASS_H][GLASS_W];
static double clock_ms = 1;
static void row(void *me, int x, int y, int w, const uint8_t *codes) { (void)me; memcpy(&shown[y][x], codes, (size_t)w); }
static unsigned send(void *me, box b, int mode, int full, int told) { static unsigned n; (void)me, (void)b, (void)mode, (void)full, (void)told; return ++n; }
static void taken(void *me, unsigned marker) { (void)me, (void)marker; }
static double now(void *me) { (void)me; return clock_ms; }

int main(int c, char **v) {
    static keys k; static field f; static glass g;
    static uint8_t page[PAGE_H][PAGE_W];
    int x, y;
    if (c < 3) return 2;
    keys_open(&k, v[1]), f.now = 1000, field_new(&f, &k, atoi(v[2]), "");
    for (int i = 3; i < c; i++) {
        if (sscanf(v[i] + (*v[i] == '+'), "%d,%d", &x, &y) != 2) return 2;
        field_raw(&f, f.now + 200, 0, 1, x, y);
        if (*v[i] != '+') field_raw(&f, f.now + 80, 0, 0, x, y);
    }
    paper p = {page[0], PAGE_W, PAGE_H, PAGE_W, {0, QUICK_Y, PAGE_W, PAGE_H - QUICK_Y}};
    memset(page, 255, sizeof page), keys_draw(&k, &p);
    glass_open(&g, &(glass_out){0, row, send, taken, now, taken}, 0);
    glass_show(&g, page[0], PAGE_W, (box){0, 0, PAGE_W, PAGE_H}, LOOK_TEXT, 0);
    for (; glass_next(&g) < 1e17 && clock_ms < 60000; clock_ms += 5) glass_turn(&g);
    printf("P5\n%d %d\n255\n", GLASS_W, GLASS_H);
    fwrite(shown, 1, sizeof shown, stdout);
    return 0;
}
