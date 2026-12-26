#!/usr/bin/env bash
# tc.sh - drive TwinCAT 3 engineering (XAE Shell) through the Automation Interface, without clicking.
# What is proven: reference/findings.md.
#
#   tc.sh check                       Windows, VBS, TwinCAT packages, shell, user-mode runtime, host
#   tc.sh console [force]             put the desktop back on the console after a remote desktop, screen size too
#   tc.sh start [ui|noui]             start the host process; it attaches to a running XAE Shell, else starts one
#   tc.sh run '<powershell>' | - [s]  PowerShell in the host: $dte $sln $sm $plc $iec, Tc* functions; wait up to s (300)
#   tc.sh new <name>                  new solution <work>\prj\<name> (TC_PRJ: another folder, see config.sh) with one PLC project
#   tc.sh open <name>                open the solution <work>\prj\<name> again
#   tc.sh sources <folder>            <folder>/src or <folder>: *.st (through st2tc.py), *.Tc???, *.xml (PLCopenXML),
#                                     *.json (a step sequence through sfc.py, FBD or ladder networks through netw.py)
#   tc.sh build                       check all objects, build, print the error list; exit code 1 on an error
#   tc.sh cycle <ms>                  cycle time of the PLC's task
#   tc.sh lib-save <title> <version> <company>   the open PLC project as a library: check, save, install on that machine.
#                                     For a project made for the library: it REMOVES the template's empty MAIN and PlcTask, and refuses when they are in use
#   tc.sh lib-use <title> <version> <company>    reference that library in the open project; one of TwinCAT: lib-use Tc2_Utilities '*' 'Beckhoff Automation GmbH'
#   tc.sh load <AMS NetId>            activate on that runtime, restart it, download, start
#   tc.sh ads <AMS NetId> state | read <symbol> ... | write <symbol>=<value> ...      see ads.py
#   tc.sh test <AMS NetId> <file.py> [regex]   tests with values on the runtime, all or those whose name matches; exit code 1 if one did not pass
#   tc.sh testlog                     what the last test run printed, also one whose contact was lost or that still runs
#   tc.sh show <object>               open a block of the open project in the editor, e.g. for a picture with vm.sh shot
#   tc.sh hmi <page.py> <AMS NetId>   operator page in TwinCAT HMI: project, page (see hmi_page.py), symbols, histories, build
#   tc.sh hmi-shot <file.png> [WxH] [steps]   picture of the running page, after clicks and checks (steps: see win/hmi.ps1)
#   tc.sh dialog list | press "<title part>" "<button>" [wait s]
#   tc.sh status | last | stop        the host's state / output of the last command, also one given up on / stop the host
#
# test and hmi-shot end with 75, NOT JUDGED, when contact was lost or the time was up: they repeat once where that is safe.
# One command at a time. The trial licence dialog with its security code is for a person: never answer it by script.
set -euo pipefail
S=$(cd "$(dirname "$0")" && pwd); . "$S/config.sh"
SCREEN=${TC_SCREEN:-1600x1200}; W=$TC_WORK; H="$W\\host"

# PowerShell on the TwinCAT machine with $H (host folder) and $alive (is the host process there) set
hps() { "$S/vm.sh" ps "\$H='$H'; \$W='$W'; \$alive=\$false; if(Test-Path \"\$H\\host.pid\"){ \$p = Get-Process -Id (Get-Content \"\$H\\host.pid\") -ErrorAction SilentlyContinue; \$alive = [bool](\$p -and \$p.Name -eq 'powershell') }
$1" "${2:-120}"; }

hrun() { # hrun <script> <seconds>: give the host a command file, wait, print its output, return its exit code
  local secs=$2 id ps; [[ $secs =~ ^[0-9]{1,5}$ ]] || { echo "tc.sh: not a number of seconds: $secs" >&2; exit 2; }; id=$(date +%H%M%S)$$
  ps=$(cat <<'PS'
$c = "$H\cmd"
function alive { $p = Get-Process -Id (Get-Content "$H\host.pid" -ErrorAction SilentlyContinue) -ErrorAction SilentlyContinue; [bool]$p }
if(-not (Test-Path "$H\host.ready") -or -not (alive)){ 'the host is not running: tc.sh start'; exit 3 }
$t = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String([Console]::In.ReadToEnd()))
[IO.File]::WriteAllText("$c\$id.tmp", $t, (New-Object Text.UTF8Encoding $true)); Rename-Item "$c\$id.tmp" "$id.ps1"
$end = (Get-Date).AddSeconds($secs)
while(-not (Test-Path "$c\$id.done") -and (Get-Date) -lt $end){ Start-Sleep -Milliseconds 200; if(-not (alive)){ 'THE HOST PROCESS DIED'; exit 5 } }
if(-not (Test-Path "$c\$id.done")){ 'TIMEOUT, still running. A dialog may be waiting: tc.sh dialog list; later: tc.sh last'; exit 124 }
Get-Content "$c\$id.out" -Encoding UTF8; $rc = [int](Get-Content "$c\$id.done")   # both files stay: this answer may get lost on its way, then tc.sh last has it
Get-ChildItem "$c\*.out","$c\*.done" | ? { $_.LastWriteTime -lt (Get-Date).AddDays(-1) } | Remove-Item -Force -ErrorAction SilentlyContinue; exit $rc
PS
)
  printf '%s' "$1" | base64 | tr -d '\n' | "$S/vm.sh" pipe $((secs + 30)) "\$H='$H'; \$id='$id'; \$secs=$secs
$ps"
}
putdir() { # putdir <folder> <name>: all its files as one archive to <work>\<name>, whose old content goes
  "$PY" -c 'import sys, zipfile, pathlib as p
with zipfile.ZipFile(sys.argv[2], "w", zipfile.ZIP_DEFLATED) as z:
    for f in sorted(p.Path(sys.argv[1]).iterdir()): z.write(f, f.name)' "$1" "$1.zip"
  "$S/vm.sh" put "$1.zip" "$W\\run\\$2.zip"; rm -f "$1.zip"
  hps "\$d = \"\$W\\$2\"; Remove-Item \$d -Recurse -Force -ErrorAction SilentlyContinue; if(Test-Path \$d){ throw \"\$d is in use\" }; Expand-Archive \"\$W\\run\\$2.zip\" \$d"; }
judged() { # judged <what its command line in the guest contains> <command...>: run a test. When contact is lost (exit codes of vm.sh, 255
  # of ssh) nothing is known about the target: wait until the first run has ended there, repeat once; lost again or time up: 75, NOT JUDGED
  local mark=$1 try rc n left end; shift
  for try in 1 2; do
    rc=0; "$@" || rc=$?
    case $rc in 121|124|125|126|255) ;; *) return $rc;; esac
    echo "contact lost or time up (exit $rc): no judgement about the target" >&2
    left=; end=$((SECONDS + 240))
    for n in $(seq 1 40); do
      [ $SECONDS -lt $end ] || break
      left=$(hps "'left ' + @(Get-CimInstance Win32_Process | ? { \$_.ProcessId -ne \$PID -and \$_.CommandLine -like '*$mark*' }).Count" 60) || left=
      [ "$left" != "left 0" ] || break; sleep 5
    done
    [ "$left" = "left 0" ] || { echo "NOT JUDGED: the first run has not ended there, so it was not repeated. Does the PLC still run: tc.sh ads <id> state" >&2; return 75; }
    [ $rc != 124 ] || { echo "NOT JUDGED: it takes longer than one call may; split it" >&2; return 75; }
    [ $try = 2 ] || echo "the first run has ended; repeating once" >&2
  done
  echo "NOT JUDGED: contact lost twice. What it printed: tc.sh testlog" >&2; return 75; }
arg() { local s=${1:-}; if [ "$s" = - ]; then cat; else printf '%s' "$s"; fi; }

case "${1:-}" in
  check) hps '"Windows " + (Get-CimInstance Win32_OperatingSystem).Version
"VBS status (0 = off): " + (Get-CimInstance -Namespace root\Microsoft\Windows\DeviceGuard -ClassName Win32_DeviceGuard).VirtualizationBasedSecurityStatus
if(Get-Command tcpkg -ErrorAction SilentlyContinue){ tcpkg list -i } else { "tcpkg: not installed" }
"shells: " + (@(Get-ChildItem Registry::HKEY_CLASSES_ROOT\TcXaeShell.DTE* -ErrorAction SilentlyContinue | % PSChildName) -join ", ")
"user-mode runtimes running: " + @(Get-Process TcSystemServiceUm -ErrorAction SilentlyContinue).Count' 180
     "$S/vm.sh" session || true
     "$S/vm.sh" put "$S/win/disp.ps1" "$W\\run\\disp.ps1"; "$S/vm.sh" ps '"screen: " + ((Get-CimInstance Win32_VideoController | % { "$($_.CurrentHorizontalResolution)x$($_.CurrentVerticalResolution)" }) -join ", ") + ", wanted '"$SCREEN"'"'
     "$0" status ;;
  console) "$S/vm.sh" console "${2:-}"
     "$S/vm.sh" put "$S/win/disp.ps1" "$W\\run\\disp.ps1"; "$S/vm.sh" ui "& '$W\\run\\disp.ps1' ${SCREEN/x/ }" 40 ;;
  start) mode=${2:-ui}; case $mode in ui|noui) ;; *) echo "tc.sh start ui|noui" >&2; exit 2;; esac
     "$S/vm.sh" put "$S/win/host.ps1" "$W\\run\\host.ps1"
     hps 'if($alive){ "the host runs already"; exit 3 }; Remove-Item "$H\host.ready","$H\host.failed" -ErrorAction SilentlyContinue'
     "$S/vm.sh" ui "Start-Process powershell -WindowStyle Hidden -ArgumentList '-NoProfile','-NonInteractive','-Sta','-ExecutionPolicy','Bypass','-File','$W\\run\\host.ps1','-Work','$W','-Mode','$mode'" 30
     hps '$end = (Get-Date).AddSeconds(180)
while((Get-Date) -lt $end -and -not (Test-Path "$H\host.ready") -and -not (Test-Path "$H\host.failed")){ Start-Sleep 1 }
if(Test-Path "$H\host.failed"){ Get-Content "$H\host.failed"; exit 1 }
Get-Content "$H\host.log" -Tail 1; if(-not (Test-Path "$H\host.ready")){ "not ready yet"; exit 124 }' 200 ;;
  run) hrun "$(arg "${2:-}")" "${3:-300}" ;;
  new) [[ "${2:-}" =~ ^[A-Za-z][A-Za-z0-9_]*$ ]] || { echo "tc.sh new <name>: letters, digits and _ only" >&2; exit 2; }
     hrun "TcNew '$TC_PRJ\\$2' '$2'" 300 ;;
  open) [[ "${2:-}" =~ ^[A-Za-z][A-Za-z0-9_]*$ ]] || { echo "tc.sh open <name>" >&2; exit 2; }
     hrun "if(-not (Test-Path '$TC_PRJ\\$2\\$2.sln')){ throw 'no solution $2' }; TcOpen '$TC_PRJ\\$2\\$2.sln'" 200 ;;
  sources) d=${2:?folder with the sources}; if [ -d "$d/src" ]; then d=$d/src; fi
     tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
     for f in "$d"/*.st; do if [ -f "$f" ]; then "$PY" "$S/st2tc.py" "$f" "$tmp"; fi; done
     for f in "$d"/*.TcPOU "$d"/*.TcGVL "$d"/*.TcDUT; do if [ -f "$f" ]; then b=$(basename "$f"); [ ! -e "$tmp/$b" ] || { echo "$b: also made from an .st file" >&2; exit 1; }; cp "$f" "$tmp/"; fi; done
     if ls "$tmp"/*.Tc* >/dev/null 2>&1; then "$PY" "$S/check_src.py" "$tmp"; fi
     po=$S
     for f in "$d"/*.json; do if [ -f "$f" ]; then gen=sfc.py; ! grep -q '"networks"' "$f" || gen=netw.py
       "$PY" "$po/$gen" "$f" --target twincat -o "$tmp/$(basename "$f" .json).xml"; fi; done
     for f in "$d"/*.xml; do if [ -f "$f" ]; then "$PY" -c 'import sys, xml.etree.ElementTree as E; E.parse(sys.argv[1])' "$f"; cp "$f" "$tmp/"; fi; done
     ls "$tmp"/* >/dev/null 2>&1 || { echo "no sources in $d" >&2; exit 1; }
     putdir "$tmp" src
     hrun "\$src = '$W\\src'"'; TcAttach
foreach($e in "TcDUT", "TcGVL", "TcPOU"){ $l = @(Get-ChildItem $src -Filter "*.$e" | % FullName); if($l.Count){ TcImport $l } }
Get-ChildItem $src -Filter *.xml | % { TcPlcOpen $_.FullName }
$dte.ExecuteCommand("File.SaveAll"); "saved"' 400 ;;
  build) hrun "TcAttach; TcBuild" 600 ;;
  cycle) [[ "${2:-}" =~ ^[0-9]+$ ]] || { echo "tc.sh cycle <ms>" >&2; exit 2; }; hrun "TcAttach; TcCycle $2" 100 ;;
  lib-save|lib-use) [[ "${2:-}" =~ ^[A-Za-z][A-Za-z0-9_]*$ && ( "${3:-}" =~ ^[0-9]+(\.[0-9]+){1,3}$ || "$1 ${3:-}" = "lib-use *" ) && "${4:-}" =~ ^[A-Za-z0-9\ _-]+$ ]] || { echo "tc.sh $1 <title> <version> <company>" >&2; exit 2; }
     f=TcLibSave; [ $1 = lib-save ] || f=TcLibUse; hrun "TcAttach; $f '$2' '$3' '$4'" 300 ;;
  load) [[ "${2:-}" =~ ^([0-9]{1,3}\.){5}[0-9]{1,3}$ ]] || { echo "tc.sh load <AMS NetId of the runtime>" >&2; exit 2; }
     hrun "TcAttach; TcLoad '$2'" 300 ;;
  ads|test) v=$1; shift; [[ "${1:-}" =~ ^([0-9]{1,3}\.){5}[0-9]{1,3}$ ]] || { echo "tc.sh $v <AMS NetId of the runtime> ..." >&2; exit 2; }
     "$S/vm.sh" put "$S/ads.py" "$W\\run\\ads.py"
     if [ $v = test ]; then "$S/vm.sh" put "${2:?file with the tests}" "$W\\run\\bench_tests.py"; set -- "$1" test "$W\\run\\bench_tests.py" ${3:+"$3"}; fi
     a=""; for x in "$@"; do a="$a '${x//\'/\'\'}'"; done
     j=; log=; [ $v = ads ] || { j="judged run\\ads.py"; log=" | Tee-Object -FilePath '$W\\run\\test.log'"; }
     $j "$S/vm.sh" ps "\$env:PYTHONIOENCODING = 'utf-8'; \$env:PYTHONUNBUFFERED = '1'; \$py = @(Get-Command python -ErrorAction SilentlyContinue | % Source) + @(Get-ChildItem 'C:\\Program Files\\Python3*\\python.exe' | % FullName) | ? { \$_ -notmatch 'WindowsApps' } | select -First 1
if(-not \$py){ 'Python with the package pyads is needed on the TwinCAT machine'; exit 2 }; & \$py '$W\\run\\ads.py' $a 2>&1 | % { \"\$_\" }$log; exit \$LASTEXITCODE" 600 ;;
  testlog) hps '$f = "$W\run\test.log"; if(Test-Path $f){ "test run, last line " + (Get-Item $f).LastWriteTime.ToString("HH:mm:ss"); Get-Content $f } else { "no test run yet" }' ;;
  show) [[ "${2:-}" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || { echo "tc.sh show <object>" >&2; exit 2; }
     hrun "TcAttach; \$d = Split-Path \$sln.FullName; \$f = @(Get-ChildItem \$d -Recurse -Include '$2.TcPOU','$2.TcGVL','$2.TcDUT' | % FullName); if(\$f.Count -ne 1){ throw ('objects named $2: ' + \$f.Count) }
\$dte.ExecuteCommand('File.OpenFile', '\"' + \$f[0] + '\"'); 'open: ' + \$f[0]" 60 ;;
  hmi) [[ "${3:-}" =~ ^([0-9]{1,3}\.){5}[0-9]{1,3}$ ]] && [ -f "$2" ] || { echo "tc.sh hmi <page.py> <AMS NetId of the runtime>" >&2; exit 2; }
     tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT; PYTHONPATH=$S PYTHONDONTWRITEBYTECODE=1 "$PY" "$2" "$tmp"
     putdir "$tmp" hmi; "$S/vm.sh" put "$S/win/hmi.ps1" "$W\\run\\hmi.ps1"
     hist=$(grep -q '"interval"' "$tmp/symbols.json" && echo "TcHmiPack 'Beckhoff.TwinCAT.HMI.SqliteHistorize'" || true)
     root=; [ "$TC_PRJ" = "$W\\prj" ] || root="'$W\\prj'"      # projects elsewhere: the page's project stays in the work folder
     hrun "TcHmiNew $root; $hist
TcHmiFiles '$W\\hmi'" 300
     "$S/vm.sh" ps "& '$W\\run\\hmi.ps1' map '$3' '$W\\hmi\\symbols.json'" 120
     hrun 'TcHmiBuild; $dte.ExecuteCommand("File.SaveAll")' 300 ;;
  hmi-shot) f=${2:?file.png}; g=${3:-1600x900}; [[ $g =~ ^[0-9]{3,5}x[0-9]{3,5}$ ]] || { echo "tc.sh hmi-shot <file.png> [width x height, e.g. 1600x900] [steps]" >&2; exit 2; }
     if [ -n "${4:-}" ]; then for x in $(awk '$1 == "shot" { print $2 }' "$4"); do [[ $x =~ ^[A-Za-z0-9_][A-Za-z0-9_.-]*\.png$ ]] || { echo "$4: shot $x: a plain name.png only" >&2; exit 2; }; done; fi
     "$S/vm.sh" put "$S/win/hmi.ps1" "$W\\run\\hmi.ps1"; js=
     if [ -n "${4:-}" ]; then "$S/vm.sh" put "$4" "$W\\run\\page.steps"; js="'$W\\run\\page.steps'"; fi
     rc=0; o=$(judged 'run\ui-' "$S/vm.sh" ui "Remove-Item '$W\\run\\page.png' -ErrorAction SilentlyContinue; & '$W\\run\\hmi.ps1' shot '$W\\run\\page.png' ${g%x*} ${g#*x} 4 $js" 110) || rc=$?; printf '%s\n' "$o"; case $o in *'PAGE OK'*) ;; *) [ $rc != 0 ] || rc=1;; esac; [ $rc != 75 ] || exit 75
     "$S/vm.sh" get "$W\\run\\page.png" "$f"
     if [ -n "$js" ]; then for x in $(awk '$1 == "shot" { print $2 }' "$4"); do "$S/vm.sh" get "$W\\run\\$x" "$(dirname "$f")/$x"; done; fi; exit $rc ;;
  dialog) shift; "$S/vm.sh" put "$S/win/dialog.ps1" "$W\\run\\dialog.ps1"
     a=""; for x in "$@"; do a="$a '${x//\'/\'\'}'"; done
     "$S/vm.sh" ui "& '$W\\run\\dialog.ps1' $a" 90 ;;
  status) hps '"host: " + $(if($alive){ "running" } else { "not running" })
if(Test-Path "$H\host.log"){ Get-Content "$H\host.log" -Tail 1 }
"XAE Shell processes: " + @(Get-Process TcXaeShell* -ErrorAction SilentlyContinue).Count' ;;
  last) hps '$c = "$H\cmd"; if(Test-Path "$c\*.run.ps1x"){ "still running"; exit }
$f = Get-ChildItem "$c\*.out" -ErrorAction SilentlyContinue | sort LastWriteTime | select -Last 1
if($f){ "output of the last command, ended " + $f.LastWriteTime.ToString("HH:mm:ss") + ", exit code " + (Get-Content ($f.FullName -replace "\.out$", ".done") -ErrorAction SilentlyContinue); Get-Content $f.FullName -Encoding UTF8 } else { "no output" }' ;;
  stop) hps 'if($alive){ Set-Content "$H\cmd\stop.ps1" ""; Start-Sleep 4; Get-Process -Id $p.Id -ErrorAction SilentlyContinue | Stop-Process -Force }
Remove-Item "$H\host.pid","$H\host.ready" -ErrorAction SilentlyContinue; "host stopped, the XAE Shell stays open"' ;;
  *) sed -n 2,29p "$0"; exit 2 ;;
esac
