#!/usr/bin/env python3
"""Create a private OpenWrt installation bundle for a specific LAN."""

import argparse
import gzip
import hashlib
from ipaddress import IPv4Address, IPv4Network
import json
from pathlib import Path
import re
import secrets
import shutil
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from enroll_phone import LOCALES, profile

ROOT = Path(__file__).resolve().parent
FILES = ROOT / "files"
PRIVATE_NETWORKS = [IPv4Network(cidr) for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]
EXTENSIONS = ("1001", "1002", "1003")


def hardware_address(value):
    value = re.sub(r"[:-]", "", value).upper()
    if not re.fullmatch(r"[0-9A-F]{12}", value) or int(value[:2], 16) & 1 or int(value, 16) == 0:
        raise argparse.ArgumentTypeError("Expected a unicast MAC address with 12 hexadecimal digits")
    return value


def save(root, name, contents, mode=0o644):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(contents.encode() if isinstance(contents, str) else contents)
    path.chmod(mode)


def configure(args):
    lan = args.lan_network
    hosts = [args.lan_ip, args.phone_ip]
    if args.voice_ip is not None:
        hosts.append(args.voice_ip)
    if not any(lan.subnet_of(network) for network in PRIVATE_NETWORKS):
        raise ValueError("Use an RFC 1918 LAN network")
    if len(set(hosts)) != len(hosts) or any(
        ip not in lan or ip in {lan.network_address, lan.broadcast_address} for ip in hosts
    ):
        raise ValueError("The router, phone and optional voice host must be distinct usable LAN addresses")
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,15}", args.lan_interface):
        raise ValueError("Invalid LAN interface name")
    if not re.fullmatch(r"[A-Za-z0-9_+/-]+", args.timezone):
        raise ValueError("Invalid IANA time zone")
    try:
        ZoneInfo(args.timezone)
    except ZoneInfoNotFoundError as error:
        raise ValueError("Unknown IANA time zone") from error
    if not re.fullmatch(r"[A-Za-z0-9 +_/()-]{1,80}", args.cisco_timezone):
        raise ValueError("Invalid phone time zone label")
    hub = (FILES / "etc/init.d/cisco-hub").is_file()
    if (args.service_keys or args.mac_actions or args.weather_location is not None) and not hub:
        raise ValueError("This source tree does not contain the desk hub")
    if args.voice_ip and not (ROOT / "voice-templates/dialplan.xml").is_file():
        raise ValueError("This source tree does not contain the voice extension")
    if args.calendar_binary and not (FILES / "usr/libexec/cisco-calendar").is_file():
        raise ValueError("This source tree does not contain the calendar service")
    if args.weather_location is not None:
        lat, lon = args.weather_location
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("Weather latitude or longitude is out of range")
    return hub


def build(args):
    hub = configure(args)
    credentials = {extension: secrets.token_hex(24) for extension in EXTENSIONS}
    values = {
        "192.0.2.0/24": str(args.lan_network),
        "192.0.2.1": str(args.lan_ip),
        "192.0.2.20": str(args.phone_ip),
        "192.0.2.30": str(args.voice_ip or args.lan_ip),
        "br-lan": args.lan_interface,
        "@DISPLAY_TIMEZONE@": args.timezone,
        **{f"@PASSWORD_{key}@": value for key, value in credentials.items()},
    }
    pattern = re.compile("|".join(map(re.escape, sorted(values, key=len, reverse=True))))

    def render(text):
        return pattern.sub(lambda match: values[match.group()], text)

    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    save(args.output, ".gitignore", "*\n")
    overlay = args.output / "rootfs"
    for source in sorted(FILES.rglob("*")):
        if source.is_dir():
            continue
        if source.is_symlink():
            raise ValueError("Unexpected symlink in the OpenWrt overlay")
        name = source.relative_to(FILES)
        contents = source.read_bytes() if name.suffix == ".png" else render(source.read_text())
        save(overlay, name, contents, source.stat().st_mode & 0o777)

    save(overlay, "etc/asterisk/pjsip.conf", render((ROOT / "pjsip.conf.template").read_text()), 0o640)
    phone = profile(credentials["1001"], str(args.lan_ip), service_keys=args.service_keys,
                    inbox=hub, timezone=args.timezone, cisco_timezone=args.cisco_timezone,
                    user_locale=args.phone_locale)
    save(overlay, f"srv/cisco/tftp/SEP{args.phone_mac}.cnf.xml", phone, 0o644)
    save(overlay, "etc/cisco/lan-ip", f"{args.lan_ip}\n")
    save(overlay, "etc/cisco/lan-interface", f"{args.lan_interface}\n")
    if hub:
        secret = secrets.token_hex(24)
        save(overlay, "etc/asterisk/manager-user.conf", f"""[cisco]
secret={secret}
deny=0.0.0.0/0
permit=127.0.0.1/255.255.255.255
read=user
write=message,call
""", 0o640)
        save(overlay, "srv/cisco/state/cgi-auth",
             f"1001\n{credentials['1001']}\nSEP{args.phone_mac}\n{args.phone_ip}\n", 0o640)
    if args.mac_actions:
        save(overlay, "srv/cisco/state/settings/mac_actions_enabled", "1\n", 0o644)
    if args.weather_location is not None:
        lat, lon = args.weather_location
        save(overlay, "etc/cisco/weather.conf",
             f"latitude={lat}\nlongitude={lon}\ntimezone={args.timezone}\n", 0o600)
    if args.calendar_binary:
        binary = args.calendar_binary.read_bytes()
        if not binary.startswith(b"\x7fELF"):
            raise ValueError("Expected a Linux ELF binary built for the router")
        save(overlay, "usr/share/cisco/calendar-tool.gz", gzip.compress(binary, mtime=0))
        save(overlay, "usr/share/cisco/calendar-tool.sha256", hashlib.sha256(binary).hexdigest() + "\n")
        save(overlay, "etc/cisco/calendar.conf",
             f"display_timezone={args.timezone}\nrefresh_seconds=3600\nlookahead_days=8\n")
    if args.voice_ip:
        for name in ("extensions-voice.conf", "extensions-voice-include.conf", "pjsip-voice.conf"):
            save(overlay, f"etc/asterisk/{name}", render((ROOT / "voice-templates" / name).read_text()))
        save(overlay, "srv/cisco/tftp/dialplan.xml", (ROOT / "voice-templates/dialplan.xml").read_text())

    dhcp = f"""set dhcp.desk_hub_8845=host
set dhcp.desk_hub_8845.name='desk-hub-8845'
set dhcp.desk_hub_8845.mac='{args.phone_mac}'
set dhcp.desk_hub_8845.ip='{args.phone_ip}'
set dhcp.desk_hub_8845.tag='desk_hub_phone'
set dhcp.desk_hub_phone=tag
delete dhcp.desk_hub_phone.dhcp_option
add_list dhcp.desk_hub_phone.dhcp_option='150,{args.lan_ip}'
add_list dhcp.desk_hub_phone.dhcp_option='42,{args.lan_ip}'
commit dhcp
"""
    mac = ":".join(args.phone_mac[i:i+2] for i in range(0, 12, 2))
    save(args.output, "dhcp.uci", dhcp.replace(f"mac='{args.phone_mac}'", f"mac='{mac}'"), 0o600)
    save(args.output, "extensions.json", json.dumps(credentials, indent=2) + "\n", 0o600)
    shutil.copyfile(ROOT / "install.sh", args.output / "install.sh")
    (args.output / "install.sh").chmod(0o755)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lan-ip", type=IPv4Address, required=True)
    parser.add_argument("--lan-network", type=IPv4Network, required=True)
    parser.add_argument("--lan-interface", default="br-lan")
    parser.add_argument("--phone-mac", type=hardware_address, required=True)
    parser.add_argument("--phone-ip", type=IPv4Address, required=True)
    parser.add_argument("--output", type=Path, required=True, help="new private output directory")
    parser.add_argument("--timezone", default="UTC", help="IANA time zone for calendars and weather")
    parser.add_argument("--cisco-timezone", default="Coordinated Universal Time",
                        help="Cisco time zone name corresponding to --timezone")
    parser.add_argument("--phone-locale", choices=LOCALES, default="en_US")
    parser.add_argument("--service-keys", action="store_true", help="use four left keys for native XML pages")
    parser.add_argument("--mac-actions", action="store_true", help="allow the optional Mac helper to take actions")
    parser.add_argument("--weather-location", nargs=2, type=float, metavar=("LAT", "LON"))
    parser.add_argument("--calendar-binary", type=Path, help="local Linux calendar parser binary")
    parser.add_argument("--voice-ip", type=IPv4Address, help="optional Mac SIP receiver address")
    args = parser.parse_args()
    try:
        build(args)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Bundle generated at {args.output}. Keep the bundle and extensions.json private.")


if __name__ == "__main__":
    main()
