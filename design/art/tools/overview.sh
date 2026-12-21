#!/bin/sh
# overview.sh METHOD R OUT name...  -> work/OUT.png: 3-wide grid of the named try renders, scaled to half size (area average)
D="$(dirname "$0")/../work"; M=$1; R=$2; O=$3; shift 3
in=""; f=""; l=""; i=0
for n in "$@"; do in="$in -i $(printf %s "$D/try/$n-$M-$R.png" | sed 's/ /\\ /g')"; f="$f[$i]scale=536:378:flags=area,pad=544:386:4:4:gray[p$i];"; l="$l${l:+|}$((i%3*544))_$((i/3*386))"; i=$((i+1)); done
p=""; k=0; while [ $k -lt $i ]; do p="$p[p$k]"; k=$((k+1)); done
eval ffmpeg -v error -y $in -filter_complex '"$f${p}xstack=inputs=$i:layout=$l:fill=gray"' -frames:v 1 '"$D/$O.png"'
