/* slide.h: the space bar as a 2D trackpad (apps/SPEC-keys.md section 1).
 * Pure, so any app with Inkwell's keyboard can share it with the Terminal. */
#ifndef SLIDE_H
#define SLIDE_H

#define SLIDE_X 24
#define SLIDE_Y 36
#define SLIDE_MAX 64 /* keys in one write; more are dropped */

/* Steps due from anchor (*ax, *ay) to the finger's newest place (x, y).
 * Returns the signed step count (0 if none, not cut to SLIDE_MAX), sets
 * *horizontal to 1 (right/left) or 0 (down/up) when non-zero, and moves
 * the anchor: the winning axis by whole steps, the other to the finger so
 * slanted drift is forgotten. */
static int slide_step(int *ax, int *ay, int x, int y, int *horizontal) {
    int dx = x - *ax, dy = y - *ay;
    long long adx = dx < 0 ? -(long long)dx : dx;
    long long ady = dy < 0 ? -(long long)dy : dy;
    if (adx >= SLIDE_X && adx * SLIDE_Y >= ady * SLIDE_X) {
        int n = dx / SLIDE_X;
        *ax += SLIDE_X * n;
        *ay = y;
        if (horizontal) *horizontal = 1;
        return n;
    }
    if (ady >= SLIDE_Y) {
        int n = dy / SLIDE_Y;
        *ay += SLIDE_Y * n;
        *ax = x;
        if (horizontal) *horizontal = 0;
        return n;
    }
    return 0;
}

#endif
