# Home is a house (contract, 21 Dec 2026)

Beats the older pages in SPEC-v2.md, SPEC-v3.md and SPEC-1A.md where they differ. The gestures, the sheets, the screenshot, dark mode
and the mouse stay as in SPEC-1A.md and apps/SPEC-mackeys.md.

1. **One page.** The old pages (four Home pictures, News, Table, Note) and the Lab icon are gone. Desk needs one file: `house.bin`. If it is missing
   or damaged (too short, a box outside the page, dots outside the file), Desk says so on stderr and ends with 1. It never ends with 13.
2. **Rooms** (`house_places.h`, made by the Mac). A tap in a room or on its name opens that app: Web, AI, Books, Notes, Terminal, Files, Settings; the
   sign at the bottom right opens More. Anywhere else (clock, date, ground, sky) a tap does nothing. Programs: /root/apps/{web,ai,books,notes,term,files,settings,more};
   if ours is missing, Terminal falls back to /root/term-small/term and then /usr/local/bin/term, Books and Settings to /usr/local/bin. No program at all: a log line, nothing else.
   More missing: Desk ends with 14, and own-init runs Inkwell's home screen once (Desk is the home screen own-init starts, SPEC.md section 0, no. 102). More ends with 14: the same. Exit codes 10, 11, 12 of an app end Desk with that code. Any other code: Home again.
3. **The clock** has 12 hours, no zero in front, no AM or PM: 0:05 is 12:05, 13:07 is 1:07. The hour is of bricks, the tens of planks, the last digit of pencils.
   The date stands under it: `Monday 21 December`. A new minute redraws only the box of the digits that changed, in the fast mode, never with a flash; a new day also the date.
   While something moves or a sheet is open, the new minute waits.
4. **Coming Home** (start of Desk, back from an app): a full flash, then every piece moves once, at most two at a time, one picture every 167 ms, all within
   ten seconds. Then the page is exactly the page at rest. Closing a sheet is a normal page change: no movement starts.
5. **At rest** one piece moves by itself after 20 to 40 s, never the same one twice in a row, until 15 minutes have passed without a touch.
   While a sheet is open nothing moves. A tap on a room while something moves opens the app at once.
6. **Sleep**: by the power button, by the panel's Sleep button, and after 15 minutes without a touch (not those minutes while the cable is in: the battery charges or the Mac is linked).
   The clock is taken apart and the lights go out (6 pictures), then a full flash shows the house at night, with the date and without the top bar;
   the light goes to 0; the Kindle sleeps. After the wake: the light as before, a full flash with the clock in pieces, then the clock is built and everything moves once.
   A press of the power button within 1.5 s after the wake is the one that woke it: ignored. Touches from before the wake do nothing.
7. **The top bar** (drawn by hand, the same in every app): "InkOS" on the left (a tap there goes Home), the time in the middle without AM or PM, on the right the
   Mac's link (only when linked), Wi-Fi (struck out without a link), the battery (a bolt while it charges). Home leaves the time out, so a new minute does not redraw its bar.
   It is drawn into rows 0 to 39 only. The date and the percentage are no longer in it.
8. **The Control Panel** (drawn by hand): the same places and effects as before (`ctl_action_at`, `ctl_level_for_x`): brightness, Wi-Fi, Dark, Screenshot, Clean screen, Sleep,
   Restart and Power off, which first ask "Sure?" (black). It covers rows 64 to 503 and leaves columns 0 to 23 and 1048 to 1071 as the page has them. Files `panel.bit` and `font.json` are no longer read.
9. The house at night is never inverted by dark mode; the house by day is.
