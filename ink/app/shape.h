/* shape.h: what every app reckons from the page as it is now, upright or turned. How large it is, and what the keyboard leaves of it, say ink_all() and ink_free() of app.h. */
#ifndef APPS_SHAPE_H
#define APPS_SHAPE_H
#include "app.h"
#include "../text/text.h"
enum { TEXT_EDGE = 56, TEXT_WIDEST = 1200 }; /* a longer line than this is hard to read on: then the margins grow */
static inline paper page_paper(const ink_app *a, int h) { return (paper){0, ink_all(a).w, h, wire_stride(a->turned), {0, 0, 0, 0}}; } /* for measuring: nothing can be painted on it */
static inline int text_wide(const ink_app *a) { int w = ink_all(a).w - 2 * TEXT_EDGE; return w < TEXT_WIDEST ? w : TEXT_WIDEST; }
static inline int text_left(const ink_app *a) { return (ink_all(a).w - text_wide(a)) / 2; }

/* The words at the top of what he sees. When he turns the page, lines break anew, and these words must stand there again. y0: the row of the paper where the text begins.
 * words_take() before text_shape(), words_place() after it, and `place` is where the paper stands in the end: while he has neither scrolled nor written since, the same words are
 * meant at the next turn, too. So turning to and fro leads back to the very same row, and does not creep up a little each time. */
typedef struct { int at, off, place; unsigned edits; } top_words; /* at: a byte of the text, -1: he sees what stands above it; off: so many dots further down */
static inline void words_take(top_words *w, const text *t, int y0, int place) {
    int row = (place - y0) / t->row_h, end;
    if (w->place == place && w->edits == t->edits) return;
    *w = (top_words){-1, place, place, t->edits};
    if (place < y0) return;
    row = row < text_rows(t) ? row : text_rows(t) - 1; /* below the last one there may be free paper */
    text_row(t, row, &w->at, &end), w->off = place - y0 - row * t->row_h;
}
static inline int words_place(const top_words *w, const text *t, int y0) { return w->at < 0 ? w->off : y0 + text_row_of(t, w->at) * t->row_h + w->off; }
#endif
