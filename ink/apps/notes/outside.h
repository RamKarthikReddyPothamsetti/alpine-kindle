/* outside.h: what Notes gives to the rest of the system and takes from it: the one clipboard, and "Share". What becomes of it, Ink says (core/share.c). */
#ifndef NOTES_OUTSIDE_H
#define NOTES_OUTSIDE_H
#include "notes.h"
void clip_out(notes *);                                        /* he copied: every app may paste it, and the computer */
void clip_in(ink_app *, int fd);                               /* what another app or the computer copied */
void give_marked(notes *, const char *title, int asks);        /* the marked words: a note for the computer, or the sheet "Ask" */
void share_note(notes *, const char *file, const char *title, int more); /* a whole note. more: so many follow */
void send_page(ink_app *, int id);                             /* two fingers up: the note he looks at */
#endif
