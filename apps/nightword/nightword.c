/* Nightword: our own screen while the Kindle restarts or powers off (SPEC.md section 0, nos. 91 and 102). own-init runs
 * it at the end instead of Inkwell's splash: "/root/desk/nightword WORDS". The night house with the date, the words above it in
 * our handwriting, one flash, done. If it cannot draw it ends with 1 and own-init falls back to Inkwell's splash. */
#include "ui.h"
#include "hand.h"
#include "handui.h"

int main(int argc, char **argv) {
    const char *words = argc > 1 && argv[1][0] ? argv[1] : "restarting";
    if (fb_open() || fonts_load()) return 1;
    ink_whole();
    if (!ink_house()) return 1;
    sh_pen(7);
    hand_write(words, W / 2, 250, 3.4f, 1, 0);
    int was_off = sh_dark_off;
    sh_dark_off = 1; /* the night picture is never inverted */
    ink_send(0, ink_real_h - 1, WF_GC16, 1, 1);
    sh_dark_off = was_off;
#ifdef INK_APP /* the Mac's stand-in only: stay until the script ends, so it can take a picture */
    if (getenv("SPLASH_HOLD")) { input_open(); for (;;) input_wait(-1); }
#endif
    return 0;
}
