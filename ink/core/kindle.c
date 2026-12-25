/* kindle.c: Ink on the Kindle. The screen comes from glass/, the fingers from touch/; here are the power button, the memory, the light and the sleep.
 *   ink [trial] [again]      again: said by starter.c when the Ink before this one crashed
 *   trial: started from another shell. The power button, or 15 minutes without a finger or a key, ends it: that shell knows how to sleep. */
#include <fcntl.h>
#include <linux/input.h>
#include <math.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include "../touch/touch_dev.h"
#include "../png/png.h"
#include "ink.h"
#include "world.h"

#define LIGHT "/sys/class/backlight/max77696-bl/brightness"
#define ROOT "/root/chalk"
#define DARK_NOW "/run/own/dark" /* there: dark. The same two files as v1.0, so that its apps follow */
#define DARK_KEPT "/root/desk/dark"
typedef struct { glass_fb screen; touch_dev panel; int key, trial; double finger; } kindle;

static double now(void *me) { (void)me; struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static int power_key(void) {
    for (int i = 0; i < 16; i++) {
        char path[32], name[64] = "";
        snprintf(path, sizeof path, "/dev/input/event%d", i);
        int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd >= 0 && ioctl(fd, EVIOCGNAME(sizeof name - 1), name) >= 0 && strstr(name, "onkey")) return fd;
        if (fd >= 0) close(fd);
    }
    return -1;
}
static int take(void *me, glass_out *out) { return glass_fb_open(&((kindle *)me)->screen, out); }
static void let_go(void *me) {
    kindle *k = me;
    glass_fb_close(&k->screen);
    /* The panel leaves out a place that did not change, so an old app must know the last one, or its first tap can get lost. */
    FILE *f = k->panel.s[0].know_x && k->panel.s[0].know_y ? fopen("/run/own/touch", "we") : 0;
    if (f) fprintf(f, "%d %d\n", k->panel.s[0].x, k->panel.s[0].y), fclose(f);
}
static int waits(void *me, struct pollfd *p, int most) {
    kindle *k = me;
    int n = 0;
    if (n < most) p[n++] = (struct pollfd){k->panel.fd, POLLIN, 0};
    if (n < most && k->key >= 0) p[n++] = (struct pollfd){k->key, POLLIN, 0};
    return n;
}
static int next(void *me, event *e) {
    kindle *k = me;
    struct input_event key;
    while (k->key >= 0 && read(k->key, &key, sizeof key) == sizeof key)
        if (key.type == EV_KEY && key.code == KEY_POWER && key.value == 1) return e->what = k->trial ? EVENT_OVER : EVENT_POWER;
    int got = touch_dev_next(&k->panel, &e->finger);
    if (got == TOUCH_DEV_RAW) k->finger = now(0);
    return e->what = got == TOUCH_DEV_RAW ? EVENT_FINGER : got == TOUCH_DEV_LOST ? EVENT_LOST : got == TOUCH_DEV_GONE ? EVENT_OVER : EVENT_NONE;
}
/* This kernel has no MemAvailable. What it caches of files can be taken back, but files in memory (Shmem: the apps' pages) are counted there, too. */
static long room(void *me) {
    (void)me;
    FILE *f = fopen("/proc/vmstat", "re"); /* not meminfo: that says the same, but takes 16 to 30 ms (it walks through all of the kernel's memory), and he waits for a page just then */
    char line[128];
    long v, all = 0;
    while (f && fgets(line, sizeof line, f)) {
        if (sscanf(line, "nr_free_pages %ld", &v) == 1 || sscanf(line, "nr_file_pages %ld", &v) == 1) all += v; /* the second are the files kept in memory */
        else if (sscanf(line, "nr_shmem %ld", &v) == 1) all -= v;
    }
    if (!f) return 1L << 30;
    fclose(f);
    return all * (sysconf(_SC_PAGESIZE) / 1024);
}
static int degrees(void *me) { (void)me; return glass_fb_degrees(); }
static int awake(void *me) {
    if (((kindle *)me)->trial) return 1;
    char word[32];
    struct stat st;
    world_line("/sys/class/power_supply/max77696-battery/status", word, sizeof word);
    if (!strcmp(word, "Charging") || !strcmp(word, "Full")) return 1;
    world_line("/sys/class/power_supply/max77696-charger/online", word, sizeof word); /* also while the limit keeps the battery from charging: on the cable the kernel refuses to sleep */
    if (word[0] == '1') return 1;
    return !stat("/run/ink/stay", &st) && labs((long)(time(0) - st.st_mtime)) < 120; /* somebody works on it from outside, and touches this file. Until 25 Dec 2026 a connected computer was enough: it never slept at home */
}
static void put(const char *path, const char *word) {
    int fd = open(path, O_WRONLY | O_CLOEXEC);
    if (fd < 0 || write(fd, word, strlen(word)) < 0) perror(path);
    if (fd >= 0) close(fd);
}
static void sleeps(void *me) {
    (void)me;
    char light[32];
    world_line(LIGHT, light, sizeof light);
    put(LIGHT, "0");
    put("/sys/power/state", "mem"); /* comes back when the power button was pressed */
    if (light[0]) put(LIGHT, light);
    if (system("(" ROOT "/address wlan0 WOKE > /dev/null 2>&1 &)")) perror("address"); /* the router may have given our address away meanwhile */
}
static void shot(void *me, const paper *page) {
    (void)me;
    char name[32], path[96];
    time_t t = time(0);
    struct tm local;
    localtime_r(&t, &local);
    strftime(name, sizeof name, "%Y-%m-%d %H.%M.%S", &local);
    snprintf(path, sizeof path, "/mnt/us/screenshots/%s.png", name);
    for (int n = 2; n < 100 && access(path, F_OK) == 0; n++) snprintf(path, sizeof path, "/mnt/us/screenshots/%s %d.png", name, n);
    png_write(path, page->px, page->w, page->h, page->stride);
}

static volatile sig_atomic_t told_to_end;
static void ends(int sig) { (void)sig, told_to_end = 1; }
static void flag(const char *path, int on) { if (!on) unlink(path); else close(open(path, O_WRONLY | O_CREAT | O_CLOEXEC, 0644)); }
static void darken(void *me, int on) { (void)me, flag(DARK_NOW, on), flag(DARK_KEPT, on); }

int main(int argc, char **argv) {
    static kindle k;
    static panel control;
    static ink all;
    int again = 0;
    for (int i = 1; i < argc; i++) again |= !strcmp(argv[i], "again"), k.trial |= !strcmp(argv[i], "trial");
    k.finger = now(0);
    setpriority(PRIO_PROCESS, 0, -10); /* there is one processor, and an app that paints must not hold up the page that Ink is showing. Whatever Ink starts goes back to 0 or lower */
    mkdir("/run/ink", 0700), mkdir(ROOT "/places", 0700), mkdir(ROOT "/line", 0700);
    if (touch_dev_open(&k.panel, 0, WIRE_W, WIRE_H) < 0) { fprintf(stderr, "ink: no touch panel\n"); return 1; }
    k.key = power_key();
    settings s = {.socket = WIRE_SOCKET, .apps = ROOT "/apps.txt", .places = ROOT "/places", .old_turned = "/run/own/turned", .old_dark = DARK_NOW, .old_shown = "/run/own/shown", .words = ROOT "/words", .clip = "/run/ink/clip", .line = ROOT "/line", .files = "/mnt/us/documents", .near = {ROOT "/near/front", "/mnt/us/linux/web-near.img", "/root/.web-near"}, .home = "home", .ring_file = ROOT "/ring", .power_file = ROOT "/power", .hw = power_world_kindle(), .again = again, .dark = !access(DARK_NOW, F_OK), .darken = darken, .log = fopen("/tmp/ink.log", "ae")};
    setenv("TZ", "IST-5:30", 0), tzset(); /* its clock runs on world time */
    if (kit_open(getenv("INK_FONTS") ? getenv("INK_FONTS") : ROOT "/fonts")) fprintf(stderr, "ink: no fonts\n");
    control.w = world_of_kindle(), control.w.no_power = s.no_power = k.trial, s.sheets[0] = panel_sheet(&control);
    if (s.log) setvbuf(s.log, 0, _IOLBF, 0);
    host h = {&k, take, let_go, waits, next, now, room, degrees, awake, sleeps, shot};
    if (ink_open(&all, &h, &s)) { fprintf(stderr, "ink: no screen or no socket\n"); return 1; }
    int code;
    signal(SIGTERM, ends);
    while ((code = ink_turn(&all)) < 0) if (told_to_end || (k.trial && now(0) - fmax(k.finger, all.typing.typed) > POWER_IDLE_MS * (all.old ? 24 : 3))) { code = 0; break; }
    ink_close(&all);
    return code == 13 ? 1 : code; /* 13 means "give this system up": only starter.c may say that */
}
