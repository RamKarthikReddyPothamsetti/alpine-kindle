#include "rules.h"
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

long rules_next(const alarm_def *a, long now) {
    time_t base = now;
    struct tm today;
    localtime_r(&base, &today);
    for (int day = 0; day < 8; day++) { /* the next week at most: a daily alarm needs two days, weekdays need four */
        struct tm c = today;
        c.tm_mday += day, c.tm_hour = a->hour, c.tm_min = a->minute, c.tm_sec = 0, c.tm_isdst = -1;
        time_t at = mktime(&c); /* also puts the day of the week right */
        if (at <= now || (a->repeat == REPEAT_WEEKDAYS && (c.tm_wday == 0 || c.tm_wday == 6))) continue;
        return (long)at;
    }
    return 0;
}
void rules_time_text(int hour, int minute, char out[16]) { snprintf(out, 16, "%d:%02d %s", hour % 12 ? hour % 12 : 12, minute, hour < 12 ? "AM" : "PM"); }
void rules_left_text(long seconds, char out[16]) {
    if (seconds < 0) seconds = 0;
    if (seconds >= 60) snprintf(out, 16, "%ld min", (seconds + 59) / 60); else snprintf(out, 16, "0:%02ld", seconds);
}
const char *rules_repeat_text(int repeat) { return repeat == REPEAT_DAILY ? "Every day" : repeat == REPEAT_WEEKDAYS ? "Weekdays" : "Once"; }

static int within(int v, int lo, int hi) { return v < lo ? lo : v > hi ? hi : v; }
int rules_load(clock_state *s, const char *path) {
    char line[100];
    FILE *f = fopen(path, "re");
    int on, hour, minute, repeat, timer;
    long end, left;
    memset(s, 0, sizeof *s);
    s->minutes = 10;
    while (f && fgets(line, sizeof line, f)) {
        if (sscanf(line, "minutes %d", &hour) == 1) s->minutes = within(hour, 1, TIMER_MOST);
        else if (sscanf(line, "timer %d %ld %ld", &timer, &end, &left) == 3 && timer >= TIMER_IDLE && timer <= TIMER_PAUSED) s->timer = timer, s->end = end, s->left = left < 0 ? 0 : left;
        else if (sscanf(line, "alarm %d %d %d %d", &on, &hour, &minute, &repeat) == 4 && s->n < ALARMS)
            s->alarm[s->n++] = (alarm_def){on != 0, within(hour, 0, 23), within(minute, 0, 59), within(repeat, 0, REPEATS - 1)};
    }
    if (f) fclose(f);
    return f != 0;
}
int rules_save(const clock_state *s, const char *path) {
    char new[300];
    snprintf(new, sizeof new, "%s.new", path);
    FILE *f = fopen(new, "we");
    int good = f && fprintf(f, "minutes %d\ntimer %d %ld %ld\n", s->minutes, s->timer, s->end, s->left) > 0;
    for (int i = 0; good && i < s->n; i++) good = fprintf(f, "alarm %d %d %d %d\n", s->alarm[i].on, s->alarm[i].hour, s->alarm[i].minute, s->alarm[i].repeat) > 0;
    if (f) good = good && !fflush(f) && !fsync(fileno(f)), good = !fclose(f) && good;
    return good && !rename(new, path);
}
