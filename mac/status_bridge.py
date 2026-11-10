#!/usr/bin/env python3
"""Read-only Mac status and allowlisted console actions for the OpenWrt desk hub."""
import argparse
import datetime as dt
import os
import platform
import re
import shutil
import subprocess
from ipaddress import IPv4Address
import time

SSH = ["/usr/bin/ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=3",
       "-o", "ConnectionAttempts=1", "-o", "StrictHostKeyChecking=yes"]
ACTIONS = {"play-sound", "mute-mac", "unmute-mac", "open-calendar", "open-linphone", "screen-saver"}
ACTION_MAX_AGE = 120
PENDING_ACTIONS = r"""
[ -f /srv/cisco/state/settings/mac_actions_enabled ] || exit 0
for f in /srv/cisco/state/commands/[0-9]*; do
    [ -f "$f" ] && grep -qx 'Status: pending' "$f" || continue
    action=$(sed -n 's/^Action: //p' "$f" | head -n 1)
    printf '%s\t%s\n' "$f" "$action"
done
"""


def ssh(router, script, input=None):
    return subprocess.run(SSH + [f"root@{router}", script], input=input, text=True, check=True,
                          capture_output=True, timeout=15).stdout


def status():
    memory = subprocess.run(["vm_stat"], text=True, capture_output=True, check=True).stdout
    page_size = int(re.search(r"page size of (\d+) bytes", memory)[1])
    free_pages = 0
    for key in ("Pages free", "Pages inactive"):
        match = re.search(rf'"?{re.escape(key)}"?:\s+(\d+)\.?', memory)
        if match:
            free_pages += int(match[1])
    uptime = int(time.time() - float(subprocess.check_output(["sysctl", "-n", "kern.boottime"], text=True).split("=")[1].split(",")[0]))
    return "\n".join([
        f"Mac running {uptime / 3600:.1f} hours",
        f"macOS {platform.mac_ver()[0]}",
        f"Load {os.getloadavg()[0]:.2f} / {os.cpu_count()} cores",
        f"Free memory {free_pages * page_size / 1024**3:.1f} GiB",
        f"Free disk {shutil.disk_usage('/').free / 1024**3:.1f} GiB",
        "See extension status on the router.",
    ]) + "\n"


def publish(router, include_actions=False, quiet=False):
    content = status()
    script = (
        "set -eu; mkdir -p /srv/cisco/state/status; "
        "cat > /srv/cisco/state/status/mac.txt.new; "
        "head -n 1 /srv/cisco/state/status/mac.txt.new > /srv/cisco/state/status/mac-summary.new; "
        "date +%s > /srv/cisco/state/status/mac_epoch.new; "
        "chmod 644 /srv/cisco/state/status/mac.txt.new /srv/cisco/state/status/mac-summary.new /srv/cisco/state/status/mac_epoch.new; "
        "mv /srv/cisco/state/status/mac.txt.new /srv/cisco/state/status/mac.txt; "
        "mv /srv/cisco/state/status/mac-summary.new /srv/cisco/state/status/mac-summary; "
        "mv /srv/cisco/state/status/mac_epoch.new /srv/cisco/state/status/mac_epoch"
    )
    if include_actions:
        script += ";\n" + PENDING_ACTIONS
    response = ssh(router, script, content)
    if not quiet:
        print(f"Published Mac status at {dt.datetime.now(dt.timezone.utc).isoformat()}")
    return response


def run_actions(router, pending=None):
    for row in (ssh(router, PENDING_ACTIONS) if pending is None else pending).splitlines():
        path, _, action = row.partition("\t")
        match = re.fullmatch(r"/srv/cisco/state/commands/([0-9]+)-[0-9]+", path)
        if match is None or action not in ACTIONS:
            continue
        if time.time() - int(match[1]) > ACTION_MAX_AGE:
            ssh(router, f"sed -i 's/^Status: pending$/Status: expired/' {path}")
            continue
        try:
            if action == "play-sound":
                subprocess.run(["afplay", "/System/Library/Sounds/Glass.aiff"], check=True, timeout=10)
            elif action == "mute-mac":
                subprocess.run(["osascript", "-e", "set volume output muted true"], check=True, timeout=10)
            elif action == "unmute-mac":
                subprocess.run(["osascript", "-e", "set volume output muted false"], check=True, timeout=10)
            elif action == "open-calendar":
                subprocess.run(["open", "-a", "Calendar"], check=True, timeout=10)
            elif action == "open-linphone":
                subprocess.run(["open", "-a", "Linphone"], check=True, timeout=10)
            elif action == "screen-saver":
                subprocess.run(["open", "-a", "/System/Library/CoreServices/ScreenSaverEngine.app"], check=True, timeout=10)
            ssh(router, f"sed -i 's/^Status: pending$/Status: completed/' {path}")
            print(f"Completed console action: {action}")
        except (subprocess.SubprocessError, OSError):
            ssh(router, f"sed -i 's/^Status: pending$/Status: failed/' {path}")
            print(f"Console action failed: {action}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--router", type=IPv4Address, required=True)
    parser.add_argument("--watch", action="store_true", help="publish every 45 seconds until stopped")
    parser.add_argument("--actions", action="store_true", help="opt in to the fixed Mac action allowlist")
    args = parser.parse_args()
    while True:
        try:
            pending = publish(args.router, include_actions=args.actions)
            if args.actions:
                run_actions(args.router, pending)
        except (subprocess.SubprocessError, OSError):
            if not args.watch:
                raise SystemExit("Could not reach the configured OpenWrt router")
            print("Could not publish Mac status")
        if not args.watch:
            return
        time.sleep(45)


if __name__ == "__main__":
    main()
