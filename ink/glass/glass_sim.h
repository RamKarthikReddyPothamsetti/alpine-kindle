/* glass_sim: a pretend display for tests. It has a frame buffer, a driver that reads it late, joins, and lets refreshes wait, and ink: every dot gets
 * the pushes that the maker's own table (or ours) really has for it. It counts everything that breaks a rule. Needs a table: without one there is
 * no ink, only frame buffer, driver and clock (enough for the tests of the other parts). */
#ifndef INK_GLASS_SIM_H
#define INK_GLASS_SIM_H
#include "glass.h"
enum { SIM_G10 = 41, SIM_G20 = 42, SIM_LOOSE = 100, SIM_WRONG = 200, SIM_BAD = 12 };
typedef struct { int frames; signed char net[32][32]; unsigned char any[32][32]; } sim_table;       /* [from][to]; net > 0: towards white */
typedef struct { box b; int mode, full, told, at; unsigned first, marker; double t; } sim_refresh;  /* at: 0 in the queue, 1 moves until t, 2 waits until t */
typedef struct {
    sim_table maker[8][14], own[2]; int ink, own_in, range; const int *told;    /* told: the glass's own, so that the ink's numbers follow its temperature */
    double clock, busy; unsigned marker, seed; int hiccups, fail_next;
    sim_refresh q[64]; int n;
    unsigned char fb[GLASS_H][GLASS_W], belief[GLASS_H][GLASS_W], name[GLASS_H][GLASS_W], written[GLASS_H][GLASS_W];
    int key[GLASS_H][GLASS_W]; short pos[GLASS_H][GLASS_W]; int extra[GLASS_H][GLASS_W]; double until[GLASS_H][GLASS_W];
    long sends, by_mode[16], flashes, dots, area; double waited, longest;       /* counted for the report */
    int bad[SIM_BAD]; char what[SIM_BAD][96];
} glass_sim;
enum { SIM_MERGED, SIM_UNCHANGED, SIM_LOOSE_BOX, SIM_FULL, SIM_MANY, SIM_LEFT };
int  sim_open(glass_sim *, const char *maker, const char *own, unsigned seed, glass_out *);  /* files: see test.sh; may be 0. -1: not readable */
void sim_reset(glass_sim *, unsigned seed);                                     /* everything forgotten but the tables */
void sim_until(glass_sim *, double t);                                          /* time goes on */
int  sim_idle(const glass_sim *);
int  sim_number(const glass_sim *, int name);                                   /* pushes from black of a finished shade */
int  sim_range(int told);
#endif
