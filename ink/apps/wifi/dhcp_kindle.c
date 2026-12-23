/* dhcp_kindle.c: the address client of the Kindle (own-init starts it for wlan0) answers two signals: USR2 gives the address up, USR1 asks again.
 * Only a process that is called udhcpc is ever signalled: a pid file can be old. */
#include "wpa.h"
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

void dhcp_again(int other) {
    char name[32] = "", path[48];
    int pid = 0;
    FILE *f = fopen("/run/udhcpc.wlan0.pid", "r");
    if (!f) return;
    if (fscanf(f, "%d", &pid) != 1) pid = 0;
    fclose(f);
    if (pid <= 1) return;
    snprintf(path, sizeof path, "/proc/%d/comm", pid);
    if (!(f = fopen(path, "r"))) return;
    if (fgets(name, sizeof name, f) && !strcmp(name, "udhcpc\n")) {
        if (other) kill(pid, SIGUSR2), usleep(200000); /* only a renewal would keep the old network's address */
        kill(pid, SIGUSR1);
    }
    fclose(f);
}
