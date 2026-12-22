/* words.c: see words.h. The bar is that of desk/shell.h, the page "More" that of apps/more/more.c, line by line with the same shaking of the hand. */
#define HOME_DRAWS
#include "pen.h"
#include "words.h"
#include <unistd.h>
#ifndef HOME_NAME
#define HOME_NAME "Chalk OS"
#endif
enum { W = HOUSE_W, H = HOUSE_H };

static void on(uint8_t *page, unsigned seed) { pen_on(page, W, W, H), pen_seed(seed); }

/* ---- the bar ---- */

static void battery(float x, const bar_facts *b) {
    pen_box(x, 11, 32, 16, 3, 0), pen_lines(PEN_P({x + 36, 16}, {x + 36, 22}), 4, 1.3f, 1);
    if (b->charging) { for (int ink = 0; ink < 2; ink++) pen_lines(PEN_P({x + 20, 6}, {x + 12, 20}, {x + 21, 18}, {x + 13, 33}), ink ? 3.6f : 9, .4f, ink); return; } /* a bolt with a white edge */
    for (int i = 0, n = (24 * b->battery + 50) / 100; i < n; i++) pen_dot(x + 4.5f + i, 19, .6f, 1), pen_dot(x + 4.5f + i, 16, 1.6f, 1), pen_dot(x + 4.5f + i, 22, 1.6f, 1), pen_dot(x + 4.5f + i, 19, 2, 1);
}
static void wifi(float u, int strength) { /* one arc less for each step */
    pen_disc(u, 26, 3, 1);
    for (float r = 9; r <= (strength == 1 ? 0 : strength == 2 ? 9 : 16); r += 7) pen_line(PEN_P({u - r * .75f, 26 - r * .62f}, {u, 26 - r}, {u + r * .75f, 26 - r * .62f}), 3, 1.3f, 1);
    if (!strength) for (int ink = 0; ink < 2; ink++) pen_lines(PEN_P({u - 13, 8}, {u + 13, 30}), ink ? 3.4f : 9, .4f, ink); /* no network: struck out */
}
void words_bar(uint8_t *page, const bar_facts *b) {
    char part[8];
    memset(page, 255, HOUSE_BAR * W);
    on(page, 5), pen_lines(PEN_P({-6, 37}, {380, 36}, {W + 6.f, 37}), 3, .9f, 1);
    float right = W - 62;
    pen_seed(8), pen_write(HOME_NAME, 24, 28, 1.3f, 0, 2.8f, 1);
    pen_seed(50), battery(right, b);
    snprintf(part, sizeof part, "%d%%", b->battery);
    pen_seed(55), pen_write(part, right - 10, 28, 1.3f, 2, 2.6f, 1), right -= pen_width(part, 1.3f) + 14;
    pen_seed(60), wifi(right - 26, b->wifi);
    if (b->computer) pen_seed(70), pen_box(right - 85, 10, 22, 14, 3, 0), pen_lines(PEN_P({right - 91, 28}, {right - 57, 28}), 3.4f, .6f, 1);
}
void words_date(uint8_t *page, const char *date, int night) { on(page, 41), pen_write(date, W / 2, HOUSE_DATE_Y, 1.85f, 1, 0, !night); }
void words_rooms(uint8_t *page) {
    on(page, 700);
    for (int i = 0; i < HOUSE_ROOMS; i++) {
        float x = house_rooms[i].x, y = house_rooms[i].y, w = house_rooms[i].w;
        pen_box(x + 6, y + 6, w - 12, house_rooms[i].h - 12, 5, 0), pen_write(house_rooms[i].name, x + w / 2, y + house_rooms[i].h / 2.f + 14, 3, 1, 0, 1);
    }
}

/* ---- "More" ---- */

const more_row more_rows[MORE_ROWS] = {{"Sketch", "sketch", 1}, {"Wi-Fi", "wifi", 2}, {"Video", "video", 3}, {"Illusions", "illusions", 4}, {"Inkwell's home", "inkwell", 0},
    {"Waveforms", "waves", 0}, {"Rub test", "rub", 0}, {"Film test", "film", 0}};
enum { SCENE = 380, TOP = 170, HEAD = 150, LOW = 98, DOWN = HOUSE_BAR, TALL = H - DOWN }; /* the 40 rows of the bar stay free at the top, as today; all below counts from there */

void more_find(more *m, const char *list) {
    char line[300], word[32], how[8], program[200];
    int there[MORE_ROWS] = {0};
    FILE *f = fopen(list, "re");
    while (f && fgets(line, sizeof line, f))
        for (int i = 0; sscanf(line, "%31s %7s %199s", word, how, program) == 3 && i < MORE_ROWS; i++) if (!strcmp(word, more_rows[i].app) && !access(program, X_OK)) there[i] = 1;
    if (f) fclose(f);
    m->n = m->drawn = 0;
    for (int i = 0; i < MORE_ROWS; i++) if (there[i]) m->row[m->n++] = i, m->drawn += more_rows[i].scene != 0;
}
static int scene_h(const more *m) { return m->drawn > 3 ? (TALL - TOP - LOW) / m->drawn : SCENE; }
static box row_box(const more *m, int k) {
    int y = TOP + m->drawn * scene_h(m), h = scene_h(m);
    if (k < m->drawn) return (box){0, DOWN + TOP + k * h, W, h};
    int w = W / (m->n - m->drawn);
    return (box){(k - m->drawn) * w, DOWN + y, w, TALL - y < LOW ? TALL - y : LOW};
}
int more_hit(const more *m, int x, int y) {
    if (box_has(more_box(m, MORE_BACK), x, y)) return MORE_BACK;
    for (int k = 0; k < m->n; k++) if (box_has(row_box(m, k), x, y)) return m->row[k];
    return -1;
}
box more_box(const more *m, int hit) {
    for (int k = 0; k < m->n; k++) if (m->row[k] == hit) return row_box(m, k);
    return hit == MORE_BACK ? (box){16, DOWN + 28, 150, 110} : (box){0, 0, 0, 0};
}

static void squares(uint8_t *page) { /* lines every 48 dots, a dot every 4 */
    for (int y = 0; y < TALL; y += 4) {
        uint8_t *row = page + y * W;
        if (y && y % 48 == 0) for (int x = 0; x < W; x += 4) row[x] = 0;
        for (int x = 36; x < W; x += 48) row[x] = 0;
    }
}
static void name(const char *t, float x, float y, float k) { pen_seed((unsigned)((int)x * 11 + (int)y * 13) % 5000 + 1), pen_write(t, x, y, k, 0, 0, 1); }
static void picture(uint8_t *page, const hand_pic *p, int x, int y) {
    const unsigned char *ink = p->bits, *mask = ink + p->w * p->h;
    for (int j = 0; j < p->h; j++) for (int i = 0; i < p->w * 8; i++) {
        int X = x + p->x + i, Y = y + p->y + j, at = j * p->w + (i >> 3), b = 128 >> (i & 7);
        if (X >= 0 && X < W && Y >= 0 && Y < TALL && mask[at] & b) page[Y * W + X] = ink[at] & b ? 0 : 255;
    }
}
static void scene(uint8_t *page, const more_row *r, int f) { /* f: the row its ground lies on */
    static const unsigned seed[] = {0, 122, 162, 142, 152};
    float x = 300, y = f - 142;
    pen_seed(seed[r->scene]);
    pen_lines(PEN_P({90, (float)f}, {365, f + 2.f}, {640, f - 1.f}), 5, 1.3f, 1);
    if (r->scene == 1) { /* an easel */
        pen_lines(PEN_P({x - 60, f - 176.f}, {x - 96, (float)f}), 5.5f, 1.3f, 1), pen_lines(PEN_P({x + 56, f - 178.f}, {x + 94, (float)f}), 5.5f, 1.3f, 1);
        pen_shape(PEN_P({x - 92, f - 214.f}, {x + 88, f - 218.f}, {x + 92, f - 84.f}, {x - 90, f - 80.f}), 5.5f, 0);
        pen_line(PEN_P({x - 60, f - 112.f}, {x - 24, f - 176.f}, {x + 10, f - 120.f}, {x + 34, f - 152.f}, {x + 62, f - 112.f}), 5, 1.3f, 1);
    } else if (r->scene == 2) picture(page, &who_WiFi, (int)x, f - 5);
    else if (r->scene == 3) { /* a screen with a film */
        pen_shape(PEN_P({x - 110, f - 214.f}, {x + 106, f - 218.f}, {x + 110, f - 70.f}, {x - 108, f - 66.f}), 5.5f, 0);
        pen_lines(PEN_P({x - 70, f - 66.f}, {x - 82, (float)f}), 5.5f, 1.3f, 1), pen_lines(PEN_P({x + 72, f - 68.f}, {x + 84, (float)f}), 5.5f, 1.3f, 1);
        picture(page, &thing_film, (int)x, f - 142);
    } else { /* a wheel that seems to turn: seven bent blades, on a stand */
        pen_lines(PEN_P({x - 8, y}, {x - 62, (float)f}), 5.5f, 1.3f, 1), pen_lines(PEN_P({x + 8, y}, {x + 62, (float)f}), 5.5f, 1.3f, 1), pen_oval(x, y, 86, 86, 5.5f, 0);
        for (int k = 0; k < 7; k++) {
            pen_pt b[12];
            float a = k * 6.2832f / 7, half = 6.2832f / 14;
            for (int i = 0; i < 6; i++) { /* out along one bent edge, back along the other */
                float q = 24 + i * 12.4f, t = a + i * .13f;
                b[i] = (pen_pt){x + q * cosf(t), y + q * sinf(t)}, b[11 - i] = (pen_pt){x + q * cosf(t + half), y + q * sinf(t + half)};
            }
            pen_shape(b, 12, 1.5f, 1);
        }
        pen_oval(x, y, 13, 13, 5, 0);
    }
    name(r->says, 720, f - 40.f, 4);
}
void more_draw(uint8_t *page, const more *m, int squared) {
    memset(page, 255, (size_t)W * H), page += DOWN * W;
    if (squared) squares(page);
    pen_on(page, W, W, TALL), pen_seed(90);
    pen_line(PEN_P({88, 51}, {50, 84}, {50, 84}, {90, 116}), 7, 1.3f, 1), pen_line(PEN_P({52, 84}, {124, 81}), 7, 1.3f, 1); /* back */
    name("More", 152, 110, 3.7f);
    pen_seed(95), pen_lines(PEN_P({0, HEAD - 1.f}, {400, HEAD - 3.f}, {(float)W, HEAD - 1.f}), 5.5f, 1.3f, 1);
    for (int k = 0; k < m->n; k++) {
        box b = row_box(m, k);
        b.y -= DOWN;
        const more_row *r = &more_rows[m->row[k]];
        if (k < m->drawn) scene(page, r, b.y + (b.h >= SCENE ? 284 : b.h - 25));
        else name(r->says, b.x + 60.f, b.y + 56.f, 1.5f);
    }
}
