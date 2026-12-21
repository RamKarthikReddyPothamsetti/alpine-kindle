# Smooth video on an e-ink Kindle: how it works

Written 20 Dec 2026 for a reader with no context. This explains the idea and the measurements.
The exact message format between Mac and Kindle is in `apps/SPEC-video.md`.

## 1. Result

A jailbroken Kindle Paperwhite 3 (2015) plays films and YouTube videos at about 21 screen updates a second,
in black and white dots, with subtitles. The sound comes from the Mac. Before, the limit was about 7 a second.
The owner watched it on the device and said he "cannot tell apart frames".

## 2. The setup

- Kindle: i.MX6 SoloLite (one slow ARM core), 512 MB RAM, 1072 x 1448 dots, Alpine Linux userspace (Inkwell 1.2.0)
  on Amazon's 3.0 kernel. Amazon's own UI does not run. Our apps are C programs that draw into `/dev/fb0`
  (8-bit grey, 1088 bytes a row) and ask the display driver for refreshes with an ioctl.
- Mac: does all heavy work (download, decode, scale, dither). It sends finished dots to the Kindle through ssh.

## 3. The problem

An e-ink dot turns from black to white in many small pushes. The display runs in frames of 11.8 ms, one push a frame at most.
A fast black-and-white refresh (mode A2) of the whole screen takes about 145 ms at 32 degrees C, whatever the size of the area.
If each refresh waits for the one before, the limit is 1000 / 145 = 6.9 pictures a second. That looks like a slideshow.

## 4. The trick: four interleaved fields

The display controller can run several refreshes at once, also in the same area, **if they change different dots**.
So we never change a dot that is still moving:

1. Deal the dots into 4 fields. Each 2 x 2 square has one dot of each field:
   field 0 = (x 0, y 0), field 1 = (1, 1), field 2 = (1, 0), field 3 = (0, 1).
2. For each new film picture, write only the dots of ONE field into the frame buffer, then send a refresh for the whole picture box.
   The driver compares old and new, so only the dots that really changed are driven.
3. About 47 ms later do the same with the next field and a NEWER film picture. Order: 0, 1, 2, 3, 0, ...
4. When field 0 comes round again, its last refresh must be over. Wait for that refresh's marker before you touch its dots.

```
time      0 ms      47 ms     94 ms     141 ms    188 ms
field 0   [---- changing ----------------]        [----
field 1             [---- changing ----------------]
field 2                       [---- changing ---------
field 3                                 [---- changing
```

The screen gets about 21 updates a second, but each single dot changes only about 5 times a second.
The eye blends the four fields into motion. It is the same idea as interlaced TV, with four fields instead of two.

Limits: at any moment the screen shows four film moments mixed, so a fast, sharp edge can look smeared.
The driver needs about 16 ms to take in a full-size box, and drawing a field takes about 5 ms. About 23 a second was the most we measured.

## 5. Strength against speed

More pushes = better contrast, but each dot takes longer, so fewer updates a second. The refresh call has a temperature field:
the driver picks its drive table from it. Telling it a warmer or colder value than the real one selects a shorter or longer drive.
Measured with 4 fields at 31 to 32 degrees C (the ink wants 16 pushes there):

| Setting | Pushes | Updates a second | Owner's view |
|---|---|---|---|
| A2, told 26 | 9 | 23.2 | too pale |
| DU, told 40 (no. 2) | 12 | 22.0 | good |
| **DU, told 35 (in use)** | **14** | **about 21 (calculated)** | chosen: "between 2 and 3 (closer to 2)" |
| DU, told 32 (no. 3) | 16 | 17.3 | upper limit: beyond this he sees ghosting |
| DU, told 26 | 21 | 12.4 to 13.6 | too slow |

A2 and DU are the controller's two fast modes; both end in pure black or white.
The app reads the real temperature and takes the first setting that gives at least 84 % of the pushes the ink wants.
In the cold it gets slower: down to about 11 a second. Below about 18 degrees the picture also gets paler.
Cold behaviour of the video is calculated from the drive table, not seen on a really cold device.

## 6. What the Mac does to each picture (`companion/film.c`)

ffmpeg cuts black bars, scales the film and gives grey pictures at the app's rate. Then `film.c`:

- calms film grain: a dot follows at once where its neighbourhood moves, slowly where single dots only flicker;
- spreads the brightness over the full range and lightens dark scenes, gently, so that the picture does not pump;
- makes edges stronger;
- turns grey into black and white dots with a blue-noise pattern. A dot flips only when the change is clear (hysteresis).
  Still areas therefore stay still, and fewer dots have to move;
- packs one field, 1 bit a dot: about 27 KB for a box of 1072 x 804.

**Black boards.** White ink on black leaves ghosts and hides thin lines. If at least half of six sampled places are mostly one flat dark
shade, the film is marked as a board and such scenes are inverted to black ink on white, scene by scene.
The button "White paper" / "As filmed" overrides this for each film.

## 7. Keeping time

The sound is the clock. mpv plays it on the Mac, and the Mac tells the Kindle the sound's position.
The Kindle holds some seconds of fields ahead and shows each at its time. Late fields are left out, four at a time, so that the order 0, 1, 2, 3 holds.
If the line is too slow, the Mac lowers the rate.

## 8. Where things are

| File | Content |
|---|---|
| `apps/video/video.c` | Kindle app: list, player, field drawing, refresh calls, strength choice |
| `apps/SPEC-video.md` | contract between app and Mac half |
| `companion/video.py` | Mac half: film list, yt-dlp, ffmpeg, mpv, sending |
| `companion/film.c` | grey pictures to dithered fields |
| `companion/test_video.py` | tests of the Mac half |
| `apps/tests/fps/stagger.c` | the experiment that showed that overlapping refreshes work |
| `apps/tests/fps/vid.c` | comparison player used for the strength choice |
| `desk/panel.h` | the drive table, true temperature, finishing step for normal pages |

Use: `companion/alpine video FILE-OR-ADDRESS` adds a film. `companion/alpine videorun` must run on the Mac. On the Kindle: More, Video.

## 9. To use the trick elsewhere

- Never change a dot whose refresh is still running. The controller then sees a collision and makes the update wait.
- Wait for the marker of the refresh that last used these dots, not for a fixed time.
- Use only pure black and white. Grey modes take about 0.5 s.
- Scrolling (a test was being built when this was written): text is sharper than film, so four mixed positions may look smeared.
  Ideas: four fields as here, or "any dot that is free jumps to the newest position at once". Not tested yet.

## 10. Is it new?

The parts are not: interlacing, dithering and overlapping e-ink refreshes all exist. People have played video on e-ink before.
We have not searched for whether anyone used this exact four-field method on a Kindle, so do not claim a first.

## 11. A film inside its own web page, and sideways (21 Dec 2026)
The same trick works for a film that plays in a page of the Mac's hidden Chrome (`companion/live.py`, `live.js`, `apps/live.h`): the page keeps its own player and its sound, a script inside the page copies
the film's picture into a small canvas, `film.c` makes the dots, and the Kindle draws only the film's box. The rest of the page goes its normal way.
- **Captions** are written into that canvas, so they cost nothing. In full screen, with room under the film, they are a line of the page instead.
- **Sideways:** the Kindle's screen cannot turn. So the Mac shows Chrome a wide window (1448 x 1072), turns the finished dots by 90 degrees and turns each touch back. The Kindle draws as always and only knows that its gestures lie
  on their side now. Turning works on eight rows of bytes at once, with whole numbers as long as the picture, so plain Python is fast enough. The film's canvas is drawn turned from the start.
- **Measured:** 816 x 1448 dots sideways at about 19.5 refreshes a second over the cable, against about 21 for 1072 x 604 upright.
- **While the page scrolls** the film stops, but its last picture stays on the glass, because the film stands still in the page too. Without that the box turned white after each swipe.

## 12. Not verified

Playing over Wi-Fi (all tries used the cable), Bluetooth sound delay, losing the network during a film on the Kindle itself,
and the long-term effect on the panel.
