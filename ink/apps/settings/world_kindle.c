/* world_kindle.c: the real Kindle. Files of sysfs and /proc; the network's name from wpa_supplicant (as core/world.c asks it). */
#include "world.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/statvfs.h>
#include <sys/sysinfo.h>
#include <sys/time.h>
#include <sys/un.h>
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
static void network(char *out, int n) { /* none within 30 ms: none */
    struct sockaddr_un to = {.sun_family = AF_UNIX, .sun_path = "/run/wpa_supplicant/wlan0"};
    struct timeval most = {0, 30000};
    char a[1024], *at;
    ssize_t got;
    int fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    out[0] = 0;
    if (fd < 0) return;
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &most, sizeof most);
    if (!bind(fd, (struct sockaddr *)&to, sizeof(sa_family_t)) && sendto(fd, "STATUS", 6, MSG_DONTWAIT, (struct sockaddr *)&to, sizeof to) == 6 && (got = recv(fd, a, sizeof a - 1, 0)) > 0) {
        a[got] = 0;
        if ((at = strstr(a, "\nssid="))) snprintf(out, (size_t)n, "%.*s", (int)strcspn(at + 6, "\n"), at + 6);
    }
    close(fd);
}
void world_read(world *w) {
    char s[48];
    struct statvfs vs;
    struct sysinfo si;
    memset(w, 0, sizeof *w);
    w->battery = w->cycles = -1;
    line(BATTERY "capacity", s, sizeof s);
    if (s[0]) w->battery = atoi(s);
    line(BATTERY "status", s, sizeof s), w->charging = !strcmp(s, "Charging") || !strcmp(s, "Full");
    line(BATTERY "cycle_count", s, sizeof s);
    if (s[0]) w->cycles = atoi(s);
    line(POWER_FILE, s, sizeof s);
    sscanf(s, "saver=%d limit=%d at10=%d can_limit=%d", &w->saver, &w->limit, &w->at_ten, &w->can_limit);
    line("/etc/alpine-release", w->alpine, sizeof w->alpine);
    line("/sys/class/net/wlan0/carrier", s, sizeof s);
    if (!strcmp(s, "1")) network(w->net, sizeof w->net);
    if (!statvfs("/mnt/us", &vs)) w->storage_free = (long)((unsigned long long)vs.f_bavail * vs.f_frsize >> 20), w->storage_all = (long)((unsigned long long)vs.f_blocks * vs.f_frsize >> 20);
    if (!sysinfo(&si)) w->memory_all = (long)((unsigned long long)si.totalram * si.mem_unit >> 20), w->memory_used = w->memory_all - (long)((unsigned long long)(si.freeram + si.bufferram) * si.mem_unit >> 20), w->up = si.uptime;
    w->now = (long)time(0);
    FILE *f = fopen(BATTERY_LOG, "re");
    long t;
    int p;
    char state[32];
    while (f && fscanf(f, "%ld %d %31s", &t, &p, state) == 3) { /* the ring of the newest: when it is full the oldest go */
        if (p < 0 || p > 100 || t <= w->now - 24 * 3600 || t > w->now) continue;
        if (w->n == WORLD_POINTS) memmove(w->at, w->at + 1, sizeof w->at - sizeof *w->at), memmove(w->percent, w->percent + 1, sizeof w->percent - sizeof *w->percent), w->n--;
        w->at[w->n] = t, w->percent[w->n++] = p;
    }
    if (f) fclose(f);
}
