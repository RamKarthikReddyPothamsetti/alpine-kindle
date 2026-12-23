# What films it meets, and which test shows it

The tests make every film themselves (`test/films.py`: ffmpeg's own patterns, drawings, noise; nothing is downloaded). `test/contents.py` looks at the pictures of all of them, `test/playing.py` plays them in real time against a pretend Kindle, `test/test_film.py` has the parts that need no clock, addresses and the program; `../../apps/video/test/test_video.py` has the real Ink, the real line and his fingers. Each ends with the worst number of each kind.

| | Situations | What must hold |
|---|---|---|
| Speed of the film | 5, 12, 24, 25, 30, 50, 60 pictures a second; uneven | a picture for each moment, none more than 1/21 s off |
| Shape | 4:3, 16:9, 21:9, upright, square; dots that are not square; marked as turned | never stretched (2 % at most), in the middle, inside its place |
| Size | 64 x 48 to 3840 x 2160 | in time |
| Black bars | above and below, at the sides, burnt in; none, but a dark film; a drawing on black | only real bars are cut |
| Contents | colour, black and white, drawn on white, drawn on black, slides that change once a minute, fast cuts, slow fades, grain, very dark, very bright, one single shade | light and dark parts stay apart, a still thing stands still, a drawing has white paper |
| Parts of a picture | half black and half white; a photograph on a slide, a slide in a slide, boxes that cut a page in two, writing up to the edge of its box or in the colour of the page, a table of near shades, faint writing on a dimmed slide, a ground that slopes, a dark room with a bright window, a man against the light, lights at night, a photograph that flies in | each part has its own contrast; grounds are white with dark writing, photographs are never negatives; nothing flashes |
| Any slide | made by chance: any shades, boxes, photographs | 1 of about 5,600 checks failed (one slope beside a box of the same shade stays as filmed) |
| Known limits | a night scene drawn in nothing but plain boxes on black looks like a diagram on black and becomes dark lines on white; sharp light things on pure black (stars, far city lights) count as drawn and become dark on white; a round spotlight on a dimmed slide gets a dark, square corner | |
| Length | 1 s, 5 s, 3 hours (only its places); length not known | begins, ends, says so |
| Sound | none, one, several tracks, shorter than the picture, begins late | the clock is right within 60 ms |
| Subtitles | text in the film, a file beside it, two languages, damaged; pictures (DVD, Blu-ray: only the command is tested, no such film was at hand) | text in time; pictures of words are drawn into the film |
| Damage | ends early, damaged in the middle, no film at all, empty, sound only, gone | it plays what is there, or says a whole sentence |
| Line | 2 MB/s, 0.4, 0.15 MB/s; jumping between fast and dead; breaks for 1 s and for 10 s; pictures lost | the sound never runs away from the picture; it always goes on |
| Kindle | asleep and awake, a sheet over the film, another app and back, turned, dark, Ink started anew, warm and cold | stops, keeps the place, goes on |
| Fingers | a tap, a double tap, a slide, while 21 pictures a second arrive | an answer at once: measured |
| Program | started before the line, after it, twice, ended and started again | it finds its place |
| Addresses | a file on a small web server on this machine, through the real yt-dlp; it breaks off; nothing there; not a film | it plays, or says a whole sentence. No real site is asked by the tests |
