/* talk.h: what is said in a talk with Sonnet, as one text that he can scroll through and choose words in, and how it looks: his questions in bubbles at the right, the answers
 * over the whole width. The sheet "Ask" (core/sonnet.c) shows one answer with it, the app Sonnet a whole talk. */
#ifndef INK_TALK_H
#define INK_TALK_H
#include "draw.h"
enum { TALK_PX = 34, TALK_ROW = 54, TALK_WIDE = 952, TALK_RUNS = 1024, TALK_TURNS = 256 }; /* sizes: v1.0. TURNS: runs that headings may not use up, or there would be none for what is said later */
enum { TALK_SAYS, TALK_HEAD,        /* an answer; a heading in it */
       TALK_QUOTE, TALK_ASKED,      /* in his bubble: what he chose; what he asked */
       TALK_NOTE };                 /* what the system says: why there is no answer, what it waits for */
typedef struct { text t; struct { int from, look; } run[TALK_RUNS]; int runs, all, answer; } talk; /* from: the byte where it begins; it ends with the next one. answer: runs up to here are older than the last answer */
int  talk_open(talk *, int most);                                    /* 0: no memory */
void talk_shape(talk *, int wide);                                    /* the page is as wide as this now; talk_open() takes TALK_WIDE */
void talk_close(talk *);
void talk_clear(talk *);
int  talk_add(talk *, int look, const char *, int n);                /* the next thing that is said. 0: no room, it is cut or missing */
int  talk_answer(talk *, const char *, int n);                       /* what was added last says this now (it is still being written). Headings begin with "# " */
int  talk_rows(const talk *);
int  talk_aside(const talk *, int row);                              /* so far to the right this row begins */
void talk_draw(talk *, paper *, int x, int top, int from, int to);   /* rows of dots from .. to of the talk; its left edge at x, its dot row 0 at `top` of the paper */
#endif
