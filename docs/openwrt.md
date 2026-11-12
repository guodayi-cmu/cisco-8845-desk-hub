# Install on OpenWrt

Use a Cisco 8845 in Enterprise SIP mode, a compatible power adapter or PoE, and an OpenWrt 24.10 host with a free LAN port 8089 and TFTP port 69. MPP/3PCC phones use a different provisioning format. The North American network tone locale is separate from the display language and time zone.

The installer replaces Asterisk configuration on a dedicated PBX host. Back up the router first. For an existing PBX, merge the files and inspect the dialplan instead. Leave WAN forwarding disabled for SIP, RTP, TFTP, and the dashboard. AMI binds to loopback only.

## Setup

1. Install router packages from the matching OpenWrt feeds. On OpenWrt 24.10, use the following package names.

   ```sh
   opkg update
   opkg install asterisk asterisk-pjsip asterisk-bridge-simple \
     asterisk-codec-alaw asterisk-codec-g722 asterisk-codec-ulaw \
     asterisk-res-format-attr-h264 asterisk-res-rtp-asterisk \
     asterisk-app-playtones asterisk-app-userevent asterisk-func-uri \
     asterisk-func-channel asterisk-res-mwi-external-ami asterisk-pbx-spool \
     uhttpd curl ca-bundle
   ```

   Use a dnsmasq build with TFTP support, such as `dnsmasq-full`, and a BusyBox build with `nc`. Enable the LAN NTP server if you will use the generated DHCP option 42.

2. Build the bundle as shown in the [README](../README.md). Use the router's real LAN interface with `--lan-interface` if it differs from `br-lan`. Reserve a free address for the phone in that same network. If needed, set `--timezone` to an IANA zone and `--cisco-timezone` to its Cisco time zone label. Set the router's own time zone for message timestamps.

3. Transfer only `rootfs/`, `install.sh`, and `dhcp.uci` over SSH to a private directory on the router, for example `/tmp/desk-hub`. Keep `extensions.json` on the computer that generated the bundle. On the router:

   ```sh
   cd /tmp/desk-hub
   sh install.sh
   cat dhcp.uci
   uci batch < dhcp.uci
   /etc/init.d/dnsmasq reload
   ```

   Review the two named DHCP sections before applying them. The generated entries reserve the phone's IP and supply TFTP and NTP options to that device. If the phone already has a reservation, merge the settings into it. The installer prints the backup location for the files it replaces.

4. Connect the phone's network port, power it up, and confirm it downloads its SEP profile. Check registration with `asterisk -rx 'pjsip show contacts'`. Dial 600 and then 601. Connect your softphones to the router's LAN IP on port 5060 using the assigned usernames and generated passwords.

5. Open the native Desk Hub and browser dashboard. Send a SIP message to 1001 and open the phone's Messages key to check the unread indicator. The SIP Message inbox is for LAN extensions. Carrier SMS and voicemail use different services.

The provisioning template leaves the installed firmware intact. For Simplified or Traditional Chinese firmware controls, obtain the matching Cisco endpoint locale and place its `sl-bev-sip.jar` under `/srv/cisco/tftp/Chinese_China/` or `/srv/cisco/tftp/Chinese_Taiwan/`. Generate the profile with `--phone-locale zh_CN` or `zh_TW` as appropriate. The bundled custom Desk Hub screens are in English.

## Optional Mac status

From a Mac with a trusted OpenWrt SSH host key, run `python3 mac/status_bridge.py --router ROUTER_IP --watch`. The helper publishes status every 45 seconds. To enable the fixed Mac actions as well, generate the bundle with `--mac-actions` and start the helper with `--actions`. Use these controls only on a LAN whose members you trust.

## Recovery

Stop the project services, then use the installer backup's `bundle-files` list to restore the corresponding files from its `rootfs/`. Remove files listed there for which no backup exists if they were created solely by the bundle. Restore the DHCP entries or the backed-up DHCP configuration, then restart the affected services while idle. Keep the backup private because it can contain provisioned credentials.

References: [Cisco 8800 IP Phone administration](https://www.cisco.com/c/en/us/support/collaboration-endpoints/ip-phone-8800-series/products-maintenance-guides-list.html), [Enterprise SIP profile fields](https://usecallmanager.nz/sepmac-cnf-xml.html), [OpenWrt telephony packages](https://github.com/openwrt/telephony).
