/* suggest.h: word suggestions and careful correction for the on-screen keyboard.
 * Uses words.h; apps/suggest.off turns it off, /root/apps/words.txt is the list. Places are app px (ui.h). */
#ifndef SUGGEST_H
#define SUGGEST_H
#include "quick.h"
#include "words.h"
#include "slide_word.h"
#include <time.h>

#define SUG_FILE "/root/apps/words.txt"
#define SUG_OFF "/root/apps/suggest.off"
#define SUG_H 64
#define SUG_STR 40
#define SUG_GAP 200            /* ms between two A2 refreshes of the strip */
#define SUG_IGNORE_MAX 64
#define SUG_SPACE 2            /* in have[]: this space came from a word choice, so it moves with the text */
#define SUG_PATH 512           /* places of one finger kept for a slide */
#define SUG_SLIDE_POINTS 6     /* fewer places than this is a tap, however far it jumped (the panel joins two quick taps into one touch) */

typedef struct {
    int old_len;               /* characters before the cursor to delete on the Mac */
    char ins[QUICK_BYTES];     /* word or quick key to type after those deletes */
    int ins_char;              /* character to type after ins (0: none) */
    int undo;                  /* this delete took back an autocorrection */
} sug_change;

typedef struct {
    int on;                    /* words list opened and suggest.off absent */
    int tried;                 /* words_open was tried */
    int literal, secret;       /* exact input has no automatic spaces or fixes. Secrets also have no strip. */
    int allowed;               /* this field may suggest */
    int kb_open;               /* the keyboard is shown */
    words *w;
    int cap;
    int *tx, *ty;
    unsigned char *have;
    int nout;
    char typed[SUG_STR], best[SUG_STR], second[SUG_STR];
    char cell[3][SUG_STR];
    int ncell;
    int word_start, word_end;
    int sure;
    /* what is on the panel's strip */
    int shown_n;
    char shown[3][SUG_STR];
    int shown_on;
    int pending;
    long long last_draw;
    /* undo of the last autocorrection */
    int undo;
    int undo_start, undo_len, undo_sep;
    char undo_orig[SUG_STR], undo_cur[SUG_STR];
    int undo_tx[SUG_STR], undo_ty[SUG_STR];
    unsigned char undo_have[SUG_STR];
    int undo_sep_tx, undo_sep_ty, undo_sep_have;
    char ignored[SUG_IGNORE_MAX][SUG_STR];
    int nignored;
    /* slide typing: the finger's places since it landed on a letter key, and the last slid word */
    int path_on, npath, path_dx, path_dy;
    int path[SUG_PATH][2], path_ms[SUG_PATH];
    int warm;                  /* the slide index is built (about 5 ms here, 0.15 s on the tablet: once, when the keyboard has been drawn) */
    int slid, slid_start, slid_len; /* the word just typed by a slide: buf[slid_start..+slid_len) and a space after it */
} suggest;

static long long sug_now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (long long)t.tv_sec * 1000LL + t.tv_nsec / 1000000LL;
}

static void sug_init(suggest *s, int cap) {
    memset(s, 0, sizeof *s);
    s->cap = cap > 0 ? cap : 1;
    s->tx = (int *)malloc(sizeof(int) * (size_t)s->cap);
    s->ty = (int *)malloc(sizeof(int) * (size_t)s->cap);
    s->have = (unsigned char *)calloc((size_t)s->cap, 1);
    if (!s->tx || !s->ty || !s->have) {
        free(s->tx), free(s->ty), free(s->have);
        s->tx = s->ty = 0, s->have = 0, s->cap = 0;
        s->on = s->allowed = 0;
    }
    s->last_draw = -SUG_GAP;
    s->word_start = s->word_end = -1;
}

static int sug_can_slide(const suggest *s) { return s->on && s->allowed && s->kb_open && s->w != NULL; }
static int sug_active(const suggest *s) { return sug_can_slide(s) && !s->secret; }
static int sug_top(void) { return quick_top() - SUG_H; }
static int sug_keys_top(const suggest *s) { return sug_active(s) ? sug_top() : quick_top(); }
static int sug_in_strip(const suggest *s, int y) { return sug_active(s) && y >= sug_top() && y < quick_top(); }
static int sug_cell_at(int x) { int c = x * 3 / W; return c < 0 ? 0 : c > 2 ? 2 : c; }

static void sug_touch_insert(suggest *s, int at, int n, int oldlen) {
    if (at < 0 || at > oldlen || oldlen < 0) return;
    if (n <= 0) return;
    if (oldlen + n > s->cap) n = s->cap - oldlen;
    if (n <= 0) return;
    for (int i = oldlen - 1; i >= at; i--) {
        s->tx[i + n] = s->tx[i];
        s->ty[i + n] = s->ty[i];
        s->have[i + n] = s->have[i];
    }
    for (int i = 0; i < n; i++) s->have[at + i] = 0;
}
static void sug_touch_delete(suggest *s, int at, int n, int oldlen) {
    if (at < 0 || n <= 0 || at + n > oldlen) return;
    for (int i = at; i < oldlen - n; i++) {
        s->tx[i] = s->tx[i + n];
        s->ty[i] = s->ty[i + n];
        s->have[i] = s->have[i + n];
    }
    int tail = oldlen - n > 0 ? oldlen - n : 0;
    for (int i = tail; i < oldlen && i < s->cap; i++) s->have[i] = 0;
}
static void sug_touch_set(suggest *s, int at, int x, int y) {
    if (at < 0 || at >= s->cap) return;
    s->tx[at] = x, s->ty[at] = y, s->have[at] = 1;
}
static void sug_mark_ignored(suggest *s, const char *word) {
    if (!word || !word[0]) return;
    for (int i = 0; i < s->nignored; i++)
        if (strcmp(s->ignored[i], word) == 0) return;
    int i = s->nignored < SUG_IGNORE_MAX ? s->nignored++ : SUG_IGNORE_MAX - 1;
    snprintf(s->ignored[i], SUG_STR, "%s", word);
}
static int sug_is_ignored(const suggest *s, const char *word) {
    for (int i = 0; i < s->nignored; i++)
        if (strcmp(s->ignored[i], word) == 0) return 1;
    return 0;
}

static int sug_ascii_letter(unsigned char c) {
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z');
}

/* Fills cells from the word that ends at cur. */
static void sug_recompute(suggest *s, const char *buf, int len, int cur) {
    s->slid = 0; /* any edit or move of the cursor ends the swap of a slid word */
    s->nout = 0, s->ncell = 0, s->sure = 0;
    memset(s->typed, 0, sizeof s->typed);
    memset(s->best, 0, sizeof s->best);
    memset(s->second, 0, sizeof s->second);
    memset(s->cell, 0, sizeof s->cell);
    s->word_start = s->word_end = -1;
    if (!sug_active(s) || !buf || cur < 0 || cur > len) return;
    int start = cur;
    while (start > 0 && cur - start < 32 && sug_ascii_letter((unsigned char)buf[start - 1])) start--;
    int n = cur - start;
    if (n <= 0 || n > 32) return;
    if (start > 0 && sug_ascii_letter((unsigned char)buf[start - 1])) return; /* longer than words_fix takes */
    memcpy(s->typed, buf + start, (size_t)n);
    s->typed[n] = 0;
    int touch[32][2];
    for (int i = 0; i < n; i++) {
        int p = start + i;
        if (s->have[p] == 1) touch[i][0] = s->tx[p], touch[i][1] = s->ty[p];
        else touch[i][0] = touch[i][1] = INT_MIN;
    }
    char out[3][32];
    int count = words_fix(s->w, s->typed, touch, n, out);
    s->word_start = start, s->word_end = cur;
    if (count <= 0) return;
    s->nout = count;
    snprintf(s->cell[0], SUG_STR, "%s", s->typed);
    snprintf(s->cell[1], SUG_STR, "%s", out[0]);
    snprintf(s->best, SUG_STR, "%s", out[0]);
    if (count > 1) {
        snprintf(s->cell[2], SUG_STR, "%s", out[1]);
        snprintf(s->second, SUG_STR, "%s", out[1]);
        s->ncell = 3;
    } else s->ncell = 2;
    s->sure = !s->literal && words_sure(s->w, s->typed, s->best);
}

static int sug_same_shown(const suggest *s) {
    if (s->shown_n != s->ncell) return 0;
    for (int i = 0; i < s->ncell; i++)
        if (strcmp(s->shown[i], s->cell[i]) != 0) return 0;
    return 1;
}

/* After any change of text or cursor: update the suggestion and mark the strip for its next A2 turn. */
static void sug_update(suggest *s, const char *buf, int len, int cur) {
    sug_recompute(s, buf, len, cur);
    if (!sug_active(s)) s->pending = (s->shown_on || s->shown_n) ? 1 : 0;
    else s->pending = sug_same_shown(s) ? 0 : 1;
}

static void sug_clear_buffer(suggest *s) {
    s->slid = s->path_on = 0;
    if (s->cap > 0) memset(s->have, 0, (size_t)s->cap);
    s->undo = 0;
    s->nout = 0, s->ncell = 0, s->sure = 0;
    memset(s->typed, 0, sizeof s->typed);
    memset(s->best, 0, sizeof s->best);
    memset(s->second, 0, sizeof s->second);
    memset(s->cell, 0, sizeof s->cell);
    s->word_start = s->word_end = -1;
    if (s->shown_n || s->shown_on) s->pending = 1;
}

static void sug_invalidate_undo(suggest *s) { s->undo = 0; }

/* Registers the keyboard's letter key centres with words.h. */
static void sug_keys(suggest *s) {
    if (!s->w) return;
    int sym = kb_sym, sh = kb_shift;
    kb_sym = kb_shift = 0;
    kb_layout();
    int at[64][2], n = 0;
    char ls[65];
    for (int i = 0; i < kb_nkeys && n < 64; i++) {
        int c = kb_keys[i].code;
        if ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z')) {
            at[n][0] = kb_keys[i].r.x + kb_keys[i].r.w / 2;
            at[n][1] = kb_keys[i].r.y + kb_keys[i].r.h / 2;
            ls[n++] = (char)c;
        }
    }
    ls[n] = 0;
    if (n > 0) words_keys(s->w, (const int (*)[2])at, ls, n);
    kb_sym = sym, kb_shift = sh;
    kb_layout();
}

/* Keyboard opens (or the field gets the focus): open the list the first time, if allowed. */
static int sug_letter_at(int x, int y);
enum { SUG_DISABLED, SUG_PROSE, SUG_LITERAL, SUG_SECRET };
static void sug_kb_open(suggest *s, int set, int mode, const char *buf, int len, int cur) {
    int allowed = mode && s->cap && len < s->cap;
    s->literal = mode == SUG_LITERAL || mode == SUG_SECRET;
    s->secret = mode == SUG_SECRET;
    s->path_on = s->undo = 0;
    if (set < 0) quick_close();
    else quick_open(set);
    s->kb_open = 1;
    if (access(SUG_OFF, F_OK) == 0) allowed = 0;
    s->allowed = allowed;
    if (allowed) {
        if (!s->tried) {
            s->tried = 1;
            s->w = words_open(SUG_FILE);
            s->on = s->w != NULL;
        }
        if (s->on) sug_keys(s);
    }
    if (!s->on) s->allowed = 0;
    ink_slides = sug_can_slide(s) ? sug_letter_at : 0;
    ink_keyboard(1, sug_keys_top(s));
    if (!sug_active(s)) {
        s->pending = 0;
        s->shown_on = 0;
        s->shown_n = 0;
        memset(s->shown, 0, sizeof s->shown);
    }
    sug_recompute(s, buf, len, cur);
    if (sug_active(s)) s->pending = sug_same_shown(s) ? 0 : 1;
}

static void sug_kb_close(suggest *s) {
    if (s->secret) {
        memset(s->path, 0, sizeof s->path);
        memset(s->path_ms, 0, sizeof s->path_ms);
    }
    quick_close();
    ink_slides = 0;
    ink_set_kb_open(0);
    s->kb_open = s->slid = s->path_on = 0;
    s->allowed = 0;
    s->undo = 0;
    s->pending = 0;
    s->shown_on = 0;
    s->shown_n = 0;
}

/* Pure black and white letters for A2. Returns the x where the text ends. */
static int sug_ink(font *f, int px, int x, int y, const char *t) {
    int base = y + font_ascent(f, px);
    while (*t) {
        const glyph *g = glyph_get(f, px, utf8_next(&t));
        for (int j = 0; j < g->h; j++) {
            int yy = base + g->oy + j;
            if (yy < 0 || yy >= H) continue;
            for (int i = 0; i < g->w; i++) {
                int xx = x + g->ox + i;
                if (g->bm[j * g->w + i] > 110 && xx >= 0 && xx < W) fb[yy * PITCH + xx] = BLACK;
            }
        }
        x += g->adv;
    }
    return x;
}
static int sug_text_w(font *f, int px, const char *t) {
    int w = 0;
    while (*t) w += glyph_get(f, px, utf8_next(&t))->adv;
    return w;
}
static int sug_fit_px(font *f, int px, int room, const char *t) {
    while (px > 14 && sug_text_w(f, px, t) > room) px--;
    return px;
}
static void sug_ink_cell(int px, int x, int y, int room, const char *t) {
    if (!t || !t[0]) return;
    px = sug_fit_px(&f_ui_bold, px, room, t);
    int w = sug_text_w(&f_ui_bold, px, t);
    sug_ink(&f_ui_bold, px, x + (room - w) / 2, y + (SUG_H - px) / 2 - 4, t);
}

/* Paints the strip into the frame buffer (no refresh). */
static void sug_paint(suggest *s) {
    int top = sug_top();
    fill(0, top, W, SUG_H, WHITE);
    if (!sug_active(s) || s->ncell <= 0) return;
    int cw = W / 3;
    fill(0, top, W, 2, BLACK);
    fill(0, top + SUG_H - 2, W, 2, BLACK);
    fill(cw - 1, top, 2, SUG_H, BLACK);
    fill(2 * cw - 1, top, 2, SUG_H, BLACK);
    for (int i = 0; i < 3; i++)
        if (i < s->ncell && s->cell[i][0])
            sug_ink_cell(32, i * cw + 8, top, cw - 16, s->cell[i]);
}

/* Records that what is in the frame buffer is what the strip should show. */
static void sug_sync(suggest *s) {
    s->shown_n = sug_active(s) ? s->ncell : 0;
    for (int i = 0; i < 3; i++) snprintf(s->shown[i], SUG_STR, "%s", i < s->shown_n ? s->cell[i] : "");
    s->shown_on = sug_active(s);
    s->pending = 0;
    s->last_draw = sug_now();
}

/* Full redraw of the page: paint and remember, the page's own refresh sends it. */
static void sug_draw_full(suggest *s) {
    sug_paint(s);
    sug_sync(s);
}

/* Time until the strip wants its next A2 refresh, or -1. */
static int sug_next_ms(const suggest *s) {
    if (!sug_active(s) || !s->pending) return -1;
    long long now = sug_now(), due = s->last_draw + SUG_GAP;
    if (due <= now) return 0;
    long long d = due - now;
    return d > 1000 ? 1000 : (int)d;
}

/* Called in the app's loop: at most one A2 refresh each SUG_GAP ms, always with the newest state. */
static void sug_tick(suggest *s) {
    if (!sug_can_slide(s)) {
        s->pending = 0;
        return;
    }
    if (!s->warm && sug_now() > s->last_draw + 50) s->warm = 1, sw_index_ready(s->w); /* idle: the first slide must not wait for it */
    if (!s->pending) return;
    if (sug_same_shown(s)) {
        s->pending = 0;
        return;
    }
    long long now = sug_now();
    if (now < s->last_draw + SUG_GAP) return;
    sug_paint(s);
    refresh(0, sug_top(), W, SUG_H, WF_A2, 0, 0);
    sug_sync(s);
    s->last_draw = now;
}

/* ---- editing with touch places, autocorrection and its undo ---------------------------------------------- */

static int sug_insert_raw(suggest *s, char *buf, int *len, int *cur, int cap, int ch, int tx, int ty, int record) {
    if (*len >= cap - 1) return 0;
    int old = *len;
    memmove(buf + *cur + 1, buf + *cur, (size_t)(*len - *cur) + 1);
    buf[*cur] = (char)ch;
    (*len)++, (*cur)++;
    if (record) {
        if (s->on && s->allowed) {
            sug_touch_insert(s, *cur - 1, 1, old);
            if (tx != INT_MIN || ty != INT_MIN) sug_touch_set(s, *cur - 1, tx, ty);
        }
    }
    return 1;
}

static int sug_is_sep(int ch) {
    return ch == ' ' || ch == '.' || ch == ',' || ch == '?' || ch == '!';
}

/* A typed character: autocorrects before a separator when sure, then inserts it. */
static void sug_type(suggest *s, char *buf, int *len, int *cur, int cap, int ch, int tx, int ty, sug_change *chg) {
    memset(chg, 0, sizeof *chg);
    int on = sug_active(s);
    if (!on) {
        s->undo = 0;
        if (sug_insert_raw(s, buf, len, cur, cap, ch, tx, ty, 0)) chg->ins_char = ch;
        return;
    }
    /* the state for the word that ends here is already current from the last update */
    int did_auto = 0;
    if (sug_is_sep(ch) && s->nout > 0 && s->sure && s->word_end == *cur && s->word_start >= 0 &&
        !sug_is_ignored(s, s->typed) && strcmp(s->typed, s->best) != 0) {
        int start = s->word_start, oldn = *cur - start;
        int newn = (int)strlen(s->best);
        if (oldn > 0 && newn > 0 && *len - oldn + newn + 1 <= cap - 1) {
            /* keep the typed touches and text for the undo */
            int ox[SUG_STR], oy[SUG_STR];
            unsigned char oh[SUG_STR];
            memset(oh, 0, sizeof oh);
            for (int i = 0; i < oldn && i < SUG_STR; i++) {
                int p = start + i;
                if (p < s->cap && s->have[p] == 1) ox[i] = s->tx[p], oy[i] = s->ty[p], oh[i] = 1;
                else ox[i] = oy[i] = INT_MIN, oh[i] = 0;
            }
            memmove(buf + start + newn, buf + *cur, (size_t)(*len - *cur) + 1);
            memcpy(buf + start, s->best, (size_t)newn);
            int oldlen = *len;
            *len += newn - oldn;
            *cur += newn - oldn;
            sug_touch_delete(s, start, oldn, oldlen);
            sug_touch_insert(s, start, newn, oldlen - oldn);
            s->undo = 1;
            s->undo_start = start, s->undo_len = newn, s->undo_sep = ch;
            snprintf(s->undo_orig, SUG_STR, "%s", s->typed);
            snprintf(s->undo_cur, SUG_STR, "%s", s->best);
            for (int i = 0; i < SUG_STR; i++) {
                s->undo_tx[i] = i < oldn ? ox[i] : INT_MIN;
                s->undo_ty[i] = i < oldn ? oy[i] : INT_MIN;
                s->undo_have[i] = i < oldn ? oh[i] : 0;
            }
            chg->old_len = oldn;
            snprintf(chg->ins, SUG_STR, "%s", s->best);
            chg->ins_char = ch;
            did_auto = 1;
        }
    }
    if (!did_auto) s->undo = 0;
    if (sug_insert_raw(s, buf, len, cur, cap, ch, tx, ty, 1)) {
        chg->ins_char = ch;
        if (did_auto) {
            s->undo_sep_have = (tx != INT_MIN || ty != INT_MIN) ? 1 : 0;
            s->undo_sep_tx = tx, s->undo_sep_ty = ty;
        }
    } else if (did_auto) {
        /* could not insert the separator: the replacement was made without it; still tell the Mac */
        chg->ins_char = 0;
        s->undo = 0;
        s->undo_sep_have = 0;
    }
    sug_update(s, buf, *len, *cur);
}

/* One quick key is one insertion, even when it contains several UTF-8 characters. */
static int sug_quick(suggest *s, char *buf, int *len, int *cur, int cap, const char *t, sug_change *chg) {
    int n = strlen(t);
    if (sug_active(s) && *cur && quick_eats_space(t) && buf[*cur - 1] == ' ' && s->have[*cur - 1] == SUG_SPACE) {
        buf[*cur - 1] = *t;
        s->have[*cur - 1] = s->undo = 0;
        *chg = (sug_change){.old_len = 1, .ins_char = *t};
        sug_update(s, buf, *len, *cur);
    } else if (n == 1) {
        sug_type(s, buf, len, cur, cap, *t, INT_MIN, INT_MIN, chg);
        return chg->ins_char != 0;
    } else {
        if (*len + n >= cap) return 0;
        memmove(buf + *cur + n, buf + *cur, (size_t)(*len - *cur + 1));
        memcpy(buf + *cur, t, n);
        if (sug_active(s)) sug_touch_insert(s, *cur, n, *len);
        *len += n, *cur += n, s->undo = 0;
        *chg = (sug_change){0};
        memcpy(chg->ins, t, n + 1);
        sug_update(s, buf, *len, *cur);
    }
    return 1;
}

/* A delete: if it directly follows an autocorrection, it takes it back; else deletes one UTF-8 character. */
static int sug_back(suggest *s, char *buf, int *len, int *cur, int cap, sug_change *chg) {
    memset(chg, 0, sizeof *chg);
    int on = sug_active(s);
    if (on && s->undo) {
        int start = s->undo_start, clen = s->undo_len, olen = (int)strlen(s->undo_orig);
        int total = clen + 1;
        if (s->undo_sep && *cur == start + total && start >= 0 && start + total <= *len &&
            memcmp(buf + start, s->undo_cur, (size_t)clen) == 0 && buf[start + clen] == (char)s->undo_sep &&
            *len - total + olen + 1 <= cap - 1) {
            int oldlen = *len;
            memmove(buf + start + olen + 1, buf + start + total, (size_t)(*len - total - start) + 1);
            memcpy(buf + start, s->undo_orig, (size_t)olen);
            buf[start + olen] = (char)s->undo_sep;
            *len += (olen + 1) - total;
            *cur = start + olen + 1;
            sug_touch_delete(s, start, total, oldlen);
            sug_touch_insert(s, start, olen + 1, oldlen - total);
            for (int i = 0; i < olen && i < SUG_STR; i++) {
                if (s->undo_have[i] && start + i < s->cap) {
                    s->tx[start + i] = s->undo_tx[i], s->ty[start + i] = s->undo_ty[i], s->have[start + i] = 1;
                }
            }
            if (s->undo_sep_have && start + olen < s->cap) {
                s->tx[start + olen] = s->undo_sep_tx, s->ty[start + olen] = s->undo_sep_ty;
                s->have[start + olen] = 1;
            }
            sug_mark_ignored(s, s->undo_orig);
            snprintf(chg->ins, SUG_STR, "%s", s->undo_orig);
            chg->old_len = total;
            chg->ins_char = s->undo_sep;
            chg->undo = 1;
            s->undo = 0;
            sug_update(s, buf, *len, *cur);
            return 1;
        }
        s->undo = 0;
    }
    if (*cur <= 0) {
        if (on) sug_update(s, buf, *len, *cur);
        return 0;
    }
    int prev = utf8_prev(buf, *cur), n = *cur - prev, oldlen = *len;
    memmove(buf + prev, buf + *cur, (size_t)(*len - *cur) + 1);
    *len -= n, *cur = prev;
    if (on) {
        sug_touch_delete(s, prev, n, oldlen);
        sug_update(s, buf, *len, *cur);
    }
    return 1;
}

/* Moves the cursor: the strip speaks about the word that ends at the new place. */
static void sug_cursor(suggest *s, const char *buf, int len, int cur) {
    s->undo = 0;
    if (s->on && s->allowed) sug_update(s, buf, len, cur);
}

/* Replace the same span for a slide, its alternatives and a tapped suggestion.
 * Only prose gets a trailing space. The Mac receives exactly the same edit. */
static int sug_replace(suggest *s, char *buf, int *len, int *cur, int cap, int start,
                       const char *word, int lead, sug_change *chg) {
    int n = (int)strlen(word), old = *cur - start, space = !s->literal;
    int add = lead + n + space;
    if (start < 0 || old < 0 || *cur > *len || !n || n > 32 || *len - old + add >= cap) return 0;
    if (lead) chg->ins[0] = ' ';
    memcpy(chg->ins + lead, word, n + 1);
    chg->old_len = old;
    chg->ins_char = space ? ' ' : 0;
    memmove(buf + start + add, buf + *cur, (size_t)(*len - *cur) + 1);
    memcpy(buf + start, chg->ins, lead + n);
    if (space) buf[start + add - 1] = ' ';
    if (sug_active(s)) {
        sug_touch_delete(s, start, old, *len);
        sug_touch_insert(s, start, add, *len - old);
        if (space) s->have[start + add - 1] = SUG_SPACE;
    }
    *len += add - old, *cur = start + add;
    s->undo = 0;
    return 1;
}

static int sug_swap(suggest *s, char *buf, int *len, int *cur, int cap, int cell, sug_change *chg) {
    if (!sug_active(s) || cell <= 0 || cell >= s->ncell) return 0;
    int start = s->slid_start, old = s->slid_len;
    if (*cur != start + old + !s->literal || start < 0 || *cur > *len) return 0;
    if (memcmp(buf + start, s->cell[0], (size_t)old) || (!s->literal && buf[start + old] != ' ')) return 0;
    if (!sug_replace(s, buf, len, cur, cap, start, s->cell[cell], 0, chg)) return 0;
    char tmp[SUG_STR];
    snprintf(tmp, SUG_STR, "%s", s->cell[0]);
    snprintf(s->cell[0], SUG_STR, "%s", s->cell[cell]);
    snprintf(s->cell[cell], SUG_STR, "%s", tmp);
    s->slid_len = (int)strlen(s->cell[0]), s->pending = sug_same_shown(s) ? 0 : 1;
    return 1;
}

/* A tap on a cell: replaces the word ending at the cursor by that word and a space. Returns 1 when handled. */
static int sug_tap(suggest *s, char *buf, int *len, int *cur, int cap, int cell, sug_change *chg) {
    memset(chg, 0, sizeof *chg);
    if (s->slid) return sug_swap(s, buf, len, cur, cap, cell, chg);
    if (!sug_active(s) || cell < 0 || cell >= s->ncell || !s->cell[cell][0]) return 0;
    if (s->word_start < 0 || s->word_end != *cur) return 0;
    if (!sug_replace(s, buf, len, cur, cap, s->word_start, s->cell[cell], 0, chg)) return 0;
    sug_update(s, buf, *len, *cur);
    return 1;
}

/* ---- slide typing: the finger goes over the letter keys without lifting (not the space bar: that moves the cursor) -------- */

/* The panel sends a place only when the finger has moved: while it rests on a key nothing comes. slide_word wants places
 * every 10 to 20 ms (a rest is what tells it the letter is meant), so a gap is filled with the place the finger stood on. */
static void sug_path_add(suggest *s, int x, int y, double now) {
    int ms = (int)((long long)now & 0x3fffffff);
    x += s->path_dx, y += s->path_dy;
    if (s->npath > 0) {
        int last = s->npath - 1, lx = s->path[last][0], ly = s->path[last][1];
        for (int t = s->path_ms[last] + 15; t < ms - 8 && s->npath < SUG_PATH - 1; t += 15)
            s->path[s->npath][0] = lx, s->path[s->npath][1] = ly, s->path_ms[s->npath] = t, s->npath++;
    }
    if (s->npath < SUG_PATH) s->path[s->npath][0] = x, s->path[s->npath][1] = y, s->path_ms[s->npath] = ms, s->npath++;
}
/* The letter key under a place of the keyboard (kb_keys), or 0. */
static int sug_letter_at(int x, int y) {
    for (int i = 0; i < kb_nkeys; i++)
        if (hit(kb_keys[i].r, x, y)) { int c = kb_keys[i].code; return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z'); }
    return 0;
}
/* x, y: the place moved onto its key, as every place of this touch is; ux, uy: the true one (inkshell.h: ink_push_down). */
static void sug_path_down(suggest *s, int x, int y, int ux, int uy, int letter, double now) {
    s->path_on = sug_can_slide(s) && letter, s->npath = 0, s->path_dx = ux - x, s->path_dy = uy - y;
    if (s->path_on) sug_path_add(s, x, y, now);
}
static void sug_path_move(suggest *s, int x, int y, double now) {
    if (s->path_on) sug_path_add(s, x, y, now);
}
static void sug_path_stop(suggest *s) { s->path_on = s->npath = 0; }

/* The lift. A slide (many places, no jumps, over a stretch longer than a tap smears) types the best word and a space at the
 * cursor and puts the other two choices on the strip; a tap on one swaps it in. Returns 1 when it was a slide: the lift types no key. */
static int sug_slide(suggest *s, char *buf, int *len, int *cur, int cap, int x, int y, double now, sug_change *chg) {
    memset(chg, 0, sizeof *chg);
    int on = s->path_on;
    if (on) sug_path_add(s, x, y, now);
    int n = s->npath;
    s->path_on = s->npath = 0;
    if (!on || !sug_can_slide(s) || n < SUG_SLIDE_POINTS) return 0;
    if (!slide_is(s->w, (const int (*)[2])s->path, s->path_ms, n)) return 0;
    char out[3][32];
    int count = slide_word(s->w, (const int (*)[2])s->path, s->path_ms, n, out);
    if (count <= 0) return 0;
    int wl = (int)strlen(out[0]);
    int lead = !s->literal && *cur > 0 && sug_ascii_letter((unsigned char)buf[*cur - 1]);
    int at = *cur;
    if (!sug_replace(s, buf, len, cur, cap, at, out[0], lead, chg)) return 1; /* full: never type just the landing key */
    if (s->secret) return 1;
    sug_recompute(s, buf, *len, *cur); /* clears the cells... */
    s->undo = 0;
    s->slid = 1, s->slid_start = at + lead, s->slid_len = wl;
    s->ncell = count;
    memset(s->cell, 0, sizeof s->cell);
    for (int i = 0; i < count; i++) snprintf(s->cell[i], SUG_STR, "%s", out[i]);
    s->pending = sug_same_shown(s) ? 0 : 1;
    return 1;
}

#endif
