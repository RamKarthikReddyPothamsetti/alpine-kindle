/* Mac stand-in only: the Linux input names eink.h and inkshell.h use. Same records as the Kindle's kernel sends,
 * with a Mac timeval (the stand-in makes and reads them both, so the size does not matter). */
#pragma once
#include <sys/time.h>
struct input_event { struct timeval time; unsigned short type, code; int value; };
#define input_event_sec time.tv_sec
#define input_event_usec time.tv_usec
struct input_absinfo { int value, minimum, maximum, fuzz, flat, resolution; };
#define EV_SYN 0x00
#define EV_KEY 0x01
#define EV_ABS 0x03
#define SYN_REPORT 0
#define KEY_POWER 116
#define KEY_MAX 0x2ff
#define SYN_DROPPED 3
#define ABS_MT_SLOT 0x2f
#define ABS_MT_POSITION_X 0x35
#define ABS_MT_POSITION_Y 0x36
#define ABS_MT_TRACKING_ID 0x39
#define EVIOCGNAME(len) (0x80004506u | ((unsigned)(len) << 16))
#define EVIOCGKEY(len) (0x80004518u | ((unsigned)(len) << 16))
#define EVIOCGABS(abs) (0x80184540u + (abs))
