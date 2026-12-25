#!/bin/sh
# Runs from the ownlinux upstart job while dbus waits. Mounts our Alpine
# image, takes over the USB port and Wi-Fi chip, and runs own-init inside it.
# Leaving own Linux always goes through a reboot. Going back to the stock UI
# in place once left the image's loop device holding the userstore open, and
# the Kindle and the computer then both wrote to the same FAT partition.
# Lives at /mnt/us/linux/boot.sh.
#
# This is Inkwell 1.2.0's boot.sh (Pragyaan Gaur, MIT) with three changes for InkOS: it puts InkOS in or takes it out
# (inkos/apply.sh), it tries harder to let go of the image, and it really shuts down.
D=/mnt/base-us/linux
IMG=$D/alpine.img
R=/mnt/own

# Run from a copy, so editing boot.sh on the userstore can't break a running boot.
case "$0" in
/tmp/*) ;;
*) cp "$0" /tmp/ownlinux-boot.sh && exec sh /tmp/ownlinux-boot.sh ;;
esac
exec >>"$D/boot.log" 2>&1
echo "=== $(date) boot"

# The home screen's "Kindle UI" button asks for one stock boot.
if [ -f "$D/STOCK_ONCE" ]; then
    rm -f "$D/STOCK_ONCE"
    sync
    echo "stock boot requested"
    exit 0
fi

# One shot: until own-init re-arms the flag, a hang or crash makes the next boot stock.
mv "$D/BOOT_OWN" "$D/BOOT_OWN.trying"
sync

mounted() { grep -q " $1 " /proc/mounts; }

# Stops everything in our system and fully lets go of alpine.img. Fails if the
# image is still open anywhere. (Inkwell's own, commit 800fccb: up to five tries.)
release() {
    # A daemon or loop may take a moment to exit on the first shutdown.
    # Never detach a backing loop while any mount inside the image remains.
    for attempt in 1 2 3 4 5; do
        for p in /proc/[0-9]*; do
            [ "$(readlink "$p/root")" = "$R" ] && kill -9 "${p#/proc/}" 2>/dev/null
        done
        sleep 1
        sync
        for m in $(awk -v r="$R/" 'index($2, r) == 1 {print $2}' /proc/mounts | sort -r); do umount "$m"; done
        if ! awk -v r="$R/" 'index($2, r) == 1 {found=1} END {exit !found}' /proc/mounts; then
            mounted $R && umount -d $R
        fi
        if mounted $R || awk -v r="$R/" 'index($2, r) == 1 {found=1} END {exit !found}' /proc/mounts; then
            continue
        fi
        for b in /sys/block/loop*/loop/backing_file; do
            grep -q alpine.img "$b" 2>/dev/null && losetup -d "/dev/loop/$(basename "$(dirname "$(dirname "$b")")" | sed 's/loop//')"
        done
        sync
        if ! grep -qs alpine.img /sys/block/loop*/loop/backing_file; then return 0; fi
    done
    echo "alpine.img is still in use after five release attempts"
    awk -v r="$R" '$2 == r || index($2, r "/") == 1 {print}' /proc/mounts
    grep -H 'alpine.img' /sys/block/loop*/loop/backing_file 2>/dev/null
    return 1
}

rearm() { [ -f "$D/BOOT_OWN.trying" ] && mv "$D/BOOT_OWN.trying" "$D/BOOT_OWN"; }

[ -d $R ] || { mntroot rw; mkdir -p $R; mntroot ro; }
if ! mounted $R; then
    e2fsck -p "$IMG"
    mount -o loop,noatime -t ext3 "$IMG" $R || { echo "mount failed"; rearm; exit 1; }
fi
for m in dev dev/pts proc sys; do mounted "$R/$m" || mount -o bind "/$m" "$R/$m"; done
mkdir -p $R/mnt/us
mounted $R/mnt/us || mount -o bind /mnt/base-us $R/mnt/us

# "InkOS: install" and "InkOS: remove" only leave a word in inkos/do; the work is done here, where nothing else runs yet.
# Whatever goes wrong in there, the start goes on with what was there before.
if [ -f "$D/inkos/do" ]; then
    case "$(cat "$D/inkos/do")" in remove) w="removing InkOS" ;; *) w="installing InkOS" ;; esac
    chroot $R /usr/local/bin/splash "$w"
    sh "$D/inkos/apply.sh" "$D" "$R"
fi

# The USB port becomes a network link instead of a drive, and the Wi-Fi chip
# is ours. The drivers load while the splash waits, which saves a second or two.
(
    lsmod | grep -q '^g_file_storage' && rmmod g_file_storage
    modprobe g_ether
    modprobe ath6kl_sdio
) &
drivers=$!

chroot $R /usr/local/bin/splash -w 1 "waking up" "press power now for the stock Kindle UI"
pressed=$?
wait $drivers
if [ $pressed -eq 1 ]; then
    echo "power pressed, booting stock this time"
    rmmod g_ether
    modprobe g_file_storage
    rearm
    # Nothing but the splash has run, so the stock boot can carry on in place.
    release && exit 0
    touch "$D/STOCK_ONCE"
    sync
    reboot
    exit 0
fi

# Amazon's cron and syslog have nothing to do in our system, and neither has
# fsp, its FUSE layer over the userstore (we use /mnt/base-us directly).
stop cron
stop syslog
umount -l /mnt/us
killall fsp 2>/dev/null
iptables -I INPUT -p tcp --dport 22 -j ACCEPT
iptables -I INPUT -p tcp --dport 2222 -j ACCEPT

chroot $R /usr/bin/env -i TERM=linux /sbin/own-init
rc=$?
echo "own-init exited $rc"

# 10 to 12 are choices made on the home screen, so own Linux stays the default.
# Anything else (13 is the crash guard) leaves the next boot stock.
case $rc in
10) rearm; touch "$D/STOCK_ONCE" ;;
11 | 12) rearm ;;
esac
sync
release
sync
if [ $rc -eq 12 ]; then
    # Shut down: the kernel itself is told, and this script never goes on from here. `poweroff` only asks upstart for
    # it; then this script ended, Amazon's system started in the middle of the shutdown, and that restarted the Kindle
    # ("Restarting system." in /var/local/printklogs). `halt -f` is the power chip's full shutdown, which
    # the power button ends. `poweroff -f` would be its shipping mode, which only a charger ends.
    exec >/dev/null 2>&1
    for m in /mnt/base-us /mnt/us /var/local; do mount -o remount,ro $m; done
    sync
    halt -f
    sleep 300
fi
reboot
exit 0
