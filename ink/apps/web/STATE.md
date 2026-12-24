# Where this stands (24 Dec 2026)
**In use on his Kindle since 24 Dec, with films.** The app speaks to `ink/host/web` over Ink's line (channel 5, host/web/PROTOCOL.md); a film goes from there to Ink on channel 6. How it is made: web.h, at its top. What it can meet: SITUATIONS.md. who.h is only the drawing beside the titles.

**Rules that he has set, and where they live**
- Nothing moves by itself; what he taps plays (`films.js` there).
- Nothing of the page is laid into a film that runs. When he has stopped it, "Skip" and the like are there.
- A short film is seen whole, with its words and buttons beside and below it, comments under it.
- A picture that he taps stands in the film's place until the film comes.
- Rotate turns the page, the favourites, the saved articles; a film that he watches it makes as large as the glass.
- Never white without a word: rows that he should see and that are missing for a second (`page_hole`, `white_new` in web.c) are explained in the middle of the white, until they are here. The same words at the bottom when the computer was asked twice and says nothing.
- What he can read stays when the computer goes. When its half is back it begins at the row where he is.

**What he types as an address is his alone** (`w->address`), whatever the page does meanwhile; `w->line` belongs to the field of the page. Once he has pressed go it is kept too (`w->goes`) until the computer has answered.

**Tests**
- `sh test.sh`: by chance, with a pretended computer, and broken copies. No Chrome, no window. **Not run since the version of 24 Dec, morning:** he asked for fewer tests that day.
- `sh test.sh joint [PICTURES]`: with the real computer half and its Chrome, on made-up pages, cut off from the net, silent. Not run as a whole since then either; single situations were looked at one by one.
- `python3 test/times.py BIN`: how long he waits. `python3 test/shots.py BIN OUT`: a picture of every page, light and dark.

**Open**
- Seen only on the pretended Kindle: a break of the cable or Wi-Fi, Chrome's end alone and a slow page while he reads (all three go through `white_new`); a list of saved articles that lies sideways.
- White that Chrome itself has painted (a site that is still loading) counts as a page, so nothing is said there.
- A tap on a film shows its controls or stops it; the page hears of it only when it lands on something that lies over the film.
- A film that starts silent on its own page waits for his tap. A film that he reaches without tapping a picture has an empty place until it comes.
- A short film has no line for its time while it runs.
- What a page shows with a gradient as its half see-through ground is not made even (host/web, parts.py `veils`): only grounds of one colour.
- A drawing that paints itself (canvas) still changes now and then.
- A film did not start on 24 Dec at 11:02: no cause found.
- Ink's core (`too_early`, core/ink.c): a tap in the first 200 ms after a new page (400 ms on the same spot) does nothing, wherever it lands, on the bar too.
- A page behind something small (a round button) or with a list of its own in sight is moved by the app (hand.c), not by Ink's paper: a second way of doing the same.
- A finger that lands on a bar does not move the page.
