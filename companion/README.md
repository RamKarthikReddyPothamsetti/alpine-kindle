# companion: the Mac half

One command, `alpine`. It opens an ssh line to the Kindle and does the heavy work: web pages, films, sync, sharing and the AI talks.

```sh
./alpine on          # keeps everything running while the Kindle is reachable
./alpine status      # is it running, over which way, is an app connected
./alpine video URL   # adds a film to the Kindle's Video app
./alpine send FILE   # puts a file on the Kindle
./alpine             # shows every command
```

For daily use there is a second, shorter command, `kindle`. Put it on your path once: `ln -s "$PWD/kindle" ~/bin/kindle`.

| Command | What it does |
|---|---|
| `kindle` | Is it connected, its battery, and which app is open |
| `kindle web` | Opens the page the Kindle shows (or showed last) in this Mac's browser |
| `kindle watch` | A live window of its screen |
| `kindle shot [NAME]` | A picture of its screen, into `~/Pictures/Kindle` |
| `kindle send WHAT` | A file, an address, a text in quotes, or `--clipboard` |
| `kindle video [URL]` | Adds a film; without a URL, the list of films |
| `kindle log [N]` | The newest messages of the Kindle and of the Mac half |

| File | What it does |
|---|---|
| `kindle` | The short command above; it uses `alpine` and `link.py` |
| `alpine` | The command; starts and watches the services |
| `link.py` | The ssh line: tries cable, Wi-Fi and Tailscale and takes the one that answers |
| `browser.py`, `service.py`, `page.js` | Chrome without a window, and the service for the Web app; `page.js` runs inside each page |
| `picture.py`, `fast.c`, `moving.py`, `ahead.py`, `keepup.py` | Page to black-and-white dots, and quick scrolling |
| `video.py`, `film.c` | Films: ffmpeg reads, `film.c` makes the dots, mpv plays the sound and is the clock |
| `live.py`, `live.js` | A video that plays inside its web page, with its captions |
| `tube.js` | YouTube on paper: no shadow over the player, Shorts laid out for a page |
| `ground.h` | Drawings on black become drawings on white, picture by picture (used by `film.c` and `fast.c`) |
| `sync.py`, `share.py`, `share/` | Notes, sketches and screenshots both ways; "Send to Mac" |
| `ai.py` | The Sonnet app: runs your own `claude` program and passes the answer on |
| `keys.py`, `keys/` | The Mac's keyboard and mouse on the Kindle |
| `slides.py`, `lecture.py`, `epub.py` | A lecture video as a book of slides |
| `test_*.py`, `selftest.py`, `tests/` | The checks. `picture_old.py` is only there so that `test_fast.py` can compare |

Contracts: `SPEC.md` here (web), and `../apps/SPEC-{video,live,ai,share,mackeys}.md`.

**Private, never in git:** `run/`, `state.json`, `reader.json`, `*.log`, and the browser profile with your sign-ins in
`../web/profile`. For a try without them, set `ALPINE_DIR` to an empty folder.
