/* world.h: what a shell is doing, as the system tells it. */
#ifndef TERMINAL_WORLD_H
#define TERMINAL_WORLD_H
#include <stddef.h>
#include <sys/types.h>
int  world_program(pid_t group, char *name, size_t room);  /* the name of the program that leads this group; 0: it has gone */
void world_folder(pid_t, char *path, size_t room);         /* where it stands; "" unknown */
#endif
