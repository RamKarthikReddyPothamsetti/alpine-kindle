# Shell v3: two swipe zones and the Glance sheet (contract, 20 Dec 2026)
The owner's sketch of 20 Dec 2026: a swipe down at the top LEFT two-thirds brings a "Glance" sheet (news headlines and
Table info, drawn by the Mac); a swipe down at the top RIGHT third brings the Control Panel. Both in Desk and in every
rebuilt app. This file changes desk/SPEC-v2.md and apps/SPEC.md only where it says so; everything else there stays.
All places are real px. W = 1072.

## 1. Zones (nothing open)
- The swipe band is real y < 120, as before. SPLIT = 715 (two-thirds of W, rounded up).
- Landing in the band with x >= SPLIT: the Control Panel zone. Exactly today's rules, only the left limit moved from
  W/2 (536) to SPLIT.
- Landing in the band with x < SPLIT: the Glance zone. Same holding rules as the Control Panel zone: the finger is
  held back; when it has reached 100 px or more below its landing (also if seen only at the lift) the Glance sheet
  opens and the app gets nothing for this finger; if it lifts before that, a landing in the bar (real y < 40) is
  swallowed and any other landing is a tap after all (EV_DOWN then EV_TAP at the lift, never EV_MOVE).
- So apps/SPEC.md 5.a (bar's left half swallowed) is replaced: every bar landing is in one of the two zones.
- If there is no usable Glance picture (section 2), the Glance zone does not exist: a landing there with real y < 40
  is swallowed, any other is handled exactly as a landing outside the band (apps/SPEC.md 5.c).

## 2. The Glance picture
- File `glance.bit` in the shell's folder (the folder given to sh_load; on the Kindle /root/desk). 1 bit a dot,
  1 = black, 134 bytes a row, most significant bit = leftmost dot: the same layout as the page pictures. No header.
  Rows N = file size / 134. Usable when the size is a multiple of 134 and 200 <= N <= 1280.
- The picture is read from the file at EVERY opening (the Mac replaces the file by an atomic rename while the Kindle
  runs). A file that is unusable at that moment = no Glance zone for that finger; nothing is drawn.
- It is drawn at real rows 40 .. 40+N-1, over whatever is there. The bar (rows 0..39) stays as it is.

## 3. The Glance sheet when open
- Opening: one refresh of real rows 40..40+N-1, whole width, A2, waited (same call as the panel's own refreshes).
- The sheet has no controls in this version. Every landing while it is open, anywhere on the screen, closes it. The
  app gets nothing for that finger, not at its lift either. This also holds in a quiet read.
- Closing: as the Control Panel's close (apps/SPEC.md section 6), with rows 40..40+N-1 in place of 64..503: one
  refresh, not waited, GC16, full = 1, of those rows, or of the whole app area (40..1447) if the app asked for a
  refresh while the sheet was open. In Desk: Desk shows its page again in those rows the way it does for the panel.
- While it is open the app draws into the off-screen copy, as for the panel (the copy must now cover any N).
- Only one of the two can be open. While one is open there are no zones: every landing goes to the open one.
- Sleep while it is open: as for the panel. After the wake both are closed.
- The log line when it opens: `glance opens: N rows`. When there is no usable picture: `glance: no picture` (once per
  landing that would have opened it).

## 4. The Mac stand-ins and logs
- Output lines are unchanged. The opening and closing refreshes show as `refresh top=40 bottom=40+N-1 ...`.
- The stand-ins take the shell folder from INK_SHELL_DIR as before; tests put their own glance.bit there.

## 5. Not in this version
- Tapping a headline, scrolling the sheet, live data on the Kindle. The Mac draws the whole sheet.
