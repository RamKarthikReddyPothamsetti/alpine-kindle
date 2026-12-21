/* sim-term: Inkwell's Terminal, with our keyboard, scrollback, space-bar slide and top bar patches, run on the fake
 * Kindle (apps/SPEC.md section 9, apps/SPEC-space.md section 3). The shell is the script: "out TEXT" is what it
 * prints; what the Terminal types goes to stderr (and with SIM_PTY set, to stdout as "pty HEX").
 *   sim-term < script
 * With INK_SESSION_DIR=FOLDER it is front and session, as on the Kindle (apps/SPEC-session.md); without it there is no
 * /run here, so it runs as one process. fake.c says what SIM_SHELL and SIM_LOG do. */
#include "fake.h"
#define main term_main
#include "term.c"
#undef main
#include "fake.c"

/* The "keys" line: one "key NAME LEFT TOP RIGHT BOTTOM" per key on screen, real px, both ends included. The extra
 * keys' row first, then the keyboard; the space bar is "space". Nothing while the keys are hidden. */
static void sim_term_keys(void) {
    if (!show_kb) return;
    for (int i = 0; i < NEXTRA; i++) {
        rect r = extra_r[i];
        sim_out("key %s %d %d %d %d", extra_def[i].label, r.x, r.y + ink_off, r.x + r.w - 1, r.y + ink_off + r.h - 1);
    }
    for (int i = 0; i < kb_nkeys; i++) {
        key *k = &kb_keys[i];
        sim_out("key %s %d %d %d %d", k->code == K_SPACE ? "space" : k->label, k->r.x, k->r.y + ink_off, k->r.x + k->r.w - 1,
                k->r.y + ink_off + k->r.h - 1);
    }
}

int main(void) {
    sim_keys = sim_term_keys;
    sim_session = 1;
    sim_start();
    sim_exit(term_main());
}
