/* words.c: see words.h. The bar is that of desk/shell.h, line by line with the same shaking of the hand. */
#define HOME_DRAWS
#include "pen.h"
#include "words.h"

static void battery(float x, const bar_facts *b) {
    pen_box(x, 11, 32, 16, 3, 0), pen_lines(PEN_P({x + 36, 16}, {x + 36, 22}), 4, 1.3f, 1);
    if (b->charging) { for (int ink = 0; ink < 2; ink++) pen_lines(PEN_P({x + 20, 6}, {x + 12, 20}, {x + 21, 18}, {x + 13, 33}), ink ? 3.6f : 9, .4f, ink); return; } /* a bolt with a white edge */
    for (int i = 0, n = (24 * b->battery + 50) / 100; i < n; i++) pen_dot(x + 4.5f + i, 19, .6f, 1), pen_dot(x + 4.5f + i, 16, 1.6f, 1), pen_dot(x + 4.5f + i, 22, 1.6f, 1), pen_dot(x + 4.5f + i, 19, 2, 1);
}
static void wifi(uint8_t *page, int w, float u, int strength) { /* the arcs that are missing are grey (his, 25 Dec 2026): every other dot of them */
    for (float r = 16; strength && r > (strength == 1 ? 0 : strength == 2 ? 9 : 16); r -= 7) pen_line(PEN_P({u - r * .75f, 26 - r * .62f}, {u, 26 - r}, {u + r * .75f, 26 - r * .62f}), 3, 1.3f, 1);
    for (int y = 4; y < 34; y++) for (int x = (int)u - 20; x < (int)u + 20; x++) if ((x + y) & 1) page[y * w + x] = 255;
    pen_seed(60), pen_disc(u, 26, 3, 1);
    for (float r = 9; r <= (strength == 1 ? 0 : strength == 2 ? 9 : 16); r += 7) pen_line(PEN_P({u - r * .75f, 26 - r * .62f}, {u, 26 - r}, {u + r * .75f, 26 - r * .62f}), 3, 1.3f, 1);
    if (!strength) for (int ink = 0; ink < 2; ink++) pen_lines(PEN_P({u - 13, 8}, {u + 13, 30}), ink ? 3.4f : 9, .4f, ink); /* no network: struck out */
}
void words_bar(uint8_t *page, int w, const bar_facts *b) {
    char part[8];
    memset(page, 255, (size_t)(HOUSE_BAR * w));
    pen_on(page, w, w, HOUSE_BAR), pen_seed(5), pen_lines(PEN_P({-6, 37}, {380, 36}, {w + 6.f, 37}), 3, .9f, 1);
    float right = w - 62.f;
    pen_seed(8), pen_write("InkOS", 24, 28, 1.3f, 0, 2.8f, 1);
    pen_seed(50), battery(right, b);
    snprintf(part, sizeof part, "%d%%", b->battery);
    pen_seed(55), pen_write(part, right - 10, 28, 1.3f, 2, 2.6f, 1), right -= pen_width(part, 1.3f) + 14;
    pen_seed(60), wifi(page, w, right - 26, b->wifi);
    if (b->computer) pen_seed(70), pen_box(right - 85, 10, 22, 14, 3, 0), pen_lines(PEN_P({right - 91, 28}, {right - 57, 28}), 3.4f, .6f, 1);
}
void words_date(const house *h, uint8_t *page, const char *date, int night) {
    int middle, foot;
    house_date(h, &middle, &foot);
    pen_on(page, h->w, h->w, h->h), pen_seed(41), pen_write(date, (float)middle, (float)foot, 1.85f, 1, 0, !night);
}
box words_seconds(house *h, int second) {
    char two[8];
    int x, foot;
    if (!house_seconds(h, &x, &foot)) return (box){0, 0, 0, 0};
    box b = {(x - 1) & ~7, foot - 56, 64, 64}; /* the pen shakes: a little more room than the digits need, but none of the clock's */
    if (b.x + b.w > h->w) b.x = h->w - b.w;
    house_ground(h, b), pen_on(h->page, h->w, h->w, h->h), snprintf(two, sizeof two, "%02d", second), pen_seed(900), pen_write(two, (float)x, (float)foot, 2.1f, 0, 0, 1);
    return b;
}
box words_hands(house *h, int hour, int minute) {
    int x, y, size;
    box b = house_hands(h, &x, &y, &size);
    if (box_empty(b)) return b;
    const float k = size / 1000.f, turn = 6.2831853f, m = turn * minute / 60, o = turn * (hour % 12 * 60 + minute) / 720;
    pen_on(h->page, h->w, h->w, h->h), pen_seed(800);
    pen_lines(PEN_P({x, y}, {x + 50 * k * sinf(o), y - 50 * k * cosf(o)}), 8 * k, .3f, 1), pen_lines(PEN_P({x, y}, {x + 66 * k * sinf(m), y - 66 * k * cosf(m)}), 6 * k, .3f, 1), pen_disc(x, y, 8 * k, 1);
    return b;
}
void words_rooms(const house *h, uint8_t *page) {
    static const char *const name[ROOMS] = {"Web", "Claude", "Books", "Notes", "Terminal", "Files", "Settings", "Sketch", "Clock", "Video", "Illusions", "Games"};
    pen_on(page, h->w, h->w, h->h), pen_seed(700);
    for (int i = 0; i < ROOMS; i++) {
        box b = house_room(h, i);
        if (!box_empty(b)) pen_box(b.x + 6.f, b.y + 6.f, b.w - 12.f, b.h - 12.f, 5, 0), pen_write(name[i], b.x + b.w / 2.f, b.y + b.h / 2.f + 14, 3, 1, 0, 1);
    }
}
