/* glass_sim: a pretend display for tests. It has a frame buffer, a driver that reads it late, joins, and lets refreshes
 * wait, and ink: every dot gets the pushes that the display's own table (or ours) really has for it. It counts everything
 * that breaks a rule. Without a table there is no ink, only frame buffer, driver and clock: enough for the tests of other
 * parts. */
#ifndef INK_GLASS_SIM_H
#define INK_GLASS_SIM_H
#include "glass.h"

/* What the ink of a dot shows (glass_sim.name). 0 to 30: that shade, with 10 and 20 as DU4 makes them. */
enum {
    SIM_G10 = 41, SIM_G20 = 42,     /* 10 and 20 as GL16 and GC16 make them: other pushes */
    SIM_LOOSE = 100,                /* half way, as the fast modes leave it */
    SIM_WRONG = 200,
};
/* The rules it counts (glass_sim.bad). */
enum { SIM_MERGED, SIM_UNCHANGED, SIM_LOOSE_BOX, SIM_FULL, SIM_MANY, SIM_LEFT, SIM_BAD };

/* One mode at one temperature, [from][to]: the sum of its pushes (above 0: towards white), and whether it pushes at all. */
typedef struct {
    int frames;
    signed char net[32][32];
    unsigned char any[32][32];
} sim_table;
typedef struct {
    box b;
    int mode, full, told;
    int at;                         /* 0: in the queue; 1: moves until t; 2: waits until t */
    unsigned first, marker;         /* its number, and the last one that was joined with it */
    double t;
} sim_refresh;
typedef struct {
    sim_table maker[8][14], own[2];
    int ink, own_in;                /* the tables are there */
    int range;                      /* the temperature of the ink, as a place in the table ... */
    const int *told;                /* ... which follows what the glass tells */
    double clock;
    unsigned marker, seed;
    int hiccups;                    /* the driver is late now and then */
    int walls;                      /* a full refresh drives ink to both ends, so it also helps a dot that lacks pushes; and at an end it stops */
    int fail_next;                  /* so many of the next refreshes fail */
    sim_refresh q[64];
    int n;
    unsigned char fb[GLASS_H][GLASS_W], belief[GLASS_H][GLASS_W], name[GLASS_H][GLASS_W], written[GLASS_H][GLASS_W];
    int key[GLASS_H][GLASS_W];      /* the kind of refresh that a dot was last sent for */
    short pos[GLASS_H][GLASS_W];    /* pushes from black */
    int extra[GLASS_H][GLASS_W];    /* pushes too many at the ends */
    double until[GLASS_H][GLASS_W]; /* it moves until then */
    long sends, by_mode[16], flashes, dots, area, held; /* held: refreshes that had to wait for dots that still moved */
    double waited, longest;
    int bad[SIM_BAD];
    char what[SIM_BAD][96];
} glass_sim;

/* The files are described in test.sh; both may be 0. -1: not readable. */
int  sim_open(glass_sim *, const char *maker, const char *own, unsigned seed, glass_out *);
void sim_reset(glass_sim *, unsigned seed);         /* forgets everything but the tables */
void sim_until(glass_sim *, double t);              /* time goes on */
int  sim_idle(const glass_sim *);
int  sim_number(const glass_sim *, int name);       /* pushes from black of a finished shade */
int  sim_range(int told);
#endif
