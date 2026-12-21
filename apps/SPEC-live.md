# A video plays in its own page: contract (20 Dec 2026; SPEC.md section 0 no. 47)
His words: "I would rather wait for watching it on youtube or whereever the video is natively rather than this", "yes try natively for the video, not in the video app"; "can you do just 16 fps but make sure whatever you show is clearer".
The page's own player runs in our Chrome on the Mac (apps/web + companion/service.py), with its sound and with his sign-ins. The Kindle's Web app shows its picture at its place on the page, as the Video app does (apps/SPEC-video.md): four fields under way at once.

## 1. Measured (20 Dec 2026, Mac under heavy load, real m.youtube.com)
A script in the page takes every picture of the <video> element (requestVideoFrameCallback, drawImage into an OffscreenCanvas of 1072 x 603, getImageData, grey, Uint8Array.toBase64, a CDP binding): 29.6 pictures a second, 5.3 ms each, 646 KB each, gaps 33 ms, at most 57.
YouTube's player starts 1.2 s after the address was given. It chooses 360p for our page of 536 CSS px: too soft for 1072 dots. The player's own function setPlaybackQualityRange('hd720', 'hd720') on #movie_player (in the page's world) or a bigger player box gives more.

## 2. The line
A second connection of its own, so that big page pictures never hold up the fields: the app connects to 127.0.0.1:18083 on the Kindle, ssh leads it to the Mac's socket run/live.sock (companion/link.py, class Link, port=18083). Messages exactly as in SPEC-video.md section 2 (M, F, C, S, E, I with GEN; lines `live 1`, `view ...`, `state ...`), so that the code for both is the same.
F messages carry the film's own time; C messages say which time is to be seen now. The Mac is only about a quarter of a second ahead (LAG), not 8 s.
On the main line of Web the Mac tells `live X Y W H` (the box in dots of the view, Y from the top of the view) when a video begins to play there, and `live 0 0 0 0` when it stops, is paused, has ended, is scrolled out by more than half, or is covered by the page's own controls.
On that line the Mac sends changes to `eye X Y W H` (playing or paused, all zeros for none), `speed N` (percent, initially 100) and `controls 0|1` (initially 0). Inside `eye`, filmhand.h decides `film toggle`, `film jump -10` or `film jump 10`, `film controls` or `film speed N` (25 to 300 by 25, at most once per 150 ms plus the final value on lift).

## 3. The Mac: companion/live.py
- Page side (a string of JavaScript that page.js takes in later; it must work in an isolated world, in frames of other sites and in open shadow roots): finds the playing <video> that is watched (not our looping silent drawings: `watched` in page.js), gives its pictures, its box, its time, and says play, pause, seeking, ended, waiting, resized. A picture that cannot be read (protected or from another
  site without permission: a SecurityError or only black for 2 s while the time runs) is told once, and the page stays as it is, with the plain sentence "This video can only be played in the Video app." or "This video is protected." 
- The pictures go through film.c (its options: SPEC-video.md section on looks, `paper` for white ink on black: is_board() on the first pictures and at cuts) at the rate that the app names, and out as F.
- Sound: Chrome plays it itself on the Mac (the flag --mute-audio goes; every <video> and <audio> of every page is muted by the script except the one he watches). It must be heard when its picture is seen: a MediaElementSource with a DelayNode of LAG, set from what the app reports; where the browser does not allow that for the site (silence would come out) the element keeps its own sound and LAG is made as small as it goes.
  Never sound without a picture: when the app has gone, the video pauses.
- A tap at the bottom shows the Mac's controls. While visible, that band takes ordinary `touch` and `tap X Y`. Without `eye` all taps work as before. Fields leave `live_hole` free for the A2 sign until 1 s after a speed hold or 700 ms after a jump. Then fields refill it, or Web restores the page if paused.
- Quality: 720p where the player lets itself be told; never more than 1080p.

## 4. The Kindle: apps/live.h
Taken out of apps/video/video.c (fields, strength by the sensor, clock, store), for use by web.c later: `live_open()`, `live_box(x, y, w, h)` (0 sizes: stop), `live_fds()/live_wait()` for the app's poll loop, `live_turn()` (draws what is due, at most one field a call, under 25 ms), `live_rest()` (stop and forget, before anything else draws on that box), `live_close()`. While it runs, the app draws nothing inside the box.
Store small: 2 s. Late fields are left out (4 at once, as in video.c). video.c itself stays as it is.

## 5. Tests
Without network: pages of your own with made films (ffmpeg test patterns with a flash and a beep every second), served inside Chrome as companion/selftest.py does. Rate, order of fields, box right after scrolling and zoom, pause, seek, end, two videos on a page, a video in a frame, a protected one (a page that throws), controls that come and go, the app that goes and comes, sound against picture (WebAudio: record the output of the DelayNode
in the page and compare with the F times: within 60 ms), CPU of the Mac half. The app part in the stand-in with a small test app of its own.
Web: `ink_can_turn(1)` at start; tells the Mac `turn 0|1` after `ok` and at each Rotate change while the link is on and no shell sheet is up (a new link knows 0). The Mac says `side 0|1` before the next frame lies that way: Web calls `ink_side`; on 1 its bar goes, a drag/glide/wheel/mark ends without old rows, keys and address line close, and nothing old is drawn before that frame; a lost link, offline page and exit call `ink_side(0)`.
While sideways Web draws `live X Y W H` and its fields as they come (a film box may be up to 1072 wide and 1448 high, not wider than high). Apart from film gestures a finger sends only `touch`, `tap X Y` in glass places (also top/bottom rows and top middle), `back` or `forward` (shell or `gest_nav()`), never drag, glide, swipe or pinch. Captions, the reload sign and `say` messages may stay upright for now (REPORT.md).
