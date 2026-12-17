import ipaddress
import json
import os
import pwd
import re
import shutil
import subprocess
import sys

REMOTE = {
    "enable": ["codex", "app-server", "daemon", "enable-remote-control"],
    "disable": ["codex", "app-server", "daemon", "disable-remote-control"],
    "pair": ["codex", "remote-control", "pair"],
    "claude": ["claude", "--remote-control"],
}


def connection():
    status = json.loads(subprocess.check_output(["tailscale", "status", "--json"], timeout=8))
    prefs = json.loads(subprocess.check_output(["tailscale", "debug", "prefs"], timeout=8))
    ssh = prefs.get("RunSSH") is True
    print("Tailscale ·", status["BackendState"], "· SSH", "configured" if ssh else "off")
    if not ssh or prefs.get("ShieldsUp"):
        print("Incoming Tailscale SSH is disabled. Check the host and tailnet access policy.")
        return
    if status["BackendState"] == "Stopped" and status.get("HaveNodeKey"):
        if not sys.stdin.isatty() or input("Type CONNECT to reconnect with the existing network and SSH policy › ") != "CONNECT":
            return
        subprocess.run(["tailscale", "up"], check=True)
        status = json.loads(subprocess.check_output(["tailscale", "status", "--json"], timeout=8))
    if status["BackendState"] != "Running":
        print("Connect this machine and your phone to the same tailnet first.")
        return
    for address in status.get("TailscaleIPs") or []:
        if ipaddress.ip_address(address).version == 4:
            return pwd.getpwuid(os.getuid()).pw_name + "@" + address


def phone(terminal):
    print("Herdr for Android · Herdr, Inc. · Google Play")
    store = "https://play.google.com/store/apps/details?id=dev.herdr.app"
    print(store)
    if shutil.which("qrencode") and sys.stdout.isatty():
        subprocess.run(["qrencode", "-t", "UTF8", "-m", "1", store], check=False)
    print("Open Herdr on your phone and add this machine over Tailscale SSH.")
    try:
        target = connection()
        if target:
            user, host = target.split("@", 1)
            print("Host ·", host, "  User ·", user, "  Port · 22")
            print("Choose the existing space and terminal in Herdr. Access depends on your SSH policy.")
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        print("Tailscale unavailable. Use an existing trusted SSH connection if available.")
    print("Using a plain SSH client instead? Run ~/.local/bin/hc for the terminal picker.")
    if terminal and re.fullmatch(r"t[0-9a-f]+", terminal):
        print("Check the ID in ~/.local/bin/hc ls --table before attaching.")
        print("Watch only    ~/.local/bin/hc attach --observe", terminal)
        print("Take control  ~/.local/bin/hc attach", terminal)
    print("Detach with Ctrl+\\ to leave the task running. Typing affects the live terminal.")
    print("To disconnect this machine from the entire tailnet, run tailscale down locally.")


def remote(operation, terminal=None):
    if operation == "phone":
        phone(terminal)
    else:
        if not sys.stdin.isatty():
            raise ValueError("Use an interactive terminal to manage remote access.")
        if operation == "claude":
            os.execvp("claude", REMOTE[operation])
        print("Experimental Codex control affects the local server across projects.")
        print("Enable and disable persist. Keep any pairing code private.")
        command = REMOTE[operation]
        print(" ".join(command))
        if input("Type " + operation.upper() + " to continue › ") != operation.upper():
            return
        subprocess.run(command, check=True)
    if sys.stdin.isatty():
        input("\nPress Enter to close › ")
