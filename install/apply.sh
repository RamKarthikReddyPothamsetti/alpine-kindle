#!/bin/sh
# apply.sh D R: puts InkOS into Inkwell's Alpine image, or takes it out again, as inkos/do says. boot.sh runs it at the
# start, while the image is mounted and nothing in it runs yet.
#   D  the folder `linux` on the drive     R  where the image is mounted
# Everything is checked before anything is changed. If something is wrong, the image stays as it was, inkos/failed.txt
# says why, and Inkwell starts. If the power goes in the middle, "InkOS: install" can simply be tapped again.
D=$1 R=$2
I=$D/inkos
INKWELL=cc234ce12f8831aa33780f6eb720b0c1e46566dc3ce202842cc0cc1468dac04f   # own-init of Inkwell 1.2.0
NEEDS=${INKOS_NEEDS:-60000}                                                # kB free in the image
want=$(cat "$I/do" 2>/dev/null)
N=$R/root/.inkos-new

sum() { sha256sum "$1" 2>/dev/null | cut -d' ' -f1; }
done_with() { rm -rf "$N"; rm -f "$I/do"; sync; }
fail() { echo "InkOS: $1"; echo "$1" > "$I/failed.txt"; done_with; exit 1; }
ours() { grep -q 'changed for InkOS' "$R/sbin/own-init" 2>/dev/null; }

[ -n "$D" ] && [ -d "$I" ] && [ -n "$R" ] && [ -f "$R/sbin/own-init" ] || { echo "apply.sh: no such folders"; exit 2; }
rm -f "$I/failed.txt"

if [ "$want" = remove ]; then
    if ours; then
        [ "$(sum "$R/sbin/own-init.inkwell")" = $INKWELL ] || fail "The original start file is missing, so nothing was removed."
        cp "$R/sbin/own-init.inkwell" "$R/sbin/own-init.next" && chmod 755 "$R/sbin/own-init.next" &&
            mv "$R/sbin/own-init.next" "$R/sbin/own-init" || fail "The start file could not be put back."
        rm -f "$R/sbin/own-init.inkwell"
    fi
    # Only what the installer brought. What InkOS has written itself (talks, drawings, games) stays in /root/chalk.
    if [ -f "$R/root/chalk/.installed" ]; then
        cut -c67- "$R/root/chalk/.installed" | while read -r f; do rm -f "$R/root/$f"; done
        rm -f "$R/root/chalk/.installed"
        find "$R/root/chalk" "$R/root/apps" "$R/root/desk" -depth -type d -exec rmdir {} \; 2>/dev/null
    fi
    if [ "$(sum "$D/boot.sh.inkwell")" = aa3b5eab7c27a23c3e7dd0ff9656f975b57f5d48c700d418df0113b8290a6429 ]; then
        cp "$D/boot.sh.inkwell" "$D/boot.sh.next" && mv "$D/boot.sh.next" "$D/boot.sh" && rm -f "$D/boot.sh.inkwell"
    fi
    done_with
    echo "InkOS: removed"
    exit 0
fi

[ "$want" = install ] || fail "inkos/do says neither install nor remove."
[ "$(sum "$R/sbin/own-init")" = $INKWELL ] || ours || fail "This is not Inkwell 1.2.0, or its start file was changed."
for f in files.tar.gz files.sha256 own-init; do [ -s "$I/$f" ] || fail "$f is missing from linux/inkos."; done
free=$(df -k "$R" | tail -1 | awk '{print $(NF-2)}')
[ "$free" -gt $NEEDS ] || fail "Too little space in the image: $((free / 1024)) MB free, $((NEEDS / 1024)) MB needed."

# Unpacked beside the old files and checked there, letter for letter.
rm -rf "$N"; mkdir -p "$N" || fail "The image cannot be written to."
tar -xzf "$I/files.tar.gz" -C "$N" 2>/dev/null || fail "files.tar.gz is damaged. Copy the folder again."
(cd "$N" && sha256sum -c "$I/files.sha256" >/dev/null 2>&1) || fail "files.tar.gz is not whole. Copy the folder again."
sync

# From here on nothing can be missing any more. File by file, each swapped in whole; what InkOS has written itself stays.
while read -r sum f; do
    mkdir -p "$R/root/$(dirname "$f")" && mv -f "$N/$f" "$R/root/$f" || fail "$f could not be put in place. Tap InkOS: install again."
done < "$I/files.sha256"
mkdir -p "$R/root/desk"                                                    # Ink keeps "dark mode is on" there
cp "$I/files.sha256" "$R/root/chalk/.installed"
sync
# The start file comes last: until now Inkwell would have started as always.
ours || cp "$R/sbin/own-init" "$R/sbin/own-init.inkwell" || fail "The start file could not be kept."
cp "$I/own-init" "$R/sbin/own-init.next" && chmod 755 "$R/sbin/own-init.next" && cmp -s "$I/own-init" "$R/sbin/own-init.next" &&
    mv "$R/sbin/own-init.next" "$R/sbin/own-init" || fail "The start file could not be written."
done_with
echo "InkOS: installed, $(cat "$I/VERSION" 2>/dev/null)"
