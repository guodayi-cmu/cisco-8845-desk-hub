# Calendar, weather, and reminders

## iCloud calendar

Build the parser for the router's CPU. For a 64-bit ARM OpenWrt router, from the repository root:

```sh
mkdir -p build
(cd router/calendar-feed && CGO_ENABLED=0 GOOS=linux GOARCH=arm64 \
  go build -trimpath -ldflags='-s -w' -o ../../build/calendar-tool .)
```

Pass `--calendar-binary build/calendar-tool` to `router/build_bundle.py` and install the bundle. On the router, create `/etc/cisco/calendar-url` with permissions `0600` and paste your public, read-only iCloud calendar subscription URL into that file. The link grants read access to anyone who has it. Keep it out of commits, screenshots, command lines, and logs.

```sh
/etc/init.d/cisco-calendar enable
/etc/init.d/cisco-calendar start
/usr/libexec/cisco-calendar status
```

The service refreshes once per hour, expands recurring events for the next eight days, and replaces the stored pages only after a successful fetch and render. It retains the last good snapshot through failures and makes stale data visible. Edit `/etc/cisco/calendar.conf` to adjust the refresh interval and date range.

## Weather and reminders

Pass `--weather-location LAT LON` with your own coordinates when generating the bundle. The router sends the coordinates to Open-Meteo every ten minutes. The browser and phone read the shared local cache.

Reminders are off initially. Enable them from the desk menu or dashboard after verifying the calendar. The router checks once a minute and rings 1001 only for an upcoming event with fresh calendar data, outside quiet hours, and with no active calls. Set the quiet hours in `/srv/cisco/state/settings/reminder_dnd_start` and `reminder_dnd_end` (24-hour `HH:MM`).

References: [iCloud public calendars](https://support.apple.com/guide/icloud/share-a-calendar-mm6b1a9479/icloud), [Open-Meteo Forecast API](https://open-meteo.com/en/docs).
