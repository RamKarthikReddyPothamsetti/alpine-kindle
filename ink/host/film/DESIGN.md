# Films: the computer's half, and the way to the glass

One sentence: **a film is a rectangle, a stream of small black and white pictures, and a clock.** The computer makes the pictures and plays the sound; Ink keeps some seconds of pictures and shows each at its time; an app only says where the rectangle is. The Video app and a film in a web page use the same way.

## Who does what
| Part | Its one job | Does not know |
|---|---|---|
| `dots.c` | one grey picture in, the dots of one field out, packed against the last ones of that field | films, time, the line |
| `source.py` | what a film is (size, bars, tracks), how ffmpeg reads it from any place, what lies behind an address | dots, the Kindle |
| `player.py` | one open film: its place, its clock, how far to send ahead, what a slow line can carry | where the film came from |
| `sound.py` | mpv without a window: it plays, and says where it is | pictures |
| `words.py` | subtitles | |
| `shelf.py` | the list of films, and his place in each | |
| `film.py` | the program: talks to `line serve` (ink/line/door.py) on channel 6, one loop, no threads | |
| `mac.py`, `linux.py` | where notes lie and tools are; the only two files that know the system | |
| `ink/core/film.c` | on the Kindle: keeps the pictures, runs the clock, shows them in time, stops when something lies over them | films, files, sound |
| `ink/glass/glass_film.c` | how a dot of a film turns: strength, speed, four refreshes at once | time |
| `ink/apps/video` | the list, the buttons, the fingers | pictures |

## Four fields
A dot needs about 0.19 s to turn, but the display works on several refreshes at once if they change different dots. So each picture carries only a quarter of the dots: in a square of 2 x 2 dots the corners take turns. That gives 21 pictures a second (measured, v1.0; his pick). "Sharper" sends whole pictures, 16 a second; a dot that is still turning takes its next turn.
How strong a dot is pushed: the first step of the display's table that gives 84 % of what the ink wants at this warmth (his pick), so the rate falls in the cold. Ink reckons it from the sensor and tells the computer.

## Over the line (channel 6; numbers little-endian)
| To the Kindle | |
|---|---|
| 1 FILM | stream (1), fields (1), flags (1; 1: white ink was turned into black), 0, width, height (2 each, dots of the glass), length ms (4). Forget the pictures before |
| 2 PICTURE | stream (1), field (1), 0 (2), number (4), ms (4), then the dots packed: `n < 128`: n + 1 bytes that differ follow; `n > 127`: n - 127 bytes are as they were in the last picture of this field |
| 3 CLOCK | stream (1), runs (1), speed in % (2), ms (4), the last STOP it has heard (1): the sound is HERE now |
| 4 SHELL | nothing: the program is here and knows nothing yet. Say what you want |
| 32 and more | for the app: 32 a film of the list, 33 the list is whole, 34 what plays, 35 a subtitle, 36 a notice, 37 the film is over |

| From the Kindle | |
|---|---|
| 1 PLACE | width, height (2 each, as he holds it), turned, fields, pictures a second x 10 (2), room in KB (2), id (1). Width 0: no place any more |
| 2 GOT | stream (1), last number (4), shown, left out (4 each): every 16 KB and each second |
| 3 LOST | stream (1): a picture is missing, begin anew |
| 4 COVER | 1: something lies over the film, or he is in another app: stop. 0: go on |
| 5 STOP | a number (1), one more each time: he has stopped it. It stands on the Kindle already |
| 32 and more | from the app: words: `list`, `open ID`, `open ID still` (it stands at his place), `given NAME<tab>SIZE` (a film from Files on the Kindle), `close`, `play`, `pause`, `seek MS`, `speed 125`, `mute 1`, `look auto` or `look film`, `forget ID` |

## The clock
The sound is the clock. mpv says where it is; the Kindle's clock follows it. What was held up on the way names an earlier place, never a later one, so the clock goes back only when all words of 1.2 s say so. A film without sound, or after its sound has ended, runs on the computer's own clock. He stops it at once, while words from before are still on the way; Ink knows them by the number of the STOP and drops them, else the film would go on for a moment. Only he decides whether it plays: the app never takes that from the clock. Every jump, turn, or change of look is a new *stream*; what still comes of an older one is dropped.

## When the line is slow, jumps or breaks
- The player never has more than a quarter of a second on the way that the Kindle has not confirmed (32 to 192 KB). So a word about the clock never waits long behind pictures, and it knows two numbers at any moment: how fast the line is, and how many seconds the Kindle has in store.
- **One rule for the rate:** as many pictures as 80 % of the line's measured speed carries, at the size the last pictures had; never more than the display can. Fewer pictures, never a different look. A film whose pictures hardly change always gets all of them.
- Below 5 a second, or with an empty store, the sound waits until there is enough for 3 s, and he reads why.
- The line breaks: the Kindle shows what it has, then stands still. The film waits at its place on the computer. When the line is back Ink says PLACE again, and it goes on there. A sound that waits for its first pictures begins only when the Kindle says that they are on the glass.
- A picture that got lost is noticed by its number: LOST, and a new stream from the same place.

## From colours to dots: one rule for all films
Nothing here knows which film it is, no list of shades, sites or kinds of films. Every picture is looked at alone, and what was found in the last one only makes the decision steadier.
1. **Calm:** each square of 4 x 4 dots follows the film as fast as it moves together; grain does not move together, so it fades.
2. **Drawn or filmed?** The picture is cut into cells of 8 x 8 dots: plain, with a sharp step, or soft. A **ground** is a large place whose shade lies in one plane (it may slope evenly from side to side; in nine films
   drawn places were off by 0.0 to 1.0 shades, filmed ones by 1.1 to 20) and on which something sharp stands. Pieces of one plane are one ground. What stands on it belongs to it, as far as its shade is to be seen between the
   strokes; of two grounds the one that lies inside the other has it. What is left and really stops at a straight edge, on at least half of its sides, is a filmed part (a photograph on a slide). If grounds and what is on them do not explain three quarters of
   the picture, all of it is a film. A dark ground has to prove more: more sharp than soft, and not a scene full of shapes, because that would be a negative.
3. **Brightness, for each part alone.** On a ground every dot shows how far it is from its ground: the ground is white, whatever shade it had, and what is on it is dark (his rule: half black, half white = all white). So a
   dimmed slide or a blue board reads like paper; what counts as faint depends on how light the ground is. Where two grounds of different shades meet there is a thin line. A filmed part uses all the shades we have, with its middle lifted, because
   paper is darker than a screen. At a cut at once, else slowly, so that nothing pumps. A dark ground that appears in the middle of a scene is turned after a quarter of a second, with a short fade.
4. **Sections of a filmed part:** a dark room with a bright window has two. A section is what is about equally light, up to a strong edge (a guided filter). Sections move a little towards each other, and in each of them
   what differs is made stronger, the fainter the more, but never what is only grain. So there is something to see in the dark and in the light.
5. **Edges and dots:** what differs from its surroundings is made to differ more. A fixed pattern (blue noise) decides, and a dot turns only when it is clear.

How we know: `test/parts.py` (situations), `test/chance.py` (slides made by chance, which nobody has seen before; `chance.py 480 5000` makes others), `test/contents.py` (films), `test/memory.c`. The numbers in
`sections()` were chosen on ten scenes of two free films and five moving clips: 7.1 % of the film's detail is lost instead of 9.2 %, at the same number of turning dots.

## Later
A web page gives the same player a rectangle and an address, and this program does the rest. Its own grey pictures would come in where `Player.begin` starts ffmpeg. Films that lie only on the Kindle are not played: he is told to share them first.
