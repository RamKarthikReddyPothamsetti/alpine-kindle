#!/bin/sh
# Builds the Mac stand-ins once, then runs every suite at the same time, each into its own log, and prints one line per
# suite: its last line, exit code and seconds. What failed runs a second time alone. Ends with 1 if one failed again. Touches nothing on the Kindle.
#   apps/tests/run_all.sh            tests this project
#   apps/tests/run_all.sh FOLDER     the same tests against another copy of the code, for example work/keys
#   GROUP=shell or GROUP=apps before it: only gestures, Terminal and Desk, or only the other apps. Before an install: everything.
# The code (apps/ and desk/) is copied to a temporary folder first and built there: all suites test the same state, even
# when somebody edits or builds at the same time, and nothing in the project is written but new design references in
# apps/tests/ref/. The suites share no file: each has its own work folder (ALPINE_WORK). The logs stay; the rest of the
# temporary folder stays only when something failed.
TESTS=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$TESTS/../.." && pwd)
CODE=$(cd "${1:-$ROOT}" && pwd) || exit 2
[ -f "$CODE/apps/build.sh" ] && [ -f "$CODE/desk/desk.c" ] || { echo "run_all.sh: no apps/build.sh and desk/desk.c in $CODE" >&2; exit 2; }
TMP=${TMPDIR:-/tmp}
RUN=$(mktemp -d "${TMP%/}/alpine-all.XXXXXX") || exit 2
LOGS="$RUN/logs"
mkdir -p "$LOGS" "$RUN/code"
trap 'trap - INT TERM; kill 0' INT TERM

# 1. One frozen copy. The tests themselves always come from this project.
(cd "$CODE" && tar -cf - --exclude 'apps/out' --exclude 'apps/build' --exclude 'apps/tests' --exclude 'desk/ref' \
    --exclude '*.dSYM' --exclude '__pycache__' apps desk) | tar -xf - -C "$RUN/code" || exit 2
for d in design third_party tools term-small ink; do ln -s "$CODE/$d" "$RUN/code/$d"; done
cp "$ROOT/desk/test_logic.c" "$ROOT/desk/test_v2.c" "$RUN/code/desk/"
# A second copy of apps/ for the key height that is on the Kindle (its build needs a build/ folder of its own).
mkdir "$RUN/code88" && cp -R "$RUN/code/apps" "$RUN/code88/apps" || exit 2
for d in desk design third_party tools term-small ink; do ln -s "$RUN/code/$d" "$RUN/code88/$d"; done
export CODE_ROOT="$RUN/code" SIM_DIR="$RUN/code/apps/out" VIDEO_SIM="$RUN/code/apps/out/sim-video" DESK_SIM="$RUN/desk-sim" PYTHONDONTWRITEBYTECODE=1

# job NAME COMMAND...: runs the command in the background; its output goes to NAME.log, its result to NAME.res.
NAMES=""
job() {
    name=$1
    shift
    NAMES="$NAMES $name"
    printf '%q ' "$@" > "$LOGS/$name.cmd"
    (
        t0=$(date +%s)
        ALPINE_WORK="$RUN/work/$name" "$@" > "$LOGS/$name.log" 2>&1
        code=$?
        echo "$code" > "$LOGS/$name.code"
        printf '%-4s %-18s %s  (exit %s, %s s)\n' "$([ $code = 0 ] && echo ok || echo FAIL)" "$name" \
            "$(grep -v '^[[:space:]]*$' "$LOGS/$name.log" | tail -1 | cut -c1-120)" "$code" "$(($(date +%s) - t0))" > "$LOGS/$name.res"
    ) &
}
good() { [ "$(cat "$LOGS/$1.code" 2>/dev/null)" = 0 ]; }

# 2. The programs, once, at the same time.
c_test() { cc -fsanitize=address,undefined -Wall -Wextra -Wno-unused-function -o "$RUN/$1" "$RUN/code/desk/$1.c" && echo built; }
build_apps() { "$RUN/code/apps/build.sh" sim; }
build_apps88() { KEY_H=96 "$RUN/code88/apps/build.sh" sim; }
build_desk() { python3 "$TESTS/common.py" build-desk "$DESK_SIM" && echo built; }
job build-apps build_apps
job build-apps88 build_apps88
job build-desk build_desk
in_group() { [ -z "$GROUP" ] || [ "$GROUP" = "$1" ]; }
in_group apps && for n in books sketch settings notes files wifi web video more ai; do job "build-$n" "$RUN/code/apps/build.sh" simapp "$n"; done
job build-test_logic c_test test_logic
job build-test_v2c c_test test_v2
in_group shell && job panel sh -c 'cc -std=c11 -fsanitize=address,undefined -I "$0" -o "$1" "$2" && "$1"' "$RUN/code/desk" "$RUN/panel_test" "$TESTS/panel_test.c"
wait
# 3. The design references that are missing (Chrome; normally none), before the suites need them.
for t in "$TESTS/test_shell.py" "$TESTS/test_gestures.py" "$ROOT/desk/test_v2.py"; do python3 "$t" --refs; done

# 4. Every suite at the same time. --part K/N: the same checks, dealt out over N runs side by side.
if good build-files; then job files python3 "$TESTS/test_files.py"; fi
if good build-notes; then job notes python3 "$TESTS/test_notes.py"; fi
[ -f "$RUN/code/apps/selftest_list.py" ] && good build-files && job selftest_list python3 "$RUN/code/apps/selftest_list.py"
if good build-apps && in_group shell; then
    job shell python3 "$TESTS/test_shell.py"
    job glance python3 "$TESTS/test_glance.py"
    for k in 1 2 3 4; do
        job "space-$k" python3 "$TESTS/test_space.py" --part "$k/4"
    done
    for k in 1 2 3 4 5 6 7; do job "gestures-$k" python3 "$TESTS/test_gestures.py" --part "$k/7"; done
    # The self-tests of those who wrote the code.
    job selftest_review python3 "$RUN/code/apps/selftest_review.py" --no-build
    [ -f "$RUN/code/apps/selftest_keys.py" ] && job selftest_keys python3 "$RUN/code/apps/selftest_keys.py"
    [ -f "$RUN/code/apps/selftest_session.py" ] && job selftest_session python3 "$RUN/code/apps/selftest_session.py"
    [ -f "$RUN/code/apps/sim/selftest_1a.py" ] && job selftest_1a python3 "$RUN/code/apps/sim/selftest_1a.py" --no-build
    job session_old python3 "$TESTS/test_session_old.py"
    job session_bugs python3 "$TESTS/test_session_bugs.py"
fi
# The apps of SPEC-1B: Books, Sketch, Settings.
# The older Books suites were written for a bar that always stands (rows 0..39): INK_BAR_STAYS=1 keeps that geometry (inkshell.h); test_books_bar.py tests the hidden bar.
if good build-books; then
    for k in 1 2 3; do job "books-$k" env INK_BAR_STAYS=1 python3 "$TESTS/test_books.py" --part "$k/3"; done
    job books-new env INK_BAR_STAYS=1 python3 "$TESTS/test_books_new.py"
    job books-tremble env INK_BAR_STAYS=1 python3 "$TESTS/test_books_tremble.py"
    for k in 1 2 3; do job "books-blackbox-$k" env INK_BAR_STAYS=1 python3 "$TESTS/test_books_blackbox.py" --part "$k/3"; done
    job books-bar python3 "$TESTS/test_books_bar.py"
fi
if in_group apps && good build-notes && good build-web && good build-files; then
    job suggest python3 "$TESTS/test_suggest.py"
    job slides python3 "$TESTS/test_slides.py"
    job bar-hide python3 "$TESTS/test_bar_hide.py"
fi
if in_group apps && good build-apps && good build-more && good build-video; then job dark python3 "$TESTS/test_dark.py"; fi
if in_group apps && good build-ai; then
    job ai python3 "$TESTS/test_ai_app.py"
    job ai-blackbox python3 "$TESTS/test_ai_blackbox.py" "$RUN/code/apps/out/sim-ai"
    job ai-mac env LANG=en_US.UTF-8 python3 "$ROOT/companion/test_ai.py"
    job ai-mac-blackbox env LANG=en_US.UTF-8 python3 "$ROOT/companion/test_ai_blackbox.py" "$ROOT/companion"
fi
if good build-sketch; then job sketch python3 "$TESTS/test_sketch.py"; fi
if good build-settings; then job settings python3 "$TESTS/test_settings.py"; fi
if good build-video && in_group apps; then
    job video_whole python3 "$TESTS/test_video_whole.py"
    job video_list python3 "$TESTS/test_video_list.py"
    for k in 1 2; do job "video_app-$k" python3 "$TESTS/test_video_app.py" --part "$k/2"; done
fi
if good build-apps88 && in_group shell; then
    for k in 1 2 3; do
        job "space96-$k" env KEY_H=96 SIM_DIR="$RUN/code88/apps/out" python3 "$TESTS/test_space.py" --part "$k/3" k1 k2 k3 h4 k5 t1a t1d t1h t2
    done
fi
if good build-apps88 && in_group shell; then  # the Mac's keyboard on the Kindle (apps/SPEC-mackeys.md)
    job term-keys env KEY_H=96 SIM_DIR="$RUN/code88/apps/out" python3 "$TESTS/test_term_keys.py"
    job realkeys sh "$TESTS/test_realkeys.sh"
    job mackeys python3 "$ROOT/companion/test_keys.py"
fi
if good build-apps && in_group shell; then  # the Mac's mouse and the keys in every app (apps/SPEC-mackeys.md section 3)
    job kmouse python3 "$TESTS/test_kmouse.py"
    mkdir -p "$RUN/rkm-tmp"
    job editkeys sh -c 'cc -std=c11 -Wall -Wextra -Werror -Wno-unused-function -fsanitize=address,undefined -DRK_TEST_CLOCK -o "$1/ekt" "$0" && "$1/ekt"' "$TESTS/editkeys_test.c" "$RUN"
    job undo sh -c 'cc -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined -o "$1/undot" "$0" && "$1/undot"' "$TESTS/undo_test.c" "$RUN"
    job term-edit python3 "$TESTS/test_term_edit.py"
    job realkeys-mouse sh -c 'cc -std=c11 -Wall -Wextra -Wno-unused-function -fsanitize=address,undefined -o "$1/rkm" "$0" && RK_TMP="$1/rkm-tmp" "$1/rkm"' "$TESTS/realkeys_mouse_test.c" "$RUN"
fi
good build-desk && in_group shell && job desk-mouse python3 "$ROOT/desk/test_mouse.py"
if in_group apps && good build-web; then job webkeys env PYTHONPATH="$TESTS" SIM_PIPE=1 python3 "$RUN/code/apps/web/selftest_webkeys.py"; fi
if in_group apps && good build-notes; then job notekeys env PYTHONPATH="$TESTS" SIM_PIPE=1 python3 "$RUN/code/apps/ports/selftest_notekeys.py"; fi
if in_group shell; then  # the repairs of 21 Dec 2026: saving settings, the line above the keys
    mkdir -p "$RUN/save-1" "$RUN/save-2"
    for t in light dark; do job "save-$t" sh -c 'cc -std=gnu11 -Wall -Wextra -Wno-unused-function -I "$2" -o "$1/save-$3.exe" "$0" && "$1/save-$3.exe" "$1/save-$4"' "$ROOT/desk/test_${t}_save.c" "$RUN" "$ROOT/desk" "$t" "$([ $t = light ] && echo 1 || echo 2)"; done
    job kbd-line sh -c 'cc -std=gnu11 -Wall -Wextra -Wno-unused-function -I "$2/apps" -I "$2/apps/tests" -o "$1/kbdl" "$0" && "$1/kbdl"' "$TESTS/test_kbd_line.c" "$RUN" "$ROOT"
fi
if good build-apps && in_group shell; then
    job gest-drag env INK_BAR_STAYS=1 python3 "$TESTS/test_gest_drag.py"
    job peek-scroll python3 "$TESTS/test_peek_scroll.py"
fi
if good build-apps && in_group apps; then
    for t in notes sketch settings; do good "build-$t" && job "selftest_$t" python3 "$RUN/code/apps/ports/selftest_$t.py" --no-build; done
    good build-more && job selftest_more env PYTHONPATH="$TESTS" python3 "$RUN/code/apps/more/selftest_more.py"
fi
if good build-desk && in_group shell; then
    for t in settle_jump arm_jump two_restart; do job "desk-$t" python3 "$ROOT/desk/test_$t.py"; done
    job desk-v2 python3 "$ROOT/desk/test_v2.py"
    job desk-sim_test python3 "$ROOT/desk/sim_test.py"
    job desk-house_rules python3 "$ROOT/desk/test_house_rules.py"
fi
if good build-test_logic; then job desk-test_logic "$RUN/test_logic"; fi
if good build-test_v2c; then job desk-test_v2c "$RUN/test_v2"; fi
wait
# The Wi-Fi app waits for real helper programs: on a busy Mac they answer too late, so these run after the rest.
if good build-wifi; then
    job wifi python3 "$TESTS/test_wifi.py"
    job selftest_wifi python3 "$RUN/code/apps/ports/selftest_wifi.py"
    if good build-apps && good build-notes && good build-files && good build-web && good build-wifi; then job typing python3 "$TESTS/test_typing.py"; fi
    if good build-apps && good build-notes && good build-files && good build-web && good build-wifi; then job typing-words env TYPING_WORDS=1 python3 "$TESTS/test_typing.py"; fi
    wait
fi

# 5. What failed once more, each suite alone: many wait for times that a busy Mac does not keep. The line says so, the first log stays.
for n in $NAMES; do
    case $n in build-*) continue ;; esac
    good "$n" && continue
    echo "once more, alone: $n"
    mv "$LOGS/$n.log" "$LOGS/$n.first.log"
    rm -rf "$RUN/work/$n"
    name=$n
    eval "job $n $(cat "$LOGS/$n.cmd")"
    NAMES=${NAMES% *}
    wait
    sed -i '' 's/$/  second try, alone/' "$LOGS/$name.res"
done

# 6. One line per suite.
bad=0
for n in $NAMES; do
    case $n in build-*) good "$n" && continue ;; esac # a build shows only when it failed: its suites did not run
    cat "$LOGS/$n.res"
    good "$n" || bad=$((bad + 1))
done
rm -f "$LOGS"/*.code "$LOGS"/*.res "$LOGS"/*.cmd
if [ $bad = 0 ]; then
    rm -rf "$RUN/code" "$RUN/code88" "$RUN/work" "$RUN/desk-sim"* "$RUN/test_logic"* "$RUN/test_v2"*
    echo "all suites passed; logs: $LOGS"
    exit 0
fi
echo "$bad failed; logs: $LOGS (scripts, outputs and dumps of the failed suites: $RUN/work)"
exit 1
