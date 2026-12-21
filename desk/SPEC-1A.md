# Stage 1A: shell v3 and the gesture grammar (build contract, 20 Dec 2026)
Order of authority: the project's SPEC.md (The owner's plan) > this file > desk/SPEC-v3.md > apps/SPEC.md > desk/SPEC-v2.md.
What this file does not mention stays as the older files say. "Shell" = desk/shell.h with apps/inkshell.h (apps) or
desk/desk.c (Desk). All places are real px, W = 1072, H = 1448. "Reach" = largest y since the landing. "Moved" = the
larger of |x - landing x| and |y - landing y|, its maximum over every report of the finger, the lift included.

## 1. Constants
DEAD 24 | TOP 120 | SPLIT 715 | BAR 40 | ALPINE_W 160 | PULL 100 | BOTTOM 1380 | HOME_UP 120 | DOUBLE_MS 400 | DOUBLE_PX 48
| SHOT_FINGERS 2 | SHOT_DOWN 60 (was 100; in one of his three recorded swipes a finger came only 94 px) | SHOT_WAIT 300 ms | NOTE_MS 2000.

## 2. Who gets a landing (checked in this order)
1. A sheet is open (Glance or Control Panel): the sheet, always. No other zone exists. A landing that closes a sheet, also
   one in the bar, does only that: it is never an Alpine tap and never the first tap of a double tap.
2. y < TOP: the top band. x < SPLIT is the Glance zone, x >= SPLIT the Control Panel zone. Held back, as in SPEC-v3 1.
   With no usable Glance picture, a landing at x < SPLIT with y in 40..119 is handled as outside the band; with y < 40 it is
   still followed for section 3.
3. y >= BOTTOM, the keyboard is not open (section 8) and the app has the Home swipe on: the Home zone, held back (section 4).
4. Everything else: the app, as before.

## 3. Taps on the bar (landing y < 40)
- At the lift: if Moved < DEAD it is a bar tap. Otherwise, if the sheet did not open, the finger is swallowed.
- Bar tap with landing x < ALPINE_W: Go Home (section 5). It acts at the lift, at once (no waiting for a second tap).
- Bar tap with landing x >= ALPINE_W: if the previous bar tap with x >= ALPINE_W lifted at most DOUBLE_MS before this
  landing, and the two landings are at most DOUBLE_PX apart in x and in y: Clean Screen at this lift, exactly what the
  panel's "Clean screen" button does (whole screen, GC16, full 1, waited; Desk's count of fast changes restarts). The pair
  is then used up: a third tap starts a new pair. Otherwise nothing happens and this tap is remembered.
- Any other landing between the two taps (app, sheet) forgets the first one. Times are the touch records' own.
- The app gets nothing for a finger that landed in the bar.

## 4. The Home swipe (landing y >= 1380)
"Up" = landing y - y, dx = |x - landing x|, both at the newest place (so Up is negative below the landing).
- Commit: as soon as the newest place has Up >= HOME_UP and Up >= 2 * dx: Go Home, while the finger is still down, or at
  the lift if it is first seen there.
- Given up: as soon as the newest place is DEAD or more away from the landing (the larger of |Up| and dx) and not (Up > 0 and
  Up >= 2 * dx): the finger is the app's from then on:
  EV_DOWN at its landing, then (want_moves) EV_MOVE with the newest place, and EV_TAP at its lift, as any app finger.
- It lifts before either: with Moved < DEAD a tap after all: EV_DOWN, then EV_TAP (x, y = landing; ux, uy = lift). With Moved >= DEAD
  (a home swipe that was too short) nothing happens: the finger is swallowed, so that it never presses a button at the bottom.
- A quiet read drops it, as it drops a held top finger.
- In Desk: no Home zone on Home. On News, Table and Note the zone works; a lift before the commit is an ordinary Desk tap.

- **Keys open** (ink_set_kb_open(1); his finding, 20 Dec 2026: the swipe landed on the space bar and fetched old commands). Measured on his finger,
  11 swipes: landing y 1366..1430, 120 px up after 20..159 ms, at least 313 px in all. So, with the keys open and the Home swipe on:
  - Landing y >= 1418 (below all keys): the rule above, unchanged.
  - Landing y 1350..1417: held back as above, but Home only as a flick: the commit must come at most FLICK_MS = 250 ms after the landing (the panel's own
    time stamps). Given up as above, or at the first report later than FLICK_MS after the landing: the finger is the app's, from its landing on.
    It lifts before either: Moved < DEAD: a tap; Moved >= DEAD: the app's finger too (EV_DOWN, EV_MOVE with the newest place, EV_TAP), not
    swallowed; that EV_MOVE counts for the space bar as a place seen before the lift (a short quick slide still moves the cursor).
  - Landing above 1350: the app's finger at once, as before.

## 5. Go Home
- In an app: write /run/own/touch (the finger's place), then exit(13). Always exit(), never _exit(), so atexit handlers run.
- In Desk: show Home as its Home button does; on Home nothing happens (a log line is fine). Desk itself NEVER ends with
  code 13: own-init uses 13 for "the home screen keeps crashing".
- Desk, when an app ends with 13: Home, as after any app. 10, 11 and 12 are handed on, as now.

## 6. Glance: points SPEC-v3 left open
- Whether the zone exists is decided at the landing (the file is there and its size is usable). The picture is read when the
  sheet opens. If that read fails: nothing opens, the finger is swallowed.
- `glance: no picture` is logged once per finger that landed at y < TOP, x < SPLIT and that got PULL or more below its landing while no
  picture could be shown. Short taps log nothing.
- The opening refresh has full 0.

## 7. Screenshots
- Control Panel: the greyed Dark mode cell is gone. Its place (y 250..363, x >= 536) is the `Screenshot` button. Action
  CTL_SHOT (it replaces CTL_NONE there). While "Sure?" is armed this landing only disarms, as any other.
- Button: the panel closes first; then the picture is taken of the bar and the app's newest page, never of the panel; then
  the panel's usual closing refresh; then the note below.
- **Changed 20 Dec 2026, 10:10.** The gesture is a swipe down with three fingers (he corrected "tap" to "swipe"), but the PW3's panel reports only two touches
  at a time: four of his three-finger presses gave exactly two each, landing 20 to 75 ms apart. So SHOT_FINGERS = 2. Two fingers can also be two thumbs on the
  keys, so nothing is frozen or dropped until both are DEAD (24 px) or more below their landings ("set out"): read "are down at the same time" below so.
  In Desk a press with several fingers does nothing: a page tap acts only HOLD_MS = 100 ms after the landing, or at the lift if that comes first; a finger that
  lands at most HOLD_MS after the landing before it (while that finger is still down) cancels both taps. A finger that lands later than that, while another
  rests on the glass, still taps at its lift. In the apps nothing changes: the first finger is theirs, the other is ignored.
- Three fingers: when SHOT_FINGERS fingers are down at the same time, the app's finger (if it has one) is frozen: no EV_MOVE, and a held
  finger (top band or Home zone) is dropped at that moment: no sheet, no bar tap, no Go Home from it any more.
  When each of them is SHOT_DOWN or more below its own landing: a screenshot. The app then gets ONE EV_TAP with x, y, ux,
  uy all -1000 for its finger if it had an EV_DOWN (it hits nothing, so the app undoes its pressed look); held fingers are
  dropped; nothing more from these fingers until all have lifted. The picture is taken SHOT_WAIT ms later, from sh_tick, or at
  the next landing of a finger if that comes first (before it is handled), so that it always shows the page the fingers were on.
  If the fingers lift without getting there, the app's finger ends as a normal one. Not while a sheet is open, not in Desk's
  sleeping screen. (Desk: see the change above.)
- A finger that lands at most 100 ms after the last of the screenshot's fingers has lifted is still one of them: it does nothing.
- The file: <folder>/YYYY-MM-DD_HHMMSS.png, local time (IST, as the bar). The folder is /mnt/us/screenshots, made if missing;
  the environment variable INK_SHOT_DIR replaces it. If the name exists: _2, _3, ... Written as a hidden temp name in the
  same folder, then renamed. The picture is made by desk/shot.h: `static int shot_png(const uint8_t *dots, int pitch, int w,
  int h, const char *path)`, 0 = fine, -1 = failed (no file left behind). 1072 x 1448, the dots as they are on the screen
  (grey levels may be cut to 16).
- The note: "Screenshot saved", or "Screenshot failed", in the bar's font, baseline grid y 14, starting 12 grid dots after
  the word Alpine. It shows for NOTE_MS, then the bar is redrawn without it. Each of the two is one bar refresh (rows 0..39,
  A2). Sleep, or a page change in Desk, removes it.

## 8. Hooks for apps (apps/inkshell.h; they do nothing without the shell)
- `void ink_set_kb_open(int open)`: start value 0. While 1 there is no Home zone. The Terminal calls it whenever its keys
  show or hide, at its start too.
- `void ink_set_home_swipe(int on)`: start value 1. While 0 there is no Home zone (Sketch will use it).

## 9. Sleep and leaving
As now, plus: a sheet, an armed "Sure?", a held finger, a remembered bar tap, a pending screenshot and the note are all gone
after a sleep. So is every record of which fingers are down (the three-finger rule's "until all have lifted" too), also after the
kernel reports lost records (SYN_DROPPED): a lost lift must never block the touch for good.

## 10. The Mac stand-ins (apps/sim)
- New script lines: `kb 0|1` and `homeswipe 0|1` (sim-probe only: they call the two hooks), `slot N` (exists already).
- New output line `shot PATH W H` after a picture was written, `shot failed` when not. The tests set INK_SHOT_DIR.
- `exit 13` on Go Home. The probe prints a cancelled finger as `app tap -1000 -1000 -1000 -1000`.
- desk/sim.h gets the same abilities for Desk in its own script language; its header comment documents them.

## 11. Not in this stage
Dark mode (hidden, not greyed), jumping from Glance, the reverse tunnel for the Mac icon, slide typing.

## Changes after the first version
- 20 Dec 2026, 09:15, after a review: section 4 (Up at the newest place, giving up on a downward drag, a too short home swipe is
  swallowed), section 6 (PULL is counted from the landing), section 7 (a held finger is dropped when the third finger lands; a pending
  picture is taken before the next landing is handled).
