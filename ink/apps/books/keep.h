/* keep.h: what Books remembers of each file: the place, how it looks, what he marked. One small text file a book, in our own folder; his books are never written.
 *
 * Its name comes from the path of the book. A book that was moved or renamed is found again by its content (kept_moved), so it keeps its marks.
 * Saving: a hidden file in the same folder, written through, renamed, written through.
 * What the Books of v1.0 kept is read and never changed: kept_load() takes over what is newer there than the last time it looked. */
#ifndef BOOKS_KEEP_H
#define BOOKS_KEEP_H
#include <stdint.h>

enum { KEEP_PATH = 600, MARKS_MOST = 600, MARKS_ROOM = 1 << 18 };
enum { SIZES = 8, SIZE_USUAL = 3 };                              /* how large letters can be, in keep.c */
extern const int kept_sizes[SIZES];
enum { MARK_PASSAGE = 'h', MARK_RIBBON = 'r' };
typedef struct { double at; long long when; int kind, text, note; } kept_mark; /* at: where in the book, 0 to 1; text, note: where they begin in `room` */
typedef struct { int turned, darker, scroll, columns, size, spacing, margins, font; } kept_look; /* what he can choose for a file; 0 is the usual. A new file takes the last choice for its kind.
                                                                   * size: steps from the usual one. spacing, margins, font: see style_write() in page.c */
typedef struct { float x0, y0, x1, y1; } area;                    /* in points of a page */
typedef struct { float w, h; area side[2]; } kept_cut;            /* what is printed on pages of this size, even and odd ones; w 0: not known yet */
typedef struct {
    char path[KEEP_PATH], title[200], author[120];
    long long size, opened, seen; uint64_t print;                 /* seen: the newest thing taken over from v1.0; print: of its content */
    int page, pages; double share;                                /* share: his place, 0 to 1. The page is the same as long as the pages are */
    int pace, paced;                                              /* he read `paced` pages in `pace` seconds */
    kept_look look; int looked;                                   /* looked: he or his last file of this kind has chosen */
    kept_cut cut;
} kept_head;
typedef struct { kept_head h; kept_mark mark[MARKS_MOST]; int marks, used; char room[MARKS_ROOM]; int unread; } kept; /* unread: its file is there, but could not be read to its end */

void kept_name(const char *path, char out[32]);                   /* the name of its file */
int  kept_load(kept *, const char *own, const char *before, const char *path); /* before: the folder of v1.0. 0: he never opened it; then it is empty, with its path */
int  kept_read(const char *own, const char *name, kept_head *);   /* only the head, by the name of the file: for the shelf. 0: none */
int  kept_before(const char *before, const char *path, kept_head *);/* the same from v1.0. -1: it is there, but cannot be read */
int  kept_save(const kept *, const char *own);                    /* 0, or errno. Never over a file that could not be read: his marks are still in it */
int  kept_moved(const char *own, const char *name, const char *path); /* the book of this file lies there now */
uint64_t kept_print(const char *path);                            /* 0: it cannot be read */
int  kept_add(kept *, int kind, double at, long long when, const char *text, const char *note); /* its number, in the order of the book; -1: no room */
void kept_drop(kept *, int i);
int  kept_note(kept *, int i, const char *note);                  /* its number now; -1: no room, and the old note stays */
void kept_share(kept_head *, int page, double part, int pages);   /* he is on this page now; part: how far down it, 0 to 1 */
void kept_fit(kept_head *, int pages);                            /* the file has so many pages now: where is he? */
int  kept_page(const kept_head *, double at);                     /* the page of a mark */
void kept_kind_load(const char *own, const char *kind, kept_look *);
void kept_kind_save(const char *own, const char *kind, const kept_look *);
#endif
