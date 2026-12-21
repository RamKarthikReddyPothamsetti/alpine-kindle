# Sharing between Mac and Kindle: contract (20 Dec 2026; changed 20 Dec 21:25: no Claude window, Web and screenshots added)
Goal: whatever he marks, saves or sees on the Kindle lands on the Mac in one folder, in a form an agent that knows nothing can read: `~/Kindle/From the Kindle/`.
"Ask Claude" and `kind ask` are dropped everywhere. Nothing is sent on to anybody by itself.

## 1. Kindle to Mac, from apps (the queue)
- Queue: `/mnt/us/to-mac/` on the Kindle. One item = one file `%010ld-%07d-%06d.item` (seconds, pid, counter), written as hidden `.NAME.part`, fsync, rename. UTF-8 header lines `kind text|file`, `app TEXT`, `title TEXT`, `from TEXT`
  (book and page, or empty), for file also `path /mnt/us/...`; an empty line; then the text (at most 64 KB). An item stays until the Mac has it safely, then the Mac removes it. At most 200 items: then the app says "The queue to the Mac is full".
  Never blocks the app: after writing, `go\n` to 127.0.0.1:18085, at most 300 ms for `ok\n`.
- `apps/share.h` (plain C11): `share_text(app, title, from, text)`, `share_file(app, path, title, from)` (0 on the Mac now, 1 waits for the Mac, -1 not written), `share_file_queued` (only the queue; `share_go()` tells the Mac later), `share_toast(rc)`:
  "Copied" / "Waits for the Mac" / "Could not be saved" / "The queue to the Mac is full" / "Too long to send".
- Where: Books passage bar, a second row with one wide "To Mac" (text, from = "page N"); Files: "Send to Mac" in a file's menu (not folders, links, locked, trash); Notes: "To Mac" left of Delete (the text as typed, title = first line);
  Screenshots (three fingers, and the Control Panel's button; desk/shell.h `sh_shot_save`): the PNG goes to the queue as `file` with app "Screenshot" right after the file is safe; the Mac is told after the note is drawn, so the swipe is not slowed.
- Web (the page lives on the Mac, so no queue): a "To Mac" field at the right end of the toolbar (the eighth; each field is now 134 px wide). The Kindle sends the line `share`; the browser service (service.py `share_page`, browser.py `share_view`, page.js `alpine.plain`)
  gives title, address, the readable text of the whole page (the article if one is found, else the whole body), the blocks on the screen marked by a line `--- on the screen when shared ---` before and after, and a PNG of what he sees;
  companion/share.py `deposit_web` writes both into the folder. The Kindle shows "Copied" (or "The page could not be shared"). Nothing of the page or its address is logged ("shared a page"). An offline page (saved article) goes the Files way.

## 2. The Mac half: companion/share.py, `alpine sharerun`, fifth child of `alpine on`, port 18085
- On `go`, when the link comes up (cable, Wi-Fi or Tailscale: the same ssh options, host = what link.Link found) and every 60 s while it is up (a failed pass again after 15 s): fetch all items in order of their names, each one whole and checked by length and sha256.
  Reply to `go`: `here` at once while the link is up (the app shows "Copied"; the fetch runs on for a second or two), else `wait` (the app shows "Waits for the Mac"). The app also takes `ok`. His ask, 21 Dec 2026.
- Folder `~/Kindle/From the Kindle/`. Text item: one Markdown file `YYYY-MM-DD HH.MM Title.md` = `# Title`, a list (kind, app, source, time, file, id), `---`, the text. File item: the file itself (name as on the Kindle, " 2" when taken) plus the same small .md beside it that names it.
  Nothing is ever overwritten (hard link into place). `LATEST.md` = the newest item's note (header with the full path of its file, and the text). The clipboard gets the text and a source line `(title, source, app)`; one notification "From the Kindle" with the title.
- Paths only under /mnt/us, no `..`, no links that lead out; anything else (or an unknown kind, `ask`) goes to `to-mac/refused/` on the Kindle, logged without its name. The item is removed only after file and note are safe (fsync, link); a cut at any step loses nothing and doubles nothing
  (`run/share.json`: last 500 item names, items under way with the notes already written, which a restart finds again).
- `alpine shared [N]`: prints path and content of the newest N items (default 1), plain; none: "Nothing has been shared from the Kindle yet." and exit 1; a wrong N: exit 2.

## 3. Mac to Kindle
- `alpine send FILE...` stays (documents folder). `alpine send https://...` leaves the address in `run/open-url`; the browser service opens it when the Kindle has Web open (not logged). `alpine send -` (stdin) and `alpine send --clipboard`: a note
  `From the Mac YYYY-MM-DD HH.MM.txt` in /mnt/us/notes (" 2", " 3" when taken; written hidden, checked by length, linked into place; never over another note).
- `companion/share/send-to-kindle.sh`: for a Finder Quick Action (Automator, "Run Shell Script"). Written, NOT installed.

## 4. Tests
C: share.h against a fake folder and fake Mac (apps/tests/test_share_h.py). Python: companion/test_share.py (pretend ssh as in test_sync.py: cuts at every step, the same item twice, bad paths, names that exist, Markdown/LATEST/`shared`, web deposit, `send`). Apps: apps/tests/test_share_apps.py (Books, Files, Notes stand-ins);
screenshots in apps/sim/selftest_1a.py (`shot_shared`); web in companion/selftest.py (`sharing`) and apps/web/selftest_web.py (toolbar now 8 fields).
