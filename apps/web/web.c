/* web: real web pages (companion/SPEC.md sections 2 and 4). Chrome draws them on the Mac; this app shows the pictures and
 * sends touches and typing back. Without the Mac it lists the articles that were saved as books.
 *
 * Nothing here waits but poll(), over touch, power button and socket (link.h). Everything on the page is pure black and
 * white, so that the fast A2 refresh shows it exactly; only the keys have InkOS's four greys, and the offline page Inkwell's.
 * Never in the log: addresses, titles, anything typed. */
#include "ui.h"
#include "hand.h"
#include "handui.h"
#include "live.h"
#include "filmhand.h"
#include "kbd.h"
#include "web/link.h"
#include "web/inkkeys.h"
#include "web/inkwords.h"
#include "web/inkpanel.h"
#include "coast.h"
#include "web/favs.h"
#include <limits.h>
#include <signal.h>
#include <sys/wait.h>

enum { TOOL_H = 64, STRIP = 40, STRIP_TAP = 60, BAR_H = STRIP + TOOL_H, VIEW_Y = 0, BAR_HIT = BAR_H + 16, EDGE = 120, SAY_H = 56, LINE_H = 96, INFO_H = 92 }; /* px; STRIP: a tap in these top rows shows and hides our bar;
 * the buttons stand below it, so that a tap on one never hides them. BAR_HIT: a tap this close below the bar is the bar's */
#define A2_MS panel_ms(1)
#define GC16_MS panel_ms(0)
#define DU_MS panel_du_ms()
enum { GAIN = 150 };     /* percent: the page goes this much further than the finger (his wish, 20 Dec 2026); not where he has zoomed in */
enum { EDGE_LEFT = GEST_EDGE }; /* a finger that lands this near to the left edge means Back, also in a page he has zoomed into */
enum { MARK_MS = 70, MARK_STAYS = 1000, RETRY = 5000, SILENT = 10000, DOUBT = 5000, SAY_MS = 5000, CLEAR_MS = 1000, CALM_MS = 3000 }; /* CALM: no finger for so long, then a black flash of a box disturbs nobody */
#define MOVED_ONE 12 /* so many moved pictures wear the screen like a new one. Measured on 25 Dec 2026, since every dot that has moved gets its last pushes (panel.h): after 20 pages and 60 swipes without a flash only a breath was left */
#define WHOLE_MAX 12 /* every 12th picture of the whole view comes with a full flash (every 6th in dark mode) */
#define LAST "/tmp/web.last"
#define DOCS "/mnt/us/documents/"
#define SAVED "/mnt/us/linux/web.saved"

static double now_ms(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}
/* Copies a text, cut between two characters where it is too long. */
static void keep(char *to, int cap, const char *s) {
    int n = strlen(s);
    if (n >= cap) for (n = cap - 1; n > 0 && (s[n] & 0xC0) == 0x80;) n--;
    memcpy(to, s, n), to[n] = 0;
}

/* ---- what the app knows ---------------------------------------------------------------------------------------- */

static unsigned char *view;    /* the page as the Mac sent it, packed as it comes: link_h rows of link_w / 8 bytes */
static unsigned char *favs;    /* the Favourites page, packed the same way: drawn here */
#define START "start.html"     /* its address: the Mac's start page */
static int favs_on;            /* it stands in for the picture in `view` */
static const unsigned char *page_dots(void) { return favs_on ? favs : view; } /* what the screen shows of the page */
static int have, fresh;        /* there is a picture; it is newer than LAST */
static int frame_waits;        /* a whole frame is in link_dots, and waits for the panel */
static rect vid; /* in view dots, before lift and the bar */
static int moved_n, vid_moved; /* how often he has moved the page; that when the film's box came */
/* A film has ended here, or lies elsewhere now: its last picture is still on the screen, and the Mac sends only what has changed in the page. All of its place is drawn
 * with the next picture, or by itself a moment later. A running film's place is never drawn (around_video). */
enum { OWED_MS = 1000 };
static struct { rect r; double by; } owed;
static rect rest; /* a moving picture came to rest here: one clean refresh, once he has rested too (clean_when); w = 0: none */
static int seen_dark = -1; /* dark mode at the last turn: a switch while a video rests needs its box again */
static int wholes;             /* pictures of the whole view since the last flash */
static int other;              /* the next one shows another page */
static int swiped;             /* the last thing he did was to move the page: an address that changes now is the same page further on (an endless list) */
static struct { int back, forward, canread, video, zoom25, loading, scale, wide; } page; /* scale: percent, what two fingers made of it */
static char url[LINK_LINE], title[LINK_LINE];
static int focus;              /* the Mac says that a text field of the page has the focus */
static int focus_news;         /* "field" lines of this read: 1 a field got it, -1 none has it, 0 no news */
static int focus_secret, focus_area, focus_kind; /* focus_kind: which keyboard that field gets, INKKEYS_... */

static enum { KEYS_OFF, KEYS_ADDRESS, KEYS_FIELD } keys;
static int offline;            /* the offline page shows, not the view */
static int bar_on;             /* our bar shows. It lies over the page's top rows: the page never changes its size */
static void bar_turn(void);
static int bar_left; /* since the bar came, or was used, he has tapped in the page: a film that begins under it then sends it away */
/* Where a tap turns our bar: shown, the rows above its buttons; hidden, the middle third of the top edge, 60 px high, and all else is the page's (his, 21 Dec 2026). */
static int strip_at(int x, int y) { return bar_on ? y < STRIP : y < STRIP_TAP && x >= W / 3 && x < W * 2 / 3; }
static int view_top(void) { return bar_on ? BAR_H : 0; } /* the first row of the screen that is the page's */
static char say[200];          /* a line from the Mac, over the view's bottom; "" = none */
static double say_until;

static char typed[1024];       /* the line over the keys. In a password field: a * for each letter but the one at clear_at */
static int cur, secret, area, clear_at = -1, line_dirty;
static double clear_until, line_busy;

static double last_try, next_try, heard, looked, asked; /* looked: an answer to "look" (or to our hello) is due; asked: to a touch */
static int slept;

enum { Z_NONE, Z_VIEW, Z_FILM, Z_TOOLS, Z_KEYS, Z_OFFLINE, Z_WORDS, Z_ROW }; /* WORDS: he marks words; ROW: on the tools beside them */
static int zone, screens, zone_screen; /* where the finger landed, and on which screen: what it meant is gone with that screen */
static film_hand eye = {.rate = 100};
static int controls, on_controls;
static double rate_due;
static int rate_pending;
static void film_hide(int cancel);
static void film_cancel(void) {
    if (zone == Z_FILM) zone = Z_NONE;
    fh_forget(&eye), rate_pending = 0, film_hide(1);
}
static int land_x, land_y, land_moved;
static double land_at, land_since; /* since: by the panel's clock, when it came down */
/* Words he has marked, or a field he holds (Copy and Paste, below). Boxes are the view's, row is the screen's. */
enum { SEL_BOXES = 80 };
static struct {
    int is, x, y, due, goes;                   /* where his finger is; an answer is due; he has moved since */
    rect box[SEL_BOXES], want[SEL_BOXES];      /* a box for each line: as drawn, as told last */
    int n, wants, news;
    int write, full, line;                     /* one can write there; something stands there; it is our own line over the keys */
    rect field, link_box, row;
    char link[LINK_LINE], *words;
    int len, doing[3], dark, lift, bar, keys;
    double since, free;
} sel;
static void sel_off(void);
static void sel_drop(void);
static void sel_row(void);
static void sel_over(int x, int y, int w, int h);
static int stopped; /* the finger that is down has stopped a gliding page: it is no tap */
/* How long the finger was down. Our own clock also counts what we drew in between, so the panel's is better. */
static int held_ms(void) { double ms = ink_on ? ink_held_ms : now_ms() - land_at; return ms < 0 ? 0 : ms > 99999 ? 99999 : (int)ms; }
static double screen_when;             /* wall clock, as the touch records */

/* The page follows the finger: the Kindle moves the picture it has at once, the Mac scrolls the page behind it and says with each new picture
 * how far that one is already (`at`). Places in dots the finger has moved since it landed, down is more. */
static struct {
    int on, d, shown;       /* a finger drags; where it is now; where it was when the screen was last drawn */
    int base, next;         /* what `view` has moved already, and what the frame that comes next has */
    int sent, asent, waits, told;  /* what the Mac was told last, its answer is due, it has answered once */
    int came;               /* an `at` came with the next frame */
    int a, ashown, abase, anext; /* the same as d, shown, base, next, to the right: only in a page he has zoomed into */
    int straight;           /* the finger began up or down: until it lifts the page goes only up and down, also when zoomed in */
    int steps, fresh;       /* pictures drawn on the way; it has just begun */
    int glide;              /* the finger has lifted in a swing: the page goes on by itself (run) */
    double late;            /* a step could not be made, its rows are not here: when to look again */
    double asked;           /* when the Mac was asked last */
    int short_, short_d, short_a; /* the page went less far than it was asked to, and where to */
    int left, end;          /* the finger has lifted and the screen still stands between two places; the next frame is the one that ends it */
} drag;

/* The link under his finger turns black, as a button of ours does. Only the Mac knows its box. Not in the first MARK_MS: that may become a swipe. */
static struct { int x, y, w, h, on, down; double land, off; } mark;

/* His wish (21 Dec 2026): the page goes on so that he sees it, and a quick flick takes it on by about a screen. The curve is coast.h's, a little longer (COAST_PAGE); the lists keep
 * theirs. A flick that would go past GLIDE_FAR begins just as quickly and slows down sooner. */
enum { GLIDE_FAR = 2 }; /* views at most */
static struct { coast c; double d0, a0, ud, ua; } run; /* coasting after a quick swipe: where it began, direction; c counts dots from there */
static double carry; /* the speed of the page that this finger has stopped */

/* He loads the page again: a light grey sign at the top of it, until the new picture is there. `place` names the page by its V (companion/SPEC.md section 2):
 * the picture that comes with another V is the new page's. A Mac that sends none: the next picture after the loading has ended. due: it has to be drawn (again). */
static struct { int on, due, v, loads, ended; double since, end; } again;
enum { SIGN = 96, SIGN_GAP = 24, SIGN_GREY = 0xAA, SIGN_MS = 15000, SIGN_LATE = 1500 }; /* px, px, grey, ms: at most; after the loading if no picture comes */
static void sign_on(void);
static void sign_off(void);
static int sign_over(void);

/* Rotate in the Control Panel (apps/inkshell.h): turn_told is what the Mac was told of it last; side is the Mac's `side N`
 * (1: its pictures lie sideways); side_wait: the screen still shows the other way, so nothing of it is drawn again before
 * the next frame. */
static int turn_told, dark_told, side, side_wait;
static void side_change(int on);
static void turn_tell(void);
/* With Rotate on every page lies sideways, and is laid out for that: the first line of a link tells the Mac a view of 1448 x 1072 (laid). Web draws into such a
 * page as it does upright, and inkshell.h (ink_lie) turns the page onto the glass and the fingers back. Only a picture that the Mac has turned itself, a film in
 * full screen (side), goes to the glass as it comes. Everything but live.h, which draws on the glass, counts in the places of the view. */
static int laid;
static void view_shape(void);
static void side_reset(void) { if (side) side = 0, view_shape(); side_wait = 0; }
static rect on_glass(rect r) { return ink_lies && r.w ? (rect){H - r.y - r.h, r.x, r.h, r.w} : r; }
static rect on_page(rect r) { return ink_lies && r.w ? (rect){r.y, H - r.x - r.w, r.h, r.w} : r; }

static void screen_new(void) { press_forget(), memset(&drag, 0, sizeof drag), coast_stop(&run.c), carry = 0, memset(&mark, 0, sizeof mark), inkkeys_drop(), owed.r.w = 0, screens++, screen_when = sh_dev_wall_ms(), sel_drop(); }

/* ---- drawing --------------------------------------------------------------------------------------------------- */

/* A field of the page (his wish, 20 Dec 2026: no box over the keys). The Mac says with each picture where the field's cursor stands in it and how many of our
 * keys it has (`caret`); the letters that are not in it yet are written there by the Kindle, until the picture with them comes. Places are the view's.
 * Where the place is not known (a password, another site's frame) there is a box over the keys, as for an address. */
typedef struct { int ok, n, x, y, h, l, r, px; } caret;
static caret spot, spot_new;      /* of the picture in `view`; of the one that comes next */
static int spot_came;
static int boxed = 1;             /* the keys have the box */
static int lift;                  /* so many rows the view stands higher, for a field that would lie under the keys */
static struct { int n, code; } due[256]; /* what he typed last; code 0: something that only the Mac can show */
static int ndue, keys_sent;
static rect echo;                 /* where our own letters stand */
enum { WF_DU4 = 7 };              /* the display's mode for four greys; it takes no longer than DU */
static int board_top(void) { return inkkeys_top() - ink_off; } /* the keyboard itself: from here down */
static int keys_top(void) { return board_top() - (boxed ? LINE_H : 0) - (keys == KEYS_ADDRESS ? INFO_H : 0); } /* the keys and what belongs to them */
static int line_y(void) { return board_top() - LINE_H + 14; }
static int say_top(void) { return (keys ? keys_top() : H) - SAY_H; }
static int view_end(void) { return (say[0] ? say_top() : keys ? keys_top() : H) - VIEW_Y; }

static int min(int a, int b) { return a < b ? a : b; }
static int max(int a, int b) { return a > b ? a : b; }
static int clamp(int v, int n) { return v < 0 ? 0 : v >= n ? n - 1 : v; }
static int land_vx, land_vy; /* the landing, in the view */
__attribute__((format(printf, 1, 2))) static void tell(const char *fmt, ...);
static unsigned view_marker;
static double view_busy; /* the panel needs until then for the view's last refresh */
static int sel_covers(rect v) { return sel.row.w && v.x < sel.row.x + sel.row.w && v.x + v.w > sel.row.x && v.y - lift < sel.row.y - VIEW_Y + sel.row.h && v.y - lift + v.h > sel.row.y - VIEW_Y; }
static double view_free(void) { return fmax(view_busy, ink_finish_until); }
static int playing(void) { return live_place.w && !live_rests; }
static void busy_rest(void) { if (playing()) view_busy = fmax(view_busy, now_ms() + live_rest()); }
/* A film that stands still while the page moves (YouTube's, over the comments): its last picture stays on the screen after the lift, until it goes on. The page's
 * own picture is white there, and that was a white flash after each swipe. */
static rect kept;
static struct { int t, b; } vid_bars; /* how far the page's own bars reached over the view when the film's box came */
static int film_stands(void);
static int around_video(int x, int y, int w, int h, int wf);
static void video_close(void) {
    busy_rest(), live_close(), vid.w = kept.w = 0;
    film_cancel(), eye = (film_hand){.rate = 100}, controls = 0, rate_due = 0;
}
static int video_fits(void) {
    return vid.w && have && !offline && !drag.on && !drag.left && !ink_pinch.on && !ink_pinch.ended && !mark.on && !sel_covers(vid) &&
        !sh_sheet_up() && (!sh_peek_until || vid.y - lift + VIEW_Y >= INK_BAR) && vid.y - lift >= view_top() && vid.y + vid.h <= view_end() + lift &&
        (!keys || boxed || spot.y >= vid.y + vid.h || spot.y + spot.h <= vid.y);
}
/* When the film may begin: first the page around it gets its last pushes (desk/panel.h), because nothing is finished while a film runs. But something may always move
 * there (a player's clock, a banner): after FILM_WAITS the page is finished as it is, and then the film begins. */
enum { FILM_WAITS = 800, FILM_LATEST = 1300 };
static double vid_since; /* its box came */
static int vid_hurried;
static double film_when(double now) {
    if (now >= vid_since + FILM_LATEST) return view_free();
    double due = ink_on && !keys ? panel_due(now) : 1e9;
    return due < 1e9 ? fmin(fmax(view_free(), now + fmax(due, 0)) + 1, fmax(now + 1, vid_since + (vid_hurried ? FILM_LATEST : FILM_WAITS))) : view_free();
}
static void video_turn(void) {
    if (vid.w || live_covered) {
        int fits = video_fits();
        if (!fits) busy_rest();
        /* A sheet, or keys over the film, can stay longer than the Mac waits for a view. */
        live_aside(sh_sheet_up() || ((keys || say[0] || bar_on) && !fits));
        if (fits && !playing() && !vid_hurried && now_ms() >= vid_since + FILM_WAITS) vid_hurried = 1, panel_hurry();
        if (fits && !playing() && now_ms() >= film_when(now_ms())) {
            rect g = on_glass((rect){vid.x, vid.y - lift + VIEW_Y, vid.w, vid.h});
            live_box(g.x, g.y, g.w, g.h);
        }
        if (playing()) kept.w = 0;
    }
    int was = ink_use(0);
    live_turn();
    ink_use(was);
}
static double touched; /* the last event of a finger */
static int lifted(int *y, int *h);
static void view_refresh_raw(int x, int y, int w, int h, int wf, int full) {
    refresh(x, y, w, h, wf, full, 0);
    view_marker = marker, view_busy = now_ms() + (wf == WF_A2 ? A2_MS : wf == WF_DU ? DU_MS : GC16_MS);
}
static int rect_without(rect *out, int n, rect r, rect hole) {
    int x0 = r.x > hole.x ? r.x : hole.x, x1 = r.x + r.w < hole.x + hole.w ? r.x + r.w : hole.x + hole.w;
    int y0 = r.y > hole.y ? r.y : hole.y, y1 = r.y + r.h < hole.y + hole.h ? r.y + r.h : hole.y + hole.h;
    if (x0 >= x1 || y0 >= y1) { out[n++] = r; return n; }
    if (y0 > r.y) out[n++] = (rect){r.x, r.y, r.w, y0 - r.y};
    if (y1 < r.y + r.h) out[n++] = (rect){r.x, y1, r.w, r.y + r.h - y1};
    if (x0 > r.x) out[n++] = (rect){r.x, y0, x0 - r.x, y1 - y0};
    if (x1 < r.x + r.w) out[n++] = (rect){x1, y0, r.x + r.w - x1, y1 - y0};
    return n;
}
/* In dark mode the display turns what the page sends; its photos have been turned beforehand by the Mac. A film that plays, or whose last picture still stands (kept), has its
 * own dots on the screen, in their true tones: the page leaves its place out. */
static void view_refresh(int x, int y, int w, int h, int wf, int full) {
    int moves = drag.on || drag.left || ink_pinch.on || ink_pinch.ended;
    rect f = !sh_dark || offline || sh_sheet_up() ? (rect){0} : kept.w ? kept : playing() && !moves ? vid : (rect){0}, parts[4];
    if (!f.w || !lifted(&f.y, &f.h)) { view_refresh_raw(x, y, w, h, wf, full); return; }
    int n = rect_without(parts, 0, (rect){x, y, w, h}, f);
    for (int i = 0; i < n; i++) view_refresh_raw(parts[i].x, parts[i].y, parts[i].w, parts[i].h, wf, full);
}
/* Before the next one. Its time is over by then, so this only makes sure. */
static void view_wait(void) {
    unsigned m[2] = {view_marker, 0};
    if (view_marker && !keys) ioctl(fbfd, MXCFB_WAIT_FOR_UPDATE_COMPLETE, m);
    view_marker = 0;
}

/* Draws the Favourites beside the screen, once each time they come: a page like any other from then on. */
static void favs_make(void) {
    unsigned char *was = fb, *pic = malloc((size_t)PITCH * link_h);
    int h = H;
    if (!pic) return;
    fb = pic, H = link_h;
    fav_draw();
    kbd_ink(&f_ui, 28, FAV_X, H - 44, "Another address, or words to search for: tap the middle of the top edge.", BLACK, 0);
    fb = was, H = h, hand_on();
    memset(favs, 0, link_w / 8 * link_h);
    for (int y = 0; y < link_h; y++) for (int x = 0; x < link_w; x++) if (pic[(size_t)y * PITCH + x] < 128) favs[y * (link_w / 8) + x / 8] |= 0x80 >> (x & 7);
    free(pic);
}

static void ink_center(font *f, int px, int cx, int y, const char *t, unsigned char ink, int pale) { kbd_ink(f, px, cx - text_width(f, px, t) / 2, y, t, ink, pale); }

/* The sign is drawn as he holds it. Only the copy onto the glass turns. */
enum { FILM_W = 220, FILM_H = 90 };
static unsigned char film_art[FILM_H][FILM_W];
static double film_until;
static int film_jump;
static void film_put(void) {
    rect b = on_page(live_hole);
    for (int j = 0; j < b.h; j++) {
        unsigned char *d = fb + (b.y + j) * PITCH + b.x;
        if (!eye.side) memcpy(d, film_art[j], b.w);
        else for (int i = 0; i < b.w; i++) d[i] = film_art[b.w - 1 - i][j];
    }
}
static void film_hide(int cancel) {
    rect b = on_page(live_hole);
    live_hole.w = film_jump = 0, film_until = 0;
    if (!b.w) return;
    /* The fields fill their own part. Elsewhere take the latest page, including any changes under the sign. */
    rect parts[4] = {b};
    int n = 1;
    if (live_have && !live_paused) {
        rect g = {live_m.x, live_m.y - ink_off, live_m.w * live_m.dot, live_m.h * live_m.dot}, m = on_page(g);
        n = rect_without(parts, 0, b, m);
        if (cancel) { /* A sheet or a drag may stop the fields before another one comes. */
            int l = b.x > m.x ? b.x : m.x, r = b.x + b.w < m.x + m.w ? b.x + b.w : m.x + m.w;
            int t = b.y > m.y ? b.y : m.y, end = b.y + b.h < m.y + m.h ? b.y + b.h : m.y + m.h;
            if (l < r && t < end) {
                for (int y = t; y < end; y++) for (int x = l; x < r; x++) {
                    rect d = on_glass((rect){x, y, 1, 1});
                    fb[y * PITCH + x] = live_mem[(d.y - g.y) / live_m.dot * live_mem_row + d.x - g.x];
                }
                ink_dark_off_for_this(1), refresh(l, t, r - l, end - t, WF_A2, 0, 0), ink_dark_off_for_this(0);
            }
        }
    }
    for (int i = 0; i < n; i++) {
        rect r = parts[i];
        for (int y = r.y; y < r.y + r.h; y++) {
            const unsigned char *row = view + y * (link_w / 8);
            for (int x = r.x; x < r.x + r.w; x++) fb[y * PITCH + x] = row[x / 8] & (0x80 >> (x & 7)) ? BLACK : WHITE;
        }
        view_refresh(r.x, r.y, r.w, r.h, WF_A2, 0);
    }
}
static void film_show(int rate, int jump, double now) {
    int wide = eye.side ? eye.h : eye.w, high = eye.side ? eye.w : eye.h;
    int w = wide < FILM_W ? wide : FILM_W, h = FILM_H;
    if (w < 120 || high < h) return;
    int u = jump ? (wide - w) * (jump < 0 ? 1 : 5) / 6 : (wide - w) / 2;
    int v = (high - h) / (jump ? 2 : 5);
    rect b = eye.side ? (rect){eye.x + high - v - h, eye.y + u, h, w} : (rect){eye.x + u, eye.y + v, w, h};
    rect hole = on_glass(b);
    if (live_hole.w && (live_hole.x != hole.x || live_hole.y != hole.y)) film_hide(0);
    char text[32];
    if (jump) {
        film_jump += jump, film_until = now + 700;
        snprintf(text, sizeof text, "%+d s", film_jump);
    } else {
        film_jump = 0, film_until = 0;
        snprintf(text, sizeof text, "%d.%02dx", rate / 100, rate % 100);
    }
    unsigned char *was = fb;
    int sw = W, sh = H, pitch = PITCH;
    fb = film_art[0], W = w, H = h, PITCH = FILM_W;
    fill(0, 0, w, h, BLACK), fill(3, 3, w - 6, h - 6, WHITE);
    ink_center(&f_ui_bold, 48, w / 2, (h - 48) / 2, text, BLACK, 0);
    fb = was, W = sw, H = sh, PITCH = pitch;
    live_hole = hole, film_put();
    ink_dark_off_for_this(1), refresh(b.x, b.y, b.w, b.h, WF_A2, 0, 0), ink_dark_off_for_this(0);
}
/* Bytes from..to-1 of a row of dots onto the screen; outside the row it is white. */
static void dots_draw(unsigned char *d, const unsigned char *s, int from, int to) {
    static unsigned char dots[256][8];
    if (!dots[0][0]) for (int b = 0; b < 256; b++) for (int i = 0; i < 8; i++) dots[b][i] = b & (0x80 >> i) ? BLACK : WHITE;
    for (; from < to && from < 0; from++, d += 8) memset(d, WHITE, 8);
    for (; from < to && from < link_w / 8; from++, d += 8) memcpy(d, dots[s[from]], 8);
    if (from < to) memset(d, WHITE, (to - from) * 8);
}
/* The view's dots inside the box (x and w in whole bytes), as far as nothing lies over them. */
static void view_draw(int x, int y, int w, int h) {
    rect b = on_page(live_hole);
    int under = b.w && x < b.x + b.w && x + w > b.x && y < b.y + b.h && y + h > b.y, y0 = y, h0 = h;
    for (int end = view_end() + lift; h > 0 && y < end && y < link_h; h--, y++) if (y - lift >= view_top()) dots_draw(fb + (y - lift + VIEW_Y) * PITCH + x, page_dots() + y * (link_w / 8), x / 8, (x + w) / 8);
    if (sel.is) sel_over(x, y0, w, h0);
    if (under) film_put();
    again.due = again.on; /* its grey is no part of the page: sign_turn puts it back */
    if (!have) ink_center(&f_ui, 36, W / 2, VIEW_Y + link_h / 3, "Waiting for the first picture from the Mac", BLACK, 0);
}
/* What lies over the page's dots there: the marker (one dot in four, under the words), and the row of tools. */
static void sel_marker(int x, int y, int w, int h) {
    for (int i = 0; i < sel.n; i++) {
        const rect b = sel.box[i];
        const int l = max(x, b.x), r = min(x + w, b.x + b.w), t = max(max(y, b.y), lift + view_top()), end = min(min(y + h, b.y + b.h), view_end() + lift);
        int black = 0, all = 1;
        for (int j = b.y; j < b.y + b.h; j += 3) for (int k = b.x; k < b.x + b.w; k += 5) all++, black += !!(page_dots()[(size_t)j * (link_w / 8) + k / 8] & 0x80 >> (k & 7));
        for (int j = (t + 1) & ~1; j < end; j += 2) { unsigned char *d = fb + (size_t)(j - lift + VIEW_Y) * PITCH; for (int k = (l + 1) & ~1; k < r; k += 2) d[k] = black * 2 > all ? WHITE : BLACK; }
    }
}
static void sel_over(int x, int y, int w, int h) {
    const rect r = {sel.row.x, sel.row.y - VIEW_Y + lift, sel.row.w, sel.row.h};
    sel_marker(x, y, w, h);
    if (!r.w || x >= r.x + r.w || x + w <= r.x || y >= r.y + r.h || y + h <= r.y) return;
    for (int j = r.y; j < r.y + r.h && j < link_h; j++) dots_draw(fb + (size_t)(j - lift + VIEW_Y) * PITCH + r.x, page_dots() + (size_t)j * (link_w / 8), r.x / 8, (r.x + r.w) / 8);
    sel_marker(r.x, r.y, r.w, r.h), inkwords_draw(fb, PITCH);
}
static void view_clear(void) { fill(0, view_top(), W, view_end() - view_top(), WHITE); } /* what of the screen is the page's */
/* While a finger drags: every row the Mac has sent, at its place in the page, so that a row stays there when the next picture begins further on.
 * Rows are counted from the top of the screen at the landing, `off` takes over what the swipe before has moved. */
enum { TALL = 16384 }; /* 2.2 MB, sideways 3: the rows of a drag, and since `place` the rows that the Mac sends for later (below) */
static struct { unsigned char *rows; int is[TALL], aside[TALL], off, news, paged; } tall; /* news: a row that stands on the screen has changed; paged: off counts the page's rows (a `place` was known) */
static void tall_wipe(void) { for (int i = 0; i < TALL; i++) tall.is[i] = 1 << 30; }
static void tall_clear(void) { tall_wipe(), tall.off = 0, tall.paged = 0; }

/* Read ahead (companion/SPEC.md section 2). `place V P L T B` says where the picture in `view` lies in the page: its row 0 is the page's row P; the page has L rows
 * (0: this page does not scroll, keep nothing); the top T and bottom B rows of the view are covered by things that do not scroll. While the page rests the Mac sends
 * the rows above and below (`ahead V P` and a frame 0), and they go into the ring by their row in the page: at rest tall.off = P, so that p = y - d + off is always
 * the page's row. A V that changes means: the rows before are no longer right. */
static struct { int ok, v, p, l, t, b, f, in_v, in_p; struct { int set, v, p, l, t, b, f; } pend; } ah; /* f: the number of the page's first row, for the Mac numbers the rows by what they show. ok: a place is known and the page scrolls; pend: came, but its picture is not here yet */
/* `still T B L R`: so many rows at the top and the bottom of the view, and so many of its columns at the left and the right, stay where they are when he scrolls (a site's
 * bar or menu, a player, all that is outside of a list in the page). */
static struct { int t, b, l, r; } stand;
static int stands(int j) { return page.scale <= 100 && (j < stand.t || j >= link_h - stand.b); }
/* `floats X Y W H ...`: boxes that float over the page (a round button, a bar with the page beside it). They stay, and the page goes on under them: what is
 * there comes in rows of `ahead`. x and w in bytes. */
static struct { int n; rect at[12]; } floats, hides; /* hides: where they were a moment ago, too (one that shrinks while he scrolls can still be on the picture): no part of the page, and nothing that stays */
/* The view's row j into the ring at the page's row p. What a box hides there stays as the ring has it, or is white. 0: nothing is new. */
static int ring_row(int p, int j, int aside) {
    static unsigned char one[256];
    int row = link_w / 8, i = p & (TALL - 1), had = tall.is[i] == p && tall.aside[i] == aside;
    unsigned char *to = tall.rows + i * row;
    memcpy(one, view + j * row, row);
    for (int n = 0; n < floats.n + hides.n && page.scale <= 100; n++) {
        rect b = n < floats.n ? floats.at[n] : hides.at[n - floats.n];
        if (j < b.y || j >= b.y + b.h) continue;
        if (had) memcpy(one + b.x, to + b.x, b.w); else memset(one + b.x, 0, b.w); /* not known yet: white, or a copy of the box would travel along */
    }
    if (had && !memcmp(to, one, row)) return 0;
    tall.is[i] = p, tall.aside[i] = aside, memcpy(to, one, row);
    return 1;
}
static int film_stands(void) { return vid.w && page.scale <= 100 && (vid.y + vid.h <= stand.t + 4 || vid.y >= link_h - stand.b - 4); }
static int ah_keep(void) { return ah.ok && page.scale <= 100; }
static int ah_bar(int j) { return ah.ok && (j < ah.t || j >= link_h - ah.b); } /* a row of the view that a bar covers */
/* The place that came goes with the picture that is in `view` now. 1: the rows of the view stand elsewhere than before. */
static int ah_commit(void) {
    if (!ah.pend.set) return 0;
    int moved = !ah.ok || ah.pend.v != ah.v || ah.pend.p != ah.p, ok = ah.pend.l > 0 && page.scale <= 100;
    if (!ok || !ah.ok || ah.pend.v != ah.v) tall_wipe(); /* another page, or none: what was sent before is no use */
    ah.ok = ok, ah.v = ah.pend.v, ah.p = ah.pend.p, ah.l = ah.pend.l, ah.t = ah.pend.t, ah.b = ah.pend.b, ah.f = ah.pend.f, ah.pend.set = 0;
    return moved && ok;
}
/* `row P`: the first row of the picture that comes next, while the page moves. `at` counts from where the finger began, and an answer can come when the next one is
 * down already; the row is right for either. */
static struct { int set, p; } moving;
static void ah_drop(void) { ah.ok = ah.pend.set = 0, tall_wipe(); }
/* The view's rows y .. y+h-1 are at the page's rows P + j. Not the rows that a bar covers, when the ring has those already: a site's fixed header is no part of the page. */
static void ah_rest(int y, int h) {
    if (!ah.ok) return;
    for (int j = y; j < y + h && j < link_h; j++) {
        if (stands(j)) continue; /* what lies under it is not known */
        int p = ah.p + j;
        if (tall.is[p & (TALL - 1)] != p || !ah_bar(j)) ring_row(p, j, 0);
    }
}
static void ah_settle(void) { if (ah_commit()) ah_rest(0, link_h); if (sign_over() && ah.v != again.v) sign_off(); } /* a place with no picture: it is for the one that is here */
/* A frame 0 (link_dots, link_pic.h rows) from `ahead V P`: for the ring only. An old V is thrown away. While a drag goes on, its rows must count the same way. */
static void ah_store(void) {
    int row = link_w / 8, top = tall.off - drag.shown;
    if (!ah.ok || ah.in_v != ah.v || page.scale > 100 || ((drag.on || drag.left) && !tall.paged)) return;
    for (int r = 0; r < link_pic.h; r++) {
        int p = ah.in_p + r, i = p & (TALL - 1);
        if (tall.is[i] == p && !memcmp(tall.rows + i * row, link_dots + r * row, row)) continue;
        if (drag.on && p >= top && p < top + link_h) tall.news = 1;
        tall.is[i] = p, tall.aside[i] = 0, memcpy(tall.rows + i * row, link_dots + r * row, row);
    }
}

static void tall_put(void) { /* the view, as drag.base and drag.abase say */
    int top = tall.off - drag.shown;
    for (int j = 0; j < link_h; j++) {
        if (stands(j)) continue;
        int p = j - drag.base + tall.off;
        if (tall.is[p & (TALL - 1)] == p && ah_bar(j)) continue;
        if (ring_row(p, j, drag.abase) && p >= top && p < top + link_h) tall.news = 1;
    }
}
/* One line in the log for each swipe: is it as quick and as even as the panel can? */
static struct { int n, white[2], d[40]; double t[40], late, up; char lift[80]; } way; /* lift: how fast the finger left, and what became of it */
static void way_step(int white) {
    double t = now_ms();
    if (way.n < 40) way.d[way.n] = drag.d, way.t[way.n] = t;
    if (!drag.glide && t - touched > way.late) way.late = t - touched; /* from the finger's last report to the picture */
    way.n++, way.white[drag.glide] += white;
}
static void way_told(void) {
    int n = way.n < 40 ? way.n : 40, at = 0;
    char s[640] = "";
    for (int i = 0; i < n && at < 600; i++) at += snprintf(s + at, sizeof s - at, " %d@%d", way.d[i], (int)(way.t[i] - way.t[0]));
    if (n > 2) fprintf(stderr, "web: swipe, %d pictures, %.1f a second, white rows %d and %d, finger to picture %d ms at most, lift at %d%s:%s\n", way.n, 1000 * (n - 1) / (way.t[n - 1] - way.t[0]), way.white[0], way.white[1],
                       (int)way.late, way.up ? (int)(way.up - way.t[0]) : -1, way.lift, s);
    memset(&way, 0, sizeof way);
}
/* A row of the page that is missing; beyond the page's top and end there is nothing to miss. */
static int tall_lacks(int p) { return tall.is[p & (TALL - 1)] != p && !(ah.ok && tall.paged && (p < ah.f || p >= ah.l)); }
/* The page where the finger is. What the Mac has not sent yet is white. Drawn while the picture before is still on its way: then the panel never waits. */
static void drag_draw(void) {
    int by = drag.d - drag.base, end = view_end(), white = 0;
    ink_before_draw();
    for (int y = view_top(); y < end; y++) {
        unsigned char *to = fb + (y + VIEW_Y) * PITCH;
        if (stands(y)) { /* a bar: as in the newest picture, for it can come and go under his finger. Where a film stands, its dots are only on the screen */
            if (!film_stands() || y < vid.y || y >= vid.y + vid.h) dots_draw(to, view + y * (link_w / 8), 0, link_w / 8);
            continue;
        }
        int p = y - drag.d + tall.off, i = p & (TALL - 1);
        if (tall.is[i] != p) memset(to, WHITE, W), white += tall_lacks(p);
        else {
            int aside = (int)lround((drag.a - tall.aside[i]) / 8.0);
            dots_draw(to, tall.rows + i * (link_w / 8), -aside, link_w / 8 - aside);
        }
        if (page.scale > 100) continue;
        const unsigned char *there = view + y * (link_w / 8);
        dots_draw(to, there, 0, stand.l), dots_draw(to + link_w - stand.r * 8, there, link_w / 8 - stand.r, link_w / 8);
        for (int n = 0; n < floats.n; n++) {
            rect b = floats.at[n];
            if (y >= b.y && y < b.y + b.h) dots_draw(to + b.x * 8, there, b.x, b.x + b.w);
        }
    }
    /* The page did not go along and he pulls on: it is at its top, and a lift from here loads it again (the Mac's PULL). */
    if (drag.told && page.scale <= 100 && stand.t < link_h && abs(drag.base) < GEST_DEAD && drag.d * 2 >= link_h) ink_center(&f_ui_bold, 34, W / 2, VIEW_Y + by / 2 - 20, "Let go to load again", BLACK, 0);
    ink_put(0, view_top(), W, end - view_top());
    view_wait(), way_step(white);
    view_refresh(0, view_top(), W, end - view_top(), WF_A2, 0);
    drag.shown = drag.d, drag.ashown = drag.a, tall.news = 0;
    if (++drag.steps % MOVED_ONE == 0) wholes++;
}
static void mark_on(void) {
    if (side_wait || !mark.w || mark.on || keys || drag.on) return;
    busy_rest();
    ink_before_draw(), invert(mark.x, mark.y + VIEW_Y, mark.w, mark.h);
    refresh(mark.x, mark.y + VIEW_Y, mark.w, mark.h, WF_A2, 0, 0);
    mark.on = 1;
}
/* Back to the page's dots. draw = 0: the whole view is drawn anyway. */
static void mark_off(int draw) {
    if (mark.on && draw && !side_wait) {
        int x = mark.x & ~7, w = ((mark.x + mark.w + 7) & ~7) - x;
        view_draw(x, mark.y, w, mark.h), refresh(x, mark.y + VIEW_Y, w, mark.h, WF_A2, 0, 0);
    }
    memset(&mark, 0, sizeof mark);
}
static void mark_turn(double now) {
    if (mark.down && mark.w && now >= mark.land + MARK_MS) mark_on();
    if (mark.on && !mark.down && now >= mark.off) mark_off(1);
}
static int drag_moved(void) { return drag.on && (tall.news || abs(drag.d - drag.shown) >= 8 || abs(drag.a - drag.ashown) >= 8); }
#define DRAW_MS (ink_lies ? 30 : 14) /* sideways the page is turned, too */
enum { AHEAD_MS = 240, AHEAD_MOST = 480 };
/* How fast the page goes with the finger, in dots per ms, over the last 90 ms. */
static double drag_speed(double now) {
    static struct { double t; int d; } was[8];
    static int n;
    if (drag.fresh) drag.fresh = n = 0;
    if (!n || now - was[(n - 1) % 8].t >= 15) was[n % 8].t = now, n++;
    was[(n - 1) % 8].d = drag.d;
    int old = n - 1;
    while (old > 0 && n - old < 8 && now - was[old % 8].t < 90) old--;
    double dt = now - was[old % 8].t;
    return dt >= 25 ? (drag.d - was[old % 8].d) / dt : 0;
}
static int within(double v, int most) { return v > most ? most : v < -most ? -most : (int)v; }
/* The Mac's picture is here about AHEAD_MS after the question: it is asked for the place where the page will be then. */
static int drag_ahead(double now) { int go = within(drag_speed(now) * AHEAD_MS, AHEAD_MOST); return abs(go) < 24 ? 0 : go; }

static void drag_lift(int d, int a) {
    drag.on = drag.waits = drag.glide = 0, drag.left = 1;
    way_told();
    if (d * 2 >= link_h && drag.told && page.scale <= 100 && abs(drag.base) < GEST_DEAD) sign_on(); /* pulled from the top: the Mac loads the page again */
    int ms = held_ms(); /* 300 at least: for less the Mac would go on further by itself, but that is what the glide is */
    tell("swipe %d %d %d %d %d\n", land_vx, land_vy, land_vx + (page.scale > 100 ? a : 0), land_vy + d, ms < 300 ? 300 : ms);
}
/* The Mac is slow now and then. Then the page does not run away into white: it goes with the finger as long as two thirds of the view are there, stands, and follows as soon
 * as the rows come. What lies beyond the page's top and end is no white of that kind, nor is it when the Mac has answered and sent no more: the page ends there. */
enum { WHITE_MOST = 3, GLIDE_WAITS = 1500 };
/* Past the page's end it gives only a third of the way, and goes back when he lets go. (At the top he pulls to load it again: all of the way.) */
static int tall_ends(int d) {
    if (!ah.ok || !tall.paged || page.scale > 100 || drag.glide || tall.is[(ah.l + 8) & (TALL - 1)] == ah.l + 8) return d;
    int end = tall.off - (ah.l - link_h);
    return end <= drag.shown + link_h && d < end ? end - (end - d) / 3 : d;
}
static int tall_known(int to) {
    int from = stand.t > view_top() ? stand.t : view_top(), end = link_h - stand.b < view_end() ? link_h - stand.b : view_end(); /* what a bar covers does not count */
    int most = (end - from) / WHITE_MOST, d = drag.shown, best = d, white = 0, by = to < d ? -1 : 1;
    if (!drag.waits || page.scale > 100 || (to > 0 && !drag.glide && drag.told && abs(drag.base) < GEST_DEAD)) return to;
    for (int j = from; j < end; j++) white += tall_lacks(tall.off - d + j);
    while (d != to) {
        int top = tall.off - d;
        white += by < 0 ? tall_lacks(top + end) - tall_lacks(top + from) : tall_lacks(top + from - 1) - tall_lacks(top + end - 1);
        d += by;
        if (white <= most) best = d;
    }
    return best;
}
/* The finger has lifted at d, a. From a quick swipe the page goes on by itself and slows down evenly (coast.h). One curve along its way: up and down,
 * and in a page he has zoomed into also to the side. */
static int run_d(double s) { return (int)lround(run.d0 + run.ud * s); }
static int run_a(double s) { return (int)lround(run.a0 + run.ua * s); }
static double run_end(void) { /* when the coast reaches its last step */
    if (!run.c.on || fabs(run.c.v) <= run.c.slow) return run.c.t0;
    double r = fabs(run.c.v) / run.c.slow;
    return r > 1 ? run.c.t0 + run.c.T * log(r) : run.c.t0;
}
static void drag_up(int d, int a) {
    int gain = page.scale > 100 ? 100 : GAIN, held = held_ms();
    double v = ink_on ? ink_swing * gain / 100 : drag_speed(now_ms()), va = ink_on && page.scale > 100 && !drag.straight ? ink_swing_x : 0;
    int top = page.scale <= 100 && drag.told && abs(drag.base) < GEST_DEAD && d * 2 >= link_h; /* it says "Let go to load again" */
    if (page.scale <= 100) d = tall_known(tall_ends(d));
    if (vid.w && !top && !film_stands()) { /* the finger has moved the page: its video box goes with it until the Mac says where it is now */
        int nx = vid.x + (page.scale > 100 ? a : 0), ny = vid.y + d;
        if (nx >= 0 && ny >= 0 && nx + vid.w <= link_w && ny + vid.h <= link_h) vid.x = nx, vid.y = ny;
    }
    if (carry * v > 0 && held < 300) v += carry; /* quick swipes one after the other go faster */
    carry = 0;
    drag.d = d, drag.a = a;
    double all = hypot(v, va);
    int went = !top && coast_start(&run.c, now_ms(), 0, all, A2_MS, link_h);
    snprintf(way.lift, sizeof way.lift, " (%.2f px/ms, %d places, held %d, %s)", v, ink_on ? ink_ways : 0, held, top ? "loads again" : went ? "glides" : "too slow");
    if (!went) { drag_lift(d, a); return; }
    run.d0 = d, run.a0 = a, run.ud = v / all, run.ua = va / all;
    run.c.T = COAST_PAGE, run.c.end = (run.c.v - run.c.slow) * COAST_PAGE, coast_limit(&run.c, run.c.t0, GLIDE_FAR * link_h);
    if (tall.paged && ah.ok && run.ud) { /* the page's top and end are known */
        double s = ((run.ud > 0 ? tall.off - ah.f : tall.off - (ah.l - link_h)) - d) / run.ud;
        if (s < COAST_STEP) { snprintf(way.lift + strlen(way.lift), sizeof way.lift - strlen(way.lift), " at the end %d of %d", tall.off, ah.l); drag_lift(d, a); return; }
        coast_limit(&run.c, now_ms(), s);
    }
    drag.glide = 1, way.up = now_ms();
}
/* The finger goes up or down: from now on the page goes along. */
static void drag_start(void) {
    moved_n++;
    film_cancel();
    if (!film_stands()) kept.w = 0;
    else if (playing()) kept = vid;
    busy_rest();
    rest.w = 0; /* what came to rest goes elsewhere: what A2 leaves there is finished without a flash */
    owed.r.w = 0; /* and all of it is drawn */
    int shown = drag.shown, by = drag.left ? shown - drag.base : 0, aside = drag.left ? drag.ashown - drag.abase : 0; /* the last swipe is not answered yet: go on from what the screen shows */
    memset(&drag, 0, sizeof drag), drag.on = drag.fresh = 1, drag.base = -by, drag.abase = -aside;
    if (by || aside) tall.off -= shown; /* the rows that stand there stay */
    else if (ah_keep()) tall.off = ah.p, tall.paged = 1, tall_put(); /* the rows of the page stay, also those that were sent for later */
    else tall_clear(), tall_put();
    land_vx = clamp(land_x, link_w), land_vy = clamp(land_y - VIEW_Y, link_h);
}
/* The first row on the way from d to `to` that the Mac has not sent yet, INT_MIN if all are here. */
static int tall_gap(int d, int to) {
    int end = view_end(), p = to <= d ? tall.off - d : tall.off - d + end - 1, q = to <= d ? tall.off - to + end - 1 : tall.off - to, by = to <= d ? 1 : -1;
    for (;; p += by) {
        if (tall.is[p & (TALL - 1)] != p) return p;
        if (p == q) return INT_MIN;
    }
}
/* How far the page can go from where it stands towards `to` without showing white. */
static int tall_till(int to) {
    int p = tall_gap(drag.shown, to), end = view_end();
    if (p == INT_MIN) return to;
    int d = to <= drag.shown ? tall.off - (p - 1) + end - 1 : tall.off - (p + 1);
    return to <= drag.shown ? (d > drag.shown ? drag.shown : d) : d < drag.shown ? drag.shown : d;
}
/* Which place the Mac is asked for while the page goes on by itself: the first rows that are missing on the way, and once all are here, the end. */
static void glide_ask(double now, int *d, int *a) {
    double end = run.c.end;
    *d = run_d(end), *a = run_a(end);
    if (run.ua) { /* to the side the Kindle keeps nothing: each step is the Mac's picture, made for the time when the screen is free */
        double t = now + 70, s = coast_at(&run.c, t > view_free() ? t : view_free());
        *d = run_d(s), *a = run_a(s);
        return;
    }
    int p = tall_gap(drag.shown, *d), down = *d <= drag.shown;
    if (p == INT_MIN) return;
    int to = down ? tall.off - p + (ah.ok ? ah.t : 0) : tall.off - p + link_h - 1 - (ah.ok ? ah.b : 0);
    if (down ? to > *d : to < *d) *d = down ? (to < drag.shown ? to : drag.shown) : to > drag.shown ? to : drag.shown;
}
/* When the next step may come: as soon as the panel is free; after a step that could not be made, when something came or soon again. */
static double glide_when(void) {
    double t = view_free() - DRAW_MS, e = run_end();
    if (e < t) t = e;
    return drag.late && t < drag.late ? drag.late : t;
}
static void glide_turn(double now) {
    if (now < glide_when()) return;
    double s = coast_at(&run.c, now);
    int d = run_d(s), a = run_a(s), patient = drag.waits && now < drag.asked + 500; /* better a moment later than white */
    drag.late = 0;
    int came = drag.told && (drag.base != drag.shown || drag.abase != drag.ashown);
    if (run.ua && (came || patient)) { /* the Mac's last picture is the step */
        if (!came) { drag.late = now + 15; return; }
        d = drag.base, a = drag.abase, s = hypot(d - run.d0, a - run.a0), coast_hold(&run.c, now, s);
    } else if (!run.ua && (patient || tall_gap(drag.shown, d) == INT_MIN)) {
        int can = tall_till(d);
        if (can != d) {
            coast_hold(&run.c, now, (can - run.d0) / run.ud);
            if (abs(can - drag.shown) < COAST_STEP) { drag.late = now + 15; return; }
            d = can;
        }
    } else if (!run.ua && (d = tall_known(d)) != run_d(s)) {
        if (now > drag.asked + GLIDE_WAITS) { coast_stop(&run.c), drag_lift(drag.shown, drag.ashown); return; }
        coast_hold(&run.c, now, (d - run.d0) / run.ud);
        if (abs(d - drag.shown) < COAST_STEP) { drag.late = now + 15; return; }
    }
    int last = abs(d - run_d(run.c.end)) < 2 && abs(a - run_a(run.c.end)) < 2;
    if (last && now < view_free() - DRAW_MS) drag.d = d, drag.a = a, way_step(0); /* the Mac's end picture comes now: no wait for the panel */
    else if (abs(d - drag.shown) >= (last ? 1 : 8) || abs(a - drag.ashown) >= 8) drag.d = d, drag.a = a, drag_draw();
    else if (!last) drag.late = now + 15;
    if (last) coast_stop(&run.c), drag_lift(d, a);
}
static void drag_turn(double now) {
    if (!drag.on) return;
    int to = drag.d + drag_ahead(now), aside = drag.a;
    if (drag.glide) glide_ask(now, &to, &aside);
    if (!drag.waits && (abs(to - drag.sent) >= 16 || abs(aside - drag.asent) >= 16)) {
        if (page.scale > 100) tell("drag %d %d %d %d\n", land_vx, land_vy, to, aside);
        else tell("drag %d %d %d\n", land_vx, land_vy, to);
        drag.sent = to, drag.asent = aside, drag.waits = 1, drag.asked = now;
    }
    if (drag.glide) { glide_turn(now); return; }
    if (now < view_free() - DRAW_MS) return;
    int finger = drag.d;
    drag.d = tall_known(tall_ends(finger));
    if (drag_moved()) drag_draw(); else if (drag.d != finger) drag.late = now + 15;
    drag.d = finger;
}

/* Two fingers: the picture that is here grows or shrinks around them at once, the Mac sends the sharp one when they lift. */
static int pinched; /* the screen shows such a picture: how far the fingers were apart when it was drawn */
static int pinch_by(void) { /* in thousandths, as far as the page goes: 100 to 500 % */
    double f = 1000 * ink_pinch.far / ink_pinch.far0, least = 1e5 / page.scale, most = 5e5 / page.scale;
    return (int)(f < least ? least : f > most ? most : f);
}
static void pinch_draw(void) {
    static int from[4096];
    int top = view_top(), end = view_end(), f = pinch_by(), was = -1, x0 = ink_pinch.x0, y0 = ink_app_y(ink_pinch.y0) - VIEW_Y, x1 = ink_pinch.x, y1 = ink_app_y(ink_pinch.y) - VIEW_Y, row = link_w / 8;
    ink_before_draw();
    for (int x = 0; x < W; x++) from[x] = (int)floor(x0 + (x - x1) * 1000.0 / f);
    for (int y = top; y < end; y++) {
        unsigned char *d = fb + (y + VIEW_Y) * PITCH;
        int sy = (int)floor(y0 + (y - y1) * 1000.0 / f);
        if (sy < 0 || sy >= link_h) memset(d, WHITE, W);
        else if (y > top && sy == was) memcpy(d, d - PITCH, W);
        else {
            const unsigned char *s = view + sy * row;
            for (int x = 0; x < W; x++) d[x] = (unsigned)from[x] < (unsigned)link_w && s[from[x] >> 3] & (0x80 >> (from[x] & 7)) ? BLACK : WHITE;
        }
        was = sy;
    }
    ink_put(0, top, W, end - top), view_wait();
    view_refresh(0, top, W, end - top, WF_A2, 0);
    pinched = (int)ink_pinch.far;
    if (++drag.steps % 3 == 0) wholes++;
}
static int pinch_moved(void) { return ink_pinch.on && !favs_on && abs((int)ink_pinch.far - pinched) >= 10; }
static void pinch_turn(double now) {
    if (!ink_pinch.on && !ink_pinch.ended) return;
    if (side || side_wait || keys || offline || !have || favs_on || link_st != LINK_ON) { ink_pinch.on = ink_pinch.two = ink_pinch.ended = pinched = 0; return; }
    busy_rest();
    if (ink_pinch.ended) {
        ink_pinch.ended = pinched = 0;
        memset(&drag, 0, sizeof drag), drag.left = 1; /* the screen stands between two pictures, as after a drag */
        tell("pinch %d %d %d %d %d\n", clamp(ink_pinch.x0, link_w), clamp(ink_app_y(ink_pinch.y0) - VIEW_Y, link_h), pinch_by(), ink_pinch.x - ink_pinch.x0, ink_pinch.y - ink_pinch.y0);
    } else if (now >= view_busy && !frame_waits && pinch_moved()) pinch_draw();
}
static int apart(void) { return drag.on || drag.left || pinched; } /* under his fingers and until the next picture, the screen stands elsewhere than `view` */
static void say_show(const char *s);
/* His sign for the page as on a computer (24 Dec 2026): a finger on one side and one on the side across, both still for three seconds, however he holds the Kindle.
 * The same again: back. A thumb is wide and rolls, and a palm can touch, too: other fingers do not matter while they lie near a side. */
enum { HOLD_MS = 3000, HOLD_STILL = 80, HOLD_EDGE = 150 };
static double hold_since; /* 0: they do not lie there */
static void hold_turn(double now) {
    int far = 0, at[4] = {0}, glass = ink_in_page ? ink_idle.w : W, wide = sh_side ? ink_real_h : glass, high = sh_side ? glass : ink_real_h;
    for (int i = 0; i < SH_SLOTS; i++) if (sh_fingers.f[i].down) {
        int x = sh_fingers.f[i].x, y = sh_fingers.f[i].y, still = abs(x - sh_fingers.f[i].x0) < HOLD_STILL && abs(y - sh_fingers.f[i].y0) < HOLD_STILL;
        int side_of[4] = {x < HOLD_EDGE, x >= wide - HOLD_EDGE, y < HOLD_EDGE, y >= high - HOLD_EDGE}, some = 0;
        for (int k = 0; k < 4; k++) if (still && side_of[k]) at[k]++, some = 1;
        far += !some;
    }
    if (far || !((at[0] && at[1]) || (at[2] && at[3])) || sh_fingers.done || side || keys || favs_on || sh_sheet_up()) { hold_since = 0; return; }
    if (!hold_since) hold_since = now;
    if (now < hold_since + HOLD_MS) return;
    hold_since = 0, sh_fingers.done = 1, ink_pinch.on = ink_pinch.two = 0; /* nothing else from these two until both have lifted */
    if (offline || !have || link_st != LINK_ON) { say_show("The computer view needs your computer"); return; }
    tell("wide %d\n", !page.wide);
    say_show(page.wide ? "Back to the usual view" : "Computer view: tap a part to make it larger");
}
static void say_draw(void) {
    char fit[200];
    if (!say[0]) return;
    fill(0, say_top(), W, SAY_H, BLACK);
    text_fit(&f_ui_bold, 30, say, W - 2 * MARGIN, fit, sizeof fit);
    ink_center(&f_ui_bold, 30, W / 2, say_top() + 10, fit, WHITE, 0);
}
static void say_show(const char *s) {
    int y = say_top(), vy = y - VIEW_Y + lift;
    if (vid.y + vid.h > vy) busy_rest();
    keep(say, sizeof say, s);
    say_until = now_ms() + (strcmp(s, "Copied") ? SAY_MS : 1500); /* his, 21 Dec 2026: 1 to 2 s */
    if (side_wait) return; /* not over the old picture: the next frame comes first */
    if (say[0]) say_draw();
    else if (drag.left) { drag_draw(), memset(&way, 0, sizeof way); return; } /* the screen stands between two pictures */
    else if (apart()) { tall.news = 1, pinched = 0; return; } /* the page is drawn under his fingers next, with these rows */
    else view_draw(0, vy, link_w, SAY_H);
    refresh(0, y, W, SAY_H, WF_A2, 0, 0);
}

/* ---- the bar at the top */

enum { T_BACK, T_FORWARD, T_ADDRESS, T_RELOAD, T_SAVE, T_ZOOM, T_CLEAN, T_SIDE, T_NEW, T_CHAT, T_CODE, T_MAC, T_ALL };
static const char *const tool_name[T_ALL] = {"Back", "Forward", "Address", "Reload", "Save", "Zoom", "Clean", "Sidebar", "New", "Chat", "Code", "To Mac"};
static const int tools_web[] = {T_BACK, T_FORWARD, T_ADDRESS, T_RELOAD, T_SAVE, T_ZOOM, T_MAC}, tools_claude[] = {T_BACK, T_SIDE, T_NEW, T_CHAT, T_CODE, T_CLEAN};
static int claude; /* `web @claude`: not a page but the Claude app's window on the Mac (companion/appwin.py) */
#define TOOLS (claude ? 6 : 7)
static int tool_id(int at) { return claude ? tools_claude[at] : tools_web[at]; } /* the at-th from the left */
/* The browser bar's edges: Back, Forward, Address, Reload, Save, Zoom (Aa), To Mac. The address takes what a wider page has more. */
#define WIDER (W - 1072)
static int tools_x(int i) { static const int x[] = {0, 120, 200, 676, 776, 862, 946, 1072}; return x[i] + (i > 2 ? WIDER : 0); }
static int tool_at(int x) {
    x = clamp(x, W);
    if (claude) return tool_id(x * TOOLS / W);
    for (int i = 0; i < TOOLS; i++) if (x >= tools_x(i) && x < tools_x(i + 1)) return tools_web[i];
    return T_BACK;
}
static int tools_y(void) { return STRIP; } /* under the rows that hide it */
static rect tool_rect(int id) {
    int i = 0;
    while (i < TOOLS - 1 && tool_id(i) != id) i++;
    if (claude) { int x = (i * W + TOOLS - 1) / TOOLS; return (rect){x, tools_y(), ((i + 1) * W + TOOLS - 1) / TOOLS - x, TOOL_H}; }
    return (rect){tools_x(i), tools_y(), tools_x(i + 1) - tools_x(i), TOOL_H};
}
static int tool_can(int i) {
    if (i == T_CLEAN || i == T_BACK) return 1; /* Back with nothing left to go back to leaves the app */
    if (link_st != LINK_ON || offline) return 0;
    if (i == T_FORWARD) return page.forward;
    if (i == T_SAVE) return page.canread || page.video; /* an article as a book, a lecture as its slides */
    return 1;
}
static int tool_on(int i) { return tool_can(i) && i == T_ZOOM && page.zoom25; }
static int tools_look(void) {
    int look = tool_can(T_ADDRESS) && page.loading;
    for (int i = 0; i < TOOLS; i++) look = look << 2 | tool_can(tool_id(i)) << 1 | tool_on(tool_id(i));
    return look;
}
static int tools_drawn, bar_dirty; /* bar_dirty: the site's name in the address box changed */
/* Every second dot left out: what cannot be used now. */
static void pale_rect(int x, int y, int w, int h) {
    if (x < 0) w += x, x = 0;
    if (y < 0) h += y, y = 0;
    if (x + w > W) w = W - x;
    if (y + h > H) h = H - y;
    for (int j = y; j < y + h; j++)
        for (int i = x; i < x + w; i++)
            if (((i + j) & 1) && fb[(size_t)j * PITCH + i] == BLACK) fb[(size_t)j * PITCH + i] = WHITE;
}
/* A line by hand at the bottom of the bar, clipped to it so that it never lies over the page. */
static void bar_rule(int x0, int x1, float w) {
    hand_on();
    pen_on(fb, PITCH, W, BAR_H);
    pen_seed(31);
    float m = (x0 + x1) / 2.f;
    pen_line(PEN_P({(float)x0, (float)(BAR_H - 3)}, {m, (float)(BAR_H - 1)}, {(float)x1, (float)(BAR_H - 4)}), w, 1.3f, 1);
    hand_on();
}
/* The site's name for the address box: the host of the address, without "www."; else the title. */
static void site_name(char *out, int cap) {
    const char *s = url, *p = strstr(url, "://");
    if (p) s = p + 3;
    else if (!strncmp(s, "//", 2)) s += 2;
    if (!strncmp(s, "www.", 4)) s += 4;
    int n = 0;
    while (*s && *s != '/' && *s != '?' && *s != '#' && n < cap - 1) out[n++] = *s++;
    out[n] = 0;
    if (!n) keep(out, cap, title);
}
static void reload_icon(int cx, int cy) {
    pen_pt p[9];
    for (int i = 0; i < 9; i++) { float a = -0.6f + i * 4.8f / 8; p[i] = (pen_pt){cx + 13.f * cosf(a), cy + 13.f * sinf(a)}; }
    hand_on(), pen_seed(77);
    pen_line(p, 9, 4.2f, 1.0f, 1);
    float a = -0.6f + 4.8f, ex = cx + 13.f * cosf(a), ey = cy + 13.f * sinf(a);
    pen_line(PEN_P({ex - 9.f, ey - 5.f}, {ex, ey}, {ex + 8.f, ey + 7.f}), 4.2f, 1.0f, 1);
}
/* The big one: a round line, clockwise, with a full head at its end. */
static void reload_big(float c, float r, float w) {
    pen_pt p[11];
    const float from = .15f, to = 5.05f; /* radians; 0 is to the right, and it goes down first */
    for (int i = 0; i < 11; i++) { float a = from + i * (to - from) / 10; p[i] = (pen_pt){c + r * cosf(a), c + r * sinf(a)}; }
    pen_seed(77), pen_line(p, 11, w, 1.0f, 1);
    float tx = -sinf(to), ty = cosf(to), x = c + r * cosf(to), y = c + r * sinf(to); /* the way it goes there */
    pen_shape(PEN_P({x + 19 * tx, y + 19 * ty}, {x - 15 * ty, y + 15 * tx}, {x + 15 * ty, y - 15 * tx}), 3, 1);
}
/* The sign: the arrow in grey on a white disc. The pen knows only black, so it draws beside the screen. */
static rect sign_box(void) { return (rect){(W / 2 - SIGN / 2) & ~7, view_top() + SIGN_GAP, SIGN, SIGN}; }
static void sign_draw(void) {
    static unsigned char pic[SIGN * SIGN];
    rect b = sign_box();
    if (!pic[0]) memset(pic, WHITE, sizeof pic), pen_on(pic, SIGN, SIGN, SIGN), reload_big(SIGN / 2, 28, 7.5f), hand_on();
    for (int y = 0; y < SIGN; y++)
        for (int x = 0; x < SIGN; x++) {
            int dx = 2 * x - SIGN + 1, dy = 2 * y - SIGN + 1;
            if (dx * dx + dy * dy <= SIGN * SIGN) fb[(size_t)(b.y + y) * PITCH + b.x + x] = pic[y * SIGN + x] == BLACK ? SIGN_GREY : WHITE;
        }
}
static void sign_on(void) { if (link_st == LINK_ON && !offline) again.on = again.due = 1, again.v = ah.v, again.loads = page.loading, again.ended = 0, again.since = now_ms(); }
/* Takes it off the screen, when no picture does that. */
static void sign_off(void) {
    rect b = sign_box();
    if (!again.on) return;
    again.on = again.due = 0;
    if (offline || drag.on || drag.left || side_wait) return; /* another picture comes anyway, or the next frame does */
    ink_before_draw(), view_draw(b.x, b.y - VIEW_Y + lift, b.w, b.h), view_refresh(b.x, b.y, b.w, b.h, WF_GC16, 0);
}
/* A picture is in `view`, or a place alone has come: is it the new page's? */
static int sign_over(void) { return again.on && (ah.v != again.v || again.ended); }
/* Its grey needs GC16: only its own box, without a flash, and never into a refresh of the page that still runs. */
static void sign_turn(double now) {
    if (!again.on || side_wait) return;
    if (page.loading) again.loads = 1, again.ended = 0;
    else if (again.loads && !again.ended) again.ended = 1, again.end = now;
    if (link_st != LINK_ON || now >= again.since + SIGN_MS || (again.ended && now >= again.end + SIGN_LATE)) { sign_off(); return; }
    if (!again.due || drag.on || ink_pinch.on || offline || keys == KEYS_ADDRESS || now < view_free()) return;
    rect b = sign_box();
    again.due = 0;
    ink_before_draw(), sign_draw(), view_refresh(b.x, b.y, b.w, b.h, WF_GC16, 0);
}
static void tools_draw(void) {
    int loading = tool_can(T_ADDRESS) && page.loading, top = tools_y(), cy = top + 28; /* the first begins 56 from the left edge, the last ends 56 from the right one, and 32 lie between any two */
    tools_drawn = tools_look();
    hand_quiet++;
    fill(0, 0, W, BAR_H, WHITE);
    hand_quiet--;
    hand_on(), pen_seed(20);
    pen_line(PEN_P({W / 2 - 28.f, 22}, {W / 2.f, 8}, {W / 2.f, 8}, {W / 2 + 28.f, 21}), 4, 1.0f, 1); /* a tap up here folds it away */
    if (claude) {
        for (int at = 0; at < TOOLS; at++) {
            int i = tool_id(at);
            rect r = tool_rect(i);
            char fit[96];
            hand_fit(tool_name[i], 2.0f, r.w - 24, fit, sizeof fit);
            hand_on(), pen_seed(40 + at * 3);
            hand_write(fit, r.x + r.w / 2, top + 45, 2.0f, 1, 1);
            if (!tool_can(i)) pale_rect(r.x, top, r.w, TOOL_H);
        }
    } else {
        hand_on(), pen_seed(21);
        hand_put(&icon_Back, 80, cy);
        if (!tool_can(T_BACK)) pale_rect(0, top, 120, TOOL_H);
        hand_on(), pen_seed(22);
        hand_put(&icon_Forward, 160, cy);
        if (!tool_can(T_FORWARD)) pale_rect(120, top, 80, TOOL_H);
        hand_on(), pen_seed(62);
        hand_box(216, top + 4, 544 + WIDER, 48, 3, 0);
        char host[128], fit[128];
        site_name(host, sizeof host);
        text_fit(&f_ui, 28, host, 400 + WIDER, fit, sizeof fit);
        if (link_st == LINK_ON) hand_on(), pen_seed(52), way_sign(234, top + 15);
        kbd_ink(&f_ui, 28, 294, top + 12, fit, BLACK, !tool_can(T_ADDRESS));
        hand_on(), pen_seed(63);
        reload_icon(722 + WIDER, cy);
        if (!tool_can(T_ADDRESS)) pale_rect(216, top, 544 + WIDER, 56);
        hand_on(), pen_seed(23);
        hand_put(&icon_Save, 819 + WIDER, cy);
        if (!tool_can(T_SAVE)) pale_rect(776 + WIDER, top, 86, TOOL_H);
        rect zr = tool_rect(T_ZOOM);
        if (tool_on(T_ZOOM)) {
            hand_quiet++, fill(zr.x, zr.y, zr.w, 56, BLACK), hand_quiet--;
            hand_on(), pen_seed(24);
            hand_write("Aa", zr.x + zr.w / 2, top + 45, 2.3f, 1, 0);
        } else {
            hand_on(), pen_seed(24);
            hand_write("Aa", zr.x + zr.w / 2, top + 45, 2.3f, 1, 1);
            if (!tool_can(T_ZOOM)) pale_rect(zr.x, zr.y, zr.w, zr.h);
        }
        hand_on(), pen_seed(25);
        hand_put(&icon_ToMac, 989 + WIDER, cy);
        if (!tool_can(T_MAC)) pale_rect(946 + WIDER, top, 126, TOOL_H);
    }
    bar_rule(0, W, 3.6f); /* the line under the buttons */
    if (loading) bar_rule(0, W / 3, 9.0f); /* while the page loads, a thick part grows from the left */
}
static void tools_show(void) {
    if (zone == Z_TOOLS) press_forget();
    tools_draw();
    refresh(0, 0, W, BAR_H, WF_A2, 0, 0);
}

/* ---- the line over the keys, and the whole screen */

static void line_draw(void) { kbd_line((rect){22, line_y(), W - 44, LINE_H - 26}, typed, cur, secret, clear_at); }
/* Rows y .. y+h-1 of the view, as far as the screen shows them: where they are on it. 0: nowhere. */
static int lifted(int *y, int *h) {
    int a = *y - lift + VIEW_Y, b = a + *h;
    if (a < view_top()) a = view_top();
    if (b > VIEW_Y + view_end()) b = VIEW_Y + view_end();
    *y = a, *h = b - a;
    return b > a;
}
/* The letters that the picture does not have yet. */
static int echo_text(char *s, int size) {
    int n = 0;
    for (int i = 0; i < ndue; i++) {
        if (due[i].n <= spot.n) continue;
        if (due[i].code == K_BACK && n) n = utf8_prev(s, n);
        else if (due[i].code <= 0 || n + 1 >= size) break; /* from here on only the Mac knows */
        else s[n++] = (char)due[i].code;
    }
    s[n] = 0;
    return n;
}
/* Takes our old letters off and writes the new ones. The box (the view's, in whole bytes) grows around what has changed. */
static void echo_draw(int *x, int *y, int *w, int *h) {
    char s[sizeof due / sizeof *due + 1], *t = s;
    rect was = echo, r = {0};
    if (was.w) view_draw(was.x, was.y, was.w, was.h);
    echo = r;
    if (keys == KEYS_FIELD && !boxed && spot.ok && echo_text(s, sizeof s) && spot.y - lift >= view_top() && spot.y + spot.h - lift <= view_end()) {
        int px = (int)lround(spot.px * stbtt_ScaleForMappingEmToPixels(&f_ui.info, 1) / stbtt_ScaleForPixelHeight(&f_ui.info, 1)), at = spot.x, row = link_w / 8, dark = 0, n = 0;
        while (*t && text_width(&f_ui, px, t) > spot.r - spot.l - 4) t += utf8_fwd(t, (int)strlen(t), 0); /* longer than the field: its end */
        int wide = text_width(&f_ui, px, t), high = spot.h > px ? spot.h : px, top = spot.y + (spot.h - high) / 2;
        if (at + wide + 4 > spot.r) at = spot.r - wide - 4;
        if (at < 0) at = 0;
        for (int j = spot.y; j < spot.y + spot.h && j < link_h; j++) /* white letters on a dark page */
            for (int i = spot.x / 8; i < spot.x / 8 + 6 && i < row; i++) if (j >= 0) dark += __builtin_popcount(view[j * row + i]), n += 8;
        dark = dark * 2 > n;
        int from = at - 1 < 0 ? 0 : at - 1, to = at + wide + 5 > W ? W : at + wide + 5;
        fill(from, top - lift + VIEW_Y < VIEW_Y ? VIEW_Y : top - lift + VIEW_Y, to - from, high, dark ? BLACK : WHITE);
        kbd_ink(&f_ui, px, at, top - lift + VIEW_Y + (high - px) / 2, t, dark ? WHITE : BLACK, 0);
        fill(at + wide + 1, spot.y - lift + VIEW_Y, 3, spot.h, dark ? WHITE : BLACK); /* his cursor */
        r.x = from & ~7, r.y = top < lift ? lift : top, r.w = ((to + 7) & ~7) - r.x, r.h = high;
        if (r.x + r.w > link_w) r.w = link_w - r.x;
        echo = r;
    }
    for (int i = 0; i < 2; i++) {
        rect b = i ? echo : was;
        if (!b.w) continue;
        if (!*w) { *x = b.x, *y = b.y, *w = b.w, *h = b.h; continue; }
        int right = *x + *w > b.x + b.w ? *x + *w : b.x + b.w, low = *y + *h > b.y + b.h ? *y + *h : b.y + b.h;
        if (b.x < *x) *x = b.x;
        if (b.y < *y) *y = b.y;
        *w = right - *x, *h = low - *y;
    }
}
/* How high the view has to stand, so that he sees where he types. It stays where it is while that is right. */
static int lift_for(void) {
    int end = keys_top() - VIEW_Y;
    if (keys != KEYS_FIELD || boxed || !spot.ok || spot.y < 0 || spot.y >= link_h) return 0;
    if (spot.y - lift < view_top()) bar_on = 0; /* he types under the bar: it goes, whoever asks draws the view */
    if (spot.y - 16 >= lift && spot.y + spot.h + 24 <= lift + end) return lift;
    int up = spot.y + spot.h + 48 - end;
    return up < 0 ? 0 : up > link_h - end ? link_h - end : up;
}
/* A key has gone to the field. code 0: what it does to the line only the Mac can show. */
static void key_sent(int code, int n) {
    if (ndue == sizeof due / sizeof *due) memmove(due, due + 1, --ndue * sizeof *due);
    keys_sent += n, due[ndue].n = keys_sent, due[ndue++].code = code;
}
static void line_show(void) {
    ink_before_draw();
    if (!boxed) {
        int x = 0, y = 0, w = 0, h = 0;
        echo_draw(&x, &y, &w, &h), line_dirty = 0;
        if (w && lifted(&y, &h)) refresh(x, y, w, h, WF_A2, 0, 0), line_busy = now_ms() + A2_MS;
        return;
    }
    line_draw();
    refresh(0, line_y(), W, LINE_H - 26, WF_A2, 0, 0);
    line_dirty = 0, line_busy = now_ms() + A2_MS;
}
/* Brings the picture of the keyboard up to date and copies what changed, or all of it, to the screen. board_new: what the display has not been sent yet. */
static rect board_new;
static void board_draw(int all) {
    int b[4], whole[4] = {0, inkkeys_top(), W, H + ink_off - inkkeys_top()}, changed = inkkeys_draw(b);
    if (changed && board_new.w) { /* one box around both */
        int right = max(board_new.x + board_new.w, b[0] + b[2]), low = max(board_new.y + board_new.h, b[1] + b[3]);
        b[0] = min(b[0], board_new.x), b[1] = min(b[1], board_new.y), b[2] = right - b[0], b[3] = low - b[1];
    }
    if (changed) board_new = (rect){b[0], b[1], b[2], b[3]};
    if (!changed && !all) return;
    const int *c = all ? whole : b;
    inkkeys_copy(fb + (size_t)(c[1] - ink_off) * PITCH + c[0], PITCH, c);
}
static void keys_draw(void) {
    int top = keys_top();
    char fit[200], part[200];
    fill(0, top, W, board_top() - top, WHITE);
    fill(0, top, W, 3, BLACK);
    if (keys == KEYS_ADDRESS) { /* where he is now */
        keep(part, sizeof part, title), text_fit(&f_ui_bold, 30, part, W - 44, fit, sizeof fit), kbd_ink(&f_ui_bold, 30, 22, top + 14, fit, BLACK, 0);
        keep(part, sizeof part, url), text_fit(&f_ui, 28, part, W - 44, fit, sizeof fit), kbd_ink(&f_ui, 28, 22, top + 54, fit, BLACK, 0);
    }
    if (boxed) line_draw();
    board_draw(1);
}
static void page_draw(void) {
    view_draw(0, 0, link_w, link_h);
    if (keys) keys_draw();
    if (bar_on) tools_draw();
    say_draw();
}
/* From the offline page (or at the start): GC16, which leaves nothing of its greys, but no flash. */
static void page_show(int flash) {
    if (ink_on) ink_bar_hide();
    screen_new();
    offline = 0;
    fill(0, 0, W, H, WHITE);
    page_draw();
    view_refresh(0, 0, W, H, WF_GC16, flash);
}

/* ---- talking to the Mac ------------------------------------------------------------------------------------------ */

/* Something he did. The Mac may have nothing to say to it, but after a while it is asked if it is still there. */
__attribute__((format(printf, 1, 2))) static void tell(const char *fmt, ...) {
    char s[LINK_LINE + 16]; /* the longest is `go` with the page's own address (Reload): cut off, it would run into the next line */
    va_list ap;
    if (link_st != LINK_ON) return;
    va_start(ap, fmt);
    vsnprintf(s, sizeof s, fmt, ap);
    va_end(ap);
    link_send("%s", s), swiped = !strncmp(s, "drag", 4) || !strncmp(s, "swipe", 5);
    if (!asked) asked = now_ms();
}
static void look(void) { link_send("look\n"), looked = now_ms(); }

static void film_speed(int rate, double now) {
    tell("film speed %d\n", rate), rate_due = now + 150, rate_pending = 0;
}
static void film_act(fh_act a, double now) {
    switch (a.what) {
    case FH_PRESS: tell("film toggle\n"); break;
    case FH_CONTROLS: tell("film controls\n"); break;
    case FH_JUMP: tell("film jump %d\n", a.value), film_show(0, a.value, now); break;
    case FH_RATE:
        film_show(a.value, 0, now);
        if (now < rate_due) rate_pending = 1;
        else film_speed(a.value, now);
        break;
    case FH_RATE_END:
        film_speed(a.value, now), film_until = now + 1000;
        break;
    default: break;
    }
}
/* Only the Mac knows if there is a page to go back to. Without it there is none. */
static void go_back(void) { if (link_st != LINK_ON || offline) exit(0); tell("back\n"); }
static int view_turns(void) { return !side && ink_turned() != laid; } /* he has turned Rotate, and the page has not followed yet */
static void view_turn(void);
/* Where Rotate and dark mode stand, once after the Mac's ok and at each change, not while a sheet is up. */
static void turn_tell(void) {
    if (sh_sheet_up()) return;
    if (view_turns()) view_turn();
    if (link_st != LINK_ON) return;
    int t = ink_turned() ? 1 : 0;
    if (t != turn_told) tell("turn %d\n", t), turn_told = t;
    if (sh_dark != dark_told) tell("dark %d\n", sh_dark), dark_told = sh_dark;
}

/* One page on in the history: the swipe to the left, the Forward button, Cmd Right, and EV_NEXT. */
static void web_forward(void) { if (!offline) tell("forward\n"); }
/* The Mac keeps the page and what he sees in ~/Kindle/From the Kindle (companion/share.py), and says "On the Mac": the To Mac button, and EV_SEND. */
static void web_send_to_mac(void) { if (!offline) tell("share\n"); }
/* The page once more, as the pull from its top. */
static void load_again(void) { if (url[0] && link_st == LINK_ON && !offline) tell("go %s\n", url), sign_on(); }

static undo_hist line_undo; /* Cmd+Z in the address line. A page's field has Chrome's own */
static void line_seen(void) { if (keys == KEYS_ADDRESS) undo_see(&line_undo, typed, (int)strlen(typed), cur, (long long)now_ms()); }
static void line_clear(void) { memset(typed, 0, sizeof typed), cur = 0, clear_at = -1, line_dirty = 1; }
static void letter_hide(void) { if (clear_at >= 0) typed[clear_at] = '*', clear_at = -1, line_dirty = 1; }

/* The keyboard is told what stands around the cursor, as far as we know it. Of a password it is told nothing. */
static void board_text(void) {
    char before[sizeof typed];
    memcpy(before, typed, cur), before[cur] = 0;
    inkkeys_show(keys == KEYS_ADDRESS ? INKKEYS_ADDRESS : focus_kind, secret ? "" : before, secret ? "" : typed + cur);
}
static void keys_open(int which) {
    if (side) return;
    film_cancel(), sel_off();
    int bar = bar_on, whole = apart();
    busy_rest(), screen_new(), pinched = 0;
    keys = which, secret = which == KEYS_FIELD && focus_secret, area = which == KEYS_FIELD && focus_area;
    line_clear();
    if (which == KEYS_ADDRESS) undo_reset(&line_undo, typed, 0, 0);
    board_text(), ink_keyboard(1, board_top());
    boxed = which == KEYS_ADDRESS || secret || !spot.ok, lift = 0, lift = lift_for(), ndue = echo.w = 0;
    whole |= lift || bar != bar_on;
    if (whole) view_draw(0, 0, link_w, link_h);
    say_draw(), keys_draw();
    /* Two refreshes, so that the line shows what he types while the keys still come up. */
    int top = whole ? VIEW_Y : say[0] ? say_top() : keys_top();
    if (top < board_top()) refresh(0, top, W, board_top() - top, WF_A2, 0, 0);
    refresh(0, board_top(), W, H - board_top(), WF_DU4, 0, 0), board_new.w = 0;
    line_dirty = 0, line_busy = now_ms() + A2_MS;
}
static void keys_gone(void) { keys = KEYS_OFF, lift = ndue = echo.w = 0, boxed = 1, line_clear(), line_dirty = 0, board_new.w = 0, inkkeys_hide(), ink_keyboard(0, 0); }
static void keys_close(void) {
    sel_off(), busy_rest(), screen_new();
    keys_gone();
    page_draw();
    view_refresh(0, 0, W, H, WF_GC16, 1); /* a full flash: the keys' greys would stay behind A2 pictures */
    wholes = 0;
}
/* He closed them: the page's field loses the focus. */
static void keys_leave(void) {
    if (focus) tell("blur\n"), focus = 0;
    keys_close();
}

static void go(void) {
    char *s = typed, *end = s + strlen(s);
    while (*s == ' ') s++;
    while (end > s && end[-1] == ' ') *--end = 0;
    if (focus) tell("blur\n"), focus = 0;
    if (*s) tell("go %s\n", s);
    keys_close();
}
/* Takes n letters away before the cursor and puts text in. In a field of the page it goes out at once, and the line keeps what he types, for his eyes only.
 * One `type` or `key` line counts as 1 in the Mac's `caret N` (companion/service.py): all letters of a text share that one count. */
static void line_put(int n, const char *text) {
    letter_hide();
    line_dirty = 1;
    if (keys == KEYS_FIELD) {
        for (int i = 0; i < n; i++) tell("key delete\n"), key_sent(K_BACK, 1); /* also at the line's start: the field may hold more than he typed now */
        if (*text) tell("type %s\n", text);
        for (int i = 0; text[i]; i++) key_sent((unsigned char)text[i], i == 0);
        if (strlen(typed) + strlen(text) + 1 > sizeof typed) line_clear(); /* only the line starts afresh */
    }
    while (n-- > 0) kbd_del(typed, &cur);
    for (; *text; text++) if (kbd_put(typed, sizeof typed, &cur, *text) && secret) letter_hide(), clear_at = cur - 1, clear_until = now_ms() + CLEAR_MS;
}
static void line_enter(void) {
    if (keys == KEYS_ADDRESS) { go(); return; }
    letter_hide();
    tell("key enter\n"), key_sent(0, 1);
    line_clear(); /* a new line, or the page has taken it */
}
/* ---- Copy and Paste (his, 25 Dec 2026) ------------------------------------------------------------------------------
 * He holds a word, slides on, and lets go: beside the words a row of tools opens. Where one can write, and in our own line over the keys, it has Paste. The computer
 * knows the words (`mark`, companion/SPEC.md section 2); nothing is marked in the page itself. The clipboard is InkOS's, the same in every app, and what he copies goes to the computer's, too. */
enum { SEL_OFF, SEL_HOLDS, SEL_ASKS, SEL_ROW };  /* his finger lies there; it has lifted, and the words are on their way; the row is open */
enum { SEL_MS = 450, SEL_LATE = 3000, SEL_ROOM = 80000 }; /* ms: as long as in all of InkOS; ms; bytes */
enum { DO_COPY, DO_COPY_ALL, DO_COPY_LINK, DO_PASTE };
static double sel_when(void) { /* when the finger that is down will have lain still long enough */
    const int line = zone == Z_KEYS && boxed && land_y >= board_top() - LINE_H && land_y < board_top();
    const int page_ = zone == Z_VIEW && keys != KEYS_ADDRESS && have && !favs_on && !on_controls && !stopped && !drag.on && !drag.left && !pinched;
    int fingers = 0;
    for (int i = 0; i < SH_SLOTS; i++) fingers += !!sh_fingers.f[i].down;
    if (!t_down || sel.is || land_moved || fingers > 1 || !(line || page_) || side || side_wait || offline || link_st != LINK_ON || sh_sheet_up() || ink_pinch.on || ink_pinch.two || !ink_on) return 1e18;
    return land_since + SEL_MS;
}
static void sel_drop(void) { free(sel.words), memset(&sel, 0, sizeof sel); if (zone == Z_WORDS || zone == Z_ROW) zone = Z_NONE; }
static rect sel_all(const rect *b, int n) {
    rect r = {0};
    for (int i = 0; i < n; i++) {
        if (!r.w) { r = b[i]; continue; }
        const int right = max(r.x + r.w, b[i].x + b[i].w), low = max(r.y + r.h, b[i].y + b[i].h);
        r.x = min(r.x, b[i].x), r.y = min(r.y, b[i].y), r.w = right - r.x, r.h = low - r.y;
    }
    return r;
}
static void sel_paint(rect r, int wf) { /* of the view */
    const int x = r.x & ~7;
    int y = r.y, h = r.h, w = min((r.x + r.w + 7) & ~7, link_w) - x;
    if (!r.w || w <= 0 || offline || !have || side_wait || apart()) return;
    ink_before_draw(), view_draw(x, y, w, h);
    if (lifted(&y, &h)) view_refresh(x, y, w, h, wf, 0);
}
static void sel_off(void) {
    const rect b = sel_all(sel.box, sel.n), row = {sel.row.x, sel.row.y - VIEW_Y + lift, sel.row.w, sel.row.h};
    const int was = sel.is, line = sel.line;
    if (!was) return;
    press_forget(), sel_drop();
    if (!line) tell("mark off\n");
    sel_paint(b, WF_A2), sel_paint(row, WF_DU);
}
static void sel_new(const rect *b, int n) { /* these are marked now: only what is another than before is drawn */
    rect was[SEL_BOXES], other = {0};
    const int had = sel.n;
    memcpy(was, sel.box, sizeof was), memcpy(sel.box, b, n * sizeof *b), sel.n = n;
    for (int i = 0; i < max(had, n); i++) {
        if (i < had && i < n && !memcmp(&was[i], &b[i], sizeof *b)) continue;
        rect two[3] = {other}; int k = !!other.w;
        if (i < had) two[k++] = was[i];
        if (i < n) two[k++] = b[i];
        other = sel_all(two, k);
    }
    sel_paint(other, WF_A2), sel.free = now_ms() + A2_MS;
}
static void sel_begin(double now) {
    const int line = zone == Z_KEYS;
    mark_off(1), press_off();
    sel_drop(), sel.is = SEL_HOLDS, sel.lift = lift, sel.bar = bar_on, sel.keys = keys, sel.since = now;
    sel.x = clamp(land_x, link_w), sel.y = clamp(land_y + lift - VIEW_Y, link_h);
    if (line) { sel.line = 1, inkkeys_drop(), zone = Z_NONE, sel_row(); return; }
    zone = Z_WORDS, sel.due = 1, tell("mark %d %d\n", sel.x, sel.y);
}
static void sel_to(int x, int y) {
    x = clamp(x, link_w), y = clamp(y + lift - VIEW_Y, link_h);
    if (abs(x - sel.x) + abs(y - sel.y) >= 6) sel.x = x, sel.y = y, sel.goes = 1;
}
static void sel_goes(void) { if (sel.goes && !sel.due && sel.n) sel.goes = 0, sel.due = 1, tell("mark to %d %d\n", sel.x, sel.y); }
/* 0: nothing lies there that can be copied or written into: a long tap is a tap. */
static int sel_lift(void) {
    if (!sel.due && !sel.n && !sel.wants && !sel.write && !sel.link[0]) { sel_off(); return 0; }
    if (sel.goes && !(sel.write && !sel.n)) tell("mark to %d %d\n", sel.x, sel.y); /* where he is in the end; what it says to `mark text` comes after all of that */
    sel.goes = 0, sel.is = SEL_ASKS, sel.since = now_ms(), sel.len = 0, tell("mark text\n");
    return 1;
}
/* What the computer says to it. */
static void sel_marked(const char *t) {
    rect b[SEL_BOXES];
    int n = 0, used;
    if (sel.is != SEL_HOLDS && sel.is != SEL_ASKS) return;
    sel.due = 0;
    if (!strcmp(t, "same")) { if (!sel.link[0] || sel.n || sel.wants) return; b[n++] = sel.link_box; } /* a link without words: a picture */
    else for (rect r; n < SEL_BOXES && sscanf(t, "%d %d %d %d%n", &r.x, &r.y, &r.w, &r.h, &used) == 4; t += used)
        if (r.x >= 0 && r.y >= 0 && r.w > 0 && r.h > 0 && r.x <= link_w - r.w && r.y <= link_h - r.h) b[n++] = r;
    memcpy(sel.want, b, sizeof *b * n), sel.wants = n, sel.news = 1;
}
static void sel_write(const char *t) { rect r; int full; if (sel.is == SEL_HOLDS && sscanf(t, "%d %d %d %d %d", &r.x, &r.y, &r.w, &r.h, &full) == 5) sel.write = 1, sel.full = full, sel.field = r; }
static void sel_link(const char *t) {
    rect r; int used;
    if (sel.is == SEL_OFF || sel.is == SEL_ROW || sscanf(t, "%d %d %d %d %n", &r.x, &r.y, &r.w, &r.h, &used) != 4) return;
    keep(sel.link, sizeof sel.link, t + used), sel.link_box = r;
    r.x = clamp(r.x, link_w), r.y = clamp(r.y, link_h), r.w = min(r.w, link_w - r.x), r.h = min(r.h, link_h - r.y), sel.link_box = r;
    sel.due = 1, tell("mark to %d %d\n", sel.x, sel.y); /* and which word of it */
}
static void sel_quote(const char *t) {
    if (sel.is != SEL_ASKS) return;
    if (!strcmp(t, "end")) { sel_row(); return; }
    if (strncmp(t, "words ", 6)) return;
    if (!sel.words && !(sel.words = malloc(SEL_ROOM))) return;
    for (t += 6; *t && sel.len < SEL_ROOM - 1; t++) sel.words[sel.len++] = *t != '\\' ? *t : *++t == 'n' ? '\n' : *t ? *t : *--t;
    sel.words[sel.len] = 0;
}
/* The row of tools beside it. */
static void sel_row(void) {
    static const char *const name[] = {[DO_COPY] = "Copy", [DO_COPY_ALL] = "Copy all", [DO_COPY_LINK] = "Copy link", [DO_PASTE] = "Paste"};
    const char *tool[INKWORDS_TOOLS];
    const int top = view_top(), low = view_end() + VIEW_Y, need = 180;
    int n = 0, all[4];
    if (sel.news) sel.news = 0, sel_new(sel.want, sel.wants);
    if (sel.line ? typed[0] && !secret : sel.len > 0) sel.doing[n++] = sel.line || (sel.write && !sel.n) ? DO_COPY_ALL : DO_COPY;
    if (sel.link[0]) sel.doing[n++] = DO_COPY_LINK;
    if (sel.line || sel.write) { char *there = inkwords_read(0); if (there) free(there), sel.doing[n++] = DO_PASTE; }
    if (!n) { sel_off(); return; }
    for (int i = 0; i < n; i++) tool[i] = name[sel.doing[i]];
    rect t = sel_all(sel.box, sel.n), last = sel.n ? sel.box[sel.n - 1] : t;
    t.y += VIEW_Y - lift, last.y += VIEW_Y - lift;
    if (t.y < top) t.h -= top - t.y, t.y = top;
    if (t.y + t.h > low) t.h = low - t.y;
    int where = 0;
    if (sel.line) t = (rect){sel.x - 2, low, 4, 60}, where = sel.x;
    else if (!sel.n || t.h <= 0) t = (rect){sel.x - 2, sel.y + VIEW_Y - lift - 30, 4, 60}, where = sel.x;
    else if (t.y - top < need && t.y + t.h + need > low) t = last; /* no room beside all of it: beside its last line */
    inkwords_row(W, low, top, (int[4]){t.x, t.y, t.w, t.h}, where, tool, n, all);
    const int x = all[0] & ~7;
    sel.row = (rect){x, all[1], min((all[0] + all[2] + 7) & ~7, W) - x, all[3]}, sel.is = SEL_ROW;
    if (vid.w) busy_rest();
    sel_paint((rect){sel.row.x, sel.row.y - VIEW_Y + lift, sel.row.w, sel.row.h}, WF_DU4);
}
/* Words of any length to the computer: in pieces, as fast as the line takes them, and then what shall happen with them. */
static struct { char *text; int at; const char *end; } pour;
static void pour_on(void) {
    while (pour.text && link_st == LINK_ON && link_out_n < 8000) {
        char s[2100];
        int k = 0;
        const char *t = pour.text + pour.at;
        if (!*t) { const char *end = pour.end; free(pour.text), memset(&pour, 0, sizeof pour), tell("%s\n", end); return; }
        while (*t && k < 2000) {
            const unsigned char c = (unsigned char)*t++;
            if (c == '\\' || c == '\n' || c == '\t') s[k++] = '\\', s[k++] = c == '\n' ? 'n' : c == '\t' ? 't' : '\\';
            else if (c >= 32 && c != 127) s[k++] = (char)c;
            if (k >= 1990 && ((unsigned char)*t & 0xC0) != 0x80) break; /* never inside a letter */
        }
        s[k] = 0, pour.at = (int)(t - pour.text);
        if (k) tell("paste add %s\n", s);
    }
    if (pour.text && link_st != LINK_ON) free(pour.text), memset(&pour, 0, sizeof pour);
}
static void pour_out(const char *text, const char *end) { free(pour.text), pour.text = strdup(text), pour.at = 0, pour.end = end, pour_on(); }
static void sel_paste(void) {
    const int line = sel.line, x = sel.x, y = sel.y, there = keys == KEYS_FIELD && spot.ok && spot.x >= sel.field.x - 8 && spot.x <= sel.field.x + sel.field.w + 8 && spot.y + spot.h > sel.field.y && spot.y < sel.field.y + sel.field.h;
    char *text = inkwords_read(line && keys == KEYS_ADDRESS);
    sel_off();
    if (!text) return;
    if (line && keys == KEYS_ADDRESS) { line_put(0, text), free(text); return; }
    if (!line && !there) tell("tap %d %d\n", x, y); /* the field gets the cursor first */
    if (keys == KEYS_FIELD) { /* the keyboard hears what stands before the cursor now */
        const int n = (int)strlen(text);
        int from = n > 200 ? n - 200 : 0;
        while (from < n && ((unsigned char)text[from] & 0xC0) == 0x80) from++;
        if (line || there) for (line_clear(); from < n; from++) if ((unsigned char)text[from] >= 32) kbd_put(typed, sizeof typed, &cur, secret ? '*' : text[from]);
        key_sent(0, 1);
    } else keys_sent++;
    pour_out(text, "paste end"), free(text);
}
static void sel_act(int what) {
    if (what == DO_PASTE) { sel_paste(); return; }
    const char *text = what == DO_COPY_LINK ? sel.link : sel.line ? typed : sel.words;
    if (text && *text) inkwords_keep(title, url, text), pour_out(text, "copy");
    sel_off(), say_show("Copied");
}
static void sel_turn(double now) {
    pour_on();
    if (sel.is && !sh_sheet_up() && (link_st != LINK_ON || offline || side || side_wait || favs_on || apart() || lift != sel.lift || bar_on != sel.bar || (int)keys != sel.keys)) sel_off();
    if (now >= sel_when()) sel_begin(now);
    if (sel.news && now >= sel.free && (sel.is == SEL_HOLDS || sel.is == SEL_ASKS)) sel.news = 0, sel_new(sel.want, sel.wants);
    if (sel.is == SEL_HOLDS) sel_goes();
    if (sel.is == SEL_ASKS && now >= sel.since + SEL_LATE) sel_off();
}
static double sel_next(double now) {
    double t = sel_when();
    if (sel.news) t = fmin(t, sel.free);
    if (sel.is == SEL_ASKS) t = fmin(t, sel.since + SEL_LATE);
    return pour.text && link_st == LINK_ON && link_out_n < 8000 ? now : t;
}

/* The space bar moved by n characters, or by n lines. */
static void cursor_by(int n, int horizontal) {
    if (!n) return;
    letter_hide();
    line_dirty = 1;
    if (keys == KEYS_FIELD) {
        char all[SLIDE_MAX * 10 + 1] = "";
        for (int i = 0, at = 0; i < abs(n); i++) at += snprintf(all + at, sizeof all - at, "key %s\n", horizontal ? (n > 0 ? "right" : "left") : n > 0 ? "down" : "up");
        tell("%s", all), key_sent(0, abs(n));
    }
    if (horizontal) kbd_go(typed, &cur, n);
    else if (area) line_clear(); /* another line of the field: what stands there is not known here */
    else cur = n > 0 ? (int)strlen(typed) : 0;
}
static void board_says(const inkkeys_out *o, int n) {
    for (int i = 0; i < n && keys; i++) {
        if (o[i].what == INKKEYS_PUT) line_put(o[i].n, o[i].text);
        else if (o[i].what == INKKEYS_ENTER) line_enter();
        else cursor_by(o[i].dx ? o[i].dx : o[i].dy, o[i].dx != 0);
    }
}
/* When a queued event really happened, by our clock: a busy loop hears of it late, and the keyboard tells two quick taps from one slide by their times.
 * The shell keeps the last places of the finger with the panel's times (inkshell.h, ink_way). Not there any more: now. */
static double event_ms(const event *e) {
    double now = now_ms();
    for (int i = ink_ways - 1; ink_on && i >= 0; i--) {
        int x = ink_way[i].x, y = ink_way[i].y - ink_off;
        ink_spot(&x, &y);
        if (x != e->ux || y != e->uy) continue;
        double age = sh_dev_wall_ms() - (e->type == EV_TAP ? sh_at.when + ink_held_ms : e->type == EV_DOWN ? sh_at.when : ink_way[i].t);
        return age > 0 && age < 3000 ? now - age : now;
    }
    return now;
}
static void board_finger(const event *e) {
    inkkeys_out o[INKKEYS_MOST];
    int how = e->type == EV_DOWN ? INKKEYS_LANDS : e->type == EV_MOVE ? INKKEYS_MOVES : e->x < 0 ? INKKEYS_GONE : INKKEYS_LIFTS;
    board_says(o, inkkeys_finger(event_ms(e), how, e->ux, e->uy + ink_off, o));
}
static void board_turn(double now) {
    inkkeys_out o[INKKEYS_MOST];
    if (keys && evq_head == evq_tail) board_says(o, inkkeys_time(now, o));
    if (!keys) return;
    board_text(), board_draw(0);
    if (board_new.w) refresh(board_new.x, board_new.y - ink_off, board_new.w, board_new.h, WF_DU4, 0, 0), board_new.w = 0;
}

/* ---- the saved articles -------------------------------------------------------------------------------------------- */

#define SHELF 200
static char shelf[SHELF][256]; /* file names in DOCS, as SAVED lists them: the oldest first */
static int nshelf;

static int shelf_name(const char *s) { return *s && *s != '.' && strlen(s) < sizeof shelf[0] && !strchr(s, '/'); } /* a name, never a path */
static void shelf_put(const char *name) {
    for (int i = 0; i < nshelf; i++) if (!strcmp(shelf[i], name)) memmove(shelf[i], shelf[i + 1], (--nshelf - i) * sizeof shelf[0]), i--;
    if (nshelf == SHELF) memmove(shelf[0], shelf[1], --nshelf * sizeof shelf[0]);
    keep(shelf[nshelf++], sizeof shelf[0], name);
}
static void shelf_read(int there) { /* there: only files that still exist */
    char s[1024], path[sizeof DOCS + sizeof shelf[0]];
    struct stat st;
    FILE *f = fopen(SAVED, "r");
    nshelf = 0;
    while (f && fgets(s, sizeof s, f)) {
        s[strcspn(s, "\r\n")] = 0;
        if (!shelf_name(s)) continue;
        snprintf(path, sizeof path, DOCS "%s", s);
        if (!there || (stat(path, &st) == 0 && S_ISREG(st.st_mode))) shelf_put(s);
    }
    if (f) fclose(f);
}
static void shelf_add(const char *name) {
    shelf_read(0);
    shelf_put(name);
    FILE *f = fopen(SAVED ".new", "w"); /* then a new name: a power cut never leaves half a list */
    if (!f) return;
    for (int i = 0; i < nshelf; i++) fprintf(f, "%s\n", shelf[i]);
    int bad = fflush(f) || fsync(fileno(f));
    if (fclose(f) || bad || rename(SAVED ".new", SAVED)) remove(SAVED ".new"), fprintf(stderr, "web: " SAVED " could not be written\n");
}
/* The article's title: its file name without ".epub". */
static void shelf_title(char *to, int cap, const char *name) {
    keep(to, cap, name);
    int n = strlen(to);
    if (n > 5 && !strcmp(to + n - 5, ".epub")) to[n - 5] = 0;
}

/* ---- the offline page ----------------------------------------------------------------------------------------------- */

enum { SHELF_Y = 400 + TOOL_H, ROW_H = 100 };
#define ROWS min(8, (H - SHELF_Y - 64) / ROW_H) /* sideways 5 */
#define try_btn ((rect){W - MARGIN - 240, 190 + TOOL_H, 240, 84})
static rect off_back(void) { return (rect){back_btn.x, back_btn.y + TOOL_H, back_btn.w, back_btn.h}; }
static char reason[200], reason_shown[200]; /* what the Mac said with its "no"; "" = nobody answers there */
static int shelf_first;  /* the first row's article, counted from the newest */

static rect shelf_row(int i) { return (rect){MARGIN - 16, SHELF_Y + i * ROW_H, W - 2 * MARGIN + 32, ROW_H - 2}; }
static int shelf_at(int x, int y) {
    for (int i = 0; i < ROWS && shelf_first + i < nshelf; i++) if (hit(shelf_row(i), x, y)) return i;
    return -1;
}
static void offline_header(void) {
    fill(0, 0, W, H, WHITE);
    hand_paper = 1, hand_y0 = hand_y1 = 0, hand_grid(0, 0, W, H);
    hand_back(50, TOOL_H + 84);
    hand_write("Web", 152, TOOL_H + 110, 3.7f, 0, 1);
    hand_on(), pen_seed(95);
    pen_lines(PEN_P({0, TOOL_H + HEADER_H - 1.f}, {400, TOOL_H + HEADER_H - 3.f}, {(float)W, TOOL_H + HEADER_H - 1.f}), 5.5f, 1.3f, 1);
    hand_put(&who_Web, W - 172, TOOL_H + HEADER_H - 5);
}
static void offline_draw(void) {
    char s[300], fit[300];
    offline_header();
    text(&f_ui_bold, 44, MARGIN, 186 + TOOL_H, "The Mac is not connected", BLACK);
    snprintf(s, sizeof s, "The Mac says: %s", reason);
    text_fit(&f_ui, 30, reason[0] ? s : "Trying again every 5 seconds.", try_btn.x - MARGIN - 30, fit, sizeof fit);
    text(&f_ui, 30, MARGIN, 244 + TOOL_H, fit, 0x40);
    pill(try_btn, "Try again", 0);
    text(&f_ui_bold, 36, MARGIN, SHELF_Y - 62, "Saved articles", BLACK);
    fill(MARGIN, SHELF_Y - 8, W - 2 * MARGIN, 2, BLACK);
    if (!nshelf) text(&f_ui, 32, MARGIN, SHELF_Y + 30, "None yet. \"Save\" keeps an article as a book.", 0x40);
    for (int i = 0; i < ROWS && shelf_first + i < nshelf; i++) {
        rect r = shelf_row(i);
        shelf_title(s, sizeof s, shelf[nshelf - 1 - shelf_first - i]);
        text_fit(&f_ui_bold, 34, s, W - 2 * MARGIN, fit, sizeof fit);
        text(&f_ui_bold, 34, MARGIN, r.y + 28, fit, BLACK);
        fill(MARGIN, r.y + r.h, W - 2 * MARGIN, 1, 0xA0);
    }
    if (nshelf > ROWS) {
        int last = shelf_first + ROWS < nshelf ? shelf_first + ROWS : nshelf;
        snprintf(s, sizeof s, "%d to %d of %d. Swipe up or down for the others.", shelf_first + 1, last, nshelf);
        text_center(&f_ui, 30, W / 2, SHELF_Y + ROWS * ROW_H + 24, s, 0x40);
    }
    if (bar_on) tools_draw();
}
static void offline_show(int flash) {
    if (keys) flash = 1;
    side_reset();
    if (ink_on && !ink_lies) ink_bar_show();
    screen_new();
    if (keys) keys_gone();
    say[0] = 0, offline = 1, keep(reason_shown, sizeof reason_shown, reason);
    shelf_read(1);
    if (shelf_first >= nshelf) shelf_first = 0;
    offline_draw();
    view_refresh(0, 0, W, H, WF_GC16, flash);
}
/* Draws it only when it has something new to say: it is tried again every 5 s. */
static void offline_turn(void) { if (!offline || strcmp(reason, reason_shown)) offline_show(0); }

/* Another app has the screen until it ends: path, or else old, with one argument. */
static void app_run(const char *path, const char *old, const char *name, const char *arg) {
    int st = 0;
    side_reset(), video_close(), link_close();
    pid_t p = fork();
    if (p == 0) {
        execl(path, name, arg, (char *)0);
        if (old) execl(old, name, arg, (char *)0);
        _exit(127);
    }
    while (p > 0 && waitpid(p, &st, 0) < 0 && errno == EINTR) {}
    if (p > 0 && WIFEXITED(st) && WEXITSTATUS(st) >= 10 && WEXITSTATUS(st) <= 13) exit(WEXITSTATUS(st)); /* Restart, Power off, Home: Desk's to do */
    sh_dark_reload(), ink_can_turn(1); /* the other app may have turned Rotate */
    input_drain(), touch_load(), idle_touch(); /* the touches were the other app's; the finger's last place is in the file */
    next_try = 0;
}
/* Opens an article in Books, ours or else Inkwell's, and comes back here. */
static void shelf_open(const char *name) {
    char path[sizeof DOCS + sizeof shelf[0]];
    snprintf(path, sizeof path, DOCS "%s", name);
    app_run("/root/apps/books", "/usr/local/bin/books", "books", path);
    offline_show(0);
}

/* ---- the connection ---------------------------------------------------------------------------------------------------- */

static void try_now(void) {
    turn_told = dark_told = 0, side_reset(); /* a new link starts upright and light, and the Mac knows Rotate as 0 */
    memset(&spot, 0, sizeof spot), spot_came = keys_sent = ndue = 0; /* a new connection counts from the start */
    last_try = looked = now_ms(), next_try = last_try + RETRY, asked = 0;
    link_open();
    if (link_st == LINK_CONNECTING) { /* on this machine the answer is there at once: no need to show the last page for a moment */
        struct pollfd p = {link_fd, POLLOUT, 0};
        if (poll(&p, 1, 0) > 0) link_opened();
    }
    if (link_st == LINK_OFF) reason[0] = 0;
}
/* The connection ended (L_END), the Kindle slept (L_SLEPT), or the Mac has been silent for too long (L_SILENT). */
enum { L_END, L_SLEPT, L_SILENT };
static void link_forget(void) {
    side_reset(), video_close(), link_close();
    frame_waits = focus = focus_news = rest.w = spot_came = 0;
    memset(&page, 0, sizeof page), page.scale = 100, memset(&stand, 0, sizeof stand), floats.n = hides.n = 0;
    memset(&ah, 0, sizeof ah), link_ahead = 0, tall_wipe(); /* a new connection starts with nothing */
}
static void lost(int how) {
    if (link_st == LINK_ON) fprintf(stderr, how == L_SILENT ? "web: the Mac does not answer\n" : "web: the connection ended\n");
    link_forget();
    if (how == L_SILENT) next_try = now_ms() + RETRY;
    else if (how == L_SLEPT || now_ms() - last_try >= RETRY) try_now(); /* often the Mac's side has only started again: the page stays */
    if (link_st == LINK_OFF) offline_turn();
    else if (keys == KEYS_FIELD) keys_close(); /* the page's field is not known any more */
}

/* The view gets the form that Rotate and the film ask for. What was in it, and on the page, had the other one. */
static void view_shape(void) {
    int lies = ink_lie(laid && !side ? INKKEYS_PITCH : 0, inkkeys_turn), w = W / 8 * 8, h = ink_on && !ink_stays && !lies ? ink_real_h : H;
    ink_side(side || lies);
    if (w == link_w) return;
    link_w = w, link_h = h, have = fresh = 0, memset(view, 0, w / 8 * h), ah_drop(), memset(&stand, 0, sizeof stand), floats.n = hides.n = 0;
    inkkeys_lie(lies), fill(0, 0, W, H, WHITE);
}
/* Rotate: the Mac is told the other view by a new link, so no picture for the old one can come any more. He goes on where he was; an address half typed stays. */
static void view_turn(void) {
    int away = offline;
    link_forget(), screen_new();
    if (keys == KEYS_FIELD) keys_gone();
    zone = Z_NONE, say[0] = 0;
    ink_pinch.on = ink_pinch.two = ink_pinch.ended = pinched = 0;
    laid = ink_turned(), view_shape();
    if (favs_on) favs_make(), have = 1;
    if (keys) ink_keyboard(1, board_top());
    try_now();
    if (away || link_st == LINK_OFF) offline_show(1);
    else page_show(1);
}

/* The text after "word ", or 0 if the line starts with another word. */
static const char *after(const char *s, const char *word) {
    int n = strlen(word);
    return strncmp(s, word, n) ? 0 : s[n] == ' ' ? s + n + 1 : s[n] ? 0 : s + n;
}
static void state_line(const char *s) {
    int zoom = page.zoom25, scale = page.scale, loading = page.loading;
    static const struct { const char *word; int *what, to; } is[] = {
        {"back=0", &page.back, 0}, {"back=1", &page.back, 1}, {"forward=0", &page.forward, 0}, {"forward=1", &page.forward, 1},
        {"canread=0", &page.canread, 0}, {"canread=1", &page.canread, 1},
        {"video=0", &page.video, 0}, {"video=1", &page.video, 1}, {"wide=0", &page.wide, 0}, {"wide=1", &page.wide, 1},
        {"zoom=2.0", &page.zoom25, 0}, {"zoom=2.5", &page.zoom25, 1}, {"loading=0", &page.loading, 0}, {"loading=1", &page.loading, 1}};
    for (int n; *s; s += n + (s[n] == ' ')) {
        int v;
        n = strcspn(s, " ");
        if (sscanf(s, "scale=%d", &v) == 1 && v >= 100 && v <= 500) page.scale = v;
        for (unsigned i = 0; i < sizeof is / sizeof *is; i++) if ((int)strlen(is[i].word) == n && !strncmp(s, is[i].word, n)) *is[i].what = is[i].to;
    }
    if (zoom != page.zoom25 || scale != page.scale) ah_drop(); /* other letters, other places: the rows sent before do not fit */
    if (!loading && page.loading) film_cancel();
}
/* "X Y W H". One that does not fit is ignored, as every line that makes no sense. Two that wait become one box around both. */
/* The picture in `view` stands where the last `at` said. */
static void at_now(void) {
    if (drag.end) {
        int was = drag.left;
        drag.end = drag.left = 0;
        if (drag.on) { /* already the next finger: the page stands somewhere else now */
            drag.base = drag.abase = 0;
            if (ah_keep() && tall.paged) drag.base = tall.off - ah.p; /* what the screen shows stays where it is */
            else if (ah_keep()) tall.off = ah.p, tall.paged = 1; else tall_clear();
            tall_put(), tall.news = 1;
        } else if (was && !ink_pinch.on && have && !keys && kept.w && !lift && !bar_on) view_wait(), around_video(0, 0, link_w, link_h, WF_A2); /* the film's last picture stays */
        else if (was && !ink_pinch.on && have && !keys) view_wait(), view_clear(), view_draw(0, 0, link_w, link_h), view_refresh(0, view_top(), W, view_end() - view_top(), WF_A2, 0);
    } else if (drag.on) {
        if (moving.set && tall.paged) drag.next = tall.off - moving.p;
        if (moving.set && ah.ok && moving.p + link_h > ah.l) ah.l = moving.p + link_h; /* it has grown */
        drag.base = drag.next, drag.abase = drag.anext, tall_put();
        /* Less far than asked: the page ends there, or Chrome has not scrolled yet (it says its old place right after). Asked once more: the same place twice is the end. */
        int less = drag.glide && drag.waits && ((run.ud && abs(drag.next - drag.sent) > 24) || (run.ua && abs(drag.anext - drag.asent) > 24));
        int once = less && !(drag.short_ && abs(drag.next - drag.short_d) < 4 && abs(drag.anext - drag.short_a) < 4);
        drag.short_ = less, drag.short_d = drag.next, drag.short_a = drag.anext;
        if (once) drag.sent = drag.next, drag.asent = drag.anext;
        else if (less) { /* the page ends there */
            if (run.ud && abs(drag.next - drag.sent) > 24) coast_limit(&run.c, now_ms(), (drag.next - run.d0) / run.ud);
            if (run.ua && abs(drag.anext - drag.asent) > 24) coast_limit(&run.c, now_ms(), (drag.anext - run.a0) / run.ua);
        }
        drag.late = 0;
        drag.waits = 0, drag.told = 1;
    } else if (drag.left) drag.base = moving.set && tall.paged ? tall.off - moving.p : drag.next, drag.abase = drag.anext; /* the finger has gone: the next one starts from here */
    moving.set = 0;
}
enum { BOX_CLEAN, BOX_LIVE, BOX_EYE };
static void box_line(const char *s, int kind) {
    int v[4];
    for (int i = 0; i < 4; i++) if ((v[i] = link_num(&s)) < 0) return;
    int x = v[0], y = v[1], w = v[2], h = v[3];
    if (*s || x > link_w - w || y > link_h - h || ((!w || !h) && (x || y || w || h))) return;
    if (kind == BOX_EYE) {
        if (eye.x != x || eye.y != y || eye.w != w || eye.h != h) {
            film_cancel();
        }
        fh_box(&eye, x, y, w, h, side);
        return;
    }
    if (x % 8 || w % 8) return;
    if (kind == BOX_LIVE) {
        if (w && bar_on && bar_left && y - lift < view_top()) bar_turn();
        if (vid.w && vid_moved == moved_n) owed.r = vid, owed.by = now_ms() + OWED_MS;
        busy_rest(), live_box(0, 0, 0, 0);
        if (x != kept.x || y != kept.y || w != kept.w || h != kept.h) kept.w = 0;
        vid_since = now_ms(), vid_hurried = 0;
        vid = (rect){x, y, w, h}, vid_moved = moved_n, vid_bars.t = stand.t, vid_bars.b = stand.b;
        return;
    }
    if (!w || !h || drag.on || drag.left) return; /* the page stands elsewhere by now */
    if (rest.w) {
        int r = x + w > rest.x + rest.w ? x + w : rest.x + rest.w, b = y + h > rest.y + rest.h ? y + h : rest.y + rest.h;
        if (x > rest.x) x = rest.x;
        if (y > rest.y) y = rest.y;
        w = r - x, h = b - y;
    }
    rest.x = x, rest.y = y, rest.w = w, rest.h = h;
}
/* The Mac can send one large rectangle for changes on both sides. Only the page gets the dark bit. */
static void page_part(int x, int y, int w, int h, int wf) {
    if (w > 0 && h > 0 && lifted(&y, &h)) view_draw(x, y + lift - VIEW_Y, w, h), view_refresh(x, y, w, h, wf, 0);
}
static int around_video(int x, int y, int w, int h, int wf) {
    if (!playing() && !kept.w) return 0;
    rect v = playing() ? vid : kept;
    /* A bar has slid over the film since: it is shown whole, at once (YouTube's stood there with its right half only until the film's next box came). */
    if (stand.t > vid_bars.t && v.y < stand.t && v.y + v.h > stand.t) v.h -= stand.t - v.y, v.y = stand.t;
    if (stand.b > vid_bars.b && v.y < link_h - stand.b && v.y + v.h > link_h - stand.b) v.h = link_h - stand.b - v.y;
    int l = x > v.x ? x : v.x, t = y > v.y ? y : v.y;
    int r = x + w < v.x + v.w ? x + w : v.x + v.w, b = y + h < v.y + v.h ? y + h : v.y + v.h;
    if (r <= l || b <= t) return 0;
    page_part(x, y, w, t - y, wf), page_part(x, b, w, y + h - b, wf);
    page_part(x, t, l - x, b - t, wf), page_part(r, t, x + w - r, b - t, wf);
    return 1;
}
/* Never between two swipes: that was a black flash after almost each one on X, where every swipe ends a film. */
static double clean_when(void) { return side_wait || !rest.w || t_down || drag.on || drag.left || ink_pinch.on ? 1e18 : fmax(view_busy, touched + CALM_MS); }
static void clean_show(void) {
    int y = rest.y, h = rest.h;
    if (have) view_wait();
    if (have && !around_video(rest.x, y, rest.w, h, WF_GC16) && lifted(&y, &h)) {
        view_draw(rest.x, y + lift - VIEW_Y, rest.w, h);
        view_refresh(rest.x, y, rest.w, h, WF_GC16, 1);
    }
    rest.w = 0;
}
/* `at D F [E]` / `at end F`: how far the page has moved with the finger; F = 1: true for the frame that follows, 0: for the picture that is here. */
static void at_line(const char *t) {
    int d = 0, f = 0, a = 0, end = !strncmp(t, "end ", 4);
    if (end ? sscanf(t + 4, "%d", &f) != 1 : sscanf(t, "%d %d %d", &d, &f, &a) < 2) return;
    if (d < -20000 || d > 20000 || a < -20000 || a > 20000) return; /* the page cannot stand further: keeps all sums in range */
    drag.next = d, drag.anext = a, drag.end = end;
    drag.came = f;
    if (!f) ah_settle(), at_now(); /* no picture follows: the place before it is for the one that is here */
}
/* `film ID`: he tapped a video on the page, and the Mac has it. The Video app plays it (apps/SPEC-video.md); then the page is here again. */
#define VIDEO "/root/apps/video"
static char film[24];
static void film_line(const char *t) {
    size_t n = strspn(t, "0123456789abcdef");
    if (n && n < sizeof film && !t[n]) strcpy(film, t);
}
static void last_save(void);
static void film_run(void) {
    char id[sizeof film];
    strcpy(id, film), film[0] = 0;
    if (access(VIDEO, X_OK)) { say_show("The Video app is not on this Kindle."); return; }
    if (pressed.px) unsnap(&pressed);
    if (keys) keys_gone();
    last_save(); /* should it all end while the film runs */
    frame_waits = focus = focus_news = rest.w = spot_came = 0, say[0] = 0;
    zone = Z_NONE;
    app_run(VIDEO, 0, "video", id);
    screen_new();
    fill(0, 0, W, H, WHITE), page_draw();
    if (ink_on && !ink_lies) { if (!ink_hidden) ink_bar(); ink_send(0, ink_real_h - 1, WF_GC16, 1, 0); } /* the bar too if shown: the film had the whole screen */
    else refresh(0, 0, W, H, WF_GC16, 1, 0);
    wholes = 0, view_marker = marker, view_busy = now_ms() + GC16_MS;
    try_now();
    if (link_st == LINK_OFF) offline_turn();
}

static const char *wanted; /* `web ADDRESS`: a row of More that is a site (Claude) opens there; until the Mac has said where it stands */
static void mac_says(const char *s) {
    const char *t;
    if (link_st == LINK_HELLO) {
        if (!strcmp(s, "ok")) {
            fprintf(stderr, "web: connected\n");
            link_st = LINK_ON, live_open();
            look();
        } else if ((t = after(s, "no"))) {
            keep(reason, sizeof reason, t);
            link_broken = 1;
        }
        return;
    }
    if (offline) page_show(0); /* only now: a Mac that says "ok" and then nothing is no Mac */
    if ((t = after(s, "side"))) { if (!strcmp(t, "0") || !strcmp(t, "1")) side_change(t[0] - '0'); }
    else if ((t = after(s, "state"))) state_line(t);
    else if (!strcmp(s, "leave")) exit(0);
    else if ((t = after(s, "at"))) at_line(t);
    else if ((t = after(s, "mark"))) {
        int x, y, w, h;
        if (mark.down && !mark.w && sscanf(t, "%d %d %d %d", &x, &y, &w, &h) == 4 && x >= 0 && y >= 0 && w > 0 && h > 0 && x <= link_w - w && y <= link_h - h && y + h > view_top()) mark.x = x, mark.y = y > view_top() ? y : view_top(), mark.w = w, mark.h = y + h - mark.y;
    }
    else if ((t = after(s, "marked"))) sel_marked(t);
    else if ((t = after(s, "write"))) sel_write(t);
    else if ((t = after(s, "link"))) sel_link(t);
    else if ((t = after(s, "quote"))) sel_quote(t);
    else if ((t = after(s, "url"))) {
        if (strcmp(url, t)) {
            if (!swiped) {
                other = 1;
                if (*url) film_cancel(), eye.w = 0;
            }
        }
        keep(url, sizeof url, t), bar_dirty = 1;
        if (wanted && strncmp(url, wanted, strlen(wanted))) tell("go %s\n", wanted); /* not when he is there already: it would load again */
        wanted = 0;
    }
    else if ((t = after(s, "title"))) keep(title, sizeof title, t), bar_dirty = 1;
    else if ((t = after(s, "clean"))) box_line(t, BOX_CLEAN);
    else if ((t = after(s, "live"))) box_line(t, BOX_LIVE);
    else if ((t = after(s, "eye"))) box_line(t, BOX_EYE);
    else if ((t = after(s, "speed"))) {
        int rate = link_num(&t);
        /* An echo may be several moves behind the finger. */
        if (!*t && rate >= FH_LEAST && rate <= FH_MOST && !(eye.down && eye.mode == 1)) eye.rate = rate;
    }
    else if ((t = after(s, "controls"))) { if (!strcmp(t, "0") || !strcmp(t, "1")) controls = *t - '0'; }
    else if ((t = after(s, "film"))) film_line(t);
    else if ((t = after(s, "caret"))) {
        caret c = {0};
        int got = sscanf(t, "%d %d %d %d %d %d %d", &c.n, &c.x, &c.y, &c.h, &c.l, &c.r, &c.px);
        c.ok = got == 7 && c.x >= 0 && c.x < link_w && c.y > -20000 && c.y < 20000 && c.h >= 8 && c.h <= 400 && c.r > c.l && c.r <= link_w + 40 && c.px >= 10 && c.px <= 100;
        if (got >= 1 && c.n >= 0) spot_new = c, spot_came = 1;
    }
    else if ((t = after(s, "still"))) {
        int a, b, l = 0, r = 0, n = sscanf(t, "%d %d %d %d", &a, &b, &l, &r); /* a Mac of before tells two */
        if (n >= 2 && a >= 0 && b >= 0 && a <= link_h && b <= link_h) stand.t = a, stand.b = b;
        if (n >= 2) stand.l = n == 4 && l > 0 && r >= 0 && l + r < link_w ? (l + 7) / 8 : 0, stand.r = n == 4 && r > 0 && l >= 0 && l + r < link_w ? (r + 7) / 8 : 0; /* bytes */
    }
    else if ((t = after(s, "floats")) || (t = after(s, "hides"))) {
        int v[4], n = 0, used, now = s[0] == 'f';
        for (; n < 12 && sscanf(t, "%d %d %d %d%n", &v[0], &v[1], &v[2], &v[3], &used) == 4; t += used)
            if (v[0] >= 0 && v[1] >= 0 && v[2] > 0 && v[3] > 0 && v[0] < link_w && v[1] < link_h) {
                int x = v[0] / 8, end = (min(v[0] + v[2], link_w) + 7) / 8;
                (now ? floats.at : hides.at)[n++] = (rect){x, v[1], min(end, link_w / 8) - x, min(v[3], link_h - v[1])};
            }
        *(now ? &floats.n : &hides.n) = n;
    }
    else if (link_ahead_on && (t = after(s, "row"))) {
        int p = link_num(&t);
        if (p >= 0 && !*t) moving.set = 1, moving.p = p;
    }
    else if (link_ahead_on && (t = after(s, "place"))) {
        int v[6] = {0}, bad = 0;
        for (int i = 0; i < 5 || (i == 5 && *t); i++) v[i] = link_num(&t), bad |= v[i] < 0;
        if (!bad && v[3] + v[4] < link_h && !*t) ah.pend.set = 1, ah.pend.v = v[0], ah.pend.p = v[1], ah.pend.l = v[2], ah.pend.t = v[3], ah.pend.b = v[4], ah.pend.f = v[5], moving.set = 0;
    } else if (link_ahead_on && (t = after(s, "gone"))) { /* the page has changed there: what the ring has of it is wrong */
        int a = link_num(&t), b = link_num(&t);
        int pages = tall.paged || (!drag.on && !drag.left); /* else its rows count from where the finger began */
        if (pages && a >= 0 && b > a && !*t) for (int i = 0; i < TALL; i++) if (tall.is[i] >= a && tall.is[i] < b) tall.is[i] = 1 << 30;
    } else if (link_ahead_on && (t = after(s, "ahead"))) {
        int v = link_num(&t), p = link_num(&t);
        if (v >= 0 && p >= 0 && !*t) ah.in_v = v, ah.in_p = p, link_ahead = 1; /* its frame 0 comes next: link.h sees to that */
    }
    else if ((t = after(s, "say"))) { if (*t || say[0]) say_show(t); }
    else if ((t = after(s, "field"))) {
        if (!strcmp(t, "0")) focus_news = -1;
        else if ((t = after(t, "1"))) {
            focus_news = 1, focus_secret = !strcmp(t, "password"), focus_area = !strcmp(t, "area");
            focus_kind = focus_secret ? INKKEYS_PASSWORD : (!strcmp(t, "text") || focus_area || !strcmp(t, "search")) ? INKKEYS_PROSE : INKKEYS_FIELD;
        }
    } else if ((t = after(s, "saved")) && shelf_name(t)) {
        char line[sizeof shelf[0] + 32] = "Saved in Books: ";
        shelf_add(t);
        shelf_title(line + 16, sizeof line - 16, t);
        say_show(line);
    }
}
/* The news about the page's field, once all lines of a read are known: from one field to the next the keys stay open. */
/* The cursor that came goes with the picture that is in `view` now. 1: all of it stands somewhere else on the screen. */
static int spot_commit(void) {
    if (!spot_came) return 0;
    spot = spot_new, spot_came = 0;
    int i = 0, was = lift, bar = bar_on;
    while (i < ndue && due[i].n <= spot.n) i++;
    memmove(due, due + i, (ndue -= i) * sizeof *due);
    if (keys != KEYS_FIELD) return 0;
    if (!spot.ok || !video_fits()) busy_rest();
    if (!spot.ok && !boxed && !secret) { /* it is not known any more: the box, so that he sees what he types */
        boxed = 1, lift = echo.w = 0;
        int top = say[0] ? say_top() : keys_top();
        say_draw(), keys_draw(), refresh(0, top, W, board_top() - top, WF_A2, 0, 0);
        return 1;
    }
    lift = lift_for();
    if (lift != was) busy_rest();
    return lift != was || bar != bar_on;
}
static void spot_turn(void) { /* a cursor with no picture: it is for the one that is here */
    if (!spot_came || side_wait) return;
    ink_before_draw();
    if (spot_commit()) echo.w = 0, view_draw(0, 0, link_w, link_h), view_refresh(0, view_top(), W, view_end() - view_top(), WF_A2, 0);
    if (!boxed) line_dirty = 1;
}
static void focus_turn(void) {
    int news = focus_news;
    focus_news = 0;
    if (!news) return;
    focus = news > 0;
    if (side) { if (keys) keys_gone(); return; } /* no keys while the page lies sideways */
    if (spot_came) spot = spot_new, spot_came = 0; /* the caret sent for this field before its box and lift are found */
    if (news < 0) { if (keys == KEYS_FIELD) keys_close(); return; } /* no "blur": it might hit the next field */
    if (keys == KEYS_FIELD) {
        busy_rest();
        int was = boxed, high = lift, bar = bar_on;
        secret = focus_secret, area = focus_area;
        ndue = 0, line_clear();
        boxed = secret || !spot.ok, lift = lift_for();
        if (boxed != was || lift != high || bar != bar_on) {
            ink_before_draw(), echo.w = 0, page_draw();
            view_refresh(0, 0, W, board_top(), WF_A2, 0);
            line_dirty = 0, line_busy = now_ms() + A2_MS;
        } else if (echo.w) line_dirty = 1;
    } else if (keys == KEYS_OFF && !rk_here()) keys_open(KEYS_FIELD); /* never over an address he is typing; not while the Mac's keys come */
}

static void owed_join(int *x, int *y, int *w, int *h) {
    rect o = owed.r;
    owed.r.w = 0;
    if (!o.w) return;
    if (!*w || !*h) { *x = o.x, *y = o.y, *w = o.w, *h = o.h; return; }
    int r = *x + *w > o.x + o.w ? *x + *w : o.x + o.w, b = *y + *h > o.y + o.h ? *y + *h : o.y + o.h;
    *x = *x < o.x ? *x : o.x, *y = *y < o.y ? *y : o.y, *w = r - *x, *h = b - *y;
}
static double owed_when(void) { return !owed.r.w || side_wait || !have || offline || drag.on || drag.left || ink_pinch.on ? 1e18 : fmax(view_busy, owed.by); }
static void owed_show(void) {
    int x = 0, y = 0, w = 0, h = 0;
    owed_join(&x, &y, &w, &h), view_wait();
    if (!around_video(x, y, w, h, WF_A2)) page_part(x, y, w, h, WF_A2);
}
static void frame_show(void) {
    int whole = side_wait; /* the first one of the other way round: all of it */
    side_wait = 0;
    ink_before_draw();
    int x = link_pic.x, y = link_pic.y, w = link_pic.w, h = link_pic.h;
    int flash = w == link_w && h == link_h && ++wholes >= ink_flash_every(WHOLE_MAX) && other; /* a black flash only where the page changes anyway, never in the middle of it (his wish, 20 Dec 2026) */
    for (int j = 0; j < h; j++) memcpy(view + (y + j) * (link_w / 8) + x / 8, link_dots + j * (w / 8), w / 8);
    int placed = ah_commit(); /* a `place` before this frame is for this picture */
    if (favs_on != !strcmp(url, START)) { /* to the Favourites, or away from them: all of the screen */
        if ((favs_on = !favs_on)) favs_make();
        x = y = 0, w = link_w, h = link_h;
    }
    if (spot_commit()) x = y = 0, w = link_w, h = link_h, echo.w = 0;
    if (sign_over()) again.on = again.due = 0, x = y = 0, w = link_w, h = link_h; /* the new picture is there: with all of it the sign goes */
    if (mark.on && !mark.down) mark_off(w != link_w || h != link_h);
    if (whole || !have || favs_on) kept.w = 0;
    if (whole) x = y = 0, w = link_w, h = link_h;
    if (!have) x = y = 0, w = link_w, h = link_h, view_clear(); /* "Waiting" goes */
    if (drag.left && !drag.came) drag.end = 1; /* the page changed for another reason */
    if (drag.on || ink_pinch.on || (drag.left && !drag.end)) { /* a step on the way: drawn where the finger is now, or not at all any more */
        frame_waits = 0, fresh = 1;
        if (drag.came) drag.came = 0, at_now();
        else if (drag.on || drag.left) { /* something in the page has changed by itself */
            if (moving.set && tall.paged) drag.base = tall.off - moving.p;
            if (drag.on) tall_put();
        }
        moving.set = 0;
        link_send("shown %d\n", link_pic.n);
        return;
    }
    if (drag.left) x = y = 0, w = link_w, h = link_h, drag.left = 0; /* all of it stood somewhere else */
    drag.end = drag.came = 0;
    if (placed) ah_rest(0, link_h); /* the page's rows have other places */
    else ah_rest(y, h);
    if (flash) wholes = 0;
    if (w == link_w && h == link_h) other = rest.w = 0;
    owed_join(&x, &y, &w, &h);
    frame_waits = 0, have = fresh = 1;
    view_wait();
    if (around_video(x, y, w, h, WF_DU)) {
        if (!boxed) line_dirty = 1;
        link_send("shown %d\n", link_pic.n);
        return;
    }
    view_draw(x, y, w, h);
    echo_draw(&x, &y, &w, &h), line_dirty = boxed && line_dirty;
    if (!lifted(&y, &h)) h = 0; /* under the keys: kept for later */
    /* A picture that plays by itself gets the quick A2, too, as films do: smoother is his pick (24 Dec 2026). When it comes to rest its place is cleaned (`clean`). */
    if (h > 0) view_refresh(x, y, w, h, flash ? WF_GC16 : WF_A2, flash);
    link_send("shown %d\n", link_pic.n);
}

/* ready: what poll saw on the socket. While a frame waits for the panel, what comes after it waits too. */
static void link_turn(int ready) {
    if (link_st == LINK_CONNECTING) {
        if (ready) link_opened();
        if (link_st == LINK_OFF) reason[0] = 0, offline_turn();
        return;
    }
    if (ready & POLLOUT) link_flush();
    if (ready & ~POLLOUT && link_at == link_n && link_read()) {
        heard = now_ms();
        if (link_st == LINK_ON) looked = asked = 0;
    }
    while (!frame_waits) {
        int got = link_next();
        if (got == LINK_NOTHING) break;
        if (got == LINK_A_LINE) { mac_says(link_line); continue; }
        if (link_pic.n == 0) { ah_store(); continue; } /* rows for later: no panel, no `shown`, and the next line may follow at once */
        if (offline) page_show(0);
        frame_waits = 1;
    }
    if (!frame_waits && !link_pic.left && !link_line_n) {
        ah_settle();
        if (!focus_news) spot_turn(); /* a new field commits spot_new itself in one refresh */
    }
    focus_turn();
}

/* ---- the last page, for when he comes back ------------------------------------------------------------------------------ */

static void last_save(void) {
    if (!fresh) return;
    mode_t mask = umask(077); /* it may show a private page */
    FILE *f = fopen(LAST ".new", "w");
    umask(mask);
    if (!f) return;
    fprintf(f, "web1 %d %d\n", link_w, link_h);
    int bad = fwrite(page_dots(), link_w / 8, link_h, f) != (size_t)link_h;
    if (fclose(f) || bad || rename(LAST ".new", LAST)) remove(LAST ".new");
}
static void last_load(void) {
    FILE *f = fopen(LAST, "r");
    int w, h;
    if (!f) return;
    have = fscanf(f, "web1 %d %d", &w, &h) == 2 && fgetc(f) == '\n' && w == link_w && h == link_h && fread(view, w / 8, h, f) == (size_t)h;
    if (!have) memset(view, 0, link_w / 8 * link_h);
    fclose(f);
}

/* ---- the finger --------------------------------------------------------------------------------------------------------- */

/* The connection closes before the Kindle sleeps. Called by every way to sleep: the panel's button gets here through the
 * night picture. */
static void night(void) { video_close(), link_close(), inkkeys_hide(), coast_stop(&run.c), drag.on = drag.glide = 0, carry = 0, zone = Z_NONE, slept = 1; }
static void night_draw(void) { int was = ink_use(1); night(), ink_use(was), draw_night(); } /* the shell asks: the night picture is the glass's */
static void sleep_web(void) {
    if (pressed.px) unsnap(&pressed); /* a pressed look would still be there after the wake */
    night(), sleep_now();
}

static void tool_tap(int i) {
    bar_left = 0;
    if (!tool_can(i)) return;
    if (i == T_ADDRESS) { tools_show(), press_forget(), keys_open(KEYS_ADDRESS); return; }
    if (i == T_RELOAD) load_again();
    if (i == T_CLEAN) {
        if (playing()) busy_rest(), view_draw(vid.x, vid.y, vid.w, vid.h);
        press_forget(), tools_draw();
        wholes = 0;
        if (ink_on && !ink_lies) ink_send(0, ink_real_h - 1, WF_GC16, 1, 0); /* with the bar, as the panel's button; not waited for */
        else refresh(0, 0, W, H, WF_GC16, 1, 0);
        view_marker = marker, view_busy = now_ms() + GC16_MS;
        return;
    }
    if (i == T_BACK) go_back();
    if (i == T_SIDE) tell("do side\n");
    if (i == T_NEW) tell("do new\n");
    if (i == T_CHAT) tell("do chat\n");
    if (i == T_CODE) tell("do code\n");
    if (i == T_FORWARD) web_forward();
    if (i == T_SAVE) tell("save\n");
    if (i == T_MAC && favs_on) bar_turn(), sh_shot_due = sh_dev_steady_ms() + SH_SHOT_WAIT;
    else if (i == T_MAC) web_send_to_mac();
    if (i == T_ZOOM) tell("zoom %s\n", page.zoom25 ? "2.0" : "2.5");
    if (!pressed.px) press_on(tool_rect(i)); /* a landing above the toolbar had no pressed look yet */
    zone = Z_TOOLS, tools_show();
}

/* A tap in the top rows: our bar comes, or goes and leaves the page's rows. */
static void bar_turn(void) {
    if (side) return;
    film_cancel();
    busy_rest(), bar_on = !bar_on, bar_left = 0;
    if (bar_on) { tools_show(); return; }
    press_forget();
    if (offline) offline_draw();
    else if (drag.left && !keys) drag_draw(), memset(&way, 0, sizeof way); /* the screen stands between two pictures */
    else fill(0, 0, W, BAR_H, WHITE), view_draw(0, lift, link_w, BAR_H), line_dirty |= echo.w != 0;
    view_refresh(0, 0, W, BAR_H, WF_A2, 0);
}

/* Back or forward, from the page's own edges. gest.h knows only the glass's. */
static int nav_of(const event *e) { return ink_lies ? gest_edge(e->x, e->ux - e->x, e->uy - e->y, W) : gest_nav(e); }
/* A finger that landed in the view and has lifted. */
static void view_lift(const event *e) {
    int x = clamp(e->x, link_w), y = clamp(e->y + lift - VIEW_Y, link_h), nav = nav_of(e);
    if (side) { /* no drag, no glide, no swipe, no page up or down, no bar: a tap is the page's */
        if (gest_moved(e)) { if (nav > 0) go_back(); else if (nav < 0) web_forward(); return; }
        if (stopped) return;
        bar_left = 1, tell("tap %d %d\n", x, y);
        return;
    }
    if (keys == KEYS_ADDRESS) { /* it lies over the page: nothing goes through */
        if (nav > 0 || kbd_beside(e, keys_top())) keys_leave();
        return;
    }
    if (gest_moved(e)) {
        if (favs_on && !keys && !nav) return; /* all of it is on the screen */
        if (page.scale > 100 && !keys && !(nav > 0 && e->x < EDGE_LEFT)) drag_start(), drag_up(e->uy - e->y, abs(e->uy - e->y) >= abs(e->ux - e->x) ? 0 : e->ux - e->x); /* to the side only if the finger went that way */
        else if (nav > 0) go_back();
        else if (nav) web_forward();
        else if (abs(e->uy - e->y) >= GEST_DEAD && abs(e->uy - e->y) >= abs(e->ux - e->x)) {
            if (keys) tell("swipe %d %d %d %d %d\n", x, y, clamp(e->ux, link_w), y + (e->uy - e->y) * GAIN / 100, held_ms());
            else drag_start(), drag_up((e->uy - e->y) * GAIN / 100, 0); /* so quick that no place on its way came before the lift */
        }
        else if (!keys && abs(e->ux - e->x) >= 2 * GEST_DEAD) tell("swipe %d %d %d %d %d\n", x, y, x + e->ux - e->x, y, held_ms()); /* a row that goes to the side; the Mac knows if one is there */
        return;
    }
    if (stopped) return;
    if (!keys && !bar_on && strip_at(e->x, e->y)) { bar_turn(); return; }
    if (favs_on && !keys) {
        int i = fav_at(x, y);
        if (i >= 0) tell("go %s\n", fav_all[i].url);
        else if (hit(back_btn, x, y)) go_back();
        return;
    }
    if (keys) {
        if (!kbd_beside(e, keys_top())) return;
        /* First the blur, then the tap: the other way round, the field he taps would lose the focus again. One write. */
        tell("%stap %d %d\n", focus ? "blur\n" : "", x, y), focus = 0;
        keys_close();
    } else if (on_controls || hit(vid, x, y)) bar_left = 1, tell("tap %d %d\n", x, y);
    else if (y >= link_h - EDGE) tell("page down %d %d\n", x, y);
    else if (y < view_top() + EDGE) tell("page up %d %d\n", x, y);
    else bar_left = 1, tell("tap %d %d\n", x, y);
}
static void offline_lift(const event *e) {
    if (gest_moved(e) && nav_of(e) > 0) exit(0);
    int i = shelf_at(e->x, e->y);
    if (gest_moved(e)) {
        int dy = e->uy - e->y;
        press_off();
        if (abs(dy) < GEST_DEAD || abs(dy) < abs(e->ux - e->x)) return;
        if (dy < 0 ? shelf_first + ROWS >= nshelf : !shelf_first) return;
        shelf_first += dy < 0 ? ROWS : -ROWS;
        offline_show(0);
    } else if (hit(off_back(), e->x, e->y)) exit(0);
    else if (hit(try_btn, e->x, e->y)) { press_off(), try_now(); if (link_st == LINK_OFF) offline_turn(); }
    else if (i >= 0) shelf_open(shelf[nshelf - 1 - shelf_first - i]);
}

/* The shell's edge and two-finger gestures (desk/SPEC-shell2.md, 5 and 6). */
static int web_gesture(const event *e) {
    film_cancel();
    if (zone == Z_WORDS) { if (e->type == EV_BACK || e->type == EV_NEXT) sel_lift(), zone = Z_NONE; else sel_off(); return 1; } /* he slid over words from the edge */
    sel_off();
    if (e->type == EV_BACK) { go_back(); return 1; }
    if (e->type == EV_NEXT) { web_forward(); return 1; }
    if (e->type == EV_SEND) { if (favs_on) return 0; web_send_to_mac(); return 1; } /* the favourites are drawn here, the Mac has no picture of them: the shell sends the screen */
    return 0;
}
static void on_event(const event *e) {
    touched = now_ms();
    if (e->type == EV_POWER) {
        if (!ink_on) exit(0); /* without the bar this is the only way out, as in Inkwell's apps */
        sleep_web();
        return;
    } else if (e->type == EV_DOWN) {
        /* A finger that was down before this screen came up (the shell hands held ones over at their lift) means nothing here.
         * 3 s: a wall clock that was set back must not block the touch. */
        double before = screen_when - sh_at.when;
        zone = ink_on && before > 0 && before < 3000 ? Z_NONE : side ? (offline ? Z_OFFLINE : Z_VIEW) : keys && e->y >= keys_top() ? Z_KEYS : (e->y < STRIP && strip_at(e->x, e->y)) || (bar_on && e->y <= BAR_HIT) ? Z_TOOLS : offline ? Z_OFFLINE : Z_VIEW;
        int stops = drag.glide && hypot(run_d(run.c.end) - drag.shown, run_a(run.c.end) - drag.ashown) >= COAST_STEP; /* this finger stops the page, and presses nothing */
        carry = drag.glide ? coast_speed(&run.c, now_ms()) * run.ud : 0;
        if (drag.glide) coast_stop(&run.c), drag_lift(drag.shown, drag.ashown);
        stopped = stops;
        zone_screen = screens, land_x = e->x, land_y = e->y, land_at = now_ms(), land_moved = 0;
        const double lay = ink_on ? sh_dev_wall_ms() - sh_at.when : 0;
        land_since = land_at - (lay > 0 && lay < 3000 ? lay : 0);
        if (sel.is == SEL_ROW && zone != Z_NONE) {
            int d[4], i = inkwords_hit(e->x, e->y, d);
            if (i >= 0) { zone = Z_ROW, sel.dark = i, press_on((rect){d[0], d[1], d[2], d[3]}); return; }
        }
        if (sel.is) sel_off(), stopped = 1; /* beside it: only the row goes. He can move the page with this finger */
        mark_off(1);
        on_controls = 0;
        if (zone == Z_VIEW && !keys && !bar_on && !favs_on && !side_wait && !sh_sheet_up() && have && link_st == LINK_ON && !stopped && fh_in(&eye, land_x, land_y)) {
            on_controls = controls && fh_part(&eye, land_x, land_y) == 2;
            if (!on_controls) {
                zone = Z_FILM;
                /* The shell waited for a second finger. Count that time towards the hold. */
                double age = ink_on ? sh_dev_wall_ms() - sh_at.when : 0;
                film_act(fh_down(&eye, land_x, land_y, touched - (age > 0 && age < 3000 ? age : 0)), touched);
                return;
            }
        }
        if (side && zone == Z_VIEW) {
            if (!keys && have && link_st == LINK_ON && !stopped) {
                mark.down = 1, mark.land = now_ms();
                link_send("touch %d %d\n", clamp(e->x, link_w), clamp(e->y - VIEW_Y, link_h));
            }
        } else if (zone == Z_VIEW && !keys && have && link_st == LINK_ON && !stopped && favs_on) { /* its icon turns black at once: nobody has to be asked */
            int i = fav_at(e->x, e->y - VIEW_Y);
            rect c = i < 0 ? back_btn : fav_cell(i);
            if (i >= 0 || hit(back_btn, e->x, e->y - VIEW_Y)) {
                mark.down = 1, mark.land = now_ms(), mark.x = c.x, mark.y = c.y, mark.w = c.w, mark.h = c.h;
                if (mark.y < view_top()) mark.h -= view_top() - mark.y, mark.y = view_top();
                if (mark.h > 0) mark_on(); else memset(&mark, 0, sizeof mark);
            }
        } else if (zone == Z_VIEW && !keys && have && link_st == LINK_ON && !stopped && (on_controls || !hit(vid, e->x, e->y - VIEW_Y))) mark.down = 1, mark.land = now_ms(), link_send("touch %d %d\n", clamp(e->x, link_w), clamp(e->y - VIEW_Y, link_h));
        if (zone == Z_KEYS) board_finger(e);
        if (zone == Z_TOOLS && e->y >= STRIP && tool_can(tool_at(e->x))) press_on(tool_rect(tool_at(e->x)));
        if (zone == Z_OFFLINE) {
            int i = shelf_at(e->x, e->y);
            if (hit(off_back(), e->x, e->y)) press_on(off_back());
            else if (hit(try_btn, e->x, e->y)) press_on(try_btn);
            else if (i >= 0) press_on(shelf_row(i));
        }
        return;
    }
    if (zone == Z_NONE || zone_screen != screens) return;
    if (zone == Z_FILM && (e->type == EV_MOVE || e->type == EV_TAP)) {
        if (e->x < 0) { film_cancel(); return; }
        fh_act a = fh_move(&eye, e->ux, e->uy, touched);
        if (a.what != FH_MOVED) {
            film_act(a, touched);
            /* its length by the panel's clock: a busy film makes the loop late, and 200 ms tell one tap from two */
            if (e->type == EV_TAP) film_act(fh_up(&eye, ink_on && ink_held > 0 ? eye.t0 + ink_held : touched), touched), zone = Z_NONE, carry = 0;
            return;
        }
        /* Keep the landing and this move for the ordinary drag, even if the lift is already here. */
        fh_forget(&eye), zone = Z_VIEW, stopped = 1;
    }
    if (e->type == EV_MOVE && (abs(e->ux - land_x) >= GEST_DEAD || abs(e->uy - land_y) >= GEST_DEAD)) land_moved = 1;
    if (zone == Z_WORDS) {
        if (e->type != EV_MOVE && e->type != EV_TAP) return;
        if (e->x < 0) { sel_off(); return; }
        sel_to(e->ux, e->uy);
        if (e->type == EV_MOVE) { sel_goes(); return; }
        zone = Z_NONE;
        if (!sel_lift() && !gest_moved(e)) view_lift(e);
        return;
    }
    if (zone == Z_ROW) {
        if (e->type == EV_MOVE && land_moved) press_off();
        if (e->type != EV_TAP) return;
        const int i = sel.dark, good = e->x >= 0 && !land_moved && !gest_moved(e);
        press_forget(), zone = Z_NONE;
        if (good) sel_act(sel.doing[i]); else sel_off();
        return;
    }
    if (e->type == EV_MOVE) {
        if (zone == Z_KEYS) board_finger(e);
        else if (abs(e->ux - land_x) >= GEST_DEAD || abs(e->uy - land_y) >= GEST_DEAD) press_off(); /* no tap on a button any more */
        if (mark.down && (abs(e->ux - land_x) >= GEST_DEAD || abs(e->uy - land_y) >= GEST_DEAD)) mark_off(1);
        if (!side && zone == Z_VIEW && !keys && have && !favs_on && link_st == LINK_ON) {
            int dx = e->ux - land_x, dy = e->uy - land_y, wide = page.scale > 100;
            if (!drag.on && (abs(dy) >= GEST_DEAD || (wide && abs(dx) >= GEST_DEAD)) && (wide ? land_x >= EDGE_LEFT || dx < abs(dy) : abs(dy) >= abs(dx))) drag_start(), drag.straight = !wide || abs(dy) >= abs(dx);
            if (drag.on) drag.d = wide ? dy : dy * GAIN / 100, drag.a = drag.straight ? 0 : dx;
        }
    } else if (e->type == EV_TAP) {
        int was = zone;
        if (mark.down) {
            if (e->x < 0 || gest_moved(e)) mark_off(1);
            else mark_on(), mark.down = 0, mark.off = now_ms() + MARK_STAYS;
        }
        if (was == Z_KEYS) board_finger(e);
        else if (drag.on && e->x < 0) coast_stop(&run.c), carry = 0, drag_lift(0, 0); /* cancelled (a screenshot): the page goes back */
        else if (drag.on) drag_up((e->uy - land_y) * (page.scale > 100 ? 100 : GAIN) / 100, drag.straight ? 0 : e->ux - land_x);
        else if (e->x < 0) press_off(); /* cancelled */
        else if (was == Z_VIEW) view_lift(e);
        else if (was == Z_OFFLINE) offline_lift(e);
        else if (gest_moved(e) && e->y < STRIP) { if (offline) offline_lift(e); else view_lift(e); } /* a swipe from up there is the page's, as Back */
        else if (gest_moved(e)) press_off();
        else if (side) { /* no bar while sideways */ }
        else if (e->y < STRIP) { if (!stopped) bar_turn(); }
        else tool_tap(tool_at(e->x));
        carry = 0, zone = Z_NONE;
    }
}

/* ---- the Mac's keyboard and wheel (apps/SPEC-mackeys.md 3.3): inkshell.h reads the pipe and calls these ------------------------------------ */

/* The page goes n dots further down (n < 0: up): a swipe of the Mac's, held 300 ms so that it does not go on by itself. Both ends are in the view. */
static void scroll_by(int n, int x, int y) {
    if (favs_on) return;
    n = n > link_h - 2 ? link_h - 2 : n < 2 - link_h ? 2 - link_h : n;
    y = clamp(y, link_h), x = clamp(x, link_w);
    if (n > 0 && y < n) y = n;
    if (n < 0 && y > link_h - 1 + n) y = link_h - 1 + n;
    tell("swipe %d %d %d %d 300\n", x, y, x, y - n);
}
/* The wheel is a finger without a glass: the page goes along through the same way (drag_...), as smoothly and with the rows that are here already. The
 * Mac's own run-out comes in its lines, so there is no glide of ours: WHEEL_END ms without a line is the lift. */
enum { WHEEL_GAIN = 125, WHEEL_END = 140, WHEEL_FAR = 3 }; /* percent of 1.6 px a point: 2 px, as the page is drawn; after so many views a new finger */
static struct { int on, rest; double last; } wheel;
static void wheel_lift(void) {
    if (wheel.on && drag.on && !drag.glide) drag_lift(drag.d, 0);
    wheel.on = 0;
}
static void web_wheel(int dy, int x, int y) {
    if (side || offline || keys || !have || favs_on || link_st != LINK_ON || t_down || ink_pinch.on) return;
    if (wheel.on && (!drag.on || drag.glide || abs(drag.d) > WHEEL_FAR * link_h)) wheel_lift();
    if (!wheel.on) {
        if (drag.glide) coast_stop(&run.c), drag_lift(drag.shown, drag.ashown);
        if (drag.on) return;
        mark_off(1), memset(&mark, 0, sizeof mark);
        land_x = x, land_y = y, land_at = now_ms(), wheel.rest = 0, wheel.on = 1;
        drag_start();
    }
    touched = wheel.last = now_ms();
    wheel.rest += dy * WHEEL_GAIN;
    int d = drag.d - wheel.rest / 100, top = tall.paged ? tall.off - ah.f : link_h * 2 / 5; /* not further than the page's top: a long pull there would load the page again */
    wheel.rest %= 100;
    if (top < 0) top = 0;
    if (d > top) d = top;
    if (tall.paged && ah.ok && d < tall.off - (ah.l - link_h)) d = tall.off - (ah.l - link_h);
    drag.d = d;
}
/* `side N`: from the next frame on the Mac's pictures lie sideways (1) or upright (0). On 1 our bar goes, a
 * drag, glide, wheel or mark under way ends without drawing, and the keys close; nothing of the old picture is
 * drawn again before that next frame. */
static void side_change(int on) {
    int had = have;
    on = !!on;
    if (on == side) return;
    film_cancel(), eye.side = on;
    side = on, side_wait = 1;
    view_shape();
    if (on) {
        bar_on = 0, press_forget(), zone = Z_NONE;
        memset(&drag, 0, sizeof drag), coast_stop(&run.c), carry = 0, memset(&way, 0, sizeof way);
        wheel.on = 0;
        memset(&mark, 0, sizeof mark);
        ink_pinch.on = ink_pinch.two = ink_pinch.ended = pinched = 0;
        if (keys) {
            keys_gone();
            echo.w = 0, line_dirty = 0;
        }
        rest.w = 0;
    }
    if (had && !offline && !sh_sheet_up()) view_wait(), fill(0, 0, W, H, WHITE), view_refresh(0, 0, W, H, WF_A2, 0); /* white at once: the film may be there before the page round it */
}

/* The Mac's editing keys (editkeys.h). In the address line they edit its text; in a field of the page they go to Chrome as `key NAME a|m` (companion/SPEC.md), which does the editing:
 * the words and lines are the page's. */
static void line_edit(ek_op op) {
    letter_hide();
    int len = (int)strlen(typed);
    if (op == EK_PASTE_ON) undo_join(&line_undo);
    else if (op == EK_PASTE_OFF) undo_split(&line_undo);
    else if (op == EK_UNDO || op == EK_REDO) {
        undo_split(&line_undo);
        if (undo_step(&line_undo, typed, &len, &cur, sizeof typed, op == EK_UNDO ? -1 : 1)) line_dirty = 1;
    } else if (ek_edit(typed, &len, &cur, op)) line_dirty = 1;
}
static void field_key(ek_op op) {
    const char *name = NULL, *mod = "";
    switch (op) {
    case EK_ENTER: name = "enter"; break;
    case EK_BACK: name = "delete"; break;
    case EK_FDEL: name = "del"; break;
    case EK_LEFT: name = "left"; break;
    case EK_RIGHT: name = "right"; break;
    case EK_UP: name = "up"; break;
    case EK_DOWN: name = "down"; break;
    case EK_WORD_LEFT: name = "left", mod = " a"; break;
    case EK_WORD_RIGHT: name = "right", mod = " a"; break;
    case EK_LINE_HOME: name = "left", mod = " m"; break;
    case EK_LINE_END: name = "right", mod = " m"; break;
    case EK_TEXT_HOME: name = "up", mod = " m"; break;
    case EK_TEXT_END: name = "down", mod = " m"; break;
    case EK_DEL_WORD_BACK: name = "delete", mod = " a"; break;
    case EK_DEL_WORD_FWD: name = "del", mod = " a"; break;
    case EK_DEL_LINE_BACK: name = "delete", mod = " m"; break;
    case EK_DEL_LINE_FWD: name = "del", mod = " m"; break;
    case EK_UNDO: name = "undo"; break;
    case EK_REDO: name = "redo"; break;
    default: return;
    }
    tell("key %s%s\n", name, mod), keys_sent++;
}
/* Text and keys of the Mac. In the address line they edit it; in a field of the page they go to the field as the on-screen keys do, with the editing keys
 * of editkeys.h (Option and Command words and lines, Del, Cmd A selects all, Ctrl A E K W U ...; Home and End are the line's); with no field they scroll.
 * Cmd L address, Cmd R load again, Cmd Left / Right back / forward (the contract has no key name for [ and ]). An Esc that is not taken goes Back (the shell). 1: taken. */
static int web_key(const rk_event *ev) {
    wheel_lift(), line_seen();
    if (side) { /* no keys, no scroll; Esc still goes Back through the shell */
        if (ev->type == RK_KEY && ev->mods & RK_MOD_CMD && ev->key == RK_K_LEFT) { go_back(); return 1; }
        if (ev->type == RK_KEY && ev->mods & RK_MOD_CMD && ev->key == RK_K_RIGHT) { web_forward(); return 1; }
        if (ev->type == RK_KEY && ev->key == RK_K_ESC && !ev->mods) return 0;
        return 1;
    }
    if (ev->type != RK_TEXT && ev->type != RK_KEY) { if (ev->type == RK_ON && keys == KEYS_FIELD) keys_close(); return 1; }
    if (keys == KEYS_FIELD) keys_close(); /* the Mac's keys came: ours go (the field keeps its focus) */
    int field = focus && keys == KEYS_OFF, page_h = link_h * 85 / 100;
    if (ev->type == RK_TEXT) {
        if (keys == KEYS_ADDRESS) line_put(0, ev->text);
        else if (field) tell("type %s\n", ev->text), keys_sent++;
        else if (!strcmp(ev->text, " ")) scroll_by(page_h, link_w / 2, link_h / 2);
        return 1;
    }
    rk_key k = ev->key;
    ek_op op = ek_map(ev);
    if (ev->mods & RK_MOD_CMD) {
        if (keys == KEYS_OFF && k == RK_K_L) keys_open(KEYS_ADDRESS);
        else if (keys == KEYS_OFF && k == RK_K_R) load_again();
        else if (field && k == RK_K_A) tell("key all\n"), keys_sent++;
        else if (keys == KEYS_OFF && !field && k == RK_K_LEFT) go_back();
        else if (keys == KEYS_OFF && !field && k == RK_K_RIGHT) web_forward();
        else if (keys == KEYS_ADDRESS) line_edit(op);
        else if (field) field_key(op);
        return 1;
    }
    if (keys == KEYS_ADDRESS) {
        if (k == RK_K_ESC) keys_leave();
        else if (op == EK_ENTER) line_enter();
        else if (op == EK_BACK) line_put(1, "");
        else line_edit(op);
    } else if (field) {
        if (k == RK_K_ESC) tell("blur\n"), focus = 0;
        else field_key(op);
    } else if (k == RK_K_ESC) return 0;
    else if (op == EK_DOWN || op == EK_UP) scroll_by(op == EK_DOWN ? 120 : -120, link_w / 2, link_h / 2);
    else if (op == EK_PGDN || op == EK_PGUP) scroll_by(op == EK_PGDN ? page_h : -page_h, link_w / 2, link_h / 2);
    return 1;
}

/* ---- the loop ----------------------------------------------------------------------------------------------------------- */

static int sooner(int wait, double when, double now) { return when - now >= wait ? wait : when > now ? (int)ceil(when - now) : 0; }

/* A sheet has gone, and the shell has drawn the page there with the dark bit, also the film's last dots, which are in their true tones: the page's own picture goes there. */
static void sheet_turn(void) {
    static int was;
    int up = sh_sheet_up(), y = vid.y, h = vid.h;
    if (was && !up && sh_dark && vid.w && have && !offline && !keys && !side_wait && lifted(&y, &h))
        view_wait(), view_draw(vid.x, y + lift - VIEW_Y, vid.w, h), view_refresh_raw(vid.x, y, vid.w, h, WF_A2, 0);
    was = up;
}
static void turn(void) {
    double now = now_ms();
    int wait = 60000, half = link_pic.left || link_line_n; /* half: in the middle of a line or a frame */
    if (link_st == LINK_OFF) wait = sooner(wait, next_try, now);
    else {
        if (looked) wait = sooner(wait, looked + SILENT, now);
        else if (asked) wait = sooner(wait, asked + DOUBT, now);
        if (half) wait = sooner(wait, heard + SILENT, now);
        if (link_at < link_n && !frame_waits) wait = 0;
    }
    if (drag.glide) wait = sooner(wait, glide_when(), now);
    else if (drag_moved()) wait = sooner(wait, fmax(view_free() - DRAW_MS, drag.late), now);
    if (drag.on && !drag.glide && !drag.waits && drag.sent != drag.d) wait = sooner(wait, now + 40, now); /* a finger that has come to rest: the page comes back to it */
    if (frame_waits || pinch_moved()) wait = sooner(wait, view_busy, now);
    if (ink_on && (vid.w || rest.w) && ink_finish_until > now) wait = sooner(wait, ink_finish_until, now);
    if (ink_on && sh_dark && playing() && wait > 300) wait = 300; /* keep the panel held while a film plays in its true tones */
    wait = sooner(wait, clean_when(), now);
    wait = sooner(wait, owed_when(), now);
    if (mark.down && mark.w && !mark.on) wait = sooner(wait, mark.land + MARK_MS, now);
    if (mark.on && !mark.down) wait = sooner(wait, mark.off, now);
    if (say[0]) wait = sooner(wait, say_until, now);
    if (hold_since) wait = sooner(wait, hold_since + HOLD_MS, now);
    wait = sooner(wait, sel_next(now), now);
    if (wheel.on) wait = sooner(wait, wheel.last + WHEEL_END, now);
    /* A possible second tap has already landed while the shell checks for a second finger. */
    int hand_wait = ink_start.n && eye.waits ? -1 : fh_wait(&eye, now);
    if (hand_wait >= 0 && hand_wait < wait) wait = hand_wait;
    if (rate_pending) wait = sooner(wait, rate_due, now);
    if (film_until) wait = sooner(wait, film_until, now);
    if (again.on) wait = sooner(wait, again.due && !drag.on && !ink_pinch.on && !offline && keys != KEYS_ADDRESS ? fmin(view_free(), again.since + SIGN_MS) : again.ended ? again.end + SIGN_LATE : again.since + SIGN_MS, now);
    if (clear_at >= 0) wait = sooner(wait, clear_until, now);
    if (line_dirty) wait = sooner(wait, line_busy, now);
    if (keys) wait = sooner(wait, inkkeys_next(), now);
    if (evq_head != evq_tail) wait = 0;
    int sock = link_fd >= 0 && !frame_waits;
    if (playing()) panel_hold(now); /* a finishing update must not paint the old page over a film */
    if (!playing() && video_fits()) wait = sooner(wait, film_when(now), now);
    else if (vid.w && sh_peek_until) wait = sooner(wait, sh_peek_until, now);
    wait = live_wait(wait);
    struct pollfd p[4] = {{touchfd, POLLIN, 0}, {keyfd, POLLIN, 0}, {link_fd, link_st == LINK_CONNECTING ? POLLOUT : link_out_n ? POLLIN | POLLOUT : POLLIN, 0}};
    int n = sock ? 3 : 2;
    if (poll(p, n + live_fds(p + n), wait) <= 0) p[2].revents = 0;

    event e;
    while ((e = input_wait(0)).type != EV_NONE) on_event(&e); /* the finger first; input_wait also looks after the idle sleep */
    if (slept) slept = 0, film[0] = 0, lost(L_SLEPT);
    if (link_fd >= 0) link_turn(sock && p[2].fd == link_fd ? p[2].revents : 0);

    now = now_ms();
    if (link_st != LINK_OFF) {
        half = link_pic.left || link_line_n;
        if (link_broken) lost(L_END);
        else if ((looked && now - looked >= SILENT) || (half && now - heard >= SILENT)) lost(L_SILENT);
        else if (link_st == LINK_ON && asked && !looked && now - asked >= DOUBT) look();
    }
    if (film[0] && link_st != LINK_ON) film[0] = 0;
    if (film[0] && !t_down && !sh_sheet_up()) { film_run(); return; } /* not under his finger, nor under a sheet he has pulled down */
    if (link_st == LINK_OFF && now >= next_try) {
        try_now();
        if (link_st == LINK_OFF) offline_turn();
    }
    turn_tell();
    if (sh_sheet_up() || ink_pinch.two || ink_pinch.on || ink_pinch.ended || sh_fingers.done || keys || favs_on || offline || bar_on) film_cancel();
    else {
        if (!ink_start.n || !eye.waits) film_act(fh_turn(&eye, now), now);
        if (rate_pending && now >= rate_due) film_speed(eye.rate, now);
        if (film_until && now >= film_until) film_hide(0);
    }
    if (frame_waits && (drag.on || now >= view_busy)) frame_show(); /* on the way it only goes into the rows */
    else if (now >= owed_when()) owed_show();
    else if (now >= clean_when()) clean_show(); /* a new picture goes first: it can be the answer to a touch */
    drag_turn(now), pinch_turn(now), hold_turn(now), mark_turn(now), sign_turn(now), sel_turn(now);
    line_seen();
    board_turn(now);
    if (clear_at >= 0 && now >= clear_until) letter_hide();
    if (wheel.on && now >= wheel.last + WHEEL_END) wheel_lift();
    if (say[0] && now >= say_until) say_show("");
    if (line_dirty && now >= line_busy) line_show();
    if (!keys && bar_on && link_st != LINK_CONNECTING && link_st != LINK_HELLO && (bar_dirty || tools_look() != tools_drawn)) bar_dirty = 0, tools_show();
    if (!sh_sheet_up() && !side_wait) {
        if (seen_dark < 0) seen_dark = sh_dark;
        else if (seen_dark != sh_dark) {
            seen_dark = sh_dark;
            if (favs_on && !offline) favs_make(), view_draw(0, lift, link_w, link_h), view_refresh(0, view_top(), W, view_end() - view_top(), WF_A2, 0); /* its squares go in the dark */
        }
    }
    sheet_turn();
    video_turn();
}

#ifndef __linux__ /* the tests on the Mac: InkOS's Control Panel asks the stand-in's Kindle */
static void pretend_facts(char *time, char *date, char *net, int n[5]) {
    static const int dbm[] = {0, -85, -70, -45};
    sh_status s;
    sh_status_now(&s);
    snprintf(time, 16, "%s", s.time), snprintf(date, 24, "%s", s.date), snprintf(net, 36, "%s", s.wifi ? s.ssid : "");
    n[0] = s.batt, n[1] = s.charging, n[2] = !sh_dev_wifi_off_marked(), n[3] = dbm[s.wifi & 3], n[4] = s.mac;
}
static int pretend_light(int level) {
    if (level >= 0) sh_dev_light_set(ctl_light_for_level(level)), sh_dev_light_save(ctl_light_for_level(level));
    return level >= 0 ? level : ctl_level_for_light(sh_dev_light_get());
}
#endif
int main(int argc, char **argv) {
#ifndef __linux__
    inkpanel_pretend(pretend_facts, pretend_light, sh_dev_wifi_switch);
#endif
    sh_own = &inkpanel;
    claude = argc > 1 && !strcmp(argv[1], "@claude");
    if (claude) setenv("INK_WEB_PORT", "18084", 0);
    else if (argc > 1) wanted = argv[1];
    if (fb_open() || fonts_load()) return 1;
    input_open();
    ink_can_turn(1);
    ink_set_gesture_handler(web_gesture);
    const char *words = getenv("INK_WORDS"); /* for the tests on the Mac */
    inkkeys_open(words ? words : !access("/root/chalk/words/words.txt", R_OK) ? "/root/chalk/words" : "/root/apps"); /* InkOS's own, so that both know what he has taught either */
    atexit(inkkeys_hide);
    want_moves = ink_want_pinch = 1, page.scale = 100; /* for the space bar, and for a press that becomes a swipe */
    signal(SIGPIPE, SIG_IGN);
    if (link_view(W / 8 * 8, (ink_on && !ink_stays ? ink_real_h : H)) || !(view = calloc(link_w / 8, link_h)) || !(favs = calloc(link_w / 8, link_h)) || !(tall.rows = malloc(TALL * (max(link_w, link_h) / 8)))) return 1; /* room for either way */
    tall_wipe();
    laid = ink_turned(), view_shape();
    link_ahead_on = !getenv("INK_WEB_AHEAD") || atoi(getenv("INK_WEB_AHEAD")); /* =0: for the tests, as an old Kindle */
    if (ink_on) ink_night = night_draw;
    idle_hook = sleep_web;
    ink_key = web_key, ink_wheel = web_wheel, ink_draws_all = view_turns;
    if (!claude) atexit(last_save); /* the last page stays the browser's; of a chat nothing is kept */
    atexit(side_reset);
    if (!wanted && !claude) last_load(); /* the last page's picture is not this site */
    try_now();
    if (link_st == LINK_OFF) offline_show(0);
    else page_show(0);
    for (;;) turn();
}
