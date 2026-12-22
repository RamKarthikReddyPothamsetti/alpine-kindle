/* files.h: the Files app. A folder of the drive as a list, the trash, a text to read, a picture, and the page where a thing gets a new name.
 * Everything it knows is in `struct files`.
 *   files.c  what he does: fingers, keys, coming and going      draw.c  what he sees, and where it is
 *   fsys.c   what happens to the drive (rules, trash)             picture.c  PNG and BMP as grey dots
 *
 * How another app learns which file it is to open (one way for every app; Ink may take it over): before it asks Ink to open the app `name`, the sender writes the
 * absolute path and a line break into the file `$INK_RUN/open/name` (INK_RUN is /run/ink), through a hidden name and rename(). The app reads and deletes the file in
 * `show`; a file that is not there means: no file, as before. */
#ifndef FILES_H
#define FILES_H
#include "app.h"
#include "fsys.h"
#include "picture.h"
#include "../../text/text.h"

enum { TOP = 216,                                   /* the paper begins under the feet of the person on the header's line (as in Notes) */
       LINE_H = 76,                                 /* a line that tells him something, between the header and the paper */
       LIST_PAD = -2, EDGE = 56, WIDE = 960,
       TOOLS_X = 600,                               /* a swiped row: its tools begin here */
       READ_PX = 34, READ_ROW = 46, READ_MOST = 128 << 10, READ_LINES = 20000, /* the most of a text that is read, and of its rows */
       MOVE_MOST = 512,                             /* things that can be moved at once */
       LINE_MS = 8000, WATCH_MS = 2000 };
enum { LIST, TRASH, READ, PICTURE, RENAME };        /* pages */
enum { OVER_NONE, OVER_MENU, OVER_ASK };            /* what lies over the paper: a menu beside a row, or "Are you sure?" */
enum { ASK_DELETE, ASK_EMPTY };
enum { ACT_OPEN, ACT_RENAME, ACT_MOVE, ACT_SHARE, ACT_DELETE, ACTS };
enum { HIT_NONE, HIT_BACK, HIT_TOOL1, HIT_TOOL2, HIT_TOOL3, HIT_ROW, HIT_ROW_SHARE, HIT_ROW_DELETE, HIT_MENU, HIT_YES, HIT_NO, HIT_UNDO, HIT_FIELD };
/* What a keyboard sends (K_... in ink/keys/keys.h, in the same order); 0 with a text: typed. */
enum { TYPED_NONE, TYPED_TEXT, TYPED_DELETE, TYPED_REPLACE, TYPED_ENTER, TYPED_MOVE };

typedef struct {
    ink_app *a;
    fsys fs;
    char dir[FS_PATH], run[FS_PATH];                /* the folder he looks into; where the apps leave each other files (see above) */
    int page;

    fs_item item[FS_MOST]; int many, total;         /* the folder; total: how many there were, more than `many` means that some are missing */
    fs_trashed junk[FS_MOST]; int junk_many;        /* the trash */
    long long stamp;                                /* how the folder was when it was read */
    uint8_t chosen[FS_MOST]; int choosing, count;   /* in the trash he always chooses */
    int system;                                     /* the folder is the system's: only to look at */
    int swiped;                                     /* the row that shows its tools, -1 */
    int list_place;                                 /* where the list stood while he reads, or looks into the trash */
    char came_from[FS_NAME];                        /* the folder he has just left: the list goes to its row */

    int moving; char moved[MOVE_MOST][FS_NAME], moved_from[FS_PATH]; int moved_n; /* he is choosing where things go; which things, and from where */

    char line[160]; double line_until; int undo;    /* what he should know; an "Undo" beside it */
    char undone[FS_MOST][FS_ID]; int undone_n;      /* what the last delete put into the trash */

    int over, over_row, ask; box over_thing; int over_h; kit_menu menu; const char *menu_words[ACTS]; int menu_act[ACTS]; /* over_row: the thing it belongs to, -1: all that are chosen. over_h: the last row he saw when it opened */
    double watch_at;

    char scratch[READ_MOST * 4 + 1], body[READ_MOST * 4 + 4]; int body_rows, body_cut; /* the text he reads (tabs made into spaces); how many rows it has; 1: only its beginning is there */
    int row_at[READ_LINES], row_len[READ_LINES];                                     /* where each row begins, and how long it is */
    picture pic;

    char name[FS_NAME], typed[2 * FS_NAME]; text edit; int keys; /* the thing he reads or renames; RENAME: what he has made of its name */
} files;

int files_start(files *, ink_app *);
extern const ink_calls files_calls;

/* draw.c */
void files_draw(ink_app *, paper *, box part);
void files_strip(ink_app *, paper *, int from, int to);
int  files_hit(files *, int x, int y, int row, box *dark, int *which); /* HIT_...; which: the row of the list, or the item of the menu */
box  files_window(const files *);                   /* where the paper lies */
int  files_rows(const files *);                     /* how long it is */
box  row_box(int i);                                /* of the list, on the paper */
box  tool_box(const files *, int tool);             /* in the header, 1 to 3 */
box  line_box(void);
box  field_box(void);
box  over_changed(const files *);                   /* what a menu or question lies on */
int  rows_of_list(const files *);                   /* things in the list, with the Trash row at the end of the first page */
int  trash_row(const files *, int i);               /* 1: row i is the Trash */
#endif
