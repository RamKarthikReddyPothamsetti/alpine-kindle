# desk: Home of the first version (v1.0)

**Since 24 Dec 2026 InkOS (`../ink/`) is Home.** Desk comes up only when `/mnt/us/linux/inkos.on` is gone or InkOS cannot start. `panel.h` and `boot/` are still in use.

Desk is the Home screen: a house cut open, where each room is an app. The same folder holds the "shell" that is compiled into
every app: the Control Panel, the top-left sheet, the gestures and screenshots.

| File | What it does |
|---|---|
| `desk.c` | The Home program. It starts the apps and comes back when they end |
| `house.h`, `house_places.h` | The house: its pictures, short movements, clock, and where each room can be tapped |
| `shell.h` | Control Panel, top-left sheet, gestures, status icons, screenshots; also in every app through `apps/inkshell.h` |
| `panel.h` | Tells the display its real temperature; finishes dots that the fast mode left pale |
| `pen.h`, `pen_font.h` | The uneven pen and the handwriting |
| `ref/` | Reference pictures: Desk is compared with them dot for dot |
| `sim.h`, `sim_test.py`, `test_*.py`, `test_*.c` | The Mac stand-in and the checks |
| `drive.py`, `tap.py`, `kcheck.py`, `measure.py` | Tap, look and measure on a real Kindle |

Build: `./build.sh` (program and pictures; needs Chrome, `ffmpeg` and Node) or `./build.sh code` (program only). A change in `shell.h`, `panel.h` or `pen.h`
changes **every** app: rebuild and install them all.

**Never let Desk end with exit code 13.** The start script takes that for a crash.

## Start of the Kindle

`boot/own-init` is Inkwell's start script with one change: Desk is the Home screen. `boot/own-init.inkwell` is the original and
`boot/inkwell-once` is the way back for one session (Settings > This Kindle). The file `/mnt/us/linux/desk.off` switches back
to Inkwell for good. It replaces `/sbin/own-init` on the Kindle, so keep a copy of yours: a broken one can stop the start.

## Contracts

Newest first: `SPEC-house.md` (Home), `SPEC-shell2.md` (gestures and sheets), `SPEC-1A.md`, `SPEC-v3.md`, `SPEC-v2.md`. A newer
one beats an older one. The older ones explain why things are as they are.
