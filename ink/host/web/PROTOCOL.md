# What the two halves of Web say to each other
Channel 5 of the one line; live, so nothing is kept when it breaks. Types below 16 belong to Ink (ink/core/half.c), all of these are above.
A *place* is a row of the page in dots, from its first row. The *paper* is the page as rows; it can be wider than the glass. An *edition* is a number that changes when rows of before are no longer right (another page, laid out anew).
Who does not know a type skips it. A message that is too short or makes no sense is thrown away.

**New since 2258306.** No message that it has was changed, so an app made for it goes on as it is; it skips the new ones.
- From the Kindle: **DO 8** (the words of the page, please), **35 PART**, **36 PLAYER** (with it he stops and starts a film).
- From the computer: **32 CAPTION**, **33 SCREENS**, **34 READS** (the answer to DO 8), **35 FILM** (in place of 25, which was described and never sent).
- Channel 6, between Ink and the computer: **5 STOP** and the ninth byte of **3 CLOCK**, as ink/host/film/DESIGN.md has them.
- FILM, CAPTION, PART, PLAYER and all on channel 6 only when Web's half was started with `web serve films`. Without that a page shows its films itself, as well as it can.
- The computer does these now, without a new message: rows that were lost come again when WANT is said again a second later (HERE is not needed for that); ROWS can hold up to 7 rows in a row that he has already, between two that are new; MOVED never names a row above the page; a thing with round corners comes with clean corners and a line around it.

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
| 27 DO | 1 back, 2 forward, 3 load again, 4 stop, 5 save as a book, 6 the field shall lose the cursor, 7 to the computer's folder (the computer puts it there itself), 8 the words of the page, for what the app sends (two fingers up); the answer is READS | one number |
| 28 TYPE | into the field that has the cursor | number of this message, text |
| 29 KEY | Enter, Backspace, Alt+Left ..., as ink/line/PROTOCOL.md names them | number, name |
| 30 REPLACE | the word he has just written becomes another one | number, so many letters before the cursor go, text |
| 31 MOVE | the cursor (his finger on the space bar) | number, so many letters to the right, so many lines down |
| 32 GRAB | a finger that began in one of the GRABS, or anywhere on a page with flag 16 | edition, x, row where it began, dx, dy: how far it has gone since the last GRAB, 1: goes on, 0: lifted |
| 33 LARGER | two fingers have lifted | edition, x, row between them, thousandths of the size it had, so far the glass stands to the right on the paper |
| 34 GOT | after every ROWS he has taken, those of layers too | the number of that message |
| 35 PART | after every FILM, and whenever it changes: this part of the film's rectangle has a place on the glass, the same that Ink was told | number of the film, x, y, w, h counted from its corner (w 0: he sees nothing of it), 1: it is as large as the glass, all of it, see Films |
| 36 PLAYER | he does something with the film | its number, what: 1 play, 2 stop, 3 go to, 4 speed, 5 silent, 6 words, 7 leave the page's own full screen; then: stop: where it stands on the glass, go to: where, both ms of the film; speed: %; silent, words: 1 on, 0 off; else 0; and the number of this message: one more each time, from 0 to 255 and round |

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
| 25 | a film as it was described in 2258306; never sent, and it will not be: see 35 | number (4), x, row, w, h (2, 4, 2, 2) |
| 26 GRABS | where a finger moves something other than the paper (a list, a map, a wide table), all of them, whenever it changes | how many (1), and for each: x, row, w, h (2, 4, 2, 4), 1 up and down, 2 to the side, 3 both (1) |
| 27 WHO | the computer has just come to the line and knows nothing: is Web open? Then HERE, else nothing | |
| 28 MOVED | right before a PAGE with a new edition: these rows are still right, only elsewhere | the edition before (4), the new one (4), how many pieces (2), for each: from (4), how many rows (4), where they are now (4) |
| 29 LEAVE | back, but there is no page before: Web closes | |
| 30 LOADING | so much of the page is here, in % | (1), 100: done, also when it did not come. With each HERE the app begins at 100: a half whose page is still on its way says so again |
| 31 SHARED | the page is in the computer's folder: now "Sent" is true | title |
| 32 CAPTION | what is said in the film. It can come a moment before its time; until then the one before stands | from, to (4 each, ms of the film); the words, empty: nothing is said |
| 33 SCREENS | the page goes from screen to screen (short films, one below the other): a swipe ends on the next screen, a slow finger moves the paper as ever, and lifted it goes to the nearest one | the first place, from one to the next (4 each, hundredths of a row); 0, 0: it runs freely |
| 34 READS | the words of the page, after DO 8: what a book of it would have, or all of them when there is nothing to read; at most 100,000 bytes, in pieces of at most 30,000 | 1: more of them come, 0: that was all (1); the words, a line for each line and an empty one between paragraphs |
| 35 FILM | the film that he watches, whenever something of this changes; see Films below | number (4), where its picture is as a *box* (11), all 0: there is none any more; flags (2): 1 he can steer it (without: it only moves by itself, a tap on it belongs to the page), 2 it wants to run (without: it stands), 4 it has sound, 8 but is silent, 16 it brings words of its own, 32 he wants to read them, 64 the page shows it as large as the window, 128 it is live and has no end, 256 it begins again when it has ended; speed in % (2); length in ms (4), 0: not known; how many things of the page lie over it (1), and for each: x, y, w, h (2 each), counted from its corner; the number of the last PLAYER that the computer had heard when it said this, 0: of none yet (1) |
| 36 ALONE | only from the browser on the Kindle itself (native/), which answers when no computer is there: said on every HERE. Web then keeps the address he asked for until a new page is there, so that the computer can take it over | |

Rules
- Places in PRESSED, MARKED, FIELD, GRABS and FILM count for the edition of the last PAGE.
- The computer sends rows in this order: those he waits for (WANT), those he sees, two windows ahead in the way he goes, one behind. A new AT changes the order at once; rows that nobody will see soon are not sent.
- The same row is never sent twice unless it looks different, or it did not come.
- The Kindle gives back the number of each ROWS that it has taken (GOT), and the computer has at most 96 KB unconfirmed under way, and 256 KB while the page runs (paper.py). So what he needs now never waits behind old rows, and the line is never full (it would drop what is live). GOT means only this one message, not those before it: what is still open before it got lost, and the computer sends it again. The numbers begin anywhere, so an old GOT means nothing to a computer's half that has just started.
- The Kindle takes ROWS only of the edition it has, and looks at that before it looks at their length: rows of another width can still be under way. It says GOT for those it throws away, too.
- **MOVED:** something has come in above, or gone, and the rows below have only another place. The PAGE with the new edition follows at once, with the place where he sees what he saw; nothing is drawn between the two. Rows that lie in no piece are no longer right. The pieces can be in any order (what moved to the end of the page), so the Kindle puts the rows into a second store and takes that one from the PAGE on; when two rows get the same place there (number % 16384), the later one stays, on both sides. Rows on their way with the old edition are taken as always: they come before MOVED. MOVED for an edition that the Kindle does not have means nothing to it; it asks with WANT for what it lacks.
- **Another shape** (turned, other letters, dark): the Kindle sets its edition to 0, says HERE, and throws all ROWS away until the next PAGE. The computer sends nothing until Chrome has the new shape.
- **LARGER:** the paper gets as much wider as the page is larger, and he moves on it in every direction without asking. The Kindle shows what it has, magnified, until the next PAGE, which says where the glass stands. Layers lie on the paper from left to right (they go to the side with it) and on the glass from top to bottom.
- **A new line, or one half that has just started:** whoever starts first, the computer asks WHO, and the Kindle answers HERE when Web is open. The place in HERE counts: he may have gone on while there was no line. What was under way is sent again; the rest he has, if the edition is the same. If it is not, all is sent again.
- The Kindle never waits for the computer to move: rows it lacks are white until they come, and it asks for them with WANT.
- A layer's rows are as wide as the layer: (w + 7) / 8 bytes each.
- What he types is right on the Kindle at once if it draws it itself; FIELD says up to which message the page has it, and what the page has made of it. When that number is the last one he sent, FIELD is the truth.

## Films
The page's film goes the way of a film of Video (ink/host/film/DESIGN.md, "Between the computer and Ink"): its pictures, its clock and what Ink answers are on channel 6. The app only says where it is and what he wants; it never sees a picture.
- **One at a time:** the one he has begun last, else the largest that runs. The others go on in the page, silent.
- **Where:** the app gives Ink the part of the box that he sees now (not under a bar), with number % 256 as the id of the film, and says the same to the computer in PART. The pictures begin when both agree. It does so again after every FILM, when the paper has come to rest elsewhere, and on a new line. Smaller than 64 x 64 is no place.
- **As large as the glass:** Ink gets the whole glass, turned or not, and PART says 1; the computer fits all of the film into it. That is no other shape of the page, so no HERE. When flag 64 comes or goes, the app does the same. To leave it he needs PLAYER 7 if flag 64 is set, else nothing.
- **A finger on it:** a tap on the film stops it, or sets it going: PLAYER 2 or 1, by what he wants now. It is no TAP (but on what lies over it).
- **He stops it:** the app stops Ink's clock at once (`ink_film_stands`; Ink tells the computer with STOP) and says where it stands (PLAYER 2); a whole picture of that moment follows. When a sheet covers the film, Ink says so itself (COVER) and the computer waits.
- **Only he decides whether it plays.** What the app knows of his wish is what he did last. No word of how the film *is* changes that, for it can be older than his finger: not Ink's clock, and not the flags of a FILM that names another PLAYER than the last one (they do not count for 5 seconds after it: running, silent, words, speed). A FILM that names the last one counts in full: then the page itself has stopped or begun it, or he did so with a button of the page. Ink does the same with the numbers of STOP and CLOCK. When the page sets a film going that he has stopped, the computer stops it again.
- **What lies over it:** the things in FILM are part of the picture already; a tap there is a TAP as on the page. All other taps on it are the app's. While it runs that is hardly ever anything; when he has stopped it, "Skip" and other things to press come.
- **Rows under a film** come once, as the page showed it then. While it stands they are exactly the dots of its last picture, so the film can go and the paper can move; below it is a line of 2 rows. CAPTION never lies in the rows: the app writes it.
- **What only moves** (flag 1 is not set: a drawing) does so for 10 seconds after his tap, then FILM says that there is none and the rows show it as it stands. A tap there is a TAP, and it moves once more. A moving picture that he has tapped (GIF) is a film like any other: flag 1 is set, and it goes round until he stops it.
- He sees and hears a film about a quarter of a second after Chrome has played it; all times in these messages are those of the picture on the glass.
- AWAY stops the film. It stands where he left it when he comes back; the line alone, when it breaks and comes back, changes nothing.
