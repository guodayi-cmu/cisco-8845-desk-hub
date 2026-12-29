# Install on OpenWrt

## Before you start

Use a Cisco 8845 with Enterprise SIP firmware, a compatible power adapter or PoE, and a dedicated OpenWrt PBX. MPP/3PCC firmware uses a different profile format. The installer replaces Asterisk configuration and restarts the PBX. Back up the router first. For an existing PBX, review and merge the generated files manually.

Check the LAN interface and subnet on the router. Substitute your interface for `br-lan` if needed.

```sh
ip -4 addr show dev br-lan
df -h /overlay /tmp
```

Reserve an unused IPv4 address for the handset on the same private subnet as the router. The sample commands use `10.70.0.1` for the router and `10.70.0.20` for the phone. Use a TFTP-capable dnsmasq build, such as `dnsmasq-full`, and a BusyBox build with `nc`. The generated DHCP snippet expects the router to serve NTP.

Install the packages from the matching OpenWrt 24.10 feeds.

```sh
opkg update
opkg install asterisk asterisk-pjsip asterisk-bridge-simple \
  asterisk-codec-alaw asterisk-codec-g722 asterisk-codec-ulaw \
  asterisk-res-format-attr-h264 asterisk-res-rtp-asterisk \
  asterisk-app-playtones asterisk-app-userevent asterisk-func-uri \
  asterisk-func-channel asterisk-res-mwi-external-ami asterisk-pbx-spool \
  uhttpd curl ca-bundle
```

The dedicated TFTP instance needs UDP 69. Asterisk uses TCP and UDP 5060 for SIP and UDP 10000–10199 for media. The dashboard and XML service share TCP 8089. Asterisk Manager listens on loopback port 5038. Limit access to the trusted LAN. [OpenWrt telephony packages](https://github.com/openwrt/telephony/blob/openwrt-24.10/net/asterisk/Makefile)

## Build the bundle

Start with the [quick start command](../README.md#quick-start). Add the options you need to that same invocation.

| Option | Effect |
| --- | --- |
| `--lan-interface` | Select the router's LAN interface. The default is `br-lan`. |
| `--service-keys` | Assign the four left keys to Calendar, Messages, Weather, and Mac status instead of speed dials. |
| `--timezone` | Set the IANA zone for the dashboard, feeds and reminders. The default is UTC. |
| `--cisco-timezone` | Set the corresponding Cisco zone label for the phone clock. The default is `Coordinated Universal Time`. |
| `--phone-locale` | Select `en_US`, `zh_CN` or `zh_TW` for firmware controls. |
| `--weather-location LAT LON` | Request forecasts for a location. |
| `--calendar-binary PATH` | Include the Linux calendar parser. [Build instructions](feeds.md#icloud-calendar) |
| `--mac-actions` | Allow the optional Mac helper to process a fixed set of actions. |
| `--voice-ip IP` | Add the 7001 route and dial template for a Mac with a stable LAN address. [Voice setup](../voice/README.md) |

Set the router's own time zone for message timestamps. For non-UTC zones, check that the router has the relevant zone data. The network tone locale is `United_States`. [Cisco profile fields](https://usecallmanager.nz/sepmac-cnf-xml.html)

## Install the bundle

Run these commands on the computer that generated the bundle. Replace the example address throughout. Verify the router's SSH host key first. The commands use legacy SCP for OpenWrt systems with Dropbear and no SFTP subsystem.

```sh
ssh root@10.70.0.1 'mkdir -m 700 /tmp/desk-hub'
scp -O -r build/desk-hub/rootfs build/desk-hub/install.sh \
  build/desk-hub/dhcp.uci root@10.70.0.1:/tmp/desk-hub/
ssh root@10.70.0.1
```

Keep `extensions.json` on your computer. On the router, inspect the proposed DHCP changes before installing.

```sh
cd /tmp/desk-hub
cat dhcp.uci
uci show dhcp.desk_hub_8845
uci show dhcp.desk_hub_phone
```

The two sections may be absent on a first install. The snippet sets a reservation and tags the phone for option 150 (TFTP) and option 42 (NTP). If the handset already has a reservation, merge the settings into that entry. Check for other pending DHCP changes before committing.

Run the installer with the PBX idle. Save the backup path it prints. Apply the reviewed snippet only if it matches your network.

```sh
sh install.sh
uci batch < dhcp.uci
/etc/init.d/dnsmasq reload
```

The installer enables Asterisk, `cisco-hub`, `cisco-console` and `cisco-tftp`. Start the optional calendar separately after adding the subscription. [Calendar setup](feeds.md#icloud-calendar)

## Verify the phone

1. Connect the phone's network port and power it up. Check the TFTP log and registration on the router.

   ```sh
   logread -e dnsmasq-tftp
   asterisk -rx 'pjsip show contacts'
   asterisk -rx 'dialplan show internal'
   ```

2. Check for extension `1001` and dial `600`. Speak and listen for your echo. Hang up and dial `601` to hear a five-second tone followed by an automatic hangup.
3. Open **Applications → Desk Hub**. Press **More → System status** to check the PBX and extensions. The browser dashboard is at `http://10.70.0.1:8089/` in this example.
![Native phone menus](images/phone-native-pages.png)

![Browser dashboard](images/dashboard-overview.png)

4. Configure each softphone with the router's LAN IP, port `5060`, and its own extension as both username and authentication ID. Use the password from the matching `extensions.json`. Each extension permits one active contact.
5. Send a SIP text from `1002` to `1001`. Check the lamp, open **Messages**, then read the message. The unread count should fall. Reply from the phone to the online softphone. [Troubleshooting](troubleshooting.md)

The installer supplies a SEP profile and dial template. For Simplified or Traditional Chinese firmware controls, obtain the matching Cisco endpoint locale and place `sl-bev-sip.jar` in `/srv/cisco/tftp/Chinese_China/` or `/srv/cisco/tftp/Chinese_Taiwan/`. Select `zh_CN` or `zh_TW` when building. The custom XML pages and dashboard use English.

## Optional Mac helper

The helper publishes status over SSH. Use a trusted host key and a working noninteractive SSH login as `root` on the router. Run from the repository root on the Mac.

```sh
python3 mac/status_bridge.py --router 10.70.0.1 --watch
```

Omit `--watch` for one update. Watch mode publishes every 45 seconds. The status expires after 120 seconds. To process actions, build with `--mac-actions` and add `--actions` to the command. The helper accepts only sound playback, mute, unmute, opening Calendar or Linphone, and starting the screensaver. Requests older than two minutes expire. Stop the helper with Ctrl-C.

## Updates and recovery

A fresh bundle generates new passwords. Keep the prior bundle and credentials until the new setup works. After installing a replacement, reload the phone's profile and update both softphones. For a page-only change, update the rendered file under `/srv/cisco/www/` and reopen the page. Source templates contain placeholder addresses.

The installer overlays files. Omitting an optional feature on a later build can leave its earlier configuration on the router. Review the voice include files, weather configuration, calendar subscription and Mac action flag when retiring a feature.

For recovery, stop the affected services while idle. Use the backup's `bundle-files` list to restore each replaced file from its `rootfs/`. Remove only files created by that installation. Restore the relevant DHCP entries from the backup's `dhcp` file, reload dnsmasq and restart the affected services. Protect the backup and the private staging directory.
