/* words.h: the word list, the words he uses, and which word he meant (typed letter by letter: words.c, slid: slides.c, learned: learn.c).
 * words.txt is made by apps/words/make.py from SymSpell's English list (82,000 words, MIT licence: apps/words/LICENSE).
 * No drawing, no fingers, no clock. Letters are 0 to 25, the apostrophe is 26. Costs and scores are in 1/32 nat: smaller is better. */
#ifndef KEYS_WORDS_H
#define KEYS_WORDS_H
#include <stdint.h>

enum { WORD_LONG = 30, WORD_ROOM = WORD_LONG + 4, WORD_ROW = 3, WORD_FIX = 2, MINE_MOST = 1000, WORD_KNOWN = 3 };

/* Which letter goes where on the glass, and where his finger lands for it. */
typedef struct { float x[26], y[26], dx[26], dy[26]; int seen[26]; float low; } word_hand; /* low: where the space bar's row begins */
/* One typed letter: where the finger was (at 0: not known), how it came. */
typedef struct { float x, y; uint8_t c, at, twin, slow; } word_tap; /* twin: the second of two that one long press gave; slow: a long press */
typedef struct { char s[2 * WORD_ROOM]; int score; } word_hit;

typedef struct { char s[WORD_ROOM]; uint8_t len, listed; int n, saved; unsigned seq; } word_mine; /* a word he uses, how often; saved: what the file says */
typedef struct {
    uint8_t *pool;               /* by length, then the commonest first: how common (10 ln), then the letters */
    uint32_t start[WORD_LONG + 2], many;
    uint32_t *slot, mask;        /* find a word: its place in pool | length << 24 */
    uint32_t *order, first[677]; /* for slides: the words from letter a to letter b, the commonest first */
    word_mine mine[MINE_MOST];
    int mines;
    unsigned seq;
    long stamp[4];               /* the learned file as we know it: size, time, number */
    int dirty;
} word_store;

int  words_open(word_store *, const char *list);              /* 0: no list, the keys type without words */
void words_close(word_store *);
int  words_code(int c);                                       /* a letter or an apostrophe as 0..26, else -1 */
int  words_have(const word_store *, const char *s);           /* how common (10 ln), 0: marked as never to offer, -1: not in the list */
int  words_known(const word_store *, const char *s);          /* in the list, or his own */

typedef struct { word_hit row[WORD_ROW], fix[WORD_FIX]; int rows, fixes, typed; } word_found;
/* The best words for these letters, best first. row: to choose from, also words that only begin like this. fix: what he may have meant if the word is
 * finished. typed: the score of the letters as they are. */
void words_find(const word_store *, const word_hand *, const word_tap *, int n, word_found *);
/* 1: put fix[0] in the place of what he typed. */
int  words_sure(const word_store *, const word_tap *, int n, const word_found *);

/* learn.c */
void words_used(word_store *, const char *s, int by);         /* he used this word and kept it */
void words_forget(word_store *, const char *s);
int  words_load(word_store *, word_hand *, const char *file); /* 0: there is none yet */
int  words_save(word_store *, word_hand *, const char *file); /* what he changed in the file wins */
int  words_mine_prior(const word_mine *); /* -1: not used often enough yet */
int  words_prior(int common);                                 /* what being common is worth */

/* slides.c: places of the finger and their times, one every 10 to 20 ms */
int  slide_is(const int (*path)[2], int n);
int  slide_word(const word_store *, const word_hand *, const int (*path)[2], const int *ms, int n, char out[3][WORD_ROOM]);
#endif
