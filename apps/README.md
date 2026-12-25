# apps: the programs of the first version (v1.0)

**Since 24 Dec 2026 the Kindle runs InkOS (`../ink/`).** Of this folder only Web is still in daily use, while the Mac is there; the rest is kept as the way back.

Books, Notes, Terminal, Sketch, Settings and Wi-Fi are Inkwell's apps with our patches. Web, Video, Sonnet (`ai/`), Files and
More are our own. All are single C programs without libraries, about one file each.

| Where | What |
|---|---|
| `web/ video/ ai/ files/ more/` | Our own apps |
| `ports/NAME.patch` | Our changes to Inkwell's app NAME; `books/` holds the larger parts for Books |
| `eink.patch`, `inkshell.h` | Hook the shell (`desk/shell.h`) into Inkwell's screen and touch code |
| `*.patch` beside them | Changes for the Terminal and the keyboard |
| `hand.h`, `handui.h`, `hand_pics.h` | The hand-drawn look: titles, buttons, keys, figures |
| `kbd.h`, `keydots.h`, `quick.h`, `suggest.h`, `slide.h`, `slide_word.h`, `words/` | The one keyboard: keys, quick row, suggestions, space-bar cursor, slide typing |
| `gest.h`, `coast.h`, `list.h` | Finger rules, the glide after a flick, lists |
| `removebox.h`, `trash.h`, `undo.h` | The one "Remove / Cancel" box, the Trash, undo |
| `live.h`, `session.h`, `share.h`, `realkeys.h`, `editkeys.h` | Video in a page, a Terminal that keeps running, Send to Mac, real keyboard |
| `campus/` | Logs in to a campus Wi-Fi page by itself |
| `nightword/`, `livetest/` | The restart screen; a test for video in a page |
| `sim/` | The pretend Kindle for the Mac |
| `tests/` | The checks; `tests/run_all.sh` runs them all |

## Build

```sh
./build.sh app NAME                # for the Kindle: out/NAME
./build.sh simapp NAME             # for the Mac's pretend Kindle: out/sim-NAME
KEY_H=96 ./build.sh                # the Terminal for the Kindle: out/term
KEY_H=96 ./build.sh sim            # the Terminal for the Mac
bash ../tools/put.sh out/NAME NAME # install; undo with NAME.prev
```

`build.sh` copies Inkwell's source from `third_party/` into `build/`, applies the patches and compiles with Zig. Run
`../desk/build.sh` once before: the stand-ins read the shell's files from `desk/out`. A running app stays the old version until
it is closed.

## Rules that cost us time

- The display must be told its real temperature, and never read the frame buffer dot by dot (`desk/panel.h`).
- The touch panel joins two quick taps into one touch. Test typing with the recorded fingers (`tests/real-typing.json`,
  `tests/real-slides.json`), not only with ideal ones.
- A page must be pure black and white in the fast mode: grey letters leave ghosts.

## Contracts

`SPEC.md` (the shell in every app), `SPEC-1B.md` (Books, Notes, Files, Settings, Wi-Fi), and one for each part: `SPEC-keys.md`,
`SPEC-space.md`, `SPEC-session.md`, `SPEC-share.md`, `SPEC-video.md`, `SPEC-live.md`, `SPEC-ai.md`, `SPEC-mackeys.md`.
`../desk/SPEC-shell2.md` beats older gesture rules.
