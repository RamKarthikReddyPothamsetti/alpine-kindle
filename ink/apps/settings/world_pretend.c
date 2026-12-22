/* world_pretend.c: a made-up Kindle for the tests on the Mac. The environment bends it: PRETEND_NET (text, "" = no network), PRETEND_LOG ("0": no battery history),
 * PRETEND_CHARGING ("1"), PRETEND_BATTERY (percent). Without them: a network called "Test network", 91 %, a day of history. */
#include "world.h"
#include <stdlib.h>
#include <string.h>

void world_read(world *w) {
    const char *net = getenv("PRETEND_NET"), *log = getenv("PRETEND_LOG"), *bat = getenv("PRETEND_BATTERY");
    memset(w, 0, sizeof *w);
    strcpy(w->net, net ? net : "Test network");
    w->battery = bat ? atoi(bat) : 91, w->charging = getenv("PRETEND_CHARGING") != 0 && *getenv("PRETEND_CHARGING") == '1';
    w->storage_free = 1434, w->storage_all = 3200, w->memory_used = 144, w->memory_all = 512, w->up = 86400 + 22 * 3600 + 600, w->cycles = 42;
    strcpy(w->alpine, "3.21");
    w->now = 1800000000;
    if (log && *log == '0') return;
    for (int i = 0; i < 144; i++) { /* every ten minutes: down, then up while charging, a pause of an hour in between */
        long t = w->now - 24 * 3600 + 600L * i + (i > 70 ? 3600 : 0);
        if (t > w->now) break;
        w->at[w->n] = t, w->percent[w->n++] = i < 70 ? 98 - i / 2 : i < 100 ? 63 + (i - 70) : 93;
    }
}
