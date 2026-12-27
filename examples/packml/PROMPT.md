# Prompt to reproduce: packml

The prompt a user with the TwinCAT 3 skill installed would give their agent to get this example, or one like it. Not replayed by a fresh agent yet. Written for
the skill as of 2026-12-26. It needs the device library of the example `devlib`.

## Short

> Use the TwinCAT skill. Build a bottling line of four machines, filler, capper, labeller and case packer, with conveyors as buffers. Every machine is one block type with
> the 17 PackML states as an SFC, unit modes, PackTags, stop reasons and OEE. A line control starts, balances, empties and changes over. Simulate the line, prove it with
> tests on the local user-mode runtime, and make TwinCAT HMI pages.

## Full

> Use the TwinCAT skill. No hardware, the user-mode runtime of this machine. The numbers in three files: `machines.json`, `line.json`, `products.json`; a new machine is
> one entry.
>
> - **States**: the table of 17 states and 9 commands. A command that the state does not take is refused and logged. Suspended means waiting on the line, and the machine
>   enters and leaves it by itself; Held needs a person; Aborted is the emergency stop. After a power loss nothing starts by itself.
> - **Modes**: Production, Maintenance (30 %, no coupling, no OEE), Manual (jog while held). Changes only in Stopped or Aborted.
> - **Kinds**: 24 valves that fill by time, no bottle no fill; torque; label reel and vision; cases. Rejects in a row, jam and count mismatch hold or warn.
> - **Line**: start from the last machine to the first, speed trim by the fill of the conveyors, run-out, stop, emergency stop, changeover from an empty line.
> - **OEE** per machine and line, per hour and shift, time by stop reason, three shifts with breaks, the last six kept.
> - **Plant model** in passes of 0.1 s with whole bottles: source = conveyors + machines + rejects + packed, checked in every pass. Random faults from MTBF and MTTR.
> - **Tests** in line time with separate copies of the line: all 153 pairs of state and command against a table typed in the test, a blocked and a starved line, two hours
>   with random faults, OEE by hand, a restart of TwinCAT in the middle, NaN into every parameter and into the memory of the blocks.
> - **Pages**: line overview in the colours of the states, one pop-up for all machines with the state diagram, OEE with Pareto chart and hours, shift report, events; dark
>   and light. Show the line in three numbered looks.
> - At the end a second agent reads the blocks without running them. Repair what it finds, with tests, and let a fresh agent read the repairs.
