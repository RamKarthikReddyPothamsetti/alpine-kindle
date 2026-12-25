# How an app and Ink talk

One app = one program. It has **a line** to Ink (a Unix socket, SOCK_SEQPACKET, `/run/ink/socket` or `$INK_SOCKET`) and **pages** in shared memory. `wire.h` holds the numbers; `app.c` does all of this for you, so read on only if you write your own.

**The memory.** The app makes one file in /dev/shm (rows of 1088 bytes, one byte a dot, 0 black to 255 white), deletes its name at once and sends the open file along with HELLO. It holds page 0, page 1, then a ring of 3 x 1448 rows. A page is 1072 x 1448; a turned one is 1448 x 1072 with rows of 1456 bytes, at the same place, and its ring has 3 x 1072 such rows (`wire_ring`). Only what is used costs memory. When both sides are gone, so is the file.

**Messages.** All have one shape: `len, what` (16 bits each), eight numbers `id, kind, x, y, w, h, value, more` (32 bits), then text (UTF-8, ends with 0, 439 bytes at most). `len` counts everything. What is missing is 0, what is too much is ignored, and **a message with an unknown `what` is skipped**: so old apps and a new Ink stay friends, and the other way round. A number never changes its meaning. A length that is wrong ends the line.

| App says | |
| :-- | :-- |
| HELLO | id: version; kind: 0 new, 1 Ink was gone and I was hidden, 2 I was in front; value 1: give me every gesture; more: ms since he saw me; w, h: how he wanted the page, as in SHOW; text: my name (`$INK_APP`); with it: the memory |
| FRAME | page `kind` is finished; the box is what differs from the frame before; id: a number of your own; value 1: it is a turned page |
| READY | after SHOW: show what you have. What is new comes as FRAMEs after it. Say it at once, unless he will find another page than the one he left (app.c does this; `ink_leaves`, `same`) |
| PAPER | a paper of `value` rows scrolls in this box (always as wide as the page: w 1448 says that it is one of a turned page); kind 1: all rows are new; more: go to this row, -1 stay. Kind 0 with a row in `more` only scrolls there: the rows stay as they were. Kind 2: it goes to row `more` before his eyes. An empty box: no paper; he sees the page |
| STALE | rows y to y+h of the paper look different now |
| FILLED | id: the strip Ink asked for with WANT is painted |
| LOOK | this part (value 0: of the page, 1: of the paper) is kind 0 text, 1 picture, 2 film. Before the FRAME or FILLED it belongs to. Without it: text |
| SAVED | answer to HIDE. value and text: how I find back; Ink keeps both and gives them back with SHOW. kind 1: he will find another page than this one, so do not show it when he comes back, but wait for mine |
| OPEN, LEAVE | open the app named in text; go to the page before me. Only from the app in front |
| KEYS | keyboard kind 0 none, 1 prose, 2 terminal, 3 address, 4 password; text: around the cursor, which stands after `value` bytes. The keyboard covers the page from row 846 on, a turned one from row 528 on (`wire_keys_top`) |
| PONG | answer to PING, with its id |
| PRESSED | answer to TOUCH 14: the thing under his finger is this box (value 1: y in rows of the paper). id: that of the TOUCH |
| COPY | he copied. With it: a file, one clip as `clip_write()` in text/ writes it. Ink keeps it, tells the other apps and gives the words to the computer. Only from the app in front |
| SHARE | put this into the folder on the computer. kind 0: words, with it a clip as above; kind 1: a file, text: its path, a line break, the name it shall have there. more: so many follow at once. Ink says beside his finger what became of it. Only from the app in front |
| ASK | kind 0: he wants to ask Sonnet about these words; with it a clip as with COPY. Ink lays its sheet over the page and does the rest. Only from the app in front. kind 1, from the app Sonnet: with it a whole question (parts, line/PROTOCOL.md), id: a number of its own; Ink keeps it until the computer has it |
| CAN | from now on (value 1), or no longer (0), I can do this. kind 1: be turned with Rotate in the Control Panel. more: 0, or the app itself wants to be shown upright (1) or turned (2) from now on. kind 2: two fingers in this box of the page make it larger or smaller; Ink shows the dots it has, blocky, in the fast mode. kind 4: a tap at the top edge is an ordinary TOUCH 1 for me, not the way to the top of the paper. kind 8: pen: the page is drawn on with a finger; a line begins when the finger has moved 12 dots and 30 ms have passed (usually 24 dots, 80 ms), and a second finger that lands after 150 ms of a line is not a pinch, so a thumb that rests does not end it. Two fingers that land together still say TOUCH 13 for the first. kind 16: in this box (id 0 or 1: there may be two) two quick taps are TOUCH 2 kind 32: taps and the keyboard (see below): value 1 on, 0 off; the box: where a tap closes the keyboard; more 1: a tap in the lowest 160 rows opens it. kind 64: my rows come from far away, tell me with MOVED 1 where the paper is going |
| LATER | (20) of the strip that WANT `id` asked for, only the rows of the box are here (y, h; h 0: none). STALE says when others came, and Ink asks again. Until then the paper goes on without them: what is missing is empty |
| OVER | this box of the page lies over the paper that scrolls, with the next FRAME; an empty box: nothing does. The paper stands still meanwhile, and a finger in the box has no row |
| DUE | something is due at a time, also when the app is gone or the Kindle is off. kind 0: id, value: when (seconds since 1970, unsigned), text: what it is called; the same id replaces it. kind 1: id, forget it. 16 at most for all apps. Ink keeps them in a file and wakes the Kindle for them |
| SET | a setting of the power. kind 1: battery saver, 2: stop charging at 80 %, 3: turn the saver on by itself at 10 %; value 0 or 1. Only from the app in front |
| TALK | to your half on the computer, now or never. value: the channel of the line on which you speak with it (4 Sonnet, 5 pages, 6 films); kind: what you say, 16 to 127, with text; 0 only asks whether the computer is there. From then on everything of 16 and more that comes on this channel is for you (TALKED). If the computer is not there, the answer is TALKED 0. If a message is lost although it is there (the connection has just broken, or is full), TALKED 1 comes when it can go: then say again what still matters |
| FILM | a film plays in the middle of this box of the page; kind: 4 or 1 fields (glass.h); id: a number for the film; value 1: the box is one of a turned page; an empty box: no film. kind 0: my film stands still from now on, before the computer has heard of it. Ink talks with the program on the computer about the pictures itself (host/film/DESIGN.md), and shows them. FRAME leaves the box alone, except below what OVER names |
| SENDS | (25) the answer to SEND, with its id: what he looks at. With it a file: title, where it is from, what is missing (each ends with a 0), then value bytes: the text on the screen, then more bytes: all of the text. The box: a part of the page that shows a secret openly; it is blackened in the picture. Without a file: there is only the picture |
| SYSTEM | he tapped a button for this. kind 1: restart, 2: shut down, 3: the original Kindle screen once, 4: Inkwell once. Ink asks him first, beside what he tapped. Only from the app in front |

| Ink says | |
| :-- | :-- |
| SHOW | he sees you now. kind 0: again, 1: first time since your start (value, text: your place), 2: paint the picture for the sleep. more 1: the dark look, 0: the light one (it may come while he sees you: paint everything anew). w, h: the page he wants, 1072 x 1448, or 1448 x 1072 when he has turned it. Answer with FRAME or READY |
| HIDE | he left, or the Kindle goes to sleep: it waits up to 3 seconds for the SAVED of every app he has left; so does Ink when it ends. Save, answer SAVED, and paint nothing until SHOW. After a sleep SHOW comes, kind 0 |
| SHOWN | frame `id` is taken: the other page is yours again |
| WANT | paint rows y to y+h of the paper into the ring, paper row r at ring row r % 4344, of a turned page r % 3216; never goes round its end. w: as in PAPER; one of the other shape was asked before the turn: do nothing |
| MOVED | the paper rests; value: the first row he sees; w: as in PAPER. kind 1, only for an app that said CAN 64: it is on its way; value: the first row he sees now; more: the one where it will come to rest, as far as Ink knows. Up to 7 times a second |
| TOUCH | kind 1 tap, 2 double, 3 hold, 4 back, 5 forward, 6 top edge, 7 to 9 drag, 10 to 12 pinch, 13 cancelled, 14 a finger rests (id: a number for PRESSED), 15 the paper stood at its top and he pulled it h dots further, and let go; x, y: now; w, h: way since the landing; value: paper row under the landing, -1 none; more: pinch x 1000 ; of the steps of a drag or a pinch (8, 11) an app that is busy and reads nothing gets the first 150, and then the end; 16 a tap that asks for the keyboard (see below): value 1 open it, 0 close it. It comes instead of the tap 1 |
| TYPED | the keyboard: kind, value, x, y, text = what, n, dx, dy, text of `key_out`. The keyboard of his computer comes the same way, with more names for kind 6 (app.h). Its Esc is Back, unless the app asked for it (`ink_own_esc`) |
| QUIT | end within 2 seconds |
| PING | are you there? |
| CLIP | there is something else to paste. With it: the clip, a file. After SHOW, or when it changes while he sees you |
| ARRIVED | a file has come from the computer; text: the folder it lies in. Every open app hears it, also one he does not see |
| RANG | what DUE asked for is due. Ink has brought this app to the front (once for each start of the app); id, value: when it was due, text: its name. It rings until the app says DUE again (later) or forgets it, at most 10 minutes. While an old app has the screen, or the Kindle goes to sleep, it waits |
| ASKED | what becomes of a whole question. kind 1: your question `value` has the number id (low half), more (high half); 0: it could not be kept. kind 2: a piece of its answer, value: its place in it, text. kind 3: it has arrived there. kind 4: its answer is complete, ask for the talk |
| TALKED | your half on the computer says something: kind, text, value: its length in bytes. What is longer than a message comes as a file with it, and a 0 behind it. kind 0: the computer is not there now, 1: it is, or it is again after a break in which what you said last may be lost, 2: your half has just come and knows nothing of what you said before |
| CLOCK | the film: kind 1: it plays; value: ms; more: the speed, 100 = as it was made; the box: where its picture is. Twice a second, and when it changes |
| SEND | (80) two fingers up: say with SENDS what he looks at. It may come later (a web page whose text is with the computer, a chapter that has to be read first), but after 15 seconds, or when the app has gone, the picture goes alone. The number is for this one: two can be under way. An app that is not in front any more answers all the same |
| CANNOT | right after HELLO, before SHOW, if this Ink cannot do something. kind 1: nothing of SYSTEM (a trial inside another system): draw such buttons pale |

**Never half a page.** An app paints only the page that is not shown, says FRAME, and leaves both alone until SHOWN. In the ring it paints only the rows of the WANT that is open; Ink does not look at those until FILLED. There is one WANT at a time.

**Scrolling is Ink's.** It moves the paper and asks for rows ahead of his finger. The page never sticks to the glass: an app that is just painting gets 60 ms, then a finger moves the paper all the same, and rows that are missing are empty until they come. A page that runs by itself waits for its rows, a second at most. The app never knows the finger; one whose rows come from far away (CAN 64) hears where the paper is going, so that it can fetch them in time.

**Turned.** He turns the Kindle a quarter to the left, so the top of the page is the right edge of the upright glass. Ink turns the picture and the fingers: an app counts all places from the top left corner as he holds it. Ink remembers for each app whether he wants it turned, and says so in every SHOW. The app decides, by CAN 1. What FRAME says counts. So a page is always shown in the way it was painted.
Every page can be turned, also one with a paper or an open keyboard. After a turn nothing in the ring is worth anything: the app says PAPER in the new shape, **then** FRAME. A PAPER of the other shape stops what moves; until its FRAME comes, 600 ms at most, he sees the old page. A FRAME whose shape is not that of the paper means: no paper any more. The keyboard stays open, and Ink lays the same keys over the new width.

**Two fingers.** For an app that said CAN 2, Ink shows a pinch by itself: the dot that lay at x - w, y - h of TOUCH 10 to 12 lies at x, y now, and all is `more` / 1000 times as large around it. What the app paints meanwhile he does not see. After TOUCH 12 it paints the sharp page and says FRAME (or PAPER), always, also when the page is as it was; until then, 3 seconds at most, the blocky one stays.

**What lies over the paper.** Around a question or a menu, inside its box, he should see the rows. So the app paints them into the page as well, below the thing (app.c does it with `strip`).

**Taps and the keyboard.** Opening and closing the keyboard by a tap is one rule, and it is Ink's, so that every app does the same. An app says CAN 32 (app.h: `tap_keys`) and Ink decides for each tap:
- the keyboard is open, and the tap lands in the free box, at least 24 dots above the keys (a missed key must not close it): TOUCH 16 with value 0, instead of TOUCH 1. The app closes the keyboard (`ink_keys` with none).
- the keyboard is closed, `more` is 1, and the tap lands in the lowest 160 rows: TOUCH 16 with value 1. The app opens it.
- every other tap is TOUCH 1, as before. So is a tap that lands on a thing (the app answered PRESSED: a button, a row, a menu), and one beside a sheet or the cards. On a turned page all is the same.
The app alone knows what "free" is, and says it with the box (an empty box: nothing closes the keyboard). A tap that does something in the page is not free: a tap into words moves the cursor, so the words of a note are not in the box and the header is; the text of a terminal does nothing, so it is. While something waits for his answer (a menu, a question, a name he types), the box is empty and `more` 0, so that the tap is the answer. A page that places the cursor itself with a tap (Notes) does not say `more`: its tap in the lowest rows already opens the keyboard, with the cursor in the right place. The app says it again whenever it changes; app.c asks `tap_keys` after everything that happens and sends only what changed.

**What an app never says:** a display mode, a refresh, a flash. It says what a part *is*. It says which thing lies under his finger; Ink turns that dark while he presses, everywhere in the same way.

**Patience.** An app that leaves a question open for 10 seconds, sends over 1000 messages in a second, or breaks the shape, is ended. Long work belongs in a process of its own.

**When Ink is gone** the line closes. The app keeps its memory, tries to connect ten times a second for 30 seconds, says HELLO again with the same memory, then CAN, OVER, PAPER and FRAME as they were.
