#!/bin/sh
# compare.sh NAME a|b X Y  -> work/cmp-NAME-r.png : 2x2 mosaic of 536x398 crops at (X,Y) for atk, fs, blue, bayer
# (the crop is shown 1:1, so dots are true size)
T="$(dirname "$0")/../work/try"; N=$1; R=$2; X=${3:-268}; Y=${4:-199}
ffmpeg -v error -y -i "$T/$N-atk-$R.png" -i "$T/$N-fs-$R.png" -i "$T/$N-blue-$R.png" -i "$T/$N-${5:-bayer}-$R.png" -filter_complex \
"[0]crop=536:398:$X:$Y,pad=540:402:0:0:gray[p0];[1]crop=536:398:$X:$Y,pad=540:402:0:0:gray[p1];[2]crop=536:398:$X:$Y,pad=540:402:0:0:gray[p2];[3]crop=536:398:$X:$Y,pad=540:402:0:0:gray[p3];[p0][p1]hstack[t];[p2][p3]hstack[u];[t][u]vstack" \
"$T/../cmp-$N-$R.png"
