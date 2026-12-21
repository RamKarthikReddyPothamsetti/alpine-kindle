/* Mac stand-in only: the Linux frame-buffer names eink.h uses. The stand-in answers the ioctls. */
#pragma once
struct fb_var_screeninfo { unsigned xres, yres, xres_virtual, yres_virtual, xoffset, yoffset, bits_per_pixel; };
struct fb_fix_screeninfo { unsigned smem_len, line_length; };
#define FBIOGET_VSCREENINFO 0x4600
#define FBIOGET_FSCREENINFO 0x4602
