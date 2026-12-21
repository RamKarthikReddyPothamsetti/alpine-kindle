# Illusions: pictures and two toys (apps/illusions/illusions.c, started from More)
Data folder `/root/apps/illusions.d` (`INK_ILLUSIONS` overrides it for the stand-in). Pictures are regular
`*.pgm` P5 files, maxval 255, 1072 x 1448 (other sizes, bad headers and short files are left out).
Name = file name without `.pgm`, without a leading digits + `-`, `-` and `_` as spaces, first letter capitalised
(`1-carved-a.pgm` -> `Carved a`). Picture rows are sorted by file name; with no pictures the row
`No pictures yet` stands first. Then `Stripes` if all `stripes-1.pgm`..`stripes-6.pgm` are valid P5 900 x 700, and always `Ripples`.
The first page is `header("Illusions")` on squared paper, plain 37 px bold rows: top at app y 188, height 112,
x 56, hand rule between rows, ten rows fit. A calm tap on a row opens it; the Back arrow exits with 0;
a swipe right on this first page does nothing.
A picture is full screen with the bar hidden (`ink_bar_hide`), its grey bytes copied as they are (no dither),
then one whole-screen GC16 refresh with full=1. A calm tap right of 2W/3 is the next picture, left of W/3 the
one before (both wrap round), in the middle or the shell's Back gesture is the list again. A shell sheet over it
leaves the picture whole when it closes.
Both toys use the whole hidden screen. Back or a calm tap in the middle third leaves the toy for the list.
While a finger drags, each real change is one A2 refresh of exactly the bounding box of the changed dots,
at most one per `panel_ms(1)`; queued finger places are skipped so the newest place is drawn. One second after
the finger lifts (and no new touch) the whole screen gets one partial GC16 refresh, full=0, no black flash.
Stripes: the 900 x 700 result sits centred (x 86, y 374) on white. Interlaced dot at (x,y) is frame
`(x/5) % 6`'s dot at (x,y), black when its byte is below 128. With grating offset g (0..29), a dot is in the gap
when `(x - g) mod 30 < 5`; gap dots show the drawing, the other 25 dots of each 30 are black. g starts 0 and
follows the finger's horizontal move from its landing; it stays where the last drag left it.
Ripples: a round grating is black where `floor(sqrt(dx*dx + dy*dy)) mod 8 < 3`, white otherwise (3 black, 5 white).
The fixed grating is centred at (W/2, H/2); the moving one is centred at the finger (x,y), starting at
(W/2 + 120, H/2 + 80). A dot is black if either grating is black. Both toys keep 1 bit per dot in memory,
precompute their gratings, and expand rows through a 256-entry byte table.
