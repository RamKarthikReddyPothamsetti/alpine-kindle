# design/art: state (20 Dec 2026)

Done: the first art packs for Home's picture slot, 1072 x 756 (real rows 40..795). `python3 tools/check_packs.py` ends with
"OK: 10 stills, 4 clips, 0 problems" (I also ran it on a broken copy: it fails as it should). Nothing has been on the Kindle yet.

## Results
- out/sheet-stills.png, out/sheet-clips.png: the two sheets to choose from (numbers 1..10 and C1..C4).
- out/full/NN-name.png + .bit: ten stills. .bit = 134 bytes a row, 1 = black, most significant bit = left dot, 756 rows, no header.
- out/packs/{wave,owl,lighthouse,earthrise}/: pack.conf, rest.bit, rest.png, frames/000.bit .., preview.mp4 (plays once, holds 3 s). Last frame = rest.bit.

| Clip | Frames | Ends on | Most dots changed in a frame | Mean | Where |
|---|---|---|---|---|---|
| C1 wave | 28 | still 01 | 3.3 % | 1.0 % | whole slot (the one "develops from white" clip; every dot of the print turns black once) |
| C2 owl | 32 | still 02 | 1.5 % | 0.4 % | two small areas: the head (about x 416..672, y 42..200) and the moth |
| C3 lighthouse | 30 | its own scene | 8.8 % | 3.6 % | above row 384 only, left or right of the lamp |
| C4 earthrise | 28 | still 10 | 2.0 % | 1.4 % | x 416..672 |

Judgement of the stills: strongest 01 wave, 02 owl, 06 jellyfish, 04 Kajikazawa, 05 Mariner's boat. Weakest 08 three trees (fine etching, loses
its point at arm's length) and 09 ship (the ship is small). 05, 09, 10 and the lighthouse are mostly black: check old-picture traces on the device.
Rejected after a look at the render: whipple-moon (blotchy), saturn-far (good but 80 % empty black; settings kept in cands.py), saturn-shadow,
the-well, melencolia (both too busy). Rejected from the thumbnail only: drawbridge, wood-island, albatross, dore-m11/13/23/26.

## Tools (tools/, C programs are built with clang -O3; Python is standard library only)
- render.py + cands.py: crop, tone and dither per picture. `try NAME [methods]` -> work/try, `final NAME NN` -> out/full. The crop bug is fixed
  (`pre` runs first, the crop is measured on its result). New per picture: clean (polygons painted white), gain (evens out a dark paper edge), pick (method, dot size).
- finals.sh: all ten stills. All use Atkinson in 1 x 1 dots: compared for every still at true dot size with
  Floyd-Steinberg, Jarvis, blue noise and Atkinson 2 x 2 (work/methods-1.png, methods-2.png; columns in the order Atkinson, FS, Jarvis, blue noise, Atkinson 2 x 2).
- dith.c: new flags -speck / -wspeck / -sr (removes lone dots), -tone (writes the toned grey picture); .pbm output = .bit with a header.
- owl.c, make_owl.sh: the owl in front of the repainted moon (the scroll has the moon above the owl) -> work/owl-moon.png, .tone.
- clip.h, clip_wave.c, clip_owl.c, clip_earth.c: the clips from stills. scene_light.c: the lighthouse, marched distances + ordered dots + lines.
- mkpack.py NAME PROGRAM REST.bit|- [args]: builds a pack and its preview. one.sh PROGRAM OUT.png: only the resting frame of a scene.
  wave: `mkpack.py wave clip_wave out/full/01-great-wave.bit`; owl: `... owl clip_owl out/full/02-owl-moon.bit work/owl-moon.tone`;
  earthrise: `... earthrise clip_earth out/full/10-earthrise.bit`; lighthouse: `... lighthouse scene_light -` (absolute paths are safest).
- check_packs.py: the check. sheets.py: the two sheets (uses Chrome and ffmpeg). strip.sh: some frames of a pack side by side. bits.py: .bit and PNG helpers.
- work/home: a copy of design/retro's renderer; `PIC=/abs/x.png work/home/render3.sh home3-a-afternoon` shows a picture in Home without touching design/retro.

## Open
- On the Kindle: ghosting of white on black (earthrise trail, lighthouse beam), and the real speed at 4 pictures per second. Advice for the player:
  one full flash before the first frame and one after the last frame of earthrise and lighthouse.
- The player should refresh changed areas separately for the owl (head, moth): one common box would cover much of the slot.
- A clip is about 2.8 to 3.2 MB on disk (101,304 bytes a frame).
- design/art/brick is another worker's.
