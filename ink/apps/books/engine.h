/* engine.h: MuPDF as a program of its own, running render.js. One question at a time, one line as the answer; what is longer lies in a file in `dir`. */
#ifndef BOOKS_ENGINE_H
#define BOOKS_ENGINE_H
typedef struct {
    const char *program, *script; char dir[200];     /* mutool; render.js; the folder where both sides put their files */
    int to, from, child;                             /* child 0: it does not run */
    int asked; double since;                         /* it owes an answer since then */
    char line[2048]; int n;
} engine;
int  engine_start(engine *);                         /* nothing happens when it runs already. 0: it cannot */
void engine_stop(engine *);                          /* at once, also in the middle of a page */
int  engine_ask(engine *, double now, const char *question); /* without the line end. 0: it has gone */
int  engine_answer(engine *, char *out, int room);   /* 1: there it is; 0: not yet; -1: it has gone, and the question with it */
#endif
