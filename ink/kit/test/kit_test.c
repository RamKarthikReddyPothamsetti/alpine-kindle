/* kit_test.c: the rules of the kit, not its pictures (those: test.sh). Last line: "kit: N checks, M failed". */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "scene.h"
static int checks, failed;
static void check_(int ok, const char *what, int line) { checks++; if (!ok) failed++, printf("FAILED line %d: %s\n", line, what); }
#define CHECK(ok) check_(!!(ok), #ok, __LINE__)
static unsigned dice = 1;
static int roll(int n) { dice = dice * 1103515245u + 12345u; return (int)(dice >> 8) % n; }
static paper sheet(int w, int h) { paper p = {malloc((size_t)(w * h)), w, h, w, {0, 0, w, h}}; return p; } /* exactly as large as it says: the address checker sees every dot beyond */
static void noise(paper *p) { for (int i = 0; i < p->w * p->h; i++) p->px[i] = (uint8_t)((unsigned)i * 7919u % 1021 % 4 * 85); }
static long differ(const paper *a, const paper *b, box in, box not_in) {
    long n = 0;
    for (int y = in.y; y < in.y + in.h; y++) for (int x = in.x; x < in.x + in.w; x++) n += !box_has(not_in, x, y) && a->px[y * a->w + x] != b->px[y * b->w + x];
    return n;
}
static const box nowhere = {0, 0, 0, 0};
static box all(const paper *p) { return (box){0, 0, p->w, p->h}; }

/* Whatever the clip is: inside it the same dots as without, outside it nothing. So the grain lies still, and a thing may be drawn in pieces. */
static void clips(void) {
    paper whole = sheet(SCENE_W, SCENE_H), part = sheet(SCENE_W, SCENE_H), before = sheet(SCENE_W, SCENE_H);
    noise(&before);
    for (int look = 0; look < KIT_LOOKS; look++) {
        kit_use(look), noise(&whole), scene(&whole);
        int other = 0;
        for (int i = 0; i < SCENE_W * SCENE_H; i++) other += whole.px[i] % 85 != 0;
        CHECK(other == 0); /* only the four greys */
        long in = 0, out = 0;
        for (int i = 0; i < 24; i++) {
            box c = {roll(SCENE_W + 200) - 100, roll(SCENE_H + 200) - 100, 1 + roll(i % 3 ? 90 : 900), 1 + roll(i % 3 ? 90 : 900)};
            noise(&part), part.clip = c, scene(&part);
            c = box_cut(c, all(&part)), in += differ(&part, &whole, c, nowhere), out += differ(&part, &before, all(&part), c);
        }
        CHECK(in == 0), CHECK(out == 0);
    }
    free(whole.px), free(part.px), free(before.px);
}
/* On papers that are too small everything runs into every edge. The address checker looks. */
static void edges(void) {
    static const int size[][2] = {{1, 1}, {7, 300}, {300, 7}, {333, 250}, {1072, 90}, {1071, 1447}};
    for (int i = 0; i < 6; i++) for (int look = 0; look < KIT_LOOKS; look++) {
        paper p = sheet(size[i][0], size[i][1]);
        kit_use(look), noise(&p), scene(&p), kit_soften(&p);
        kit_text(&p, KIT_BOLD, 60, -30, -20, "Edge", 0), kit_text(&p, KIT_BOLD, 60, p.w - 20, p.h - 30, "Edge", 0), kit_hand(&p, "Edge", -20, 10, 60, KIT_LEFT), kit_hand(&p, "Edge", (float)p.w + 20, (float)p.h, 60, KIT_RIGHT);
        kit_button(&p, (box){-30, -30, 60, 60}, "A long label", KIT_ON), kit_button(&p, (box){p.w - 20, p.h - 20, 60, 60}, "", KIT_NOT), kit_words(&p, "Copied", p.w, 0);
        kit_put(&p, &man, -10, -10), kit_put(&p, &man, p.w, p.h), kit_row_draw(&p, -60, 5000, &scene_rows[2]);
        free(p.px);
    }
    CHECK(1);
}
static box touched(const paper *a, const paper *b) {
    int x0 = a->w, y0 = a->h, x1 = 0, y1 = 0;
    for (int y = 0; y < a->h; y++) for (int x = 0; x < a->w; x++) if (a->px[y * a->w + x] != b->px[y * a->w + x]) { if (x < x0) x0 = x; if (x >= x1) x1 = x + 1; if (y < y0) y0 = y; if (y >= y1) y1 = y + 1; }
    return (box){x0, y0, x1 > x0 ? x1 - x0 : 0, y1 > y0 ? y1 - y0 : 0};
}
static int within(box a, box b) { return !box_empty(a) && a.x >= b.x && a.y >= b.y && a.x + a.w <= b.x + b.w && a.y + a.h <= b.y + b.h; }
/* Each part stays in the box it says it changes: Ink refreshes only that. */
static void boxes(void) {
    paper p = sheet(1072, 1448), was = sheet(1072, 1448);
    noise(&was);
    for (int look = 0; look < 2; look++) {
        kit_use(look);
#define STAYS(draw, b) (memcpy(p.px, was.px, 1072 * 1448), (draw), CHECK(within(touched(&p, &was), b)))
        STAYS(kit_header(&p, &scene_head), ((box){0, 0, 1072, KIT.header}));
        for (int i = 0; i < 6; i++) STAYS(kit_row_draw(&p, 300, 0, &scene_rows[i]), ((box){0, 300, 1072, kit_row_height(&scene_rows[i])}));
        for (int s = 0; s < 3; s++) {
            box b = {400, 500, 200 + 60 * s, 60 + 20 * s};
            STAYS(kit_button(&p, b, "Label", s), b), STAYS(kit_symbol(&p, (box){500, 500, 100, 100}, SIGN_ROTATE, s), ((box){496, 496, 108, 108}));
            STAYS(kit_switch(&p, 500, 500, "Wi-Fi", s), kit_switch_box(500, 500, "Wi-Fi"));
        }
        for (int y = 0; y < 1400; y += 280) {
            kit_menu m = {{34, y, 1004, 120}, scene_tools, 3, 0, 40 + y / 2};
            kit_ask a = {.thing = {200 + y / 3, y, 300, 90}};
            STAYS(kit_menu_draw(&p, &m), kit_menu_changed(&p, &m)), STAYS(kit_ask_draw(&p, &a), kit_ask_changed(&p, &a));
            box b = kit_menu_box(&p, &m), over = box_cut(b, m.thing);
            CHECK(box_empty(over)), CHECK(within(b, all(&p)));
        }
        box w = nowhere;
        for (int i = 0; i < 4; i++) STAYS(w = kit_words(&p, "Copied", i & 1 ? 1072 : 0, i & 2 ? 1448 : 0), w);
        for (int i = 0; i < 3; i++) { kit_field f = scene_fields[i]; f.at.y -= 900, f.cursor = 3; STAYS(kit_field_draw(&p, &f), f.at); }
        for (int l = 0; l < 11; l += 5) { kit_slide s = {{60, 132, 952, 88}, l, 10, 1}; STAYS(kit_slider(&p, &s), s.at); s.suns = 0; STAYS(kit_slider(&p, &s), s.at); }
        STAYS(kit_panel_draw(&p, &scene_panel), kit_panel_box());
    }
    free(p.px), free(was.px);
}
/* Chalk lies only where the table of measures says so; the ground and all type are clean, the filled button has no holes. */
static void where_chalk(void) {
    paper a = sheet(1072, 1448), b = sheet(1072, 1448);
#define SAME(draw) (kit_use(KIT_DAY), noise(&a), p = &a, (draw), kit_use(KIT_PEN), noise(&b), p = &b, (draw), differ(&a, &b, all(&a), nowhere) == 0)
    paper *p;
    kit_ask q = {.thing = {200, 300, 300, 90}};
    CHECK(SAME(kit_row_draw(p, 300, 0, &scene_rows[4]))), CHECK(SAME(kit_button(p, (box){300, 300, 300, 90}, "Label", KIT_ON))), CHECK(SAME(kit_menu_draw(p, &(kit_menu){{34, 500, 900, 90}, scene_tools, 3, 0, 0})));
    CHECK(SAME(kit_ask_draw(p, &q))), CHECK(SAME(kit_field_draw(p, &(kit_field){{100, 100, 600, 100}, "text", 0, 2, 0, 0}))), CHECK(SAME(kit_slider(p, &(kit_slide){{60, 132, 952, 88}, 6, 10, 1}))), CHECK(SAME(kit_words(p, "Copied", 500, 500)));
    CHECK(SAME(kit_ground(p, all(p), 0))), CHECK(SAME(kit_text(p, KIT_PLAIN, 40, 50, 50, "What he reads", 0)));
    CHECK(!SAME(kit_header(p, &scene_head))), CHECK(!SAME(kit_sheet(p, (box){100, 100, 600, 300})));
    kit_use(KIT_DAY); /* the panel: only its frame */
    noise(&a), kit_panel_draw(&a, &scene_panel), kit_use(KIT_PEN), noise(&b), kit_panel_draw(&b, &scene_panel);
    box o = kit_panel_box();
    CHECK(differ(&a, &b, (box){o.x + 14, o.y + 14, o.w - 28, o.h - 28}, nowhere) == 0), CHECK(differ(&a, &b, o, nowhere) > 500);
    /* a chalk line: grain at the edge, nearly full inside, never more than 3 dots wider than the pen */
    kit_use(KIT_DAY), kit_fill(&a, all(&a), 255);
    kit_pen k = kit_take(&a, 1);
    k.chalk = 1, kit_line(&k, KIT_P({100, 700}, {900, 700}), 20, 0, 1);
    int inside = 0, far = 0;
    for (int y = 690; y <= 710; y++) for (int x = 200; x < 800; x++) inside += !a.px[y * 1072 + x] && abs(y - 700) < 5;
    for (int y = 600; y < 800; y++) for (int x = 0; x < 1072; x++) far += !a.px[y * 1072 + x] && abs(y - 700) > 15;
    CHECK(inside > 9 * 600 * .85 && inside < 9 * 600), CHECK(far == 0);
    /* not available: every second dot shows the inside of the thing, never the page behind it */
    for (int look = 0; look < 2; look++) {
        kit_use(look), kit_fill(&a, all(&a), 85), kit_symbol(&a, (box){500, 500, 100, 100}, SIGN_ROTATE, KIT_NOT);
        int behind = 0, ink = 0;
        for (int y = 503; y < 597; y++) for (int x = 504; x < 596; x++) behind += a.px[y * 1072 + x] == 85, ink += a.px[y * 1072 + x] == kit_now()->line;
        for (int y = 494; y < 606; y++) for (int x = 494; x < 606; x++) { const uint8_t *q = a.px + y * 1072 + x; behind += *q == 85 && q[-1] == kit_now()->line && q[1] == kit_now()->line; } /* in the line itself too, half of it lies outside */
        CHECK(behind < 20), CHECK(ink > 200); /* a few lie where the uneven edge has a notch of one dot */
    }
    free(a.px), free(b.px);
}
/* A strip of a long page is the same picture wherever it begins: squares, holes and grain move with the page. */
static void strips(void) {
    paper a = sheet(1072, 600), b = sheet(1072, 600);
    long bad = 0, square = 0;
    for (int i = 0; i < 12; i++) {
        int from = roll(100000), up = 1 + roll(300);
        const kit_row *r = &scene_rows[i % 6];
        kit_use(i % 2), kit_ground(&a, all(&a), from), kit_ground(&b, all(&b), from + up);
        for (int y = 0; y < 600 - up; y++) square += memcmp(a.px + (y + up) * 1072, b.px + y * 1072, 1072) != 0;
        kit_row_draw(&a, 350, from, r), kit_row_draw(&b, 350 - up, from + up, r);
        for (int y = 0; y < 600 - up; y++) for (int x = 0; x < 1072; x++) bad += a.px[(y + up) * 1072 + x] != b.px[y * 1072 + x];
    }
    CHECK(square == 0), CHECK(bad < 60); /* a rounding at the edge of a line may move a dot */
    if (bad >= 60) printf("%ld dots\n", bad);
    kit_use(KIT_DAY), kit_ground(&a, all(&a), 0); /* as in v1.0 */
    CHECK(a.px[48 * 1072] == 0 && a.px[48 * 1072 + 4] == 0 && a.px[48 * 1072 + 2] == 255 && a.px[4 * 1072 + 36] == 0 && a.px[4 * 1072 + 84] == 0 && a.px[5 * 1072 + 36] == 255 && a.px[0] == 255);
    free(a.px), free(b.px);
}

static void type(void) {
    paper p = sheet(1072, 500), q = sheet(1072, 500);
    static const char *const says[] = {"", "AVAVA To We 12:45", "caf\xC3\xA9 \xE2\x82\xAC 5", "broken \xFF\xC3( \xE2\x82", "\xF0\x9F\x98\x80!", "WAVE Yo, Te. fi ffl", "a very long line of text that he wrote on some evening and that will not fit anywhere"};
    char out[200];
    for (int font = 0; font < KIT_FONTS; font++) for (int i = 0; i < 7; i++) {
        int w = kit_width(font, 40, says[i]);
        CHECK(kit_text(&p, font, 40, 10, 20, says[i], 0) == 10 + w), CHECK(kit_count(font, 40, says[i], w) == (int)strlen(says[i]));
        for (int room = -5; room < w + 10; room += 1 + w / 17) {
            kit_fit(font, 40, says[i], room, out, sizeof out), CHECK(kit_width(font, 40, out) <= (room < 0 ? 0 : room));
            CHECK((room >= w) == !strcmp(out, says[i]) || !*says[i]);
        }
        for (size_t cap = 0; cap < 12; cap++) memset(out, 1, sizeof out), kit_fit(font, 40, says[i], 300, out, cap), CHECK(!cap || strlen(out) < cap), CHECK(out[cap] == 1);
    }
    CHECK(kit_width(KIT_PLAIN, 100, "AV") < kit_width(KIT_PLAIN, 100, "A") + kit_width(KIT_PLAIN, 100, "V")); /* letters move together */
    CHECK(kit_width(KIT_MONO, 40, "iiii") == kit_width(KIT_MONO, 40, "WWWW")), CHECK(kit_width(KIT_PLAIN, 40, "\xF0\x9F\x98\x80") == 0), CHECK(kit_width(99, 40, "a") == kit_width(KIT_PLAIN, 40, "a")), CHECK(kit_width(0, 0, "a") == 0 && kit_width(0, -3, "a") == 0);
    /* on every ground the edge of a letter lies between the ground and the ink */
    for (int g = 0; g < 4; g++) for (int ink = 0; ink < 256; ink += 85) {
        int bad = 0, lo = g * 85 < ink ? g * 85 : ink, hi = g * 85 > ink ? g * 85 : ink, full = 0;
        kit_fill(&p, all(&p), (uint8_t)(g * 85)), kit_text(&p, KIT_BOLD, 80, 10, 10, "Rag", (uint8_t)ink);
        for (int i = 0; i < 1072 * 500; i++) bad += p.px[i] < lo || p.px[i] > hi || p.px[i] % 85, full += p.px[i] == ink;
        CHECK(!bad), CHECK(full > 500);
    }
    /* the store: never over its limit, old letters go, and what comes again is the same */
    kit_fill(&p, all(&p), 255), kit_text(&p, KIT_PLAIN, 37, 10, 10, "The same again, quickly", 0);
    int most = 0, n;
    for (int px = 8; px < 420; px += 3) for (int c = 33; c < 127; c++) {
        char one[2] = {(char)c, 0};
        kit_text(&q, px % 4, px, roll(1072), roll(500), one, 0);
        if ((int)kit_kept(&n) > most) most = (int)kit_kept(&n);
    }
    CHECK(most <= KIT_STORE && most > KIT_STORE / 2), CHECK(n > 0 && n <= 2048);
    for (int px = 9; px < 40; px++) for (int c = 33; c < 127; c++) { char one[2] = {(char)c, 0}; kit_width(px % 4, px, one); }
    kit_kept(&n), CHECK(n == 2048); /* many small ones: the count is the limit */
    kit_fill(&q, all(&q), 255), kit_text(&q, KIT_PLAIN, 37, 10, 10, "The same again, quickly", 0), CHECK(differ(&p, &q, all(&p), nowhere) == 0);
    /* by hand */
    CHECK(kit_can("Wi-Fi 9:41") && !kit_can("\xD0\x96")), CHECK(kit_hand_width("", 40) == 0), CHECK(fabsf(kit_hand_width("Notes", 40) - 2 * kit_hand_width("Notes", 20)) < .1f);
    for (int room = 0; room < 500; room += 37) kit_hand_fit("caf\xC3\xA9 in the morning", 40, room, out, sizeof out), CHECK(kit_hand_width(out, 40) <= room), CHECK(strstr(out, "\xC3.") == 0);
    kit_fill(&p, all(&p), 255), kit_fill(&q, all(&q), 255), kit_hand(&p, "Notes", 100, 200, 60, KIT_LEFT), kit_hand(&q, "Notes", 100 + kit_hand_width("Notes", 60), 200, 60, KIT_RIGHT);
    CHECK(differ(&p, &q, all(&p), nowhere) < 40); /* the same words look the same wherever they are */
    free(p.px), free(q.px);
}

static void hits(void) {
    box d, none = {1, 2, 3, 4};
    paper p = {0, 1072, 1448, 1072, {0, 0, 1072, 1448}};
    kit_head h = {.title = "T", .tool = {"One", "Two"}};
    for (int i = 0; i < 3; i++) { box b = kit_header_box(&h, i); d = none; CHECK(kit_header_hit(&h, b.x + b.w / 2, b.y + b.h / 2, &d) == i), CHECK(!memcmp(&d, &b, sizeof d)), CHECK(kit_header_hit(&h, b.x + 5, b.y - 11, 0) == i), CHECK(kit_header_hit(&h, b.x + 5, b.y - 14, 0) == -1); }
    box one = kit_header_box(&h, 1), two = kit_header_box(&h, 2);
    CHECK(two.x + two.w == 1016 && two.x - one.x - one.w == KIT.gap), CHECK(kit_header_hit(&h, one.x + one.w + 11, one.y, 0) == 1 && kit_header_hit(&h, two.x - 11, one.y, 0) == 2);
    h.state[1] = KIT_NOT, d = none, CHECK(kit_header_hit(&h, two.x + 9, two.y + 9, &d) == -1 && d.x == 1), CHECK(kit_header_hit(&h, 500, 130, &d) == -1 && d.x == 1);
    const kit_row *r = &scene_rows[1];
    CHECK(kit_row_hit(&p, 300, r, 100, 350, &d) == 1 && d.y == 300 && d.h == 184 && d.w == 1072), CHECK(kit_row_hit(&p, 300, r, 500, 483, 0) == 0), CHECK(kit_row_hit(&p, 300, r, 990, 350, 0) == 2), CHECK(kit_row_hit(&p, 300, r, 500, 484, 0) == -1 && kit_row_hit(&p, 300, r, 500, 299, 0) == -1), CHECK(kit_row_hit(&p, 300, &scene_rows[3], 500, 350, 0) == -1);
    for (int suns = 0; suns < 2; suns++) {
        kit_slide s = {{60, 132, 952, 88}, 0, 10, suns};
        int last = 0, seen = 0, back = 0;
        for (int x = 0; x < 1072; x++) { int l = kit_slider_level(&s, x); back += l < last || l > 10, seen |= 1 << l, last = l; }
        CHECK(!back), CHECK(seen == 2047), CHECK(kit_slider_hit(&s, 500, 300) == -1 && kit_slider_hit(&s, 500, 176) >= 0);
    }
    kit_menu m = scene_menu;
    m.thing.y = 300;
    box b = kit_menu_box(&p, &m);
    for (int i = 0; i < 3; i++) CHECK(kit_menu_hit(&p, &m, b.x + 100, b.y + KIT.menu_pad + i * KIT.menu_row + 40, &d) == i && within(d, b) && box_has(d, b.x + 100, b.y + KIT.menu_pad + i * KIT.menu_row + 40));
    CHECK(kit_menu_hit(&p, &m, b.x - 3, b.y + 40, 0) == -1);
    int yes = 0, no = 0;
    for (int x = 0; x < 1072; x += 4) for (int y = 0; y < 1448; y += 4) { int n = kit_ask_hit(&p, &(kit_ask){.thing = {56, 500, 460, 96}}, x, y, &d); yes += n == 1, no += n == 0; }
    CHECK(yes > 800 && abs(yes - no) < 200);
    for (int i = 0; i < 8; i++) CHECK(kit_panel_hit(&scene_panel, 110 + 122 * i, 290, &d) == (i == 2 ? PANEL_SHEET : i) && (i == 2 || (d.w == 100 && box_has(d, 110 + 122 * i, 290))));
    CHECK(kit_panel_hit(&scene_panel, 500, 176, 0) == PANEL_LIGHT), CHECK(kit_panel_hit(&scene_panel, 500, 900, 0) == -1), CHECK(kit_panel_hit(&scene_panel, 500, 100, 0) == PANEL_SHEET);
    /* a finger on the cursor's place means the cursor's byte, in every field and at every place that shows */
    static const char *const t[] = {"caf\xC3\xA9 on the hill, and a long way down to the river again", "short", ""};
    paper q = sheet(1072, 200);
    for (int s = 0; s < 2; s++) for (int i = 0; i < 3; i++) for (int c = 0; c <= (int)strlen(t[i]); c++) {
        if ((t[i][c] & 0xC0) == 0x80) continue;
        kit_field f = {{100, 40, 400, 100}, t[i], 0, c, s, 0};
        kit_use(KIT_DAY), kit_fill(&q, all(&q), 255), kit_field_draw(&q, &f);
        int at = -1; /* the cursor: 58 black rows on top of each other, higher than any letter */
        for (int x = 120; x < 495 && at < 0; x++) { int n = 0; for (int y = 62; y < 118; y++) n += !q.px[y * 1072 + x]; if (n >= 55) at = x; }
        CHECK(at > 0), CHECK(kit_field_hit(&f, at, 90) == c);
    }
    free(q.px);
}
/* The blur: flat stays flat, a line spreads by 4 dots and keeps its weight, and below the clip nothing changes. */
static void blur(void) {
    paper p = sheet(1072, 300), was = sheet(1072, 300);
    for (int g = 0; g < 4; g++) { kit_fill(&p, all(&p), (uint8_t)(g * 85)), kit_soften(&p); int bad = 0; for (int i = 0; i < 1072 * 300; i++) bad += p.px[i] != g * 85; CHECK(!bad); }
    noise(&p), kit_fill(&p, (box){0, 0, 1072, 200}, 255), kit_fill(&p, (box){0, 100, 1072, 3}, 0), memcpy(was.px, p.px, 1072 * 300);
    p.clip.h = 200, kit_soften(&p);
    CHECK(differ(&p, &was, (box){0, 200, 1072, 100}, nowhere) == 0), CHECK(differ(&p, &was, (box){0, 0, 1072, 96}, nowhere) == 0 && differ(&p, &was, (box){0, 107, 1072, 80}, nowhere) == 0);
    double sum = 0, wide = 0;
    for (int y = 95; y < 108; y++) for (int x = 0; x < 1072; x++) { double d = 255 - p.px[y * 1072 + x]; sum += d, wide += d * (y - 101) * (y - 101); }
    CHECK(fabs(sum / 1072 / 255 - 3) < .25), CHECK(fabs(sqrt(wide / sum - 2 / 3.) - 2) < .2); /* 2 dots of blur, his pick; the line itself has 2/3 */
    kit_fill(&p, all(&p), 0), kit_fill(&p, (box){500, 100, 60, 60}, 255), p.clip.h = 300, kit_soften(&p), CHECK(p.px[130 * 1072 + 530] == 255 && p.px[130 * 1072 + 490] == 0);
    for (int look = 0; look < 2; look++) { /* the squares go, wherever the page stands; a letter and what is not available stay */
        kit_use(look), kit_ground(&p, all(&p), 17), kit_soften(&p);
        int left = 0;
        for (int i = 0; i < 1072 * 300; i++) left += p.px[i] != kit_now()->board;
        CHECK(left == 0), kit_ground(&p, all(&p), 0), kit_symbol(&p, (box){300, 100, 100, 100}, SIGN_ROTATE, KIT_NOT), kit_soften(&p);
        for (int i = 0; i < 1072 * 300; i++) left += p.px[i] != kit_now()->board;
        CHECK(left > 2000);
    }
    free(p.px), free(was.px);
}
int main(void) {
    CHECK(kit_open("/nowhere") == -1), CHECK(kit_width(0, 40, "a") == 0), CHECK(kit_open(FONTS) == 0), CHECK(kit_open(FONTS) == 0);
    CHECK(kit_now() == kit_use(KIT_DAY)), CHECK(kit_use(77) == kit_now());
    clips(), edges(), boxes(), where_chalk(), strips(), type(), hits(), blur();
    kit_close(), CHECK(kit_width(0, 40, "a") == 0);
    printf("kit: %d checks, %d failed\n", checks, failed);
    return failed > 0;
}
