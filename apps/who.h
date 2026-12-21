/* who.h: the figure on a title line plays its few pictures when tapped. The drawing side is in handui.h /
 * hand_pics.h; the event path is inkshell.h (lines marked "who"). One common box, a saved still copy for the
 * safety check, a saved background so only the figure changes, fast updates in that box, and no waiting. */
#ifndef WHO_H
#define WHO_H

#define WHO_FRAME_MS 150.0
#define WHO_PAD 12

static struct {
    int ok, drawing, pending, pend_x, pend_y;
    int bx, by, bw, bh, wb;
    unsigned char *bg, *saved, *shown;
    const unsigned char *still;
    const unsigned char *const *frames;
    int nframes;
    unsigned char *fb_put;
    int anim_on, anim_frame;
    double anim_start, anim_next;
} who;
static struct { int x, y, w, h; } who_btn[16];
static int who_nbtn;

static void who_clear_bufs(void) {
    free(who.bg), free(who.saved), free(who.shown);
    who.bg = who.saved = who.shown = 0;
    who.ok = who.drawing = who.pending = who.anim_on = 0;
}
static void who_buttons_reset(void) { who_nbtn = 0; }
static void who_button_add(int x, int y, int w, int h) {
    if (who_nbtn < (int)(sizeof who_btn / sizeof *who_btn)) who_btn[who_nbtn++] = (typeof(*who_btn)){x, y, w, h};
}
static int who_button_hit(int x, int y) {
    for (int i = 0; i < who_nbtn; i++)
        if (x >= who_btn[i].x && x < who_btn[i].x + who_btn[i].w && y >= who_btn[i].y && y < who_btn[i].y + who_btn[i].h) return 1;
    return 0;
}
static void who_copy_from_fb(unsigned char *buf) {
    for (int j = 0; j < who.bh; j++) memcpy(buf + (size_t)j * who.bw, fb + (size_t)(who.by + j) * PITCH + who.bx, who.bw);
}
static void who_copy_to_fb(const unsigned char *buf) {
    for (int j = 0; j < who.bh; j++) memcpy(fb + (size_t)(who.by + j) * PITCH + who.bx, buf + (size_t)j * who.bw, who.bw);
}
static int who_rows_same(const unsigned char *buf) {
    for (int j = 0; j < who.bh; j++)
        if (memcmp(fb + (size_t)(who.by + j) * PITCH + who.bx, buf + (size_t)j * who.bw, who.bw)) return 0;
    return 1;
}

static void who_begin_put(const unsigned char *still, int pic_x, int pic_y, int wb, int h, int at_x, int at_y,
                          const unsigned char *const *frames, int nframes) {
    who.pending = who.drawing = who.anim_on = 0;
    who.ok = 0;
    int bx = at_x + pic_x, by = at_y + pic_y, bw = wb * 8;
    if (bx < 0 || by < 0 || bx + bw > W || by + h > H || nframes <= 0 || !frames) return;
    unsigned char *a = malloc((size_t)bw * h), *b = malloc((size_t)bw * h), *c = malloc((size_t)bw * h);
    if (!a || !b || !c) { free(a), free(b), free(c); return; }
    free(who.bg), free(who.saved), free(who.shown);
    who.bg = a, who.saved = b, who.shown = c;
    who.bx = bx, who.by = by, who.bw = bw, who.bh = h, who.wb = wb;
    who.still = still, who.frames = frames, who.nframes = nframes;
    who_copy_from_fb(who.bg);
    who.drawing = 1;
}
static void who_end_put(void) {
    if (!who.drawing) return;
    who_copy_from_fb(who.saved);
    who.fb_put = fb;
    who.ok = 1, who.drawing = 0;
}
static void who_page_forget(void) {
    who_clear_bufs();
    who_nbtn = 0;
}

/* Whole rows, one byte a dot: the same as the still picture put down, and on the page it was put on. */
static int who_safe(void) {
    return who.ok && fb == who.fb_put && who.saved && who_rows_same(who.saved);
}
static int who_inside(int x, int y) {
    return x >= who.bx - WHO_PAD && x < who.bx + who.bw + WHO_PAD && y >= who.by - WHO_PAD && y < who.by + who.bh + WHO_PAD;
}
static void who_blit(const unsigned char *bits) {
    const unsigned char *ink = bits, *mask = bits + (size_t)who.wb * who.bh;
    for (int j = 0; j < who.bh; j++) {
        unsigned char *row = fb + (size_t)(who.by + j) * PITCH + who.bx;
        for (int i = 0; i < who.wb; i++) {
            unsigned m = mask[(size_t)j * who.wb + i], k = ink[(size_t)j * who.wb + i];
            if (!m) continue;
            for (int b = 0; b < 8; b++)
                if (m & (128u >> b)) row[i * 8 + b] = k & (128u >> b) ? BLACK : WHITE;
        }
    }
}
static void who_refresh(void) { refresh(who.bx, who.by, who.bw, who.bh, WF_A2, 0, 0); }
static void who_frame_draw(int i) {
    who_copy_to_fb(who.bg);
    who_blit(who.frames[i]);
    who_copy_from_fb(who.shown);
    who_refresh();
}
static void who_still_show(void) {
    who_copy_to_fb(who.saved);
    who_refresh();
    who.anim_on = 0;
}

/* A new touch: a move that is playing stops at once on its still picture. */
static void who_touch(void) {
    who.pending = 0;
    if (!who.anim_on) return;
    if (who.ok && fb == who.fb_put && who_rows_same(who.shown)) who_still_show();
    else who.anim_on = 0, who.ok = 0;
}
static void who_drop(void) { who.pending = 0; }
static void who_cancel_all(void) {
    who_clear_bufs();
    who_nbtn = 0;
}
static int who_holding(void) { return who.pending; }

/* Landing on the figure (without a button there, and with the still picture untouched): hold its finger's down. */
static int who_capture(int x, int y) {
    if (who_button_hit(x, y) || !who_inside(x, y) || !who_safe()) return 0;
    who.pending = 1, who.pend_x = x, who.pend_y = y;
    return 1;
}
/* Lift: 1 = the tap plays the figures and is swallowed; 0 = give the finger back to the app as always. */
static int who_lift(int x, int y, int moved) {
    if (!who.pending) return 0;
    who.pending = 0;
    if (moved >= GEST_DEAD || !who_inside(who.pend_x, who.pend_y) || !who_inside(x, y) || who_button_hit(who.pend_x, who.pend_y) || !who_safe()) return 0;
    who.anim_on = 1, who.anim_frame = 0;
    who.anim_start = who.anim_next = sh_dev_steady_ms();
    who.anim_next += WHO_FRAME_MS;
    who_frame_draw(0);
    return 1;
}

/* How much of the next wait is left before the next picture. */
static int who_slice(int slice) {
    if (!who.anim_on) return slice;
    double left = who.anim_next - sh_dev_steady_ms();
    if (left <= 0) return 0;
    int ms = (int)ceil(left);
    return ms < slice ? ms : slice;
}
static void who_tick(void) {
    if (!who.anim_on) return;
    double now = sh_dev_steady_ms();
    if (now < who.anim_next) return;
    if (!who.ok || fb != who.fb_put || !who_rows_same(who.shown)) { who.anim_on = 0, who.ok = 0; return; }
    int idx = (int)((now - who.anim_start) / WHO_FRAME_MS);
    if (idx >= who.nframes) { who_still_show(); return; }
    if (idx <= who.anim_frame) idx = who.anim_frame + 1;
    who.anim_frame = idx;
    who.anim_next = who.anim_start + (idx + 1) * WHO_FRAME_MS;
    who_frame_draw(idx);
}
#endif
