/* books.c: what he does in Books. */
#include "books.h"
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>

enum { TYPED_NONE, TYPED_TEXT, TYPED_DELETE, TYPED_REPLACE, TYPED_ENTER, TYPED_MOVE }; /* K_... of ink/keys/keys.h; 0 with a text: typed, as Ink's stand-in does it */
int trash_put(const char *trash, const char *dir, const char *const *file, int n); /* the trash of the whole Kindle, from ink/apps/notes/files.c */
static const char *const doing_name[DOINGS] = {[DO_COPY] = "Copy", [DO_SHARE] = "Share", [DO_DICTIONARY] = "Dictionary", [DO_HIGHLIGHT] = "Highlight", [DO_NOTE] = "Note", [DO_REMOVE] = "Remove", [DO_OPEN] = "Open", [DO_DELETE] = "Delete"};
static const run no_words = {0, -1};

double now_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static const char *from_env(const char *name, const char *usual) { const char *v = getenv(name); return v && *v ? v : usual; }
void look_new(books *n) { ink_change(n->a, ink_all(n->a)); }

/* One alarm for all that waits. */
static void alarm_set(books *n) {
    double t = 0, all[] = {n->save_at, n->word_until, n->line_until, n->slow_at, n->e.asked ? n->e.since + LOST_MS : 0}, now = now_ms();
    for (int i = 0; i < 5; i++) if (all[i] && (!t || all[i] < t)) t = all[i];
    ink_timer(n->a, !t ? -1 : t > now ? (int)(t - now) + 1 : 0);
}
void say(books *n, const char *word, int x, int y, double ms) { /* a short word on the page of a book; it goes by itself. ms 0: when somebody takes it away */
    snprintf(n->word, sizeof n->word, "%s", word), n->word_x = x, n->word_y = y, n->word_until = ms ? now_ms() + ms : 0;
    look_new(n);
}
static void say_there(books *n, const char *word, double ms) { box all = ink_all(n->a); say(n, word, all.w / 2, all.h / 2, ms); }

/* ---- saving ---- */

static int save(books *n) { /* 1: everything he did in this book is on the disk */
    if (!n->unsaved || !n->k.h.path[0]) return 1;
    int why = kept_save(&n->k, n->own);
    n->save_at = why ? now_ms() + AGAIN_MS : 0;
    if (!why) return n->unsaved = 0, 1;
    if (n->unsaved & 2 && n->where == READ) say_there(n, why == ENOSPC ? "Storage is full. Your marks aren't saved yet." : "Your marks can't be saved right now.", 3 * WORD_MS);
    return 0;
}
static void changed(books *n, int what) { n->unsaved |= what; if (what & 2) save(n); else if (!n->save_at) n->save_at = now_ms() + SAVE_MS; alarm_set(n); }

/* ---- from page to page ---- */

static void nothing_over(books *n) { n->over = OVER_NONE, n->chosen = no_words, n->holds = n->waits = n->asks = n->row_menu = 0, n->slides_to = -1, n->word[0] = 0, n->word_until = 0; }
static void rows_show(books *n, int rows, int place) { /* the shelf or the marks */
    box w = rows_window(n);
    int all = rows * KIT.row_two, most = all > w.h ? all - w.h : 0;
    if (place == INK_STAY) place = n->a->place;
    ink_over(n->a, (box){0, 0, 0, 0}), ink_paper(n->a, w, all > w.h ? all : w.h, place > most ? most : place), look_new(n);
}
static void shelf_show(books *n, int place) {
    nothing_over(n), n->where = SHELF;
    ink_can_turn(n->a, 0), shelf_read(n), rows_show(n, n->files, place);
}
static void line_say(books *n, const char *says) {
    snprintf(n->line, sizeof n->line, "%s", says), n->line_until = says[0] ? now_ms() + LINE_MS : 0;
    if (n->where == SHELF) rows_show(n, n->files, INK_STAY);
    alarm_set(n);
}
static void marks_show(books *n) { nothing_over(n), n->where = MARKS, rows_show(n, n->k.marks, 0); }
static void read_show(books *n) {
    nothing_over(n), n->where = READ, n->line[0] = 0, n->line_until = 0;
    ink_paper(n->a, (box){0, 0, 0, 0}, 0, 0), ink_can_turn(n->a, 1), ink_turn_to(n->a, n->k.h.look.turned), look_new(n);
}
static int leave_book(books *n) { /* 0: his marks are nowhere safe, so he stays */
    if (!save(n) && n->unsaved & 2) return alarm_set(n), 0;
    n->save_at = n->slow_at = 0;
    shelf_show(n, 0); /* what he just read is the first row */
    return 1;
}
static void begin(books *n, const char *path) {
    char at[KEEP_PATH];
    snprintf(at, sizeof at, "%s", path); /* it may be the row of a list that is read again */
    book_open(n, at), alarm_set(n);
}
void book_fails(books *n, const char *why) {
    if (n->where != SHELF) shelf_show(n, 0);
    line_say(n, why);
}
static void choose(books *n, int x, int y);
static void choice_ends(books *n);
void book_there(books *n) {
    n->slow_at = 0;
    if (!n->word_until) n->word[0] = 0;
    if (n->where == SHELF) read_show(n), changed(n, 1);
    look_new(n);
    if (n->waits && n->b.shown->read) { int lifted = n->waits > 1; n->waits = 0, choose(n, n->hold_x, n->hold_y); if (lifted) choice_ends(n); }
}
static void go(books *n, int page) {
    n->chosen = no_words, n->waits = n->holds = 0;
    book_go(n, page), changed(n, 1);
    if (!n->b.shown || n->b.shown->page != n->b.page) n->slow_at = now_ms() + SLOW_MS;
    alarm_set(n);
}
static void turn(books *n, int way) {
    int page = n->b.page + way;
    if (page >= n->b.pages) say_there(n, "That's the end.", WORD_MS), alarm_set(n);
    else if (page >= 0) go(n, page);
}

/* ---- menus beside a thing ---- */

static void menu_make(books *n, box thing, const int *doing, int many, int width) {
    n->doings = many;
    for (int i = 0; i < many; i++) n->doing[i] = doing[i], n->tool[i] = doing_name[doing[i]];
    n->menu = (kit_menu){.thing = thing, .tool = n->tool, .n = many, .w = width};
}
static void menu_row(books *n, int row) {
    static const int file[] = {DO_OPEN, DO_SHARE, DO_DELETE}, mark[] = {DO_SHARE, DO_REMOVE};
    n->row = row, n->row_menu = 1, n->thing = row_on_page(n, row);
    if (n->where == SHELF) menu_make(n, n->thing, file, 3, 0); else menu_make(n, n->thing, mark, 2, 0);
    ink_over(n->a, menu_box(n));
}
static void row_ends(books *n) { n->row_menu = n->asks = 0, ink_over(n->a, (box){0, 0, 0, 0}); }
static void ask(books *n, int what, box thing) { n->row_menu = 0, n->asks = what, n->thing = thing; if (n->where == READ) look_new(n); else ink_over(n->a, ask_box(n)); }

/* ---- words ---- */

static void chosen_new(books *n, run r) { /* only the lines that differ are painted */
    run old = n->chosen;
    if (r.a == old.a && r.b == old.b) return;
    n->chosen = r;
    if (old.b < old.a) ink_change(n->a, run_box(n->b.shown, r));
    else if (r.a != old.a || r.b != old.b) {
        if (r.a != old.a) ink_change(n->a, run_box(n->b.shown, r.a < old.a ? (run){r.a, old.a} : (run){old.a, r.a}));
        if (r.b != old.b) ink_change(n->a, run_box(n->b.shown, r.b < old.b ? (run){r.b, old.b} : (run){old.b, r.b}));
    }
}
static void choose(books *n, int x, int y) { /* a finger rests here */
    const sheet *s = n->b.shown;
    int i = word_near(s, x, y);
    if (!s->words) { say(n, "No words can be chosen on this page.", x, y, WORD_MS), alarm_set(n); return; }
    if (i < 0) return;
    n->first = i, n->holds = 1, chosen_new(n, word_whole(s, i));
}
static void choose_to(books *n, int x, int y) { /* it slid on, to here */
    const sheet *s = n->b.shown;
    int i = word_near(s, x, y);
    if (i < 0) return;
    run a = word_whole(s, n->first), b = word_whole(s, i);
    n->hold_x = x, n->hold_y = y, chosen_new(n, (run){a.a < b.a ? a.a : b.a, a.b > b.b ? a.b : b.b});
}
static void choice_ends(books *n) {
    static const int word[] = {DO_COPY, DO_SHARE, DO_DICTIONARY, DO_HIGHLIGHT}, passage[] = {DO_COPY, DO_SHARE, DO_HIGHLIGHT};
    const sheet *s = n->b.shown;
    if (!n->holds) return;
    n->holds = 0;
    run one = word_whole(s, n->chosen.a);
    int single = one.b == n->chosen.b;
    box thing = run_box(s, n->chosen), all = ink_all(n->a);
    int need = 4 * KIT.menu_row + 2 * KIT.menu_pad + KIT.menu_away + 24;
    if (thing.y < need && thing.y + thing.h + need > all.h) thing = run_box(s, word_whole(s, n->chosen.b)); /* more is chosen than leaves room beside it: at its end */
    menu_make(n, thing, single ? word : passage, single ? 4 : 3, 400), n->over = OVER_WORDS, look_new(n);
}
static void clip_fill(books *n, run r, const char *text) { /* the passage, where it is from, and what stands around it */
    static const int around = 300; /* words */
    const sheet *s = n->b.shown;
    char before[CLIP_SIDE], after[CLIP_SIDE], page[40];
    run_text(s, (run){r.a > around ? r.a - around : 0, r.a - 1}, before, sizeof before), run_text(s, (run){r.b + 1, r.b + around}, after, sizeof after);
    snprintf(page, sizeof page, "page %d", s->page + 1);
    clip_set(&n->clip, "Books", n->k.h.title, page, time(0), text, (int)strlen(text), before, (int)strlen(before), after, (int)strlen(after));
}
static void give(books *n, int copy) {
    int k = clip_write(&n->clip, n->work, n->work_room);
    if (k > n->work_room) return;
    if (!copy) ink_share(n->a, n->work, k, 0);
    else if (ink_copy(n->a, n->work, k)) say(n, "Copied", n->menu.thing.x + n->menu.thing.w / 2, n->menu.thing.y + n->menu.thing.h + 60, WORD_MS), alarm_set(n);
}
static void look_up(books *n, const char *word, int low) {
    snprintf(n->asked, sizeof n->asked, "%.*s", WORD_LETTERS - 4, word);
    dict_any(&n->d, from_env("INK_DICTIONARIES", "/mnt/us/linux/dictionaries:/mnt/us/documents/dictionaries:/mnt/us/koreader/data/dict"));
    n->entries = dict_find(&n->d, word, n->entry), n->entry_now = n->entry_from = 0, n->card_low = low, n->over = OVER_CARD, look_new(n);
}
/* A highlight that touches others takes them in, with their notes: so there are never two over the same words, and one Remove is enough. */
static void highlight(books *n) {
    const sheet *s = n->b.shown;
    run r = n->chosen;
    int old[PIECES], many = 0;
    char note[2 * NOTE_MOST] = "";
    for (int i = 0; i < n->k.marks && many < PIECES; i++) {
        run m = mark_run(n, s, i);
        if (m.b < m.a || m.b < r.a || m.a > r.b) continue;
        size_t k = strlen(note);
        const char *t = n->k.room + n->k.mark[i].note;
        if (*t && k + strlen(t) + 2 < sizeof note) snprintf(note + k, sizeof note - k, "%s%s", k ? " " : "", t);
        r = (run){m.a < r.a ? m.a : r.a, m.b > r.b ? m.b : r.b}, old[many++] = i;
    }
    run_text(s, r, n->passage, sizeof n->passage);
    int new = kept_add(&n->k, MARK_PASSAGE, run_place(n, s, r), time(0), n->passage, note);
    if (new < 0) { say_there(n, "This book can't keep more marks.", 2 * WORD_MS), alarm_set(n); return; }
    while (many-- > 0) kept_drop(&n->k, old[many] + (old[many] >= new));
    changed(n, 2);
}
static void ribbon_turn(books *n) { /* the bookmark of this page: there or not */
    int had = 0;
    for (int i = n->k.marks - 1; i >= 0; i--) if (n->k.mark[i].kind == MARK_RIBBON && kept_page(&n->k.h, n->k.mark[i].at) == n->b.page) kept_drop(&n->k, i), had = 1;
    if (!had && kept_add(&n->k, MARK_RIBBON, (n->b.page + 1e-3) / n->b.pages, time(0), "", "") < 0) { say_there(n, "This book can't keep more marks.", 2 * WORD_MS), alarm_set(n); return; }
    changed(n, 2), look_new(n);
}
static int mark_at(const books *n, int x, int y) { /* the highlight under his finger, or -1 */
    const sheet *s = n->b.shown;
    box b[PIECES];
    for (int i = 0; s && i < n->k.marks; i++) for (int k = 0, m = run_lines(s, mark_run(n, s, i), b, PIECES); k < m; k++) if (box_has(b[k], x, y)) return i;
    return -1;
}
static void mark_menu(books *n, int i) {
    static const int tools[] = {DO_NOTE, DO_SHARE, DO_REMOVE};
    n->mark = i, n->over = OVER_MARK;
    menu_make(n, run_box(n->b.shown, mark_run(n, n->b.shown, i)), tools, 3, 400), look_new(n);
}
static void mark_drop(books *n, int i) { kept_drop(&n->k, i), changed(n, 2); if (n->where == MARKS) rows_show(n, n->k.marks, INK_STAY); else n->over = OVER_NONE, look_new(n); }
static void mark_remove(books *n, int i, box thing) { /* what he wrote himself cannot be made again with one finger: then it asks */
    n->mark = i;
    if (n->k.room[n->k.mark[i].note]) ask(n, ASK_REMOVE, thing); else mark_drop(n, i);
}
static void mark_share(books *n, int i) {
    const kept_mark *m = &n->k.mark[i];
    const char *note = n->k.room + m->note;
    char page[40];
    snprintf(page, sizeof page, "page %d", kept_page(&n->k.h, m->at) + 1);
    snprintf(n->passage, sizeof n->passage, "%s%s%s", m->kind == MARK_RIBBON ? "Bookmark" : n->k.room + m->text, *note ? "\n\n" : "", note);
    clip_set(&n->clip, "Books", n->k.h.title, page, time(0), n->passage, (int)strlen(n->passage), "", 0, "", 0), give(n, 0);
}
static void marks_share(books *n) { /* all of them as Markdown */
    int k = 0;
    for (int i = 0; i < n->k.marks; i++) {
        const kept_mark *m = &n->k.mark[i];
        const char *text = n->k.room + m->text, *note = n->k.room + m->note;
        k += snprintf(n->work + k, (size_t)(n->work_room - k), "%s**Page %d**%s%s%s%s%s", i ? "\n\n" : "", kept_page(&n->k.h, m->at) + 1, *text ? "\n\n> " : ": bookmark", text, *note ? "\n\n" : "", note, "");
    }
    if (clip_set(&n->clip, "Books", n->k.h.title, "", time(0), n->work, k, "", 0, "", 0)) give(n, 0);
}

/* ---- typing ---- */

static void keys_tell(books *n) { char before[220], after[220]; text_near(&n->typed, before, after, sizeof before), ink_keys(n->a, INK_PROSE, before, after); }
static void type_show(books *n, int what, const char *text) {
    nothing_over(n), n->where = TYPE, n->typing = what;
    text_set(&n->typed, text, (int)strlen(text)), keys_tell(n), look_new(n);
}
static void keep_note(books *n) { /* as he typed it so far */
    char t[NOTE_MOST + 1];
    text_read(&n->typed, 0, n->typed.len, t, sizeof t);
    if (!strcmp(t, n->k.room + n->k.mark[n->mark].note)) return;
    int i = kept_note(&n->k, n->mark, t);
    if (i >= 0) n->mark = i, changed(n, 2);
}
static void type_ends(books *n, int done) { /* a note is kept however he leaves; a word is looked up only when he says so */
    char t[NOTE_MOST + 1];
    text_read(&n->typed, 0, n->typed.len, t, sizeof t);
    if (n->typing == FOR_NOTE) keep_note(n);
    ink_keys(n->a, INK_NO_KEYS, "", ""), read_show(n);
    if (n->typing == FOR_WORD && done && t[0]) look_up(n, t, 0);
}
static void typed(ink_app *a, int what, int count, int dx, int dy, const char *s) {
    books *n = a->me;
    text *t = &n->typed;
    double now = now_ms();
    int k = (int)strlen(s);
    if (n->where != TYPE) return;
    if (what == TYPED_ENTER) { type_ends(n, 1); return; }
    if (what == TYPED_NONE || what == TYPED_TEXT) text_put(t, now, s, k);
    if (what == TYPED_DELETE) text_back(t, now, count > 0 ? count : 1);
    if (what == TYPED_REPLACE) text_swap(t, now, count, s, k);
    if (what == TYPED_MOVE) text_step(t, dx, dy);
    keys_tell(n), look_new(n);
}

/* ---- fingers ---- */

static void do_row(books *n, int what) {
    char path[KEEP_PATH];
    box thing = n->thing;
    int row = n->row;
    row_ends(n);
    if (n->where == MARKS) { if (what == DO_SHARE) mark_share(n, row); else mark_remove(n, row, thing); return; }
    snprintf(path, sizeof path, "%s", n->file[row].path);
    if (what == DO_OPEN) begin(n, path);
    if (what == DO_SHARE) ink_share_file(n->a, path, strrchr(path, '/') + 1, 0);
    if (what == DO_DELETE) ask(n, ASK_DELETE, thing);
}
static void do_words(books *n, int what) { /* with the words he chose, or a highlight */
    run r = n->over == OVER_MARK ? mark_run(n, n->b.shown, n->mark) : n->chosen;
    int mark = n->over == OVER_MARK, low = n->menu.thing.y < ink_all(n->a).h / 2;
    box thing = n->menu.thing;
    if (!mark) run_text(n->b.shown, r, n->passage, sizeof n->passage);
    n->over = OVER_NONE, look_new(n);
    if (what == DO_HIGHLIGHT) highlight(n);
    if (what == DO_COPY || (what == DO_SHARE && !mark)) clip_fill(n, r, n->passage), give(n, what == DO_COPY);
    if (what == DO_SHARE && mark) mark_share(n, n->mark);
    if (what == DO_REMOVE) mark_remove(n, n->mark, thing);
    if (what == DO_NOTE) snprintf(n->passage, sizeof n->passage, "%.*s", (int)sizeof n->passage - 4, n->k.room + n->k.mark[n->mark].text), type_show(n, FOR_NOTE, n->k.room + n->k.mark[n->mark].note);
    if (what == DO_DICTIONARY) look_up(n, n->passage, low); /* the word stays marked while the card says what it means */
    else n->chosen = no_words;
}
static void answered(books *n) { /* "Remove" */
    int what = n->asks;
    char *path = n->file[n->row].path, *name;
    row_ends(n);
    if (what == ASK_REMOVE) { mark_drop(n, n->mark); return; }
    if (!strcmp(path, n->k.h.path)) book_close(n), n->k.h.path[0] = 0;
    char folder[KEEP_PATH];
    snprintf(folder, sizeof folder, "%s", path), name = strrchr(folder, '/'), *name++ = 0;
    int gone = trash_put(n->trash, folder, (const char *const[]){name}, 1);
    shelf_show(n, INK_STAY);
    if (!gone) line_say(n, "The file couldn't be deleted. It's still here.");
}
static void tapped_page(books *n, int x, int y) {
    box all = ink_all(n->a);
    int i = mark_at(n, x, y);
    if (i >= 0) mark_menu(n, i);
    else if (y < 150 || (x >= all.w * 3 / 10 && x < all.w * 7 / 10)) n->over = OVER_TOP, look_new(n);
    else turn(n, x < all.w / 2 ? -1 : 1);
}
static void darker(books *n, int by) {
    n->k.h.look.darker += by, kept_kind_save(n->own, n->kind, &n->k.h.look), changed(n, 1), look_new(n);
}
static void tapped_read(books *n, int hit, int which, int x, int y) {
    int next;
    if (n->over == OVER_NONE) { tapped_page(n, x, y); return; }
    switch (hit) {
    case HIT_MENU: do_words(n, n->doing[which]); break;
    case HIT_BACK: if (n->over == OVER_LETTERS) n->over = OVER_TOP, look_new(n); else leave_book(n); break;
    case HIT_DICTIONARY: type_show(n, FOR_WORD, ""); break;
    case HIT_LETTERS: n->over = OVER_LETTERS, look_new(n); break;
    case HIT_RIBBON: ribbon_turn(n); break;
    case HIT_MARKS: marks_show(n); break;
    case HIT_SLIDER: go(n, which), look_new(n); break;
    case HIT_LESS: darker(n, -1); break;
    case HIT_TYPE: type_show(n, FOR_WORD, n->asked); break;
    case HIT_MORE:
        if (n->over == OVER_LETTERS) { darker(n, 1); break; }
        if ((next = card_next(n))) n->entry_from = next; else n->entry_now = (n->entry_now + 1) % n->entries, n->entry_from = 0;
        look_new(n);
        break;
    case HIT_INSIDE: break;
    default: nothing_over(n), look_new(n); /* beside it: away with it */
    }
}
static void tapped(ink_app *a, int x, int y, int row) {
    books *n = a->me;
    box dark;
    int which, hit = books_hit(n, x, y, row, &dark, &which);
    if (n->word[0] && n->word_until) n->word[0] = 0, n->word_until = 0, look_new(n);
    if (n->asks) { if (hit == HIT_YES) answered(n); else { row_ends(n); if (n->where == READ) look_new(n); } return; }
    if (n->where == READ) { tapped_read(n, hit, which, x, y); return; }
    if (n->row_menu) { if (hit == HIT_MENU) do_row(n, n->doing[which]); else row_ends(n); return; }
    switch (hit) {
    case HIT_BACK: if (n->where == SHELF) ink_leave(a); else if (n->where == TYPE) type_ends(n, 0); else read_show(n); break;
    case HIT_ROW: if (n->where == SHELF) begin(n, n->file[which].path); else read_show(n), go(n, kept_page(&n->k.h, n->k.mark[which].at)); break;
    case HIT_SHARE_ALL: marks_share(n); break;
    case HIT_SAVE: type_ends(n, 1); break;
    case HIT_FIELD: text_place(&n->typed, which), keys_tell(n), look_new(n); break;
    default: break;
    }
}
static box thing(ink_app *a, int x, int y, int row) { box dark; int which; books_hit(a->me, x, y, row, &dark, &which); return dark; }
static void held(ink_app *a, int x, int y, int row) {
    books *n = a->me;
    box dark;
    int which;
    if (n->asks || n->row_menu) return;
    if (n->where != READ) { if (books_hit(n, x, y, row, &dark, &which) == HIT_ROW) menu_row(n, which); return; }
    if (n->over != OVER_NONE || !n->b.shown || n->b.shown->page != n->b.page || n->b.shown->bad) return;
    n->hold_x = x, n->hold_y = y;
    if (n->b.shown->read) choose(n, x, y); else n->waits = 1; /* its words come in a moment: book_there() */
}
static void other(ink_app *a, const wire *m) {
    books *n = a->me;
    int ends = m->kind == WIRE_DRAG_END || m->kind == WIRE_CANCEL, moves = m->kind == WIRE_DRAG || m->kind == WIRE_DRAG_BEGIN || m->kind == WIRE_DRAG_END, which;
    box dark;
    if (n->where != READ) return;
    if (m->kind == WIRE_DOUBLE) { tapped(a, m->at.x, m->at.y, -1); return; } /* quick taps turn page after page */
    if (n->waits && ends) n->waits = 2;
    if (n->waits && moves) n->hold_x = m->at.x, n->hold_y = m->at.y;
    if (n->holds) {
        if (moves) choose_to(n, m->at.x, m->at.y);
        if (ends) choice_ends(n);
    } else if (n->over == OVER_TOP && moves) {
        kit_slide s = slider(n);
        if (m->kind == WIRE_DRAG_BEGIN && books_hit(n, m->at.x - m->at.w, m->at.y - m->at.h, -1, &dark, &which) == HIT_SLIDER) n->slides_to = which;
        if (n->slides_to < 0) return;
        n->slides_to = kit_slider_level(&s, m->at.x);
        ink_change(a, (box){0, s.at.y - 8, ink_all(a).w, 130});
        if (ends) { int page = n->slides_to; n->slides_to = -1, go(n, page), look_new(n); }
    } else if (n->slides_to >= 0) n->slides_to = -1, look_new(n);
}
static int back(ink_app *a) { /* one thing at a time, the last one first */
    books *n = a->me;
    if (n->asks || n->row_menu) { row_ends(n); if (n->where == READ) look_new(n); }
    else if (n->where == TYPE) type_ends(n, 0);
    else if (n->where == MARKS) read_show(n);
    else if (n->where == READ && n->over != OVER_NONE && n->over != OVER_TOP) nothing_over(n), look_new(n);
    else if (n->where == READ) leave_book(n);
    else return 0;
    return 1;
}

/* ---- coming and going ---- */

/* "read NAME", NAME that of the file in our folder; or "shelf". */
static void hide(ink_app *a, char place[WIRE_TEXT]) {
    books *n = a->me;
    char name[32];
    if (n->where == TYPE && n->typing == FOR_NOTE) keep_note(n);
    save(n), alarm_set(n);
    if (n->where == SHELF) { snprintf(place, WIRE_TEXT, "shelf"); return; }
    kept_name(n->k.h.path, name), snprintf(place, WIRE_TEXT, "read %s", name);
}
static void turned(books *n) { /* he turned the page in the Control Panel. The new one is drawn before he sees anything */
    n->k.h.look.turned = n->a->turned, kept_kind_save(n->own, n->kind, &n->k.h.look), changed(n, 1);
    nothing_over(n), book_shape(n), book_waits(n, TURN_MS), look_new(n);
}
static void show(ink_app *a, const char *place, int kind) {
    books *n = a->me;
    char name[32];
    char path[KEEP_PATH];
    kept_head h;
    struct stat s;
    if (ink_file_given(a, path, sizeof path)) { /* Files opened Books with it. If he may not leave the book he is in, that one stays */
        if (n->where == TYPE) type_ends(n, 0);
        if (n->where == SHELF) shelf_show(n, 0); else if (!leave_book(n)) return;
        begin(n, path), book_waits(n, 2 * TURN_MS);
        return;
    }
    if (kind == WIRE_NEW) {
        int reads = sscanf(place, "read %31s", name) == 1 && !strchr(name, '/') && kept_read(n->own, name, &h);
        shelf_show(n, a->place);
        if (reads && !stat(h.path, &s)) begin(n, h.path), book_waits(n, 2 * TURN_MS);
        return;
    }
    if (n->where == SHELF) { if (!n->asks && !n->row_menu && !n->b.job) shelf_show(n, INK_STAY); return; }
    if (n->where != READ) return;
    if (stat(n->k.h.path, &s)) { shelf_show(n, 0), line_say(n, "This file is no longer there."); return; }
    if (s.st_mtime != n->disk_time || s.st_size != n->disk_size) { save(n), nothing_over(n), begin(n, n->k.h.path), book_waits(n, TURN_MS); return; } /* a newer one lies there */
    if (a->turned != n->k.h.look.turned) turned(n);
}
static void arrived(ink_app *a, const char *folder) {
    books *n = a->me;
    (void)folder;
    if (n->where == SHELF && !n->asks && !n->row_menu) shelf_show(n, INK_STAY);
}
static void readable(ink_app *a, int fd) { (void)fd, book_answers(a->me), alarm_set(a->me); }
static void timer(ink_app *a) {
    books *n = a->me;
    double now = now_ms();
    if (n->word_until && now >= n->word_until) n->word[0] = 0, n->word_until = 0, look_new(n);
    if (n->line_until && now >= n->line_until) line_say(n, "");
    if (n->slow_at && now >= n->slow_at) { char t[40]; n->slow_at = 0, snprintf(t, sizeof t, "Page %d", n->b.page + 1), say_there(n, t, 0); }
    if (n->save_at && now >= n->save_at) save(n);
    if (n->e.asked && now >= n->e.since + LOST_MS) engine_stop(&n->e), book_answers(n);
    alarm_set(n);
}
static void quit(ink_app *a) { books *n = a->me; if (n->where == TYPE && n->typing == FOR_NOTE) keep_note(n); save(n), engine_stop(&n->e), dict_close(&n->d); }

static int start(books *n, ink_app *a) { /* 0: no memory */
    n->a = a, n->watched = n->e.to = n->e.from = -1, n->slides_to = -1, n->chosen = no_words;
    snprintf(n->docs, sizeof n->docs, "%s", from_env("INK_BOOKS", "/mnt/us/documents"));
    snprintf(n->own, sizeof n->own, "%s", from_env("INK_BOOKS_OWN", "/mnt/us/linux/books"));
    snprintf(n->before, sizeof n->before, "%s", from_env("INK_BOOKS_BEFORE", "/mnt/us/linux/reader"));
    snprintf(n->trash, sizeof n->trash, "%s", from_env("INK_TRASH", "/mnt/us/.trash"));
    snprintf(n->e.dir, sizeof n->e.dir, "%s", from_env("INK_BOOKS_WORK", "/tmp/ink-books")), mkdir(n->e.dir, 0700);
    n->e.program = from_env("INK_MUTOOL", "mutool"), n->e.script = from_env("INK_BOOKS_SCRIPT", "/root/chalk/books.js");
    n->work_room = 2 * MARKS_ROOM + MARKS_MOST * 64 + 2 * CLIP_SIDE + 4096;
    return book_memory(n) && text_open(&n->typed, NOTE_MOST, TEXT_ONE_LINE) && clip_open(&n->clip, MARKS_ROOM + MARKS_MOST * 64) && (n->work = malloc((size_t)n->work_room));
}
const ink_calls books_calls = {.show = show, .draw = books_draw, .strip = books_strip, .thing = thing, .tapped = tapped, .held = held, .back = back, .typed = typed, .other = other, .hide = hide, .quit = quit, .timer = timer, .readable = readable, .arrived = arrived};
int main(void) {
    static ink_app a;
    static books n;
    return start(&n, &a) ? ink_run(&a, &books_calls, &n) : 1;
}
