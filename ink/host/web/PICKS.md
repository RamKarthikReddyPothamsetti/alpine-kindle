# What he picked for web pages, and who does it
From SPEC.md section 0 (the numbers), CLAUDE.md (C) and FOUNDATION.md (F), read 23 Dec 2026. FOUNDATION beats SPEC, a later number beats an earlier one.
**Read this before you change a rule.** A pick that belongs to the computer's half has a test in `test/test_picks.py` under its number, or the one named here ("hands" is test/test_hands.py with its part). When he picks something new: one line here first.

## The computer's half
| No. | What he wants | Where | State |
|---|---|---|---|
| 11, 85, 43 | every list goes with the finger, also one inside a page; no buttons for it | chrome.js `find`, `others`; GRABS | there |
| 12a | cookie buttons in the lower half react | layers, taps on them | there |
| 12c, 34 | pictures neither too dark nor too light, by themselves; dark drawings come light from the first moment, photos never turned | dots.c | there |
| 16 | the keyboard opens at every tap on a field: also when it has the cursor already, when the page gave it, in a frame, in a window for signing in | chrome.js `press`, `field`; FIELD | there: hands `fields` |
| 17 | Back does not land on a page that only sends him on again (a check for robots) | page.py `reads_address` | there: hands `ways` |
| 18, 96 | the start page is always the first page: Back goes there page by page, one more Back leaves Web | page.py `do`, LEAVE | there: hands `ways` |
| 24 | two fingers make every page larger and smaller, also one that forbids it, 100 to 500 %; what lay under them stays; almost 100 (under 108) is 100; then a finger moves it in every direction | page.py `larger`; LARGER | there: hands `larger` |
| 25, 90 | a long pull at the top loads the page again, and he sees when it is done | DO 3, LOADING 100; the pull itself is the Kindle's | there: hands `ways` |
| 26, F3 | the link turns dark while the finger is on it, not only at the tap | TOUCH, PRESSED | there: test_web, every tap |
| 28, C | pages are pure black and white dots | dots.c | there |
| 29 | no thick line at the top: what a site draws to show how far he has read is left out | page.py `hides_bars` | there: hands `alone` |
| 30 | a bar shows how far a page has loaded, truly | chrome.py `progress`; LOADING, in % | there: hands `ways` |
| 33 | no white while he scrolls | paper.py, reads ahead | there, also when a page is laid out anew at that moment: hands `moves` |
| 36 | a page moves up and down only, unless it is wider than the glass | GRABS ways | there |
| 40, 98 | words that are no address go to Google | the file `settings`, not in the code | there: test_picks |
| 46, 95 | he writes in the field itself, no box above the keys; also passwords and fields in frames | FIELD | there: hands `fields` |
| 4 | holding delete keeps deleting, and nothing comes late | KEY | there: hands `fields` |
| 103 | signing in through a window of its own works, and it goes when it is done; a page cannot open one by itself | page.py `opens` | there, only after his tap: hands `fails` |
| 121, 145, 147, C | out of dark mode every page is light: a dark site, a half dark one, also both side by side; where two grounds meet a thin line | dots.c (one rule, no site) | there |
| 126, 88 | he may turn the Kindle: the page lies anew, he reads on at the same words | page.py `shape` | there |
| 143, 148 | no box around everything that can be pressed: a sign takes the ground it lies on; a bar that one can see a little through is even; what was made better for one site holds for all | dots.c, parts.py `veils` | there |
| 153, 160 | a row of buttons that sticks stands there once, and is as light as the page | lay.py | there |
| 154 | what he reads does not jump while something below or above comes (comments) | lay.py `carried` | there |
| 159 | rows of pictures and of buttons go to the side under his finger | GRAB | there |
| 176, F3c | words of a page to Ask Sonnet with all that stands around them, the title and the address | WORDS | there: hands `words` |
| F3 | hold a word, slide on, lift: what he marked follows the finger, over lines and paragraphs; holding a link gives the link | HOLD, HOLD TO | there: hands `words` |
| 61, 73, 97, 117, F6b | two fingers up: the page goes to the computer: title, address, all its text, what he sees now as text and as a picture; the picture goes on the clipboard, too | share.py, DO 7 | there: hands `keeps` |
| 13 | a picture that moves (GIF): at least a still one, never a blank; moving only when he asks (his rule since 24 Dec: nothing moves by itself) | dots of the first look; `moves` in films.js plays the file | there: a tap plays it, the next one stops it: films `moves-` |
| 135 | films run in the page, not in the Video app | `films.js`, `films.py`, channel 6 | there: films |
| 133 to 136 | tap: stop and on; hold and slide: faster; buttons only near the lower edge | PLAYER 1 to 4 | the answers are there: films `hands`; the gestures are the app's, as Video has them |
| 51, 146, 147, C | light and dark, half black and half white, a fade between them | `../film/dots.py`, unchanged | there, as in Video |
| 141, 142, 151, 156, 158, 161, 162 | what is said: on by default, none during an advertisement, also when it comes late | FILM flags 16 and 32, CAPTION; `said.py` for films that bring no words | there: films `film-words`, `film-said`; how it is written and where: the app |
| 144, 157 | a film in full screen: whole, upright or sideways | PART with 1; the place Ink gets | there: films `large`, `film-full` |
| 155 | a swipe brings the next Short | SCREENS: every page that goes from screen to screen says so; the app ends a swipe on one | this half there: web `snap`, `snap-inside` |
| 164 | a thin line under the film | `page.py` LINE | there |
| 168 | films in dark mode | the page is turned, the film is not | there: films `large` |
| C | a film that stands keeps its last picture while he scrolls | the rows under it get its dots | there; Ink must let the film go when the paper moves |
| 44 | the sound stays on the computer | `films.js`, "its sound" | there; never heard by anyone yet (tests are silent) |
| 15 | he signs in once, in a normal window on the computer, and must not do it all again | signin.py, SIGNIN.md | the way is there: hands `fails` (with a pretend Chrome); **taking over what is there: with him** |
| 191 | plain and correct English in every sentence | SAY | there |
| 85, 97 | a page as a book for Books: its running text, pictures, tables, chapters, its language; a second time it is a second book | epub.py, chrome.js `article`; DO 5 | there: hands `keeps` |
| his words, 23 Dec | always generalise: no list of cases, sites or shades | DESIGN.md, "Numbers in the rules"; pages by chance | there: test_chance, chance |
| 189 | no squared paper on web pages | | there |
| 206, 209, 210 | one rule that looks at the dots; nothing taken over from the old half; situations first, numbers for all, the worst first | | there |
| 212, 215 | the old half stays until this one is better; a second engine can take Chrome's place | DESIGN.md, "The engine" | there |
| 167 | runs on Linux, too | linux.py | written, never run |
| C | nothing of ours takes the focus on his computer | --headless | there |

## Not met yet
15 taking over his sign-ins (written, only with him). 167 on Linux: written, never run. F6b a tap at the top: still to decide with him. And all that needs the Kindle's half (below): this half answers, but nobody asks yet.

## The Kindle's half
19, 90, 114: the bar is hidden; a tap in the middle third of the top 60 rows shows it. 30: how loading looks. 42: scrolling in two parts, as an option at the end. 45, 46, 95, 176: one keyboard, 84 dots, his own row of signs. 53, 128, C: when the display flashes. 98, 116: his favourites and their order, out of the code into a file.
107, 124: "Copied" stays 1.5 s, and only when it is true. 118, 88: Rotate in the Control Panel. 126: gestures turn with the Kindle. C: back from the left edge, forward from the right edge; two fingers up, down, to the side. 18: Back with nothing left leaves Web. 24: Ink shows the blocky picture until the sharp one is here. 25: the pull. 43, 85, 115: the glide.

## Not about pages
14, 20 to 23, 35, 49, 92 to 94, 108, 112 (`kindle web` and `kindle watch` still ask the old half: to move when this one is installed), 118, 123, 129, 140, 151, 163, 169 to 175, 196.

## Where two picks contradict each other
| | The newer one, taken |
|---|---|
| 40, 44 (20 Dec): every film opens in the Video app. 133 to 136 (21 Dec) and F3: films play in the page | in the page |
| 51 (20 Dec): films never turned. 146, 147 (21 Dec): white on black comes light, each picture judged | 146, 147 |
| 24 (20 Dec, 13:52): in every direction. 36 (20 Dec, 14:47): up and down only | 36 at the normal size, 24 when it is larger |
| 26, F: ripples where he presses; 22 Dec evening: out | dark, no ripples |
| 90 (a tap at the very top), 114 (middle third, 60 rows), F6b (a tap at the top goes to the beginning, "to decide with him") | 114; F6b is still open |
| 155 (21 Dec): a swipe brings the next Short. DESIGN.md: pages do not snap, the paper runs freely | **his pick.** On every page that goes from screen to screen (situation 37): his finger moves the paper freely, a swipe ends on the next screen (SCREENS) |
| 143, 144: YouTube only. 209, F8b: no rule for one site | F3: a site's name may stand in one file, only for what cannot be general |
