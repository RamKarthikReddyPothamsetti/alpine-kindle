/* world.h: everything Settings reads from the outside, in one place. world_kindle.c reads the Kindle; world_pretend.c is for tests on the Mac. */
#ifndef SETTINGS_WORLD_H
#define SETTINGS_WORLD_H
enum { WORLD_POINTS = 200 };
typedef struct {
    char net[48];                      /* name of the connected network, "" when there is none */
    char address[40]; int dbm;         /* the Kindle's address in it, its strength; "" and 0: unknown */
    int battery, charging;             /* percent, -1: unknown */
    int holds, millivolts, warm;       /* mAh when it is full; degrees Celsius. 0: unknown */
    long storage_free, storage_all;    /* MB of the user's drive */
    long system_free, system_all;      /* MB of the part InkOS and Alpine lie on */
    long memory_used, memory_all;      /* MB */
    const char *model, *chip, *screen, *radio; /* what this device is made of */
    char kernel[24], built[24];        /* versions: Linux itself; the day InkOS was built */
    long up;                           /* seconds since the start */
    int cycles;                        /* -1: unknown */
    int saver, at_ten, limit, can_limit; /* battery saver; turns on by itself at 10 %; charging stops at 80 %; this Kindle can stop charging: what Ink keeps (core/power.c) */
    char alpine[24];                   /* version of the Linux below, "" if unknown */
    long now;                          /* seconds; the clock of `at` below */
    int n; long at[WORLD_POINTS]; int percent[WORLD_POINTS]; /* the battery of the last 24 hours, oldest first */
} world;
void world_read(world *);
#endif
