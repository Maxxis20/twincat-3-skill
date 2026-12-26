# config.sh - settings shared by the scripts; sourced, not run.
#
# Where the scripts run:
#   - on the Windows machine that runs TwinCAT, in Git Bash (what Claude Code uses there): nothing to set.
#   - on another machine, reaching the Windows machine over ssh (OpenSSH server there, key login, PowerShell as
#     the remote shell, the user an administrator): TC_TRANSPORT=ssh, TC_SSH="ssh -i <key> <user>@<host>" and
#     TCVM_USER (the Windows user logged on at the screen).
#   - on another machine, reaching a Windows VM on a Proxmox host through the qemu guest agent: TC_TRANSPORT=proxmox
#     and TCVM_NODE, TCVM_NODE_IP, TCVM_ID, TCVM_USER (root ssh by key to the host).
# TC_CONFIG names another settings file than <work folder>/config (to switch between machines).
# Settings come from the environment or from the file <work folder>/config (plain NAME=value lines, shell syntax);
# the work folder is ~/.twincat-skill (TC_HOME).
TC_HOME=${TC_HOME:-$HOME/.twincat-skill}
if [ -n "${TC_CONFIG:-}" ]; then . "$TC_CONFIG"; elif [ -f "$TC_HOME/config" ]; then . "$TC_HOME/config"; fi
TC_WORK=${TC_WORK:-'C:\agentwork\tc'}               # work folder on the TwinCAT machine
work_ok='^[A-Za-z]:(\\[A-Za-z0-9_.-]+)+$'           # it goes into scripts as text: no blanks, no quotes
[[ $TC_WORK =~ $work_ok ]] || { echo "TC_WORK: a folder like C:\\agentwork\\tc, letters, digits and _ . - only" >&2; exit 2; }
if [ -z "${TC_TRANSPORT:-}" ]; then
  case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) TC_TRANSPORT=local;; *) TC_TRANSPORT=proxmox;; esac
fi
PY=python3                                             # one that really runs: on Windows "python3" may be the Store's stub
for c in python3 python py; do "$c" -c 'import sys' >/dev/null 2>&1 && { PY=$c; break; }; done
# folder of the projects. Another one, e.g. a link to a network share (mklink /D), holds solution and PLC; the HMI projects stay in
# <work folder>\prj, because their server settings hold a private key. Scripts always run from the work folder: keep that on a local disk
TC_PRJ=${TC_PRJ:-$TC_WORK\\prj}
[[ $TC_PRJ =~ $work_ok ]] || { echo "TC_PRJ: a folder like C:\\agentwork\\tc\\prj, letters, digits and _ . - only" >&2; exit 2; }
export TC_HOME TC_WORK TC_PRJ TC_TRANSPORT PY
if [ -n "${TC_SSH:-}" ]; then export TC_SSH; fi
