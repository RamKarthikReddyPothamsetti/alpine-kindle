# Report: c3-illusions
Files, all new: `illusions/` (programs, `out/` 6 pictures as PGM + PNG, `stripes-1..6.pgm`, `stripes.png`, `work/` views to look at), `STATE.md`, `REPORT.md`. Nothing that was here was changed.

## What each picture is, what I computed, what I saw
- **1-carved-a**: grey box, a stick man swings on one rope 1.3 cm behind the glass. Depth 5 cm, eye 40 cm: back wall = 40/45 of the screen, 59.6 and 80.4 dots inside the edges. Light and soft shadow edges come from a lamp patch seen through the opening; the 1 mm frame shades too.
  Seen: v1 contour rings in the shadow, hands beside the rope; v2 shadow had eyes and touched his foot; v3 teeth on soft edges; v4 rings again; v5 calm. Greys blend by slanted pencil strokes, no dots.
- **1-carved-b**: the same true box in ink and wash, a ladder leans on the back wall; its shadow is traced through the 3-D ladder and bends at the floor.
  Seen: v1 loud sunburst walls, shadow in dashes; v2 striped shadow; v3 shadow in wash only, good.
- **2-turning-a**: three wheels, the middle one turns against the other two. One repeat 0.51 to 0.88 degrees on the big wheel (middle of the ring; 1 degree = 82.5 dots).
  Seen: v1 a roulette table; v2 long zigzags, calm, but long joined edges should drift less; v3 bent, staggered scales in few rings.
- **2-turning-b**: one wheel of three bands that run against each other, white paper between. 0.49 to 0.91 degrees. Seen: v1 good, v2 rim steadier, v3 wider white gaps.
- **3-stairs-a**: tower, 18 steps (sides 2, 3, 6, 7), each 1.6 mm down. The long sides are K = 4 treads longer, so one round ends at (-4, -4, -4), which is the same dot in isometry. A level row of windows shows the lie.
  Seen: v1 ran off the page; v2 windows with corners, hatching cut off straight; v3 and v4 fixed.
- **3-stairs-b**: 14 loose stones in the air (2, 2, 5, 5), 2.1 mm each, the other way round. Seen: v1 the hole looked like a white stone; v2 pencil cloud behind; v3 cloud calmer.
- **stripes**: the six steps are HALF a walk. In a black shape step N and N + 3 of a whole walk look the same, so a whole walk would give only three different pictures. Limbs about 40 dots, because the slits come every 30.
  Seen: v1 head backwards, feet in the air, step 4 a post; v2 eye cut the head; v3 good. Behind a drawn grating (`work/stripes-grating.png`) every step can be read.

## Checks (last output lines)
- `node illusions/make.js` -> `stripes 621 ms`; after the last change `node illusions/make.js 1-carved-a 1-carved-b` -> `1-carved-b 2576 ms`
- `node illusions/check.js` -> `all ok` (sizes, 16 greys, shadow places against a hand formula, order of the steps in every ring, stairs close, steps 6 to 1). I wrote this check myself.

## Not checked, guessed
- Nothing was seen on the e-ink screen. I cannot feel the drift of picture 2: only its order and sizes are measured.
- Which edges drift best, and narrow black and white steps: from memory of Kitaoka's work, not looked up. The light direction is my choice. The grating is assumed to be one 5-dot slit every 30 dots.

## Not happy with
- True perspective makes the box walls thin (5 to 7 mm); the shadow does most of the work. With two eyes, or from the side, the box is weaker.
- 1-carved-b is the busiest picture. The inner ring of the smallest wheel (0.36 degrees) is below the wanted size.
- On the far sides of the stairs a step shows only as an overlap, without a riser: that is the geometry.
- `git status` shows some of my files as "added": I ran no git add and left the index alone. The apps were not built: this job does not use them.
