# Real video on the Kindle: contract between the Mac half and the app (20 Dec 2026)

His wish (SPEC.md section 0, no. 38): "real video ... usable / acceptable even if its extremely crude". Any film file of the Mac or a web address (YouTube).


**Whole pictures: an option behind the button, not the default.** He compared them on the Kindle (20 Dec 2026, 16:35): "smoother is the way, the other two are not that great" = four fields, 21 a second. How they work (his wish was: "can you do just 16 fps but make sure whatever you show is clearer?"). The four fields blur moving things, because the glass always shows four moments of the film. Now each F is one whole picture
(FIELDS 1, 1 bit a dot, w x h / 8 bytes), 16 a second (15 sideways), and the app turns every dot that has to, but for those that a refresh still under way is turning (whole_show in video.c): so many are under way: one refresh (188 ms at 31 degrees) x rate = 3.
Dots that had to wait turn with the next picture, or 1.5 pictures later when none comes. Simulated on film scenes: 2 % of the dots are one refresh late. Measured on the Kindle: 16 a second, 1 in 60 left out, app 10 % of the processor; sideways 45 %.
`view X Y W H TURNED DOT RATE FIELDS`: FIELDS 1 or 4 (4 when missing). The button goes on from smooth (four fields, 21 a second): Clearer (whole, 1 x 1) -> Coarser dots (whole, 2 x 2) -> Smoother. The Mac keeps at most 12 MB of pictures ahead.
Tests: apps/tests/test_video_whole.py, test_video_app.py (independent, by DeepSeek), companion/test_video.py clear.

## 1. What the display can do (measured on the Kindle, 20 Dec 2026, apps/tests/fps/stagger.c)
- One dot needs 118 ms to turn (A2). But the display works on many refreshes at once, as long as they change different dots.
- So the dots are dealt out to 4 FIELDS: in each square of 2 x 2 dots, field 0 is the dot (0,0), field 1 (1,1), field 2 (1,0), field 3 (0,1) (x, y). Each refresh changes only the dots of one field. Measured with real film:
  23.3 refreshes a second at a rate of 24, almost nothing left out, drawing 5 ms and driver 16 ms each.
- A dot is 1 x 1 or 2 x 2 px. The picture is drawn turned by 90 degrees when he holds the Kindle sideways (more than twice the area).
- Strength: A2 (9 pushes of the ink) is pale. DU with a warmer range pushes more and takes longer: told 40: 12 pushes, 22 refreshes a second; told 35: 14; told 32: 16 (all that this ink wants at 32 degrees), 17 a second.
  His pick (20 Dec 2026, 15:32): "somewhere between 2 and 3 (closer to 2)", beyond that he sees ghosting = told 35, 14 pushes, about 21 a second. In a colder room the app takes the step with the same share of what the ink wants there
  (84 %), but none slower than 28 frames (0.33 s a dot, 11 a second); below about 18 degrees the picture gets paler for that.
- The Kindle has no speaker: the sound comes from the Mac, and the sound is the clock.

## 2. The line
The app connects to 127.0.0.1:18081 on the Kindle; an ssh of ours (companion/link.py, class Link, with port=18081) leads that to a Unix socket of the Mac half (`run/video.sock`, 0600, folder 0700). One app at a time; a new one replaces the old.

App to Mac: lines of UTF-8 text, at most 1000 bytes, ended by \n:
- `video 1`                 the first line (version)
- `list`                    send the list of films
- `open ID`                 start this film where he left it (from the beginning when fewer than 20 s or 3 % were left)
- `view X Y W H TURNED DOT [RATE]` the box on the screen, in px, for the picture; TURNED 1: the Kindle is held sideways (section 4); DOT 1 or 2. RATE: so many fields a second at most
                            (the app knows how long its display needs; without it 24). Comes before the first `open`, and again
                            when he turns the Kindle or changes the dots: then the film goes on at the same place in the new view
- `mute 0|1` the sound of the Mac on or off; it runs on silently, so the clock stays; kept until the app says hello again (the app then repeats `mute 1`)
- `ink paper|film|auto` white ink on black is shown as black ink on white (paper), as filmed, or as the Mac judges the film; kept for this film
- `play`, `pause`, `seek MS` (absolute; limits are kept by the Mac), `close` (back to the list; the place is kept)
- `forget ID`               take this film off the list; a film that plays is closed first. The file or address itself is never touched; the Mac sends the new list
- `state SHOWN LEFT_OUT AHEAD_MS` about every 2 s while a film runs: for the log and for choosing a lower rate

Mac to app: messages: 1 byte type, 4 bytes length of the rest (little endian), the rest. All numbers little endian. GEN counts up with every open, seek and view change; the app drops everything that carries an older GEN.
- `L` list: lines `ID TAB TITLE TAB LENGTH_MS TAB PLACE_MS\n` (newest first; the texts have no tabs or line ends). PLACE_MS is where it will begin; a film that was seen to its end has PLACE_MS = LENGTH_MS and the list shows "seen"
- `M` u8 gen, u8 fields (1, 2 or 4), u8 dot, u8 turned, u16 x, y (px on the upright screen, x a multiple of 8), u16 w, h (DOTS as they lie in the screen's memory, w a multiple of 16), u16 rate * 100 (fields a second), u16 flags (bit 0: white ink on black is turned into black on white), u32 length_ms, title
- `F` u8 gen, u8 field, u16 0, u32 time_ms, then the dots of this field: for each row that has dots of it, top to bottom, w / 2 / 8 bytes (w / 8 with 1 field), leftmost dot in the top bit, 1 = black. With 4 fields only every second row has dots
  of a field (h / 2 rows). With 2 fields: every row, dots where (x + y + field) is even
- `C` u8 gen, u8 paused, u16 0, u32 place_ms: the sound is HERE now. At every change (play, pause, after a seek) and every 500 ms while it runs
- `S` u8 gen, u8 0, u16 0, u32 from_ms, u32 to_ms, text (may have \n): one subtitle, sent together with the fields of its time
- `E` text: something for him in plain English (no film, no network ...). The film is closed then. `I` text: a short notice ("Getting the film ..."), "" takes it away

## 3. Who waits for whom
- The Mac sends fields 1 to 8 s ahead of the sound, never more (the app has room for 12 s). After open and seek the sound starts only when at least 1 s of fields has been sent.
- The app shows field f when its clock (from the last `C`, running on by itself, corrected gently: at most 5 % faster or slower, a jump when it is off by more than 400 ms) has reached time_ms - 60 (half of the 118 ms). It keeps the order of the
  fields 0 1 2 3, and leaves out 4 at once when it is late. Without fields it stands still and does not flicker.
- When `F` runs dry (`AHEAD_MS` under 200 twice) the Mac lowers the rate: 24, 18, 12, or pauses the sound until 2 s are there again, and tells him with `I`.

## 4. The picture
- The Mac fits the film into the box (its whole picture, never stretched, black bars of the film cut off), in the middle. TURNED 1: he turns the Kindle a quarter to the left (the upright screen's RIGHT edge comes to the top): the film's top edge lies along
  the right edge of the upright screen, its left edge along the top (ffmpeg transpose=1).
- Dots: fixed pattern per place (blue noise, 64 x 64), so that still parts stand still; a dot turns only when it is clearly over its threshold (hold), else film grain would flicker. Brightness stretched per scene, at once at a cut, slowly otherwise.
- Dark films are made lighter (e-ink has a narrow range), but never inverted.
- Boards are (his, 20 Dec 2026, 15:35: "some content is done on a black screen, with white ink on top, and I think we'll have ghosting problems"): a film that shows one flat dark shade over most of its picture in at least half of six places
  becomes black ink on white paper, scene by scene, so that a face between two slides stays a face. A button turns it on (then for every dark scene) and off. Since 21 Dec 2026 each picture is judged by itself (ground.h), for every film, without asking whether the film is a board; `ink film` turns it off.

## 5. Sound
`mpv --no-video` with its JSON socket plays the sound of the same source and is the master clock; pause and seek go to it. No sound in the film: the Mac's own clock.

## 6. Films
Another app may start this one with a film: `/root/apps/video ID`. It plays at once, and leaving it ends the app (Web does that for a tap on a video).
`alpine video SOURCE` adds a film (file or address) and tells its title; `alpine video` alone lists them; `alpine video remove ID` takes a film off the list without touching its file or address. List with places in `run/films.json` (0600). Places are kept every 5 s and at the end; a film seen to its end shows `seen`. Nothing is downloaded for good: addresses are played from the net
(yt-dlp finds the stream; take the one in pieces, m3u8: the direct files are refused with 403, seen 20 Dec 2026). At most 720 lines high.

## 7. Fingers, controls, boxes
- Fingers on the film box go through apps/filmhand.h: double tap a side ±10 s (quick ones add up, one `seek`), a tap pauses/plays (`pause`/`play`), a resting finger changes speed (`speed %g`, nearest of 0.5 0.75 1 1.25 1.5 2), a bottom-edge tap shows the controls. A finger moved off before it rests is a plain finger as before.
- The controls (play head with line and times, all keys) are hidden while the film plays; a bottom-edge tap shows them and they go 4 s after the last touch (paused shows them for 4 s too). The tap that brings them presses no button. The title, subtitles and notices stay.
- A resting finger or a jump shows a white, black-framed box with black letters in the upper film (jump: on the tap's side), gone 1 s (jump 700 ms) after the lift; film fields never draw over it.
- The play head is computed from the film clock in whole dots at equal film-time steps, never backwards while playing, and only its own small box is refreshed.
