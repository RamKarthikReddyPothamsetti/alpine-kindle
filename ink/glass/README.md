# glass: the display

The only part of the system that knows the e-ink display of the Kindle Paperwhite 3 (1072 x 1448, 16 greys). The others
give it a page and say what is on it: text, a picture, something that moves. It decides how to bring that onto the glass:
fast first, clean when it rests, with a black flash only now and then.

## How such a display works

- Every dot is a small capsule with black and white grains. A voltage **pushes** them one way or the other, once for each
  frame of the display (11.8 ms). Black to white takes 21 pushes at room temperature. Greys lie between: 11, 17.
- A **mode** is a table: for each old and new shade, which pushes in which frame. Cold ink moves slowly, so there is one
  table for each of 14 temperatures.
- You write bytes into the frame buffer and ask the driver for a **refresh** of a box, with a mode. The driver reads the
  bytes some time later. It compares them with the shades *it believes* are there, and pushes what differs.
- The fast mode, A2, gives 9 pushes where 21 are needed. The dot looks white, but it is not all there, and the driver
  believes it is. The next refresh starts from the wrong place: that is a **ghost**.

| Mode | Shades | Time at 24 degrees, at 0 | Used for |
|---|---|---|---|
| A2 | black, white; not all pushes | 0.12 s, 0.41 s | every new light page of text, and what moves on one |
| our own waveform | the same, and it knows the two soft greys | 0.20 s, only when it is warm | what moves on a dark page |
| DU | from any shade to black or white | 0.26 s, 0.86 s | finishing; pictures that begin to move |
| DU4 | black, white and two soft greys | 0.28 s, 0.99 s | text on a dark page; the soft edges of letters |
| GL16 | 16 greys; white stays quiet | 0.45 s, 1.54 s | pictures that rest |
| GC16, full | 16 greys, through black and white | 0.45 s, 1.54 s | the flash |

## The one idea

A shade is a number of pushes away from black, and in the maker's tables every mode pushes exactly the difference of two
such numbers. So a dot may take any way through the modes, as long as each step starts from what is **really** there. The
code therefore keeps a *state* for each dot: where the ink is, and what the driver believes. A table says for each state
and each shade wanted which refresh comes next. A dot that A2 left half way is given just the pushes that it lacks, and no
ghost remains.

## The rules

1. Dots that are right already are not sent.
2. Before dots are written for another mode, the driver must have read the last ones.
3. What waits in the driver may be joined with the next refresh, so only one of the same mode may follow it.
4. Any other refresh waits until everything in its box stands still.
5. The display holds 16 refreshes at once. When it is full, a page waits here, and only the newest is sent.
6. After 12 changes of a place (6 on a dark page), or when light and dark change places, a flash is due. It comes as the next
   new page, in one refresh, and never by itself: nobody wants the page that he reads to blink. Only a flash that somebody
   asked for, and the one after a film, come alone, when nothing is unfinished and nothing has moved for a second.
   A flash cannot turn dots that still lack pushes. If he opens the page quickly, much of the last one is like that, and what he has
   pressed always is. These dots go first, in the fast mode, and the flash follows at once. Otherwise they would stand black on the new page.
7. A light page of text comes in the fast mode, moving or not, so it is there at once. What the fast mode drew is finished
   later, cell by cell (64 x 32 dots): each when it has been still for 0.6 s and no finger is on it, whatever goes on beside
   it. First all black and white, then the soft edges.
8. Nothing overtakes. When a part of a page cannot be sent yet, whatever comes for the same place goes with it, and the
   newest is sent. Otherwise a little film that plays on a new page would keep the page itself waiting, and pieces of the last
   page would stay.
9. One page is one refresh, also when there are different things on it (`glass_show_parts`). In pieces, each would wait for the one
   beside it.
10. What only touches another refresh does not wait for it, unless that one waits itself: the driver would join the two, whatever
    their kinds.
11. A film never stands still. So nothing that waits may cover it, and the cells at its edge are finished when it pauses or has
    ended. If something beside it waits in the driver, the film waits for that: the driver would join the two.
12. Dots that are finished half (a cool room needs two steps) cannot be moved by the fast mode. If something new comes there, the
    second step goes at once.

## What the driver does (measured on the Kindle, 24 December 2026)

- It reads the dots 14 ms after the call, 19 ms for the whole screen. Then the ink moves.
- When a dot of a refresh still moves, the driver sends that refresh once more after the other one has ended. It then takes the
  mode from `hist_bw` / `hist_gray` of the call, **not** from `wave`. So all three have to be the same (`glass_fb.c`). With the maker's
  values (DU, GC16) each A2 over another one became a DU: 260 ms instead of 118, 21 pushes instead of 9, a wrong table of
  states, and Ink stood still for up to 0.3 s while it asked for the end.
- Boxes may lie over each other. Only dots that move twice count.

## The files

Read them in this order; `glass_inside.h` explains the states first.

| File | |
|---|---|
| `glass.h` | what the others call |
| `glass_inside.h` | what the parts share |
| `glass_rules.c` | from a state to the shade wanted: which refresh |
| `glass_send.c` | what the driver holds, and when something may be sent (rules 2 to 5) |
| `glass_film.c` | a rectangle that never rests: a film |
| `glass_jobs.c` | what is not finished yet, what is worn out |
| `glass.c` | ties them together; pages that move |
| `glass_dots.c` | the loops over single bytes, in plain C and in NEON |
| `glass_fb.c` | the real display |

A program is built with the six parts `glass.c glass_rules.c glass_send.c glass_dots.c glass_jobs.c glass_film.c`, and `glass_fb.c`
for the Kindle or `glass_sim.c` for a test. It calls `glass_show()` for a new page and `glass_turn()` at the time that
`glass_next()` names.

## Tests

`./test.sh` runs everything on an ordinary computer. `glass_sim.c` is a pretend display that reads late, joins, waits, and
counts every push. The tests send thousands of random pages through it and ask: is every dot what it should be, with all
its pushes? `glass_film_test.c` does the same with films. `pages` opens new pages while little films go on, and asks how soon a page is whole. Then 39 rules are broken on purpose, and each time the tests must fail. They need the display's waveform
table, which belongs to its maker; `test.sh` says where to put it. `glass_dots_test.c` checks NEON against plain C.

If you only tidy up, build `glass_trace.c` with the old and the new code: it prints a checksum of everything that is sent
to the display. `glass_bench.c` measures the time on the Kindle, `glass_film_bench.c` how fast films are there.
