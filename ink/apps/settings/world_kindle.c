/* world_kindle.c: the real Kindle. Files of sysfs and /proc; the network's name from wpa_supplicant (as core/world.c asks it). */
#include "world.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/sysinfo.h>
#include <sys/time.h>
#include <sys/un.h>
#include <sys/utsname.h>
#include <time.h>
#include <unistd.h>

#define BATTERY "/sys/class/power_supply/max77696-battery/"
#define POWER_FILE "/root/chalk/power" /* core/power.c keeps it: "saver=0 limit=0 at10=0 can_limit=1" */
#define BATTERY_LOG "/mnt/us/linux/battery.log" /* own-init adds a line every ten minutes: time, percent, state */
static void line(const char *path, char *out, int n) {
    FILE *f = fopen(path, "re");
    if (!f || !fgets(out, n, f)) out[0] = 0;
    if (f) fclose(f);
    out[strcspn(out, "\n")] = 0;
}
static int wpa_asks(int fd, const char *what, char *a, size_t n) {
    struct sockaddr_un to = {.sun_family = AF_UNIX, .sun_path = "/run/wpa_supplicant/wlan0"};
    ssize_t got;
    if (sendto(fd, what, strlen(what), MSG_DONTWAIT, (struct sockaddr *)&to, sizeof to) < 0 || (got = recv(fd, a, n - 1, 0)) <= 0) return 0;
    return a[got] = 0, 1;
}
static void network(world *w) { /* no answer within 30 ms: none */
    struct sockaddr_un own = {.sun_family = AF_UNIX};
    struct timeval most = {0, 30000};
    char a[1024], *at;
    int fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    if (fd < 0) return;
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &most, sizeof most);
    if (!bind(fd, (struct sockaddr *)&own, sizeof(sa_family_t)) && wpa_asks(fd, "STATUS", a, sizeof a) && (at = strstr(a, "\nssid="))) {
        snprintf(w->net, sizeof w->net, "%.*s", (int)strcspn(at + 6, "\n"), at + 6);
        if ((at = strstr(a, "\nip_address="))) snprintf(w->address, sizeof w->address, "%.*s", (int)strcspn(at + 12, "\n"), at + 12);
        if (wpa_asks(fd, "SIGNAL_POLL", a, sizeof a) && !strncmp(a, "RSSI=", 5) && atoi(a + 5) < 0 && atoi(a + 5) > -127) w->dbm = atoi(a + 5);
    }
    close(fd);
}
static void room(const char *path, long *spare, long *all) {
    struct statvfs vs;
    if (!statvfs(path, &vs)) *spare = (long)((unsigned long long)vs.f_bavail * vs.f_frsize >> 20), *all = (long)((unsigned long long)vs.f_blocks * vs.f_frsize >> 20);
}
static int number(const char *path) {
    char s[24];
    line(path, s, sizeof s);
    return atoi(s);
}
void world_read(world *w) {
    char s[48];
    struct sysinfo si;
    struct utsname os;
    struct stat st;
    memset(w, 0, sizeof *w);
    w->battery = w->cycles = -1;
    line(BATTERY "capacity", s, sizeof s);
    if (s[0]) w->battery = atoi(s);
    line(BATTERY "status", s, sizeof s), w->charging = !strcmp(s, "Charging") || !strcmp(s, "Full");
    line(BATTERY "cycle_count", s, sizeof s);
    if (s[0]) w->cycles = atoi(s);
    line(POWER_FILE, s, sizeof s);
    sscanf(s, "saver=%d limit=%d at=%d ultra=%d can_limit=%d", &w->saver, &w->limit, &w->at[0], &w->at[1], &w->can_limit);
    w->holds = number(BATTERY "charge_full"), w->millivolts = number(BATTERY "voltage_now");
    if (number(BATTERY "temp") > 0) w->warm = ((number(BATTERY "temp") - 32) * 10 + 9) / 18; /* the driver counts in Fahrenheit */
    w->model = "Kindle Paperwhite 3 (2015)", w->chip = "NXP i.MX 6SoloLite, 1 core, 1 GHz", w->screen = "6 in, 1072 × 1448, 300 ppi, 16 greys", w->radio = "802.11 b/g/n, 2.4 GHz";
    if (!uname(&os)) snprintf(w->kernel, sizeof w->kernel, "%.*s", (int)strcspn(os.release, "-"), os.release);
    if (!stat("/root/chalk/ink", &st)) strftime(w->built, sizeof w->built, "%e %B %Y, %H:%M", localtime(&st.st_mtime));
    line("/etc/alpine-release", w->alpine, sizeof w->alpine);
    line("/sys/class/net/wlan0/carrier", s, sizeof s);
    if (!strcmp(s, "1")) network(w);
    room("/mnt/us", &w->storage_free, &w->storage_all), room("/", &w->system_free, &w->system_all);
    if (!sysinfo(&si)) w->memory_all = (long)((unsigned long long)si.totalram * si.mem_unit >> 20), w->memory_used = w->memory_all - (long)((unsigned long long)(si.freeram + si.bufferram) * si.mem_unit >> 20), w->up = si.uptime;
    w->now = (long)time(0);
    FILE *f = fopen(BATTERY_LOG, "re");
    long t;
    int p;
    char state[32];
    while (f && fscanf(f, "%ld %d %31s", &t, &p, state) == 3) { /* the ring of the newest: when it is full the oldest go */
        if (p < 0 || p > 100 || t <= w->now - 24 * 3600 || t > w->now) continue;
        if (w->n == WORLD_POINTS) memmove(w->at, w->at + 1, sizeof w->at - sizeof *w->at), memmove(w->percent, w->percent + 1, sizeof w->percent - sizeof *w->percent), w->n--;
        w->when[w->n] = t, w->percent[w->n++] = p;
    }
    if (f) fclose(f);
}
