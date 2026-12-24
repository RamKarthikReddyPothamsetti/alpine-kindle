/* field.c: typing into a field of the page. Every key goes to the computer at once, with a number; the page takes it, and FIELD says up to which number what it shows is right. Until those rows are here, what
 * he typed is drawn on them by us (`echo`): the difference between the field as its rows show it (`seen`) and as it will stand (`line`: the last truth, and after it all that is still under way, `op`). */
#include "web.h"
#include <stdio.h>
#include <string.h>

enum { UNDER_WAY = 40, PIECE = 400 };               /* TYPE messages without an answer, when he pastes; bytes in one */
int whole_text(const char *s, int n, int most) { int k = most; if (n <= most) return n; while (k && (s[k] & 0xC0) == 0x80) k--; return k ? k : most; }
static int secret(const web *w) { return w->seen.kind == 5 || (w->comes && w->coming.kind == 5); }

/* ---- what is under way ---- */

static void apply(web *w, int back, int step, const char *s) { if (step) text_step(&w->line, step, 0); else text_swap(&w->line, 0, back, s, (int)strlen(s)); }
static void unknown(web *w) { w->blind = w->sent, w->ops = 0, text_set(&w->line, "", 0); } /* only the page can tell what this one does */
static void under_way(web *w, int back, int step, const char *s, int n) {
    do {
        int k = whole_text(s, n, (int)sizeof w->op[0].s - 1), i = w->ops;
        if (i == (int)(sizeof w->op / sizeof *w->op)) { unknown(w); return; }
        w->op[i].n = w->sent, w->op[i].back = back, w->op[i].step = step, memcpy(w->op[i].s, s, (size_t)k), w->op[i].s[k] = 0, w->ops++;
        apply(w, back, step, w->op[i].s), s += k, n -= k, back = 0;
    } while (n > 0);
}
static void type(web *w, const char *s, int n) {
    for (int k; n > 0; s += k, n -= k) k = whole_text(s, n, PIECE), tell(w, SAY_TYPE, "%d %.*s", ++w->sent, k, s), under_way(w, 0, 0, s, k);
}
static void key(web *w, const char *name) { tell(w, SAY_KEY, "%d %s", ++w->sent, name); }
static void paste_on(web *w) { /* no more at once than the line can hold */
    while (w->paste_n > 0 && w->sent - w->had < UNDER_WAY) { int k = whole_text(w->clip.text + w->paste_at, w->paste_n, PIECE); type(w, w->clip.text + w->paste_at, k), w->paste_at += k, w->paste_n -= k; }
}
void field_paste(web *w) { if (deed(w)) w->paste_at = 0, w->paste_n = w->clip.n, paste_on(w), echo_new(w); }
void field_typed(web *w, int what, int n, int dx, int dy, const char *s) {
    if (!deed(w)) return;
    w->paste_n = 0;
    switch (what) {
    case TYPED_NONE: case TYPED_TEXT: type(w, s, (int)strlen(s)); break;
    case TYPED_DELETE: for (n = n > 0 ? n : 1; n > 0; n--) key(w, "Backspace"), under_way(w, 1, 0, "", 0); break;
    case TYPED_REPLACE: tell(w, SAY_REPLACE, "%d %d %s", ++w->sent, n, s), under_way(w, n, 0, s, (int)strlen(s)); break;
    case TYPED_ENTER: key(w, "Enter"), unknown(w); break;
    case TYPED_MOVE: tell(w, SAY_MOVE, "%d %d %d", ++w->sent, dx, dy); if (dy) unknown(w); else if (dx) under_way(w, 0, dx, "", 0); break;
    case TYPED_KEY:
        if (!strcmp(s, "Esc")) { tell(w, SAY_DO, "%d", TO_BLUR), keys_away(w); return; }
        if (!strcmp(s, "Cmd+v")) { field_paste(w); return; }
        key(w, s), unknown(w); break;
    default: return;
    }
    if (w->keys == KEYS_FIELD) keys_tell(w);
    echo_new(w);
}

/* ---- what the page has made of it ---- */

static void truth(web *w, const field *f) {
    text_set(&w->line, "", 0);
    if (w->blind > w->had || !f->kind || f->kind == 5) return;
    text_put(&w->line, 0, f->before, (int)strlen(f->before)), text_put(&w->line, 0, f->after, (int)strlen(f->after)), text_place(&w->line, (int)strlen(f->before));
    for (int i = 0; i < w->ops; i++) apply(w, w->op[i].back, w->op[i].step, w->op[i].s);
}
/* tapped: he has tapped it, so the keyboard opens. upto: this is right up to that message of ours. */
void field_new(web *w, const field *f, int tapped, int upto) {
    const field *was = w->comes ? &w->coming : &w->seen;
    const int same = f->kind && was->kind == f->kind && was->box.where == f->box.where && !box_empty(box_cut(was->box.b, f->box.b)), kind = f->kind < 3 ? INK_PROSE : f->kind == 5 ? INK_PASSWORD : INK_ADDRESS;
    if (upto > w->sent || upto < w->had) w->sent = upto; /* it has counted on from before we were started, or we from before it was */
    w->had = upto;
    int left = 0;
    for (int i = 0; i < w->ops; i++) if (w->op[i].n > upto) w->op[left++] = w->op[i];
    w->ops = left;
    if (!same || f->kind == 5) w->ops = 0;
    if (!same) w->blind = 0, w->paste_n = 0;
    truth(w, f);
    if (same && (w->comes || !box_empty(w->echo.wipe.b))) w->coming = *f, w->comes = w->comes ? w->comes : now_ms() + ECHO;
    else w->seen = *f, w->comes = 0;
    if (!f->kind) { if (w->keys == KEYS_FIELD) keys_away(w); }
    else if (w->keys == KEYS_FIELD ? w->kind != kind : tapped && !w->keys) w->kind = kind, keys_open(w, KEYS_FIELD);
    else if (w->keys == KEYS_FIELD) keys_tell(w), page_reveal(w);
    paste_on(w), echo_new(w);
}
void field_gone(web *w) { const field none = {0}; field_new(w, &none, 0, w->sent); }
void field_lands(web *w) { if (w->comes) w->seen = w->coming, w->comes = 0, echo_new(w); }

/* ---- our own letters ---- */

static int is_black(const web *w, spot s) { /* letters of a dark field are white */
    int black = 0, all = 0;
    const layer *l = 0;
    for (int i = 0; i < w->s.layers; i++) if (w->s.layer[i].number == s.where) l = &w->s.layer[i];
    for (int y = s.b.y; y < s.b.y + s.b.h; y++) {
        const uint8_t *row = s.where ? l ? layer_row(&w->s, l, y) : 0 : store_row(&w->s, y);
        for (int i = s.b.x / 8 - 1, wide = l ? layer_bytes(l) : w->s.bytes; row && i < s.b.x / 8 + 5; i++) if (i >= 0 && i < wide) black += __builtin_popcount(row[i]), all += 8;
    }
    return all ? black * 2 > all : w->a->dark;
}
void echo_new(web *w) {
    const field *f = &w->seen;
    const spot c = f->cursor;
    char now[sizeof w->typed], after[sizeof f->after];
    echo e;
    memset(&e, 0, sizeof e);
    if (f->kind && c.b.h && w->shows == PAGE) {
        int same = 0;
        text_read(&w->line, 0, w->line.cur, now, sizeof now);
        text_read(&w->line, w->line.cur, w->line.len, after, sizeof after);
        if (w->blind > w->had || secret(w)) snprintf(now, sizeof now, "%s", f->before), snprintf(after, sizeof after, "%s", f->after);
        while (now[same] && now[same] == f->before[same]) same++;
        while (same && ((now[same] & 0xC0) == 0x80 || (f->before[same] & 0xC0) == 0x80)) same--;
        const char *gone = f->before + same, *new = now + same;
        if (strchr(gone, '\n') || strchr(new, '\n')) { if (w->comes) return; gone = new = ""; } /* where another line begins only the page knows */
        const int px = c.b.h, back = kit_width(KIT_PLAIN, px, gone), moves = strlen(now) + strlen(after) == strlen(f->before) + strlen(f->after) && (*gone ? !strncmp(after, gone, strlen(gone)) : !strncmp(f->after, new, strlen(new)));
        const int left = f->box.b.w > 40 ? f->box.b.x : 0, right = f->box.b.w > 40 ? f->box.b.x + f->box.b.w - 4 : w->s.wide;
        int x = c.b.x - back, wide = kit_width(KIT_PLAIN, px, new);
        e.cursor = (spot){c.where, {x + (moves ? wide : 0), c.b.y, 3, c.b.h}}, e.px = px;
        if (!moves && (*gone || *new)) {
            while (*new && wide > right - left - 8) { do new++; while ((*new & 0xC0) == 0x80); wide = kit_width(KIT_PLAIN, px, new); }
            if (x + wide + 8 > right) x = right - wide - 8;
            if (x < left) x = left;
            e.x = x, e.black = is_black(w, c), snprintf(e.s, sizeof e.s, "%s", new);
            e.wipe = (spot){c.where, {x - (x > 0), c.b.y, (wide > back ? wide : back) + 7, c.b.h}}, e.cursor.b.x = x + wide + 1;
        } else e.black = is_black(w, c);
    }
    if (w->blind > w->had && !box_empty(w->echo.wipe.b) && f->kind) return; /* what he typed before that stays until the page has all of it */
    if (!memcmp(&e, &w->echo, sizeof e)) return;
    page_change(w, w->echo.wipe), page_change(w, w->echo.cursor), w->echo = e, page_change(w, e.wipe), page_change(w, e.cursor);
}
void echo_draw(const web *w, paper *p, int where, int gx, int gy) { /* the corner of the page, or of the layer, lies at gx, gy */
    const uint8_t ink = w->echo.black ? 255 : 0;
    paper q = *p;
    box b = w->echo.wipe.b, c = w->echo.cursor.b;
    b.x += gx, b.y += gy, c.x += gx, c.y += gy, q.clip = box_cut(p->clip, b);
    if (w->echo.wipe.where == where && !box_empty(q.clip)) kit_fill(&q, b, 255 - ink), kit_text(&q, KIT_PLAIN, w->echo.px, w->echo.x + gx, b.y, w->echo.s, ink);
    if (w->echo.cursor.where == where && c.h) kit_fill(p, c, ink);
}
