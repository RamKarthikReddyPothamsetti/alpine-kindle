#!/usr/bin/env python3
"""Checks for apps/session.h: received FDs overlapping 0..2, and verified SIGKILL of a timed-out session."""
import os, shutil, signal, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = open(os.path.join(HERE, "..", "session.h")).read()
checks = failed = 0

def check(cond, what):
    global checks, failed
    checks += 1
    if not cond:
        failed += 1
        print("FAIL:", what)

def block(a, b):
    return SRC[SRC.index(a):SRC.index(b, SRC.index(a))]

def func(start):
    i = SRC.index(start)
    j = SRC.index("\n}", i) + 2
    return SRC[i:j]

FD_HARNESS = r'''
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <sys/types.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <unistd.h>
#define SESSION_SHOW 's'
#define SESSION_PATIENCE 10
''' + block("static void session_timeout(", "/* ---- the session") + r'''
int main(void) {
    int sv[2], p[3][2];
    if (socketpair(AF_UNIX, SOCK_STREAM, 0, sv)) return 10;
    for (int i = 0; i < 3; i++) if (pipe(p[i])) return 11;
    if (write(p[0][1], "0", 1) != 1 || write(p[1][1], "1", 1) != 1 || write(p[2][1], "2", 1) != 1) return 12;
    char msg = SESSION_SHOW;
    session_streams c;
    memset(&c, 0, sizeof c);
    int fds[3] = {p[0][0], p[1][0], p[2][0]};
    struct iovec io = {&msg, 1};
    struct msghdr m = {.msg_iov = &io, .msg_iovlen = 1, .msg_control = &c, .msg_controllen = CMSG_SPACE(sizeof fds)};
    c.h.cmsg_len = CMSG_LEN(sizeof fds); c.h.cmsg_level = SOL_SOCKET; c.h.cmsg_type = SCM_RIGHTS;
    memcpy(CMSG_DATA(&c.h), fds, sizeof fds);
    if (sendmsg(sv[0], &m, 0) != 1) return 13;
    pid_t pid = fork();
    if (pid == 0) {
        close(0); close(1); close(2);
        if (session_asked(sv[1]) != 0) _exit(20);
        char a, b, d;
        if (read(0, &a, 1) != 1 || a != '0') _exit(21);
        if (read(1, &b, 1) != 1 || b != '1') _exit(22);
        if (read(2, &d, 1) != 1 || d != '2') _exit(23);
        _exit(0);
    }
    int st = 0;
    waitpid(pid, &st, 0);
    if (!WIFEXITED(st) || WEXITSTATUS(st) != 0) {
        printf("fd status %d\n", WIFEXITED(st) ? WEXITSTATUS(st) : -1);
        return 1;
    }
    return 0;
}
'''

def front_harness():
    same = ""
    if "static int session_same_exe(" in SRC:
        same = func("static int session_same_exe(")
    return r'''
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <sys/types.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <unistd.h>
#define SESSION_SHOW 's'
#define SESSION_PATIENCE 1
static struct sockaddr_un session_at;
''' + block("static void session_timeout(", "/* ---- the session") + same + r'''
static void session_end_outdated(int lock) { (void)lock; }
''' + func("static int session_front(int lock)") + r'''
int main(int argc, char **argv) {
    if (argc < 4) return 4;
    setenv("SESSION_PROC", argv[3], 1);
    int lock = open(argv[1], O_RDWR);
    if (lock < 0) return 5;
    unlink(argv[2]);
    int ls = socket(AF_UNIX, SOCK_STREAM, 0);
    if (ls < 0) return 6;
    session_at.sun_family = AF_UNIX;
    snprintf(session_at.sun_path, sizeof session_at.sun_path, "%s", argv[2]);
    if (bind(ls, (struct sockaddr *)&session_at, sizeof session_at) || listen(ls, 1)) return 7;
    pid_t srv = fork();
    if (srv == 0) {
        int c = accept(ls, 0, 0);
        (void)c;
        usleep(2500000);
        _exit(0);
    }
    usleep(50000);
    int code = session_front(lock);
    close(ls);
    kill(srv, SIGKILL);
    int st = 0;
    waitpid(srv, &st, 0);
    close(lock);
    printf("%d\n", code);
    return 0;
}
'''

def main():
    d = tempfile.mkdtemp(prefix="session-bugs-")
    try:
        fd_src = os.path.join(d, "fd.c")
        open(fd_src, "w").write(FD_HARNESS)
        fd_bin = os.path.join(d, "fd")
        r = subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Wno-unused-function", "-Werror", "-fsanitize=address,undefined", "-o", fd_bin, fd_src],
                           capture_output=True, text=True)
        check(r.returncode == 0, "fd harness compiles: " + (r.stderr or "")[:300])
        if r.returncode == 0:
            p = subprocess.run([fd_bin], capture_output=True, text=True, timeout=10)
            check(p.returncode == 0, "session_asked keeps streams when received FDs land on 0..2: rc=%s %s" % (p.returncode, p.stdout.strip()))

        front_src = os.path.join(d, "front.c")
        open(front_src, "w").write(front_harness())
        front_bin = os.path.join(d, "front")
        r = subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Wno-unused-function", "-Werror", "-fsanitize=address,undefined", "-o", front_bin, front_src],
                           capture_output=True, text=True)
        check(r.returncode == 0, "front harness compiles: " + (r.stderr or "")[:300])
        if r.returncode == 0:
            scenarios = [
                ("unrelated pid is not killed", "/fake/other-bin", False),
                ("same executable is killed", "/fake/self-bin", True),
                ("deleted same executable is killed", "/fake/self-bin (deleted)", True),
            ]
            for what, target, should_die in scenarios:
                dummy = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
                try:
                    time.sleep(0.15)
                    proc = os.path.join(d, "proc")
                    shutil.rmtree(proc, ignore_errors=True)
                    os.makedirs(os.path.join(proc, str(dummy.pid)))
                    os.makedirs(os.path.join(proc, "self"))
                    os.symlink("/fake/self-bin", os.path.join(proc, "self", "exe"))
                    os.symlink(target, os.path.join(proc, str(dummy.pid), "exe"))
                    lock = os.path.join(d, "term.lock")
                    open(lock, "w").write(str(dummy.pid) + "\n")
                    sock = os.path.join(d, "term.sock")
                    p = subprocess.run([front_bin, lock, sock, proc], capture_output=True, text=True, timeout=8)
                    died = dummy.poll() is not None
                    if not should_die:
                        check(p.returncode == 0 and not died,
                              "%s (rc=%s alive=%s)" % (what, p.returncode, not died))
                    else:
                        if not died:
                            try:
                                dummy.wait(timeout=1.0)
                            except subprocess.TimeoutExpired:
                                pass
                        died = dummy.poll() is not None
                        check(p.returncode == 0 and died, "%s (rc=%s died=%s)" % (what, p.returncode, died))
                finally:
                    if dummy.poll() is None:
                        dummy.kill()
                    dummy.wait()
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("%d checks, %d failed" % (checks, failed))
    return 1 if failed else 0

if __name__ == "__main__":
    sys.exit(main())
