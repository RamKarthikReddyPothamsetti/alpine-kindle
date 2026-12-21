# Companion, Mac half: state (20 Dec 2026)
Contract: SPEC.md (sections 1, 2, 3, 5). Everything of section 3 is built. How to use: `companion/alpine` prints its commands.

## Files
- `alpine` command line; `link.py` ssh, heartbeat, saving; `service.py` protocol, one engine thread, last page; `browser.py` Chrome and its one page;
  `page.js` runs inside pages in a world of its own (fields, pictures, article, reading view); `picture.py` PNG to 1 bit, PackBits; `moving.py` GIFs and the like: which move, play, rest; `epub.py`; `start.html`.
- Made while running: `state.json` (address, scroll place), `alpine.log`, `run/` (socket, status, lock, sign-in mark).
- A try without the sign-ins: `ALPINE_DIR=/some/empty/folder companion/alpine run` (profile, log, socket, state are then in there).

## Tests
- `alpine selftest` (all, about 30 s) or `alpine selftest NAME`: pieces, gif, edges, surf, typing, reading, trouble, broken, links. No Kindle, no network.
- Written by the author of the code. An independent test from SPEC.md is still needed.
- Never test with `mailto:` or another address type that a Mac program handles: Chrome starts that program at once. Use `alpinetest:`.
- The two time limits in `pieces` count computing time, not waiting time, because other work on the Mac made the waiting time useless.
- On a very busy Mac (load over 100) a test can run out of time: repeat that suite alone before you look for a fault.

## Done on the real Kindle (cable only, client from memory, nothing drawn, nothing stored)
Link, drop and return, port free 22 s after the Mac falls silent, frames, typing, `run`, `status`, `signin` with a throw-away profile.

## Not verified
- `run` and `signin` with the real web/profile (by rule not started). First thing to look at: does macOS ask for the Keychain?
- Wi-Fi and Tailscale as the way (only with a stand-in for ssh). Sleep and wake of the Mac and of the Kindle.
- `save` onto the real Kindle (only the same script in a local folder), and the EPUB in the Kindle's Books (only well-formed XML and zip).
- Sites behind a sign-in (x.com, claude.ai, Google), tapping a file-upload field. Real pages tried: start.html, example.com, Wikipedia "E Ink".
- Together with apps/web/web.c.

## Facts that cost time (do not undo)
- `--force-device-scale-factor=2`: without it Chrome redraws the page in another size for each picture (59 ms instead of 15).
- No `clip` for pictures: right after a swipe it cuts out a white band. Never two pictures at the same time.
- While another page is on its way Chrome answers nothing about the old one (`Page.leaving`). Without this a slow site looks like a stuck page.
- Chrome scrolls by whole CSS units (2 or 2.5 dots); the rest goes into the next swipe.
- Helpers of a killed Chrome can stay behind and keep the Mac busy: the whole process group is ended.
