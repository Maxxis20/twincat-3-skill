# twincat-3: a Claude skill for Beckhoff TwinCAT 3

Lets an AI coding agent (Claude Code) work in TwinCAT 3 (build 4026) without hand clicking: make a project from IEC 61131-3 text
files, build it and read the error list as text, start it on a local runtime, test it by its values, and build an operator page in
TwinCAT HMI and operate it with the mouse by script.

It uses Beckhoff's own interface, the Automation Interface of the engineering tool (XAE Shell). One PowerShell process stays attached
to it in the desktop session; the scripts give it commands as text and return text. The shell's window stays on the screen and shows what happens.

## What is proven

On one installation: build 4026.29, Windows 11 Pro in a virtual machine on Proxmox, **user-mode runtime** (TC1700).

- Programs in structured text, sequential function chart (SFC), function block diagram and ladder, all from text files. The charts and diagrams
  open in TwinCAT's editors and can be changed there.
- Build with the error list as text; objects that nobody calls are checked too.
- Load on the user-mode runtime, read and write values over ADS, tests in Python that run at the same time in several lanes.
- A compiled library: saved, installed and used by another project.
- Operator pages in TwinCAT HMI (TE2000): live values, buttons, number boxes, trends, faceplates shared by many devices, pop-ups, light and dark.
  Tests that click on the running page and take pictures of it.

`reference/findings.md` says for every fact whether it is proven, from the manual, reported by others, or untested.

## What is not

- **No real controller and no I/O was ever loaded.** Everything ran on the user-mode runtime: a Windows process, without real time, without EtherCAT.
  The real-time runtime was not used.
- The scripts were used from another machine through the guest agent of Proxmox. Running them on the TwinCAT machine itself (Git Bash) or over
  ssh is written, but was not tried with TwinCAT.
- Other builds than 4026.29; a separate HMI server; users and logins on a page.

## What a person does by hand

- **The trial licence.** TwinCAT's trial licences run for 7 days, as often as you like. Each time a dialog shows a security code, and a person types it. The
  skill tells the agent never to read or answer that dialog, only to say that it is due.
- Installing TwinCAT, and logging on at the screen of that machine: the engineering tool needs a desktop.

## What is in it

- `SKILL.md`: what the agent reads first: setup, the loop of commands, operator pages, tests, the rules.
- `reference/findings.md`: the facts and traps found out, with their symptoms.
- `reference/sfc.md`, `reference/netw.md`: step sequences, function block diagrams and ladder as JSON.
- `reference/virtual-machine.md`: TwinCAT in a virtual machine, and what happens when a person comes in over remote desktop.
- `scripts/tc.sh`: the commands (`new`, `sources`, `build`, `load`, `test`, `hmi`, `hmi-shot`, ...). `scripts/vm.sh`: the machine (PowerShell, files,
  screenshot, mouse and keys). `scripts/win/`: the PowerShell side. `scripts/hmi_page.py`: an operator page from a few drawing calls.

## Examples

| Folder | What |
|---|---|
| `examples/dh-ex2` | a district heating substation, the same controller in structured text, function block diagram and ladder, each with its own simulated plant, one operator page with the three side by side; 16 of 16 tests |
| `examples/devlib` | a compiled device library with four block types (motor, valve, measurement, controller), a demo tank plant, one faceplate per type in TwinCAT HMI, two page styles; 73 of 73 tests, 7 of 7 long tests and a restart test |
| `examples/pumpstn` | wastewater pumping stations, three in a chain, each with three pumps, wet well model, float backup, storm, mains failure with generator, sequences as SFC, telemetry, operator pages in dark and light; built on `devlib`; 65 of 65 tests in model time of up to seven days, 4 of 4 with full cycles (the first only names the program) and a restart test |
| `examples/pidtune` | a PID auto-tuner beside every control loop: relay test as an SFC, proposal, Apply and Undo in one pop-up with the oscillation as a trend; on three model loops and the two loops of `dh-ex2`; built on `devlib`; 50 of 50 tests, 3 of 3 with full cycles (the first only names the program) and a restart test |
| `examples/confroom` | an office floor of eight conference rooms from one room program: occupancy, heating and cooling valve, airflow by CO2 and humidity, duct pressure reset, week and holidays, a floor plan in light and dark mode with one pop-up for all rooms; built on `devlib`; 73 of 73 tests, 3 of 3 with full cycles (the first only names the program), a restart test and a ninth room added |
| `examples/packml` | a bottling line of four machines with PackML states (filler, capper, labeller, case packer) and conveyors as buffers: start, speed balance, run-out, changeover, OEE by shift with the time of each stop reason, one pop-up with the state diagram for all machines, dark and light; built on `devlib`; 40 of 40 tests, 4 of 4 with full cycles (the first only names the program) and a restart test in four situations |

The operator page of `examples/dh-ex2`, made by script: the three controllers with their own plants, settled at -5 °C outdoors ([example](examples/dh-ex2/README.md)):

![district heating substation, three controllers side by side](examples/dh-ex2/shot-normal.png)

The hot water alarm of the same example as a function block diagram, made from text and shown in TwinCAT's editor with live values ([example](examples/dh-ex2/README.md)):

![alarm network in the function block diagram editor](examples/dh-ex2/shot-fbd.png)

The operator page of `examples/devlib` in use, made and operated by script. The feed pump is tripped by the high level switch, and its faceplate shows the first cause ([example](examples/devlib/README.md)):

![demo tank, pump tripped, interlock page of the faceplate](examples/devlib/img/style1-trip-interlocks.png)

The same page in its second style, with the trend of the level controller after two disturbances ([example](examples/devlib/README.md)):

![demo tank, trend of the level controller](examples/devlib/img/pid-trend.png)

The page of one station of `examples/pumpstn`, dark by default, with the simulated wet well, three pumps and the switches for faults ([example](examples/pumpstn/README.md)):

![pumping station, wet well and three pumps](examples/pumpstn/img/station1.png)

The pop-up of `examples/pidtune` with the result of a test: the measured swing, the proposal beside the present tuning, and Apply ([example](examples/pidtune/README.md)):

![auto-tuner, result with proposal](examples/pidtune/img/popup-result.png)

## What you need

- A Windows machine with TwinCAT 3.1 build 4026: the engineering tool (XAE), the user-mode runtime (TC1700), and for operator pages TwinCAT HMI
  engineering (TE2000). Licences, or the 7-day trials. No Beckhoff software is part of this repository.
- On that machine Python 3 with the package `pyads` for the tests, and Microsoft Edge for the page tests.
- Where the scripts run: `bash` and Python 3; with the Proxmox transport also the Python package `Pillow`, for screenshots.

## Install

```bash
git clone https://github.com/Maxxis20/twincat-3-skill ~/.claude/skills/twincat-3
```

Then the settings in the head of `scripts/config.sh`, and `scripts/tc.sh check`.

## What it changes on the TwinCAT machine

- A work folder, `C:\agentwork\tc` (`TC_WORK`): the projects, the scripts, and the last commands with their output as plain text.
- Scheduled tasks, `tc-agent-ui` and `tc-agent-ui-high`, over ssh also `tc-agent-pic` (screenshots), that start scripts in the desktop session. Nothing removes them: delete them when you are done.
- The screen resolution, for good (`tc.sh console`, `TC_SCREEN`).
- `tc.sh load` restarts TwinCAT and replaces the program on the target. `tc.sh lib-save` removes the template's empty `MAIN` and `PlcTask` from the open project and installs the library.
- `console force` throws out a person who is connected over remote desktop.

## Before you use it

**Only on a machine where you are the only user.** What lies in the work folder is run, partly as SYSTEM, and by Windows' default rights every user of the machine may write there.
During a page test the browser can be steered by any program on the machine. With the Proxmox transport the scripts have root on the host (ssh key).

`tc.sh load` replaces the program that runs on the target, and tests write values into it. Use a test runtime, never a plant. `ads write` and the
write calls of the test helper refuse a target that does not say that it is a user-mode runtime. `load` does not check that, and neither does a test file that uses `pyads` directly.

Licence: MIT (`LICENSE`).

Not a Beckhoff product, and not connected with or approved by Beckhoff. TwinCAT, Beckhoff and EtherCAT are trademarks of Beckhoff Automation GmbH.
