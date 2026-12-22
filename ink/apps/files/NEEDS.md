# What Files needs from Ink and the other parts, and what it has taken from them

- **Which file an app opens** (core, Books, Video): Files writes the absolute path and a line break into `$INK_RUN/open/NAME` (`INK_RUN` is /run/ink; NAME is the app: `books` for PDF, EPUB, saved pages, `video` for films) through a hidden name and rename(), then `ink_open_app(NAME)`. The app reads and deletes that file in `show`. Written in files.h. Both apps are still "old" ones in core/apps.txt and know nothing of it. A one-line call in app/ (`ink_open_file(app, name, path)`) would hold it.
- **kit/** lacks, and Files has a copy of Notes' own: the mark of a chosen row (`choose_mark`, draw.c), time words (`when_words`: "today, 09:30", "yesterday"), a sign for a link (a link shows the page sign and the word "Link").
- **app/app.h** has no names for what the keyboard sends (`TYPED_...`): Files and Notes each have the same enum.
- **The trash** is written by Notes (apps/notes/files.c `trash_put`) and by Files (fsys.c) in the same format (`.index`: id, time, folder, name). One of them should be the only one.
- **Over the paper** (Notes' NEEDS 2): a question that belongs to a button of the header is drawn as if it hung under the button, over the first rows of the paper; scrolling takes it away (`moved`). A part of the page that lies over the paper would do it properly.
