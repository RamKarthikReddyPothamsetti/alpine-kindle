/* says.c: what the computer says (companion/SPEC.md, 2), and when it says nothing any more. */
#include "web.h"
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* The text after "word ", or 0 when the line begins with another word. */
static const char *after(const char *s, const char *word) { size_t n = strlen(word); return strncmp(s, word, n) ? 0 : s[n] == ' ' ? s + n + 1 : s[n] ? 0 : s + n; }
static int numbers(const char *s, int *v, int n) { for (int i = 0; i < n; i++) if ((v[i] = link_number(&s)) < 0) return 0; return !*s; }
static void put(char *to, int room, const char *s) { /* never half a letter at the end */
    int n = (int)strlen(s);
    if (n >= room) for (n = room - 1; n && (s[n] & 0xC0) == 0x80;) n--;
    memcpy(to, s, (size_t)n), to[n] = 0;
}

static void state(web *w, const char *s) {
    static const struct { const char *word; size_t at; } is[] = {{"back=", offsetof(web, back)}, {"forward=", offsetof(web, forward)}, {"canread=", offsetof(web, canread)}, {"video=", offsetof(web, video)}, {"loading=", offsetof(web, loading)}};
    int zoom = w->zoom25, scale = w->scale, v;
    for (; *s; s += strcspn(s, " "), s += *s == ' ') {
        for (size_t i = 0; i < sizeof is / sizeof *is; i++) if (!strncmp(s, is[i].word, strlen(is[i].word))) *(int *)((char *)w + is[i].at) = s[strlen(is[i].word)] == '1';
        if (!strncmp(s, "zoom=", 5)) w->zoom25 = !strncmp(s + 5, "2.5", 3);
        if (sscanf(s, "scale=%d", &v) == 1 && v >= 100 && v <= 500) w->scale = v;
    }
    if (zoom != w->zoom25 || (scale > 100) != (w->scale > 100)) { /* other letters, other places: no row of before fits */
        page_forget(w), w->at = (place){.v = w->at.v}, w->moving = 0;
        if (w->laid.h) page_lay(w, 0, 1);
    }
    if (w->bar) ink_change(w->a, (box){0, 0, WIRE_W, BAR_H});
}
/* `at D F [E]`: the page has gone so far with his finger, in the picture that follows (F 1) or in the one that is here. `at end F`: the same after the lift. */
static void at(web *w, const char *t) {
    int d = 0, f = 0, a = 0, end = !strncmp(t, "end ", 4);
    if (end ? sscanf(t + 4, "%d", &f) != 1 : sscanf(t, "%d %d %d", &d, &f, &a) < 2) return;
    if (abs(d) > 20000 || abs(a) > 20000) return;
    w->drag.next_d = d, w->drag.next_a = a, w->drag.ends = end, w->drag.came = !end;
    if (f) return;
    if (end) w->drag.on = w->drag.ends = 0, w->pinch = 0;
    else w->drag.base_d = d, w->drag.base_a = a, w->drag.waits = w->drag.came = 0;
    ink_change(w->a, ink_all(w->a));
}
static void field(web *w, const char *t) {
    static const struct { const char *name; int kind; } kinds[] = {{"password", INK_PASSWORD}, {"url", INK_ADDRESS}, {"email", INK_ADDRESS}, {"number", INK_ADDRESS}};
    if (!strcmp(t, "0")) { w->focus_news = -1; return; }
    if (!(t = after(t, "1"))) return;
    w->focus_news = 1, w->focus_kind = INK_PROSE;
    for (size_t i = 0; i < sizeof kinds / sizeof *kinds; i++) if (!strcmp(t, kinds[i].name)) w->focus_kind = kinds[i].kind;
}
static void cursor(web *w, const char *t) {
    caret c = {0};
    int got = sscanf(t, "%d %d %d %d %d %d %d", &c.n, &c.x, &c.y, &c.h, &c.l, &c.r, &c.px);
    c.ok = got == 7 && c.x >= 0 && c.x < VIEW_W && abs(c.y) < 20000 && c.h >= 8 && c.h <= 400 && c.r > c.l && c.r <= VIEW_W + 40 && c.px >= 10 && c.px <= 100;
    if (got >= 1 && c.n >= 0) w->spot_new = c, w->spot_came = 1;
}
/* The cursor belongs to the picture that is here now. */
static void cursor_came(web *w) {
    int i = 0;
    if (!w->spot_came) return;
    w->spot = w->spot_new, w->spot_came = 0;
    while (i < w->dues && w->due[i].n <= w->spot.n) i++;
    memmove(w->due, w->due + i, (size_t)(w->dues -= i) * sizeof *w->due);
    if (w->keys == KEYS_FIELD && w->spot.ok) page_reveal(w, w->spot.y + page_place(w), w->spot.h);
    echo_new(w);
}
/* `marked X Y W H ...`: a box for each line of the words he chose. In rows of the page they stay right when it moves. */
static void marked(web *w, const char *t) {
    int v[4], n = 0, row = page_place(w);
    w->sel.asks = 0;
    if (w->sel.is != SEL_HOLDS) return;
    if (strcmp(t, "same")) {
        for (int i = 0; i < w->sel.boxes; i++) page_change(w, w->sel.box[i]);
        for (; *t && n < BOXES; n++) {
            for (int i = 0; i < 4; i++) if ((v[i] = link_number(&t)) < 0) return;
            w->sel.box[n] = box_cut((box){v[0], v[1], v[2], v[3]}, (box){0, 0, VIEW_W, VIEW_H}), w->sel.box[n].y += row;
            page_change(w, w->sel.box[n]);
        }
        w->sel.boxes = n, w->sel.link[0] = 0;
    }
    menu_open(w);
}
static void linked(web *w, const char *t) {
    int v[4];
    w->sel.asks = 0;
    if (w->sel.is != SEL_HOLDS) return;
    for (int i = 0; i < 4; i++) if ((v[i] = link_number(&t)) < 0) return;
    w->sel.box[0] = box_cut((box){v[0], v[1], v[2], v[3]}, (box){0, 0, VIEW_W, VIEW_H}), w->sel.box[0].y += page_place(w), w->sel.boxes = 1;
    snprintf(w->sel.link, sizeof w->sel.link, "%s", t), page_change(w, w->sel.box[0]), menu_open(w);
}
static void quote(web *w, const char *t) { /* the words he chose, and what stands around them; \n is written \\n, and \ is \\ */
    static const char *const part[] = {"words", "before", "after"};
    if (!strcmp(t, "end")) { w->quote.here = 1, act(w); return; }
    for (int i = 0; i < 3; i++) {
        const char *s = after(t, part[i]);
        if (!s) continue;
        char *to = w->quote.text[i];
        int n = w->quote.n[i], k = (int)strlen(s);
        if (n + k >= WORDS_MOST) k = WORDS_MOST - 1 - n;
        memcpy(to + n, s, (size_t)k), to[w->quote.n[i] = n + k] = 0;
    }
}

static void says(web *w, const char *s) {
    const char *t;
    int v[5], n;
    if (w->l.state == LINK_HELLO) {
        if (!strcmp(s, "ok")) w->l.state = LINK_ON, link_send(&w->l, "look\n"), w->looked = now_ms();
        else if ((t = after(s, "no"))) put(w->reason, sizeof w->reason, t), w->l.broken = 1;
        return;
    }
    if ((t = after(s, "state"))) state(w, t);
    else if (!strcmp(s, "leave")) ink_leave(w->a);
    else if ((t = after(s, "at"))) at(w, t);
    else if ((t = after(s, "mark"))) { /* what lies under his finger: Ink turns it dark */
        if (!numbers(t, v, 4) || w->shows != PAGE || v[0] > VIEW_W - v[2] || v[1] > VIEW_H - v[3]) return;
        box b = {v[0], v[1] + page_place(w) - page_first(w), v[2], v[3]};
        ink_pressed(w->a, box_cut(b, (box){0, page_top(w), VIEW_W, page_low(w) - page_top(w)}), 0);
    }
    else if ((t = after(s, "marked"))) marked(w, t);
    else if ((t = after(s, "link"))) linked(w, t);
    else if ((t = after(s, "quote"))) quote(w, t);
    else if ((t = after(s, "url"))) { put(w->url, sizeof w->url, t); if (w->bar) ink_change(w->a, (box){0, 0, WIRE_W, BAR_H}); }
    else if ((t = after(s, "title"))) put(w->title, sizeof w->title, t);
    else if ((t = after(s, "caret"))) cursor(w, t);
    else if ((t = after(s, "still"))) { if (numbers(t, v, 2) && v[0] <= VIEW_H && v[1] <= VIEW_H) w->stand_t = v[0], w->stand_b = v[1]; }
    else if ((t = after(s, "place"))) { if (numbers(t, v, 5) && v[3] + v[4] < VIEW_H) w->next = (place){v[0], v[1], v[2], v[3], v[4]}, w->next_is = 1; }
    else if ((t = after(s, "ahead"))) { if (numbers(t, v, 2)) w->from_v = v[0], w->from_row = v[1], w->l.rows_come = 1; }
    else if ((t = after(s, "say"))) note(w, t, strcmp(t, "Copied") ? NOTE : SHORT_NOTE);
    else if ((t = after(s, "field"))) field(w, t);
    else if ((t = after(s, "film"))) note(w, "Films can't be played here yet.", NOTE);
    else if ((t = after(s, "saved")) && (n = (int)strlen(t)) && n < NAME && *t != '.' && !strchr(t, '/')) {
        char line[NAME + 32] = "Saved in Books: ";
        shelf_add(w, t), shelf_title(t, line + 16, NAME), note(w, line, NOTE);
    }
}
/* From one field to the next the keyboard stays open: so only when all that was said is known. */
static void focus(web *w) {
    int news = w->focus_news;
    w->focus_news = 0;
    if (!news) return;
    w->focus = news > 0;
    if (w->keys == KEYS_ADDRESS) return; /* never over an address he is typing */
    if (w->focus) keys_open(w, KEYS_FIELD); else if (w->keys) keys_away(w); /* without `blur`: that might hit the next field */
}

void web_hears(web *w) {
    if (w->l.state == LINK_CONNECTING) {
        struct pollfd p = {w->l.fd, POLLOUT, 0};
        if (poll(&p, 1, 0) <= 0) return;
        link_opened(&w->l);
        if (w->l.broken) { w->reason[0] = 0, web_lost(w, 0); return; }
    }
    link_flush(&w->l);
    if (link_read(&w->l)) { w->heard = now_ms(); if (w->l.state == LINK_ON) w->looked = w->asked = 0; }
    for (int got; (got = link_next(&w->l));) {
        if (got == LINK_A_LINE) says(w, w->l.line);
        else if (!w->l.pic.n) page_rows_came(w, w->from_v, w->from_row);
        else page_picture(w), cursor_came(w);
    }
    if (w->l.broken) { web_lost(w, 1); return; }
    if (link_half(&w->l)) return; /* a place or a cursor may belong to the picture that is on its way */
    if (w->next_is) page_place_came(w);
    cursor_came(w), focus(w);
}
void web_try(web *w) {
    w->last_try = w->looked = now_ms(), w->next_try = w->last_try + RETRY, w->asked = 0;
    w->told = w->at.p, w->waits = -1, w->spot = (caret){0}, w->keys_sent = w->dues = w->owes = w->next_is = 0; /* a new line counts from the start */
    if (w->l.state) ink_watch(w->a, w->l.fd, 0);
    link_open(&w->l);
    if (w->l.state) ink_watch(w->a, w->l.fd, 1), web_hears(w);
}
/* The line has ended. Often the computer's side was only started again: then the page stays. again 0: it was refused. */
void web_lost(web *w, int again) {
    if (w->l.state) ink_watch(w->a, w->l.fd, 0);
    link_close(&w->l);
    w->focus = w->focus_news = w->asked = w->looked = w->drag.on = w->drag.ends = w->pinch = 0;
    if (w->keys == KEYS_FIELD) keys_away(w);
    if (!w->a->visible) return;
    if (again && now_ms() - w->last_try >= RETRY) web_try(w);
    if (!w->l.state) offline(w);
}
