/* air.c: stands in for wifi/wpa.c, for the check of the turned page: made-up networks without a socket. What he joins or forgets here changes nothing; test_wifi.py has the pretend
 * wpa_supplicant that does. */
#include "../wifi/wpa.h"
#include <stdio.h>
#include <string.h>

int wpa_open(wpa *w, const char *server, const char *dir) { (void)server, (void)dir, memset(w, 0, sizeof *w), w->fd = -1; return 0; }
void wpa_close(wpa *w) { (void)w; }
int wpa_ask(wpa *w, const char *cmd, char *reply, size_t room, int ms) {
    int n = 0;
    (void)w, (void)ms, reply[0] = 0;
    if (!strcmp(cmd, "STATUS") && !remove("mute")) return -1; /* the test wants one answer to be missing */
    if (!strcmp(cmd, "STATUS")) n = snprintf(reply, room, "bssid=02:00:00:00:00:01\nssid=Home\nid=0\nwpa_state=COMPLETED\nip_address=10.0.0.7\n");
    else if (!strcmp(cmd, "LIST_NETWORKS")) n = snprintf(reply, room, "network id / ssid / bssid / flags\n0\tHome\tany\t[CURRENT]\n1\tLibrary\tany\t\n");
    else if (!strcmp(cmd, "SCAN_RESULTS")) {
        static const char *const name[] = {"Home", "Library", "Cafe", "Campus", "A network with a very long name", "Garden", "Workshop", "Station", "Hall", "Roof"};
        n = snprintf(reply, room, "bssid / frequency / signal level / flags / ssid\n");
        for (int i = 0; i < 10; i++) n += snprintf(reply + n, room - (size_t)n, "02:00:00:00:01:%02x\t2412\t%d\t%s\t%s\n", i, -40 - 5 * i, i == 3 ? "[WPA2-EAP-CCMP][ESS]" : i == 5 ? "[ESS]" : "[WPA2-PSK-CCMP][ESS]", name[i]);
    } else n = snprintf(reply, room, strcmp(cmd, "ADD_NETWORK") ? "OK\n" : "2\n");
    return n;
}
int wpa_ok(wpa *w, const char *cmd) { (void)w, (void)cmd; return 1; }
int wpa_set(wpa *w, int id, const char *key, const char *value, int quoted) { (void)w, (void)id, (void)key, (void)value, (void)quoted; return 1; }
