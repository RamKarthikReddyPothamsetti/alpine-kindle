/* words.h: what the pen draws on Home here and now: the bar, the date, and rooms with their names when there is no drawing. All draw into a page of w x h. */
#ifndef HOME_WORDS_H
#define HOME_WORDS_H
#include "facts.h"
#include "house.h"
void words_bar(uint8_t *page, int w, const bar_facts *);
void words_date(const house *, uint8_t *page, const char *date, int night);
box  words_hands(house *, int hour, int minute);  /* the true time on the alarm clock; says where, empty: there is none */
box  words_seconds(house *, int second);          /* says where */
void words_rooms(const house *, uint8_t *page);
#endif
