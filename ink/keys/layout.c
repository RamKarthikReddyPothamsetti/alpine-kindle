/* layout.c: see layout.h. */
#include "layout.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const char *const pages[3][3] = {{"qwertyuiop", "asdfghjkl", "zxcvbnm"}, {"1234567890", "-/:;()$&@\"", ".,?!'"}, {"[]{}#%^*+=", "_\\|~<>`", ".,?!'"}}; /* the signs as on his iPhone */
static const char *const held[3] = {"1234567890", "@#$&*()'\"", "%-+=/;:"};                                                     /* as on the iPad: hold a letter for its sign */

int key_letter(int c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z'); }
int layout_held(int code) {
    for (int r = 0; r < 3 && key_letter(code); r++) { const char *at = strchr(pages[0][r], code | 32); if (at) return held[r][at - pages[0][r]]; }
    return 0;
}
static key_spot *add(key_map *m, int x, int y, int w, int h, int code, int look, const char *label) {
    key_spot *k = &m->k[m->n++];
    *k = (key_spot){.b = {x, y, w, h}, .code = code, .look = look};
    snprintf(k->label, sizeof k->label, "%s", label);
    return k;
}
const key_board *layout_board(int turned) {
    static const key_board board[2] = {{PAGE_W, PAGE_H, KEY_WIDE, KEY_HIGH, KEY_STEP, KEYS_Y, KEYS_END, QUICK_Y}, {PAGE_H, PAGE_W, TURNED_WIDE, TURNED_HIGH, TURNED_STEP, TURNED_Y, TURNED_END, TURNED_QUICK_Y}};
    return &board[turned != 0];
}
void layout_keys(key_map *m, int page, int shift, const char *enter) {
    const key_board *b = layout_board(m->turned);
    int wide = b->wide * 3 / 2, y = b->y;
    m->n = m->quick;
    for (int r = 0; r < 3; r++, y += b->step) {
        const char *row = pages[page][r];
        int n = (int)strlen(row), w = r == 2 && page ? (7 * b->wide + 6 * KEY_GAP - (n - 1) * KEY_GAP) / n : b->wide, x = (b->w - n * w - (n - 1) * KEY_GAP) / 2;
        if (r == 2) x = KEY_SIDE + wide + KEY_GAP;
        for (int i = 0; i < n; i++) {
            char t[2] = {shift && !page ? (char)(row[i] - 32) : row[i], 0};
            add(m, x + i * (w + KEY_GAP), y, w, b->high, t[0], KEY_PLAIN, t);
        }
    }
    y = b->y + 2 * b->step;
    add(m, KEY_SIDE, y, wide, b->high, page ? C_MORE : C_SHIFT, KEY_SPECIAL, page == PAGE_DIGITS ? "#+=" : page ? "?123" : shift ? "SHIFT" : "shift");
    add(m, b->w - KEY_SIDE - wide, y, wide, b->high, C_DELETE, KEY_SPECIAL, "del");
    y += b->step;
    add(m, KEY_SIDE, y, 2 * b->wide, b->high, C_PAGE, KEY_SPECIAL, page ? "abc" : "?123");
    add(m, KEY_SIDE + 2 * b->wide + KEY_GAP, y, b->w - 2 * KEY_SIDE - 5 * b->wide - 2 * KEY_GAP, b->high, ' ', KEY_SPECIAL, "");
    add(m, b->w - KEY_SIDE - 3 * b->wide, y, 3 * b->wide, b->high, C_ENTER, KEY_GO, enter);
}
void layout_quick(key_map *m, const quick_key *q, int n) {
    const key_board *b = layout_board(m->turned);
    key_spot keys[64];
    int many = m->n - m->quick, room = b->w - 2 * KEY_SIDE - (n - 1) * QUICK_GAP, ask = 0, words = 0, x = KEY_SIDE;
    memcpy(keys, m->k + m->quick, (size_t)many * sizeof *keys);
    for (int i = 0; i < n; i++) words += q[i].code <= C_WORD, ask += q[i].code <= C_WORD ? 0 : 36 + 18 * (int)strlen(q[i].label);
    m->n = 0;
    for (int i = 0; i < n; i++) {
        int own = q[i].code <= C_WORD ? (room - (n - words) * b->wide * 4 / 5) / words : words ? b->wide * 4 / 5 : 36 + 18 * (int)strlen(q[i].label) + (room - ask) / n;
        if (i == n - 1) own = b->w - KEY_SIDE - x;
        add(m, x, b->quick + 10, own, QUICK_KEY, q[i].code, q[i].on ? KEY_ON : KEY_QUICK, q[i].label);
        x += own + QUICK_GAP;
    }
    m->quick = n;
    memcpy(m->k + n, keys, (size_t)many * sizeof *keys), m->n = n + many;
}
void layout_hand(word_hand *h, int turned) {
    const key_board *b = layout_board(turned);
    /* Where he lands beside the middle of a key: low in the upper row, in the middle in the lowest letters, and the left thumb a little left, the
     * right one a little right. Measured on two of his five recordings (0 and 2), about two thirds of it; what he types moves it on (keys.c). */
    static const float down[3] = {20, 8, 0};
    memset(h, 0, sizeof *h), h->turned = turned;
    for (int r = 0; r < 3; r++) for (int i = 0, n = (int)strlen(pages[0][r]); i < n; i++) {
        int c = pages[0][r][i] - 'a', x = r == 2 ? KEY_SIDE + b->wide * 3 / 2 + KEY_GAP : (b->w - n * b->wide - (n - 1) * KEY_GAP) / 2;
        h->x[c] = (float)(x + i * (b->wide + KEY_GAP)) + (float)b->wide / 2, h->y[c] = (float)(b->y + r * b->step) + (float)b->high / 2;
        h->dx[c] = h->x[c] < (float)b->w / 2 ? -8 : 8, h->dy[c] = down[r] * (float)b->high / KEY_HIGH;
    }
    h->low = (float)(b->end - b->high), h->wide = (float)(b->wide + KEY_GAP) / (KEY_WIDE + KEY_GAP), h->high = (float)b->step / KEY_STEP;
}
/* His thumbs land low and between keys, so the nearest key counts, against where he usually lands. Its middle is a line on a wide key. */
int layout_at(const key_map *m, const word_hand *h, int x, int y) {
    enum { LOW = 12, REACH = 56 };
    const key_board *a = layout_board(m->turned);
    const int bar = a->end - a->high; /* the row of the space bar */
    int which = -1, quick = y < a->y - KEY_GAP / 2, space = y >= bar - KEY_GAP / 2, from = quick ? 0 : m->quick, to = quick ? m->quick : m->n;
    float best = 1e9f;
    if (y < a->quick || y >= a->end + KEY_GAP) return -1;
    for (int i = from; i < to; i++) {
        box b = m->k[i].b;
        if (quick || space) {
            int d = x < b.x ? b.x - x : x >= b.x + b.w ? x - b.x - b.w + 1 : 0;
            if (space && b.y < bar) continue;
            if (d <= REACH && (float)d < best) best = (float)d, which = i;
            continue;
        }
        if (b.y >= bar) continue;
        int c = key_letter(m->k[i].code) ? (m->k[i].code | 32) - 'a' : -1, half = b.w > a->wide ? (b.w - a->wide) / 2 : 0;
        float dx = (float)x - (float)b.x - (float)b.w / 2 - (c < 0 ? 0 : h->dx[c]), dy = (float)y - (float)b.y - (float)a->high / 2 - (c < 0 ? LOW : h->dy[c]);
        dx = dx < -half ? dx + (float)half : dx > half ? dx - (float)half : 0 == half ? dx : 0;
        if (abs((int)dx) > a->wide / 2 + REACH) continue;
        float d = dx * dx / (float)((a->wide + KEY_GAP) * (a->wide + KEY_GAP)) + dy * dy / (float)(a->step * a->step);
        if (d < best) best = d, which = i;
    }
    return which;
}
