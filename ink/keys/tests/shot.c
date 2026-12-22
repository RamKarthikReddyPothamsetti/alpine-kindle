/* shot.c: pictures of the keyboard to look at. ./shot DIR FONTS OUT: writes OUT-1.pgm ... */
#include "field.h"
static void shot(keys *k, const char *out, int n) {
    static uint8_t px[1088 * PAGE_H];
    paper p = {px, PAGE_W, PAGE_H, 1088, {0, 0, PAGE_W, PAGE_H}};
    char name[300];
    memset(px, kit_now()->board, sizeof px), keys_again(k), keys_draw(k, &p);
    snprintf(name, sizeof name, "%s-%d.pgm", out, n);
    FILE *f = fopen(name, "wb");
    if (!f) exit(1);
    fprintf(f, "P5\n%d %d\n255\n", PAGE_W, PAGE_H - QUICK_Y + 20);
    for (int y = QUICK_Y - 20; y < PAGE_H; y++) fwrite(px + y * 1088, 1, PAGE_W, f);
    fclose(f);
}
static void type(field *f, const char *s) {
    for (; *s; s++) for (int i = 0; i < f->k->map.n; i++) if (f->k->map.k[i].code == *s) {
        box b = f->k->map.k[i].b;
        double t = f->now + 200;
        field_raw(f, t, 0, 1, b.x + b.w / 2, b.y + b.h / 2 + 8), field_raw(f, t + 80, 0, 0, b.x + b.w / 2, b.y + b.h / 2 + 8);
        break;
    }
}
int main(int c, char **v) {
    static keys k; static field f;
    if (c < 4 || !keys_open(&k, v[1])) return 2;
    kit_open(v[2]), f.now = 1000;
    field_new(&f, &k, KEYS_PROSE, ""), shot(&k, v[3], 1);
    type(&f, "tomoro"), shot(&k, v[3], 2);
    type(&f, "ww "), field_new(&f, &k, KEYS_PROSE, ""), type(&f, "teh"), field_raw(&f, f.now + 100, 0, 1, 500, 1270), shot(&k, v[3], 3), field_raw(&f, f.now + 200, 0, 0, 500, 1270);
    field_new(&f, &k, KEYS_TERMINAL, ""), k.out = (key_out[8]){{0}}, k.outs = 0, keys_press(&k, C_PAGE, 0, 0, 0, 0), keys_press(&k, C_CTRL, 0, 0, 0, 0), kit_use(KIT_DARK), shot(&k, v[3], 4), kit_use(KIT_DAY);
    field_new(&f, &k, KEYS_ADDRESS, ""), k.out = (key_out[8]){{0}}, k.outs = 0, keys_press(&k, C_PAGE, 0, 0, 0, 0), keys_press(&k, C_MORE, 0, 0, 0, 0), shot(&k, v[3], 5);
    k.use.by = 0, k.words.dirty = 0, keys_close(&k);
}
