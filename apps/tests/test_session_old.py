"""apps/session.h, session_outdated(): when may a new front end the session that is there? Self-written (20 Dec 2026). On the Mac with a pretend /proc."""
import os, re, subprocess, sys, tempfile
here = os.path.dirname(os.path.abspath(__file__)); src = open(os.path.join(here, "..", "session.h")).read()
f = src[src.index("static int session_outdated("):src.index("static void session_end_outdated(")]
bad = n = 0
with tempfile.TemporaryDirectory() as d:
    open(d + "/t.c", "w").write("#include <dirent.h>\n#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\n#include <unistd.h>\n" + f + "int main(int c, char **v) { (void)c; printf(\"%d\", session_outdated(atoi(v[1]))); }\n")
    subprocess.run([os.environ.get("CC", "cc"), "-g", "-fsanitize=address,undefined", "-Wall", "-o", d + "/t", d + "/t.c"], check=True)
    def case(what, want, exe, people, mine="/root/apps/term"):
        global bad, n
        with tempfile.TemporaryDirectory() as p:
            os.mkdir(p + "/self"); os.symlink(mine, p + "/self/exe")
            for pid, (name, parent) in people.items(): os.mkdir("%s/%d" % (p, pid)); open("%s/%d/stat" % (p, pid), "w").write("%d (%s) S %d 1 1 0\n" % (pid, name, parent))
            if exe: os.makedirs(p + "/700", exist_ok=True); os.symlink(exe, p + "/700/exe")
            got = subprocess.run([d + "/t", "700"], env={**os.environ, "SESSION_PROC": p}, capture_output=True, text=True); n += 1
            if got.stdout != str(want) or got.stderr: bad += 1; print("FAILED:", what, got.stdout, got.stderr[:300])
    old, idle = "/root/apps/term (deleted)", {700: ("term", 1), 701: ("sh", 700), 5: ("init", 1)}
    case("old program, idle shell", 1, old, idle)
    case("the same program", 0, "/root/apps/term", idle)
    case("old, but a program runs in the shell", 0, old, {**idle, 702: ("sleep", 701)})
    case("a program with brackets in its name", 0, old, {**idle, 702: ("a) S 9 (b", 701)})
    case("old, its shell has ended", 1, old, {700: ("term", 1)})
    case("the number belongs to another program now", 0, "/root/apps/more (deleted)", idle)
    case("no such process", 0, None, {5: ("init", 1)})
    case("a child of somebody else", 1, old, {**idle, 800: ("sh", 5), 801: ("top", 800)})
    case("two shells, one busy", 0, old, {**idle, 703: ("sh", 700), 704: ("top", 703)})
print("%d checks, %d failed" % (n, bad)); sys.exit(bad > 0)
