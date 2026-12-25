/* facts.h: what the bar and the clock show. Everything that is read from the Kindle for Home is in facts.c. */
#ifndef HOME_FACTS_H
#define HOME_FACTS_H
typedef struct { int battery, charging, wifi, computer; } bar_facts; /* battery in percent; wifi: 0 no network, 1 weak to 3 strong; computer: it is linked */
typedef struct { char root[200]; int sock, level; double asked; } facts; /* root: "" on the Kindle, a folder in the tests */
void   facts_open(facts *, const char *root);
void   facts_read(facts *, bar_facts *);         /* at most a few small files. home.c asks at most once a second */
double facts_steady(const facts *);              /* ms; never jumps */
double facts_clock(const facts *);               /* ms since 1970 */
void   facts_time(double clock, int *hour, int *minute, int *day, int *second, char date[40]); /* here; day: month * 100 + day; date: "Monday 21 December" */
#endif
