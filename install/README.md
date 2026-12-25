# Installing InkOS (prototype)

InkOS is a hand-drawn system for the Kindle Paperwhite 3. It sits on top of [Inkwell 1.2.0](https://github.com/pragyaangaur/inkwell/releases/tag/v1.2.0),
which brings Alpine Linux to the Kindle; InkOS replaces its home screen and its apps.

**This is a prototype to change and build on, not a product.** It was made and used on one single Kindle: a Paperwhite 3 (7th generation, 2015)
with firmware 5.16.2.1.1. The installer itself has only been tested in made-up folders so far, also with that Kindle's own tools, but not yet as a real installation.
You do this at your own risk.

## What you need

- A jailbroken Kindle **Paperwhite 3**. A Paperwhite 4 or any other model does not work.
- **Inkwell 1.2.0**, installed and started once. Other versions of Inkwell are refused.
- About 60 MB free in Inkwell's image and 30 MB on the drive.

## Install

1. In Inkwell open Settings and tap **Open the stock Kindle UI once**. Then connect the Kindle to your computer: it shows up as a drive.
2. Copy the two folders `linux` and `documents` out of the zip to the top of that drive. Let your computer merge them with those that are there.
3. Eject the Kindle, unplug it, and tap **InkOS: install** in the library.

It checks every file, restarts, says "installing InkOS" for up to a minute and opens the house. If something is wrong it changes nothing and
starts Inkwell; `linux/inkos/failed.txt` on the drive says why.

**Without a computer** you have books, notes, sketches, files, a terminal, a clock, Wi-Fi and the games. Web, films and Claude need the
[computer's half](../companion/README.md), which has no installer yet.

## Take it off again

Tap **InkOS: remove** in the library of Amazon's system. Inkwell comes back as it was. Your notes and sketches on the drive stay.

## If it does not start

- Hold the power button for about 40 seconds. After a start that failed, the next one opens Amazon's own system.
- An empty file `linux/inkos.off` on the drive brings up Inkwell's own home screen, and InkOS stays installed.
- `linux/boot.log` on the drive says what happened.

Do not use the software update of newer Inkwell versions: it would replace the image that InkOS lives in.

## For those who build on it

| File | What it does |
|---|---|
| `make.sh` | Builds InkOS out of the last commit and packs the zip |
| `InkOS - install.sh`, `InkOS - remove.sh` | Run in Amazon's system: check, leave a word for the next start, restart |
| `apply.sh` | Runs at the next start, before anything else: puts the files into the image or takes them out |
| `boot.sh`, `own-init` | Inkwell's two start files with the few changes InkOS needs, each marked |
| `test.sh` | Installs, updates, breaks and removes it in made-up folders, and says what went wrong |

What we learned about the display, the part that may help you most: [`docs/DISPLAY.md`](../docs/DISPLAY.md).
