# Porting study by Neon (agy, gemini-4-neon-xhigh, plan mode), 20 Dec 2026. NOT verified by us line by line: check each point when its app is ported.

APP arxiv.c (363 lines) - effort: small
- arxiv.c:238 - open_reader() execs /usr/local/bin/books directly on the screen; if that binary is unpatched it overwrites real rows 0..39 and arxiv's flip() on return will not restore the bar until a status value changes - also install the patched books build at /usr/local/bin/books (or point arxiv at it) and repaint/refresh real rows 0..39 on return if an unpatched binary can run
- arxiv.c:239 - waitpid(pid, 0, 0) discards books's exit status, swallowing Control Panel Restart (11) or Power off (12) triggered while reading a paper - read status into st and exit(WEXITSTATUS(st)) when WIFEXITED(st) and code is 10..12
- arxiv.c:86 - curl() loops on usleep(300000) for up to 180 s (--max-time 180) without calling poll() or input_wait(), freezing the top bar and blocking the Control Panel during PDF downloads - replace usleep(300000) with poll(0, 0, 300) (keeps bar live) or a 300 ms input_wait() loop discarding app taps (keeps bar and panel live)

APP books.c (714 lines) - effort: small
- books.c:502 - VIEW_H (H - 58) drops from 1390 to 1350, changing reflowable EPUB/MOBI/FB2/TXT page counts; open_book() rescales bk.page when saved_pages != bk.pages but forgets to rescale saved bookmarks bk.marks[] (unlike relayout() at books.c:520), shifting existing bookmarks - rescale bk.marks[i] by (float)bk.marks[i] / saved_pages * bk.pages (clamped to 0..bk.pages-1) in the same if block
- books.c:56,491,517 - spawns mutool run /usr/local/share/inkwell/render.js (renders to PGM files, does not touch /dev/fb0) and passes W and VIEW_H (1350) dynamically; books.c:83 blocks on read(rout, ...) during layout/render, briefly pausing the bar - verify render.js on the Kindle honours the passed height rather than assuming 1390/1448 (optional: poll() rout while waiting on slow EPUB layouts)
- books.c:456 - m_mark ({W-140, 20, 110, 110}) upper half (app y 20..79, real y 60..119) sits inside the Control Panel swipe-down holdback zone (real y < 120, x >= 536); quick taps still fire on lift, only downward drags >= 100 px open the panel instead - acceptable as-is, or move the ribbon below app y 80 if accidental panel opens occur

APP browser.c (745 lines) - effort: none
- needs nothing - layout uses H dynamically (CONTENT_B = H - 136, draw_bottom uses H - BOTTOM_H, start screen ends at y = 1072), uses input_wait() and sleep.h, no screen-drawing children or sized saved state (minor caveats only: blocking curl pipe read in browser.c:36 pauses the bar up to 25 s, and addr_btn upper-right in browser.c:591 sits in the swipe holdback zone where taps still work on lift)

APP chess.c (739 lines) - effort: small
- chess.c:520,665-668 - hardcoded BUTTONS_Y 1316 with BUTTONS_H 96 puts the four bottom buttons at y 1316..1412 > H (1408), clipping 4 rows and causing press_on() -> snap()/unsnap() (ui.h:29, eink.h:119, which do not clip y to H) to read/write 4 rows past the framebuffer/ink_copy end - change BY from 176 to 162, STATUS_Y to (BY + 8 * SQ + 18), and BUTTONS_Y to (H - BUTTONS_H - 32)
- chess.c:628 - think() is CPU-bound for up to 6 s on Hard without calling poll(), pausing the top bar briefly (input_drain() afterwards already drops touches cleanly) - acceptable as-is; optionally call sh_tick() inside tick() if a 6 s bar pause matters

APP home.c (314 lines) - effort: medium
- home.c:88,90,105,203 - hardcoded GRID_BOTTOM 1262 and SLIDER_Y 1290 put the frontlight slider at y 1290..1360 (slider_r 1270..1380), colliding directly with the footer quote at H - 82 = 1326..1372 (and dragging the slider wipes the quote white) - set GRID_BOTTOM to (H - 186), SLIDER_Y to (H - 158), and tighten slider_r vertical padding to +/-10 (or footer to H - 72)
- home.c:210-219,311 - run_app() launches every app in /etc/own/apps (including desk and any unpatched apps) via /bin/sh; if an unpatched child overwrites real rows 0..39, draw_home(0) on return only flips app rows 40..1447, leaving garbage in the bar until status changes (exit codes 10..12 are already forwarded at home.c:310) - after run_app() returns, redraw and refresh real rows 0..39 (if (ink_on) { ink_bar(); ink_send(0, INK_BAR - 1, WF_GC16, 1, 0); })
- home.c:246 - home --sleep-preview calls draw_night(); refresh_all(); after fb_open(), which draws the night screen shifted 40 rows down with the live Alpine top bar still visible above it - if --sleep-preview is passed, call setenv("INK_NO_SHELL", "1", 1) before fb_open() at home.c:244
- home.c:110,178 - draws its own top status bar (INKWELL, battery, Wi-Fi, USB) directly under the Alpine top bar, and its own frontlight slider goes visually stale if brightness is changed from the Control Panel - smallest fix: keep both and rely on next redraw; cleaner fix: drop draw_status() and shift CLOCK_Y..GRID_Y up 40 px so 3-row icons keep full CELL_H = 250
- home.c:262 - EV_POWER calls sleep_now(); draw_home(1); causing a second full GC16 flash immediately after sh_host_sleep(0)'s full flash on wake - change draw_home(1) to draw_home(0) so the clock updates with a partial refresh instead of a double flash

APP notes.c (246 lines) - effort: small
- notes.c:170-219 - Control Panel Restart/Power off calls sh_host_leave() -> exit(code) directly, bypassing edit()'s Back/EV_POWER exit paths (notes.c:192,200) and silently losing any unsaved edits to the currently open note - track the active filename in a static variable while in edit() and register an atexit() handler that calls save() if editing
- notes.c:152 - del_btn ({W-MARGIN-220, 40, 220, 80}) upper half (app y 40..79, real y 80..119) overlaps the top-right swipe holdback zone; quick taps still delete on lift without press-down feedback while held (and list layout already fits 5 rows cleanly above more_btn at H - 120) - acceptable as-is (even reduces accidental deletes)

APP settings.c (149 lines) - effort: small
- settings.c:91-94,125 - hardcoded vertical positions place the "About this Kindle" card border at y 940..1364, colliding with the footer quote at H - 66 = 1342..1382 so the bottom card border cuts right across the footer text - shift draw() y positions up ~40 px (restart/off y = 180, kindle y = 315, Battery heading y = 455, graph y = 528, About heading y = 830 -> card ends at 1324, restoring the 18 px gap above 1342)

APP sketch.c (184 lines) - effort: small
- sketch.c:48,182 - load_bmp() rejects /mnt/us/sketches/canvas.bmp unless ih[2] == H - BAR_H (now 1258 instead of 1298); existing saved sketches fail to load silently, open blank white, and are permanently overwritten by save_bmp() on exit - accept any positive ih[2] (with ih[1] == W): if ih[2] > H - BAR_H seek past the bottom (ih[2] - (H - BAR_H)) * stride bytes to keep the top 1258 rows, else read ih[2] rows top-aligned at BAR_H
- sketch.c:182 - canvas.bmp is only saved after the main loop exits; Control Panel Restart/Power off calls exit(11|12) directly and discards the current session's drawing (fb points at ink_copy while the panel is open, so the canvas is clean) - register an atexit() handler (armed after load_bmp()) that calls save_bmp(DIR_SKETCH "/canvas.bmp")
- sketch.c:72,83-84 - eraser tool_r[3] (x 538..638, y 25..125), clear_btn (x 636..806, y 35..115), and save_btn (x 826..1016, y 35..115) overlap the top-right swipe holdback zone (app y < 80, x >= 536); taps still work on lift, while the canvas (y >= 150) and want_moves strokes are unaffected - acceptable as-is, or move buttons slightly down inside BAR_H if taps feel sluggish

APP splash.c (35 lines) - effort: small
- splash.c:11,17,31 - boot/shutdown splash screen should not draw a live status bar (left frozen on power-off) or expose an interactive Control Panel during -w N waits (where Restart/Power off would exit 11/12 and break own-init's 0/1 power-button check; splash.c:23 EVIOCGKEY ioctl on keyfd is unaffected) - do not patch splash.c (keep upstream), or if built from the same patched tree add setenv("INK_NO_SHELL", "1", 1); before fb_open() at splash.c:11

APP wifi.c (364 lines) - effort: small
- wifi.c:84,211,332,359 - wifi_off is read once at startup from /mnt/us/linux/wifi.off; toggling Wi-Fi from the Control Panel modifies that same file behind wifi.c's back, leaving status text and Turn on/off label inverted and network rows untappable - in update_status() (and before handling taps), re-check access(OFF_FLAG, F_OK) == 0 and redraw the page when it changed
- wifi.c:224,245,252 - usleep(500000) loops in do_scan() (up to 4 s) and wait_connected() (up to 35 s across association + DHCP) never call poll() or input_wait(), freezing the top bar and blocking the Control Panel - replace usleep(500000) with poll(0, 0, 500) so ink_poll ticks the bar during scans and connections

Shared-layer note (across all 10 apps):
- None of the 10 apps directly open /dev/fb0, issue EPDC refresh ioctls, read /dev/input, read/write /run/own/touch, cache the fb pointer across draws, or collide with #define poll ink_poll or shell.h's unprefixed symbols. All 10 include ui.h -> sleep.h, so idle sleep and sleep_now() route cleanly through ink_sleep().

FINAL TABLE

App         | Effort | Biggest risk
------------|--------|-----------------------------------------------------------------------
arxiv.c     | small  | Launches /usr/local/bin/books and swallows its 11/12 exit codes
books.c     | small  | Unverified render.js height handling + unscaled saved EPUB bookmarks
browser.c   | none   | Blocking curl pipe read pauses bar up to 25 s (no breakage)
chess.c     | small  | BUTTONS_Y 1316 clips 4 px and causes out-of-bounds snap() in press_on()
home.c      | medium | Slider collides with footer + unpatched child apps corrupt bar rows
notes.c     | small  | Control Panel Restart/Power off loses unsaved edits in active note
settings.c  | small  | About card bottom border (y 1364) cuts through footer text (y 1342)
sketch.c    | small  | load_bmp() height mismatch wipes and overwrites existing canvas.bmp
splash.c    | small  | Live bar on shutdown screen and panel exits 11/12 breaking -w contract
wifi.c      | small  | Control Panel Wi-Fi switch desyncs cached wifi_off state

SUGGESTED PORTING ORDER (safest first)

1. browser.c  - no required changes; safe smoke test for H = 1408, text_entry(), and top-right swipe holdback
2. settings.c - 149 lines, no saved state or children; trivial vertical layout shift and verifies exit codes 10/11/12
3. chess.c    - self-contained, saves every move; 3-line macro fix eliminates the out-of-bounds press_on() bug
4. notes.c    - layout already clean; small atexit() save guard; tests keyboard + top-right Delete holdback
5. wifi.c     - layout already clean; small wifi_off sync + poll() fix; verifies Control Panel Wi-Fi interoperability
6. sketch.c   - must land load_bmp() height migration before first run to avoid losing existing canvas.bmp; tests want_moves
7. books.c    - core reader; verify render.js on device and add bookmark rescaling; must precede arxiv.c
8. arxiv.c    - depends on patched books at /usr/local/bin/books; add exit-code forwarding and poll() in curl()
9. home.c     - root launcher with highest blast radius; fix slider/footer overlap, child bar repaint, --sleep-preview, and decide on duplicate status bar
10. splash.c  - skip patching (leave upstream) or add 1-line INK_NO_SHELL opt-out last so own-init boot/shutdown is never disrupted

WHAT I AM UNSURE ABOUT

- /usr/local/share/inkwell/render.js is not in this workspace, so I cannot confirm it uses the height passed by books.c (1350) everywhere and has no hardcoded 1390/1448 fallback.
- /etc/own/apps and own-init on the Kindle are not in this workspace: I do not know which non-Inkwell or unpatched apps home.c launches, where rebuilt binaries will be installed (arxiv.c:238 hardcodes /usr/local/bin/books; desk/desk.c:326 also references /usr/local/bin/*), or how own-init handles unexpected exit codes from splash -w.
- Whether term-small/keyboard.patch (shorter keys in ui.h) will be applied to other apps or only apps/eink.patch; all calculations above assume upstream ui.h (KB_KEY_H 112, KB_TOP 772), which is the tighter case.
- Whether home.c is meant to keep or remove its own INKWELL status bar and bottom frontlight slider when the Alpine top bar and Control Panel are present (and whether home.c is still used interactively alongside Desk).
- Real-finger feel of top-right buttons overlapping the app y < 80, x >= 536 swipe holdback zone (books.c m_mark, browser.c addr_btn right half, notes.c del_btn, sketch.c eraser/Clear/Save): SPEC.md 5b guarantees taps fire on lift, but missing press-down feedback or slight downward finger drift during a tap can only be judged on hardware.
- Whether ui.h's press_on() / eink.h's snap() should also clamp y + h to H as defense-in-depth (outside chess.c no other app overflows, and apps/SPEC.md restricts shared changes to eink.h and sleep.h).
- Whether keeping touchfd open across long child sessions in home.c and arxiv.c can leave stale t_x/t_y on evdev SYN_DROPPED (input_drain() does not re-read /run/own/touch; pre-existing upstream behavior, not introduced by the patch).
