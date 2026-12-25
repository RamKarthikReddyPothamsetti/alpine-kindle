/* world_pretend.c: a made-up Kindle for the tests on the Mac. The environment bends it: PRETEND_NET (text, "" = no network), PRETEND_LOG ("0": no battery history),
 * PRETEND_CHARGING ("1"), PRETEND_BATTERY (percent); the battery settings are read from the file `power` of the folder it runs in, which is where Ink writes it. Without them: a network called "Test network", 91 %, a day of history. */
#include "world.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void world_read(world *w) {
    const char *net = getenv("PRETEND_NET"), *log = getenv("PRETEND_LOG"), *bat = getenv("PRETEND_BATTERY");
    memset(w, 0, sizeof *w);
    strcpy(w->net, net ? net : "Test network");
    w->battery = bat ? atoi(bat) : 91, w->charging = getenv("PRETEND_CHARGING") != 0 && *getenv("PRETEND_CHARGING") == '1';
    w->storage_free = 1434, w->storage_all = 3200, w->memory_used = 144, w->memory_all = 512, w->up = 86400 + 22 * 3600 + 600, w->cycles = 42;
    strcpy(w->alpine, "3.21"), strcpy(w->kernel, "3.0.35"), strcpy(w->built, "24 December 2026, 11:00");
    if (w->net[0]) strcpy(w->address, "10.0.0.7"), w->dbm = -57;
    w->holds = 1408, w->millivolts = 4195, w->warm = 31, w->system_free = 295, w->system_all = 1008;
    w->model = "Kindle Paperwhite 3 (2015)", w->chip = "NXP i.MX 6SoloLite, 1 core, 1 GHz", w->screen = "6 in, 1072 × 1448, 300 ppi, 16 greys", w->radio = "802.11 b/g/n, 2.4 GHz";
    FILE *p = fopen("power", "r");
    w->can_limit = 1;
    if (p && fscanf(p, "saver=%d limit=%d at=%d ultra=%d can_limit=%d", &w->saver, &w->limit, &w->at[0], &w->at[1], &w->can_limit) != 5) w->can_limit = 1;
    if (p) fclose(p);
    w->now = 1800000000;
    if (log && *log == '0') return;
    for (int i = 0; i < 144; i++) { /* every ten minutes: down, then up while charging, a pause of an hour in between */
        long t = w->now - 24 * 3600 + 600L * i + (i > 70 ? 3600 : 0);
        if (t > w->now) break;
        w->when[w->n] = t, w->percent[w->n++] = i < 70 ? 98 - i / 2 : i < 100 ? 63 + (i - 70) : 93;
    }
}
