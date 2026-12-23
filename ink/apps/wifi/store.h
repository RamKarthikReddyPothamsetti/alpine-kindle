/* store.h: files of his that must not be half written: a new file beside the old one, fsync, rename, fsync of the folder. Any failure leaves the old file. */
#ifndef WIFI_STORE_H
#define WIFI_STORE_H
#include <stddef.h>
int store_write(const char *path, const void *data, size_t n, int mode); /* 1 good */
#endif
