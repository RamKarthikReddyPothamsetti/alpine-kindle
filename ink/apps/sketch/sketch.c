/* sketch.c: what he does in Sketch. After anything that changes something, `changed` and `settle` tell Ink only what looks different. */
#include "sketch.h"
#include <errno.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

static double now_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static const char *from_env(const char *name, const char *usual) { const char *v = getenv(name); return v && *v ? v : usual; }
static box on_page(const sketch *n, box b) { box at = canvas_lies(n); b.x += at.x, b.y += at.y; return box_cut(b, canvas_seen(n)); } /* what he sees of a box of the canvas, as the page counts it */

static int imports(const sketch *n) { return n->importing && n->page == LIST && !n->menu_n; } /* not under a menu: the rows would move away from it */

/* One alarm for all that waits: saving, the line, the end of the fast look, the pictures of the old Sketch. */
static void alarm_set(sketch *n) {
    double t = 0, all[] = {n->save_at, n->line_until, n->film_until, n->pace_at}, now = now_ms();
    for (int i = 0; i < 4; i++) if (all[i] && (!t || all[i] < t)) t = all[i];
    if (imports(n)) t = now;
    ink_timer(n->a, !t ? -1 : t > now ? (int)(t - now) + 1 : 0);
}

/* ---- the page ---- */
static void paper_new(sketch *n, int place) { /* the list is a paper that scrolls; a drawing is not */
    if (n->page == DRAW) { ink_paper(n->a, (box){0, 0, 0, 0}, 0, INK_STAY); return; }
    int most = sketch_rows(n) - sketch_window(n).h;
    if (place != INK_STAY) place = place > most ? most : place < 0 ? 0 : place;
    ink_paper(n->a, sketch_window(n), sketch_rows(n), place);
}
static void page_new(sketch *n, int place) { paper_new(n, place), ink_change(n->a, ink_all(n->a)); }
static void menu_away(sketch *n) {
    if (!n->menu_n) return;
    box b = menu_covers(n);
    n->menu_n = n->asks = 0;
    if (n->page == LIST) ink_over(n->a, (box){0, 0, 0, 0});
    ink_change(n->a, b), alarm_set(n);
}
static void menu_open(sketch *n, box thing, const char *const *name, int count, int row) {
    menu_away(n);
    for (int i = 0; i < count; i++) n->menu_name[i] = name[i];
    n->menu_n = count, n->menu_row = row, n->menu = (kit_menu){.thing = thing, .tool = n->menu_name, .n = count, .w = 380};
    if (n->page == LIST) ink_over(n->a, menu_covers(n));
    ink_change(n->a, menu_covers(n));
}
/* until 0: it stays until line_say(n, "", 0). On a drawing it is a word beside the tools. */
static void line_say(sketch *n, const char *says, double until) {
    int moves = !says[0] != !n->line[0], other = strcmp(says, n->line) != 0;
    n->line_until = says[0] ? until : 0, n->gone[0] = 0;
    if (!other) return;
    snprintf(n->line, sizeof n->line, "%s", says);
    if (n->page == LIST) { if (moves) page_new(n, INK_STAY); else ink_change(n->a, (box){0, TOP, ink_all(n->a).w, LINE_H}); }
    else ink_change(n->a, words_box(n));
    alarm_set(n);
}

/* ---- the list ---- */
static void list_read(sketch *n) {
    n->many = store_list(n->dir, n->item, MOST);
    if (n->many < 0) snprintf(n->line, sizeof n->line, "Your drawings can't be opened.");
}
static void list_show(sketch *n, int place) {
    int wait = spare_back(n);
    n->page = LIST, n->pen = 0, n->film_until = 0, n->menu_n = n->asks = 0, n->line[0] = n->gone[0] = 0, n->line_until = 0;
    ink_over(n->a, (box){0, 0, 0, 0});
    if (wait) snprintf(n->line, sizeof n->line, wait == 1 ? "Storage is full. One drawing hasn't been saved yet." : "Storage is full. %d drawings haven't been saved yet.", wait);
    n->importing = 1;
    ink_pen(n->a, 0), list_read(n), page_new(n, place), alarm_set(n);
}

/* ---- saving ---- */
static int save(sketch *n) { /* 1: every line is safe, on the drive or as a copy on the system's own disk */
    n->save_at = 0;
    if (n->page != DRAW || !n->unsaved) return 1;
    n->time = time(0);
    int why = store_save(&n->st, n->dir, n->file, canvas_dots(n->c), n->time, n->flags);
    if (!why) {
        n->unsaved = 0, n->there = 1, spare_drop(n);
        if (n->line[0] && !n->line_until) line_say(n, "", 0); /* there is room again */
        return 1;
    }
    int kept = spare_copy(n);
    line_say(n, why == ENOSPC ? kept ? "Storage is full. A copy of this drawing is kept." : "Storage is full. Nothing can be saved right now."
                              : kept ? "Saving doesn't work right now. A copy is kept." : "This drawing can't be saved right now.", 0);
    n->save_at = now_ms() + AGAIN_MS;
    return kept;
}
static void changed(sketch *n) { /* two seconds after the last line; and not later than 15 seconds after the first one, however long he draws */
    double now = now_ms();
    if (!n->unsaved) n->unsaved = 1, n->unsaved_since = now;
    n->save_at = now - n->unsaved_since > 15000 ? now + 100 : now + SAVE_MS;
}
static void show_now(sketch *n) { /* Ink is told what was drawn */
    if (!box_empty(n->pending)) ink_change(n->a, n->pending);
    n->pending = (box){0, 0, 0, 0}, n->pace_at = 0, n->flushed = now_ms();
}
static void bar_new(sketch *n) { ink_change(n->a, (box){0, 0, ink_all(n->a).w, BAR}); }
static void settle(sketch *n, box b) { /* the canvas changed here; and the arrows may look different */
    int can = canvas_can(n->c);
    if (!box_empty(b)) {
        n->pending = box_join(n->pending, on_page(n, b));
        if (!n->pen || now_ms() - n->flushed >= PACE_MS) show_now(n); /* the first piece of a line at once; then as often as the display can take it */
        else if (!n->pace_at) n->pace_at = n->flushed + PACE_MS, alarm_set(n);
    }
    if (can != n->could) n->could = can, bar_new(n);
}

/* ---- a drawing ---- */
static void draw_enter(sketch *n) {
    n->list_place = n->page == LIST ? n->a->place : n->list_place;
    n->page = DRAW, n->low = n->menu_n = n->asks = 0, n->pen = n->ignore = 0, n->unsaved = n->kept = 0, n->film_until = 0, n->line[0] = n->gone[0] = 0, n->line_until = 0;
    n->could = canvas_can(n->c);
    ink_pen(n->a, 1), ink_over(n->a, (box){0, 0, 0, 0}), page_new(n, INK_STAY), alarm_set(n);
}
static int draw_open(sketch *n, const char *file) { /* 0: it is not whole, or not there; the list says so */
    store_item it;
    spare_back(n);
    int kept = spare_load(n, file, &it), why = kept ? 0 : store_load(&n->st, n->dir, file, canvas_dots(n->c), &it); /* a copy that still waits for room is newer than the file */
    if (why) {
        line_say(n, why == ENOENT ? "This drawing is gone." : "This drawing can't be opened.", now_ms() + LINE_MS);
        if (n->page == LIST) list_read(n), page_new(n, INK_STAY);
        return 0;
    }
    canvas_fresh(n->c);
    snprintf(n->file, sizeof n->file, "%s", file), n->time = it.time, n->flags = it.flags, n->there = 1;
    draw_enter(n);
    if (kept) n->kept = 1, changed(n), alarm_set(n);
    return 1;
}
static void draw_new(sketch *n) {
    char at[STORE_PATH];
    memset(canvas_dots(n->c), 255, (size_t)CANVAS_W * CANVAS_H), canvas_fresh(n->c);
    n->time = time(0), n->flags = 0, n->there = 0;
    for (int k = 0; k < 1000; k++) {
        snprintf(n->file, sizeof n->file, k ? "drawing-%lld-%d.ink" : "drawing-%lld.ink", n->time, k);
        snprintf(at, sizeof at, "%s/%s", n->dir, n->file);
        if (access(at, F_OK)) break;
    }
    draw_enter(n);
}
static int draw_close(sketch *n) { /* 0: his lines are nowhere safe yet, so he stays */
    if (!save(n)) { alarm_set(n); return 0; }
    n->unsaved = 0, n->kept = 0;
    list_show(n, n->list_place);
    return 1;
}

/* ---- the lines ---- */
static void stroke_end(sketch *n) {
    box b;
    if (!n->pen) return;
    canvas_end(n->c, (float)n->last_x, (float)n->last_y, &b), n->pen = 0;
    n->film_until = now_ms() + FILM_MS;
    settle(n, b), changed(n), alarm_set(n);
}
static int thumb(const sketch *n, int x) { return x < EDGE || x >= ink_all(n->a).w - EDGE; }
static void tapped(ink_app *a, int x, int y, int row);
static void other(ink_app *a, const wire *m) {
    sketch *n = a->me;
    box b, at = canvas_lies(n);
    if (n->page != DRAW) return;
    n->last_x = m->at.x - at.x, n->last_y = m->at.y - at.y;
    if (m->kind == WIRE_DRAG_BEGIN) n->down_x = m->at.x - m->at.w, n->down_y = m->at.y - m->at.h;
    /* A finger that moved a little on something that is not canvas, or while a menu is open, is a tap: with so small a dead zone (ink_pen) a finger that presses a button moves. */
    if (n->menu_n || (n->ignore && m->kind != WIRE_DRAG_BEGIN)) {
        if (m->kind == WIRE_DRAG_END && hypot(m->at.w, m->at.h) < TAP_DOTS) tapped(a, n->down_x, n->down_y, -1);
        if (m->kind == WIRE_DRAG_END || m->kind == WIRE_CANCEL) n->ignore = 0;
        return;
    }
    if (m->kind == WIRE_DRAG_BEGIN) {
        n->ignore = !box_has(canvas_seen(n), n->down_x, n->down_y) || thumb(n, n->down_x);
        if (n->ignore) return;
        canvas_begin(n->c, n->tool, (float)(n->down_x - at.x), (float)(n->down_y - at.y), &b), n->pen = 1, n->film_until = now_ms() + 3600e3;
        settle(n, b), canvas_to(n->c, (float)n->last_x, (float)n->last_y, &b), settle(n, b);
    } else if (m->kind == WIRE_DRAG && n->pen) canvas_to(n->c, (float)n->last_x, (float)n->last_y, &b), settle(n, b);
    else if (m->kind == WIRE_DRAG_END) stroke_end(n);
    else if (m->kind == WIRE_CANCEL && n->pen) { canvas_cancel(n->c, &b), n->pen = 0, n->film_until = now_ms() + FILM_MS, settle(n, b), alarm_set(n); }
}
static void other_end(sketch *n) { n->low = !n->low, ink_change(n->a, ink_all(n->a)); }
static void step(sketch *n, int redo) { /* one line back or forward */
    box b;
    if (!(redo ? canvas_redo(n->c, &b) : canvas_undo(n->c, &b))) return;
    if (box_empty(on_page(n, b))) other_end(n); /* it was at the end that he does not see now */
    settle(n, b), changed(n), alarm_set(n);
}
static void settings_save(sketch *n) {
    char text[64];
    snprintf(text, sizeof text, "tool %d\nsquares %d\n", n->tool, n->squares);
    mkdir(n->own, 0755), store_put(&n->st, n->own, "settings", text, strlen(text));
}

/* ---- menus and what they do ---- */
static void share_row(sketch *n, int i) {
    if (store_load(&n->st, n->dir, n->item[i].file, n->scratch, 0) || !share_picture(n, n->scratch, n->item[i].time)) line_say(n, "This drawing can't be shared right now.", now_ms() + LINE_MS), alarm_set(n);
}
static void remove_row(sketch *n, int i) {
    char name[STORE_NAME];
    snprintf(name, sizeof name, "%s", n->item[i].file);
    int gone = trash_put(n->trash, n->dir, (const char *const[]){name}, 1);
    list_read(n), page_new(n, INK_STAY);
    if (gone) line_say(n, "Drawing removed.", now_ms() + UNDO_MS), snprintf(n->gone, sizeof n->gone, "%s", name);
    else line_say(n, "The drawing couldn't be removed. It's still here.", now_ms() + LINE_MS);
    alarm_set(n);
}
static void menu_item(sketch *n, int which) {
    int row = n->menu_row;
    box b = menu_covers(n);
    if (row >= 0 && which) { n->asks = 1, ink_over(n->a, menu_covers(n)), ink_change(n->a, box_join(b, menu_covers(n))); return; }
    menu_away(n);
    if (row >= 0) { share_row(n, row); return; }
    if (which == ITEM_CLEAR) canvas_wipe(n->c, &b), settle(n, b), changed(n), alarm_set(n);
    else if (which == ITEM_SHARE) { save(n); if (!share_picture(n, canvas_dots(n->c), n->time)) line_say(n, "This drawing can't be shared right now.", now_ms() + LINE_MS), alarm_set(n); }
    else n->squares = !n->squares, settings_save(n), ink_change(n->a, canvas_seen(n));
}
static void bar_tap(sketch *n, int part) {
    static const char *const more[] = {"Clear", "Share", ""};
    if (part >= BAR_FINE && part <= BAR_ERASER) { n->tool = part - BAR_FINE, settings_save(n), bar_new(n); }
    else if (part == BAR_UNDO || part == BAR_REDO) step(n, part == BAR_REDO);
    else if (part == BAR_END) other_end(n);
    else if (part == BAR_MORE) {
        const char *items[3] = {more[0], more[1], n->squares ? "Hide squares" : "Show squares"};
        menu_open(n, bar_box(n, BAR_MORE), items, 3, -1);
    }
}

/* ---- fingers ---- */
static void tapped(ink_app *a, int x, int y, int row) {
    sketch *n = a->me;
    box dark, b, e, at = canvas_lies(n);
    int which, hit = sketch_hit(n, x, y, row, &dark, &which);
    if (n->asks) { int i = n->menu_row; menu_away(n); if (hit == HIT_YES) remove_row(n, i); return; }
    if (n->menu_n) { if (hit == HIT_MENU) menu_item(n, which); else menu_away(n); return; }
    if (n->line_until && hit != HIT_UNDO_REMOVE) line_say(n, "", 0);
    switch (hit) {
    case HIT_BACK: if (n->page == DRAW) draw_close(n); else ink_leave(a); break;
    case HIT_NEW: draw_new(n); break;
    case HIT_ROW: draw_open(n, n->item[which].file); break;
    case HIT_UNDO_REMOVE:
        if (trash_back(n, n->gone, n->scratch, (size_t)CANVAS_W * CANVAS_H)) line_say(n, "", 0), list_read(n), page_new(n, INK_STAY);
        else line_say(n, "The drawing couldn't be put back. Files can find it in the trash.", now_ms() + LINE_MS);
        break;
    case HIT_BAR: bar_tap(n, which); break;
    case HIT_CANVAS: /* a dot */
        if (thumb(n, x)) break;
        x -= at.x, y -= at.y;
        canvas_begin(n->c, n->tool, (float)x, (float)y, &b), canvas_end(n->c, (float)x, (float)y, &e);
        settle(n, box_join(b, e)), changed(n), alarm_set(n);
        break;
    default: break;
    }
}
static box thing(ink_app *a, int x, int y, int row) { box dark; int which; sketch_hit(a->me, x, y, row, &dark, &which); return dark; }
static void held(ink_app *a, int x, int y, int row) {
    sketch *n = a->me;
    box dark;
    int which;
    if (n->page != LIST || n->menu_n || sketch_hit(n, x, y, row, &dark, &which) != HIT_ROW) return;
    box at = row_box(n, which);
    at = (box){at.x - 9, at.y - 9 + sketch_window(n).y - a->place, at.w + 18, at.h + 18}; /* its frame belongs to it */
    menu_open(n, at, (const char *const[]){"Share", "Delete"}, 2, which);
}
static int back(ink_app *a) { /* one thing at a time, the last one first */
    sketch *n = a->me;
    if (n->menu_n) menu_away(n);
    else if (n->page == DRAW) draw_close(n);
    else return 0;
    return 1;
}
static void typed(ink_app *a, int what, int count, int dx, int dy, const char *s) { /* only the computer's keyboard: Undo and Redo */
    sketch *n = a->me;
    (void)count, (void)dx, (void)dy;
    if (n->page != DRAW || n->pen || n->menu_n || what != TYPED_KEY) return;
    if (!strcmp(s, "Cmd+z")) step(n, 0);
    else if (!strcmp(s, "Cmd+Shift+z") || !strcmp(s, "Shift+Cmd+z")) step(n, 1);
}

/* ---- coming and going ---- */
/* "draw FILE": the file last. The row he sees first in the list is kept by app.c. */
static void hide(ink_app *a, char place[WIRE_TEXT]) {
    sketch *n = a->me;
    menu_away(n);
    stroke_end(n);
    if (n->page == DRAW) save(n), alarm_set(n);
    if (n->page == DRAW && (n->there || n->unsaved)) snprintf(place, WIRE_TEXT, "draw %s", n->file);
    else snprintf(place, WIRE_TEXT, "list");
}
static void show(ink_app *a, const char *place, int kind) {
    sketch *n = a->me;
    char file[STORE_NAME];
    ink_can_turn(a, 1);
    int turns = n->turned != a->turned;
    n->turned = a->turned;
    if (kind != WIRE_NEW) { /* he is back, or it is dark now, or he has turned it */
        if (n->page == LIST) list_show(n, INK_STAY);
        else if (turns) stroke_end(n), menu_away(n); /* the menu lay beside a button that is elsewhere now */
        return;
    }
    char text[200];
    long got = store_get(n->own_settings, text, sizeof text - 1);
    if (got > 0) sscanf(text, "tool %d squares %d", &n->tool, &n->squares);
    n->tool = n->tool < 0 || n->tool >= TOOLS ? TOOL_PEN : n->tool, n->squares = n->squares != 0;
    if (!strncmp(place, "draw ", 5) && !strchr(place + 5, '/') && snprintf(file, sizeof file, "%s", place + 5) < (int)sizeof file) {
        n->list_place = a->place;
        if (draw_open(n, file)) return;
    }
    list_show(n, a->place);
}
static void timer(ink_app *a) {
    sketch *n = a->me;
    double now = now_ms();
    if (n->film_until && now >= n->film_until && !n->pen) n->film_until = 0; /* nothing to repaint: the next picture only is no longer fast */
    if (n->pace_at && now >= n->pace_at) show_now(n);
    if (n->line_until && now >= n->line_until) line_say(n, "", 0);
    if (n->save_at && now >= n->save_at) { if (n->pen) n->save_at = now + 200; else save(n); } /* never while the finger draws */
    if (imports(n)) {
        char made[STORE_NAME];
        int r = store_import(&n->st, n->dir, n->own, n->scratch, made);
        if (r > 0) list_read(n), page_new(n, INK_STAY);
        else n->importing = 0;
        if (r < 0) line_say(n, "Storage is full. Your earlier drawings can't be copied yet.", now + LINE_MS);
    }
    alarm_set(n);
}
static void quit(ink_app *a) { sketch *n = a->me; stroke_end(n), save(n); }

int sketch_start(sketch *n, ink_app *a) { /* 0: no memory */
    n->a = a, n->tool = TOOL_PEN, n->squares = 1;
    snprintf(n->dir, sizeof n->dir, "%s", from_env("INK_SKETCHES", "/mnt/us/sketches"));
    snprintf(n->own, sizeof n->own, "%s", from_env("INK_SKETCH_OWN", "/root/chalk/sketch-own"));
    snprintf(n->trash, sizeof n->trash, "%s", from_env("INK_TRASH", "/mnt/us/.trash"));
    snprintf(n->own_settings, sizeof n->own_settings, "%s/settings", n->own);
    n->st = (store){.room = STORE_WORK};
    n->c = canvas_open(), n->st.work = malloc(STORE_WORK), n->scratch = malloc((size_t)CANVAS_W * CANVAS_H);
    mkdir(n->dir, 0755), mkdir(n->own, 0755);
    return n->c && n->st.work && n->scratch;
}
const ink_calls sketch_calls = {.show = show, .draw = sketch_draw, .strip = sketch_strip, .thing = thing, .tapped = tapped, .held = held, .back = back, .typed = typed, .other = other, .hide = hide, .quit = quit, .timer = timer};
#ifndef SKETCH_NO_MAIN
int main(void) {
    static ink_app a;
    static sketch n;
    return sketch_start(&n, &a) ? ink_run(&a, &sketch_calls, &n) : 1;
}
#endif
