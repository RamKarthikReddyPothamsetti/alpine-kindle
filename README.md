# Alpine Kindle

A 2015 Kindle Paperwhite 3 turned into a small Linux device with its own hand-drawn interface ("InkOS"), real web pages,
films at about 21 pictures a second, a terminal, notes, sketches and books. Built from 18 to 21 December 2026.

![Home: a house cut open, each room is an app](design/inkos/round2/out/home.png)

## How it works

```
Mac (companion/)                              Kindle (desk/, apps/)
Chrome without a window, ffmpeg, mpv   ssh    small C programs that draw to the screen and read the touch panel
renders pages and films, makes dots  <----->  show the dots, send back taps, scrolls and typing
```

- The Kindle is slow (one core, 512 MB), so the Mac does the heavy work. Home, Notes, Books, Sketch, Files and Terminal need no Mac.
- The base is [Inkwell 1.2.0](https://github.com/pragyaangaur/inkwell): Alpine Linux on Amazon's bootloader and kernel. Our
  apps are Inkwell's apps rebuilt with patches, plus new ones. Home is our own program, Desk.
- Speed comes from the display's fast black-and-white mode (A2). `desk/panel.h` tells the display its real temperature and
  finishes the changed dots a moment later, without a flash.

| Measured on the Kindle | Before | Now |
|---|---|---|
| Page change | about 0.66 s (GC16) | about 0.2 s (A2) |
| Scrolling a web page | not possible | 7 whole pictures a second |
| Film | not possible | about 21 refreshes a second |

## Folders

| Folder | What is in it |
|---|---|
| [`desk/`](desk/README.md) | Home (the house), Control Panel, gestures and the shared drawing code |
| [`apps/`](apps/README.md) | Every app on the Kindle, the shared app code, and the tests |
| [`companion/`](companion/README.md) | The Mac half: the `alpine` command, web, video, sync, sharing, AI |
| [`design/`](design/README.md) | The drawings, their code, and the earlier looks |
| [`term-small/`](term-small/README.md) | Two patches for the Terminal that `apps/build.sh` needs |
| [`lab/`](lab/README.md) | The first test app: how fast can this screen be? |
| [`web/`](web/README.md) | The first small version of the browser |
| [`tools/`](tools/README.md) | Copy an app to the Kindle, take a picture of its screen |
| `third_party/` | Inkwell's source with its fonts, stb and puff, unchanged, with their licences |

## What you need

- A jailbroken Kindle Paperwhite 3 with Inkwell 1.2.0. Other models are untested; sizes are fixed at 1072 x 1448.
- A Mac with Python 3, Node, Google Chrome, and `ffmpeg`, `mpv` and `yt-dlp` from Homebrew. The Python code uses only the standard library.
- [Zig 0.17.1](https://ziglang.org/download/) unpacked as `tools/zig-aarch64-macos-0.17.1/`. It builds the programs for the Kindle.
- An ssh host `kindle-usb` (cable) in `~/.ssh/config`. The programs also know `kindle` (Wi-Fi) and `kindle-ts` (Tailscale).

## Build, install, run

```sh
desk/build.sh                                       # Home and its pictures, into desk/out
cd apps && ./build.sh app notes                     # one app for the Kindle, into apps/out
bash ../tools/put.sh out/notes notes                # copy it over; the old one stays as notes.prev
cd .. && companion/alpine signin                    # once: sign in to your sites in a normal Chrome window
companion/alpine on                                 # the Mac half; keep it running
```

`desk/install.sh` puts Desk on the Kindle for the first time and has an `undo`. `desk/boot/` holds the start script that
makes Home start instead of Inkwell; read [its notes](desk/README.md#start-of-the-kindle) before you use it.

## Tests

Everything runs on the Mac against a pretend Kindle (screen, touch, clock); no device is touched.

```sh
apps/tests/run_all.sh                               # builds, then runs every suite side by side
companion/alpine selftest                           # the Mac half
```

State on 21 December 2026: not every suite passes. Several Books, gesture and top-bar checks still expect older behaviour.

## Not finished

- Rotate turns films (the Video app, and a film in full screen in Web), not yet other pages and Books.
- Home's Dining Table and news sheet is an empty template.
- Inkwell's own "waking up" screen still shows for a moment at the start.

## Credits and licences

Inkwell by Pragyaan Gaur (MIT), stb, puff (zlib licence), fonts under the OFL; their texts are in `third_party/`. The word list
comes from SymSpell. No licence has been chosen for this project's own code yet.
