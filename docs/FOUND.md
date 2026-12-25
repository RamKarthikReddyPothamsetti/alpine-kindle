# What we found out

Things about the Kindle Paperwhite 3 that we did not find in any manual, and had to measure. All of it comes from one Kindle, so check it on yours.
The two largest have pages of their own: [the display](DISPLAY.md) and [fast typing](TYPING.md).

## Display

- **Ghosts of the fast mode are missing pushes, and they can be given later.** A2 gives 9 of 21. We count for each dot what it lacks and add exactly that when the page rests, without a flash.
- **About 21 pictures a second** with four refreshes under way that never share a dot. Whole pictures end at 7.
- **Two fields of the update decide more than their names say.** When dots still move, the driver sends a refresh again, with the mode from `hist_bw_waveform_mode` or `hist_gray_waveform_mode`.
  With the usual values an A2 becomes a DU: 260 ms instead of 118.
- **The driver ignores its own thermometer** unless each update says the temperature. With the true one, the fast mode takes 125 ms instead of 184 on a warm day.
- **Waveforms of your own in the free place (mode 8) crash the driver** sooner or later.

## Touch

- **Two quick taps arrive as one finger that jumps.** That is why typing on it loses letters, and it can be undone in software.
- **A charger can switch the touch panel off.** With one charger on the cable, the panel stopped giving signals. A restart and a reset of its chip did not help.
  Without the charger it worked at once. If touch is dead, pull the charger before you look for a fault.

## Battery

- **Small talk costs more than work.** Our link to the computer sent about 30 tiny packets a second while nothing happened. That was 133 mA instead of 104.
  A message every 10 seconds, with all connections speaking at the same moment, brought it down to about 108 mA on average.
- Wi-Fi that is connected and silent costs almost nothing: 96 mA against 92 with Wi-Fi off. Making the processor slower saved nothing.
- `max77696-battery/current_now` is quick. `battery_current` is a slow average: wait more than two minutes before you believe it.

## Shutting down

- **`poweroff` restarts the Kindle** when Linux was started in the place of Amazon's system: it only asks Amazon's start program for a shutdown, and that program is still in the middle of starting.
- **What works:** mount the drive read-only, `sync`, `halt -f`. The power button starts it again. See the end of [`install/boot.sh`](../install/boot.sh).
- **Never use `poweroff -f`.** By the kernel's source it is the mode for shipping: the battery is cut off, and only a charger ends that. We have not tried it.
- The front light has its own driver and stays lit after a halt. Switch it off first.
- The kernel's last words before a restart are kept: `/proc/printkbuf`. That is how we saw why it came back.

## Fits on it, surprisingly

- **A chess opponent that plays like a person.** The nets of Maia answer in about a quarter of a second, in plain C on one slow core. See [`ink/apps/chess/`](../ink/apps/chess/).
- **Real websites and films**, when a computer does the thinking and sends finished black and white dots. See [`companion/`](../companion/).
- **A magnet switch** sits at the right bottom corner, meant for a cover: `wario_hall0/hall_detect`. Even the magnets of a phone trigger it.
