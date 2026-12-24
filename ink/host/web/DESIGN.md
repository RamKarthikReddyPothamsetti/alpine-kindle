# The computer's half of Web

One sentence: **the page is one long paper of black and white rows; the computer paints rows, the Kindle moves them.** Everything below follows from that.

## What was wrong before
The old half grew from single cases. It guessed what a picture is from the page's elements, with a rule for each surprise; it kept a second book about what the Kindle has; it scrolled there and back for each piece; and each new site brought a new exception.

## The parts, each with one job
| Part | Knows | Does not know |
|---|---|---|
| `chrome.py`, `chrome.js`, `parts.py` | the engine: how to talk to one Chrome; what we ask inside a page; where letters, pictures and boxes lie | the Kindle, dots, rows |
| `lay.py` | from boxes at two moments: what stands on the glass, where the rows have gone, whether he goes along | names, sites, Chrome |
| `paper.py` | which rows are painted, which the Kindle holds, what it needs next, where to look for what is missing | Chrome, how dots are made, the line |
| `dots.c`, `rows.c`, `colours.c` (through `fast.py`) | colours in, black and white out | pages, elements, sites |
| `page.py` | one tab as he sees it: what to do next, and doing it | the line, how Chrome is asked |
| `talk.py` | the messages as bytes (PROTOCOL.md) | what they are about |
| `web.py` | the loop: the line on one side, the page on the other; his place over a restart | details of the others |
| `epub.py`, `share.py` | a page as a book; a page as a note with its picture for his computer | where the text comes from |
| `signin.py` | whose turn it is with the profile: ours, or the window in which he signs in (SIGNIN.md) | everything else |
| `system.py`, `mac.py`, `linux.py` | where Chrome and our folder lie on this computer | everything else |

**One loop, no threads.** `Chrome.turn()` is the only place that waits, for Chrome and for the line at once. So what the Kindle says of the paper (AT, WANT, GOT) is heard, and rows go to it, also while Chrome still thinks. What he does (a tap, a key) waits for its turn, one after the other.
`Page.plan()` names the most urgent thing: another document has come; what he did; the first look; pictures that have arrived; where he is; rows that have moved; rows he may soon need. What is due later never holds up what can be done now: a page may move in front of him all the time and still be read ahead.
**When Chrome ends, or a fault of ours comes up,** neither the program nor the line ends: Chrome starts anew where he was. When it happens again within a minute, it is this page: then he gets a sentence and an empty page. When Chrome does not even start, he is told, and it is tried again every 5 seconds.
Whether Chrome has ended is asked of the process, too, not only of the pipe: a helper that lived longer would hold the pipe open, and we would wait 10 seconds for an answer.

## The paper
- A row is named by its place in the page and by the **edition** of the page. A new edition begins when the page is another one, was laid out anew, or when rows of it got another place. Within one edition a row can only be painted again, never move.
- The computer keeps the same shelf of 16384 rows as the Kindle: what stands in each place there. A look at the page compares, and rows that differ are due. That is the only way anything is ever sent: first sight, reading ahead, an advert that changes, a menu that opens.
- A row behind a bar or a sticker is looked at again from a place where nothing covers it. Only if there is no such place (the first rows under a bar) is it taken as it looks.
- What the edge of the window (or of a bar) cuts can look smaller than it is, so that a ground passes for a thing. The 48 rows beside such an edge are shown at once, but looked at again from elsewhere. Where the page begins and ends nothing is cut.
- **When something comes in above, or goes, the rows below only have another place** (`lay.gone`, `Paper.goes`). Boxes tell: one that is as large as before and has no other box in it says how far its rows have gone; between two that went the same way all went along; what lies beyond the last known one goes with it. The Kindle hears where its rows are now (MOVED, about 100 bytes) instead of getting them again (65 kB and white rows). Each row keeps the pattern it was born with, so a photo looks the same wherever it goes. When the way is no whole number of rows, Chrome draws some lines a row higher or lower than the others: the picture says which way fits best, the rows are shown there at once, and looked at once more.
- A page is another one inside the same document when most things are gone that were seen in the rows that both looks show, and most of those rows look different: then nothing of before counts. (A row with a speck on it, as when snow falls, is not another row.) Different dots alone say nothing: a large film or a carousel does that all the time. Ink is the rarer of black and white here, so all of this holds in the dark, too.
- Kept ready: three windows in the way he goes, one behind. What one side has no room for goes to the other: at the top of a page he can only go down.
- Every ROWS has a number, and the Kindle gives it back when it has taken it. What is still open before it got lost, and is due again. So no break of the line leaves a hole, and nobody has to count.

## Looking: the window of Chrome is ours, not his
The Kindle stands where he is. The window is either **at home** (where he is, and the page hears that he scrolled there) or it **looks ahead** (chrome.js holds the scroll event back, so the page does not notice). It goes home when he comes to rest somewhere else, when his window looks different, once a second while there is more to read ahead, and before each tap. When a page is opened at a place (after a restart, or when he comes back to it), the first look is already from there. A tap names the row and column of the page, never a place on the glass.
- (Tried, 23 Dec: Chrome can paint below its window without scrolling, but it lays the page out at a height of 1 for it. The page sees that, loses its place, and `100vh` jumps. So the window really scrolls.)
- **Chrome's small pictures** (screencast) tell what moves by itself. Now and then, when they are asked for in another size just as the page changes, Chrome says yes and sends none (2 of 8 times). So the first one is waited for, and they are asked for again (`Tab.casts`).
- What will have come to its end in a moment (a menu that glides in) is there at once; gliding, snapping and holding on to a place are Ink's work, so chrome.js turns them off.
- **The one thing that scrolls** is the page itself, or a list in it that fills most of the window and has the longest way. All other lists get his finger directly (GRABS). When something lies over everything (a question), nothing scrolls and the rows are the window. But a fixed thing that the page itself cuts out (a poster behind a hole in the page) passes by like the rest of it, and never stands.
- **What stands on the glass** (`lay.stands`): what went along with the window from one look to the next, whatever makes it do so; what was placed by the window, until it is seen to stay with the page; what sticks, once it has left its place; and all around a list that scrolls instead of the page. Few rectangles are made of it: across the whole width at the top or the bottom a **bar**, all else a **sticker**. What covers most of the window or is tiny belongs to the page. So does what leaves the page as it is (`Paper.shows_through`: snow that falls over a bar): there the page's own dots are seen, and little else. Two looks from different places have to say so. A tinted sheet changes the dots, and something with words of its own would leave them in the page: both stand. Each is a small picture of its own, without the photo or the words behind it, so it looks the same wherever the page is. What lies outside its **round corners** (`lay.beside`, from what Chrome says of each corner, also of a round frame around a square picture) belongs to the page: it is painted over with a clean ground before the dots are made, so a line comes where the thing ends.
- **What moved** (`lay.stirred`, `lay.carried`): when the first things he sees all lie further down now, he goes along with them. The rows where a box came, went or moved are painted again, each time after twice as long a rest, so that something that never stands still costs little. What the window holds never counts here. A window that changes again and again in many rows is looked at half as often each time, up to once a minute, until he does something.
- **A thin line that stands on the glass and changes its width** shows how far he has read, or how far something has loaded: it is left out, for Ink shows both itself.
- **A list of parts is used again** (`Tab.moved_on`). On a page of 12000 rows Chrome needs 130 to 250 ms to list where its letters lie, and always lists all of them. As long as nothing in the page has changed, and no picture has come, only the window has moved: all goes along with it, except for what sticks or was placed by the window, and that is asked for one by one (1 ms).
- A page says by itself that something has changed anywhere; then one question without a picture tells what.
- Chrome sends small pictures of the window all the time. When one differs, we look at home again.
- Chrome keeps a scrolled window on whole dots of the scale it was started with. At another scale the window therefore stands only where those are whole dots of ours, too (`Tab.step`), else the same row would look different from another place.

## Words, fields, two fingers
- **Words he marks** are ranges in our own world of the page: the page notices nothing and nothing in it changes. They hang on the words, so they go along when the page is laid out anew. Their text is put together from how they lie (a new line per block, an empty one at a gap, a tab beside one another), so tables, columns and boxes need nothing of their own.
- **A field** is asked for its cursor, not guessed: Chrome's own tree inside a line to write in is the only place where a password or mail field says where its cursor is. What the page does to the text (shortens it, empties it) comes back in the next FIELD. A password: only how many signs, and never in a log.
- **Larger** is the same layout, drawn with more dots: the lines stay the same lines, the paper gets wider, and the Kindle moves on it by itself.
- **A list to choose from** opens in the page, as long as it is: Chrome's own would be a window that nobody sees.
- **A script without an end** is stopped after 5 seconds, or after 1 when he wants to go elsewhere; the page stays.
- **A page as a book:** what one reads is the part of the page that holds nearly all running text; how a thing looks (size, weight, does it break lines) says what it is, for many pages are made of nothing but boxes. Pictures are cut out of the window as he would see them.

## The engine: what page.py may ask
Another engine needs these calls and nothing else. All places are dots of the window, from its top left corner.
| Call | |
|---|---|
| `Engine(profile, w, h, scale)`; `end()` | starts it, with one page, `first`. `opened`: pages that a page has opened, not taken over yet. `says`: sentences for him |
| `chrome.turn(wait)`; `chrome.beside` | waits, at most so long, for the engine or for one of the files beside it |
| flags of a `Tab` | `fresh` another document is here; `painted` it shows something; `loading`; `leaving` the next one is on its way; `stirred` something may be different anywhere; `turned` address or title may be; `closed`; `pictures` those under way; `says`; `failed` why this page did not come: then it is an empty one with a sentence |
| `open(address)`, `goes_to(number)`, `again()`, `stop()`, `close()`, `history()`; `progress()` | where it is; the numbers of all pages it has been on; so much of this one is here |
| `shape(w, h, scale)`; `step`, `high` | how large; it stands on every `step`th row only; so many rows a look has |
| `ready()` | gets itself ready for the first look while the page loads |
| `go(place, his)` | the window there; gives a `Stand`: the row at the top, how long the page is, what scrolls and where, what lies over all |
| `look(near, ahead)`; `parts(near)`; `since()` | rows, colours and parts of the window (ahead: it has only scrolled, an old list will do); only the parts; has the page changed or gone since `go` |
| `watch(on)`; `moves`, `attends`, `film_at` | this is the page he sees now; what changes by itself in his window (moves.py); it shows what he sees; where a film is, so that this counts for nothing |
| `films`; `film(key, what, ...)`, `film_is(...)`, `film_node(key)` | {key: what films.js says of it}; a wish; a question; the element |
| `shows_window(on)`, `stood_at(when)`; `Engine.shot`, `.film`, `.window` | every picture of his window, as large as it is; at which row it stood then; what films.py hears |
| `press`, `tap`, `drag`, `leave` | his fingers |
| `hold`, `hold_to`, `hold_off`, `marked`, `words` | words he marks: their boxes; the words with what stands around them |
| `field`; `type`, `key`, `replace`, `move` | the field with the cursor: kind, box, cursor, text around it; what he writes |
| `keep(x, y)`, `found()` | holds on to what lies there while the page gets another size, and says where it is then |
| `text`, `on_glass`, `readable`, `article`, `picture(n)`, `photograph(box)` | the page as something to read, to share, to save |
| `hides(number)` | this thing is left out from now on |
A call can raise `No` (not now: most often the page is just becoming another one) or `Gone` (it has ended): web.py starts a new one then, at his place.
`parts` also says what holds each thing (`holder`): the element that sticks or was placed by the window and in which it lies.

## From colours to dots: one rule
Chrome is asked one thing per look: where letters stand and in which colour, and where pictures lie. (What is written in a field is in no list of Chrome's: the field itself counts as a line of words.) Everything else the dots say themselves:
1. **Areas:** what runs together without a step in colour is one area. A colour gradient is one, too.
2. **Ground:** an area is ground when words stand on it, when it is wide, when it is a narrow strip with the ground of a large box (Chrome says how large the box is, also where the window ends; the ground of a box is what lies along its left and right edge), or when it is the largest. Ground is white. Where two grounds meet there is a thin line.
3. **Things on the ground** are black by their distance in colour from the ground nearest to them; pale things are a pattern of dots. Letters are always black, whatever their colour. Emoji are small drawings.
4. **Photo or drawing:** neighbouring dots that are nearly alike are exactly alike in drawings and pictures of text; in photos they drift. A drawing that was made smaller drifts, too, but only along its edges, where something flat is near: that does not count. Nor does the picture's own ground, nor what lies in another photo. In a photo more than 20 of 100 calm dots drift, and more than 3 of 100 of all.
   (Measured on 207 pictures: 16 real websites, our test pages, and crops of our photos. Drawings, maps and app pictures: under 18 and under 2.6. Photos: from 23 and 3.8. Between them lie only strips of one photo that is mostly white.)
   A picture is judged once, by the largest part of it that was ever in the window: else the window's edge would cut it into a photo and a drawing.
   Photos keep their shades. Each of their dots has its own threshold that hangs on its place in the page (blue noise), so a photo does not change when the window moves.
**Before all that:** a ground that one can see a little through (a bar over a photo) is made even. Chrome says its colour and how much it hides; every dot that can be explained as that colour with something shining through becomes that colour. What is painted above it stays, and so does what darkens more than half of the window (`parts.py` veils, `colours.c`).
Dark mode turns everything but photos. A dark site needs nothing of its own: its ground becomes white like any other.

## Numbers in the rules, and why each is there
His rule of 23 Dec 2026: always generalise. No site, no kind of page and no element has a branch of its own. Gone through once, number by number:
| Where | What it says | From what |
|---|---|---|
| `lay.py` ALIKE, SMALL, THIN | what counts as the same place, as touchable, as too low for letters | the size of a dot, of a finger, of a letter. They hold on every page |
| `lay.py` MOST, FULL, LEAST, SLIT | what of the window can be a bar | shares of the window, not of a page |
| `lay.py` WHOLE, `paper.py` PATTERN | when a row looks the same elsewhere | how Chrome draws letters; after how many rows our patterns repeat |
| `dots.c` STEP, SAME, EDGE, SOFT, SEEN | which colours a person takes for the same, how soft the edge of a letter is | measured on made-up pages; proved on pages by chance |
| `dots.c` WIDE, STRIP, LARGE; `paper.py` EDGE | what is large enough to be a ground; how near to a cut that cannot be told | the size of a line of words; EDGE is a little more than WIDE |
| `dots.c` a third of an edge; `paper.py` 95 and 5 of 100 | what is the ground of a box; what leaves the page as it is | a bar may hide much of an edge; falling snow leaves 100 and adds 1, a tinted sheet leaves 80 to 86 |
| `dots.c` FAINT, PALE, DEEP | which pattern a pale thing gets | four shades, by distance from its own ground; letters are never pale |
| `parts.py` VEIL | a see-through ground that is meant to be one | it hides .7 or more; the shadows under words on a picture hide less. Estimated, not measured on many sites |
| `dots.c` PHOTO, SHARE | photo or drawing | measured on 207 pictures; the gap between the two kinds is wide |
| `page.py`, `chrome.py`, seconds | how long to wait, how often to look | what a person notices, and a doubling rule for what never stands still |
| `moves.py`, `films.py` LARGE | what moves is worth going the way of a film | a sign that turns is at most 128 dots large and lies in 3 squares, so 4 squares are none |
| `films.py` WORDS | nobody reads in what moves | the time in a corner of a film: under 0.01 of it; two lines of a heading: 0.2 |
| `films.js` LONG, HIS, SETTLES | decoration or film; begun by him; the player's own buttons | a loop of a minute is none; a player answers a tap within a second; buttons go after 2 to 3 s |
| `chrome.js` 8 and 14 units | how far beside a link his thumb may land | his recorded touches |
| `chrome.js` RUNNING, LEAST | what is running text, and enough of it for a book | the length of a sentence |
| `chrome.js` words of a field's own settings | which keyboard opens | the standard's own words (type, inputmode, autocomplete), no site's |
| `parts.py` ranges of coloured signs | an emoji is a small drawing, not a letter | Unicode |
Taken out: a list of names of typewriter fonts (now measured: is an i as wide as a W?); "half of the rows look different, so the page was laid out anew" (it threw away 40,000 rows whenever a carousel turned; now the page's own things say what happened); "a strip is ground when much of it can be seen" (then it hung on where the window stood: half a frame was dark, the other half white).

## Films
Chrome plays the film of a page, with its sound; the picture goes the way of a film of Video: `../film/dots.py` makes the dots, channel 6 carries them, Ink shows them by its clock. No second way of making dots, and nothing about any site. Two files: `films.js` in every document of the page (also those of other sites in frames) tells what plays and hands over its pictures; `films.py` decides.

**How its pictures get out of Chrome** (measured with 1072 x 603 dots, 30 pictures a second):
| Way | Pictures a second | |
|---|---|---|
| the page's own canvas, in grey, of the size of its place on the glass | 30, 4 to 6 ms each, 6 ms late | also while the window looks elsewhere. **Taken** wherever the browser gives the pictures away |
| Chrome's pictures of the whole window (screencast), the film cut out | 24 to 30, 5 to 10 ms each | **taken for the rest:** films of another site without its permission, and what moves and is no film. `films.js` still tells the moment of each picture; the row at which the window stood then is kept (`Tab.stood_at`) |
| a photograph of the piece (captureScreenshot) | 20, 50 ms each | too slow, and it holds up the page |

Only when Web's half was started with `web serve films`. Without that word films.js isn't in the page at all, `Films.on` is off, and a film is one more thing that moves by itself (see below).
**Later, but together.** A picture can be on the glass only a while after Chrome has shown it. So all of it comes later by the same amount, the `lag`: 250 ms at first, longer when pictures come too late (by a twentieth of the time, nobody hears that), shorter after 10 s with room to spare. The sound waits in the page (a delay behind the player). `Clock` knows where the film was in Chrome at any moment; what the Kindle shows is the clock, `lag` ago. That is also why his finger is answered at once: when he stops the film, the pictures of the last moments are still here, and he gets one whole picture of exactly the moment he saw (four fields of four moments would look torn).
**How many** pictures a second: as many as the glass can (21). One that does not fit on the line any more (a tenth of a second is under way) is left out: the next one is worth more. (Fewer from the start, so that none is left out, was tried: half as many came on a poor line.)
**Only he decides whether it plays.** His stop holds at once, and no word that was on its way undoes it: what Ink and the app count (STOP, PLAYER) comes back in CLOCK and FILM, so that they know which of our words are older than his finger; and we count what we tell the page's player (`Films.does`, `done` in films.js), so that what it said before it heard that changes nothing here. When a page sets a film going that he has stopped, it is stopped again, and nothing of it is heard (`stands` in films.js); a button of the page that he taps counts as his.
**Which film:** the one he has begun last; before that the largest that runs in his sight. It stays until he begins another, it is gone, or the page itself has stopped it for a second. Only this one is heard. A film without sound or buttons that goes round, or is short, is a decoration: see below.
**Where:** where Chrome says that the picture lies in its element (`object-fit`, `object-position`, border), cut by what cuts the element. `page.py` looks again whenever the page moves. The rows under it are not painted again while it runs; when it stands they get the dots of its last picture, so he can scroll and the film stays.
**What lies over it** ("Skip", a sign): nothing of the page is laid into a film while it runs, except what hides it and reaches beyond it (a bar at the top, on which he goes on). When he has stopped it, all that hides it or can be pressed becomes a part of the picture, and a tap there is one on the page. So "Skip" is two taps.
**A page that is nothing but a film** (short films: the film fills the window, and he can only go on to the next one): he sees the film whole, in the largest place that the words and buttons at the edges leave free (`place` in films.js). The element stays where the page has it, only the picture in it gets smaller. A sheet from below (what others say about it) is made lower, so that the film goes on above it. A small thing that the film would still lie half over goes away as a whole (`Page.clears`). A swipe brings the next one: by an arrow key, a finger or the wheel, whichever changes something; what has worked comes first the next time (`Page.brings`).
**A page that stops its film when it leaves the window** (short films one below the other, most news pages) would stop it whenever we look ahead. That shows at the first time: from then on the window stays with the film while he rests there, and what is ahead comes when he goes on.
**From screen to screen:** where the page itself wants to stop only at certain places (`scroll-snap`, which we hold off) and these are a screen apart, SCREENS tells the app, so that a swipe ends on the next film.
**What is said:** the film's own words, if it brings some. Else `said.py` asks the film part for what is written down for this address (one try at a time, a program of its own); they count only while the player's film is as long as that one, so an advertisement before it gets none.

## What moves by itself
`moves.py`, one rule: Chrome tells whenever it paints his window. Squares of 64 dots that change and touch each other are one thing. What has come to rest for 0.3 s is shown at once. What goes on is shown half as often each time, up to once in 5 s for each square that it moves, at most 60 s; a part of it that stands for 5 s is shown in between. A look that falls into the middle of a change that has just begun leaves those rows as they are, and there is another look when it is over: he never sees the old and the new half over each other (what his finger has set going he sees at once). What rests between its changes (a counter) is shown each time for 10 s. A touch starts all of it anew. So a small sign that turns costs him five changes of a few rows in the first 20 s, then hardly any.
**What moves as a film does** stands until he taps it. A film that decorates or shows itself in passing stands too. A tap on a moving picture (GIF, WebP) plays it in its place like a film, until the next tap: its file goes into the page's own decoder (`moves` in films.js; an https page only). A tap on anything else that moves without words lets it move for 10 s. What he reads stays calm.

## Tests
`test.sh` runs test_paper.py (the paper by itself, by chance), test_lay.py (what stands and what moved), test_dots.py (the one rule on 25 pages), test_picks.py, test_moves.py (what goes on by itself, by chance), test_films.py (films whose pictures carry their number, with a pretended Ink, test/glass.py), a few pages by chance and a short test_web.py: the whole chain on a real Chrome, with a pretend Kindle on a pretend line (test/kindle.py) and a website of our own (test/website.py). `test_web.py all` is the long one; its numbers are in STATE.md. `test_hands.py`: what his hands do, what goes wrong, books and sharing.
**Pages by chance** (chance.py: a number gives the same page again; boxes in boxes, any colour, columns, layers): `chance.py` compares every line of letters with the truth, the same page drawn as plain black letters; `test_chance.py` lets him read while the page changes in ways nobody has thought of. In an evening they showed what 51 pages made by hand had hidden: a loop of one row a look, a list of parts at the wrong place, rows of what stands left in the page, a page that got shorter than his place, half of a frame dark and half of it white. `real.py` is for real websites, by hand.

## Limits (measured over all situations, the worst counts)
- First rows after an address: when Chrome has painted anything, 150 ms later on the Kindle's side of the line.
- Rows ahead: three windows in the way he goes, one behind, within 1 s of rest. He meets a white row in fewer than 1 of 100 quick swipes on the cable, 1 of 20 on Wi-Fi.
- `dots`: a whole window in less than half the time Chrome needs for its picture.
- No site is named anywhere in the code.
