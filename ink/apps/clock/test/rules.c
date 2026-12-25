/* The rules of Clock without Ink: when an alarm rings, how times are written, the file. Prints "N checks, M failed". */
#include "../rules.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

static int checks, failed;
static void check(int good, const char *what) { checks++; if (!good) failed++, printf("FAILED: %s\n", what); }
static long at(int y, int mo, int d, int h, int mi, int s) { struct tm t = {.tm_year = y - 1900, .tm_mon = mo - 1, .tm_mday = d, .tm_hour = h, .tm_min = mi, .tm_sec = s, .tm_isdst = -1}; return (long)mktime(&t); }

int main(void) {
    setenv("TZ", "IST-5:30", 1), tzset(); /* his own: half an hour matters */
    alarm_def once = {1, 6, 30, REPEAT_ONCE}, daily = {1, 6, 30, REPEAT_DAILY}, week = {1, 6, 30, REPEAT_WEEKDAYS};
    check(rules_next(&once, at(2026, 12, 23, 5, 0, 0)) == at(2026, 12, 23, 6, 30, 0), "before its time: today");
    check(rules_next(&once, at(2026, 12, 23, 6, 30, 0)) == at(2026, 12, 24, 6, 30, 0), "at the very second: tomorrow, never now");
    check(rules_next(&once, at(2026, 12, 23, 6, 29, 59)) == at(2026, 12, 23, 6, 30, 0), "a second before: today");
    check(rules_next(&daily, at(2026, 12, 23, 23, 59, 0)) == at(2026, 12, 24, 6, 30, 0), "late in the evening: tomorrow morning");
    check(rules_next(&daily, at(2026, 12, 31, 7, 0, 0)) == at(2027, 1, 1, 6, 30, 0), "over the end of the year");
    check(rules_next(&week, at(2026, 12, 25, 7, 0, 0)) == at(2026, 12, 28, 6, 30, 0), "weekdays: a Friday evening leads to Monday");
    check(rules_next(&week, at(2026, 12, 26, 7, 0, 0)) == at(2026, 12, 28, 6, 30, 0), "weekdays: Saturday leads to Monday");
    check(rules_next(&week, at(2026, 12, 27, 5, 0, 0)) == at(2026, 12, 28, 6, 30, 0), "weekdays: Sunday leads to Monday");
    check(rules_next(&week, at(2026, 12, 23, 5, 0, 0)) == at(2026, 12, 23, 6, 30, 0), "weekdays: a Wednesday morning is today");
    alarm_def midnight = {1, 0, 0, REPEAT_DAILY};
    check(rules_next(&midnight, at(2026, 12, 23, 0, 0, 0)) == at(2026, 12, 24, 0, 0, 0), "midnight");
    char t[16];
    rules_time_text(6, 30, t), check(!strcmp(t, "6:30 AM"), "6:30 AM");
    rules_time_text(0, 5, t), check(!strcmp(t, "12:05 AM"), "just after midnight is 12, not 0");
    rules_time_text(12, 0, t), check(!strcmp(t, "12:00 PM"), "noon");
    rules_time_text(23, 59, t), check(!strcmp(t, "11:59 PM"), "11:59 PM");
    rules_left_text(600, t), check(!strcmp(t, "10:00"), "10 minutes");
    rules_left_text(61, t), check(!strcmp(t, "1:01"), "a minute and a second");
    rules_left_text(59, t), check(!strcmp(t, "0:59"), "less than a minute");
    rules_left_text(99 * 60, t), check(!strcmp(t, "99:00"), "the longest timer");
    rules_watch_text(7499, 0, t), check(!strcmp(t, "0:07"), "a stopwatch never shows more than has gone by");
    rules_watch_text(7499, 1, t), check(!strcmp(t, "0:07.4"), "with its tenth");
    rules_watch_text(3753000, 0, t), check(!strcmp(t, "1:02:33"), "more than an hour");
    rules_watch_text(359999999, 1, t), check(!strcmp(t, "99:59:59"), "the longest it can show");
    clock_state runs = {.watch = TIMER_RUNNING, .since = 1000000, .ran = 2500};
    check(rules_watch_ms(&runs, 1004000) == 6500, "what it had, and what has gone by since");
    check(rules_watch_ms(&runs, 900000) == 0, "the clock was set back: not less than nothing");
    runs.watch = TIMER_PAUSED, check(rules_watch_ms(&runs, 9999999) == 2500, "it stands");
    rules_left_text(-4, t), check(!strcmp(t, "0:00"), "never negative");
    check(!strcmp(rules_repeat_text(REPEAT_ONCE), "Once") && !strcmp(rules_repeat_text(REPEAT_DAILY), "Every day") && !strcmp(rules_repeat_text(REPEAT_WEEKDAYS), "Weekdays"), "the words of the repeats");

    char path[] = "/tmp/clock-rules-XXXXXX";
    int fd = mkstemp(path);
    close(fd);
    clock_state s = {.n = 2, .alarm = {{1, 6, 30, REPEAT_DAILY}, {0, 23, 5, REPEAT_WEEKDAYS}}, .minutes = 25, .timer = TIMER_PAUSED, .end = 0, .left = 321, .watch = TIMER_RUNNING, .since = 1798182000123, .ran = 65432}, r;
    check(rules_save(&s, path) && rules_load(&r, path) && !memcmp(&s, &r, sizeof s), "what is saved is loaded again, exactly");
    FILE *f = fopen(path, "w");
    fputs("minutes 500\ntimer 7 1 1\nwatch 9 5 5\nalarm 1 99 -4 9\nalarm 1 5 5 1\nnonsense\nalarm 1 2\n", f), fclose(f);
    check(rules_load(&r, path) && r.minutes == TIMER_MOST && r.timer == TIMER_IDLE && r.watch == TIMER_IDLE && r.n == 2 && r.alarm[0].hour == 23 && r.alarm[0].minute == 0 && r.alarm[0].repeat == REPEAT_WEEKDAYS && r.alarm[1].hour == 5, "a file that is wrong is made right, lines that make no sense are left out");
    unlink(path);
    check(!rules_load(&r, path) && r.n == 0 && r.minutes == 10 && r.timer == TIMER_IDLE, "no file: no alarms, 10 minutes, no timer");
    clock_state many = {.n = ALARMS};
    f = fopen(path, "w");
    for (int i = 0; i < ALARMS + 3; i++) fprintf(f, "alarm 1 7 %d 0\n", i);
    fclose(f);
    check(rules_load(&many, path) && many.n == ALARMS, "no more alarms than there is room for");
    unlink(path);
    check(!rules_save(&s, "/nonexistent-folder/clock"), "a file that cannot be written says so");
    printf("%d checks, %d failed\n", checks, failed);
    return failed != 0;
}
