/* canvas.h: the dots of one drawing, how a line is laid on them, and the steps he can take back.
 * The dots are kept as they lie in a file, whatever the look is: 255 paper, 0 ink, one byte a dot, rows of CANVAS_W. A line is drawn with the pen of kit/, always in the
 * light look; the dark look only changes how the dots are put on the page (canvas_show). All memory is taken in canvas_open(). */
#ifndef SKETCH_CANVAS_H
#define SKETCH_CANVAS_H
#include "kit.h"

enum { CANVAS_W = 1072, CANVAS_H = 1344 };
enum { TOOL_FINE, TOOL_PEN, TOOL_MARKER, TOOL_ERASER, TOOLS };
enum { CAN_UNDO = 1, CAN_REDO = 2 };

typedef struct canvas canvas;
canvas *canvas_open(void);                                 /* 0: no memory */
void    canvas_close(canvas *);
uint8_t *canvas_dots(canvas *);                            /* CANVAS_W x CANVAS_H dots to read, and to fill from a file (then canvas_fresh) */
void    canvas_fresh(canvas *);                            /* the dots were replaced: no step can be taken back any more */

/* A line: begin, any number of to, and end (or cancel: it never was). Places count from the top left corner of the canvas. Each call says in `changed` what it drew on:
 * a box of the canvas, empty if nothing. The line lags the finger by half a distance between two places and is smooth. */
void    canvas_begin(canvas *, int tool, float x, float y, box *changed);
void    canvas_to(canvas *, float x, float y, box *changed);
void    canvas_end(canvas *, float x, float y, box *changed);   /* it is one step now */
void    canvas_cancel(canvas *, box *changed);
int     canvas_drawing(const canvas *);                    /* a line is being drawn */

int     canvas_can(const canvas *);                        /* CAN_UNDO | CAN_REDO */
int     canvas_undo(canvas *, box *changed);               /* 1: it did something */
int     canvas_redo(canvas *, box *changed);
void    canvas_wipe(canvas *, box *changed);               /* all white, as one step */
int     canvas_steps(const canvas *);                      /* how many steps can be taken back now */

/* The dots of the canvas on a page, where the canvas begins `top` rows down: light ink on the paper that is there, or white ink on black. Only the clip. */
void    canvas_show(const canvas *, paper *, int top, int dark);
#endif
