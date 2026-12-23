# The computer's half of Web, new

One sentence: **the page is one long paper of black and white rows; the computer paints rows, the Kindle moves them.** Everything below follows from that.

## What was wrong before
The old half grew from single cases. It guessed what a picture is from the page's elements, with a rule for each surprise; it kept a second book about what the Kindle has; it scrolled there and back for each piece; and each new site brought a new exception.

## Five parts, each with one job
| Part | Knows | Does not know |
|---|---|---|
| `chrome` | how to talk to one Chrome: pages, fingers, typing, pictures of the window | the Kindle, dots |
| `paper` (built) | which rows of this page are painted, which the Kindle holds, what it needs next, where to look for what is missing | Chrome, how dots are made |
| `dots` (C) | colours in, black and white out, row by row | pages, elements, sites |
| `talk` | the messages on the line, one at a time, newest wins | what is in them |
| `web` | ties them together; one loop, no threads that share anything | details of the others |
What only a Mac or only Linux can do (where Chrome lies, where the profile lies) is in one small file each.

## The paper
- A row is named by its place in the page and by the **edition** of the page. A new edition begins when the page is another one or was laid out anew. Within one edition a row can only be painted again, never move.
- The computer keeps the same shelf of 16384 rows as the Kindle: what stands in each place there. A look at the page compares, and rows that differ are due. That is the only way anything is ever sent: first sight, reading ahead, an advert that changes, a menu that opens.
- A row behind a bar or a sticker is looked at again from a place where nothing covers it. Only if there is no such place (the first rows under a bar) is it taken as it looks.
- When more than half of the rows of a look are others than before, the page was laid out anew: a new edition.
- **The window of Chrome is ours, not his.** The Kindle stands where he is. When he rests, Chrome goes ahead to paint, in the direction he goes, and comes back to his place; there it watches for changes. A tap names the row and column of the page, never a place on the glass, and Chrome goes there first.
  (Tried, 23 Dec: Chrome can paint below its window without scrolling, but it lays the page out at a height of 1 for it. The page sees that, loses its place, and `100vh` jumps. So the window really scrolls.)
- **What stays on the glass** while the page moves (a bar, a button for a chat, a cookie box) is found by asking Chrome for its boxes at two places: a box that moved along with the window stands. Exact, whatever makes it stand, and no look at names or styles is needed. Only boxes that paint something and are smaller than most of the window count: a layer over everything (falling snow) belongs to the page.
  - Full width, at the top or the bottom: a **bar**. The paper scrolls between the bars.
  - Anything else: a **sticker**. It is shown when the page rests, and gone while it moves.
  - Rows under a sticker come from another place of the window, where it did not cover them.
- What scrolls inside a page (a list, a chat) is a paper, too, when it fills most of the window; else a finger on it goes to Chrome.

## From colours to dots: one rule (built: dots.c, parts.py)
Chrome is asked one thing per look: where letters stand and in which colour, and where pictures lie. Everything else the dots say themselves:
1. **Areas:** what runs together without a step in colour is one area. A colour gradient is one, too.
2. **Ground:** an area is ground when words stand on it, when it is wide, or when it is the largest. Ground is white. Where two grounds meet there is a thin line.
3. **Things on the ground** are black by their distance in colour from the ground nearest to them; pale things are a pattern of dots. Letters are always black, whatever their colour. Emoji are small drawings.
4. **Photo or drawing:** neighbouring dots that are nearly alike are exactly alike in drawings and pictures of text; in photos they drift. The picture's own ground does not count, nor what lies in another photo. (Measured on 96 pictures: photos 53 to 99 of 100 drift, painted ones mostly under 40; mixed ones lie between.) Photos keep their shades. Each of their dots has its own threshold that hangs on its place in the page (blue noise), so a photo does not change when the window moves.
Dark mode turns everything but photos. A dark site needs nothing of its own: its ground becomes white like any other.
Measured on the 25 pages of test/pages.py, three places each (test/test_dots.py), the worst counts: same rows, other dots: 0.10 %. Every line of words readable in light and dark. A photo's brightness off by 19 of 255. 25 to 35 ms for a window on a busy Mac; Chrome's own picture takes 30 to 190.
Second look at 16 real websites (test/real.py), none of them known to the rule: all readable, light and dark. Weak: the sea on a street map (some of it white, some grey).

## The line
Channel 5. To the Kindle: `page` (edition, length, bars, title, address, what can be done), `rows` (edition, place, packed dots), `mark`, `field`, `say`. From the Kindle: `at` (where he is, which way), `tap`, `hold`, `type`, `key`, `go`, `back`, `want` (rows he waits for; they go first). Newest `at` wins; nothing is queued twice.
A break of the line costs nothing: the Kindle keeps its rows, says the edition it has, and gets what differs.

## Films
A rectangle of the page that changes by itself more than 5 times a second is given to `host/film` with its place. No other special case.

## Limits set before building (measured over all situations, the worst counts)
- First rows after an address: when Chrome has painted anything, 150 ms later on the glass's side of the line.
- Rows ahead: two windows in the way he goes, one behind, within 1 s of rest. He meets a white row in fewer than 1 of 100 quick swipes on the cable, 1 of 20 on Wi-Fi.
- `dots`: a whole window in less than half the time Chrome needs for its picture.
- No site is named anywhere in the code.
