# For the test scripts: `turn` waits until fewer than TURNS of the jobs that this script has begun are still running. All broken copies at once (77 of the core) gave the Mac a load of 300,
# and tests that look at the clock failed because of it.
turn() { while [ "$(jobs -r | wc -l)" -ge "${TURNS:-4}" ]; do sleep .1; done; }
