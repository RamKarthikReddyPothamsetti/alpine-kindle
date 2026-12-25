/* The rules of Settings without Ink: what the rows say, which entries are not available, which words are there. Prints "N checks, M failed". */
#include <stdio.h>
#define main app_main
#include "../settings.c"
#undef main

static int checks, failed;
static void check(int good, const char *what) { checks++; if (!good) failed++, printf("FAILED: %s\n", what); }
static int same(const char *a, const char *b) { return !strcmp(a, b); }

static const char *is_of(const fact *f, int n, const char *name) { for (int i = 0; i < n; i++) if (f[i].is[0] && !strcmp(f[i].name, name)) return f[i].is; return ""; }
int main(void) {
    settings s;
    char t[THINGS][64];
    box b[2];
    const char *label[2];
    int does[2];
    world_read(&s.w); /* the made-up Kindle */
    things_of(&s.w, t);
    check(same(t[0], "Test network") && same(t[1], "91 %") && same(t[2], "1.4 GB free"), "their values");
    s.w.net[0] = 0, s.w.battery = -1, s.w.storage_free = 900;
    things_of(&s.w, t);
    check(same(t[0], "Not connected") && same(t[1], "? %") && same(t[2], "900 MB free"), "no network, no battery reading, under a gigabyte");
    check(buttons(P_SETTINGS, 0, WIRE_W, b, label, does) == 2 && same(label[0], "Restart") && same(label[1], "Shut down") && does[0] == INK_RESTART && does[1] == INK_OFF, "Restart and Shut down stand under the things");
    check(b[0].y > thing_box(WIRE_W, 0).y + thing_box(WIRE_W, 0).h && b[0].x + b[0].w <= b[1].x && b[1].x + b[1].w <= WIRE_W - KIT.edge, "side by side, inside the edges");
    world_read(&s.w);
    fact f[ABOUT];
    int n = about_of(&s.w, f), groups = 0;
#define IS(what) is_of(f, n, what)
    for (int i = 0; i < n; i++) groups += !f[i].is[0];
    check(groups == 5 && n <= ABOUT && !f[0].is[0] && f[n - 1].is[0], "This Kindle: five groups, each with lines");
    check(same(IS("Alpine Linux"), "3.21") && same(IS("Your files"), "1.7 GB of 3.1 GB used") && same(IS("System"), "713 MB of 1008 MB used") && same(IS("Memory"), "144 of 512 MB used"), "storage, memory, versions");
    check(same(IS("Running for"), "1 day, 22 hours") && same(IS("Charge cycles"), "42") && same(IS("Voltage"), "4.19 V") && same(IS("Temperature"), "31 °C") && same(IS("Signal"), "Strong (-57 dBm)"), "the rest of the values");
    s.w.up = 3 * 3600 + 5 * 60, s.w.cycles = -1, s.w.alpine[0] = s.w.net[0] = s.w.address[0] = 0, s.w.dbm = 0;
    n = about_of(&s.w, f);
    check(same(IS("Running for"), "3 h 5 min") && !*IS("Charge cycles") && !*IS("Alpine Linux") && !*IS("Signal") && same(IS("Connected to"), "Nothing"), "what is not known has no line");
    int low = about_y(f, n);
    check(low > 0 && buttons(P_KINDLE, low, WIRE_W, b, label, does) == 2 && same(label[0], "Open the original Kindle screen once") && same(label[1], "Open Inkwell") && does[0] == INK_STOCK && does[1] == INK_INKWELL && b[0].y > low && b[1].y > b[0].y + b[0].h, "the two buttons of This Kindle, below the last line");
    check(buttons(P_BATTERY, 0, WIRE_W, b, label, does) == 0, "the Battery page has no buttons");
    printf("%d checks, %d failed\n", checks, failed);
    return failed != 0;
}
