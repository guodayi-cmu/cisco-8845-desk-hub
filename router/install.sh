#!/bin/sh
# Run from a generated bundle on an OpenWrt host dedicated to this PBX.
set -eu
umask 077
cd -- "$(dirname -- "$0")"
[ "$(id -u)" = 0 ] || { echo "Run as root on OpenWrt." >&2; exit 1; }
[ -f /etc/openwrt_release ] || { echo "OpenWrt is required." >&2; exit 1; }
for name in asterisk dnsmasq uhttpd ip uci; do
    command -v "$name" >/dev/null || { echo "Required command missing: $name" >&2; exit 1; }
done
lan=$(cat rootfs/etc/cisco/lan-ip)
interface=$(cat rootfs/etc/cisco/lan-interface)
ip -4 addr show dev "$interface" | awk -v ip="$lan" '
    $1 == "inet" {split($2, addr, "/"); if (addr[1] == ip) found=1}
    END {exit !found}
' || { echo "The bundle address is not assigned to its LAN interface." >&2; exit 1; }
if channels=$(asterisk -rx 'core show channels' 2>/dev/null); then
    if ! printf '%s\n' "$channels" | grep -Eq '^0 active calls?$'; then
        echo "Wait until the PBX has no active calls." >&2
        exit 1
    fi
fi
/usr/sbin/dnsmasq --test --conf-file="$PWD/rootfs/etc/cisco/tftp.conf"

backup=$(mktemp -d /root/desk-hub-backup.XXXXXX)
find rootfs -type f | sed 's#^rootfs/##' > "$backup/bundle-files"
while IFS= read -r file; do
    if [ -f "/$file" ]; then
        mkdir -p "$backup/rootfs/$(dirname "$file")"
        cp -p "/$file" "$backup/rootfs/$file"
    fi
done < "$backup/bundle-files"
cp -p /etc/config/dhcp "$backup/dhcp"
printf 'Backup: %s\n' "$backup"

find rootfs -type d -exec chmod 755 {} \;
chown -R root:root rootfs
cp -Rp rootfs/. /
chown root:asterisk /etc/asterisk/pjsip.conf
if [ -f /etc/asterisk/manager-user.conf ]; then
    chown root:asterisk /etc/asterisk/manager-user.conf
fi
mkdir -p /var/lib/asterisk/astdb
chown asterisk:asterisk /var/lib/asterisk/astdb
if [ -f /srv/cisco/state/cgi-auth ]; then
    chown root:nogroup /srv/cisco/state/cgi-auth
fi

/etc/init.d/asterisk enable
/etc/init.d/asterisk restart
for service in cisco-hub cisco-console cisco-tftp; do
    [ -x "/etc/init.d/$service" ] || continue
    "/etc/init.d/$service" enable
    "/etc/init.d/$service" restart
done
printf 'Review dhcp.uci before applying the handset DHCP reservation.\n'
