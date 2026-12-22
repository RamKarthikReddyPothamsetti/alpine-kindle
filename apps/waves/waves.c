/* waves: five ways to change the screen, side by side, for his eyes (FOUNDATION.md, step 1a). He taps, every band changes in its own way, and he
 * says which looks best. Which number is which way is not shown before the end, so that no name decides. A test: it goes when the choice is made.
 * His picks: one line per page in /root/waves.log. */
#include "ui.h"
#include "gest.h"
#include <math.h>
#include <time.h>
#define WF_DU4 7 /* 283 ms (apps/tests/fps/modes.c); it moves only dots that are 00, 55, AA or FF, so nothing else may ever be on its page */
#define LOG "/root/waves.log"
enum { N = 5, TOP = 122, BAND = 224, FOOT = TOP + N * BAND, LEFT = 96, KEYS_Y = FOOT + 14, KEYS_H = 92, LINE_Y = KEYS_Y + KEYS_H + 14, LETTER_MS = 160 };
static const struct { const char *name; int wf, full, greys, ms; } way[N] = {
    {"A2, then finished (fast pages today)", WF_A2, 0, 2, 118}, {"DU4 (new)", WF_DU4, 0, 4, 283}, {"GC16 without a flash (menus today)", WF_GC16, 0, 16, 447},
    {"GL16", WF_GL16, 1, 16, 447}, {"GC16 with a flash", WF_GC16, 1, 16, 447}};
enum { LIGHT, DARK, PICTURE, TYPING, PAGE, DARK_PAGE, SCENES };
static const struct { const char *name, *what; unsigned char order[N]; } scene[SCENES] = {
    {"Text on white", "Tap the text about ten times. Watch what stays behind.", {3, 0, 4, 1, 2}},
    {"Text on black", "Tap the text about ten times. Watch what stays behind.", {1, 4, 2, 0, 3}},
    {"Pictures", "Tap about ten times. Look at the greys too.", {4, 2, 1, 3, 0}},
    {"Typing", "Tap once: it types by itself. Tap again for more.", {0, 3, 1, 4, 2}},
    {"A whole page", "Tap the page to turn it. Tap a number to change the way.", {2, 1, 0, 4, 3}},
    {"A whole dark page", "Tap the page to turn it. Tap a number to change the way.", {4, 0, 3, 2, 1}}};
static int at, side, taps, now, best, ranks[N], ranked, letters, typed, sentence; /* now: the way on show on a whole page; ranks[k]: which number came k-th */
static double type_due;
static unsigned char *master[2], *ready[2]; /* the two pages in all greys, and as each way can show them */
static int edge[64];                       /* typing: where each letter begins */
static const char *const typing[] = {"these letters should be dark at once", "and the line before should be gone", "without a shadow of it left behind"};

static int whole(void) { return at >= PAGE; }
static int dark(void) { return at == DARK || at == DARK_PAGE; }

/* ---- the two pages ---------------------------------------------------------------------------------------------- */
static const char *const title[2] = {"The lamp above the sea", "A letter from the north"};
static const char *const words[2][24] = {
    {"Every evening the keeper climbed the ninety steps with a can of oil", "and a cloth. He wiped the glass until the first star stood in it,",
     "then he lit the wick and sat down beside it to wait for the boats.", "Nobody had ever told him how long a night is. He had measured",
     "it himself, in cups of tea and in pages, and it was never the same.", "In winter it had eleven cups. In June it had hardly three, and the",
     "light in the window was pale before the book was finished.", "Once a ship had answered. It put out its lamp and lit it again,",
     "three times, slowly, as one nods to a neighbour across the street.", "He wrote the hour on the wall with a pencil. It is still there.",
     "People ask what he thought about, up there. He thought about the", "cloth, mostly, and whether the oil would last until Friday.",
     "The sea does not need company. But it likes to be looked at,", "and somebody has to do it. That was how he put it, if you asked.",
     "When the electric light came he stayed on for one more year, to", "see whether it knew what it was doing. It did not wipe the glass.",
     "So he went up with his cloth as before, ninety steps, every evening,", "and nobody wrote that down, because nobody was there to see it.",
     "The boats noticed. They said the light looked cleaner than it had to.", 0},
    {"My dear, the snow has reached the window and the dog refuses to go", "out. We have burned the old fence and are now looking at the chairs.",
     "You would laugh. Your uncle reads the almanac aloud, all of it,", "with the voices. Yesterday he was the tides of a harbour none of us",
     "has seen, and we clapped, because he did the ebb so well.", "The post comes on skis when it comes. If this reaches you before",
     "the thaw, send nothing heavy: two needles, and a lemon if there are", "lemons. I would like to smell one. Here everything smells of wood,",
     "wool and dog, which is honest, but one gets tired of honesty.", "At night it is so quiet that I hear the clock in the other house.",
     "I have begun to set ours by it. They are both wrong, your uncle", "says, but at least they agree, and that is more than most people do.",
     "I think of you when the kettle sings, and when it does not.", "Do not worry about the roof. It has decided to stay.",
     "The children have built a bear out of snow. It looks like the mayor.", "He came to see it and stood in front of it for quite a while.",
     "Then he took off his hat. I shall never forget that, the two of them", "with the same round shoulders, being polite to each other.",
     "Write soon, and write small. I have only the one lamp.", 0}};

static float soft(float a, float b, float x) { x = (x - a) / (b - a); x = x < 0 ? 0 : x > 1 ? 1 : x; return x * x * (3 - 2 * x); }
static float ball(float x, float y, float cx, float cy, float r, float tone, float under) { /* a lit ball and its shadow on a table */
    float dx = (x - cx) / r, dy = (y - cy) / r, d = dx * dx + dy * dy;
    if (d < 1) { float l = -dx * .5f - dy * .62f + sqrtf(1 - d) * .6f; return fminf(1, tone * (.18f + .82f * fmaxf(0, l)) + powf(fmaxf(0, l), 24) * .5f); }
    float sx = (x - cx - r * .5f) / (r * 1.25f), sy = (y - cy - r * .95f) / (r * .22f);
    return under * (1 - .65f * (1 - soft(.2f, 1.1f, sqrtf(sx * sx + sy * sy))));
}
static float scenery(int which, float x, float y, float w, float h) {
    if (which) {
        if (y > h - 34) return x / w; /* from black to white */
        float under = .93f - .25f * soft(h * .5f, 0, y);
        under = ball(x, y, w * .17f, h * .42f, h * .32f, .95f, under), under = ball(x, y, w * .5f, h * .42f, h * .32f, .6f, under);
        return ball(x, y, w * .83f, h * .42f, h * .32f, .3f, under);
    }
    float g = .45f + .5f * y / h, sun = hypotf(x - w * .68f, y - h * .34f);
    g = fminf(1, g + .5f * soft(h * .8f, h * .15f, sun));
    if (sun < h * .17f) g = 1;
    float hill1 = h * (.62f - .16f * sinf(x / w * 5 + .6f)), hill2 = h * (.8f - .12f * sinf(x / w * 8 + 2.5f) - .03f * sinf(x / w * 31)), hill3 = h * (.95f - .1f * sinf(x / w * 4 + 4));
    if (y > hill1) g = .62f + .2f * soft(0, h * .35f, y - hill1);
    if (y > hill2) g = .34f + .22f * soft(0, h * .3f, y - hill2);
    if (y > hill3) g = .06f + .1f * soft(0, h * .2f, y - hill3);
    return g;
}
/* One page's part of a box in as many greys as the way has. Letters take the nearest grey, pictures are dotted (Floyd and Steinberg). */
static void to_greys(const unsigned char *from, unsigned char *to, int x0, int y0, int x1, int y1, int greys, int picture) {
    int step = 255 / (greys - 1), w = x1 - x0;
    static int err[2][1300];
    unsigned char near_[256];
    for (int v = 0; v < 256; v++) near_[v] = greys == 2 ? (v < 0x98 ? 0 : 255) : (v + step / 2) / step * step;
    memset(err, 0, sizeof err);
    for (int y = y0; y < y1; y++) {
        const unsigned char *s = from + (size_t)y * PITCH + x0;
        unsigned char *d = to + (size_t)y * PITCH + x0;
        if (!picture) { for (int i = 0; i < w; i++) d[i] = near_[s[i]]; continue; }
        int *e = err[y & 1] + 1, *next = err[~y & 1] + 1;
        memset(next - 1, 0, (size_t)(w + 2) * sizeof *next);
        for (int i = 0; i < w; i++) {
            int v = s[i] + e[i] / 16, q = v <= 0 ? 0 : v >= 255 ? 255 : (v + step / 2) / step * step, o = v - q;
            d[i] = q, e[i + 1] += o * 7, next[i - 1] += o * 3, next[i] += o * 5, next[i + 1] += o;
        }
    }
}
static int fits(font *f, int px, int from, int to, int width) { /* the largest size up to px in which these lines are not too long */
    for (int p = 0; p < 2; p++) for (int i = from; i < to && words[p][i]; i++) while (px > 20 && text_width(f, px, words[p][i]) > width) px--;
    return px;
}
static void draw_masters(void) {
    unsigned char *glass = fb, paper = dark() ? BLACK : WHITE, ink = dark() ? WHITE : BLACK;
    for (int p = 0; p < 2; p++) {
        fb = master[p];
        memset(fb, paper, (size_t)PITCH * H);
        if (whole()) {
            text(&f_serif_bold, 58, 70, TOP + 26, title[p], ink);
            for (int i = 0, px = fits(&f_serif, 42, 0, 24, W - 140); words[p][i]; i++) text(&f_serif, px, 70, TOP + 116 + i * 52, words[p][i], ink);
        } else for (int b = 0; b < N; b++) {
            int y = TOP + b * BAND;
            if (at == PICTURE) {
                if (!b) { for (int j = 0; j < BAND - 12; j++) for (int i = LEFT; i < W; i++) fb[(size_t)(y + j) * PITCH + i] = (unsigned char)(255 * scenery(p, i - LEFT, j, W - LEFT, BAND - 12) + .5f); }
                else for (int j = 0; j < BAND - 12; j++) memcpy(fb + (size_t)(y + j) * PITCH + LEFT, fb + (size_t)(TOP + j) * PITCH + LEFT, W - LEFT);
            } else if (at == TYPING) {
                if (p) text(&f_ui, 46, LEFT + 20, y + 76, typing[sentence], ink);
            } else {
                text(&f_serif_bold, 50, LEFT + 20, y + 4, title[p], ink);
                for (int i = 0, px = fits(&f_serif, 38, 0, 2, W - LEFT - 60); i < 2; i++) text(&f_serif, px, LEFT + 20, y + 66 + i * 42, words[p][i], ink), text(&f_ui, 25, LEFT + 20, y + 152 + i * 32, words[p][i + 2], ink);
            }
        }
    }
    fb = glass;
}
static void make_ready(void) {
    if (whole()) { for (int p = 0; p < 2; p++) to_greys(master[p], ready[p], 0, TOP, W, FOOT, way[scene[at].order[now]].greys, 0); return; }
    for (int p = 0; p < 2; p++) for (int b = 0; b < N; b++) to_greys(master[p], ready[p], LEFT, TOP + b * BAND, W, TOP + (b + 1) * BAND, way[scene[at].order[b]].greys, at == PICTURE);
}
/* A box of one of the two pages goes onto the glass, in the way it stands for. */
static void put(int p, int x0, int y0, int x1, int y1, int w) {
    for (int y = y0; y < y1; y++) memcpy(fb + (size_t)y * PITCH + x0, ready[p] + (size_t)y * PITCH + x0, x1 - x0);
    refresh(x0, y0, x1 - x0, y1 - y0, way[w].wf, way[w].full, 0);
}
static void change(int p) {
    side = p;
    if (whole()) { put(p, 0, TOP, W, FOOT, scene[at].order[now]); return; }
    for (int b = 0; b < N; b++) put(p, LEFT, TOP + b * BAND, W, TOP + (b + 1) * BAND - 6, scene[at].order[b]);
}

/* ---- the frame around them ---------------------------------------------------------------------------------------- */
static rect number(int i) { return (rect){36 + i * 202, KEYS_Y, 192, KEYS_H}; }
static const rect next_btn = {736, LINE_Y, 300, 76}, best_btn = {36, LINE_Y, 440, 76};
static void button(rect r, const char *t, int on) {
    fill(r.x, r.y, r.w, r.h, on ? BLACK : WHITE), frame(r.x, r.y, r.w, r.h, 3, BLACK);
    text_center(&f_ui_bold, 32, r.x + r.w / 2, r.y + (r.h - 40) / 2, t, on ? WHITE : BLACK);
}
static void draw_foot(void) {
    static const char *const place[N] = {"best", "2nd", "3rd", "4th", "last"};
    fill(0, FOOT, W, H - FOOT, WHITE);
    for (int i = 0; i < N; i++) {
        char t[24];
        int k = -1;
        for (int j = 0; j < ranked; j++) if (ranks[j] == i) k = j;
        if (!whole() && k >= 0) snprintf(t, sizeof t, "%d  %s", i + 1, place[k]); else snprintf(t, sizeof t, "%d", i + 1);
        button(number(i), t, whole() ? now == i : k >= 0);
    }
    if (whole()) {
        char t[40];
        if (best < 0) snprintf(t, sizeof t, "This one is best"); else snprintf(t, sizeof t, "Best: %d", best + 1);
        button(best_btn, t, best == now);
    } else text(&f_ui, 28, 36, LINE_Y + 20, ranked ? "Tap the next best, or Next." : "Then tap the best number first.", BLACK);
    button(next_btn, at == SCENES - 1 ? "Done" : "Next", 0);
}
static void show_foot(void) { draw_foot(), refresh(0, FOOT, W, H - FOOT, WF_GC16, 0, 0); }
static void show_all(void) { /* the whole screen, clean */
    char t[80];
    hand_paper = 0, hand_quiet = 1;
    fill(0, 0, W, H, WHITE);
    snprintf(t, sizeof t, "%d of %d: %s", at + 1, SCENES, scene[at].name);
    text(&f_ui_bold, 38, 36, 14, t, BLACK), text(&f_ui, 28, 36, 68, scene[at].what, BLACK);
    if (!whole()) for (int b = 0; b < N; b++) { snprintf(t, sizeof t, "%d", b + 1); text_center(&f_ui_bold, 48, LEFT / 2, TOP + b * BAND + 74, t, BLACK); }
    for (int y = TOP; y < FOOT; y++) { int x = whole() ? 0 : LEFT; memcpy(fb + (size_t)y * PITCH + x, ready[side] + (size_t)y * PITCH + x, W - x); }
    draw_foot(), refresh(0, 0, W, H, WF_GC16, 1, 0);
}
static void begin(int s) {
    at = s, side = taps = now = ranked = typed = letters = sentence = 0, best = -1, type_due = 0;
    draw_masters(), make_ready(), show_all();
}
static void note(void) {
    FILE *f = fopen(LOG, "a");
    time_t t = time(0);
    char when[32];
    if (!f) return;
    strftime(when, sizeof when, "%m-%d %H:%M", gmtime(&t));
    fprintf(f, "%s UTC, told %d degrees, %s, %d taps:", when, panel_temp(), scene[at].name, taps);
    if (whole()) fprintf(f, " best: %s", best < 0 ? "none" : way[scene[at].order[best]].name);
    else for (int i = 0; i < ranked; i++) fprintf(f, "%s %d. %s", i ? ";" : "", i + 1, way[scene[at].order[ranks[i]]].name);
    fprintf(f, "%s\n", !whole() && !ranked ? " none" : ""), fclose(f);
}
static int picked[SCENES];
static void results(void) {
    hand_paper = 0, hand_quiet = 1;
    fill(0, 0, W, H, WHITE);
    text(&f_ui_bold, 44, 60, 60, "Your picks", BLACK);
    for (int s = 0; s < SCENES; s++) {
        text(&f_ui, 30, 60, 170 + s * 120, scene[s].name, BLACK);
        text(&f_ui_bold, 34, 60, 210 + s * 120, picked[s] < 0 ? "none" : way[picked[s]].name, BLACK);
    }
    text(&f_ui, 28, 60, 930, "How long each way takes, in thousandths of a second:", BLACK);
    for (int i = 0; i < N; i++) { char t[90]; snprintf(t, sizeof t, "%d   %s", way[i].ms, way[i].name); text(&f_ui, 28, 60, 980 + i * 44, t, BLACK); }
    text(&f_ui, 28, 60, 1240, "Saved. Tap to start again, or swipe from the left edge to leave.", BLACK);
    refresh(0, 0, W, H, WF_GC16, 1, 0);
}

static void type_next(double t) { /* the next letter, in all five bands */
    int x0 = edge[typed], x1 = edge[typed + 1];
    for (int b = 0; b < N; b++) put(1, x0, TOP + b * BAND + 66, x1, TOP + b * BAND + 146, scene[at].order[b]);
    typed++, type_due = typed < letters ? t + LETTER_MS : 0;
}
static void tapped(double t) { /* on the bands or on the page */
    taps++;
    if (at != TYPING) { change(!side); return; }
    if (type_due) return;
    if (typed) { sentence = (sentence + 1) % 3, draw_masters(), make_ready(), change(0); }
    const char *s = typing[sentence];
    typed = 0, letters = (int)strlen(s), edge[0] = LEFT + 20;
    for (int i = 0; i < letters; i++) edge[i + 1] = edge[i] + glyph_get(&f_ui, 46, s[i])->adv;
    type_due = t + (taps > 1 ? 900 : 150);
}

int main(void) {
    if (fb_open() || fonts_load()) return 1;
    input_open();
    ink_bar_hide(), ink_dark_off_for_this(1); /* the page is higher from here on */
    for (int p = 0; p < 2; p++) if (!(master[p] = malloc((size_t)PITCH * H)) || !(ready[p] = malloc((size_t)PITCH * H))) return 1;
    begin(0);
    for (;;) {
        double t = ink_now();
        if (at < SCENES && type_due && t >= type_due) { type_next(t); continue; }
        event e = input_wait(at < SCENES && type_due ? (int)ceil(type_due - t) : -1);
        if (e.type == EV_POWER) { sleep_now(); if (at < SCENES) type_due = 0, typed = letters = 0, side = 0, show_all(); else results(); continue; }
        if (e.type != EV_TAP) continue;
        if (gest_nav(&e) == 1) break;
        if (gest_moved(&e)) continue;
        if (at == SCENES) { begin(0); continue; }
        if (e.y >= TOP && e.y < FOOT) { tapped(ink_now()); continue; }
        if (hit(next_btn, e.x, e.y)) {
            note();
            picked[at] = whole() ? best < 0 ? -1 : scene[at].order[best] : ranked ? scene[at].order[ranks[0]] : -1;
            if (at + 1 < SCENES) begin(at + 1); else at = SCENES, type_due = 0, results();
            continue;
        }
        if (whole() && hit(best_btn, e.x, e.y)) { best = best == now ? -1 : now, show_foot(); continue; }
        for (int i = 0; i < N; i++) if (hit(number(i), e.x, e.y)) {
            if (whole()) { now = i, side = 0, make_ready(), show_all(); break; } /* each way begins on a clean page */
            int k = 0;
            while (k < ranked && ranks[k] != i) k++;
            if (k < ranked) ranked = k; else ranks[ranked++] = i; /* tapped again: this one and the later ones are open again */
            show_foot();
            break;
        }
    }
    ink_bar_show(), ink_dark_off_for_this(0);
    return 0;
}
