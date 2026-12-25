/* power_pretend.c: the world of power.h for the tests on the Mac. Files in one folder stand for it; the test writes what the Kindle would show and reads what Ink did:
 *   ahead      seconds the clock is ahead of the real one (default 0)
 *   battery    "percent charging plugged", for example "80 1 1"; default "91 0 0"
 *   charge     1 or 0: what Ink last chose; there from the start unless the file `no-charge-switch` is
 *   wake       the time of the wake-up alarm, 0 or no file: none
 *   quick      1, 0 or -1: the processor at its full speed, as it likes, always slow
 *   wifi       1 or 0: is the Wi-Fi on? No file: it is
 *   light      the words "shine", "back", "half", "dark", "lit": every call, one after the other */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include "power.h"

typedef struct { char dir[200]; } pretend;
static void path(const pretend *w, const char *name, char out[300]) { snprintf(out, 300, "%s/%s", w->dir, name); }
static long read_number(const pretend *w, const char *name, long otherwise) {
    char p[300];
    path(w, name, p);
    FILE *f = fopen(p, "r");
    long v = otherwise;
    if (f && fscanf(f, "%ld", &v) != 1) v = otherwise;
    if (f) fclose(f);
    return v;
}
static void write_text(const pretend *w, const char *name, const char *how, const char *text) { char p[300]; path(w, name, p); FILE *f = fopen(p, how); if (f) fputs(text, f), fclose(f); }
static double wall(void *me) { return (double)time(0) + (double)read_number(me, "ahead", 0); }
static power_battery battery(void *me) {
    char p[300];
    path(me, "battery", p);
    FILE *f = fopen(p, "r");
    power_battery b = {91, 0, 0};
    if (f && fscanf(f, "%d %d %d", &b.percent, &b.charging, &b.plugged) != 3) b = (power_battery){91, 0, 0};
    if (f) fclose(f);
    return b;
}
static int charge(void *me, int allow) {
    char p[300];
    path(me, "no-charge-switch", p);
    if (!access(p, F_OK)) return -1;
    if (allow >= 0) write_text(me, "charge", "w", allow ? "1" : "0");
    return (int)read_number(me, "charge", 1);
}
static void wake(void *me, long when) { char s[24]; snprintf(s, sizeof s, "%ld", when), write_text(me, "wake", "w", s); }
static void light(void *me, int what) { write_text(me, "light", "a", (const char *const[]){[POWER_SHINE] = "shine\n", [POWER_BACK] = "back\n", [POWER_HALF] = "half\n", [POWER_DARK] = "dark\n", [POWER_LIT] = "lit\n"}[what]); }
static void quick(void *me, int on) { write_text(me, "quick", "w", on > 0 ? "1" : on < 0 ? "-1" : "0"); }
static int wifi(void *me, int on) { if (on >= 0) write_text(me, "wifi", "w", on ? "1" : "0"); return (int)read_number(me, "wifi", 1); }
power_world power_world_pretend(const char *folder) {
    static pretend w;
    snprintf(w.dir, sizeof w.dir, "%s", folder);
    return (power_world){&w, wall, battery, charge, wake, light, quick, wifi};
}
