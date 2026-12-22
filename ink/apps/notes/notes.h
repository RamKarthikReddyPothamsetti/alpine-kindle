/* notes.h: the Notes app. A list of notes, and one note that is open. Everything it knows is in `struct notes`.
 *   notes.c  what he does: fingers, keys, saving, coming back      draw.c   what he sees, and where it is
 *   files.c  the trash, and a note that found no room on the drive  outside.c  copy, paste and share with the rest of the system */
#ifndef NOTES_H
#define NOTES_H
#include "app.h"
#include "../../text/note.h"

enum { MOST = 2000,                                 /* notes in the list; of more the oldest are missing */
       TOP = 216,                                   /* the paper begins under the feet of the person on the header's line, on a line of the squares */
       LINE_H = 58,                                 /* a line that tells him something, between the header and the paper */
       LIST_PAD = -2, PAD = 4, LEFT = 56, WIDE = 960,              /* v1.0: the first row at 214, a note at 220, its words from 56 to 1016 */
       TEXT_PX = 40, TEXT_ROW = 54, TITLE_PX = 54, TITLE_ROW = 70, TITLE_GAP = 14,
       TAIL = 3 * TEXT_ROW,                         /* free rows under the text, so that he never writes on the very last one */
       TOOLS_X = 600,                               /* a swiped row: its tools begin here */
       SAVE_MS = 2000, AGAIN_MS = 10000, WORD_MS = 1500, LINE_MS = 8000 };
enum { LIST, NOTE };
enum { COPY, CUT, PASTE, SHARE, ALL, ITEMS };       /* the menu of marked words */
enum { HIT_NONE, HIT_BACK, HIT_TOOL1, HIT_TOOL2, HIT_TOOL3, HIT_UNDO, HIT_REDO, HIT_ROW, HIT_SHARE, HIT_DELETE, HIT_MENU, HIT_YES, HIT_NO, HIT_WORDS };
/* What a keyboard sends (K_... in ink/keys/keys.h, in the same order); 0 with a text: typed, as Ink's stand-in does it. */
enum { TYPED_NONE, TYPED_TEXT, TYPED_DELETE, TYPED_REPLACE, TYPED_ENTER, TYPED_MOVE };

typedef struct { int body; uint32_t from, to; } run; /* undo steps of one of the two texts, made one after the other */
enum { RUNS = 64 };

typedef struct {
    ink_app *a;
    char dir[NOTE_PATH - NOTE_NAME], trash[NOTE_PATH - NOTE_NAME], state[200]; /* his notes; the trash of the whole Kindle; what is ours */
    int page, keys;                                 /* LIST or NOTE; the keyboard is open */
    char line[120]; double line_until;              /* what he should know; 0: until it is no longer true */

    note_item item[MOST]; int many;
    uint8_t chosen[MOST]; int choosing, count;
    uint8_t was[MOST]; char was_file[MOST][NOTE_NAME]; const char *gone[MOST]; /* room to work: the list before it was read again; what goes to the trash */
    int swiped;                                     /* the row that shows its tools, -1 */
    int list_place;                                 /* where the list stands while a note is open */

    note file; text title, body, *on;               /* on: the one with the cursor */
    int unsaved;                                    /* 1: something in it is not on the drive */
    run runs[RUNS]; int runs_all, runs_done;        /* undo goes over both texts in the order he wrote */
    int could;                                      /* what the two signs show: 1 undo, 2 redo */
    int rows, title_rows, cur_from, cur_to, cur_x, cur_has;         /* as they were drawn: rows of the paper, of the title, and where the cursor stands on the paper */
    int slot; unsigned kept_edits; char kept[NOTE_NAME]; /* the copy of a note that found no room (files.c); slot -1: none */
    long long disk_time, disk_size;

    int menu[ITEMS], menu_n; kit_menu menu_at; int menu_h; /* menu_n 0: closed. menu_h: the last row he saw when it opened; it decides whether it stands above or below */
    char word[40]; box word_at;                     /* "Copied", and where */
    int asks, ask_row; box ask_at;                  /* "Are you sure?" beside this thing of the page. ask_row: which note; -1: all chosen, or the open one */
    int flat;                                       /* 1: while it asks, the paper is painted into the page; 2: and Ink has no paper to scroll */
    int holds;                                      /* a finger rests on the words, and marks them */
    double save_at, word_until;
    text_clip clip; char *work; int work_room;
} notes;

/* draw.c */
void notes_draw(ink_app *, paper *, box part);
void notes_strip(ink_app *, paper *, int from, int to);
int  notes_hit(notes *, int x, int y, int row, box *dark, int *which); /* HIT_...; which: the row of the list, or the item of the menu */
box  notes_window(const notes *);                   /* where the paper lies */
int  notes_rows(const notes *);                     /* how long it is */
int  body_top(const notes *);                       /* the paper row where the text begins */
box  cursor_box(notes *);                           /* on the paper */
box  signs_box(void);
box  row_box(const notes *, int i);                 /* of the list, on the paper */
box  tool_box(const notes *, int tool);             /* in the header, 1 to 3 */
void menu_place(notes *, int rests);                /* measures the menu; rests: where the finger lifted, a row of the paper */
int  letter_wide(void *me, uint32_t letter);
int  can_undo(const notes *);                       /* 1 undo, 2 redo, 3 both */

/* notes.c */
int  notes_start(notes *, ink_app *);
extern const ink_calls notes_calls;

/* files.c */
int  trash_put(const char *trash, const char *dir, const char *const *file, int n); /* gives how many are no longer in dir */
int  keep_copy(notes *);                            /* the drive is full: the open note as a copy in our own folder. 1: it is safe there */
void keep_drop(notes *);                            /* it is on the drive now */
int  keep_back(notes *);                            /* copies of before become notes again. Gives how many still wait */
#endif
