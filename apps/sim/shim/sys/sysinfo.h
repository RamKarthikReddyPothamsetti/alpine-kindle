/* Mac stand-in only: Linux <sys/sysinfo.h> for settings.c. */
#pragma once

struct sysinfo {
    long uptime;
    unsigned long loads[3];
    unsigned long totalram;
    unsigned long freeram;
    unsigned long sharedram;
    unsigned long bufferram;
    unsigned long totalswap;
    unsigned long freeswap;
    unsigned short procs;
    unsigned long totalhigh;
    unsigned long freehigh;
    unsigned int mem_unit;
};

static int sysinfo(struct sysinfo *si) {
    memset(si, 0, sizeof *si);
    si->uptime = 3 * 3600 + 42 * 60;
    si->totalram = 512UL << 20;
    si->freeram = 320UL << 20;
    si->bufferram = 48UL << 20;
    si->mem_unit = 1;
    si->procs = 42;
    return 0;
}
