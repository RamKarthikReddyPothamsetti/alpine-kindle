/* store.h: drawings on the drive, one file each, and the old Sketch's pictures brought over.
 *
 * A drawing is a file `NAME.ink` in the folder of the sketches: a small header, a little picture of it for the list, then the dots packed, and a check number at the end.
 * It is written like everything of ours that must not get lost: a hidden file beside it, written through, renamed, the folder written through. So a power cut, a kill or a full
 * drive leaves the old file whole or the new one whole, never half of each. A file that fails its check is never opened and never written over.
 *
 * The pictures of today's Sketch (8 bit BMP files in the same folder: canvas.bmp, sketch-DATE.bmp) are only ever read. Each one is copied once into a drawing of ours; the
 * list of what was copied lies in our own folder, so a drawing that he removed does not come back, and a picture that the old Sketch changed later is copied again. */
#ifndef SKETCH_STORE_H
#define SKETCH_STORE_H
#include <stddef.h>
#include <stdint.h>

enum { STORE_NAME = 64, STORE_PATH = 320, THUMB_W = 120, THUMB_H = 150, STORE_HEAD = 32, STORE_OLD = 1 /* flag: it came from the old Sketch */ };
typedef struct { char file[STORE_NAME]; long long time; unsigned flags; } store_item;

/* For tests: called before every call to the system. < 0: that call fails with this errno (negative). > 0 at "write": only so many bytes. */
typedef int store_watch(void *me, const char *call);
typedef struct { uint8_t *work; size_t room; store_watch *watch; void *me; } store; /* work: STORE_WORK bytes */
enum { STORE_WORK = 3200000 };

int  store_save(const store *, const char *dir, const char *file, const uint8_t *dots, long long time, unsigned flags); /* 0, or the errno */
int  store_load(const store *, const char *dir, const char *file, uint8_t *dots, store_item *); /* 0; ENOENT; EBADMSG: it is not whole or not ours */
int  store_list(const char *dir, store_item *, int most);                    /* newest first; with more than `most` the oldest are missing. -1: the folder cannot be read */
int  store_picture(const store *, const char *dir, const char *file, uint8_t *dots, int w, int h); /* the drawing, as small as it is wished; what is white in it costs no time. 0, or as store_load */
int  store_put(const store *, const char *dir, const char *file, const void *data, size_t n); /* any small file, the same careful way. 0, or the errno */
long store_get(const char *path, void *data, size_t room);                    /* a whole small file, 0 ended; -1 cannot */
/* One more picture of the old Sketch becomes a drawing of ours. `made` gets its file name. 1: one was copied, 0: nothing is left to copy, -1: it could not be written now */
int  store_import(const store *, const char *dir, const char *own, uint8_t *dots, char made[STORE_NAME]);
#endif
