#include "acts.h"
#include "data_acts.h"
#include <string.h>
enum { SIDE = 40 };

void act_begin(act_play *a, int act, double now) { *a = (act_play){act + 1, 0, acts[act].times, now + pictures[acts[act].first].ms}; }
int act_goes(act_play *a, double now) {
    if (!a->act || now < a->at) return 0;
    const int act = a->act - 1;
    if (++a->picture == acts[act].n) { a->picture = 0; if (!--a->left) { a->act = 0, a->at = 0; return 1; } }
    return a->at = now + pictures[acts[act].first + a->picture].ms, 1;
}
box act_box(int act, int middle, int foot, int s) { return (box){middle - SIDE / 2 * s, foot - acts[act].foot * s - s, SIDE * s + 2 * s, acts[act].foot * s + s}; }
static int dot(const unsigned char *d, int x, int y) { return x < 0 || y < 0 || x >= SIDE || y >= SIDE ? 0 : d[y * SIDE + x]; }
static int dark(int c) { return c == 2 || c == 4; }
void act_draw(paper *p, int act, int picture, int middle, int foot, int s) {
    unsigned char d[SIDE * SIDE];
    const unsigned char *from = runs + pictures[acts[act].first + picture % acts[act].n].at;
    for (int k = 0; k < SIDE * SIDE; from++) memset(d + k, *from >> 5, (size_t)(*from & 31)), k += *from & 31;
    const uint8_t ink = kit_now()->line, white = kit_now()->board;
    const int x0 = middle - SIDE / 2 * s, y0 = foot - acts[act].foot * s, line = s < 6 ? 2 : 3, deep = 2 * s;
    for (int t = deep; t > 0; t--) for (int y = 0; y < acts[act].foot; y++) for (int x = 0; x < SIDE; x++) { /* what is solid throws the side of our blocks */
        const int c = dot(d, x, y);
        if (c == 1 || c == 2) kit_fill(p, (box){x0 + x * s + t, y0 + y * s - t / 2, s, s}, ink);
    }
    for (int y = 0; y < acts[act].foot; y++) for (int x = 0; x < SIDE; x++) {
        const int c = dot(d, x, y);
        const box b = {x0 + x * s, y0 + y * s, s, s};
        if (!c) continue;
        kit_fill(p, b, dark(c) ? ink : white);
        if (dark(c)) continue;
        if (dot(d, x - 1, y) != c && !dark(dot(d, x - 1, y))) kit_fill(p, (box){b.x, b.y, line, s}, ink);
        if (dot(d, x + 1, y) != c && !dark(dot(d, x + 1, y))) kit_fill(p, (box){b.x + s - line, b.y, line, s}, ink);
        if (dot(d, x, y - 1) != c && !dark(dot(d, x, y - 1))) kit_fill(p, (box){b.x, b.y, s, line}, ink);
        if (dot(d, x, y + 1) != c && !dark(dot(d, x, y + 1))) kit_fill(p, (box){b.x, b.y + s - line, s, line}, ink);
    }
}
