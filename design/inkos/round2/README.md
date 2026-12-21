# Round 2: ideas for Home (main session, 20 Dec 2026, 23:23)
`node src/exercise.js; node src/contents.js; node src/board.js` -> out/. Kit: ../house/src. Rough sketches, for choosing only. Not on the Kindle.
- **A, exercise book** (exercise.png): squared maths page. The time is coloured in square by square (3 x 7 squares a digit, so all ten digits exist, and a minute changes only some small boxes). 4 x 3 apps, five squares each; the twelfth place is the battery of the day as a graph (57 % is an example).
- **B, house** (../house/out/house-9-rooms.png): from the drawing session. Nine rooms; twelve would fit.
- **C, contents page** (contents.png): big words, dotted lines, a small drawing at the end; the figures play with the words. Takes any number of apps.
Faults known: the arms of the hanging figures cannot be seen; in B the faults listed in ../HANDOVER.md.

## Round 3 (23:36): the house, after his answers
- **calm.png** (src/calm.js): the current one. The prior house, his eight entries, one thing and at most one person in a room, no grid, "more" as a signpost in the garden. calm-10-25.png = the same at another time, calm-grid.png = with the grid in the sky.
- **things.js**: the clock. Hours of bricks, tens of planks, the last digit of pencils; all ten digits in each (digits-white.png).
- Dropped by him: house.js (attic, more things: "too crowded"), things-dark.js and digits.png (all black: "a bit too dark? and crowded?"), A and C of round 2 (he likes the house most).
- Rule from it: few, big parts; white space; black only as shadow or as a small accent.
- dt is left out: later a KITCHEN where chefs cook and serve him the output at the table, not agents round a table.

## Round 4 (23:38): "A grid would be better honestly"
- **big.png** (src/big.js): squared paper on the whole page, the house from edge to edge, eight rooms, things 1.14 times as big (zoom() in src/pen.js), "more" = a door with somebody looking out. 106 free rows at the bottom: there the figures can run.
- calm-grid.png: the house of round 3 with the grid. out/grid-two.png = both.

## Round 5 (23:45): his pick is the smaller house with the grid; movements
- **src/life.js**: the house out of movable parts, draw(state); out/home.png (awake), out/asleep.png, out/day-night.png. These replace calm.js and big.js.
- **src/clip.js**: the day of the house, 136 pictures, 22.7 s at 6 a second -> out/day.mp4 and ../work/day.ink; kindle/play.c plays it (0xFFFF = whole picture with a flash). Tested dot for dot on the Mac; on the Kindle twice, 0 ms late.
- On the Kindle: /tmp/ink (gone after a restart). ./play2 day.ink 2. Exit 6 = Desk closed itself meanwhile: open Desk again (tap 655,1115 on Inkwell's home).
- Not built into Desk. To build: digits as sprites (ten digits, three materials, by pieces), the boxes of each movement, a tap that stops it, the night picture for sleep.

**Round 6 (23:49)**: src/moves.js holds every movement (MOVE) and the 10-second plan (HOME: which starts at which picture; clip.js stops if it is longer than 60 pictures). life.js: RH = height of a floor, MID = size on the middle floor, reach() = arm to a point. Clip: 211 pictures, 35.2 s. Trial pictures: ../work/s-*.png; life.js before the spacing: ../work/life.before-spacing.js.

## Round 7 (21 Dec, 00:01): the insides of the apps
- **src/insides.js** draws 20 screens (`node insides.js` or with names: `node insides.js web note`) -> out/app-*.png; overviews out/apps-read-write.png, out/apps-rest.png (src/sheet.sh). **src/type.c** -> ../work/type: normal letters (Inter, Cormorant, JetBrains Mono from Inkwell's fonts).
- His words: the vibe is right; browser bar on TOP and slim (64 dots, as high as today's); Settings emptier; "the keyboard is also a bit too wacky" -> nothing on the keyboard is drawn by hand.
- Rules they follow: one figure per screen, on the title line; his own words and everything to read in normal letters; names, buttons, icons, lines by hand; squares keep 7 dots away from text; plain white where he reads or writes a lot.
- Showing on the Kindle: src/stills.py + kindle/show.sh.
- Beyond what the apps do today, so to be built or dropped: Settings split into three pages (Settings, Battery, This Kindle); reading line in Books; the sheet "Go on with" (only a proposal: news and dt are out for now); chosen pen in a ring.
- **Menus (00:03, his rule)**: insides.js `bubble()` + `menuBeside()`: below the thing, above it without room, never over it, the thing itself gets a ring; a marked passage in a book has its four tools right above it (today: on the other half of the page, apps/books/highlightui.h passage_menu); book menu and letters at the top (today: half of it at the bottom, books.c draw_menu). Bottom only: keyboard, and the typing line of AI. Overview: out/apps-menus.png.
  To go through when building: every other `H - 130` row of buttons (Highlight page, Files, Video, AI, campus page).
