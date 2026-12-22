# What Notes needs from Ink and cannot get yet

Everything is ready on the side of Notes: only `outside.h` changes (three small functions and `CAN_SHARE`). Until then Share stands there pale and does nothing, and Copy works inside Notes only.
The numbers are the next free ones after PRESSED (13) and PING (72); whoever builds it may take others. All texts longer than a message (439 bytes) go along **as an open file**, the way HELLO brings the memory: a file without a name in /dev/shm (`wire_send(sock, &m, fd)`), read from its beginning. So nothing is cut into pieces.

| App says | | |
| :-- | :-- | :-- |
| COPY 14 | the file is one clip as `clip_write()` in ink/text makes it: the words, up to 2000 letters around them, app, title, where from | Ink keeps it, saves it (`clip_save`) and gives it to the helper. Only from the app in front |
| SHARE 15 | kind 0: words (the file is a clip as above). kind 1: a file of his; text: its full path; no file goes along. x, y, w, h: the thing he touched, in dots of the page | Ink hands it to `line/` and shows the short word itself beside the box: "Sent" when the other side has it (DONE 0), "Waits for the computer" when not. Several chosen notes: one SHARE each, `more` = how many still follow, so there is one word at the end and not five |
| ASK 16 | as SHARE kind 0 | opens the sheet "Ask Sonnet" over the page (FOUNDATION.md 3c). Notes would show "Ask" in the menu between Paste and Share |

| Ink says | | |
| :-- | :-- | :-- |
| CLIP 73 | there is something else to paste now; the file is the clip | to the app in front when it changes, and to every app before SHOW if it is not the one that app has. An app that never looks at it loses nothing |

In app.h, for all apps: `void ink_copy(ink_app *, const text_clip *)`, `void ink_share(ink_app *, const text_clip *, const char *path, box thing, int more)`, `void ink_ask(ink_app *, const text_clip *, box thing)`, and a call `void (*clip)(ink_app *, int fd)`.

## Two smaller ones
1. **`void ink_go(ink_app *, int place)`**: scroll there, the rows are as they were (PAPER with kind 0 and `more` = place; roll.c can do that already). Today Notes has to call `ink_paper()`, and then all rows count as new: about three screens are painted again each time the cursor leaves the window.
2. **A thing over the page.** "Are you sure?" lies over the header and over the paper that scrolls. Notes paints its paper into the page meanwhile and tells Ink that there is no paper (`flat` in notes.c). It works without a blink, but every app with a list will want it. A page part that lies *over* the paper (PAPER with a box that is left out) would make it one line.
