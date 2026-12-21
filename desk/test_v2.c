/* Unit tests for the pure functions of Desk v2 (SPEC-v2.md sections 3 and 4; SPEC-1A.md section 7: CTL_SHOT). Written from the spec and
 * design/retro/controls.js only, without reading desk.c. Expected dates come from Python's datetime, not from Desk.
 * cc -fsanitize=address,undefined -o /tmp/t2 test_v2.c && /tmp/t2 */
#define DESK_TEST
#include "desk.c"
static int t2_fails, t2_count;
static void t2_check_(const char *what, int ok, const char *expr, int line) { /* the name says what is expected */
    printf("%s  %s\n", ok ? "pass" : "FAIL", what); if (!ok) printf("      got false for: %.600s   (test_v2.c, line %d)\n", expr, line);
    t2_fails += !ok; t2_count++; }
#define t2_check(what, ...) t2_check_(what, (__VA_ARGS__), #__VA_ARGS__, __LINE__)

/* Dates (SPEC-house 3: the date stands under the clock, "Monday 21 December") and the 12-hour clock in house.h.
 * Expected dates come from Python's datetime, not from Desk. bar_date/bar_time are no longer shown in the bar. */
static void t2_date(const char *what, long long utc, int tz, int wy, int wm, int wd) {
    int y = 0, m = 0, d = 0;
    sh_local_date(utc, tz, &y, &m, &d);
    char line[200]; snprintf(line, sizeof line, "%s: want %04d-%02d-%02d, got %04d-%02d-%02d", what, wy, wm, wd, y, m, d);
    t2_check(line, y == wy && m == wm && d == wd);
}
static void t2_min(const char *what, long long utc, int tz, int want) {
    int got = sh_local_minute(utc, tz);
    char line[160]; snprintf(line, sizeof line, "%s: want minute %d, got %d", what, want, got);
    t2_check(line, got == want);
}

int main(void) {
    /* Spec 3: India time (+5:30), calendar dates across days, months, years and leap days. */
    t2_date("18 Dec 2026 10:12 UTC is Fri 18 Dec in IST", 1797588720LL, 330, 2026, 12, 18);
    t2_date("18:29:59 UTC is still 18 Dec in IST", 1797618599LL, 330, 2026, 12, 18);
    t2_date("18:30 UTC crosses into 19 Dec in IST", 1797618600LL, 330, 2026, 12, 19);
    t2_date("noon UTC is 18 Dec", 1797575400LL, 330, 2026, 12, 18);
    t2_date("year end, last second of 2026 IST", 1798741799LL, 330, 2026, 12, 31);
    t2_date("new year IST while UTC is still in 2026", 1798741800LL, 330, 2027, 1, 1);
    t2_date("leap day 2028 (IST)", 1835375400LL, 330, 2028, 2, 29);
    t2_date("no leap day in 2027: 28 Feb goes to 1 Mar", 1803839400LL, 330, 2027, 3, 1);
    t2_date("tz 0 is UTC", 1797588720LL, 0, 2026, 12, 18);
    t2_date("tz 0 at 18:30 stays on the 18th", 1797618600LL, 0, 2026, 12, 18);
    t2_date("a negative offset crosses back a day", 1797562800LL, -300, 2026, 12, 17);
    t2_date("the epoch in UTC (a Kindle whose clock was never set)", 0LL, 0, 1970, 1, 1);
    t2_date("the epoch in IST", 0LL, 330, 1970, 1, 1);
    /* every month of 2027 (15th at 00:00 UTC = 5:30 AM IST) */
    static const struct { long long t; int m; int d; } months[12] = {
        {1799971200LL, 1, 15}, {1802649600LL, 2, 15}, {1805068800LL, 3, 15}, {1807747200LL, 4, 15},
        {1810339200LL, 5, 15}, {1813017600LL, 6, 15}, {1815609600LL, 7, 15}, {1818288000LL, 8, 15},
        {1820966400LL, 9, 15}, {1823558400LL, 10, 15}, {1826236800LL, 11, 15}, {1828828800LL, 12, 15}};
    for (int i = 0; i < 12; i++) t2_date("month", months[i].t, 330, 2027, months[i].m, months[i].d);
    /* every day of 14..20 Dec 2026 at 12:00 UTC = 17:30 IST */
    for (int i = 0; i < 7; i++) t2_date("day", 1797249600LL + i * 86400LL, 330, 2026, 12, 14 + i);
    /* minutes of the day */
    t2_min("18 Dec 2026 18:46 UTC is 00:16 IST", 1797619560LL, 330, 16);
    t2_min("epoch in IST is 05:30", 0LL, 330, 330);
    t2_min("23:59:59 UTC is 1439", 86399LL, 0, 1439);
    t2_min("one hour at -2h is 1380", 3600LL, -120, 1380);
    { int ok = 1;
      for (int h = 0; h < 24; h++) { house_time(h, 7); int hh = h % 12 ? h % 12 : 12; int skip = hh < 10;
          ok &= hs.count == 4 - skip && hs.d[0] == (skip ? hh : hh / 10) && hs.d[hs.count - 3] == (skip ? hh : hh % 10)
                && hs.d[hs.count - 2] == 0 && hs.d[hs.count - 1] == 7; }
      t2_check("all 24 hours: the clock has 12 hours, no zero in front, no AM or PM", ok); }
    { int ok = 1;
      for (int m = 0; m < 60; m++) { house_time(13, m); ok &= hs.count == 3 && hs.d[0] == 1 && hs.d[1] == m / 10 && hs.d[2] == m % 10; }
      t2_check("13:07 is 1:07 and every minute of the hour then has two digits", ok); }
    house_time(0, 5);
    t2_check("0:05 is 12:05", hs.count == 4 && hs.d[0] == 1 && hs.d[1] == 2 && hs.d[2] == 0 && hs.d[3] == 5);
    { int ok = house_time(13, 7) == 1 && house_time(13, 7) == 0; t2_check("the same minute is not a change", ok); }
    { house_time(13, 7); int ok = house_time(13, 8) == 1; t2_check("a new minute is a change", ok); }
    { house_time(9, 59); int changed = house_time(10, 0); t2_check("9:59 to 10:00 adds a digit and is a change", changed && hs.count == 4 && hs.d[0] == 1 && hs.d[1] == 0 && hs.d[2] == 0 && hs.d[3] == 0); }

    /* Spec 4: "level = clamp(round((x / 2 - 82) / 34), 0, 10)" (x in px). A stop sits at grid 82 + 34 n (controls.js CTL.x0, step);
     * half way (grid 99 + 34 n, px 198 + 68 n) rounds up to n + 1 (spec 8.4: round(x) = floor(x + 0.5)). */
    t2_check("level_for_x: left edge clamps to 0", ctl_level_for_x(0) == 0);
    t2_check("level_for_x: stop 0 (px 164)", ctl_level_for_x(164) == 0);
    t2_check("level_for_x: px 197 is still 0", ctl_level_for_x(197) == 0);
    t2_check("level_for_x: px 198 is half way and rounds up to 1", ctl_level_for_x(198) == 1);
    t2_check("level_for_x: px 199 is 1", ctl_level_for_x(199) == 1);
    t2_check("level_for_x: px 265 is 1, px 266 is 2", ctl_level_for_x(265) == 1 && ctl_level_for_x(266) == 2);
    { int ok = 1; for (int n = 0; n <= 10; n++) ok &= ctl_level_for_x(164 + 68 * n) == n;
      t2_check("level_for_x: every stop (px 164 + 68 n) gives n", ok); }
    { int ok = 1; for (int n = 1; n <= 10; n++) ok &= ctl_level_for_x(197 + 68 * (n - 1)) == n - 1 && ctl_level_for_x(198 + 68 * (n - 1)) == n;
      t2_check("level_for_x: every half-way point rounds up (px 198 + 68 (n-1) is n, one px less is n-1)", ok); }
    t2_check("level_for_x: px 809 is 9, px 810 is 10", ctl_level_for_x(809) == 9 && ctl_level_for_x(810) == 10);
    t2_check("level_for_x: right edge (px 1071) clamps to 10", ctl_level_for_x(1071) == 10 && ctl_level_for_x(1042) == 10);
    { int ok = 1, last = 0; for (int x = 0; x < 1072; x++) { int l = ctl_level_for_x(x); ok &= l >= 0 && l <= 10 && l >= last; last = l; }
      t2_check("level_for_x: in 0..10 and never goes down left to right", ok); }

    /* Spec 4: "write round((level / 10)^2 * 4095)" */
    { static const int want[11] = {0, 41, 164, 369, 655, 1024, 1474, 2007, 2621, 3317, 4095}; int ok = 1;
      for (int l = 0; l <= 10; l++) ok &= ctl_light_for_level(l) == want[l];
      t2_check("light_for_level: 0 41 164 369 655 1024 1474 2007 2621 3317 4095", ok); }

    /* Spec 4: "level = round(10 * sqrt(light / 4095))". Boundaries: the first light of level n is ceil(4095 ((n - 0.5) / 10)^2). */
    { static const int first[11] = {0, 11, 93, 256, 502, 830, 1239, 1731, 2304, 2959, 3696}; int ok = 1;
      for (int n = 1; n <= 10; n++) ok &= ctl_level_for_light(first[n]) == n && ctl_level_for_light(first[n] - 1) == n - 1;
      t2_check("level_for_light: each band starts where round(10 sqrt(light/4095)) says (11, 93, 256 ... 3696)", ok); }
    t2_check("level_for_light: 0 is 0 and 4095 is 10", ctl_level_for_light(0) == 0 && ctl_level_for_light(4095) == 10);
    t2_check("level_for_light: Desk's default 3238 is level 9", ctl_level_for_light(3238) == 9);
    { int ok = 1; for (int l = 0; l <= 10; l++) ok &= ctl_level_for_light(ctl_light_for_level(l)) == l;
      t2_check("level_for_light undoes light_for_level for every level", ok); }
    { int ok = 1, last = 0; for (int v = 0; v <= 4095; v++) { int l = ctl_level_for_light(v); ok &= l >= last && l <= 10; last = l; }
      t2_check("level_for_light: never goes down as the light goes up", ok); }

    /* Spec 4, landings while open (px): y < 102 or y >= 504 close; slider y 102..247; switch y 250..363, x < 536 Wi-Fi,
     * x >= 536 the Screenshot button (SPEC-1A 7: CTL_SHOT in place of CTL_NONE); buttons y 366..495: Clean 60..279, Sleep 304..523, Restart 548..767, Power off 792..1011, else nothing.
     * Spec 8.3: rows 248..249, 364..365 and 496..503 belong to no band and return CTL_NONE; the bands have no x limit. */
    static const struct { int x, y, want; const char *what; } A[] = {
        {536, 0, CTL_CLOSE, "top of the screen closes"}, {0, 101, CTL_CLOSE, "title bar's last row (101), left edge, closes"},
        {1071, 101, CTL_CLOSE, "title bar's last row, right edge, closes"}, {536, 64, CTL_CLOSE, "the title bar closes"},
        {536, 102, CTL_SLIDER, "slider band's first row"}, {536, 247, CTL_SLIDER, "slider band's last row"},
        {164, 160, CTL_SLIDER, "slider band at stop 0"}, {1071, 200, CTL_SLIDER, "slider band at the right edge"},
        {0, 160, CTL_SLIDER, "slider band at x 0 (the spec gives no x limit)"},
        {536, 248, CTL_NONE, "row 248 (dotted line) does nothing"}, {536, 249, CTL_NONE, "row 249 does nothing"},
        {100, 250, CTL_WIFI, "switch band's first row, left: Wi-Fi"}, {535, 250, CTL_WIFI, "x 535 is still Wi-Fi"},
        {535, 363, CTL_WIFI, "switch band's last row: Wi-Fi"}, {0, 300, CTL_WIFI, "Wi-Fi at x 0"},
        {536, 250, CTL_SHOT, "x 536 is the Screenshot button"}, {1071, 363, CTL_SHOT, "Screenshot's far corner"},
        {536, 363, CTL_SHOT, "Screenshot's last row"}, {536, 249, CTL_NONE, "row 249 above Screenshot does nothing"},
        {100, 364, CTL_NONE, "row 364 does nothing"}, {100, 365, CTL_NONE, "row 365 does nothing"}, {800, 364, CTL_NONE, "row 364 below Screenshot does nothing"},
        {59, 420, CTL_NONE, "left of Clean screen"}, {60, 366, CTL_CLEAN, "Clean screen, first px and first row"},
        {279, 495, CTL_CLEAN, "Clean screen, last px and last row"}, {280, 420, CTL_NONE, "gap after Clean screen (280)"},
        {303, 420, CTL_NONE, "gap before Sleep (303)"}, {304, 420, CTL_SLEEP, "Sleep, first px"}, {523, 420, CTL_SLEEP, "Sleep, last px"},
        {524, 420, CTL_NONE, "gap after Sleep (524)"}, {547, 420, CTL_NONE, "gap before Restart (547)"},
        {548, 420, CTL_RESTART, "Restart, first px"}, {767, 420, CTL_RESTART, "Restart, last px"}, {768, 420, CTL_NONE, "gap after Restart"},
        {791, 420, CTL_NONE, "gap before Power off"}, {792, 420, CTL_POWEROFF, "Power off, first px"},
        {1011, 495, CTL_POWEROFF, "Power off, last px, last row"}, {1012, 420, CTL_NONE, "right of Power off"},
        {0, 420, CTL_NONE, "button band at x 0"}, {1071, 420, CTL_NONE, "button band at the right edge"},
        {658, 366, CTL_RESTART, "Restart, first row"}, {902, 366, CTL_POWEROFF, "Power off, first row"},
        {414, 496, CTL_NONE, "row 496 (panel bottom) does nothing"}, {414, 503, CTL_NONE, "row 503 (shadow) does nothing"},
        {414, 504, CTL_CLOSE, "row 504, below the panel, closes"}, {0, 1447, CTL_CLOSE, "bottom corner closes"},
    };
    for (unsigned i = 0; i < sizeof A / sizeof A[0]; i++) {
        char line[160]; int got = ctl_action_at(A[i].x, A[i].y);
        snprintf(line, sizeof line, "action_at(%d, %d): %s (want %d, got %d)", A[i].x, A[i].y, A[i].what, A[i].want, got);
        t2_check(line, got == A[i].want);
    }
    /* the enum's order is part of the spec */
    t2_check("enum order CLOSE, SLIDER, WIFI, NONE, CLEAN, SLEEP, RESTART, POWEROFF", CTL_CLOSE == 0 && CTL_SLIDER == 1 && CTL_WIFI == 2 && CTL_NONE == 3
             && CTL_CLEAN == 4 && CTL_SLEEP == 5 && CTL_RESTART == 6 && CTL_POWEROFF == 7);
    t2_check("CTL_SHOT is an action of its own (SPEC-1A gives it no number)", CTL_SHOT < 0 || CTL_SHOT > 7);
    /* whole-band sweeps: every row of a band gives that band's action */
    { int ok = 1; for (int y = 0; y < 102; y++) ok &= ctl_action_at(300, y) == CTL_CLOSE; for (int y = 504; y < 1448; y++) ok &= ctl_action_at(300, y) == CTL_CLOSE;
      t2_check("every row above 102 and from 504 closes", ok); }
    { int ok = 1; for (int y = 102; y <= 247; y++) ok &= ctl_action_at(700, y) == CTL_SLIDER; t2_check("every row 102..247 is the slider", ok); }
    { int ok = 1; for (int y = 250; y <= 363; y++) ok &= ctl_action_at(200, y) == CTL_WIFI && ctl_action_at(280, y) == CTL_WIFI && ctl_action_at(531, y) == CTL_WIFI && ctl_action_at(800, y) == CTL_SHOT;
      t2_check("every row 250..363 is Wi-Fi left (but for the Dark mode box), Screenshot right", ok); }
    { int ok = 1; for (int y = 250; y <= 363; y++) for (int x = 0; x < 536; x++) {
          int in = x >= 288 && x <= 527 && y >= 272 && y <= 332;
          ok &= ctl_action_at(x, y) == (in ? CTL_DARK : CTL_WIFI); }
      t2_check("the Dark mode box x 288..527, y 272..332 is Dark mode; the rest of the left half of the band is Wi-Fi", ok); }
    { int ok = 1; for (int x = 0; x < 1072; x++) ok &= ctl_action_at(x, 300) == (x >= 288 && x <= 527 ? CTL_DARK : x < 536 ? CTL_WIFI : CTL_SHOT);
      t2_check("every column of row 300: Wi-Fi up to 535 (the Dark mode box x 288..527 inside it), Screenshot from 536", ok); }
    { int ok = 1; for (int x = 0; x < 1072; x++) { int a = ctl_action_at(x, 430), w = x >= 60 && x <= 279 ? CTL_CLEAN : x >= 304 && x <= 523 ? CTL_SLEEP : x >= 548 && x <= 767 ? CTL_RESTART : x >= 792 && x <= 1011 ? CTL_POWEROFF : CTL_NONE; ok &= a == w; }
      t2_check("every column of the button band (row 430) is the right button or nothing", ok); }

    printf("%d checks, %d failed\n", t2_count, t2_fails);
    return t2_fails != 0;
}
