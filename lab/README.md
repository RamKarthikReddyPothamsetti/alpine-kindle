# lab: how fast can this screen be?

The first program we ran on the Kindle (18 Dec 2026). It switches pictures in the display's fast mode and shows pictures that
the Mac sends. It proved the two facts everything else stands on: a page change in about 0.2 s, and pictures from the Mac in time.

- `lab.c`: the app. `build.sh` builds it. `send.py`: sends pictures from the Mac.
- `modes.py`, `bleed.py` (and `*_kindle.py`): compare the display's modes and what each leaves behind of the old picture.

Not used by the finished system. Newer measurements are in `apps/tests/fps/`.
