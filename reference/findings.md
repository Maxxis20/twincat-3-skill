# Findings

Marks: **proven** = seen to work on the one installation used, build below; **manual** = from Beckhoff's documentation;
**reported** = measured by somebody else; **untested** = our expectation.
Installation: build 4026.29.0 on Windows 11 Pro 26300 in a Proxmox VM.

## Installation

- **proven**: `TwinCAT-Package-Manager-CLI-Setup.exe /quiet /norestart` installs the package manager; its runtime mode was `UM` by itself.
- **proven**: with `tcpkg config set -n useTcXaeShell64`, `tcpkg install` of these four from a local folder feed, `-y`, ends without a dialog and
  without kernel drivers: `TwinCAT.Standard.XAE`, `TC170x.UsermodeRuntime.XAR` (both 4026.29.0), `TE2000.HMIEngineering.XAE` 14.20.2,
  `TF2000.HMIServer.XAR` 14.20.0. 179 packages, 4.7 GB. Restart Windows afterwards.
- **proven**: the folder feed: `tcpkg download <workloads> -o C:\TcFeed --v3 -y` (the folder must exist), then
  `tcpkg source add -n Local -s C:\TcFeed --priority 2` (a priority number can be used once). After that no login is needed.
- **proven**: `tcpkg source add ... --password-stdin` stores the password encrypted, the account name in clear, in
  `C:\ProgramData\Beckhoff\TcPkg\appsettings.json`; `tcpkg source remove` clears both there. The log keeps the account name.

## Runtime

- **proven**: after the restart the user-mode runtime runs by itself (`TcSystemServiceUm`, folder `UmRT_Default`).

- manual: the user-mode runtime (TC1700) runs the same program as a Windows process, without real time. Base time 1 ms or
  slower, no EtherCAT, no promise about the order of tasks. [Manual](https://download.beckhoff.com/download/Document/automation/twincat3/TC170x_TC3_Usermode_Runtime_EN.pdf)
- manual: chosen at installation as `XarMode` = `UM`, from 4026.21.
  [Page](https://infosys.beckhoff.com/content/1033/tc3_installation/20830884491.html)
- **proven**: it is the shell's target `<Local>`; `tc.sh load` activates, downloads and starts there. Its AMS NetId is `AmsNetId` in
  `C:\ProgramData\Beckhoff\TwinCAT\3.1\Runtimes\UmRT_Default\3.1\TcRegistry.xml` (hexadecimal, two digits a number).
- **proven**: a user-mode runtime is told apart by the device name on ADS port 200, `RTime(Um)`. The way in the manual (port 200, group 0x700,
  offset 0x2) answers "invalid index group" in 4026.29. `ads.py` writes only where that name is found.
- **proven**: a task of 10 ms kept its rate within 5 % over 5 s on an idle machine.
- **proven**: values by symbol name over ADS port 851 with the Python package `pyads` on the same machine, without a route. TIME comes as
  milliseconds.

- **proven**: `TIME()`, `LTIME()` and `F_GetSystemTime()` all follow the cycles of the user-mode runtime and ran 5 to 8 % slower than the
  wall clock. A test that judges a delay counts PLC cycles, not its own seconds.
- **proven**: a comparison with a NaN is an exception, `0xc0000090 FPU invalid operation`, and **stops the whole PLC** (ADS state 6). Check a
  REAL from outside by its bits first: `(pBits^ AND 16#7F800000) < 16#53800000`. An input can be set to NaN over ADS.
- **proven**: an overflow stops the PLC the same way: 3E38 is a number, but `Kp * Err` with it is not. That is why the check above refuses everything from 2^40
  (1.1E12) on, not only NaN and infinity (`16#7F800000`). Test a block with 3E38 in every input and parameter too.
- **proven**: to test that, stop the PLC (`write_control`, state 6), write the NaN, restart TwinCAT: what is in memory then is retained. In a running PLC the guard
  repairs it before the restart, and the test proves nothing.
- **proven**: a model or another block that is called before the guard of a parameter reads the NaN first. Let others read a checked copy (an output of the block).
  `AND` does not protect: both sides are worked out, so `OpMode = 1 AND OpPos > 0.0` stopped the PLC with NaN in `OpPos` although the mode was 2.
- **proven**: a condition worked out before the call of a step chart belongs to the step before: on the change of a step it is one pass old, and the chart takes it.
  A dose was judged by the weight of the dose before. Compare times inside the chart, and let a step that judges a value wait one pass (`rTime >= 0.15 AND ...`).
- **proven**: after a stop by an exception the next `load` ended with "login failed", but the restart in it had cleared the stop: a second `load` ran. The message box
  of that first load ("Target system reports a fatal error ... 1809") stayed open behind it and held the next `build` for ten minutes: take a screenshot right away. There is one box for each such
  load, one behind the other: look again after the click.
- **proven**: a NaN in a `PERSISTENT` variable stops the PLC again in the first cycle after a restart of TwinCAT, and a download does not cure it. The way out: write a good
  value over ADS while the PLC is stopped (state 6), then `load`. So a block puts every REAL parameter back to its last good number before it compares anything
  (keep a copy, test the bits, copy back; for what clients write at any moment, use only the copy: next entries), and a block that reads the parameters of another one before that one's call needs the same guard.
- **proven**: over ADS a client can write the inner variables of a block too: an integral, a filter, the time in a delay, a compiled library's block included. Guards on
  the inputs do not see that. Check the memory at the head of the call, before the first comparison, and let it start again from a copy, the feedback or the last output. Starting
  from 0 shuts a valve; a start time that is forgotten allows one start too many.
- **proven**: a guard has a limit, and the limit must be above the largest value that may rightly be there (running seconds of 30 years, an energy counter). Test that value too. Show it
  when a value was replaced: a signal that is no number must not just freeze.
- **proven**: an ADS write can land in the middle of a PLC cycle (user-mode runtime), after the guard has checked a number and before it is used. NaN written into the 72 set values of
  a program whose guard repaired them in place stopped it within the first 72 writes while its cycle was made long. **A copy closes that for set values**: read the set value once per cycle into a private
  variable, check what was read, use only the copy; 8000 such writes did not stop the same program. The same inside a block: a device library that put the last good number back into its pins and then read
  the pins stopped after 41 writes (a lab run, that version is not shipped); with one read per call and only the copy used, 6800 did not stop it. The same holds for outputs that a block reads back: 748 writes stopped it (lab run too). Work an output out in a variable and write the pin last. Variables of `VAR_TEMP` have no ADS symbol: a good place for both, and for array indexes. But in an ACTION the `VAR_TEMP` of its program read as 0, without an error of the build: write such code inline. Counters in the `VAR_TEMP` of a block that were never set started from 0 in every call here (an alarm list counted right for hours); it is not known whether that is guaranteed, so set them. A `VAR_IN_OUT` of a block has an ADS symbol that gives the value it refers to (index group 0xF016), not the address. **A number that is finite can be as bad as a NaN**: 1E11 written into the memory of a set value ramp stays above the limit for thousands of years. Give each memory the range of its function in every call. A 32-bit read cannot be torn. It does not help the inner variables of blocks: let clients
  write set values and buttons only, and in a test write inner values while the block under test stands still, or the result is chance.
- **proven**: a slow filter or integral with its memory in REAL stands still. `Y := Y + (X - Y) * TS / TAU` with 900 s stopped 0.04 K before its input in a cycle of 10 ms and 0.86 K before it at 1 ms;
  a PI with TI 600 s at 1 ms did not integrate at all from 90 %. Tests with a faster clock do not show it. Keep such memories in LREAL, and test the block alone with its real times, many calls in a cycle.
- **proven**: an array index out of range and a division by zero stop the PLC as well. Every whole number that a client can write and that ends in an array index (a step, a place in
  a ring, a chosen device) needs a `LIMIT` right before its use, and every divisor a lower limit: a filter time of -1 s made one zero.
- **proven**: a limit parked at a huge number, 1E30, falls to such a guard: it is thrown away and the default is in force again. Say so in the upgrade note, or park at 1E11.
- **proven**: a "last good" copy starts with the default of its pin, not with 0: else a pin that is no number in the very first call becomes 0.
- **proven**: loading a changed program right after such a stop failed once with `AdsError 1809, symbol version invalid` in a message box that
  UI Automation does not list. The box holds the host: look at a screenshot, confirm it, `load` again.
- **proven**: a persistent copy of a set value is lost at a restart when the pin it follows is not persistent: the first pass takes the pin's 0 over the kept value. Set the pin
  from the copy first.
- **proven**: a sequence that waits for "all complete" or "all stopped" in one and the same moment hangs when a person operates one machine meanwhile. Latch what has happened.

## Engineering

- **proven**: `tc.sh start` starts the 64-bit shell as `TcXaeShell.DTE.17.0`; the first start took about 1.5 minutes, no dialog.
- **proven**: the driver (STA thread, message filter, `SuppressUI`, `SilentMode`) makes a project, imports, builds and loads without a click.
- reported: dialogs still appear in silent mode, for example for a missing licence, and block every call.
  [Source](https://github.com/janwillner/TwincatMCP)
- reported (4026.22): a file that is not well-formed is imported as an item of type 0, without a message, and the build passes.
- reported: two methods of one name in one block crash the shell.
- **proven**: a task holds an item with the name of the program it calls (type 650). Deleting by name alone deletes that one too; the build
  still passes and the program never runs. `build` refuses a task that calls nothing (that refusal itself: untested).
- **proven**: objects that nobody calls are checked only by `CheckAllObjects`; the build after it empties the error list. Read the list
  between the two.
- **proven**: reading the error list from Windows PowerShell needs `envdte.dll`, `envdte80.dll` and `Microsoft.VisualStudio.Interop.dll` of the
  shell, loaded before a small C# helper is compiled.

### Library

- **proven**: a compiled library by script (`tc.sh lib-save`): title, version, company and namespace through `ConsumeXml` of the PLC project,
  `CheckAllObjects`, `SaveAsLibrary(file, true)`, which also installs it. The template's MAIN and task go first. `SaveAsLibrary` refuses a file that
  exists. `AddLibrary(title, version, company)` references it; a library saved again under the same version needs the reference made anew.
- **proven**: `VAR_INPUT PERSISTENT`, `VAR_OUTPUT PERSISTENT` and `VAR PERSISTENT` inside a library block come back after a restart of
  TwinCAT, and the caller declares nothing. A start value at the instance (`P01 : LibMotor := (OpMode := 2)`) does not overwrite them. The other
  side of it: a start value changed later never arrives by a download, not even in an instance kept only as the reference for a cold start. Write it once over ADS. A real
  power loss is untested.
### Program and tests

- **proven**: the words of the IL language are reserved in ST as well, whatever the case: `S`, `R`, `ST`, `STN`, `AT`, `LT` as a variable or `Add`
  as a method do not compile, and one such name gave some 380 follow-on errors. `check_src.py` refuses them before the shell sees the file.
- **proven**: names of standard functions are taken as well: an instance called `Log` gave 347 errors, a method `Add` does not compile. `check_src.py` refuses
  them. The access words too: a variable `Final` gave 28 errors. An instance hides a global list of the same name: with a loop called `C`, `C.nGroups` of the list `C` was not found.
- **proven**: tests of slow plants. A function block that takes its time step as an input (no TON, no clock) can be called many times in a cycle: seven
  days of a pumping station ran in 64 s beside six other tests. Keep separate copies of the plant for tests, one for each test lane. A copy goes back to its cold start
  with `MEMCPY` from an instance that is never called.
- **proven**: a division by zero stops the whole PLC ("FPU zero divide", state 6), and `IF x > 0 AND a / x > b` does not protect it: `AND` works out both
  sides. Use `MAX(x, small)` or an `IF` of its own. The error list of the shell keeps the message after the repair: look at its time.
- **proven**: false alarms show in long runs without any fault put in. Latch every alarm in the test program: the state at the end and a ring of the last
  changes say nothing about the days before.
- **proven**: messages of the runtime stay in the error list of the shell for long and are no build errors; `build` and `hmi` tell them apart by
  the time stamp and the `'sender' (port):`.
- **proven**: a restart test can test nothing. Test copies with `Cold : BOOL := TRUE` wiped themselves at every start, and the test passed. Declare it without a start
  value, let the second run find out that it is the second, and compare values that differ from the start values.
- **proven**: a clock that sums up cycles stands still while the controller is off. For times that go on without it (contact, "clean until") keep the last wall
  clock time `PERSISTENT` (`FB_LocalSystemTime` of Tc2_Utilities) and add the difference once, when `bValid` comes after the start.
- **proven**: a format with decimals is `LREAL_TO_FMTSTR(x, 2, TRUE)` of Tc2_Utilities; `REAL_TO_FMTSTR` does not exist. `FB_FileOpen`, `FB_FilePuts` and `FB_FileClose` are
  in Tc2_System; a file in the boot folder needs no share.
- **proven**: reading finds what tests do not. Have the blocks read by somebody who only reads them, with the list of tests, also after all tests have passed, and
  the repairs once more: repairs make new faults. Run a new test against the old blocks first: it must fail there.

- **proven**: do not limit the integral of a PID controller. After Manual to Auto with a large error the right integral lies far outside the output range; a limit makes one bad sample move the output by up to 50 %
  for the time of `Ti`. Anti-windup by standing still is enough. On the way to Auto start the D part at 0 and set I = Out - P: with D in it, a kick from just before is cancelled for good (82 % measured).
- **proven**: compare a controller with a plain one inside the PLC, both called in one loop with the same measurement and a jump of exactly one call. It finds what tests from a client miss, and has no tolerance to argue about.
- **proven**: a memory that a client must not move is kept three times; two copies that agree win. Working it back from the output fails when the output is at its limit.
- **proven**: a write by a client between the check and the write of the block (two instructions) can still be lost: 5 of 54 285 in a block that runs without a pause.
- **proven**: after a command that ran into its timeout, the guest agent of a virtual machine may answer a later command with the old result. Check for a mark of your own in every answer before the next step.

## Step sequences (SFC)

- **proven**: no two underscores in a row in an IEC name. A step whose name ends in `_` gets the action `x__entry`, and the build fails.
- **proven**: a condition worked out before the call of the chart belongs to the step that was active before it. After a change of step it is one pass old: ask for the
  step in the condition (`nStep = 3 AND ...`), and test a hold in the very pass in which work ends.

- **proven**: PLCopenXML goes in with `PlcOpenImport(file, 1, '', true)`; option 1 replaces an object of the same name. The chart opens in the
  editor and is saved in TwinCAT's own form. Steps, alternative and parallel branches, jumps, a branch whose legs all end in a jump.
- **proven**: entry, main and exit actions come from the step attributes in the vendor data; the times of `D` and `L` are right (800 ms and
  500 ms measured in the PLC).
- **proven**: an entry action runs once. An action with `P` runs twice: at the start of the step and once more after its end.
- **proven**: the qualifiers `P1` and `P0` are refused ("'P1' is not a valid qualifier"): use entry and exit actions.
- **proven**: the declaration is taken from the plain text (`InterfaceAsPlainText`), not from the structured one.
- **proven**: a chart has no supervision that holds a step, so the calling block does it: gate every transition with "no alarm". Pause the
  supervision in the cycle of a reset, or an alarm whose cause is still there comes back at once.
- **proven**: step flags (`Step.x`) can be read in the PLC, also from outside the block, but are not visible over ADS. Copy them to variables.

## Function block diagrams and ladder

- **proven**: both go in as PLCopenXML, build, open in the editor as diagrams and run (`scripts/netw.py`). A controller of 23 networks gave the
  same settled values in FBD, ladder and ST.
- **proven**: the vendor element "FBD Implementation Attributes" may stand once in a sheet, at its start. At a later network the build fails with
  "Unexpected token 'Implementation' found".
- **proven**: titles and comments of FBD networks are in the `.TcPOU` file, but the editor did not show them. In ladder it shows them.
- reported, not tried: a ladder contact in front of a parallel group or a box compiles, and the network then does not open. `netw.py` draws
  a box instead.
- **proven**: a time factor in the program (seconds since the last cycle, times 10) makes slow plants testable in minutes.

## Licence

- **proven**: one security code, typed by a person, covers every licence ticked on "Manage Licenses" at that moment, also those of products that are
  not installed yet; TC1701 and TC1702 of the user-mode runtime are offered as trials too. The file is `TrialLicense.tclrs` in the runtime's folder
  `3.1\Target\License`.
- manual: 7-day trials, as often as wanted, offline; a security code is typed each time.
  [Page](https://infosys.beckhoff.com/content/1033/tc3_licensing/3510308491.html)

## Operator page (TwinCAT HMI, TE2000 14.20)

- Choice: TwinCAT HMI before the PLC visualisation. Reason: its pages are HTML text and it has trends; the web client of the
  PLC visualisation needs Windows IIS and is harder to write from a script. The PLC visualisation was not needed.
- **proven**: a project from the template `StarterPrj_PackagesConfig`, a package from the offline folder of the installation, a build: all
  through the shell's interface, without a click and without internet. PowerShell cannot read the HMI project's object; compiled C# can.
- **proven**: with an HMI project in the solution the TwinCAT project is not always project 1. Look for the `.tsproj`.
- **proven**: a `.view` file can be written over on the disk while the solution is open and the page is not open in the editor.
- **proven**: the open project runs its own server on port 3000 of the loopback address. A local client needs no login there. It takes commands over a
  WebSocket: `ADS.Config::RUNTIMES::PLC1::NETID` for the PLC's address, `AddSymbol` to map a symbol. It saves both in the project.
- **proven**: a symbol that is not mapped gives error 513. A misspelt one is refused by `AddSymbol`; `tc.sh hmi` then ends with code 1.
- **proven**: the running page is `liveview_<id>.html`, written by the build. The server's root shows its own status page.
- **proven**: `%s%PLC1.MAIN.x%/s%` is a live value, `%f% ... %/f%` an expression around it (`? :`, `+`, `!`, `&&`, `.toFixed(0)`).
- **proven**: a button's `WriteToSymbol` needs its value as an object, `{"objectType": "StaticValue", "value": 1}` or
  `{"objectType": "Symbol", "symbolExpression": "..."}`. A bare number gives `E_NOT_SUPPORTED`, and only in the browser's console.
- **proven**: the trend needs the package `Beckhoff.TwinCAT.HMI.SqliteHistorize`, each symbol in its `historizedSymbolList`, and in the
  chart the bare name `PLC1.MAIN.x`, without `%s%`.
- **proven**: pictures and mouse clicks with Edge headless over its debugging port. `TCHMI_ENGINEERING` must read `false` before the page
  starts (community source; not tried without). Edge does not start for the SYSTEM account: run it as the user.
- **`Server/TcHmiSrv/TcHmiSrv.Config.default.json` holds the server's private keys.** Never print it, never copy it out, never commit it.
- **proven**: a shared faceplate is a user control (`.usercontrol` with its `.usercontrol.json`) in a `TcHmiUserControlHost`. The block goes in
  as one parameter of type `tchmi:general#/definitions/Object`; inside, `%pp%Dev::OpMode%/pp%` reads and writes an element. With type `Symbol` the
  elements are not found. A write changes only that element in the PLC, not the whole block. A Boolean needs a Boolean parameter.
- **proven**: the framework puts the name of the host in front of the ids inside (`FpP01.bReset`), also where a label reads the same. A control
  with the name of its view stops the view from loading: "Duplicate control names found". `hmi_page.py` refuses both.
- **proven**: a parent with visibility `Hidden` does not hide a child that is `Visible`: it stays in place and takes the clicks. Use `Collapsed`.
- **proven**: a `Hidden` button also does its work when the empty place is clicked, and covers what lies under it. `hmi_page.py` writes `Collapsed` for
  everything with `when`.
- **proven**: a curve without a historian: `TcHmiPolyline` with its `points` bound to a STRING of the PLC ("0,150 3,148 ..."). 240 points in a text of some 2000
  characters followed a running test. `polyline()` in `hmi_page.py`.
- **proven**: the colour of the number in a `TcHmiNumericInput` is `data-tchmi-value-color`; `text-color` does nothing there, and on a dark page the number
  cannot be read. In `hmi_page.py`: `p.number(..., value_color={"color": "#1f2933"})`.
- **proven**: a light / dark switch: draw every page twice from the same code with other colours (`Desktop`, `Light`), the button does `localStorage.setItem(...)` and
  `TcHmi.View.load('Light.view')`. The first view looks into `localStorage` in the trigger `<control>.onAttached` and goes on to the other one. Values of the page
  (`%i%...%/i%`, such as which pop-up is open) stay over the change.
- **proven**: SVG with `<animate>` in a `TcHmiHtmlHost` moves in the browser alone, without a value from the PLC (`flow()` in `hmi_page.py`).
- **proven**: a page test that looks for a control while a view loads gets `undefined`: write `TcHmi.Controls.get('x')?.getText()`.
- **proven**: `TcHmiNumericInput` cuts the digits it does not show and does not round: 1.6667 stands there as 1.66, and a typed 0.95 comes back from
  a REAL as 0.94. `data-tchmi-decimal-precision-mode="Round"` rounds; `hmi_page.py` sets it. A number above the box's highest value is not written.
- **proven**: symbols are mapped for a block with its elements, but `aLine[1].Text` was not accepted: give the page single variables.
- **proven**: a block that goes into a user control as an object parameter needs nested start values for what the page reads from it. Without them the
  browser reports errors until the first values arrive. `hmi_page.py` writes them. A parameter of a user control must not be called `Kind`.
- **manual** and seen: a red vertical band in a trend is an error range (`ErrorMarkingColor` of the trend control): the server stored an error code instead of a
  value, at every download and restart of TwinCAT. For a clean picture let the whole time span pass after the last one.
- **proven**: after `tc.sh open` the page answers only when `tc.sh hmi` has run. Its first start can take longer than the 30 s that `hmi-shot` waits ("THE PAGE DID NOT START"): repeat it.
- **proven**: a trend on a dark page needs its own colours: `trend(..., ink=, ground=)` sets the axes, `sections-background-color`, `grid-background-color` and also
  `background-color`; without the last a white frame stays around the chart.
- **proven**: `TcHmi.View.load` shows a second view. Its trends never ask the server for data until `setStart` is called while they are
  visible; `open_view()` in `hmi_page.py` does that.
- **proven**: one pop-up for many devices without a hidden host for each: a click runs `TcHmi.ControlFactory.createEx('TcHmi.Controls.System.TcHmiUserControlHost', 'Pop',
  {attributes}, view)` and `view.addChild(...)`; `destroy()` closes it. The controls inside are called `Pop.<id>`.
- **proven**: a user control with one flat struct as its parameter serves a whole machine with a state diagram: 224 controls, open in about a second. Things that move on a
  conveyor: an SVG with `animateTransform` in `p.html`, one for each pace, shown by a condition.
- **proven**: a page is served in cycles in which the program does no pass (a model with its own clock). A NaN written into the memory of a block met a comparison in the method
  that only prepares the page, and stopped the PLC. Every method that is called on its own needs its guard at the head, before the first comparison.
- **proven**: one page test has 110 s (`tc.sh hmi-shot`). Longer ones: split them, each starts where the last one left the plant. Let the test check that its
  preparation ran, or it says OK on an empty page.
- untested: publishing to the separate HMI server (TF2000), users and logins.
