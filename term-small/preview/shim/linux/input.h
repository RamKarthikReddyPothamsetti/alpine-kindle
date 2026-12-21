/* Mac preview only: the Linux input names eink.h uses. Never called. */
#pragma once
#include <sys/time.h>
struct input_event { struct timeval time; unsigned short type, code; int value; };
struct input_absinfo { int value, minimum, maximum, fuzz, flat, resolution; };
#define EV_SYN 0x00
#define EV_KEY 0x01
#define EV_ABS 0x03
#define SYN_REPORT 0
#define KEY_POWER 116
#define ABS_MT_POSITION_X 0x35
#define ABS_MT_POSITION_Y 0x36
#define ABS_MT_TRACKING_ID 0x39
#define EVIOCGNAME(len) (0x80004506u | ((unsigned)(len) << 16))
#define EVIOCGABS(abs) (0x80184540u + (abs))
