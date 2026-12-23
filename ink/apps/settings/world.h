/* world.h: everything Settings reads from the outside, in one place. world_kindle.c reads the Kindle; world_pretend.c is for tests on the Mac. */
#ifndef SETTINGS_WORLD_H
#define SETTINGS_WORLD_H
enum { WORLD_POINTS = 200 };
typedef struct {
    char net[48];                      /* name of the connected network, "" when there is none */
    int battery, charging;             /* percent, -1: unknown */
    long storage_free, storage_all;    /* MB of the user's drive */
    long memory_used, memory_all;      /* MB */
    long up;                           /* seconds since the start */
    int cycles;                        /* -1: unknown */
    int saver, at_ten, limit, can_limit; /* battery saver; turns on by itself at 10 %; charging stops at 80 %; this Kindle can stop charging: what Ink keeps (core/power.c) */
    char alpine[24];                   /* version of the Linux below, "" if unknown */
    long now;                          /* seconds; the clock of `at` below */
    int n; long at[WORLD_POINTS]; int percent[WORLD_POINTS]; /* the battery of the last 24 hours, oldest first */
} world;
void world_read(world *);
#endif
