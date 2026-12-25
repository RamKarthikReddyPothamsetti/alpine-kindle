/* scene.h: every part once, on a paper of 1072 x SCENE_H. The tests draw it in pieces, shot.c makes the picture of it. */
#include "../kit.h"
enum { SCENE_W = 1072, SCENE_H = 3760 };
#define PEN_U __attribute__((unused))
#include "../../../apps/hand_pics.h" /* a person, as an app brings its own */
#define man (*(const kit_pic *)&who_Notes)
static const kit_head scene_head = {.title = "Notes", .who = &man, .who_x = 560, .tool = {"To Mac", "+ New"}, .state = {KIT_NOT}};
static const kit_row scene_rows[] = {
    {.name = "Plants on the balcony", .second = "Water the tomatoes on Monday and Friday, and the basil every evening when it was hot", .right = "today, 21:10"},
    {.name = "Lecture 12: page tables", .second = "watched to 31:40", .right = "52 min", .sign = SIGN_FILM, .marked = 1},
    {.name = "Documents", .right = "14 items", .sign = SIGN_FOLDER},
    {.name = "Not there now", .right = "locked", .sign = SIGN_BOOK, .state = KIT_NOT},
    {.name = "Battery", .right = "91 %", .sign = SIGN_CLEAN, .by_hand = 1, .more = 1},
    {.name = "Bread", .second = "500 g flour, 350 g water", .right = "15:32", .last = 1},
};
static const char *const scene_tools[] = {"Send to Mac", "Rename", "Delete"};
static const kit_menu scene_menu = {{34, 962, 1004, 184}, scene_tools, 3, 0, 760, 0, 0};
static const kit_ask scene_ask = {.thing = {56, 1500, 460, 96}};
static const kit_panel scene_panel = {"9:41", "Tue 22 Dec", "Attic 5G", 80, 0, 9, {KIT_ON, 0, KIT_NOT}, 2, 1}, scene_panel_2 = {"21:05", "Tue 22 Dec", 0, 30, 1, 0, {0, KIT_ON}, 3, 0};
static const kit_card scene_cards[] = {{"Kindle ideas", "Pages should open in one tap, not in three. Ask the computer for big pictures.", "today, 21:10", 0, 0}, {"Back to campus: what I must not forget", "Pack the charger and the spare cable.", "yesterday", 2, 0}, {"Groceries", "Milk, bread", 0, 0, 1}, {"https://example.org/a/very/long/address/without/spaces", "", "14 Dec", 1, 0}};
static const kit_field scene_fields[] = {
    {{560, 1780, 456, 76}, "somebody who waters the plants every day", 0, 40, 0, 0}, {{560, 1866, 456, 56}, "", "Search", -1, 0, 0}, {{56, 1880, 456, 120}, "secret", 0, 6, 1, 0}};
static inline void scene(paper *p) {
    kit_ground(p, (box){0, 0, SCENE_W, SCENE_H}, 0);
    kit_header(p, &scene_head);
    for (int i = 0, y = 220; i < 6; y += kit_row_height(&scene_rows[i++])) kit_row_draw(p, y, 0, &scene_rows[i]);
    kit_menu_draw(p, &scene_menu), kit_ask_draw(p, &scene_ask);
    kit_button(p, (box){560, 1500, 200, 78}, "Free", KIT_FREE), kit_button(p, (box){780, 1500, 110, 78}, "On", KIT_ON), kit_button(p, (box){910, 1500, 110, 78}, "Not", KIT_NOT);
    kit_switch(p, 565, 1640, 0, "On", KIT_ON), kit_switch(p, 780, 1640, 0, "Off", KIT_FREE);
    kit_words(p, "Copied", 660, 1725), kit_dots(p, 900, 1725, 4, 1);
    for (int i = 0; i < 3; i++) kit_field_draw(p, &scene_fields[i]);
    for (int i = 0; i < 2; i++) { /* the panel has its own place on a screen: here on two pieces of the paper */
        int y = 1980 + 330 * i;
        paper q = {p->px + (long)y * p->stride, p->w, 380, p->stride, {p->clip.x, p->clip.y - y, p->clip.w, p->clip.h}};
        if (y + q.h <= p->h) kit_panel_draw(&q, i ? &scene_panel_2 : &scene_panel);
    }
    for (int i = 1; i < SIGNS; i++) { kit_pen k = kit_take(p, 400); kit_sign(&k, i, 90 + (i - 1) % 14 * 68.f, 2745 + (i - 1) / 14 * 75.f); }
    kit_slider(p, &(kit_slide){{40, 2850, 400, 60}, 33, 78, 0});
    kit_mark(p, (box){500, 2866, kit_width(KIT_PLAIN, 36, "chosen words"), 44}), kit_text(p, KIT_PLAIN, 36, 500, 2870, "chosen words and others", kit_now()->text);
    float xy[80];
    for (int i = 0; i < 40; i++) xy[2 * i] = 900 + i * 3.f, xy[2 * i + 1] = 2890 + (i % 8 - 4) * 5.f;
    kit_stroke(p, xy, 40, 7, 5);
    kit_bar(p, (box){0, 220, SCENE_W, 900}, 100, 4000);
    kit_empty(p, (box){0, 2960, SCENE_W, 500}, "No notes yet. Tap + New note to write one.", 610), kit_empty(p, (box){0, 3240, SCENE_W, 500}, "The Trash is empty.", 0);
}
