# Alpine Kindle

A 2015 Kindle Paperwhite 3, turned into a small Linux computer with a hand-drawn system of its own: **InkOS**. It has real web pages,
films at about 21 refreshes a second, books, notes, a terminal, Claude, and games. Built in eight days, from 18 to 25 December 2026.

![Home, Claude and Chess](design/inkos/today.png)

## How it works

```
Mac                                              Kindle
companion/  Chrome without a window, films  ssh  ink/   one system program ("Ink"), the apps only draw
ink/host/   Claude, films, web             <-->  apps/  Web while the Mac is there (it shows the Mac's pictures)
ink/line/   the line between the two             desk/  the first version, kept as the way back
```

- One program, **Ink**, owns the screen, the fingers, the keyboard and the clipboard. An app is a small C program that draws a page when Ink asks for it.
- The Kindle is slow (one core, 512 MB), so the Mac does the heavy work: it runs Chrome and sends finished black and white dots.
  Everything but films, Claude and the large browser works without the Mac; a smaller browser runs on the Kindle alone.
- Speed comes from the display's fast black and white mode. It leaves pale letters and traces, and `ink/glass/` cleans up after it.
- Underneath is [Inkwell 1.2.0](https://github.com/pragyaangaur/inkwell): Alpine Linux on Amazon's bootloader and kernel.

| Measured on the Kindle | Before | Now |
|---|---|---|
| Page change | about 0.66 s | about 0.2 s |
| Scrolling a web page | not possible | 7 whole pictures a second |
| Film | not possible | about 21 refreshes a second |

## Folders

| Folder | What is in it |
|---|---|
| `ink/` | InkOS. Start with [`ink/CONTRACT.md`](ink/CONTRACT.md): what each part does and how they fit together |
| `ink/core/`, `ink/glass/`, `ink/touch/`, `ink/keys/` | The system program: apps, display, fingers, the one keyboard |
| `ink/app/`, `ink/kit/`, `ink/text/` | What an app is made with |
| `ink/apps/` | The apps, each with its tests |
| `ink/line/`, `ink/host/` | The line to the computer, and the computer's half: Claude, films, web |
| `ink/native/` | The browser that runs on the Kindle alone |
| [`companion/`](companion/README.md) | The Mac half of the large browser, sync and sharing; the `alpine` and `kindle` commands |
| [`apps/`](apps/README.md), [`desk/`](desk/README.md) | The first version (v1.0). Web is still in use, the rest is the way back |
| [`design/`](design/README.md) | The drawings, the code that makes them, and the earlier looks |
| [`tools/`](tools/README.md) | Copy an app to the Kindle, take a picture of its screen, go back to v1.0 |
| [`term-small/`](term-small/README.md), [`lab/`](lab/README.md), [`web/`](web/README.md) | Early parts: the Terminal's patches, the first speed test, the first small browser |
| `third_party/` | Inkwell's source and fonts, stb and puff, unchanged, with their licences |

## What you need

- A jailbroken Kindle Paperwhite 3 with Inkwell 1.2.0. No other model was tried; sizes are fixed at 1072 x 1448.
- A Mac with Python 3, Node, Google Chrome, and `ffmpeg`, `mpv` and `yt-dlp` from Homebrew. For Claude: the `claude` program, signed in.
- [Zig 0.17.1](https://ziglang.org/download/) unpacked as `tools/zig-aarch64-macos-0.17.1/`. It builds the programs for the Kindle.
- An ssh host `kindle-usb` (cable) in `~/.ssh/config`. The programs also know `kindle` (Wi-Fi) and `kindle-ts` (Tailscale).

The [installer](install/README.md) is a prototype: tested in made-up folders, **not yet on a real Kindle from start to end**. This is something to build on, not a product.

What we found out about this Kindle, and what may help you with yours: [the display](docs/DISPLAY.md), [fast typing](docs/TYPING.md), [and the rest](docs/FOUND.md).

## Build and test

```sh
sh ink/core/build.sh kindle FOLDER     # InkOS and its apps for the Kindle
sh ink/core/build.sh mac FOLDER        # the same for the Mac, with a pretend Kindle (screen, touch, clock)
sh ink/test.sh                         # all tests of InkOS, on the Mac; or one part: sh ink/test.sh apps/notes
sh ink/apps/chess/get.sh               # once: fetches and builds the chess players
companion/alpine on                    # the Mac half; keep it running
```

The tests touch no device. Tests of the first version (`apps/tests/run_all.sh`) partly expect older behaviour and do not all pass.

## Credits and licences

This project's own code and drawings are under the [MIT licence](LICENSE). What comes from others keeps its own:

- [Inkwell](https://github.com/pragyaangaur/inkwell) by Pragyaan Gaur (MIT), stb, puff (zlib licence), libvterm (MIT), fonts under the OFL. Their texts lie beside them.
- Not in this repository, but used: [MuPDF](https://mupdf.com) (AGPL) for books, [Stockfish 11](https://github.com/official-stockfish/Stockfish) and
  [Maia](https://github.com/CSSLab/maia-chess) (GPL-3.0) for chess, WebKitGTK for the browser on the Kindle.
- The word list comes from SymSpell (its licence is in `apps/words/`).
- One file of ours, `ink/apps/books/render.js`, runs inside MuPDF and is under its licence, the AGPL-3.0.
- Whoever passes on a finished Kindle image with MuPDF, Stockfish or Maia in it must follow their licences for those parts.
- Not connected with Amazon or Anthropic.
