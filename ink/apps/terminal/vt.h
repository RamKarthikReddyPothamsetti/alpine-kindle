/* vt.h: one screen. The bytes of a program go in, libvterm (third/) understands them, vt_publish() writes what is to be seen into a shell_view. No process, no socket, no clock. */
#ifndef TERMINAL_VT_H
#define TERMINAL_VT_H
#include <stddef.h>
#include "shells.h"
#include "vterm.h"

typedef void vt_answer(const char *bytes, size_t n, void *me); /* what is to be written to the program */
typedef struct {
    VTerm *vt; VTermScreen *screen;
    shell_view *v;
    int64_t first, hist;           /* as they are now; the view gets them with vt_publish() */
    int alt, mouse, cur_on, cleared, news;
    vt_answer *answer; void *me;
} vt_shell;
int  vt_open(vt_shell *, shell_view *, int rows, vt_answer *, void *me); /* 0: no memory */
void vt_close(vt_shell *);
void vt_feed(vt_shell *, const char *, size_t n);
void vt_rows(vt_shell *, int rows);
void vt_publish(vt_shell *);
void vt_text(vt_shell *, const char *utf8);
int  vt_key(vt_shell *, const char *name, int times);          /* 0: nobody knows such a key */
void vt_paste(vt_shell *, int begins);                         /* before and after a pasted text, for programs that asked for it */
void vt_wheel(vt_shell *, int lines, int col, int row);
#endif
