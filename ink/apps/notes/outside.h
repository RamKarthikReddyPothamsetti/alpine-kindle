/* outside.h: what Notes wants from Ink and cannot get yet. The messages are written down in NEEDS.md; when Ink has them, only this file changes. */
#ifndef NOTES_OUTSIDE_H
#define NOTES_OUTSIDE_H
#include "app.h"
#include "../../text/text.h"

#ifndef CAN_SHARE
#define CAN_SHARE 0               /* 0: Share is there, but pale and not to be pressed */
#endif
/* A passage (path 0) or a whole note (path: its file). Ink says "Sent" or "Waits", because only Ink knows. */
static inline void share_out(ink_app *a, const char *title, const char *path, const char *words, int n) { (void)a, (void)title, (void)path, (void)words, (void)n; }
static inline void clip_out(ink_app *a, const text_clip *c) { (void)a, (void)c; }   /* he copied: every app may paste it */
static inline void clip_in(ink_app *a, text_clip *c) { (void)a, (void)c; }          /* before a menu opens: what another app copied */
#endif
