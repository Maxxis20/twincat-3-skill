# Prompt to reproduce: pumpstn

The prompt a user with the TwinCAT 3 skill installed would give their agent to get this example, or one like it. Not replayed by a fresh
agent yet. Written for the skill as of 2026-12-25. It needs the device library of the example `devlib`.

## Short

> Use the TwinCAT skill. Build a wastewater pumping station with three pumps, two on frequency converters and one fixed speed, from my device
> library `DevLib`, and use it three times in a chain that pumps to a treatment plant. Simulate the wet wells, prove the control with tests on the
> local user-mode runtime, and make TwinCAT HMI pages with one pump faceplate for all pumps.

## Full

> Use the TwinCAT skill. No hardware, the user-mode runtime of this machine. All numbers in one data file, `stations.json`; a new station is one entry.
>
> - **Pump**: around `LibMotor`. Thermal trip with automatic reset after 15 min, lockout at the third in 24 h; dry run by current or low float;
>   10 starts an hour, 120 s minimum run, 180 s rest; anti-ragging (stop, rest, reverse, flush), blocked after three cycles in 30 min; hours, starts,
>   m³, kWh, capacity against a baseline with warning at 15 % and alarm at 25 % below.
> - **Station**: starts at 1.20, 1.50 and 1.80 m, stop at 0.60 m, high alarm 2.10 m, floats at 0.30 and 2.30 m, weir at 2.70 m. Full speed for 60 s after a
>   start, then level control at 0.90 m down to the speed that keeps the main clean. Duty in turn or by hours. Flush of the main, daily pump-down
>   at 03:00, storm mode, overflow log with volume, mains failure with generator, transmitter fault with a float backup that never reads the
>   transmitter, inflow estimate, daily totals.
> - **Chain**: each station sends its values on change and every 60 s; stale after 180 s; a cut link changes nothing in the control. A station holds back while the next
>   one is at high level, but its own high level wins.
> - Use SFC for the sequences. One time base for all logic, so that a test can run days in seconds.
> - **Plant model**: pump curves, one rising main, a day's inflow curve, storm, weir, and switches for every fault.
> - **Tests** with numbers for each function, several days of the whole chain without a single alarm, one across a restart of TwinCAT.
> - **Pages**: network, station with the well in section and moving water, one faceplate for all pumps, key figures with the overflow log, trends, alarm
>   list. Show the station picture in three numbered styles.

## Added by hand

- The trial licence: a person typed the security code.
- A review: twelve faults in the blocks were found by a second agent that only read the source, after 23 tests had passed.
- The wish for several alarm-free days of the chain came after the first build: three faults had passed all tests of a single station.
