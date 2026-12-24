/* inkshell.h: Desk's sheets and gestures (desk/shell.h) inside Inkwell's apps. Build contracts: apps/SPEC.md,
 * desk/SPEC-v3.md and desk/SPEC-1A.md.
 *
 * Included at the end of the patched eink.h (apps/eink.patch), so it sees eink.h's screen, touch and event queue.
 * After fb_open() the app owns only the screen below the blank margin: fb points at real row 40 and H is the real height
 * minus 40, as before. refresh() moves app rows down by 40. Touch is read here in real
 * px; the app gets app px (real y - 40, never negative). /run/own/touch keeps real px, as other apps expect.
 *
 * If the shell cannot start (its files, the screen, memory) or INK_NO_SHELL is set, ink_on stays 0 and every hook
 * below does nothing: the app runs exactly as upstream, on the whole screen.
 *
 * For the apps: ui.h's ink_set_kb_open() and ink_set_home_swipe(), below.
 *
 * Words: "real" row / y = from the top of the screen; "app" row / y = from the top of the app's area. */
#ifndef INKSHELL_H
#define INKSHELL_H
#include "shell.h"
#include "realkeys.h"

/* who: the figure on the title line plays on a tap (who.h) */
static void who_touch(void);
static void who_drop(void);
static int who_holding(void);
static int who_capture(int x, int y);
static int who_lift(int x, int y, int moved);
static int who_slice(int slice);
static void who_tick(void);
static void who_cancel_all(void);

#define INK_BAR SH_BAR_ROWS /* 40: existing inset page margin */
#define INK_CANCEL (-1000)  /* the place of the tap that ends a cancelled finger: it hits nothing */
#define INK_GO_HOME 13      /* the exit code that brings Desk back on its Home */
#define INK_DIR "/root/desk" /* where Desk keeps panel.bit and font.json; INK_SHELL_DIR overrides */

/* The record's own time. The Kindle's C library may use 64-bit times, so the kernel header names the fields. */
#ifndef input_event_sec
#define input_event_sec time.tv_sec
#define input_event_usec time.tv_usec
#endif

static int ink_on;                /* 1 while the shell runs; 0 = upstream behaviour */
static int ink_off;               /* real rows above the app's row 0: INK_BAR, or 0 while hidden or asleep */
static int ink_hidden;            /* 1 while the app owns the whole screen */
static int ink_stays;             /* INK_BAR_STAYS=1 (tests): keep the margin, ink_bar_hide() does nothing: the old geometry */
static int ink_real_h;            /* the screen's real height */
static unsigned char *ink_screen; /* real row 0 */
static unsigned char *ink_copy;   /* the app's area, off screen: while a sheet is up, and while asleep */
static int ink_ev_moved[EVQ];     /* the farthest each queued event's finger got from its landing */
static int ink_ev_mine[EVQ];      /* the event was pushed by ink_push_marked */
static int ink_asked;             /* the app asked for a refresh while a sheet was up */
static int ink_raw;               /* refresh() is called with real rows (the shell's own refreshes) */
static unsigned ink_epoch;        /* counts wakes and returns: a read that slept or was hidden must stop, its records are stale */
static void (*ink_night)(void);   /* sleep.h's draw_night, set by its constructor */

/* An app that goes on when he leaves it (apps/session.h sets these two; in every other app they stay as they are here). */
static int (*ink_hide)(int code); /* called where the app would end: 1 = it was hidden and shows again, 0 = it must end */
#define INK_KEYS_STRIP 160        /* px at the bottom of the screen: a tap there opens the hidden keys (apps/SPEC-keys.md section 2) */
static int ink_front = -1;        /* the socket to the process that shows the app: readable once that process has gone */
#define INK_FRONT_GONE (-1)       /* ink_hide's code then: nobody waits for one */

/* The finger (Inkwell follows one at a time). */
enum { INK_NONE, INK_APP, INK_SWALLOW, INK_HELD, INK_SHEET }; /* who gets it: nobody, the app, swallowed, held back, the sheet */
static int ink_fate;
static int ink_new;   /* it came down and has not had its first report yet */
static int ink_saved; /* /run/own/touch holds its newest place */
static int ink_lies, ink_in_page; /* the app's page lies sideways; fb, W, H and PITCH are that page's now (ink_use) */
static int ink_use(int page);
static void ink_spot(int *x, int *y);
static int ink_going; /* it asked for Home: the app ends once the rest of this read has been followed */
/* Protocol B leaves out coordinates unchanged since this slot's last use, even for an ignored finger. */
static int ink_slot, ink_own; /* the slot the records are about now; the slot of the finger we follow */
static int ink_x[SH_SLOTS], ink_y[SH_SLOTS]; /* last place, even across a lost lift */
static int ink_other = -1;    /* another landing in this report; its place is complete only at SYN_REPORT */
static int ink_keyed;         /* the followed finger landed on the open keys: nothing of it is held back */
static int ink_told;          /* it may still be the swipe to Home (INK_HELD), but the app has its landing already */
static struct { int on, moved; event e; double due; } ink_last; /* a lift that waits until the app has seen the moves before it */
static void ink_loaded(void) { ink_x[0] = t_x, ink_y[0] = t_y; }
static void ink_push_marked(event e, int moved) {
    if (ink_last.on) ink_last.on = 0, ink_push_marked(ink_last.e, ink_last.moved); /* the order stays */
    int at = evq_tail;
    if (e.x != INK_CANCEL) ink_spot(&e.x, &e.y), ink_spot(&e.ux, &e.uy);
    evq_push(e);
    if (evq_tail != at) ink_ev_moved[at] = moved, ink_ev_mine[at] = 1;
}
/* The farthest this event's finger got from its landing, for gest_moved(). */
static int ink_event_moved(const event *e) {
    if (ink_on) {
        int at = (evq_head + EVQ - 1) % EVQ;
        if (ink_ev_mine[at] && evq[at].type == e->type && evq[at].x == e->x && evq[at].y == e->y &&
            evq[at].ux == e->ux && evq[at].uy == e->uy) return ink_ev_moved[at];
    }
    int dx = abs(e->ux - e->x), dy = abs(e->uy - e->y);
    return dx > dy ? dx : dy;
}
#define INK_EVENT_MOVED 1
#include "gest.h"

/* A handler returns 1 when it took the gesture. Back falls through to the original
 * swipe for existing apps, Next to input_wait(), Send to the screenshot queue. */
enum { EV_BACK = EV_MOVE + 1, EV_NEXT, EV_SEND };
static int (*ink_gesture)(const event *);
static void ink_set_gesture_handler(int (*fn)(const event *)) { ink_gesture = fn; }
static int ink_tell_gesture(const event *e) {
    int was = ink_use(1), took = ink_gesture && ink_gesture(e);
    ink_use(was);
    return took;
}
static int sh_host_send(void) {
    return ink_tell_gesture(&(event){EV_SEND, 0, 0, 0, 0});
}

/* Buffer the start of a stroke on the page, never on the keys. Two fingers arrive in
 * separate reports, even in a single read. A press still gets its feedback within 50 ms. */
static struct { double due; int n; event e[32]; int moved[32]; } ink_start;
static void ink_release_start(void) {
    for (int i = 0; i < ink_start.n; i++) ink_push_marked(ink_start.e[i], ink_start.moved[i]);
    ink_start.n = 0;
}
/* A right-edge stroke aimed left waits for its lift, like Back's direction test. */
static int ink_start_wait(int timeout) {
    /* The app waits: it has drawn the moves. A poll that does not wait may come before the drawing. */
    if (ink_last.on && (timeout || sh_dev_steady_ms() >= ink_last.due)) { ink_last.on = 0, ink_push_marked(ink_last.e, ink_last.moved); return 0; }
    if (!ink_start.n) return 1000000;
    int dx = sh_at.x - sh_at.x0, dy = sh_at.y - sh_at.y0;
    if (sh_at.x0 >= W - GEST_EDGE && dx <= -SH_DEAD && -dx >= 2 * abs(dy)) return 1000000;
    /* The second contact of a moving pair has arrived up to 75 ms later. */
    double left = ink_start.due + (sh_at.moved ? 35 : 0) - sh_dev_steady_ms();
    if (left > 0) return (int)ceil(left);
    ink_release_start();
    return 0;
}

/* ---- what an app may set (they do nothing without the shell) ------------------------------------------------------ */

/* Opt in once. Only the app decides how to draw the turned page. */
static void ink_can_turn(int on) { sh_can_turn = !!on; sh_turned = on && sh_state_there(SH_TURN_FILE); }
static int ink_turned(void) { return sh_can_turn && sh_turned; }

static int ink_kb_top, ink_home_swipe = 1;
/* Top in app rows, kept in the rows that ink_side_py() counts: real ones, and those of a sideways page from its bottom edge. The Terminal includes its extra row. */
static void ink_keyboard(int open, int top) { ink_kb_top = sh_keys_top = !open ? 0 : ink_in_page ? top + ink_real_h - H : top + ink_off; }
static int ink_typing(void) { return ink_kb_top && !sh_sheet_up(); }
/* 0: the app wants the bottom edge for itself (a drawing canvas). */
static void ink_set_home_swipe(int on) { ink_home_swipe = on; }

/* Dark mode for the apps: a picture asked to stay as it is uses normal updates until asked again.
 * ink_flash_every: in dark mode a full flash comes twice as often. */
static int ink_flash_every(int n) { return sh_flash_every(n); }
static void ink_dark_off_for_this(int on) { sh_dark_off = on; }
static unsigned ink_update_flags(void) { return ink_on ? sh_dark_flags() : 0u; }
/* The Mac's pointer (apps/SPEC-mackeys.md section 3.3). The arrow is in the frame buffer only while the shell waits in its poll, so that the app's
 * code never sees it; what lies under it is kept (a few rows are read, never the screen). The display keeps showing it in between. */
#include "arrow.h"
enum { PTR_MS = 66, PTR_HIDE_MS = 3000 };
static struct {
    int vis;                 /* it is wanted: a mouse line came less than 3 s ago */
    int init, x10, y10;      /* its place, tip, in 1/10 px (1 point of the Mac = 1.6 px) */
    int shown, sx, sy;       /* the display shows it at this place (box PTR_W x PTR_H around the tip) */
    int damaged;             /* a refresh of the app or the shell has covered what the display shows of it */
    int infb;                /* its dots are in the frame buffer now, and under[] holds what they cover */
    int own;                 /* inside the shell's own refresh of it: no damage */
    double last, next;       /* steady clock: the last mouse line; the earliest next drawing */
    int gx0, gy0, gx1, gy1;  /* grey dots lay under a fast refresh here: a clean one repairs it when the arrow goes */
    unsigned char under[PTR_H * PTR_W];
} ink_ptr;
static void ink_ptr_reset(void);
static void ink_mouse_forget(void);
static void ink_rk_reopen(void);
static void ink_ptr_hit(int x, int y, int w, int h) {
    if (ink_ptr.own || !ink_ptr.shown) return;
    if (x < ink_ptr.sx - PTR_TIP + PTR_W && x + w > ink_ptr.sx - PTR_TIP && y < ink_ptr.sy - PTR_TIP + PTR_H && y + h > ink_ptr.sy - PTR_TIP) ink_ptr.damaged = 1;
}
static void ink_note_inv(int x, int y, int w, int h, int on) { if (ink_on) sh_inv_note(x, y, w, h, on), ink_ptr_hit(x, y, w, h); }

/* ---- the screen ------------------------------------------------------------------------------------------------- */

static int ink_base(void) { return ink_hidden ? 0 : INK_BAR; }
static void ink_app_area(void) { fb = ink_screen + INK_BAR * PITCH, H = ink_real_h - INK_BAR, ink_off = INK_BAR; }
static void ink_whole(void) { fb = ink_screen, H = ink_real_h, ink_off = 0; }
static void ink_area(void) { if (ink_hidden) ink_whole(); else ink_app_area(); }

/* Hides or shows the margin: only the app's area changes, so call them between two drawings. */
static void ink_bar_hide(void);
static void ink_bar_show(void);

/* Refreshes real rows top..bottom, the whole width. Goes through refresh() so the ioctl stays in one place;
 * refresh() clips to H, so H is the real height meanwhile. */
static void ink_send(int top, int bottom, int wf, int full, int wait) {
    int h = H, raw = ink_raw;
    H = ink_real_h, ink_raw = 1;
    refresh(0, top, W, bottom - top + 1, wf, full, wait);
    H = h, ink_raw = raw;
}

/* refresh()'s hook, after its clipping: moves app rows down to real rows. While a sheet is up the app draws
 * into the copy, so nothing is sent: only noted, for the refresh when the sheet closes. Returns 1 to send nothing. */
static int ink_app_refresh(int *y) {
    if (!ink_on || ink_raw) return 0;
    if (sh_sheet_up()) { ink_asked = 1; return 1; }
    *y += ink_off;
    return 0;
}

/* ---- a page that lies sideways (Rotate): the film's or the page's top is the glass's right edge -------------------
 * The shell gets every place as he holds it: x along the long side, y down. Without a sheet x is squeezed to the shell's 1072 columns, so that its split lies
 * where he expects it, and the lower half is counted from its bottom edge. A sheet is drawn upright in memory and turned onto the glass: the Control Panel
 * at the right end, Glance at the left. The app itself gets the glass's own places. */
static uint8_t *ink_side_art;           /* W x W */
static int ink_side_lies, ink_side_x;   /* a sheet is in it; where its left edge is along the long side */
static int ink_side_px(int x, int y) { return !sh_side ? x : sh_sheet_up() ? y - ink_side_x : y * W / ink_real_h; }
static int ink_side_py(int x, int y) { int h = W - 1 - x; return !sh_side ? y : sh_sheet_up() || h < W / 2 ? h : h + ink_real_h - W; }
/* The app says how its page lies now. Not while a sheet is up. */
static void ink_side(int on) {
    if (on && !ink_side_art && ink_on) ink_side_art = malloc((size_t)W * W);
    on = on && ink_side_art;
    if (on != sh_side) sh_drop(), memset(&sh_fingers, 0, sizeof sh_fingers);
    sh_side = on;
}
static void ink_side_begin(void) {
    ink_side_lies = 1, ink_side_x = sh_own_up() ? (ink_real_h - W) / 2 : sh_up == SH_PANEL ? ink_real_h - W : 0; /* InkOS's lies in the middle of a turned page */
    sh_fb = ink_side_art, sh_pitch = W, sh_h = W;
}
static void ink_side_end(void) { if (ink_side_lies) ink_side_lies = 0, sh_fb = ink_screen, sh_pitch = PITCH, sh_h = ink_real_h; }
static void ink_side_put(int top, int bottom) {
    int from = sh_own_up() ? sh_own_x0 : sh_up == SH_PANEL ? 24 : 0, to = sh_own_up() ? sh_own_x1 : W - from; /* beside the panel the page shows */
    for (int c = from; c < to; c++) {
        unsigned char *line = ink_screen + (size_t)(ink_side_x + c) * PITCH;
        for (int y = top; y <= bottom; y++) line[W - 1 - y] = ink_side_art[(size_t)y * W + c];
    }
}
static void ink_side_send(int top, int bottom, int wf, int full, int wait) {
    int h = H, raw = ink_raw;
    H = ink_real_h, ink_raw = 1;
    refresh(W - 1 - bottom, ink_side_x, bottom - top + 1, W, wf, full, wait);
    H = h, ink_raw = raw;
}

/* ---- an app whose whole page lies sideways ---------------------------------------------------------------------------
 * It draws upright, as always, into a page of its own that is as wide as the glass is high: while the app runs fb, W, H and PITCH are the page's, while the
 * shell runs they are the glass's, and ink_use() changes them wherever one calls the other. refresh() turns the part it sends onto the glass (ink_refresh,
 * below); fingers and wheel come to the app in the page's places. The top margin is hidden meanwhile. Upright nothing of this is in the way. */
static struct { unsigned char *fb; int w, h, pitch; } ink_idle; /* the page's or the glass's: the one that is not in use */
static void (*ink_turner)(const unsigned char *page, unsigned char *glass, const int box[4]); /* x, y, w, h of the page */
static int ink_use(int page) { /* returns what it was, to put it back */
    int was = ink_in_page;
    if (!ink_lies || page == was) return was;
    typeof(ink_idle) now = {fb, W, H, PITCH};
    fb = ink_idle.fb, W = ink_idle.w, H = ink_idle.h, PITCH = ink_idle.pitch;
    ink_idle = now, ink_in_page = page;
    return was;
}
/* The app's page lies sideways from now on, with rows `pitch` bytes apart, or is the glass again (0). Not while a sheet is up. Returns whether it lies so;
 * what is on the screen is the app's to draw. */
static void ink_bar_hide(void);
static int ink_lie(int pitch, void (*turner)(const unsigned char *, unsigned char *, const int *)) {
    unsigned char *page = 0;
    if (!pitch == !ink_lies) return ink_lies;
    if (!pitch) { ink_use(0), free(ink_idle.fb), ink_lies = 0, ink_side(0); return 0; }
    if (!ink_on || ink_stays || !(page = malloc((size_t)pitch * W))) return 0;
    ink_side(1);
    if (!sh_side) { free(page); return 0; }
    ink_bar_hide();
    ink_idle.fb = page, ink_idle.w = ink_real_h, ink_idle.h = W, ink_idle.pitch = pitch;
    ink_turner = turner, ink_lies = 1, ink_use(1);
    return 1;
}
/* A place on the glass becomes the page's. */
static void ink_spot(int *x, int *y) {
    int down = (ink_in_page ? H : W) - 1 - *x;
    if (ink_lies) *x = *y, *y = down;
}

/* Real rows top..bottom of the app's area, into the copy (same rows, same pitch). */
static void ink_keep(int top, int bottom) {
    int base = ink_base();
    if (top < base) top = base;
    if (bottom >= ink_real_h) bottom = ink_real_h - 1;
    if (top <= bottom) memcpy(ink_copy + (size_t)(top - base) * PITCH, ink_screen + (size_t)top * PITCH, (size_t)(bottom - top + 1) * PITCH);
}
/* The copy back onto the screen; the app draws on the screen again. */
static void ink_put_back(void) {
    int base = ink_base();
    ink_side_end();
    memcpy(ink_screen + (size_t)base * PITCH, ink_copy, (size_t)(ink_real_h - base) * PITCH);
    ink_area();
}

/* Keep the old page sizes. An inset page has a blank margin, including after sleep. */
static void ink_bar(void) { sh_white(0, 0, W, INK_BAR); }
static void ink_bar_hide(void) {
    if (!ink_on || ink_hidden || ink_stays) return;
    ink_hidden = sh_bar_hidden = 1;
    ink_area();
}
static void ink_bar_show(void) {
    if (!ink_on || !ink_hidden) return;
    ink_hidden = sh_bar_hidden = 0;
    ink_area();
    ink_bar();
    ink_send(0, INK_BAR - 1, WF_A2, 0, 0);
}

/* Reads the shell's files. Returns 0, or -1 after a message. */
static int ink_load(void) {
    const char *dir = getenv("INK_SHELL_DIR");
    if (getenv("INK_NO_SHELL")) { fprintf(stderr, "inkshell: INK_NO_SHELL is set: no top bar\n"); return -1; }
    return sh_load(dir && *dir ? dir : INK_DIR); /* sh_load has said which file */
}
/* fb_open()'s hook, once the screen is mapped. Starts the shell, or leaves everything as upstream after one
 * message. Returns 0: an app without the bar still works. Only an app that was hidden and opens the screen again gets
 * a -1: its page has the bar's size in it, so it has the bar as before, or stays hidden. */
/* The last thing the app does: what it sent last stands still before the next one draws. Else the driver could join the two, and InkOS takes over what lies on the screen as it is (ink/glass, glass_found). */
#define INK_SHOWN "/run/own/shown" /* there: the frame buffer says what is on the glass, also where the display has turned it */
static void ink_stands(void) {
    unsigned m[2] = {marker, 0};
    if (marker && fbfd >= 0) ioctl(fbfd, MXCFB_WAIT_FOR_UPDATE_COMPLETE, m);
    if (!ink_on || ink_lies || !getenv("INKOS") || !sh_inv || !sh_inv_any()) return;
    unsigned char *row = malloc(W); /* the frame buffer is slow to read dot by dot */
    if (!row) return;
    for (int y = 0; y < ink_real_h; y++) {
        memcpy(row, ink_screen + (size_t)y * PITCH, W);
        for (int x = 0; x < W; x++) if (sh_inv_get(x, y)) row[x] ^= 255;
        memcpy(ink_screen + (size_t)y * PITCH, row, W);
    }
    free(row);
    int f = open(INK_SHOWN, O_WRONLY | O_CREAT | O_CLOEXEC, 0600);
    if (f >= 0) close(f);
}
static int ink_open(void) {
    static int opened;
    int again = opened;
    opened = 1;
    if (again ? !ink_on : ink_load()) return 0;
    if (sh_can_turn) ink_can_turn(1);
    if (again) sh_dark_reload(); /* back from hidden: the state may have changed */
    if (H <= INK_BAR || sh_screen(fb, PITCH, W, H)) { fprintf(stderr, "inkshell: the screen (%dx%d) is too small: no top bar\n", W, H); return -again; }
    if (!(ink_copy = malloc((size_t)PITCH * H))) {
        fprintf(stderr, "inkshell: no memory: no top bar\n");
        return -again;
    }
    if (!again) atexit(ink_stands); /* the first that is told, so the last that is called */
    ink_screen = fb, ink_real_h = H, ink_on = 1;
    { const char *e = getenv("INK_BAR_STAYS"); ink_stays = e && *e && strcmp(e, "0"); }
    ink_hidden = sh_bar_hidden = 0;
    ink_area();
    sh_bar_off(), ink_bar();
    ink_send(0, INK_BAR - 1, WF_A2, 0, 0);
    ink_rk_reopen(); /* the Mac's keys and mouse (below); a Kindle without the pipe's folder just has no reader */
    return 0;
}

/* ---- what shell.h asks of its host (the top of desk/shell.h says what each one means) ------------------------- */

static void sh_host_refresh_rows(int top, int bottom, const char *what) {
    (void)what;
    int wf = sh_own_up() ? 7 : WF_A2; /* DU4: it has four greys */
    if (ink_side_lies) { ink_side_put(top, bottom), ink_side_send(top, bottom, wf, 0, 1); return; }
    ink_send(top, bottom, wf, 0, !ink_typing());
}
/* The app's rows under the sheet are in the copy, as the glass has them. */
static void sh_host_under(unsigned char *to, int x, int y, int w) {
    int base = ink_base();
    if (ink_side_lies) for (int i = 0; i < w; i++) { int row = ink_side_x + x + i - base; to[i] = row < 0 ? 255 : ink_copy[(size_t)row * PITCH + W - 1 - y]; }
    else if (y < base) memset(to, 255, (size_t)w);
    else memcpy(to, ink_copy + (size_t)(y - base) * PITCH + x, (size_t)w);
}
static void sh_host_flash(void) { if (ink_side_lies) ink_side_put(sh_top, sh_bottom); ink_send(0, ink_real_h - 1, WF_GC16, 1, 1); }
static void sh_host_repaint(int top, int bottom) { (void)top; (void)bottom; }
/* A sheet comes up: the app's rows under it go into the copy before it is drawn, the others after its refresh
 * (ink_opened), so that the copying does not hold the sheet back. */
static void sh_host_covers(int top, int bottom) {
    if (sh_side) ink_keep(ink_base(), ink_real_h - 1), ink_side_begin();
    else ink_keep(top, bottom);
}
static void sh_host_uncover(void) { ink_put_back(); }
static int (*ink_draws_all)(void); /* 1: the app draws the whole screen anew at once, for he has turned Rotate: the page as it was does not come back before */
/* GC16, because Inkwell draws grey; full, so that nothing of the sheet stays. Not waited: the app goes on. */
static void sh_host_closed(double when, int top, int bottom) {
    (void)when;
    if (fb == ink_copy) ink_put_back(); /* unless sh_host_uncover has */
    if (ink_draws_all && ink_draws_all()) {}
    else if (ink_asked) ink_send(ink_base(), ink_real_h - 1, WF_GC16, 1, 0);
    else if (sh_side) ink_side_send(top, bottom, WF_GC16, 1, 0);
    else ink_send(top, bottom, WF_GC16, 1, 0);
    ink_asked = 0;
}
/* The sleeping screen is Home's house at night, in every app: the second page of house.bin (desk/house.h), with the date. 0: no such file. */
static int ink_house(void) {
    char path[300];
    static unsigned char row[134];
    int n[4], ok = 0;
    if (W != 1072 || ink_real_h != 1448) return 0;
    snprintf(path, sizeof path, "%s/house.bin", sh_dir);
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    char magic[4];
    if (fread(magic, 1, 4, f) == 4 && !memcmp(magic, "HSE1", 4) && fread(n, 4, 4, f) == 4 && fseek(f, (long)n[0] + n[2], SEEK_SET) == 0)
        for (ok = 1; ok <= ink_real_h && fread(row, 1, sizeof row, f) == sizeof row; ok++) sh_put_row(row, ok - 1, 0, W);
    fclose(f);
    if (ok <= ink_real_h) return 0;
    char date[40];
    sh_long_date(sh_dev_seconds(), sh_tz(), date);
    sh_pen(41), pen_write(date, W / 2, 537, 1.85f, 1, 0, 0); /* as house_date(): HOUSE_DATE_Y */
    return 1;
}
static void sh_host_sleep(int going) {
    ink_side_end();
    ink_start.n = ink_last.on = 0;
    who_cancel_all(); /* who */
    ink_ptr_reset(), ink_mouse_forget(); /* the night picture and the wake's flash cover it; a button that was down is over */
    if (going) {
        /* The page waits in the copy. While a sheet is up it already is there: the sheet closes without a
         * refresh, and the copy goes back at the wake. */
        if (!sh_sheet_up()) ink_keep(ink_base(), ink_real_h - 1);
        ink_whole(); /* Inkwell's night picture covers the bar too: a sleeping screen shows no status */
        if (ink_night) ink_night(); /* also when another picture covers its own: here the app ends what does not outlast the night (Web: its connection, a film) */
        if (!ink_house()) {
            if (ink_night) ink_night(); /* half a picture may lie there */
            else fill(0, 0, W, H, BLACK);
        }
        sh_bar_off();
        int was_off = sh_dark_off;
        sh_dark_off = 1; /* the night picture stays as it is */
        ink_send(0, ink_real_h - 1, WF_GC16, 1, 1);
        sh_dark_off = was_off;
        return;
    }
    sh_dark_reload();
    ink_put_back();
    if (!ink_hidden) ink_bar();
    ink_send(0, ink_real_h - 1, WF_GC16, 1, 1);
    ink_asked = 0, ink_fate = INK_NONE, ink_new = 0, ink_other = -1, ink_epoch++;
    input_drain(); /* the press that woke it, and anything touched meanwhile */
    idle_touch();
}
/* Restart (11) or Power off (12): Inkwell's home screen acts on these exit codes. */
static void sh_host_leave(int code) {
    touch_save(), ink_saved = 1;
    if (ink_hide) ink_hide(code); /* hands the code on; these two are real ends */
    exit(code);
}

/* sleep_now()'s hook: the one way to sleep (idle timer, the app, the panel's Sleep button). Returns 0 without
 * the shell, and upstream's sleep runs. */
static int ink_sleep(void) {
    if (!ink_on) return 0;
    int was = ink_use(0);
    sh_sleep();
    ink_use(was);
    return 1;
}

/* The app gives the screen and the fingers up (apps/session.h). As after a sleep, nothing that was open, held, armed or
 * waited for is left, and no finger counts as down: its lift will go to another app. */
static void ink_forget(void) {
    who_cancel_all(); /* who */
    if (t_down && !ink_saved) touch_save();
    rk_close(); /* a hidden app takes no keys: the Mac, which finds that out, gives the keyboard back */
    ink_start.n = ink_last.on = 0;
    ink_ptr_reset(), ink_mouse_forget();
    sh_drop();
    sh_up = sh_armed = 0, sh_shot_due = sh_wipe_due = 0, sh_note = 0, sh_note_until = 0;
    memset(&sh_fingers, 0, sizeof sh_fingers);
    sh_bar_off();
    ink_hidden = sh_bar_hidden = 0;
    ink_side_lies = sh_side = 0, free(ink_side_art), ink_side_art = 0;
    free(ink_copy), ink_copy = 0; /* 1.5 MB; ink_open() takes it again */
    panel_it.glass = 0, panel_it.x0 = panel_it.x1 = 0; /* the screen is not ours any more; panel_start() comes with the next fb_open() */
    ink_asked = ink_new = ink_going = ink_slot = ink_own = 0, ink_fate = INK_NONE, ink_other = -1, ink_epoch++;
    t_down = t_moved = 0, evq_head = evq_tail = 0;
}

/* ---- the pointer's picture and its life ------------------------------------------------------------------------------ */

/* An old-Mac arrow, black with a white edge, in 2 x 2 px dots: the body here, the edge is made from it. */
static void ptr_box(int x, int y, int *bx, int *by, int *bw, int *bh) { /* the box of the arrow with its tip here, kept on the screen */
    int x0 = x - PTR_TIP, y0 = y - PTR_TIP, x1 = x0 + PTR_W, y1 = y0 + PTR_H;
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > W) x1 = W;
    if (y1 > ink_real_h) y1 = ink_real_h;
    *bx = x0, *by = y0, *bw = x1 > x0 ? x1 - x0 : 0, *bh = y1 > y0 ? y1 - y0 : 0;
}
static double ink_ptr_now(void) { return sh_dev_steady_ms(); }
static void ink_send_box(int x, int y, int w, int h, int wf) {
    if (w <= 0 || h <= 0) return;
    int was = H, raw = ink_raw;
    H = ink_real_h, ink_raw = 1, ink_ptr.own++;
    refresh(x, y, w, h, wf, 0, 0);
    H = was, ink_raw = raw, ink_ptr.own--;
}
static int ptr_grey(int x, int y, int w, int h) { /* any dot that is not pure black or white? (a few rows, read whole) */
    for (int j = y; j < y + h; j++) {
        const unsigned char *r = ink_screen + (size_t)j * PITCH + x;
        for (int i = 0; i < w; i++) if (r[i] != BLACK && r[i] != WHITE) return 1;
    }
    return 0;
}
/* A fast refresh of this box: noted when grey dots lie under it. */
static void ptr_fast(int x, int y, int w, int h) {
    if (w <= 0 || h <= 0) return;
    if (ptr_grey(x, y, w, h)) {
        if (ink_ptr.gx1 <= ink_ptr.gx0) ink_ptr.gx0 = x, ink_ptr.gy0 = y, ink_ptr.gx1 = x + w, ink_ptr.gy1 = y + h;
        if (x < ink_ptr.gx0) ink_ptr.gx0 = x;
        if (y < ink_ptr.gy0) ink_ptr.gy0 = y;
        if (x + w > ink_ptr.gx1) ink_ptr.gx1 = x + w;
        if (y + h > ink_ptr.gy1) ink_ptr.gy1 = y + h;
    }
    ink_send_box(x, y, w, h, WF_A2);
}
/* The arrow's dots into the frame buffer; what they cover is kept first. */
static void ptr_put(int x, int y) {
    int bx, by, bw, bh;
    ptr_make();
    ptr_box(x, y, &bx, &by, &bw, &bh);
    for (int j = 0; j < bh; j++) {
        unsigned char *row = ink_screen + (size_t)(by + j) * PITCH + bx;
        memcpy(ink_ptr.under + j * PTR_W, row, (size_t)bw);
        const unsigned char *m = &ptr_bm[by + j - (y - PTR_TIP)][bx - (x - PTR_TIP)];
        for (int i = 0; i < bw; i++) if (m[i]) row[i] = m[i] == 2 ? BLACK : WHITE;
    }
    ink_ptr.infb = 1;
}
/* The page's dots back; the display is not touched. */
static void ink_ptr_lift(void) {
    if (!ink_ptr.infb) return;
    int bx, by, bw, bh;
    ptr_box(ink_ptr.sx, ink_ptr.sy, &bx, &by, &bw, &bh);
    for (int j = 0; j < bh; j++) memcpy(ink_screen + (size_t)(by + j) * PITCH + bx, ink_ptr.under + j * PTR_W, (size_t)bw);
    ink_ptr.infb = 0;
}
/* Does the page under the arrow's place still hold what it held when the arrow was last lifted? */
static int ptr_page_same(int x, int y) {
    int bx, by, bw, bh;
    ptr_box(x, y, &bx, &by, &bw, &bh);
    for (int j = 0; j < bh; j++) if (memcmp(ink_screen + (size_t)(by + j) * PITCH + bx, ink_ptr.under + j * PTR_W, (size_t)bw)) return 0;
    return 1;
}
static void ink_ptr_reset(void) { ink_ptr.vis = ink_ptr.shown = ink_ptr.damaged = ink_ptr.infb = 0, ink_ptr.gx1 = ink_ptr.gx0; }
/* About to wait: the arrow goes where the mouse is. Nothing is sent when it stands where the display shows it and the page under it is as it was. */
static void ink_ptr_settle(void) {
    int tx = ink_ptr.x10 / 10, ty = ink_ptr.y10 / 10, ox, oy, ow, oh, nx = 0, ny = 0, nw = 0, nh = 0;
    if (!ink_ptr.vis && !ink_ptr.shown) return;
    if (ink_ptr.vis && ink_ptr.shown && (tx != ink_ptr.sx || ty != ink_ptr.sy) && ink_ptr_now() < ink_ptr.next) tx = ink_ptr.sx, ty = ink_ptr.sy; /* at most 15 a second */
    if (ink_ptr.vis && ink_ptr.shown && !ink_ptr.damaged && tx == ink_ptr.sx && ty == ink_ptr.sy) {
        if (ptr_page_same(tx, ty)) { ptr_put(tx, ty); return; } /* no refresh: the display has it already */
        ink_ptr.damaged = 1;
    }
    ptr_box(ink_ptr.sx, ink_ptr.sy, &ox, &oy, &ow, &oh);
    if (!ink_ptr.shown) ow = oh = 0;
    if (ink_ptr.vis) ptr_put(tx, ty), ptr_box(tx, ty, &nx, &ny, &nw, &nh), ink_ptr.sx = tx, ink_ptr.sy = ty;
    ink_ptr.shown = ink_ptr.vis, ink_ptr.damaged = 0, ink_ptr.next = ink_ptr_now() + PTR_MS;
    if (ow && nw && ox < nx + nw + 8 && nx < ox + ow + 8 && oy < ny + nh + 8 && ny < oy + oh + 8) { /* near: one box */
        int x0 = ox < nx ? ox : nx, y0 = oy < ny ? oy : ny, x1 = ox + ow > nx + nw ? ox + ow : nx + nw, y1 = oy + oh > ny + nh ? oy + oh : ny + nh;
        ptr_fast(x0, y0, x1 - x0, y1 - y0);
    } else ptr_fast(ox, oy, ow, oh), ptr_fast(nx, ny, nw, nh);
    if (!ink_ptr.vis && ink_ptr.gx1 > ink_ptr.gx0) { /* gone: a clean refresh gives back the greys the fast one quantized */
        int x = ink_ptr.gx0, y = ink_ptr.gy0, w = ink_ptr.gx1 - x, h = ink_ptr.gy1 - y;
        ink_ptr.gx1 = ink_ptr.gx0 = 0;
        ink_send_box(x, y, w, h, WF_GC16);
    }
}
/* Before every wait: the arrow's hour. Returns the wait shortened to it. */
static int ink_ptr_slice(int slice) {
    if (!ink_ptr.vis && !ink_ptr.shown) return slice;
    double now = ink_ptr_now();
    if (ink_ptr.vis && now - ink_ptr.last >= PTR_HIDE_MS) ink_ptr.vis = 0;
    if (ink_ptr.vis) {
        double left = ink_ptr.last + PTR_HIDE_MS - now;
        if (left < slice) slice = (int)ceil(left);
        if (ink_ptr.x10 / 10 != ink_ptr.sx || ink_ptr.y10 / 10 != ink_ptr.sy || !ink_ptr.shown) {
            left = ink_ptr.next - now;
            if (left < 1) left = 1;
            if (left < slice) slice = (int)ceil(left);
        }
    }
    return slice < 1 ? 1 : slice;
}
static void ink_ptr_move(int dx, int dy) {
    if (!ink_ptr.init) ink_ptr.init = 1, ink_ptr.x10 = W / 2 * 10, ink_ptr.y10 = ink_real_h / 2 * 10;
    ink_ptr.x10 += dx * 16, ink_ptr.y10 += dy * 16;
    if (ink_ptr.x10 < 0) ink_ptr.x10 = 0;
    if (ink_ptr.y10 < 0) ink_ptr.y10 = 0;
    if (ink_ptr.x10 > (W - 1) * 10) ink_ptr.x10 = (W - 1) * 10;
    if (ink_ptr.y10 > (ink_real_h - 1) * 10) ink_ptr.y10 = (ink_real_h - 1) * 10;
    ink_ptr.vis = 1, ink_ptr.last = ink_ptr_now();
}

/* ---- the Mac's keys and mouse (apps/SPEC-mackeys.md section 3) ------------------------------------------------------
 * One reader for every app: the pipe is polled inside ink_poll() and read there. What an app may set: */
static int (*ink_key)(const rk_event *);    /* a key, RK_ON or RK_OFF from the Mac. 1: taken. An Esc that is not taken goes Back (a swipe to the right) */
static int (*ink_key_room)(void);           /* 0: the app has no room for a key now: the pipe is left alone (the Terminal's shell may be slow) */
static void (*ink_wheel)(int dy_px, int x, int y); /* the wheel; app px; positive: the content moves up. Not set: dropped */
static int ink_rk_ready;                    /* the pipe was readable at the last wait */
static int ink_rk_busy;                     /* inside the app's ink_key: a poll of its own does not bring the next key */
static int ink_home_due;                    /* Cmd H of the Mac: Home */
static void ink_go_home(const struct input_event *e, long k);
static int ink_wake_due;                    /* the shell made something for the app's touch reader: records, or a Back swipe */

/* The button as a finger: the mouse's finger has a slot of its own and its records are made here, in app-free px, and go through ink_touch()
 * like a real finger's (a real finger on the glass ends it: it was the mouse's finger that was cancelled). */
#define INK_MOUSE_SLOT 15
enum { MQ_DOWN, MQ_MOVE, MQ_UP, MQ_DROP };
static struct { int kind, x, y; double when; } ink_mq[24];
static int ink_mq_n, ink_mouse_down, ink_mouse_id = 1000;
static int ink_in_synth;  /* the records being read are the mouse's: places are real px already */
static int ink_slot_real; /* the real panel's slot, which the mouse's records must not change */
static void ink_mq_add(int kind, int x, int y) {
    if (kind == MQ_MOVE && ink_mq_n && ink_mq[ink_mq_n - 1].kind == MQ_MOVE) { ink_mq[ink_mq_n - 1].x = x, ink_mq[ink_mq_n - 1].y = y; return; }
    if (ink_mq_n == 24) {
        if (kind == MQ_MOVE) return;
        memmove(ink_mq, ink_mq + 1, 23 * sizeof *ink_mq), ink_mq_n--;
    }
    ink_mq[ink_mq_n++] = (typeof(*ink_mq)){kind, x, y, sh_dev_wall_ms()};
    ink_wake_due = 1;
}
/* The queue as the panel would report it. */
static long ink_mq_records(struct input_event *ev, long max) {
    long k = 0;
    int used = 0;
    memset(ev, 0, (size_t)max * sizeof *ev);
    for (; used < ink_mq_n && k + 6 <= max; used++) {
        double w = ink_mq[used].when;
        long sec = (long)floor(w / 1000), usec = (long)((w - sec * 1000.0) * 1000);
        int kind = ink_mq[used].kind, x = ink_mq[used].x, y = ink_mq[used].y, first = (int)k;
#define MQ_PUT(t, c, v) (ev[k].type = (t), ev[k].code = (c), ev[k].value = (v), k++)
        if (kind == MQ_DROP) MQ_PUT(EV_SYN, SYN_DROPPED, 0);
        else {
            MQ_PUT(EV_ABS, ABS_MT_SLOT, INK_MOUSE_SLOT);
            if (kind == MQ_DOWN) MQ_PUT(EV_ABS, ABS_MT_TRACKING_ID, ink_mouse_id++);
            if (kind == MQ_UP) MQ_PUT(EV_ABS, ABS_MT_TRACKING_ID, -1);
            else MQ_PUT(EV_ABS, ABS_MT_POSITION_X, x), MQ_PUT(EV_ABS, ABS_MT_POSITION_Y, y);
        }
        MQ_PUT(EV_SYN, SYN_REPORT, 0);
#undef MQ_PUT
        for (long i = first; i < k; i++) ev[i].input_event_sec = sec, ev[i].input_event_usec = usec;
    }
    memmove(ink_mq, ink_mq + used, (size_t)(ink_mq_n - used) * sizeof *ink_mq), ink_mq_n -= used;
    return k;
}
static int ink_real_down(void) { /* a real finger is on the glass */
    if (t_down && ink_own != INK_MOUSE_SLOT) return 1;
    for (int i = 0; i < SH_SLOTS; i++) if (i != INK_MOUSE_SLOT && sh_fingers.f[i].down) return 1;
    return 0;
}
/* The mouse's finger ends without a lift (the line broke, the app was hidden, a real finger landed): the app sees it cancelled, not tapped. */
static void ink_mouse_cancel(void) {
    if (!ink_mouse_down) return;
    ink_mouse_down = 0, ink_ptr.vis = 0;
    ink_mq_add(MQ_DROP, 0, 0);
}
static void ink_mouse_forget(void) { ink_mq_n = 0, ink_mouse_down = 0, ink_in_synth = 0; }
/* The pipe is closed or opened again: what the Mac's mouse had begun is over. */
static void ink_rk_reopen(void) {
    ink_mouse_cancel();
    rk_close();
    rk_open();
}

/* Wakes the app's touch reader: it was waiting in a poll that holds the touch panel's file. Returns how many entries it marked. */
static int ink_wake(struct pollfd *p, nfds_t n) {
    int k = 0;
    for (nfds_t i = 0; i < n; i++) if (touchfd >= 0 && p[i].fd == touchfd) k++;
    if (k) for (nfds_t i = 0; i < n; i++) p[i].revents = p[i].fd == touchfd ? POLLIN : 0;
    return k;
}
/* Records of the mouse (or a finger's, held back by it) that nobody has read yet. As with the panel's own file every poll says so until they are
 * read: Video and Web wait in their own poll and then ask again with input_wait(0); told only once, they left every click lying here (20 Dec 2026). */
static int ink_waiting(void);

/* Esc where the app has no key reader: Back, which in every app is a swipe to the right. */
static void ink_back_swipe(void) {
    int x = sh_side ? W / 2 : 40, y = sh_side ? 40 : H / 3; /* from the left edge, as he holds it: only there it is Back (gest.h) */
    ink_push_marked((event){EV_DOWN, x, y, x, y}, 0);
    ink_push_marked((event){EV_TAP, x, y, sh_side ? x : x + 300, sh_side ? y + 300 : y}, 300);
    ink_wake_due = 1;
}

static int ink_app_y(int y) { int a = y - ink_off; return a < 0 ? 0 : a; } /* a finger above the app is at app y 0 */
/* One line from the Mac. */
static void ink_rk_event(const rk_event *ev) {
    if (ev->type == RK_MOVE) {
        if (ink_lies) ink_ptr_move(-ev->dy, ev->dx); else ink_ptr_move(ev->dx, ev->dy);
        idle_touch();
        if (ink_mouse_down) ink_mq_add(MQ_MOVE, ink_ptr.x10 / 10, ink_ptr.y10 / 10);
        return;
    }
    if (ev->type == RK_BUTTON) {
        ink_ptr_move(0, 0), idle_touch(); /* it shows the arrow too */
        if (ev->down && !ink_mouse_down && !ink_real_down() && rk_here()) ink_mouse_down = 1, ink_mq_add(MQ_DOWN, ink_ptr.x10 / 10, ink_ptr.y10 / 10);
        else if (!ev->down && ink_mouse_down) ink_mouse_down = 0, ink_mq_add(MQ_UP, ink_ptr.x10 / 10, ink_ptr.y10 / 10);
        return;
    }
    if (ev->type == RK_WHEEL) { /* 1 point = 1.6 px, the rest kept for the next line */
        static int carry;
        idle_touch();
        if (ink_ptr.vis) ink_ptr.last = ink_ptr_now();
        if (!ink_wheel || sh_sheet_up() || ink_rk_busy) return;
        carry += ev->dy * 16;
        int px = carry / 10;
        carry -= px * 10;
        if (!px) return;
        if (!ink_ptr.init) ink_ptr_move(0, 0), ink_ptr.vis = 0; /* its place, without the arrow */
        int x = ink_ptr.x10 / 10, y = ink_app_y(ink_ptr.y10 / 10), was = ink_use(1);
        ink_spot(&x, &y);
        ink_rk_busy = 1, ink_wheel(px, x, y), ink_rk_busy = 0;
        ink_use(was);
        ink_wake_due = 1; /* the app may have something to draw */
        return;
    }
    if (ev->type == RK_ON) ink_mouse_cancel(); /* a new "on" while the button is down: the line had broken */
    if (ev->type == RK_OFF) ink_ptr.vis = 0, ink_mouse_cancel(); /* (the Mac sends "b 0" first; this is for the one that does not) */
    if (ev->type == RK_TEXT || ev->type == RK_KEY) idle_touch();
    if (ev->type == RK_KEY && ev->key == RK_K_H && ev->mods == RK_MOD_CMD) { ink_home_due = 1; return; }
    if (sh_sheet_up() && (ev->type == RK_TEXT || ev->type == RK_KEY)) { /* the page under a sheet never reacts; Esc closes the sheet */
        if (ev->type == RK_KEY && ev->key == RK_K_ESC) sh_close(sh_dev_wall_ms());
        return;
    }
    int took = 0;
    if (ink_key && !ink_rk_busy) { int was = ink_use(1); ink_rk_busy = 1; took = ink_key(ev); ink_rk_busy = 0; ink_wake_due = 1; ink_use(was); }
    if (!took && ev->type == RK_KEY && ev->key == RK_K_ESC && !ev->mods) ink_back_swipe();
}

/* Reads the pipe as far as the app has room. */
static void ink_rk_pump(void) {
    rk_event ev;
    ink_rk_ready = 0;
    while ((!ink_key_room || ink_key_room()) && rk_next(&ev)) ink_rk_event(&ev);
}

/* ---- waiting -------------------------------------------------------------------------------------------------- */

/* One wait. For an app that can hide it also watches the process that shows it: when that has gone (killed), so has the
 * app's right to the screen. Then it hides, and once it shows again this wait has brought nothing. The Mac's pipe is one
 * more file in the wait (set ink_rk_ready), but only while the app has room for its keys. */
static int ink_slice(struct pollfd *p, nfds_t n, int ms) {
    struct pollfd q[10];
    int rk = ink_on && rk_fd() >= 0 && !ink_rk_busy && (!ink_key_room || ink_key_room());
    if ((ink_front < 0 && !rk) || n >= 8) return ink_sys_poll(p, n, ms);
    nfds_t m = n, irk = 0, ifr = 0;
    memcpy(q, p, n * sizeof *p);
    if (rk) irk = m, q[m++] = (struct pollfd){rk_fd(), POLLIN, 0};
    if (ink_front >= 0) ifr = m, q[m++] = (struct pollfd){ink_front, POLLIN, 0};
    int r = ink_sys_poll(q, m, ms), gone = r > 0 && ifr && q[ifr].revents;
    if (gone && !ink_hide(INK_FRONT_GONE)) exit(0);
    if (r > 0 && rk && q[irk].revents) ink_rk_ready = 1;
    int k = 0;
    for (nfds_t i = 0; i < n; i++) p[i].revents = gone ? 0 : q[i].revents, k += p[i].revents != 0;
    return r < 0 ? r : gone ? 0 : k;
}

static double ink_now(void) { return sh_dev_steady_ms(); }
/* Takes a box of the screen to the display, for panel_finish() (desk/panel.h). Comes back when the driver has the dots. */
#define INK_WAIT_TAKEN 0x40044637u /* MXCFB_WAIT_FOR_UPDATE_SUBMISSION: 17 ms for the whole screen */
static void ink_finish_send(int x, int y, int w, int h, int a2) {
    int was = H, raw = ink_raw;
    H = ink_real_h, ink_raw = 1, ink_ptr.own++; /* it pushes what the display has: the arrow too */
    refresh(x, y, w, h, a2 ? WF_A2 : WF_DU, 0, 0);
    H = was, ink_raw = raw, ink_ptr.own--;
    unsigned m = marker;
    if (ioctl(fbfd, INK_WAIT_TAKEN, &m) < 0) { unsigned all[2] = {marker, 0}; ioctl(fbfd, MXCFB_WAIT_FOR_UPDATE_COMPLETE, all); }
}
/* The screen has been still for a moment and no finger is down, nor was one a moment ago: what the fast mode left pale gets its last pushes. In how many ms, if not yet. */
static double ink_finish_until; /* the display is busy with that until then */
static double ink_finish(void) {
    static int was;
    int finger = t_down || ink_fate != INK_NONE;
    if (finger || was) panel_hold(ink_now());
    was = finger;
    double due = finger ? 1e9 : panel_due(ink_now());
    if (due <= 0) {
        panel_dark = sh_dark_flags() != 0;
        int busy = panel_finish(ink_finish_send);
        if (busy) ink_finish_until = ink_now() + busy;
        due = 1e9;
    }
    return due;
}

/* Every poll() of eink.h and of the app. Waits in slices of at most sh_wait_ms(), so the bar's check and the end of
 * "Sure?" come in time; returns as soon as a slice brings something, and 0 only once the whole timeout has passed.
 * A slice that brought only the Mac's pipe is read here, and the wait goes on, unless the Mac's keys made something for the app. */
static int ink_poll_glass(struct pollfd *p, nfds_t n, int timeout) {
    if (!ink_on) return ink_slice(p, n, timeout);
    unsigned epoch = ink_epoch;
    double end = sh_dev_steady_ms() + timeout;
    for (;;) {
        int slice = sh_wait_ms();
        int first = ink_start_wait(timeout);
        if (!first) ink_wake_due = 1;
        else if (first < slice) slice = first;
        double due = ink_finish();
        if (due < slice) slice = (int)ceil(due);
        if (timeout >= 0) {
            double left = end - sh_dev_steady_ms();
            if (left < slice) slice = left > 0 ? (int)ceil(left) : 0;
        }
        if (ink_mouse_down) { /* the button is down and the line is quiet for 5 s: it has broken; the Mac's sign of life comes every 2 s */
            if (!rk_here()) ink_mouse_cancel();
            else { double left = rk_line_ms + RK_LIFE_MS - rk_now_ms(); if (left < slice) slice = left > 1 ? (int)ceil(left) : 1; }
        }
        slice = who_slice(slice); /* who */
        if (ink_wake_due || ink_waiting()) { ink_wake_due = 0; int w = ink_wake(p, n); if (w) return w; }
        if (slice > 0) slice = ink_ptr_slice(slice), ink_ptr_settle();
        int r = ink_slice(p, n, slice), err = errno;
        ink_ptr_lift();
        if (ink_epoch != epoch) return 0; /* it was hidden: p holds the devices of before */
        if (ink_rk_ready) ink_rk_pump();
        if (ink_home_due) {
            ink_home_due = 0;
            ink_go_home(0, 0);
            return 0; /* it was hidden: p holds the devices of before */
        }
        sh_tick();
        if (!r) who_tick(); /* who */
        errno = err; /* the app sees poll's own errno, not that of a file sh_tick read */
        if (r) return r;
        if (ink_wake_due || ink_waiting()) { ink_wake_due = 0; int w = ink_wake(p, n); if (w) return w; }
        if (timeout >= 0 && sh_dev_steady_ms() >= end) return 0;
    }
}

static int ink_poll(struct pollfd *p, nfds_t n, int timeout) {
    int was = ink_use(0), r = ink_poll_glass(p, n, timeout), err = errno;
    ink_use(was), errno = err;
    return r;
}

/* ---- touch ---------------------------------------------------------------------------------------------------- */

/* Drawing a backlog of key presses must not leave the panel unread until the app queue empties. */
static void ink_before_draw(void) { if (ink_typing()) ink_touch(0); }

/* input_drain()'s hook: a finger that belongs to a sheet stays down through the app's quiet read, so the slider
 * keeps following it and its lift is seen (SPEC section 5.d). Every other finger is dropped, as upstream. */
static int ink_keeps_finger(void) { ink_start.n = ink_last.on = 0; return ink_on && ink_fate == INK_SHEET; }

static int ink_dx, ink_dy; /* from where the finger is to the key it means; its moves and its lift shift along */
static int ink_on_key(int *x, int *y); /* ui.h: moves an app place on the keyboard onto the key it means; returns which, or -1 */
static void ink_push(int type, int x, int y, int ux, int uy) {
    event e = {type, x + ink_dx, ink_app_y(y) + ink_dy, ux + ink_dx, ink_app_y(uy) + ink_dy};
    int start = type == EV_DOWN && t_down && !ink_in_synth && !ink_keyed;
    if (start) ink_start.due = sh_dev_steady_ms() + 45;
    if (start || (type == EV_MOVE && ink_start.n)) {
        int i = ink_start.n < 32 ? ink_start.n++ : 31;
        ink_start.e[i] = e, ink_start.moved[i] = sh_at.moved;
        return;
    }
    if (type == EV_TAP) {
        int quick = ink_start.n > 1 && sh_at.moved >= SH_DEAD; /* a stroke shorter than the wait: the app must see it go before it sees it end */
        ink_release_start();
        if (quick) { ink_last.on = 1, ink_last.moved = sh_at.moved, ink_last.e = e, ink_last.due = sh_dev_steady_ms() + 20; return; }
    }
    ink_push_marked(e, sh_at.moved);
}
/* The place in the queued EV_MOVE was held back and is older than the lift queued behind it (a quick short slide that
 * began at the bottom edge): the space bar counts it, though its rule is to ignore a place that comes with the lift. */
static int ink_late_move;
/* The followed finger's EV_DOWN (at its landing), EV_MOVE and EV_TAP. */
/* A landing carries in ux, uy where the finger really was: a slide over the letters is read from its true places. */
static int ink_x0, ink_y0; /* where on the glass it landed */
static void ink_push_down(void) { ink_late_move = 0, ink_push(EV_DOWN, ink_x0, ink_y0, ink_x0 - ink_dx, ink_y0 - ink_dy); }
static void ink_push_move(void) { if (want_moves) ink_push(EV_MOVE, t_x, t_y, t_x, t_y); }
static void ink_push_tap(void) { ink_push(EV_TAP, ink_x0, ink_y0, t_x, t_y); }
/* A finger on the keys that may still go Home: the app has its landing at once. It gets it only once, or it is taken back. */
static void ink_first_down(void) { if (!ink_told) ink_push_down(); ink_told = 0; }
static void ink_unsay(void) { if (ink_told) ink_push_marked((event){EV_TAP, INK_CANCEL, INK_CANCEL, INK_CANCEL, INK_CANCEL}, sh_at.moved); ink_told = 0; }

/* A sheet has just come up (down: its finger is still on the glass). The rest of the app's area goes into the copy,
 * and from now on the app draws there. */
static void ink_opened(int down) {
    if (!ink_side_lies) ink_keep(ink_base(), sh_top - 1), ink_keep(sh_bottom + 1, ink_real_h - 1); /* else all of it is there */
    fb = ink_copy, ink_asked = 0;
    if (down) ink_fate = INK_SHEET; /* the rest of this finger is the sheet's */
}

/* How fast the finger went up or down in its last 90 ms, in px per ms, also by the panel's clock: an app that was busy drawing sees its moves late. */
static double ink_swing, ink_swing_x; /* and to the side */
static struct { double t; int x, y; } ink_way[16];
static int ink_ways;
static void ink_way_to(double when, int y, int first) {
    if (first) ink_ways = 0;
    if (ink_ways == 16) memmove(ink_way, ink_way + 1, 15 * sizeof *ink_way), ink_ways--;
    ink_way[ink_ways].t = when, ink_way[ink_ways].x = t_x, ink_way[ink_ways++].y = y;
}
/* The speed in the 90 ms before `end`, from the places up to number i. */
static double ink_swing_to(int i, double end, int aside) {
    int last = i;
    while (i > 0 && ink_way[i].t > end - 90) i--;
    double from = ink_way[i].t > end - 90 ? ink_way[i].t : end - 90;
    return end - from < 10 ? 0 : (double)(aside ? ink_way[last].x - ink_way[i].x : ink_way[last].y - ink_way[i].y) / (end - from);
}
/* Measured on his own swipes (21 Dec 2026): they take 0.7 to 1 s and the finger has nearly stopped (0.02 to 0.2 px/ms) in the last 90 ms before it lifts, so
 * nothing ever glided. The screen is 160 ms and more behind the finger: what he sees go on is the speed of a moment ago. So the greatest speed at any
 * place of the last INK_SWING_BACK ms counts, unless the finger has turned round since. A finger that rests longer than that stops the page. */
#define INK_SWING_BACK 150
static double ink_swing_at(double when, int aside) {
    if (!ink_ways) return 0;
    double now = ink_swing_to(ink_ways - 1, when, aside), best = now;
    for (int i = ink_ways - 1; i > 0 && ink_way[i].t >= when - INK_SWING_BACK; i--) {
        double v = ink_swing_to(i, ink_way[i].t, aside);
        if (fabs(v) > fabs(best) && v * now >= 0) best = v;
    }
    return best;
}
/* The first report of a new finger: decides who gets it (desk/SPEC-1A.md section 2). push_down = 0 for a finger that
 * lifts before any report: upstream then gives only the tap. */
static void ink_land(int quiet, double when, int push_down) {
    ink_keyed = ink_told = 0, ink_x0 = t_x, ink_y0 = t_y;
    ink_way_to(when, t_y, 1);
    int px = ink_side_px(t_x, t_y), py = ink_side_py(t_x, t_y);
    if (!quiet) who_touch(); /* who: a new touch ends a moving figure */
    if (!quiet) idle_touch(); /* a touch on the bar or a sheet is a touch too */
    if (sh_sheet_up()) { ink_fate = INK_SHEET, sh_landing(px, py, when, 0); return; } /* also in a quiet read */
    if (quiet) { ink_fate = INK_NONE, sh_drop(); return; }
    int whose = sh_landing(px, py, when, !ink_home_swipe || ink_in_synth ? SH_HOME_OFF : ink_kb_top ? SH_HOME_KEYS : SH_HOME_ON);
    sh_mouse = ink_in_synth;
    if (ink_in_synth && whose == SH_HELD) { /* no edge swipe from the mouse: a click on the bar opens the sheets; where the bar is hidden, a click at the very edge */
        if (py < SH_BAR_ROWS && (sh_zone != SH_ZONE_HIDDEN || py < 8)) sh_zone = SH_ZONE_BAR;
        else sh_drop(), whose = SH_YOURS;
    }
    ink_fate = whose == SH_HELD ? INK_HELD : whose == SH_TAKEN ? INK_SWALLOW : INK_APP;
    ink_dx = ink_dy = 0;
    ink_keyed = ink_typing() && py >= ink_kb_top && ink_fate != INK_SWALLOW && !ink_in_synth;
    if (ink_keyed) {
        int x = t_x, y = ink_app_y(t_y);
        ink_on_key(&x, &y), ink_dx = x - t_x, ink_dy = y - ink_app_y(t_y);
    }
    if (push_down && !ink_keyed && ink_fate == INK_APP && who_capture(t_x, ink_app_y(t_y))) return; /* who */
    if (push_down && (ink_fate == INK_APP || ink_keyed)) ink_push_down(), ink_told = ink_fate == INK_HELD;
}

/* A new place of the finger. many: enough fingers for a screenshot are down, so the app's finger is frozen. */
static void ink_move(int quiet, int many, double when) {
    ink_way_to(when, t_y, 0);
    int r = sh_place(ink_side_px(t_x, t_y), ink_side_py(t_x, t_y), when);
    if (r == SH_HOME) { ink_unsay(), ink_going = 1; return; }
    if (r == SH_GIVEN_UP) sh_drop(), ink_fate = INK_APP, ink_first_down(); /* from its landing on it is the app's */
    /* On the keys only a climb that may be the flick to Home waits: a cursor that has moved cannot be taken back. */
    int now = ink_fate == INK_APP || (ink_fate == INK_HELD && ink_told && sh_at.y0 - ink_side_py(t_x, t_y) < SH_DEAD);
    if (now && !quiet && !many && !who_holding()) ink_push_move(); /* who */
}

/* The panel joins two quick taps into one touch (measured with his typing, 20 Dec 2026). On another key the finger jumps there within one
 * report, 51 px and more, after a rest of at least 68 ms; his swipes set out after 49 ms at most. On the same key there is only one long
 * press: 226 to 295 ms, while single ones took 68 to 172 ms. */
enum { INK_JUMP = 48, INK_REST = 16, INK_REST_MS = 60, INK_TWICE_MS = 210, INK_TWICE_MAX = 400, INK_STREAK_MS = 250 };
static int ink_px, ink_py;   /* the followed finger's place in the report before */
static double ink_still;     /* since when it has rested */
static double ink_key_end;   /* when the last key press ended */
static int ink_doubles(int x, int y); /* ui.h: is there a key at this app place that people type twice in a row? */

static int ink_jumped(double when) {
    int dx = abs(t_x - ink_px), dy = abs(t_y - ink_py), d = dx > dy ? dx : dy, rested = when - ink_still >= INK_REST_MS;
    if (d >= INK_REST) ink_still = when;
    if (d < INK_JUMP || !rested || !ink_typing() || (ink_fate != INK_APP && ink_fate != INK_HELD) || sh_at.y0 < ink_kb_top) return 0;
    if (sh_at.y0 >= SH_BELOW_KEYS) return 0; /* from below the keys: a swipe to Home */
    int x = ink_px, y = ink_app_y(ink_py), nx = t_x, ny = ink_app_y(t_y), was = ink_on_key(&x, &y), now = ink_on_key(&nx, &ny);
    return was >= 0 && now >= 0 && was != now; /* on the same key: a slide on the space bar */
}
/* An app with slide typing (suggest.h) sets ink_slides while a slide would be read. There a finger that has rested on a letter and sets out fast
 * looks at first like the jump to the next of two taps (52 of his 64 recorded slides were cut in pieces by that). What comes next tells: two
 * taps rest on the new key (1 to 8 px in the reports after the jump; once 46 % of the jump, then 1), a slide goes on (65 % of it and more). So a jump from letter to letter is
 * held back until the next reports say which it is; a touch that is a slide is never cut again. Jumps over INK_HOP are taps: his slides
 * made 131 px in one report at most. */
enum { INK_HOP = 160, INK_GOES_ON = 24, INK_GOES_PC = 55, INK_GONE = 60 }; /* GONE: before the jump to the next tap a finger had gone 39 px at most */
static int (*ink_slides)(int x, int y); /* is there a letter key at this app place? 0: no slide typing now, every such jump is a tap */
static int ink_slid;        /* this touch is a slide */
static struct { int on, small, n, jump, x0, y0, x[4], y[4]; double when, t[4]; } ink_pend; /* the jump held back: from where, the places since, when */
static int ink_letter(int x, int y) { y = ink_app_y(y); return ink_on_key(&x, &y) >= 0 && ink_slides(x, y); }

static void ink_jump(double when);
static void ink_next_key(int slot, double when);
static int ink_end_key(double when);
/* It was two taps: the first ends where it rested, the second landed with the jump. */
static void ink_pend_split(void) {
    int n = ink_pend.n - 1, rx = ink_x[ink_own], ry = ink_y[ink_own];
    ink_pend.on = 0;
    t_x = ink_pend.x0, t_y = ink_pend.y0;
    ink_x[ink_own] = ink_pend.x[n], ink_y[ink_own] = ink_pend.y[n];
    if (ink_end_key(ink_pend.when)) sh_hand_id(&sh_fingers, ink_own, 1, 1, ink_pend.when), ink_next_key(ink_own, ink_pend.when);
    ink_x[ink_own] = rx, ink_y[ink_own] = ry;
    t_x = rx, t_y = ry;
}
/* A report of the followed finger. 1: it is held back, or it has become a new press. */
static int ink_slide_or_taps(double when) {
    if (ink_in_synth) return 0; /* a mouse never jumps from key to key */
    int dx = abs(t_x - ink_px), dy = abs(t_y - ink_py), d = dx > dy ? dx : dy;
    if (ink_pend.on) {
        if (when - (ink_pend.small ? ink_pend.when : ink_pend.t[ink_pend.n - 1]) >= INK_REST_MS) { /* it has rested there: in two reports, or in none for a while */
            ink_pend_split();
            t_moved = 1;                                           /* this report is the second press's */
        } else if (d >= INK_GOES_ON && d * 100 >= ink_pend.jump * INK_GOES_PC) {
            int x = t_x, y = t_y;
            ink_pend.on = 0, ink_slid = 1;
            for (int i = 0; i < ink_pend.n; i++) t_x = ink_pend.x[i], t_y = ink_pend.y[i], ink_move(0, 0, ink_pend.t[i]);
            t_x = x, t_y = y;
            return 0;
        } else {
            int i = ink_pend.n++;
            ink_pend.x[i] = t_x, ink_pend.y[i] = t_y, ink_pend.t[i] = when;
            if (++ink_pend.small >= 2) ink_pend_split();
            return 1;
        }
    }
    if (ink_slid || !ink_jumped(when)) return 0;
    if (ink_slides && sh_at.moved >= INK_GONE && ink_letter(sh_at.x0, sh_at.y0)) { ink_slid = 1; return 0; } /* it is far from its landing already */
    if (!ink_slides || d > INK_HOP || !ink_letter(ink_px, ink_py) || !ink_letter(t_x, t_y)) { ink_jump(when); return !t_moved; }
    memset(&ink_pend, 0, sizeof ink_pend);
    ink_pend.on = ink_pend.n = 1, ink_pend.jump = d, ink_pend.x0 = ink_px, ink_pend.y0 = ink_py, ink_pend.when = when;
    ink_pend.x[0] = t_x, ink_pend.y[0] = t_y, ink_pend.t[0] = when;
    return 1;
}
/* The app's finger ends: its tap, and a second one when it was two: only within fast typing, and when it took clearly longer than the
 * press before it. So slow presses stay one. */
static double ink_held __attribute__((unused)); /* how long the last tap took, by the panel's clock (filmhand.h) */
static void ink_push_key(double when) {
    static double one; /* how long the press before it took */
    double held = when - sh_at.when;
    ink_held = held;
    ink_push_tap();
    if (!ink_typing() || sh_at.y0 < ink_kb_top || ink_in_synth) return;
    int two = held >= INK_TWICE_MS && held < INK_TWICE_MAX && held >= 1.4 * one && sh_at.when - ink_key_end <= INK_STREAK_MS
              && sh_at.moved < INK_JUMP && ink_doubles(sh_at.x0 + ink_dx, ink_app_y(sh_at.y0) + ink_dy);
    if (two) ink_push_down(), ink_push_tap();
    one = two ? held / 2 : held, ink_key_end = when;
}

static double ink_held_ms; /* how long the finger of the last EV_TAP was down, by the panel's own clock */
static void ink_lift(int quiet, double when) {
    t_down = 0, ink_held_ms = when - sh_at.when, ink_swing = ink_lies ? -ink_swing_at(when, 1) : ink_swing_at(when, 0), ink_swing_x = ink_swing_at(when, !ink_lies);
    if (!ink_in_synth) touch_save(); /* the file holds the panel's places: the mouse's are not */
    ink_saved = 1;
    int fate = ink_fate, r = sh_lift(ink_side_px(t_x, t_y), ink_side_py(t_x, t_y), when);
    ink_fate = INK_NONE;
    if (r == SH_OPENED) ink_opened(0);
    if (r == SH_HOME) ink_unsay(), ink_going = 1;
    if (quiet) { ink_start.n = 0; who_drop(); return; } /* who */
    if (who_holding()) { /* who: a tap on the figure */
        if (who_lift(t_x, ink_app_y(t_y), sh_at.moved)) return;
        if (r != SH_GIVEN_UP && r != SH_TAP) ink_push_down();
    }
    if (!ink_in_synth && (fate == INK_APP || fate == INK_HELD) && r != SH_OPENED && r != SH_HOME) {
        int nav = sh_side ? gest_edge(ink_y0, t_y - ink_y0, t_x - ink_x0, ink_real_h) : gest_edge(ink_x0, t_x - ink_x0, t_y - ink_y0, W);
        if (ink_keyed && when - sh_at.when > SH_FLICK_MS) nav = 0; /* a word slid over the keys ("people" begins at the right edge; his quickest took 270 ms) */
        if (nav) {
            event e = {nav > 0 ? EV_BACK : EV_NEXT, ink_x0, ink_app_y(ink_y0), t_x, ink_app_y(t_y)};
            int took = ink_tell_gesture(&e);
            if (took || nav < 0 || ink_keyed) {
                if (ink_keyed || (fate == INK_APP && !ink_start.n))
                    ink_push_marked((event){EV_TAP, INK_CANCEL, INK_CANCEL, INK_CANCEL, INK_CANCEL}, sh_at.moved);
                ink_start.n = ink_told = 0;
                if (!took && nav < 0) ink_push_marked(e, sh_at.moved);
                else if (!took) ink_back_swipe(); /* its own places would press the key it landed on */
                return;
            }
        }
    }
    if (r == SH_GIVEN_UP) ink_first_down(), ink_push_move(), ink_push_tap(), ink_late_move = 1;
    else if (r == SH_TAP) ink_first_down(), ink_push_tap(); /* a landing the shell held back was a tap after all */
    else if (fate == INK_APP) ink_push_key(when);
    else ink_unsay(); /* too short for Home: swallowed */
}

/* The screenshot's fingers have taken over: the app's own finger, if it has one, ends on nothing, so that the app undoes
 * its pressed look. */
static void ink_cancel(void) {
    int held = who_holding(); /* who: the app has not heard of a finger on the figure */
    who_drop();
    ink_pend.on = 0;
    if (t_down && ink_fate == INK_APP && !ink_start.n && !held) ink_push_marked((event){EV_TAP, INK_CANCEL, INK_CANCEL, INK_CANCEL, INK_CANCEL}, sh_at.moved);
    ink_unsay();
    ink_start.n = 0, ink_fate = INK_SWALLOW;
}

static void ink_take(int slot) {
    ink_own = slot, t_x = ink_x[slot], t_y = ink_y[slot];
    t_down = ink_new = t_moved = 1, ink_saved = 0;
    ink_slid = ink_pend.on = 0;
}

/* Another press has begun on the keys while the followed finger is down: that one ends as a key. 0: it stays. */
static int ink_end_key(double when) {
    if (ink_fate == INK_HELD) {
        /* On its way up it may still be the flick to Home. Anything else is typing: the space bar lies there. */
        if (sh_at.y0 - ink_side_py(t_x, t_y) >= SH_DEAD) return 0;
        int slid = sh_at.moved >= SH_DEAD;
        sh_drop(), ink_first_down();
        if (slid) ink_push_move();
        ink_push_tap();
        ink_late_move = slid, ink_key_end = when;
    } else if (ink_fate == INK_APP) ink_push_key(when);
    else return !t_down;
    return 1;
}
static void ink_next_key(int slot, double when) {
    ink_take(slot);
    ink_px = t_x, ink_py = t_y, ink_still = when;
    ink_new = t_moved = 0;
    ink_land(0, when, 1);
}
/* Both thumbs landed on keys. The old slot goes on counting: two that go up are still Send. */
static void ink_roll(double when) {
    if (ink_pend.on && t_down) ink_pend_split();
    int s = ink_other;
    ink_other = -1;
    if (!sh_fingers.f[s].down || ink_side_py(ink_x[s], ink_y[s]) < ink_kb_top || sh_at.y0 < ink_kb_top) return;
    if (!ink_end_key(when)) { if (ink_fate == INK_HELD) sh_fingers.f[s].counts = 0; return; }
    /* The old lift can also have come later in the same report. */
    ink_next_key(s, when);
}
/* The same slot, but another press. */
static void ink_jump(double when) {
    t_x = ink_px, t_y = ink_py;
    if (ink_end_key(when)) sh_hand_id(&sh_fingers, ink_own, 1, 1, when), ink_next_key(ink_own, when);
    else t_x = ink_x[ink_own], t_y = ink_y[ink_own];
}
static int ink_want_pinch;
static struct { int two, on, ended, a, b, ax, ay, bx, by, x0, y0, x, y; double far0, far; } ink_pinch; /* see ink_pinch_turn */
/* The kernel's queue overflowed: lifts may be missing, so no finger counts as down, or it could block the touch for
 * good (the other fingers' records are ignored while one is followed). */
static void ink_lost(int quiet) {
    if (!quiet) ink_cancel();
    ink_start.n = ink_told = 0;
    who_drop(); /* who */
    sh_drop();
    memset(&sh_fingers, 0, sizeof sh_fingers);
    if (ink_pinch.on) ink_pinch.ended = 1;
    ink_pinch.on = ink_pinch.two = 0;
    t_down = 0, t_moved = 0, ink_new = 0, ink_fate = INK_NONE, ink_other = -1;
    ink_pend.on = 0;
}

/* Two fingers that move apart or together, for an app that sets ink_want_pinch. Places are real px, or those of a sideways page. The app sees `on` while they move and `ended`
 * once when one has lifted (it sets that back to 0); its own finger was cancelled when they set out. The screenshot's fingers both go down: while one
 * finger moves the same way as the other, or rests and the other has not gone far, it is no pinch yet. */
enum { INK_PINCH = 40, INK_PINCH_ONE = 110, INK_PINCH_REST = 24, INK_PINCH_NEAR = 120 };
static void ink_pinch_turn(void) {
    int n = 0, f[2] = {-1, -1};
    for (int i = 0; i < SH_SLOTS; i++) if (sh_fingers.f[i].down) { if (n < 2) f[n] = i; n++; }
    if (ink_pinch.on) {
        if (!sh_fingers.f[ink_pinch.a].down || !sh_fingers.f[ink_pinch.b].down) { ink_pinch.on = ink_pinch.two = 0, ink_pinch.ended = 1; return; }
    } else if (!ink_want_pinch || n != 2 || sh_fingers.done || ink_kb_top || (ink_fate != INK_APP && !ink_pinch.two) || !t_down) { ink_pinch.two = 0; return; }
    else if (!ink_pinch.two || f[0] != ink_pinch.a || f[1] != ink_pinch.b) {
        ink_pinch.two = 1, ink_pinch.a = f[0], ink_pinch.b = f[1];
        ink_pinch.ax = ink_x[f[0]], ink_pinch.ay = ink_y[f[0]], ink_pinch.bx = ink_x[f[1]], ink_pinch.by = ink_y[f[1]];
        ink_pinch.x0 = (ink_pinch.ax + ink_pinch.bx) / 2, ink_pinch.y0 = (ink_pinch.ay + ink_pinch.by) / 2, ink_spot(&ink_pinch.x0, &ink_pinch.y0);
        ink_pinch.far0 = hypot(ink_pinch.ax - ink_pinch.bx, ink_pinch.ay - ink_pinch.by);
        return;
    }
    int ax = ink_x[ink_pinch.a], ay = ink_y[ink_pinch.a], bx = ink_x[ink_pinch.b], by = ink_y[ink_pinch.b];
    double far = hypot(ax - bx, ay - by);
    if (!ink_pinch.on) {
        double mx = ax - ink_pinch.ax, my = ay - ink_pinch.ay, nx = bx - ink_pinch.bx, ny = by - ink_pinch.by;
        int one = hypot(mx, my) < INK_PINCH_REST || hypot(nx, ny) < INK_PINCH_REST;
        if (one && fabs(my + ny) > fabs(mx + nx)) return; /* other finger may be a report behind */
        if (fabs(far - ink_pinch.far0) < (one ? INK_PINCH_ONE : INK_PINCH) || (!one && mx * nx + my * ny > 0)) return;
        ink_pinch.on = 1, ink_pinch.ended = 0;
        ink_cancel();
        sh_fingers.done = 1; /* nothing else from these fingers until both have lifted */
        if (ink_pinch.far0 < INK_PINCH_NEAR) ink_pinch.far0 = INK_PINCH_NEAR;
    }
    ink_pinch.far = far, ink_pinch.x = (ax + bx) / 2, ink_pinch.y = (ay + by) / 2, ink_spot(&ink_pinch.x, &ink_pinch.y);
}

/* Keep all slots current, but only the followed one moves the app's finger. The two-finger gestures count up and down as he holds it. */
static int ink_hand_y(int slot) { return sh_side ? W - 1 - ink_x[slot] : ink_y[slot]; }
static int ink_hand_x(int slot) { return sh_side ? ink_y[slot] : ink_x[slot]; }
static void ink_place(const struct input_event *e) {
    if (e->code == ABS_MT_POSITION_X) {
        ink_x[ink_slot] = ink_in_synth ? e->value : (e->value - tx0) * (W - 1) / (tx1 - tx0 ? tx1 - tx0 : 1);
        if (sh_side) sh_hand_y(&sh_fingers, ink_slot, ink_hand_y(ink_slot)); else sh_hand_x(&sh_fingers, ink_slot, ink_x[ink_slot]);
    } else if (e->code == ABS_MT_POSITION_Y) {
        ink_y[ink_slot] = ink_in_synth ? e->value : (e->value - ty0) * (ink_real_h - 1) / (ty1 - ty0 ? ty1 - ty0 : 1);
        if (sh_side) sh_hand_x(&sh_fingers, ink_slot, ink_y[ink_slot]); else sh_hand_y(&sh_fingers, ink_slot, ink_y[ink_slot]);
    } else return;
    if (ink_slot == ink_own) t_x = ink_x[ink_slot], t_y = ink_y[ink_slot], t_moved = 1, ink_saved = 0;
}
/* The records left in a read when the app does not go on with it: after a sleep (the panel's Sleep), and before it goes
 * Home. They do nothing, but the finger's place is followed and its lift saved to /run/own/touch. */
static void ink_rest(const struct input_event *e, long k) {
    for (; k > 0; k--, e++) {
        if (e->type != EV_ABS) continue;
        if (e->code == ABS_MT_SLOT) ink_slot = e->value;
        else if (ink_slot != ink_own || (unsigned)ink_slot >= SH_SLOTS) continue;
        else if (e->code == ABS_MT_TRACKING_ID && e->value < 0) touch_save(), ink_saved = 1;
        else ink_place(e);
    }
}
/* Ends or hides the app: Desk shows its Home. exit(), not _exit(), so that the app's atexit handlers save its work. */
static void ink_go_home(const struct input_event *e, long k) {
    ink_rest(e, k);
    if (!ink_saved) touch_save(), ink_saved = 1;
    if (!ink_hide || !ink_hide(INK_GO_HOME)) exit(INK_GO_HOME);
}

/* The next records: the mouse's finger first (made here), else the panel's. A real finger that lands while the mouse's is down ends it
 * first: the real batch waits one turn. */
static struct input_event ink_stash[64];
static long ink_stash_n;
static int ink_waiting(void) { return ink_mq_n > 0 || ink_stash_n > 0; }
static long ink_read_records(struct input_event *ev, long size) {
    long n;
    if (ink_mq_n) {
        if (!ink_in_synth) ink_slot_real = ink_slot;
        ink_in_synth = 1;
        return ink_mq_records(ev, size / (long)sizeof *ev) * (long)sizeof *ev;
    }
    if (ink_in_synth) ink_in_synth = 0, ink_slot = ink_slot_real;
    if (ink_stash_n) { memcpy(ev, ink_stash, (size_t)(n = ink_stash_n)); ink_stash_n = 0; return n; }
    n = read(touchfd, ev, size);
    if (n > 0 && ink_mouse_down)
        for (long i = 0; i < n / (long)sizeof *ev; i++)
            if (ev[i].type == EV_ABS && ev[i].code == ABS_MT_TRACKING_ID && ev[i].value >= 0) {
                memcpy(ink_stash, ev, (size_t)n), ink_stash_n = n;
                ink_mouse_cancel();
                return ink_read_records(ev, size);
            }
    return n;
}

/* input_events()'s hook: reads the touch panel as upstream does, in real px, and routes each finger. Returns 0
 * without the shell, and upstream's reading runs. */
static int ink_touch_glass(int quiet) {
    enum { BATCH = 64 };
    struct input_event ev[BATCH];
    long n;
    unsigned epoch = ink_epoch;
    if (!ink_on) return 0;
    if (quiet && ink_fate == INK_HELD) sh_drop(), ink_fate = INK_NONE; /* a quiet read drops a held finger: no sheet, no tap */
    /* Leave room for a whole read, including held taps (down, move, tap). */
    while (touchfd >= 0 && (quiet || !ink_kb_top || (evq_tail + EVQ - evq_head) % EVQ < EVQ - 3 * BATCH)
           && (n = ink_read_records(ev, sizeof ev)) > 0)
        for (long i = 0, k = n / (long)sizeof *ev; i < k; i++) {
            struct input_event *e = &ev[i];
            double when = e->input_event_sec * 1e3 + e->input_event_usec / 1e3;
            if (e->type == EV_ABS) {
                if (e->code == ABS_MT_SLOT) { ink_slot = e->value; continue; }
                if ((unsigned)ink_slot >= SH_SLOTS) continue;
                if (e->code == ABS_MT_TRACKING_ID) {
                    sh_hand_id(&sh_fingers, ink_slot, e->value >= 0, !sh_sheet_up() && !ink_in_synth, when); /* the mouse's finger is no screenshot finger */
                    if (e->value >= 0) sh_hand_y(&sh_fingers, ink_slot, ink_hand_y(ink_slot)), sh_hand_x(&sh_fingers, ink_slot, ink_hand_x(ink_slot));
                    if (ink_slot != ink_own && (t_down || e->value < 0)) {
                        if (e->value >= 0 && !quiet && ink_kb_top && (ink_new || ink_fate == INK_APP || ink_fate == INK_HELD))
                            ink_other = ink_slot;
                        continue;
                    }
                    /* The followed finger lifts. A new id while it is down: its lift was lost, so it lifts here,
                     * before the new finger. */
                    if (t_down) {
                        if (ink_new) ink_new = 0, ink_land(quiet, when, 0);
                        if (ink_pend.on) { if (quiet) ink_pend.on = 0; else ink_pend_split(); }
                        if (ink_epoch != epoch) { ink_rest(e + 1, k - i - 1); return 1; } /* the panel's Sleep: the rest is dropped */
                        ink_lift(quiet, when);
                    }
                    /* As upstream: a finger landing where the last one lifted sends no place, so the landing
                     * itself counts as movement. */
                    if (e->value >= 0) ink_take(ink_slot);
                } else ink_place(e);
            } else if (e->type == EV_SYN && e->code == SYN_DROPPED) {
                ink_lost(quiet);
            } else if (e->type == EV_SYN && e->code == SYN_REPORT) {
                int many = quiet ? SH_NOTHING : sh_report();
                if (many) {
                    if (ink_new) ink_new = 0, ink_land(quiet, when, 1), sh_drop();
                    if (many == SH_MANY) ink_pinch_turn();
                    ink_other = -1, ink_cancel();
                    t_moved = 0;
                    continue;
                }
                if (t_down && t_moved) {
                    if (ink_new) ink_still = when;
                    else if (!quiet && ink_slide_or_taps(when)) t_moved = 0;
                    ink_px = ink_x[ink_own], ink_py = ink_y[ink_own];
                }
                if (t_down && t_moved) {
                    t_moved = 0;
                    if (ink_new) ink_new = 0, ink_land(quiet, when, 1);
                    else ink_move(quiet, ink_pinch.two, when);
                    if (ink_epoch != epoch) { ink_rest(e + 1, k - i - 1); return 1; }
                }
                if (ink_other >= 0) ink_roll(when);
                if (!quiet) ink_pinch_turn();
            }
            if (ink_going) { ink_go_home(e + 1, k - i - 1); return 1; } /* it was hidden, and shows again */
        }
    /* Once per read, with the newest place: the swipe that opens a sheet, and the slider's knob. */
    if (t_down && sh_follow() == SH_OPENED) ink_opened(1);
    return 1;
}

#include "who.h" /* who */
static int ink_touch(int quiet) {
    int was = ink_use(0), took = ink_touch_glass(quiet);
    ink_use(was);
    return took;
}

/* This part of a sideways page onto the glass. A page that moves calls it itself, while the display is still busy with the picture before: the refresh that
 * follows, of the same part, then only sends it. */
static int ink_is_put;
static void ink_put(int x, int y, int w, int h) {
    if (!ink_in_page) return;
    const unsigned char *page = fb;
    if (x < 0) w += x, x = 0;
    if (y < 0) h += y, y = 0;
    if (x + w > W) w = W - x;
    if (y + h > H) h = H - y;
    if (w <= 0 || h <= 0) return;
    ink_use(0), ink_turner(page, fb, (int[]){x, y, w, h}), ink_use(1), ink_is_put = 1;
}
/* refresh() for everything after this file: the app's, in the places of its page. */
static void ink_refresh(int x, int y, int w, int h, int wf, int full, int wait) {
    if (!ink_in_page) { refresh(x, y, w, h, wf, full, wait); return; }
    int left = H - y - h;
    if (!ink_is_put) ink_put(x, y, w, h);
    ink_is_put = 0;
    ink_use(0), refresh(left, x, h, w, wf, full, wait), ink_use(1);
}
#define refresh ink_refresh
#endif
