---
name: twincat-3
description: Drive Beckhoff TwinCAT 3 (build 4026, XAE engineering, user-mode runtime) without hand clicking - make a project from IEC text files, compile and read the error list as text, activate it on a local runtime, read and write its values for tests. Use when the task is to build, change, inspect or test a TwinCAT 3 project or a Beckhoff PLC program, or when the user mentions TwinCAT, Beckhoff, XAE, ADS, TwinCAT HMI, .tsproj, .plcproj or .TcPOU files.
---

# TwinCAT 3, scripted

Proven on build 4026.29 with the user-mode runtime: everything in "The loop", with projects in ST, SFC, FBD and ladder, a compiled library, and operator pages. Never on a real controller.
`reference/findings.md` says for every fact whether it is proven, from the manual, or untested.

TwinCAT's engineering tool, the XAE Shell, has an official COM interface, the Automation Interface. One PowerShell process
stays attached to it in the desktop session (the "host") and gets its commands as text. Programs are text files that you write.

## Setup

- Windows 11 (the only one used) with TwinCAT 3.1 build 4026 and the user-mode runtime. In a virtual machine: `reference/virtual-machine.md`.
- A user logged on at the screen; the shell needs a desktop.
- The scripts run on another machine and reach that one through a Proxmox guest agent: this is what was used. Over ssh, or on that machine itself in Git Bash:
  written, untried (`scripts/config.sh`).

## The loop

```
scripts/tc.sh check                 # what is installed
scripts/tc.sh start                 # the host; attaches to a running shell or starts one
scripts/tc.sh new demo              # solution with one PLC project
scripts/tc.sh open demo             # later: open that solution again
scripts/tc.sh sources my_program    # text files into the project
scripts/tc.sh build                 # check all objects, build, error list
scripts/tc.sh load <AMS NetId>      # activate on the runtime, download, start
scripts/tc.sh test <AMS NetId> my_tests.py      # tests with values, pass or fail; needs Python and pyads there
```

## Operator page (TwinCAT HMI)

```
scripts/tc.sh hmi page.py <AMS NetId>                  # project if there is none, page, symbols, histories, build
scripts/tc.sh hmi-shot shot.png 1600x900 page.steps    # the running page: clicks, checks, pictures; exit code 1 if one failed
```

- `page.py` draws with `scripts/hmi_page.py` (its head has the calls). Values: `{MAIN.x}`; an expression starts with `=`.
- The steps are described in `scripts/win/hmi.ps1`: `click`, `type`, `until`, `text`, `shot`, `wait`, `js`. Errors of the page are printed too.
- Look at every picture. Then prove the page against the PLC: click, and check the value that must follow.
- The page runs on the engineering server of the open project, for tests on that machine. Publishing it is not covered.
- One faceplate for many devices: `Control` and `use()` in `hmi_page.py`. A second view: `open_view()`.

## Library

```
scripts/tc.sh lib-save DevLib 1.0 MyCompany     # the open PLC project as a compiled library, installed on that machine
scripts/tc.sh lib-use DevLib 1.0 MyCompany      # reference it in the open project; again after every lib-save
scripts/tc.sh lib-use Tc2_Utilities '*' 'Beckhoff Automation GmbH'   # a library of TwinCAT: local time, time zone
```

**`lib-save` removes the template's `MAIN` and `PlcTask` from the open project** (a library has none) and saves it. Run it in a project made for the library.
It refuses, and changes nothing, when `MAIN` has anything in it or `PlcTask` calls another program.

Values that must survive a restart are `PERSISTENT` inside the block. Guard every REAL that a client can write against NaN, inputs and memory: `reference/findings.md`.

## Tests

- `PARALLEL = True` in the test file and names `test_<lane>_<name>`: the lanes run at the same time. Two lanes must not write the same values.
- **Keep one call under two minutes**: contact with the machine is lost more often in a long one, and a call ends at 600 s. Split with a pattern:
  `tc.sh test <AMS NetId> tests.py '_(1|2)$'`. One call after the other, never two test runs at a time on one PLC.
- `tc.sh testlog` prints what the last test run said, also after lost contact.
- Exit code 75, `NOT JUDGED`: contact was lost or the time was up. It says nothing about the program. The command has already repeated itself
  once where that was safe. Look at `tc.sh ads <AMS NetId> state` first: a PLC stopped by an exception looks the same.

## Sources

- `*.st`: IEC text, any number of objects in a file; the head of `scripts/st2tc.py` describes the format.
- `*.TcPOU`, `*.TcGVL`, `*.TcDUT`: TwinCAT's own files, taken as they are.
- `*.json`: a step sequence (SFC) as a list of steps and transitions, turned into a chart by `scripts/sfc.py`; the form: `reference/sfc.md`.
- `*.json` with `networks`: a function block diagram or ladder, turned into a diagram by `scripts/netw.py`; the form: `reference/netw.md`.
- `*.xml`: PLCopenXML.
- `scripts/check_src.py` refuses broken files before the shell gets them: the shell is reported to swallow them silently.
- Step flags are not visible over ADS: copy `Step.x` to a variable for a test or a page.

## By hand

- **The 7-day trial licence asks for a security code. A person types it**, at the first activation and about every 7 days.
  Never read or answer that dialog by script: tell the user that it is due and wait.

## Rules

- One command at a time.
- When a command does not end normally, go by its message (a script of your own may exit with the same codes). **Never send it again before you have looked**: a second
  `sources`, `load` or `lib-save` is a second change.
  - `MAY HAVE STARTED` (121): contact was lost or the answer could not be read. The command may have run. Wait two minutes, then look at what it was meant to change: `tc.sh status`,
    `tc.sh last`, `vm.sh shot`, for a load `tc.sh ads <AMS NetId> state`. Send it again only if it did not happen. No answer still: tell the user and stop.
  - `ALREADY STARTED` (126), `WRONG ANSWER` (125): it ran or may have run, its output is lost. Look in the same way. `NO ANSWER` (125): it did not parse or did not start.
  - `TIMEOUT` (124): it still runs. A dialog may be waiting: `tc.sh dialog list`. Its output comes later with `tc.sh last`, which shows the output of the last command as often as you ask.
  - `REFUSED` (122, 123): nothing started. 123: a person works on the desktop; wait. 122: the desktop is not on the console: `tc.sh console`.
  - `BUSY` (125): nothing started, the previous desktop script still runs. If it hangs: `vm.sh stopui`.
  - `nothing was started` (1): refused before the command reached the machine (no such VM, no guest agent set up, no connection). `nothing was run` (125): see the reason after it.
    A VM that is off says `MAY HAVE STARTED`, because the host says the same when it goes off during a command.
- A person may be on the desktop over remote desktop. Over Proxmox and ssh the scripts then refuse to click (in Git Bash on the machine itself
  nothing checks that): wait, do not force it. After they
  have left: `tc.sh console` (`reference/virtual-machine.md`).
- Never change project files on the disk while the solution is open in the shell. (`tc.sh hmi` does it for the page file: do not have it open.)
- The HMI project's `Server/TcHmiSrv/*.json` hold private keys: never print or copy them.
- A build that passes is not enough: `tc.sh build` also looks for unreadable objects. Do not build another way.
- `load` replaces what runs on the target. Check that the AMS NetId is the test runtime, never a plant.
