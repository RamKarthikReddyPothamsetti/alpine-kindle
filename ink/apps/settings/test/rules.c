/* The rules of Settings without Ink: what the rows say, which entries are not available, which words are there. Prints "N checks, M failed". */
#include <stdio.h>
#define main app_main
#include "../settings.c"
#undef main

static int checks, failed;
static void check(int good, const char *what) { checks++; if (!good) failed++, printf("FAILED: %s\n", what); }
static int same(const char *a, const char *b) { return !strcmp(a, b); }

int main(void) {
    settings s;
    rows r;
    box b[2];
    const char *label[2];
    int does[2];
    world_read(&s.w); /* the made-up Kindle */
    rows_of(&s, P_SETTINGS, &r);
    check(r.n == 3 && same(r.row[0].name, "Wi-Fi") && same(r.row[1].name, "Battery") && same(r.row[2].name, "This Kindle"), "Settings has Wi-Fi, Battery, This Kindle in this order");
    check(same(r.row[0].right, "Test network") && same(r.row[1].right, "91 %") && same(r.row[2].right, "1.4 GB free"), "their values");
    s.w.net[0] = 0, s.w.battery = -1, s.w.storage_free = 900;
    rows_of(&s, P_SETTINGS, &r);
    check(same(r.row[0].right, "Not connected") && same(r.row[1].right, "? %") && same(r.row[2].right, "900 MB free"), "no network, no battery reading, under a gigabyte");
    check(buttons(P_SETTINGS, &r, b, label, does) == 2 && same(label[0], "Restart") && same(label[1], "Power off") && does[0] == INK_RESTART && does[1] == INK_OFF, "Restart and Power off stand under the rows");
    check(b[0].y > row_y(&r, 3) && b[0].x + b[0].w <= b[1].x && b[1].x + b[1].w <= WIRE_W - KIT.edge, "side by side, inside the edges");
    world_read(&s.w);
    rows_of(&s, P_KINDLE, &r);
    check(r.n == 5 && same(r.row[0].name, "System") && same(r.row[1].name, "Storage") && same(r.row[2].name, "Memory") && same(r.row[3].name, "Running for") && same(r.row[4].name, "Charge cycles"), "This Kindle: the five rows of today");
    check(same(r.row[0].right, "Chalk OS on Alpine 3.21") && same(r.row[1].right, "1.7 GB of 3.1 GB used") && same(r.row[2].right, "144 of 512 MB used") && same(r.row[3].right, "1 day 22 h") && same(r.row[4].right, "42"), "their values");
    s.w.up = 3 * 3600 + 5 * 60, s.w.cycles = -1, s.w.alpine[0] = 0;
    rows_of(&s, P_KINDLE, &r);
    check(same(r.row[3].right, "3h 05m") && same(r.row[4].right, "Unknown") && same(r.row[0].right, "Chalk OS on Alpine"), "under a day; no cycles; no version");
    check(buttons(P_KINDLE, &r, b, label, does) == 2 && same(label[0], "Open the original Kindle screen once") && same(label[1], "Open Inkwell") && does[0] == INK_STOCK && does[1] == INK_INKWELL && b[1].y > b[0].y + b[0].h, "the two buttons of This Kindle");
    check(buttons(P_BATTERY, &r, b, label, does) == 0, "the Battery page has no buttons");
    check(b[1].y + b[1].h < WIRE_H, "all of it fits on one screen");
    printf("%d checks, %d failed\n", checks, failed);
    return failed != 0;
}
