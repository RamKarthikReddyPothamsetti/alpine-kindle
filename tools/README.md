# tools

| Script | What it does |
|---|---|
| `put.sh FILE NAME ...` | Copies programs to `/root/apps` on the Kindle, checks them, keeps the old one as `NAME.prev` |
| `shot.sh NAME [WIDTH]` | Picture of the Kindle's real screen, into `.tmp/shots/` |
| `picture.py FILE.pgm` | Shows a grey picture of 1072 x 1448 on the Kindle's whole screen, until something is touched |
| `simshot.py OUTDIR APP 'wait 300; tap X Y; pic NAME'` | Picture of an app on the Mac's pretend Kindle |
| `back-to-v1.sh check` or `go` | Looks at, or brings back, the first version on the Kindle and the Mac |
| `wave/` | Reading and changing the display's waveforms. **Do not use on a Kindle you need:** our own waveforms made Amazon's display driver crash |

Unpack [Zig 0.17.1](https://ziglang.org/download/) here as `zig-aarch64-macos-0.17.1/`; it is not in git.
