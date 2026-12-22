#!/bin/sh
# The pages (build/*.raw) come from the letters of apps/waves and are not in git. ./build.sh: the test on the Mac, then the program for the Kindle.
set -e
cd "$(dirname "$0")"; R=../..
gunzip -c "$HOME/Kindle-archive/waves/maker-table.bin.gz" > build/maker.bin
rm -f build/try.log
cc -std=gnu11 -O2 -Wall -Wextra -Werror -fsanitize=address,undefined -DTRY_SIM try.c ../glass/glass.c ../glass/glass_rules.c ../glass/glass_send.c ../glass/glass_dots.c ../glass/glass_jobs.c ../glass/glass_sim.c ../touch/touch.c -lm -o build/try-sim
MAKER=build/maker.bin ./build/try-sim; cat build/try.log
export ZIG_LOCAL_CACHE_DIR="$PWD/$R/tools/zig-cache" ZIG_GLOBAL_CACHE_DIR="$PWD/$R/tools/zig-cache"
"$R/tools/zig-aarch64-macos-0.17.1/zig" cc -target arm-linux-musleabihf -mcpu=cortex_a9 -std=gnu11 -O2 -static -s -Wall -Wextra try.c ../glass/glass.c ../glass/glass_rules.c ../glass/glass_send.c ../glass/glass_dots.c ../glass/glass_jobs.c ../glass/glass_fb.c ../touch/touch.c ../touch/touch_dev.c -lm -o build/try
ls -la build/try
