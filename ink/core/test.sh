#!/bin/sh
# Builds everything on the Mac, runs all tests, then breaks copies of the code to prove that the tests notice. Last line: "N checks, M failed".
cd "$(dirname "$0")" || exit 2
. ../turns.sh
T=$(mktemp -d) && trap 'rm -rf "$T"' EXIT
sh build.sh mac "$T/bin" || { echo "1 checks, 1 failed"; exit 1; }
"$T/bin/roll_test" > "$T/roll"
"$T/bin/mouse_test" > "$T/mouse" 2>&1 # the mouse as a finger, the arrow, the wheel
"$T/bin/power_test" > "$T/power" 2>&1 # the saver, the limit for charging, what is due
"$T/bin/leave_test" > "$T/leave" 2>&1 # he leaves, comes back and sleeps quicker than an app can save
{ python3 test/test_ink.py "$T/bin" > "$T/ink"; touch "$T/go"; } &
N=0
broken() { # what is broken, the file, the sed command, the test that must notice (roll: roll_test; leave: leave_test; mouse:PART: that part of mouse_test)
    N=$((N + 1))
    turn; (
        D="$T/$N"; mkdir -p "$D/ink" && mkdir "$D/ink/apps" && cp -R ../apps/start.c ../apps/settings "$D/ink/apps/" && cp -R ../png ../app ../kit ../keys ../line ../text ../glass ../touch ../box.h "$D/ink/" && mkdir "$D/ink/core" && cp -R ./*.c ./*.h build.sh test "$D/ink/core/"
        sed "$3" "$D/ink/$2" > "$D/new"
        if cmp -s "$D/new" "$D/ink/$2"; then echo "FAILED: nothing was broken: $1"; exit; fi
        cp "$D/new" "$D/ink/$2"
        QUICK=1 sh "$D/ink/core/build.sh" mac "$D/bin" > "$D/log" 2>&1 || { echo "FAILED: does not build: $1"; exit; }
        while [ ! -e "$T/go" ]; do sleep .2; done # one after the other: the tests are about time
        if [ "$4" = roll ]; then "$D/bin/roll_test" > "$D/log" 2>&1; elif [ "${4%:*}" = mouse ]; then "$D/bin/mouse_test" 24 20261223 "${4#*:}" > "$D/log" 2>&1; elif [ "$4" = power ]; then "$D/bin/power_test" > "$D/log" 2>&1; elif [ "$4" = leave ]; then "$D/bin/leave_test" > "$D/log" 2>&1; else python3 test/test_ink.py "$D/bin" "$4" > "$D/log" 2>&1; fi
        [ $? = 0 ] && echo "FAILED: not noticed: $1" || echo "noticed: $1"
    ) > "$T/broken$N" 2>&1 &
}
broken "rows are shown while the app paints them" core/roll.c 's/^static int blocked(.*/static int blocked(const roll *r, int top) { (void)r, (void)top; return 0; }/' roll
broken "a strip goes round the end of the ring" core/roll.c 's/else to = least(to, (from . all + 1) \* all);//' roll
broken "the run-out leaps to where it should be by now" core/roll.c 's/coast_hold(&r->run, now, can), r->at = can;/{}/' roll
broken "a finger that stops the paper is forgotten" core/roll.c 's/    return went;/    return 0;/' roll
broken "it asks for rows that nobody has without end" core/roll.c 's/r->lo >= r->hi \&\& lo == r->hi \&\& from < to;/r->lo >= r->hi;/; s/r->lo = r->hi = from, r->dry_up = from > lo, r->dry_down = to < hi;/r->lo = r->hi = from < to ? from : lo, r->dry_up = from > lo \&\& from < to, r->dry_down = to < hi || from == to;/' roll
broken "a new page whose rows are late leaves the old one there" core/roll.c 's/!r->seen \&\& !r->stuck \&\& !dry(r, to)/!r->seen/' roll
broken "nobody wakes Ink to show such a page" core/roll.c 's/(r->seen ? to != r->top : r->stuck > 0)/(r->seen \&\& to != r->top)/' roll
broken "what the half says of a page is dropped" core/share.c 's/if (channel == LINE_PAGE) half_hears.*;/if (0) {}/' half
broken "what the half says ends at its first 0" app/wire.c 's/m->what == WIRE_TALKED \&\& fd < 0/0/' half
broken "the last of many messages lie unread" core/apps.c 's/(turn < 32 || a->in.n >= 4)/turn < 32/' half
broken "the app paints on without waiting for SHOWN" app/app.c 's/if (!a->visible || a->waiting || a->sock < 0) return;/if (!a->visible || a->sock < 0) return;/' whole
broken "his place is not kept" core/apps.c 's/ok = n >= 1;/ok = n >= 5;/' memory
broken "Ink takes the fingers of an old app" core/ink.c 's/i < n \&\& !k->old; i++) ink_gesture/i < n; i++) ink_gesture/' old
broken "a tap goes through the sheet" core/ink.c 's/^    if (k->sheet) {$/    if (0) {/' sheet
broken "the ended app's memory stays open" core/apps.c 's/    if (a->memory >= 0) close(a->memory);//' close
broken "he copies, but only this app knows" core/share.c 's/^    if (k->front >= 0) share_shows(k, k->front);$//; s/^    if (wire_send(a->sock, &(wire){.what = WIRE_CLIP}, fd)) a->asked = -1e9;$/    if (0) {}/' share
broken '"Sent" before it is there' core/share.c 's/e->what == LINE_SENT ? "Sent"/e->what == LINE_KEPT ? "Sent"/' share
broken "a turned page, but the fingers stay upright" core/ink.c 's/r.side = k->turned;/r.side = 0;/' turn_page
broken "it is turned the wrong way round" core/turn.c 's/from + (N - 1 - i) \* WIRE_TURNED_STRIDE/from + i * WIRE_TURNED_STRIDE/' turn_page
broken "turned, but not the next time" core/apps.c 's/a->wish ? " turned" : ""/""/' turn_kept
broken "a tap on what lies over the paper is for the row under it" core/ink.c 's/ || box_has(a->cover, g->x0, g->y0)) row = -1;/) row = -1;/' over
broken "to go somewhere paints everything" app/app.c 's/    say_paper(a, 0, a->place), ink_change(a, a->cover);/    say_paper(a, 1, a->place), ink_change(a, a->cover);/' over
broken "it sleeps before the app has saved" core/ink.c 's/((apps_unsaved(k) || glass_next/((glass_next/' leave
broken "an app that is still saving is killed" core/apps.c 's/k->wants = k->apps\[i\].saved ? -1 : i;/k->wants = -1;/' leave
broken "only the app he sees hears of a new file" core/share.c 's/if (k->apps\[i\].state == OPEN) apps_say/if (i == k->front) apps_say/' share
broken "a pinch goes away from his fingers" core/zoom.c 's/k->zoom.y0 + (y + .5 - k->zoom.y)/k->zoom.y + (y + .5 - k->zoom.y)/' zoom
broken "the blocky page goes before the sharp one is there" core/zoom.c 's/k->zoom.is = ZOOM_ENDS, k->zoom.until = .*/ends(k);/' zoom
broken "he waits for an app whose page is there" app/app.c 's/if (stays(a, m)) a->fresh/if (0 \&\& stays(a, m)) a->fresh/' comes_back
broken "a page that he will not find again is shown first" app/app.c 's/{ a->leaves = 1; }/{ (void)a; }/' comes_back
broken "a page that is all film comes in the fast mode" core/ink.c 's/view_show(k, WHOLE, VIEW_COMES)/view_show(k, WHOLE, VIEW_RESTS)/' pages
broken "a closed app forgets his place" core/ink.c 's/if (k->front == i) apps_home(k), k->cards = 1;/if (k->front == i) k->front = -1, k->cards = 1;/' card_place
broken "the computer types into an app that is not there" core/typing.c 's/ \&\& !k->cards;$/;/' computer_keys
broken "nobody tells the computer that an old app came" core/typing.c 's/int takes = !k->old;/int takes = 1;/' computer_keys
broken "Ink never sleeps" core/ink.c 's/double left = soonest(k) - ink_now(k);/double left = 5; (void)soonest;/' idle
broken "the processor stays at full speed" core/power.c 's/if (p->quick == 1 \&\& now >= p->quick_until) quick(k, calm(k));//' power
broken "charging stops too late" core/power.h 's/POWER_STOP_AT = 80/POWER_STOP_AT = 90/' power
broken "it may stay stopped while the Kindle sleeps" core/power.c 's/^    allow(k, 1), quick(k, 0);$/    quick(k, 0);/' power
broken "switching the limit off leaves charging stopped" core/power.c 's/if (!p->limit) allow(k, 1); }/}/' power
broken "it turns itself on again at once when he turned it off" core/power.c 's/if (value < p->saver) p->refused = p->saver;//' power
broken "ultra keeps the Wi-Fi" core/power.c 's/if (p->wifi_back) p->wifi_back = 0, w->wifi(w->me, 1);//' power
broken "what started by itself never ends" core/power.c 's/else if (p->by_itself \&\& b.charging/else if (0 \&\& b.charging/' power
broken "a ring is lost with the restart" core/ring.c 's/ \&\& e.when > 0) k->ring/ \&\& 0) k->ring/' power
broken "a ring of the same id is added twice" core/ring.c 's/    int i = find(k, k->apps\[app\].name, id);/    int i = -1; (void)find;/' power
broken "the sheet stands in the picture that goes along" core/view.c 's/void view_bare(ink \*k) { k->sheet = 0, /void view_bare(ink *k) { /' _ask
broken "the answer is seen only when it is whole" core/sonnet.c 's/s->raw_n = at + n, s->is = SONNET_WRITES, later(k);/s->raw_n = at + n;/' _ask
broken "Stop does nothing" core/sonnet.c 's/{ if (s->ask) stops(k); }/{ if (0) stops(k); }/' _ask
broken "what he types into the sheet is lost" core/typing.c 's/^    ink_sheet_typed(k, m);$/    (void)m;/' _ask
broken "a password goes along in the picture" core/sight.c 's/box_cut(w.secret, p.clip)/(box){0, 0, 0, 0}/' send_pages
broken "nobody notices that the app asked has gone" core/apps.c 's/sight_gone(k, [a-z]*)/(void)0/' send_ends
broken "Ink ends, and what it had just put on its way is lost" line/line.c 's/if (l->keeper >= 0) keeper_ends/if (0) keeper_ends/' send_ends
# No app may keep something of its own where a program lies: saving it would destroy the program (the Clock once did that to itself).
N=$((N + 1))
for p in $(sed '/^#/d' apps.txt | awk '{print $3}') $(sed -n 's/.*"\(\/root\/chalk\/[a-z]*\)".*/\1/p' begin 2>/dev/null) /root/chalk/ink /root/chalk/starter /root/chalk/shells; do
    grep -rlF --include='*.c' --include='*.h' "\"$p\"" ../app ../apps ../line ../keys . | sed "s|^|FAILED: something is written over $p: |"
done > "$T/broken$N"
broken "what waits of a drag is lost with the lift" core/mouse.c 's/^    if (m->waits) m->waits = 0, ink_gesture(k, &m->step);$/    m->waits = 0;/' mouse:line
broken "a lift that comes late makes a long press" core/mouse.c 's/fmin(now, k->mouse.heard)/now/' mouse:line
broken "a broken line lifts the finger instead of cancelling it" core/mouse.c 's/feel(k, -1)/feel(k, 0)/' mouse:line
broken "a button that says nothing any more stays down" core/mouse.c 's/now - m->last > SILENT/0/' mouse:line
broken "the mouse does not yield to a finger" core/ink.c 's/mouse_yields(k)/(void)0/g' mouse:line
broken "it moves on a turned page as on an upright one" core/mouse.c 's/k->turned ? -dy : dx/dx/' mouse:arrow
broken "a point is one dot" core/mouse.c 's/#define DOTS 1.6/#define DOTS 1.5/' mouse:finger
broken "a mouse that begins at the edge goes back" touch/touch.c 's/return f == \&t->f\[TOUCH_MOUSE\];/(void)t; return !f;/' mouse:edges
broken "the old arrow stays" core/mouse.c 's/view_again(k, is), view_again(k, shall)/view_again(k, shall)/' mouse:arrow
broken "the arrow gets into the page" core/view.c 's/^    mouse_take(k);$//' mouse:arrow
broken "the page paints the arrow away for a moment" core/mouse.c 's/^    kit_arrow(&p, x, y);$/    if (differs(k)) kit_arrow(\&p, x, y);/' mouse:arrow
broken "the next picture does not wait for the last" core/mouse.c 's/fmax(view_stands(k, is), view_stands(k, shall))) > 0/0) > 0/; s/one ? view_stands(k, both) : 0/0/' mouse:arrow
broken "the arrow never goes" core/mouse.c 's/now - m->last >= STAYS) m->on = 0/0) m->on = 0/' mouse:arrow
broken "half a picture stays behind when the line breaks" core/film.c 's/f->placed = f->in.n = 0/f->placed = 0/' mouse:film
broken "the page draws over the film" core/view.c 's/if (box_empty(f)) {/if (1) {/' mouse:film
broken "it stays on a film that stands" core/film.c 's/^    if (f->later .*$//' mouse:film
broken "the wheel presses the paper" core/mouse.c 's/if (paper) roll_by(paper, dots);/if (paper) roll_by(paper, dots * 9 \/ 10);/' mouse:wheel
broken "the wheel never lets go of the paper" core/mouse.c 's/now >= m->wheel.until) wheel_ends/0) wheel_ends/' mouse:wheel
broken "the wheel draws on a canvas" core/mouse.c 's/drags = !(a->can \& WIRE_PEN);/drags = 1;/' mouse:wheel
wait
cat "$T/roll" "$T/mouse" "$T/power" "$T/leave" "$T/ink" "$T"/broken*
set -- $(tail -1 "$T/roll" | sed 's/roll: //') $(tail -1 "$T/ink") $(tail -1 "$T/power") $(tail -1 "$T/mouse" | sed 's/mouse: //') $(tail -1 "$T/leave" | sed 's/leave: //')
F=$(cat "$T"/broken* | grep -vc '^noticed')
echo "$(($1 + $5 + $9 + ${13} + ${17} + N)) checks, $(($3 + $7 + ${11} + ${15} + ${19} + F)) failed"
[ $(($3 + $7 + ${11} + ${15} + ${19} + F)) = 0 ]
