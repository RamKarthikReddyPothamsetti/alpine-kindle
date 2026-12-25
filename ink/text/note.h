/* note.h: notes on the disk. A note is a plain text file (note-20261222-093000.txt, as today's Notes makes them), so any editor reads it.
 *
 * The title is the first line of the file and the text begins in the second one: today's Notes already shows the first line as the title. A
 * first line of more than NOTE_TITLE letters is no title but text; a note without a title begins with an empty line (today: "Untitled").
 *
 * Saving: a hidden file in the same folder, written through, renamed, written through. A file that somebody else changed since it was read is
 * left as it is, and this text goes to a new name beside it. Nothing here ever deletes a note. */
#ifndef INK_NOTE_H
#define INK_NOTE_H
#include "text.h"
#include <time.h>

enum { NOTE_TITLE = 120, NOTE_NAME = 256, NOTE_PATH = 512 };
enum { NOTE_FAILED = -1, NOTE_SAME, NOTE_SAVED, NOTE_BOTH };          /* nothing to save; saved; saved under a new name (see `file`), because the old one was changed by somebody else */
enum { NOTE_OPEN = 0, NOTE_LONG, NOTE_LOCKED };                        /* LONG: over 1 MB, only its beginning is there. LOCKED: it cannot be read. Both are never written */
/* For tests: called before every call to the system. < 0: that call fails with this errno (negative). > 0 at "write": only so many bytes. */
typedef int note_watch(void *me, const char *call);

typedef struct {
    char dir[NOTE_PATH - NOTE_NAME], file[NOTE_NAME], title[NOTE_TITLE * 4 + 1];
    int state, why;                                                     /* why: errno of the last failure */
    int there, loose, returns; uint64_t disk; unsigned edits;           /* what the file was when we saw it last; loose: not surely on the disk; its lines end with \r\n */
    char title_saved[NOTE_TITLE * 4 + 1];
    note_watch *watch; void *me;
} note;
void note_new(note *, const char *dir, text *, time_t now);             /* an empty one with a free name; the file comes with the first save */
int  note_load(note *, const char *dir, const char *file, text *);      /* gives the state. A file that is gone: an empty note */
void note_title(note *, const char *, int n);                           /* one line, cut to NOTE_TITLE letters */
int  note_save(note *, const text *);                                   /* call it when he pauses, leaves, and before the Kindle sleeps: without a change it costs nothing */
int  note_keep(note *, const text *, const char *dir);                  /* the drive takes nothing any more: a copy into another folder (on the Kindle: the system's disk) */
int  note_bring_back(note *, const char *from, const char *to);         /* at the next start: such copies become notes again. Gives how many. `note` is only for its watch */

enum { NOTE_LINES = 5 };
typedef struct { char file[NOTE_NAME], title[164], lines[260]; long long time; } note_item; /* title: "" when it has none; lines: how the text begins, up to NOTE_LINES lines that are not empty, with \n between them */
int  note_list(const char *dir, note_item *, int most);                 /* newest first; with more than `most` the oldest are missing. -1: the folder cannot be read */

/* The clipboard as a file. */
int  clip_save(note *, const text_clip *, const char *dir, const char *file, char *work, int room); /* over the old one. note: only for its watch */
int  clip_load(text_clip *, const char *path, char *work, int room);
#endif
