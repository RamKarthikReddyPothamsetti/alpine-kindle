/* removebox.h: the one question before a thing is removed, in Notes, Files, Books and Video.
 * A hand-drawn box beside the row: the question, Remove and Cancel. Cancel, a tap elsewhere
 * or a swipe closes it; ignore_lift is 1 when opened from a 600 ms hold still down, so that
 * finger's moves and lift are ignored. Returns 1 for Remove. Needs ui.h (handui.h, pill). */
#ifndef REMOVEBOX_H
#define REMOVEBOX_H

static int remove_box_ask(rect thing, const char *ask, int ignore_lift) {
    const int w = 480;
    rect b = hand_menu_box(thing, 2, w, 760);
    int bw = (b.w - 68) / 2;
    rect r_rm = {b.x + 26, b.y + 96, bw, 82};
    rect r_ca = {r_rm.x + bw + 16, r_rm.y, bw, r_rm.h};
    int x0 = thing.x < b.x ? thing.x : b.x, y0 = thing.y < b.y ? thing.y : b.y;
    int x1 = thing.x + thing.w > b.x + b.w ? thing.x + thing.w : b.x + b.w;
    int y1 = thing.y + thing.h > b.y + b.h ? thing.y + thing.h : b.y + b.h;
    x0 -= 18, y0 -= 18, x1 += 18, y1 += 18;
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > W) x1 = W;
    if (y1 > H) y1 = H;
    press_off();
    snapshot under = snap(x0, y0, x1 - x0, y1 - y0);
    hand_on(), pen_seed(630);
    pen_shape(PEN_P({thing.x + 4.f, thing.y + 6.f}, {thing.x + thing.w - 4.f, thing.y + 4.f},
                    {thing.x + thing.w - 6.f, thing.y + thing.h - 6.f}, {thing.x + 6.f, thing.y + thing.h - 5.f}), 5, -1);
    hand_bubble(b, thing, 760);
    char fit[96];
    text_fit(&f_ui_bold, 34, ask, b.w - 52, fit, sizeof fit);
    text_center(&f_ui_bold, 34, b.x + b.w / 2, b.y + 24, fit, BLACK);
    pill(r_rm, "Remove", 0);
    pill(r_ca, "Cancel", 0);
    refresh(x0, y0, x1 - x0, y1 - y0, WF_GC16, 0, 0);
    int res = 0, down = 0, dx = 0, dy = 0, moved = 0;
    for (;;) {
        event e = input_wait(-1);
        if (e.type == EV_POWER) { sleep_now(); continue; }
        if (e.type == EV_DOWN) {
            ignore_lift = 0;
            down = 1, dx = e.x, dy = e.y, moved = 0;
            continue;
        }
        if (e.type == EV_MOVE) {
            if (ignore_lift) continue;
            if (down && (abs(e.x - dx) >= GEST_DEAD || abs(e.y - dy) >= GEST_DEAD)) moved = 1;
            continue;
        }
        if (e.type != EV_TAP) continue;
        if (ignore_lift) { ignore_lift = 0; continue; }
        down = 0;
        if (e.x == -1000 && e.y == -1000) continue;
        if (gest_nav(&e) == 1 || hit(back_btn, e.x, e.y)) break;
        if (moved || gest_moved(&e)) {
            if (gest_moved(&e) || abs(e.ux - e.x) >= GEST_DEAD || abs(e.uy - e.y) >= GEST_DEAD) break; /* a swipe closes it */
            moved = 0;
            continue;
        }
        res = hit(r_rm, e.x, e.y) && !hit(r_ca, e.x, e.y);
        break;
    }
    press_forget();
    unsnap(&under);
    refresh(x0, y0, x1 - x0, y1 - y0, WF_GL16, 0, 0);
    return res;
}

static int remove_box(rect thing, int ignore_lift) { return remove_box_ask(thing, "Are you sure?", ignore_lift); }

#endif
