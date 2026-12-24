/* words.h: the word list, the words he uses, and which word he meant (typed letter by letter: words.c, slid: slides.c, which word follows which: pairs.c,
 * learned: learn.c).
 * words.txt is made by apps/words/make.py from SymSpell's English list (82,000 words, MIT licence: apps/words/LICENSE), pairs.bin by apps/words/pairs.py.
 * No drawing, no fingers, no clock. Letters are 0 to 25, the apostrophe is 26. Costs and scores are in 1/32 nat: smaller is better. */
#ifndef KEYS_WORDS_H
#define KEYS_WORDS_H
#include <stdint.h>

enum { WORD_LONG = 30, WORD_ROOM = WORD_LONG + 4, WORD_ROW = 3, WORD_FIX = 2, MINE_MOST = 1000, WORD_KNOWN = 3, TWO_MOST = 500, PAIR_MOST = 40 }; /* PAIR_MOST: a word before never counts for more (10 ln) */

/* Which letter goes where on the glass, and where his finger lands for it. */
typedef struct { float x[26], y[26], dx[26], dy[26]; int seen[26], turned; float low, wide, high; } word_hand; /* turned: on a turned page, where he lands in his own way. low: where the space bar's row begins. wide, high: from key to key, against an upright page */
/* One typed letter: where the finger was (at 0: not known), how it came. */
typedef struct { float x, y; uint8_t c, at, twin, slow; } word_tap; /* twin: the second of two that one long press gave; slow: a long press */
typedef struct { char s[2 * WORD_ROOM]; int score; } word_hit;

typedef struct { char s[WORD_ROOM]; uint8_t len, listed, keep; int n, saved, pair; unsigned seq; } word_mine; /* a word he uses, how often; keep: never correct it (2: the file says so); saved: what the file says; pair: its number in the pairs */
/* What he does with two words, and how often. Each kind has its own place for the TWO_MOST that he needs most. */
enum { TWO_PAIR, TWO_TYPED, TWO_SLID, TWO_KINDS };  /* he writes b behind a; he typed a and wanted b; a slide was read as a and he wanted b */
typedef struct { char a[WORD_ROOM], b[WORD_ROOM]; int n, saved, next; unsigned seq; } word_two;
typedef struct { word_two at[TWO_MOST]; int many, first[64]; } word_twos; /* first, next: a chain of those whose a has the same hash, as number + 1. So a key press looks at a few, not at all */
typedef struct {                 /* pairs.bin as it lies in memory. Word 0 is the start of a sentence */
    uint8_t *file;
    const uint32_t *first;       /* the pairs of word i: first[i] to first[i + 1] */
    const uint16_t *next;        /* the second word of each, and how much more often than by chance it follows (10 ln) */
    const uint8_t *more;
    uint32_t *word, words;       /* where each word stands in the list, as in slot; 0: not there */
} word_pairs;
typedef struct {
    uint8_t *pool;               /* by length, then the commonest first: how common (10 ln), then the letters */
    uint32_t start[WORD_LONG + 2], many;
    uint32_t *slot, mask;        /* find a word: its place in pool | length << 24 */
    uint32_t *order, first[677]; /* for slides: the words from letter a to letter b, the commonest first */
    word_pairs pairs;
    word_mine mine[MINE_MOST];
    int mines;
    word_twos two[TWO_KINDS];
    unsigned seq;
    long stamp[4];               /* the learned file as we know it: size, time, number */
    word_hand base[2];           /* how he lands, as that file says */
    int dirty;
} word_store;

int  words_open(word_store *, const char *list);              /* 0: no list, the keys type without words */
void words_close(word_store *);
int  words_code(int c);                                       /* a letter or an apostrophe as 0..26, else -1 */
int  words_have(const word_store *, const char *s);           /* how common (10 ln), 0: marked as never to offer, -1: not in the list */
int  words_known(const word_store *, const char *s);          /* in the list, or his own */
int  words_codes(const char *s, uint8_t w[WORD_LONG]);        /* a whole word; returns its length, 0: other signs are in it, or it is too long */
uint32_t words_place(const word_store *, const uint8_t *w, int n); /* where it stands: its place in pool | length << 24, 0: not in the list */

typedef struct { word_hit row[WORD_ROW], fix[WORD_FIX]; int rows, fixes, typed, fits; } word_found;
/* The best words for these letters, best first. before: the word before ("": a sentence begins, 0: not known). row: to choose from, also words that only
 * begin like this. fix: what he may have meant if the word is finished. typed: the score of the letters as they are. fits: fix[0] often follows the word before, the letters as they are do not. */
void words_find(const word_store *, const word_hand *, const char *before, const word_tap *, int n, word_found *);
/* 1: put fix[0] in the place of what he typed. */
int  words_sure(const word_store *, const word_tap *, int n, const word_found *);

/* learn.c */
void words_used(word_store *, const char *s, int by);         /* he used this word and kept it */
void words_keep(word_store *, const char *s);                 /* he took its correction back: it is his word */
void words_forget(word_store *, const char *s);
const word_mine *words_own(const word_store *, const char *s); /* 0: he has not used it */
int  words_worth(const word_store *, const char *s);          /* what a word may count for being common or his; -1: nobody knows it */
void words_two_used(word_store *, int kind, const char *a, const char *b);
void words_two_not(word_store *, int kind, const char *a);    /* a was right: whatever he wanted instead of it counts one less */
const word_two *words_two(const word_store *, int kind, const char *a, const word_two *last); /* all that begin with a, one after the other. last 0: the first; a may be 0 */
const word_two *words_meant(const word_store *, int kind, const char *a); /* what he wanted instead of a more than once; 0: nothing */
int  words_load(word_store *, word_hand hand[2], const char *file); /* the hand on an upright page, and on a turned one. 0: there is none yet */
int  words_fresh(word_store *, word_hand hand[2], const char *file); /* reads it again if somebody has changed it: he, or another program. 1: so it was */
int  words_save(word_store *, word_hand hand[2], const char *file); /* what he changed in the file wins */
int  words_mine_prior(const word_mine *); /* -1: not used often enough yet */
int  words_prior(int common);                                 /* what being common is worth */

/* pairs.c. A word before is a number from pairs_before(), -1: not known. Without the file nothing ever follows anything. */
typedef struct { uint32_t place; int more; } word_next;
int  pairs_open(word_store *, const char *file);              /* after words_open, before words_load. 0: no such file */
void pairs_close(word_pairs *);
int  pairs_before(const word_store *, const char *before);    /* a word, "" or 0 as for words_find */
int  pairs_number(const word_store *, const char *s);         /* 0: it is in no pair */
int  pairs_more(const word_store *, int before, int number);  /* as so much more common (10 ln) the word counts behind that one */
int  pairs_his(const word_store *, const word_two *, int before); /* the same for a pair that he writes himself */
int  pairs_all(const word_store *, int number, const char *before, const char *s); /* the same for any word: number and before are the word before */
word_next pairs_next(const word_store *, int before, uint32_t i); /* the words that often follow it, i = 0, 1, ...; more < 0: there are no more */

/* slides.c: places of the finger and their times, one every 10 to 20 ms */
int  slide_is(const int (*path)[2], int n);
int  slide_word(const word_store *, const word_hand *, const char *before, const int (*path)[2], const int *ms, int n, char out[3][WORD_ROOM], char read[WORD_ROOM]); /* read: the best one without what he wanted instead (TWO_SLID) */
#endif
