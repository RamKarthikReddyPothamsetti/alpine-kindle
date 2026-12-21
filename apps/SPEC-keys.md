# The space bar as a 2D trackpad, and hiding the keys (build contract, 20 Dec 2026)
Extends and, where they differ, replaces apps/SPEC-space.md section 1 (b, c, e). Everything else there stays (one write per
read, at most 64 keys a batch, no space once sliding, nothing at the lift, pressed look, both key layers, KEY_H).
All places are real px. X_STEP = 24, Y_STEP = 36.

## 1. The space-bar trackpad
- The finger landed on the space bar. The anchor (ax, ay) starts at its landing.
- For the newest place (x, y) of each read: dx = x - ax, dy = y - ay. nx = |dx| / 24, ny = |dy| / 36 (exact fractions).
  - If |dx| >= 24 and nx >= ny: n = trunc(dx / 24); send |n| cursor-right (dx > 0) or cursor-left keys; then ax += 24 * n and
    ay = y.
  - Else if |dy| >= 36: n = trunc(dy / 36); send |n| cursor-down (dy > 0) or cursor-up keys; then ay += 36 * n and ax = x.
  - Else nothing.
  So the stronger direction wins, the other one's drift is forgotten at each step (a slanted hand must not jump through the
  shell's history), and going back needs a full step.
- The slide has started once a key was due. From then on this finger never types a space. A finger that lifts before that
  types one space, at the lift. A place first seen at the lift starts the slide for this purpose but sends no key.
- The cursor keys are the bytes the Terminal's own arrow keys send: ESC [ A/B/C/D, or ESC O A/B/C/D in application mode.
- A batch over 64 keys is cut to 64; the anchor still moves by all of them.

## 2. Opening and closing the keys by a tap (changed 20 Dec 2026, 09:40, his words: "tapping somewhere out of the keyboard
closed it and to open it, you just [tap] somewhere at the bottom"; this replaces the 100 px swipe down)
- A tap here is a finger that lifts less than 24 px (both axes) from its landing. Only the landing place decides. It acts at the lift.
- Border = the top edge of the extra-keys row (the keyboard's grey area in the other apps).
- Keys open: a tap that lands in the text area, 24 px or more above the border: the keys hide, at once, as the "Hide keys"
  button does. It sends nothing. A landing less than 24 px above the border does nothing (a missed "esc" must not close the keys).
- Keys hidden (changed 10:40, his plan): a tap that lands in the lowest 160 px of the screen (real y 1288 or more): the keys open, as the "Keys" button
  does. A tap above that is the app's: nothing in the Terminal, the cursor in Notes.
- Before this rule, as now: the bar, the back button, the "Keys" / "Hide keys" button, and the "newest lines" button while the text is
  scrolled back. A drag in the text scrolls and never opens or closes the keys.
- No swipe hides the keys any more: a finger that lands on a key types it at the lift wherever it went, as before (the space bar:
  section 1).

## 3. The Terminal's drag size
- A drag in the text starts at 24 px (DRAG_MIN was 30).

## 4. Where the code goes
- Terminal: apps/space.patch (rewritten). The rule of section 1 is one pure function in a new header apps/slide.h, so that the
  other apps can use it: `static int slide_step(int *ax, int *ay, int x, int y, int *horizontal)`: returns n (signed, not
  cut) and moves the anchor.
- The Terminal tells the shell whether its keys are open and where the extra row starts, at startup and whenever show_kb changes.

## 5. Holding delete (his, 20 Dec 2026: "long pressing delete should also start deleting characters")
- Every keyboard of ours. A finger that lands on "del" and stays for 400 ms: one delete at 400 ms, then one every 80 ms, until it lifts.
- A finger that lifts before 400 ms: one delete, at the lift, as now. After a repeat has started the lift sends nothing more.
- The finger may roll: the repeat goes on while its newest place is on the key or less than 24 px outside it. Farther out it stops for good,
  and the lift sends nothing if a repeat had started (else the key counts as now).
- The repeat stops for good when the shell takes the finger away (three fingers, a sheet opens), the keys close, the app ends, or the Kindle goes to sleep.
- It never falls behind: what could not be sent in time is dropped, not sent later (no deleting after the lift). In the Terminal each repeat is the byte
  that "del" sends on a tap (with ctrl on: ctrl applies to the first only). Where the text is ours (Notes, text lines): one character, whole
  UTF-8; at the start of the text nothing more happens.
- The screen follows at its own speed (A2, about 5 pictures a second): several deletions may share one refresh.
- The pressed look stays while the finger is down.

## 6. Two thumbs (replaces desk/SPEC-1A.md section 7 on the open keyboard)
- From the border down, if the app owns the first finger and both landed here, the second landing ends the first
  with EV_TAP (landing and newest place), then starts the new finger as usual. Ignore the old slot until lift.
  Repeat in landing order. The landing key counts even if the thumb rolls onto another key.
- No space after sliding, no extra delete after repeating. Two landings here cannot start a screenshot.
  A finger held back for the Home flick (y 1350 and below: the space bar) counts as a key too, unless it has already
  moved 24 px up. Mixed landings, sheets and the bar keep their gesture rules.

## 7. What the real panel does with quick taps (measured with his typing, 20 Dec 2026; apps/tests/real-typing.json)
- It never reports his two thumbs as two fingers. A tap that follows within one scan (about 23 ms) stays the same finger: on another key
  its place jumps (51 px and more, after at least 68 ms of rest; his swipes set out after 49 ms at most), on the same key the press is long
  (a double letter 246 to 295 ms, a single one 68 to 172 ms).
- With the keys open a jump of 48 px or more to another key, after 60 ms of rest, ends the press (EV_TAP) and starts the next. Not from below
  the keys (y 1418: the swipe to Home), not on the same key (a slide on the space bar).
- A press of 210 to 400 ms counts twice when the press before it ended at most 250 ms earlier and was at least 1.4 times shorter, on a key that people
  type twice in a row (not a h i j k q u v w x y, del, shift, enter, space).
- His thumbs land 13 to 34 px under the middle: a landing above the space bar's row counts 20 px further up and goes to the nearest key (at most
  56 px beside, 12 px above or below it). It moves no further than onto
  that key, and the whole press moves along. Nothing below the space bar (y 1414) is moved: swipes to Home set out there.
