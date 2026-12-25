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

/* Whatever the clip is: inside it the same dots as without, outside it nothing. So a thing may be drawn in pieces. */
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
        kit_use(look), noise(&p), scene(&p);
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
            STAYS(kit_switch(&p, 300, 500, s % 2 * 400, "Wi-Fi", s), kit_switch_box(300, 500, s % 2 * 400, "Wi-Fi"));
        }
        for (int y = 0; y < 1400; y += 280) {
            kit_menu m = {{34, y, 1004, 120}, scene_tools, 3, 0, 40 + y / 2, 0, 0};
            kit_ask a = {.thing = {200 + y / 3, y, 300, 90}};
            STAYS(kit_menu_draw(&p, &m), kit_menu_changed(&p, &m)), STAYS(kit_ask_draw(&p, &a), kit_ask_changed(&p, &a));
            box b = kit_menu_box(&p, &m), over = box_cut(b, m.thing);
            CHECK(box_empty(over)), CHECK(within(b, all(&p)));
        }
        for (int y = 40; y < 1400; y += 190) for (int n = 1; n < 6; n++) { /* the tools for marked words in one row: up to five, the longest ones, within the edges; and each part of the row is one of them */
            static const char *const five[5] = {"Copy", "Ask", "Share", "Dictionary", "Dehighlight"};
            kit_menu m = {.thing = {100 + y / 2, y, 90, 40}, .tool = five, .n = n, .line = 1};
            box b = kit_menu_box(&p, &m), dark, covers = kit_menu_changed(&p, &m);
            int was_i = 0, all_of = 1;
            STAYS(kit_menu_draw(&p, &m), covers), CHECK(b.x >= KIT.edge && b.x + b.w <= 1072 - KIT.edge && b.h == KIT.menu_row + 2 * KIT.menu_pad), CHECK(box_empty(box_cut(b, m.thing)));
            CHECK(kit_menu_hit(&p, &m, b.x - 1, b.y + 50, &dark) == -1 && kit_menu_hit(&p, &m, b.x + 1, b.y + 50, &dark) == 0 && kit_menu_hit(&p, &m, b.x + b.w - 1, b.y + 50, &dark) == n - 1);
            for (int x = b.x; x < b.x + b.w; x++) { int i = kit_menu_hit(&p, &m, x, b.y + 50, &dark); all_of &= (i == was_i || i == was_i + 1) && within(dark, b) && dark.w > 60; was_i = i; }
            CHECK(all_of && was_i == n - 1);
        }
        for (int l = 0; l < 13; l++) { /* the knob never stands out over the ends of its line, and where he puts his finger is where it goes */
            kit_slide s = {{30, 134, 1012, 88}, l, 12, 0};
            memcpy(p.px, was.px, 1072 * 1448), kit_slider(&p, &s);
            box t = touched(&p, &was);
            CHECK(t.x >= 56 - 8 && t.x + t.w <= 1016 + 8), /* the round ends of the line itself */
            CHECK(kit_slider_level(&s, 30) == 0 && kit_slider_level(&s, 1042) == 12);
        }
        for (int y = 1000; y < 1856; y += 60) { /* five tools on a turned page that has scrolled: always where he sees them, and with nothing drawn through them */
            static const char *const five[5] = {"Open", "Rename", "Move", "Share", "Delete"};
            paper turned = {0, 1448, 1856, 1448, {0, 0, 0, 0}};
            kit_menu m = {.thing = {34, y, 1380, 166}, .tool = five, .n = 5, .top = 1000};
            CHECK(within(kit_menu_box(&turned, &m), (box){0, 1000, 1448, 856}));
        }
        for (int i = 0; i < 4; i++) for (int wide = 340; wide < 480; wide += 64) { /* a sheet on the wall: nothing beside it, and its two buttons lie on it, not over each other */
            const box b = {100, 300, wide, 296}, one = kit_card_tool(b, 0), two = kit_card_tool(b, 1);
            STAYS(kit_card_draw(&p, b, 0, &scene_cards[i]), b), CHECK(within(one, b) && within(two, b) && one.x + one.w < two.x);
        }
        box w = nowhere;
        for (int i = 0; i < 4; i++) STAYS(w = kit_words(&p, "Copied", i & 1 ? 1072 : 0, i & 2 ? 1448 : 0), w);
        for (int i = 0; i < 3; i++) { kit_field f = scene_fields[i]; f.at.y -= 900, f.cursor = 3; STAYS(kit_field_draw(&p, &f), f.at); }
        for (int l = 0; l < 11; l += 5) { kit_slide s = {{60, 132, 952, 88}, l, 10, 1}; STAYS(kit_slider(&p, &s), s.at); s.suns = 0; STAYS(kit_slider(&p, &s), s.at); }
        STAYS(kit_panel_draw(&p, &scene_panel), kit_panel_box());
    }
    free(p.px), free(was.px);
}
/* What is not available is drawn in one even grey, in both looks; and nothing of the page behind the thing shows in it. */
static void not_available(void) {
    paper a = sheet(1072, 1448);
    for (int look = 0; look < 2; look++) {
        kit_use(look), kit_fill(&a, all(&a), 85), kit_symbol(&a, (box){500, 500, 100, 100}, SIGN_ROTATE, KIT_NOT);
        int behind = 0, pale = 0, other = 0;
        const int grey = look == KIT_DAY ? 170 : 85;
        for (int y = 506; y < 594; y++) for (int x = 507; x < 593; x++) if (abs(y - 550) < 32 || abs(x - 550) < 32) { int q = a.px[y * 1072 + x]; pale += q == grey, behind += q == 85 && grey != 85, other += q != grey && q != kit_now()->inside && q != 85; }
        CHECK(!behind), CHECK(!other), CHECK(pale > 400);
    }
    free(a.px);
}
/* A strip of a long page is the same picture wherever it begins: squares and holes move with the page. */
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
    box face = kit_row_face((box){0, 300, 1072, KIT.row_two}); CHECK(kit_row_hit(&p, 300, r, 100, 350, &d) == 1 && !memcmp(&d, &face, sizeof d)), CHECK(d.x >= KIT.edge && d.x + d.w <= 1072 - KIT.edge + 8 && d.y > 300 && d.y + d.h < 300 + KIT.row_two), CHECK(kit_row_hit(&p, 300, r, 500, 483, 0) == 0), CHECK(kit_row_hit(&p, 300, r, 990, 350, 0) == 2), CHECK(kit_row_hit(&p, 300, r, 500, 484, 0) == -1 && kit_row_hit(&p, 300, r, 500, 299, 0) == -1), CHECK(kit_row_hit(&p, 300, &scene_rows[3], 500, 350, 0) == -1);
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
    static const int sign_x[] = {290, 640, 880, 134, 282, 430, 786, 934};
    for (int i = 0; i < 8; i++) { int y = i < 3 ? 370 : 540; CHECK(kit_panel_hit(&scene_panel, sign_x[i], y, &d) == (i == 2 ? PANEL_SHEET : i) && (i == 2 || (d.w == (i ? i < 3 ? 220 : 124 : 436) && box_has(d, sign_x[i], y)))); }
    { /* a signal that trembles by 1 dB, anywhere, changes its sign at most once; a better one never shows less; a clear change always shows */
        for (int d = -110; d < -20; d++) {
            int now = kit_signal(0, d), changes = 0;
            for (int i = 0; i < 40; i++) { int was = now; now = kit_signal(was, d + i % 3 - 1), changes += now != was; }
            CHECK(changes <= 1), CHECK(kit_signal(0, d + 1) >= kit_signal(0, d));
            for (int was = 1; was < 4; was++) CHECK(kit_signal(was, d) >= 1 && kit_signal(was, d) <= 3 && (kit_signal(was, d) == kit_signal(0, d) || abs(kit_signal(was, d) - kit_signal(0, d)) == 1)), CHECK(kit_signal(was, d + 4) >= kit_signal(0, d) && kit_signal(was, d - 4) <= kit_signal(0, d));
        }
    }
    { /* the Wi-Fi shows its three steps, off looks different, and the computer's sign and the percent have a place of their own */
        paper w = sheet(1072, 1448);
        kit_panel s = scene_panel;
        int sum[5] = {0}, at = 0;
        for (int i = 0; i < 5; i++) {
            kit_fill(&w, (box){0, 0, 1072, 1448}, 255);
            s.state[0] = i == 4 ? KIT_FREE : KIT_ON, s.wifi = i == 3 ? 0 : 3 - i % 3, s.computer = 0, kit_panel_draw(&w, &s);
            for (int y = 300; y < 440; y++) for (int x = 80; x < 210; x++) sum[i] += 255 - w.px[y * w.stride + x];
        }
        CHECK(sum[0] != sum[1] && sum[1] != sum[2] && sum[0] != sum[2] && sum[3] == sum[0] && sum[4] != sum[0]); /* strong, middle, weak; unknown counts as strong */
        for (int i = 0; i < 2; i++) {
            kit_fill(&w, (box){0, 0, 1072, 1448}, 255), s.state[0] = KIT_ON, s.wifi = 3, s.computer = i, kit_panel_draw(&w, &s);
            for (int y = 90; y < 130; y++) for (int x = 780; x < 900; x++) at += (255 - w.px[y * w.stride + x]) * (i ? 1 : -1);
        }
        CHECK(at != 0);
    }
    CHECK(kit_panel_hit(&scene_panel, 500, 202, 0) == PANEL_LIGHT), CHECK(kit_panel_hit(&scene_panel, 500, 900, 0) == -1), CHECK(kit_panel_hit(&scene_panel, 500, 100, 0) == PANEL_SHEET);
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
/* The edge of a line has greys, but only one dot of them on each side; and it does not matter in how many strips it is drawn (strips()). A small drawing has no steps. */
static void words(paper *p, long from) {
    static const char *const say[4] = {"Line number 53", "Line number 54, quick brown fox", "jumps over the lazy dog 0123456789", "WAVES, kisses; (brackets) & more?"};
    kit_ground(p, p->clip, from);
    for (int i = 0; i < 4; i++) kit_type(p, i & 1, 28 + 3 * i, 56, 50 + 54 * i - (int)from, say[i], kit_now()->text);
    kit_pure(p, p->clip, from, (box){0, 0, 0, 0});
}
static void pure(void) { /* a page that scrolls is the same, wherever its strips begin */
    enum { WIDE = 1072, HIGH = 260 };
    static uint8_t a[WIDE * HIGH], b[WIDE * HIGH];
    for (int i = 0; i < 2; i++) {
        long off = 0;
        int most = 0, grey = 0;
        paper p = {a, WIDE, HIGH, WIDE, {0, 0, WIDE, HIGH}};
        kit_use(i), words(&p, 0);
        for (int c = 1; c < HIGH; c++) {
            paper up = {b, WIDE, c, WIDE, {0, 0, WIDE, c}}, down = {b + c * WIDE, WIDE, HIGH - c, WIDE, {0, 0, WIDE, HIGH - c}};
            int n = 0;
            words(&up, 0), words(&down, c);
            for (int k = 0; k < WIDE * HIGH; k++) n += a[k] != b[k], grey += b[k] && b[k] != 255;
            off += n, most = n > most ? n : most;
        }
        CHECK(!grey && most <= 2 && off <= 12);
    }
    kit_use(KIT_DAY);
}
static void smooth(void) {
    paper p = sheet(400, 300);
    for (int look = 0; look < 2; look++) {
        const kit_look *l = kit_use(look);
        int grey = 0, wide = 0, full = 0;
        kit_inside(&p, all(&p));
        kit_pen k = kit_take(&p, 5);
        kit_line(&k, KIT_P({20, 40}, {380, 60}), 8, 0, 1);
        for (int x = 40; x < 360; x++) for (int y = 1; y < 299; y++) {
            const uint8_t *q = p.px + y * 400 + x;
            int soft = *q == 85 || *q == 170;
            grey += soft, full += *q == l->line, wide += soft && q[-400] != l->inside && q[-400] != l->line && q[400] != l->inside && q[400] != l->line; /* three greys on top of each other */
        }
        CHECK(grey > 150), CHECK(grey < 2 * 320 * 2), CHECK(!wide), CHECK(full > 320 * 6);
    }
    kit_use(KIT_DAY);
    uint8_t row[3][16], to[16];
    memset(row, 255, sizeof row), memset(row[2], 0, 16), memset(row[1] + 8, 0, 8);
    kit_smooth(row[0], row[1], row[2], 0, 16, 16, to);
    CHECK(to[7] == 170 && to[8] == 85), CHECK(to[3] == 255 && to[12] == 0); /* one step: a grey on each side of it, the rest stays */
    memset(row, 255, sizeof row), row[1][5] = 0, memset(to, 1, 16), kit_smooth(row[0], row[1], row[2], 0, 16, 16, to);
    CHECK(to[5] == 0 && to[4] == 255 && to[6] == 255); /* a dot of the squared paper stays */
    for (int i = 0; i < 48; i++) row[i / 16][i % 16] = roll(3) ? 0 : 255;
    kit_smooth(row[0], row[1], row[2], 0, 16, 16, to);
    for (int x = 0; x < 16; x++) { uint8_t one[16]; kit_smooth(row[0], row[1], row[2], x, x + 1, 16, one); CHECK(one[x] == to[x]); } /* in parts the same as whole */
    free(p.px);
}
/* A thing is the same dots at the top of a page and far down on it, and at the left and the right. By chance: every tool of the pen, places in tenths of a dot. */
static void a_thing(paper *p, float x, float y, int what) {
    static const char *const word[] = {"Notes", "Talk 27", "Wi-Fi", "gjpq (y)"};
    kit_pen k = kit_take(p, (unsigned)roll(900));
    float a = x + roll(900) / 10.f, b = y + roll(900) / 10.f, c = x + 100 + roll(1500) / 10.f, d = y + roll(1200) / 10.f, w = 1 + roll(80) / 10.f, size = 14 + roll(400) / 10.f;
    int v = roll(4) > 0, sign = roll(SIGNS), t = roll(4);
    if (what == 0) kit_line(&k, KIT_P({a, b}, {(a + c) / 2, d}, {c, b}), w, 1.3f, v);
    else if (what == 1) kit_shape(&k, KIT_P({a, b}, {c, b}, {c, d}, {a, d + 30}), w, v);
    else if (what == 2) kit_oval(&k, c, b + 40, w * 5, w * 3, 2.4f, v);
    else if (what == 3) kit_disc(&k, a, b, w, v);
    else if (what == 4) kit_hand(p, word[t], a, d + 40, size, roll(3));
    else if (what == 5) kit_sign(&k, sign, a + 40, b + 40);
    else if (what == 6) kit_rule(p, (int)a, (int)c, (int)b, w, k.seed);
    else k.k = size / 30, k.x = a + 40, k.y = b + 40, kit_sign(&k, sign, 0, 0);
}
static void anywhere(void) {
    enum { W = 700, H = 300 };
    uint8_t *near = malloc(W * H), *far = malloc(W * H);
    long off[8] = {0};
    kit_use(KIT_DAY);
    for (int i = 0; i < 4000; i++) {
        int x0 = roll(300), y0 = roll(4000), what = i % 8;
        unsigned at = dice;
        paper a = {near, W, H, W, {0, 0, 400, H}}, b = {far - (ptrdiff_t)y0 * W, W, y0 + H, W, {x0, y0, 400, H}};
        memset(near, 170, W * H), memset(far, 170, W * H);
        a_thing(&a, 0, 0, what), dice = at, a_thing(&b, (float)x0, (float)y0, what);
        for (int y = 0; y < H; y++) for (int x = 0; x < 400; x++) off[what] += near[y * W + x] != far[y * W + x + x0];
    }
    for (int i = 0; i < 8; i++) { if (off[i]) printf("anywhere: tool %d: %ld dots\n", i, off[i]); CHECK(!off[i]); }
    free(near), free(far);
}
int main(void) {
    CHECK(kit_open("/nowhere") == -1), CHECK(kit_width(0, 40, "a") == 0), CHECK(kit_open(FONTS) == 0), CHECK(kit_open(FONTS) == 0);
    CHECK(kit_now() == kit_use(KIT_DAY)), CHECK(kit_use(77) == kit_now());
    clips(), edges(), boxes(), not_available(), strips(), type(), hits(), smooth(), pure(), anywhere();
    kit_close(), CHECK(kit_width(0, 40, "a") == 0);
    printf("kit: %d checks, %d failed\n", checks, failed);
    return failed > 0;
}
