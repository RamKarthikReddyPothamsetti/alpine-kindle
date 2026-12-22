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
void layout_keys(key_map *m, int page, int shift, const char *enter) {
    int wide = KEY_WIDE * 3 / 2, y = KEYS_Y;
    m->n = m->quick;
    for (int r = 0; r < 3; r++, y += KEY_STEP) {
        const char *row = pages[page][r];
        int n = (int)strlen(row), w = r == 2 && page ? (7 * KEY_WIDE + 6 * KEY_GAP - (n - 1) * KEY_GAP) / n : KEY_WIDE, x = (PAGE_W - n * w - (n - 1) * KEY_GAP) / 2;
        if (r == 2) x = KEY_SIDE + wide + KEY_GAP;
        for (int i = 0; i < n; i++) {
            char t[2] = {shift && !page ? (char)(row[i] - 32) : row[i], 0};
            add(m, x + i * (w + KEY_GAP), y, w, KEY_HIGH, t[0], KEY_PLAIN, t);
        }
    }
    y = KEYS_Y + 2 * KEY_STEP;
    add(m, KEY_SIDE, y, wide, KEY_HIGH, page ? C_MORE : C_SHIFT, KEY_SPECIAL, page == PAGE_DIGITS ? "#+=" : page ? "?123" : shift ? "SHIFT" : "shift");
    add(m, PAGE_W - KEY_SIDE - wide, y, wide, KEY_HIGH, C_DELETE, KEY_SPECIAL, "del");
    y += KEY_STEP;
    add(m, KEY_SIDE, y, 2 * KEY_WIDE, KEY_HIGH, C_PAGE, KEY_SPECIAL, page ? "abc" : "?123");
    add(m, KEY_SIDE + 2 * KEY_WIDE + KEY_GAP, y, PAGE_W - 2 * KEY_SIDE - 5 * KEY_WIDE - 2 * KEY_GAP, KEY_HIGH, ' ', KEY_SPECIAL, "");
    add(m, PAGE_W - KEY_SIDE - 3 * KEY_WIDE, y, 3 * KEY_WIDE, KEY_HIGH, C_ENTER, KEY_GO, enter);
}
void layout_quick(key_map *m, const quick_key *q, int n) {
    key_spot keys[64];
    int many = m->n - m->quick, room = PAGE_W - 2 * KEY_SIDE - (n - 1) * QUICK_GAP, ask = 0, words = 0, x = KEY_SIDE;
    memcpy(keys, m->k + m->quick, (size_t)many * sizeof *keys);
    for (int i = 0; i < n; i++) words += q[i].code <= C_WORD, ask += q[i].code <= C_WORD ? 0 : 36 + 18 * (int)strlen(q[i].label);
    m->n = 0;
    for (int i = 0; i < n; i++) {
        int own = q[i].code <= C_WORD ? (room - (n - words) * KEY_WIDE * 4 / 5) / words : words ? KEY_WIDE * 4 / 5 : 36 + 18 * (int)strlen(q[i].label) + (room - ask) / n;
        if (i == n - 1) own = PAGE_W - KEY_SIDE - x;
        add(m, x, QUICK_Y + 10, own, QUICK_KEY, q[i].code, q[i].on ? KEY_ON : KEY_QUICK, q[i].label);
        x += own + QUICK_GAP;
    }
    m->quick = n;
    memcpy(m->k + n, keys, (size_t)many * sizeof *keys), m->n = n + many;
}
void layout_hand(word_hand *h) {
    /* Where he lands beside the middle of a key: low in the upper row, in the middle in the lowest letters, and the left thumb a little left, the
     * right one a little right. Measured on two of his five recordings (0 and 2), about two thirds of it; what he types moves it on (keys.c). */
    static const float down[3] = {20, 8, 0};
    memset(h, 0, sizeof *h);
    for (int r = 0; r < 3; r++) for (int i = 0, n = (int)strlen(pages[0][r]); i < n; i++) {
        int c = pages[0][r][i] - 'a', x = r == 2 ? KEY_SIDE + KEY_WIDE * 3 / 2 + KEY_GAP : (PAGE_W - n * KEY_WIDE - (n - 1) * KEY_GAP) / 2;
        h->x[c] = (float)(x + i * (KEY_WIDE + KEY_GAP)) + KEY_WIDE / 2.f, h->y[c] = (float)(KEYS_Y + r * KEY_STEP) + KEY_HIGH / 2.f;
        h->dx[c] = h->x[c] < PAGE_W / 2.f ? -8 : 8, h->dy[c] = down[r];
    }
    h->low = KEYS_END - KEY_HIGH;
}
/* His thumbs land low and between keys, so the nearest key counts, against where he usually lands. Its middle is a line on a wide key. */
int layout_at(const key_map *m, const word_hand *h, int x, int y) {
    enum { LOW = 12, REACH = 56 };
    int which = -1, quick = y < KEYS_Y - KEY_GAP / 2, space = y >= KEYS_END - KEY_HIGH - KEY_GAP / 2, from = quick ? 0 : m->quick, to = quick ? m->quick : m->n;
    float best = 1e9f;
    if (y < QUICK_Y || y >= KEYS_END + KEY_GAP) return -1;
    for (int i = from; i < to; i++) {
        box b = m->k[i].b;
        if (quick || space) {
            int d = x < b.x ? b.x - x : x >= b.x + b.w ? x - b.x - b.w + 1 : 0;
            if (space && b.y < KEYS_END - KEY_HIGH) continue;
            if (d <= REACH && (float)d < best) best = (float)d, which = i;
            continue;
        }
        if (b.y >= KEYS_END - KEY_HIGH) continue;
        int c = key_letter(m->k[i].code) ? (m->k[i].code | 32) - 'a' : -1, half = b.w > KEY_WIDE ? (b.w - KEY_WIDE) / 2 : 0;
        float dx = (float)x - (float)b.x - (float)b.w / 2 - (c < 0 ? 0 : h->dx[c]), dy = (float)y - (float)b.y - KEY_HIGH / 2.f - (c < 0 ? LOW : h->dy[c]);
        dx = dx < -half ? dx + (float)half : dx > half ? dx - (float)half : 0 == half ? dx : 0;
        if (abs((int)dx) > KEY_WIDE / 2 + REACH) continue;
        float d = dx * dx / ((KEY_WIDE + KEY_GAP) * (KEY_WIDE + KEY_GAP)) + dy * dy / (KEY_STEP * KEY_STEP);
        if (d < best) best = d, which = i;
    }
    return which;
}
