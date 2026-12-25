/* world.c: what the Control Panel shows and switches, on the Kindle. */
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>
#include "world.h"
#include "power.h"

#define BATTERY "/sys/class/power_supply/max77696-battery/"
#define LIGHT "/sys/class/backlight/max77696-bl/brightness"
#define LIGHT_KEPT "/mnt/us/linux/light"       /* own-init sets it from here at the next start */
#define WIFI_OFF "/mnt/us/linux/wifi.off"      /* the same for the Wi-Fi */
int world_wifi_on(void) { return access(WIFI_OFF, F_OK) != 0; }
#define LINK "/run/own/mac-link"
enum { LINK_S = 15 };                   /* the file is kept up to date while the line has a computer, and it counts for so many seconds more */
#define WPA "PATH=/sbin:/usr/sbin:/bin:/usr/bin wpa_cli -p /run/wpa_supplicant -i wlan0 "

void world_line(const char *path, char *out, int n) {
    FILE *f = fopen(path, "re");
    if (!f || !fgets(out, n, f)) out[0] = 0;
    if (f) fclose(f);
    out[strcspn(out, "\n")] = 0;
}
static int number(const char *path) { char s[32]; world_line(path, s, sizeof s); return atoi(s); }
/* sysfs takes no rename, so this writes straight into the file. */
static void put(const char *path, int v) { FILE *f = fopen(path, "we"); if (f) fprintf(f, "%d\n", v), fclose(f); }

/* The network's name and its strength, from wpa_supplicant itself (1 to 4 ms each; the driver tells its strength nowhere else). Without an answer within 30 ms: none. */
static int wpa_asks(int fd, const char *what, char *a, size_t n) {
    struct sockaddr_un to = {.sun_family = AF_UNIX, .sun_path = "/run/wpa_supplicant/wlan0"};
    ssize_t got;
    if (sendto(fd, what, strlen(what), MSG_DONTWAIT, (struct sockaddr *)&to, sizeof to) < 0 || (got = recv(fd, a, n - 1, 0)) <= 0) return 0;
    return a[got] = 0, 1;
}
static void network(char *out, int n, int *dbm) {
    struct sockaddr_un own = {.sun_family = AF_UNIX};
    struct timeval most = {0, 30000};
    char a[1024], *at;
    int fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    out[0] = 0, *dbm = 0;
    if (fd < 0) return;
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &most, sizeof most);
    if (!bind(fd, (struct sockaddr *)&own, sizeof(sa_family_t)) && wpa_asks(fd, "STATUS", a, sizeof a) && (at = strstr(a, "\nssid="))) {
        snprintf(out, (size_t)n, "%.*s", (int)strcspn(at + 6, "\n"), at + 6);
        if (wpa_asks(fd, "SIGNAL_POLL", a, sizeof a) && !strncmp(a, "RSSI=", 5) && atoi(a + 5) < 0 && atoi(a + 5) > -127) *dbm = atoi(a + 5);
    }
    close(fd);
}
/* The helper computer touches this file at each beat of the line (line/line.c); older than that: not linked. */
static int linked(void) {
    struct stat st;
    return !stat(LINK, &st) && time(0) >= st.st_mtime && time(0) - st.st_mtime < LINK_S;
}
static void facts(void *me, panel_facts *f) {
    (void)me;
    char word[32];
    time_t t = time(0);
    struct tm tm;
    memset(f, 0, sizeof *f);
    localtime_r(&t, &tm);
    strftime(f->time, sizeof f->time, "%I:%M %p", &tm);
    if (f->time[0] == '0') memmove(f->time, f->time + 1, strlen(f->time));
    strftime(f->date, sizeof f->date, "%a %e %b", &tm);
    f->battery = number(BATTERY "capacity");
    world_line(BATTERY "status", word, sizeof word), f->charging = !strcmp(word, "Charging") || !strcmp(word, "Full"); /* full, and the cable is in */
    f->wifi_on = world_wifi_on();
    world_line("/sys/class/net/wlan0/carrier", word, sizeof word);
    if (f->wifi_on && !strcmp(word, "1")) network(f->net, sizeof f->net, &f->dbm);
    f->computer = linked();
}
/* Even steps for the eye: the light grows with the square of the level, as in v1.0. */
static int bright(int level) { return (level * level * 4095 + 50) / 100; }
static int light(void *me, int level) {
    (void)me;
    if (level > 5 && !access(POWER_SAVER_FLAG, F_OK)) level = 5; /* the battery saver: at most half */
    if (level >= 0 && level <= 10) { put(LIGHT, bright(level)), put(LIGHT_KEPT, bright(level)); return level; }
    int now = number(LIGHT), best = 0;
    for (int i = 1; i < 11; i++) if (abs(bright(i) - now) < abs(bright(best) - now)) best = i;
    return best;
}
void world_wifi(int on) {
    if (on) unlink(WIFI_OFF); else close(open(WIFI_OFF, O_WRONLY | O_CREAT | O_CLOEXEC, 0644));
    if (system(on ? WPA "reconnect >/dev/null 2>&1" : WPA "disconnect >/dev/null 2>&1")) fprintf(stderr, "ink: wpa_cli does not answer\n");
}
static void wifi(void *me, int on) { (void)me, world_wifi(on); }
panel_world world_of_kindle(void) { return (panel_world){0, facts, light, wifi, 0}; }
