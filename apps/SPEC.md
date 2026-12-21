# apps/SPEC.md: the top bar and the Control Panel inside Inkwell's apps

Build contract, 20 Dec 2026. The owner's choice: "Rebuild, moved down". We build our own copies of Inkwell's apps from
its source (third_party/inkwell-1.2.0, MIT). One shared change in Inkwell's screen-and-touch layer makes every app
draw below a 40-row top bar, and puts Desk's bar and Control Panel (desk/shell.h) into it. First app: the Terminal.

Words: "px" = screen dots. "real" row / y = counted from the top of the screen. "app" row / y = counted from the top
of the app's area. BAR = 40. real y = app y + 40. The screen is 1072 x 1448 px (taken from the frame buffer, not
hard-coded). "The shell" = desk/shell.h. "Upstream" = Inkwell 1.2.0 unchanged. Grey values: 0x00 black, 0xFF white.

## 1. Files
- `apps/inkshell.h`: all new logic. Included by the patched eink.h.
- `apps/eink.patch`: the smallest possible patch to `src/ui/eink.h` and `src/ui/sleep.h` that hooks inkshell.h in.
  No other upstream file is patched for the shell. App-specific layout fixes, when an app needs one, go into a
  separate patch per app (none is expected for the Terminal).
- `apps/build.sh`: `./build.sh` builds `out/term` (static ARM, same flags as term-small/build.sh) from upstream +
  term-small/keyboard.patch + term-small/scroll.patch + apps/eink.patch. `./build.sh sim` builds the Mac stand-ins
  (section 9). `./build.sh preview` writes `out/preview-term.png` (Terminal with the bar) and
  `out/preview-term-panel.png` (the same with the panel open).
- `apps/sim/`: the Mac stand-in.
- Never edit third_party/, term-small/ or desk/. If desk/shell.h must change, stop and report why.
- Nothing here touches the Kindle.

## 2. The app's area
After `fb_open()` succeeds: `W` = the screen's width, `H` = the screen's height - 40, `PITCH` unchanged, and `fb`
points at real row 40. So everything an app draws at app row y lands on real row y + 40, and an app cannot reach
the bar rows. `refresh(x, y, w, h, ...)` is clipped to 0..W, 0..H as upstream and then sent with top = y + 40.

Fallback: if the shell cannot start (desk's `panel.bit` or `font.json` missing or wrong, the screen too small, no
memory for the copy of section 6) or the environment variable `INK_NO_SHELL` is set: one message on stderr, then the
app behaves exactly as upstream (whole screen, no bar, no panel). The shell's files are read from the directory in
the environment variable `INK_SHELL_DIR`, default `/root/desk`.

## 3. The bar (real rows 0..39)
- Background, as `desk()` in design/retro/ui.js draws it, in grid dots (2 x 2 px): rows 0..18 white, row 19 black,
  the word `Alpine` at grid x 14, baseline 14 (the shell's letters), and the two top screen corners: for the left
  corner the dots (i, j) with j in 0..4, i in 0..(4 - j) and i + j < [5, 3, 2, 1, 1][j] are black; the right
  corner is its mirror image (grid x = W/2 - 1 - i). Then the live part: `sh_bar_draw()`.
- It is drawn inside `fb_open()` and refreshed there: real rows 0..39, A2, not waited.
- While the app waits for input it stays up to date as the shell does it (`sh_tick`): when a shown value changed,
  real rows 0..39 are redrawn (background, then the live part) and refreshed with A2, waited.
- Dot for dot, rows 0..39 must equal the design: `desk/ref.sh NAME 's=news-proto&bar=DATE|TIME|BATT|CHARGING|WIFI|MAC'`.

## 4. Waiting
Every `poll()` an app makes (eink.h's own in `input_wait`, and an app's own, as term.c has) goes through the shell:
it waits in slices of at most `sh_wait_ms()`, calls `sh_tick()` after every slice (also one that brought input),
returns at once when a slice returns non-zero, and returns 0 only when the app's whole timeout has passed (-1 =
for ever). The app sees the same results as upstream. Without the shell (fallback), poll is upstream's.

## 5. Touch
All places below are real px. x and y given to the app are app coordinates (real y - 40) and never negative: a
finger that moves into the bar reports app y 0. The file `/run/own/touch` keeps real coordinates (unmodified Inkwell
apps and Desk read and write it): it is read at start and written at every lift, as upstream.

For each finger, decided at its landing (the first position report after the tracking id):
- a. Panel closed, landing in the bar's left half (real y < 40, x < W/2): swallowed. The app gets nothing for this
  finger.
- b. Panel closed, landing in the zone (real y < 120, x >= W/2): held back (`sh_landing` returns 1).
  - When it has reached 100 px or more below its landing (also if that is seen only at the lift): the panel opens.
    The app gets nothing for this finger.
  - If it lifts before that: a landing in the bar (real y < 40) is swallowed; any other is a tap after all: at the
    lift the app gets EV_DOWN and then EV_TAP (x, y = the landing; ux, uy = the lift). A held finger never gives
    EV_MOVE.
- c. Panel closed, anywhere else: exactly as upstream (EV_DOWN at the landing, EV_MOVE while it drags if the app set
  `want_moves`, EV_TAP at the lift).
- d. Panel open: every landing goes to the panel (`sh_landing`), and the app gets nothing for that finger, not at
  its lift either, and not when that landing closes the panel. This also holds while the app reads quietly
  (`input_drain`). The slider follows the finger with its newest place only: `sh_finger` is called once after all
  waiting touch records have been read, not once per record (and always at a lift, before a later landing in the
  same read is handled).
- e. A quiet read with the panel closed: as upstream (no events); a held finger is dropped, the panel does not open.
- The power button: as upstream.
- The time of a landing or lift is the time on its touch record (wall clock, ms).

## 6. While the panel is open
- When the panel opens, the app's area is copied to memory (the copy is allocated once, in `fb_open()`), and `fb`
  points at that copy. So whatever the app draws while the panel is open does not reach the screen, and `refresh()`
  sends nothing: it only notes that the app asked.
- The shell's own refreshes (`sh_host_refresh_rows`): real rows top..bottom, the whole width, A2, waited.
- Clean screen (`sh_host_flash`): the whole real screen, GC16, full = 1, waited.
- When the panel closes (`sh_host_closed`): the copy goes back to the screen, `fb` points at the screen again, then
  one refresh, not waited, GC16, full = 1: of the whole app area (real rows 40..1447) if the app asked for a refresh
  while the panel was open, else of real rows 64..503 only. (GC16 because Inkwell draws grey; full so that nothing of
  the panel stays behind. The owner's eyes decide later if this flash is right.)
- `sh_host_repaint(0, 39)` draws the bar's background (section 3).

## 7. Sleep
There is one way to sleep, used by Inkwell's idle timer (15 minutes), by an app that calls `sleep_now()` and by the
panel's Sleep button. In this order:
1. If the panel is open it closes without a refresh (the copy goes back to the screen memory).
2. Inkwell's night picture is drawn over the whole real screen, the bar rows too (no status on a sleeping screen:
   `sh_bar_off`), with one full flash (whole real screen, GC16, full = 1, waited).
3. Light off, suspend, light back, as the shell's `sh_sleep()` does it.
4. The page comes back, the bar is drawn fresh (the time has moved), one full flash as in step 2, waiting input is
   dropped (`input_drain`), and the idle timer starts again.
The panel is closed after the wake.

## 8. Restart and Power off
`sh_host_leave(code)`: the last finger place is written to `/run/own/touch` and the app ends at once with exit code
11 (Restart) or 12 (Power off). Desk hands these codes on to Inkwell's home screen (desk.c, already there).

## 9. The Mac stand-in
`./build.sh sim` builds two programs that run the real patched code against a fake Kindle (a frame buffer in
memory, a scripted touch panel that sends the same Linux input records as the Kindle, the shell's device functions
under SH_STANDIN, a virtual clock). Model: term-small/test/test.c and desk/sim.h.
- `out/sim-probe [moves] [ticker]`: a small test app on the patched ui.h. Its page: every app dot (x, y) has the
  grey ((x / 8 + y / 8) % 16) * 17; drawn once, then `flip_flash()`. It loops on `input_wait(1000)` and prints
  `app down X Y`, `app move X Y`, `app tap X Y UX UY`, `app power` (app coordinates). On EV_TAP it fills the
  20 x 20 square with its top-left corner at (x - 10, y - 10) black and refreshes that square (A2, full 0, not
  waited). On EV_POWER it calls `sleep_now()`. `moves` sets `want_moves`. With `ticker`, each time `input_wait`
  returns EV_NONE it adds 1 to a counter n, fills app rows 200..239 (whole width) black if n is odd, white if even,
  and refreshes them (A2, full 0, not waited).
- `out/sim-term`: the patched Terminal with a scripted shell.
- Both read the shell's files from `INK_SHELL_DIR` (the tests set it to `desk/out`), and take `INK_NO_SHELL`.
- The virtual clock starts at 2026-12-18 10:12:00 UTC (3:42 PM on Fri 18 Dec in IST) and moves only by `wait` lines
  and by waited refreshes (A2 200 ms, DU 380 ms, GC16 and GL16 670 ms).

Script, on stdin, one command a line, real px:
- `down X Y`, `move X Y`, `up`: finger records at the present time. Records with no `wait` between them reach the
  app in one read.
- `tap X Y`: down, 60 ms, up. `swipe X1 Y1 X2 Y2 MS`: down, a move every 10 ms along the straight line, up after MS.
- `wait MS`. `power` (a power button press).
- `battery PCT`, `charging 0|1`, `wifi 0|1`, `mac 0|1`, `light V`, `wifioff 0|1`. Defaults: 72, 0, 1, 1, 3238, 0.
- `wake MS`: the next sleep lasts MS (default 60000).
- `out TEXT` (sim-term only): the shell prints TEXT and a line end.
- `dump FILE`: writes the real screen to FILE as a binary PGM (P5, 1072 x 1448), when the app next waits.
- The environment variable `SIM_TOUCH="X Y"` is the content of `/run/own/touch` at start (default `0 0`).
- At the end of the script the stand-in prints `end` and exits 0.

Output, on stdout, one line each, in the order things happen:
- `refresh top=T bottom=B left=L right=R wf=A2|DU|GC16|GL16 full=0|1 wait=0|1` for every update sent to the panel
  (real px, both ends included).
- `app ...` lines (sim-probe).
- `light V` when the brightness is written, `save light V`, `wifi on` / `wifi off`, `sleep`, `wake`,
  `touchfile X Y` when `/run/own/touch` is written, `exit CODE` when the app ends.
The shell's own log lines go to stderr.

## 10. Rules
- C in the style of the files around it; names in inkshell.h start with `ink_` or `INK_`.
- Builds without warnings under `-Wall -Wextra` for the new code (upstream's own warnings excepted), and the Mac
  stand-ins also under the address and undefined-behaviour sanitizers.
- The tests for this contract are written by someone else, from this file only.
