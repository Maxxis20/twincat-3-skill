# Prompt to reproduce: devlib

The prompt a user with the TwinCAT 3 skill installed would give their agent to get this example, or one like it. Not replayed by a fresh
agent yet. Written for the skill as of 2026-12-25.

## Short

> Use the TwinCAT skill. Make a compiled TwinCAT library with four device blocks: motor, on / off valve, analog measurement, PID controller,
> each with modes, interlocks, faults, simulation and values that survive a restart. Prove it on the local user-mode runtime with a simulated
> tank, and make a TwinCAT HMI page with one shared faceplate per type.

## Full

> Use the TwinCAT skill. No hardware, the user-mode runtime of this machine.
>
> - Library `DevLib` 1.0 with `LibMotor`, `LibValve`, `LibAnalog`, `LibPid`. Pins, defaults and `Status` bits as in `PINS.md`.
> - Interlock and `...Ok` inputs: TRUE = healthy. Commands act on their rising edge. Latches, counters, start history, operator values and
>   parameters survive a restart inside the block, so the caller declares nothing.
> - Motor: safety interlocks latch, process interlocks do not, first-out, four faults, limit of starts in a sliding window, service counters.
>   A feedback left over from before a restart is not the feedback of the new start.
> - Valve: fail position, travel supervision, both limits, end position lost. Measurement: scaling, filter, bad signal by NAMUR NE 43, four
>   limits with hysteresis and delays. PID: manual, auto, cascade, tracking, bumpless, anti-windup, forced output on a bad PV.
> - A parameter that cannot work is limited and shown. A NaN must not stop the PLC, also when a client writes it into an input or an output in the middle of a call: read each input once, write each output last.
> - The alarm list keeps an alarm while it is active or not acknowledged.
> - Demo: a tank with feed pump, spare pump, outlet valve, level and level controller, from a data file with one entry per device.
> - Page: overview with simple drawn symbols, a click opens the faceplate, one faceplate per type for all devices, alarm list, trends, two
>   styles (grey with colour only for the abnormal; traditional green and red).
> - Tests with numbers for every function, one across a restart, and the page operated with the mouse in both styles.

## Added by hand

- The trial licence: a person typed the security code.
- Five faults in the blocks were found by a second agent that read the source, after the first 25 tests had passed.
