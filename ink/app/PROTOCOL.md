# How an app and Ink talk

One app = one program. It has **a line** to Ink (a Unix socket, SOCK_SEQPACKET, `/run/ink/socket` or `$INK_SOCKET`) and **pages** in shared memory. `wire.h` holds the numbers; `app.c` does all of this for you, so read on only if you write your own.

**The memory.** The app makes one file in /dev/shm (rows of 1088 bytes, one byte a dot, 0 black to 255 white), deletes its name at once and sends the open file along with HELLO. It holds page 0, page 1, then a ring of 3 x 1448 rows. Only what is used costs memory. When both sides are gone, so is the file.

**Messages.** All have one shape: `len, what` (16 bits each), eight numbers `id, kind, x, y, w, h, value, more` (32 bits), then text (UTF-8, ends with 0, 439 bytes at most). `len` counts everything. What is missing is 0, what is too much is ignored, and **a message with an unknown `what` is skipped**: so old apps and a new Ink stay friends, and the other way round. A number never changes its meaning. A length that is wrong ends the line.

| App says | |
| :-- | :-- |
| HELLO | id: version; kind: 0 new, 1 Ink was gone and I was hidden, 2 I was in front; value 1: give me every gesture; more: ms since he saw me; text: my name (`$INK_APP`); with it: the memory |
| FRAME | page `kind` is finished; the box is what differs from the frame before; id: a number of your own |
| READY | after SHOW: nothing new, show what you have |
| PAPER | a paper of `value` rows scrolls in this box (always as wide as the screen); kind 1: all rows are new; more: go to this row, -1 stay |
| STALE | rows y to y+h of the paper look different now |
| FILLED | id: the strip Ink asked for with WANT is painted |
| LOOK | this part (value 0: of the page, 1: of the paper) is kind 0 text, 1 picture, 2 film. Before the FRAME or FILLED it belongs to. Without it: text |
| SAVED | answer to HIDE. value and text: how I find back; Ink keeps both and gives them back with SHOW |
| OPEN, LEAVE | open the app named in text; go to the page before me. Only from the app in front |
| KEYS | keyboard kind 0 none, 1 prose, 2 terminal, 3 address, 4 password; text: around the cursor, which stands after `value` bytes. The keyboard covers the page from row 846 on |
| PONG | answer to PING |
| PRESSED | answer to TOUCH 14: the thing under his finger is this box (value 1: y in rows of the paper). id: that of the TOUCH |
| COPY | he copied. With it: a file, one clip as `clip_write()` in text/ writes it. Ink keeps it, tells the other apps and gives the words to the computer. Only from the app in front |
| SHARE | put this into the folder on the computer. kind 0: words, with it a clip as above; kind 1: a file, text: its path, a line break, the name it shall have there. more: so many follow at once. Ink says beside his finger what became of it. Only from the app in front |

| Ink says | |
| :-- | :-- |
| SHOW | he sees you now. kind 0: again, 1: first time since your start (value, text: your place), 2: paint the picture for the sleep. more 1: the dark look, 0: the light one (it may come while he sees you: paint everything anew). Answer with FRAME or READY |
| HIDE | he left. Save, answer SAVED, and paint nothing until SHOW |
| SHOWN | frame `id` is taken: the other page is yours again |
| WANT | paint rows y to y+h of the paper into the ring, paper row r at ring row r % 4344; never goes round its end |
| MOVED | the paper rests; value: the first row he sees |
| TOUCH | kind 1 tap, 2 double, 3 hold, 4 back, 5 forward, 6 top edge, 7 to 9 drag, 10 to 12 pinch, 13 cancelled, 14 a finger rests (id: a number for PRESSED); x, y: now; w, h: way since the landing; value: paper row under the landing, -1 none; more: pinch x 1000 |
| TYPED | the keyboard: kind, value, x, y, text = what, n, dx, dy, text of `key_out` |
| QUIT | end within 2 seconds |
| PING | are you there? |
| CLIP | there is something else to paste. With it: the clip, a file. After SHOW, or when it changes while he sees you |

**Never half a page.** An app paints only the page that is not shown, says FRAME, and leaves both alone until SHOWN. In the ring it paints only the rows of the WANT that is open; Ink does not look at those until FILLED. There is one WANT at a time.

**Scrolling is Ink's.** It moves the paper, asks for rows ahead of his finger, and goes only as far as there are rows. The app never knows the finger.

**What an app never says:** a display mode, a refresh, a flash. It says what a part *is*. It says which thing lies under his finger; Ink turns that dark while he presses, everywhere in the same way.

**Patience.** An app that leaves a question open for 10 seconds, sends over 1000 messages in a second, or breaks the shape, is ended. Long work belongs in a process of its own.

**When Ink is gone** the line closes. The app keeps its memory, tries to connect ten times a second for 30 seconds, says HELLO again with the same memory, then PAPER and FRAME as they were.
