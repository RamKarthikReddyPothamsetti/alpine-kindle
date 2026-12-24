/* layout.h: which keys there are and where. His pick of 22 Dec 2026: four rows, keys 84 high, gaps 10, one quick row, and the free strip under the
 * keys that belongs to the system's gestures alone. No drawing here (look.c).
 * On a turned page the same keys lie over 1448 dots: wider, and less high, so that 528 rows stay free above them. All places are counted as he holds the Kindle. */
#ifndef KEYS_LAYOUT_H
#define KEYS_LAYOUT_H
#include "../box.h"
#include "words.h"

enum { PAGE_W = 1072, PAGE_H = 1448, KEY_HIGH = 84, KEY_GAP = 10, KEY_WIDE = 93, KEY_FREE = 130, KEY_SIDE = 22, QUICK_H = 74, QUICK_KEY = 58, QUICK_GAP = 8,
       KEY_STEP = KEY_HIGH + KEY_GAP, KEYS_END = PAGE_H - KEY_FREE - KEY_GAP, KEYS_Y = KEYS_END - 4 * KEY_STEP + KEY_GAP, QUICK_Y = KEYS_Y - 22 - QUICK_H }; /* of an upright page */
enum { TURNED_HIGH = 72, TURNED_FREE = 120, TURNED_STEP = TURNED_HIGH + KEY_GAP, TURNED_END = PAGE_W - TURNED_FREE - KEY_GAP, TURNED_Y = TURNED_END - 4 * TURNED_STEP + KEY_GAP, TURNED_QUICK_Y = TURNED_Y - 22 - QUICK_H,
       TURNED_WIDE = (PAGE_H - 2 * KEY_SIDE - 9 * KEY_GAP) / 10 };
typedef struct { int w, h, wide, high, step, y, end, quick; } key_board; /* the page; a key; from row to row; where the letters begin, where the space bar ends, where the quick row begins */
const key_board *layout_board(int turned);
/* What a key does: a sign (above 0), or one of these. */
enum { C_NONE, C_SHIFT = -1, C_PAGE = -2, C_MORE = -3, C_DELETE = -4, C_ENTER = -5, C_WRITE = -6, C_ESC = -7, C_TAB = -8, C_CTRL = -9, C_LEFT = -10, C_DOWN = -11, C_UP = -12, C_RIGHT = -13,
       C_WORD = -20 /* and -21, -22 */ };
enum { KEY_PLAIN, KEY_SPECIAL, KEY_GO, KEY_QUICK, KEY_ON };  /* how it looks; ON: chosen (Ctrl, the word that will be put in) */
typedef struct { box b; int code, look; char label[2 * WORD_ROOM]; } key_spot;
typedef struct { key_spot k[64]; int n, quick, turned; } key_map; /* the quick row comes first: k[0 .. quick - 1] */
enum { PAGE_LETTERS, PAGE_DIGITS, PAGE_SIGNS };

void layout_keys(key_map *, int page, int shift, const char *enter);
typedef struct { int code; const char *label; int on; } quick_key;
void layout_quick(key_map *, const quick_key *, int n);      /* as wide as their labels ask for; words: equally wide, then the signs */
void layout_hand(word_hand *, int turned);                   /* the middles of the letters, and how he lands at the start */
int  layout_at(const key_map *, const word_hand *, int x, int y); /* the key a finger means that landed here, or -1 */
int  layout_held(int code);                                  /* the sign of a letter that is held; 0: none */
int  key_letter(int code);
#endif
