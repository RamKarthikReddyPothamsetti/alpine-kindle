/* kbd.h: what every keyboard of ours does beyond Inkwell's (apps/SPEC-keys.md): holding "del" keeps deleting, the space
 * bar moves the cursor, a tap beside the keys closes them, and one line of text with a cursor in it.
 * Plain functions on ui.h's keyboard (kb_draw, kb_down, kb_tap). Include it after ui.h, and set want_moves = 1. Places are
 * app px; "now" is in ms of one steady clock.
 *
 * In an app's loop:
 *   EV_DOWN on the keys:  kbd_down(&f, &e, now)
 *   EV_MOVE of it:        n = kbd_move(&f, &e, &horizontal)   n cursor steps are due (right or down: n > 0)
 *   EV_TAP of it:         code = kbd_up(&f, &e)               the key it typed, or K_NONE
 *   every turn, once the waiting events are handled: if (kbd_due(&f, now)) delete one character
 *   poll's timeout:       kbd_wait(&f, now, timeout)
 *   the keys close, the Kindle sleeps: kbd_stop(&f) */
#ifndef KBD_H
#define KBD_H
#include "gest.h"
#include "slide.h"

#define KBD_HOLD 400 /* ms on "del" until it repeats */
#define KBD_EVERY 80 /* ms from one repeat to the next */

typedef struct {
    unsigned epoch; /* a sleep or a return invalidates the finger */
    int code;     /* the key under its landing (K_NONE: none) */
    rect r;       /* that key's place */
    int ax, ay;   /* the space bar: the anchor of slide_step() */
    int slid;     /* it has moved the cursor: it types no space any more */
    int repeated; /* it has deleted by being held: its lift types nothing */
    double due;   /* when the next repeat is due; 0 = none */
} kbd_finger;

static void kbd_stop(kbd_finger *f) { memset(f, 0, sizeof *f); }

static void kbd_down(kbd_finger *f, const event *e, double now) {
    kbd_stop(f);
    for (int i = 0; i < kb_nkeys; i++)
        if (hit(kb_keys[i].r, e->x, e->y)) f->code = kb_keys[i].code, f->r = kb_keys[i].r;
    f->epoch = ink_epoch;
    f->ax = e->x, f->ay = e->y;
    if (f->code == K_BACK) f->due = now + KBD_HOLD;
    kb_down(e->x, e->y);
}

/* Only the newest place of one read moves the cursor, and none that comes together with the lift: a finger rolls as it lifts.
 * Except a quick short slide that the shell held back until the lift (ink_late_move). */
static int kbd_move(kbd_finger *f, const event *e, int *horizontal) {
    if (f->code == K_BACK && (e->ux <= f->r.x - GEST_DEAD || e->ux >= f->r.x + f->r.w - 1 + GEST_DEAD ||
                              e->uy <= f->r.y - GEST_DEAD || e->uy >= f->r.y + f->r.h - 1 + GEST_DEAD)) f->due = 0; /* it rolled off */
    if (f->code != K_SPACE) return 0;
    if (evq_head != evq_tail && (evq[evq_head].type == EV_MOVE || (evq[evq_head].type == EV_TAP && !ink_late_move))) return 0;
    int n = slide_step(&f->ax, &f->ay, e->ux, e->uy, horizontal);
    if (n) f->slid = 1;
    return n > SLIDE_MAX ? SLIDE_MAX : n < -SLIDE_MAX ? -SLIDE_MAX : n;
}

/* The lift: the key it typed (shift and ?123 are handled here), or K_NONE. A place first seen at the lift makes a slide of it. */
static int kbd_up(kbd_finger *f, const event *e) {
    int ax = f->ax, ay = f->ay;
    int none = f->repeated || f->slid || f->code == K_NONE || f->epoch != ink_epoch || e->x < 0 || e->y < 0 /* a cancelled finger, desk/SPEC-1A.md section 7 */
            || (f->code == K_SPACE && slide_step(&ax, &ay, e->ux, e->uy, 0));
    kbd_stop(f);
    if (none) { press_off(); return K_NONE; }
    return kb_tap(e->x, e->y);
}

/* 1 when the held "del" has to delete one more. What is late is dropped, so it never deletes after the lift. */
static int kbd_due(kbd_finger *f, double now) {
    if (!f->due) return 0;
    /* A resting second finger is still ours. Stop when the shell takes the gesture. */
    if (sh_sheet_up() || f->epoch != ink_epoch || sh_fingers.done || sh_hand_state(&sh_fingers)) { f->due = 0; return 0; } /* for good, as a finger that rolled off */
    if (now < f->due) return 0;
    f->due = now + KBD_EVERY;
    f->repeated = 1;
    return 1;
}
static int kbd_wait(const kbd_finger *f, double now, int timeout) {
    if (!f->due) return timeout;
    int left = f->due > now ? (int)ceil(f->due - now) : 0;
    return timeout < 0 || left < timeout ? left : timeout;
}

/* A tap beside the keys closes them. top: the first row of the keys and of what belongs to them; a landing closer than 24 px
 * above it was meant for a key. */
static int kbd_beside(const event *e, int top) { return !gest_moved(e) && e->y >= 0 && e->y < top - GEST_DEAD; }

/* ---- one line of text: s is UTF-8 with a 0 at its end, *cur the cursor's byte place ------------------------------ */

static int kbd_put(char *s, int cap, int *cur, char c) {
    int n = strlen(s);
    if (n + 2 > cap) return 0;
    if (*cur < 0 || *cur > n) return 0;
    memmove(s + *cur + 1, s + *cur, n - *cur + 1);
    s[(*cur)++] = c;
    return 1;
}
/* Moves the cursor by n characters, as far as there are any. */
static void kbd_go(const char *s, int *cur, int n) {
    for (; n > 0 && s[*cur]; n--) do ++*cur; while ((s[*cur] & 0xC0) == 0x80);
    for (; n < 0 && *cur > 0; n++) do --*cur; while (*cur > 0 && (s[*cur] & 0xC0) == 0x80);
}
/* Deletes the whole character before the cursor. */
static int kbd_del(char *s, int *cur) {
    int end = *cur;
    kbd_go(s, cur, -1);
    memmove(s + *cur, s + end, strlen(s + end) + 1);
    return *cur != end;
}

/* Text in pure black or white, which the fast A2 refresh shows exactly. pale: every second dot, for what cannot work now.
 * Returns the x where it ends. */
static int kbd_ink(font *f, int px, int x, int y, const char *t, unsigned char ink, int pale) {
    int base = y + font_ascent(f, px);
    while (*t) {
        const glyph *g = glyph_get(f, px, utf8_next(&t));
        for (int j = 0; j < g->h; j++) {
            int yy = base + g->oy + j;
            if (yy < 0 || yy >= H) continue;
            for (int i = 0; i < g->w; i++) {
                int xx = x + g->ox + i;
                if (g->bm[j * g->w + i] > 110 && xx >= 0 && xx < W && !(pale && (xx + yy) & 1)) fb[yy * PITCH + xx] = ink;
            }
        }
        x += g->adv;
    }
    return x;
}

/* The line in a box, with its cursor always in view. secret: dots, but for the character at byte place clear (-1: none). */
static void kbd_line(rect r, const char *s, int cur, int secret, int clear) {
    static char *vis;
    static size_t vis_cap;
    size_t need = (secret ? (size_t)3 * strlen(s) : strlen(s)) + 1;
    if (need > vis_cap) {
        char *p = realloc(vis, need);
        if (!p) return;
        vis = p, vis_cap = need;
    }
    int n = 0, at = 0, px = r.h * 5 / 8, room = r.w - 2 * 20 - 8;
    for (int i = 0; s[i];) {
        int from = i;
        if (i == cur) at = n;
        kbd_go(s, &i, 1);
        if (secret && from != clear) memcpy(vis + n, "\xE2\x80\xA2", 3), n += 3;
        else memcpy(vis + n, s + from, i - from), n += i - from;
    }
    vis[n] = 0;
    if (!s[cur]) at = n;
    /* Long text: start so far to the right that the cursor stands in the box, with a little of what follows it. */
    const char *from = vis;
    char keep = vis[at];
    vis[at] = 0;
    int w = text_width(&f_ui, px, vis);
    vis[at] = keep;
    int most = at < n && text_width(&f_ui, px, vis) > room ? room * 3 / 4 : room;
    while (w > most && *from) {
        int a = glyph_get(&f_ui, px, utf8_next(&from))->adv;
        if (a) w -= a;
    }
    for (int end = text_width(&f_ui, px, from); n > at && end > room;) { /* what does not fit at the right end stays out */
        do n--; while (n > at + 1 && (vis[n] & 0xC0) == 0x80);
        end -= text_width(&f_ui, px, vis + n), vis[n] = 0;
    }
    fill(r.x, r.y, r.w, r.h, WHITE);
    frame(r.x, r.y, r.w, r.h, 3, BLACK);
    kbd_ink(&f_ui, px, r.x + 20, r.y + (r.h - px) / 2 - 2, from, BLACK, 0);
    fill(r.x + 20 + w, r.y + 10, 4, r.h - 20, BLACK);
}
#endif
