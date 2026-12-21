# InkOS as a doodle (first try, 20 Dec 2026; his idea, after DreW's art)

The OS is one squared notebook page. Blot, a stick man with a drop of ink for a head, lives in it with a few others. What the system does, he does.
All of it is drawn by our own code (src/pen.js: pen, hatching, handwriting, stick people), no outside pictures or fonts. Build: `node src/home.js; node src/pages.js; node src/clip.js`.
out/: home.png, home.mp4 (10 s, 8 pictures a second), dt.png, asleep.png, moments.png, board.png (all four).

Rules: one pen; pure black and white; much empty paper; the people move only on Home and while something happens, never in a page he reads; books and web pages keep their own letters.
Measured in the clip: at most 0.95 % of the dots change from one picture to the next. Not tried on the Kindle.
Open: only the digits 9, 4 and 1 exist; dt's names and lines are made up (dt is not final); he has not picked this yet.

More ideas, not drawn:
- The clock is rebuilt every minute: they carry the old digit away and bring the new one. Every digit in its own material.
- A full flash becomes a page turn: Blot pulls the corner, the next page is clean.
- A notification is a paper plane; a tap unfolds it. Ignored ones pile up at the bottom as paper balls.
- Opening an app: Blot jumps into its icon, the icon's outline grows into the window.
- Long press on an icon: they carry it, so it can be put elsewhere.
- The page follows the day: morning coffee, lamp in the evening, rain with umbrellas, cold with scarves.
- He draws a thing in Sketch, and it stays on Home; they use it (a ramp, a ball, a door).
- The sleeping screen is another small scene each time: boat, tent, moon, train window.
- Control Panel: brightness is a lamp he pulls up and down, Wi-Fi the kite, sleep the boat.
