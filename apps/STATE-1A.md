# State of stage 1A, the shell (20 Dec 2026)
Contract: desk/SPEC-1A.md, with the review changes of 09:15 and the later line in section 9 (lost lifts).
Files changed: desk/shell.h, desk/desk.c, desk/sim.h, apps/inkshell.h, apps/sim/fake.c. New: apps/sim/selftest_1a.py (self-written checks).
Not changed, because nothing was needed: apps/eink.patch, desk/build.sh, fake.h, shim, sim-probe.c, sim-term.c.
desk/out was rebuilt with the full desk/build.sh. In panel.bit only x 548..1011, y 262..349 changed (the Screenshot button, in the
base picture and both switch bands). All page pictures and font.json are byte-identical to before.
Nothing ran on the Kindle.

## Done, by contract section
1. Constants: one enum in shell.h (SH_DEAD ...). SH_SHOT_FINGERS is 3; -DSH_SHOT_FINGERS=2 or the line in shell.h changes it.
2. Who gets a landing: sh_landing and sh_zone_at (pure). 3. Bar taps: sh_bar_lift; one log line per bar finger: `bar X,Y (moved N px): ...`.
4. Home swipe: sh_home_rule (pure), sh_place, sh_lift. 5. Go Home: apps save the place, then exit(13). Desk shows Home, never ends with 13.
6. Glance: size looked at at the landing, file read at the opening. 7. Screenshot: button, three fingers, file, note.
8. ink_set_kb_open, ink_set_home_swipe. 9. A sleep, and SYN_DROPPED for the fingers, clear everything the section lists.
10. Stand-ins: `kb`, `homeswipe`, `shot ...`. Extra lines: `lost` (SYN_DROPPED) in both; in Desk's also `down/move/up N X Y` (px) and
    `installed PATH`. The header comments document them.
Also (coordinator's request): Desk starts /root/apps/NAME if executable, else the old place; the Terminal has /root/term-small/term between.

## Not done
- The Terminal does not call ink_set_kb_open yet: that is in the keys worker's apps/space.patch, not delivered at the time of writing.
  Until then a swipe up from the keyboard's lowest rows (y >= 1380) goes Home.

## Decisions where the contract was open
1. Desk, short home swipe: section 4 says "swallowed" in general and "an ordinary Desk tap" for Desk. Desk taps, at the lift, also after
   giving up. On the pages only the Home button lies there.
2. "As soon as the newest place": judged at every touch report, not once per read, so the result does not depend on how busy the app was.
3. Desk, a finger that lands while another one is down: its tap now acts at its lift (before: at its landing). Otherwise the second and
   third finger of the screenshot would open pages. Not while a sheet is up. Three or more fingers down: none of them taps.
4. Fingers that land while a sheet is up do not count for the three: so a three-finger swipe on an open sheet closes it, no picture.
5. After SYN_DROPPED the app's finger ends with the -1000 tap, so that a key does not stay pressed.
6. NOTE_MS counts from the end of the note's refresh. A note still showing is taken off before the next picture is made.
7. "Before the next landing is handled": a landing in a quiet read, or one Desk drops as too early, does not trigger the picture;
   sh_tick takes it at 300 ms.
8. /run/own/touch, Go Home: written once, with the newest place of the read. After an app, Desk keeps the place it saw itself and takes
   from the file only what it does not know (the finger of a home swipe may lift after the app has ended).
9. The hidden temp name is made inside desk/shot.h. shell.h gives it the final name.

## Last test lines
- apps/sim/selftest_1a.py: "114 checks, 0 failed (self-written)" (asan/ubsan; also Desk's real record reader, and a two-finger build)
- apps/tests/test_gestures.py (independent, new): "691 checks, 4 failed". All 4: Home swipe while the Terminal's keys show (see Not done).
  In a scratch copy with work/keys' space.patch and slide.h: "691 checks, 0 failed".
- apps/tests/test_shell.py: "292 checks, 0 failed"
- apps/tests/test_glance.py: "287 checks, 1 failed": mistake in the test. t3_landings_close compares from the first refresh on, and that is
  the app's own start refresh (40..1447); the open/close pairs after it are right.
- apps/tests/test_space.py, old version with the present space.patch: "290 checks, 0 failed". New version (for apps/SPEC-keys.md) with the
  present patch: 545 of 1543 fail, the new keys are not there. With work/keys' patch (09:12): "1545 checks, 7 failed", all "first
  seen at the lift". The shell sends EV_MOVE for a report that comes in the same read as the lift, as it always did; the patch sends
  keys for it. For the keys worker.
- apps/selftest_review.py: "24 checks, 0 failed (self-written)"
- desk/test_logic.c: "all passed". desk/sim_test.py: "all passed"
- desk/test_v2.c: "3 FAILED (of 104)": the Dark mode cell is the Screenshot button now.
- desk/test_v2.py: "25 FAILED (of 174)" with the stored references in desk/ref (v2t-*.bit still show Dark mode). With fresh references
  (scratch copy): "3 FAILED (of 174)": x 536 is no longer the panel's zone (SPLIT 715), and two about the Dark mode cell.
- Builds without warnings: desk/build.sh (ARM, 110104 bytes), apps/build.sh (ARM, 176320 bytes), apps/build.sh sim.

## Not verified
- How long the picture takes on the Kindle. With the button, the contract's order keeps the panel on the screen until the file is written.
- How many fingers the PW3's panel reports, and that the 40 px bar is easy to hit. The bar's log lines go to the app's stderr; where that
  ends up for apps started from Desk was not checked.
