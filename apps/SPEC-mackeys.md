# The Mac's keyboard on the Kindle: contract (20 Dec 2026; SPEC.md section 0 no. 21)
One flick sends the Mac's typing to the Kindle, the same flick brings it back. Keys and, since the evening of 20 Dec 2026, the mouse (section 3; SPEC.md section 0 no. 54).

## 1. The Mac half: companion/keys/mackeys.swift (one file, `swiftc -O`), started as `alpine keys`
- Both Command keys pressed and released together, with nothing else in between, switch over (proposal, the owner has not confirmed it). A CGEventTap sees the keys (the owner gives the permission himself); while switched over, key events are swallowed and written to standard output, one line each;
  the Mac sees none of them. `alpine keys` carries the lines through ssh to the Kindle's pipe /run/alpine/keys.
- Back to the Mac at once: the same flick; the line is gone or a write takes longer than 300 ms; the screen locks; secure input is on (password fields of the Mac); the program ends in any way. The tap must never leave the Mac without a keyboard: when in doubt, let events through.
- A small sign on the Mac while switched over: a floating panel in the corner, "Typing on the Kindle".
- Lines: `t TEXT` (the letters that the key gives in the owner's layout, UTF-8, no \n), `k NAME MODS` for the others and for letters with Ctrl, Alt or Cmd: NAME = enter tab esc back del left right up down home end pgup pgdn f1..f12 or one letter; MODS = any of c a s m, or `-`. Auto-repeat comes as more lines.
  `on` after the switch, `off` before going back, `.` every 2 s as a sign of life.
## 2. The Kindle half: apps/realkeys.h, for any app
- The pipe /run/alpine/keys (mkfifo 0600, folder 0700, made by the first that needs it). The app in front opens it O_RDWR | O_NONBLOCK; an app that is hidden closes it. `rk_open()`, `rk_fd()` for poll(), `rk_next(rk_event *)` (1 = an event, 0 = none now), `rk_close()`, `rk_here()` (1 between `on` and `off`, and no longer than
  5 s without a line).
- rk_event: {type RK_TEXT | RK_KEY | RK_ON | RK_OFF, text[64], key (an enum), mods}. Lines over 200 bytes, broken UTF-8, unknown names and control characters in TEXT are dropped without harm; half lines wait.
- For the Terminal: `rk_bytes(const rk_event *, char *out, int n, int app_cursor)`: the bytes a real terminal sends for it (xterm: arrows with and without application mode, Ctrl letters, Alt as Esc in front, F keys, Shift Tab).

## 3. The mouse, and the keys in every app (20 Dec 2026, evening)
### 3.1 New lines in the same pipe (the Mac half writes them, only between `on` and `off`)
- `m DX DY`: the mouse moved, whole numbers, the Mac's points, right and down positive; movement is added up and sent at most 50 times a second; never lost, never 0 0.
- `b 1` / `b 0`: the left button goes down / comes up. Movement that came before a button line is sent before it. Every `b 1` gets its `b 0`, also when the switch ends in between (then `b 0` comes before `off`).
- `w DY`: the wheel or two fingers, whole points, positive = the content moves up (he sees what is further down), with the Mac's own direction setting already in it; added up, at most 50 a second; momentum included.
- Order in the pipe = the order in which things happened. An old reader drops lines it does not know: that stays so.
### 3.2 The Mac half
- While switched over the Mac sees no mouse event either: no click, no movement, no wheel; the Mac's pointer stands still and is hidden. The right button and other buttons are swallowed and not sent.
- Back at once by everything in section 1. The old rule "a click cancels the switch" falls away while switched over. In EVERY way back, also a crash or kill -9, the Mac has its pointer again: say how this is certain.
### 3.3 The Kindle half, in the shared shell (apps/inkshell.h), so that every app has it without its own code
- The shell opens the pipe (realkeys.h) while its app is in front and waits on it inside ink_poll(). The Terminal's own reading (termkeys.patch) moves over to this one reader, with the same behaviour as now.
- Pointer: an old-Mac arrow, about 24 x 36 px, black with a white edge, dots only (no grey). It appears with the first `m` after `on`, goes 3 s after the last mouse line, at `off`, and when the app is hidden. 1 point of the Mac = 1.6 px, kept inside the screen, the top bar included.
- Drawn with the fast mode (A2), at most 15 times a second, only the box that holds the old and the new place. The page under it always comes back dot for dot. An app may draw whenever it runs: take the arrow off before the app's code runs and put it back when it waits again, WITHOUT a visible flicker when the app drew nothing there. Never read the frame buffer dot by dot: keep a copy.
- `b 1`/`b 0` = a finger that comes down / lifts at the tip of the arrow, through the same path as a real finger (so bar, sheets, buttons, long press, drag all work); with the button down, `m` moves this finger. A real finger on the glass wins: it cancels the mouse's finger. The edge swipes (Home, Back, sheets) must not start from a drag with the mouse.
- `w DY`: `void (*ink_wheel)(int dy_px, int x, int y)` when the app sets it (Web: its scroll; Terminal: its scrollback; Notes, Files, Books in scroll mode: their scroll). Not set: dropped.
- Keys: `int (*ink_key)(const rk_event *)` when the app sets it. Web: text and keys go to the page as from the on-screen keys; Cmd L = address line, Cmd R = reload, Cmd [ = back; no text field open: arrows, space, pgup, pgdn scroll. Notes: text, enter, back, del, arrows, home, end at the cursor, Cmd left / right = start / end of the line. Other apps: Esc = the same as Back, nothing else.
- While keys come from the Mac the on-screen keys stay closed; after `off` a tap opens them as always.
- Without a mouse or keys nothing changes: no extra wake-ups, no extra refresh, same speed of touch.
### 3.3a Editing keys and paste (20 Dec 2026, night; apps/editkeys.h)
- The lines stay as in 3.1: a key with modifiers is `k NAME MODS` (Option+Backspace `k back a`, Cmd+Backspace `k back m`, Option+Del `k del a`, Ctrl+K `k k c`). A held key repeats its line. `editkeys.h` maps them for every place that edits text: `ek_map` (key line -> operation), `ek_target` / `ek_edit` (the text), `ek_term_bytes` (the Terminal).
- Words: letters and digits of any language plus ' and _; spaces and signs before the word go with it. Option+Backspace / Option+Del delete the word before / after, Option+Left / Right (Option+B / F) move by words, Cmd+Backspace and Ctrl+U delete to the line's start, Ctrl+K to its end (at the end of a line: the line break), Cmd+Left / Right and Ctrl+A / E (Home / End) go to the line's start / end, Cmd+Up / Down to the text's start / end, Ctrl+B F D H W N P as in a Mac field or shell. Shift only moves (no selection). Cmd+Z undoes, Cmd+Shift+Z redoes (apps/undo.h: it compares the text after each turn, so every kind of change counts; a step is a word, a run of single deletes, or one larger change such as a paste); in a field of a page it is `key undo|redo` (Chrome, or the page's own editor); not for passwords and not in the Terminal.
- Where: Notes (the lines are those of the wrapped text on the screen), every text entry (`text_entry` in apps/keys.patch: Files, Wi-Fi ...), Web's address line, Web's fields (`key NAME a|m` in companion/SPEC.md: Chrome does the editing; Cmd+A is `key all`), the Terminal (Option+Backspace ESC DEL, Cmd+Backspace Ctrl+U, Cmd+Left / Right Ctrl+A / Ctrl+E, Option+Left / Right ESC b / ESC f, Option+Del ESC d, Cmd+Del Ctrl+K, Cmd+K Ctrl+L).
- Paste: Cmd+V on the Mac sends the clipboard, only when pressed, as `k v m`, then `t` lines of at most 60 bytes (never cut inside a letter), a line break as `k enter -`, then `k v cm`; at most 10,000 letters; tabs as spaces, other control characters left out; nothing at all for an empty clipboard. The two key lines are marks: the Terminal wraps the text in ESC[200~ ... ESC[201~ when the program asked for it (mode 2004), and ends a paste that a broken line left open. Every other place ignores them. Notes inserts a paste as it is (no autocorrect) and draws once.

### 3.4 Desk
- desk/desk.c has its own loop on desk/shell.h. The pointer, the finger and Esc work there too. Desk must never end with exit code 13.
