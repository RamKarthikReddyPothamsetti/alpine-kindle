/* egl.c: WebKit does not start without the library that would draw with a graphics chip (EGL), although it never uses it here. The real one and what it loads are 170 MB. This one says
 * that there is such a thing, and that it can do nothing. image.py adds an empty function for every other name that is asked for. */
#include <string.h>
typedef void *P;
P eglGetDisplay(P native) { (void)native; return (P)1; }
P eglGetPlatformDisplay(unsigned kind, P native, const long *how) { (void)kind, (void)native, (void)how; return (P)1; }
P eglGetPlatformDisplayEXT(unsigned kind, P native, const int *how) { (void)kind, (void)native, (void)how; return (P)1; }
unsigned eglInitialize(P d, int *major, int *minor) { (void)d; if (major) *major = 1; if (minor) *minor = 5; return 1; }
unsigned eglTerminate(P d) { (void)d; return 1; }
unsigned eglBindAPI(unsigned api) { (void)api; return 1; }
int eglGetError(void) { return 0x3000; }
const char *eglQueryString(P d, int what) {
    if (what == 0x3055) return d ? "" : "EGL_EXT_platform_base EGL_MESA_platform_surfaceless EGL_KHR_platform_surfaceless";
    return what == 0x3054 ? "1.5" : what == 0x308d ? "OpenGL_ES" : "none";
}
P eglGetProcAddress(const char *name) { return !strcmp(name, "eglGetPlatformDisplayEXT") ? (P)eglGetPlatformDisplayEXT : !strcmp(name, "eglGetPlatformDisplay") ? (P)eglGetPlatformDisplay : 0; }
