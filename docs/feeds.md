# Calendar, weather, and reminders

Both feeds run on OpenWrt. Configure them independently when generating the [installation bundle](openwrt.md#build-the-bundle). The router needs a working clock, DNS and outbound HTTPS.

## iCloud calendar

Use a public, read-only iCloud calendar link. Anyone with the link can read the calendar. Keep it out of command arguments, commits, and screenshots. The dashboard and phone display the resulting events to LAN clients.

Build the parser on your computer with Go 1.26.1 or later. This example targets a 64-bit ARM router. Check `uname -m` on the router before choosing `GOARCH`.

```sh
mkdir -p build
(cd router/calendar-feed && CGO_ENABLED=0 GOOS=linux GOARCH=arm64 \
  go build -trimpath -ldflags='-s -w' -o ../../build/calendar-tool .)
```

Add `--calendar-binary build/calendar-tool` to the bundle command. After installing the bundle, create the subscription file on the router with a private editor. Paste a single `webcal` or HTTPS iCloud published calendar URL.

```sh
umask 077
vi /etc/cisco/calendar-url
chmod 600 /etc/cisco/calendar-url
/etc/init.d/cisco-calendar enable
/etc/init.d/cisco-calendar start
/usr/libexec/cisco-calendar status
```

The first fetch runs in the background. Check `health_status=ok` and `last_success` after it finishes. Open **Calendar** on the phone to see one list of every event that has not ended yet. The parser keeps at most 200 events from the feed; within that set the renderer drops nothing and caps nothing, so a long week stays reachable by scrolling. Select an event for its detail page. **Back** returns to the calendar.

The router stores the compressed parser in `/usr/share/cisco/` and checks its SHA-256 digest when unpacking it into RAM. The raw feed stays in `/tmp/cisco-calendar-data/`. Rendered pages and the JSON snapshot live under `/srv/cisco/calendar/`. A failed update preserves the last successful snapshot. An HTTP 304 response reuses the cached feed and recalculates the date window.

Edit `/etc/cisco/calendar.conf` and restart `cisco-calendar` to apply changes.

| Setting | Default | Accepted values |
| --- | --- | --- |
| `refresh_seconds` | `3600` | 900–86400 seconds |
| `lookahead_days` | `8` | 1–31 days starting today |
| `display_timezone` | `UTC` | IANA zone used for display and events without a time zone |

The default freshness window is two hours, twice the refresh interval. For a manual update, run `/usr/libexec/cisco-calendar refresh`. During a rate limit, the service waits until the retry time before making another request. [iCloud sharing](https://support.apple.com/guide/icloud/share-a-calendar-mm6b1a9479/icloud)

## Weather

Add `--weather-location LAT LON` with your own coordinates. The generator writes `/etc/cisco/weather.conf`. The router sends the coordinates to Open-Meteo about every ten minutes and caches current conditions and a three-day forecast.

The phone shows the current conditions and the next three days as four rows, each with the icon for its own condition. Selecting the current conditions opens a detail page with the feels-like temperature, humidity, wind, and update time; selecting a forecast day shows that day's minimum, maximum, and precipitation. The home page uses the current condition icon for its weather row and falls back to a generic one when the reading is stale.

The phone reloads the weather page every minute. The dashboard polls every 30 seconds. These refreshes read the cache. The dashboard flags readings older than 20 minutes as stale. The phone stops showing readings after 25 minutes.

On the router, run `/usr/libexec/cisco-weather` to request a fresh forecast. Check the timestamp with `cat /srv/cisco/state/status/weather_epoch`. [Open-Meteo forecast parameters](https://open-meteo.com/en/docs)

## Reminders

After verifying the calendar, open **More → Calendar reminders** on the phone or use the dashboard. Reminders start off. Choose a lead time of 5, 10 or 15 minutes. The scheduler checks once a minute for an upcoming event and a fresh calendar. It skips active calls and quiet hours. It queues one call per occurrence to extension `1001`. Answer to hear the five-second tone.

Quiet hours default to 22:00–08:00 in the configured time zone. To change them, write one 24-hour `HH:MM` value to each of these files under `/srv/cisco/state/settings/` on the router.

- `reminder_dnd_start` sets the beginning of quiet hours.
- `reminder_dnd_end` sets the end. Equal start and end times silence reminders all day.

For a test, use an event in the next few minutes outside quiet hours. Check that the handset is registered and idle. A queued reminder counts as an attempt even if the phone goes unanswered.
