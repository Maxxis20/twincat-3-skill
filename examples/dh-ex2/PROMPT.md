# Prompt to reproduce: dh-ex2

The prompt a user with the TwinCAT 3 skill installed would give their agent to get this example, or one like it. A fresh agent
built it once from this text, a description of operation and a task sheet: see the README. Written for the skill as of 2026-12-25.

## Short

> Use the TwinCAT skill. Make a district heating substation controller, hot water and heating, three times: Structured Text, function block
> diagram and ladder. Run all three on the local user-mode runtime, each with its own simulated plant, and prove that they agree. One TwinCAT
> HMI page with the three side by side.

## Full

> Use the TwinCAT skill. New project on the user-mode runtime of this machine, no hardware.
>
> - Outdoor temperature TE2B: valid from -45 to 50 degC, otherwise an alarm and the fallback 0 degC; then a filter of 900 s.
> - Hot water TC1: PI controller, TV1 keeps TE1 at 58 degC (P band 60, I 15 s, dead band 0.5). Pump P1 runs when enabled; its fault is an
>   alarm only. Alarm below 50 or above 65 degC for 300 s.
> - Heating TC2: the set value follows the filtered outdoor temperature: 58 degC at -20, 41 at 0, 20 at +20, limits 18 and 70. TV2 keeps TE2A
>   there (P band 40, I 60 s). Summer stop above 18 degC for an hour, heating again below 16. A fault of pump P2 closes TV2. Alarm below 8
>   or above 80 degC for 600 s.
> - One common alarm, no latch.
> - A simulated plant for each controller: outdoor temperature, hot water tapping, trip of P1 and P2.
> - The page: three panels alike. Valves, exchangers and pumps as simple drawn symbols. The hot water exchanger has hot water at the top,
>   the circulation with P1 at mid-height, cold water at the bottom. P2 stands in the heating return. Values, alarm lamps, plant buttons.
> - Tests with numbers for each function, on all three at once; when settled they must agree. One test operates the page with the mouse.

## Added by hand

- The trial licence: a person typed the security code.
