/* Mac preview of the terminal screen. Includes term.c unchanged (its main is
 * renamed) and draws into a memory buffer instead of /dev/fb0, then writes a
 * PGM picture and prints the layout numbers the code computed.
 *   preview <out.pgm> <keys shown: 0|1> <font dir>
 * Built by ../build.sh against the upstream copy and the patched copy. */
#define main term_main
#include "term.c"
#undef main

static void load(font *f, const char *dir) {
    char path[512];
    snprintf(path, sizeof path, "%s/%s", dir, f->file);
    int fd = open(path, O_RDONLY);
    struct stat st;
    if (fd < 0 || fstat(fd, &st)) { fprintf(stderr, "no font %s\n", path); exit(1); }
    void *m = mmap(0, st.st_size, PROT_READ, MAP_PRIVATE, fd, 0);
    if (m == MAP_FAILED || !stbtt_InitFont(&f->info, m, 0)) { fprintf(stderr, "bad font %s\n", path); exit(1); }
    f->loaded = 1;
}

int main(int argc, char **argv) {
    if (argc != 4) { fprintf(stderr, "usage: preview out.pgm 0|1 fontdir\n"); return 2; }
    W = 1072; H = 1448; PITCH = W; /* believed PW3 panel size; on the Kindle it comes from the frame buffer */
    fb = calloc((size_t)PITCH, H);
    load(&f_ui, argv[3]); load(&f_ui_bold, argv[3]); load(&f_mono, argv[3]); load(&f_serif_bold, argv[3]);
    show_kb = atoi(argv[2]);
    kb_enter_label = "enter";
    set_geometry();
    reset_term();
    say("\033[1mInkwell terminal\033[0m\r\n"
        "ssh you@192.168.15.201 reaches the computer on the USB cable.\r\n\r\n");
    say("~ # uname -m\r\narmv7l\r\n~ # ls /\r\nbin   dev  home  media  opt   root  sbin  sys  usr\r\n"
        "boot  etc  lib   mnt    proc  run   srv   tmp  var\r\n~ # ");
    draw_all();

    FILE *o = fopen(argv[1], "wb");
    if (!o) return 1;
    fprintf(o, "P5\n%d %d\n255\n", W, H);
    for (int y = 0; y < H; y++) fwrite(fb + y * PITCH, 1, W, o);
    fclose(o);

    kb_layout();
    int last = 0;
    for (int i = 0; i < kb_nkeys; i++) if (kb_keys[i].r.y + kb_keys[i].r.h > last) last = kb_keys[i].r.y + kb_keys[i].r.h;
    printf("screen %dx%d  keys shown %d\n", W, H, show_kb);
    printf("cw %d  lh %d  term_y %d  cols %d  rows %d  text bottom %d\n", cw, lh, term_y, cols, rows, term_y + rows * lh);
    printf("KB_KEY_H %d  KB_GAP %d  KB_TOP %d  keyboard grey from %d  last key bottom %d  key w %d\n",
           KB_KEY_H, KB_GAP, KB_TOP, KB_TOP - 22, last, kb_keys[0].r.w);
    printf("EXTRA_H %d  extra_y %d  extra key %dx%d at y %d\n", EXTRA_H, extra_y(), extra_r[0].w, extra_r[0].h, extra_r[0].y);
    printf("keyboard area (extra row + keys) %d px = %.1f%% of height\n", H - extra_y(), 100.0 * (H - extra_y()) / H);
    printf("Hide keys button x %d y %d w %d h %d\n", kb_btn.x, kb_btn.y, kb_btn.w, kb_btn.h);
    return 0;
}
