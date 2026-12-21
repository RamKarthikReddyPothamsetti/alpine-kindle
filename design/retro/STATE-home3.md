# Home v3, Glance, Screenshot button: state (20 Dec 2026)

## Files
- controls.js: the Screenshot push button replaces the greyed Dark mode box. Button: dots x 274..505, y 131..174 (CTL.shot).
  5 panel states compared before and after: 0 dots differ outside it. desk/out/panel.bit must be rebuilt to get it (desk/build.sh, not run here).
- glance.js: the Glance sheet, drawing and command line in one file. `node glance.js [data.json] [--out PREFIX] [--over SCREEN]`
  writes PREFIX.bit, PREFIX.png, PREFIX-over-app.png (default out/glance). Data format: top of the file. About 1.5 s a run.
  Wrong JSON or no picture: exit 1 and the old files stay. Files are replaced whole.
- glance-sample.json: sample data, all invented.
- icons3.js: the icons, 60 x 52 dots: Notes, dt, News, Books, Web, Terminal, Settings, Sketch, More (closed and open), Files, AI,
  Wi-Fi, Inkwell. home.js keeps the old small set for the old pages.
- home3.js: scene3 (desk scene, 536 x 378 dots, four times of day), home3 (slot + 3 x 3 grid), more3 (the More window). GRID3 holds the positions.
- render3.sh: `./render3.sh home3-a-morning more3 icons3 ...`; `PIC=picture.png ./render3.sh home3-a-afternoon` pastes a 1-bit
  1072 x 756 picture into the slot and writes out/home3-pic-PICTURE.png. Another size is refused (scaling would make grey).
- check.js: only black and white, uniform 2 x 2 blocks, sizes, not blank, .bit files, and "what differs outside a rectangle".
- index.html: routes home3-a-TIME, more3, icons3, glance. "-live" at the end leaves the bar's right part empty, as for the old pages.

## Measures
- Slot: real rows 40..795. Double rule: rows 796..799 and 804..805. Grid: rows 796..1447, 3 x 3 equal cells.
  Icon centres at dots x 89, 268, 447; icon tops at y 421, 529, 636; the name's baseline is 67 below the icon's top.
- Glance: real row 40 on. Sample: 790 rows. 16 agents at most (then "and N more"): 1222 rows.
- More: a folder window in the place of the picture; the grid stays and works. The slot part of out/more3.png (rows 40..795) is a slot
  picture like any other. Close: close box, title bar, or a second tap on More (its folder is open and its name black).

## Outputs in out/ (all looked at, all pass check.js)
home3-a-{morning,afternoon,evening,night}.png, more3.png, icons3.png, home3-pic-great-wave.png (paste test, slot equals the source dot
for dot), glance.{bit,png}, glance-over-app.png, glance-case-{no-news,no-table,long,stale}.png, controls*.png.
home3-b-*.png are old (variant b is gone, old slot height): safe to delete, not deleted.
The old pages (home, news, table, note, asleep, "-live") and the letters atlas are unchanged, compared with the version before.

## Decisions I made (open to change)
- The date is always in the "as of" line: the Kindle keeps the last sheet when the Mac is away, so "6:42 PM" alone could be yesterday's.
  The black "5 h old" label is set when the sheet is drawn; it cannot grow on the Kindle. Only the Kindle's clock could do that.
- Headline ages ("2 h") count from the "as of" time, for the same reason.
- A waiting agent has a black question mark: it is the one line that needs him.
- More as a window over the picture, not a full page: a full page would be mostly empty.

## Not happy with
- The scene is still the approved desk, lifted 12 dots and cleaned up, not a new picture.
- News: the word is in the icon and under it.
- With 4 items, More has an empty right half in its second row.

## Not checked
- Nothing was shown on the Kindle: bleeding of the black table top and of the night window is unknown.
- AI and Files do not exist yet. SPEC.md hides unfinished features, so Desk should leave them out of More until they do.
- No pressed pictures were drawn (Desk can invert the dots).
