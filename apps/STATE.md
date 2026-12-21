# State at the freeze (20 Dec 2026)

The tree builds. No file is half-edited. Job 1 is done. Job 2 (SPEC-v3) has not started: no v3 code exists. Job 3 has not started.
Originals from before Job 1: (a scratch folder)  (sim.orig, desk.orig, inkshell.h, eink.patch, shell.h).

## Job 1: apps/REVIEW-neon.md, each finding
Reproductions: apps/selftest_review.py. These tests are SELF-WRITTEN. Before the fixes 17 of 24 checks failed; after them: "24 checks, 0 failed (self-written)".
1. Real. After a sleep, a pending "Sure?" drew the panel's buttons over the app. Fix: desk/shell.h sh_sleep() now clears sh_armed.
2. Real. A second finger opened the panel, moved the slider, or mixed its place into the first finger's tap. A lost lift also opened the panel.
   Fix in apps/inkshell.h: the code reads ABS_MT_SLOT (ink_slot, ink_own), follows the first finger and ignores other slots.
   A new tracking id while a finger is down counts as a lost lift: the old finger lifts first. Not worse than upstream, which ignores slots.
   To show this, the stand-in got one extra script line, `slot N` (apps/sim/fake.c), and the shim got ABS_MT_SLOT and SYN_DROPPED.
   Edge case, not handled: a new finger in a different slot that sends no place gets the old slot's place.
3. Real. sim_poll looped for ever when called with timeout 0. Fix: apps/sim/fake.c sim_poll returns when timeout == 0.
4. Real, but no current caller reads errno after poll(). ink_poll now restores poll's errno after sh_tick() (apps/inkshell.h).
   Shown with a harness that runs the Kindle's own device code.
5. Real, but no current Terminal path reaches it: input_drain() dropped the panel's slider finger.
   Fix: apps/eink.patch input_drain() keeps t_down when ink_keeps_finger() (fate INK_PANEL); the function is in inkshell.h.
6. Real: a Sleep tap whose landing and lift came in one read lost touch_save(). Fix: ink_rest() in inkshell.h follows the place
   in the rest of the read and saves at the lift.
7. Not a bug today: no upstream source uses `poll` except as a call (grep). The function-like macro is applied anyway, as asked.
   All 11 src/ui/*.c compile for ARM with it.
Unsure point 1 (bar corner `i+j < corner[j]`): design/retro/ui.js desk() uses the same formula. test_shell.py compares bar rows 0..39
   with the design dot for dot, and those checks pass. No change.
Extra stand-in fix: fake.c refused any path under /var/, and the new test_shell.py puts its shell folder in a macOS temp dir
   (/var/folders/...). A path under INK_SHELL_DIR is now always the Mac's. Before this fix, 125 checks failed.

## Last test lines (after Job 1)
- apps/tests/test_shell.py (already rewritten for v3 by the other agent): "291 checks, 3 failed". All 3 are v3 zone checks
  (x 714/715, SPLIT 715). They fail because Job 2 is not done, not because of Job 1.
- apps/tests/test_space.py: "290 checks, 0 failed".
- desk: test_logic "all passed"; test_v2.c "all passed (104)"; sim_test.py "all passed"; test_v2.py "all passed (174)".
- apps/tests/test_glance.py: not run (the v3 code does not exist yet).
- ARM builds after Job 1, both without warnings: desk/out/desk 92728 bytes, apps/out/term 161568 bytes.
  apps/out/term was built before the fake.c /var fix. fake.c is not part of the ARM build.

## Job 2 (desk/SPEC-v3.md): not started. Planned design, no code written
- shell.h: SH_SPLIT 715. sh_load stores the folder. The glance size is checked at landing; "glance: no picture" is logged once a landing.
  The file is read again when the sheet opens. New state: sh_sheet (N rows) and sh_open() = panel or sheet.
  sh_landing returns 0 = the host's, 1 = taken/swallowed, 2 = held. A held landing in the bar is never given back as a tap.
  New signature: sh_host_closed(when, top, bottom). Every landing while the sheet is open closes it. sh_sleep also closes the sheet.
- inkshell.h: sh_panel_up() becomes sh_open() everywhere. ink_land uses sh_landing's result (no own bar-half rule).
  The whole app area goes into the copy before any opening. sh_host_closed refreshes top..bottom, or 40..1447 if the app asked.
- desk.c: sh_open() in too_early() and the Home switch. The guard after opening also counts for the sheet.
  The checks in desk tests that swipe at grid x 268..357 must move to grid x >= 358 (list not yet made).

## Not verified
- Nothing ran on the Kindle. Whether the PW3 panel sends ABS_MT_SLOT is not checked; with no slot records the behaviour is unchanged (F2f).
- The selftest was written by the same agent as the fixes.
