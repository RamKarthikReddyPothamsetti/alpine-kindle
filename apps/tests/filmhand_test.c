#include <stdio.h>
#include "filmhand.h"
static int bad; static void ok(int c, const char *s) { if (!c) bad++, printf("FAILED %s\n", s); }
int main(void) {
    film_hand f = {0}; f.rate = 100; fh_box(&f, 0, 96, 1072, 604, 0); fh_act a;
    fh_down(&f, 900, 300, 0); a = fh_up(&f, 80); ok(a.what == FH_NONE, "waits"); a = fh_turn(&f, 300); ok(!a.what, "still"); a = fh_turn(&f, 402); ok(a.what == FH_PRESS, "single right");
    fh_down(&f, 900, 300, 1000); fh_up(&f, 1080); a = fh_down(&f, 880, 310, 1200); ok(a.what == FH_JUMP && a.value == 10, "double"); fh_up(&f, 1280); a = fh_down(&f, 880, 310, 1400); ok(a.what == FH_JUMP, "third"); fh_up(&f, 1480); a = fh_turn(&f, 1900); ok(!a.what, "no pause after");
    fh_down(&f, 100, 300, 3000); fh_up(&f, 3080); a = fh_down(&f, 100, 300, 3200); ok(a.value == -10, "left"); fh_up(&f, 3260); fh_turn(&f, 3700);
    fh_down(&f, 100, 300, 5000); fh_up(&f, 5080); a = fh_down(&f, 900, 300, 5200); ok(a.what == FH_PRESS, "other side: single first"); fh_up(&f, 5260); a = fh_turn(&f, 5700); ok(a.what == FH_PRESS, "then the other");
    fh_down(&f, 536, 690, 6000); a = fh_up(&f, 6080); ok(a.what == FH_CONTROLS, "bottom");
    fh_down(&f, 536, 300, 7000); a = fh_turn(&f, 7451); ok(a.what == FH_RATE && a.value == 100, "rests"); a = fh_move(&f, 700, 300, 7500); ok(a.value == 150, "faster"); a = fh_move(&f, 0, 300, 7600); ok(a.value == 25, "slowest"); a = fh_up(&f, 7700); ok(a.what == FH_RATE_END && a.value == 25, "stays");
    fh_down(&f, 536, 300, 8000); a = fh_move(&f, 536, 330, 8050); ok(a.what == FH_MOVED, "scroll"); a = fh_up(&f, 8100); ok(!a.what, "nothing");
    fh_box(&f, 128, 0, 816, 1448, 1); ok(fh_part(&f, 140, 700) == 2 && fh_part(&f, 900, 100) == -1 && fh_part(&f, 900, 1400) == 1 && fh_part(&f, 900, 700) == 0, "sideways parts");
    f.rate = 100; fh_down(&f, 600, 700, 9000); fh_turn(&f, 9500); a = fh_move(&f, 600, 860, 9600); ok(a.value == 150, "sideways faster"); fh_up(&f, 9700);
    fh_box(&f, 0, 96, 1072, 604, 0); fh_down(&f, 900, 300, 20000); fh_up(&f, 20080); a = fh_down(&f, 900, 300, 20200); ok(a.what == FH_JUMP, "jump again"); fh_up(&f, 20280);
    a = fh_down(&f, 536, 300, 20400); ok(!a.what, "middle after a jump: no pause at the landing"); a = fh_up(&f, 20480); ok(a.what == FH_PRESS, "one pause at the lift"); a = fh_turn(&f, 21000); ok(!a.what, "and no second one");
    double T = 30000; int one[] = {68, 90, 113, 135, 172}, two[] = {226, 248, 271, 295};
    for (int i = 0; i < 5; i++, T += 2000) { fh_down(&f, 900, 300, T); a = fh_up(&f, T + one[i]); ok(!a.what, "a single tap waits"); a = fh_turn(&f, T + one[i] + 330); ok(a.what == FH_PRESS, "and pauses"); }
    for (int i = 0; i < 4; i++, T += 2000) { fh_down(&f, 100, 300, T); a = fh_up(&f, T + two[i]); ok(a.what == FH_JUMP && a.value == -10, "two joined taps: back"); a = fh_turn(&f, T + two[i] + 330); ok(!a.what, "no pause after them"); }
    fh_down(&f, 900, 300, T); fh_up(&f, T + 250); a = fh_down(&f, 900, 300, T + 400); ok(a.what == FH_JUMP, "a third tap: 10 more"); fh_up(&f, T + 480); fh_turn(&f, T + 900); T += 2000;
    fh_down(&f, 536, 300, T); a = fh_up(&f, T + 250); ok(a.what == FH_PRESS, "in the middle a slow tap is a tap"); T += 2000;
    fh_down(&f, 900, 300, T); fh_move(&f, 902, 301, T + 45); a = fh_move(&f, 940, 310, T + 90); ok(!a.what, "a hop waits"); fh_move(&f, 941, 311, T + 113); a = fh_up(&f, T + 160); ok(a.what == FH_JUMP, "a hop is a second tap"); fh_turn(&f, T + 600); T += 2000;
    fh_down(&f, 900, 300, T); fh_move(&f, 902, 301, T + 45); fh_move(&f, 905, 335, T + 90); a = fh_move(&f, 908, 372, T + 113); ok(a.what == FH_MOVED, "a finger that goes on scrolls"); fh_up(&f, T + 160); T += 2000;
    fh_down(&f, 900, 300, T); a = fh_move(&f, 905, 335, T + 40); ok(a.what == FH_MOVED, "a swipe sets out at once"); fh_up(&f, T + 100); T += 2000;
    printf(bad ? "%d failed\n" : "all ok\n", bad); return bad; }
