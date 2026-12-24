/* notes.c: what he does in Notes. After anything that changes something, settle() finds out what looks different and tells Ink only that. */
#include "notes.h"
#include "outside.h"
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

static double now_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static const char *from_env(const char *name, const char *usual) { const char *v = getenv(name); return v && *v ? v : usual; }
static text *text_of(notes *n, int body) { return body ? &n->body : &n->title; }
static void old_news(notes *n) { int a, b, c; text_news(&n->title, &a, &b, &c), text_news(&n->body, &a, &b, &c); } /* the whole paper is painted anyway */

/* One alarm for all that waits: saving, the short word, the line. */
static void alarm_set(notes *n) {
    double t = 0, all[] = {n->save_at, n->word_until, n->line_until}, now = now_ms();
    for (int i = 0; i < 3; i++) if (all[i] && (!t || all[i] < t)) t = all[i];
    ink_timer(n->a, !t ? -1 : t > now ? (int)(t - now) + 1 : 0);
}

/* ---- the paper ---- */

static void paper_new(notes *n, int place) { /* all of it, in its window */
    n->rows = notes_rows(n), n->title_rows = text_rows(&n->title);
    box c = n->page == NOTE ? cursor_box(n) : (box){0, 0, 0, 0};
    n->cur_from = c.y, n->cur_to = c.y + c.h;
    int most = n->rows - notes_window(n).h;
    place = place == INK_STAY ? n->a->place : place;
    place = place > most ? most : place < 0 ? 0 : place;
    ink_paper(n->a, notes_window(n), n->rows, place);
}
static void page_new(notes *n, int place) { paper_new(n, place), ink_change(n->a, ink_all(n->a)); }
static void row_new(notes *n, int i) { if (i >= 0) { box b = row_box(n, i); ink_rows(n->a, b.y, b.y + b.h); } }
static void swipe_away(notes *n) { int i = n->swiped; n->swiped = -1, row_new(n, i); }
static void ask(notes *n, box thing, int row) { n->asks = 1, n->ask_at = thing, n->ask_row = row, ink_over(n->a, ask_box(n)); }
static void ask_over(notes *n) {
    n->asks = 0, ink_over(n->a, (box){0, 0, 0, 0});
    if (n->swiped >= 0) swipe_away(n);
}
/* until 0: it stays until line_say(n, "", 0) */
static void line_say(notes *n, const char *says, double until) {
    int moves = !says[0] != !n->line[0], other = strcmp(says, n->line) != 0;
    n->line_until = says[0] ? until : 0;
    if (!other) return;
    snprintf(n->line, sizeof n->line, "%s", says);
    if (moves) page_new(n, INK_STAY); else ink_change(n->a, (box){0, TOP, ink_all(n->a).w, LINE_H});
}
static void word_away(notes *n) { if (n->word[0]) n->word[0] = 0, n->word_until = 0, ink_rows(n->a, n->word_at.y - 4, n->word_at.y + n->word_at.h + 4); }
static void word_say(notes *n, const char *says, box where) { /* beside what he did; it goes by itself */
    word_away(n);
    snprintf(n->word, sizeof n->word, "%s", says);
    n->word_at = where, n->word_until = now_ms() + WORD_MS, ink_rows(n->a, where.y - 4, where.y + where.h + 4), alarm_set(n);
}

/* ---- the list ---- */

static void list_read(notes *n) {
    int had = n->choosing ? n->many : 0;
    for (int i = 0; i < had; i++) n->was[i] = n->chosen[i], memcpy(n->was_file[i], n->item[i].file, NOTE_NAME);
    int got = note_list(n->dir, n->item, MOST);
    n->many = got < 0 ? 0 : got, n->swiped = -1, n->count = 0;
    memset(n->chosen, 0, sizeof n->chosen);
    for (int k = 0; k < had; k++) for (int i = 0; n->was[k] && i < n->many; i++) if (!strcmp(n->was_file[k], n->item[i].file)) { n->chosen[i] = 1, n->count++; break; }
    if (got < 0) snprintf(n->line, sizeof n->line, "Your notes can't be opened.");
}
static void list_show(notes *n, int place) {
    int wait = keep_back(n);
    n->page = LIST, n->keys = 0, n->menu_n = 0, n->word[0] = 0, n->word_until = 0;
    n->line[0] = 0, n->line_until = 0;
    if (wait) snprintf(n->line, sizeof n->line, wait == 1 ? "Storage is full. One note hasn't been saved yet." : "Storage is full. %d notes haven't been saved yet.", wait);
    list_read(n), page_new(n, place), alarm_set(n);
}
static void choose_end(notes *n) { n->choosing = n->count = 0, memset(n->chosen, 0, sizeof n->chosen), page_new(n, INK_STAY); }
static void choose(notes *n, int i) { n->chosen[i] ^= 1, n->count += n->chosen[i] ? 1 : -1, row_new(n, i), ink_change(n->a, (box){0, 0, ink_all(n->a).w, TOP}); }

/* ---- saving ---- */

static void disk_look(notes *n) { /* how the file is now, to see later whether somebody else changed it */
    char path[NOTE_PATH];
    struct stat st;
    snprintf(path, sizeof path, "%s/%s", n->file.dir, n->file.file);
    n->disk_time = n->disk_size = -1;
    if (!stat(path, &st)) n->disk_time = st.st_mtime, n->disk_size = st.st_size;
}
/* 1: every word is safe, on the drive or as a copy on the system's disk. */
static int save(notes *n) {
    char title[NOTE_TITLE * 4 + 1], says[120];
    n->save_at = 0;
    if (!n->unsaved || n->file.state != NOTE_OPEN) return 1;
    int k = text_read(&n->title, 0, n->title.len, title, sizeof title);
    note_title(&n->file, title, k);
    int r = note_save(&n->file, &n->body);
    if (r != NOTE_FAILED) {
        n->unsaved = 0, keep_drop(n), disk_look(n);
        if (r == NOTE_BOTH) line_say(n, "This note was also changed elsewhere. Both are kept.", now_ms() + LINE_MS);
        else if (n->line[0] && !n->line_until) line_say(n, "", 0); /* there is room again */
        return 1;
    }
    int why = n->file.why, kept = keep_copy(n);
    if (why == ENOSPC) snprintf(says, sizeof says, kept ? "Storage is full. A copy of this note is kept." : "Storage is full. Nothing can be saved right now.");
    else snprintf(says, sizeof says, kept ? "Saving doesn't work right now. A copy is kept." : "This note can't be saved right now: %s", strerror(why));
    line_say(n, says, 0), n->save_at = now_ms() + AGAIN_MS;
    return kept;
}
static void changed(notes *n) { /* at most SAVE_MS of typing can ever get lost, also when he never pauses */
    double at = now_ms() + SAVE_MS;
    if (!n->unsaved || !n->save_at || n->save_at > at) n->save_at = at;
    n->unsaved = 1;
}

/* ---- undo over both texts ---- */

int can_undo(const notes *n) {
    const run *r = n->runs_done ? &n->runs[n->runs_done - 1] : 0;
    const text *t = r ? r->body ? &n->body : &n->title : 0;
    int back = n->runs_done > 1 || (r && t->at != r->from && t->at != t->first);
    return back | (n->runs_done < n->runs_all || (r && t->at != r->to)) << 1;
}
static void run_note(notes *n, const text *t, uint32_t before) {
    run *r = n->runs_done ? &n->runs[n->runs_done - 1] : 0;
    int body = t == &n->body;
    if (!r || r->body != body) {
        if (n->runs_done == RUNS) memmove(n->runs, n->runs + 1, sizeof *n->runs * (RUNS - 1)), n->runs_done--;
        r = &n->runs[n->runs_done++], r->body = body, r->from = before;
    }
    r->to = t->at, n->runs_all = n->runs_done;
}
static int undo(notes *n) {
    for (; n->runs_done; n->runs_done--) {
        const run *r = &n->runs[n->runs_done - 1];
        text *t = text_of(n, r->body);
        if (t->at == r->from || !text_undo(t)) continue;
        n->on = t;
        if (t->at == r->from) n->runs_done--;
        return 1;
    }
    return 0;
}
static int redo(notes *n) {
    for (;; n->runs_done++) {
        if (n->runs_done) {
            const run *r = &n->runs[n->runs_done - 1];
            text *t = text_of(n, r->body);
            if (t->at != r->to && text_redo(t)) { n->on = t; return 1; }
        }
        if (n->runs_done == n->runs_all) return 0;
    }
}

/* ---- a note ---- */

static void keys_tell(notes *n) {
    char before[220], after[220];
    if (!n->keys) return;
    text_near(n->on, before, after, sizeof before);
    if (n->on == &n->body && !n->body.cur) memcpy(before, "\n", 2); /* there is something to delete: the way back into the title */
    ink_keys(n->a, INK_PROSE, before, after);
}
static void keys_set(notes *n, int on) {
    if (on == n->keys) return;
    n->keys = on;
    if (on) keys_tell(n); else ink_keys(n->a, INK_NO_KEYS, "", "");
}
/* Where the page has to stand so that he sees the cursor. Down there three rows stay free under it, so he can write on for a while without the page moving. */
static int in_view(notes *n, int top) {
    box c = cursor_box(n);
    int h = notes_window(n).h;
    if (c.y - 5 >= top && c.y + c.h + 14 <= top + h) return top;
    return c.y - 5 < top ? c.y - 5 - TEXT_ROW : c.y + c.h + TAIL - h;
}
static void settle(notes *n, int follow) { /* follow: the page goes where the cursor is */
    int from = 1 << 30, to = 0, a, b, shift, was = n->a->place, can = can_undo(n);
    if (n->title_rows != text_rows(&n->title)) from = 0, to = 1 << 28;
    for (int body = 0; body < 2; body++) {
        text *t = text_of(n, body);
        int y0 = body ? body_top(n) : PAD;
        if (!text_news(t, &a, &b, &shift)) continue;
        a = y0 + a * t->row_h, b = shift ? 1 << 28 : y0 + b * t->row_h;
        if (a < from) from = a;
        if (b > to) to = b;
    }
    box c = cursor_box(n);
    int has = n->on->mark_a == n->on->mark_b, moved = c.y != n->cur_from || c.x != n->cur_x || has != n->cur_has;
    if (moved) from = from < n->cur_from ? from : n->cur_from, to = to > n->cur_to ? to : n->cur_to, from = from < c.y ? from : c.y, to = to > c.y + c.h ? to : c.y + c.h;
    n->cur_from = c.y, n->cur_to = c.y + c.h, n->cur_x = c.x, n->cur_has = has, n->title_rows = text_rows(&n->title);
    if (can != n->could) n->could = can, ink_change(n->a, signs_box());
    int rows = notes_rows(n), place = follow ? in_view(n, was) : was;
    if (rows != n->rows) n->rows = rows, ink_grow(n->a, rows);
    if (place != was) ink_go(n->a, place);
    if (to > rows) to = rows;
    if (from < to) ink_rows(n->a, from, to);
}
static box menu_all(const notes *n) { paper p = page_paper(n->a, n->menu_h); return kit_menu_changed(&p, &n->menu_at); }
static void menu_away(notes *n) {
    if (!n->menu_n) return;
    box b = menu_all(n);
    n->menu_n = 0, ink_rows(n->a, b.y, b.y + b.h);
}
static void menu_open(notes *n, int rests) {
    const text *t = n->on;
    int marked = t->mark_a < t->mark_b;
    menu_away(n), word_away(n);
    if (marked) n->menu[n->menu_n++] = COPY;
    if (marked && !t->frozen) n->menu[n->menu_n++] = CUT;
    if (n->clip.n && !t->frozen) n->menu[n->menu_n++] = PASTE;
    if (marked) n->menu[n->menu_n++] = ASK, n->menu[n->menu_n++] = SHARE;
    if (t->len && t->mark_b - t->mark_a < t->len) n->menu[n->menu_n++] = ALL;
    if (!n->menu_n) return;
    menu_place(n, rests);
    box b = menu_all(n);
    ink_rows(n->a, b.y, b.y + b.h);
}
static void note_fill(notes *n) { /* after note_load() or note_new() */
    text_set(&n->title, n->file.title, (int)strlen(n->file.title)), n->title.frozen = n->body.frozen;
    n->on = &n->body, n->unsaved = n->runs_all = n->runs_done = n->could = 0, n->slot = -1, n->save_at = 0, n->menu_n = 0, n->word[0] = 0, n->word_until = 0;
    disk_look(n), old_news(n);
    snprintf(n->line, sizeof n->line, "%s", n->file.state == NOTE_LONG ? "This note is too long to edit. Only the start is shown." : n->file.state == NOTE_LOCKED ? "This note can't be opened." : "");
    n->line_until = 0;
}
static void note_open(notes *n, const char *file) { /* 0: a new one, and he begins with its title */
    n->list_place = n->a->place;
    if (file) note_load(&n->file, n->dir, file, &n->body); else note_new(&n->file, n->dir, &n->body, time(0));
    note_fill(n), n->page = NOTE;
    if (!file) n->on = &n->title, keys_set(n, 1);
    page_new(n, 0), alarm_set(n);
}
static int note_close(notes *n) { /* 0: his words are nowhere safe yet, so he stays here */
    if (!save(n)) { alarm_set(n); return 0; }
    n->unsaved = 0, n->save_at = 0, n->slot = -1; /* a copy that waits is no longer ours to replace */
    keys_set(n, 0), list_show(n, n->list_place);
    return 1;
}

/* Typed, pasted or put right. */
static int letters(const char *s, int k) { int many = 0; for (int i = 0; i < k; i++) many += ((unsigned char)s[i] & 0xC0) != 0x80; return many; }
static int title_full(const notes *n, int go, const char *s, int k) { /* the title is one line of 120 letters in the file; what is more would be cut off when it is saved */
    char all[NOTE_TITLE * 4 + 1];
    const text *t = &n->title;
    if (n->on != t) return 0;
    if (t->mark_a < t->mark_b) go = letters(all, text_read(t, t->mark_a, t->mark_b, all, sizeof all));
    return letters(all, text_read(t, 0, t->len, all, sizeof all)) - go + letters(s, k) > NOTE_TITLE;
}
static void edit(notes *n, int what, int count, const char *s, int k) {
    text *t = n->on;
    uint32_t before = t->at;
    double now = now_ms();
    int did = 0;
    if (t->frozen) return;
    if (what != TYPED_DELETE && k && title_full(n, what == TYPED_REPLACE ? count : 0, s, k)) { line_say(n, "A title can have up to 120 letters.", now + LINE_MS), alarm_set(n); return; }
    if (what == TYPED_TEXT) did = text_put(t, now, s, k);
    if (what == TYPED_DELETE) did = text_back(t, now, count > 0 ? count : 1);
    if (what == TYPED_REPLACE) did = text_swap(t, now, count, s, k);
    if (did) run_note(n, t, before), changed(n);
    else if (k > 0) line_say(n, "This note is full.", now + LINE_MS);
    alarm_set(n);
}
static void cursor_to(notes *n, text *t, int at) { text_unmark(n->on), n->on = t, text_place(t, at); }

static void key_typed(notes *n, const char *s);
static void typed(ink_app *a, int what, int count, int dx, int dy, const char *s) {
    notes *n = a->me;
    if (n->page != NOTE || n->asks) return;
    int k = (int)strlen(s), x, y;
    text *t = n->on;
    if (what == TYPED_KEY && strcmp(s, "Shift+Enter")) { key_typed(n, s); return; }
    menu_away(n), word_away(n);
    if (what == TYPED_NONE || what == TYPED_TEXT) edit(n, TYPED_TEXT, 0, s, k);
    else if (what == TYPED_DELETE && t == &n->body && !t->cur && t->mark_a == t->mark_b) cursor_to(n, &n->title, n->title.len); /* from the text back into the title */
    else if (what == TYPED_DELETE || what == TYPED_REPLACE) edit(n, what, count, s, k);
    else if (what == TYPED_ENTER || what == TYPED_KEY) { if (t == &n->title) cursor_to(n, &n->body, 0); else edit(n, TYPED_TEXT, 0, "\n", 1); }
    else if (what == TYPED_MOVE) { /* up from the first row is the title, and back */
        text_spot(t, t->cur, &x, &y);
        if (dy < 0 && t == &n->body && !text_row_of(t, t->cur)) cursor_to(n, &n->title, text_at(&n->title, x, 1 << 20));
        else if (dy > 0 && t == &n->title && text_row_of(t, t->cur) == text_rows(t) - 1) cursor_to(n, &n->body, text_at(&n->body, x, 0));
        else text_step(t, dx, dy);
    }
    settle(n, 1), keys_tell(n);
}
static void turns_back(notes *n, int forward) {
    menu_away(n), word_away(n), text_unmark(n->on);
    if (forward ? redo(n) : undo(n)) changed(n), settle(n, 1), keys_tell(n), alarm_set(n);
}

static void do_item(notes *n, int item) {
    text *t = n->on;
    box at = menu_all(n);
    if (item == ALL) { text_all(t), settle(n, 0), menu_open(n, n->a->place + notes_window(n).h / 2); return; }
    menu_away(n);
    char title[NOTE_TITLE * 4 + 1];
    text_read(&n->title, 0, n->title.len, title, sizeof title);
    if (item == SHARE || item == ASK) give_marked(n, title, item == ASK), text_unmark(t);
    if (item == COPY || item == CUT) {
        note safe = {0};
        if (!clip_mark(&n->clip, t, "Notes", title, n->file.file, time(0))) return; /* nothing copied: then nothing is cut */
        mkdir(n->state, 0755), clip_save(&safe, &n->clip, n->state, "clip", n->work, n->work_room); /* he may cut here and paste into another note after this app was ended */
        clip_out(n);
        if (item == CUT) edit(n, TYPED_DELETE, 1, "", 0); else text_unmark(t);
    }
    if (item == PASTE) edit(n, TYPED_TEXT, 0, n->clip.text, n->clip.n);
    settle(n, item == CUT || item == PASTE), keys_tell(n);
    if (item == COPY || item == CUT) word_say(n, "Copied", (box){at.x + at.w / 2 - 110, at.y + at.h / 2 - 40, 220, 80});
}

/* A key that is no letter: only the computer's keyboard has them. The menu's words have their Cmd, what is left is text/'s. */
static void key_typed(notes *n, const char *s) {
    static const struct { const char *name; int item; } menu[] = {{"Cmd+c", COPY}, {"Cmd+x", CUT}, {"Cmd+v", PASTE}, {"Cmd+a", ALL}};
    text *t = n->on;
    uint32_t before = t->at;
    int marked = t->mark_a < t->mark_b, page = notes_window(n).h - 2 * TEXT_ROW, way = !strcmp(s, "PageDown") - !strcmp(s, "PageUp");
    for (int i = 0; i < (int)(sizeof menu / sizeof *menu); i++) {
        if (strcmp(s, menu[i].name)) continue;
        if (i < 2 ? marked && !(i == 1 && t->frozen) : i == 2 ? n->clip.n > 0 && !t->frozen : t->len > 0) do_item(n, menu[i].item);
        return;
    }
    if (!strcmp(s, "Cmd+z") || !strcmp(s, "Cmd+Shift+z") || !strcmp(s, "Shift+Cmd+z")) { turns_back(n, strlen(s) > 5); return; }
    if (way) { ink_go(n->a, n->a->place + way * page); return; }
    menu_away(n), word_away(n);
    if (!text_key(t, now_ms(), s)) return;
    if (t->at != before) run_note(n, t, before), changed(n), alarm_set(n);
    settle(n, 1), keys_tell(n);
}

/* ---- fingers ---- */

static void trash(notes *n) {
    int k = 0;
    if (n->page == NOTE) {
        save(n); /* so that the note in the trash is whole */
        if (n->unsaved && !n->file.there) { ask_over(n); return; } /* it is not on the drive yet, so it cannot go to the trash; the line says why */
        n->gone[k++] = n->file.file;
    } else for (int i = 0; i < n->many; i++) if (n->ask_row < 0 ? n->chosen[i] : i == n->ask_row) n->gone[k++] = n->item[i].file;
    int there = n->page == NOTE && !n->file.there ? k : trash_put(n->trash, n->dir, n->gone, k);
    ask_over(n);
    if (n->page == LIST) n->choosing = 0, list_show(n, INK_STAY);
    else if (there == k) n->unsaved = 0, n->save_at = 0, keep_drop(n), keys_set(n, 0), list_show(n, n->list_place);
    if (there < k) line_say(n, "The note couldn't be deleted. It's still here.", now_ms() + LINE_MS), alarm_set(n);
}
static void share_notes(notes *n) { /* chosen ones, a swiped one, or the open one */
    int more = 0;
    if (n->page == NOTE) { if (save(n) && n->file.there) share_note(n, n->file.file, n->file.title, 0); return; }
    for (int i = 0; i < n->many; i++) more += n->choosing ? n->chosen[i] : i == n->swiped;
    for (int i = 0; i < n->many; i++) if (n->choosing ? n->chosen[i] : i == n->swiped) share_note(n, n->item[i].file, n->item[i].title, --more);
    if (n->choosing) choose_end(n); else swipe_away(n);
}
/* A tap into the words: the cursor goes to the nearest place, and the keys come. */
static void into_words(notes *n, int x, int row) {
    int y0 = body_top(n), title = row < y0 - TITLE_GAP / 2;
    text *t = title ? &n->title : &n->body;
    menu_away(n), word_away(n);
    if (t->frozen) { text_unmark(n->on), settle(n, 0); return; }
    cursor_to(n, t, text_at(t, x - text_left(n->a), row - (title ? PAD : y0)));
    if (n->keys) settle(n, 1), keys_tell(n);
    else old_news(n), keys_set(n, 1), page_new(n, in_view(n, n->a->place));
}
static int back(ink_app *a) { /* one thing at a time, the last one first */
    notes *n = a->me;
    if (n->asks) ask_over(n);
    else if (n->page == NOTE && n->menu_n) menu_away(n), text_unmark(n->on), settle(n, 0);
    else if (n->page == NOTE && n->keys) keys_set(n, 0), page_new(n, INK_STAY);
    else if (n->page == NOTE) note_close(n);
    else if (n->choosing) choose_end(n);
    else if (n->swiped >= 0) swipe_away(n);
    else return 0;
    return 1;
}
static void tapped(ink_app *a, int x, int y, int row) {
    notes *n = a->me;
    box dark;
    int which, hit = notes_hit(n, x, y, row, &dark, &which);
    if (n->asks) { if (hit == HIT_YES) trash(n); else ask_over(n); return; } /* beside it is no, too */
    if (n->line_until) line_say(n, "", 0);
    if (n->swiped >= 0 && hit != HIT_SHARE && hit != HIT_DELETE && hit != HIT_BACK) { swipe_away(n); return; }
    switch (hit) {
    case HIT_BACK: if (n->page == NOTE) note_close(n); else if (n->choosing) choose_end(n); else ink_leave(a); break;
    case HIT_TOOL2: case HIT_SHARE: share_notes(n); break;
    case HIT_TOOL3: if (n->page == LIST && !n->choosing) note_open(n, 0); else ask(n, tool_box(n, 3), -1); break;
    case HIT_UNDO: case HIT_REDO:
        turns_back(n, hit == HIT_REDO);
        break;
    case HIT_ROW: if (n->choosing) choose(n, which); else note_open(n, n->item[which].file); break;
    case HIT_DELETE: { box b = row_box(n, which); ask(n, (box){34, b.y + 5 + notes_window(n).y - a->place, b.w - 68, b.h - 18}, which); break; }
    case HIT_MENU: do_item(n, n->menu[which]); break;
    case HIT_WORDS: into_words(n, x, row); break;
    default: break;
    }
}
/* The header is free ground, too: every other tap on a note is for the words. */
static int tap_keys(ink_app *a, box *free) {
    notes *n = a->me;
    if (n->page == NOTE && !n->asks && !n->menu_n && !n->holds) *free = (box){0, 0, ink_all(a).w, TOP};
    return 0;
}
static void keys_asked(ink_app *a, int open) { notes *n = a->me; if (!open && n->keys) keys_set(n, 0), page_new(n, INK_STAY); }
static box thing(ink_app *a, int x, int y, int row) { box dark; int which; notes_hit(a->me, x, y, row, &dark, &which); return dark; }
static void held(ink_app *a, int x, int y, int row) {
    notes *n = a->me;
    box dark;
    int which, hit = notes_hit(n, x, y, row, &dark, &which);
    if (hit == HIT_ROW && n->swiped < 0) {
        if (n->choosing) choose(n, which);
        else n->choosing = 1, n->count = 1, n->chosen[which] = 1, page_new(n, INK_STAY);
    } else if (hit == HIT_WORDS) {
        int y0 = body_top(n), title = row < y0 - TITLE_GAP / 2;
        menu_away(n), word_away(n), text_unmark(n->on), n->on = title ? &n->title : &n->body, n->holds = 1;
        x -= text_left(a), row -= title ? PAD : y0;
        if (!text_hold(n->on, x, row) && !n->on->frozen) text_place(n->on, text_at(n->on, x, row));
        settle(n, 0);
    }
}
static void swiped(notes *n, int row) {
    box dark;
    int which;
    if (n->page != LIST || n->choosing || n->asks || row < 0) return;
    swipe_away(n);
    if (notes_hit(n, 400, 0, row, &dark, &which) == HIT_ROW) n->swiped = which, row_new(n, which);
}
static void other(ink_app *a, const wire *m) {
    notes *n = a->me;
    int row = m->at.y - notes_window(n).y + a->place, ends = m->kind == WIRE_DRAG_END || m->kind == WIRE_CANCEL; /* row: under the finger now */
    if (n->asks) return;
    if (n->page == LIST) {
        if (m->kind == WIRE_FORWARD || (m->kind == WIRE_DRAG_END && m->at.w <= -80 && -m->at.w > 2 * abs(m->at.h))) swiped(n, m->value); /* FORWARD: it began at the right edge. No list has a page after it */
        else if (m->kind == WIRE_DRAG_END && m->at.w >= 80) swipe_away(n);
        return;
    }
    if (!n->holds || m->kind == WIRE_FORWARD) return;
    if (n->on->hold && m->kind != WIRE_CANCEL && text_slide(n->on, m->at.x - text_left(n->a), row - (n->on == &n->title ? PAD : body_top(n)))) settle(n, 0);
    if (!ends) return;
    n->holds = 0, text_lift(n->on), menu_open(n, row); /* without a word under the finger: only to paste there */
}

/* ---- coming and going ---- */

/* "note FOCUS CURSOR TITLE_CURSOR KEYS LIST_PLACE FILE": the file last, because its name may hold anything. The row he sees first is kept by app.c. */
static void hide(ink_app *a, char place[WIRE_TEXT]) {
    notes *n = a->me;
    if (n->page == NOTE) save(n), alarm_set(n);
    if (n->page == NOTE && (n->file.there || n->unsaved)) snprintf(place, WIRE_TEXT, "note %d %d %d %d %d %s", n->on == &n->body, n->body.cur, n->title.cur, n->keys, n->list_place, n->file.file);
    else snprintf(place, WIRE_TEXT, "list"); /* also for a new one without a word in it */
}
static int inside(int v, int most) { return v < 0 ? 0 : v > most ? most : v; }
static void wrap(notes *n) { text_shape(&n->title, text_wide(n->a), TITLE_ROW, letter_wide, n), text_shape(&n->body, text_wide(n->a), TEXT_ROW, letter_wide, 0); }
/* He has turned the page: the same words stand at its top, or the cursor is in view while he types. A question lay beside a thing that is elsewhere now, so it is gone. */
static void turned(notes *n) {
    int menu = n->menu_n;
    if (n->page == NOTE) words_take(&n->top, &n->body, body_top(n), n->a->place);
    wrap(n), old_news(n);
    n->asks = n->holds = n->menu_n = 0, n->swiped = -1, n->word[0] = 0, n->word_until = 0;
    if (n->page != NOTE) return; /* the list is shown anew anyway */
    int place = words_place(&n->top, &n->body, body_top(n));
    page_new(n, n->keys ? in_view(n, place) : place), n->top.place = n->a->place;
    if (menu) menu_open(n, n->a->place + notes_window(n).h / 2);
    alarm_set(n);
}
static void show(ink_app *a, const char *place, int kind) {
    notes *n = a->me;
    ink_can_turn(a, 1);
    if (n->body.width != text_wide(a)) turned(n);
    if (kind != WIRE_NEW) { /* he is back, or it is dark now; and somebody else may have been at the notes */
        long long time = n->disk_time, size = n->disk_size;
        if (n->asks) return;
        if (n->page == LIST) { list_show(n, INK_STAY); return; }
        if (n->unsaved || n->file.state != NOTE_OPEN) return;
        disk_look(n);
        if (n->disk_time < 0 || (time == n->disk_time && size == n->disk_size)) return;
        int cur = n->body.cur, body = n->on == &n->body;
        char file[NOTE_NAME];
        memcpy(file, n->file.file, sizeof file), note_load(&n->file, n->dir, file, &n->body), note_fill(n);
        text_place(&n->body, inside(cur, n->body.len)), n->on = text_of(n, body), old_news(n), page_new(n, INK_STAY), keys_tell(n);
        return;
    }
    int body, cur, title, keys, list, at = 0, here = a->place;
    char path[NOTE_PATH];
    snprintf(path, sizeof path, "%s/clip", n->state), clip_load(&n->clip, path, n->work, n->work_room);
    keep_back(n);
    if (sscanf(place, "note %d %d %d %d %d %n", &body, &cur, &title, &keys, &list, &at) == 5 && at && place[at] && !strchr(place + at, '/')) {
        note_open(n, place + at);
        if (n->file.there) {
            if (!n->body.frozen) text_place(&n->body, inside(cur, n->body.len)), text_place(&n->title, inside(title, n->title.len)), n->on = text_of(n, body), old_news(n), keys_set(n, keys == 1);
            n->list_place = list, page_new(n, here);
            return;
        }
        here = 0; /* it is gone */
    }
    list_show(n, here);
}
static void timer(ink_app *a) {
    notes *n = a->me;
    double now = now_ms();
    if (n->word_until && now >= n->word_until) word_away(n);
    if (n->line_until && now >= n->line_until) line_say(n, "", 0);
    if (n->save_at && now >= n->save_at) save(n);
    alarm_set(n);
}
static void quit(ink_app *a) { notes *n = a->me; if (n->page == NOTE) save(n); }

int notes_start(notes *n, ink_app *a) { /* 0: no memory */
    n->a = a, n->swiped = n->slot = -1, n->on = &n->body;
    snprintf(n->dir, sizeof n->dir, "%s", from_env("INK_NOTES", "/mnt/us/notes"));
    snprintf(n->trash, sizeof n->trash, "%s", from_env("INK_TRASH", "/mnt/us/.trash"));
    snprintf(n->state, sizeof n->state, "%s", from_env("INK_NOTES_OWN", "/root/chalk/notes-own"));
    n->work_room = TEXT_MOST + 2 * CLIP_SIDE + 4096;
    if (!text_open(&n->title, NOTE_TITLE * 4, TEXT_ONE_LINE) || !text_open(&n->body, TEXT_MOST, 0) || !clip_open(&n->clip, TEXT_MOST) || !(n->work = malloc((size_t)n->work_room))) return 0;
    wrap(n);
    return 1;
}
const ink_calls notes_calls = {.show = show, .draw = notes_draw, .strip = notes_strip, .thing = thing, .tapped = tapped, .held = held, .back = back, .tap_keys = tap_keys, .keys_asked = keys_asked, .typed = typed, .other = other, .hide = hide, .quit = quit, .timer = timer, .clip = clip_in, .send = send_page};
#ifndef NOTES_NO_MAIN
int main(void) {
    static ink_app a;
    static notes n;
    kit_open(from_env("INK_FONTS", "/root/chalk/fonts")); /* the rows of the texts are measured before ink_run() */
    return notes_start(&n, &a) ? ink_run(&a, &notes_calls, &n) : 1;
}
#endif
