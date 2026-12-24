/* vt.c: see vt.h */
#include "vt.h"
#include <stdlib.h>
#include <string.h>
#include <strings.h>

/* ---- from libvterm's cells to ours. Colours become what this display can show: ink, pale ink, a grey ground ---- */

static int grey_of(vt_shell *t, VTermColor c) { vterm_screen_convert_color_to_rgb(t->screen, &c); return (c.rgb.red * 30 + c.rgb.green * 59 + c.rgb.blue * 11) / 100; }
/* Programs choose colours for a black ground or a white one, and we do not know which. What is near either end is plain ink; so nothing can vanish. */
static int pale(vt_shell *t, const VTermColor *c) {
    static const char usual[16] = {0, 0, 1, 1, 0, 0, 1, 0, 1, 0, 1, 1, 0, 0, 1, 0}; /* green, yellow, cyan and grey */
    if (VTERM_COLOR_IS_DEFAULT_FG(c)) return 0;
    if (VTERM_COLOR_IS_INDEXED(c) && c->indexed.idx < 16) return usual[c->indexed.idx];
    int g = grey_of(t, *c);
    return g >= 100 && g < 200;
}
static int filled(vt_shell *t, const VTermColor *c) { /* all but black, which is the ground such programs expect */
    VTermColor q = *c;
    if (VTERM_COLOR_IS_DEFAULT_BG(c)) return 0;
    vterm_screen_convert_color_to_rgb(t->screen, &q);
    return q.rgb.red >= 48 || q.rgb.green >= 48 || q.rgb.blue >= 48;
}
static cell cell_of(vt_shell *t, const VTermScreenCell *s) {
    if (s->chars[0] == (uint32_t)-1) return (cell){CELL_TAIL, 0};
    cell c = {s->chars[0] & CELL_LETTER, s->chars[0] ? s->chars[1] : 0};
    int fill = filled(t, &s->bg);
    if (c.c == ' ' || s->attrs.conceal) c.c = 0;
    if (s->attrs.bold) c.c |= CELL_BOLD;
    if (s->attrs.underline) c.c |= CELL_UNDER;
    if (s->attrs.strike) c.c |= CELL_STRIKE;
    if (s->attrs.reverse) c.c |= CELL_INVERSE;
    if (fill) c.c |= CELL_FILL; else if (pale(t, &s->fg)) c.c |= CELL_PALE; /* pale on grey could not be read */
    if (s->width == 2) c.c |= CELL_WIDE;
    return c;
}
/* The way back, for lines that return to the screen when it grows. */
static void cell_back(const cell *c, VTermScreenCell *s) {
    memset(s, 0, sizeof *s);
    s->chars[0] = c->c & CELL_LETTER, s->chars[1] = c->more, s->width = c->c & CELL_WIDE ? 2 : 1;
    s->attrs.bold = !!(c->c & CELL_BOLD), s->attrs.underline = !!(c->c & CELL_UNDER), s->attrs.strike = !!(c->c & CELL_STRIKE), s->attrs.reverse = !!(c->c & CELL_INVERSE);
    vterm_color_indexed(&s->fg, 2), vterm_color_indexed(&s->bg, 7);
    if (!(c->c & CELL_PALE)) s->fg.type |= VTERM_COLOR_DEFAULT_FG;
    if (!(c->c & CELL_FILL)) s->bg.type |= VTERM_COLOR_DEFAULT_BG;
}

/* ---- what libvterm tells us ---- */

static int damage(VTermRect r, void *me) { (void)r; ((vt_shell *)me)->news = 1; return 1; }
static int cursor(VTermPos to, VTermPos from, int visible, void *me) { (void)to, (void)from, (void)visible; ((vt_shell *)me)->news = 1; return 1; }
static int property(VTermProp p, VTermValue *v, void *me) {
    vt_shell *t = me;
    if (p == VTERM_PROP_ALTSCREEN) t->alt = v->boolean;
    if (p == VTERM_PROP_CURSORVISIBLE) t->cur_on = v->boolean;
    if (p == VTERM_PROP_MOUSE) t->mouse = v->number != VTERM_PROP_MOUSE_NONE;
    t->news = 1;
    return 1;
}
static int goes_on(vt_shell *t, int row) { return row < t->rows && vterm_state_get_lineinfo(vterm_obtain_state(t->vt), row)->continuation; } /* does this row go on what stands above it? */
static int line_out(int cols, const VTermScreenCell *s, void *me) { /* the top line leaves the screen */
    vt_shell *t = me;
    cell *to = t->v->line[t->hist++ % LINES];
    for (int i = 0; i < COLS; i++) to[i] = i < cols ? cell_of(t, &s[i]) : (cell){0, 0};
    if (t->sizes ? t->on[t->pushed++] : goes_on(t, 0)) to[0].c |= CELL_ON; /* usually the next line stands in row 0 already */
    if (t->hist - t->first > BACK) t->first = t->hist - BACK;
    return 1;
}
static int line_back(int cols, VTermScreenCell *s, void *me) {
    vt_shell *t = me;
    if (t->hist == t->first || (t->sizes && !t->room)) return 0;
    t->room--, t->popped++;
    const cell *from = t->v->line[--t->hist % LINES];
    for (int i = 0; i < cols; i++) cell_back(i < COLS ? &from[i] : &(cell){0, 0}, &s[i]);
    return 1;
}
static int lines_gone(void *me) { vt_shell *t = me; t->first = t->hist, t->cleared++, t->news = 1; return 1; }

int vt_open(vt_shell *t, shell_view *v, int rows, int cols, vt_answer *answer, void *me) {
    static const VTermScreenCallbacks on = {.damage = damage, .movecursor = cursor, .settermprop = property, .sb_pushline = line_out, .sb_popline = line_back, .sb_clear = lines_gone};
    memset(t, 0, sizeof *t);
    if (!(t->vt = vterm_new(rows, cols))) return 0;
    t->v = v, t->rows = rows, t->cols = cols, t->cur_on = 1, t->answer = answer, t->me = me, t->screen = vterm_obtain_screen(t->vt);
    vterm_set_utf8(t->vt, 1), vterm_output_set_callback(t->vt, answer, me);
    vterm_screen_set_callbacks(t->screen, &on, t), vterm_screen_enable_altscreen(t->screen, 1), vterm_screen_set_damage_merge(t->screen, VTERM_DAMAGE_SCREEN), vterm_screen_reset(t->screen, 1);
    return 1;
}
void vt_close(vt_shell *t) { if (t->vt) vterm_free(t->vt); t->vt = 0; }
void vt_feed(vt_shell *t, const char *b, size_t n) { vterm_input_write(t->vt, b, n), vterm_screen_flush_damage(t->screen); }

/* ---- another size. libvterm forgets with each one which lines go on, and breaks none anew; what its own way to do so meets and does not expect ends the program, and all shells
 * with it. So the lines go out into our memory, are broken anew there, and come back ---- */

static void size_step(vt_shell *t, int rows, int cols, int room) { /* room: so many lines may come back */
    VTermState *state = vterm_obtain_state(t->vt);
    int own = !t->alt; /* only of the screen that shows we can know which rows go on */
    for (int r = 0; r <= ROWS_MOST; r++) t->on[r] = (char)(own && goes_on(t, r + 1));
    int first = own && goes_on(t, 0);
    t->sizes = 1, t->pushed = t->popped = 0, t->room = room;
    vterm_set_size(t->vt, rows, cols), t->sizes = 0, t->rows = rows, t->cols = cols;
    for (int r = 0; r < rows; r++) { /* row r was row r + pushed - popped, or comes out of our memory */
        int was = r + t->pushed - t->popped;
        int64_t before = t->hist + r - 1; /* the line above it */
        int on = !own ? 0 : was > 0 ? was <= ROWS_MOST && t->on[was - 1] : was == 0 && !t->popped ? first : before >= t->first && t->v->line[before % LINES][0].c & CELL_ON;
        ((VTermLineInfo *)vterm_state_get_lineinfo(state, r))->continuation = on != 0; /* libvterm lets us look only, but nobody else tells it */
    }
}
static int used(const cell *l, int cols) { while (cols && !(l[cols - 1].c & ~(uint32_t)CELL_ON)) cols--; return cols; }
/* All lines before the screen, from `was` letters to `now`. Gives how many there are of those from line `fresh` on. */
static int wrap(vt_shell *t, int was, int now, int64_t fresh) {
    cell (*to)[COLS] = calloc(BACK, sizeof *to);
    int64_t n = 0, n_fresh = -1, at = -1;
    int at_col = 0;
    if (!to) return (int)(t->hist - fresh); /* no memory: they stay as they are */
    for (int64_t l = t->first, end; l < t->hist; l = end) {
        for (end = l + 1; end < t->hist && t->v->line[(end - 1) % LINES][0].c & CELL_ON; end++) {}
        int all = (int)(end - 1 - l) * was + used(t->v->line[(end - 1) % LINES], was), i = 0;
        if (n_fresh < 0 && end > fresh) n_fresh = n;
        do {
            cell *row = to[n % BACK];
            memset(row, 0, sizeof *to);
            if (t->at_line >= l && t->at_line < end && (t->at_line - l) * was + t->at_col >= i) at = n, at_col = (int)(t->at_line - l) * was + t->at_col - i;
            for (int k = 0; k < now && i < all; k++, i++) {
                cell c = t->v->line[(l + i / was) % LINES][i % was];
                if (i % was == 0) c.c &= ~(uint32_t)CELL_ON;
                if (k == now - 1 && c.c & CELL_WIDE) break; /* it needs two places */
                row[k] = c;
            }
            if (i < all) row[0].c |= CELL_ON;
            n++;
        } while (i < all);
    }
    int64_t from = n > BACK ? n - BACK : 0;
    for (int64_t i = from; i < n; i++) memcpy(t->v->line[(t->first + i) % LINES], to[i % BACK], sizeof *to);
    if (t->at_line >= t->hist) at = n + t->at_line - t->hist, at_col = t->at_col; /* it is on the screen: that moves with the lines before it */
    t->at_line = t->at_line < 0 ? -1 : t->first + (at < from ? from : at), t->at_col = at_col < now ? at_col : now - 1;
    t->hist = t->first + n, t->first += from;
    free(to);
    return n_fresh < 0 ? 0 : (int)(n - n_fresh);
}
void vt_size(vt_shell *t, int rows, int cols, int64_t line, int col) {
    int was = t->cols, more = rows > t->rows ? rows - t->rows : 0;
    int64_t fresh = t->hist;
    t->at_line = line, t->at_col = col;
    if (cols == was) size_step(t, rows, cols, rows);
    else { /* all but the row of the cursor goes out; as much as stood on the screen comes back */
        size_step(t, 1, was, 0);
        int back = wrap(t, was, cols, fresh);
        size_step(t, 1, cols, 0), size_step(t, rows, cols, back + more);
    }
    vterm_screen_flush_damage(t->screen), t->news = 1;
}

void vt_publish(vt_shell *t) {
    shell_view *v = t->v;
    VTermPos p, at;
    VTermScreenCell s;
    v->rows = t->rows, v->cols = t->cols, v->at_line = t->at_line, v->at_col = t->at_col, vterm_state_get_cursorpos(vterm_obtain_state(t->vt), &at);
    for (p.row = 0; p.row < v->rows; p.row++) {
        cell *to = v->line[(t->hist + p.row) % LINES];
        for (p.col = 0; p.col < COLS; p.col++) to[p.col] = p.col < t->cols && vterm_screen_get_cell(t->screen, p, &s) ? cell_of(t, &s) : (cell){0, 0};
        if (goes_on(t, p.row + 1)) to[0].c |= CELL_ON;
    }
    v->first = t->first, v->hist = t->hist, v->alt = t->alt, v->mouse = t->mouse, v->cleared = t->cleared;
    v->cur_row = at.row, v->cur_col = at.col < t->cols ? at.col : t->cols - 1, v->cur_on = t->cur_on, t->news = 0;
}

/* ---- what he types ---- */

static const char *letter(const char *s, uint32_t *c) { /* one letter of UTF-8; what is broken is left out by the caller (0) */
    unsigned char b = (unsigned char)*s++;
    int more = b < 0x80 ? 0 : b >= 0xF0 ? 3 : b >= 0xE0 ? 2 : b >= 0xC0 ? 1 : -1;
    *c = more < 0 ? 0 : more ? b & (0x3Fu >> more) : b;
    for (; more > 0; more--, s++) { if (((unsigned char)*s & 0xC0) != 0x80) { *c = 0; break; } *c = *c << 6 | ((unsigned char)*s & 0x3Fu); }
    return s;
}
void vt_text(vt_shell *t, const char *s) {
    for (uint32_t c; *s;) if (s = letter(s, &c), c == '\n') vterm_keyboard_key(t->vt, VTERM_KEY_ENTER, VTERM_MOD_NONE); else if (c) vterm_keyboard_unichar(t->vt, c, VTERM_MOD_NONE);
}
int vt_key(vt_shell *t, const char *name, int times) {
    static const struct { const char *name; VTermKey key; } keys[] = {{"Enter", VTERM_KEY_ENTER}, {"Tab", VTERM_KEY_TAB}, {"Backspace", VTERM_KEY_BACKSPACE}, {"Esc", VTERM_KEY_ESCAPE}, {"Up", VTERM_KEY_UP}, {"Down", VTERM_KEY_DOWN},
        {"Left", VTERM_KEY_LEFT}, {"Right", VTERM_KEY_RIGHT}, {"Insert", VTERM_KEY_INS}, {"Delete", VTERM_KEY_DEL}, {"Home", VTERM_KEY_HOME}, {"End", VTERM_KEY_END}, {"PageUp", VTERM_KEY_PAGEUP}, {"PageDown", VTERM_KEY_PAGEDOWN}};
    static const struct { const char *name; int bit; } with[] = {{"Ctrl+", VTERM_MOD_CTRL}, {"Alt+", VTERM_MOD_ALT}, {"Shift+", VTERM_MOD_SHIFT}};
    int mod = 0, f;
    for (int i = 0; i < 3; i++) if (!strncasecmp(name, with[i].name, strlen(with[i].name))) mod |= with[i].bit, name += strlen(with[i].name), i = -1;
    uint32_t c = 0;
    VTermKey key = VTERM_KEY_NONE;
    for (size_t i = 0; i < sizeof keys / sizeof *keys; i++) if (!strcasecmp(name, keys[i].name)) key = keys[i].key;
    if (!key && *name == 'F' && name[1] && (f = atoi(name + 1)) > 0 && f <= 12) key = (VTermKey)VTERM_KEY_FUNCTION(f);
    if (!key) { if (!strcasecmp(name, "Space")) c = ' '; else if (*name && *letter(name, &c)) c = 0; }
    if (!key && !c) return 0;
    char plain[2] = {27, (char)(c & 0x1F)}; /* libvterm has new long codes for Ctrl+I, J, M and [, which hardly a program knows */
    int alt = mod & VTERM_MOD_ALT, ctrl = !key && mod & VTERM_MOD_CTRL && c >= '@' && c <= '~';
    for (; times > 0; times--) if (ctrl) t->answer(alt ? plain : plain + 1, alt ? 2 : 1, t->me); else if (key) vterm_keyboard_key(t->vt, key, (VTermModifier)mod); else vterm_keyboard_unichar(t->vt, c, (VTermModifier)mod);
    return 1;
}
void vt_paste(vt_shell *t, int begins) { if (begins) vterm_keyboard_start_paste(t->vt); else vterm_keyboard_end_paste(t->vt); }
/* A program that asked for the mouse gets its wheel, one step for three lines as everywhere; the others get arrow keys. */
void vt_wheel(vt_shell *t, int lines, int col, int row) {
    int n = abs(lines);
    if (!t->mouse) { vt_key(t, lines > 0 ? "Down" : "Up", n); return; }
    vterm_mouse_move(t->vt, row, col, VTERM_MOD_NONE);
    for (n = (n + 2) / 3; n > 0; n--) vterm_mouse_button(t->vt, lines > 0 ? 5 : 4, 1, VTERM_MOD_NONE);
}
