/* facts.c: see facts.h. The same files and rules as the bar of today (desk/shell.h). */
#include "facts.h"
#include "kit.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <dirent.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>

#define BATTERY "/sys/class/power_supply/max77696-battery/"
enum { ZONE_MIN = 330, BEAT_S = 15, ASK_MS = 10000, FIRST_MS = 30 }; /* the Kindle's clock is UTC, he is 5:30 ahead; a beat of the link older than this counts no more */

static void line_of(const facts *f, const char *path, char *out, int n) {
    char at[300];
    snprintf(at, sizeof at, "%s%s", f->root, path);
    FILE *in = fopen(at, "re");
    if (!in || !fgets(out, n, in)) out[0] = 0; /* a network that is down refuses to tell its carrier */
    if (in) fclose(in);
    out[strcspn(out, "\n")] = 0;
}
void facts_open(facts *f, const char *root) { memset(f, 0, sizeof *f), snprintf(f->root, sizeof f->root, "%s", root), f->sock = -1; }

double facts_steady(const facts *f) { (void)f; struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
double facts_clock(const facts *f) { /* the tests set it forward: the file `ahead` holds seconds */
    struct timespec t;
    char ahead[32] = "";
    clock_gettime(CLOCK_REALTIME, &t);
    if (f->root[0]) line_of(f, "/ahead", ahead, sizeof ahead);
    return t.tv_sec * 1e3 + t.tv_nsec / 1e6 + atof(ahead) * 1e3;
}

/* This Wi-Fi driver tells its strength only through wpa_supplicant. It is asked every 10 s and answers in 1 to 4 ms; the answer is read the next time, only
 * the first one is waited for. Without an answer the network counts as strong. */
static void ask(facts *f) {
    struct sockaddr_un to = {.sun_family = AF_UNIX, .sun_path = "/run/wpa_supplicant/wlan0"};
    struct timeval most = {0, FIRST_MS * 1000};
    f->asked = facts_steady(f);
    if (f->sock >= 0) close(f->sock); /* a new one each time: wpa_supplicant may have been started again */
    if ((f->sock = socket(AF_UNIX, SOCK_DGRAM, 0)) < 0) return;
    setsockopt(f->sock, SOL_SOCKET, SO_RCVTIMEO, &most, sizeof most);
    if (bind(f->sock, (struct sockaddr *)&to, sizeof(sa_family_t)) || sendto(f->sock, "SIGNAL_POLL", 11, MSG_DONTWAIT, (struct sockaddr *)&to, sizeof to) < 0) close(f->sock), f->sock = -1;
}
static void hear(facts *f, int wait) {
    char a[1024];
    for (ssize_t n; f->sock >= 0 && (n = recv(f->sock, a, sizeof a - 1, wait ? 0 : MSG_DONTWAIT)) >= 0; wait = 0) {
        a[n] = 0;
        int dbm = strncmp(a, "RSSI=", 5) ? 0 : atoi(a + 5);
        if (dbm < 0 && dbm > -127) f->level = kit_signal(f->level, dbm);
    }
}
static int wifi(facts *f) {
    char word[32];
    line_of(f, "/sys/class/net/wlan0/carrier", word, sizeof word);
    if (strcmp(word, "1")) { if (f->sock >= 0) close(f->sock); f->sock = -1, f->level = 0, f->asked = 0; return 0; }
    if (f->root[0]) { line_of(f, "/dbm", word, sizeof word); if (word[0]) f->level = kit_signal(f->level, atoi(word)); }
    else {
        hear(f, 0);
        if (!f->asked || facts_steady(f) - f->asked >= ASK_MS) { ask(f); if (!f->level) hear(f, 1); }
    }
    return f->level ? f->level : 3;
}
static int computer(const facts *f) { /* the helper on the computer touches this file at each beat */
    char at[300];
    struct stat st;
    double now = facts_clock(f) / 1e3;
    snprintf(at, sizeof at, "%s/run/own/mac-link", f->root);
    return !stat(at, &st) && now >= (double)st.st_mtime && now - (double)st.st_mtime < BEAT_S;
}
void facts_read(facts *f, bar_facts *b) {
    char word[32];
    line_of(f, BATTERY "capacity", word, sizeof word), b->battery = atoi(word) < 0 ? 0 : atoi(word) > 100 ? 100 : atoi(word);
    line_of(f, BATTERY "status", word, sizeof word), b->charging = !strcmp(word, "Charging") || !strcmp(word, "Full"); /* full, and the cable is in */
    b->wifi = wifi(f), b->computer = computer(f);
}

static double changed_at(const facts *f, const char *path, long *size) { /* s; 0: it is not there */
    char at[300];
    struct stat st;
    snprintf(at, sizeof at, "%s%s", f->root, path);
    if (stat(at, &st)) return 0;
    if (size) *size = (long)st.st_size;
#ifdef __APPLE__
    return (double)st.st_mtimespec.tv_sec + (double)st.st_mtimespec.tv_nsec / 1e9;
#else
    return (double)st.st_mtim.tv_sec + (double)st.st_mtim.tv_nsec / 1e9;
#endif
}
/* Ink writes places/NAME each time he leaves an app: what has changed after that he has not seen yet. */
void facts_rooms(const facts *f, room_facts *r) {
    char at[300], line[100];
    long asked = 0, end, left;
    int timer, minutes = 10;
    memset(r, 0, sizeof *r);
    snprintf(at, sizeof at, "%s/mnt/us/notes", f->root);
    DIR *d = opendir(at);
    for (struct dirent *e; d && r->notes < 3 && (e = readdir(d));) r->notes += e->d_name[0] != '.';
    if (d) closedir(d);
    double when = changed_at(f, "/root/chalk/sonnet-own/asked", &asked);
    r->asks = asked > 0, r->answer = when > 0 && !asked && when > changed_at(f, "/root/chalk/places/sonnet", 0);
    r->file = changed_at(f, "/mnt/us/documents", 0) > changed_at(f, "/root/chalk/places/files", 0);
    snprintf(at, sizeof at, "%s/root/chalk/clock", f->root);
    FILE *in = fopen(at, "re");
    while (in && fgets(line, sizeof line, in)) {
        if (sscanf(line, "minutes %d", &minutes) == 1) continue;
        if (sscanf(line, "timer %d %ld %ld", &timer, &end, &left) != 3 || !timer) continue;
        if (timer == 1) left = end - (long)(facts_clock(f) / 1e3); /* it runs; else it was stopped with so much left */
        if (left > 0) r->sand = left * 3 >= minutes * 120L ? 3 : left * 3 >= minutes * 60L ? 2 : 1;
    }
    if (in) fclose(in);
}

void facts_time(double clock, int *hour, int *minute, int *day_of_year, int *second, char out[40]) {
    static const char *const day[7] = {"Thursday", "Friday", "Saturday", "Sunday", "Monday", "Tuesday", "Wednesday"}; /* 1 Jan 1970 was a Thursday */
    static const char *const month[12] = {"January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"};
    time_t local = (time_t)(clock / 1e3) + ZONE_MIN * 60;
    struct tm t;
    gmtime_r(&local, &t);
    *hour = t.tm_hour, *minute = t.tm_min, *day_of_year = (t.tm_mon + 1) * 100 + t.tm_mday, *second = t.tm_sec;
    snprintf(out, 40, "%s %d %s", day[local / 86400 % 7], t.tm_mday, month[t.tm_mon]);
}
