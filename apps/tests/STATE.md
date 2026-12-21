# Tests of stage 1A: present state (20 Dec 2026)

Contracts: desk/SPEC-1A.md (version of 09:12, with its list of changes), apps/SPEC-keys.md (section 2 of 09:40: taps), and below them desk/SPEC-v3.md,
apps/SPEC.md, apps/SPEC-space.md, desk/SPEC-v2.md. Written from the contracts only; desk/shell.h, apps/inkshell.h, the
patches, apps/slide.h and desk.c were not read.

## Run
- `apps/tests/run_all.sh [FOLDER]`: freezes a copy of apps/ and desk/ (of FOLDER, for example work/keys), builds once
  (the Terminal also with KEY_H=88), runs all suites and the authors' self-tests side by side (about 27 s), one line per suite, exit 1 if one failed. Logs in a temporary folder it prints.
- One suite alone: `python3 apps/tests/test_X.py [names]`, `desk/test_v2.py`, `desk/sim_test.py`. `--part K/N` for
  test_space and test_gestures. A failed check prints expected, got and a command that repeats the run.
- common.py: paths (CODE_ROOT, SIM_DIR, DESK_SIM, ALPINE_WORK, SHOT_FINGERS), PNG decoder, letters, references.
- References: apps/tests/ref/r-*.bit, named by query and by a hash of the design's files, so a changed design is drawn again.
  No longer used, not deleted: ref/shell-*.bit, desk/ref/v2t-*.bit and everything in apps/tests/work/.

## What each suite covers
- test_shell.py (292): as before. Changed: bar taps at x >= 160 and 500 ms apart, Screenshot in place of Dark mode, SPLIT.
- test_glance.py (339): SPEC-v3 and 1A section 6: zone decided at the landing, picture read at the opening (the file is
  replaced at an exact point through a named pipe), `no picture` at 99/100 px below the landing, full 0.
- test_space.py (about 2300 in 3 parts, again about 2200 with 88 px keys; `KEY_H=88 SIM_DIR=...`): SPEC-keys 1 to 4: step limits, direction,
  drift, going back, lift, application mode, 450 random paths against a model (seed 20261220), slide.h alone, 24 px drag.
  Section 2 (k2_*): landings at the border -25, -24, -23, -1, 0, +1, both layers, keys open and hidden; 23 and 24 px of movement in
  each axis, also first seen at the lift; same screen and refreshes as the two buttons; bar, back, keys' button, "newest lines";
  drags; swipes from keys and gaps; two taps in a row; full-screen programs, also with mouse reports on. Cases that need the same start
  share one process; a case that fails there is run again alone.
- test_gestures.py (about 790 in 3 parts): 1A sections 2 to 5, 7 to 9, both sides of every limit, in the probe, the Terminal
  and Desk; a finger that closed a sheet does not count towards three (closing finger + 2: no picture, + 3: one); the Terminal's keys under
  sheets, bar taps and screenshots; shot.h alone (sizes, pitch, every grey, full disk); Desk's Glance and exit 13.
- desk/test_v2.py (176), test_v2.c (109), test_logic.c (32), sim_test.py (41): only what 1A changes was changed.

## Changes of 20 Dec, 09:50 to 10:15 (contracts: SPEC-1A section 4 "Keys open", section 7 "Changed ... 10:10" with SHOT_DOWN 60; SPEC-keys 5)
- test_space.py: the model knows the flick (landing 1350..1417 held back); h4_* = its limits, the user's 11 swipes, bottom row, two thumbs;
  k5_* = holding "del". The pure trackpad tests land above y 1350. chain() runs independent gestures in one process.
- test_gestures.py: t4_keys_open*, t7_set_out, t7_his_swipes (his three recorded swipes), desk_every_page, desk_press (his presses, 100 / 101 ms).
- desk/test_v2.py and sim_test.py: common.by_landing() names a page tap by its landing, though it acts at its lift, 50 ms later.

## Last results: every suite of mine passes but for 7 checks
- SPEC-1A 7, "at most HOLD_MS after the landing": a second finger 101 ms later still cancels both taps in Desk, 102 ms does not (2 checks).
- His swipe B: the third touch taps when it lands after the second one's lift in the same ms (app, Terminal with keys hidden, Desk: 3 checks).
- "|" lies under "del" on the ?123 layer (from the original): a tap on the middle of "del" types "|" (1 check at each key height).

## Not testable here
- A remembered bar tap after a sleep (the two flashes take longer than the 400 ms anyway).
- SHOT_FINGERS = 2 (needs another build; `SHOT_FINGERS=2` in the environment adapts test_gestures.py, not tried).
- A really full disk, the Kindle's own touch reports (slots, SYN_DROPPED as the kernel sends it).
- Desk's "a lift before the commit is an ordinary Desk tap": no page has a button at y >= 1380, so nothing shows.

## Contract points and how they are tested
1. SPEC-keys 1: a place first seen at the lift sends no key: settled, tested.
2. 1A 4: 150 px up and back in one read: both answers accepted (decided).
3. 1A 4: 24 px or more to the side, first seen at the lift: both answers accepted (decided).
4. 1A 7: a finger that closed a sheet does not count towards three: decided, tested in the apps and in Desk.
4b. SPEC-keys 5: 300 px away and back in one read: the repeat may go on or stop. SPEC-1A 4: 120 px first seen at the lift after 251 ms: with or
   without keys. The key under a second, overlapping thumb is not typed ("the other is ignored"): tested so.
5. to 8. left untested (decided): the app's finger after one of three lifts; what forgets the first bar tap; a second screenshot while the
   note shows; the note's exact place (counted from the word's width, grid x 66).
9. SPEC-keys 2, "top edge of the extra-keys row": read as the first row of the keyboard's grey (y 946, with 88 px keys 846), not the
   top of the keys in it (10 px lower).
10. SPEC-keys 2: a finger that went 24 px away and came back is a drag when those places came in reads of their own. The header beside its
   buttons is not "the text area": a tap there does nothing.
