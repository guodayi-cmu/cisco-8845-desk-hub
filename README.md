# Cisco 8845 Desk Hub

Use the Cisco 8845 as a LAN phone, a text inbox, and a desk calendar. OpenWrt serves the phone's native XML menus and a browser dashboard. Asterisk handles calls and SIP messages. An optional Mac receiver lets you dial Codex Voice from the handset.

The reference setup used a CP-8845 with Enterprise SIP 14.3(1), OpenWrt 24.10, and Asterisk 20. Start with a phone that can already accept local Enterprise SIP provisioning. Use a trusted LAN or isolated voice VLAN.

## Quick start

1. Install the router packages and check the LAN interface. [OpenWrt setup](docs/openwrt.md#before-you-start)
2. Generate a private bundle on your computer with Python 3.11 or later. Replace the sample addresses and MAC with your own. Choose a new output directory.

   ```sh
   python3 router/build_bundle.py \
     --lan-ip 10.70.0.1 --lan-network 10.70.0.0/24 \
     --phone-mac 02:00:00:00:00:20 --phone-ip 10.70.0.20 \
     --service-keys --output build/desk-hub
   ```

3. Transfer the bundle, review the DHCP reservation, and start the services. [Install and verify](docs/openwrt.md#install-the-bundle)
4. Dial **600** and speak. Hang up and dial **601** for a five-second tone. Open **Applications → Desk Hub** and visit `http://10.70.0.1:8089/` using your router's address.

**Keep the bundle private.** Every build generates new SIP passwords for all three extensions and a new Asterisk Manager secret. Installing a new bundle rotates the credentials. Keep the matching `extensions.json` for your softphones. [Updating an installation](docs/openwrt.md#updates-and-recovery)

## What you can use

| Feature | How to use it |
| --- | --- |
| Calls and video | Dial `1001` for the desk phone or `1002` and `1003` for softphones. H.264 video requires compatible endpoints. |
| Text messaging | Press **Messages** for the inbox. Opening an incoming message marks it read. The lamp tracks unread messages. |
| Line keys | With `--service-keys`, the four left keys open Calendar, Messages, Weather, and Mac status. Without it, buttons 2–4 dial `600`, `1002`, and `601`. The right-hand keys stay native session keys. All of them answer on the line screen only: inside Desk Hub the application holds the screen, so use the soft keys. Every page with a free slot offers **Exit**, and the others reach it through **Home** or **Back**. |
| Weather and calendar | Configure either feed on the router. Both can update while the Mac is asleep. The phone shows one list of upcoming events and a four-row forecast, and each row opens a detail page. [Feed setup](docs/feeds.md) |
| Page icons | Every row carries the icon for its own content: a clock for timed events, a calendar for all-day events, and the current condition for each weather row. Rebuild the 22 icons with `python3 tools/build_icons.py`. |
| Calendar reminders | Enable reminders from **More → Calendar reminders** or the dashboard. [Timing and quiet hours](docs/feeds.md#reminders) |
| Mac status and controls | Run the optional status publisher. Controls require a separate opt-in. [Mac helper](docs/openwrt.md#optional-mac-helper) |
| Codex Voice | Add `--voice-ip` to the bundle and run the Mac receiver. Dial `7001` from `1001`. [Voice setup](voice/README.md) |

The phone uses a two-minute backlight timeout. Press a key to wake it. The line screen stays as the default home screen. [Troubleshooting](docs/troubleshooting.md)

## Network boundaries

The local setup uses plain SIP, RTP, HTTP, and TFTP. Anyone with access to the provisioning files can read the phone credentials. The dashboard exposes messages and calendar data to LAN clients. Keep these services off the public internet. Restrict access to the optional voice receiver to the PBX.

## Screens and architecture

All images below use fictional data and reserved documentation addresses (`192.0.2.0/24`, `10.70.0.0/24`). Regenerate them locally with `python3 tools/generate_docs_images.py` (requires Pillow and Go).

![Desk Hub on a CP-8845](docs/images/phone-desk-hub.png)

The animation steps through the home page, the calendar list, an event, the forecast, a forecast detail, Mac status, and the inbox.

![Desk Hub pages](docs/images/phone-pages.gif)

| Browser dashboard | Native phone menus |
| --- | --- |
| ![Browser dashboard](docs/images/dashboard-overview.png) | ![Native phone menus](docs/images/phone-native-pages.png) |

![System architecture](docs/images/architecture.png)

![Codex Voice call and hangup lifecycle](docs/images/codex-voice-flow.png)

## Development

Run the offline checks from the repository root. The calendar module requires Go 1.26.1 or later.

```sh
python3 -m unittest discover -s router/tests
(cd router/calendar-feed && go test ./...)
```

After installing the [voice dependencies](voice/README.md#prepare-the-mac), run `.venv/bin/python -m unittest discover -s voice/tests`. These checks use local fixtures. Use the [handset checks](docs/openwrt.md#verify-the-phone) for live calls and messaging.

## License

The project uses the [MIT License](LICENSE). See [third-party notices](THIRD_PARTY_NOTICES.md) for bundled components. Obtain Cisco firmware and language resources separately from their distributor.
