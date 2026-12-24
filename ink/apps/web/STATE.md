# Where this stands (24 Dec 2026)
**Built, the version for pages:** the app speaks to `ink/host/web` over Ink's line (`ink_talk`, channel 5, host/web/PROTOCOL.md); nothing here knows the old computer half any more. Start page, bar, words on the screen, menu, keyboard and saving look as they did, dot for dot. New: places and editions, rows that moved, bars and small things in front of the page while it runs under them, lists and tables that a finger moves, a page larger than the glass, typing that is seen at once and corrected by the page, pages that go from screen to screen (SCREENS), the words of the page when he sends it with two fingers (READS).
It runs on Ink as it is in main since dcad606; no copy of Ink with changes is needed any more.

**What he types as an address is his alone** (`w->address`), whatever the page does meanwhile; `w->line` belongs to the field of the page. Once he has pressed go it is kept too (`w->goes`) until the computer has answered: Ink knows only after a moment that a line is broken, and what is said into that moment is heard by nobody. HERE says it again. When nobody can hear it, the keyboard and his words stay.

**How it is made:** web.h, at its top. What it can meet: SITUATIONS.md. who.h is only the drawing beside the titles (a person with a globe).

**Tests**
- `sh test.sh`: by chance, with a pretended computer, 25 broken copies, each of which stops at the first thing that fails. No Chrome, no window. Last run: 383 checks, 0 failed. It took 2:36 while the Mac was busy with other work (load 21); the contract says 60 s, so that is still open.
- `sh test.sh joint [PICTURES]`: with the real computer half and its Chrome, on made-up pages, about 3 minutes; `WEB_HOST=FOLDER` takes that half from another folder. `python3 test/test_joint.py BIN PICTURES tour [NAME ...]`: every made-up page, about 20 minutes. It looks for the bar and the keyboard before it types, and says how many taps did nothing. Last whole run: 298 checks, 6 failed, all six because the test took black dots of a page for the bar or the keyboard; with that put right those pages, and `reloads`: 46 checks, 0 failed. Not run as a whole since.
- `CHANCE=7 python3 test/test_web.py BIN typed`: another order of what happens while he types.
- `python3 test/times.py BIN`: how long he waits. `python3 test/shots.py BIN OUT`: a picture of every page, light and dark.

**Films are not in this version** (its place on the page shows the still picture that the computer puts there). They are built and half tried with the real half: ~/Kindle-agents/n-webglass/web-films-wip.tgz. What this version does with an address is merged in there and compiles, but its tests have not run since; the newest test files (test_joint.py, `ONE` and `bar_goes` in test_web.py, test.sh) are only here.

**Open**
- Ink's core (`too_early`, core/ink.c): a tap in the first 200 ms after a new page (400 ms on the same spot) does nothing, wherever it lands. On a page that loads itself again that takes taps on the bar too, although the bar has not changed. With the tour's old way of opening the bar (one tap, never looked at) every address after such a lost tap led nowhere: the bar never opened, so nothing he typed had a place to go. The guard should cover only what has changed on the glass.
- Never opened on a Kindle: how long he waits was measured on the pretend one. Only its drawing was timed on the real one, by a program that computes and shows nothing: the whole glass 10.1 ms, a strip of 300 rows 0.8 ms, 64 rows unpacked 0.11 ms.
- A page behind something small (a round button) or with a list of its own in sight is moved by the app (hand.c), not by Ink's paper: the same steps of 143 ms and the same run-out, but a second way of doing it. If Ink's paper could run under such things, hand.c could be half as long. Rotate turns only a page that Ink's paper does not hold.
- A finger that lands on a bar does not move the page, as it was before.
