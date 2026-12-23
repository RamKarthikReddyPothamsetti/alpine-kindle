/* rules.h: what Clock knows without a screen: when an alarm rings next, how times are written, and the one small file that keeps alarms and timer. */
#ifndef CLOCK_RULES_H
#define CLOCK_RULES_H
enum { ALARMS = 4, TIMER_MOST = 99 };                                   /* minutes of a timer */
enum { REPEAT_ONCE, REPEAT_DAILY, REPEAT_WEEKDAYS, REPEATS };
enum { TIMER_IDLE, TIMER_RUNNING, TIMER_PAUSED };
typedef struct { int on, hour, minute, repeat; } alarm_def;             /* hour 0 to 23 */
typedef struct { int n; alarm_def alarm[ALARMS]; int minutes, timer; long end, left; } clock_state; /* minutes: what Start uses. end: when a running timer is done; left: seconds a paused one has */

long rules_next(const alarm_def *, long now);                           /* the first time after `now` (seconds since 1970, in local time) when it rings; 0: never */
void rules_time_text(int hour, int minute, char out[16]);               /* "6:30 AM", "12:05 AM" */
void rules_left_text(long seconds, char out[16]);                       /* "10 min" while a minute or more is left, then "0:45" */
const char *rules_repeat_text(int repeat);
int  rules_load(clock_state *, const char *path);                       /* what is wrong or missing is made right; 0: there was no file */
int  rules_save(const clock_state *, const char *path);                 /* whole or not at all; 0: it did not work */
#endif
