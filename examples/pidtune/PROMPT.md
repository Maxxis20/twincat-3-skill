# Prompt to reproduce: pidtune

The prompt a user with the TwinCAT 3 skill installed would give their agent to get this example, or one like it. Not replayed by a fresh
agent yet. Written for the skill as of 2026-12-25. It needs the device library of the example `devlib` and the example `dh-ex2`.

## Short

> Use the TwinCAT skill. Give every PID loop of my project an auto-tuner: a relay test that measures the loop, proposes `Kp`, `Ti` and `Td`, and changes nothing until I
> press Apply. One pop-up for all loops, with the oscillation as a trend. Prove it with tests on the local user-mode runtime.

## Full

> Use the TwinCAT skill. No hardware, the user-mode runtime of this machine. All loops in one data file, `loops.json`; a new loop is one entry.
>
> - **Test**: check, settle (PV within ±2 % for 30 s), relay ±10 % around the mean output with a hysteresis of 0.5 % or three times the noise, result.
>   Drop the first cycle, then three alike within 10 %. No result when the swing is below twice the hysteresis. As an SFC.
> - **Rules**: calm PI (Ku/3.2, 2.2 Tu) as default, fast PI (0.45 Ku, Tu/1.2), PID (Ku/2.2, 2.2 Tu, Tu/6.3).
>   Leave the D part out when the PV turns later than 0.34 Tu after a step of the output: dead time rules that loop.
> - **Safety**: end the test on Abort, bad PV, PV more than 10 % off, 30 min, leaving Auto, interlock, changed set value or limits. The output goes back to its value before the test, without a jump,
>   and the tuning stays. Loops that influence each other: one test at a time.
> - Apply only a result just measured, Undo one level, all of it kept over a restart.
> - **Bind** it to the PID of my library and, without changing its blocks, to the two loops of `dh-ex2`, which use a proportional band in K. Add a dead time of 3 s and 10 s there, in the copy.
> - **Pages**: a plant page with an info button beside each controller and a TUNE marker; one wide pop-up: left the values, the steps, the result, present
>   and proposed values; right the trend. Ask once before a start.
> - **Tests** with numbers on models with dead time, in fast model time, one across a restart of TwinCAT, and the pages by mouse.
> - When all tests pass, have a second agent read the blocks without running them, and repair what it finds, each with a test that fails first.

## Added by hand

- The trial licence: a person typed the security code, before this example.
- The layout of the pop-up was chosen by a person from three versions, on another platform.
