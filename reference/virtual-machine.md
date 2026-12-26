# TwinCAT 3 in a virtual machine

From the vendor's documentation and **untested**, except where a line says **proven** (Windows 11 Pro, build 26300).

- Beckhoff allows TwinCAT on virtual machines since October 2022, does not test it and gives no support for it.
  [Page](https://www.beckhoff.com/en-en/products/automation/twincat/twincat-3-licensing/)
- Take the **user-mode runtime**. The real-time runtime does not start where Windows uses Hyper-V (memory integrity counts), and
  on 64-bit Windows it needs VT-x or AMD-V for itself.
  [Requirements](https://infosys.beckhoff.com/content/1033/tc3_overview/6162419083.html)
- **proven**: Windows 11, 8 virtual CPUs of type `host`, 16 GB of memory (the vendor's advice for the 64-bit shell) and 128 GB of disk are enough for the
  engineering tool, the user-mode runtime and the page tests together.
- Forum reports about the real-time runtime on Proxmox: it starts once on an isolated core and not again before a reboot.
- Keep the virtual hardware as it is once licences exist: they are bound to a system id. What changes that id is not known.
- A user stays logged on at the console, with automatic logon.

## When a person comes in over remote desktop

A person needs the desktop now and then, for example to type the trial licence's security code. Windows 11 has one desktop session:

- **proven**: logging on over remote desktop as the user of the automatic logon takes the console session over (same session number,
  programs keep running). The desktop gets the size of the person's window, for example 1404x883 instead of 1600x1200.
- **proven**: closing the connection leaves the session *disconnected*. Copying the screen fails ("The handle is invalid"), sending keys
  fails ("Access is denied"), and the machine's own screen shows the lock screen. Listing windows with UI Automation still answered.
- **proven**: `tscon <session> /dest:console` as SYSTEM brings the desktop back, without a password and without a restart.
- **proven**: signing out ends every program of the session, and the automatic logon does not come back until Windows is restarted.
  The user-mode runtime, started by a service, goes on. Ask the person to **disconnect, not sign out**.

The scripts handle it: `tc.sh check` shows the session and the screen size, `tc.sh console` puts the desktop back and sets 1600x1200
(`TC_SCREEN`). Mouse, keys and dialogs are refused while a person is connected (exit code 123) and while the desktop is not on the
console (122). The refusal in the connected case is untested.
