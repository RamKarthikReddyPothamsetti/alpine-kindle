# Where the new computer half of Web stands (23 Dec 2026, evening; rounds 1 and 2 are done)
Not committed. How to run the tests: the first lines of `test.sh`. The Kindle's half (ink/apps/web) is still the old one: nothing here has been on the Kindle yet.

## Built and tested
Situations 1 to 38 (test_web.py), 39 to 68 (test_hands.py); his picks (PICKS.md says which test holds which); pages by chance (test_chance.py, chance.py).
Not built: films, moving pictures that move (round 3). `linux.py` was never run. Taking over his sign-ins (SIGNIN.md) was never tried: only with him.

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
