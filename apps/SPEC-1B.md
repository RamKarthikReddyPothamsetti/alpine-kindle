# Stage 1B: the other apps on our shell (build contract, 20 Dec 2026)
Authority: SPEC.md (root, sections 4 and 6) > this file > desk/SPEC-1A.md, apps/SPEC-keys.md > apps/SPEC.md.
Each app = Inkwell's source + apps/eink.patch + the shared keyboard (keys 88 px, slide.h) + one patch apps/ports/NAME.patch.
All places are app px (real y - 40); W = 1072, H = 1408. Inkwell's own binaries in /usr/local/bin are never touched. Ours go to
/root/apps/NAME. The app's data stays where Inkwell keeps it, in formats Inkwell's own app still reads.

## 0. For every app
- Swipe right (lift minus landing: dx >= 180, |dx| >= 2 * |dy|) on a sub-screen = its Back button. On the app's first screen it does
  nothing. Not in Sketch, not while a finger slides on the space bar, not in Books' pages (section 1).
- A finger that moved 24 px or more is not a tap on a button: press look off, nothing happens (lists and buttons; the keyboard keeps
  its own rules).
- User data is saved in an atexit() handler too (the panel's Restart and Power off and Go Home end the app with exit()). Files are
  written as a temp name in the same folder, then rename(), so a power cut never leaves half a file.
- No sleep() or usleep() longer than 50 ms: wait with poll(0, 0, ms), so that the bar lives.
- A child program's exit codes 10..13 are handed on.

**Lists scroll with the finger** (his, 20 Dec 2026; `apps/list.h`, used by Files and Notes). No "Next", "Previous" or "More" buttons.
- A drag that starts in the list and gets 24 px up or down (more than sideways) scrolls it 1:1, with a fast refresh (A2) at most every 200 ms and a
  clean one (GL16) at the lift. The part above the list stays. A thin bar at the right edge shows the place. Rows may be cut at both edges.
- A flick (1 px/ms or faster at the lift) carries on for its speed x 300 ms, at most one screen. Both ends stop it. A list that fits does not scroll.
- A drag never opens a row, a menu or a button. After it, taps and long presses hit the row that is shown there. Back from a row: the same place.
- In a text, a tap on the right 70 % goes on by one screen, on the left 30 % back.
- Measured on the Kindle: drawing the visible rows takes 13 ms (folder) and 10 ms (text).

## 1. Books
- Bookmarks: in open_book(), when the number of pages changed, marks[] are rescaled as bk.page is, with the same clamp.
- Turning pages: tap left 30 % = back, the rest = on (as now); swipe left = on, swipe right = back (NAV rule above, either way).
  The top 150 px open the menu (as now).
- Scroll mode: a switch in the menu, "Scroll: on/off", for all books, kept as the file /mnt/us/linux/books.scroll (exists = on).
  Default off. With it on:
  - The book is one long strip: page after page, full width, each page at the scale that fills the width (reflowable books: the page as
    laid out, its empty bottom cut to 40 px; PDFs: the printed area, as "Columns" measures it, one column), a thin grey line between PDF pages.
  - The finger drags the strip 1:1; while it drags: A2, newest place only, never queued. After the lift: the same picture once more in
    GC16 without a flash; every 12th settled move with a full flash.
  - Tap in the bottom 120 px of the page area: on by the view's height minus 80 px. The top 150 px stay the menu's,
    so "back by a screen" is a tap at y 150..269. Other taps do nothing.
  - The page number in the footer is the page at the view's middle. Reading place: page plus the fraction of the page at the view's top,
    kept in the state file as an extra line `scroll FRACTION`, which Inkwell's Books ignores. Switching the mode keeps the place.
  - Pages are drawn ahead: the next and the previous page are rendered while the user reads (only when no input waits), at most 5 pages
    in memory. A page that is not ready yet shows as white with "..." and is filled in when it comes.
- Everything else stays, state files too.

## 2. Notes
- The text has a cursor: left, right, up, down (by wrapped lines, keeping the x place) from the space bar (slide_step), a tap in the text
  puts it there, typing and delete work at the cursor. The text scrolls so that the cursor's line shows; a drag in the text scrolls it.
- Keys hide (swipe down, SPEC-keys.md section 2) and come back with a tap in the text. ink_set_kb_open follows.
- Saved: on Back, power button, atexit, and after 10 s without a key when something changed. The power button sleeps with the note open
  (now it leaves the app). Delete asks once ("Sure?" on the same button, 5 s).
- MAXTEXT stays; a longer file opens read-only with a message instead of being cut.

## 3. Wi-Fi
- wifi.off is read again before every draw and every tap; when it changed behind the app's back, the page is redrawn.
- Scan, connect and DHCP waits use poll(); Back works during them.
- The password screen (ui.h text_entry) gets the cursor as in Notes (one line), and the 88 px keys.

## 4. Settings
- Everything below the header moves up 40 px so that the last card clears the footer text.
- Restart, Power off and the stock UI ask first: "Sure?" on the same button for 5 s.
- A new row of buttons: "Wi-Fi" (runs /root/apps/wifi, else /usr/local/bin/wifi). No button for things that do not exist yet.

## 5. Sketch
- load_bmp takes any height 1..4000 at width 1072, 8 bits. Taller than the canvas: the top rows are shown, and the rows that do not fit are
  kept in memory and written back below the canvas, so that no part of an old drawing is ever lost. Before the first save of a canvas.bmp
  whose height differs from ours, it is copied once to canvas-old-YYYYMMDD.bmp.
- atexit saves the canvas (armed after loading). The power button sleeps and comes back to the drawing (now it leaves the app).
- ink_set_home_swipe(0): strokes may start at the bottom edge. Leaving: Back, or a tap on "Alpine".

## 6. Files (new, apps/files/files.c, on the same ui.h)
- First screen: Documents, Notes, Sketches, Screenshots, Saved Web, then "Whole Kindle", and the free space. Folders open in place; the path
  is in the header; folders first, then names, sizes and dates; swipe right or Back = up.
- Tap on a file opens it: books in Books, .txt of the notes folder in Notes' reading (text view inside Files for any other text file up to
  1 MB), .bmp and .png pictures full screen. An unknown type says so.
- Holding a row for 600 ms, or the "..." at its right end, opens its menu: Rename, Move, Delete. Delete moves the item to
  /mnt/us/.trash (same disk, a rename), never unlinks; "Trash" is listed on the first screen when it is not empty, with "Empty trash"
  behind "Sure?". Outside /mnt/us there are no such actions: look only.
- Hidden names and *.sdr folders are not shown under /mnt/us. /mnt/us/linux and /mnt/us/system show a lock and are look-only;
  wifi.conf and authorized_keys are listed but never opened.

## Measured on the Kindle (20 Dec 2026, render.js, width 1072)
EPUB page 30 to 140 ms; text PDF page 150 to 390 ms; scanned-looking PDF page 40 to 80 ms, first one 980 ms; reading the picture 6 ms;
opening a book 6 to 315 ms; the helper uses 15 to 43 MB. So: draw one page ahead and one behind, always while no input waits.
