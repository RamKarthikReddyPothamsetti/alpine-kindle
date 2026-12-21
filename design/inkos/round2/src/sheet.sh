#!/bin/bash
# sheet.sh OUT.png COLUMNS WIDTH PICTURE...: pictures side by side
O=$1; C=$2; S=$3; shift 3; A=(); F=""; i=0; for p in "$@"; do A+=(-i "$p"); F="$F[$i]format=gray,scale=$S:-1,pad=iw+24:ih+24:12:12:gray[v$i];"; i=$((i+1)); done
L=""; H=$((S * 1448 / 1072 + 24)); for ((k=0;k<i;k++)); do L="$L$([ $k -gt 0 ] && echo '|')$(( (k % C) * (S + 24) ))_$(( (k / C) * H ))"; V="$V[v$k]"; done
ffmpeg -v error -y "${A[@]}" -filter_complex "$F${V}xstack=inputs=$i:layout=$L:fill=gray" -frames:v 1 "$O"
