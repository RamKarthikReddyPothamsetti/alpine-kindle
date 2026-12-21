# Space-bar slide and key height (contract, 20 Dec 2026)
For our Terminal copy built in apps/ (Inkwell's term.c and its keyboard, plus the shell patch of SPEC.md).
All places are real px. Everything in SPEC.md stays valid; apps/tests/test_shell.py must still pass unchanged.

## 1. Space-bar slide
- a. A finger that lands on the space bar and lifts without ever being 24 px or more left or right of its landing x:
  one space is typed at the lift, exactly as now.
- b. As soon as the finger is 24 px or more left or right of its landing x while it is down, the slide starts. From
  then on this finger never types a space, also if it comes back to its landing place.
- c. During the slide: steps = (x - landing x) / 24, cut toward zero. Each time steps changes by n, the Terminal sends
  n cursor-right keys (steps grew) or n cursor-left keys (steps fell) to the shell. So the first key goes out at 24 px,
  and sliding back moves the cursor back. The bytes of one cursor key are the same bytes the keyboard's own arrow
  keys send (ESC [ C and ESC [ D unless term.c sends another form).
- d. Only the newest finger place of one read counts: touch records that wait together give one batch of keys, sent
  in ONE write to the shell. A batch is never larger than 64 keys; what is over 64 is dropped, not sent later.
- e. Up and down movement does not matter. A finger that leaves the space bar's rows, or the keyboard, keeps sliding
  until it lifts. No other key reacts to this finger.
- f. At the lift of a sliding finger nothing is sent.
- g. The space bar is drawn pressed from the landing to the lift, with the same drawing and refresh a key press uses
  now. The slide itself adds no refresh of its own: the screen changes only through what the shell echoes.
- h. It works on every layer that has a space bar (letters and ?123). With the keys hidden there is no space bar and
  nothing changes.
- i. A finger that lands anywhere else behaves exactly as now, also when it slides over the space bar.

## 2. Key height
- The key height is a build setting: `KEY_H=N ./build.sh` (N from 72 to 112, default 72, the size on the Kindle now).
  Inkwell's original is 112. Letters, gaps and the top row scale the way the 72 px build already does it.
- The slide's rules do not depend on the key height.

## 3. The Mac stand-in (sim-term)
- With `SIM_PTY=1` in the environment, sim-term prints one line `pty HEX` for each write the Terminal makes to the
  shell: HEX = the bytes of that one write, two lowercase hex digits each, no spaces (a space is `pty 20`, three
  cursor-right keys in one write are `pty 1b5b431b5b431b5b43`). Without SIM_PTY nothing new is printed.
- A new script line `keys` prints one line `key NAME LEFT TOP RIGHT BOTTOM` for each key now on screen, in real px
  (NAME for the space bar is `space`), then `keys end`. Tests find the space bar with it.
- Script lines `down`, `move`, `up`, `tap`, `wait` and the output lines of SPEC.md section 9 are unchanged.
