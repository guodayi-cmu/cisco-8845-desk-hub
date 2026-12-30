import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
import xml.etree.ElementTree as ET

CGI = Path(__file__).resolve().parents[1] / "files/srv/cisco/www/cgi-bin/phone"
MINIMAL_PAGE = b'<?xml version="1.0" encoding="UTF-8"?><CiscoIPPhoneText><Title>ok</Title><Prompt>ok</Prompt><Text>ok</Text></CiscoIPPhoneText>\n'


def run_cgi(query, calendar_dir, state_dir, status_dir, store, max_age=300, extra=None):
    env = os.environ.copy()
    env["QUERY_STRING"] = query
    env["CALENDAR_DIR"] = str(calendar_dir)
    env["CALENDAR_MAX_AGE_SECONDS"] = str(max_age)
    env["CISCO_STATE_DIR"] = str(state_dir)
    env["CISCO_STATUS_DIR"] = str(status_dir)
    env["CISCO_STORE"] = str(store)
    env.update(extra or {})
    result = subprocess.run(
        ["/bin/sh", str(CGI)],
        env=env,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    body = result.stdout.split(b"\r\n\r\n", 1)[1]
    return ET.fromstring(body)


class PhoneCgiTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.calendar_dir = Path(self.temporary.name)
        self.state_dir = Path(self.temporary.name) / "state"
        # Keep runtime status separate from the calendar's "status" marker file.
        self.status_dir = Path(self.temporary.name) / "runtime"
        (self.state_dir / "status").mkdir(parents=True)
        (self.state_dir / "messages").mkdir()
        (self.state_dir / "settings").mkdir()
        (self.status_dir).mkdir()
        (self.state_dir / "messages" / "index").write_text("")
        self.store = Path(self.temporary.name) / "store"
        self.store.write_text(
            "#!/bin/sh\n"
            "case \"$1\" in\n"
            "  read-message) tmp=\"$CISCO_STATE_DIR/messages/$2.test\"; "
            "sed 's/^Read: no$/Read: yes/' \"$CISCO_STATE_DIR/messages/$2\" > \"$tmp\"; "
            "mv \"$tmp\" \"$CISCO_STATE_DIR/messages/$2\" ;;\n"
            "  config) printf '%s\\n' \"$3\" > \"$CISCO_STATE_DIR/settings/$2\" ;;\n"
            "esac\n"
        )
        self.store.chmod(0o755)
        for name in ("home.xml", "event-0.xml"):
            (self.calendar_dir / name).write_bytes(MINIMAL_PAGE)
        self.set_meta("ok", int(time.time()))

    def tearDown(self):
        self.temporary.cleanup()

    def set_meta(self, status, generated_epoch):
        (self.calendar_dir / "meta.txt").write_text(
            f"generated_epoch={generated_epoch}\nstatus={status}\n"
        )
        (self.calendar_dir / "meta_epoch").write_text(f"{generated_epoch}\n")
        (self.calendar_dir / "status").write_text(f"{status}\n")

    def run_page(self, query, extra=None):
        return run_cgi(query, self.calendar_dir, self.state_dir, self.status_dir, self.store, extra=extra)

    def keys(self, root):
        return {item.findtext("Name"): item.findtext("URL") for item in root.findall("SoftKeyItem")}

    def positions(self, root):
        return {item.findtext("Position"): item.findtext("Name") for item in root.findall("SoftKeyItem")}

    def write_status(self):
        now = int(time.time())
        (self.state_dir / "status" / "mac.txt").write_text(
            "Mac running 12.4 hours\nmacOS 26.1\nLoad 0.42 / 8 cores\n"
            "Free memory 3.2 GiB\nFree disk 165.8 GiB\nSee extension status on the router.\n"
        )
        (self.state_dir / "status" / "mac_epoch").write_text(f"{now}\n")
        (self.state_dir / "status" / "weather.txt").write_text(
            "21°C  Partly cloudy\nFeels 21°C  |  Humidity 54%  |  Wind 12 km/h\n\n"
            "10-18  Clear  Low 14°  High 22°C  Precip 10%\n"
            "10-19  Rain  Low 13°  High 20°C  Precip 20%\n"
            "10-20  Snow  Low 12°  High 21°C  Precip 0%\n\n"
            "Open-Meteo | Updated 10:20\n"
        )
        (self.state_dir / "status" / "weather-icons").write_text("partly\nsun\nrain\nsnow\n")
        (self.state_dir / "status" / "weather-summary").write_text("21°C  Partly cloudy\n")
        (self.state_dir / "status" / "weather_epoch").write_text(f"{now}\n")
        (self.state_dir / "status" / "inbox-summary").write_text("2 unread message(s)\n")
        (self.calendar_dir / "phone-summary.txt").write_text("10/18 10:30  Design review\n")
        (self.status_dir / "pbx-status").write_text("PBX: running\n1001: registered, reachable\n")

    def write_message(self, name, sender, recipient, text, read="no"):
        (self.state_dir / "messages" / name).write_text(
            f"From: {sender}\nTo: {recipient}\nDate: 2026-11-08 18:00\nRead: {read}\nText: {text}\n"
        )
        index = self.state_dir / "messages" / "index"
        index.write_text(index.read_text() + name + "\n")

    # ------------------------------------------------------------------ home
    def test_home_rows_and_four_keys(self):
        self.write_status()
        root = self.run_page("page=menu")
        self.assertEqual(root.tag, "CiscoIPPhoneIconFileMenu")
        self.assertEqual(root.findtext("Title"), "Desk Hub")
        self.assertRegex(root.findtext("Prompt"), r"^\d{2}/\d{2} (Mon|Tue|Wed|Thu|Fri|Sat|Sun) \| \d{2}:\d{2}$")
        names = [item.findtext("Name") for item in root.findall("MenuItem")]
        self.assertEqual(names, [
            "10/18 10:30  Design review",
            "Weather  21°C  Partly cloudy",
            "Mac online | 165.8 GiB free",
            "Messages  |  2 unread",
        ])
        self.assertEqual(
            [item.findtext("URL").split("?page=", 1)[-1] for item in root.findall("MenuItem")],
            ["calendar", "weather", "mac", "messages"],
        )
        self.assertEqual(
            [item.findtext("IconIndex") for item in root.findall("MenuItem")],
            ["0", "1", "2", "3"],
        )
        self.assertEqual(
            self.positions(root),
            {"1": "Refresh", "2": "Extensions", "3": "More", "4": "Exit"},
        )
        self.assertEqual(self.keys(root)["Exit"], "Init:Services")
        self.assertEqual(len(root.findall("IconItem")), 4)

    def test_home_weather_row_uses_the_current_condition_icon(self):
        self.write_status()
        root = self.run_page("page=menu")
        icons = [item.findtext("URL").rsplit("/", 1)[-1] for item in root.findall("IconItem")]
        self.assertEqual(icons, ["calendar.png", "partly.png", "mac.png", "mail.png"])
        self.assertEqual(
            [item.findtext("IconIndex") for item in root.findall("MenuItem")],
            ["0", "1", "2", "3"],
        )

    def test_home_weather_row_falls_back_when_the_reading_is_stale(self):
        self.write_status()
        (self.state_dir / "status" / "weather_epoch").write_text(f"{int(time.time()) - 5000}\n")
        root = self.run_page("page=menu")
        icons = [item.findtext("URL").rsplit("/", 1)[-1] for item in root.findall("IconItem")]
        self.assertEqual(icons, ["calendar.png", "weather.png", "mac.png", "mail.png"])

    def test_home_stays_usable_when_sources_expire(self):
        self.set_meta("ok", int(time.time()) - 600)
        (self.calendar_dir / "phone-summary.txt").write_text("18:00 Old event\n")
        root = self.run_page("page=menu")
        names = [item.findtext("Name") for item in root.findall("MenuItem")]
        self.assertEqual(names[0], "Calendar not synced")
        self.assertEqual(names[2], "Mac not synced")
        self.assertEqual(names[3], "Messages  |  No unread")
        self.assertEqual(len(root.findall("MenuItem")), 4)

    def test_labels_are_escaped_and_bounded(self):
        self.write_status()
        (self.calendar_dir / "phone-summary.txt").write_text("Research & notes\n")
        (self.state_dir / "status" / "weather-summary").write_text("26°C & Cloudy\n")
        root = self.run_page("page=menu")
        names = [item.findtext("Name") for item in root.findall("MenuItem")]
        self.assertTrue(any(name.endswith("Research & notes") for name in names))
        self.assertTrue(any("26°C & Cloudy" in name for name in names))
        for name in names:
            self.assertLessEqual(len(name.encode("utf-8")), 63)
        self.assertLessEqual(len(root.findtext("Prompt").encode("utf-8")), 31)

        (self.calendar_dir / "phone-summary.txt").write_text("9 " + "𐐀𐐁𐐂𐐃" * 7 + "\n")
        label = self.run_page("page=menu").findall("MenuItem")[0].findtext("Name")
        self.assertTrue(label.startswith("9 𐐀𐐁𐐂𐐃"))
        self.assertLessEqual(len(label.encode("utf-8")), 63)
        self.assertTrue(label.endswith("…"))

    # ---------------------------------------------------------------- pages
    def test_weather_rows_carry_condition_icons_and_open_a_detail(self):
        self.write_status()
        root = self.run_page("page=weather")
        names = [item.findtext("Name") for item in root.findall("MenuItem")]
        self.assertEqual(names, [
            "Now  21°C  Partly cloudy",
            "10/18  Clear  Low 14°  High 22°C  Precip 10%",
            "10/19  Rain  Low 13°  High 20°C  Precip 20%",
            "10/20  Snow  Low 12°  High 21°C  Precip 0%",
        ])
        icons = [item.findtext("URL").rsplit("/", 1)[-1] for item in root.findall("IconItem")]
        self.assertEqual(icons, ["partly.png", "sun.png", "rain.png", "snow.png"])
        self.assertEqual(
            [item.findtext("IconIndex") for item in root.findall("MenuItem")],
            ["0", "1", "2", "3"],
        )
        self.assertEqual(
            [item.findtext("URL").split("?", 1)[-1] for item in root.findall("MenuItem")],
            [
                "page=weather-detail&day=0",
                "page=weather-detail&day=1",
                "page=weather-detail&day=2",
                "page=weather-detail&day=3",
            ],
        )
        self.assertEqual(self.positions(root), {"1": "Open", "2": "Refresh", "3": "Home", "4": "Back"})
        self.assertLessEqual(len(root.findtext("Prompt").encode("utf-8")), 31)

    def test_weather_detail_pages(self):
        self.write_status()
        now = self.run_page("page=weather-detail&day=0")
        self.assertEqual(now.tag, "CiscoIPPhoneText")
        self.assertEqual(now.findtext("Title"), "Current weather")
        self.assertEqual(now.findtext("Text").splitlines(), [
            "21°C  Partly cloudy", "Feels 21°C", "Humidity 54%", "Wind 12 km/h", "Updated 10:20",
        ])
        self.assertTrue(self.keys(now)["Back"].endswith("page=weather"))

        day = self.run_page("page=weather-detail&day=2")
        self.assertEqual(day.findtext("Title"), "Forecast")
        self.assertEqual(day.findtext("Prompt"), "Local forecast | 10/19")
        self.assertEqual(day.findtext("Text").splitlines(), [
            "10/19", "Rain", "Minimum 13°", "Maximum 20°C", "Precip 20%",
        ])
        self.assertEqual(self.run_page("page=weather-detail&day=9").findtext("Title"), "Current weather")

    def test_unknown_weather_icon_falls_back_to_cloud(self):
        self.write_status()
        (self.state_dir / "status" / "weather-icons").write_text("sun\n../../etc/passwd\n\nrain\n")
        root = self.run_page("page=weather")
        icons = [item.findtext("URL").rsplit("/", 1)[-1] for item in root.findall("IconItem")]
        self.assertEqual(icons, ["sun.png", "cloud.png", "rain.png"])
        self.assertEqual(
            [item.findtext("IconIndex") for item in root.findall("MenuItem")],
            ["0", "1", "1", "2"],
        )

    def test_weather_without_cache_explains_itself(self):
        root = self.run_page("page=weather")
        self.assertEqual(root.tag, "CiscoIPPhoneText")
        self.assertIn("unavailable", root.findtext("Text"))

    def test_mac_page_shows_four_readings_and_optional_control_key(self):
        self.write_status()
        root = self.run_page("page=mac")
        names = [item.findtext("Name") for item in root.findall("MenuItem")]
        self.assertEqual(names, [
            "Uptime  12.4 hours",
            "Memory  3.2 GiB free",
            "Storage  165.8 GiB free",
            "Load  0.42 / 8 cores",
        ])
        self.assertEqual(self.positions(root)["1"], "Open")
        self.assertEqual(self.positions(root)["2"], "Exit")

        (self.state_dir / "settings" / "mac_actions_enabled").touch()
        with_controls = self.run_page("page=mac")
        self.assertEqual(self.positions(with_controls)["2"], "Controls")
        self.assertTrue(self.keys(with_controls)["Controls"].endswith("page=mac-control"))

        detail = self.run_page("page=mac-status")
        self.assertIn("Free disk 165.8 GiB", detail.findtext("Text"))
        self.assertEqual(self.keys(detail)["Back"], "http://192.0.2.1:8089/cgi-bin/phone?page=mac")

    def test_mac_control_is_allowlisted_and_opt_in(self):
        disabled = self.run_page("page=mac-control")
        self.assertEqual(disabled.tag, "CiscoIPPhoneText")
        self.assertEqual(disabled.findtext("Prompt"), "Disabled")
        self.assertIn("Enable the optional Mac controls", disabled.findtext("Text"))

        (self.state_dir / "settings" / "mac_actions_enabled").touch()
        root = self.run_page("page=mac-control")
        labels = [item.findtext("Name") for item in root.findall("MenuItem")]
        self.assertEqual(len(labels), 6)
        self.assertIn("Unmute", labels)
        self.assertEqual(self.positions(root)["1"], "Run")

    def test_inbox_is_the_messages_page(self):
        self.write_status()
        self.write_message("msg-1", "1003", "1001", "Meeting & coffee")
        self.write_message("msg-2", "1001", "1002", "Received", read="yes")
        inbox = self.run_page("page=messages")
        alias = self.run_page("page=messages-inbox")
        self.assertEqual(ET.tostring(inbox), ET.tostring(alias))
        self.assertEqual(inbox.findtext("Title"), "Inbox")
        self.assertEqual(inbox.findtext("Prompt"), "2 unread")
        names = [item.findtext("Name") for item in inbox.findall("MenuItem")]
        self.assertEqual(len(names), 1)
        self.assertTrue(names[0].startswith("* 11/08 18:00  Meeting & coffe"))
        self.assertLessEqual(len(names[0].encode("utf-8")), 63)
        self.assertEqual(
            self.positions(inbox),
            {"1": "Open", "2": "Write", "3": "Sent", "4": "Back"},
        )

        sent = self.run_page("page=messages-sent")
        self.assertEqual(sent.findtext("Title"), "Sent")
        self.assertEqual([item.findtext("Name") for item in sent.findall("MenuItem")], ["11/08 18:00  Received"])
        self.assertEqual(self.positions(sent)["3"], "Inbox")

    def test_message_detail_marks_read_and_returns_to_its_box(self):
        self.write_message("msg-1", "1003", "1001", "Meeting & coffee")
        detail = self.run_page("page=message-msg-1&box=inbox")
        self.assertIn("Meeting & coffee", detail.findtext("Text"))
        self.assertEqual((self.state_dir / "messages" / "msg-1").read_text().splitlines()[3], "Read: yes")
        self.assertEqual(self.positions(detail)["1"], "Reply")
        self.assertEqual(self.keys(detail)["Back"], "http://192.0.2.1:8089/cgi-bin/phone?page=messages")

        self.write_message("msg-2", "1001", "1002", "Received", read="yes")
        sent_detail = self.run_page("page=message-msg-2&box=sent")
        self.assertEqual(self.positions(sent_detail)["1"], "Refresh")
        self.assertEqual(self.keys(sent_detail)["Back"], "http://192.0.2.1:8089/cgi-bin/phone?page=messages-sent")

    def test_new_message_chooses_recipient_then_uses_one_input(self):
        chooser = self.run_page("page=message-new")
        self.assertEqual(chooser.tag, "CiscoIPPhoneIconFileMenu")
        self.assertEqual(
            [item.findtext("URL") for item in chooser.findall("MenuItem")],
            [
                "http://192.0.2.1:8089/cgi-bin/phone?page=message-compose&recipient=1002",
                "http://192.0.2.1:8089/cgi-bin/phone?page=message-compose&recipient=1003",
            ],
        )
        root = self.run_page("page=message-compose&recipient=1003")
        self.assertEqual(root.tag, "CiscoIPPhoneInput")
        self.assertEqual(len(root.findall("InputItem")), 1)
        self.assertEqual(root.findtext("./InputItem/InputFlags"), "A")
        self.assertIn("action=message-send&recipient=1003", root.findtext("URL"))
        self.assertEqual(self.keys(root)["Send"], "SoftKey:Submit")

    def test_more_page_has_no_exit_row_and_every_page_offers_a_way_out(self):
        more = self.run_page("page=features")
        names = [item.findtext("Name") for item in more.findall("MenuItem")]
        self.assertEqual(names, ["Calendar reminders", "Extensions", "System status", "Help"])
        self.assertNotIn("Exit", names)

        self.write_status()
        self.write_message("msg-1", "1003", "1001", "Meeting & coffee")
        # The side keys do not answer inside an application, so a page with a
        # free second slot returns to the line screen in one press.
        for query in (
            "page=features", "page=status", "page=help", "page=numbers", "page=reminders",
            "page=mac-control", "page=message-new", "page=message-compose&recipient=1002",
            "page=message-msg-1&box=inbox", "page=weather-detail&day=0", "page=mac",
        ):
            with self.subTest(query=query):
                keys = self.run_page(query).findall("SoftKeyItem")
                exit_key = next(key for key in keys if key.findtext("Position") == "2")
                self.assertEqual(exit_key.findtext("Name"), "Exit")
                self.assertEqual(exit_key.findtext("URL"), "Init:Services")

        # Pages that use all four slots reach the line screen through the menu.
        (self.state_dir / "settings" / "mac_actions_enabled").touch()
        for query, key_name in (("page=weather", "Home"), ("page=mac", "Home"), ("page=messages", "Back")):
            with self.subTest(query=query):
                keys = self.run_page(query).findall("SoftKeyItem")
                self.assertNotIn("Init:Services", [key.findtext("URL") for key in keys])
                way_out = next(key for key in keys if key.findtext("Name") == key_name)
                self.assertTrue(way_out.findtext("URL").endswith("page=menu"))

    def test_numbers_dials_and_has_one_back_key(self):
        root = self.run_page("page=numbers")
        self.assertEqual(
            [item.findtext("URL") for item in root.findall("MenuItem")],
            ["Dial:1002", "Dial:1003", "Dial:600", "Dial:601"],
        )
        back = [item for item in root.findall("SoftKeyItem") if item.findtext("Name") == "Back"]
        self.assertEqual(len(back), 1)
        self.assertEqual(back[0].findtext("URL"), "http://192.0.2.1:8089/cgi-bin/phone?page=menu")
        self.assertEqual(self.positions(root)["1"], "Dial")

        from_features = self.run_page("page=numbers&from=features")
        back = [item for item in from_features.findall("SoftKeyItem") if item.findtext("Name") == "Back"]
        self.assertTrue(back[0].findtext("URL").endswith("page=features"))

    def test_reminders_and_help(self):
        root = self.run_page("page=reminders")
        labels = [item.findtext("Name") for item in root.findall("MenuItem")]
        self.assertIn("Enable reminders", labels)
        self.assertIn("5 minutes before", labels)
        self.assertIn("How reminders work", labels)
        self.assertEqual(self.positions(root)["1"], "Set")
        self.assertTrue(self.keys(root)["Back"].endswith("page=calendar"))

        from_features = self.run_page("page=reminders&from=features")
        self.assertTrue(self.keys(from_features)["Back"].endswith("page=features"))

        help_page = self.run_page("page=reminder-help")
        self.assertEqual(help_page.findtext("Title"), "How reminders work")
        self.assertTrue(self.keys(help_page)["Back"].endswith("page=reminders"))

    def test_help_page(self):
        root = self.run_page("page=help")
        self.assertEqual(root.findtext("Title"), "Help")
        self.assertIn("left column keys", root.findtext("Text"))
        alias = self.run_page("page=arrival")
        self.assertEqual(alias.findtext("Title"), "Help")

    def test_child_return_follows_its_parent(self):
        for query, parent in (
            ("page=messages", "menu"),
            ("page=message-new", "messages"),
            ("page=mac-control", "mac"),
            ("page=mac-status", "mac"),
            ("page=reminders", "calendar"),
            ("page=reminder-help", "reminders"),
            ("page=status", "features"),
        ):
            with self.subTest(query=query):
                keys = self.run_page(query).findall("SoftKeyItem")
                back = next(key for key in keys if key.findtext("Position") == "4")
                self.assertEqual(back.findtext("Name"), "Back")
                self.assertTrue(back.findtext("URL").endswith("?page=" + parent))

    # -------------------------------------------------------------- calendar
    def test_calendar_pages_are_passed_through(self):
        for query in ("page=calendar", "page=calendar-event-0"):
            with self.subTest(query=query):
                self.assertEqual(self.run_page(query).findtext("Title"), "ok")

    def test_stale_calendar_is_rejected(self):
        self.set_meta("ok", int(time.time()) - 301)
        root = self.run_page("page=calendar")
        self.assertEqual(root.findtext("Title"), "Calendar")
        self.assertIn("unavailable", root.findtext("Prompt"))
        self.assertEqual(self.run_page("page=calendar-event-0").findtext("Title"), "Calendar not synced")

    def test_router_calendar_cache_stays_readable_after_expiry(self):
        (self.calendar_dir / "source").write_text("public-ics\n")
        (self.calendar_dir / "max_age").write_text("7200\n")
        self.set_meta("ok", int(time.time()) - 10000)
        root = self.run_page("page=calendar")
        self.assertEqual(root.findtext("Title"), "ok")
        self.assertIn("cach", root.findtext("Prompt"))

    def test_router_calendar_hourly_refresh_does_not_use_a_five_minute_ttl(self):
        (self.calendar_dir / "source").write_text("public-ics\n")
        (self.calendar_dir / "max_age").write_text("7200\n")
        self.set_meta("ok", int(time.time()) - 1800)
        env = os.environ.copy()
        for key, value in {"QUERY_STRING": "page=calendar", "CALENDAR_DIR": str(self.calendar_dir),
                           "CISCO_STATE_DIR": str(self.state_dir), "CISCO_STATUS_DIR": str(self.status_dir),
                           "CISCO_STORE": str(self.store)}.items():
            env[key] = value
        env.pop("CALENDAR_MAX_AGE_SECONDS", None)
        result = subprocess.run(["/bin/sh", str(CGI)], env=env, capture_output=True, check=True)
        root = ET.fromstring(result.stdout.split(b"\r\n\r\n", 1)[1])
        self.assertEqual(root.findtext("Prompt"), "ok")

    def test_event_index_is_not_capped(self):
        (self.calendar_dir / "event-250.xml").write_bytes(MINIMAL_PAGE)
        self.assertEqual(self.run_page("page=calendar-event-250").findtext("Title"), "ok")

    def test_missing_and_out_of_range_events_are_explained(self):
        for query in ("page=calendar-event-x", "page=calendar-event-", "page=calendar-event-1x"):
            with self.subTest(query=query):
                root = self.run_page(query)
                self.assertEqual(root.findtext("Title"), "Calendar")
                self.assertIn("Event not found", root.findtext("Text"))
        for query in ("page=calendar-event-20", "page=calendar-event-7", "page=calendar-event-200"):
            with self.subTest(query=query):
                root = self.run_page(query)
                self.assertEqual(root.findtext("Title"), "Event not found")
                self.assertIn("Return to the calendar", root.findtext("Text"))
                self.assertTrue(self.keys(root)["Back"].endswith("page=calendar"))

    def test_permission_home_is_shown_but_private_pages_are_blocked(self):
        self.set_meta("permissionRequired", int(time.time()))
        self.assertEqual(self.run_page("page=calendar").findtext("Title"), "ok")
        self.assertIn("calendar settings", self.run_page("page=calendar-event-0").findtext("Text"))

    # ----------------------------------------------------------------- misc
    def test_unknown_requests_are_rejected(self):
        for query in ("page=nope", "page=calendar-today", "page=calendar-tomorrow", "page=calendar-week"):
            with self.subTest(query=query):
                result = subprocess.run(
                    ["/bin/sh", str(CGI)],
                    env={**os.environ, "QUERY_STRING": query, "CALENDAR_DIR": str(self.calendar_dir),
                         "CISCO_STATE_DIR": str(self.state_dir), "CISCO_STATUS_DIR": str(self.status_dir),
                         "CISCO_STORE": str(self.store)},
                    capture_output=True,
                )
                self.assertIn(b"404", result.stdout.split(b"\r\n", 1)[0])

    def test_actions_require_the_provisioned_handset(self):
        result = subprocess.run(
            ["/bin/sh", str(CGI)],
            env={**os.environ, "QUERY_STRING": "action=reminders-enable", "CALENDAR_DIR": str(self.calendar_dir),
                 "CISCO_STATE_DIR": str(self.state_dir), "CISCO_STATUS_DIR": str(self.status_dir),
                 "CISCO_STORE": str(self.store), "REMOTE_ADDR": "192.0.2.99"},
            capture_output=True,
        )
        self.assertIn(b"403", result.stdout.split(b"\r\n", 1)[0])
        self.assertFalse((self.state_dir / "settings" / "reminders_enabled").exists())

        allowed = self.run_page("action=reminders-enable", extra={"REMOTE_ADDR": "192.0.2.20"})
        self.assertEqual(allowed.tag, "CiscoIPPhoneExecute")
        self.assertEqual((self.state_dir / "settings" / "reminders_enabled").read_text().strip(), "1")


if __name__ == "__main__":
    unittest.main()
