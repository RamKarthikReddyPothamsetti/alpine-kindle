/* facts.h: what the bar and the clock show. Everything that is read from the Kindle for Home is in facts.c. */
#ifndef HOME_FACTS_H
#define HOME_FACTS_H
typedef struct { int battery, charging, wifi, computer; } bar_facts; /* battery in percent; wifi: 0 no network, 1 weak to 3 strong; computer: it is linked */
typedef struct { int notes, asks, answer, file, sand; } room_facts; /* notes: 0 to 3; a question is under way; an answer, a file from the computer that he has not looked at; sand: 0 no timer, 3 just begun to 1 */
typedef struct { char root[200]; int sock, level; double asked; } facts; /* root: "" on the Kindle, a folder in the tests */
void   facts_open(facts *, const char *root);
void   facts_read(facts *, bar_facts *);         /* at most a few small files. home.c asks at most once a second */
void   facts_rooms(const facts *, room_facts *); /* what the rooms of Home show: a few small files, never what stands in them but for the timer */
double facts_steady(const facts *);              /* ms; never jumps */
double facts_clock(const facts *);               /* ms since 1970 */
void   facts_time(double clock, int *hour, int *minute, int *day, int *second, char date[40]); /* here; day: month * 100 + day; date: "Monday 21 December" */
#endif
