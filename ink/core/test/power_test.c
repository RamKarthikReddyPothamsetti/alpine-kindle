/* The rules of power.c and ring.c without a screen: the saver, the limit for charging, the alarm that wakes the Kindle, what is due. Files in a temporary folder
 * stand for the world (power_pretend.c). Prints "N checks, M failed". */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "../ink.h"

static int checks, failed;
static void check(int good, const char *what) { checks++; if (!good) failed++, printf("FAILED: %s\n", what); }
static char dir[200];
static void put(const char *name, const char *text) { char p[300]; snprintf(p, sizeof p, "%s/%s", dir, name); FILE *f = fopen(p, "w"); if (f) fputs(text, f), fclose(f); }
static void drop(const char *name) { char p[300]; snprintf(p, sizeof p, "%s/%s", dir, name); unlink(p); }
static int has(const char *name) { char p[300]; snprintf(p, sizeof p, "%s/%s", dir, name); return !access(p, F_OK); }
static char *said(const char *name) { static char b[4][200]; static int n; char p[300]; char *s = b[n++ & 3]; snprintf(p, sizeof p, "%s/%s", dir, name); FILE *f = fopen(p, "r"); s[0] = 0; if (f) { size_t r = fread(s, 1, 199, f); s[r] = 0; fclose(f); } s[strcspn(s, "\n")] = 0; return s; }
static const char *file(void) { return said("power"); }
static const char *lights(void) { /* all that was asked of the light since the last look, in one line */
    static char b[200];
    char p[300];
    snprintf(p, sizeof p, "%s/light", dir);
    FILE *f = fopen(p, "r");
    b[f ? fread(b, 1, 199, f) : 0] = 0;
    if (f) fclose(f);
    for (char *c = b; *c; c++) if (*c == '\n') *c = ' ';
    unlink(p);
    return b;
}

static void open_ink(ink *k) {
    char sock[300], pf[300], rf[300];
    memset(k, 0, sizeof *k);
    snprintf(sock, sizeof sock, "%s/socket", dir), snprintf(pf, sizeof pf, "%s/power", dir), snprintf(rf, sizeof rf, "%s/ring", dir);
    static char s1[300], s2[300], s3[300];
    snprintf(s1, sizeof s1, "%s", sock), snprintf(s2, sizeof s2, "%s", pf), snprintf(s3, sizeof s3, "%s", rf);
    k->set.socket = s1, k->set.power_file = s2, k->set.ring_file = s3, k->set.hw = power_world_pretend(dir);
    k->front = -1;
    power_open(k), ring_open(k);
}

int main(void) {
    static ink k;
    char tmpl[] = "/tmp/power-test-XXXXXX";
    if (!mkdtemp(tmpl)) return 2;
    snprintf(dir, sizeof dir, "%s", tmpl);
    open_ink(&k);
    check(!strcmp(file(), "saver=0 limit=0 at=20 ultra=10 can_limit=1 wifi=0") && !strcmp(said("charge"), "1") && !has("saver"), "a new Ink: no saver yet, normal starts at 20 %, ultra at 10 %, charging allowed, the file is there for Settings");
    put("power", "saver=1 limit=0 at10=1 can_limit=1"), open_ink(&k);
    check(!strcmp(file(), "saver=1 limit=0 at=20 ultra=10 can_limit=1 wifi=0"), "the file of the version before: what it says stays, the rest is as new");
    put("power", "saver=9 limit=0 at=-3 ultra=900 can_limit=1 wifi=5"), open_ink(&k);
    check(!strcmp(file(), "saver=0 limit=0 at=20 ultra=10 can_limit=1 wifi=0"), "nonsense in the file is not believed");
    power_set(&k, WIRE_SAVER_AT, 0), power_set(&k, WIRE_ULTRA_AT, 0);
    check(power_next(&k) > 1e17 && power_idle(&k) == POWER_IDLE_MS, "nothing to look at, 15 minutes");

    /* the saver */
    lights(), power_set(&k, WIRE_SAVER, 1);
    check(!strcmp(file(), "saver=1 limit=0 at=0 ultra=0 can_limit=1 wifi=0") && has("saver") && !strcmp(lights(), "lit half "), "the saver: written, a sign for other programs, the light at most half");
    check(power_idle(&k) == POWER_SAVER_IDLE_MS, "the saver sleeps after 5 minutes");
    open_ink(&k);
    check(k.power.saver == 1 && has("saver"), "after a restart the saver is still on, and its sign is there");
    power_set(&k, WIRE_SAVER, 0);
    check(!has("saver") && power_idle(&k) == POWER_IDLE_MS && !strncmp(file(), "saver=0", 7), "off again: the sign is gone, 15 minutes");
    power_set(&k, 99, 1);
    check(!strcmp(file(), "saver=0 limit=0 at=0 ultra=0 can_limit=1 wifi=0"), "a setting that does not exist changes nothing");

    /* quick under his finger */
    check(!strcmp(said("quick"), "0"), "nobody touches it: the system chooses the speed");
    power_touched(&k, 5000);
    check(!strcmp(said("quick"), "1") && power_next(&k) == 5000 + POWER_QUICK_MS, "a finger: full speed at once");
    power_touched(&k, 6000), power_turn(&k, 7500);
    check(!strcmp(said("quick"), "1"), "he goes on: it stays quick");
    power_turn(&k, 6000 + POWER_QUICK_MS);
    check(!strcmp(said("quick"), "0") && power_next(&k) > 1e17, "he rests: the system chooses again");
    power_touched(&k, 9000), power_sleeps(&k);
    check(!strcmp(said("quick"), "0"), "before sleep, too");
    power_touched(&k, 10000), power_close(&k);
    check(!strcmp(said("quick"), "0"), "and when Ink ends");
    power_touched(&k, 11000), open_ink(&k);
    check(!strcmp(said("quick"), "0"), "a new Ink puts it right after one that died");
    power_set(&k, WIRE_SAVER, 1), power_touched(&k, 12000);
    check(!strcmp(said("quick"), "0"), "the saver saves it");
    power_set(&k, WIRE_SAVER, 0);

    /* ultra */
    lights(), power_set(&k, WIRE_SAVER, 2);
    check(!strcmp(said("saver"), "2") && !strcmp(lights(), "dark ") && !strcmp(said("wifi"), "0") && !strcmp(said("quick"), "-1") && power_idle(&k) == POWER_ULTRA_IDLE_MS, "ultra: its sign, light out, Wi-Fi off, slow, sleep after 2 minutes");
    check(!strcmp(file(), "saver=2 limit=0 at=0 ultra=0 can_limit=1 wifi=1"), "the file remembers that the Wi-Fi was on");
    power_touched(&k, 13000);
    check(!strcmp(said("quick"), "-1"), "it stays slow under his finger");
    check(power_bars(&k, "video") && power_bars(&k, "illusions") && power_bars(&k, "web") && power_bars(&k, "sonnet"), "ultra bars what needs the Wi-Fi or only moves");
    check(!power_bars(&k, "books") && !power_bars(&k, "notes") && !power_bars(&k, "chess") && !power_bars(&k, "wifi") && !power_bars(&k, "home") && !power_bars(&k, "settings"), "and nothing else");
    put("wifi", "1"), check(!power_bars(&k, "web") && !power_bars(&k, "sonnet") && power_bars(&k, "video"), "he switched the Wi-Fi on by hand: Web and Claude are of use again"), put("wifi", "0");
    put("wifi", "1"), open_ink(&k);
    check(k.power.saver == 2 && !strcmp(said("wifi"), "1"), "he switched the Wi-Fi on in the middle of ultra: a restart leaves it on");
    put("wifi", "0"), lights(), power_set(&k, WIRE_SAVER, 1);
    check(!strcmp(said("saver"), "1") && !strcmp(lights(), "lit half ") && !strcmp(said("wifi"), "1") && !strcmp(said("quick"), "0"), "from ultra to normal: light and Wi-Fi are back, the light at most half");
    check(!power_bars(&k, "video") && !power_bars(&k, "web"), "normal bars nothing");
    power_set(&k, WIRE_SAVER, 0), put("wifi", "0"), power_set(&k, WIRE_SAVER, 2), power_set(&k, WIRE_SAVER, 0);
    check(!strcmp(said("wifi"), "0"), "the Wi-Fi was off before ultra: it stays off after it");
    put("wifi", "1"), power_set(&k, WIRE_SAVER, 2), power_close(&k);
    check(!strcmp(said("quick"), "0"), "when Ink ends the system chooses the speed");
    open_ink(&k), power_set(&k, WIRE_SAVER, 7);
    check(k.power.saver == 2, "more than ultra there is not");
    power_set(&k, WIRE_SAVER, 0);
    check(!strcmp(said("wifi"), "1") && !has("saver"), "ultra survives a restart and still gives the Wi-Fi back");

    /* they start by themselves */
    power_set(&k, WIRE_SAVER_AT, 30), power_set(&k, WIRE_ULTRA_AT, 15);
    check(!strcmp(file(), "saver=0 limit=0 at=30 ultra=15 can_limit=1 wifi=0") && power_next(&k) < 1e17, "his own numbers are kept, and now it looks once a minute");
    double t = 0;
#define NOW(battery) (put("battery", battery), power_turn(&k, t += 61000), k.power.saver)
    check(NOW("31 0 0") == 0, "at 31 % nothing happens");
    check(NOW("30 1 1") == 0, "at 30 % on the charger nothing happens");
    put("battery", "30 0 0"), power_turn(&k, t + 500);
    check(!k.power.saver, "it looks only once a minute");
    check(NOW("30 0 0") == 1 && has("saver"), "at 30 % normal starts");
    check(NOW("16 0 0") == 1 && NOW("15 0 0") == 2, "at 15 % ultra starts");
    check(NOW("15 1 1") == 2 && NOW("35 1 1") == 2, "on the charger it goes on while the battery is low");
    check(NOW("36 1 1") == 0 && !strcmp(said("wifi"), "1"), "and ends by itself 5 % above the higher number, the Wi-Fi is back");
    check(NOW("29 0 0") == 1, "the next time it starts again");
    power_set(&k, WIRE_SAVER, 0);
    check(NOW("28 0 0") == 0, "he switched it off: it does not come again at once");
    check(NOW("15 0 0") == 2, "but ultra still comes at its own number");
    power_set(&k, WIRE_SAVER, 1);
    check(NOW("14 0 0") == 1, "from ultra back to normal by hand: ultra does not come again at once");
    check(NOW("40 0 0") == 1 && NOW("60 1 1") == 1, "what he switched on by hand does not end by itself");
    power_set(&k, WIRE_SAVER, 0);
    check(NOW("60 0 0") == 0 && NOW("14 0 0") == 2, "a fuller battery in between: everything starts by itself again");
    power_set(&k, WIRE_SAVER, 0), power_set(&k, WIRE_ULTRA_AT, 0);
    check(NOW("3 0 0") == 1, "ultra never: at 3 % only normal");
    power_set(&k, WIRE_SAVER, 0), power_set(&k, WIRE_SAVER_AT, 0);
    check(NOW("2 0 0") == 0 && power_next(&k) > 1e17, "both never: nothing starts, nothing to look at");
    check(NOW("-1 0 0") == 0, "no reading of the battery: nothing starts");
    power_set(&k, WIRE_SAVER_AT, 700), power_set(&k, WIRE_ULTRA_AT, -4);
    check(k.power.at == POWER_AT_MOST && k.power.ultra_at == 0, "no number above 50 or below 0");
    power_set(&k, WIRE_SAVER_AT, 0);

    /* the limit */
    put("battery", "70 1 1"), power_set(&k, WIRE_LIMIT, 1), power_turn(&k, 1000000);
    check(!strcmp(said("charge"), "1") && !strcmp(file(), "saver=0 limit=1 at=0 ultra=0 can_limit=1 wifi=0"), "limit on at 70 %: it charges");
    put("battery", "79 1 1"), power_turn(&k, 1061000);
    check(!strcmp(said("charge"), "1"), "79 %: still charging");
    put("battery", "80 1 1"), power_turn(&k, 1122000);
    check(!strcmp(said("charge"), "0"), "80 %: stopped");
    put("battery", "78 0 1"), power_turn(&k, 1183000);
    check(!strcmp(said("charge"), "0"), "78 %: stays stopped (between 75 and 80)");
    put("battery", "74 0 1"), power_turn(&k, 1244000);
    check(!strcmp(said("charge"), "1"), "74 %: charging again");
    put("battery", "81 1 1"), power_turn(&k, 1305000), put("battery", "81 0 0"), power_turn(&k, 1366000);
    check(!strcmp(said("charge"), "1"), "the charger is pulled out: allowed again, so that the next time it charges");
    put("battery", "85 1 1"), power_turn(&k, 1427000);
    check(!strcmp(said("charge"), "0"), "stopped once more at 85 %");
    power_set(&k, WIRE_LIMIT, 0);
    check(!strcmp(said("charge"), "1") && !strcmp(file(), "saver=0 limit=0 at=0 ultra=0 can_limit=1 wifi=0"), "the switch is turned off: charging is allowed at once");
    put("battery", "-1 1 1"), power_set(&k, WIRE_LIMIT, 1), power_turn(&k, 1500000);
    check(!strcmp(said("charge"), "1"), "no reading of the battery: it charges");
    put("battery", "90 1 1"), power_turn(&k, 1560000);
    check(!strcmp(said("charge"), "0"), "stopped at 90 %");
    power_sleeps(&k);
    check(!strcmp(said("charge"), "1"), "before sleep it is allowed again: a sleeping Kindle can never be stuck empty");
    power_set(&k, WIRE_LIMIT, 1), put("battery", "90 1 1"), power_turn(&k, 1700000);
    check(!strcmp(said("charge"), "0"), "stopped again");
    power_close(&k);
    check(!strcmp(said("charge"), "1"), "when Ink ends it is allowed again");
    open_ink(&k);
    check(!strcmp(said("charge"), "1") && k.power.limit == 1, "a new Ink starts with charging allowed, and the limit still on");
    power_set(&k, WIRE_LIMIT, 0);

    /* a Kindle that cannot stop charging */
    put("no-charge-switch", "");
    open_ink(&k);
    check(!k.power.can_limit && !strcmp(file(), "saver=0 limit=0 at=0 ultra=0 can_limit=0 wifi=0"), "no switch for charging: the file says so, for Settings");
    power_set(&k, WIRE_LIMIT, 1), put("battery", "99 1 1"), power_turn(&k, 2000000);
    check(!k.power.limit && power_next(&k) > 1e17, "and the limit cannot be turned on");
    drop("no-charge-switch");
    open_ink(&k);

    /* what is due: the alarm that wakes the Kindle */
    k.apps[0] = (app){.state = OPEN, .name = "clock"}, k.apps[1] = (app){.state = OPEN, .name = "other"};
    double wall = k.set.hw.wall(k.set.hw.me);
    check(ring_first(&k) == 0, "nothing is due");
    ring_hears(&k, 0, 0, 1, (long)wall + 3600, "Alarm");
    ring_hears(&k, 0, 0, 2, (long)wall + 600, "Timer\tfinished\nalmost");
    ring_hears(&k, 1, 0, 1, (long)wall + 7200, "Other");
    check(k.ring.n == 3 && ring_first(&k) == (long)wall + 600, "three are kept; the first one is the one for the alarm");
    check(!strchr(k.ring.one[1].text, '\t') && !strchr(k.ring.one[1].text, '\n'), "no line break or tab gets into the file");
    ring_hears(&k, 0, 0, 2, (long)wall + 5000, "Timer finished");
    check(k.ring.n == 3 && ring_first(&k) == (long)wall + 3600, "the same id again replaces it");
    ring_hears(&k, 0, 1, 1, 0, "");
    check(k.ring.n == 2 && ring_first(&k) == (long)wall + 5000, "forgotten, and the same id of another app stays");
    power_sleeps(&k);
    char want[32];
    snprintf(want, sizeof want, "%ld", (long)wall + 5000);
    check(!strcmp(said("wake"), want), "before sleep the wake-up alarm is the first thing that is due");
    power_woke(&k);
    check(!strcmp(said("wake"), "0"), "after it the alarm is cleared");
    open_ink(&k);
    check(k.ring.n == 2 && k.ring.one[0].when == (long)wall + 5000 && !strcmp(k.ring.one[0].app, "clock") && !strcmp(k.ring.one[0].text, "Timer finished"), "what is due survives a restart, with its words");
    for (int i = 0; i < RING_MOST + 3; i++) ring_hears(&k, 1, 0, 100 + i, (long)wall + 100, "x");
    check(k.ring.n == RING_MOST, "no more than there is room for");
    put("ring", "garbage\n12\t3\n0\t1\tclock\tnull time\n-5\t1\tclock\tx\n99999\t4\tclock\tfine\n");
    open_ink(&k);
    check(k.ring.n == 1 && k.ring.one[0].id == 4, "lines of the file that make no sense are left out");

    snprintf(tmpl, sizeof tmpl, "rm -rf %s", dir);
    if (system(tmpl)) {}
    printf("%d checks, %d failed\n", checks, failed);
    return failed != 0;
}
