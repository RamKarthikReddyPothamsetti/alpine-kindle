# The one line between the Kindle and the helper computer

**One connection carries everything.** The Kindle listens on 127.0.0.1:18099, so nothing outside can reach it. The computer comes in with `ssh -W 127.0.0.1:18099 HOST`: ssh's own input and output are the line.
Why so: the keys that are there today are enough, everything is encrypted and both ends are known, no port opens on the computer either (`-L` would open one for every program and web page there), and when ssh ends, the line ends. One line is one ssh, so there is no control connection.

**The way.** The computer looks at all ways at once (1 s): cable, Wi-Fi (the last address the Kindle told, and the one in `~/.ssh/config`), Tailscale. The best that answers wins; a worse one waits 0.3 s for a better one. New tries after 0.5, 1, 1 ... s; after 10 minutes without a Kindle every 3 s. On a worse way it looks for a better one every 10 s and moves only when no key, page or film went by for 3 s. The new connection says HELLO, then the Kindle hangs up the old one: nobody sees a gap.

**Heartbeat.** The computer sends PING every 2 s (every 10 s after a minute without use, for the battery), the Kindle's SEEN is the answer. Silence of 5 s (2.5 beats if that is longer): "no computer" is shown. 7 s more: hung up. When he opens something that needs the computer, the Kindle sends a PING itself and knows after 3 s.

**A frame** is `length (2 bytes), channel (1), type (1)`, then `length` bytes. Numbers are little-endian. We send at most 4096 bytes in one; type + 128 means the message goes on in the next frame of this channel. **Unknown channels, types and longer frames are skipped by their length**, and count for the flow control like all others. What comes after the known part of a message is ignored. A number never changes its meaning.

| Channel | | Kind |
| :-- | :-- | :-- |
| 0 | the line itself | |
| 1 keys, 2 state | the computer's keyboard and mouse; news (battery, open app) | live, always first |
| 3 clip, 4 ask, 7 file | texts copied; questions and answers; files | **things** (below) |
| 5 page, 6 film | pages of the browser; pictures of a film | live |

*Live* is gone when the line breaks: a key that arrives late would be typed into the wrong place. Their contents belong to the parts that use them.

**News** (channel 2, from the Kindle): type 3 RINGS, the words of a timer or an alarm that rings now (UTF-8). The computer plays a sound and shows the words in a small notice. It never opens a window or takes the focus. Types 1 and 2 are kept for the battery and the open app.

| Type on 0 | Contents |
| :-- | :-- |
| 1 HELLO | "CHLK", version (2), oldest version I understand (2), who I am (8), flags (4; 1: take over from another computer), credit for each of 16 channels (4 each), Wi-Fi address (4). The computer says it first and waits for the Kindle's. Versions do not fit: REFUSE 1 |
| 2 REFUSE | why (2): 1 version, 2 another computer is connected (it tries again after 30 s) |
| 3 SEEN | bytes read since HELLO (8), after every read that brought more than a SEEN |
| 4 GIVE | channel (1), how many bytes you may have sent on it since HELLO (8) |
| 5 PING | when the next one comes, in ms (4) |
| 6 CALM | from the Kindle: 1 byte, 1 = the Kindle saves its battery, so PING comes every 30 s and not every 2 or 10; 0 = as usual. Said after every HELLO and when it changes |

**The keys** (channel 1). Whatever catches them on the computer (`companion/keys` on a Mac) sends:

| Type | | Contents |
| :-- | :-- | :-- |
| 1 TEXT | to the Kindle | letters as his keyboard makes them, UTF-8, at most 400 bytes |
| 2 KEY | to the Kindle | the name of any other key: `Enter Tab Esc Backspace Delete Up Down Left Right Home End PageUp PageDown Insert F1 ... F12` or a small letter, before it what he holds: `Ctrl+ Alt+ Shift+ Cmd+` (`Alt+Left`, `Cmd+Shift+z`) |
| 3 PASTE | to the Kindle | he pastes these words (60,000 bytes at most, it may go on in further frames): they become the Kindle's clipboard and the app hears `Cmd+v`. Nothing in it: paste what is there |
| 4 ASKS | to the Kindle | who takes my keys? With up to 32 bytes of any kind |
| 6 MOUSE | to the Kindle | when (4: ms of the computer's own steady clock), the button (1: 0 up, 1 goes down now, 2 is still down, 3 the mouse has gone), then what came since the last message: to the right (2), down (2), the wheel (2, above 0: what is further down comes up). All three with a sign, in the computer's points. First it moved, then the button, then the wheel |
| 5 HERE | from the Kindle | 1 (1): Ink does; 0: an old app has the screen and reads them its own way (/run/alpine/keys). Then the bytes of the question. Also by itself, whenever it changes and at the start of a connection |

Ink gives the keys to the app in front as TYPED (app/PROTOCOL.md), or to an open sheet that he types in. While another sheet or the open apps are there, nobody gets them. Cmd+h is Home everywhere, and Esc is Back: it closes such a sheet and the open apps, and in an app it goes back, unless the app wants it for itself (Terminal, Web).

**The mouse** is one message for everything, so nothing can change places: a movement belongs to the button it was made with. The button is a state and not only a change, so a press that Ink has cancelled never comes to life again in the middle. What waits on the computer is added up, but never across a change of the button. While the button is down and the mouse stands still, 2 comes every 50 ms: Ink's time for that finger goes on only with these messages, so a lift that is late on the way is no long press. After 5 s without one, when the line breaks, and with 3, the finger is taken away as if it had never landed. Ink answers nothing.

**Other programs on the computer** use the line through `line serve`: door.py.

**Flow control, twice.** *Per channel:* GIVE, so that a film nobody takes stops alone. *For the line:* SEEN shows how long bytes are under way; the sender keeps only so much there that at most 4 to 10 ms of waiting come on top. A key is put before everything that waits, so this is all it can lose. Then clip, ask; then page, film and file share 4 : 4 : 1.

**Things** are sent once and arrive once. Each has a number (8) and stays in the sender's `outbox/` until DONE. One per channel at a time, the oldest first.

| Type | | Contents after the number |
| :-- | :-- | :-- |
| 1 OFFER | sender | size (8), age in s (4), name |
| 2 HAVE | receiver | how much of it I have from before (8), CRC-32 of that (4) |
| 3 START | sender | where I begin (8): there, or 0 if the beginning is not the same |
| 4 DATA | sender | place (8), bytes |
| 5 END | sender | CRC-32 of the whole (4) |
| 6 DONE | receiver | 0 safe, 1 nobody takes it, 2 no room now (again after 60 s), 3 it came out wrong, offer it anew |
| 7 GONE | sender | the file is no more: throw your half away |

**DONE 0 means:** written through to the disk under its own name and noted in `done`; a text is in the clipboard. **Only then "Sent" or "Copied" is shown.** If DONE gets lost, the thing is offered again, the receiver finds it in `done` and answers DONE without taking it twice.

**Notes** (channel 7). Words he shares and pages he sends become Markdown in `~/Kindle/From the Kindle`: `# TITLE`, lines `- kind: text` or `page`, `- app:`, `- source:` (an address, or a path and the place in it), `- picture:` (the name of the file beside it), `- time:`, then `---` and the text. `LATEST.md` there is always a copy of the newest one.

**A page he sends** (two fingers up) comes as one file whose name ends in `.parts`, made of parts as an ask: `name` (day, time, title), `head` (the note up to its lines), `body` (the text: what was on the screen, then all of it, then what is missing), `picture` (LENGTH `*`; without it: there is none). The computer finds one free name for both, writes the picture, then the note with the picture's name in it. So the two always belong together, whatever lies there already. A file with such a name that is not made of these parts is kept as it is.

**A picture** that arrives as a file or with a page goes on the computer's clipboard too, if it is at most 10 minutes old: long enough to walk to the computer and wake it, short enough that it does not replace what he copied there since. The same limit as for texts. On a Mac title and address lie beside it as words. A computer without a clipboard keeps the file only.

**An ask** is a thing on channel 4 made of parts: `NAME LENGTH\n` and the bytes: `question`, `passage`, `around`, `source` (address and title, or book, chapter, page), `picture` (LENGTH `*`: all the rest), `model` and `effort` (what he chose in the app Claude, `choice.h`; the computer takes only words it knows, and without them its own usual ones), and `talk`: the talk it belongs to, letters and digits the Kindle has chosen; a new one begins with it. The answer is a thing on channel 4 whose name is the ask's number in hex. While it is being written the computer sends live pieces (type 16: number of the ask (8), place (4), text) to be watched; whoever misses some gets the whole answer in the end. A byte 0x15 in an answer ends it: what follows is not Sonnet's, it says why there is no more ("Stopped."). A byte 0x16 stands only in the live pieces: here Claude begins to search the web.

**The talks** stay on the computer. Live messages on channel 4:

| Type | from | |
| :-- | :-- | :-- |
| 16 PIECE | computer | as above |
| 17 STOP | Kindle | the number of the ask in hex: no more of this answer, please. What there is of it is kept |
| 18 TALKS | both | empty: which talks are there? The answer: `ID tab WHEN tab TITLE` and a line end for each, the newest first |
| 19 TALK | both | an id. The answer: parts `talk`, `title`, `left` (so many earlier turns are left out), `asking` (the number of the ask that is being answered), then for each turn `ask`, `source`, `passage`, `me` or `ai`, `why`. After it come the pieces of the answer under way, from its beginning |
| 20 REMOVE | Kindle | an id: into the trash. The answer is a new TALKS |
| 21 BRING | Kindle | an id: out of the trash again. Also answered with TALKS |
| 22 RENAME | Kindle | `ID tab TITLE`: another name for this talk. Also answered with TALKS |
| 23 USAGE | both | empty: how much of his Claude account is used? The answer, and later by itself whenever it is another one: `five PERCENT WHEN`, `week PERCENT WHEN` (when it begins anew, seconds since 1970, 0: not known) and `at WHEN` (when it was so), a line each; empty: not known |

A text that waited more than 10 minutes becomes a file on the computer, so that it does not replace what he copied there since.
