# Fast and clean on an old e-ink display

What we measured and learned on a Kindle Paperwhite 3 (2015, 1072 x 1448, i.MX6 SoloLite, driver `mxc_epdc_fb`) while building InkOS.
Other Kindles have other panels and other tables: take the ideas, and measure the numbers again.

The code is [`ink/glass/`](../ink/glass/); its [README](../ink/glass/README.md) has all rules and the files.

## The slow part is the display, not the processor

A page change in Inkwell took about 655 ms in the clean mode (GC16). The program itself needed 25 to 175 ms of that. So we made the display quicker first.

| Mode (driver's number) | Shades | Time at 26 °C | What for |
|---|---|---|---|
| A2 (4) | black, white | 118 ms | pages of text, everything that moves |
| DU (1) | to black or white | 260 ms | finishing |
| DU4 (7) | 4: 00, 55, AA, FF | 283 ms | dark pages, soft edges of letters |
| GL16 (5) | 16 greys | 447 ms | pictures that rest |
| GC16 (2), full | 16 greys, with a flash | 447 ms | cleaning |

These are the times of the ink for a small box. A whole screen in A2 takes about 145 ms, so 6.9 pictures a second is the end, one after the other.

## 1. A2 leaves ghosts because it stops half way

The table of the display can be read: `/proc/eink/waveform/data` ([`waveform.py`](../apps/tests/fps/waveform.py) reads it). It shows the reason:

- From black to white this panel needs **21 pushes** of 11.76 ms at 24 to 27 °C. **A2 gives 9.**
- The dot looks white, and the driver *believes* that it is white. The next refresh starts from the wrong place. That is the ghost.

**So: finish the dots later.** Show the page in A2 at once. When a place has been still for 0.6 s, give the dots that changed the pushes they lack. Nothing flashes, and nobody sees it happen.

The trick is to tell the driver where the ink really is. A2 from black or white to certain greys gives no push at all and only changes what the driver believes.
From those greys DU pushes one way only, with exactly the missing number. `ink/glass/` keeps a small state for each dot: where the ink is, and what the driver believes.

With that, a full flash is needed only after about 12 changes of a place, and it comes together with the next new page.

## 2. Tell the display its true temperature

Cold ink is slow, so there is a table for each temperature. Left alone, this driver uses the one for 18 to 21 °C, whatever its sensor says.

- The sensor is `max77696-adc.0/display_temp_c`. Every update can carry its own temperature.
- At 26 °C the true value makes A2 125 ms instead of 184, and DU 262 instead of 372.
- We tell it the sensor's value less 2, between 0 and 26. We have not tried it in real cold.

## 3. Pure black and white while it moves

A2 only knows black and white. A letter with grey edges leaves its edges behind when the page moves. So everything that scrolls is made of black and white dots, and
only what rests gets soft edges, with DU4. From two of its four greys A2 moves nothing at all: turn them black or white first.

## 4. Several refreshes at once

The display controller moves up to 16 boxes at the same time, and they do not slow each other down. It only waits when two of them share dots that still move.

- **Films:** of each 2 x 2 dots, every picture draws only one. So four pictures are under way at once and never share a dot. Each dot moves about five times a second,
  and the eye sees about **21 pictures a second**, where whole pictures end at 7. We use DU for this, and tell it a warmer display than it is: it then leaves out about
  a sixth of the pushes, evenly out and back. When the film ends, its place is flashed once.
- What waits in the driver is joined with the next refresh. Only one of the same mode may follow it, or both turn into something else.
- When a refresh meets dots that still move, the driver sends it again later, and then takes the mode from `hist_bw_waveform_mode` / `hist_gray_waveform_mode`,
  **not** from `waveform_mode`. Set all three to the same. Before we did, A2 over A2 silently became DU: 260 ms instead of 118.
- Never send a page that is on the glass already. In GC16 and GL16 it blinks.

## 5. Small things that cost us days

- Never read the frame buffer dot by dot: 175 ms for a screen. In whole rows it takes 10 ms.
- The driver reads your dots about 14 ms after the call. Do not write the next picture before that (`MXCFB_WAIT_FOR_UPDATE_SUBMISSION`).
- Let a computer decode the film and send ready made dots. The Kindle then only has to draw.

## Do not do this

- **Do not use your own waveforms in the free place of the table (mode 8, REAGL).** It worked for days. But the driver runs code of its own for that mode; it read past its memory and
  crashed, and the screen stood still until a restart. `tools/wave/` is here for reading; writing is at your own risk, and a wrong table can damage a panel.
- Never unload the display driver. It does not come back without a restart.
- Never write to `/proc/eink/panel/data`: that is the display's own chip.

## Thanks

[FBInk](https://github.com/NiLuJe/FBInk), [Glider](https://github.com/Modos-Labs/Glider) and [inkwave](https://github.com/fread-ink/inkwave) explain much of this for other displays.
