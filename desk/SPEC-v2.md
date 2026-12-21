> SUPERSEDED on 20 Dec 2026 by SPEC.md (root) and desk/SPEC-1A.md where they differ. Kept for the details they do not repeat.

# Desk v2: live top bar, new Home layout, Control Panel

Desk (desk/desk.c) shows finished 1072 x 1448 one-bit pictures on a Kindle and reacts to touches. sim.h stands in for the
Kindle on the Mac. Read desk.c, sim.h, sim_test.py, test_logic.c and build.sh first. The look is defined by design/retro
(kit.js, ui.js, home.js, pages.js, controls.js, index.html): those drawings are the truth. Everything Desk puts on the
screen must equal the matching design render dot for dot.

Units: "grid" = the design's 536 x 724 dots; "px" = screen dots = grid x 2. Rows and columns are counted from 0.

## 1. Reference renders (already working, do not change how anything looks)
`design/retro/index.html?s=NAME[&bar=...][&ctl=...]`
- NAME: home (= afternoon), home-morning, home-evening, home-night, news, table, note, asleep; add `-proto` (greys buttons
  that do nothing yet) and/or `-live` (the top bar's right cluster is left empty), in that order: `news-proto-live`.
- `bar=date|time|battery|charging|wifi|mac`, for example `bar=Fri 18 Dec|3:42 PM|72|0|1|1`: draws that status in the bar.
- `ctl=level,wifi,armed`: draws the Control Panel on top. level 0..10, wifi 0/1, armed 0 none, 1 Restart, 2 Power off.
- `s=atlas`: the body holds `<pre id="atlas">JSON</pre>` (take the LAST match in a `--dump-dom` dump): for each character
  code 32..126 `{adv, bits: [[dx, dy], ...]}` in grid dots, dy relative to the baseline. The kit's `text(str, x, y)` draws
  each glyph's bits at (x + dx, y + dy) and then moves x by adv. This is the bar's font (Krungthep 12).
- design/retro/render.sh shows how to take a screenshot with headless Chrome.

## 2. New Home layout
Home's panels are now: picture (not tappable), Table roster {366, 32, 156, 218} -> table, News {14, 264, 508, 164} -> news,
Latest note {14, 440, 508, 154} -> note, and the Apps shelf as before. (Grid rectangles: x, y, w, h.)
build.sh must build the pictures from the `-live` renders: home-morning-live, home-live (as home-afternoon),
home-evening-live, home-night-live, news-proto-live, table-proto-live, note-proto-live, and asleep (as asleep).

## 3. Live top bar
- The bar is grid rows 0..19 (px rows 0..39). In `-live` pictures its right part is empty. Desk draws the right cluster
  exactly as `statusBar()` in ui.js does (same order, gaps, icons and glyphs), from live values:
  - date: "Fri 18 Dec" (three-letter English day and month, day without leading zero), in India time (TZ_MIN / DESK_TZ_MIN).
  - time: 12-hour, no leading zero, "3:42 PM", "12:05 AM".
  - battery: percent 0..100 and charging (status file reads "Charging"). Files:
    /sys/class/power_supply/max77696-battery/capacity and .../status.
  - wifi icon black when /sys/class/net/wlan0/carrier reads 1, else grey (the g50 pattern, as in ui.js).
  - mac icon shown when /sys/class/net/usb0/carrier reads 1, else absent.
- Drawn on every full picture change, and whenever a value shown changes while a page sits (check about once a second):
  then only the bar is refreshed: a partial A2 update of px rows 0..39.
- The asleep picture shows no status.
- Pure functions (in the shared part of desk.c, usable from tests with -DDESK_TEST):
  `void bar_date(long long utc_seconds, int tz_min, char out[16]);`  -> "Fri 18 Dec"
  `void bar_time(long long utc_seconds, int tz_min, char out[16]);`  -> "3:42 PM"

## 4. Control Panel
Geometry (from controls.js, CTL): the panel window is grid x 14..521, y 32..249, plus a 2-dot shadow right and below.
- Opening gesture: a finger lands at px y < 120 and px x >= 536, and the same finger, still down, reaches a y at least
  100 px below where it landed. The panel opens at that moment (no wait for the lift). A landing in that zone never acts
  as a tap on the page. If the finger lifts first, nothing happens.
- Open: draw the panel over the current page with the current state and refresh px rows 64..503 with a partial A2 update.
  State: level = round(10 * sqrt(light / 4095)) from the current brightness; wifi = 1 unless the file
  /mnt/us/linux/wifi.off exists; armed = 0.
- While open, the page under it never reacts, and Home does not switch its time-of-day picture.
- Landings while open (px):
  - y < 102 or y >= 504 (above the panel, its title bar, or below it): close.
  - Slider band, y 102..247: level = clamp(round((x / 2 - 82) / 34), 0, 10). While that finger stays down and moves, the same
    rule follows it. When the level changes: write round((level / 10)^2 * 4095) to
    /sys/class/backlight/max77696-bl/brightness, save it the way Inkwell's home does (file /mnt/us/linux/light; check the
    format in Inkwell v1.2.0 src/ui/home.c with
    `gh api "repos/pragyaangaur/inkwell/contents/src/ui/home.c?ref=v1.2.0" -H "Accept: application/vnd.github.raw"`),
    redraw, and refresh px rows 102..247 (partial A2). Never queue refreshes: after one finishes, use the newest position.
  - Switch band, y 250..363: x < 536 toggles Wi-Fi. Off: create /mnt/us/linux/wifi.off, run
    `wpa_cli -p /run/wpa_supplicant -i wlan0 disconnect`. On: delete the file, run the same with `reconnect`. Redraw and
    refresh px rows 250..363. x >= 536 (Dark mode, greyed) does nothing.
  - Button band, y 366..495: Clean screen x 60..279, Sleep x 304..523, Restart x 548..767, Power off x 792..1011. Else nothing.
    - Clean screen: one full-screen GC16 flash of what is on the screen; the count of fast changes restarts.
    - Sleep: show the asleep picture with a full flash, remember the brightness, set it to 0, sync, write `mem` to
      /sys/power/state (this blocks until the power button wakes the Kindle), then restore the brightness and show Home
      with a full flash. The panel is closed afterwards. The idle timer restarts.
    - Restart, Power off: the first tap arms the button (it shows "Sure?"; refresh px rows 366..495). A second landing on
      the same button within 5000 ms ends Desk with exit code 11 (Restart) or 12 (Power off), as "desk ends with N" does
      today, drawing nothing more. Any other landing, or 5000 ms passing, disarms it (redraw the band); another landing is
      then handled by the rules above.
- Close: show the page again as a normal page change (it counts for the every-12th-flash rule; Home picks the picture for
  the current time). Opening does not count and never flashes.
- A landing less than GUARD_MS after the panel came up is dropped, as for pages. The 5-minute idle exit and the power
  button work as today, panel open or not.
- The composed screen must equal the render `s=<page>-live&ctl=...` plus the live bar, on every page. Pitfall: the panel's
  shadow rows (grid 250..251) do not span the full width, and what lies beside them differs between Home and the pages.
- Pure functions for tests:
  `int ctl_level_for_x(int x_px);`  `int ctl_light_for_level(int level);`  `int ctl_level_for_light(int light);`
  `int ctl_action_at(int x_px, int y_px);` returning one of
  `enum { CTL_CLOSE, CTL_SLIDER, CTL_WIFI, CTL_NONE, CTL_CLEAN, CTL_SLEEP, CTL_RESTART, CTL_POWEROFF };`

## 5. The Mac stand-in (sim.h): script and output
New script lines (old ones stay):
- `battery PCT [charging]`, `wifi 0|1` (the wlan0 link), `mac 0|1` (the cable link), `light V` (brightness 0..4095),
  `wifioff 0|1` (whether /mnt/us/linux/wifi.off exists): set that value from this point of the script's clock on.
  Defaults: battery 72, not charging, wifi 1, mac 1, light 3238, wifioff 0.
- `swipe GX1 GY1 GX2 GY2 MS`: a finger lands at grid (GX1, GY1), moves in a straight line with a report every 20 ms, and
  lifts at (GX2, GY2) after MS. `tap GX GY` stays: lands, then lifts 50 ms later at the same place.
- `wake MS`: the next sleep lasts MS (default 60000).
Output lines, each starting with `[%7.0f] ` (ms since Desk started):
- `screen A2|GC16 full=F picture=NAME` for every full-screen refresh, as today. NAME is found by comparing px rows 40..1447
  with the pictures; "NOT A PICTURE" otherwise. A Clean-screen flash prints `screen GC16 full=1 picture=NAME+panel`.
- `part A2 rows=A-B what=bar|panel|slider|switch|buttons` for every partial refresh.
- `light V` when the brightness is written; `wifi on` / `wifi off` when the wpa_cli command would run;
  `sleep` and `wake` around the sleep; `start CMD` and `touch state saved: X Y` as today.
- With the environment variable DESK_SIM_DUMP=DIR, every refresh (screen or part) also writes the whole frame buffer to
  DIR/NNNN.bit (NNNN = 0001, 0002, ...; packed like the pictures, 194032 bytes) and its line ends with ` dump=NNNN`.

## 6. Reference pictures for tests: desk/ref.sh
`./ref.sh OUT 'QUERY'` writes desk/ref/OUT.bit, packed like the pictures, from index.html?QUERY. Example:
`./ref.sh home-l7 's=home-live&ctl=7,1,0'` and `./ref.sh bar1 's=home&bar=Fri 18 Dec|3:42 PM|72|0|1|1'`.
It must cope with spaces and `|` in the query, and several ref.sh may run at the same time.

## 7. Rules
- Touch nothing on the Kindle, run no ssh. Work only in desk/ (and design/retro/index.html if truly needed: the look of
  existing renders must not change).
- Plain C in desk.c's style: short, commented in plain words, no new dependencies, builds with `./build.sh` (zig, ARM)
  and with `cc -DDESK_SIM -fsanitize=address,undefined -Wall -Wextra -Werror`.
- test_logic.c must keep passing. sim_test.py must pass after updating only what this spec changes (the Table and Note
  tap positions in its `P` table, and anything that breaks because the bar is now drawn live): say what you changed.

## 8. Clarifications (added 19 Dec 2026 after the test writer's review; these win over the text above)
1. Taps in the opening zone are not lost. A landing in the zone (px y < 120, px x >= 536) with no panel open is held: if
   that finger reaches 100 px below its landing, the panel opens (as in section 4); if it lifts first, the landing then acts
   as a normal tap at the landing position, at the moment of the lift, under the usual rules (GUARD_MS, repeat-tap drop).
   So a quick tap on the top of the Table roster still opens Table. `tap GX GY` lifts 50 ms after landing.
2. While a button is armed, the next landing anywhere other than on that button only disarms it: it does nothing else
   (no close, no slider move, no arming of the other button). Landings after that follow the normal rules.
3. Rows of the panel that belong to no band (px 248-249, 364-365, 496-503) do nothing: `ctl_action_at` returns CTL_NONE.
   The bands have no x limit: the slider band and the switch band react at any x in their rows, as section 4 says.
4. "round" means: halves round up (round(x) = floor(x + 0.5)).
5. In the sim, a partial A2 refresh takes the same 213 ms as a full one. The panel "came up" when its opening refresh ended.
6. The top bar keeps updating (section 3) while the panel is open. The Wi-Fi switch does not change the bar's Wi-Fi icon by
   itself: the icon follows the wlan0 link value only.
7. When Desk saves the brightness to /mnt/us/linux/light, the sim prints `save light V` (after the `light V` line).
8. The sim's clock runs through a sleep: the `wake` line comes MS after the `sleep` line. The sim never echoes script lines.
9. Picture names stay `home-morning`, `home-afternoon`, `home-evening`, `home-night`, `news`, `table`, `note`; new: `asleep`.
