# Prompt to reproduce: confroom

The prompt a user with the TwinCAT 3 skill installed would give their agent to get this example, or one like it. Not replayed by a fresh
agent yet. Written for the skill as of 2026-12-25. It needs the device library of the example `devlib`.

## Short

> Use the TwinCAT skill. Build the automation of an office floor with eight conference rooms from my device library `DevLib`: one room block, used eight times, with
> its own inputs for each room, a stand-in for the air handling unit, and a TwinCAT HMI page with the floor plan and one pop-up for all rooms.
> Simulate the rooms and prove the control with tests on the local user-mode runtime. First one room, tested, then the floor.

## Full

> Use the TwinCAT skill. No hardware, the user-mode runtime of this machine. All numbers in `rooms.json`; a new room is one entry.
>
> - **Room**: temperature, humidity, CO2, movement sensor, measured airflow. Occupied (15 min hold), standby, unoccupied, or forced for 4 h. Heating and cooling set
>   values 21/24, 19/26, 16/28 °C with an offset of 3 K. Heating valve, dead band, cooling valve, never both open, also not by hand. Airflow is the largest
>   of the minimum, CO2 (800 to 1000 ppm), humidity (60 %) and cooling above 80 %.
> - **Safety of the logic**: every input over a link has a status, and nothing pretends a value when the link is dead. A faulted sensor puts the
>   valves in a safe position without a jump back. Shut the cooling before the radiator gets wet (dew point). A full room at maximum airflow is no sensor fault.
> - **Alarms** with delays and with reasons not to come: no airflow alarm while the unit is stopped, no temperature alarm after a mode change.
> - **Floor**: average, lowest and highest over good sensors only, with their number. The air handling unit runs by the schedule or for a room in use at night,
>   with 15 min of run-on. Duct pressure by trim and respond from the most open damper, 50 to 150 Pa, without rogue zones. Week and holidays in local time
>   with daylight saving.
> - **Page**: floor plan with rooms coloured by comfort, moving air, dampers, one word for each cause; floor card, alarm list, week. One pop-up for all rooms that cannot
>   write into the wrong room. A light / dark switch. Show me three styles of the pop-up side by side first.
> - **Tests** with numbers for every function, in model time; also a restart with a NaN in the retained data, and a ninth room that leaves the others as they are.

## Added by hand

- The trial licence: a person typed the security code.
- The choice of the style, and the wish for the light / dark switch.
