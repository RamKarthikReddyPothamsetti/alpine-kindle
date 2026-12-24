/* fsys.h: what Files does to the drive, and nothing else: no drawing, no Ink. The rules are here so that they can be tested without a screen.
 *
 * The drive is FAT: names that differ only in upper and lower case are the same name, times have 2 seconds, and a link cannot point anywhere that
 * is safe. So: nothing is ever written over a thing that is there (a name that is taken gets a number), no link is ever followed, a folder is
 * only entered after every part of its path was looked at, and a thing is only ever moved with rename() inside the one drive: a power cut at
 * any moment leaves the thing under its old or its new name, never half.
 * Nothing is ever deleted here except by fs_trash_empty(). */
#ifndef FILES_FSYS_H
#define FILES_FSYS_H
#include <stdint.h>

enum { FS_NAME = 256, FS_PATH = 1024, FS_ID = 48, FS_MOST = 4096 };
enum { KIND_FOLDER, KIND_TEXT, KIND_BOOK, KIND_PICTURE, KIND_FILM, KIND_OTHER, KIND_LINK };
enum { FS_OK = 0, FS_LOCKED, FS_BAD_NAME, FS_MISSING, FS_ELSEWHERE, FS_FAILED }; /* ELSEWHERE: a folder cannot go into itself, or the place is not ours */

typedef struct { char root[FS_PATH], trash[FS_PATH]; } fsys;   /* root: what he sees as the top (/mnt/us); trash: where deleted things wait */
typedef struct {
    char name[FS_NAME]; int kind, locked;
    int known, count;                         /* known: size, time and count were read (fs_info). count: things in a folder, -1 when it cannot be read */
    long long size, time;
} fs_item;
typedef struct { char id[FS_ID], name[FS_NAME], from[FS_NAME]; long long when; int kind; } fs_trashed; /* from: the name of the folder it came from, "" when unknown */

void fs_open(fsys *, const char *root, const char *trash);
int  fs_inside(const fsys *, const char *path);              /* 1: at or under root, with no ".." and no link on the way */
int  fs_kind(const char *name);                              /* by its ending: KIND_TEXT, BOOK, PICTURE, FILM or OTHER */
int  fs_valid_name(const char *name);                        /* what he may call a thing: not empty, not hidden, no / and none of \ : * ? " < > |, at most 255 bytes, not a reserved name */
int  fs_locked(const fsys *, const char *dir, const char *name); /* 1: it is the system's: not to be renamed, moved or deleted, and folders in it are only to look at */
int  fs_stays(const fsys *, const char *dir, const char *name);     /* it cannot be moved, renamed or thrown away: it is the system's, or something in it is */
int  fs_secret(const char *name);                            /* 1: it holds a password or a key: never opened, never shared */

/* The things of a folder, folders first, then by name, hidden ones left out. Only the names are read, so that 2,000 of them cost little.
 * Gives how many are in `out`, or -1 (errno). *total: how many there were; more than `most` means that some are missing. */
int  fs_list(const fsys *, const char *dir, fs_item *out, int most, int *total);
void fs_info(const fsys *, const char *dir, fs_item *);      /* reads size, time, count */
long long fs_stamp(const char *dir);                         /* changes when something is added to or taken from the folder; -1: cannot be read */

int  fs_rename(const fsys *, const char *dir, const char *from, const char *to, char out[FS_NAME]);          /* out: the name it got (a number is added when `to` is taken) */
int  fs_move(const fsys *, const char *from_dir, const char *name, const char *to_dir, char out[FS_NAME]);   /* the same; FS_OK also when it stays where it is */

/* The trash. ids[i] gets the name the thing has there, "" for the ones that were not moved. Gives how many were. */
int  fs_trash_put(const fsys *, const char *dir, const char *const *names, int n, char (*ids)[FS_ID]);
int  fs_trash_list(const fsys *, fs_trashed *out, int most); /* newest first. -1: cannot be read */
int  fs_trash_count(const fsys *);
int  fs_trash_back(const fsys *, const char *const *ids, int n, int *elsewhere); /* how many are back. elsewhere: of these, how many went to the top because their folder is gone */
int  fs_trash_empty(const fsys *);                           /* 0, or -1 when something is still there */
#endif
