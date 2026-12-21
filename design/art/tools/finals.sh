#!/bin/sh
# finals.sh -> out/full/NN-NAME.png and .bit for the chosen stills, in the order of the contact sheet
cd "$(dirname "$0")"; i=0
for n in great-wave owl-moon sudden-shower kajikazawa dore-boat haeckel eight-bells three-trees dore-ship earthrise; do i=$((i+1)); printf '%s %02d\n' $n $i; done | xargs -P 6 -L1 python3 -I render.py final
