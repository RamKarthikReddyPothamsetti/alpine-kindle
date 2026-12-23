/* How long the rules take on the Kindle: a scan of 40 networks, the saved list, the hash of a login. Computes and prints; touches nothing. */
#include "../rules.h"
#include <stdio.h>
#include <string.h>
#include <time.h>

static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
int main(void) {
    static char scan[16384], list[4096];
    static seen n[SEEN_MOST];
    static known k[KNOWN_MOST];
    char hex[33];
    int len = snprintf(scan, sizeof scan, "bssid / frequency / signal level / flags / ssid\n");
    for (int i = 0; i < 40; i++) len += snprintf(scan + len, sizeof scan - (size_t)len, "02:00:00:00:00:%02x\t2412\t-%d\t[WPA2-PSK-CCMP][ESS]\tNetwork number %d\n", i, 40 + i, i % 30);
    len = snprintf(list, sizeof list, "network id / ssid / bssid / flags\n");
    for (int i = 0; i < 20; i++) len += snprintf(list + len, sizeof list - (size_t)len, "%d\tSaved %d\tany\t\n", i, i);
    int got = 0, rounds = 200;
    double t0 = now();
    for (int i = 0; i < rounds; i++) got = seen_parse(scan, n, SEEN_MOST);
    double t1 = now();
    for (int i = 0; i < rounds; i++) got += known_parse(list, k, KNOWN_MOST);
    double t2 = now();
    for (int i = 0; i < rounds; i++) got += nt_hash("a password of normal length", hex);
    double t3 = now();
    printf("scan of 40 networks: %.3f ms, saved list of 20: %.3f ms, login hash: %.3f ms (%d)\n", (t1 - t0) / rounds, (t2 - t1) / rounds, (t3 - t2) / rounds, got);
    return 0;
}
