# companion: the Mac half

One command, `alpine`. It opens an ssh line to the Kindle and does the heavy work: web pages, films, sync, sharing and the AI talks.

```sh
./alpine on          # keeps everything running while the Kindle is reachable
./alpine status      # is it running, over which way, is an app connected
./alpine video URL   # adds a film to the Kindle's Video app
./alpine send FILE   # puts a file on the Kindle
./alpine             # shows every command
```

| File | What it does |
|---|---|
| `alpine` | The command; starts and watches the services |
| `link.py` | The ssh line: tries cable, Wi-Fi and Tailscale and takes the one that answers |
| `browser.py`, `service.py`, `page.js` | Chrome without a window, and the service for the Web app; `page.js` runs inside each page |
| `picture.py`, `fast.c`, `moving.py`, `ahead.py`, `keepup.py` | Page to black-and-white dots, and quick scrolling |
| `video.py`, `film.c` | Films: ffmpeg reads, `film.c` makes the dots, mpv plays the sound and is the clock |
| `live.py`, `live.js` | A video that plays inside its web page |
| `sync.py`, `share.py`, `share/` | Notes, sketches and screenshots both ways; "Send to Mac" |
| `ai.py` | The Sonnet app: runs your own `claude` program and passes the answer on |
| `keys.py`, `keys/` | The Mac's keyboard and mouse on the Kindle |
| `slides.py`, `lecture.py`, `epub.py` | A lecture video as a book of slides |
| `test_*.py`, `selftest.py`, `tests/` | The checks. `picture_old.py` is only there so that `test_fast.py` can compare |

Contracts: `SPEC.md` here (web), and `../apps/SPEC-{video,live,ai,share,mackeys}.md`.

**Private, never in git:** `run/`, `state.json`, `reader.json`, `*.log`, and the browser profile with your sign-ins in
`../web/profile`. For a try without them, set `ALPINE_DIR` to an empty folder.
