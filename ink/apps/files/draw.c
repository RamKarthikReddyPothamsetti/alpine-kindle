/* draw.c: what he sees of Files, and where each thing is. Places and sizes are those of Notes (and v1.0); all looks come from kit/. */
#include "files.h"
#include <stdio.h>
#include <string.h>
#include <time.h>

enum { UNDO_W = 150, FIELD_H = 120 };

/* ---- where things are ---- */

static int page_w(const files *n) { return ink_all(n->a).w; }
static int wide(const files *n) { return page_w(n) - 2 * EDGE; }
box files_window(const files *n) { int y = TOP + (n->line[0] ? LINE_H : 0); return (box){0, y, page_w(n), ink_free(n->a).h - y}; }
box line_box(const files *n) { return (box){0, TOP, page_w(n), LINE_H}; }
static box undo_box(const files *n) { return (box){page_w(n) - EDGE - UNDO_W, TOP + 6, UNDO_W, LINE_H - 12}; }
box field_box(const files *n) { return (box){EDGE, TOP + LINE_H + 40, wide(n), FIELD_H}; }
box row_box(const files *n, int i) { return (box){0, LIST_PAD + i * KIT.row_two, page_w(n), KIT.row_two}; }
/* The buttons of a swiped row end where every row ends. What is the system's cannot be deleted: there Share stands alone at the right. */
static box row_tool(const files *n, int i, int delete) { return (box){page_w(n) - KIT.right - (delete || n->item[i].locked ? 190 : 394), LIST_PAD + i * KIT.row_two + KIT.row_two / 2 - 42, 190, 90}; }
int trash_row(const files *n, int i) { return n->page == LIST && !n->moving && !n->choosing && !strcmp(n->dir, n->fs.root) && i == n->many; }
int rows_of_list(const files *n) { return n->page == TRASH ? n->junk_many : n->many + (trash_row(n, n->many) ? 1 : 0); }
int files_rows(const files *n) {
    int h = files_window(n).h, rows = n->page == READ ? 2 * READ_ROW + n->body_rows * READ_ROW : LIST_PAD + rows_of_list(n) * KIT.row_two;
    return rows > h ? rows : h;
}

/* ---- the words ---- */

static const char *base(const char *path) { const char *s = strrchr(path, '/'); return s ? s + 1 : path; }
static void tidy(const char *name, char out[FS_NAME * 3]) { int k = text_clean(out, FS_NAME * 3 - 1, name, (int)strlen(name), 0); out[k < 0 ? 0 : k] = 0; } /* a name from the drive may be anything */
static const char *title_of(const files *n, char out[FS_NAME * 3]) {
    if (n->page == READ) return tidy(n->name, out), out;
    if (n->page == TRASH) return "Trash";
    if (n->page == RENAME) return "Rename";
    if (!strcmp(n->dir, n->fs.root)) return "Files";
    return tidy(base(n->dir), out), out;
}
static void size_words(char *out, size_t room, long long bytes) {
    if (bytes < 1024) snprintf(out, room, "%lld B", bytes);
    else if (bytes < 1 << 20) snprintf(out, room, "%.1f KB", (double)bytes / 1024);
    else if (bytes < 1 << 30) snprintf(out, room, "%.1f MB", (double)bytes / (1 << 20));
    else snprintf(out, room, "%.1f GB", (double)bytes / (1 << 30));
}
static void count_words(char *out, size_t room, int count) { if (count < 0) out[0] = 0; else if (!count) snprintf(out, room, "Empty"); else snprintf(out, room, count == 1 ? "1 item" : "%d items", count); }
static void when_words(char *out, size_t room, time_t t, time_t now) {
    struct tm a, b, c;
    time_t was = now - 86400;
    localtime_r(&t, &a), localtime_r(&now, &b), localtime_r(&was, &c);
    if (a.tm_year == b.tm_year && a.tm_yday == b.tm_yday) strftime(out, room, "today, %H:%M", &a);
    else if (a.tm_year == c.tm_year && a.tm_yday == c.tm_yday) snprintf(out, room, "yesterday");
    else strftime(out, room, "%-d %b %Y", &a);
}
static int sign_of(int kind, int locked) {
    if (locked) return SIGN_LOCK;
    return (int[]){[KIND_FOLDER] = SIGN_FOLDER, [KIND_TEXT] = SIGN_PAGE, [KIND_BOOK] = SIGN_BOOK, [KIND_PICTURE] = SIGN_PICTURE, [KIND_FILM] = SIGN_FILM, [KIND_OTHER] = SIGN_PAGE, [KIND_LINK] = SIGN_PAGE}[kind];
}

/* ---- the header ---- */

static kit_head head(const files *n, char title[FS_NAME * 3]) {
    kit_head h = {.title = title_of(n, title), .w = page_w(n)};
    int none = !n->count;
    if (n->page == RENAME) return (kit_head){.title = h.title, .tool = {0, "Cancel", "Save"}, .w = h.w};
    if (n->page == TRASH) { h.tool[1] = "Put back", h.tool[2] = "Empty trash", h.state[1] = none ? KIT_NOT : KIT_FREE, h.state[2] = n->junk_many ? KIT_FREE : KIT_NOT; return h; }
    if (n->page == LIST && n->moving) { h.tool[1] = "Cancel", h.tool[2] = "Move here", h.state[2] = strcmp(n->dir, n->moved_from) && !n->system ? KIT_FREE : KIT_NOT; return h; }
    if (n->page == LIST && n->choosing) {
        h.tool[0] = "Share", h.tool[1] = "Move", h.tool[2] = "Delete", h.state[0] = h.state[1] = h.state[2] = none ? KIT_NOT : KIT_FREE;
        snprintf(title, 64, "%d selected", n->count), h.title = title;
        if (kit_hand_width(title, KIT.title) > kit_header_box(&h, 1).x - 24 - KIT_TITLE_X) snprintf(title, 64, "%d", n->count); /* the three tools leave little room: the number says enough */
        return h;
    }
    if (n->page == LIST && n->many) h.tool[2] = "Select";
    return h;
}
box tool_box(const files *n, int tool) { char t[FS_NAME * 3]; kit_head h = head(n, t); return kit_header_box(&h, tool); }

/* ---- what lies over the paper: counted in rows of the paper, so it is drawn whole however the strips cut it ---- */

static paper over_paper(const files *n) { return page_paper(n->a, n->over_h); }
static kit_ask ask_of(const files *n) { return (kit_ask){.thing = n->over_thing, .yes = n->ask == ASK_EMPTY ? "Empty" : "Delete", .top = n->menu.top}; }
box over_changed(const files *n) {
    paper p = over_paper(n);
    kit_ask q = ask_of(n);
    return n->over == OVER_MENU ? kit_menu_changed(&p, &n->menu) : n->over == OVER_ASK ? kit_ask_changed(&p, &q) : (box){0, 0, 0, 0};
}
box over_header(const files *n) { /* what of it lies above the paper, on the page */
    const int y = files_window(n).y;
    if (n->over != OVER_ASK || n->over_thing.y >= n->a->place) return (box){0, 0, 0, 0};
    return (box){n->over_thing.x - 16, n->over_thing.y - n->a->place + y - 16, n->over_thing.w + 48, n->a->place - n->over_thing.y + 16};
}
static void over_draw(const files *n, paper *p, int from) {
    paper q = *p;
    q.px = p->px - (ptrdiff_t)from * p->stride, q.h = n->over_h, q.clip.y += from;
    if (n->over == OVER_MENU) kit_menu_draw(&q, &n->menu);
    if (n->over == OVER_ASK) { kit_ask s = ask_of(n); kit_ask_draw(&q, &s); }
}

/* ---- what is hit ---- */

/* A folder is a drawer (below), until he has swiped it. */
static int is_drawer(const files *n, int i) { return n->page == LIST && !trash_row(n, i) && n->item[i].kind == KIND_FOLDER && i != n->swiped; }
static box drawer_box(const files *n, int i) { const int up = i ? 0 : 8; box b = row_box(n, i); return (box){KIT.edge, b.y + up, b.w - 2 * KIT.edge, b.h - up}; }
box row_face(const files *n, int i) { return is_drawer(n, i) ? drawer_box(n, i) : kit_row_face(row_box(n, i)); }
int files_hit(files *n, int x, int y, int row, box *dark, int *which) {
    char t[FS_NAME * 3];
    paper page = over_paper(n);
    *dark = (box){0, 0, 0, 0}, *which = -1;
    if (n->over && row >= 0) {
        kit_ask s = ask_of(n);
        if (n->over == OVER_ASK) return (int[]){HIT_NONE, HIT_NO, HIT_YES}[1 + kit_ask_hit(&page, &s, x, row, dark)];
        *which = kit_menu_hit(&page, &n->menu, x, row, dark);
        return *which < 0 ? HIT_NONE : HIT_MENU;
    }
    if (row < 0) {
        if (y >= TOP && n->line[0] && n->undo && y < TOP + LINE_H && !kit_hit(undo_box(n), x, y)) return *dark = undo_box(n), HIT_UNDO;
        if (n->page == RENAME && (*which = kit_field_hit(&(kit_field){.at = field_box(n), .text = n->typed, .cursor = n->edit.cur}, x, y)) >= 0) return HIT_FIELD;
        if (y >= TOP || n->page == PICTURE) return HIT_NONE;
        kit_head h = head(n, t);
        int part = kit_header_hit(&h, x, y, dark);
        return part < 0 ? HIT_NONE : HIT_BACK + part;
    }
    if (n->page != LIST && n->page != TRASH) return HIT_NONE;
    int i = (row - LIST_PAD) / KIT.row_two;
    if (row < LIST_PAD || i >= rows_of_list(n)) return HIT_NONE;
    *which = i;
    if (i == n->swiped) {
        int tool = kit_nearest((box[]){row_tool(n, i, 0), row_tool(n, i, 1)}, n->item[i].locked ? 1 : 2, x, row);
        if (tool >= 0) { *dark = row_tool(n, i, tool); return HIT_ROW_SHARE + tool; }
    }
    *dark = is_drawer(n, i) ? drawer_box(n, i) : row_box(n, i);
    return HIT_ROW;
}

/* ---- rows ---- */

static void choose_mark(paper *p, int y, int on) { kit_check(p, KIT.picture_x, y, on); }
static void paint_row(files *n, paper *p, int i, int from, const kit_row *r, int tools) { /* tools: how many buttons a swiped row shows, 0: none */
    static const uint8_t nothing[2];
    static const kit_pic no_pic = {0, 0, 0, 0, nothing}; /* moves the words aside: the place is for the mark */
    kit_row row = *r;
    char name[200], second[200];
    int y = row_box(n, i).y - from, room = tools ? row_tool(n, i, 0).x - KIT.words_x - 24 : 0, choosing = n->page == TRASH || n->choosing;
    if (choosing) row.pic = &no_pic, row.sign = 0;
    if (tools) kit_fit(KIT_BOLD, KIT.name_px, row.name, room, name, sizeof name), kit_fit(KIT_PLAIN, KIT.second_px, row.second, room, second, sizeof second), row.name = name, row.second = second, row.right = 0;
    kit_row_draw(p, y, from, &row);
    if (choosing) choose_mark(p, y + KIT.row_two / 2 + 3, n->chosen[i]);
    for (int k = 0; k < tools; k++) { box b = row_tool(n, i, k); b.y -= from, kit_button(p, b, k ? "Delete" : "Share", KIT_FREE); }
}
/* A folder is a drawer of the cabinet: they stand right under each other, each with a plate for its name and a handle below it. */
static void drawer(files *n, paper *whole, int i, int from, const char *name, const char *many) {
    const box all = row_box(n, i);
    paper q = *whole, *p = &q;
    box b = drawer_box(n, i);
    b.y -= from;
    const box plate = {b.x + 28, b.y + 26, b.w - 56, 84};
    const float m = b.x + b.w / 2.f, y = plate.y + plate.h + 32.f;
    const int choosing = n->choosing, x = choosing ? KIT.words_x : plate.x + 28, wide = kit_width(KIT_PLAIN, KIT.second_px, many), base = plate.y + plate.h / 2 + 14;
    char fit[300];
    q.clip = box_cut(q.clip, (box){0, all.y - from, page_w(n), all.h + 8});
    if (box_empty(q.clip)) return;
    kit_ground(p, (box){0, all.y - from, page_w(n), all.h}, from);
    unsigned seed = 7;
    for (const char *c = name; *c; c++) seed = seed * 31 + (unsigned char)*c;
    kit_pen k = kit_take(p, seed % 4999 + 1);
    kit_block(&k, b, kit_deep(b.h), KIT.pen_hold, 0);
    kit_shape(&k, KIT_P({plate.x, plate.y}, {plate.x + plate.w, plate.y}, {plate.x + plate.w, plate.y + plate.h}, {plate.x, plate.y + plate.h}), 3, -1);
    if (n->item[i].locked) kit_disc(&k, m, y - 5, 10, 1), kit_shape(&k, KIT_P({m - 4, y}, {m + 4, y}, {m + 8, y + 18}, {m - 8, y + 18}), 1, 1); /* a keyhole: it is the system's */
    else kit_shape(&k, KIT_P({m - 60, y - 6}, {m + 60, y - 6}, {m + 60, y + 7}, {m - 60, y + 7}), 2, 1);
    kit_fit(KIT_BOLD, KIT.name_px, name, plate.x + plate.w - 28 - wide - 30 - x, fit, sizeof fit), kit_type(p, KIT_BOLD, KIT.name_px, x, base, fit, kit_now()->text);
    kit_type(p, KIT_PLAIN, KIT.second_px, plate.x + plate.w - 28 - wide, base - 2, many, kit_now()->text);
    if (choosing) kit_check(p, KIT.picture_x, plate.y + plate.h / 2, n->chosen[i]);
}
static void list_rows(files *n, paper *p, int from, int to) {
    time_t now = time(0);
    if (!rows_of_list(n)) kit_empty(p, (box){0, -from, p->w, 600}, n->moving ? "There are no folders here." : "This folder is empty.", 0);
    for (int i = (from - LIST_PAD) / KIT.row_two; i >= 0 && i < rows_of_list(n) && row_box(n, i).y < to; i++) {
        char name[FS_NAME * 3], second[40] = "", when[40] = "";
        kit_row r = {.last = i == rows_of_list(n) - 1};
        int tools = 0;
        if (trash_row(n, i)) {
            count_words(second, sizeof second, fs_trash_count(&n->fs));
            r.name = "Trash", r.second = second, r.sign = SIGN_BIN, r.more = 1;
        } else {
            fs_item *it = &n->item[i];
            if (!it->known) fs_info(&n->fs, n->dir, it);
            tidy(it->name, name);
            if (it->kind == KIND_FOLDER) count_words(second, sizeof second, it->count); else if (it->kind == KIND_LINK) snprintf(second, sizeof second, "Link"); else size_words(second, sizeof second, it->size);
            if (it->time) when_words(when, sizeof when, (time_t)it->time, now);
            r.name = name, r.second = second, r.right = when, r.sign = sign_of(it->kind, it->locked), tools = i == n->swiped ? (it->locked ? 1 : 2) : 0; /* what is the system's cannot be deleted: only Share */
        }
        if (is_drawer(n, i)) drawer(n, p, i, from, name, second);
        else paint_row(n, p, i, from, &r, tools);
    }
}
static void trash_rows(files *n, paper *p, int from, int to) {
    time_t now = time(0);
    if (!n->junk_many) kit_empty(p, (box){0, -from, p->w, 600}, "The Trash is empty.", 0);
    for (int i = (from - LIST_PAD) / KIT.row_two; i >= 0 && i < n->junk_many && row_box(n, i).y < to; i++) {
        const fs_trashed *t = &n->junk[i];
        char name[FS_NAME * 3], from_words[FS_NAME * 3 + 16], second[FS_NAME * 3], when[40];
        tidy(t->name, name), tidy(t->from, second);
        snprintf(from_words, sizeof from_words, t->from[0] ? "From %s" : "From the main folder", second);
        when_words(when, sizeof when, (time_t)t->when, now);
        paint_row(n, p, i, from, &(kit_row){.name = name, .second = from_words, .right = when, .sign = sign_of(t->kind, 0), .last = i == n->junk_many - 1}, 0);
    }
}

/* ---- a text ---- */

static void read_rows(const files *n, paper *p, int from, int to) {
    char one[1024];
    kit_bare(p, (box){0, 0, p->w, p->h});
    for (int i = from > READ_ROW ? (from - READ_ROW) / READ_ROW : 0; i < n->body_rows && READ_ROW + i * READ_ROW < to; i++) {
        int k = n->row_len[i] < (int)sizeof one - 1 ? n->row_len[i] : (int)sizeof one - 1;
        memcpy(one, n->body + n->row_at[i], (size_t)k), one[k] = 0;
        kit_text(p, KIT_PLAIN, READ_PX, text_left(n->a), READ_ROW + i * READ_ROW - from + 4, one, kit_now()->text);
    }
}

/* ---- both ---- */

void files_strip(ink_app *a, paper *p, int from, int to) {
    files *n = a->me;
    if (n->page == READ) { read_rows(n, p, from, to); return; }
    if (n->page == TRASH) trash_rows(n, p, from, to); else list_rows(n, p, from, to);
    over_draw(n, p, from);
}
void files_draw(ink_app *a, paper *p, box part) {
    files *n = a->me;
    char t[FS_NAME * 3];
    if (n->page == PICTURE) { ink_look(a, INK_PICTURE, part), picture_draw(&n->pic, p, part); return; }
    if (part.y < TOP) { kit_head h = head(n, t); kit_header(p, &h); }
    if (n->line[0] && part.y < files_window(n).y && part.y + part.h > TOP) {
        kit_says(p, line_box(n), n->line, wide(n) - (n->undo ? UNDO_W + 20 : 0));
        if (n->undo) kit_button(p, undo_box(n), "Undo", KIT_FREE);
    }
    if (!box_empty(box_cut(part, over_header(n)))) { /* its tip, up to the button: the same question, counted in rows of the page */
        paper q = *p;
        kit_ask s = ask_of(n);
        const int y = files_window(n).y;
        q.clip = box_cut(p->clip, over_header(n)), s.thing.y += y - n->a->place, s.top = y, kit_ask_draw(&q, &s);
    }
    if (n->page == RENAME) {
        kit_field_draw(p, &(kit_field){.at = field_box(n), .text = n->typed, .cursor = n->edit.cur});
    }
}
