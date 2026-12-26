#!/usr/bin/env bash
# vm.sh - reach the machine that runs TwinCAT. Three transports (scripts/config.sh):
#   local    the scripts run on that Windows machine itself, in Git Bash: PowerShell is started directly
#   ssh      the machine is reached with OpenSSH (key login, PowerShell as the remote shell, an administrator)
#   proxmox  the machine is a Windows VM on a Proxmox host, reached through the qemu guest agent (no password, no RDP)
#
#   vm.sh ps  '<powershell>' | -      run PowerShell, no desktop needed (proxmox: as SYSTEM). '-' = script on stdin
#   vm.sh ui  '<powershell>' | - [s]  run in the logged-on user's desktop session, wait up to s seconds (120)
#   vm.sh pipe <s> '<powershell>'     run PowerShell with this command's stdin as its stdin (passwords travel this way)
#   vm.sh put <local> <win path>      copy a file to the TwinCAT machine
#   vm.sh get <win path> <local>      copy a file from it
#   vm.sh shot [png]                  screenshot of the whole screen; prints the path, Read it
#   vm.sh gui 'click x y' 'keys {F5}' ...   mouse/keyboard on the desktop (see win/gui.ps1), then a screenshot path
#   vm.sh stopui                      end a ui script that hangs (after BUSY), in the middle of its work; programs it started stay
#   vm.sh session                     who has the desktop: console, rdp, disconnected, locked or none (exit code 0 = console)
#   vm.sh console [force]             put the desktop back on the console after a remote desktop was closed; force: even
#                                     while somebody is connected (it throws them out)
#   vm.sh key <qemu key> ...          proxmox only: console keys, e.g. ret, esc, ctrl-alt-delete
#
# 'ui' needs a user logged on at the screen. One ui command at a time. It is refused while a person has the desktop over
# remote desktop (exit 123) and when the desktop is not on the console (exit 122); TC_UI_ANY=1 lifts that.
#
# Exit codes of vm.sh itself (over Proxmox and over ssh alike). A script of your own may
# use the same numbers, so go by the message (on stdout or stderr):
#   121        MAY HAVE STARTED: contact lost. Look before you send the command again, a new call is not held back
#   122 / 123  ui refused, nothing started: the desktop is not on the console / a person is connected
#   124        time is up, the command still runs
#   125        BUSY or no token file: nothing started. NO ANSWER: did not parse or start. WRONG ANSWER: it may have run
#   126        ALREADY STARTED: it ran once, its output is lost
set -euo pipefail
S=$(cd "$(dirname "$0")" && pwd); . "$S/config.sh"
WORK=$TC_WORK

if [ "$TC_TRANSPORT" = local ]; then            # ---- on the TwinCAT machine itself ---------------------------------
  w() { cygpath -w "$1" 2>/dev/null || printf '%s\n' "$1"; }
  u() { cygpath -u "$1" 2>/dev/null || printf '%s\n' "$1"; }
  script() { local s=${1:-}; [ "$s" = - ] && s=$(cat); printf '%s' "$s"; }
  runps() { local t; t=$(mktemp); mv "$t" "$t.ps1"; printf '\xef\xbb\xbftry { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}\n%s\n' "$1" > "$t.ps1"   # with BOM: read as UTF-8
            powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$(w "$t.ps1")" </dev/null | tr -d '\r'; local rc=${PIPESTATUS[0]}; rm -f "$t.ps1"; return $rc; }
  case "${1:-}" in
    ps|ui) runps "$(script "${2:-}")" ;;
    pipe)  powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand "$(printf '%s' "$3" | iconv -f utf-8 -t utf-16le | base64 | tr -d '\n')" | tr -d '\r' ;;
    put)   mkdir -p "$(dirname "$(u "$3")")"; cp "$2" "$(u "$3")" ;;
    get)   cp "$(u "$2")" "$3" ;;
    shot)  out=${2:-${TMPDIR:-/tmp}/tc-$(date +%H%M%S).png}
           powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$(w "$S/win/shot.ps1")" "$(w "$out")" </dev/null >/dev/null; echo "$out" ;;
    gui)   shift; powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$(w "$S/win/gui.ps1")" "$@" </dev/null | tr -d '\r'; sleep 1
           "$0" shot "${TCVM_SHOT:-${TMPDIR:-/tmp}/tc-gui.png}" ;;
    stopui) echo "vm.sh stopui: not with the local transport" >&2; exit 2 ;;
    session) echo "local: the scripts run in the desktop session itself" ;;
    console) echo "vm.sh console: not needed with the local transport" >&2; exit 2 ;;
    key)   echo "vm.sh key: only with the proxmox transport" >&2; exit 2 ;;
    *) sed -n 2,29p "$0"; exit 2 ;;
  esac
  exit
fi

# ---- another machine: over ssh, or a Windows VM on a Proxmox host through the guest agent -----------------------------
WUSER=${TCVM_USER:?TCVM_USER: Windows user at the screen}
case $WUSER in *[\'\"\\/\&\|\`\$]*) echo "vm.sh: TCVM_USER: the plain user name, without a domain or quotes" >&2; exit 2;; esac
# what goes into a command line of the other machine's shell is checked first: on a Proxmox host that shell is root's
secs() { [[ $1 =~ ^[1-9][0-9]{0,4}$ ]] || { echo "vm.sh: not a number of seconds: $1" >&2; exit 2; }; }
if [ "$TC_TRANSPORT" = ssh ]; then
  : "${TC_SSH:?TC_SSH: the ssh command that reaches the machine, e.g. \"ssh -i ~/.ssh/key admin@host\" (in $TC_HOME/config)}"
  VMID=ssh-$(printf '%s' "$TC_SSH" | shasum | cut -c1-8)      # for file names on this side: one per machine
  # run a command line there with this call's stdin, print its stdout, return its exit code
  gx() { # gx <timeout> <command...>
    local t=$1 err rc res; shift; err=$(mktemp); res=$(mktemp)
    perl -e 'alarm shift; exec @ARGV' $((t + 20)) $TC_SSH "$* ; exit \$LASTEXITCODE" >"$res" 2>"$err" && rc=0 || rc=$?
    [ "$rc" = 142 ] && { rm -f "$err" "$res"
      echo "vm.sh: TIMEOUT, no answer from the TwinCAT machine within $((t + 20)) s; the command may still run there, its output is lost" >&2; return 124; }
    # 255 is ssh's own exit code: no connection, or a connection lost on the way, then the output may be cut off. A
    # script that ends with 255 itself reads the same: ssh does not always say why, so the two cannot be told apart
    local lost='^(Connection (to .* )?(closed|reset)|Read from remote|client_loop|Timeout, server)|Broken pipe|not responding'
    if [ "$rc" = 255 ]; then
      # only what ssh says before a session exists proves that nothing ran, and only when no session was lost after it
      if [ ! -s "$res" ] && ! grep -qE "$lost" "$err" && grep -qE "^ssh: (connect to host|Could not resolve)|^[^ ]+: Permission denied \(|^Host key verification failed" "$err"; then
        echo "vm.sh: ssh failed, nothing was started: $(tail -1 "$err")" >&2; rm -f "$err" "$res"; return 1; fi
      echo "vm.sh: MAY HAVE STARTED: the ssh connection failed ($(tail -1 "$err")). The command may have run:" \
           "look at the state it was meant to change before you send it again" >&2
      [ -s "$res" ] && { echo "vm.sh: output that came before that, perhaps cut off:"; cat "$res"; } >&2; rm -f "$err" "$res"; return 121; fi
    answer "$rc" "$err" "$*" < "$res" && rc=0 || rc=$?
    rm -f "$err" "$res"; return "$rc"
  }
  answer() { # answer <exit code> <stderr file> <command> : stdin = the raw output; the marker line off, the rest through
    python3 -c '
import sys, re, base64, html
rc, raw = int(sys.argv[1]), open(sys.argv[2], encoding="utf-8", errors="replace").read()
out = sys.stdin.buffer.read().decode("utf-8", "surrogateescape").replace("\r", "")
err = "\n".join(l for l in raw.splitlines() if not l.startswith(("#< CLIXML", "<Objs")))
# PowerShell writes its own errors as CLIXML when nobody watches: keep their text, readable
err += "".join(html.unescape(t).replace("_x000D__x000A_", "\n") for t in re.findall(r"<S S=.Error.>(.*?)</S>", raw, re.S))
want = re.search(r"#ans-\d+-\d+-\d+", base64.b64decode(re.search(r"-EncodedCommand (\S+)", sys.argv[3]).group(1)).decode("utf-16le")).group(0)
# a profile of the remote shell may print something first; the marker is unique, so everything up to it is dropped
m = re.search(r"(?m)^\ufeff?" + want + r" *(\n|\Z)", out)
rest = out[m.end():] if m else ""
if not m:
    sys.stderr.write("vm.sh: WRONG ANSWER: no marker of this command came back; it may have run (its output is lost),"
                     " or it did not parse and never ran (the PowerShell error, if any, follows)\n" + err + "\n"); sys.exit(125)
sys.stdout.buffer.write(rest.encode("utf-8", "surrogateescape"))
if err.strip(): sys.stderr.write(err + "\n")
sys.exit(rc)' "$@"
  }
else
  : "${TCVM_NODE_IP:?set TCVM_NODE_IP (and TCVM_NODE, TCVM_ID, TCVM_USER) in $TC_HOME/config, see scripts/config.sh}"
  NODE=${TCVM_NODE:?TCVM_NODE: name of the Proxmox node}; VMID=${TCVM_ID:?TCVM_ID: number of the VM}; IP=$TCVM_NODE_IP
  [[ $VMID =~ ^[0-9]+$ && $NODE =~ ^[A-Za-z0-9][A-Za-z0-9-]*$ && $IP =~ ^[A-Za-z0-9][A-Za-z0-9.:-]*$ ]] || { echo "vm.sh: TCVM_ID is a number, TCVM_NODE a plain host name, TCVM_NODE_IP an address" >&2; exit 2; }
  SSH=(ssh -o BatchMode=yes -o ControlMaster=auto -o "ControlPath=/tmp/tcvm-%r@%h" -o ControlPersist=120 "root@$IP")   # one connection, reused

  # guest exec with stdin, prints stdout, stderr to stderr, returns the guest exit code
  gx() { # gx <timeout> <command...>   (stdin is passed to the command)
    local t=$1 in out err try quiet=0; shift; in=$(cat); err=$(mktemp)
    for try in 1 2 3 4 5 6; do          # the token (guard) makes asking again safe, even if the first request did start the command
      out=$(printf '%s' "$in" | "${SSH[@]}" "qm guest exec $VMID --pass-stdin 1 --timeout $t -- $*" 2>"$err") && break
      grep -q "guest agent is not running" "$err" || break
      quiet=1                           # from here on an earlier try may have started the command
      [ $try = 6 ] || sleep 10
    done
    if [ -z "$out" ] && [ -s "$err" ] && ! grep -q "guest agent is not running" "$err"; then
      # a refusal before the guest was asked. Not "VM n is not running" or "PID n does not exist": qm says both also when the
      # machine or its agent went away while it waited for the end of the command
      [ $quiet = 0 ] && grep -qE "Configuration file .* does not exist|No QEMU guest agent configured|^ssh: (connect to host|Could not resolve)" "$err" && { echo "vm.sh: nothing was started: $(head -1 "$err")" >&2; rm -f "$err"; return 1; }
      echo "vm.sh: MAY HAVE STARTED: the connection failed ($(head -1 "$err")). Look at the state of the machine before sending this command again" >&2; rm -f "$err"; return 121; fi
    grep -v "guest agent is not running" "$err" >&2 || true; rm -f "$err"
    printf '%s' "$out" | python3 -c '
import sys, json, re, base64, html
s = sys.stdin.read()
try: d = json.loads(s)
except ValueError:
    why = "the answer could not be read" if s.strip() or sys.argv[2] != "1" else "the guest agent has not answered for a minute (the VM is starting, hung or under load)"
    sys.stderr.write("vm.sh: MAY HAVE STARTED: " + why + ". The first request may have started the command: look at the state of the machine before sending it again\n"); sys.exit(121)
if "exitcode" not in d and not d.get("exited"):
    sys.stderr.write("vm.sh: TIMEOUT, the command still runs in the guest (pid %s), its output is lost\n" % d.get("pid")); sys.exit(124)
out = d.get("out-data", "").replace("\r\n", "\n")
raw = d.get("err-data", "")
err = "\n".join(l for l in raw.splitlines() if not l.startswith(("#< CLIXML", "<Objs")))
# PowerShell writes its own errors as CLIXML when nobody watches: keep their text, readable
err += "".join(html.unescape(t).replace("_x000D__x000A_", "\n") for t in re.findall(r"<S S=.Error.>(.*?)</S>", raw, re.S))
# The result of a command that timed out stays in the guest agent; a later command that gets the same process id was
# answered with it once. Every script therefore prints its own marker first (pse), and another answer is refused.
m = re.search(r"-EncodedCommand (\S+)", sys.argv[1])
want = m and re.search(r"#ans-\d+-\d+-\d+", base64.b64decode(m.group(1)).decode("utf-16le"))
if want:
    first, _, rest = out.partition("\n")
    if first.strip().lstrip("\ufeff") != want.group(0):          # a UTF-8 console may put a byte-order mark in front
        why = "NO ANSWER: the command printed nothing, not even its marker: it does not parse, or did not start" if d.get("exitcode") and not (out.strip() or d.get("out-truncated") or d.get("err-truncated")) \
            else "WRONG ANSWER: the output is not the one of this command; it may have run, its output is lost"
        sys.stderr.write("vm.sh: " + why + "\n" + err + "\n"); sys.exit(125)
    out = rest
sys.stdout.write(out)
if err.strip(): sys.stderr.write(err + "\n")
if d.get("out-truncated") or d.get("err-truncated"): sys.stderr.write("vm.sh: OUTPUT TRUNCATED by the guest agent\n")
sys.exit(d.get("exitcode", 1))' "$*" "$quiet"
  }
fi

# The guest agent can go quiet under load after it has started a command, and gx then asks again. The token, one per call,
# makes the second request a refusal instead of a second run (a setup once started three times without it).
guard() { cat <<PS
\$t='$WORK\\run\\tok-$(date +%s)-$$-$RANDOM'; New-Item -ItemType Directory -Force (Split-Path \$t) | Out-Null
try { [IO.File]::Open(\$t,'CreateNew').Close() } catch { if(Test-Path \$t){ 'ALREADY STARTED: the guest agent lost contact after the start; this command was not run twice, its output is lost'; exit 126 }; 'the token file could not be written, nothing was run: ' + \$_.Exception.Message; exit 125 }
Get-ChildItem (Split-Path \$t) -Filter 'tok-*' | ? { \$_.LastWriteTime -lt (Get-Date).AddDays(-1) } | Remove-Item -Force -ErrorAction SilentlyContinue
PS
}
# PowerShell: $sid, $state of the user's session, from Windows itself (the text of quser depends on the language)
sess() { sed -e "s/@USER@/$WUSER/" <<'PS'
Add-Type -Namespace TcW -Name Ts -MemberDefinition '[DllImport("wtsapi32.dll", CharSet=CharSet.Unicode)] static extern bool WTSQuerySessionInformationW(IntPtr s, int id, int c, out IntPtr b, out int n); [DllImport("wtsapi32.dll")] static extern void WTSFreeMemory(IntPtr p);
public static string Str(int id, int c){ IntPtr b; int n; if(!WTSQuerySessionInformationW(IntPtr.Zero, id, c, out b, out n)) return ""; string s = Marshal.PtrToStringUni(b); WTSFreeMemory(b); return s; }
public static int Num(int id, int c, bool two){ IntPtr b; int n; if(!WTSQuerySessionInformationW(IntPtr.Zero, id, c, out b, out n)) return -1; int v = two ? Marshal.ReadInt16(b) : Marshal.ReadInt32(b); WTSFreeMemory(b); return v; }'
$sid = -1; $state = 'none'
foreach($i in (Get-Process | % SessionId | sort -Unique)){ if($i -gt 0 -and [TcW.Ts]::Str($i, 5) -eq '@USER@'){ $sid = $i
  $state = if([TcW.Ts]::Num($i, 8, $false) -ne 0){ 'disconnected' } elseif([TcW.Ts]::Num($i, 16, $true) -ne 0){ 'rdp' } elseif(Get-Process LogonUI -ErrorAction SilentlyContinue | ? { $_.SessionId -eq $i }){ 'locked' } else { 'console' } } }
PS
}
enc() { printf '%s' "$1" | iconv -f utf-8 -t utf-16le | base64 | tr -d '\n'; }
pse() { echo "powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand $(enc "$(mark)$1")"; }
mark() { echo "[Console]::Out.WriteLine('#ans-$(date +%s)-$$-$RANDOM'); "; }

put() { # put <local> <win path>: base64 over stdin in 700 kB pieces
  local src=$1 dst=$2 part off=0 want have
  local tmp; tmp=$(mktemp -d); split -b 700000 "$src" "$tmp/p."   # the guest agent takes 1 MiB of input per call: 700 kB is 933 kB as base64
  for part in "$tmp"/p.*; do   # each piece goes to its own offset and none cuts the file: a repeated or late piece does no harm
    [ -e "$part" ] || continue                       # an empty file has no pieces
    base64 < "$part" | tr -d '\n' | gx 120 "$(pse "\$d=[Convert]::FromBase64String([Console]::In.ReadToEnd()); New-Item -ItemType Directory -Force (Split-Path '$dst') | Out-Null; \$f=[IO.File]::Open('$dst','OpenOrCreate'); \$null=\$f.Seek($off,'Begin'); \$f.Write(\$d,0,\$d.Length); \$f.Close()")" || { rm -rf "$tmp"; echo "vm.sh put: $dst is not complete" >&2; return 1; }
    off=$((off + $(wc -c < "$part")))
  done
  rm -rf "$tmp"
  # what an older, longer file left behind is cut off; then the content is compared: the size alone would hide a missing piece
  want=$(shasum -a 256 "$src" | cut -c1-64)
  have=$(: | gx 120 "$(pse "New-Item -ItemType Directory -Force (Split-Path '$dst') | Out-Null; \$f=[IO.File]::Open('$dst','OpenOrCreate'); \$f.SetLength($off); \$f.Close(); (Get-FileHash -LiteralPath '$dst' -Algorithm SHA256).Hash.ToLower()")" | tr -d '\r\n ')
  [ "$want" = "$have" ] || { echo "vm.sh put: $dst differs from $src after the copy" >&2; return 1; }
}
get() { # get <win path> <local>: base64 in 240 kB pieces
  local src=$1 dst=$2 off=0 n=240000 len rc=0   # small pieces: the guest agent drops larger outputs
  len=$(: | gx 60 "$(pse "(Get-Item -LiteralPath '$src' -ErrorAction Stop).Length")" | tr -d '\r\n ') || rc=$?
  case "$rc,$len" in 0,|0,*[!0-9]*|[!0]*) echo "vm.sh get: cannot read $src there" >&2; return $(( rc ? rc : 1 ));; esac
  : > "$dst"
  while [ "$off" -lt "$len" ]; do
    : | gx 120 "$(pse "\$f=[IO.File]::OpenRead('$src'); \$null=\$f.Seek($off,'Begin'); \$b=New-Object byte[] $n; \$r=\$f.Read(\$b,0,$n); \$f.Close(); [Convert]::ToBase64String(\$b,0,\$r)")" | base64 -d >> "$dst" || { rc=$?; echo "vm.sh get: $dst is not complete" >&2; return $rc; }
    off=$((off + n))
  done
  [ "$(wc -c < "$dst" | tr -d ' ')" = "$len" ] || { echo "vm.sh get: $dst has $(wc -c < "$dst" | tr -d ' ') bytes, expected $len" >&2; return 1; }
}
once() { # once <local> <win path>: put, unless this exact file went up in the last hour
  local h m; h=$(shasum "$1" | cut -c1-16); m="/tmp/tcvm-$VMID-$(basename "$1")-$h"
  [ -n "$(find "$m" -mmin -60 2>/dev/null)" ] && return 0
  put "$1" "$2" && touch "$m"
}
script() { local s=${1:-}; [ "$s" = - ] && s=$(cat); printf '%s' "$s"; }

DESK='if($state -eq "rdp"){ "REFUSED: a person is working on this desktop over remote desktop. Ask them, or wait until they have disconnected"; exit 123 }
if($state -ne "console"){ "REFUSED: the desktop is not on the console (session: $state). Put it back: vm.sh console"; exit 122 }'
case "${1:-}" in
  stopui)  # the script's own process: stopping only the scheduled task frees ui, but the script goes on and may still click
       : | gx 40 "$(pse "$(guard)"$'\n''$p = @(Get-CimInstance Win32_Process | ? { $_.Name -eq "powershell.exe" -and $_.CommandLine -like "*'"$WORK"'\run\ui*.ps1*" }); $p | % { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; "ended: " + $p.Count')" ;;
  session) : | gx 60 "$(pse "$(guard)"$'\n'"$(sess)"$'\n''"session $sid, $state"; if($state -ne "console"){ exit 1 }')" ;;
  console) case "${2:-}" in ''|force) ;; *) echo "vm.sh console [force]" >&2; exit 2;; esac
       : | gx 60 "$(pse "$(guard)"$'\n'"$(sess)"$'\n'"\$force = '${2:-}' -eq 'force'"$'\n''if($state -eq "console"){ "session $sid is on the console already"; exit 0 }
if($state -eq "none"){ "nobody is logged on: restart Windows (automatic logon) or log on"; exit 1 }
if($state -eq "locked"){ "the desktop is locked: a person must unlock it, or restart Windows"; exit 1 }
if($state -eq "rdp" -and -not $force){ "REFUSED: a person is connected over remote desktop; this would throw them out"; exit 123 }
tscon $sid /dest:console; "tscon exit $LASTEXITCODE"; exit $LASTEXITCODE')" && sleep 2 && "$0" session ;;
  ps)  secs "${3:-120}"; s=$(script "${2:-}")
       printf '%s' "$s" | base64 | tr -d '\n' | gx "${3:-120}" "$(pse "$(guard)"$'\n''# a script file of its own per call (named after the token): with a shared one two calls at a time ran one script twice
$f="$t.ps1"; try { [IO.File]::WriteAllText($f, [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String([Console]::In.ReadToEnd())), (New-Object Text.UTF8Encoding $true)) } catch { "the script file could not be written, nothing was run: " + $_.Exception.Message; exit 125 }
try { & $f; $rc=$LASTEXITCODE } finally { Remove-Item -LiteralPath $f -Force -ErrorAction SilentlyContinue }; exit $rc')" ;;
  ui)  secs "${3:-120}"; s=$(script "${2:-}")                        # the script travels on stdin of the same guest call that runs it
       # as the user without elevation (the user's mapped drives and stored share logins are there); TC_UI_ELEVATED=1: elevated
       if [ "${TC_UI_ELEVATED:-0}" = 1 ]; then lvl=Highest task=tc-agent-ui-high; else lvl=Limited task=tc-agent-ui; fi
       lane=ui busy='tc-agent-ui*'                # a picture (shot over ssh) has a lane of its own: it must work while a ui script hangs
       if [ "${TCVM_LANE:-}" = shot ]; then lane=pic lvl=Limited task=tc-agent-pic busy=tc-agent-pic; fi
       wrap=$(sed -e "s/@USER@/$WUSER/" -e "s/@SECS@/${3:-120}/" -e "s/@LEVEL@/$lvl/" -e "s/@TASK@/$task/g" -e "s/@LANE@/$lane/g" -e "s/@BUSY@/$busy/" <<'PS'
$w='@WORK@\run'; New-Item -ItemType Directory -Force $w | Out-Null
# fresh files per call, named after the token: a program started by the script (the XAE Shell) inherits the handle
# of the output file and keeps it open for as long as it runs, so a fixed name could not be replaced
$id = (Split-Path $t -Leaf).Substring(4); $ps = "$w\@LANE@-$id.ps1"; $out = "$w\@LANE@-$id.out"; $done = "$w\@LANE@-$id.done"
Get-ChildItem $w -Filter '@LANE@-*' | ? { $_.LastWriteTime -lt (Get-Date).AddHours(-6) } | Remove-Item -Force -ErrorAction SilentlyContinue
# one ui script at a time, plain or elevated (both use the same ui.cmd), and none of its files is touched while one runs.
# The lock file covers the time between this check and the start; Windows frees it when this process ends
$lock = $null; try { $lock = [IO.File]::Open("$w\@LANE@.lock",'OpenOrCreate','ReadWrite','None') } catch [IO.IOException] { } catch { 'the lock file could not be opened, nothing was run: ' + $_.Exception.Message; exit 125 }
if(-not $lock -or (Get-ScheduledTask -TaskName '@BUSY@' -ErrorAction SilentlyContinue | ? State -eq 'Running')){ 'BUSY: the previous ui command is still running in the desktop session; this one started nothing. Look with: vm.sh shot. If the old one hangs, end it in the middle of its work with: vm.sh stopui'; exit 125 }
try {
[IO.File]::WriteAllText($ps, [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String([Console]::In.ReadToEnd())), (New-Object Text.UTF8Encoding $true))
# hidden through wscript: a visible console would take the focus and sit on top of what the script clicks
Set-Content "$w\@LANE@.vbs" ('CreateObject("WScript.Shell").Run "cmd /c " & WScript.Arguments(0), 0, True') -Encoding ASCII -ErrorAction Stop
Set-Content "$w\@LANE@.cmd" ('powershell -NoProfile -ExecutionPolicy Bypass -File "' + $ps + '" > "' + $out + '" 2>&1 & echo done > "' + $done + '"') -Encoding ASCII -ErrorAction Stop
} catch { 'the script files could not be written, nothing was run: ' + $_.Exception.Message; exit 125 }
if(-not (Get-ScheduledTask -TaskName '@TASK@' -ErrorAction SilentlyContinue)){
  $a = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument ('//B //Nologo "' + $w + '\@LANE@.vbs" "' + $w + '\@LANE@.cmd"')
  $p = New-ScheduledTaskPrincipal -UserId '@USER@' -LogonType Interactive -RunLevel @LEVEL@
  Register-ScheduledTask -TaskName '@TASK@' -Action $a -Principal $p -Force | Out-Null
}
Start-ScheduledTask -TaskName '@TASK@'
$end=(Get-Date).AddSeconds(@SECS@)
while(-not (Test-Path $done) -and (Get-Date) -lt $end){ Start-Sleep -Milliseconds 150 }
if(Test-Path $out){ Get-Content $out }
if(-not (Test-Path $done)){ "TIMEOUT (still running in the desktop session; its output so far is above, the rest goes to $out)"; exit 124 }
PS
)
       wrap=${wrap//@WORK@/$WORK}
       printf '%s' "$s" | base64 | tr -d '\n' | gx $(( ${3:-120} + 30 )) "$(pse "$(guard)"$'\n'"$([ "${TC_UI_ANY:-0}" = 1 ] || { sess; echo "$DESK"; })"$'\n'"$wrap")" ;;
  pipe) secs "${2:-}"; gx "$2" "$(pse "$(guard)"$'\n'"$3")" ;;                   # caller's stdin -> the PowerShell process
  put) put "$2" "$3" ;;
  get) get "$2" "$3" ;;
  shot) out=${2:-${TMPDIR:-/tmp}/vm$VMID-$(date +%H%M%S).png}
       if [ "$TC_TRANSPORT" = ssh ]; then        # taken inside the desktop session, then fetched
         S=$(cd "$(dirname "$0")" && pwd); once "$S/win/shot.ps1" "$WORK\\run\\shot.ps1"
         TCVM_LANE=shot "$0" ui "& '$WORK\\run\\shot.ps1' '$WORK\\run\\shot.png' | Out-Null" 40 >&2; get "$WORK\\run\\shot.png" "$out"
       else
         "${SSH[@]}" "pvesh create /nodes/$NODE/qemu/$VMID/monitor --command 'screendump /tmp/vm$VMID.ppm' >/dev/null && cat /tmp/vm$VMID.ppm" \
           | python3 -c 'import sys,PIL.Image as I; I.open(sys.stdin.buffer).save(sys.argv[1])' "$out"
       fi; echo "$out" ;;
  gui) shift; S=$(cd "$(dirname "$0")" && pwd); once "$S/win/gui.ps1" "$WORK\\run\\gui.ps1"
       args=""; for a in "$@"; do args="$args '${a//\'/\'\'}'"; done
       "$0" ui "& '$WORK\\run\\gui.ps1' $args" 90; sleep 1
       "$0" shot "${TCVM_SHOT:-${TMPDIR:-/tmp}/vm$VMID-gui.png}" ;;
  key) [ "$TC_TRANSPORT" = proxmox ] || { echo "vm.sh key: only with the proxmox transport" >&2; exit 2; }
       shift; for k in "$@"; do [[ $k =~ ^[a-z0-9_][a-z0-9_-]*$ ]] || { echo "vm.sh key: bad key name: $k" >&2; exit 2; }; done   # all of them, before the first is sent
       for k in "$@"; do "${SSH[@]}" "qm sendkey $VMID $k"; done ;;
  *) sed -n 2,29p "$0"; exit 2 ;;
esac
