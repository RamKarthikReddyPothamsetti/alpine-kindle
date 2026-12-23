/* power.c: the battery saver and the limit for charging. Both are chosen in Settings (SET) and kept in one small file that Settings reads:
 *   saver=0 limit=0 at10=0 can_limit=1
 * The saver: Home keeps still (apps ask ink_saver()), the computer is asked to look in on us seldom, the light is at most half, and the Kindle sleeps after 5 minutes
 * instead of 15. (The Wi-Fi driver of this Kindle, ath6kl_sdio, has no setting that is known to save power.) The limit: charging stops at 80 % and goes on below 75 %. Whatever happens, it can never stay stopped: it is allowed
 * again when he switches the limit off, when the charger is pulled out, before sleep, and when Ink ends. */
#include <fcntl.h>
#include <math.h>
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
    int good = f && fprintf(f, "saver=%d limit=%d at10=%d can_limit=%d\n", p->saver, p->limit, p->at_ten, p->can_limit) > 0;
    if (f) good = good && !fflush(f) && !fsync(fileno(f)), good = !fclose(f) && good;
    if (!good || rename(new, k->set.power_file)) ink_log(k, "the battery settings cannot be kept", "power", 0);
}
static void saves(ink *k) { /* the saver as it is now, in the world */
    char path[200];
    flag_path(k, path);
    if (k->power.saver) close(open(path, O_WRONLY | O_CREAT | O_CLOEXEC, 0644)); else unlink(path);
    if (k->power.saver) hw(k)->light(hw(k)->me, POWER_HALF);
    if (k->share.up) line_rest(&k->share.line, k->power.saver);
}
static void quick(ink *k, int on) { hw(k)->quick(hw(k)->me, on), k->power.quick = on; }
static void allow(ink *k, int on) { if (k->power.can_limit) hw(k)->charge(hw(k)->me, on), k->power.allowed = on; }

void power_open(ink *k) {
    char line[200];
    power *p = &k->power;
    FILE *f = k->set.power_file ? fopen(k->set.power_file, "re") : 0;
    if (f && fgets(line, sizeof line, f)) sscanf(line, "saver=%d limit=%d at10=%d", &p->saver, &p->limit, &p->at_ten);
    if (f) fclose(f);
    p->can_limit = hw(k)->charge(hw(k)->me, -1) >= 0, p->allowed = 1;
    allow(k, 1), quick(k, 0), saves(k), save(k);
}
void power_close(ink *k) { allow(k, 1), quick(k, 0); }
void power_set(ink *k, int what, int value) {
    power *p = &k->power;
    value = value != 0;
    if (what == WIRE_SAVER) p->saver = value, p->again_at_ten = value ? p->again_at_ten : 1, saves(k); /* switched off by hand: not turned on again at once */
    else if (what == WIRE_LIMIT && p->can_limit) { p->limit = value; if (!value) allow(k, 1); }
    else if (what == WIRE_SAVER_AT_TEN) p->at_ten = value;
    else return;
    p->look_at = 0, save(k);
}

/* ---- quick under his finger ---- */
/* A resting Kindle runs at 396 MHz, and the system notices only after 60 to 120 ms of work that 996 are needed: that made the start of every tap and swipe slow
 * (measured: 2.5 times). So the first sign of him switches it. */
void power_touched(ink *k, double now) {
    if (k->power.saver) return;
    if (!k->power.quick) quick(k, 1);
    k->power.quick_until = now + POWER_QUICK_MS;
}

/* ---- once a minute, while there is something to look at ---- */
static int looks(const power *p) { return (p->limit && p->can_limit) || (p->at_ten && !p->saver); }
double power_next(const ink *k) { return fmin(looks(&k->power) ? k->power.look_at : 1e18, k->power.quick ? k->power.quick_until : 1e18); }
void power_turn(ink *k, double now) {
    power *p = &k->power;
    if (p->quick && now >= p->quick_until) quick(k, 0);
    if (!looks(p) || now < p->look_at) return;
    p->look_at = now + POWER_LOOK_MS;
    power_battery b = hw(k)->battery(hw(k)->me);
    if (b.percent > POWER_SAVER_AT + 5 || b.charging) p->again_at_ten = 0;
    if (p->at_ten && !p->saver && !p->again_at_ten && b.percent >= 0 && b.percent <= POWER_SAVER_AT && !b.charging) p->again_at_ten = 1, power_set(k, WIRE_SAVER, 1);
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
double power_idle(const ink *k) { return k->power.saver ? POWER_SAVER_IDLE_MS : POWER_IDLE_MS; }
