# Where the computer half of Web stands (24 Dec 2026, midday)
**In use on his Kindle since 24 Dec, with films** (`web.py serve films`, kept up by `alpine on`; its log is companion/run/on.log). How to run the tests: the first lines of `test.sh`.
**Since the last whole run of the tests** much was built the same day at his wish, with short looks and single tests instead of whole runs. What changed: nothing moves by itself (DESIGN.md, "What moves by itself"); a page that is nothing but a film; nothing is laid into a film that runs; a tap plays a GIF; the picture he tapped stands in for the film until it comes; three windows ahead; a fault costs one picture and not Chrome; a change is shown when it is over; pale grounds behind signs are white; a new half begins where he is.
**Run on 24 Dec:** test_moves 1516, test_dots 1371, test_paper 592, test_lay 828 checks, 0 failed; of test_films the pages that the new rules touch. **Not run since:** test_web.py, test_hands.py, test_chance.py, the whole of test_films.py.
**In the log, no word of what he reads:** "a page, ms after his finger", "he waits for ... rows", "a film: 720 x 1280 for a place of 677 x 1204", "A fault: ..." with the lines of our code.
**On his Kindle, 24 Dec:** eight pages opened: half of them whole within 0.42 s, the worst 1.08 s. YouTube gives films larger than their place on the glass.
**Missing, though Web of before had it:** an address sent from the computer opens on the Kindle (`alpine send https://...`); a lecture on YouTube saved as a book of its slides.

## Round 3: films, what moves by itself, and what the Kindle's half has found
**Built:** `films.js` (in every document of the page: what plays, its pictures, its sound, later by the lag), `films.py` (which film, where, its pictures and its clock to Ink on channel 6), `said.py` (what is said, when the page brings no words: asks ../film), `moves.py` (when what moves by itself is worth another look). Dots by ../film/dots.py, unchanged. How and why: DESIGN.md, "Films" and "What moves by itself".
**His stop** (the fault that Video had): STOP from Ink and PLAYER from the app are counted, and the numbers come back in CLOCK and FILM. So no word of before undoes what he did last, on either side. What the page's player said before it heard us counts for nothing either, and a page that sets a stopped film going is stopped again.
**The four of the Kindle's half,** each with a check that fails without the repair:
- A. *Back skipped a page.* Proved: when his tap led away at once, Chrome never answered it, and the note that he had been on that page was never made. It is made before the tap now (`Page.does`).
- B. *A first row below 0 in MOVED.* A thing that begins above the page took the rows above it along (`lay.gone`).
- C. *Lost rows under way for ever.* When WANT comes and a message has been under way for a second (on a slow line twice as long as one took of late), it counts as lost (`Paper.want`).
- D. *Round corners* are painted over with a clean ground, and a line comes where the thing ends (`lay.beside`); *scattered rows* go together when at most 7 lie between two (`Paper.beside`); *the page's words:* DO 8, READS.
**Found on the way:** Chrome sometimes sends no small pictures at all after it was asked for another size; then nothing that moves was seen any more, on all later pages. Asked again now (`Tab.casts`). The rule "fewer pictures from now on when some did not fit" is out: on a poor line it halved them (7 a second instead of 15).
**Point 5 of the job** ("dots ended before its time"): most likely a photograph of a made-up page was missing, because Chrome ends a page by itself now and then. take.py takes that page once more, and test_dots.py names what is missing. It has not come again.
**Tests:** `test_films.py` (every page of `test/players.py`, his hands, bad lines, films by chance), `test_moves.py`, `test/memory.c`, `test_hands.py given`; `test/glass.py` is the film part of a pretended Ink, made after ink/core/film.c with the numbers of STOP. FILMS=folder keeps the films that ffmpeg makes.
### Changed messages
At the top of PROTOCOL.md, "New since 2258306". Channel 6: STOP and the ninth byte of CLOCK, as in main's ink/host/film/DESIGN.md (not in this copy yet).
### Numbers
21 pictures a second; late 10 ms as a rule (491 at worst, see above); a whole picture 18 ms after he stops it (Wi-Fi 73, poor Wi-Fi 394), a new one 23 ms after he goes on, 114 ms after his tap on a film that waits; the lag 250 ms (poor Wi-Fi 940); the next short film stands whole 1.2 s after the swipe has begun. The Mac was short of memory (10.4 GB swapped) and other helpers were building.
### Open in round 3
- Nobody has checked by ear that sound and picture fit: tests are silent. That it leaves the page together with the picture is measured (24 ms off).
- Only films are held back: other sound of the page (a radio, an `audio`) is heard at once, as ever. In a film whose pictures the browser keeps to itself (another site without its permission) the sound can't wait: there the lag is 150 ms, so his ears are that much ahead; and when such a page sets a stopped film going by itself, up to a quarter of a second of it is heard.
- Protected films (a paid service) show nothing: he is told so.
- What lies over a film is found only in the document of the film. A sign of the page around a frame lies under the film.
- A page of another site inside a page of another site: its films are not found.
- Pages with several films at once show one.
- On a page that stops its film when it leaves the window, the film he swipes away stands early, and if he takes the swipe back it may begin anew: that is when we fetch the next screens.
- While a film runs on such a page and he rests, nothing further ahead is fetched.
- Points 3 and 4 of the job (rows that shift by no whole number, the order of rows for quick swipes) are not begun.

## Built and tested
Situations 1 to 38 (test_web.py), 39 to 68 (test_hands.py); his picks (PICKS.md says which test holds which); pages by chance (test_chance.py, chance.py).
`linux.py` was never run. Taking over his sign-ins (SIGNIN.md) was never tried: only with him.

## Numbers (worst first; other work on the Mac all the time)
Our own pages, `test_web.py` (588 checks, load 16 with 14 cores):
- **First rows after Chrome's first paint:** 155 ms (limit 150), the next 124, half of 52 under 78. Of it: waiting for Chrome 139, computing 57, taken by others 26, the line 4.
- **Rows ahead after a rest:** 1.05 s (a wide table moved to the side: the whole paper is new; limit 1 s), the next 0.83, half of 30 at once. **White rows:** in 0 of 68 swipes.
- **A tap until the change is there:** 0.27 s when it opens another page, else 0.09 s; until it turns dark 15 ms.
- **Another shape** (dark, turned, larger letters): 0.18 s. **One half is back:** 1.3 s.
- **Rows that differ from a second look:** 1.1 of 1000.

What his hands do, `test_hands.py` (658 checks, load 28):
- **Back after Chrome stood still:** 16 s (it is given 10 s to answer). **100 MB:** first rows 1.3 s, out of it 1.0 s. **Out of a script without an end:** 0.43 s.
- **Back or forward:** 1.1 s when Chrome has to be asked twice, else 0.20 s. **A page with two pictures as a book:** 0.7 s.
- **Two fingers until it is sharp again:** 0.27 s. **A tap on a field until the keyboard:** 161 ms. **A letter until the page has it:** 74 ms. **A held finger until the word is marked:** 25 ms.
- **Told that a page does not come:** 0.16 s; that a website has not answered yet: after 10 s.
- **When something comes in above him:** 0.1 kB instead of 65 kB; still 65 kB when it is no whole number of rows high.
- **Typing on a page of 510,000 rows:** 105 ms until he sees the letter (106 on a short one).
Under a load of 80 to 130 the times are up to five times as long now and then (first rows 782 ms once); nothing else changes.

Pages by chance: `test_chance.py 0 250`: 2 of 3025 checks failed (pages 58 and 185); `chance.py 0 300`: 16 of 30724 lines of letters are not as they should be, on 6 pages: words on top of other things, or hardly another colour than their ground.

## Real websites over a pretended Wi-Fi, nine swipes down and four up, before and after "rows that only moved"
The same hour: claude.dev 979 to 700 kB; theverge.com 1736 to 1463 kB down, 462 to 0 up; stripe.com 1361 to about 1100 down, 1595 to 60 up. At the end of the day: stripe.com 1299 down, 490 up (it changes at each visit), white rows in 1 of 13 swipes, 0.14 s; claude.dev 79 kB down (a shorter page), no white; our `lazy` 1299 down, 0 up, no white.
On 23 Dec, 21:50, also Wikipedia, GitHub, BBC: three quick swipes each, no white row. On BBC the page once ended for him at an advertisement, most likely one as large as the window behind a hole in the page. That advertisement did not come again; on a page of our own of that kind he passes now.

## Open
- **No whole number of rows:** about a quarter of the lines shift by one dot then, and all are sent again.
- **Pages by chance, what is left:** 58 (a photo that is mostly covered by boxes: photo or drawing hangs on how much of it shows), 185 (a card half behind a bar), and in one run of three 213 (stripes with hard edges as a ground).
- An address typed without `http://` is tried with https only, as Chrome does it here. A website that knows only http must be typed whole.
- Files cannot be sent from a page ("Files can't be sent from here.").
- Chrome's picture is a PNG that it packs and we unpack: the largest part of the first rows.
- Books shrinks a picture into what is left of a page (MuPDF): for Books to mend.
- Chrome ended a page by itself once today (page 58 by chance), and it was there again by itself. Why is not known.

## Learned, and not in the code
- A failure that comes once in ten runs is the usual kind here: run a page eight times before believing it. The load of the computer decides which order things come in.
- Pages by chance find in an evening what pages made by hand never show. Before a rule is changed: `test_chance.py 0 250` and `chance.py 0 300`; after it, look at the pictures (`SHOTS=folder`).
- Chrome's small pictures (screencast) come up to 100 ms late and show the place before. Only those younger than our own picture count.
- Chrome tells everything in the scale it was started with, and keeps a scrolled window on whole dots of that scale.
- When a page goes to another process of Chrome, `frameNavigated` can be missing: a new document is known by its loaderId.
- A page that lies under another one is painted very slowly until it is brought to the front.
- Now and then Chrome begins to go back and does nothing, most often from a page that did not come. Asked again, it goes at once.
- What is written in a field is in no list of words that Chrome gives: the field itself counts as a line of words.
