# What the two halves of Web say to each other
Channel 5 of the one line; live, so nothing is kept when it breaks. Types below 16 belong to Ink (ink/core/half.c), all of these are above.
A *place* is a row of the page in dots, from its first row. The *paper* is the page as rows; it can be wider than the glass. An *edition* is a number that changes when rows of before are no longer right (another page, laid out anew).
Who does not know a type skips it. A message that is too short or makes no sense is thrown away.

**From the Kindle:** words, as `ink_talk` carries them: numbers with one space between them, then the text, if any. At most 439 bytes; a longer text goes in several TYPE.
| Type | | Contents |
|---|---|---|
| 16 HERE | the app is open, or something about it changed; and as the answer to WHO and to TALKED 1 | version (1), dark (0, 1), size of the letters in %, width, height of the glass, the edition it still has, his place. Then PAGE, LAYERS, GRABS, MARKED and FIELD come again, and the rows it may lack |
| 17 AWAY | the app is hidden: rest, but keep the page | |
| 18 AT | he moves or has come to rest | edition, place, speed in rows a second (down is more), 1: a finger is down, 2: it runs, 0: rests |
| 19 WANT | he waits for these rows now | edition, from, to |
| 20 TOUCH | a finger has landed: what lies under it turns dark (PRESSED) | edition, x, row, where: 0 the page, or the number of a layer; then x and row count from the corner of that layer |
| 21 TAP | | as TOUCH |
| 22 HOLD / 23 HOLD TO / 24 HOLD OFF | he marks words: the one under his finger; from there to where it is now; none any more. The answer is MARKED | as TOUCH / as TOUCH / nothing |
| 25 WORDS | the words that are marked, please | |
| 26 GO | an address, or words to look for; nothing: the start page, which the Kindle draws itself | text |
| 27 DO | 1 back, 2 forward, 3 load again, 4 stop, 5 save as a book, 6 the field shall lose the cursor, 7 to the computer's folder (two fingers up) | one number |
| 28 TYPE | into the field that has the cursor | number of this message, text |
| 29 KEY | Enter, Backspace, Alt+Left ..., as ink/line/PROTOCOL.md names them | number, name |
| 30 REPLACE | the word he has just written becomes another one | number, so many letters before the cursor go, text |
| 31 MOVE | the cursor (his finger on the space bar) | number, so many letters to the right, so many lines down |
| 32 GRAB | a finger that began in one of the GRABS, or anywhere on a page with flag 16 | edition, x, row where it began, dx, dy: how far it has gone since the last GRAB, 1: goes on, 0: lifted |
| 33 LARGER | two fingers have lifted | edition, x, row between them, thousandths of the size it had, so far the glass stands to the right on the paper |
| 34 GOT | after every ROWS he has taken, those of layers too | the number of that message |

TYPE, KEY, REPLACE and MOVE count up by one, together.

**From the computer:** bytes; numbers are little-endian, texts are UTF-8 with a 0 at the end. A *box* is where (1), x (2), row (4), w (2), h (2); where: 0 the page, or the number of a layer, then x and row count from its corner.
| Type | | Contents |
|---|---|---|
| 16 PAGE | the page as a whole; first of an edition, and again when one of these changes | edition (4), rows (4), place (4, signed): he goes there; with flag 32 so many rows on from where he is, 0: he stays, width of the paper (2), so far the glass stands to the right on it (2), 65535: as it is, size in % (2), flags (2): 1 back, 2 forward, 4 still loading, 8 can be saved, 16 does not scroll as a whole (its rows are the window), 32 see place; address (empty: the start page), title |
| 17 ROWS | rows of the page, or of a layer | number of this message (4), edition (4), layer (1, 0: the page), first row (4), how many (2), then the dots: (width + 7) / 8 bytes a row, 1 is black, all rows together packed (PackBits) |
| 18 LAYERS | what stays on the glass, all of them, whenever it changes; a layer with the same number, width and height keeps the rows it has | how many (1), and for each: number (1), kind (1: 0 bar at the top, 1 bar at the bottom, 2 sticker), x on the paper, y on the glass, w, h (2 each) |
| 19 MARKED | the words he holds, or those that are chosen in the field | 1: in the field, typing takes their place (1), how many boxes (2), each *box* (11); then the address when it is a link |
| 20 WORDS | | the words, what stands before, what stands after |
| 21 FIELD | the field with the cursor, or none | kind (1): 0 none, 1 a line, 2 more lines, 3 no words (an address, a name to sign in, code), 4 a number, 5 a password; 1: he has just tapped it, so the keyboard opens, also when it had the cursor already (1); up to which TYPE, KEY ... this is right (4); the cursor as a *box* without width (11), height 0: not in sight; the field as a *box* (11); what stands before the cursor in it, what stands after (nearest 200 letters; of a password nothing) |
| 22 SAY | a sentence for him | 0: for a moment, 1: it stands where the page would be until the next PAGE, SAY or LEAVE (1), text |
| 23 PRESSED | what lies under his finger, it turns dark | a *box* (11) |
| 24 SAVED | the page is a book now, and safe on the Kindle or on its way | name of the file |
| 25 FILM | a film runs in this rectangle; its pictures come on channel 6 (round 3, not sent yet) | number (4), x, row, w, h (2, 4, 2, 2); w 0: it has ended |
| 26 GRABS | where a finger moves something other than the paper (a list, a map, a wide table), all of them, whenever it changes | how many (1), and for each: x, row, w, h (2, 4, 2, 4), 1 up and down, 2 to the side, 3 both (1) |
| 27 WHO | the computer has just come to the line and knows nothing: is Web open? Then HERE, else nothing | |
| 28 MOVED | right before a PAGE with a new edition: these rows are still right, only elsewhere | the edition before (4), the new one (4), how many pieces (2), for each: from (4), how many rows (4), where they are now (4) |
| 29 LEAVE | back, but there is no page before: Web closes | |
| 30 LOADING | so much of the page is here, in % | (1), 100: done, also when it did not come |
| 31 SHARED | the page is in the computer's folder: now "Sent" is true | title |

Rules
- Places in PRESSED, MARKED, FIELD, GRABS and FILM count for the edition of the last PAGE.
- The computer sends rows in this order: those he waits for (WANT), those he sees, two windows ahead in the way he goes, one behind. A new AT changes the order at once; rows that nobody will see soon are not sent.
- The same row is never sent twice unless it looks different, or it did not come.
- The Kindle gives back the number of each ROWS that it has taken (GOT), and the computer has at most 96 KB unconfirmed under way (paper.py). So what he needs now never waits behind old rows, and the line is never full (it would drop what is live). GOT means only this one message, not those before it: what is still open before it got lost, and the computer sends it again. The numbers begin anywhere, so an old GOT means nothing to a computer's half that has just started.
- The Kindle takes ROWS only of the edition it has, and looks at that before it looks at their length: rows of another width can still be under way. It says GOT for those it throws away, too.
- **MOVED:** something has come in above, or gone, and the rows below have only another place. The PAGE with the new edition follows at once, with the place where he sees what he saw; nothing is drawn between the two. Rows that lie in no piece are no longer right. The pieces can be in any order (what moved to the end of the page), so the Kindle puts the rows into a second store and takes that one from the PAGE on; when two rows get the same place there (number % 16384), the later one stays, on both sides. Rows on their way with the old edition are taken as always: they come before MOVED. MOVED for an edition that the Kindle does not have means nothing to it; it asks with WANT for what it lacks.
- **Another shape** (turned, other letters, dark): the Kindle sets its edition to 0, says HERE, and throws all ROWS away until the next PAGE. The computer sends nothing until Chrome has the new shape.
- **LARGER:** the paper gets as much wider as the page is larger, and he moves on it in every direction without asking. The Kindle shows what it has, magnified, until the next PAGE, which says where the glass stands. Layers lie on the paper from left to right (they go to the side with it) and on the glass from top to bottom.
- **A new line, or one half that has just started:** whoever starts first, the computer asks WHO, and the Kindle answers HERE when Web is open. The place in HERE counts: he may have gone on while there was no line. What was under way is sent again; the rest he has, if the edition is the same. If it is not, all is sent again.
- The Kindle never waits for the computer to move: rows it lacks are white until they come, and it asks for them with WANT.
- A layer's rows are as wide as the layer: (w + 7) / 8 bytes each.
- What he types is right on the Kindle at once if it draws it itself; FIELD says up to which message the page has it, and what the page has made of it. When that number is the last one he sent, FIELD is the truth.
