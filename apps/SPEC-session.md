# The Terminal's session survives leaving (his decision, 20 Dec 2026: "Should the Terminal keep running when you go Home?" "yes")
Now: leaving the Terminal hangs up its shell. New: leaving only hides it. Opening the Terminal again shows the same session, as he left it.

## 1. What he sees
- Every way back to Desk keeps the session: the Home swipe, a tap on "Alpine", the back arrow, the power button where it leaves the app.
- Opening the Terminal again: the same screen, scrollback, cursor, modes (alternate screen, application cursor keys), keys open or closed as they were, and what the
  program printed meanwhile. The first picture is as fast as now (no worse than 100 ms more until the first refresh starts).
- The session ends when its shell ends (exit, Ctrl-D): as now "[the shell has exited, press enter for a new one]"; leaving then ends everything, and the next start is
  fresh. It also ends with Restart and Power off.
- While hidden: nothing of it touches the screen, the touch panel, the power button, the light, the idle timer or the sleep. Its program runs on, and its output is
  read all the time, so that the program never blocks.
- One session. If the Terminal is started twice (a second start while one shows), the second start ends at once with 0 and changes nothing.

## 2. How
- `term` started by Desk is a small front process; the session process (its own session id, no controlling terminal of the launcher) does what the Terminal does now.
  The front waits and ends with the code that the session gives it: 0, 10, 11, 12 or 13, exactly as now. Desk and Inkwell's home need no change.
- They meet on a Unix socket in /run (RAM, folder mode 0700): /run/alpine/term.sock; SIM and tests may move it by an environment variable.
  A stale socket (nobody answers) is replaced. Nothing but "show" and the exit code goes over it, and no input of his is written to any file or log.
- Hiding happens where the app would end (inkshell.h: Go Home, the host's leave codes; term.c: back arrow, power). 11 and 12 are real ends: code first, then the end. Hiding
  behaves like a sleep inside the input code (ink_epoch): the rest of that read is dropped, no finger counts as down, nothing pressed, no repeat of "del", no open sheet.
- Hidden: the frame buffer, touch and power devices are closed. Shown again: they are opened, the bar is drawn with the present time, a full redraw with one GC16 flash.
- If the session process dies, the front ends with 0 and the screen goes back to Desk. If the front dies (killed), the session hides itself within a second.
- If anything of this cannot be set up (no /run, no memory), the Terminal works as it does today.
- The environment of the shell, its working folder and its start are as now.

## 3. Where
apps/session.patch, applied only for `term` after space.patch (build.sh), a small header apps/session.h, and hooks in apps/inkshell.h that do nothing for other apps
(Notes could use them later). Memory while hidden: measure it and say it; free what is easy to free.
