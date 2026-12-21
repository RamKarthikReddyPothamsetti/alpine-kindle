Verdict: Do not ship — seven certain bugs include live-screen corruption after sleep, broken two-finger touch, clobbered poll errno, and a sim-term hang.

1. HIGH (CERTAIN) apps/inkshell.h:118-136, desk/shell.h:481,536: Stale sh_armed draws panel buttons over the app after wake.
Input: Panel open; tap Restart (600,430) or Power off (900,430); within 5 s press power in an app calling sleep_now() (e.g. sim-probe) and wake.
Failure: sh_sleep() clears sh_up, sh_sliding, and sh_swipe_from (desk/shell.h:481) but leaves sh_armed set. After wake, sh_host_sleep(0) restores the app with sh_up==0. On the next ink_poll() after 5 s, sh_tick() calls sh_arm(0,0), painting the panel buttons onto sh_fb (real rows 366..495) and refreshing them over the live app.
Fix: Set sh_armed=0 in sh_host_sleep(0) (apps/inkshell.h:133); report desk/shell.h:481 and 536 (missing sh_up&&) per SPEC.md section 1.

2. HIGH (CERTAIN) apps/inkshell.h:203,242-264: Two-finger touches corrupt state; dropped lifts break recovery.
Input: (a) Hold slot 0 at (900,20), touch slot 1 at (400,600). (b) Panel open; hold slider (200,180) on slot 0, tap Close (900,800) on slot 1.
Failure: ABS_MT_SLOT is ignored and TRACKING_ID>=0 is skipped when t_down==1, so slot 1 overwrites t_x/t_y. In (a), ink_reach becomes 600 and opens the panel without a swipe; in (b), brightness jumps to 4095 (saved) and slot 1's lift kills slot 0 while swallowing Close. A dropped lift on slot 0 (SYN_DROPPED) leaves t_down==1, making sh_new_finger() at line 203 unreachable.
Fix: Track ABS_MT_SLOT in static int ink_slot; ignore ABS_MT_POSITION_X/Y and ABS_MT_TRACKING_ID when ink_slot!=0. On slot 0, let TRACKING_ID>=0 set ink_new=1, t_moved=1 even if t_down==1.

3. MEDIUM-HIGH (CERTAIN) apps/sim/fake.c:216-237: sim_poll hangs when timeout 0 meets S_DUMP, S_KEYS, or S_END.
Input: Run out/sim-term with "out hello" (or "out hello" then "dump a.pgm", no wait).
Failure: S_OUT wakes term.c:457 while S_END sits at t==sim_now. After reading master, term.c:487 calls input_wait(0) -> sim_poll(p,2,0). sim_run skips S_END because !waiting, sim_ready is 0, and next==end==sim_now — infinite loop.
Fix: At apps/sim/fake.c:232, change "if (r) return r;" to "if (r || timeout == 0) return r;".

4. MEDIUM (CERTAIN) apps/inkshell.h:161-163: ink_poll clobbers errno across sh_tick().
Input: SIGCHLD interrupts ink_sys_poll() (r==-1, errno==EINTR) once sh_dev_steady_ms()>=sh_next_bar.
Failure: sh_tick() reads down wlan0/usb0 carrier files in sh_dev_status(), failing with EINVAL/ENOENT and overwriting errno before ink_poll returns -1 (violates SPEC.md section 4).
Fix: Save int err=errno; after ink_sys_poll(); if r<0 restore errno=err; before returning.

5. MEDIUM (CERTAIN) apps/eink.patch, third_party/inkwell-1.2.0/src/ui/eink.h:367: input_drain() clears t_down while panel is open, aborting slider drags.
Input: Panel open; land on slider (200,180) and hold while an app calls input_drain(), then drag to (800,180) and (950,180).
Failure: ink_touch(1) sets sh_sliding=1 (SPEC.md 5d), then input_drain() zeroes t_down. The next ink_touch(0) calls ink_finger(0,0), stepping to 800, clearing sh_sliding, and later skipping touch_save() at lift.
Fix: In apps/eink.patch, clear t_down=0 in input_drain() only when !ink_on || !sh_panel_up().

6. LOW (CERTAIN) apps/inkshell.h:249-259: Fast panel Sleep tap drops touch_save().
Input: Panel open; down 400 430 and up in one read().
Failure: ink_land() runs sh_sleep() -> input_drain() while up sits in ev[], clearing t_down; ink_epoch!=epoch then returns without saving /run/own/touch.
Fix: Before returning on ink_epoch!=epoch, call touch_save() if TRACKING_ID -1 follows in ev[].

7. LOW (CERTAIN) apps/eink.patch:15: Object-like "#define poll ink_poll" breaks non-call identifiers named poll.
Input: Code after eink.h declaring "int poll;" or "s.poll".
Fix: Use "#define poll(p,n,t) ink_poll((p),(n),(t))".

Solid: The 40-row fb/H shift, refresh clipping before +40, ink_keep/ink_put_back bounds, single-finger panel open/close routing, and fallback on missing files, OOM, or small screens are clean.

Unsure about: (1) apps/inkshell.h:84 and SPEC.md:37 use "i+j < corner[j]" on {5,3,2,1,1}, leaving j=2..4 dead (5x2 sliver vs symmetric 5-3-2-1-1); unread design/retro/ui.js prevents verifying against desk/ref.sh. (2) Interaction with unread term-small/*.patch and sim-probe.c/sim-term.c. (3) Whether Zig's arm-linux-musleabihf linux/input.h matches PW3 Linux 3.0's 16-byte struct input_event for input_event_sec/usec.
