/* The rules of roll.h with a clock of our own, and an app that answers at once, slowly, or never. */
#include "../roll.h"
#include "../../app/wire.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static int n, bad;
#define OK(c, ...) do { n++; if (!(c)) bad++, printf("FAIL roll_test %d: ", __LINE__), printf(__VA_ARGS__), puts(""); } while (0)

/* The app's side of the ring: which version of which row lies where. A row is -1 while the app paints it. */
static struct { int row[WIRE_RING], version[WIRE_RING], truth, id, from, to; double due; } ring;
static roll r;
static int asked_twice, asks, lowest, highest, tiny;
static void ask(double now, double slow) {
    int a, b, id = roll_ask(&r, &a, &b);
    if (!id) return;
    if (ring.id) asked_twice++;
    OK(b > a && a >= 0 && b <= r.rows, "a strip of the paper: %d to %d of %d", a, b, r.rows);
    OK(a / WIRE_RING == (b - 1) / WIRE_RING, "it does not go round the ring's end: %d to %d", a, b);
    asks++, ring.id = id, ring.from = a, ring.to = b, ring.due = now + slow;
    for (int i = a; i < b; i++) ring.row[i % WIRE_RING] = -1;
}
static void answer(double now) {
    if (!ring.id || now < ring.due) return;
    for (int i = ring.from; i < ring.to; i++) ring.row[i % WIRE_RING] = i, ring.version[i % WIRE_RING] = ring.truth;
    roll_filled(&r, ring.id), ring.id = 0;
}
/* What he sees must be there, whole, whenever the window is drawn. */
static int whole(void) {
    for (int i = r.top; i < r.top + r.window.h && i < r.rows; i++) if (ring.row[i % WIRE_RING] != i) return 0;
    return 1;
}
static int there(int a, int b) { for (; a < b; a++) if (!roll_has(&r, a) || ring.row[a % WIRE_RING] != a) return 0; return 1; }
/* A row that Ink takes from the ring is that row; the others it leaves empty. */
static int honest(void) {
    for (int i = r.top; i < r.top + r.window.h && i < r.rows; i++) if (roll_has(&r, i) && ring.row[i % WIRE_RING] != i) return 0;
    return 1;
}
static int turn(double now, double slow) {
    int a, b, was = r.top;
    answer(now), ask(now, slow);
    int what = roll_step(&r, now, &a, &b);
    if (what == ROLL_MOVED) OK(honest() && (whole() || (r.stuck && now - r.stuck >= (r.finger ? ROLL_PAINTS : ROLL_WAITS))), "at %.0f a hole is shown (top %d, there: %d to %d)", now, r.top, r.lo, r.hi);
    if (what == ROLL_ROWS) OK(there(a, b), "at %.0f rows are shown that are not there: %d to %d", now, a, b);
    if (what == ROLL_MOVED && was % (r.rows - r.window.h ? r.rows - r.window.h : 1) == 0 && r.top != was && abs(r.top - was) < r.window.h / 12) tiny = r.top - was;
    if (what == ROLL_MOVED) lowest = r.top - was < lowest ? r.top - was : lowest, highest = r.top - was > highest ? r.top - was : highest;
    ask(now, slow);
    return what;
}
static void begin(int rows, int place) { memset(&r, 0, sizeof r), memset(&ring, 0, sizeof ring), roll_paper(&r, (box){0, 120, 1072, 1328}, rows, place, 1), lowest = highest = asks = tiny = 0; }

int main(void) {
    int a, b;
    for (int slow = 0; slow <= 400; slow += 200) { /* a flick from the top, with a quick and with slow apps */
        double t = 1000, moved = 0, last = -1e9, gap = 1e9;
        begin(48000, 0);
        while (!r.seen && t < 3000) turn(t, slow), t += 5;
        OK(r.seen && r.top == 0 && t <= 1000 + slow + 15, "slow %d: the first page after %.0f ms", slow, t - 1000);
        roll_landed(&r, t), roll_drag(&r, 1200, 1);
        for (int i = 1; i <= 10; i++) t += 10, roll_drag(&r, 1200 - 40 * i, 0), turn(t, slow);
        roll_lift(&r, t, 4);
        OK(r.run.on && fabs(r.run.end - (400 + (4 - r.run.slow) * COAST_T)) < 1, "it runs out with today's curve");
        double end = r.run.end;
        for (double stop = t + 6000; t < stop; t += 5) if (turn(t, slow) == ROLL_MOVED) gap = last > 0 && t - last < gap ? t - last : gap, last = t, moved = r.top;
        OK(fabs(moved - end) <= 1 && roll_rests(&r), "slow %d: it comes to rest at %.0f, where it should: %.0f", slow, moved, end);
        OK(gap >= ROLL_MS, "never more than one step in %d ms: %.0f", ROLL_MS, gap);
        OK(lowest >= 0 && highest <= 4 * ROLL_MS + 45, "slow %d: no step back (%d), no leap (%d)", slow, lowest, highest);
        OK(!asked_twice, "one question at a time");
        OK(r.hi - r.lo <= WIRE_RING && r.lo <= r.top - 600 && r.hi >= r.top + 1328 + 1600, "rows ahead of him and behind: %d to %d round %d", r.lo, r.hi, r.top);
        /* and back up, to the very top */
        roll_landed(&r, t), roll_drag(&r, 200, 1);
        for (int k = 0; k < 6; k++) {
            for (int i = 1; i <= 10; i++) t += 10, roll_drag(&r, 200 + 60 * i, 0), turn(t, slow);
            roll_lift(&r, t, -5), roll_landed(&r, t += 40), roll_drag(&r, 200, 1);
        }
        roll_lift(&r, t, -5);
        for (double stop = t + 6000; t < stop; t += 5) turn(t, slow);
        OK(r.top == 0 && roll_rests(&r), "slow %d: it stops at the top: %d", slow, r.top);
    }
    for (int slow = 0; slow <= 300; slow += 100) for (int how = 0; how < 5; how++) { /* two pages, one below the other: it rests only at its two ends, and he sees the whole way */
        double t = 1000;
        const int far = 1328;
        begin(2 * far, how & 1 ? far : 0), r.ends = 1;
        const int goal = how == 4 ? 0 : how & 1 ? 0 : far;
        if (how < 2) roll_run(&r, t, goal, 0); /* sent there, before its rows are there */
        for (double stop = t + 700; t < stop && !r.seen; t += 5) turn(t, slow);
        if (how >= 2) { /* pulled a little and let go: 2, 3 with a flick; 4 without: back */
            const int way = how == 3 ? 1 : -1;
            roll_landed(&r, t), roll_drag(&r, 700, 1);
            for (int i = 1; i <= 10; i++) t += 10, roll_drag(&r, 700 + way * 20 * i, 0), turn(t, slow);
            roll_lift(&r, t, how == 4 ? 0 : -way * 4.);
        }
        if (how == 0) { /* a finger stops it half way: it goes on by itself */
            for (double stop = t + 600; t < stop; t += 5) turn(t, slow);
            roll_landed(&r, t);
            OK(!roll_rests(&r) && r.at > 0 && r.at < far && roll_next(&r) < t + 1000, "slow %d: stopped half way, at %.0f", slow, r.at);
        }
        int rested = 0;
        for (double stop = t + 6000; t < stop; t += 5) { turn(t, slow); if (roll_rests(&r) && !rested) rested = (int)(6000 - stop + t); }
        OK(r.top == goal && roll_rests(&r) && rested && rested < 3200 + 8 * slow && roll_next(&r) > 1e17, "slow %d, %d: it rests at %d, where it should: %d, after %d ms", slow, how, r.top, goal, rested);
        if (how < 2) OK(tiny == 0, "slow %d, %d: a first step of %d", slow, how, tiny);
        OK(lowest >= -far / 6 && highest <= far / 6, "slow %d, %d: he can follow it: steps of %d to %d", slow, how, lowest, highest);
    }
    { /* a paper that is taken away: nothing is due */
        begin(2656, 0), roll_paper(&r, (box){0, 0, 0, 0}, 0, 0, 0);
        OK(roll_next(&r) > 1e17, "no paper, nothing due");
    }
    { /* an app that never answers: he sees the old page, and nothing asks twice */
        begin(48000, 7000);
        for (double t = 0; t < 1000; t += 5) turn(t, 1e9);
        OK(asks == 1 && !r.seen && !roll_ready(&r) && roll_next(&r) > 1e17, "no answer: %d questions, and Ink need not wake up", asks);
    }
    for (int some = 0; some < 1400; some += 700) { /* a new page, far down, and the app has no rows for it, or some of what he should see: a second at most, then he sees it as it is */
        double t = 5, shown = 0;
        begin(48000, 7000);
        OK(r.top == 7000, "a new page lies at its place at once, whoever draws it: %d", r.top);
        for (; t < 3000; t += 5) {
            int news = ring.id != 0;
            if (ring.id) { for (int k = ring.from; k < ring.to; k++) ring.row[k % WIRE_RING] = k < 7000 + some ? k : -2; roll_part(&r, ring.id, 7000, 7000 + some), ring.id = 0; }
            ask(t, 0);
            if ((news || t >= roll_next(&r)) && roll_step(&r, t, &a, &b) == ROLL_MOVED && !shown) shown = t; /* Ink sleeps until something comes, or until roll_next() */
        }
        OK(shown > 0 && shown <= ROLL_WAITS + 20 && r.top == 7000, "%d rows of a new page: seen after %.0f ms, at %d", some, shown, r.top);
        OK(asks < 8 && roll_next(&r) > 1e17, "%d rows of a new page: %d questions, and then nothing more", some, asks);
    }
    { /* the end of the paper, papers that are shorter than the window, and none */
        double t = 0;
        begin(3000, 9999999);
        for (; t < 100; t += 5) turn(t, 0);
        OK(r.top == 3000 - 1328, "not past the end: %d", r.top);
        roll_drag(&r, 1400, 1), roll_drag(&r, 100, 0), roll_lift(&r, t, 5);
        for (; t < 2000; t += 5) turn(t, 0);
        OK(r.top == 3000 - 1328 && roll_rests(&r), "nor with a flick: %d", r.top);
        roll_paper(&r, r.window, 2000, -1, 0);
        for (; t < 3000; t += 5) turn(t, 0);
        OK(r.top == 2000 - 1328 && r.hi == 2000, "rows taken away at the end: %d", r.top);
        begin(500, 0);
        OK(turn(0, 0) == ROLL_STILL && turn(1, 0) == ROLL_MOVED && r.hi == 500, "a short paper");
        roll_drag(&r, 1000, 1), roll_drag(&r, 300, 0), roll_lift(&r, 5, 5);
        OK(turn(400, 0) == ROLL_STILL && r.top == 0, "stays");
        begin(0, 0);
        OK(!roll_ask(&r, &a, &b) && roll_ready(&r) && turn(0, 0) != ROLL_ROWS, "no rows: nothing to ask");
    }
    { /* rows that change: the ones he sees are shown again, alone; and every row he ever sees is the new one */
        double t = 0;
        begin(48000, 5000);
        for (; t < 500; t += 5) turn(t, 0);
        ring.truth = 1, roll_stale(&r, 5100, 5196);
        OK(roll_ask(&r, &a, &b) && a == 5100 && b == 5196, "only this row is asked for");
        r.next = 0, r.at = 5050;
        OK(roll_step(&r, t, &a, &b) == ROLL_STILL, "while the app paints there nobody looks");
        r.at = 5000, roll_filled(&r, r.ask_id);
        OK(roll_step(&r, t, &a, &b) == ROLL_ROWS && a == 5100 && b == 5196, "then only this row: %d to %d", a, b);
        ring.truth = 2, roll_stale(&r, 0, 48000);
        for (int i = 0; i < 100; i++) t += 5, turn(t, 0);
        roll_to(&r, 6000);
        for (; t < 9000; t += 5) turn(t, 0);
        int old = 0;
        for (int i = r.lo; i < r.hi; i++) old += ring.version[i % WIRE_RING] != 2 || ring.row[i % WIRE_RING] != i;
        OK(!old && r.top == 6000, "no row of before is left: %d", old);
    }
    { /* sent to a place: only what is missing is asked for, and nobody sees the rows that changed as they were before */
        double t = 0;
        begin(48000, 5000);
        for (; t < 500; t += 5) turn(t, 0);
        int had = asks, seen = 0;
        ring.truth = 1, roll_paper(&r, r.window, 48000, 5200, 0), roll_stale(&r, 6300, 6400);
        for (; t < 1500; t += 5) if (turn(t, 40) == ROLL_MOVED && ++seen) for (int i = 6300; i < 6400; i++) if (ring.version[i % WIRE_RING] != 1) { OK(0, "row %d is shown as it was before", i); break; }
        OK(r.top == 5200 && seen == 1 && roll_rests(&r), "it is there, in one step: %d after %d", r.top, seen);
        OK(asks - had == 2 && roll_next(&r) > 1e17, "the changed rows and those ahead, %d questions, and then nothing more", asks - had);
    }
    { /* a finger stops the run; that touch presses nothing. Two quick flicks add up, but not over 4 screens a second */
        double t = 0;
        begin(480000, 0);
        for (; t < 100; t += 5) turn(t, 0);
        roll_drag(&r, 900, 1), roll_lift(&r, t, 3);
        for (; t < 400; t += 5) turn(t, 0);
        int top = r.top;
        double carried = coast_speed(&r.run, t);
        OK(roll_landed(&r, t) == 1 && r.at == top, "it stops where he sees it");
        OK(roll_landed(&r, t) == 0, "a second touch may press");
        r.carry = carried, roll_drag(&r, 900, 1), roll_lift(&r, t + 100, 3);
        OK(fabs(r.run.v - 3 - carried) < 1e-9, "quick flicks add up: %.2f", r.run.v);
        roll_landed(&r, t), roll_drag(&r, 900, 1), roll_lift(&r, t + 50, 5);
        OK(r.run.v <= 4 * 1.328 + 1e-9, "four screens a second at most: %.2f", r.run.v);
        roll_landed(&r, t), roll_drag(&r, 900, 1), roll_lift(&r, t + 400, .2);
        OK(!r.run.on, "a slow lift: it stays");
    }
    for (int place = -1; place < 9000; place += 5061) { /* the app says something new about its paper while his finger holds it */
        double t = 0;
        begin(48000, 5000);
        for (; t < 500; t += 5) turn(t, 0);
        roll_landed(&r, t), roll_drag(&r, 1000, 1), roll_drag(&r, 900, 0);
        roll_paper(&r, (box){0, 0, 1072, 1448}, 48000, place, 1);
        OK(r.finger && r.at == (place < 0 ? 5100 : place), "the finger keeps it: %d at %.0f", r.finger, r.at);
        roll_drag(&r, 700, 0);
        OK(r.at == (place < 0 ? 5300 : place + 200), "and goes on from there: %.0f", r.at);
        roll_lift(&r, t, 3);
        OK(r.run.on, "and it runs on");
        double run_end = r.run.end;
        roll_paper(&r, (box){0, 120, 1072, 1328}, 48000, -1, 1);
        OK(r.run.on && r.run.end == run_end, "a run goes on when it shall stay");
        roll_paper(&r, r.window, 48000, 700, 0);
        OK(!r.run.on && r.at == 700, "without a finger it goes where the app says");
    }
    /* An app whose rows come from elsewhere, some of them late, in pieces, or never. His finger moves the page all the same, a run waits a second at most, nothing wrong is ever shown,
     * no question is asked again and again, and when all has come he sees all of it. */
    srand(7);
    for (int round = 0; round < 60; round++) {
        enum { ALL = 40000 };
        static uint8_t here[ALL];
        double t = 0, went = 0, held = 0, runs = 0; int down = 0, y = 700, news = 0, slow = rand() % 3 * 20;
        memset(here, 0, sizeof here), begin(ALL, rand() % ALL);
        int until = r.at + (round % 3 ? 3000 : 0); /* or nothing yet: a page that comes late, while he is far down in it */
        for (int i = (int)r.at; i < until && i < ALL; i++) here[i] = 1; /* what was sent ahead */
        for (int i = 0; i < 6000; i++) {
            t += 5;
            if (rand() % 60 == 0) { if (down) roll_lift(&r, t, (rand() % 1000 - 500) / 100.); else roll_landed(&r, t), roll_drag(&r, y = 700, 1); down = !down; }
            else if (down && i % 3 == 0) roll_drag(&r, y += rand() % 201 - 130, 0);
            if (rand() % 100 == 0) { /* a piece comes, mostly where he is */
                int from = rand() % 4 ? (int)r.at + rand() % 4000 - 2000 : rand() % ALL, to = from + rand() % 1500;
                from = from < 0 ? 0 : from, to = to > ALL ? ALL : to;
                if (from < to) memset(here + from, 1, (size_t)(to - from)), roll_stale(&r, from, to), news++;
            }
            if (ring.id && r.ask_id != ring.id) ring.id = 0;
            if (ring.id && t >= ring.due) { /* the first piece of the strip that is there */
                int f = ring.from, e;
                while (f < ring.to && !here[f]) f++;
                for (e = f; e < ring.to && here[e]; e++) {}
                for (int k = ring.from; k < ring.to; k++) ring.row[k % WIRE_RING] = here[k] ? k : -2; /* it paints nothing there */
                roll_part(&r, ring.id, f, e), ring.id = 0;
            }
            int was = r.top, before = asks;
            ask(t, slow);
            int what = roll_step(&r, t, &a, &b);
            if (what == ROLL_MOVED) OK(honest(), "round %d: a row is shown that is not there", round);
            if (what == ROLL_ROWS) OK(there(a, b), "round %d: rows are shown that are not there", round);
            ask(t, slow), news += asks > before && r.top != was;
            int want = (int)lround(r.at);
            if (!down || r.top != was || want == r.top) held = t;
            if (!r.run.on || r.top != was) runs = t;
            OK(t - held <= ROLL_MS + ROLL_PAINTS + slow + 10, "round %d: the page sticks to the glass for %.0f ms while he pulls", round, t - held);
            OK(t - runs <= ROLL_WAITS + ROLL_MS + 20, "round %d: a run stands for %.0f ms", round, t - runs);
            went += abs(r.top - was);
        }
        OK(asks < news * 14 + 400, "round %d: %d questions for %d pieces of news", round, asks, news);
        if (down) roll_lift(&r, t, 0);
        memset(here, 1, sizeof here), roll_stale(&r, 0, ALL);
        for (int i = 0; i < 600; i++) turn(t += 5, 10);
        OK(roll_rests(&r) && whole() && went > 1000, "round %d: when all has come he sees all of it", round);
        int had = asks;
        for (int i = 0; i < 600; i++) turn(t += 5, 10);
        OK(asks == had && roll_next(&r) > 1e17, "round %d: then it is quiet", round);
    }
    for (int glides = 0; glides < 2; glides++) { /* he goes on over a paper of which the app has nothing yet, and it says so at once: it is asked with each step, not at each place in between */
        double t = 1000, came = 0; int steps = 0, was = 0;
        begin(30000, 0);
        while (!r.seen) turn(t += 5, 0);
        roll_landed(&r, t), roll_drag(&r, 1300, 1);
        for (int i = 0; i < 100; i++) t += 13, roll_drag(&r, 1300 - 60 * i, 0), turn(t, 0); /* fast: past all that is there */
        if (glides) roll_lift(&r, t, 6);
        if (ring.id) roll_part(&r, ring.id, 0, 0), ring.id = 0;
        asks = 0;
        for (int i = 0; i < 120; i++) {
            t += 13, was = r.top;
            if (!glides) roll_drag(&r, 1300 - 60 * (100 + i), 0);
            for (int k = 0; k < 4; k++) {
                int f, e, id = roll_ask(&r, &f, &e);
                if (id) asks++, roll_part(&r, id, 0, 0);
            }
            roll_step(&r, t, &a, &b), steps += r.top != was;
        }
        OK(steps > 1 && asks <= 3 * steps + 3, "glides %d: %d questions in %d steps over what is not there", glides, asks, steps);
        roll_stale(&r, 0, r.rows); /* now it has them */
        for (came = t; !whole() && t < came + 2000; ) turn(t += 5, 10);
        OK(t - came <= ROLL_MS + 40, "glides %d: they are there after %.0f ms", glides, t - came);
    }
    srand(4); /* anything he and the app can do, in any order: never a hole, never an old row at rest */
    for (int round = 0; round < 40; round++) {
        double t = 0; int down = 0, y = 700;
        begin(500 + rand() % 60000, rand() % 60000);
        for (int i = 0; i < 1500; i++) {
            t += 1 + rand() % 30;
            switch (rand() % 40) {
            case 0: ring.truth++, a = rand() % (r.rows + 1), roll_stale(&r, a, a + rand() % 3000); break;
            case 1: roll_to(&r, rand() % (r.rows + 1)), down = 0; break;
            case 2: roll_paper(&r, r.window, r.rows + rand() % 900 - 400, -1, 0); break;
            case 3: roll_paper(&r, r.window, r.rows, rand() % 2 ? -1 : rand() % (r.rows + 1), 1), down = r.finger; break;
            default: if (rand() % 6 == 0) { if (down) roll_lift(&r, t, (rand() % 1000 - 500) / 100.); else roll_landed(&r, t), roll_drag(&r, y = 700, 1); down = !down; }
                     else if (down) roll_drag(&r, y += rand() % 201 - 100, 0);
            }
            if (ring.id && r.ask_id != ring.id) ring.id = 0; /* the answer comes, and is not wanted any more */
            turn(t, rand() % 80);
            OK(r.hi - r.lo <= WIRE_RING && r.lo >= 0 && r.lo <= r.hi && r.hi <= r.rows, "the ring: %d to %d", r.lo, r.hi);
        }
        if (down) roll_lift(&r, t, 0);
        for (int i = 0; i < 2000; i++) turn(t += 5, 10);
        OK(!r.rows || (roll_rests(&r) && roll_ready(&r) && r.seen && whole()), "round %d: it comes to rest", round);
    }
    printf("roll: %d checks, %d failed\n", n, bad);
    return bad > 0;
}
