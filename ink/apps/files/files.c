/* files.c: what he does in Files. Whatever changes something on the drive goes through fsys.c, whose rules are the only ones: this file only asks, and tells him what became of it.
 * After a change the page or the paper is made new, or only the rows that look different. */
#include "files.h"
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

static const char *const ACT_NAME[ACTS] = {[ACT_OPEN] = "Open", [ACT_RENAME] = "Rename", [ACT_MOVE] = "Move", [ACT_SHARE] = "Share", [ACT_DELETE] = "Delete"};

static double now_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static const char *from_env(const char *name, const char *usual) { const char *v = getenv(name); return v && *v ? v : usual; }
static const char *base(const char *path) { const char *s = strrchr(path, '/'); return s ? s + 1 : path; }
static void parent_of(char *path) { char *s = strrchr(path, '/'); if (s && s > path) *s = 0; }
static int is_root(const files *n) { return !strcmp(n->dir, n->fs.root); }
static const char *things(int k, char out[24]) { if (k == 1) return "1 item"; snprintf(out, 24, "%d items", k); return out; }
static int has_paper(const files *n) { return n->page == LIST || n->page == TRASH || n->page == READ; }
static int dir_locked(const files *n) { char up[FS_PATH]; if (is_root(n)) return 0; snprintf(up, sizeof up, "%s", n->dir), parent_of(up); return fs_locked(&n->fs, up, base(n->dir)); }

/* ---- the page ---- */

static void paper_new(files *n, int place) { /* all of it, in its window */
    if (!has_paper(n)) { ink_paper(n->a, (box){0, 0, 0, 0}, 0, INK_STAY); return; }
    int rows = files_rows(n), most = rows - files_window(n).h;
    if (place != INK_STAY) place = place > most ? most : place < 0 ? 0 : place;
    ink_paper(n->a, files_window(n), rows, place);
}
static void page_new(files *n, int place) { paper_new(n, place), ink_change(n->a, ink_all(n->a)); }
static void row_new(files *n, int i) { if (i >= 0) { box b = row_box(n, i); ink_rows(n->a, b.y, b.y + b.h); } }
static void header_new(files *n) { ink_change(n->a, (box){0, 0, ink_all(n->a).w, TOP}); }

/* One alarm for all that waits: the line that goes by itself, and the look at the folder. Only while he sees the app. */
static void alarm_set(files *n) {
    double t = n->line_until, now = now_ms();
    if (!n->a->visible) return;
    if ((n->page == LIST || n->page == TRASH) && (!t || n->watch_at < t)) t = n->watch_at;
    ink_timer(n->a, !t ? -1 : t > now ? (int)(t - now) + 1 : 0);
}
/* ms 0: it stays until something else is said */
static void line_set(files *n, const char *says, double ms, int undo) {
    snprintf(n->line, sizeof n->line, "%s", says);
    n->line_until = says[0] && ms ? now_ms() + ms : 0, n->undo = says[0] && undo;
}
static void line_say(files *n, const char *says, double ms, int undo) {
    int moves = !says[0] != !n->line[0];
    line_set(n, says, ms, undo);
    if (moves) page_new(n, INK_STAY); else ink_change(n->a, line_box(n));
    alarm_set(n);
}

static void tell(files *n, const char *words) { line_say(n, words, LINE_MS, 0); } /* something he should know, for a while */

/* ---- what lies over the paper ---- */

static void over_away(files *n) {
    if (!n->over) return;
    box b = over_changed(n), up = over_header(n);
    n->over = OVER_NONE, ink_rows(n->a, b.y, b.y + b.h);
    if (!box_empty(up)) ink_change(n->a, up);
}
static void over_show(files *n, int over, box thing, int row) {
    over_away(n);
    n->over = over, n->over_thing = n->menu.thing = thing, n->over_row = row, n->menu.top = n->a->place, n->over_h = n->a->place + files_window(n).h;
    box b = over_changed(n), up = over_header(n);
    ink_rows(n->a, b.y, b.y + b.h);
    if (!box_empty(up)) ink_change(n->a, up);
}
static box row_thing(const files *n, int i) { return kit_row_face(row_box(n, i)); }
static box header_thing(const files *n, int tool) { box b = tool_box(n, tool); b.y += n->a->place - files_window(n).y; return b; } /* counted in rows of the paper, like all that lies over it; it is above its first row */
static void ask_open(files *n, int ask, box thing, int row) { n->ask = ask, over_show(n, OVER_ASK, thing, row); }

/* ---- the list ---- */

static int in_moved(const files *n, const char *name) { for (int i = 0; i < n->moved_n; i++) if (!strcmp(n->moved[i], name)) return 1; return 0; }
static void list_read(files *n) {
    int got;
    while ((got = fs_list(&n->fs, n->dir, n->item, FS_MOST, &n->total)) < 0 && !is_root(n)) parent_of(n->dir); /* the folder is gone: the nearest one that is not */
    n->many = got < 0 ? 0 : got, n->swiped = -1, n->count = 0, n->over = OVER_NONE, n->stamp = fs_stamp(n->dir), n->system = dir_locked(n);
    memset(n->chosen, 0, sizeof n->chosen);
    if (!n->moving) return;
    int kept = 0; /* where things are to go: only folders, and not those that are moving */
    for (int i = 0; i < n->many; i++) if (n->item[i].kind == KIND_FOLDER && !(!strcmp(n->dir, n->moved_from) && in_moved(n, n->item[i].name))) n->item[kept++] = n->item[i];
    n->many = kept;
}
static void list_show(files *n, int place) {
    n->page = LIST, list_read(n);
    if (n->total > n->many && !n->moving && !n->line[0]) line_set(n, "This folder has more items than can be shown.", 0, 0);
    for (int i = 0; n->came_from[0] && i < n->many; i++) if (!strcmp(n->item[i].name, n->came_from)) place = i > 0 ? (i - 1) * KIT.row_two : 0;
    n->came_from[0] = 0;
    page_new(n, place), alarm_set(n);
}
static void junk_read(files *n) {
    int got = fs_trash_list(&n->fs, n->junk, FS_MOST);
    n->junk_many = got < 0 ? 0 : got, n->swiped = -1, n->count = 0, n->over = OVER_NONE, n->stamp = fs_stamp(n->fs.trash);
    memset(n->chosen, 0, sizeof n->chosen);
}
static void trash_show(files *n, int place) { n->page = TRASH, junk_read(n), page_new(n, place), alarm_set(n); }

static void swipe_away(files *n) { int i = n->swiped; n->swiped = -1, row_new(n, i); }
static void choose_start(files *n) { n->choosing = 1, n->count = 0, memset(n->chosen, 0, sizeof n->chosen), page_new(n, INK_STAY); }
static void choose_end(files *n) { n->choosing = n->count = 0, memset(n->chosen, 0, sizeof n->chosen), page_new(n, INK_STAY); }
static void choose(files *n, int i) { n->chosen[i] ^= 1, n->count += n->chosen[i] ? 1 : -1, row_new(n, i), header_new(n); }

static void enter(files *n, const char *name) {
    char path[FS_PATH];
    snprintf(path, sizeof path, "%s/%s", n->dir, name);
    if (!fs_inside(&n->fs, path) || fs_stamp(path) < 0) { tell(n, "This folder can't be opened."); return; }
    snprintf(n->dir, sizeof n->dir, "%s", path), n->came_from[0] = 0, line_set(n, "", 0, 0);
    list_show(n, 0);
}
static void up(files *n) {
    snprintf(n->came_from, sizeof n->came_from, "%s", base(n->dir)), parent_of(n->dir), line_set(n, "", 0, 0);
    list_show(n, 0);
}

/* ---- what he picked: the things of a row, or all that are chosen ---- */

static int picked(const files *n, int row, int idx[FS_MOST]) {
    int k = 0;
    if (row >= 0) idx[k++] = row;
    else for (int i = 0; i < n->many; i++) if (n->chosen[i]) idx[k++] = i;
    return k;
}

static void delete_do(files *n, int row) {
    int idx[FS_MOST], k = picked(n, row, idx), moved;
    const char *name[FS_MOST];
    char many[24], text[160];
    for (int i = 0; i < k; i++) name[i] = n->item[idx[i]].name;
    moved = fs_trash_put(&n->fs, n->dir, name, k, n->undone);
    for (int i = 0, j = 0; i < k; i++) if (n->undone[i][0]) memmove(n->undone[j++], n->undone[i], FS_ID);
    n->undone_n = moved, n->choosing = 0;
    if (!moved) snprintf(text, sizeof text, "That can't be deleted.");
    else if (moved == k) snprintf(text, sizeof text, k == 1 ? "Moved to Trash." : "%s moved to Trash.", things(k, many));
    else snprintf(text, sizeof text, "%s moved to Trash. %d couldn't be deleted.", things(moved, many), k - moved);
    line_set(n, text, LINE_MS, moved > 0), list_show(n, INK_STAY);
}
static void back_words(files *n, int back, int elsewhere, char *text, size_t room) {
    char many[24];
    if (!back) snprintf(text, room, "That can't be put back.");
    else if (elsewhere) snprintf(text, room, "Put back. %s went to the main folder instead.", things(elsewhere, many));
    else snprintf(text, room, "Put back.");
    (void)n;
}
static void undo_do(files *n) {
    const char *ids[FS_MOST];
    char text[160];
    int elsewhere;
    for (int i = 0; i < n->undone_n; i++) ids[i] = n->undone[i];
    back_words(n, fs_trash_back(&n->fs, ids, n->undone_n, &elsewhere), elsewhere, text, sizeof text);
    n->undone_n = 0, line_set(n, text, LINE_MS, 0), list_show(n, INK_STAY);
}
static void put_back(files *n) {
    const char *ids[FS_MOST];
    char text[160];
    int elsewhere, k = 0;
    for (int i = 0; i < n->junk_many; i++) if (n->chosen[i]) ids[k++] = n->junk[i].id;
    back_words(n, fs_trash_back(&n->fs, ids, k, &elsewhere), elsewhere, text, sizeof text);
    line_set(n, text, LINE_MS, 0), trash_show(n, INK_STAY);
}
static void empty_trash(files *n) {
    line_set(n, fs_trash_empty(&n->fs) ? "Some items couldn't be deleted." : "The Trash is empty.", LINE_MS, 0);
    trash_show(n, 0);
}

static int shareable(const fs_item *it) { return it->kind != KIND_FOLDER && it->kind != KIND_LINK && !fs_secret(it->name); }
static void share_do(files *n, int row) {
    int idx[FS_MOST], k = picked(n, row, idx), more = 0, folders = 0;
    char goes[FS_MOST], path[FS_PATH];
    for (int i = 0; i < k; i++) {
        const fs_item *it = &n->item[idx[i]];
        snprintf(path, sizeof path, "%s/%s", n->dir, it->name);
        goes[i] = fs_inside(&n->fs, n->dir) && shareable(it) && strlen(path) + strlen(it->name) + 2 < WIRE_TEXT, more += goes[i], folders += it->kind == KIND_FOLDER;
    }
    int sent = more;
    for (int i = 0; i < k; i++) {
        if (!goes[i]) continue;
        snprintf(path, sizeof path, "%s/%s", n->dir, n->item[idx[i]].name);
        ink_share_file(n->a, path, n->item[idx[i]].name, --more);
    }
    if (folders) tell(n, "Only files can be shared, not folders.");
    else if (!sent) tell(n, "That can't be shared.");
    if (n->choosing) choose_end(n); else if (n->swiped >= 0) swipe_away(n);
}

/* ---- moving: the list shows only folders, and the header says where it goes ---- */

static void move_start(files *n, int row) {
    int idx[FS_MOST], k = picked(n, row, idx);
    n->moved_n = 0;
    for (int i = 0; i < k && n->moved_n < MOVE_MOST; i++) if (!fs_stays(&n->fs, n->dir, n->item[idx[i]].name)) snprintf(n->moved[n->moved_n++], FS_NAME, "%s", n->item[idx[i]].name);
    if (!n->moved_n) { tell(n, "That can't be moved."); return; }
    if (n->moved_n < k) line_set(n, "Some items are protected and stay where they are.", LINE_MS, 0);
    snprintf(n->moved_from, sizeof n->moved_from, "%s", n->dir), n->list_place = n->a->place, n->moving = 1, n->choosing = 0;
    list_show(n, 0);
}
static void move_end(files *n) { /* back to where it began */
    n->moving = n->moved_n = 0, snprintf(n->dir, sizeof n->dir, "%s", n->moved_from), line_set(n, "", 0, 0);
    list_show(n, n->list_place);
}
static void move_here(files *n) {
    char out[FS_NAME], text[160], many[24];
    int ok = 0, renamed = 0, bad = 0;
    for (int i = 0; i < n->moved_n; i++) {
        if (fs_move(&n->fs, n->moved_from, n->moved[i], n->dir, out)) bad++;
        else ok++, renamed += !!strcmp(out, n->moved[i]);
    }
    if (!ok) snprintf(text, sizeof text, "That can't be moved here.");
    else if (bad) snprintf(text, sizeof text, "Moved %s. %d couldn't be moved.", things(ok, many), bad);
    else if (renamed) snprintf(text, sizeof text, "Moved. %d got a new name, because the name was taken.", renamed);
    else snprintf(text, sizeof text, ok == 1 ? "Moved." : "Moved %s.", things(ok, many));
    n->moving = n->moved_n = 0, line_set(n, text, LINE_MS, 0);
    list_show(n, 0);
}

/* ---- opening ---- */

static void hand_over(files *n, const char *app, const char *path) { if (!ink_open_file(n->a, app, path)) tell(n, "That can't be opened right now."); }
static void rows_of_text(files *n) { /* where each row of the text begins and ends: at a line end, or at a space, or where no more letters fit */
    int length = n->body_n, wide = text_wide(n->a);
    n->body_rows = 0;
    for (int i = 0; i < length; i++) if (!n->body[i]) n->body[i] = '\n'; /* where lines ended the last time, on a page of the other shape */
    for (int at = 0, end; at < length && n->body_rows < READ_LINES; at = end + 1) {
        char *nl = memchr(n->body + at, '\n', (size_t)(length - at));
        end = nl ? (int)(nl - n->body) : length, n->body[end] = 0;
        int off = at;
        do {
            int rest = end - off, fit = kit_count(KIT_PLAIN, READ_PX, n->body + off, wide), cut = fit;
            if (fit < rest) {
                while (cut > 0 && n->body[off + cut] != ' ') cut--;
                if (cut <= 0) cut = fit > 0 ? fit : 1; /* no space: where it stops fitting, but always one letter */
                while (cut < rest && ((unsigned char)n->body[off + cut] & 0xC0) == 0x80) cut++;
            } else cut = rest;
            if (n->body_rows == READ_LINES) { n->body_cut = 1; break; }
            n->row_at[n->body_rows] = off, n->row_len[n->body_rows++] = cut;
            off += cut + (off + cut < end && n->body[off + cut] == ' ');
        } while (off < end);
    }
}
/* He turned the page: the text breaks elsewhere, and what stood at the top stands there again. While he does not scroll it is the same byte at every turn, so nothing creeps. */
static void text_turned(files *n) {
    int row = (n->a->place - READ_ROW) / READ_ROW, last = n->body_rows - 1;
    if (n->a->place != n->top_place) {
        if (n->a->place < READ_ROW || last < 0) n->top = -1, n->top_off = n->a->place;
        else row = row < last ? row : last, n->top = n->row_at[row], n->top_off = n->a->place - READ_ROW - row * READ_ROW;
    }
    rows_of_text(n);
    for (row = 0; row + 1 < n->body_rows && n->row_at[row + 1] <= n->top; row++) {}
    page_new(n, n->top < 0 ? n->top_off : READ_ROW + row * READ_ROW + n->top_off), n->top_place = n->a->place;
}
static void show_text(files *n, const char *name) {
    char path[FS_PATH];
    struct stat st;
    snprintf(path, sizeof path, "%s/%s", n->dir, name);
    int fd = open(path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC), got = 0; /* a pipe must not make him wait */
    if (fd < 0 || fstat(fd, &st) || !S_ISREG(st.st_mode)) { if (fd >= 0) close(fd); tell(n, "This file can't be opened."); return; }
    for (ssize_t r; got < READ_MOST && (r = read(fd, n->body + got, (size_t)(READ_MOST - got))) > 0;) got += (int)r;
    close(fd);
    int tabs = 0;
    for (int i = 0; i < got; i++) { if (n->body[i] == '\t') for (int k = 0; k < 4; k++) n->scratch[tabs++] = ' '; else n->scratch[tabs++] = n->body[i]; }
    int length = text_clean(n->body, (int)sizeof n->body - 1, n->scratch, tabs, 1);
    if (length < 0) { tell(n, "This file can't be shown."); return; }
    n->body_cut = st.st_size > READ_MOST, n->body_n = length, n->top_place = -1, rows_of_text(n);
    n->list_place = n->a->place, n->page = READ, snprintf(n->name, sizeof n->name, "%s", name);
    line_set(n, n->body_cut ? "Only the first part of this file is shown." : "", 0, 0);
    page_new(n, 0);
}
static void show_picture(files *n, const char *name) {
    char path[FS_PATH];
    snprintf(path, sizeof path, "%s/%s", n->dir, name);
    int why = picture_load(&n->pic, path);
    if (why) { tell(n, why == PIC_BIG ? "This picture is too big to show." : why == PIC_BAD ? "This picture can't be shown." : "This picture can't be opened."); return; }
    n->list_place = n->a->place, n->page = PICTURE, snprintf(n->name, sizeof n->name, "%s", name), line_set(n, "", 0, 0);
    page_new(n, 0);
}
static void open_row(files *n, int i) {
    const fs_item *it = &n->item[i];
    char path[FS_PATH];
    snprintf(path, sizeof path, "%s/%s", n->dir, it->name);
    if (it->kind == KIND_FOLDER) { enter(n, it->name); return; }
    if (!fs_inside(&n->fs, n->dir)) { tell(n, "This file can't be opened."); return; } /* a part of the way may have become a link since the folder was read */
    if (it->kind == KIND_LINK) tell(n, "Links can't be opened here.");
    else if (fs_secret(it->name)) tell(n, "This file is private. It can't be opened.");
    else if (it->kind == KIND_TEXT) show_text(n, it->name);
    else if (it->kind == KIND_PICTURE) show_picture(n, it->name);
    else if (it->kind == KIND_BOOK) hand_over(n, "books", path);
    else if (it->kind == KIND_FILM) hand_over(n, "video", path);
    else tell(n, "This kind of file can't be opened here.");
}

/* ---- the menu beside a row ---- */

static void menu_open(files *n, int i) {
    const fs_item *it = &n->item[i];
    int plain = it->kind != KIND_LINK && !fs_secret(it->name), k = 0, acts[ACTS];
    if (plain) acts[k++] = ACT_OPEN;
    if (!it->locked) acts[k++] = ACT_RENAME, acts[k++] = ACT_MOVE;
    if (plain && !it->locked) acts[k++] = ACT_SHARE;
    if (!it->locked) acts[k++] = ACT_DELETE;
    if (!k) return;
    for (int j = 0; j < k; j++) n->menu_act[j] = acts[j], n->menu_words[j] = ACT_NAME[acts[j]];
    n->menu = (kit_menu){.tool = n->menu_words, .n = k};
    over_show(n, OVER_MENU, row_thing(n, i), i);
}
static void rename_start(files *n, int i);
static void do_act(files *n, int act, int row) {
    over_away(n);
    if (act == ACT_OPEN) open_row(n, row);
    else if (act == ACT_RENAME) rename_start(n, row);
    else if (act == ACT_MOVE) move_start(n, row);
    else if (act == ACT_SHARE) share_do(n, row);
    else if (act == ACT_DELETE) ask_open(n, ASK_DELETE, row_thing(n, row), row);
}

/* ---- a new name ---- */

static void keys_tell(files *n) {
    char before[FS_NAME * 2], after[FS_NAME * 2];
    text_near(&n->edit, before, after, sizeof before);
    ink_keys(n->a, INK_ADDRESS, before, after); /* not the one for prose: it would correct a name */
}
static void typed_new(files *n) { text_read(&n->edit, 0, n->edit.len, n->typed, sizeof n->typed), ink_change(n->a, field_box(n)), keys_tell(n); }
static void rename_start(files *n, int i) {
    snprintf(n->name, sizeof n->name, "%s", n->item[i].name), text_set(&n->edit, n->name, (int)strlen(n->name));
    n->list_place = n->a->place, n->page = RENAME, n->keys = 1, line_set(n, "", 0, 0);
    text_read(&n->edit, 0, n->edit.len, n->typed, sizeof n->typed);
    page_new(n, 0), keys_tell(n);
}
static void rename_end(files *n) { n->keys = 0, ink_keys(n->a, INK_NO_KEYS, "", ""), line_set(n, "", 0, 0), list_show(n, n->list_place); }
static const char *bad_name_words(const char *name) {
    if (!*name) return "Please type a name.";
    if (name[0] == '.') return "A name can't begin with a dot.";
    if (strlen(name) > 255) return "That name is too long.";
    if (!strpbrk(name, "/\\:*?\"<>|")) return "That name can't be used.";
    return "A name can't have any of these: / \\ : * ? \" < > |";
}
static void rename_save(files *n) {
    char want[FS_NAME * 2], out[FS_NAME], text[160];
    int len = text_read(&n->edit, 0, n->edit.len, want, sizeof want), a = 0;
    while (len > 0 && want[len - 1] == ' ') want[--len] = 0; /* a drive does not keep spaces at the end */
    while (want[a] == ' ') a++;
    memmove(want, want + a, strlen(want + a) + 1);
    int why = fs_rename(&n->fs, n->dir, n->name, want, out);
    if (why == FS_BAD_NAME) { line_say(n, bad_name_words(want), LINE_MS, 0); return; }
    if (why == FS_OK && strcmp(out, want)) snprintf(text, sizeof text, "That name was taken. It's called \"%s\" now.", out);
    else snprintf(text, sizeof text, why == FS_OK ? "" : why == FS_LOCKED ? "This is protected and can't be renamed." : why == FS_MISSING ? "That has gone." : "It can't be renamed right now.");
    n->keys = 0, ink_keys(n->a, INK_NO_KEYS, "", ""), line_set(n, text, LINE_MS, 0);
    list_show(n, n->list_place);
}
static void typed(ink_app *a, int what, int count, int dx, int dy, const char *s) {
    files *n = a->me;
    int k = (int)strlen(s), did = 1;
    (void)dy;
    if (n->page != RENAME) return;
    if (what == TYPED_ENTER) { rename_save(n); return; }
    if (what == TYPED_NONE || what == TYPED_TEXT) did = text_put(&n->edit, now_ms(), s, k);
    else if (what == TYPED_DELETE) did = text_back(&n->edit, now_ms(), count > 0 ? count : 1);
    else if (what == TYPED_REPLACE) did = text_swap(&n->edit, now_ms(), count, s, k);
    else if (what == TYPED_MOVE) text_step(&n->edit, dx, 0);
    else if (what == TYPED_KEY) text_key(&n->edit, now_ms(), s);
    if (!did && k && what != TYPED_KEY) { tell(n, "That name is too long."); return; }
    if (n->line[0]) line_say(n, "", 0, 0);
    typed_new(n);
}

/* ---- fingers ---- */

static int go_back(files *n) { /* one thing at a time, the last one first. 0: there is nothing to go back to */
    if (n->over) over_away(n);
    else if (n->page == RENAME) rename_end(n);
    else if (n->page == READ || n->page == PICTURE) line_set(n, "", 0, 0), list_show(n, n->list_place);
    else if (n->page == TRASH) line_set(n, "", 0, 0), list_show(n, n->list_place);
    else if (n->swiped >= 0) swipe_away(n);
    else if (n->choosing) choose_end(n);
    else if (is_root(n)) { if (!n->moving) return 0; move_end(n); }
    else up(n);
    return 1;
}
static int back(ink_app *a) { return go_back(a->me); }

static void tool_tapped(files *n, int tool) { /* 1 to 3, as the header shows them */
    if (n->page == RENAME) { if (tool == 2) rename_end(n); else rename_save(n); }
    else if (n->page == TRASH) { if (tool == 2) put_back(n); else ask_open(n, ASK_EMPTY, header_thing(n, 3), -1); }
    else if (n->moving) { if (tool == 2) move_end(n); else move_here(n); }
    else if (n->choosing) { if (tool == 1) share_do(n, -1); else if (tool == 2) move_start(n, -1); else ask_open(n, ASK_DELETE, header_thing(n, 3), -1); }
    else choose_start(n);
}
static void tapped(ink_app *a, int x, int y, int row) {
    files *n = a->me;
    box dark;
    int which, hit = files_hit(n, x, y, row, &dark, &which);
    if (n->page == PICTURE) { go_back(n); return; }
    if (n->over) {
        int ask = n->ask, at = n->over_row;
        if (hit != HIT_YES && hit != HIT_MENU) { over_away(n); return; }
        if (hit == HIT_MENU) { do_act(n, n->menu_act[which], at); return; }
        over_away(n);
        if (ask == ASK_EMPTY) empty_trash(n); else delete_do(n, at);
        return;
    }
    if (n->line_until && hit != HIT_UNDO) line_say(n, "", 0, 0);
    if (n->swiped >= 0 && hit != HIT_ROW_SHARE && hit != HIT_ROW_DELETE && hit != HIT_BACK) { swipe_away(n); return; }
    switch (hit) {
    case HIT_BACK: if (!go_back(n)) ink_leave(a); break;
    case HIT_TOOL1: case HIT_TOOL2: case HIT_TOOL3: tool_tapped(n, hit - HIT_BACK); break;
    case HIT_UNDO: undo_do(n); break;
    case HIT_FIELD: text_unmark(&n->edit), text_place(&n->edit, which), typed_new(n); break;
    case HIT_ROW_SHARE: share_do(n, which); break;
    case HIT_ROW_DELETE: ask_open(n, ASK_DELETE, row_thing(n, which), which); break;
    case HIT_ROW:
        if (n->page == TRASH || (n->choosing && !trash_row(n, which))) choose(n, which);
        else if (trash_row(n, which)) n->list_place = a->place, line_set(n, "", 0, 0), trash_show(n, 0);
        else open_row(n, which);
        break;
    default: break;
    }
}
static box thing(ink_app *a, int x, int y, int row) { box dark; int which; files_hit(a->me, x, y, row, &dark, &which); return dark; }
static void held(ink_app *a, int x, int y, int row) {
    files *n = a->me;
    box dark;
    int which, hit = files_hit(n, x, y, row, &dark, &which);
    if (hit != HIT_ROW || n->swiped >= 0 || n->over) return;
    if (n->page == TRASH || n->choosing) { if (!trash_row(n, which)) choose(n, which); }
    else if (!trash_row(n, which)) menu_open(n, which);
}
static void other(ink_app *a, const wire *m) {
    files *n = a->me;
    box dark;
    int which, ends = m->kind == WIRE_DRAG_END;
    if (n->page != LIST || n->choosing || n->moving || n->over) return;
    if (m->kind == WIRE_FORWARD || (ends && m->at.w <= -80 && -m->at.w > 2 * abs(m->at.h))) { /* FORWARD: it began at the right edge. No list has a page after it */
        if (n->swiped >= 0) swipe_away(n);
        if (m->value >= 0 && files_hit(n, 400, 0, m->value, &dark, &which) == HIT_ROW && !trash_row(n, which)) n->swiped = which, row_new(n, which);
    } else if (ends && m->at.w >= 80) swipe_away(n);
}
static void moved(ink_app *a, int place) { files *n = a->me; (void)place; if (n->over == OVER_ASK && n->over_row < 0) over_away(n); } /* its tip pointed at a button of the header that is no longer beside it */

/* ---- coming and going ---- */

static void watch(files *n) { /* something new may have come to the folder; not while he is choosing or answering, the rows would move under his finger */
    if (n->over || n->choosing || n->swiped >= 0) return;
    if (n->page == LIST && fs_stamp(n->dir) != n->stamp) list_show(n, INK_STAY);
    else if (n->page == TRASH && fs_stamp(n->fs.trash) != n->stamp) trash_show(n, INK_STAY);
}
static void timer(ink_app *a) {
    files *n = a->me;
    double now = now_ms();
    if (!a->visible) return;
    if (n->line_until && now >= n->line_until) line_say(n, "", 0, 0);
    if (now >= n->watch_at) n->watch_at = now + WATCH_MS, watch(n);
    alarm_set(n);
}
static void hide(ink_app *a, char place[WIRE_TEXT]) {
    files *n = a->me;
    if (n->page == RENAME) n->keys = 0;
    if (n->page == TRASH) snprintf(place, WIRE_TEXT, "trash");
    else if (n->page == LIST && !n->moving) snprintf(place, WIRE_TEXT, "list %.400s", n->dir);
    else snprintf(place, WIRE_TEXT, "from %d %.400s", n->list_place, n->moving ? n->moved_from : n->dir); /* what he was doing with a thing is not kept; where he was is. The row that Ink keeps is one of the text he read */
}
static void show(ink_app *a, const char *place, int kind) {
    files *n = a->me;
    ink_can_turn(a, 1);
    int other = n->turned != a->turned;
    n->turned = a->turned, n->watch_at = now_ms() + WATCH_MS;
    if (kind == WIRE_NEW) {
        int row = a->place, at = 0;
        if (!strncmp(place, "list ", 5)) at = 5; else sscanf(place, "from %d %n", &row, &at);
        if (at && fs_inside(&n->fs, place + at) && fs_stamp(place + at) >= 0) snprintf(n->dir, sizeof n->dir, "%s", place + at);
        if (!strcmp(place, "trash")) { trash_show(n, a->place); return; }
        list_show(n, row);
        return;
    }
    if (other) { n->over = OVER_NONE; if (n->page == READ) text_turned(n); else page_new(n, INK_STAY); }
    if (n->page == RENAME) { n->keys = 1, keys_tell(n); return; } /* the keyboard is gone while he was away */
    if ((n->page == LIST || n->page == TRASH) && !n->over && !n->choosing && n->swiped < 0) {
        if (n->page == LIST) list_show(n, INK_STAY); else trash_show(n, INK_STAY);
    }
    alarm_set(n);
}

int files_start(files *n, ink_app *a) { /* 0: no memory */
    n->a = a, n->swiped = -1;
    fs_open(&n->fs, from_env("INK_FILES_ROOT", "/mnt/us"), from_env("INK_FILES_TRASH", "/mnt/us/.trash"));
    snprintf(n->dir, sizeof n->dir, "%s", n->fs.root);
    return text_open(&n->edit, FS_NAME - 1, TEXT_ONE_LINE) && picture_open(&n->pic);
}
static void send_page(ink_app *a, int id) { /* the file he reads, all of it; the picture he looks at; or which folder it is */
    files *n = a->me;
    char path[FS_PATH + FS_NAME], *all = 0, *seen = 0;
    int file = n->page == READ || n->page == PICTURE, first = a->place / READ_ROW, last = (a->place + files_window(n).h) / READ_ROW, seen_n = 0;
    ssize_t got = 0;
    struct stat st;
    if (n->page != LIST && !file) { ink_send(a, id, &(ink_seen){0}); return; }
    snprintf(path, sizeof path, file ? "%s/%s" : "%s", n->dir, n->name);
    if (n->page == READ && n->body_rows) {
        last = last < n->body_rows ? last : n->body_rows - 1, first = first < last ? first : last;
        int from = n->row_at[first];
        seen_n = n->row_at[last] + n->row_len[last] - from;
        if ((seen = malloc((size_t)seen_n + 1))) memcpy(seen, n->body + from, (size_t)seen_n); else seen_n = 0;
        for (int i = 0; i < seen_n; i++) if (!seen[i]) seen[i] = '\n'; /* where its rows were cut */
        int fd = open(path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC); /* here lies only as much of it as can be shown */
        if (fd >= 0 && !fstat(fd, &st) && st.st_size < INT32_MAX && (all = malloc((size_t)st.st_size + 1))) for (ssize_t r; got < st.st_size && (r = read(fd, all + got, (size_t)(st.st_size - got))) > 0;) got += r;
        if (fd >= 0) close(fd);
    }
    int short_of = n->page == READ && n->body_rows && (!all || got < st.st_size);
    ink_send(a, id, &(ink_seen){.title = file ? n->name : strrchr(n->dir, '/') ? strrchr(n->dir, '/') + 1 : n->dir, .from = path, .seen = seen, .seen_n = seen_n, .text = all, .text_n = (int)got, .missing = short_of ? "The file couldn't be read to its end." : ""});
    free(all), free(seen);
}
const ink_calls files_calls = {.show = show, .draw = files_draw, .strip = files_strip, .thing = thing, .tapped = tapped, .held = held, .back = back, .typed = typed, .other = other, .moved = moved, .hide = hide, .timer = timer, .send = send_page};
#ifndef FILES_NO_MAIN
int main(void) {
    static ink_app a;
    static files n;
    kit_open(from_env("INK_FONTS", "/root/chalk/fonts")); /* the rows of the text are measured before ink_run() */
    return files_start(&n, &a) ? ink_run(&a, &files_calls, &n) : 1;
}
#endif
