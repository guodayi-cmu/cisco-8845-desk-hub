# Troubleshooting

Use the phone and router checks first. A registered line and a working echo test let you diagnose an XML menu or data feed independently from SIP.

## Phone display and menus

| Symptom | Check |
| --- | --- |
| The display goes dark after two minutes | Press a key to wake it. The generated profile sets `displayIdleTimeout` to `00:02`. |
| The side keys do nothing inside Desk Hub | The application holds the whole screen, so the line and session keys stop answering until you leave it. Press **Exit** on a page that offers it, or **Home**/**Back** and then **Exit**, to return to the line screen. |
| The line screen appears instead of Desk Hub | Open **Applications → Desk Hub**. The line screen is the default home. The four left shortcuts require `--service-keys` and a profile reload. |
| Desk Hub reports an error or keeps loading | Open `http://ROUTER_IP:8089/cgi-bin/phone?page=menu` from a computer on the same LAN. Confirm that it returns a `CiscoIPPhoneIconFileMenu` XML document and uses the actual router address in its links. |
| Firmware menus use an unexpected language | Check the downloaded SEP profile, the selected `--phone-locale` and the matching locale JAR in TFTP. The custom Desk Hub pages use English. |
| The phone clock and calendar disagree | Compare the phone's Cisco zone label, the generated IANA display zone, and the router's clock and NTP settings. |

On the router, check the web and TFTP services.

```sh
/etc/init.d/cisco-console status
/etc/init.d/cisco-tftp status
logread -e dnsmasq-tftp
```

## Registration, calls, and messages

- **1001 is missing.** Check that the phone got the expected reservation and DHCP option 150, then look for its `SEP<MAC>.cnf.xml` request in the TFTP log. Compare the generated handset profile and Asterisk credentials from the same bundle. Use `asterisk -rx 'pjsip show contacts'` to confirm registration.
- **600 connects without echo.** If 601 also connects silently, check UDP media reachability between the handset and the PBX. If the handset registers but neither number connects, check the active dialplan with `asterisk -rx 'dialplan show internal'`.
- **A message says it was saved.** Check that the recipient is registered and its SIP client supports SIP MESSAGE. Saving a copy can succeed even if delivery fails.
- **The lamp stays off or on.** Confirm the inbox works, then check that the local AMI listener is active and the external MWI module is loaded. Run `/usr/libexec/cisco-mwi sync` on the router to publish the current count.

## Calendar, weather, and Mac status

- **Calendar is empty or stale.** Check `/usr/libexec/cisco-calendar status`. If no update succeeds, inspect `logread -e cisco-calendar` and confirm the parser matches the router architecture. A subscription can stop working if sharing is disabled. An unsupported calendar time zone or recurrence can also prevent a refresh. [Calendar setup](feeds.md#icloud-calendar)
- **Weather is unavailable.** Confirm a location is configured in `/etc/cisco/weather.conf`, run `/usr/libexec/cisco-weather` on the router, then reopen the page. [Weather setup](feeds.md#weather)
- **Reminders do not ring.** Check that reminders are enabled, the calendar is fresh, the event is within the lead time, and the phone is idle and outside quiet hours. Each occurrence is attempted once. [Reminder settings](feeds.md#reminders)
- **Mac status is stale.** From the Mac, check that the status helper can connect to the router using its verified SSH host key. Check both opt-ins if status works but controls are missing. [Mac helper](openwrt.md#optional-mac-helper)

## Codex Voice

1. Dial 600 to verify the base phone setup. On the router, run `asterisk -rx 'dialplan show 7001@internal'` to verify that 7001 is active. Place the test call from 1001.
2. Check that the Mac is awake, the address still matches `--voice-ip`, and the listening window has started. If the receiver never emits `sip_incoming`, check the route and UDP 15160 between the PBX and Mac.
3. If the call arrives but Voice fails to start, run the [native Voice probe](../voice/README.md#check-the-connection). Check that Codex is signed in and both named BlackHole devices are available.
4. If the call is answered but audio is one-way, check UDP media reachability and both virtual audio devices. Fast pickup uses `--warm` and requires waiting for the preconnection to complete.

Share only relevant error lines. Remove real addresses, device identifiers, credentials, subscription links and call identifiers from anything you post publicly.
