/* words.h: everything on Home's two pages that the pen draws here and now: the bar, the date, and the page "More". All draw into a page of HOUSE_W x HOUSE_H. */
#ifndef HOME_WORDS_H
#define HOME_WORDS_H
#include "facts.h"
#include "house.h"
void words_bar(uint8_t *page, const bar_facts *);
void words_date(uint8_t *page, const char *date, int night);
void words_rooms(uint8_t *page);                 /* without house.bin: plain rooms with their names */

/* "More": the drawn ones have a row each, the others share the line at the bottom. */
typedef struct { const char *says, *app; int scene; } more_row;
enum { MORE_ROWS = 7, MORE_BACK = MORE_ROWS };
extern const more_row more_rows[MORE_ROWS];
typedef struct { int n, drawn, row[MORE_ROWS]; } more; /* which of them are on this Kindle, the drawn ones first */
void more_find(more *, const char *list);        /* list: apps.txt. What is not in it, or whose program is missing, has no row */
void more_draw(uint8_t *page, const more *, int squared); /* no squares on the dark look, as today: white lines on black leave the most traces */
int  more_hit(const more *, int x, int y);       /* which of more_rows, MORE_BACK, or -1 */
box  more_box(const more *, int hit);
#endif
