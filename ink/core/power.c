/* power.c: the battery saver and the limit for charging. Both are chosen in Settings (SET) and kept in one small file that Settings reads:
 *   saver=0 limit=0 at=20 ultra=10 can_limit=1 wifi=0
 * The saver, normal: Home keeps still (apps ask ink_saver()), the computer is asked to look in on us seldom, the light is at most half, and the Kindle sleeps after 5
 * minutes instead of 15. Ultra: all of that, and the light is out, the Wi-Fi is off, the processor stays slow, and it sleeps after 2 minutes. Light and Wi-Fi are his at any
 * time, in the Control Panel; with the end of ultra they are again as they were. Either mode starts by itself at so many percent (0: never), and what started by itself
 * ends by itself when the Kindle is charged. (The Wi-Fi driver of this Kindle, ath6kl_sdio, has no setting that is known to save power.)
 * The limit: charging stops at 80 % and goes on below 75 %. Whatever happens, it can never stay stopped: it is allowed again when he switches the limit off, when the
 * charger is pulled out, before sleep, and when Ink ends. */
#include <fcntl.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "ink.h"

static power_world *hw(ink *k) { return &k->set.hw; }
static void flag_path(const ink *k, char out[200]) {
    const char *end = strrchr(k->set.socket, '/');
    snprintf(out, 200, "%.*s/saver", end ? (int)(end - k->set.socket) : 0, k->set.socket);
}
static void save(ink *k) {
    char new[300];
    const power *p = &k->power;
    if (!k->set.power_file) return;
    snprintf(new, sizeof new, "%s.new", k->set.power_file);
    FILE *f = fopen(new, "we");
    int good = f && fprintf(f, "saver=%d limit=%d at=%d ultra=%d can_limit=%d wifi=%d\n", p->saver, p->limit, p->at, p->ultra_at, p->can_limit, p->wifi_back) > 0;
    if (f) good = good && !fflush(f) && !fsync(fileno(f)), good = !fclose(f) && good;
    if (!good || rename(new, k->set.power_file)) ink_log(k, "the battery settings cannot be kept", "power", 0);
}
static void saves(ink *k) { /* the saver as it is now, in the world */
    char path[200];
    power *p = &k->power;
    const power_world *w = hw(k);
    flag_path(k, path);
    if (p->saver) {
        int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
        if (fd >= 0) { if (write(fd, p->saver == POWER_ULTRA ? "2" : "1", 1) != 1) ink_log(k, "the sign of the saver cannot be written", "power", 0); close(fd); }
    } else unlink(path);
    if (p->saver == POWER_ULTRA) {
        w->light(w->me, POWER_DARK);
        if (!p->wifi_back && w->wifi(w->me, -1)) p->wifi_back = 1, w->wifi(w->me, 0);
    } else {
        w->light(w->me, POWER_LIT);
        if (p->saver) w->light(w->me, POWER_HALF);
        if (p->wifi_back) p->wifi_back = 0, w->wifi(w->me, 1);
    }
    if (k->share.up) line_rest(&k->share.line, p->saver != POWER_OFF);
}
int power_bars(ink *k, const char *app) { /* he may switch the Wi-Fi on by hand in the middle of ultra: then Web and Claude are of use again */
    if (k->power.saver != POWER_ULTRA) return 0;
    if (!strcmp(app, "video") || !strcmp(app, "illusions")) return 1;
    return (!strcmp(app, "web") || !strcmp(app, "sonnet")) && !hw(k)->wifi(hw(k)->me, -1);
}
static void puts_away(ink *k) { /* what ultra bars and lies open behind the page ends; it keeps its place among the open apps */
    for (int i = 0; i < APPS; i++) if (i != k->front && k->apps[i].state == OPEN && power_bars(k, k->apps[i].name)) apps_quit(k, i, 1);
}
static int calm(const ink *k) { return k->power.saver == POWER_ULTRA ? -1 : 0; } /* how fast the processor is while he does nothing */
static void quick(ink *k, int on) { hw(k)->quick(hw(k)->me, on), k->power.quick = on; }
static void allow(ink *k, int on) { if (k->power.can_limit) hw(k)->charge(hw(k)->me, on), k->power.allowed = on; }

static int told(const char *line, const char *name, int least, int most, int otherwise) { /* " name=number" in the file */
    const char *at = strstr(line, name);
    int v = at ? atoi(at + strlen(name)) : otherwise;
    return v < least || v > most ? otherwise : v;
}
void power_open(ink *k) {
    char line[200] = " ";
    power *p = &k->power;
    FILE *f = k->set.power_file ? fopen(k->set.power_file, "re") : 0;
    if (f && !fgets(line + 1, sizeof line - 1, f)) line[1] = 0;
    if (f) fclose(f);
    p->saver = told(line, " saver=", 0, POWER_ULTRA, 0), p->limit = told(line, " limit=", 0, 1, 0), p->wifi_back = told(line, " wifi=", 0, 1, 0);
    p->at = told(line, " at=", 0, POWER_AT_MOST, POWER_SAVER_AT), p->ultra_at = told(line, " ultra=", 0, POWER_AT_MOST, POWER_ULTRA_AT);
    p->can_limit = hw(k)->charge(hw(k)->me, -1) >= 0, p->allowed = 1;
    allow(k, 1), quick(k, calm(k)), saves(k), save(k);
}
void power_close(ink *k) { allow(k, 1), quick(k, 0); }
static void mode(ink *k, int saver, int by_itself) {
    k->power.saver = saver, k->power.by_itself = by_itself && saver, quick(k, calm(k)), saves(k), puts_away(k);
}
void power_set(ink *k, int what, int value) {
    power *p = &k->power;
    if (what == WIRE_SAVER) {
        value = value < 0 ? 0 : value > POWER_ULTRA ? POWER_ULTRA : value;
        if (value < p->saver) p->refused = p->saver;
        mode(k, value, 0);
    } else if (what == WIRE_LIMIT && p->can_limit) { p->limit = value != 0; if (!p->limit) allow(k, 1); }
    else if (what == WIRE_SAVER_AT || what == WIRE_ULTRA_AT) *(what == WIRE_SAVER_AT ? &p->at : &p->ultra_at) = value < 0 ? 0 : value > POWER_AT_MOST ? POWER_AT_MOST : value, p->refused = 0;
    else return;
    p->look_at = 0, save(k);
}

/* ---- quick under his finger ---- */
/* A resting Kindle runs at 396 MHz, and the system notices only after 60 to 120 ms of work that 996 are needed: that made the start of every tap and swipe slow
 * (measured: 2.5 times). So the first sign of him switches it. */
void power_touched(ink *k, double now) {
    if (k->power.saver) return;
    if (k->power.quick != 1) quick(k, 1);
    k->power.quick_until = now + POWER_QUICK_MS;
}

/* ---- once a minute, while there is something to look at ---- */
static int looks(const power *p) { return (p->limit && p->can_limit) || p->by_itself || (p->at && p->saver < POWER_NORMAL) || (p->ultra_at && p->saver < POWER_ULTRA); }
double power_next(const ink *k) { return fmin(looks(&k->power) ? k->power.look_at : 1e18, k->power.quick == 1 ? k->power.quick_until : 1e18); }
void power_turn(ink *k, double now) {
    power *p = &k->power;
    if (p->quick == 1 && now >= p->quick_until) quick(k, calm(k));
    if (!looks(p) || now < p->look_at) return;
    p->look_at = now + POWER_LOOK_MS;
    power_battery b = hw(k)->battery(hw(k)->me);
    const int most = p->at > p->ultra_at ? p->at : p->ultra_at, wants = b.percent < 0 || b.charging ? POWER_OFF : b.percent <= p->ultra_at ? POWER_ULTRA : b.percent <= p->at ? POWER_NORMAL : POWER_OFF;
    if (b.charging || b.percent > most + 5) p->refused = 0;
    if (wants > p->saver && wants > p->refused) mode(k, wants, 1), save(k);
    else if (p->by_itself && b.charging && b.percent > most + 5) mode(k, POWER_OFF, 0), save(k);
    if (!p->limit || !p->can_limit) return;
    int want = !b.plugged || b.percent < 0 || b.percent < POWER_GO_BELOW ? 1 : b.percent >= POWER_STOP_AT ? 0 : p->allowed; /* between 75 and 80 it stays as it is */
    if (want != p->allowed) allow(k, want);
}

/* ---- sleep ---- */
void power_sleeps(ink *k) {
    allow(k, 1), quick(k, 0);
    hw(k)->wake(hw(k)->me, ring_first(k));
}
void power_woke(ink *k) { hw(k)->wake(hw(k)->me, 0), k->power.look_at = 0; }
double power_idle(const ink *k) { return k->power.saver == POWER_ULTRA ? POWER_ULTRA_IDLE_MS : k->power.saver ? POWER_SAVER_IDLE_MS : POWER_IDLE_MS; }
