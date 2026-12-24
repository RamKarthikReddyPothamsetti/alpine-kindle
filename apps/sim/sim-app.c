/* sim-app.c: generic Mac stand-in for any Inkwell app.
 * Compiled once per app with -DINK_APP='"books.c"' and -DINK_APP_NAME='"books"'.
 * Script lines and output match sim-term (apps/SPEC.md section 9). */
#ifndef INK_APP
#error "compile with -DINK_APP='\"name.c\"'"
#endif
#ifndef INK_APP_NAME
#define INK_APP_NAME INK_APP
#endif

#include "fake.h"
/* inkshell.h (via ui.h) defines an enum constant named INK_APP; include ui.h with INK_APP undefined first. */
#pragma push_macro("INK_APP")
#undef INK_APP
#include "ui.h"
#pragma pop_macro("INK_APP")
#define main app_main
#include INK_APP
#undef main
#undef INK_APP
#include "fake.c"

/* The "keys" script line: prints each key currently on screen (real px, both ends included). */
static void sim_app_keys(void) {
#ifdef INKKEYS_H /* an app with InkOS's keyboard: ink_kb_top is set while it is open */
    const char *name;
    for (int i = 0, b[4]; ink_kb_top && (name = inkkeys_spot(i, b)); i++) sim_out("key %s %d %d %d %d", name, b[0], b[1], b[0] + b[2] - 1, b[1] + b[3] - 1);
#elif defined UI_H
#ifdef NEXTRA
    if (!show_kb) return;
    for (int i = 0; i < NEXTRA; i++) {
        rect r = extra_r[i];
        sim_out("key %s %d %d %d %d", extra_def[i].label, r.x, r.y + ink_off, r.x + r.w - 1, r.y + ink_off + r.h - 1);
    }
#else
    /* The keyboard's ground (keydots.h): every fourth dot of every fourth row is black. */
    int ground = 0;
    if (!kb_nkeys || !fb || KB_TOP < 22) return;
    for (int j = KB_TOP - 22; j < KB_TOP - 18; j++) { int dots = 0; for (int i = 0; i < 64; i++) dots += fb[j * PITCH + i] == 0; ground += dots == 16; }
    if (ground != 1) return;
#endif
    for (int i = 0; i < kb_nkeys; i++) {
        key *k = &kb_keys[i];
        sim_out("key %s %d %d %d %d", k->code == K_SPACE ? "space" : k->label, k->r.x, k->r.y + ink_off,
                k->r.x + k->r.w - 1, k->r.y + ink_off + k->r.h - 1);
    }
#endif
}

static int sim_call_main_0(int (*fn)(void), int argc, char **argv) { (void)argc; (void)argv; return fn(); }
static int sim_call_main_2(int (*fn)(int, char **), int argc, char **argv) { return fn(argc, argv); }

int main(int argc, char **argv) {
    (void)INK_APP_NAME;
    sim_keys = sim_app_keys;
    sim_start();
#ifdef INKKEYS_H /* its word list is read by InkOS's own files, which do not know SIM_ROOT */
    char words[PATH_MAX];
    if (getenv("SIM_ROOT")) snprintf(words, sizeof words, "%s/root/apps", getenv("SIM_ROOT")), setenv("INK_WORDS", words, 0);
#endif
    int rc = _Generic(&app_main,
        int (*)(void): sim_call_main_0,
        int (*)(int, char **): sim_call_main_2
    )(&app_main, argc, argv);
    sim_exit(rc);
}
