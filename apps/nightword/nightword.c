/* Nightword: our own screen while the Kindle restarts or shuts down (SPEC.md section 0, nos. 91 and 102). own-init runs
 * it at the end instead of Inkwell's splash: "/root/desk/nightword WORDS". The night house with the date, the words above it in
 * our handwriting, one flash, done. If it cannot draw it ends with 1 and own-init falls back to Inkwell's splash. */
#include "ui.h"
#include "hand.h"
#include "handui.h"
#include <stdio.h>
#include <unistd.h>

int main(int argc, char **argv) {
    const char *words = argc > 1 && argv[1][0] ? argv[1] : "restarting";
    if (!strcmp(words, "shut down") || !strcmp(words, "powered off")) words = "shutting down"; /* his word (SPEC.md 356); an own-init from before says it in the old way */
    if (fb_open() || fonts_load()) return 1;
    ink_whole();
    if (!ink_house()) return 1;
    sh_pen(7);
    hand_write(words, W / 2, 250, 3.4f, 1, 0);
    int was_off = sh_dark_off;
    sh_dark_off = 1; /* the night picture is never inverted */
    ink_send(0, ink_real_h - 1, WF_GC16, 1, 1);
    sh_dark_off = was_off;
#ifndef INK_APP
    if (!strcmp(words, "shutting down")) { /* the light has a driver of its own in the power chip and would stay on while all else is off (his, 25 Dec 2026). What he chose is kept in /mnt/us/linux/light and comes back at the start */
        usleep(900 * 1000);
        FILE *f = fopen("/sys/class/backlight/max77696-bl/brightness", "w");
        if (f) fputs("0", f), fclose(f);
    }
#endif
#ifdef INK_APP /* the Mac's stand-in only: stay until the script ends, so it can take a picture */
    if (getenv("SPLASH_HOLD")) { input_open(); for (;;) input_wait(-1); }
#endif
    return 0;
}
