/* keys.c: what a press, a slide or a held key means for the text. Fingers: fingers.c, words: words.c, pairs.c, slides.c, learn.c, places: layout.c, look: look.c. */
#include "keys.h"
#include <math.h>
#include <stdio.h>
#include <string.h>
#include <strings.h>

enum { ROW_SIGNS, ROW_TYPING, ROW_DONE, ROW_GONE }; /* the quick row: signs; the word being typed; the word just put in; the word just taken out */
enum { LATE = 600, SAVE_AFTER = 5000, SAVE_AGAIN = 60000 };
static const quick_key prose_row[] = {{'.', ".", 0}, {',', ",", 0}, {'?', "?", 0}, {'!', "!", 0}, {'\'', "'", 0}, {'"', "\"", 0}, {'-', "-", 0}, {':', ":", 0}, {'(', "(", 0}, {')', ")", 0}},
    address_row[] = {{C_WRITE, ".com", 0}, {C_WRITE, ".in", 0}, {C_WRITE, ".org", 0}, {'/', "/", 0}, {':', ":", 0}, {'.', ".", 0}, {'-', "-", 0}, {'@', "@", 0}},
    terminal_row[] = {{C_ESC, "esc", 0}, {C_TAB, "tab", 0}, {C_CTRL, "ctrl", 0}, {'|', "|", 0}, {'/', "/", 0}, {'-', "-", 0}, {'~', "~", 0}, {C_LEFT, "", 0}, {C_DOWN, "", 0}, {C_UP, "", 0}, {C_RIGHT, "", 0}},
    password_row[] = {{'@', "@", 0}, {'.', ".", 0}, {'_', "_", 0}, {'-', "-", 0}, {'!', "!", 0}, {'#', "#", 0}, {'$', "$", 0}, {'&', "&", 0}};
#define MANY(a) (int)(sizeof(a) / sizeof *(a))

static int has_text(const keys *k) { return k->kind == KEYS_PROSE || k->kind == KEYS_ADDRESS; }
static int is_letter(int c) { return key_letter(c) || c == '\''; }

/* ---- what we say ---- */
static key_out *say(keys *k, int what) {
    if (what == K_ENTER || what == K_MOVE || what == K_KEY) k->last = k->space = k->done.on = k->gone = 0; /* the cursor is not behind the last word any more */
    if (k->outs == 8) { k->missed++; return &k->spill; }
    key_out *o = &k->out[k->outs++];
    *o = (key_out){.what = what};
    return o;
}
static unsigned look_of(const char *s, int n) { /* of the last 48 bytes */
    unsigned h = 2166136261u;
    for (int i = n > 48 ? n - 48 : 0; i < n; i++) h = (h ^ (unsigned char)s[i]) * 16777619u;
    return h;
}
static int back(const char *s, int n) { if (n > 0) n--; while (n > 0 && ((unsigned char)s[n] & 0xC0) == 0x80) n--; return n; } /* the start of the letter before n */
/* Takes `cut` letters away and puts text in, here and in the app. */
static void change(keys *k, int cut, const char *text) {
    key_out *o = say(k, !*text ? K_DELETE : cut ? K_REPLACE : K_TEXT);
    int n = (int)strlen(text);
    o->n = cut, snprintf(o->text, sizeof o->text, "%s", text);
    k->space = 0, k->said_at = k->now, k->last = n ? (unsigned char)text[n - 1] : 0;
    if (!has_text(k)) { k->gone = 0; return; } /* we do not see where he writes: only a slide right after the delete is in the place of that word */
    while (cut-- > 0 && k->have) k->have = back(k->before, k->have);
    if (k->have + n > BEFORE_MOST) {
        int away = k->have + n - BEFORE_MOST + 40;
        while (((unsigned char)k->before[away] & 0xC0) == 0x80) away++;
        memmove(k->before, k->before + away, (size_t)(k->have - away)), k->have -= away, k->more = 1;
    }
    memcpy(k->before + k->have, text, (size_t)n + 1), k->have += n;
    k->said[k->says++ & 15] = look_of(k->before, k->have);
}

/* ---- the word before the cursor ---- */
/* How many letters it has; 0: none, or one that is no plain word (part of an address, after a digit, of another alphabet). */
static int word_now(const keys *k) {
    int n = 0;
    while (n < k->have && is_letter(k->before[k->have - 1 - n])) n++;
    while (n && k->before[k->have - n] == '\'') n--;
    if (!n || n > WORD_LONG || k->inside || k->before[k->have - 1] == '\'') return 0;
    if (n == k->have) return k->more ? 0 : n;
    return strchr(" \n\t(['\"-", k->before[k->have - n - 1]) ? n : 0;
}
/* The word before the one of n letters at the cursor, in small letters. "": a sentence begins there. 0: something else, or we do not see it. */
static const char *word_before(const keys *k, int n, char w[WORD_ROOM]) {
    int end = k->have - n, from;
    while (end && k->before[end - 1] == ' ') end--;
    if (!end) return k->more || k->lost ? 0 : "";
    if (strchr(".?!\n", k->before[end - 1])) return "";
    for (from = end; from && is_letter(k->before[from - 1]); from--) {}
    if (from == end || end - from > WORD_LONG || (from ? !strchr(" \n\t([\"-", k->before[from - 1]) : k->more)) return 0;
    snprintf(w, WORD_ROOM, "%.*s", end - from, k->before + from);
    for (char *c = w; *c; c++) if (*c >= 'A' && *c <= 'Z') *c = (char)(*c + 32);
    return w;
}
/* How it is written: 0 small, 1 First, 2 ALL, -1 mixed: his own way, leave it alone. low: in small letters. */
static int style_of(const char *s, int n, char *low) {
    int big = 0, small = 0;
    for (int i = 0; i < n; i++) low[i] = s[i] >= 'A' && s[i] <= 'Z' ? big++, (char)(s[i] + 32) : (small += key_letter(s[i]), s[i]);
    low[n] = 0;
    return !big ? 0 : big == 1 && s[0] != low[0] ? 1 : !small ? 2 : -1;
}
static void in_style(char *s, int style) { for (int i = 0; s[i] && style > (i > 0); i++) if (s[i] >= 'a' && s[i] <= 'z') s[i] = (char)(s[i] - 32); }

static void show_row(keys *k) {
    quick_key q[16];
    int n = 0;
    if (k->kind == KEYS_PROSE || k->kind == KEYS_ADDRESS) {
        const quick_key *signs = k->kind == KEYS_PROSE ? prose_row : address_row;
        int many = k->kind == KEYS_PROSE ? MANY(prose_row) : MANY(address_row);
        if (k->row != ROW_SIGNS) {
            for (int i = 0; i < 3; i++) q[n++] = (quick_key){C_WORD - i, i < k->cells ? k->cell[i] : "", i == 1 && k->row == ROW_TYPING && k->sure};
            q[n++] = signs[k->kind == KEYS_PROSE ? 1 : 3], q[n++] = signs[k->kind == KEYS_PROSE ? 0 : 5]; /* a sentence must be able to end */
        } else for (; n < many; n++) q[n] = signs[n];
    } else if (k->kind == KEYS_TERMINAL) for (; n < MANY(terminal_row); n++) q[n] = terminal_row[n], q[n].on = q[n].code == C_CTRL && k->ctrl;
    else for (; n < MANY(password_row); n++) q[n] = password_row[n];
    layout_quick(&k->map, q, n);
}
static void show_keys(keys *k) {
    static const char *const enter[] = {"return", "return", "go", "done"};
    layout_keys(&k->map, k->page, k->shift, enter[k->kind]);
}
static void turn_page(keys *k, int page, int shift) { if (page != k->page || shift != k->shift) k->page = page, k->shift = shift, show_keys(k); }
/* Where the n letters before the cursor begin, without the spaces before them; from 1 on. */
static int place_of(const keys *k, int n) { int at = k->have - n; while (at > 0 && k->before[at - 1] == ' ') at--; return at + 1; }
/* s stands before the cursor: did he take back its correction, once or just now? */
static int kept(const keys *k, const char *s) {
    const word_mine *m = words_own(&k->words, s);
    return (m && m->keep) || (k->gone == place_of(k, (int)strlen(s)) && !k->use.slid && !strcasecmp(k->use.from, s));
}

/* The words for what stands before the cursor now. */
static void suggest(keys *k) {
    char low[WORD_ROOM], last[WORD_ROOM];
    word_found f;
    int n = k->kind == KEYS_PROSE ? word_now(k) : 0, style = n ? style_of(k->before + k->have - n, n, low) : -1;
    k->row = ROW_SIGNS, k->cells = k->sure = 0;
    if (n && style >= 0 && k->words.pool) {
        if (k->taps != n) for (k->taps = 0; k->taps < n; k->taps++) k->tap[k->taps] = (word_tap){.c = (uint8_t)words_code(low[k->taps])}; /* he did not type it just now */
        words_find(&k->words, &k->hand, word_before(k, n, last), k->tap, n, &f);
        snprintf(k->cell[0], sizeof k->cell[0], "%.*s", n, k->before + k->have - n), k->cells = 1;
        k->sure = words_sure(&k->words, k->tap, n, &f) && !kept(k, low);
        if (k->sure) snprintf(k->cell[k->cells++], sizeof k->cell[0], "%s", f.fix[0].s);
        for (int i = 0; i < f.rows && k->cells < 3; i++) if (strcmp(f.row[i].s, low) && !(k->sure && !strcmp(f.row[i].s, f.fix[0].s))) snprintf(k->cell[k->cells++], sizeof k->cell[0], "%s", f.row[i].s);
        for (int i = 1; i < k->cells; i++) in_style(k->cell[i], style);
        if (k->cells > 1) k->row = ROW_TYPING;
    }
    show_row(k);
}

/* ---- learning: only what he left standing, in prose, and slid words in a terminal ---- */
static void learn_hand(keys *k) {
    enum { SURE_AFTER = 60, START = 8 };
    word_hand *h = &k->hand;
    for (int i = 0; i < k->use.n; i++) {
        const word_tap *t = &k->use.tap[i];
        if (!t->at || t->twin || t->c > 25) continue;
        float x = t->x - h->x[t->c] - h->dx[t->c], y = t->y - h->y[t->c] - h->dy[t->c], step = 1.f / (float)(START + (h->seen[t->c] < SURE_AFTER ? h->seen[t->c] : SURE_AFTER));
        if (fabsf(x) > 50 * h->wide || fabsf(y) > 45 * h->high) continue; /* another key was hit: a slip, not his way */
        h->dx[t->c] = fmaxf(-30 * h->wide, fminf(30 * h->wide, h->dx[t->c] + step * x)), h->dy[t->c] = fmaxf(-20 * h->high, fminf(40 * h->high, h->dy[t->c] + step * y)); /* it can never wander onto the next key */
        if (h->seen[t->c] < 9999) h->seen[t->c]++;
    }
}
/* He goes on: the last word was right. */
static void go_on(keys *k) {
    char low[2 * WORD_ROOM], from[2 * WORD_ROOM];
    if (k->use.by && (k->kind == KEYS_PROSE || k->kind == KEYS_TERMINAL)) {
        word_store *w = &k->words;
        const char *prev = k->use.prev;
        int by = k->use.by, slid = k->use.slid, kind = slid ? TWO_SLID : TWO_TYPED;
        if (style_of(k->use.s, (int)strlen(k->use.s), low) >= 0 && !strchr(low, ' ')) {
            style_of(k->use.from, (int)strlen(k->use.from), from);
            int right = !strcmp(low, from), his = by > 1 || (right && k->use.chose && !slid);
            if (by > 1 && words_known(w, low)) by = 1;
            words_used(w, low, by), learn_hand(k);
            if (his) words_keep(w, low);
            if (right) words_two_not(w, kind, from);
            else if (k->use.chose && (slid || strncmp(low, from, strlen(from)))) words_two_used(w, kind, from, low); /* typed letters that only go on were not wrong */
            if (*prev && pairs_more(w, pairs_before(w, prev), pairs_number(w, low)) < PAIR_MOST) words_two_used(w, TWO_PAIR, prev, low); /* the others can count for no more */
        }
        if (k->words.dirty && k->save > 1e17) k->save = k->now + SAVE_AFTER;
    }
    k->use.by = k->done.on = k->last = 0;
}
/* s is about to stand in the place of the cut letters before the cursor. */
static void will_learn(keys *k, const char *s, int by, int touched, int cut) {
    const char *prev = k->kind == KEYS_PROSE ? word_before(k, cut, k->use.prev) : 0;
    if (!prev || !*prev) *k->use.prev = 0;
    k->use.chose = k->gone == place_of(k, cut), k->gone = 0;
    if (!k->use.chose) k->use.slid = 0, snprintf(k->use.from, sizeof k->use.from, "%s", s);
    k->use.by = by, k->use.n = 0;
    snprintf(k->use.s, sizeof k->use.s, "%s", s);
    int same = touched && (int)strlen(s) == k->taps;
    for (int i = 0; i < k->taps && same; i++) k->use.tap[i] = k->tap[i], k->use.tap[i].c = (uint8_t)words_code(s[i]), same = words_code(s[i]) >= 0;
    if (same) k->use.n = k->taps;
}

/* ---- typing ---- */
static void letter(keys *k, int c, const word_tap *t) {
    char s[2] = {(char)c, 0};
    go_on(k);
    int n = word_now(k);
    if (k->taps != n) k->taps = 0;
    change(k, 0, s);
    if (k->kind == KEYS_PROSE && k->taps == n && n < WORD_LONG) k->tap[k->taps] = *t, k->tap[k->taps++].c = (uint8_t)words_code(c);
    if (k->shift) turn_page(k, k->page, 0);
    suggest(k);
}
/* Put a word in, for the cut letters before the cursor, and remember that it goes as a whole. */
static void put_word(keys *k, int cut, const char *lead, const char *word, const char *sep) {
    char t[96];
    snprintf(t, sizeof t, "%s%s%s", lead, word, sep);
    change(k, cut, t);
    k->done.on = 1, k->done.n = (int)strlen(t);
    snprintf(k->done.lead, sizeof k->done.lead, "%s", lead), snprintf(k->done.sep, sizeof k->done.sep, "%s", sep);
    k->row = ROW_DONE, k->taps = 0;
}
static void swap_cells(keys *k, int i) { char t[sizeof k->cell[0]]; if (i) memcpy(t, k->cell[0], sizeof t), memcpy(k->cell[0], k->cell[i], sizeof t), memcpy(k->cell[i], t, sizeof t); }

/* What is written as it is. Behind a slid word stands the space that we put there ourselves: a sign that belongs to the word takes its place, one that he types is there already.
 * In a terminal a "-" begins the next word. */
static void plain(keys *k, const char *s) {
    const int put = k->space, joins = strchr(k->kind == KEYS_TERMINAL ? "./_:=,;)" : "./_:=,;)-@?!&#%+~", *s) != 0;
    go_on(k);
    if (put && !strcmp(s, " ")) k->space = 0;
    else change(k, put && joins, s);
}
/* Everything that is no letter. In prose it ends a word, and then the word is judged. */
static void sign(keys *k, int c) {
    char s[2] = {(char)c, 0};
    if (k->kind == KEYS_TERMINAL && k->ctrl) { snprintf(say(k, K_KEY)->text, 16, "Ctrl+%s", c == ' ' ? "Space" : s); k->ctrl = k->use.by = 0, show_row(k); return; }
    if (k->kind == KEYS_PROSE && c == '\'') { letter(k, c, &(word_tap){.at = 1}); if (k->page) turn_page(k, PAGE_LETTERS, 0); return; }
    if (k->kind == KEYS_PROSE) {
        int ends = strchr(" .,?!:;)", c) != 0, n = word_now(k), put = k->space;
        if (ends && n && k->sure && k->row == ROW_TYPING) { /* he is done with the word and it is not what he meant */
            char typed[sizeof k->cell[0]];
            snprintf(typed, sizeof typed, "%s", k->cell[0]);
            go_on(k), swap_cells(k, 1);
            will_learn(k, k->cell[0], 1, 1, n);
            if (!k->use.chose) snprintf(k->use.from, sizeof k->use.from, "%s", typed);
            put_word(k, n, "", k->cell[0], s);
            snprintf(k->done.typed, sizeof k->done.typed, "%s", typed);
            show_row(k);
            if (k->page && c == ' ') turn_page(k, PAGE_LETTERS, 0);
            return;
        }
        go_on(k);
        if (n > 1 && ends && k->taps == n) { char w[WORD_ROOM]; snprintf(w, sizeof w, "%.*s", n, k->before + k->have - n), will_learn(k, w, 1, 1, n); }
        if (put && c == ' ') k->space = 0; /* our space is there already */
        else if (put && ends) change(k, 1, s); /* and it moves behind the sign's place */
        else change(k, 0, s);
        k->taps = 0, suggest(k);
        if (c == ' ') turn_page(k, PAGE_LETTERS, k->shift);
        return;
    }
    plain(k, s);
    if (k->row != ROW_SIGNS) k->row = ROW_SIGNS, show_row(k);
}
/* A word of the quick row. */
static void choose(keys *k, int i) {
    if (i >= k->cells || (!i && k->row == ROW_DONE)) return;
    char word[sizeof k->cell[0]];
    int row = k->row, n = word_now(k), his = 0;
    snprintf(word, sizeof word, "%s", k->cell[i]);
    if (row == ROW_TYPING) {
        if (!n) return;
        his = !i, go_on(k), will_learn(k, word, his ? WORD_KNOWN : 1, his, n);
        if (!k->use.chose) snprintf(k->use.from, sizeof k->use.from, "%s", k->cell[0]), k->use.chose = 1;
        swap_cells(k, i), put_word(k, n, "", word, " "), *k->done.typed = 0;
    } else {
        char typed[sizeof word], lead[2] = {*k->done.lead, 0}, sep[2] = {*k->done.sep, 0};
        snprintf(typed, sizeof typed, "%s", k->done.typed);
        his = *typed && !strcmp(typed, word);
        int cut = row == ROW_DONE ? k->done.n : 0;
        k->gone = place_of(k, cut); /* it comes in the place of the other one */
        will_learn(k, word, his ? WORD_KNOWN : 1, 0, cut), swap_cells(k, i);
        put_word(k, cut, lead, word, sep), snprintf(k->done.typed, sizeof k->done.typed, "%s", typed);
    }
    k->space = *k->done.sep == ' ';
    show_row(k);
}
int keys_slid(keys *k) {
    char out[3][WORD_ROOM], read[WORD_ROOM], before[WORD_ROOM];
    int prose = k->kind == KEYS_PROSE, n = slide_word(&k->words, &k->hand, prose ? word_before(k, 0, before) : 0, (const int (*)[2])k->f.path, k->f.ms, k->f.n, out, read);
    if (!n) return 0;
    const int last = !has_text(k) ? k->last : k->have ? k->before[k->have - 1] : ' '; /* a shell shows us no text: there it is what he typed just now */
    go_on(k);
    for (int i = 0; i < n; i++) snprintf(k->cell[i], sizeof k->cell[0], "%s", out[i]), in_style(k->cell[i], k->shift);
    k->cells = n, *k->done.typed = 0;
    will_learn(k, k->cell[0], 1, 0, 0);
    if (!k->use.chose) k->use.slid = 1, snprintf(k->use.from, sizeof k->use.from, "%s", read);
    put_word(k, 0, key_letter(last) || (prose && last && strchr(".,?!:;)", last)) ? " " : "", k->cell[0], " ");
    k->space = 1;
    show_row(k);
    if (k->shift) turn_page(k, k->page, 0);
    return 1;
}
void keys_delete(keys *k, int times) {
    enum { BLIND = 5 }; /* a word is about this long where we do not see the text */
    int cut = 1, at = k->have;
    if (k->ctrl) k->ctrl = 0, show_row(k);
    if (k->kind == KEYS_TERMINAL && k->done.on && !times) { cut = k->done.n, k->done.on = k->use.by = 0, change(k, cut, ""), k->gone = place_of(k, 0); return; } /* the slid word goes as a whole */
    if (!has_text(k)) { k->done.on = k->use.by = 0, change(k, times == 2 ? BLIND : 1, ""); return; }
    if (k->done.on) { /* the word came as a whole, it goes as a whole; the row can put it back, or what he had typed */
        cut = k->done.n, k->done.on = k->use.by = 0;
        change(k, cut, ""), k->gone = place_of(k, 0);
        if (*k->done.typed) swap_cells(k, !strcmp(k->cell[1], k->done.typed) ? 1 : 0);
        k->row = ROW_GONE, k->taps = 0, show_row(k);
        return;
    }
    if (!at && !k->more && !k->lost) return; /* the start of the text */
    k->use.by = 0; /* he changes the word: it was not right */
    if (times == 2 && at) {
        for (cut = 0; at && k->before[at - 1] == ' '; cut++) at--;
        if (!cut && k->before[at - 1] == '\n') cut = 1;
        else for (; at && !strchr(" \n", k->before[at - 1]); cut++) at = back(k->before, at);
        if (!cut) cut = 1;
    }
    int n = word_now(k);
    change(k, cut, "");
    k->taps = k->taps == n && cut <= n ? n - cut : 0;
    suggest(k);
}
void keys_moved(keys *k, int dx, int dy) {
    key_out *o = say(k, K_MOVE);
    o->dx = dx, o->dy = dy;
    if (!has_text(k)) { k->done.on = 0; return; }
    go_on(k), k->lost = k->inside = 1, k->have = k->taps = k->space = 0, k->before[0] = 0; /* the app will show us where we are */
    if (k->row != ROW_SIGNS) k->row = ROW_SIGNS, show_row(k);
}
void keys_held(keys *k, int code) { if (code) sign(k, code); }

void keys_press(keys *k, int c, int x, int y, int slow, int twin) {
    static const char *const named[] = {"Esc", "Tab"};
    if (c == C_NONE) return;
    if (k->kind == KEYS_TERMINAL && c != C_DELETE && c != C_SHIFT) k->done.on = 0;
    if (key_letter(c) && !(k->kind == KEYS_TERMINAL && k->ctrl)) letter(k, c, &(word_tap){.x = (float)x, .y = (float)y, .at = 1, .slow = (uint8_t)slow, .twin = (uint8_t)twin});
    else if (c > 0) sign(k, c | (k->ctrl && key_letter(c) ? 32 : 0));
    else if (c == C_SHIFT) turn_page(k, k->page, !k->shift);
    else if (c == C_PAGE) turn_page(k, k->page ? PAGE_LETTERS : PAGE_DIGITS, 0);
    else if (c == C_MORE) turn_page(k, k->page == PAGE_DIGITS ? PAGE_SIGNS : PAGE_DIGITS, 0);
    else if (c == C_DELETE) keys_delete(k, 0);
    else if (c == C_ENTER) {
        int n = word_now(k);
        go_on(k);
        if (n > 1 && k->taps == n) { char w[WORD_ROOM]; snprintf(w, sizeof w, "%.*s", n, k->before + k->have - n), will_learn(k, w, 1, 1, n), go_on(k); }
        if (k->kind == KEYS_PROSE) change(k, 0, "\n"), k->outs--; /* only our own copy of the text: the app decides what Enter does */
        say(k, K_ENTER), k->taps = k->ctrl = 0, suggest(k);
    }
    else if (c == C_WRITE) { char s[16]; int i = layout_at(&k->map, &k->hand, x, y); if (i < 0) return; snprintf(s, sizeof s, "%s", k->map.k[i].label), plain(k, s), k->row = ROW_SIGNS, show_row(k); }
    else if (c == C_ESC || c == C_TAB) snprintf(say(k, K_KEY)->text, 16, "%s%s", k->ctrl ? "Ctrl+" : "", named[c == C_TAB]), k->ctrl = 0, show_row(k);
    else if (c == C_CTRL) k->ctrl = !k->ctrl, show_row(k);
    else if (c <= C_WORD) choose(k, C_WORD - c);
    else keys_moved(k, c == C_RIGHT ? 1 : c == C_LEFT ? -1 : 0, c == C_DOWN ? 1 : c == C_UP ? -1 : 0), k->ctrl = 0, show_row(k);
}

/* ---- from outside ---- */
static int last_bytes(const char *s, char *out) { /* the end of s that fits */
    int n = (int)strlen(s), from = n > BEFORE_MOST ? n - BEFORE_MOST : 0;
    while (from && ((unsigned char)s[from] & 0xC0) == 0x80) from++;
    memcpy(out, s + from, (size_t)(n - from) + 1);
    return n - from;
}
static void take(keys *k, const char *before, int inside) {
    go_on(k);
    k->more = strlen(before) >= BEFORE_MOST;
    k->have = last_bytes(before, k->before), k->inside = inside, k->lost = k->is_late = k->taps = k->space = k->gone = 0;
    k->says = 1, k->said[0] = look_of(k->before, k->have);
    suggest(k);
}
static void wipe(keys *k) {
    go_on(k);
    memset(k->before, 0, sizeof k->before), memset(k->late, 0, sizeof k->late), memset(k->cell, 0, sizeof k->cell);
    memset(k->tap, 0, sizeof k->tap), memset(&k->done, 0, sizeof k->done), memset(&k->use, 0, sizeof k->use), memset(k->said, 0, sizeof k->said);
    k->have = k->more = k->inside = k->lost = k->is_late = k->taps = k->row = k->cells = k->sure = k->space = k->gone = 0;
    k->says = 1, k->said[0] = look_of("", 0);
}
void keys_show(keys *k, int kind, const char *before, const char *after) {
    if (k->shut) { /* it comes up again: what another program has learned meanwhile counts here, too */
        k->shut = 0, k->hands[k->map.turned] = k->hand;
        words_fresh(&k->words, k->hands, k->file), k->hand = k->hands[k->map.turned];
    }
    if (kind < KEYS_PROSE || kind > KEYS_PASSWORD) kind = KEYS_PASSWORD;
    if (kind != k->kind) {
        wipe(k), fingers_drop(k);
        k->kind = kind, k->page = k->shift = k->ctrl = 0;
        show_row(k), show_keys(k), keys_again(k);
    }
    if (!has_text(k)) return; /* nothing of a password or a shell is looked at */
    if (!before) before = "";
    int n = (int)strlen(before), inside = after && *after && is_letter(*after);
    unsigned is = look_of(before, n);
    if (!k->lost && is == k->said[(k->says - 1) & 15]) { k->is_late = 0, k->more = n >= BEFORE_MOST; if (inside != k->inside) k->inside = inside, suggest(k); return; }
    /* Not what we expect. If it was so a moment ago, the app is only some letters behind: then it counts only when nothing newer comes. */
    for (int i = 2; !k->lost && i <= 16 && i <= k->says && k->now - k->said_at <= LATE; i++) if (is == k->said[(k->says - i) & 15]) {
        last_bytes(before, k->late), k->is_late = 1, k->late_inside = inside;
        return;
    }
    take(k, before, inside);
}
static void begin(keys *k, double now, key_out *out) {
    k->out = out, k->outs = 0;
    if (now > k->now) k->now = now;
    if (k->is_late && k->now - k->said_at > LATE) { char s[BEFORE_MOST + 1]; memcpy(s, k->late, sizeof s), take(k, s, k->late_inside); }
    for (int i = 0; i < 64 && fingers_next(k) <= now; i++) fingers_turn(k, now);
}
int keys_touch(keys *k, touch_raw r, key_out out[8]) {
    if (r.ms < k->now) r.ms = k->now;
    begin(k, r.ms, out), fingers_feed(k, r);
    return k->outs;
}
int keys_time(keys *k, double now, key_out out[8]) {
    begin(k, now, out);
    if (k->f.slot < 0 && now >= k->save) keys_save(k);
    return k->outs;
}
double keys_next(const keys *k) { return k->f.slot >= 0 ? fingers_next(k) : k->is_late ? fmin(k->save, k->said_at + LATE + 1) : k->save; }
int keys_top(const keys *k) { return layout_board(k->map.turned)->quick; }
box keys_box(const keys *k) { const key_board *b = layout_board(k->map.turned); return (box){0, b->quick, b->w, b->end - b->quick}; }
void keys_turn(keys *k, int turned) {
    if (k->map.turned == turned) return;
    go_on(k), fingers_drop(k), k->taps = 0; /* where he typed the word is a place on the other keys */
    k->hands[k->map.turned] = k->hand, k->map.turned = turned, k->hand = k->hands[turned];
    suggest(k), show_keys(k), keys_again(k);
}
int keys_save(keys *k) {
    if (!k->words.dirty) { k->save = 1e18; return 1; }
    k->hands[k->map.turned] = k->hand;
    int ok = words_save(&k->words, k->hands, k->file);
    k->hand = k->hands[k->map.turned]; /* with what another program has learned */
    k->save = ok ? 1e18 : k->now + SAVE_AGAIN;
    return ok;
}
void keys_hide(keys *k) { wipe(k), fingers_drop(k), keys_save(k), k->shut = 1, k->ctrl = 0, turn_page(k, PAGE_LETTERS, 0), show_row(k), keys_again(k); }
void keys_forget(keys *k, const char *word) { words_forget(&k->words, word); if (k->words.dirty && k->save > 1e17) k->save = k->now + SAVE_AFTER; }
int keys_open(keys *k, const char *dir) {
    char list[280];
    memset(k, 0, sizeof *k);
    snprintf(list, sizeof list, "%s/words.txt", dir), snprintf(k->file, sizeof k->file, "%s/learned.txt", dir);
    int ok = words_open(&k->words, list);
    snprintf(list, sizeof list, "%s/pairs.bin", dir), pairs_open(&k->words, list);
    layout_hand(&k->hands[0], 0), layout_hand(&k->hands[1], 1), words_load(&k->words, k->hands, k->file), k->hand = k->hands[0];
    k->save = 1e18, k->now = k->said_at = -1e18, k->kind = KEYS_PROSE;
    wipe(k), fingers_drop(k), show_row(k), show_keys(k), keys_again(k);
    return ok;
}
void keys_close(keys *k) { keys_hide(k), words_close(&k->words); }
