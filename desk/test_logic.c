/* Mac-side test of Desk's decisions: what a tap means on the house, which time fits the clock, when the screen flashes.
 * Written from desk/SPEC-house.md and desk/house_places.h (the rooms), not from desk.c.
 * cc -fsanitize=address,undefined -o /tmp/t test_logic.c && /tmp/t        (tests)
 * /tmp/t map PIC out.gray   writes a 1072 x 1448 grey picture of the tap areas of picture number PIC */
#define DESK_TEST
#include "desk.c"
static int fails, count;
static void check_(const char *what, int ok, const char *expr, int line) { /* the name says what is expected */
    printf("%s  %s\n", ok ? "pass" : "FAIL", what); if (!ok) printf("      got false for: %.600s   (test_logic.c, line %d)\n", expr, line);
    fails += !ok; count++; }
#define check(what, ...) check_(what, (__VA_ARGS__), #__VA_ARGS__, __LINE__)
static int at(int pic, int gx, int gy) { return action_at(pic, gx * 2, gy * 2); } /* grid dots */
/* A made-up panel with the range 0..4095 on both axes, and short names for the records it sends. */
static struct record rec[64]; static int recs;
static void R(int type, int code, int value) { rec[recs++] = (struct record){100, 500000, type, code, value}; }
static void slot(int n) { R(R_ABS, R_SLOT, n); }
static void id(int n) { R(R_ABS, R_ID, n); }
static void px(int v) { R(R_ABS, R_X, v); }
static void py(int v) { R(R_ABS, R_Y, v); }
static void syn(void) { R(R_SYN, R_REPORT, 0); }
static int X, Y; static double WHEN;
static int feed(touch *t) { int g = touch_feed(t, rec, recs, &X, &Y, &WHEN); recs = 0; return g; }
int main(int argc, char **argv) {
    if (argc == 4 && !strcmp(argv[1], "map")) {
        FILE *f = fopen(argv[3], "wb"); int pic = atoi(argv[2]);
        for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) fputc(action_at(pic, x, y) * 25, f);
        return fclose(f) != 0;
    }
    /* SPEC-house 2: a tap in a room or on its name opens that app; the sign opens More; anywhere else nothing. */
    static const struct { short x, y, w, h; const char *name; int act; } rooms[8] = {
        {56, 550, 480, 250, "Web", ACT_WEB}, {536, 550, 480, 250, "Sonnet", ACT_AI},
        {56, 800, 320, 250, "Books", ACT_BOOKS}, {376, 800, 320, 250, "Notes", ACT_NOTES},
        {696, 800, 320, 250, "Terminal", ACT_TERMINAL}, {56, 1050, 480, 250, "Files", ACT_FILES},
        {536, 1050, 480, 250, "Settings", ACT_SETTINGS}, {700, 1300, 372, 148, "more", ACT_MORE}};
    check("house_places.h lists the eight rooms of the contract", (int)(sizeof house_rooms / sizeof *house_rooms) == 8);
    for (int i = 0; i < 8; i++) {
        int x = rooms[i].x, y = rooms[i].y, r = x + rooms[i].w - 1, b = y + rooms[i].h - 1;
        check(rooms[i].name, action_at(HOME, x + rooms[i].w / 2, y + rooms[i].h / 2) == rooms[i].act
              && action_at(HOME, x, y) == rooms[i].act && action_at(HOME, r, y) == rooms[i].act
              && action_at(HOME, x, b) == rooms[i].act && action_at(HOME, r, b) == rooms[i].act
              && action_at(HOME, x + rooms[i].w / 2, y) == rooms[i].act
              && action_at(HOME, x + rooms[i].w / 2, b) == rooms[i].act);
        check(rooms[i].name, i < (int)(sizeof house_rooms / sizeof *house_rooms) && house_rooms[i].x == rooms[i].x && house_rooms[i].y == rooms[i].y
              && house_rooms[i].w == rooms[i].w && house_rooms[i].h == rooms[i].h && !strcmp(house_rooms[i].name, rooms[i].name));
    }
    check("the clock, the date, the ground and the sky do nothing on Home", at(HOME, 268, 10) == ACT_NONE
          && at(HOME, 268, 270) == ACT_NONE && at(HOME, 10, 270) == ACT_NONE && at(HOME, 268, 690) == ACT_NONE
          && at(HOME, 150, 700) == ACT_NONE && at(HOME, 10, 690) == ACT_NONE);
    check("taps left of and right of every room do nothing where no other room is",
          at(HOME, 15, 350) == ACT_NONE && at(HOME, 525, 350) == ACT_NONE && at(HOME, 525, 600) == ACT_NONE
          && at(HOME, 15, 700) == ACT_NONE && at(HOME, 268, 723) == ACT_NONE);
    check("the sleeping page has no rooms", action_at(ASLEEP, 268, 350) == ACT_NONE && action_at(ASLEEP, 268, 400) == ACT_NONE
          && action_at(ASLEEP, 268, 560) == ACT_NONE && action_at(ASLEEP, 268, 690) == ACT_NONE && action_at(ASLEEP, 471, 675) == ACT_NONE);
    check("taps off the screen edge do nothing or stay in range", action_at(HOME, 0, 0) == ACT_NONE && action_at(HOME, W - 1, 0) == ACT_NONE && action_at(ASLEEP, W - 1, H - 1) == ACT_NONE);
    /* time: 12 hours, no zero in front (SPEC-house 3) */
    house_time(0, 5);
    check("0:05 is 12:05", hs.count == 4 && hs.d[0] == 1 && hs.d[1] == 2 && hs.d[2] == 0 && hs.d[3] == 5);
    house_time(13, 7);
    check("13:07 is 1:07", hs.count == 3 && hs.d[0] == 1 && hs.d[1] == 0 && hs.d[2] == 7);
    house_time(23, 59);
    check("23:59 is 11:59", hs.count == 4 && hs.d[0] == 1 && hs.d[1] == 1 && hs.d[2] == 5 && hs.d[3] == 9);
    check("UTC becomes IST", local_minute(1797619560LL /* 18 Dec 2026 18:46 UTC */, 330) == 16 && local_minute(0, 330) == 330 && local_minute(86399, 0) == 1439 && local_minute(3600, -120) == 1380);
    /* the flash rule */
    int since = 0, flashes = 0, pattern = 1;
    for (int k = 1; k <= 36; k++) { int f = wants_flash(k % 2, k % 2 ? 0 : 1, &since); flashes += f; pattern &= f == (k % 12 == 0); }
    check("every 12th change flashes, the others do not", pattern && flashes == 3);
    since = 5; check("the very first picture needs no earlier one", wants_flash(-1, 0, &since) == 0 && since == 6);
    /* the touch panel's records */
    touch t; touch_init(&t, 0, 4095, 0, 4095);
    slot(0); id(7); px(2048); py(4095); syn();
    check("a finger lands: place scaled to the screen, time taken from the record", feed(&t) == 1 && X == 2048 * 1071 / 4095 && Y == 1447 && WHEN == 100500.0);
    id(-1); syn();
    check("a finger lifting is not a tap", feed(&t) == 0);
    id(8); syn();
    check("a tap in the same place (the kernel leaves both coordinates out) lands where the last one did", feed(&t) == 1 && X == 2048 * 1071 / 4095 && Y == 1447);
    id(-1); syn(); id(9); py(0); syn();
    check("only the changed coordinate is sent: the other one is kept", feed(&t) == 1 && X == 2048 * 1071 / 4095 && Y == 0);
    id(-1); syn(); px(100); syn(); px(200); py(300); syn();
    check("a finger sliding is not a tap", feed(&t) == 0);
    /* two fingers: the second lands while the first rests; each keeps its own place */
    id(-1); syn(); slot(0); id(10); px(1000); py(1000); syn();
    int first = feed(&t), fx = X, fy = Y;
    slot(1); id(11); px(3000); py(3000); syn();
    int second = feed(&t), sx = X, sy = Y;
    slot(1); id(-1); syn(); slot(0); id(-1); syn(); feed(&t);
    slot(0); id(12); syn();
    check("two fingers keep separate places", first == 1 && second == 1 && fx == 1000 * 1071 / 4095 && fy == 1000 * 1447 / 4095 && sx == 3000 * 1071 / 4095 && sy == 3000 * 1447 / 4095
          && feed(&t) == 1 && X == fx && Y == fy);
    id(-1); syn(); feed(&t);
    slot(0); id(13); px(500); py(600); slot(1); id(14); px(700); py(800); syn();
    check("two fingers landing in one report: the last one wins", feed(&t) == 1 && X == 700 * 1071 / 4095 && Y == 800 * 1447 / 4095);
    slot(0); id(-1); slot(1); id(-1); syn(); feed(&t);
    touch u; touch_init(&u, 0, 4095, 0, 4095);
    slot(0); id(1); syn();
    check("a finger whose place was never reported is ignored", feed(&u) == 0);
    touch_set(&u, 321, 654); id(-1); syn(); id(2); syn();
    check("the place handed over by the app before us is used", feed(&u) == 1 && X == 321 && Y == 654);
    id(-1); syn(); R(R_SYN, R_DROPPED, 0); id(3); px(900); syn();
    check("after the kernel lost records, a tap with a missing coordinate is ignored", feed(&u) == 0);
    id(-1); syn(); id(4); px(901); py(902); syn();
    check("and the next complete tap works again", feed(&u) == 1 && X == 901 * 1071 / 4095 && Y == 902 * 1447 / 4095);
    id(-1); syn(); slot(40); id(5); px(1); py(1); syn(); slot(0);
    check("a finger number the panel should never send is ignored", feed(&u) == 0);
    touch f; touch_init(&f, 0, 4095, 0, 4095);
    slot(0); id(30); px(2048); py(100); syn(); int landed = feed(&f);
    py(900); syn(); py(600); syn(); int moved = feed(&f), still = f.down[0], low = f.reach[0];
    id(-1); syn(); feed(&f);
    check("a sliding finger: still down, its lowest place kept; lifting ends it", landed == 1 && moved == 0 && still == 1 && low == 900 * 1447 / 4095 && f.last == 0 && f.down[0] == 0);
    touch v; touch_init(&v, 100, 2000, 50, 3000);
    slot(0); id(1); px(100); py(3000); syn();
    check("a panel whose range does not start at zero", feed(&v) == 1 && X == 0 && Y == 1447);
    id(-1); syn(); id(2); px(2000); py(50); syn();
    check("its far corner", feed(&v) == 1 && X == 1071 && Y == 0);
    /* The Wi-Fi icon's strength (SPEC.md section 0, no. 113): strong from -63 dBm, medium from -75, else weak; it changes only 3 dB beyond a limit. */
    static const struct { int dbm, want; } walk[] = {{-51, 3}, {-65, 3}, {-66, 3}, {-67, 2}, {-62, 2}, {-61, 2}, {-60, 3}, {-90, 1}, {-74, 1}, {-73, 1}, {-72, 2}, {-78, 2}, {-79, 1}, {-40, 3}};
    int level = 0, right = 1;
    for (unsigned i = 0; i < sizeof walk / sizeof *walk; i++) level = sh_wifi_level(level, walk[i].dbm), right &= level == walk[i].want;
    check("the strength follows the walk, with its tolerance", right);
    check("the first reading counts as it is", sh_wifi_level(0, -63) == 3 && sh_wifi_level(0, -64) == 2 && sh_wifi_level(0, -75) == 2 && sh_wifi_level(0, -76) == 1);
    printf("%d checks, %d failed\n", count, fails);
    return fails != 0;
}
