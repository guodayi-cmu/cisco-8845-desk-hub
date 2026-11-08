import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
import xml.etree.ElementTree as ET

CGI = Path(__file__).resolve().parents[1] / "files/srv/cisco/www/cgi-bin/phone"
MINIMAL_PAGE = b'<?xml version="1.0" encoding="UTF-8"?><CiscoIPPhoneText><Title>ok</Title><Prompt>ok</Prompt><Text>ok</Text></CiscoIPPhoneText>\n'


def run_cgi(query, calendar_dir, state_dir, status_dir, store, max_age=300):
    env = os.environ.copy()
    env["QUERY_STRING"] = query
    env["CALENDAR_DIR"] = str(calendar_dir)
    env["CALENDAR_MAX_AGE_SECONDS"] = str(max_age)
    env["CISCO_STATE_DIR"] = str(state_dir)
    env["CISCO_STATUS_DIR"] = str(status_dir)
    env["CISCO_STORE"] = str(store)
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
            "  config) printf '%s\\n' \"$3\" > \"$CISCO_STATE_DIR/$2\" ;;\n"
            "esac\n"
        )
        self.store.chmod(0o755)
        for name in ("home.xml", "today.xml", "event-0.xml"):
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

    def run_page(self, query):
        return run_cgi(query, self.calendar_dir, self.state_dir, self.status_dir, self.store)

    def test_router_calendar_cache_remains_readable_after_expiry(self):
        (self.calendar_dir / "source").write_text("public-ics\n")
        (self.calendar_dir / "max_age").write_text("7200\n")
        self.set_meta("ok", int(time.time()) - 10000)
        root = self.run_page("page=calendar")
        self.assertEqual(root.findtext("Title"), "ok")
        self.assertIn("cach", root.findtext("Prompt"))
        self.assertNotIn("Mac", root.findtext("Prompt"))

    def test_router_calendar_hourly_refresh_does_not_use_mac_five_minute_ttl(self):
        (self.calendar_dir / "source").write_text("public-ics\n")
        (self.calendar_dir / "max_age").write_text("7200\n")
        self.set_meta("ok", int(time.time()) - 1800)
        env = os.environ.copy()
        for key, value in {"QUERY_STRING":"page=calendar", "CALENDAR_DIR":str(self.calendar_dir),
                           "CISCO_STATE_DIR":str(self.state_dir), "CISCO_STATUS_DIR":str(self.status_dir),
                           "CISCO_STORE":str(self.store)}.items(): env[key]=value
        env.pop("CALENDAR_MAX_AGE_SECONDS", None)
        result = subprocess.run(["/bin/sh",str(CGI)],env=env,capture_output=True,check=True)
        root=ET.fromstring(result.stdout.split(b"\r\n\r\n",1)[1])
        self.assertEqual(root.findtext("Prompt"),"ok")

    def test_overview_rows_open_their_pages_and_keep_four_shortcuts(self):
        (self.status_dir / "pbx-status").write_text(
            "PBX: running\n1001: registered, reachable\n"
        )
        (self.state_dir / "status" / "mac-summary").write_text(
            "Mac running 178.4 minutes\n"
        )
        (self.state_dir / "status" / "weather-summary").write_text("26°C  Cloudy\n")
        (self.state_dir / "status" / "weather_epoch").write_text(f"{int(time.time())}\n")
        (self.state_dir / "status" / "inbox-summary").write_text("2 unread message(s)\n")
        root = self.run_page("page=menu")
        self.assertEqual(root.tag, "CiscoIPPhoneIconFileMenu")
        self.assertRegex(root.findtext("Title"), r"^\d{2}:\d{2} · Desk Hub$")
        self.assertEqual(len(root.findall("MenuItem")), 4)
        self.assertIn("Weather: 26°C  Cloudy", [item.findtext("Name") for item in root.findall("MenuItem")])
        self.assertIn("Messages  ·  2 unread messages", [item.findtext("Name") for item in root.findall("MenuItem")])
        self.assertEqual(
            [item.findtext("URL").split("?page=", 1)[-1] for item in root.findall("MenuItem")],
            ["calendar", "weather", "mac", "messages"],
        )
        self.assertTrue(
            all(len(item.findtext("Name")) <= 31 for item in root.findall("MenuItem"))
        )
        names = [item.findtext("Name") for item in root.findall("SoftKeyItem")]
        self.assertEqual(names, ["Weather", "Calendar", "Mac", "More"])
        keys = {item.findtext("Name"): item.findtext("URL") for item in root.findall("SoftKeyItem")}
        self.assertTrue(keys["Calendar"].endswith("?page=calendar"))
        self.assertTrue(keys["Mac"].endswith("?page=mac"))
        self.assertTrue(keys["More"].endswith("?page=features"))
        self.assertIsNone(root.find("Prompt"))

    def test_overview_remains_selectable_when_mac_sync_expires(self):
        self.set_meta("ok", int(time.time()) - 600)
        (self.calendar_dir / "phone-summary.txt").write_text("18:00 Old event\n")
        overview = self.run_page("page=menu")
        self.assertEqual(overview.tag, "CiscoIPPhoneIconFileMenu")
        entries = overview.findall("MenuItem")
        self.assertEqual(entries[0].findtext("Name"), "Calendar not synced")
        self.assertTrue(entries[0].findtext("URL").endswith("?page=calendar"))
        self.assertEqual(entries[2].findtext("Name"), "Mac not synced")
        self.assertTrue(entries[2].findtext("URL").endswith("?page=mac"))

    def test_dynamic_xml_text_is_escaped_and_prompts_stay_within_limit(self):
        (self.calendar_dir / "phone-summary.txt").write_text("Research & notes\n")
        (self.state_dir / "status" / "mac-summary").write_text("Mac & phone ready\n")
        (self.state_dir / "status" / "inbox-summary").write_text("1 unread & waiting\n")

        menu = self.run_page("page=menu")
        self.assertTrue(
            any(
                item.findtext("Name").endswith("Research & notes")
                for item in menu.findall("MenuItem")
            )
        )
        self.assertTrue(
            all(len(item.findtext("Name")) <= 31 for item in menu.findall("MenuItem"))
        )
        (self.calendar_dir / "phone-summary.txt").write_text("9 " + "𐐀𐐁𐐂𐐃" * 7 + "\n")
        label = self.run_page("page=menu").findall("MenuItem")[0].findtext("Name")
        self.assertTrue(label.startswith("9 𐐀𐐁𐐂𐐃"))
        self.assertEqual(len(label.encode("utf-8")), 62)

        messages = self.run_page("page=messages")
        self.assertLessEqual(len(messages.findtext("Prompt")), 31)

        (self.state_dir / "status" / "mac_epoch").write_text(f"{int(time.time())}\n")
        (self.state_dir / "status" / "mac.txt").write_text("Mac & phone ready\n")
        mac = self.run_page("page=mac")
        self.assertLessEqual(len(mac.findtext("Prompt")), 31)
        self.assertIn("Mac & phone ready", self.run_page("page=mac-status").findtext("Text"))

    def test_fresh_calendar_pages_are_served(self):
        for query in ("page=calendar", "page=calendar-today", "page=calendar-event-0"):
            with self.subTest(query=query):
                self.assertEqual(self.run_page(query).tag, "CiscoIPPhoneText")

    def test_stale_calendar_is_rejected(self):
        self.set_meta("ok", int(time.time()) - 301)
        root = self.run_page("page=calendar")
        self.assertEqual(root.findtext("Title"), "Calendar")
        self.assertIn("unavailable", root.findtext("Prompt"))
        self.assertEqual(self.run_page("page=calendar-today").findtext("Title"), "Calendar not synced")

    def test_permission_home_is_shown_but_private_pages_are_blocked(self):
        self.set_meta("permissionRequired", int(time.time()))
        home = self.run_page("page=calendar")
        self.assertEqual(home.findtext("Title"), "ok")
        today = self.run_page("page=calendar-today")
        self.assertIn("calendar settings", today.findtext("Text"))

    def test_invalid_event_index_is_rejected(self):
        for query in ("page=calendar-event-20", "page=calendar-event-x", "page=calendar-event-"):
            with self.subTest(query=query):
                root = self.run_page(query)
                self.assertIn("Event not found", root.findtext("Text"))

    def test_messages_are_listed_and_readable(self):
        message = self.state_dir / "messages" / "msg-1"
        message.write_text(
            "From: 1003\nTo: 1001\nDate: 2026-11-08 18:00\n"
            "Read: no\nText: Meeting & coffee\n"
        )
        (self.state_dir / "messages" / "index").write_text("msg-1\n")
        menu = self.run_page("page=messages-inbox")
        self.assertIn("Meeting & coffe", menu.findtext("./MenuItem/Name"))
        self.assertLessEqual(len(menu.findtext("./MenuItem/Name").encode("utf-8")), 63)
        detail = self.run_page("page=message-msg-1")
        self.assertIn("Meeting & coffee", detail.findtext("Text"))
        self.assertEqual(
            (message.read_text()).splitlines()[3],
            "Read: yes",
        )

    def test_new_message_chooses_recipient_then_uses_one_text_input(self):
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

    def test_mac_controls_are_allowlisted_pages(self):
        (self.state_dir / "settings" / "mac_actions_enabled").touch()
        root = self.run_page("page=mac-control")
        labels = [item.findtext("Name") for item in root.findall("MenuItem")]
        self.assertIn("Unmute", labels)
        self.assertIn("Open Calendar", labels)
        self.assertEqual(len(labels), 6)

    def test_mac_menu_uses_short_label_for_detail_page(self):
        (self.state_dir / "settings" / "mac_actions_enabled").touch()
        (self.state_dir / "status" / "mac_epoch").write_text(f"{int(time.time())}\n")
        (self.state_dir / "status" / "mac.txt").write_text("Mac running 2.0 hours\nLoad 0.20\n")
        root = self.run_page("page=mac")
        labels = [item.findtext("Name") for item in root.findall("MenuItem")]
        self.assertIn("Uptime: 2.0 hours", labels)
        self.assertIn("Mac controls", labels)
        self.assertNotIn("Mac running 2.0 hours\nLoad 0.20", labels)

    def test_reminder_settings_page(self):
        root = self.run_page("page=reminders")
        labels = [item.findtext("Name") for item in root.findall("MenuItem")]
        self.assertIn("Enable reminders", labels)
        self.assertIn("5 minutes before", labels)

    def test_child_return_follows_its_parent_and_does_not_close_the_app(self):
        for query, parent in (
            ("page=messages", "menu"),
            ("page=messages-inbox", "messages"), ("page=message-new", "messages"),
            ("page=message-compose&recipient=1003", "message-new"),
            ("page=message-reply&recipient=1003&id=msg-1", "message-msg-1"),
            ("page=mac-control", "mac"), ("page=mac-status", "mac"),
            ("page=reminders", "calendar"), ("page=reminder-help", "reminders"),
            ("page=status", "features"),
        ):
            with self.subTest(query=query):
                keys = self.run_page(query).findall("SoftKeyItem")
                back = next(key for key in keys if key.findtext("Position") == "4")
                self.assertEqual(back.findtext("Name"), "Back")
                self.assertTrue(back.findtext("URL").endswith("?page=" + parent))
                self.assertNotIn("Init:Services", [key.findtext("URL") for key in keys])


if __name__ == "__main__":
    unittest.main()
