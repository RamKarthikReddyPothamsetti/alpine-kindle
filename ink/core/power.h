/* power.h: the battery saver, the limit for charging, and what the Kindle does about the clock while it sleeps. The world outside (sysfs on the Kindle, files in the
 * folder of the pretend one: power_pretend.c) lies behind `power_world`; power.c holds the rules. The settings are one small file that apps read: Settings shows it. */
#ifndef INK_POWER_H
#define INK_POWER_H
struct ink;

#define POWER_SAVER_FLAG "/run/ink/saver" /* there while the saver is on: the cheap way for any program to ask (ink_saver() in app.h). The folder of the socket, in the pretend Ink */
enum { POWER_SHINE, POWER_BACK, POWER_HALF };                          /* light: up for a moment; as it was; at most half from now on */
typedef struct { int percent, charging, plugged; } power_battery;       /* percent -1: unknown; plugged: a charger is there, whatever the battery does with it */
typedef struct {
    void *me;
    double (*wall)(void *me);                         /* seconds since 1970 */
    power_battery (*battery)(void *me);
    int    (*charge)(void *me, int allow);            /* allow 1 or 0 sets it, -1 only asks. Gives 1 allowed, 0 stopped, -1 this Kindle has no switch for it */
    void   (*wake)(void *me, long when);              /* the sleeping Kindle wakes at this time (seconds since 1970); 0: no alarm */
    void   (*light)(void *me, int what);
    void   (*quick)(void *me, int on);                /* the processor at its full speed, or as the system thinks fit */
} power_world;
power_world power_world_kindle(void);                 /* power_kindle.c */
power_world power_world_pretend(const char *folder);  /* power_pretend.c: files in this folder stand for the world; a test writes and reads them */

enum { POWER_LOOK_MS = 60000, POWER_STOP_AT = 80, POWER_GO_BELOW = 75, POWER_SAVER_AT = 10, POWER_IDLE_MS = 15 * 60 * 1000, POWER_SAVER_IDLE_MS = 5 * 60 * 1000, POWER_QUICK_MS = 2000 };
typedef struct { int saver, limit, at_ten, can_limit, allowed, again_at_ten, quick; double look_at, quick_until; } power;

void   power_open(struct ink *);                      /* reads the file, makes the world as it says, and lets the charger charge */
void   power_close(struct ink *);                     /* charging is allowed again, whatever he chose */
void   power_set(struct ink *, int what, int value);  /* WIRE_SAVER ... */
void   power_touched(struct ink *, double now);       /* he does something: the processor is quick at once, and until he has done nothing for POWER_QUICK_MS */
double power_next(const struct ink *);
void   power_turn(struct ink *, double now);          /* about once a minute, only while it has something to look at */
void   power_sleeps(struct ink *);                    /* just before the Kindle sleeps: charging allowed, and the alarm for the next ring */
void   power_woke(struct ink *);
double power_idle(const struct ink *);                /* so many ms without a touch, and it sleeps */
#endif
