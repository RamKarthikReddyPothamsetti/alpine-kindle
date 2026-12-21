/* gest.h: the finger rules every app of ours shares (apps/SPEC-1B.md section 0). Include it after ui.h. Places are app px. */
#ifndef GEST_H
#define GEST_H
#define GEST_DEAD 24  /* a finger that moved this far (2 mm) is no tap */
#define GEST_NAV 180  /* a sideways swipe, at least twice as wide as high */
#define GEST_EDGE 120 /* Back begins this near to the left edge, 10 mm (the owner, 20 Dec 2026: only from there) */

/* The finger of this EV_TAP moved too far to be a tap on a button. */
#ifdef INK_EVENT_MOVED
static int gest_moved(const event *e) { return ink_event_moved(e) >= GEST_DEAD; }
#else
static int gest_moved(const event *e) { return abs(e->ux - e->x) >= GEST_DEAD || abs(e->uy - e->y) >= GEST_DEAD; }
#endif
/* Both directions use the landing, never the current position. */
static int gest_edge(int x, int dx, int dy, int width) {
    if (abs(dx) < GEST_NAV || abs(dx) < 2 * abs(dy)) return 0;
    if (dx < 0) return x >= width - GEST_EDGE && x < width ? -1 : 0;
    return x >= 0 && x < GEST_EDGE;
}
static int gest_nav(const event *e) {
#ifdef INK_EVENT_MOVED
    if (sh_side) return gest_edge(e->y, e->uy - e->y, e->ux - e->x, H); /* the page lies sideways: right as he holds it is down on the glass */
#endif
    return gest_edge(e->x, e->ux - e->x, e->uy - e->y, W);
}
#endif
