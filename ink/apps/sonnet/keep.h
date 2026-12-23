/* keep.h: what Sonnet knows on the Kindle itself, so that it shows and takes things also without the computer. The computer has the talks; here lie, in a folder of the app's own,
 *   list      which talks there are, as the computer said it last (TALKS, line/PROTOCOL.md)
 *   ID.talk   the newest KEPT talks, as it said them (TALK)
 *   asked     questions that it has not got into their talk yet
 *   wishes    what he did to a talk while the computer was away: it is seen at once and told to the computer later
 * No drawing and nothing of Ink in here. */
#ifndef SONNET_KEEP_H
#define SONNET_KEEP_H
#include <stdint.h>
enum { ID = 65, TITLE = 360, KEPT = 50, TALKS_MOST = 2000, ASKED_MOST = 32, WISHES = 64, ASK_MOST = 2000, DOC = 1 << 20 }; /* bytes; talks; DOC: the longest message */
typedef struct { char id[ID], title[TITLE]; long when; int waits; } talk_item;                     /* waits: a question in it is not with the computer yet */
typedef struct { uint64_t number; long when; char talk[ID], text[ASK_MOST + 1]; } asked;
enum { GONE = 20, BACK, NAMED };                                                                  /* as the messages REMOVE, BRING, RENAME */
typedef struct { int what; char id[ID], title[TITLE]; } wish;
typedef struct {
    char dir[200];
    talk_item *item; int many;                                                                   /* the list as he sees it, the newest first */
    asked ask[ASKED_MOST]; int asks;                                                             /* the oldest first */
    wish wish[WISHES]; int wishes;
    char *raw; int raw_n;                                                                        /* the computer's list */
} keep;
int  keep_open(keep *, const char *dir);                                                          /* 0: no memory */
int  keep_id(const char *);                                                                       /* a name of a talk, and so of a file */
void keep_list(keep *, const char *bytes, int n);                                                 /* the computer has said it anew */
int  keep_find(const keep *, const char *id);                                                     /* its place in the list, or -1 */
int  keep_asked(keep *, uint64_t number, const char *talk, const char *text, long when);          /* 0: too many wait already, or it can't be written down */
void keep_arrived(keep *, uint64_t number);                                                       /* it stands in its talk now */
int  keep_wish(keep *, int what, const char *id, const char *title);                              /* replaces an older one of the same kind. 0: too many */
void keep_granted(keep *);                                                                        /* the computer has done them. But a talk he removed while a question in it still waits would come back with that question: so that wish stays until it has arrived */
int  keep_load(const keep *, const char *id, char *to, int room);                                 /* a talk; gives its bytes, 0: it is not here */
void keep_talk(keep *, const char *id, const char *bytes, int n);                                 /* n 0: it is no more */
int  keep_read(const keep *, const char *name, char *to, int room);
int  keep_write(const keep *, const char *name, const char *bytes, int n);                        /* whole or not at all, and n 0 takes the file away */
int  keep_part(const char *bytes, int n, int *at, char name[16], const char **data, int *length); /* the next part of a talk (NAME LENGTH, the bytes); 0: there is none */
#endif
