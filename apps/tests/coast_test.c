/* The curve of coast.h, with a clock the test sets. Self-written. cc -fsanitize=address,undefined -I apps -o /tmp/coast_test apps/tests/coast_test.c -lm && /tmp/coast_test */
#include "coast.h"
#include <stdio.h>
#include <stdlib.h>
static int n, bad;
#define OK(c, ...) do { n++; if (!(c)) bad++, printf("FAIL line %d: ", __LINE__), printf(__VA_ARGS__), puts(""); } while (0)
int main(void) {
    const double P = 145;
    const int S = 1344;
    for (int sign = -1; sign <= 1; sign += 2) for (double v = 0.35; v < 12; v *= 1.25) {
        coast c;
        int on = coast_start(&c, 1000, 300, sign * v, P, S);
        double most = v > 5.376 ? 5.376 : v;
        OK(on, "%.2f px/ms goes on", v);
        OK(coast_at(&c, 1000) == 300, "no jump at the lift: %.3f", coast_at(&c, 1000));
        OK(fabs((coast_at(&c, 1010) - 300) * sign / 10 - most) < most * .02, "the first step has the finger's speed");
        double was = 300, step = 1e9; int steps = 0;
        for (double t = 1000 + P; t < 6000; t += P) {
            double at = coast_at(&c, t), go = (at - was) * sign;
            OK(go >= -1e-9 && go <= step + 1e-9, "v %.2f: steps get shorter: %.1f after %.1f", v, go, step);
            if (at != c.end) { steps++; OK(go >= COAST_END - 2, "no step under COAST_END before the end: %.1f", go); }
            if (step < 1e9 && at != c.end) OK(fabs(go / step - exp(-P / COAST_T)) < .01, "evenly: %.3f", go / step);
            was = at, step = go;
        }
        OK(was == c.end, "it ends at its end");
        OK(fabs(fabs(c.end - 300) - (most * COAST_T - COAST_END / P * COAST_T)) < 1, "v %.2f goes %.0f", v, fabs(c.end - 300));
        if (sign > 0 && (int)(v * 100) % 3 == 0) printf("  %.2f px/ms: %4.0f px, %.2f screens, %d steps\n", v, c.end - 300, (c.end - 300) / S, steps);
        /* a limit on the way, at once and later */
        for (int late = 0; late < 400; late += 130) for (double share = .1; share < 1.3; share += .3) {
            coast_start(&c, 1000, 300, sign * v, P, S);
            double full = c.end, now = 1000 + late, at = coast_at(&c, now), v0 = fabs(coast_speed(&c, now)), limit = at + (full - at) * share;
            int there = at == full;
            coast_limit(&c, now, limit);
            if (there) continue;
            OK(fabs(coast_at(&c, now) - at) < 1.01, "a limit does not move it: %.2f", coast_at(&c, now) - at);
            if (share < 1 && fabs(limit - at) >= 1 && v0 > c.slow * 1.02) OK(fabs(fabs(coast_speed(&c, now)) - v0) < 1e-6, "nor change its speed");
            OK(fabs(coast_at(&c, now + 9000) - (share < 1 ? limit : full)) < 1.01, "it rests at the limit: %.1f, not %.1f", coast_at(&c, now + 9000), limit);
            double w = at;
            for (double t = now; t < now + 4000; t += 37) { double a = coast_at(&c, t); OK((a - w) * sign >= -1e-6 && (a - (share < 1 ? limit : full)) * sign <= 1.01, "never back, never past it"); w = a; }
        }
        /* rows that come late: held at a place, it goes on from there without a leap */
        coast_start(&c, 1000, 300, sign * v, P, S);
        double half = 300 + (c.end - 300) / 2;
        coast_hold(&c, 2500, half);
        OK(fabs(coast_at(&c, 2500) - half) < .5, "held where it could be shown: %.1f, %.1f", coast_at(&c, 2500), half);
        OK(fabs(coast_at(&c, 2500 + P) - half) < P * most, "and no leap after it");
        OK(fabs(coast_at(&c, 9000) - c.end) < .01, "and the same end");
        coast_stop(&c); OK(coast_speed(&c, 2600) == 0, "stopped");
    }
    coast c;
    OK(!coast_start(&c, 0, 50, .29, P, S) && coast_at(&c, 99) == 50, "slow: it stays");
    OK(!coast_start(&c, 0, 50, 0, P, S), "no speed"); coast_limit(&c, 0, 10); OK(coast_at(&c, 5) == 50, "a limit on one that stays");
    OK(!coast_start(&c, 0, 50, .5, 20, S), "a quick screen: nothing under 12 px");
    printf("%d checks, %d failed (self-written)\n", n, bad);
    return bad != 0;
}
