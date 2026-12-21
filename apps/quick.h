/* quick.h: one row of quick keys directly above KB_TOP - 22.
 * Include after ui.h. Layout matches keyprev.c: 74 px high, f_ui_bold 32,
 * key_dots at the end. Keep names free of sug_. */
#ifndef QUICK_KEYS_H
#define QUICK_KEYS_H
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>

enum { QUICK_ADDRESS = 0, QUICK_TEXT = 1, QUICK_NAME = 2, QUICK_NET = 3, QUICK_TERM = 4, QUICK_FIELD = 5 };
enum {
    QUICK_H = 74,
    QUICK_GAP = 8,
    QUICK_MAX = 14,
    QUICK_SETS = 5,
    QUICK_BYTES = 100, /* 24 UTF-8 chars max + NUL */
    QUICK_CHARS = 24,
    QUICK_HOLD_MS = 600
};

#define QUICK_FILE "/root/apps/quick.txt"
#define QUICK_TMP  QUICK_FILE ".tmp"
#define QUICK_PROMPT "Type what this key should be, then enter"

static const char *const quick_addr_def[] = {".com", ".in", ".org", "/", "-", "@", "youtube", "claude"};
static const char *const quick_text_def[] = {".", ",", "?", "!", "'", "\"", "-", ":", "(", ")"};
static const char *const quick_name_def[] = {"-", "_", ".", "(", ")", "2026"};
static const char *const quick_net_def[] = {"@", ".", "_", "-", ".com"};
static const char *const quick_term_def[] = {"|", "/", "~", "-", "`", "<", ">"};
static const int quick_count[QUICK_SETS] = {8, 10, 6, 5, 7};

static char quick_keys[QUICK_SETS][QUICK_MAX][QUICK_BYTES];
static char quick_vis[QUICK_MAX][QUICK_BYTES];
static rect quick_r[QUICK_MAX];
/* A mixed row can put fixed actions among editable slots. Only slots are saved. */
typedef struct { int code; const char *label; int qidx; } quick_item;
static quick_item *quick_items;
static int quick_count_items, quick_selected, quick_action;
static int quick_slot(int i) { return quick_items ? quick_items[i].qidx : i; }

static int quick_n;
static int quick_is_open;
static int quick_cur_set, quick_short;
static char quick_input[QUICK_CHARS + 1];
static unsigned quick_epoch;
static int quick_pressed = -1;
static int quick_edit_idx = -1;
static int quick_held_fired;
static int quick_down_x, quick_down_y;
static double quick_due_at;
static int quick_enter_flag;
static int quick_last_set;
static char quick_last_buf[QUICK_BYTES];
static int quick_has_last;
static int quick_used[QUICK_SETS]; /* new sets are only written once the user changes one */
static int quick_loaded; /* quick.txt is read once per run, again only after a save */

static double quick_now_ms(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}

static const char *quick_def(int set, int i) {
    return set == QUICK_TEXT ? quick_text_def[i] : set == QUICK_NAME ? quick_name_def[i]
         : set == QUICK_NET ? quick_net_def[i] : set == QUICK_TERM ? quick_term_def[i] : quick_addr_def[i];
}

static void quick_reset_defaults(void) {
    for (int s = 0; s < QUICK_SETS; s++)
        for (int i = 0; i < quick_count[s]; i++)
            snprintf(quick_keys[s][i], QUICK_BYTES, "%s", quick_def(s, i));
}

/* Strict UTF-8 check: 1..24 codepoints, no overlongs, surrogates, or control chars. */
static int quick_valid_text(const char *s) {
    if (!s || !s[0]) return 0;
    const unsigned char *p = (const unsigned char *)s;
    int chars = 0;
    while (*p) {
        unsigned cp = 0;
        int adv = 0;
        if (p[0] < 0x80) {
            cp = p[0];
            adv = 1;
        } else if (p[0] >= 0xC2 && p[0] <= 0xDF && (p[1] & 0xC0) == 0x80) {
            cp = ((unsigned)(p[0] & 0x1F) << 6) | (unsigned)(p[1] & 0x3F);
            adv = 2;
        } else if (p[0] >= 0xE0 && p[0] <= 0xEF && (p[1] & 0xC0) == 0x80 && (p[2] & 0xC0) == 0x80) {
            cp = ((unsigned)(p[0] & 0x0F) << 12) | ((unsigned)(p[1] & 0x3F) << 6) | (unsigned)(p[2] & 0x3F);
            if (cp < 0x800 || (cp >= 0xD800 && cp <= 0xDFFF)) return 0;
            adv = 3;
        } else if (p[0] >= 0xF0 && p[0] <= 0xF4 && (p[1] & 0xC0) == 0x80 && (p[2] & 0xC0) == 0x80 && (p[3] & 0xC0) == 0x80) {
            cp = ((unsigned)(p[0] & 0x07) << 18) | ((unsigned)(p[1] & 0x3F) << 12) | ((unsigned)(p[2] & 0x3F) << 6) | (unsigned)(p[3] & 0x3F);
            if (cp < 0x10000 || cp > 0x10FFFF) return 0;
            adv = 4;
        } else {
            return 0;
        }
        if (cp < 0x20 || (cp >= 0x7F && cp <= 0x9F)) return 0;
        if (++chars > QUICK_CHARS) return 0;
        p += adv;
    }
    return chars >= 1 && (int)(p - (const unsigned char *)s) < QUICK_BYTES;
}

static void quick_parse_line(const char *line) {
    int set;
    const char *p;
    if (!strncmp(line, "address ", 8)) set = QUICK_ADDRESS, p = line + 8;
    else if (!strncmp(line, "text ", 5)) set = QUICK_TEXT, p = line + 5;
    else if (!strncmp(line, "name ", 5)) set = QUICK_NAME, p = line + 5;
    else if (!strncmp(line, "net ", 4)) set = QUICK_NET, p = line + 4;
    else if (!strncmp(line, "term ", 5)) set = QUICK_TERM, p = line + 5;
    else return;
    if (*p < '0' || *p > '9') return;
    int idx = 0;
    while (*p >= '0' && *p <= '9') {
        idx = idx * 10 + (*p++ - '0');
        if (idx >= quick_count[set]) return;
    }
    if (*p != ' ') return;
    p++;
    if (!quick_valid_text(p)) return;
    snprintf(quick_keys[set][idx], QUICK_BYTES, "%s", p);
    if (set >= QUICK_NAME) quick_used[set] = 1;
}

static void quick_load(void) {
    if (quick_loaded) return;
    quick_loaded = 1;
    quick_reset_defaults();
    memset(quick_used, 0, sizeof quick_used);
    struct stat st;
    if (stat(QUICK_FILE, &st) != 0 || !S_ISREG(st.st_mode)) return;
    FILE *f = fopen(QUICK_FILE, "r");
    if (!f) return;
    char line[256];
    int c, len = 0, bad = 0, lines = 0, bytes = 0;
    while (lines < 1024 && bytes < 65536) {
        c = fgetc(f);
        if (c == EOF || c == '\n') {
            if (len > 0 && !bad) {
                if (line[len - 1] == '\r') len--;
                line[len] = 0;
                quick_parse_line(line);
            }
            len = 0;
            bad = 0;
            lines++;
            if (c == EOF) break;
            continue;
        }
        bytes++;
        if (c == 0 || len >= (int)sizeof line - 1) bad = 1;
        else if (!bad) line[len++] = (char)c;
    }
    fclose(f);
}

static int quick_write_all(int fd, const char *buf, size_t n) {
    size_t off = 0;
    while (off < n) {
        ssize_t w = write(fd, buf + off, n - off);
        if (w < 0) {
            if (errno == EINTR) continue;
            return 0;
        }
        if (!w) return 0;
        off += (size_t)w;
    }
    return 1;
}

static int quick_save(void) {
    mkdir("/root/apps", 0755);
    int fd = open(QUICK_TMP, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0) return 0;
    int ok = 1;
    char line[160];
    static const char *const set_name[QUICK_SETS] = {"address", "text", "name", "net", "term"};
    for (int s = 0; s < QUICK_SETS && ok; s++) {
        if (s >= QUICK_NAME && !quick_used[s]) continue;
        for (int i = 0; i < quick_count[s] && ok; i++) {
            int n = snprintf(line, sizeof line, "%s %d %s\n", set_name[s], i, quick_keys[s][i]);
            if (n < 0 || n >= (int)sizeof line || !quick_write_all(fd, line, (size_t)n)) ok = 0;
        }
    }
    if (ok && fsync(fd) != 0) ok = 0;
    if (close(fd) != 0) ok = 0;
    if (ok && rename(QUICK_TMP, QUICK_FILE) != 0) ok = 0;
    if (!ok) unlink(QUICK_TMP);
    else quick_loaded = 0; /* the next open reads what was saved (and anything else that changed) */
    return ok;
}

static int quick_h(void) { return quick_is_open ? QUICK_H : 0; }
static int quick_top(void) { return KB_BORDER - quick_h(); }
static int quick_editing(void) { return quick_is_open && quick_edit_idx >= 0; }

static void quick_layout(void) {
    int s = quick_cur_set, n = quick_items ? quick_count_items : quick_short ? 6 : quick_count[s];
    if (n <= 0) { quick_n = 0; return; }
    if (n > QUICK_MAX) n = QUICK_MAX;
    int y = quick_top(), room = W - 44 - (n - 1) * QUICK_GAP;
    const char *labels[QUICK_MAX];
    int raw[QUICK_MAX], w[QUICK_MAX], sum = 0, max_w = 0;
    for (int i = 0; i < n; i++) {
        int slot = quick_slot(i);
        labels[i] = slot < 0 ? quick_items[i].label : quick_keys[s][slot];
        if (quick_items) quick_items[i].label = labels[i];
        raw[i] = w[i] = text_width(&f_ui_bold, 32, labels[i]) + 36;
        sum += w[i];
        if (w[i] > max_w) max_w = w[i];
    }
    if (sum <= room) {
        int add = (room - sum) / n;
        for (int i = 0; i < n; i++) w[i] += add;
    } else {
        /* Cap only the widest keys so short ones keep their natural room. */
        int lo = room / n, hi = max_w;
        while (lo < hi) {
            int mid = lo + (hi - lo + 1) / 2, tot = 0;
            for (int i = 0; i < n; i++) tot += raw[i] < mid ? raw[i] : mid;
            if (tot <= room) lo = mid;
            else hi = mid - 1;
        }
        int tot = 0;
        for (int i = 0; i < n; i++) {
            w[i] = raw[i] < lo ? raw[i] : lo;
            tot += w[i];
        }
        for (int i = 0; i < n && tot < room; i++)
            if (raw[i] > w[i]) w[i]++, tot++;
    }
    int x = 22;
    for (int i = 0; i < n; i++) {
        quick_r[i] = (rect){x, y + 10, w[i], QUICK_H - 16};
        if (raw[i] > w[i]) text_fit(&f_ui_bold, 32, labels[i], w[i] - 16, quick_vis[i], QUICK_BYTES);
        else snprintf(quick_vis[i], QUICK_BYTES, "%s", labels[i]);
        x += w[i] + QUICK_GAP;
    }
    quick_n = n;
}

static void quick_draw(void) {
    if (!quick_is_open) return;
    ink_before_draw();
    int y = quick_top();
    fill(0, y, W, QUICK_H, 0xE8);
    if (quick_edit_idx >= 0) {
        char fit[128];
        rrect_fill(22, y + 14, W - 44, QUICK_H - 16, 12, 0xA8);
        rrect_fill(22, y + 10, W - 44, QUICK_H - 16, 12, WHITE);
        text_fit(&f_ui_bold, 32, quick_input[0] ? quick_input : QUICK_PROMPT, W - 76, fit, sizeof fit);
        text_center(&f_ui_bold, 32, W / 2, y + 10 + (QUICK_H - 16 - 32) / 2 - 4, fit, BLACK);
    } else {
        quick_layout();
        for (int i = 0; i < quick_n; i++) {
            rect r = quick_r[i];
            int on = quick_items && quick_selected && quick_items[i].code == quick_selected;
            rrect_fill(r.x, r.y + 4, r.w, r.h, 12, 0xA8);
            rrect_fill(r.x, r.y, r.w, r.h, 12, on ? BLACK : WHITE);
            hand_key(quick_vis[i], r.x + r.w / 2, r.y + r.h / 2, 1, !on);
        }
    }
    key_dots(fb, PITCH, 0, y, W, QUICK_H);
}

static void quick_refresh(void) {
    if (!quick_is_open) return;
    refresh(0, quick_top(), W, QUICK_H, WF_DU, 0, 0);
}

static void quick_stop(void) {
    quick_pressed = -1;
    quick_held_fired = 0;
    quick_due_at = 0;
}

static void quick_open_items(int set, quick_item *items, int count) {
    quick_items = items;
    quick_count_items = count;
    quick_action = 0;
    quick_load();
    quick_is_open = 1;
    quick_short = set == QUICK_FIELD;
    quick_cur_set = set == QUICK_TEXT ? QUICK_TEXT : set == QUICK_NAME ? QUICK_NAME
                   : set == QUICK_NET ? QUICK_NET : set == QUICK_TERM ? QUICK_TERM : QUICK_ADDRESS;
    quick_stop();
    quick_edit_idx = -1;
    quick_enter_flag = 0;
    quick_has_last = 0;
    quick_last_set = quick_cur_set;
    quick_last_buf[0] = 0;
    quick_layout();
}

static void quick_open(int set) { quick_open_items(set, NULL, 0); }

static void quick_close(void) {
    quick_is_open = quick_n = 0;
    quick_stop();
    quick_edit_idx = -1;
    quick_enter_flag = 0;
    quick_has_last = 0;
}

static int quick_nearest(int x) {
    int best = 1 << 30, which = -1;
    for (int i = 0; i < quick_n; i++) {
        rect r = quick_r[i];
        int d = x < r.x ? r.x - x : x >= r.x + r.w ? x - (r.x + r.w - 1) : 0;
        if (d < best) best = d, which = i;
    }
    return which;
}

static int quick_down(int x, int y) {
    if (!quick_is_open) return 0;
    if (x < 0 || x >= W || y < quick_top() || y >= KB_BORDER) return 0;
    if (quick_edit_idx >= 0) {
        quick_pressed = -1;
        quick_held_fired = 0;
        quick_due_at = 0;
        return 1;
    }
    int i = quick_nearest(x); /* a tap between two keys or beside the last one counts for the nearest: his thumbs land low and wide (kept on purpose, 21 Dec 2026) */
    if (i < 0 || (quick_items && !hit(quick_r[i], x, y))) return 0; /* never guess a shell action */
    quick_pressed = i;
    quick_held_fired = 0;
    quick_down_x = x;
    quick_down_y = y;
    quick_epoch = ink_epoch;
    quick_due_at = quick_slot(i) < 0 ? 0 : quick_now_ms() + QUICK_HOLD_MS;
    press_on(quick_r[i]);
    return 1;
}

static void quick_move(const event *e) {
    if (quick_pressed < 0 || !quick_due_at) return;
    if (abs(e->ux - quick_down_x) >= GEST_DEAD || abs(e->uy - quick_down_y) >= GEST_DEAD)
        quick_due_at = 0;
}

static const char *quick_up(const event *e) {
    quick_enter_flag = 0;
    quick_has_last = 0;
    if (quick_pressed < 0) return 0;
    int i = quick_pressed, fired = quick_held_fired;
    quick_stop();
    if (fired) return 0; /* row was redrawn for edit prompt; keep it */
    if (!e || e->x < 0 || e->y < 0 || (!quick_items && gest_moved(e))) {
        press_off();
        return 0;
    }
    press_off();
    int slot = quick_slot(i);
    if (slot < 0) { quick_action = quick_items[i].code; return NULL; }
    quick_last_set = quick_cur_set;
    snprintf(quick_last_buf, QUICK_BYTES, "%s", quick_keys[quick_cur_set][slot]);
    quick_has_last = 1;
    return quick_last_buf;
}

static const char *quick_text(int typed) {
    quick_enter_flag = 0;
    if (!quick_has_last) return 0;
    if (quick_last_set == QUICK_ADDRESS && !quick_short && !typed) {
        if (!strcmp(quick_last_buf, "youtube")) { quick_enter_flag = 1; return "youtube.com"; }
        if (!strcmp(quick_last_buf, "claude")) { quick_enter_flag = 1; return "claude.ai"; }
    }
    return quick_last_buf;
}

static int quick_enter(void) { return quick_enter_flag; }

static int quick_eats_space(const char *text) {
    if (quick_cur_set != QUICK_TEXT || !text || !text[0] || text[1]) return 0;
    return strchr(".,?!:)", text[0]) != 0;
}

static int quick_due(double now) {
    if (!quick_is_open || quick_pressed < 0 || !quick_due_at || quick_edit_idx >= 0) return 0;
    int down = 0;
    for (int i = 0; i < SH_SLOTS; i++) down += sh_fingers.f[i].down && sh_fingers.f[i].counts;
    if (down > 1 || sh_sheet_up() || quick_epoch != ink_epoch) { quick_due_at = 0; return 0; }
    if (now < quick_due_at) return 0;
    quick_due_at = 0;
    quick_held_fired = 1;
    quick_input[0] = 0;
    quick_edit_idx = quick_slot(quick_pressed);
    press_forget();
    quick_draw();
    quick_refresh();
    return 1;
}

static int quick_wait(double now, int timeout) {
    if (!quick_is_open || quick_pressed < 0 || !quick_due_at || quick_edit_idx >= 0) return timeout;
    int left = quick_due_at > now ? (int)ceil(quick_due_at - now) : 0;
    return timeout < 0 || left < timeout ? left : timeout;
}

static void quick_cancel_edit(void) {
    if (quick_edit_idx < 0) return;
    quick_edit_idx = -1;
    quick_draw();
    quick_refresh();
}

static int quick_set(const char *text) {
    if (!quick_is_open || quick_edit_idx < 0) return 0;
    int s = quick_cur_set, i = quick_edit_idx;
    const char *next = (!text || !text[0]) ? quick_def(s, i) : text;
    if (text && text[0] && !quick_valid_text(text)) return 0;
    char old[QUICK_BYTES];
    memcpy(old, quick_keys[s][i], QUICK_BYTES);
    snprintf(quick_keys[s][i], QUICK_BYTES, "%s", next);
    int was_used = quick_used[s];
    if (s >= QUICK_NAME) quick_used[s] = 1;
    int ok = quick_save();
    if (!ok) memcpy(quick_keys[s][i], old, QUICK_BYTES), quick_used[s] = was_used;
    quick_edit_idx = -1;
    quick_draw();
    quick_refresh();
    return ok;
}

/* Keep the replacement out of the note, page and suggestion history. */
static int quick_edit_key(int code) {
    if (!quick_editing()) return 0;
    int n = strlen(quick_input);
    if (code == K_ENTER) { quick_set(quick_input); return 1; }
    if (code == K_BACK && n) quick_input[n - 1] = 0;
    else if (code >= 32 && code < 127 && n < QUICK_CHARS) quick_input[n] = (char)code, quick_input[n + 1] = 0;
    else return 1;
    quick_draw();
    quick_refresh();
    return 1;
}

/* Consume a whole finger, including the lift that follows a hold. */
static int quick_event(const event *e, const char **out) {
    quick_action = 0;
    if (!quick_is_open) return 0;
    if (e->type == EV_DOWN) {
        quick_stop();
        if (quick_down(e->x, e->y)) return 1;
    }
    if (quick_pressed >= 0) {
        if (e->type == EV_MOVE) quick_move(e);
        if (e->type == EV_TAP) {
            /* A lift at exactly 600 ms may wake poll before the timer runs. */
            if (e->x >= 0 && !gest_moved(e)) quick_due(quick_now_ms());
            *out = quick_up(e);
        }
        return 1;
    }
    if (!quick_editing() || (e->y >= KB_BORDER && e->type != EV_MOVE)) return 0;
    if (e->type == EV_TAP && e->x >= 0 && (gest_nav(e) == 1 || (e->y < quick_top() && !gest_moved(e))))
        quick_cancel_edit();
    return 1;
}

#endif
