/* crab.c: the crab that stands on the line of the header. When he comes in it ducks, comes up smiling and waves one arm: after the one on claude.dev, drawn anew in our hand.
 * On Home it does the same in its room (design/inkos/round2/src/life.js and moves.js). */
#include "crab.h"
#include <math.h>

static float feet(void) { return (float)KIT.top + 143; }
static const struct { float duck, arm; int smiles; } POSE[CRAB_PICTURES] = { /* arm: how far it is up, in radians */
    {.5f, 0, 0}, {1, 0, 0}, {.7f, 0, 0}, {0, .35f, 1}, {0, .9f, 1}, {0, 1.05f, 1}, {0, .45f, 1}, {0, 1.05f, 1}, {0, .45f, 1}, {0, 1.05f, 1}, {0, .45f, 1}, {0, 1.05f, 1}, {0, .9f, 1}, {0, .35f, 1}, {.6f, 0, 1}, {.3f, 0, 0}};

int crab_feet(void) { return KIT.top + 145; }
box crab_box(void) { return (box){CRAB_X - 80, KIT.top + 28, 160, 119}; }
void crab_draw(paper *p, int picture) {
    int moves = picture >= 0 && picture < CRAB_PICTURES;
    float duck = moves ? POSE[picture].duck : 0, arm = moves ? POSE[picture].arm : 0, up = arm > 0 ? 4 : 0;
    kit_pt q[] = {{-66, -127}, {66, -127}, {66, -95}, {80, -95}, {80, -65}, {66, -65}, {66, 0}, {52, 0}, {52, -32}, {36, -32}, {36, 0}, {22, 0}, {22, -32}, {-22, -32}, {-22, 0}, {-36, 0}, {-36, -32}, {-52, -32}, {-52, 0}, {-66, 0},
                  {-66, -65}, {-80, -65}, {-80, -95}, {-66, -95}};
    enum { N = sizeof q / sizeof *q };
    if (arm > 0) { /* its end turns about the shoulder */
        float x = -66 - 38 * cosf(arm), y = -80 - 38 * sinf(arm), a = 13 * sinf(arm), b = 13 * cosf(arm);
        q[N - 3] = (kit_pt){x - a, y + b}, q[N - 2] = (kit_pt){x + a, y - b};
    }
    for (int i = 0; i < N; i++) q[i].y *= 1 - .2f * duck;
    kit_pen k = kit_take(p, 1105);
    k.k = .7f, k.x = CRAB_X, k.y = feet() - up;
    kit_solid(&k, q, N, 14, 3.8f, 0);
    for (int d = -1; d <= 1; d += 2) {
        float x = (float)d, low = 1 - .2f * duck;
        if (moves && POSE[picture].smiles) kit_lines(&k, KIT_P({x * 43 - 10, -82}, {x * 43, -98}, {x * 43 + 10, -82}), 5, .5f, 1);
        else kit_lines(&k, KIT_P({x * 53, -102 * low}, {x * 34, -90 * low}, {x * 53, -78 * low}), 5, .5f, 1);
        for (int e = 0; e <= 12; e += 12) kit_lines(&k, KIT_P({x * (float)(34 + e) + 4, -66 * low}, {x * (float)(34 + e) - 4, -56 * low}), 2.4f, .3f, 1);
    }
}
