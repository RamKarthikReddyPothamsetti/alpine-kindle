#ifndef INK_BOX_H
#define INK_BOX_H
typedef struct { int x, y, w, h; } box;
static inline int box_empty(box b) { return b.w <= 0 || b.h <= 0; }
static inline int box_has(box b, int x, int y) { return x >= b.x && x < b.x + b.w && y >= b.y && y < b.y + b.h; }
static inline box box_cut(box a, box b) {
    int x0 = a.x > b.x ? a.x : b.x, y0 = a.y > b.y ? a.y : b.y;
    long long ax = (long long)a.x + a.w, bx = (long long)b.x + b.w, ay = (long long)a.y + a.h, by = (long long)b.y + b.h; /* a place an app tells may be nonsense */
    int x1 = (int)(ax < bx ? ax : bx), y1 = (int)(ay < by ? ay : by);
    return (box){x0, y0, x1 > x0 ? x1 - x0 : 0, y1 > y0 ? y1 - y0 : 0};
}
static inline box box_join(box a, box b) {
    if (box_empty(a)) return b;
    if (box_empty(b)) return a;
    int x0 = a.x < b.x ? a.x : b.x, y0 = a.y < b.y ? a.y : b.y, x1 = a.x + a.w > b.x + b.w ? a.x + a.w : b.x + b.w, y1 = a.y + a.h > b.y + b.h ? a.y + a.h : b.y + b.h;
    return (box){x0, y0, x1 - x0, y1 - y0};
}
#endif
