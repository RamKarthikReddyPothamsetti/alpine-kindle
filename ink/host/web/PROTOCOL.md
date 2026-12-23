# What the two halves of Web say to each other (channel 5 of the one line; live, so nothing is kept when it breaks)
Numbers are little-endian. A *place* is a row of the page in dots, from its first row. An *edition* is a number that changes when rows of before are no longer right (another page, laid out anew). Texts are UTF-8, a 0 ends each.
Who does not know a type skips it. A wrong length ends nothing: the message is thrown away and counted in the log.

**From the Kindle**
| Type | | Contents |
|---|---|---|
| 1 HERE | the app is open, or something about it changed | version (1), dark (1), size of the letters in % (2), width (2), height (2), the edition it still has (4), his place (4) |
| 2 AWAY | the app is hidden: rest, but keep the page | |
| 3 AT | he moves or has come to rest | edition (4), place (4), speed in rows a second, down is more (4, signed), 1: a finger is down, 2: it runs, 0: rests (1) |
| 4 WANT | he waits for these rows now | edition (4), from (4), to (4) |
| 5 TAP | | edition (4), x (2), row (4), where (1): 0 the page, or the number of a layer (below) |
| 6 HOLD / 7 HOLD TO / 8 HOLD OFF / 9 WORDS | choosing words | as TAP / as TAP / nothing / nothing: the chosen words, please |
| 10 GO | an address, or words to look for | text |
| 11 DO | 1 back, 2 forward, 3 load again, 4 stop, 5 save as a book, 6 the field shall lose the cursor | (1) |
| 12 TYPE | into the field that has the cursor | number of this message (4), text |
| 13 KEY | Enter, Backspace, arrows ..., as ink/line/PROTOCOL.md names them | number (4), text |
| 14 GRAB | a finger where the page does not scroll as a whole (a map, a list inside, a page he has enlarged) | x (2), row (4), dx (4, signed), dy (4, signed), 1: goes on, 0: lifted (1) |
| 15 LARGER | two fingers | x (2), row (4), thousandths of now (4) |
| 16 GOT | after every ROWS he has taken | how many of them on this connection (4) |

**From the computer**
| Type | | Contents |
|---|---|---|
| 1 PAGE | the page as a whole; first of an edition, and again when one of these changes | edition (4), rows (4), place to begin at, or -1: stay (4), size in % (2), flags (2): 1 back, 2 forward, 4 still loading, 8 can be saved, 16 does not scroll as a whole; address, title |
| 2 ROWS | rows of the page, or of a layer | edition (4), layer (1, 0: the page), first row (4), how many (2), then the dots: 134 bytes a row, 1 is black, packed (PackBits) |
| 3 LAYERS | what stays on the glass, all of them, whenever it changes | how many (1), and for each: number (1), kind (1: 0 bar at the top, 1 bar at the bottom, 2 sticker), x, y, w, h on the glass (2 each) |
| 4 MARKED | the words he holds | how many boxes (2), each x, row, w, h (2, 4, 2, 2); then the address when it is a link |
| 5 WORDS | | the words, what stands before, what stands after |
| 6 FIELD | a field has the cursor, or none | kind (1): 0 none, 1 text, 2 long text, 3 address, 4 number, 5 password; up to which TYPE or KEY this is right (4); x (2), row (4), height (2) of the cursor; left, right end of the line (2, 2) |
| 7 SAY | one short sentence for him | text |
| 8 PRESSED | what lies under his finger, it turns dark | x, row, w, h (2, 4, 2, 2) |
| 9 SAVED | the page is a book now | name of the file |
| 10 FILM | a film runs in this rectangle; its pictures come on channel 6 | number (4), x, row, w, h (2, 4, 2, 2); w 0: it has ended |

Rules
- The computer sends rows in this order: those he waits for (WANT), those he sees, two windows ahead in the way he goes, one behind. A new AT changes the order at once; rows that nobody will see soon are not sent.
- The same row is never sent twice unless it looks different. After a break the Kindle says which edition it has; the computer sends all of it that he sees and trusts the rest.
- The Kindle confirms ROWS by their number (GOT), and the computer has at most 96 KB unconfirmed under way (paper.py). So what he needs now never waits behind old rows, the line is never full (it would drop what is live), and after a break both know what may be missing.
- A layer's rows are as wide as the layer: (w + 7) / 8 bytes each.
- A page that changes its length keeps its edition when the rows he sees are the same as before (at another place: PAGE says where to).
