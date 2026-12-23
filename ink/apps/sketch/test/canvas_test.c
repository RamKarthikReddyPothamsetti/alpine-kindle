/* canvas_test.c: the pen and the steps of canvas.c, without Ink. Ends with "N checks, M failed". With an argument: only the times, for the Kindle too. */
#include "canvas.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static int checks, failed;
#define CHECK(good, ...) do { checks++; if (!(good)) { failed++; printf("FAILED: " __VA_ARGS__), puts(""); } } while (0)
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static const size_t ALL = (size_t)CANVAS_W * CANVAS_H;
static uint32_t hash(const uint8_t *p) { uint32_t h = 2166136261u; for (size_t i = 0; i < ALL; i++) h = (h ^ p[i]) * 16777619u; return h; }
static int ink_dots(const uint8_t *p) { int n = 0; for (size_t i = 0; i < ALL; i++) n += p[i] != 255; return n; }
static float rnd(void) { return (float)rand() / (float)RAND_MAX; }

/* A line through `n` places, as a finger gives them: so many dots apart. */
static box stroke(canvas *c, int tool, float x, float y, float dx, float dy, int n, float wobble) {
    box all, b;
    canvas_begin(c, tool, x, y, &b), all = b;
    for (int i = 1; i <= n; i++) { x += dx + wobble * (rnd() - .5f), y += dy + wobble * (rnd() - .5f), canvas_to(c, x, y, &b), all = box_join(all, b); }
    canvas_end(c, x, y, &b);
    return box_join(all, b);
}
static int outside(const uint8_t *a, const uint8_t *b, box in) { /* dots that differ although they lie outside `in` */
    int bad = 0;
    for (int y = 0; y < CANVAS_H; y++) for (int x = 0; x < CANVAS_W; x++) if (!box_has(in, x, y) && a[(long)y * CANVAS_W + x] != b[(long)y * CANVAS_W + x]) bad++;
    return bad;
}

int main(int argc, char **argv) {
    (void)argv;
    kit_open(getenv("INK_FONTS") ? getenv("INK_FONTS") : "");
    canvas *c = canvas_open();
    if (!c) return puts("no memory"), 1;
    uint8_t *d = canvas_dots(c), *keep = malloc(ALL), *was = malloc(ALL);
    if (argc > 1) { /* the cost of one line, as the Kindle would feel it */
        static const char *name[TOOLS] = {"fine", "pen", "marker", "eraser"};
        for (int t = 0; t < TOOLS; t++) {
            double a = now();
            int lines = 40;
            for (int i = 0; i < lines; i++) stroke(c, t, 60 + (float)(i % 5) * 150, 100 + (float)(i / 5) * 140, 6, 2, 100, 3); /* 640 dots long, as 100 places */
            printf("%-7s a line of 640 dots from 100 places: %.2f ms\n", name[t], (now() - a) / lines);
        }
        double a = now();
        paper p = {malloc((size_t)1088 * 1448), 1072, 1448, 1088, {0, 0, 1072, 1448}};
        memset(p.px, 255, (size_t)1088 * 1448);
        for (int i = 0; i < 20; i++) canvas_show(c, &p, 104, i & 1);
        printf("the whole canvas on a page: %.2f ms\n", (now() - a) / 20);
        return 0;
    }

    /* the pen */
    box b;
    memset(keep, 255, ALL);
    canvas_begin(c, TOOL_PEN, 300, 300, &b);
    CHECK(d[300 * CANVAS_W + 300] == 0 && box_has(b, 300, 300), "a finger that lands leaves a dot at once");
    canvas_end(c, 300, 300, &b);
    CHECK(canvas_steps(c) == 1, "and that is one step");
    memcpy(keep, d, ALL);
    box lay = stroke(c, TOOL_PEN, 100, 100.4f, 8, 0, 100, 0);
    int n = ink_dots(d);
    CHECK(n > 100 * 8 * 5 / 8 && n < 100 * 8 * 9, "a line of 800 by 7 dots has about 5600 dots of ink (%d)", n);
    CHECK(!outside(keep, d, lay), "no dot changes outside the box that was told: %d", outside(keep, d, lay));
    float cover = 0; /* the ink in one column across a level line: the width of the pen, whatever the edge */
    for (int y = 90; y < 112; y++) cover += (255 - d[y * CANVAS_W + 500]) / 255.f;
    CHECK(fabsf(cover - 7) < .6f, "the line is 7 dots wide (%.2f)", cover);
    int greys = 0, other = 0;
    for (int y = 90; y < 112; y++) { int v = d[y * CANVAS_W + 500]; greys += v != 0 && v != 255; other += v != 0 && v != 255 && v != 85 && v != 170; }
    CHECK(greys >= 1 && greys <= 4 && !other, "the edge is in the four greys of the kit, on each side one or two dots (%d, %d)", greys, other);
    float mass = 0, sum = 0;
    for (int y = 90; y < 112; y++) { float ink = (255 - d[y * CANVAS_W + 500]) / 255.f; mass += ink * (float)y, sum += ink; }
    CHECK(fabsf(mass / sum - 100.4f) < .3f, "the line lies where it was told: %.2f for 100.4", mass / sum);
    int worst = 0;
    for (int x = 130; x < 870; x += 10) { int row = 0; for (int y = 94; y < 106; y++) row += 255 - d[y * CANVAS_W + x]; if (abs(row - 7 * 255) > worst) worst = abs(row - 7 * 255); }
    CHECK(worst < 255 * 1.3f, "the width is the same all along (the most it is off: %.2f dots)", worst / 255.);

    /* a smooth curve through a few places has no corners: the points that lie farthest from the places stay near them */
    memset(d, 255, ALL), canvas_fresh(c);
    canvas_begin(c, TOOL_PEN, 200, 500, &b);
    float place[6][2] = {{200, 500}, {260, 470}, {330, 480}, {380, 540}, {440, 560}, {520, 520}};
    for (int i = 1; i < 6; i++) canvas_to(c, place[i][0], place[i][1], &b);
    canvas_end(c, 520, 520, &b);
    CHECK(d[470 * CANVAS_W + 262] < 255 || d[472 * CANVAS_W + 260] < 255 || d[474 * CANVAS_W + 260] < 255, "the line goes through the places it was given");
    CHECK(d[520 * CANVAS_W + 520] != 255, "and ends at the last one");

    /* steps */
    memset(d, 255, ALL), canvas_fresh(c);
    uint32_t seen[100];
    int made = 0;
    seen[0] = hash(d);
    for (int i = 0; i < 60; i++) {
        if (i % 9 == 8) stroke(c, TOOL_ERASER, 100 + (float)i * 5, 80 + (float)(i / 7) * 120, 9, 1, 30, 0);
        else stroke(c, i % 3, 80 + (float)(i % 7) * 120, 80 + (float)(i / 7) * 120, 7, 3, 20, 4);
        if (hash(d) != seen[made]) seen[++made] = hash(d); /* a line that changes nothing is no step */
    }
    CHECK(canvas_steps(c) == made && made >= 55, "60 lines are %d steps, those that changed something (%d)", made, canvas_steps(c));
    memcpy(was, d, ALL);
    int ok = 1, undone = 0;
    for (int i = made - 1; canvas_undo(c, &b); i--, undone++) if (hash(d) != seen[i]) ok = 0;
    CHECK(undone == made && ink_dots(d) == 0 && ok, "taken back one by one, each page is as it was; in the end it is white (%d of %d)", undone, made);
    int redone = 0;
    for (; canvas_redo(c, &b); redone++) {}
    CHECK(redone == made && !memcmp(d, was, ALL), "and done again, dot for dot");
    for (int i = 0; i < 3; i++) canvas_undo(c, &b);
    canvas_begin(c, TOOL_PEN, 50, 50, &b), canvas_end(c, 90, 90, &b);
    CHECK(!(canvas_can(c) & CAN_REDO) && canvas_steps(c) == made - 2, "a new line ends what could be done again");

    /* a line that is taken away by the system */
    memset(d, 255, ALL), canvas_fresh(c);
    stroke(c, TOOL_PEN, 100, 100, 10, 0, 30, 0);
    uint32_t before = hash(d);
    int steps = canvas_steps(c);
    canvas_begin(c, TOOL_MARKER, 120, 400, &b);
    for (int i = 1; i < 30; i++) canvas_to(c, 120 + (float)i * 9, 400 + (float)i * 5, &b);
    CHECK(hash(d) != before, "a line in the making is on the page");
    canvas_cancel(c, &b);
    CHECK(hash(d) == before && canvas_steps(c) == steps && !canvas_drawing(c), "a line that never was leaves nothing, not even a step");

    /* Clear is one step */
    canvas_wipe(c, &b);
    CHECK(ink_dots(d) == 0 && box_has(b, 400, 120), "Clear makes it all white");
    canvas_undo(c, &b);
    CHECK(hash(d) == before, "and one step back brings it all again");
    canvas_wipe(c, &b), canvas_wipe(c, &b);
    CHECK(canvas_steps(c) == steps + 1 && box_empty(b), "Clear on a white page is no step");

    /* the eraser */
    memset(d, 255, ALL), canvas_fresh(c);
    stroke(c, TOOL_MARKER, 100, 600, 8, 0, 80, 0);
    CHECK(d[600 * CANVAS_W + 400] == 0, "marker");
    stroke(c, TOOL_ERASER, 300, 600, 4, 0, 40, 0);
    CHECK(d[600 * CANVAS_W + 400] == 255 && d[600 * CANVAS_W + 120] == 0 && d[610 * CANVAS_W + 400] == 255, "the eraser makes white and nothing else");

    /* the place of a line is not the finger's alone: strokes at the edges and beyond are cut, not wrong */
    memset(d, 255, ALL), canvas_fresh(c);
    stroke(c, TOOL_MARKER, -30, -20, 30, 30, 60, 0);
    stroke(c, TOOL_ERASER, CANVAS_W - 30, CANVAS_H - 20, 30, 30, 20, 0);
    stroke(c, TOOL_PEN, 5, 5, 0, 0, 0, 0);
    CHECK(d[0] != 255 || d[CANVAS_W + 1] != 255, "the corner can be drawn on");

    /* many steps: the oldest go, never fewer than 50 of the usual ones */
    memset(d, 255, ALL), canvas_fresh(c);
    for (int i = 0; i < 700; i++) { stroke(c, TOOL_PEN, 30 + rnd() * 900, 30 + rnd() * 1200, 5, 7, 40, 5); if (i >= 640) seen[i - 640] = hash(d); }
    CHECK(canvas_steps(c) >= 50 && canvas_steps(c) <= 600, "700 lines: %d steps are kept", canvas_steps(c));
    ok = 1;
    for (int i = 58; i >= 0; i--) { canvas_undo(c, &b); if (hash(d) != seen[i]) ok = 0; }
    CHECK(ok, "the last 59 of them are taken back exactly");
    /* the worst case: lines of noise over the whole page */
    memset(d, 255, ALL), canvas_fresh(c);
    for (int i = 0; i < 60; i++) { stroke(c, TOOL_ERASER + 0 * i, rnd() * 100, rnd() * 100, 12 + rnd() * 3, 14 + rnd() * 3, 80, 60); stroke(c, TOOL_MARKER, rnd() * 1000, rnd() * 1300, -9, 11, 100, 90); }
    CHECK(canvas_steps(c) >= 50, "120 lines over all the page: %d steps are kept", canvas_steps(c));
    for (int i = canvas_steps(c); i > 0; i--) canvas_undo(c, &b);
    CHECK(ink_dots(d) == 0 || canvas_steps(c) == 0, "and taken back until the page is white or the oldest step is reached");

    /* a page that was filled from a file has no steps */
    stroke(c, TOOL_PEN, 100, 100, 5, 5, 10, 0);
    canvas_fresh(c);
    CHECK(canvas_steps(c) == 0 && !canvas_can(c), "a new page has no steps");
    canvas_close(c);
    printf("%d checks, %d failed\n", checks, failed);
    return failed != 0;
}
