# Files (`apps/files/files.c`)

A calm, cautious file manager for Inkwell on the e-ink Kindle (1072 × 1448, 1072 × 1408 below Desk's top bar), built against `ui.h` and `gest.h` to match `apps/SPEC-1B.md` sections 0 and 6.

## Build and test

- Kindle ARM static binary: `./apps/build.sh app files` → `apps/out/files`
- Mac stand-in (ASan + UBSan): `./apps/build.sh simapp files` → `apps/out/sim-files`
- Self-test: `python3 apps/files/selftest_files.py`

## Structure and behaviour

- **First screen**: Documents (`/mnt/us/documents`), Notes (`/mnt/us/notes`), Sketches (`/mnt/us/sketches`), Screenshots (`/mnt/us/screenshots`), Saved Web (`/mnt/us/web`), Whole Kindle (`/mnt/us`), Trash (`/mnt/us/.trash`, listed only when non-empty), and `/mnt/us` free space (`statvfs`). Rows are 124 px high on the first screen and 112 px in folders (both ≥ 96 px). Swipe right is a no-op on the first screen and acts as Back/Up on every sub-screen; fingers moving ≥ 24 px never fire a tap.
- **Opening files**: Books (`.pdf`, `.epub`, `.mobi`, `.fb2`, `.cbz`, `.xps`) launch `/root/apps/books PATH` with fallback `/usr/local/bin/books PATH` via `execv` (never a shell) and forward exit codes 10–13. `.txt` files in `/mnt/us/notes` open in a Notes-styled reader; other text files up to 1 MB open in a monospace reader. `.bmp` (8-bit greyscale from Sketch) and `.png` (1/2/4/8-bit greyscale including `desk/shot.h` 1/4-bit outputs, stored/fixed/dynamic deflate) open full screen. Unknown types and symlinks show a toast and are not opened.
- **Actions and safety**: Inside writable `/mnt/us` folders, holding a row for 600 ms or tapping `...` opens Rename (`text_entry()` from `ui.h`), Move, and Delete. Every filename is handled as raw data (spaces, quotes, newlines, `..`, dashes, UTF-8, up to 255 bytes) with zero shell calls and `lstat`/`O_NOFOLLOW` throughout so symlinks are never followed. Move and Put back never overwrite (`" 2"`, `" 3"`, UTF-8-safe ≤ 255 bytes); `rename()` failures (such as FAT-invalid characters) show an error and change nothing.
- **Trash**: Delete renames into `/mnt/us/.trash/<id>` and records the original directory and name (`%XX`-escaped) atomically in `/mnt/us/.trash/.index` (temp file + `fsync` + `rename`, with `atexit` flush). Put back restores to the original folder. `Empty trash` is the only code path that calls `unlink()`/`rmdir()`, strictly inside `/mnt/us/.trash/` and only after tapping `"Sure?"` on the same button within 5 s.
- **Protection and filtering**: Hidden names and `*.sdr` folders are hidden under `/mnt/us`. `/mnt/us/linux` and `/mnt/us/system` show a lock and are look-only; `wifi.conf` and `authorized_keys` show a lock and are listed but never opened. Neither protected items nor any parent folder containing them (including hidden descendants) can be renamed, moved, or deleted. Outside `/mnt/us` (e.g. `files /etc`), all folders are look-only.
