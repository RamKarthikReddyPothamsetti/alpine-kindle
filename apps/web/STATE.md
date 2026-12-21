# State of apps/web, the Kindle half of Web (20 Dec 2026)
Contract: companion/SPEC.md sections 0, 2, 4, 5 (with `page down X Y` / `page up X Y`). Nothing ran on the Kindle; nothing was tried against the real Mac half.

## Files
- apps/web/web.c: the app. apps/web/link.h: socket, lines, frames, PackBits; everything from outside is checked there.
- apps/kbd.h: for every app with keys: hold "del", space-bar cursor, a tap beside the keys, one text line with a cursor, pure black-and-white text. How to use it: its head.
- apps/web/fake_mac.py: the Mac's side in Python (`python3 apps/web/fake_mac.py [PORT]` by hand, or FakeMac in a test).
- apps/web/selftest_web.py: self-written tests. One test alone: give its name. `--shots DIR` writes the screens as PNG.
- apps/sim/fake.c: sockets in the stand-in (real poll and fcntl for sockets only; before the virtual clock moves, the other end gets SIM_SOCK_MS of real time, default 20).
- apps/build.sh: not changed, `app web` and `simapp web` work as it is. INK_WEB_PORT replaces port 18080 (tests).

## Done
All of section 4. Both builds without warnings from this code; every line but the exec in the child process and one line for a missing shell is reached by a test.

## Decisions where the contract was open
1. Keys open for a page's field, tap above them: `blur`, then `tap X Y`, in one write, and the keys close. The other order would take the focus from the next field.
   Cost: a page that closes its list of suggestions on blur may miss the tap. The Mac half could skip a `blur` that a `tap` follows directly.
2. Address open: a tap outside, or a swipe right, only closes it; nothing goes to the Mac. `field 1` does not interrupt it.
3. `field 0` closes the keys without `blur` (it could hit the next field). `field 0` and `field 1` in one read: the keys stay open.
4. The line over the keys shows only what he types now, not what the field held. Enter empties it; so does up or down in an `area`.
5. A swipe is up or down when it goes at least as far up or down as sideways; a sideways one that is too short or too slanted does nothing. Lifts are cut to the view.
6. `look` goes out after `ok`, and 5 s after a touch that got no answer at all. 10 s of silence after it, or in the middle of a line or frame: offline page.
7. A connection that ends is made again at once if the last try is 5 s old; the page stays. Else the offline page. The offline page goes when the Mac says more than `ok`.
8. Frames with an unknown CODE, words too many, or PackBits over twice the size + 1024 bytes end the connection. Control characters in texts become spaces.
9. Save is greyed like Reader (no article found). Reader and Zoom are black while on. The line over the toolbar is thick while the page loads.
10. The 12-count starts again after Clean and after the flash when the keys close. At the start: GC16 without a flash.
11. `stop` has no button in section 4, so it is never sent.
12. web.saved: one file name a line, oldest first, 200 at most, written by this app on `saved`; names with "/" or a leading "." are refused.

## Not done
- Nothing of section 4. Idea only: "." and "/" need the ?123 layer, also for an address.

## Not verified
- On the Kindle: speed of drawing and unpacking, A2 look of toolbar and line, the panel's marker, real touch, sleep, Books from the offline page.
- Memory on the Kindle. On the Mac 5.1 MB at most, 1.6 MB of it the stand-in's screen. Program: 187 456 bytes, 1.0 MB of static memory.
- Against companion/ (the real Mac half).

## Tests, last lines
- `python3 apps/web/selftest_web.py`: "524 checks, 0 failed (self-written)" (about 80 s on a busy Mac; address and undefined-behaviour checks on)
- `python3 apps/tests/test_harness.py`, the five other apps rebuilt with the changed stand-in: "124 checks, 0 failed"
- `apps/tests/run_all.sh`: all pass but gestures-3, "186 checks, 3 failed"; the same 3 fail with the stand-in from before my change
  (they expect the old swipe that hid the Terminal's keys).
- The tests run a real socket beside a virtual clock. If one fails on a very busy Mac, run it alone by its name, or raise SIM_SOCK_MS in it.

## Next step
1. Merge into the main apps/: copy apps/web/, apps/kbd.h; take the 4 places in apps/sim/fake.c (head comment, sim_is_socket / sim_ready / sim_sock_wait,
   sim_run's and sim_poll's use of it, sim_fcntl). The main build.sh needs `app NAME` / `simapp NAME` (and sim-app.c, sim-fs.*), which came with stage 1B.
2. Independent tests from the contract. 3. Together with the real companion/. 4. On the Kindle: /root/apps/web.
