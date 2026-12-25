# Companion and Web: contract (20 Dec 2026, from SPEC.md sections 6 and 8, NOTES.md section 24, and my measurements)
Two halves that meet only in section 2: the Mac half (`companion/`, Python 3 standard library only) and the Kindle half (`apps/web/web.c`).
First slice: link, protocol, web pages with typing, reading view, save, offline page. GIFs since 20 Dec 2026 (section 3). Not yet: Drive, AI, dt, news pusher, Send to Mac.
Design comes last (his word, 20 Dec 2026): plain and clear, same fonts as the other apps, no new artwork.

## 0. Measured (cable)
Reverse tunnel: connect 84 ms, there and back 1 ms, one raw 1-bit screen 32 ms; nobody on the Mac = refused in 0.7 ms. Wi-Fi: ~1.66 MB/s.
Chrome: one scroll to picture 250 to 600 ms; navigation 1 to 2.7 s. Fast refresh (A2) 0.2 s, full flash (GC16) 0.67 s.

## 1. The link (Mac: companion/link.py)
- Hosts in this order: kindle-usb, kindle, kindle-ts; each is tried by a TCP connect to port 22 with a 2 s limit (address from `ssh -G HOST`), never ping.
- One `ssh` per link, started by us, BatchMode, ExitOnForwardFailure=yes, ControlMaster=no,
  `-R 127.0.0.1:18080:SOCKET`. SOCKET is a Unix socket in a 0700 folder of our own on the Mac: no TCP port on the Mac, so no web page and no
  other user of this Mac can reach the service.
- The remote command is a heartbeat reader: the Mac writes one line every 5 s; when 20 s pass without one, the remote shell ends its own
  dropbear session (its parent), so that a dead link never keeps port 18080 busy. It ends by itself when the Mac closes it. It writes no file.
- A link that ends is tried again after 1, 2, 5, 5, ... s. While the Kindle sleeps this is normal: no error, one log line per change of state.
- The cable wins: when kindle-usb answers and the link runs over another host, and no app is connected, move to the cable.

## 2. The protocol (127.0.0.1:18080 on the Kindle)
One TCP connection per app. Lines are UTF-8, end with \n, at most 4096 bytes with the \n; words are separated by one space; the last word of a line
marked TEXT runs to the end and may hold spaces, never control characters. An unknown line is ignored (so that either side can be newer).
A line too long, bytes that are not UTF-8, a frame outside the view or a wrong size ends the connection.
- Kindle first: `alpine 1 web W H` (the view in px, W a multiple of 8). Mac: `ok` or `no TEXT` and it closes. Anything else as the first line: closed
  without an answer. One web client at a time: a new one replaces the old one.
- Kindle to Mac (places in view px):
  `tap X Y` | `swipe X Y UX UY [MS]` (landing, lift, how long the finger was down: under 300 ms the page goes on further) | `touch X Y` (a finger has just landed) | `drag X Y D [E]` (a finger that landed there has moved D dots, down is more, and is still down; E: dots to the right, only while `scale` is over 100; `swipe` ends it) |
  `pinch X Y F DX DY` (two fingers landed around X Y, are F thousandths as far apart now, moved DX DY dots along, and one has lifted; the answer is `at end F`) | `page down X Y` | `page up X Y` (the place of the tap) | `back` | `forward` | `go TEXT` (address or search words) |
  `type TEXT` (into the field that has the focus; spaces count) | `key enter|delete|del|left|right|up|down|all|undo|redo` + ` a` or ` m` (the Mac's editing keys: a = with Option, by words; m = with Command, to the end of the line or the text; Chrome does the editing: `delete a` the word before, `delete m` to the line's start, `del a` the word after, `del m` to its end, `left a` `right a` by words, `left m` `right m` line start / end, `up m` `down m` text start / end; `all` selects the whole field, so that the next typing replaces it; `del` is the key that deletes forward; other pairs are ignored) | `blur` | `reader 0|1` | `zoom 2.0|2.5` | `turn 0|1` (where Rotate stands: a full-screen film lies sideways when 1) | `dark 0|1` (dark mode: the display turns the page, but not a film that plays. With 1 a film that is drawn on a dark ground goes out as white ink on black, not as black ink on white; a new link, and an app that never says it, is light)
  `save` (an article as an EPUB; on a video page a book of slides, made by `alpine slides`) | `stop` (loading) | `do side|new|chat|code` (only the Claude window, companion/appwin.py: its sidebar, a new chat, its two pages) | `look` (send the whole view again) | `shown N` (frame N is on the screen)
  | `film jump -10|10` | `film toggle` (pause or go on) | `film speed N` (25 to 300, steps of 25) | `film controls` (show the controls).
  What a finger means on a film is decided in one place, `apps/filmhand.h`: a tap that begins inside `eye` is handled there and no `touch`/`tap` line goes to the Mac for it, except while `controls 1`: a finger that lands in the bottom part (`fh_part() == 2`) is a plain finger as today (`touch`, `tap X Y`). A finger that moves off before it rests (`FH_MOVED`) is a plain finger from there on: upright the page scrolls as today, sideways nothing happens. An old Mac that sends no `eye`: everything as today.
- Mac to Kindle:
  `frame N X Y W H CODE BYTES` + BYTES of data: 1 bit per dot, 1 = black, leftmost dot in the top bit, rows of W/8 bytes; X and W multiples of 8; CODE =
  `raw` or `pb` (PackBits over the whole data, Apple's rules, byte 128 is skipped). N counts up from 1.
  `state back=0|1 forward=0|1 reader=0|1 canread=0|1 zoom=2.0|2.5 loading=0|1 scale=N video=0|1` (zoom: names for normal and large, the real sizes are 2.15 and 2.69 dots for a px, service.py SIZES; video: the page's main thing is a video, Save then makes a book of slides; N: percent, 100 to 500, how far he has zoomed in with two fingers) | `side 0|1` (from the next frame the picture lies sideways (1) or upright (0); only when it changes, a new link starts at 0) . An app whose whole page lies on its side (Rotate, 24 Dec 2026) begins its link with the wide view, `alpine 1 web 1448 1072`: the page is laid out for it, everything on this line counts in that view, `side` is never sent, and only the fields of a film (apps/SPEC-live.md) come turned for the glass, in the glass's places. Turning Rotate begins a new link; the page stays at its place | `url TEXT` | `title TEXT` |
  `field 0` | `field 1 text|search|url|email|number|password|area` (a text field got the focus) | `say TEXT` (one short line for the user) |
  `caret N X Y H L R PX` (before `field 1` and with each picture while a field has the focus: where its cursor stands in the picture that follows, or in the last one if none does: left, top, height, left and right end of the field's lines,
  letter size, all in the view's dots; N: how many `type` and `key` lines of this connection that picture has. `caret N` alone: the place is not known: password, another site's frame, scaled or right-to-left fields; then the Kindle shows its own box) |
  `saved TEXT` (file name) | `film ID` (he tapped a video to watch, and it is on the list of films now: the app starts `/root/apps/video ID` and comes back to the page after it; also sent without a tap on the player when his tap, Enter or address led to a page that is a YouTube video, once per visit) | `mark X Y W H` (the answer to `touch`: the link or button there; the Kindle turns it black; no answer = nothing to press) |
  `at D F [E]` (the page has gone D dots (E to the right) with the finger: F = 1 in the frame that follows, 0 in the picture that is there; every `drag` gets one) |
  `at end F` (the same for the `swipe`, each one gets it: the picture stands where the page stands now) | `leave` (he went back and nothing was left to go back to: the app closes) |
  `clean X Y W H` (view dots, X and W multiples of 8: a moving picture came to rest here; one GC16 refresh of just this box. Sent after its last frame; for a film only if it ran there for 2 s and the page has not moved since)
  `eye X Y W H` (where the film he watches stands on the glass, playing or paused; `eye 0 0 0 0`: none, or it is a YouTube Short, or less than 200 x 120 dots of it show; told once per change; same places as `live X Y W H`)
  `speed N` (the film's speed in percent, told once per change; a new link knows 100) | `controls 0|1` (do our controls show in the page now; a new link knows 0)
- Two fingers: the Kindle shows its own picture larger or smaller at once, the Mac then sends the sharp one. While `scale` is over 100 a finger moves the page in every
  direction and a swipe to the side is no Back (but one that lands within 100 dots of the left edge). Less than 108 % springs back to 100.
- Words he chooses (InkOS): `mark X Y` (he holds there) | `mark to X Y` (his finger is there now; one at a time, after the answer) | `mark text` (the words, please) | `mark off`. The Mac answers the first two with
  `marked X Y W H ...` (a box for each line, view dots; `marked same`: as before; `marked` alone: no words there) or `link X Y W H ADDRESS` (he holds a link), and `mark text` with lines `quote words|before|after TEXT`
  (each up to 900 letters, to be put together; `\n` is a new line, `\\` a backslash) and `quote end`. Nothing is chosen in the page itself: the site notices nothing.
  Before `marked` comes `write X Y W H 0|1` if one can write there (its box; 1: something stands in it that may be copied): in a line or a box to write in no word is marked, and `mark text` gives all of it.
- Copy and Paste (25 Dec 2026): `paste add TEXT` (a piece, at most about 2000 bytes, with `\n`, `\t` and `\\`) as often as needed, then `paste end`: all of it goes into the field that has the cursor, as a paste
  (the page hears of it and may take it itself; counts as 1 in `caret N`), or `copy`: onto the computer's clipboard. The Kindle's own clipboard is InkOS's (`/run/ink/clip`, ink/core/share.h).
- Back: the start page is always the first page of the history; a page that only sent him forward again is left out the next time. A swipe down of at least
  half of the view where nothing scrolls up any more loads the page again.
- The Kindle multiplies a finger's way before it tells it (1.7 times, not where he has zoomed in), and `drag` may name a place a little ahead of the finger; `swipe` then names the real one.
  A quick swipe goes on by itself on the Kindle (it asks for the last place at once and draws the way there), and only then comes `swipe`, with MS = 300 or more, so that the Mac adds nothing.
- Flow: at most one frame is under way: the next one is sent after `shown N`, and only the newest picture is sent. A change smaller than a third of the view
  is sent as its bounding box, and so is every change inside the picture that plays, however big it is.
- Read ahead (rows for later; both sides optional): the Kindle says `ahead 1` right after its first line; an old Mac ignores it, and without it the Mac sends none of this.
  `place V P L T B` (Mac to Kindle): the picture on the screen (with the frame that follows in the same write, if any) begins at page row P (page dots); the page is L rows long;
  the top T and bottom B rows of the view are covered by things that do not scroll (fixed or stuck bars). V changes whenever rows sent before are no longer right (new document, zoom,
  reader, scale, width, page length, a list inside the page scrolled, or the rows differ from what a later look shows). L = 0: the page itself does not scroll (a list in it does): keep nothing.
  Sent whenever one of them changed while the page rests, also together with `at end`; never in answers to `drag`. T + B over half the view: L = 0.
  `ahead V P` directly followed by `frame 0 0 0 W H CODE BYTES` (W the view's width, H up to its height): rows P .. P+H-1 for the Kindle's store; never drawn at once, no `shown`; an old V is thrown away.
  The Kindle scrolls by itself (InkOS; both sides optional): `rows 1` after `ahead 1`. Then a list that is all that scrolls counts as the page (`place` is about it), and `place` comes with every
  picture of a page that scrolls. `scroll V P` (Kindle to Mac): he is at page row P now; the Mac goes there and answers with the picture and its `place`. An old V is not answered with a move.
  Any other line between them, a frame 0 without `ahead`, or a frame 0 that is not at x = y = 0 and as wide as the view ends the connection like any wrong frame.
  The Kindle keeps rows by page row (up to 16384); a swipe is drawn from them, and the rows under T and B are not overwritten by the answers to `drag`. It clears them when V changes, L = 0, the connection is new, or the zoom or scale changes.
  The Mac (companion/ahead.py, Page.away): when idle (nothing to send, last frame shown, 250 ms after a touch, page loaded, scale 100) one step = scroll there, take the picture, scroll back to exactly the same place
  While his finger takes the page along (each `drag` answered, the next one not there yet) steps go in between, in whole strips and only on his way: who swipes on and on never lets the page rest. `place` is not told then.
  (scrolls and Chrome's previews of it are held back); order: one view below, two below, one above, three below (after a swipe up the other way round); never beyond the page; no row twice; pieces at most one view.
- Both sides must survive a connection that ends at any byte.

## 3. The Mac half
- `companion/alpine` (executable, Python): `run` (link + service, stays in the foreground), `status`, `signin` (opens a normal Chrome window with web/profile;
  he signs in himself; `run` waits while that window is open and says so on the Kindle), `check URL OUT.png`, `selftest`. Nothing starts by itself at login.
- `companion/link.py`, `companion/service.py` (protocol), `companion/browser.py` (Chrome; start from web/web.py.draft, whose functions were never run, and
  from web/web.py; leave both files as they are), `companion/picture.py` (1-bit pictures, PackBits), `companion/epub.py` (from web/make_epub.py).
- Behaviour (his answers): the page follows the swipe by the swipe's own length; opens the last page at the place he left it; new tabs stay in the one tab;
  light colours, crisp letters, mixed dither. The app decides what a touch means (section 4), the Mac does what the line says.
- `go TEXT`: an address if it has a scheme http(s), or a dot and no space; else a Google search (his choice, 21 Dec 2026). Other schemes
  (file:, javascript:, data:, chrome:) are refused with `say`, also when a page tries them by itself. start.html is the only local page.
- Pictures that move (companion/moving.py): img, video, svg and backgrounds without text, at least 64 x 64 dots on the screen, that change by themselves at least
  twice within 2 s, 0.9 s apart (seen in Chrome's small previews, not by file names). The biggest one plays: at most 4 pictures a second, only its own box, with a
  fixed 8 x 8 pattern tied to its corner and one brightness for its whole run. After 20 s it rests on its last dots, the Mac sends `clean`, and its changes
  send nothing more. A tap on it starts or stops it; on a link or button the page gets the tap. Off the screen it stops at once, back on it plays again.
  Drawings on one dark shade are shown on white; photos and film never. For 0.4 s after any touch nothing plays, so that the answer goes first.
- Downloads are off. Permission requests (camera, place, notifications) are refused. No cookie banner is ever accepted by us.
- Dialogs of a page are closed (dismissed) and shown with `say`. A call to Chrome has 10 s; a dead Chrome is started again once within 60 s on the saved page.
- Pop-ups (21 Dec 2026): `window.open` with features naming width, height or popup, or with an empty/about:blank url after a click less than 5 s old, opens a real second page with `window.opener` and returns its real value; a pop-up request without a click in the last 5 s gets `null` and is closed at once; other new tabs, `target=_blank` links and forms stay in the one tab. `window.close` works inside a real pop-up, is a no-op in the main tab; `window.print` is a no-op everywhere. A page target with `openerId` our tab becomes the page the Kindle shows (its own setup calls, size, scripts, screencast, input, scrolling, fields and `url`/`title`/`state` lines), up to 3 pop-ups deep (deeper ones open in the page in front as before); the main tab stays alive behind it with its screencast stopped, and comes back at once with a fresh picture, address and state lines when the pop-up closes itself, crashes or is closed. Back on a pop-up with no history closes it. A new `go` address, favourite or home closes all pop-ups first, then opens in the main tab. `companion/test_popup.py pieces` checks this against a fake Chrome; `chrome` checks the real thing on two local origins (owner runs it).
- Reading view: the article only (title, author, date, text, pictures, code, lists, tables), one column, black on white, 19 px at zoom 2.0; links work;
  `canread=0` when no article is found, and on a page of cards (big boxes that are links, with most of the words). It keeps what the page shows (selftest `formats`): films, drawings, diagrams
  and players as pictures (taken before the sheet is up, at most 3 s, 24 of them), bold and slanted by style, headings by their looks, frames of notes, code editors, ticks and numbers of lists. Own code, offline, no library from the net.
  Text settings (21 Dec 2026, no protocol line): the sheet has one `Aa` button, pinned at its top right (it does not scroll, and the title starts under it). A tap opens three rows:
  Text 16/19/22/26/30/36 px, Lines 1.3/1.5/1.7/1.9, Margins 12/26/48/80 px each side. One tap is one step; headings, byline, code and tables follow the letter size; the middle step
  of each is what the sheet always had. The rows lie over the text (they move none); the block just under them stays where it is when a value changes. A tap on Aa or anywhere else
  in the sheet closes them (a tap elsewhere only closes: it opens no link). Plain black on white, every target at least 56 px high. The three steps are kept for all articles in
  `reader.json` beside state.json (three small numbers, no text), and are sent to the page with each reading view.
  Back in the reading view: `back` (button or swipe from the edge) first undoes the last jump inside the sheet (a `#` link or footnote moved it; at most 50; gone when the sheet is
  turned off). With none left it is the browser's Back, as before. A tap on a link that leaves the article (and a Forward from it) is kept in memory only: the address and the place at the top of
  the sheet (which block, how far down in it); at most 50, forgotten at `go`, a new app, or when Chrome stops. When Back comes to that address, the reading view is made again there, with
  the same settings (the picture of the plain page is not sent first); a line from him cancels it.
- `save`: the article as an EPUB in /mnt/us/documents on the Kindle (through the link's ssh, temporary name, then rename; never over an existing file: " 2"),
  name from the title without characters that FAT refuses.
- Our controls (live.js, 21 Dec 2026): drawn by the Mac into the page, not by the Kindle and not the site's own: play/pause, the play head with its line,
  "1:23 / 12:46", loudspeaker (mute), CC (our captions on or off: `words`), full screen (enter: `full()`; leave: `document.exitFullscreen()`). They stop there
  (stopPropagation), so that the site does not act on them. A strip 52 px high over the film's bottom edge; in full screen, if there is room under the film,
  right under it (the captions then stand above or under it, never on it); appended to the fullscreen element. Hidden 4 s after the last touch on it or the
  last `film controls`; `controls 0|1` follows it. The play head is computed from currentTime every 500 ms, always a whole number of dots (zoom 2: half a px),
  never backwards while the film plays, and does not wait for `timeupdate`; the time text changes once a second. While our controls show, the film goes on.
  YouTube shows its own controls only after a tap on the page; he never taps the page there now; nothing of YouTube is hidden.
  `film jump -10|10` adds to currentTime, kept inside 0..duration (several in a row add up); `film toggle` pauses or plays the film he watches as his own act
  (not our pause for a sheet); `film speed N` sets playbackRate = N / 100, pitch kept, and stays for this film.
- Private: web/profile is never read, copied or printed by our code. The log has addresses without query and fragment, no typed text, no field contents.
  Text typed into a password field is never kept anywhere. state.json: address and scroll place only; reader.json: the three steps of the text settings only.

## 4. The Kindle half: apps/web/web.c
- Built like the other apps (ui.h, the bar's shim, gest.h, slide.h; apps/SPEC-1B.md section 0 holds). Real rows: bar 0..39, view 40..1383
  (1072 x 1344), toolbar 1384..1447. A finger that lands up to 24 px above the toolbar counts as the toolbar when it is a tap.
- Toolbar, seven equal fields: Back, Forward, Address, Save, Zoom, Clean (one full flash), To Mac. (No Reader any more: his, 20 Dec 2026. The `reader` lines of section 2 are unused and go in the clean-up.) What cannot work now is greyed. No fake buttons.
- Touches in the view: tap = `tap`; tap in the lowest 120 px = `page down X Y`; tap in the top 120 px = `page up X Y`. The Mac turns `page up` into a normal click at X Y
  when the page is at its top, and `page down` when the page is at its end or does not scroll; up and down swipe = `swipe`; sideways at least 180 px and twice as wide as high: right = `back`, left = `forward`.
  While the keys are open a tap in the view goes to the Mac as it is.
- Address: the address line with a text field opens over the view with our keyboard; Enter = `go`; a tap outside closes it. `field 1` opens the keyboard with a
  line that shows what he types; each change goes out at once (`type`, `key delete`); password fields show dots and the last letter for 1 s. Keyboard: the
  same size and manners as the Terminal's: 88 px, space-bar cursor, a tap above the keys closes them, a tap where they would be opens nothing here
  (the toolbar is there), `blur` when they close.
- Refresh: frames with A2, only the box that changed; a full flash after 12 full-view frames, but only with the first picture of another page (never while he scrolls, also not when a list changes the address on the way), on Clean, and when the keys close. `shown N` goes out when the
  picture is in the frame buffer and its refresh has started; a new refresh waits for the one before (the panel's own marker).
- `clean`: when the panel is free and no finger has touched it for 3 s, and after a frame that waits, because that can be the answer to a touch. One that does not fit is ignored, and so is
  one whose place is gone: a swipe or a new whole picture came first. (On X every swipe ends a film: that was a black flash after almost every swipe.) What fast refreshes leave pale is finished
  without a flash 0.6 s after the page rests (desk/panel.h), also where a film was, and a film starts only after that.
- Never blocks: connect, read and write without waiting, poll() over touch, power button and socket; the bar's clock goes on. A frame is read into a second
  buffer and drawn only when it is complete.
- No Mac (refused, or nothing for 10 s after a `look`): the offline page at once: "The Mac is not connected", the saved articles (EPUBs in /mnt/us/documents that
  we saved: list in /mnt/us/linux/web.saved, opened with /root/apps/books, else /usr/local/bin/books), and "Try again". It tries again by itself every 5 s.
- Leaving and coming back shows the last picture at once from /tmp/web.last (RAM), then the live one.
- Sleep: the connection is closed before the Kindle sleeps and opened again after.

## 5. Tests
- Mac: `companion/alpine selftest` without Kindle, without network, with a throw-away profile; a fake Kindle speaks section 2. The reading view: `reading`, `reading_style` (Aa),
  `reading_back` (jumps, links out; Chrome keeps the page it leaves) and `reading_back_reload` (the page is loaded again).
- Kindle half: the stand-in (`build.sh simapp web`) against a fake Mac written in Python that speaks section 2, with broken, slow and cut connections.
- Independent tests from this file by someone who has not written either half.
