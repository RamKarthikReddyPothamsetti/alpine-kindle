/* power_kindle.c: the world of power.h on the Kindle. Files of sysfs only. The light is that of world.c (the same files, the same steps). */
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include "ink.h"
#include "world.h"

#define BATTERY "/sys/class/power_supply/max77696-battery/"
#define CHARGER "/sys/class/power_supply/max77696-charger/online"
#define ALLOW "/sys/devices/system/wario_charger/wario_charger0/allow_charging" /* 1 charges, 0 does not: the same switch the original software uses */
#define LIGHT "/sys/class/backlight/max77696-bl/brightness"
#define LIGHT_KEPT "/mnt/us/linux/light"
#define SPEED "/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor"
#define HALF 1024 /* level 5 of 10 in world.c */

static int put(const char *path, const char *text) {
    int fd = open(path, O_WRONLY | O_CLOEXEC), n = (int)strlen(text), good = fd >= 0 && write(fd, text, (size_t)n) == n;
    if (fd >= 0) close(fd);
    return good;
}
static int number(const char *path) { char s[32]; world_line(path, s, sizeof s); return s[0] ? atoi(s) : -1; }
static double wall(void *me) { (void)me; return (double)time(0); }
static power_battery battery(void *me) {
    char word[32];
    (void)me;
    world_line(BATTERY "status", word, sizeof word);
    return (power_battery){number(BATTERY "capacity"), !strcmp(word, "Charging"), number(CHARGER) == 1};
}
static int charge(void *me, int allow) {
    (void)me;
    if (access(ALLOW, F_OK)) return -1;
    if (allow >= 0) put(ALLOW, allow ? "1" : "0");
    return number(ALLOW) == 1;
}
/* Both clocks of the chip have a wake-up alarm; it is not known which one the kernel wakes the Kindle by, so both get it (they are one chip). Always cleared first. */
static void wake(void *me, long when) {
    char path[48], text[24];
    (void)me;
    snprintf(text, sizeof text, "%ld", when);
    for (int i = 1; i >= 0; i--) {
        snprintf(path, sizeof path, "/sys/class/rtc/rtc%d/wakealarm", i);
        put(path, "0");
        if (when) put(path, text);
    }
}
typedef struct { int was; } shine; /* the light as it was before it went up for a ring, -1: it is not up */
static void light(void *me, int what) {
    shine *s = me;
    int now = number(LIGHT);
    if (what == POWER_SHINE && s->was < 0) s->was = now, put(LIGHT, "4095");
    else if (what == POWER_BACK && s->was >= 0) { char level[16]; snprintf(level, sizeof level, "%d", s->was); put(LIGHT, level), s->was = -1; }
    else if (what == POWER_DARK) { if (s->was >= 0) s->was = 0; else put(LIGHT, "0"); } /* LIGHT_KEPT still says how he had it, and what he does in the panel stands there, too */
    else if (what == POWER_LIT) {
        const int his = number(LIGHT_KEPT);
        char level[16];
        if ((s->was >= 0 ? s->was : now) != 0 || his <= 0) return;
        if (s->was >= 0) s->was = his; else snprintf(level, sizeof level, "%d", his), put(LIGHT, level);
    } else if (what == POWER_HALF) {
        int at = s->was >= 0 ? s->was : now;
        if (at <= HALF) return;
        put(LIGHT_KEPT, "1024\n");
        if (s->was >= 0) s->was = HALF; else put(LIGHT, "1024");
    }
}
static void quick(void *me, int on) { (void)me, put(SPEED, on > 0 ? "performance" : on < 0 ? "powersave" : "ondemand"); }
static int wifi(void *me, int on) { /* without the Wi-Fi tailscaled only wakes the processor for nothing: it stands still until the Wi-Fi is back */
    (void)me;
    if (on >= 0) { world_wifi(on); if (system(on ? "pkill -CONT tailscaled" : "pkill -STOP tailscaled") < 0) fprintf(stderr, "ink: no pkill\n"); }
    return world_wifi_on();
}
power_world power_world_kindle(void) {
    static shine up = {-1};
    return (power_world){&up, wall, battery, charge, wake, light, quick, wifi};
}
