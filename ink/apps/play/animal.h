/* animal.h: the heads of the cow and the buffalo, for Cows and Buffalos and its picture in Games. x, y: the middle; s: half as wide as the horns */
#ifndef PLAY_ANIMAL_H
#define PLAY_ANIMAL_H
#include "kit.h"
static void animal_draw(paper *p, float x, float y, float s, int buffalo) {
    kit_pen k = kit_take(p, buffalo ? 31 : 32);
    k.calm = 1;
#define AT(a, b) {x + (a) * s, y + (b) * s}
    if (buffalo) {
        for (int i = -1; i < 2; i += 2) kit_line(&k, KIT_P(AT(.2f * (float)i, -.28f), AT(.68f * (float)i, -.2f), AT(.95f * (float)i, -.5f), AT(.72f * (float)i, -.92f)), s * .22f, 0, 1);
        kit_shape(&k, KIT_P(AT(-.42f, -.42f), AT(.42f, -.42f), AT(.3f, .92f), AT(-.3f, .92f)), 2, 1);
        for (int i = -1; i < 2; i += 2) kit_disc(&k, x + .2f * s * (float)i, y - .02f * s, s * .1f, 0), kit_disc(&k, x + .12f * s * (float)i, y + .7f * s, s * .07f, 0);
        return;
    }
    const float w = s * .11f;
    for (int i = -1; i < 2; i += 2) {
        kit_line(&k, KIT_P(AT(.24f * (float)i, -.4f), AT(.36f * (float)i, -.86f)), w * 1.2f, 0, 1);
        kit_shape(&k, KIT_P(AT(.4f * (float)i, -.3f), AT(.92f * (float)i, -.36f), AT(.8f * (float)i, .02f), AT(.4f * (float)i, .04f)), w, 0);
    }
    kit_shape(&k, KIT_P(AT(-.42f, -.42f), AT(.42f, -.42f), AT(.32f, .92f), AT(-.32f, .92f)), w, 0);
    kit_shape(&k, KIT_P(AT(.02f, -.4f), AT(.42f, -.4f), AT(.36f, .26f), AT(.08f, .16f)), 1, 1); /* a black patch */
    kit_disc(&k, x - .2f * s, y - .04f * s, s * .1f, 1), kit_disc(&k, x + .22f * s, y - .04f * s, s * .09f, 0);
    kit_lines(&k, KIT_P(AT(-.36f, .5f), AT(.36f, .5f)), w, 0, 1);
    for (int i = -1; i < 2; i += 2) kit_disc(&k, x + .13f * s * (float)i, y + .71f * s, s * .07f, 1);
#undef AT
}
#endif
