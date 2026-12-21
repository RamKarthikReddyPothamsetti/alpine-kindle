# The shared shell since 21 Dec 2026 (his asks, SPEC.md section 0, nos. 86, 88, 90, 94, 96, 97, 101). Beats SPEC-1A.md and apps/SPEC*.md where they differ
1. Top bar: only on Home (drawn as before). In an app no bar, ever: nothing is drawn in its place, no short pull shows it, and nothing in the top rows is a button of the shell
   (no tap on "InkOS", no double tap to clean). Home by hand: the swipe up from the bottom edge; cleaning: the Control Panel.
2. Control Panel (swipe down in the top-right third, from 100 dots on): a status line on top (time, date, battery %, a sign while charging, Wi-Fi name or "No Wi-Fi", Mac link), the
   light slider, the Wi-Fi and Dark switches, Rotate, Screenshot, and Clean screen / Sleep / Restart / Power off ("Sure?" at the last two).
3. Mac link = linked over cable, Wi-Fi or Tailscale: the Mac touches /run/own/mac-link every few seconds; older than 15 s = not linked.
4. Rotate: grey and dead unless the app called ink_can_turn(1); a tap flips ink_turned() (kept in /run/own/turned).
5. Back = one finger that lands at x < 120 and goes right; Next = lands at x >= W-120 and goes left (EV_BACK, EV_NEXT). At the first screen of an app Back leads Home (exit 0).
   On the open keys either one counts only within 250 ms from landing to lift: a slower stroke is a word slid over the letters ("people", "please" and "pizza" begin at the
   right edge and go left; his quickest recorded slide took 270 ms).
6. Two fingers (the panel reports two of his three): both to the right or both to the left (100 px, at least twice as far as up or down) = clear the screen, one full flash, in every app and as he holds it (his, 21 Dec 2026; not on open keys or a sheet); down together = screenshot, up together = Send to Mac (EV_SEND; an app without its own way gets a screenshot sent). While two fingers are decided the app sees neither, and never the
   start of that stroke. EXCEPTION, and the most important rule here: on the keyboard (ink_kb_top set, a finger landing at or below it) every finger reaches the app at once and at its own place, with no
   wait and no holding back (this beats "held back" from y 1350 on in SPEC-1A.md 4), also when two or more overlap: he types with two fast thumbs (apps/tests/real-typing.json) and slides over words (test_slides.py). A pinch in Web and Books stays as it is.
7. A gesture that begins on the keys is recognised later. The app gets EV_TAP with x < 0 for the finger it still has, so that key types nothing.
   - Two fingers up = Send, if they landed within 150 ms of each other. The first key was typed when the second finger landed, and stays: a finished tap cannot be taken back.
   - Two fingers down on the keys = two thumbs that roll: typing, no screenshot. With one of them above the keys it is the screenshot.
   - Home from the lowest keys: the landing goes to the app at once; only a climb of 24 px and more waits, at most 250 ms
     (from y 1418 on, below the keys, until the lift), because a cursor that has moved cannot be taken back.
