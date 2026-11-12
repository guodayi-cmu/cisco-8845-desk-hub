# Cisco 8845 Desk Hub

OpenWrt and Asterisk provisioning for a Cisco 8845 Enterprise SIP desk phone.
Dial **600** for echo or **601** for a five-second test tone. The native
Desk Hub and browser dashboard at port 8089 display call status, weather, and
SIP messages. The Messages key opens the handset inbox.

Use Python 3.11 or later to generate a private bundle with your own LAN and phone details.

```sh
python3 router/build_bundle.py --lan-ip 10.70.0.1 --lan-network 10.70.0.0/24 \
  --phone-mac 02:00:00:00:00:20 --phone-ip 10.70.0.20 --output build/desk-hub
```

Install Asterisk with PJSIP, uhttpd, and a TFTP-capable dnsmasq on a dedicated
OpenWrt host. Copy the rootfs, installer, and DHCP snippet to a private
directory on the router. Run the installer as root and review the DHCP snippet
before applying it. Pass `--service-keys` for native line shortcuts.

The optional `mac/status_bridge.py` publishes desktop status over SSH.

The bundled profile uses plain SIP and TFTP on a trusted LAN.

Build the router calendar parser and configure a public iCloud calendar
using the [feed guide](docs/feeds.md).

Available under the [MIT License](LICENSE).
