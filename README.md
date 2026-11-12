# Cisco 8845 Desk Hub

Run a Cisco 8845 Enterprise SIP desk phone on OpenWrt and Asterisk. The phone renders native XML menus, and the same router serves a browser dashboard for calls, messages, weather, and calendars.

| Extension | Purpose |
| --- | --- |
| 1001 | Cisco 8845 |
| 1002, 1003 | Desktop and mobile SIP clients, such as Linphone |
| 600 | Audio echo test |
| 601 | Five-second tone |
| 7001 | Optional Codex Voice receiver on a Mac |

The native Messages key opens a SIP text inbox and the message indicator reflects unread messages. The four left keys can open weather, calendar, Mac status, and messages. OpenWrt runs the calendar and weather jobs. The optional voice bridge uses Codex's native voice session. Closing a call or its listening window leaves accepted tasks running on the Mac.

The original hardware setup used a Cisco CP-8845 with Enterprise SIP 14.3(1), OpenWrt 24.10, and Asterisk 20. Start with an already provisionable Enterprise phone and use a dedicated, trusted LAN or voice VLAN. See [OpenWrt setup](docs/openwrt.md), [calendar and weather](docs/feeds.md), and [Codex Voice](voice/README.md).

## Generate a bundle

Use Python 3.11 or later on your computer. Substitute your router address, subnet, and the phone's MAC and reserved IP for the sample values.

```sh
python3 router/build_bundle.py \
  --lan-ip 10.70.0.1 --lan-network 10.70.0.0/24 \
  --phone-mac 02:00:00:00:00:20 --phone-ip 10.70.0.20 \
  --service-keys --output build/desk-hub
```

Open `http://ROUTER_IP:8089/` after following the setup guide. On the phone, open **Applications → Desk Hub** or use the configured line keys.

The generated bundle contains unique SIP credentials and device configuration. Keep it private. The dashboard and TFTP service are intended for a trusted LAN. They use plain HTTP and TFTP, and base calls use SIP/RTP without encryption. Keep these ports off the public internet.

## Development

```sh
python3 -m unittest discover -s router/tests
(cd router/calendar-feed && go test ./...)
```

For the voice unit tests, install [the voice dependencies](voice/README.md), then run `python -m unittest discover -s voice/tests`. The automated tests do not place a handset call.

## License

Original project code is available under the [MIT License](LICENSE). See [third-party notices](THIRD_PARTY_NOTICES.md) for the bundled MIT components. Obtain Cisco firmware, endpoint locale files, and other runtime dependencies from their distributors.
